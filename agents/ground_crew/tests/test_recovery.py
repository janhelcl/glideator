import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

from PIL import Image

from ground_crew import audit_links, eval_recovery, eval_resource_locations, link_history
from ground_crew.agent_runner import identity


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_incomplete_and_resume(self):
        rows = [dict(site_id="1", feature="webcam", index=str(i), candidate="url", extracted_ok=v)
                for i, v in enumerate(["", "True", "False"])]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(eval_recovery, "extract", return_value={"url": "link"}) as extract,
            patch.object(eval_recovery, "check", return_value={"live": True}) as check,
            patch("builtins.print"),
        ):
            for _ in range(2):
                await eval_recovery.recover(rows, Path(tmp))
            extract.assert_awaited_once_with("webcam", "url", limits=eval_recovery.BUDGET)
            check.assert_awaited_once_with(Path(tmp) / "1/2-webcam-judge.json", "link", "webcam")
            sites = {1: {"country": "CZ"}, 2: {"country": "DE"}, 3: {"country": "CZ"}}
            cases = list(eval_resource_locations.cases(Path(tmp), sites))
            self.assertEqual([c[2:] for c in cases], [(sites[1], "original"), (sites[3], "control")])

    async def test_location_uses_capture_and_requires_explicit_target(self):
        judge = identity.ResourceLocationJudge()
        judge.agent = AsyncMock()
        judge.agent.run.return_value.output = identity.Identity(verdict="match")
        buf = BytesIO()
        Image.new("RGB", (240, 360)).save(buf, "JPEG")
        target = dict(name="Emberger Alm", feature="webcam", country="AT")
        page = dict(text="Embergeralm", time="now", status=200)
        self.assertEqual(await judge.decide(page, buf.getvalue(), **target), "match")
        payload, photo = judge.agent.run.await_args.args[0]
        self.assertEqual(json.loads(payload)["feature"], "webcam")
        self.assertEqual(photo.media_type, "image/jpeg")
        page["text"] = "Alm"
        self.assertEqual(await judge.decide(page, buf.getvalue(), **target), "unknown")
        page["text"] = "Emberger Alm"
        judge.agent.run.return_value.output = identity.Identity(verdict="other")
        self.assertEqual(await judge.decide(page, buf.getvalue(), **target), "other")

    async def test_due_only_shared_capture_history_survives_restart(self):
        sites = [dict(site_id=i, webcam_url="same", meteostation_url="same") for i in [1, 2]]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(audit_links, "time") as clock,
            patch.object(link_history, "time", clock),
            patch.object(audit_links, "capture", return_value=({}, b"")) as capture,
            patch.object(audit_links.WebcamJudge, "decide", side_effect=[False, False, True]) as cam,
            patch.object(audit_links.MeteostationJudge, "decide", return_value=True) as meteo,
        ):
            for now, expected in [(0, "retry"), (1, "retry"), (7200, "review_stale"), (93600, "covered")]:
                clock.return_value = now
                history = link_history.LinkHistory(Path(tmp) / "audit.db")
                rows = [r async for r in audit_links.audit(sites, history)]
                history.close()
                self.assertEqual([r["action"] for r in rows], ["covered", expected] * 2)
            self.assertEqual(capture.await_count, 3)
            self.assertEqual(cam.await_count, 3)
            self.assertEqual(meteo.await_count, 2)

    def test_errors_break_negative_sequence(self):
        history = link_history.LinkHistory(":memory:")
        self.addCleanup(history.close)
        with patch.object(link_history, "time", side_effect=[0, 7200, 14400]):
            for result in [False, None, False]:
                self.assertEqual(history.record("url", "webcam", result)["decision"], "retry")
