import json
import unittest
from io import BytesIO
from unittest.mock import AsyncMock

from PIL import Image

from ground_crew.agent_runner.geography import (
    Attribution, PositionJudge, assess, distance_m, position_from_text,
)


class GeographyTests(unittest.TestCase):
    def setUp(self):
        self.spot = dict(type="takeoff", name="Forclaz", latitude=45.814184,
                         longitude=6.246918, altitude=1290)
        self.point = "45.8139, 6.2467"
        self.record = dict(subject="instrument", position=self.point)

    def test_exact_quote_hemispheres_and_signs(self):
        self.assertEqual(position_from_text("Elev 1324 m, 46.703 °N7.821 °E", "46.703°N 7.821°E"),
                         (46.703, 7.821, 1324))
        for pair in ("45.8084S 6.2459W", "-45.8084, -6.2459"):
            self.assertEqual(position_from_text(pair, pair), (-45.8084, -6.2459, None))

    def test_invalid_missing_or_ambiguous_evidence(self):
        for value in ("91.100, 5.300", "42.100, 181.300", "42.000S, 5.123",
                      "-45.000N 5.000E", "42.10, 5.520", "45°30'"):
            self.assertIsNone(position_from_text(value, value))
        self.assertIsNone(position_from_text("no coordinates", self.point))
        self.assertIsNone(position_from_text(self.point + " and 45.123, 6.543", self.point))
        self.assertIsNone(position_from_text("1" + self.point, self.point))

    def test_nearest_spot_and_height(self):
        text = f"Altitude : 1276m GPS : {self.point}"
        result = assess(text, "meteostation", self.record,
                        [dict(self.spot, latitude=47), self.spot], "other")
        self.assertAlmostEqual(result["distance_m"], 36, delta=1)
        self.assertEqual(result["elevation_delta_m"], -14)
        self.assertEqual(result["reason"], "near_conflict")
        self.assertEqual(result["location"], "review")

    def test_bands_and_landing(self):
        for delta, reason, verdict in [(0, "near", "match"), (0.01, "context", "match"),
                                       (0.04, "distant", "review")]:
            spot = dict(self.spot, type="landing", latitude=45.8139 + delta)
            result = assess(self.point, "meteostation", self.record, [spot], "match")
            self.assertEqual((result["reason"], result["location"]), (reason, verdict))
            self.assertEqual(result["spot_type"], "landing")
        self.assertAlmostEqual(distance_m(0, -179.999, 0, 179.999), 222.4, delta=0.1)
        with self.assertRaises(ValueError):
            distance_m(float("nan"), 0, 0, 0)

    def test_webcam_directory_in_other_languages(self):
        for text, distance in [("Webcams nach Entfernung 0.6 km / 251°", 0.6), ("Kamery", None)]:
            result = assess(text, "webcam", {"subject": "directory"}, [], "match")
            self.assertEqual(result["location"], "review")
            self.assertEqual(result.get("listed_min_km"), distance)

    def test_non_resource_coordinates_and_fallback(self):
        for record in [dict(self.record, subject="directory"), dict(self.record, position="")]:
            self.assertEqual(assess(self.point, "meteostation", record, [self.spot], "other"),
                             {"location": "other", "reason": "fallback"})
        text = "Webcams by distance A 10.1 km / 220° B 13.2 km / 90°"
        result = assess(text, "webcam", {"subject": "directory"}, [self.spot], "match")
        self.assertEqual(result["listed_min_km"], 10.1)
        self.assertNotIn("distance_m", result)
        self.assertEqual(result["location"], "review")
        self.assertEqual(assess("", "webcam", {"subject": "traffic"}, [], "match")["location"],
                         "review")


class AttributionTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_feature_and_page_evidence_go_to_qwen(self):
        judge = PositionJudge()
        judge.agent = AsyncMock()
        judge.agent.run.return_value.output = Attribution(subject="camera")
        image = BytesIO()
        Image.new("RGB", (200, 300)).save(image, "JPEG")
        await judge.decide({"text": "frame", "url": "https://example.org"},
                           image.getvalue(), feature="webcam")
        payload, photo = judge.agent.run.await_args.args[0]
        self.assertEqual(json.loads(payload), {"feature": "webcam", "rendered_text": "frame"})
        self.assertEqual(photo.media_type, "image/jpeg")


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_capture_and_no_location_inference_for_negative(self):
        from unittest.mock import patch
        from ground_crew.agent_runner import geography

        page = {"text": "camera"}
        with (
            patch.object(geography, "capture", return_value=(page, b"photo")) as capture,
            patch.object(geography.WebcamJudge, "decide", side_effect=[False, True]),
            patch.object(geography.ResourceLocationJudge, "decide", return_value="match") as location,
            patch.object(geography.PositionJudge, "decide", return_value={"subject": "traffic"}) as geo,
        ):
            result = await geography.check_resource("url", "webcam", {}, [])
            self.assertEqual(result, {"live": False})
            location.assert_not_awaited()
            geo.assert_not_awaited()
            result = await geography.check_resource("url", "webcam", {}, [])
            self.assertEqual(capture.await_count, 2)
            self.assertEqual(result["location"], "review")
            location.assert_awaited_once_with(page, b"photo", feature="webcam")
            geo.assert_awaited_once_with(page, b"photo", feature="webcam")
