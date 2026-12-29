"""Browser-only search adapters, with one fresh context per query."""

from base64 import urlsafe_b64decode
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright


def direct_url(url):
    parts = urlsplit(url)
    if parts.hostname in ("duckduckgo.com", "www.duckduckgo.com") and parts.path.startswith("/l/"):
        return parse_qs(parts.query).get("uddg", [url])[0]
    if parts.hostname == "www.bing.com" and parts.path == "/ck/a":
        value = parse_qs(parts.query).get("u", [""])[0]
        if value.startswith("a1"):
            try:
                return urlsafe_b64decode(value[2:] + "===").decode()
            except ValueError:
                return ""
        return ""
    if parts.hostname == "www.google.com" and parts.path == "/url":
        return parse_qs(parts.query).get("q", [""])[0]
    return url


ENGINES = {
    "google": ("https://www.google.com/search", "#search a:has(h3)", "#pnnext"),
    "bing": ("https://www.bing.com/search", "#b_results li.b_algo h2 a", "a.sb_pagN"),
    "duckduckgo": ("https://duckduckgo.com/", 'a[data-testid="result-title-a"]', "#more-results"),
    "seznam": (
        "https://search.seznam.cz/",
        'h3 a[data-e-a="heading"]',
        'button[data-e-b-ae="more-results"]',
    ),
}

EXTRACT = """links => links.map(a => {
    const row = a.closest('article, [data-n-id], li.b_algo, div:has(> div > div > span.VuuXrf)') || a.parentElement.parentElement;
    const text = row.innerText;
    if (/^(Reklama|Sponzorováno|Sponsored|Ad)\\s/i.test(text)) return null;
    const snippet = row.querySelector('.b_caption p,.VwiC3b,[data-result="snippet"],[data-testid="result-snippet"]');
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
            hits = []
            for batch in range(5):
                try:
                    await results.first.wait_for(timeout=6500)
                except PlaywrightTimeout:
                    if hits:
                        break
                    text = (await page.locator("body").inner_text()).lower()
                    if any(
                        term in text
                        for term in (
                            "confirm this search",
                            "bots use duckduckgo",
                            "unusual traffic",
                            "verify you are human",
                            "not a robot",
                            "challenge-form",
                        )
                    ):
                        raise PermissionError("Search challenge")
                    if "no results found" in text:
                        return [], 0.0
                    raise
                current = await results.evaluate_all(EXTRACT)
                if engine in ("google", "bing"):
                    hits.extend(current)
                else:
                    hits = current
                more = page.locator(button).last
                if batch == 4 or len(hits) >= 20 or not await more.is_visible():
                    break
                try:
                    count = await results.count()
                    if engine in ("google", "bing"):
                        href = await more.get_attribute("href")
                        if not href or urlsplit(href).netloc not in ("", urlsplit(base).netloc):
                            break
                        previous = page.url
                        await more.click(timeout=5500)
                        await page.wait_for_url(
                            lambda url, previous=previous: url != previous, timeout=6000
                        )
                    else:
                        await more.click(timeout=5000)
                        await results.nth(count).wait_for(timeout=6000)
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
