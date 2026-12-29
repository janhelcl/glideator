import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from ground_crew import eval_judges


class ReplayTests(unittest.IsolatedAsyncioTestCase):
    async def test_clock_pair_uses_identical_evidence_and_no_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            url = "https://example.org/cam"
            original = {"url": url, "time": "2026-12-31T23:59+01:00", "status": 200}
            (folder / "0.json").write_text(json.dumps(original))
            (folder / "0.jpg").write_bytes(b"jpeg")
            (folder / "labels.json").write_text(json.dumps({"0": {"url": url, "webcam": True}}))
            judge = AsyncMock()
            judge.decide.side_effect = [True, False]
            with patch.dict(eval_judges.JUDGES, webcam=lambda: judge), patch("builtins.print"):
                rows = await eval_judges.evaluate(folder, ["webcam"], ["0"])
            self.assertEqual([r["actual"] for r in rows], [True, False])
            self.assertEqual([r["expected"] for r in rows], [True, False])
            first, second = judge.decide.await_args_list
            self.assertEqual(first.args, (original, b"jpeg"))
            self.assertEqual(second.args, (dict(original, time="2027-01-01T23:59+01:00"), b"jpeg"))
            self.assertEqual(json.loads((folder / "0.json").read_text()), original)

    async def test_interrupted_capture_keeps_successes_and_failed_timings(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "batch"
            outcomes = [({"url": "first"}, b"jpeg"), TimeoutError(), asyncio.CancelledError()]
            with patch.object(eval_judges, "capture", side_effect=outcomes), patch("builtins.print"):
                with self.assertRaises(asyncio.CancelledError):
                    await eval_judges.collect(folder, ["first", "failed", "interrupted"])
            labels = json.loads((folder / "labels.json").read_text())
            self.assertEqual(list(labels), ["0", "1"])
            self.assertEqual(eval_judges.read_capture(folder, "0", labels["0"]), outcomes[0])
            self.assertEqual(labels["1"]["error"], "TimeoutError")
            self.assertGreaterEqual(labels["1"]["seconds"], 0)
