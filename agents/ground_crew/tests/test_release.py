import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from ground_crew import maintenance, release


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.base = self.root / "base.json"
        self.output = self.root / "staged.json"
        self.file = self.root / "decisions.json"
        self.site = dict(site_id=1, local_resources=[dict(candidate_id=3, url="https://club.test")],
                         webcam_urls=["old", "keep"], webcam_url="old",
                         meteostation_url="station", meteostation_urls=["station"])
        self.base.write_text(json.dumps([self.site]))
        self.search = "a" * 32
        self.folder = self.root / "searches" / self.search
        self.folder.mkdir(parents=True)
        self.now = datetime.now(timezone.utc)
        self.url = "https://cam.test/"
        self.destination = self.enterContext(patch.object(release, "check_destination"))
        self.seed()
        self.choice, = release.review_list(self.root)
        self.assertFalse(self.choice["approved"])
        self.choice.update(approved=True, reviewer="test", note="fixture")

    def seed(self, hours=0, live=True, site_id=1):
        captured = (self.now - timedelta(hours=hours)).isoformat()
        page = dict(time=captured, url=self.url, final_url=self.url)
        (self.folder / "1.page").write_text(json.dumps(page))
        (self.folder / "1.jpg").write_bytes(b"fixture")
        item = dict(rank=1, live=live, location="match", captured=captured, url=self.url, final_url=self.url)
        with maintenance.worker(self.root) as history:
            db = history.db
            with db:
                db.execute("DELETE FROM jobs")
                db.execute("INSERT INTO jobs VALUES(?,?,?,?,?)",
                           (site_id, "webcam", "review_stale", '["keep","old"]' if site_id == 1 else '[]', 20))
                db.execute("INSERT OR REPLACE INTO searches VALUES(?,?,?,?,?,?,?)", (
                    self.search, site_id, "webcam", "review_stale", 10, "review",
                    json.dumps({"candidates": [item]}),
                ))

    async def stage(self, *choices):
        self.file.write_text(json.dumps(choices))
        return await release.stage(self.root, self.base, self.file, self.output)

    async def test_replace_preserves_everything_else_and_refuses_overwrite(self):
        choice = dict(self.choice, replace="old")
        self.assertEqual(await self.stage(choice), 1)
        self.assertEqual(json.loads(self.output.read_text()), [
            dict(self.site, webcam_url=self.url, webcam_urls=[self.url, "keep"])
        ])
        self.assertEqual(json.loads(self.base.read_text()), [self.site])
        with self.assertRaises(FileExistsError):
            await self.stage(choice)

    async def test_add_to_site_without_extraction_run(self):
        self.seed(site_id=2)
        await self.stage(dict(self.choice, site_id=2, previous=[]))
        original, new = json.loads(self.output.read_text())
        self.assertEqual(original, self.site)
        self.assertEqual(new["webcam_url"], self.url)
        self.assertEqual(new["webcam_urls"], [self.url])
        self.assertEqual(new["local_resources"], [])

    async def test_bad_approvals_and_changed_base_fail_closed(self):
        for changes in (dict(approved=False), dict(url="https://different.test"), dict(rank=2),
                        dict(note=" "), dict(replace="wrong"), dict(location="other"), dict(previous=[])):
            with self.assertRaises(ValueError):
                await self.stage(dict(self.choice, **changes))
        with self.assertRaises(ValueError):
            await self.stage(self.choice, self.choice)
        self.base.write_text(json.dumps([dict(self.site, webcam_urls=["old"])]))
        with self.assertRaisesRegex(ValueError, "Resource set changed"):
            await self.stage(self.choice)
        self.assertFalse(self.output.exists())

    async def test_stale_negative_or_resolved_search_cannot_publish(self):
        for kwargs in (dict(hours=25), dict(live=False)):
            self.seed(**kwargs)
            self.assertEqual(list(release.review_list(self.root)), [])
            with self.assertRaises(ValueError):
                await self.stage(self.choice)
        self.seed()
        with maintenance.worker(self.root) as history:
            with history.db:
                history.db.execute("DELETE FROM jobs")
        with self.assertRaises(ValueError):
            await self.stage(self.choice)
        self.assertFalse(self.output.exists())
