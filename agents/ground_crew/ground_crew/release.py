"""Stage human-reviewed changes against the backend's complete resource export."""

import json
import os
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .maintenance import check_destination, worker


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    site_id: int
    feature: Literal["webcam", "meteostation"]
    search: str = Field(pattern=r"^[a-f0-9]{32}$")
    rank: int = Field(ge=1, le=4)
    url: str
    location: str
    previous: list[str]
    replace: str | None = None
    reviewer: str = Field(pattern=r"\S")
    note: str = Field(pattern=r"\S")
    approved: bool


def resources(path):
    rows = json.loads(path.read_text())
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a complete resource export")
    index = {}
    for row in rows:
        key = row["site_id"]
        if type(key) is not int or key in index or not isinstance(row.get("local_resources"), list):
            raise ValueError("Invalid or duplicate resource row")
        for feature in ("webcam", "meteostation"):
            links = row[feature + "_urls"]
            if (not isinstance(links, list) or not all(isinstance(u, str) for u in links)
                    or row[feature + "_url"] != next(iter(links), None)):
                raise ValueError(f"Inconsistent links at site {key}")
        index[key] = row
    return index


def current(db, site_id, feature):
    return db.execute("""
        SELECT s.id, s.report, j.urls FROM searches s
        JOIN jobs j ON s.site_id=j.site_id AND s.feature=j.feature
        WHERE s.site_id=? AND s.feature=? AND s.reason=j.reason AND j.due>s.finished
        ORDER BY s.finished DESC, s.rowid DESC LIMIT 1
    """, (site_id, feature)).fetchone()


def review_list(directory):
    with worker(directory) as history:
        db = history.db
        for site_id, feature in db.execute("SELECT site_id,feature FROM jobs ORDER BY site_id,feature"):
            row = current(db, site_id, feature)
            if not row:
                continue
            search, report, previous = row
            for item in json.loads(report)["candidates"]:
                if item.get("live") is True and fresh(item):
                    folder = directory / "searches" / search
                    if not all((folder / f"{item['rank']}.{ext}").is_file() for ext in ("page", "jpg")):
                        continue
                    yield dict(site_id=site_id, feature=feature, search=search, rank=item["rank"],
                               url=item["url"], location=item["location"], previous=json.loads(previous),
                               replace=None, reviewer="", note="", approved=False)


def fresh(item):
    age = datetime.now(timezone.utc) - datetime.fromisoformat(item["captured"])
    return 0 <= age.total_seconds() <= 86400


async def apply(db, directory, index, choice):
    key, feature = choice.site_id, choice.feature
    row = current(db, key, feature)
    if not row or row[0] != choice.search:
        raise ValueError("Job resolved or search superseded")
    report = json.loads(row[1])
    item = next((c for c in report["candidates"] if c["rank"] == choice.rank), None)
    if not item or item.get("live") is not True or item["url"] != choice.url:
        raise ValueError("Approval must identify a live candidate exactly")
    folder = directory / "searches" / choice.search
    page = json.loads((folder / f"{choice.rank}.page").read_text())
    if (page["url"] != choice.url or page["final_url"] != item["final_url"]
            or page["time"] != item["captured"] or not (folder / f"{choice.rank}.jpg").stat().st_size):
        raise ValueError("Candidate evidence is inconsistent")
    if item["location"] != choice.location or choice.previous != json.loads(row[2]):
        raise ValueError("Approval context changed")
    if not fresh(item):
        raise ValueError("Capture outside the 24-hour review window")
    await check_destination(choice.url)
    if item["final_url"] != choice.url:
        await check_destination(item["final_url"])

    site = index.setdefault(key, dict(site_id=key, local_resources=[], webcam_url=None,
                                      webcam_urls=[], meteostation_url=None, meteostation_urls=[]))
    links = site[feature + "_urls"]
    if sorted(links) != json.loads(row[2]) or choice.url in links:
        raise ValueError(f"Resource set changed at site {key}")
    if choice.replace is None:
        links.append(choice.url)
    else:
        if choice.replace not in links:
            raise ValueError("Replacement must name an existing URL")
        links[links.index(choice.replace)] = choice.url
    site[feature + "_url"] = links[0]


async def stage(directory, base, approvals, output):
    choices = TypeAdapter(list[Approval]).validate_json(approvals.read_text())
    if not choices or any(not item.approved for item in choices):
        raise ValueError("Provide only explicitly approved entries")
    if len({(c.site_id, c.feature) for c in choices}) != len(choices):
        raise ValueError("Select one candidate per site and feature")
    index = resources(base)
    with worker(directory) as history:
        for choice in choices:
            await apply(history.db, directory, index, choice)
        output.parent.mkdir(exist_ok=True, parents=True)
        with NamedTemporaryFile("w", dir=output.parent) as temp:
            json.dump(list(index.values()), temp, ensure_ascii=False, indent=2, allow_nan=False)
            temp.write("\n")
            temp.flush()
            os.link(temp.name, output)  # Atomic and refuses to replace an existing release.
    return len(choices)
