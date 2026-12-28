import csv
import json
import tempfile
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

from PIL import Image
from typer.testing import CliRunner

from ground_crew import cli, eval_identity
from ground_crew.agent_runner import identity


class IdentityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        buf = BytesIO()
        Image.new("RGB", (240, 360)).save(buf, "JPEG")
        self.image = buf.getvalue()
        self.page = {"status": 200, "text": "AZINHA: Take-off", "url": "https://club.test/linhares"}
        self.judge = identity.LaunchJudge()
        self.judge.agent = AsyncMock()
        self.judge.agent.run.return_value.output = identity.Identity(verdict="match")

    def test_phrase_boundaries_case_and_diacritics(self):
        self.assertEqual(identity.mentions("Peña-Negra", ["Pena Negra", "neg", ""]), ["Pena Negra"])
        self.assertFalse(identity.mentions("Ranáč", ["Raná"]))
        self.assertFalse(identity.mentions(" ", ["---"]))

    async def test_url_or_visual_guess_cannot_substitute_for_page_evidence(self):
        result = await self.judge.decide(self.page, self.image, name="Linhares", country="PT")
        self.assertEqual(result, "unknown")
        payload, photo = self.judge.agent.run.await_args.args[0]
        self.assertNotIn("club.test", payload)
        self.assertEqual(json.loads(payload)["rendered_text"], self.page["text"])
        self.assertEqual(photo.media_type, "image/jpeg")

    async def test_alias_and_model_verdict_both_matter(self):
        page = dict(self.page, text="Access to Nová hoľa from the valley")
        target = dict(name="Donovaly", country="SK", aliases=["Nova hola"])
        self.assertEqual(await self.judge.decide(page, self.image, **target), "match")
        self.judge.agent.run.return_value.output = identity.Identity(verdict="other")
        self.assertEqual(await self.judge.decide(page, self.image, **target), "other")

    async def test_missing_is_not_a_location_mismatch(self):
        with patch.object(identity, "capture", return_value=({"status": 410}, b"")) as grab:
            result = await self.judge.run("https://club.test", name="Linhares", country="PT")
        grab.assert_awaited_once_with("https://club.test")
        self.assertEqual(result, "unknown")
        self.judge.agent.run.assert_not_awaited()

    async def test_replay_reuses_capture_and_keeps_failures_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            labels = {"0": {"url": self.page["url"]}, "1": {"url": "failed", "error": "TimeoutError"}}
            (folder / "labels.json").write_text(json.dumps(labels))
            (folder / "0.json").write_text(json.dumps(self.page))
            (folder / "0.jpg").write_bytes(self.image)
            case = dict(url=self.page["url"], name="Azinha", country="PT", aliases="", expected="yes")
            cases = [case, dict(case, name="Linhares", expected="no"), dict(case, url="failed")]
            stream = StringIO()
            with patch.object(eval_identity, "LaunchJudge") as judge:
                decide = judge.return_value.decide = AsyncMock(side_effect=["match", TimeoutError()])
                await eval_identity.evaluate(folder, cases, stream)
            rows = list(csv.DictReader(StringIO(stream.getvalue())))
            self.assertEqual(rows[0]["verdict"], "match")
            self.assertEqual(rows[1]["error"], "inference/TimeoutError")
            self.assertEqual(rows[2]["error"], "capture/TimeoutError")
            self.assertEqual(decide.await_count, 2)
            self.assertEqual(decide.await_args_list[0].args, decide.await_args_list[1].args)
            self.assertNotIn("expected", decide.await_args.kwargs)


class LaunchCommandTests(unittest.TestCase):
    def test_aliases_are_explicit(self):
        with patch.object(identity.LaunchJudge, "run", return_value="unknown") as run:
            result = CliRunner().invoke(cli.app, [
                "check-launch", "https://club.test", "Donovaly", "SK", "--alias", "Nová hoľa",
            ])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.stdout.strip(), "unknown")
        run.assert_awaited_once_with("https://club.test", name="Donovaly", country="SK", aliases=["Nová hoľa"])
