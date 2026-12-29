"""Opt-in Jina Search using the same key lookup as the XContest scraper."""

import os
from pathlib import Path

import httpx


def _key():
    key = os.getenv("JINA_API_KEY", "").strip()
    if not key:
        try:
            key = (Path.home() / ".config/xc-backfill/jina_api_key").read_text().strip()
        except FileNotFoundError:
            pass
    if not key:
        raise PermissionError("Set JINA_API_KEY or configure the XContest Jina key")
    return key


async def search(query: str, country: str):
    """Return ranked snippets and the provider-reported token charge."""
    headers = {
        "Authorization": f"Bearer {_key()}",
        "Accept": "application/json",
        "X-Respond-With": "no-content",
    }
    params = {"q": query, "num": 20}
    if country:
        params["gl"] = country.lower()
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.get("https://s.jina.ai/", headers=headers, params=params)
    except httpx.RequestError as exc:
        raise RuntimeError(f"Jina Search transport failure ({type(exc).__name__})") from None
    if not response.is_success:
        error = PermissionError if response.status_code in (401, 402, 403, 429) else RuntimeError
        raise error(f"Jina Search HTTP {response.status_code}")
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Invalid Jina Search response")  # noqa: TRY004 - malformed provider data
    hits = []
    for item in payload["data"]:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
            raise ValueError("Missing Jina result URL")  # noqa: TRY004 - malformed provider data
        hits.append(
            {
                "url": item["url"],
                "title": str(item.get("title") or ""),
                "snippet": str(item.get("description") or "")[:450],
            }
        )
    tokens = response.headers.get("x-usage-tokens")
    return hits, int(tokens) if tokens and tokens.isdigit() else None
