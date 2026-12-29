import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from ground_crew import eval_direct as direct
from ground_crew.eval_direct_report import rows


class DirectTests(unittest.IsolatedAsyncioTestCase):
    def test_gaps_exclude_initial_and_retry_confirmations(self):
        cases = {(s["site_id"], feature) for s, feature in direct.gaps()}
        self.assertEqual(len(cases), 46)
        self.assertIn((185, "webcam"), cases)
        self.assertNotIn((70, "webcam"), cases)
        with open("outputs/e2e-attempts.csv") as source:
            confirmed = {(int(r["site_id"]), r["feature"]) for r in csv.DictReader(source)
                         if r["review"] == "yes" or r["retry_live"] == "True"}
        self.assertEqual(len(confirmed), 14)
        self.assertFalse(confirmed & cases)

    def test_search_redirects_duplicates_and_non_web_links(self):
        urls = ["https://duckduckgo.com/l/?uddg=https%3A%2F%2Fcam.test",
                "https://cam.test", "file:///tmp", "https://search.seznam.cz/", "http://["]
        self.assertEqual(list(direct.candidates({"structured_output": {"urls": urls}})), ["https://cam.test"])
        self.assertEqual(list(direct.candidates({"error": "TimeoutError"})), [])

    async def test_same_evidence_resume_and_review(self):
        site = dict(site_id=1, name="Test", aliases=[], country="CZ")
        result = dict(is_successful=True, structured_output={"urls": ["https://a.test", "https://b.test"]})
        judge, location = AsyncMock(), AsyncMock()
        judge.decide.side_effect = [False, True]
        location.decide.return_value = "match"
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(direct, "search", return_value=result) as search,
            patch("ground_crew.eval_pipeline.capture", return_value=({"text": "Test", "time": "now"}, b"jpeg")) as grab,
            patch("builtins.print"),
        ):
            folder = Path(tmp) / "1/webcam"
            for _ in range(2):
                await direct.evaluate(folder, site, "webcam", judge, location)
            search.assert_awaited_once_with(site, "webcam", "Test webkamera")
            self.assertEqual(grab.await_count, 2)
            location.decide.assert_awaited_once()
            self.assertEqual(location.decide.await_args.args, judge.decide.await_args.args)
            (folder / "1-full.json").write_text('{"live":false,"seconds":2}')
            (folder / "2-strict.json").write_text('{"verdict":"other","seconds":1}')
            reviews = {"1/webcam/2": dict(url="https://b.test", captured="now", usable="yes")}
            report = list(rows(Path(tmp), [(site, "webcam")], {}, reviews))
            self.assertEqual([r["usable"] for r in report], ["", "yes"])
            self.assertEqual(report[1]["search_s"], "")
            self.assertEqual(report[1]["strict"], "other")
            reviews["1/webcam/2"]["url"] = "https://wrong.test"
            with self.assertRaises(ValueError):
                list(rows(Path(tmp), [(site, "webcam")], {}, reviews))
