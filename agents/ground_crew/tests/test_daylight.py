import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ground_crew.eval_daylight import in_window
from ground_crew.eval_daylight_report import score


class DaylightTests(unittest.TestCase):
    def test_timezone_and_window_boundaries(self):
        for hour, day, night in [(3, False, True), (4, False, False), (9, True, False),
                                 (14, False, False), (19, False, True)]:
            now = datetime.fromisoformat(f"2026-12-29T{hour:02}:00+00:00")
            self.assertEqual(in_window("day", now), day)
            self.assertEqual(in_window("night", now), night)

    def test_unavailable_capture_is_never_counted_as_no(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "1.json").write_text(json.dumps(
                dict(inputs=dict(url="u"), error="TimeoutError", seconds=3)))
            site = dict(site_id=1, name="Test", url="u")
            result = score(folder, site, {})
            self.assertEqual(result["live"], "")
            self.assertEqual(result["error"], "TimeoutError")
            with self.assertRaises(ValueError):
                score(folder, dict(site, url="another"), {})

    def test_replay_does_not_change_live_or_trigger_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            inputs = dict(url="u", captured="now")
            for name, result in (("1", dict(captured="now")), ("1-live", dict(live=False)),
                                 ("1-full", dict(live=True))):
                (folder / f"{name}.json").write_text(json.dumps(dict(inputs=inputs, seconds=4, **result)))
            site = dict(site_id=1, name="Test", url="u")
            label = dict(expected="yes", relevant="yes", captured="now", evidence="date")
            row = score(folder, site, {(folder.name, 1): label})
            self.assertEqual((row["live"], row["full"], row["seconds"]), (False, True, 8))
            label["captured"] = "yesterday"
            with self.assertRaises(ValueError):
                score(folder, site, {(folder.name, 1): label})
