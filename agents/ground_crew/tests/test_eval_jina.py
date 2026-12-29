import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ground_crew import eval_jina
from ground_crew.discovery import host
from ground_crew.eval import cases


class QueryExperimentTests(unittest.IsolatedAsyncioTestCase):
    def test_holdout_has_no_repeat_names_or_hosts(self):
        sites = cases()
        ids = eval_jina.holdout(sites)
        self.assertEqual(ids, eval_jina.holdout(dict(reversed(sites.items()))))
        self.assertEqual(len(ids), 60)
        self.assertFalse(set(ids) & (eval_jina.PRIOR | set(eval_jina.EXTRA)))
        names = set()
        domains = set()
        for i in [*eval_jina.PRIOR, *ids]:
            name = sites[i]["name"].casefold()
            refs = {host(r["url"]) for r in sites[i]["resources"]}
            if i in ids:
                self.assertNotIn(name, names)
                self.assertTrue(refs.isdisjoint(domains))
            names.add(name)
            domains.update(refs)

    async def test_cache_and_duplicate_query(self):
        case = {
            "site_id": 999,
            "name": "Hill",
            "country": "UK",
            "resources": [{"url": "https://club.example"}],
        }
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(eval_jina, "CACHE", Path(folder)),
            patch.object(eval_jina.asyncio, "sleep"),
            patch.object(eval_jina.jina, "search") as search,
        ):
            search.side_effect = [
                ([{"title": "Hill", "url": "https://elsewhere.example"}], 10000),
                ([{"title": "Hill", "url": "https://club.example/rules"}], 10000),
            ]
            for _ in range(2):
                await eval_jina.collect({999: case}, [999], ["base", "english", "club"])
            self.assertEqual(search.await_count, 2)
            self.assertEqual(eval_jina.measure(case, ["base", "english"])["recall_all"], 0)
            self.assertEqual(eval_jina.measure(case, ["base", "club"])["recall_all"], 1)
            with self.assertRaises(ValueError):
                eval_jina.measure(dict(case, country="US"), ["base"])
