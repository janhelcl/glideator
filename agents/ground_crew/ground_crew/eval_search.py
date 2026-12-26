"""Reproducible search inputs for the Ground Crew retrieval evaluation."""

import random
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright

from .eval_scoring import host


def archive(case, sites):
    """Mix historical positives into other sites' candidates. Never expose labels."""
    rng = random.Random(case["site_id"])
    hits = [{"title": item["name"], "url": item["url"]} for item in case["resources"]]
    seen = {host(hit["url"]) for hit in hits}
    others = [item for site in sites if site["country"] == case["country"] for item in site["resources"]]
    rng.shuffle(others)
    for item in others:
        if len(hits) >= 20:
            break
        domain = host(item["url"])
        if domain and domain not in seen:
            seen.add(domain)
            hits.append({"title": item["name"], "url": item["url"]})
    rng.shuffle(hits)
    return hits


def direct_url(url):
    parts = urlsplit(url)
    if parts.hostname in ("duckduckgo.com", "www.duckduckgo.com") and parts.path.startswith("/l/"):
        return parse_qs(parts.query).get("uddg", [url])[0]
    return url


ENGINES = {
    "duckduckgo": ("https://duckduckgo.com/", 'a[data-testid="result-title-a"]', "#more-results"),
    "seznam": (
        "https://search.seznam.cz/",
        'h3 a[data-e-a="heading"]',
        'button[data-e-b-ae="more-results"]',
    ),
}

EXTRACT = """links => links.map(a => {
    const row = a.closest('article, [data-n-id]') || a.parentElement.parentElement;
    const text = row.innerText;
    if (/^(Reklama|Sponzorováno|Sponsored|Ad)\\s/i.test(text)) return null;
    const snippet = row.querySelector('[data-result="snippet"],[data-testid="result-snippet"]');
    return {title:a.innerText, url:a.href,
            snippet:(snippet?.innerText || text.split('\\n').slice(2).join(' ')).slice(0,450)};
}).filter(Boolean)"""


async def search(engine, query):
    """Use a fresh browser for each site and stop at challenges."""
    base, selector, button = ENGINES[engine]
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            response = await page.goto(
                base + "?" + urlencode({"q": query}), wait_until="domcontentloaded", timeout=25000
            )
            if not response or response.status in (202, 403, 429):
                raise PermissionError("Search challenge or rate limit")
            if not response.ok:
                raise RuntimeError(f"HTTP {response.status}")
            results = page.locator(selector)
            try:
                await results.first.wait_for(timeout=12000)
            except PlaywrightTimeout:
                text = (await page.locator("body").inner_text()).lower()
                if "no results found" in text:
                    return [], 0.0
                if "confirm this search" in text or "bots use duckduckgo" in text:
                    raise PermissionError("Search challenge")
                raise
            for batch in range(5):
                hits = await results.evaluate_all(EXTRACT)
                more = page.locator(button).last
                if batch == 4 or len(hits) >= 20 or not await more.is_visible():
                    break
                try:
                    count = await results.count()
                    await more.click(timeout=5000)
                    await results.nth(count).wait_for(timeout=10000)
                except PlaywrightTimeout:
                    break
            # Seznam expands the first five results in place, then switches to numbered pages.
            second = page.locator('a[data-e-a="2"][href*="from=10"]').first
            if engine == "seznam" and len(hits) < 20 and await second.is_visible():
                try:
                    await second.click(timeout=5000)
                    await page.wait_for_url("**/*from=10*", timeout=8000)
                    await results.first.wait_for(timeout=8000)
                    hits.extend(await results.evaluate_all(EXTRACT))
                except PlaywrightTimeout:
                    pass  # Keep the first page when page two is unavailable.
            if not hits:
                raise ValueError("No readable result links")
            for hit in hits:
                hit["url"] = direct_url(hit["url"])
            return hits[:20], 0.0
        finally:
            await browser.close()
