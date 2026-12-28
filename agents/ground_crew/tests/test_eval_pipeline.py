import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from ground_crew import eval_pipeline as pipeline
from ground_crew.validation import ValidationResult, ValidationStatus


def candidate(i, flag=False):
    return {"url": f"https://club{i}.test/", "evidence": {"webcams": flag, "meteostation": False}}


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_validation_identity_and_ranked_fallback(self):
        site = {"name": "Col", "country": "FR", "aliases": ["Pic"]}
        discovery = {"structured_output": {"candidate_websites": [
            candidate(0), candidate(1), candidate(2), candidate(3, True), candidate(4),
        ]}}
        validator = AsyncMock()
        validator.validate_url.side_effect = [
            ValidationResult(ValidationStatus.TIMEOUT), ValidationResult(ValidationStatus.REDIRECTED),
            *[ValidationResult(ValidationStatus.OK) for _ in range(3)],
        ]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pipeline, "inspect", side_effect=[
                {"verdict": verdict} for verdict in ["other", "match", "match", "match"]
            ]) as inspect,
            patch.object(pipeline, "extract", side_effect=[
                {"url": "https://cam.test"}, {"url": "https://cam2.test"}, TimeoutError(), {"url": ""},
            ]) as extract,
            patch.object(pipeline, "check", side_effect=[{"live": False}, {"live": True}]),
            patch("builtins.print"),
        ):
            folder = Path(tmp)
            for _ in range(2):
                await pipeline.evaluate_site(folder, site, discovery, validator, None)
            self.assertEqual(validator.validate_url.await_count, 5)
            self.assertEqual(inspect.await_count, 4)
            self.assertEqual(inspect.await_args.args[2], site)
            self.assertEqual([c.args for c in extract.await_args_list], [
                ("webcam", candidate(3)["url"]), ("webcam", candidate(2)["url"]),
                ("meteostation", candidate(2)["url"]), ("meteostation", candidate(3)["url"]),
            ])
            self.assertEqual(json.loads((folder / "2-meteostation.json").read_text())["error"], "TimeoutError")
            with self.assertRaises(ValueError):
                await pipeline.evaluate_site(folder, site, {}, validator, None)

    async def test_early_stop_is_per_feature(self):
        site = {"name": "Col", "country": "FR", "aliases": []}
        discovery = {"structured_output": {"candidate_websites": [candidate(0), candidate(1)]}}
        validator = AsyncMock()
        validator.validate_url.return_value = ValidationResult(ValidationStatus.OK)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pipeline, "inspect", return_value={"verdict": "match"}),
            patch.object(pipeline, "extract", return_value={"url": "https://cam.test"}) as extract,
            patch.object(pipeline, "check", return_value={"live": True}),
            patch("builtins.print"),
        ):
            await pipeline.evaluate_site(Path(tmp), site, discovery, validator, None)
            self.assertEqual([call.args[0] for call in extract.await_args_list], ["webcam", "meteostation"])

    def test_require_complete_balanced_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.jsonl"
            row = {"site_id": 1, "strategy": "control", "limits": pipeline.LIMITS}
            path.write_text(json.dumps(row))
            self.assertEqual(pipeline.select_runs({1: {}}, [path]), {1: row})
            with self.assertRaises(ValueError):
                pipeline.select_runs({1: {}}, [path, path])
            with self.assertRaises(ValueError):
                pipeline.select_runs({1: {}, 2: {}}, [path])

    def test_scoring_includes_failed_sites_and_separates_saved_from_new(self):
        from ground_crew.eval_pipeline_report import summarize

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            site = {"site_id": 1, "name": "Col", "country": "FR"}
            with self.assertRaises(ValueError):
                summarize(folder, site, {})
            (folder / "complete").touch()
            def store(key, **data):
                (folder / f"{key}.json").write_text(json.dumps(dict(seconds=10, **data)))

            store("discovery", is_successful=False)
            summary, details = summarize(folder, site, {})
            self.assertEqual(summary["total_s"], 10)
            self.assertEqual(details, [])
            store("discovery", is_successful=True, structured_output={"candidate_websites": [candidate(0)]})
            store("0-validate", status="redirected")
            store("0-identity", verdict="match")
            store("0-webcam", is_successful=True, url="https://cam.test")
            store("0-webcam-judge", live=True)
            store("0-meteostation", error="TimeoutError")
            summary, details = summarize(folder, site, {"webcam_urls": ["https://old.test"]})
            self.assertEqual(summary["webcam_accepted"], "https://cam.test")
            self.assertEqual(summary["meteostation_accepted"], "")
            self.assertEqual(summary["total_s"], 60)
            self.assertFalse(details[0]["saved_url"])
            self.assertEqual(details[1]["extracted_ok"], "TimeoutError")

    async def test_retry_does_not_replace_original_or_change_baseline_time(self):
        from ground_crew.eval_pipeline_report import summarize

        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            folder = Path(tmp) / "1"
            folder.mkdir()
            (folder / "complete").touch()
            site = {"site_id": 1, "name": "Col", "country": "FR"}
            (folder / "discovery.json").write_text(json.dumps({
                "seconds": 2, "is_successful": True, "structured_output": {"candidate_websites": [candidate(0)]}
            }))
            for feature, live in [("webcam", True), ("meteostation", False)]:
                (folder / f"0-{feature}.json").write_text(json.dumps({"url": "https://club.test", "seconds": 2}))
                (folder / f"0-{feature}-judge.json").write_text(json.dumps({
                    "inputs": {"url": "https://club.test"}, "live": live, "seconds": 1,
                }))
            with patch.object(pipeline, "check", return_value={"live": True}) as check:
                await pipeline.retry_links(Path(tmp))
                await pipeline.retry_links(Path(tmp))
            check.assert_awaited_once()
            summary, details = summarize(folder, site, {}, {"1/0-webcam": "no", "1/0-meteostation": "no"})
            self.assertEqual(summary["total_s"], 8)
            self.assertEqual(summary["webcam_accepted"], "https://club.test")
            self.assertEqual(summary["webcam_confirmed"], "")
            self.assertEqual(summary["meteostation_accepted"], "")
            self.assertFalse(details[1]["live"])
            self.assertTrue(details[1]["retry_live"])
