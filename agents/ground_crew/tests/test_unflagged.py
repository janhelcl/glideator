import unittest
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from ground_crew import cli
from ground_crew.extraction_io import fetch_candidates_for_feature_extraction


class EvidenceFilterTests(unittest.TestCase):
    def query(self, feature, **options):
        engine = MagicMock()
        fetch_candidates_for_feature_extraction(engine, feature=feature, **options)
        statement, parameters = engine.connect.return_value.__enter__.return_value.execute.call_args.args
        return str(statement), parameters

    def test_flagged_first_and_filters_preserved(self):
        for feature, column in (("webcam", "webcams"), ("meteostation", "meteostation")):
            default, _ = self.query(feature)
            self.assertIn(f"c.{column} = TRUE", default)
            query, params = self.query(
                feature, include_unflagged=True, site_ids=[68], only_unextracted=True, limit=3
            )
            self.assertNotIn(f"c.{column} = TRUE", query)
            self.assertIn(f"ORDER BY c.{column} DESC NULLS LAST, c.candidate_id", query)
            self.assertIn("latest_val.status IN ('ok', 'redirected')", query)
            self.assertIn("prev_ext.extraction_id IS NULL", query)
            self.assertEqual(params, {"site_ids": [68], "limit": 3})

    def test_no_filters(self):
        query, _ = self.query("webcam", include_unflagged=True, only_validated_ok=False)
        self.assertIn("WHERE TRUE", query)

    def test_cli_fallback_is_explicit(self):
        with patch.object(cli, "get_engine"), patch.object(
            cli, "fetch_candidates_for_feature_extraction", return_value=[]
        ) as fetch:
            for command in ("webcam-run", "meteostation-run"):
                for options in ([], ["--include-unflagged"]):
                    result = CliRunner().invoke(cli.app, [command, "--site-id", "68", *options])
                    self.assertEqual(result.exit_code, 0, result.output)
                    self.assertEqual(fetch.call_args.kwargs["include_unflagged"], bool(options))
                    self.assertTrue(fetch.call_args.kwargs["only_validated_ok"])
