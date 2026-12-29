import os
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from ground_crew import audit_links, isolated, maintenance


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_destination_policy(self):
        resolve = AsyncMock(return_value=[(0, 0, 0, "", ("93.184.216.34", 443))])
        with patch.object(asyncio.get_running_loop(), "getaddrinfo", resolve):
            self.assertEqual(await isolated.public_ipv4("duckduckgo.com", 443, True), "93.184.216.34")
            self.assertEqual(await isolated.public_ipv4("other.test", 80, False), "93.184.216.34")
            for host, port in [("duckduckgo.com.other.test", 443), ("duckduckgo.com", 11435)]:
                with self.assertRaises(ValueError):
                    await isolated.public_ipv4(host, port, True)
            self.assertEqual(resolve.await_count, 2)
            resolve.return_value.append((0, 0, 0, "", ("192.168.10.1", 443)))
            with self.assertRaises(ValueError):
                await isolated.public_ipv4("mixed.test", 443, False)

    async def test_socks_denies_loopback_before_connect(self):
        reader = asyncio.StreamReader()
        reader.feed_data(bytes([5, 1, 0, 5, 1, 0, 1, 127, 0, 0, 1, 0, 80]))
        writer = unittest.mock.Mock()
        with patch.object(asyncio, "open_connection") as connect:
            await isolated.web_relay(reader, writer, False)
            connect.assert_not_awaited()
        writer.close.assert_called_once()

    def test_inference_request_is_restricted(self):
        data = dict(model=isolated.MODEL, messages=[dict(role="user", content="weather")], extra="x")
        self.assertNotIn("extra", isolated.model_payload(data))
        with self.assertRaises(ValueError):
            isolated.model_payload(dict(data, model="other"))
        data["messages"][0]["content"] = [
            {"type": "image_url", "image_url": {"url": "http://localhost/photo"}}
        ]
        with self.assertRaises(ValueError):
            isolated.model_payload(data)

    async def test_maintenance_stays_isolated_after_failure(self):
        site = dict(site_id=1, name="Test", aliases=[], country="AT", spots=[],
                    webcam_urls=["https://a.test"], meteostation_urls=[])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(isolated, "preflight"),
            patch.object(isolated, "capture", side_effect=TimeoutError()) as capture,
            patch.object(isolated, "search", return_value=dict(steps=1, is_successful=True,
                         structured_output={"urls": ["https://b.test"]})) as search,
            patch.object(maintenance, "check_destination"),
            patch.object(maintenance, "capture") as local_capture,
            patch.object(audit_links, "capture") as local_audit,
            patch.object(maintenance, "search") as local_search,
            self.assertLogs(level="ERROR"),
        ):
            rows = [r async for r in maintenance.maintain([site], Path(tmp), 1, isolated=True)]
        self.assertEqual(rows[-1]["outcome"], "error")
        self.assertEqual(capture.await_count, 3)
        search.assert_awaited_once()
        for mock in (local_capture, local_audit, local_search):
            mock.assert_not_awaited()

    async def test_response_limit(self):
        proc = unittest.mock.Mock()
        proc.stdin.drain = AsyncMock()
        proc.stdout = asyncio.StreamReader()
        proc.stdout.feed_data(b"12345")
        with self.assertRaisesRegex(ValueError, "Oversized"):
            await isolated.exchange(proc, {}, 4)

    async def test_search_rejects_non_boolean_success(self):
        with patch.object(isolated, "run", return_value={"steps": 2, "is_successful": "false"}):
            with self.assertRaises(ValueError):
                await isolated.search({}, "webcam", "test")

    async def test_unexpected_screenshot(self):
        import base64
        from io import BytesIO
        from PIL import Image

        data = BytesIO()
        Image.new("RGB", (10, 10)).save(data, format="JPEG")
        result = dict(page=dict(url="https://a.test"), image=base64.b64encode(data.getvalue()))
        with patch.object(isolated, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "dimensions"):
                await isolated.capture("https://a.test")


@unittest.skipUnless(os.getenv("GROUND_CREW_DOCKER_TEST") == "1", "requires worker/build")
class ContainerTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_browser_loopback_goes_through_policy(self):
        await isolated.preflight()
        with patch.object(isolated, "public_ipv4", wraps=isolated.public_ipv4) as policy:
            with self.assertRaisesRegex(RuntimeError, "Browser worker exited"):
                await isolated.capture("http://127.0.0.1/")
            policy.assert_any_await("127.0.0.1", 80, False)
