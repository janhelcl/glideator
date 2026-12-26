"""Collect ranked browser results and combine evidence from multiple searches."""

import asyncio
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from playwright.async_api import Error as BrowserError

from . import jina
from .browser_search import ENGINES, search
from .queries import queries


def host(url):
    try:
        parts = urlsplit(url)
        if (
            parts.scheme in ("http", "https")
            and parts.hostname
            and not parts.username
            and not re.search(r"[\s*?\\]", parts.hostname)
        ):
            return parts.hostname.lower().rstrip(".").removeprefix("www.")
    except ValueError:
        pass
    return ""


def related(query, hits):
    """Reject an entire result page only if it echoes none of the query terms."""

    def normalize(text):
        return "".join(
            c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
        )

    terms = [t for t in re.findall(r"\w+", normalize(query)) if len(t) >= 3]
    text = normalize(
        " ".join(unquote(hit["url"]) + " " + hit["title"] + " " + hit.get("snippet", "") for hit in hits)
    )
    return not terms or any(
        t in text if len(t) >= 4 else re.search(rf"\b{re.escape(t)}\b", text) for t in terms
    )


def merge_hits(attempts):
    """Reward hosts found independently. Keep deep links and their original ranks."""
    by_host = {}
    for attempt in attempts:
        hits = attempt.get("hits", [])
        if hits and not related(attempt["query"], hits):
            attempt["excluded"] = "No query terms found"
            continue
        for rank, hit in enumerate(hits, 1):
            domain = host(hit["url"])
            if not domain:
                continue
            entry = by_host.setdefault(domain, {"pages": {}, "matches": []})
            entry["pages"].setdefault(hit["url"], hit)
            entry["matches"].append(
                {"engine": attempt["engine"], "query": attempt["query"], "rank": rank, "url": hit["url"]}
            )

    def priority(entry):
        matches = entry["matches"]
        return (
            -len({m["query"] for m in matches}),
            -len({m["engine"] for m in matches}),
            min(m["rank"] for m in matches),
        )

    merged = []
    for entry in sorted(by_host.values(), key=priority):
        pages = list(entry["pages"].values())
        merged.append({**pages[0], "alternatives": pages[1:], "matches": entry["matches"]})
    return merged


def require_results(data):
    """Distinguish a confirmed empty search from a failed discovery run."""
    if not data["hits"] and any("error" in a or "excluded" in a for a in data["attempts"]):
        raise RuntimeError("Search incomplete and no usable results returned")
    return data["hits"]


class Discovery:
    def __init__(self, engines=None):
        selected = ("jina-pair",) if engines is None else tuple(engines)
        self.jina_count = 2 if "jina-pair" in selected else 1
        self.engines = tuple(dict.fromkeys("jina" if e == "jina-pair" else e for e in selected))
        if not self.engines or set(self.engines) - ENGINES.keys() - {"jina"}:
            raise ValueError(f"Choose at least one of {', '.join(ENGINES)}, jina, jina-pair")
        self.blocked = {}

    async def _search_engine(self, engine, terms, country):
        attempts = []
        if engine == "jina":
            terms = terms[: self.jina_count]
        for term in terms:
            attempt = {"engine": engine, "query": term}
            attempts.append(attempt)
            if engine in self.blocked:
                attempt["error"] = "Skipped after " + self.blocked[engine]
                continue
            try:
                if engine == "jina":
                    hits, attempt["search_tokens"] = await jina.search(term, country)
                else:
                    hits, _ = await search(engine, term)
                if hits and not any(host(hit["url"]) for hit in hits):
                    raise ValueError("No direct website URLs")
                attempt["hits"] = hits
            except (BrowserError, OSError, ValueError, RuntimeError) as exc:
                attempt["error"] = type(exc).__name__
                if isinstance(exc, PermissionError) or (len(attempts) >= 2 and "error" in attempts[-2]):
                    self.blocked[engine] = attempt["error"]
        return attempts

    async def discover(self, case):
        terms = queries(case["name"], case["country"], case.get("aliases"))
        batches = await asyncio.gather(
            *(self._search_engine(e, terms, case["country"]) for e in self.engines)
        )
        attempts = [a for batch in batches for a in batch]
        return {"attempts": attempts, "hits": merge_hits(attempts)}
