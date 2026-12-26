import unittest

from ground_crew.flow_metrics import feature_match, investigation_metrics


class FlowMetricsTests(unittest.TestCase):
    def test_validation_from_other_model_does_not_count(self):
        ref = ["https://club.example/takeoff", "https://authority.example"]
        statuses = {
            "https://club.example/a": "ok",
            "https://club.example/b": "timeout",
            "https://authority.example/": "ok",
            "https://new.example/": "redirected",
        }
        candidates = [{"url": "https://club.example/b"}, {"url": "https://new.example/"}]
        score = investigation_metrics(ref, ref, candidates, statuses)
        self.assertEqual(score["known_returned"], 1)
        self.assertEqual(score["known_validated"], 0)
        self.assertEqual(score["known_shortlisted_and_validated"], 0)
        self.assertEqual(score["shortlist_reference_count"], 2)
        self.assertEqual(score["validated_candidates"], 1)
        self.assertEqual(score["unjudged_validated"], 1)
        self.assertEqual(investigation_metrics(ref, ref, [], statuses)["known_validated"], 0)

    def test_feature_identity_retains_camera_and_station_parameters(self):
        references = ["http://www.example.org/page/?id=4"]
        self.assertTrue(feature_match(references, "https://example.org/page?id=4"))
        for url in ("https://example.org/page", "https://example.org/page?id=3", "bad url", None):
            self.assertFalse(feature_match(references, url))
