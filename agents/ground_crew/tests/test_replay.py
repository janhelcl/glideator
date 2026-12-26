import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from typer.testing import CliRunner

from ground_crew import cli
from ground_crew import eval as benchmark

HITS = [{"title": "Raná paragliding", "url": "https://club.cz", "snippet": "rules"}]


class ReplayTests(unittest.IsolatedAsyncioTestCase):
    @patch.object(benchmark, "load_dotenv")
    @patch.object(benchmark, "resolve_model")
    @patch.object(benchmark, "select")
    @patch("ground_crew.jina.search")
    async def test_search_only_pair_then_replayed_models(self, search, select, resolve, _):
        search.return_value = (HITS, 10000)
        select.return_value = {"picks": [1], "seconds": 1, "tokens": 1, "cost_usd": 0}
        resolve.return_value = (Mock(model="mock-model"), True)
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            folder = Path(tmp)
            rows = await benchmark.run(folder, [1], ["jina-pair"], [], search_only=True)
            self.assertEqual(search.await_count, 2)
            self.assertEqual(rows[0]["search_tokens"], 20000)
            resolve.assert_not_called()

            hits = rows[0]["hits"]
            rows = await benchmark.run(folder, [1], ["jina-pair"], ["google:a"], replay=True)
            self.assertEqual(rows[0]["hits"], hits)
            self.assertEqual(search.await_count, 2)
            self.assertEqual(set(rows[0]["runs"]), {"google:a"})
            self.assertEqual(select.await_count, 1)

            rows = await benchmark.run(folder, [1], ["jina-pair"], ["google:b"], replay=True)
            self.assertEqual(rows[0]["hits"], hits)
            self.assertEqual(search.await_count, 2)
            self.assertEqual(set(rows[0]["runs"]), {"google:a", "google:b"})
            self.assertEqual(select.await_count, 2)

            rows = await benchmark.run(folder, [1], ["jina-pair"], ["google:a"], replay=True)
            self.assertEqual(rows[0]["hits"], hits)
            self.assertEqual(search.await_count, 2)
            self.assertEqual(set(rows[0]["runs"]), {"google:a", "google:b"})
            self.assertEqual(select.await_count, 2)

    @patch.object(benchmark, "load_dotenv")
    @patch("ground_crew.jina.search")
    async def test_replay_without_saved_hits_raises(self, search, _):
        search.return_value = (HITS, 10000)
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            folder = Path(tmp)
            await benchmark.run(folder, [1], ["jina-pair"], [], search_only=True)
            (folder / "jina-pair-1.json").unlink()
            search.reset_mock()
            with self.assertRaisesRegex(ValueError, "Missing completed search"):
                await benchmark.run(folder, [1], ["jina-pair"], ["qwen"], replay=True)
            search.assert_not_awaited()


class CandidateReplayTests(unittest.TestCase):
    def test_snapshot_replays_without_database_or_search(self):
        import pandas as pd

        runner = CliRunner()
        sites = pd.DataFrame([{"site_id": 1, "name": "Raná", "country": "CZ", "aliases": []}])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(cli, "get_engine") as db,
            patch.object(cli, "get_sites", return_value=sites),
            patch.object(cli, "format_site_details", return_value="Raná (CZ)") as details,
            patch("ground_crew.jina.search", return_value=(HITS, 10000)) as search,
            patch("ground_crew.agent_runner.agents.select") as select,
        ):
            path = Path(tmp) / "search.jsonl"
            result = runner.invoke(cli.app, ["candidate-search", "-o", str(path)])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(search.await_count, 2)
            select.assert_not_awaited()
            source = path.read_bytes()
            for model in ["qwen", "google:a"]:
                select.return_value = {
                    "model": model,
                    "picks": [],
                    "input_tokens": 1,
                    "output_tokens": 1,
                    "cached_input_tokens": 0,
                    "requests": 1,
                    "cost_usd": 0,
                }
                out = Path(tmp) / f"{model}.jsonl"
                result = runner.invoke(
                    cli.app,
                    [
                        "candidate-run",
                        "--from-search",
                        str(path),
                        "--shortlist-model",
                        model,
                        "--model",
                        "qwen",
                        "-o",
                        str(out),
                    ],
                )
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertTrue(json.loads(out.read_text())["result"]["is_successful"])
                self.assertEqual(select.await_args.args[0], model)
                self.assertEqual(select.await_args.args[2], json.loads(source)["search"]["hits"])
            self.assertEqual(path.read_bytes(), source)
            self.assertEqual(search.await_count, 2)
            db.assert_called_once()
            details.assert_called_once()
            for args in [["--site-id", "2"], ["--engine", "jina"], ["-o", str(path)]]:
                result = runner.invoke(cli.app, ["candidate-run", "--from-search", str(path), *args])
                self.assertNotEqual(result.exit_code, 0)
            self.assertEqual(path.read_bytes(), source)
