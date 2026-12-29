import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

from ground_crew import eval_flow


class LiveEvalLimitsTests(unittest.IsolatedAsyncioTestCase):
    async def test_unlimited_manifest_needs_no_budget_fields(self):
        args = await self.run_feature({"unlimited": True})
        self.assertEqual(args["max_steps"], sys.maxsize - 1)
        self.assertEqual(args["timeout"], 1_000_000_000)

    async def test_older_manifest_keeps_its_budgets(self):
        args = await self.run_feature({"max_steps": 16, "timeouts": {"webcam": 110}})
        self.assertEqual(args, {"max_steps": 16, "timeout": 110})

    async def run_feature(self, manifest):
        app_run = AsyncMock(return_value=Mock(status="completed"))
        with (
            patch.object(eval_flow.agents.Agent, "run", app_run),
            patch.object(eval_flow.agents, "WebcamExtractorAgent") as feature,
        ):
            runner = feature.return_value

            async def run():
                return await eval_flow.agents.Agent(task="test", browser=Mock(), llm=Mock()).run()

            runner.run.side_effect = run
            with patch.object(eval_flow.agents.Agent, "__init__", return_value=None):
                await eval_flow.execute(
                    {"stage": "webcam", "source_url": "https://example.com"}, "qwen", manifest
                )
        return app_run.await_args.kwargs
