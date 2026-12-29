"""Exercise the actual timer wrapper with a fake CLI and model preflight."""

import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "worker" / "scheduled"


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / "state"
        self.cli = self.root / "ground-crew"
        self.cli.write_text("""#!/usr/bin/python3
import json, os, sys
from pathlib import Path
root = Path(__file__).parent
with (root / "log").open("a") as out:
    print(json.dumps([sys.argv[1:], dict(os.environ)]), file=out)
if (root / ("fail-" + sys.argv[1])).exists():
    sys.exit(1)
if sys.argv[1] == "resource-snapshot":
    Path(sys.argv[2]).write_text("fresh")
""")
        self.cli.chmod(0o700)
        model = self.root / "python"
        model.write_text('#!/bin/bash\n[[ ! -e "$(dirname "$0")/offline" ]]\n')
        model.chmod(0o700)

    def invoke(self, *sites):
        return subprocess.run(
            [WRAPPER, self.cli, self.state, self.root / "resources.json", "2", *sites],
            env=dict(os.environ, DB_PASSWORD="test", GROUND_CREW_QWEN_BASE_URL="test"),
            capture_output=True, text=True, timeout=10,
        )

    def calls(self):
        return [json.loads(line) for line in (self.root / "log").read_text().splitlines()]

    def test_isolated_repeat_keeps_state_and_separates_events(self):
        for _ in range(2):
            run = self.invoke("3", "11")
            self.assertEqual(run.returncode, 0, run.stderr)
        first, second, third, fourth = self.calls()
        self.assertEqual(first[0], third[0])
        self.assertEqual(first[0][-4:], ["--site", "3", "--site", "11"])
        self.assertNotIn("PYTHON_DOTENV_DISABLED", first[1])
        self.assertEqual(second[1]["PYTHON_DOTENV_DISABLED"], "1")
        self.assertNotIn("DB_PASSWORD", second[1])
        self.assertNotIn("GROUND_CREW_QWEN_BASE_URL", second[1])
        self.assertEqual(second[0][2:-1], [
            "--isolated", "--state", str(self.state), "--discover", "2", "--events",
        ])
        self.assertEqual(second[0][:-1], fourth[0][:-1])
        self.assertNotEqual(second[0][-1], fourth[0][-1])
        self.assertEqual(Path(second[0][-1]).stat().st_mode & 0o777, 0o600)

    def test_failed_snapshot_or_model_does_not_consume_old_input(self):
        self.state.mkdir()
        (self.state / "sites.json").write_text("old")
        for marker in ["fail-resource-snapshot", "offline"]:
            path = self.root / marker
            path.touch()
            self.assertNotEqual(self.invoke("3").returncode, 0)
            path.unlink()
        self.assertEqual([args[0] for args, _ in self.calls()], ["resource-snapshot"] * 2)
        self.assertEqual(self.invoke("3").returncode, 0)
        self.assertEqual(self.calls()[-1][0][0], "maintain")

    def test_full_catalog_refresh_omits_site_filter(self):
        run = self.invoke("--all")
        self.assertEqual(run.returncode, 0, run.stderr)
        snapshot, maintenance = self.calls()
        self.assertEqual(snapshot[0], ["resource-snapshot", str(self.state / "sites.json"),
                                       "--resources", str(self.root / "resources.json")])
        self.assertIn("--isolated", maintenance[0])
        self.assertEqual(maintenance[0][maintenance[0].index("--discover") + 1], "2")

    def test_requires_explicit_scope_and_excludes_overlap(self):
        self.assertNotEqual(self.invoke("--all", "3").returncode, 0)
        self.assertNotEqual(self.invoke("3", "--all").returncode, 0)
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertNotEqual(self.invoke("bad").returncode, 0)
        self.state.mkdir()
        with (self.state / "schedule.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("already running", self.invoke("3").stderr)
        self.assertFalse((self.root / "log").exists())
