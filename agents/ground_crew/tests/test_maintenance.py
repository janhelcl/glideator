import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ground_crew import audit_links, link_history, maintenance
from ground_crew.agent_runner import geography, judges


def site(key=1, **overrides):
    data = dict(site_id=key, name="Test", country="CZ", aliases=[], spots=[],
                webcam_urls=[], meteostation_urls=[])
    return {**data, **overrides}


class MaintenanceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.clock = self.enterContext(patch.object(maintenance, "time", return_value=1000))
        for module in (audit_links, link_history):
            self.enterContext(patch.object(module, "time", self.clock))
        self.search = self.enterContext(patch.object(maintenance, "search", return_value={
            "steps": 2, "is_successful": True, "structured_output": {"urls": []},
        }))
        self.capture = self.enterContext(patch.object(audit_links, "capture", return_value=({}, b"")))
        self.enterContext(patch.object(maintenance, "check_destination"))
        self.locate = self.enterContext(patch.object(audit_links, "locate", return_value={"location": "match"}))
        self.cam = self.enterContext(patch.object(judges.WebcamJudge, "decide", return_value=True))
        self.station = self.enterContext(patch.object(judges.MeteostationJudge, "decide", return_value=True))

    async def run_pass(self, sites, limit=1):
        return [r async for r in maintenance.maintain(sites, self.directory, limit)]

    async def test_shared_live_link_checked_per_launch_and_resumed(self):
        sites = [site(i, name=name, webcam_urls=["shared"], meteostation_urls=["station"])
                 for i, name in enumerate(["Planfait", "Forclaz"], 1)]
        self.locate.side_effect = lambda page, image, feature, target, spots: dict(
            location="other" if feature == "webcam" and target["name"] == "Forclaz" else "match"
        )
        with patch.object(maintenance, "verify", return_value={"live": False}):
            rows = await self.run_pass(sites)
        self.assertEqual(rows[1]["action"], "covered")
        self.assertEqual(rows[3]["checks"], {"shared": True})
        folder = self.directory / rows[3]["locations"]["shared"]["evidence"]
        self.assertEqual(json.loads((folder / "capture.page").read_text()), {})
        self.assertTrue((folder / "capture.jpg").exists())
        self.assertNotIn("evidence", rows[1]["locations"]["shared"])
        self.assertEqual(rows[3]["locations"]["shared"]["location"], "other")
        self.assertEqual(rows[-1]["reason"], "discover_mismatch")
        self.assertEqual(rows[-1]["site_id"], 2)
        self.assertEqual((await self.run_pass(sites))[-1]["due"], 0)
        self.cam.assert_awaited_once()
        self.assertEqual(self.capture.await_count, 2)
        self.assertEqual(self.locate.await_count, 4)
        sites[1]["name"] = "Planfait"
        rows = await self.run_pass(sites)
        self.assertEqual(rows[3]["action"], "covered")
        self.assertEqual(self.locate.await_count, 6)
        self.assertEqual(self.capture.await_count, 2)
        with maintenance.worker(self.directory) as history:
            self.assertEqual(history.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)

    async def test_location_retry_reuses_evidence_without_changing_liveness(self):
        data = [site(webcam_urls=["cam"], meteostation_urls=["station"])]
        self.locate.side_effect = [{"location": "match"}, TimeoutError(), {"location": "review"}]
        with self.assertLogs(level="ERROR"):
            rows = await self.run_pass(data)
        self.assertEqual(rows[1]["action"], "retry")
        self.assertTrue(rows[1]["checks"]["cam"])
        self.assertEqual(rows[1]["next_check_epoch"], 8200)
        self.assertEqual((await self.run_pass(data))[1]["action"], "retry")
        self.clock.return_value = 8200
        self.assertEqual((await self.run_pass(data))[1]["action"], "review_location")
        self.assertEqual(self.capture.await_count, 2)
        self.assertEqual(self.locate.await_count, 3)
        self.search.assert_not_awaited()

    async def test_directory_wrong_place_queues_but_coordinate_conflict_does_not(self):
        sites = [site(i, webcam_urls=["shared"]) for i in [1, 2, 3]]
        self.locate.side_effect = [
            dict(location="review", baseline="other", reason="directory"),
            dict(location="review", baseline="other", reason="near_conflict"),
            dict(location="review", baseline="match", reason="directory"),
        ]
        rows = await self.run_pass(sites, 0)
        self.assertEqual([r["action"] for r in rows if r.get("feature") == "webcam"],
                         ["discover_mismatch", "review_location", "review_location"])
        self.assertEqual(rows[1]["locations"]["shared"]["location"], "review")
        self.capture.assert_awaited_once()

    async def test_migration_and_mixed_location_results(self):
        data = [site(webcam_urls=["a", "b"], meteostation_urls=["station"])]
        with maintenance.worker(self.directory) as history:
            history.record("a", "webcam", True)
            history.record("b", "webcam", True)
            history.record("station", "meteostation", True)
        self.locate.side_effect = [{"location": "match"}, {"location": "other"}, {"location": "match"}]
        rows = await self.run_pass(data)
        self.assertEqual(rows[1]["action"], "covered")
        self.assertEqual((await self.run_pass(data))[1]["action"], "covered")
        self.assertEqual(self.capture.await_count, 3)
        self.search.assert_not_awaited()

    async def test_stale_requires_two_due_negatives_before_search(self):
        data = [site(webcam_urls=["shared"], meteostation_urls=["shared"])]
        self.cam.return_value = False
        for now in (1000, 8199):
            self.clock.return_value = now
            rows = await self.run_pass(data)
            self.assertEqual(rows[1]["action"], "retry")
            self.assertEqual(rows[-1]["due"], 0)
        self.clock.return_value = 8200
        rows = await self.run_pass(data)
        self.assertEqual(rows[-1]["reason"], "review_stale")
        self.assertEqual(rows[-1]["outcome"], "no_live_result")
        self.assertEqual(self.capture.await_count, 2)
        self.assertEqual(self.station.await_count, 1)
        self.cam.return_value = True
        self.clock.return_value += link_history.RECHECK
        self.assertEqual((await self.run_pass(data))[-1]["due"], 0)
        self.search.assert_awaited_once()

    async def test_capture_error_is_not_staleness(self):
        data = [site(webcam_urls=["u"], meteostation_urls=["u"])]
        self.capture.side_effect = TimeoutError()
        with self.assertLogs(level="ERROR"):
            for _ in range(2):
                rows = await self.run_pass(data)
                self.assertEqual([r["action"] for r in rows[:-1]], ["retry", "retry"])
                self.clock.return_value += link_history.RETRY
        self.search.assert_not_awaited()

    async def test_queue_limits_scope_and_search_failure_backoff(self):
        self.search.side_effect = TimeoutError()
        self.assertEqual((await self.run_pass([site(), site(2)], 0))[-1]["due"], 4)
        self.search.assert_not_awaited()
        rows = await self.run_pass([site(2)])
        self.assertEqual(rows[-1]["site_id"], 2)
        self.assertEqual(rows[-1]["feature"], "meteostation")
        self.assertEqual(rows[-1]["outcome"], "error")
        self.assertEqual((await self.run_pass([site(2)]))[-1]["feature"], "webcam")
        self.assertEqual((await self.run_pass([site(2)]))[-1]["due"], 0)
        self.clock.return_value += link_history.RETRY
        self.assertEqual((await self.run_pass([site(2)], 0))[-1]["due"], 2)

    async def test_live_candidate_saved_for_review_without_promoting(self):
        self.search.return_value["structured_output"]["urls"] = ["https://a.test", "https://a.test"]
        page = dict(time="now", final_url="https://a.test", text="Test")
        data = [site(webcam_urls=["ok"])]
        with (
            patch.object(maintenance, "capture", return_value=(page, b"photo")) as grab,
            patch.object(geography.ResourceLocationJudge, "decide", return_value="match"),
            patch.object(geography.PositionJudge, "decide", return_value={"subject": "instrument"}),
        ):
            result = (await self.run_pass(data))[-1]
        grab.assert_awaited_once()
        self.assertEqual(set(self.search.await_args.args[0]), {"name", "country", "aliases"})
        self.assertEqual(result["outcome"], "review")
        self.assertEqual(result["candidates"][0]["location"], "match")
        folder = self.directory / "searches" / result["id"]
        self.assertEqual((folder / "1.jpg").read_bytes(), b"photo")
        self.assertEqual(json.loads((folder / "report.json").read_text())["reason"], "discover_missing")
        rows = await self.run_pass(data)
        self.assertEqual(rows[0]["action"], "discover_missing")
        self.assertEqual(rows[-1]["due"], 0)
        self.search.assert_awaited_once()

    async def test_worker_lock_and_incomplete_input(self):
        with maintenance.worker(self.directory):
            with self.assertRaises(RuntimeError):
                await self.run_pass([site()])
        for bad in ([], [site(), site()], [{"site_id": 1}]):
            with self.assertRaises(ValueError):
                await self.run_pass(bad)

    async def test_stale_prioritized_and_changed_links_clear_old_state(self):
        missing = site(1)
        old = site(2, webcam_urls=["stale"], meteostation_urls=["station"])
        self.cam.return_value = False
        await self.run_pass([old, missing], 0)
        self.clock.return_value += link_history.RETRY
        with patch.object(maintenance, "verify", return_value={"live": False}):
            result = (await self.run_pass([old, missing]))[-1]
        self.assertEqual((result["site_id"], result["reason"]), (2, "review_stale"))
        self.cam.return_value = True
        updated = dict(old, webcam_urls=["replacement"])
        result = await self.run_pass([updated], 0)
        self.assertEqual(result[-1]["due"], 0)
        with maintenance.worker(self.directory) as history:
            self.assertFalse(history.db.execute("SELECT * FROM jobs WHERE site_id=2").fetchall())
            self.assertEqual(history.db.execute("SELECT count(*) FROM searches").fetchone()[0], 1)

    async def test_candidate_errors_are_not_negative_results(self):
        self.search.return_value["structured_output"]["urls"] = ["https://a.test"]
        with patch.object(maintenance, "capture", side_effect=TimeoutError()):
            report = (await self.run_pass([site()]))[-1]
        self.assertEqual(report["outcome"], "error")
        self.assertEqual(report["candidates"][0]["error"], "TimeoutError")
        self.assertEqual(report["next_search_epoch"], self.clock.return_value + link_history.RETRY)


    async def test_empty_search_verifies_one_other_feature_without_leaking_links(self):
        data = [site(webcam_urls=["https://club.test", "https://second.test"])]
        with patch.object(maintenance, "verify", return_value={"live": True, "location": "match"}) as verify:
            result = (await self.run_pass(data))[-1]
        verify.assert_awaited_once()
        self.assertEqual(verify.await_args.args[2:4], ("https://club.test", "meteostation"))
        self.assertEqual(result["candidates"][0]["source"], "other_feature")
        self.assertNotIn("club.test", str(self.search.await_args))
        self.assertEqual(result["outcome"], "review")


class DestinationTests(unittest.IsolatedAsyncioTestCase):
    async def test_preflight_rejects_nonpublic_or_ambiguous_destinations(self):
        for url in ("http://127.0.0.1", "http://[::1]", "https://user@domain.test", "file:///tmp/x"):
            with self.assertRaises(ValueError):
                await maintenance.check_destination(url)


class MaintenanceCommandTests(unittest.TestCase):
    def test_snapshot_includes_sites_without_runs_and_audit_only_is_default(self):
        import os

        import pandas as pd
        from typer.testing import CliRunner

        from ground_crew import cli

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {}, clear=False),
            patch.object(cli, "get_engine", return_value=None),
            patch.object(maintenance, "get_sites", return_value=pd.DataFrame([site()])),
            patch.object(maintenance, "load_spots", return_value={1: []}),
            patch.object(maintenance, "fetch_site_resources", return_value=site()),
            patch.object(maintenance, "search") as search,
        ):
            runner = CliRunner()
            snapshot = Path(tmp) / "sites.json"
            events = Path(tmp) / "events.jsonl"
            result = runner.invoke(cli.app, ["resource-snapshot", str(snapshot)])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(json.loads(snapshot.read_text()), [site()])
            args = ["maintain", str(snapshot), "--state", tmp, "--events", str(events)]
            result = runner.invoke(cli.app, args)
            self.assertEqual(result.exit_code, 0, result.output)
            queue = json.loads(events.read_text().splitlines()[-1])
            self.assertEqual(queue, {"event": "queue", "due": 2, "selected": 0})
            os.environ["DB_PASSWORD"] = "test"
            self.assertNotEqual(runner.invoke(cli.app, args + ["--discover", "1"]).exit_code, 0)
            search.assert_not_awaited()
