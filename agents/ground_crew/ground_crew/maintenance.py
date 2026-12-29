"""One supervised maintenance pass. Only the snapshot builder reads PostgreSQL."""

import asyncio
import json
import socket
from contextlib import closing, contextmanager
from ipaddress import ip_address
from time import time
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, Field, TypeAdapter

from .agent_runner.geography import check_evidence
from .agent_runner.judges import MeteostationJudge, WebcamJudge, capture
from .audit_links import audit
from .link_history import LinkHistory, RECHECK, RETRY
from .resource_search import candidates, query_for, search
from .site_resources_query import fetch_site_resources
from .sites import get_sites, load_spots

JUDGES = {"meteostation": MeteostationJudge, "webcam": WebcamJudge}


class SiteSnapshot(BaseModel):
    site_id: int
    name: str = Field(min_length=1)
    country: str = Field(min_length=2)
    aliases: list[str]
    spots: list[dict]
    webcam_urls: list[str]
    meteostation_urls: list[str]


def snapshot(engine, selected, *, published=None):
    sites = get_sites(engine).to_dict("records")
    if selected:
        sites = [s for s in sites if s["site_id"] in selected]
        if missing := set(selected) - {s["site_id"] for s in sites}:
            raise ValueError(f"Unknown sites {sorted(missing)}")
    spots = load_spots(engine, {s["site_id"] for s in sites})
    for site in sites:
        key = site["site_id"]
        saved = fetch_site_resources(engine, key) if published is None else published.get(key, {})
        site["spots"] = [dict(spot) for spot in spots[key]]
        site["aliases"] = list(dict.fromkeys(site["aliases"]))
        for feature in JUDGES:
            site[feature + "_urls"] = saved.get(feature + "_urls", [])
    return sites


@contextmanager
def worker(directory):
    import fcntl

    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (directory / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Maintenance already running in this directory") from exc
        with closing(LinkHistory(directory / "history.sqlite")) as history:
            history.db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs (
                    site_id INTEGER, feature TEXT, reason TEXT, urls TEXT, due REAL,
                    PRIMARY KEY(site_id, feature)
                );
                CREATE TABLE IF NOT EXISTS searches (
                    id TEXT PRIMARY KEY, site_id INTEGER, feature TEXT, reason TEXT,
                    finished REAL, outcome TEXT, report TEXT
                );
            """)
            yield history


def reconcile(db, row):
    key = row["site_id"], row["feature"]
    with db:
        if row["action"] not in ("discover_missing", "review_stale", "discover_mismatch"):
            db.execute("DELETE FROM jobs WHERE site_id=? AND feature=?", key)
            return
        db.execute("""
            INSERT INTO jobs VALUES (?, ?, ?, ?, 0)
            ON CONFLICT(site_id,feature) DO UPDATE SET
                reason=excluded.reason, urls=excluded.urls, due=0
            WHERE reason != excluded.reason OR urls != excluded.urls
        """, (*key, row["action"], json.dumps(sorted(row["checks"]))))


async def check_destination(url):
    """Preflight search output. Redirects and subresources still need network isolation."""
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
            or parts.port not in (None, 80, 443) or "\\" in url):
        raise ValueError("Invalid resource URL")
    addresses = await asyncio.wait_for(
        asyncio.get_running_loop().getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM),
        timeout=10,
    )
    ips = [ip_address(info[4][0]) for info in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("Expected a public destination")


async def verify(folder, rank, url, feature, site, *, browser=None):
    await check_destination(url)
    page, image = await (browser.capture if browser else capture)(url)
    (folder / f"{rank}.jpg").write_bytes(image)
    (folder / f"{rank}.page").write_text(json.dumps(page, ensure_ascii=False))
    result = dict(url=url, rank=rank, final_url=page["final_url"], captured=page["time"])
    target = {key: site[key] for key in ("name", "country", "aliases")}
    result.update(await check_evidence(page, image, JUDGES[feature](), feature, target, site["spots"]))
    return result


async def discover(folder, site, feature, *, browser=None):
    target = {k: site[k] for k in ("name", "country", "aliases")}
    query = query_for(target, feature)
    report = dict(target=target, query=query, candidates=[], outcome="error")
    urls = []
    try:
        result = await (browser.search if browser else search)(target, feature, query)
        report["steps"] = result["steps"]
        if result["is_successful"]:
            urls = list(candidates(result))
        else:
            report["error"] = "incomplete_search"
    except Exception as exc:
        report["error"] = type(exc).__name__

    # Some clubs show both camera frames and measurements on the same page.
    # Keep stored links out of the search prompt and verify one fallback separately.
    other = "webcam" if feature == "meteostation" else "meteostation"
    known = set(site[feature + "_urls"])
    checks = [(url, "search") for url in urls if url not in known]
    fallback = next((url for url in site[other + "_urls"] if url not in known and url not in urls), None)
    if fallback:
        checks.append((fallback, "other_feature"))
    items = report["candidates"]
    for rank, (url, source) in enumerate(checks, 1):
        if source == "other_feature" and any(item.get("location") == "match" for item in items):
            break
        try:
            item = await verify(folder, rank, url, feature, site, browser=browser)
        except Exception as exc:
            item = dict(rank=rank, url=url, error=type(exc).__name__)
        items.append(dict(item, source=source))
    if any(item.get("live") for item in items):
        report["outcome"] = "review"
    elif "error" not in report and not any("error" in item for item in items):
        report["outcome"] = "no_live_result"
    return report


def save_disputes(directory, history, row):
    """Keep disputed evidence available after the next liveness check replaces it."""
    for result in row.get("locations", {}).values():
        if result["location"] == "match":
            continue
        key = result["observation"]
        folder = directory / "assignments" / str(key)
        result["evidence"] = str(folder.relative_to(directory))
        if (folder / "capture.page").exists() and (folder / "capture.jpg").exists():
            continue
        page, image = history.evidence(key)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "capture.jpg").write_bytes(image)
        (folder / "capture.page").write_text(json.dumps(page, ensure_ascii=False))


async def maintain(sites, directory, limit, *, isolated=False):
    browser = None
    if isolated:
        from . import isolated as browser
        await browser.preflight()
    if limit < 0:
        raise ValueError("Search limit cannot be negative")
    sites = [s.model_dump() for s in TypeAdapter(list[SiteSnapshot]).validate_python(sites)]
    by_id = {s["site_id"]: s for s in sites}
    if not sites or len(by_id) != len(sites):
        raise ValueError("Expected a non-empty snapshot with unique site IDs")
    with worker(directory) as history:
        db = history.db
        async for row in audit(sites, history, verify_locations=True, capture_fn=browser.capture if browser else None):
            save_disputes(directory, history, row)
            reconcile(db, row)
            yield dict(event="audit", **row)
        jobs = db.execute("""
            SELECT site_id, feature, reason FROM jobs WHERE due<=?
            ORDER BY due, reason='review_stale' DESC, feature, site_id
        """, (time(),)).fetchall()
        pending = [job for job in jobs if job[0] in by_id]
        yield dict(event="queue", due=len(pending), selected=min(limit, len(pending)))
        for key, feature, reason in pending[:limit]:
            run = uuid4().hex
            folder = directory / "searches" / run
            folder.mkdir(parents=True)
            report = await discover(folder, by_id[key], feature, browser=browser)
            report.update(id=run, site_id=key, feature=feature, reason=reason)
            encoded = json.dumps(report, ensure_ascii=False)
            (folder / "report.json").write_text(encoded)
            outcome = report["outcome"]
            delay = {"error": RETRY, "no_live_result": RECHECK, "review": 7 * RECHECK}[outcome]
            finished = time()
            with db:
                db.execute("INSERT INTO searches VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (run, key, feature, reason, finished, outcome, encoded))
                db.execute("UPDATE jobs SET due=? WHERE site_id=? AND feature=?",
                           (finished + delay, key, feature))
            yield dict(event="search", next_search_epoch=finished + delay, **report)
