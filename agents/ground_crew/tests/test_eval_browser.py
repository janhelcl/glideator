import json
import unittest
from io import StringIO
from unittest.mock import AsyncMock, patch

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

    async def test_native_budgets_are_passed_to_browser_use(self):
        site = {"name": "Col", "country": "FR", "resources": []}
        with (
            patch("ground_crew.eval_browser.cases", return_value={4: site}),
            patch("ground_crew.agent_runner.agents.Agent") as factory,
            patch("sys.stdout", new_callable=StringIO),
        ):
            factory.return_value.run = AsyncMock(side_effect=TimeoutError)
            stream = StringIO()
            await run([4], stream, strategy="all", max_steps=10, timeout=120)
            rows = [json.loads(line) for line in stream.getvalue().splitlines()]
            self.assertEqual(len(rows), 3)
            self.assertEqual(factory.call_count, 3)
            for call, row in zip(factory.return_value.run.await_args_list, rows, strict=True):
                self.assertEqual(call.kwargs, {"max_steps": 10, "timeout": 120})
                self.assertEqual(row["limits"], call.kwargs)
                self.assertFalse(row["is_successful"])
                self.assertEqual(row["error"], "TimeoutError")

    def test_six_sites_balance_all_orders(self):
        from itertools import permutations
        from ground_crew.eval_browser import schedule

        order = list(schedule(range(6), "all"))
        groups = [tuple(name for site, name in order if site == i) for i in range(6)]
        self.assertCountEqual(groups, permutations(["control", "compact", "ready"]))
        self.assertEqual(list(schedule([1, 2], "ready")), [(1, "ready"), (2, "ready")])


class ReviewTests(unittest.TestCase):
    def test_review_once_score_per_run(self):
        from ground_crew.eval_browser_report import read_labels, review_sheet, scored

        urls = ["https://club.test/a", "https://club.test/b", "https://other.test/"]
        output = {"candidate_websites": [{"url": url} for url in urls]}
        row = dict(site_id=3, strategy="ready", structured_output=output, is_successful=True,
                   seconds=23, **overlap([], output))
        stream = StringIO()
        review_sheet([row, row], stream)
        self.assertEqual(len(stream.getvalue().splitlines()), 4)
        filled = stream.getvalue().replace(",,", ",yes,", 2).replace(",,", ",unknown,")
        labels = read_labels(StringIO(filled))
        report = scored(row, labels)
        self.assertEqual(report["useful_hosts"], 1)
        self.assertEqual(report["useful_new_hosts"], 1)
        self.assertEqual(report["unknown"], 1)
        self.assertEqual(report["returned"], 3)
        with self.assertRaises(ValueError):
            read_labels(StringIO(stream.getvalue()))
        with self.assertRaises(KeyError):
            scored(row, {})

    def test_failed_attempt_is_not_dropped(self):
        from ground_crew.eval_browser_report import scored

        row = dict(site_id=2, strategy="control", is_successful=False, seconds=100,
                   error="TimeoutError", **overlap([{"url": "https://club.test/"}], None))
        result = scored(row, {})
        self.assertEqual(result["reference_hosts"], 1)
        self.assertEqual(result["useful_hosts"], 0)
        self.assertIsNone(result["tokens"])
