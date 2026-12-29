import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from typer.testing import CliRunner
from browser_use import AgentHistoryList, ChatBrowserUse, ChatGoogle, ChatOpenAI

from ground_crew import cli
from ground_crew.agent_runner import CandidateRetrievalAgent, MeteostationExtractorAgent, WebcamExtractorAgent
from ground_crew.agent_runner.models import resolve_model
from ground_crew.agent_runner.schemas import RetrievalResult, WebcamExtractionResult


def history(output=None, status="completed", success=None, cost=0.1):
    return AgentHistoryList(
        status=status, text="", output=output, steps=1, duration_s=2,
        usage={"input": 10, "output": 5, "cache_read": 3, "cache_write": 0, "requests": 1},
        cost_usd=cost, partial=None, error=None, messages=[], success=success,
    )


@patch.dict(os.environ, {"PYTHON_DOTENV_DISABLED": "1"}, clear=True)
class ModelTests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(resolve_model()[0].model, "qwen4-35b-a3b-local")
        self.assertTrue(WebcamExtractorAgent().headed)
        self.assertTrue(MeteostationExtractorAgent().headed)
        os.environ["GROUND_CREW_MODEL"] = "google:gemini-3.8-flash"
        self.assertEqual(resolve_model()[0].model, "gemini-3.8-flash")
        os.environ["GROUND_CREW_MODEL"] = "qwen"
        os.environ["OPENAI_API_KEY"] = "unrelated"
        llm, vision = resolve_model()
        self.assertTrue(vision)
        self.assertIsInstance(llm, ChatOpenAI)
        self.assertEqual(llm.base_url, "http://127.0.0.1:11435/v1")
        self.assertEqual(llm.api_key, "local")
        self.assertEqual(llm.model, "qwen4-35b-a3b-local")
        for provider, client in [("google", ChatGoogle), ("openai", ChatOpenAI), ("browser-use", ChatBrowserUse)]:
            llm, vision = resolve_model(f"{provider}:test-model")
            self.assertIsInstance(llm, client)
            self.assertEqual(llm.model, "test-model")
            self.assertTrue(vision)
        for value in ("other:model", "google:"):
            with self.assertRaises(ValueError):
                resolve_model(value)

    def test_qwen_vision(self):
        agent = WebcamExtractorAgent("qwen")
        agent.set_task("https://example.org")
        self.assertIn("Use a screenshot", agent.task)
        os.environ["GROUND_CREW_QWEN_VISION"] = "invalid"
        with self.assertRaisesRegex(ValueError, "GROUND_CREW_QWEN_VISION"):
            resolve_model("qwen")

    def test_local_overrides(self):
        os.environ["GROUND_CREW_QWEN_VISION"] = "false"
        os.environ.update(GROUND_CREW_QWEN_MODEL="custom", GROUND_CREW_QWEN_BASE_URL="http://localhost:8000/v1")
        agent = MeteostationExtractorAgent("qwen")
        agent.set_task("https://example.org")
        self.assertEqual(agent.llm.model, "custom")
        self.assertEqual(agent.llm.base_url, "http://localhost:8000/v1")
        self.assertIn("Screenshots are unavailable", agent.task)


class CliTests(unittest.TestCase):
    @patch.object(cli, "get_engine")
    def test_commands_forward_model(self, engine):
        runner = CliRunner()
        with patch.object(cli, "get_sites") as sites, patch.object(cli, "_run_candidate_retrieval_for_sites") as run:
            sites.return_value.empty = False
            result = runner.invoke(cli.app, ["candidate-run", "--model", "qwen"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(run.await_args.kwargs["model"], "qwen")
            self.assertEqual(run.await_args.kwargs["engines"], ["browser"])

        with patch.object(cli, "fetch_candidates_for_feature_extraction", return_value=[{}]), \
                patch.object(cli, "_run_feature_extraction") as run:
            for feature in ["webcam", "meteostation"]:
                result = runner.invoke(cli.app, [f"{feature}-run", "--model", "google:example"])
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertEqual(run.await_args.args[0], feature)
                self.assertEqual(run.await_args.kwargs["model"], "google:example")

    @patch.object(cli, "get_engine")
    @patch.object(cli, "load_extraction_run")
    def test_load_skips_failed_lines(self, load, engine):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs.jsonl"
            legacy = {"result": {"structured_output": {"candidate_websites": []}}}
            records = [{"result": None}, {"result": {"is_successful": False}}, legacy]
            path.write_text("\n".join(map(json.dumps, records)))
            result = CliRunner().invoke(cli.app, ["load-jsonl", str(path)])
            self.assertEqual(result.exit_code, 0, result.output)
            load.assert_called_once_with(legacy, engine.return_value)


class AgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"PYTHON_DOTENV_DISABLED": "1"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    async def test_candidate_jsonl_matches_legacy_and_loads(self):
        fixture = Path(__file__).resolve().parents[1] / "outputs/candidate_retrieval_results.jsonl"
        legacy = json.loads(fixture.read_text().splitlines()[0])["result"]
        output = RetrievalResult.model_validate(legacy["structured_output"])
        hits = [{"url": c.url, "alternatives": []} for c in output.candidate_websites]
        selection = {"model": "qwen4-35b-a3b-local", "input_tokens": 2, "output_tokens": 1,
                     "cached_input_tokens": 1, "requests": 1, "cost_usd": None, "picks": list(range(1, len(hits)+1))}
        with patch("ground_crew.agent_runner.agents.Discovery.discover", return_value={"hits": hits}), \
                patch("ground_crew.agent_runner.agents.select", return_value=selection), \
                tempfile.TemporaryDirectory() as tmp, patch.object(cli, "format_site_details", return_value="site"), \
                patch("ground_crew.agent_runner.agents.Agent") as agent:
            agent.return_value.run = AsyncMock(side_effect=[history(status="timeout"), history(output, cost=None)])
            path = Path(tmp) / "sites.jsonl"
            row = SimpleNamespace(site_id=1, name="site", country="CZ")
            await cli._run_candidate_retrieval_for_sites(path, [row], None, model="qwen", engines=["jina-pair"])
            self.assertNotIn("use_vision", agent.call_args.kwargs)
            self.assertEqual(agent.call_args.kwargs["browser"].kind, "chromium")
            record = json.loads(path.read_text())
            result = record["result"]
            self.assertEqual(result.keys(), legacy.keys())
            self.assertEqual(result["structured_output"], legacy["structured_output"])
            self.assertTrue(result["is_successful"])
            self.assertGreater(result["duration_seconds"], 0)
            stats = result["usage_stats"]
            self.assertEqual(stats.keys(), legacy["usage_stats"].keys())
            model = stats["by_model"]["qwen4-35b-a3b-local"]
            self.assertEqual(model.keys(), next(iter(legacy["usage_stats"]["by_model"].values())).keys())
            self.assertEqual(stats["total_tokens"], 33)
            self.assertEqual(stats["total_prompt_cached_tokens"], 7)
            self.assertEqual(model["invocations"], 3)
            self.assertIsNone(stats["total_cost"])
            engine = MagicMock()
            cli.load_extraction_run(record, engine)
            params = engine.begin.return_value.__enter__.return_value.execute.call_args_list[0].args[1]
            self.assertEqual(params["model"], model["model"])
            self.assertEqual(params["usage_total_tokens"], 33)
            self.assertIsNone(params["usage_total_cost"])

    async def test_verdict_and_missing_output(self):
        agent = WebcamExtractorAgent("google:test")
        agent.set_task("https://example.org")
        self.assertIn("Use a screenshot", agent.task)
        negative = WebcamExtractionResult(found=False)
        agent._run_single_try = AsyncMock(side_effect=[
            history(negative, success=False), history(success=True), history(negative),
        ])
        result = await agent.run()
        self.assertTrue(result["is_successful"])
        self.assertAlmostEqual(result["usage_stats"]["total_cost"], 0.3)
        self.assertEqual(agent.attempts[0], {
            "status": "completed", "success": False, "valid_output": True, "found": False,
        })
        self.assertFalse(agent.attempts[1]["valid_output"])
        self.assertEqual(result["structured_output"], {"found": False, "webcam_url": ""})

    async def test_failed_features_are_never_saved_as_negatives(self):
        candidates = [{"candidate_id": i, "url": "https://example.org"} for i in range(3)]
        with patch.object(WebcamExtractorAgent, "_run_single_try", side_effect=[
            history(status="error"), RuntimeError("offline"), history(WebcamExtractionResult(found=False)),
        ]), patch.object(cli, "record_webcam_extraction") as record:
            await cli._run_feature_extraction("webcam", candidates, None, None, model="qwen")
            record.assert_called_once()
            self.assertEqual(record.call_args.kwargs["candidate_id"], 2)
            self.assertFalse(record.call_args.kwargs["found"])
            self.assertEqual(record.call_args.kwargs["model"], "qwen4-35b-a3b-local")
