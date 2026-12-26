import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.async_api import async_playwright

from ground_crew import eval as benchmark
from ground_crew.agent_runner.shortlist import prompt
from ground_crew.browser_search import direct_url
from ground_crew.eval_scoring import host, report, score
from ground_crew.eval_search import archive


class DiscoveryTests(unittest.TestCase):
    def test_deep_results_and_shared_hosting(self):
        refs = ["https://www.club.cz/path", "http://pg.wz.cz/"]
        urls = ["https://other.wz.cz"] * 10 + ["https://CLUB.cz./", "https://club.cz/rules"]
        result = score(refs, urls, [1, 11, 11])
        self.assertEqual(result["first_rank"], 11)
        self.assertEqual(result["recall_at_10"], 0)
        self.assertEqual(result["recall_all"], 0.5)
        self.assertEqual(result["available_recall"], 1)
        self.assertEqual(result["picked_recall"], 0.5)
        self.assertEqual(result["unjudged_urls"], [urls[0]])
        self.assertEqual(host("file:///etc/hosts"), "")
        self.assertIsNone(score(refs, [], [])["available_recall"])
        for bad in [0, -1, 13, True]:
            with self.assertRaises(ValueError):
                score(refs, urls, [bad])

    def test_ddg_redirect(self):
        self.assertEqual(
            direct_url("https://duckduckgo.com/l/?uddg=https%3A%2F%2Fclub.cz"), "https://club.cz"
        )
        self.assertEqual(direct_url("https://club.cz/?uddg=other"), "https://club.cz/?uddg=other")

    def test_replay_is_deterministic_and_blind(self):
        sites = benchmark.cases()
        for i in benchmark.DEFAULT_IDS:
            case = sites[i]
            hits = archive(case, sites.values())
            self.assertEqual(hits, archive(case, sites.values()))
            data = json.loads(prompt(case, hits))
            self.assertEqual(set(data), {"site", "country", "results"})
            self.assertTrue(all(set(r) == {"index", "title", "url"} for r in data["results"]))
            refs = [r["url"] for r in case["resources"]]
            self.assertEqual(score(refs, [h["url"] for h in hits], [])["recall_all"], 1)


class BrowserTests(unittest.IsolatedAsyncioTestCase):
    async def test_result_extraction(self):
        async with async_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                self.skipTest("Install Playwright Chromium to test browser extraction")
            browser = await pw.chromium.launch()
            try:
                page = await browser.new_page()
                await page.set_content("""
                    <article><a data-testid="result-title-a" href="https://first.cz">Club</a>
                    <div data-result="snippet">Rules</div></article>
                    <div data-n-id="i17"><h3><a data-e-a="heading" href="https://second.cz">
                    School</a></h3><div>second.cz</div><div>Launch fees</div></div>
                """)
                for name, domain, text in [
                    ("duckduckgo", "first.cz", "Rules"),
                    ("seznam", "second.cz", "Launch fees"),
                ]:
                    selector = benchmark.browser_search.ENGINES[name][1]
                    hits = await page.locator(selector).evaluate_all(benchmark.browser_search.EXTRACT)
                    self.assertEqual(len(hits), 1)
                    self.assertEqual(host(hits[0]["url"]), domain)
                    self.assertIn(text, hits[0]["snippet"])
            finally:
                await browser.close()


class PairedTests(unittest.IsolatedAsyncioTestCase):
    @patch.object(benchmark, "load_dotenv")
    @patch.object(benchmark, "select")
    @patch.object(benchmark, "collect")
    async def test_resume_and_failed_pair(self, collect, select, _):
        collect.side_effect = [RuntimeError("HTTP 402"), ([{"url": "https://jevinka.wz.cz"}], 0)]
        select.side_effect = [{"picks": [1], "seconds": 1}, RuntimeError("no response")]
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            args = (Path(tmp), [1, 10], ["duckduckgo"], ["google:a", "google:b"])
            rows = await benchmark.run(*args)
            self.assertEqual(collect.await_count, 1)
            self.assertEqual(select.await_count, 0)
            self.assertIn("0 sites scored across models", report(rows, *args[2:]))
            collect.side_effect = [([], 0), ([{"url": "https://jevinka.wz.cz"}], 0)]
            rows = await benchmark.run(*args)
            self.assertIn("1 sites scored across models", report(rows, *args[2:]))
            self.assertIs(select.await_args_list[0].args[2], select.await_args_list[1].args[2])
            select.side_effect = [{"picks": [], "seconds": 2}]
            rows = await benchmark.run(*args)
            self.assertEqual(collect.await_count, 3)
            self.assertEqual(select.await_count, 3)
            self.assertIn("2 sites scored across models", report(rows, *args[2:]))
            with self.assertRaises(ValueError):
                await benchmark.run(Path(tmp), [10], ["archive"], ["google:a", "google:b"])
