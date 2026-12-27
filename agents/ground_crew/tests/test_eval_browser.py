import json
import unittest
from io import StringIO
from unittest.mock import patch

from ground_crew.eval_browser import overlap, run
from ground_crew.agent_runner.agents import BrowserUseBaseAgent


class OverlapTests(unittest.TestCase):
    def test_exact_urls_and_changed_paths_are_distinct(self):
        resources = [{"url": "https://club.test/rules"}, {"url": "https://lift.test/launch"}]
        urls = ["https://www.club.test/", "https://lift.test/launch", "https://school.test", "/bad"]
        result = overlap(resources, {"candidate_websites": [{"url": url} for url in urls]})
        self.assertEqual(result["matches"], ["club.test", "lift.test"])
        self.assertEqual(result["exact_urls"], ["https://lift.test/launch"])
        self.assertEqual(result["different_pages"], ["https://www.club.test/"])
        self.assertEqual(result["other"], ["school.test"])
        self.assertEqual(result["invalid_urls"], ["/bad"])

    def test_no_output_and_invalid_reference(self):
        result = overlap([{"url": "https://club.test/"}, {"url": ""}], None)
        self.assertEqual(result["missing"], ["club.test"])
        self.assertEqual(result["matches"], [])


class BenchmarkTests(unittest.IsolatedAsyncioTestCase):
    async def test_strategy_and_reference_isolation(self):
        site = {"name": "Col", "country": "FR", "resources": [{"url": "https://hidden.test/"}]}
        for strategy in ("control", "ready", "compact"):
            with (
                self.subTest(strategy=strategy),
                patch("ground_crew.eval_browser.cases", return_value={4: site}),
                patch.object(BrowserUseBaseAgent, "run", autospec=True, return_value={}) as browser,
                patch("sys.stdout", new_callable=StringIO),
            ):
                stream = StringIO()
                await run([4], stream, strategy=strategy)
                task = browser.await_args.args[0].task
                self.assertNotIn("hidden.test", task)
                self.assertIn("Col parapente", task)
                self.assertEqual("wait_for_load" in task, strategy == "ready")
                result = json.loads(stream.getvalue())
                self.assertEqual(result["strategy"], strategy)
                self.assertEqual(result["missing"], ["hidden.test"])
