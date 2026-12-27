import os
import unittest
from datetime import datetime
from io import BytesIO
from unittest.mock import AsyncMock, patch

from PIL import Image
from typer.testing import CliRunner

from ground_crew import cli
from ground_crew.eval_browser_prompts import STRATEGIES
from ground_crew.agent_runner import CandidateRetrievalAgent, agents, judges


class BrowserSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_search_uses_local_qwen_and_preserves_replay(self):
        with patch.object(agents.BrowserUseBaseAgent, "run", new_callable=AsyncMock) as run:
            agent = CandidateRetrievalAgent()
            agent.set_task("Brauneck (DE)")
            self.assertIs(await agent.run(), run.return_value)
            self.assertEqual(agent.trace["engine"], "browser")
            self.assertEqual(agent.llm.model, os.getenv("GROUND_CREW_QWEN_MODEL", "qwen4-35b-a3b-local"))
            replay = await agent.run(search={"hits": [], "attempts": [{"hits": []}]})
            self.assertEqual(replay["structured_output"]["candidate_websites"], [])
            run.assert_awaited_once()

    async def test_search_query_is_one_encoded_parameter(self):
        with patch.object(agents.BrowserUseBaseAgent, "run", new_callable=AsyncMock):
            agent = CandidateRetrievalAgent("qwen")
            agent.browser_prompt = STRATEGIES["ready"]
            agent.set_task("Peña & Norte (ES)")
            await agent.run()
            self.assertIn("https://duckduckgo.com/?q=Pe%C3%B1a+%26+Norte+parapente", agent.task)
            self.assertEqual(agent.trace["query"], "Peña & Norte parapente")

    async def test_integrated_search_skips_shortlisting(self):
        with (
            patch.object(agents, "Discovery") as discovery,
            patch.object(agents, "select") as select,
            patch.object(agents.BrowserUseBaseAgent, "run", new_callable=AsyncMock) as run,
        ):
            agent = CandidateRetrievalAgent("qwen", engines=["browser"])
            agent.set_task("Marsbach (AT)")
            self.assertIs(await agent.run(), run.return_value)
            self.assertIn("Marsbach Gleitschirm", agent.task)
            self.assertTrue(agent.headed)
            self.assertEqual(agent.browser_options(), {"block_ip_addresses": True})
            with self.assertRaises(ValueError):
                await agent.run(search={})
            discovery.assert_not_called()
            select.assert_not_called()

    async def test_capture_once_and_pass_only_evidence(self):
        for factory in (judges.WebcamJudge, judges.MeteostationJudge):
            with patch.object(judges, "capture") as capture:
                buf = BytesIO()
                Image.new("RGB", (20, 20)).save(buf, "JPEG")
                capture.return_value = ({"status": 200, "text": "click here"}, buf.getvalue())
                judge = factory()
                judge.agent = AsyncMock()
                judge.agent.run.return_value.output.live = False
                self.assertFalse(await judge.run("https://example.org"))
                capture.assert_awaited_once_with("https://example.org")
                judge.agent.run.assert_awaited_once()
                evidence, preview = judge.agent.run.await_args.args[0]
                self.assertIn("click here", evidence)
                self.assertEqual(preview.media_type, "image/jpeg")
                self.assertFalse(await judge.decide({"status": 410}, b""))
                judge.agent.run.assert_awaited_once()

    def test_judges_reject_text_only_configuration(self):
        with patch.dict(os.environ, GROUND_CREW_QWEN_VISION="false"):
            for factory in (judges.WebcamJudge, judges.MeteostationJudge):
                with self.assertRaisesRegex(ValueError, "require vision"):
                    factory()

    async def test_preview_keeps_aspect_ratio(self):
        judge = judges.MeteostationJudge()
        judge.agent = AsyncMock()
        judge.agent.run.return_value.output.live = True
        original = BytesIO()
        Image.new("RGB", (1200, 1800)).save(original, "JPEG")
        result = await judge.decide({"status": 200}, original.getvalue())
        self.assertTrue(result)
        _, preview = judge.agent.run.await_args.args[0]
        with Image.open(BytesIO(preview.data)) as image:
            self.assertEqual(image.size, (480, 720))

    async def test_direct_image_preserves_pixels_inside_browser_margins(self):
        judge = judges.WebcamJudge()
        judge.agent = AsyncMock()
        original = BytesIO()
        frame = Image.new("RGB", (1200, 1800))
        frame.paste("white", (280, 660, 920, 1140))
        frame.save(original, "PNG")
        await judge.decide({"status": 200, "text": ""}, original.getvalue())
        _, preview = judge.agent.run.await_args.args[0]
        with Image.open(BytesIO(preview.data)) as image:
            self.assertEqual(image.size, (640, 480))

    async def test_only_webcam_gets_detail_from_same_screenshot(self):
        image = BytesIO()
        Image.new("RGB", (1200, 1800)).save(image, "JPEG")
        snapshot = {"status": 200, "text": "club", "camera_box": [10, 10, 370, 210]}
        for cls in (judges.MeteostationJudge, judges.WebcamJudge):
            judge = cls()
            judge.agent = AsyncMock()
            await judge.decide(snapshot, image.getvalue())
            parts = judge.agent.run.await_args.args[0]
            self.assertNotIn("camera_box", parts[0])
            self.assertIn("camera_box", snapshot)
            if cls is judges.WebcamJudge:
                self.assertEqual(len(parts), 4)
                with Image.open(BytesIO(parts[-1].data)) as detail:
                    self.assertEqual(detail.size, (360, 200))
            else:
                self.assertEqual(len(parts), 2)

    def test_explicit_overlay_time_can_veto_live(self):
        capture = datetime.fromisoformat("2026-12-27T18:00+01:00")
        for timestamp, expected in [
            ("2026-12-26T18:00", False),
            ("2026-12-27T16:00", True),
            ("2026-12-27T15:59", False),
            ("2026-12-27T17:00:20Z", True),
            ("2026-12-27T19:00", False),
            (None, True),
        ]:
            decision = judges.WebcamVerdict(live=True, frame_time=timestamp)
            self.assertEqual(decision.current_at(capture), expected)
        self.assertFalse(judges.WebcamVerdict(live=False, frame_time=capture).current_at(capture))

    async def test_non_web_url_rejected(self):
        with self.assertRaises(ValueError):
            await judges.capture("file:///etc/hosts")


class JudgeCommandTests(unittest.TestCase):
    def test_binary_output(self):
        for cls, feature, live in (
            (judges.WebcamJudge, "webcam", True),
            (judges.MeteostationJudge, "meteostation", False),
        ):
            with patch.object(cls, "run", return_value=live):
                result = CliRunner().invoke(cli.app, ["judge", feature, "https://example.org"])
                self.assertEqual(result.exit_code, 0)
                self.assertEqual(result.stdout.strip(), "yes" if live else "no")


@unittest.skipUnless(os.getenv("GROUND_CREW_BROWSER_TEST"), "requires Playwright Chromium")
class NavigationTests(unittest.IsolatedAsyncioTestCase):
    async def test_embeds_allowed_but_no_second_document(self):
        import asyncio

        seen = []

        async def serve(reader, writer):
            request = await reader.readuntil(b"\r\n\r\n")
            path = request.split()[1]
            seen.append(path)
            body = {
                b"/": b"""<iframe src="/station"></iframe><a href="/other">Webcam</a>
                <img alt="webcam" src="/cam.svg" width="360" height="200" style="position:absolute;left:10px;top:10px">
                <script>window.onload = () => location.href = '/other'</script>""",
                b"/station": b"Wind 12 km/h",
            }.get(path, b"")
            media = b"text/html"
            if path == b"/cam.svg":
                await asyncio.sleep(3.6)  # still pending after the initial render delay
                media = b"image/svg+xml"
                body = b'<svg xmlns="http://www.w3.org/2000/svg" width="360" height="200"><rect width="360" height="200"/></svg>'
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: " + media + b"\r\nConnection: close\r\n\r\n" + body)
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            snapshot, jpeg = await judges.capture(f"http://127.0.0.1:{port}/", headed=False)
        with Image.open(BytesIO(jpeg)) as image:
            self.assertLess(max(image.getpixel((180, 110))), 10)
        self.assertNotIn(b"/other", seen)
        self.assertIn("Wind 12 km/h", snapshot["text"])
        self.assertEqual(snapshot["camera_box"], [10, 10, 370, 210])


class AuditTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_links_and_retry(self):
        from ground_crew import audit_links

        sites = [
            {"site_id": 1, "meteostation_urls": ["shared"], "webcam_urls": ["shared", "unknown"]},
            {"site_id": 2, "webcam_url": "shared"},
            {"site_id": 3, "webcam_urls": ["shared", "ok"]},
        ]
        with (
            patch.object(audit_links, "capture", side_effect=[({}, b""), TimeoutError(), ({}, b"")]) as grab,
            patch.object(judges.WebcamJudge, "decide", side_effect=[False, True]) as webcam,
            patch.object(judges.MeteostationJudge, "decide", return_value=True),
            self.assertLogs(level="ERROR"),
        ):
            rows = [row async for row in audit_links.audit(sites)]
        self.assertEqual(grab.await_count, 3)
        self.assertEqual(webcam.await_count, 2)
        self.assertEqual([row["action"] for row in rows], [
            "covered", "retry", "discover_missing", "review_stale", "discover_missing", "covered",
        ])
