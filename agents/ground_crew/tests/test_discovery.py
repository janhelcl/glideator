import unittest
from collections import Counter
from unittest.mock import patch

from ground_crew.agent_runner.agents import (
    CandidateRetrievalAgent,
    add_shortlist_usage,
    usage_stats,
)
from ground_crew.browser_search import direct_url
from ground_crew.discovery import Discovery, merge_hits
from ground_crew.eval import DEFAULT_IDS, cases
from ground_crew.eval_scoring import discovery_report, score
from ground_crew.queries import LOCAL


def hit(url):
    return {"title": "Parapente décollage", "url": url}


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_international_sample(self):
        sites = cases()
        self.assertEqual(Counter(sites[i]["country"] for i in DEFAULT_IDS), {c: 2 for c in LOCAL})

    def test_bing_redirect(self):
        self.assertEqual(
            direct_url("https://www.bing.com/ck/a?u=a1aHR0cHM6Ly9jbHViLmN6"), "https://club.cz"
        )
        self.assertEqual(direct_url("https://www.bing.com/ck/a?u=invalid"), "")

    def test_merge_preserves_search_ranks(self):
        attempts = [
            {
                "engine": "google",
                "query": "Mont parapente",
                "hits": [
                    hit("https://single.org"),
                    hit("https://club.fr/a"),
                    hit("https://www.club.fr/b"),
                ],
            },
            {"engine": "bing", "query": "Mont club", "hits": [hit("https://club.fr/a")]},
            {
                "engine": "bing",
                "query": "Mont vol",
                "hits": [{"title": "Trivia", "url": "https://quiz.net"}],
            },
        ]
        hits = merge_hits(attempts)
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[0]["url"], "https://club.fr/a")
        self.assertEqual(hits[0]["alternatives"], [hit("https://www.club.fr/b")])
        self.assertEqual([m["rank"] for m in hits[0]["matches"]], [2, 3, 1])
        self.assertIn("excluded", attempts[-1])

    async def test_unavailable_engine_stops_but_others_continue(self):
        async def search(engine, query):
            if engine == "google":
                raise PermissionError()
            return [hit("https://club.fr")], 0

        with patch("ground_crew.discovery.search", side_effect=search) as mock:
            discovery = Discovery(["google", "bing"])
            for name in ["Forclaz", "Annecy"]:
                result = await discovery.discover({"name": name, "country": "FR"})
                self.assertEqual(len(result["hits"]), 1)
                self.assertEqual(len(result["attempts"]), 6)
            self.assertEqual(mock.await_count, 7)

    async def test_blocked_search_is_not_a_negative(self):
        agent = CandidateRetrievalAgent("qwen", engines=["google"])
        agent.set_task("Bassano (IT)")
        with (
            patch("ground_crew.discovery.search", side_effect=PermissionError()),
            patch("ground_crew.agent_runner.agents.select") as select,
        ):
            with self.assertRaises(RuntimeError):
                await agent.run()
            select.assert_not_awaited()

    async def test_shortlist_empty_skips_investigation(self):
        agent = CandidateRetrievalAgent("qwen", engines=["bing"])
        agent.set_task("Forclaz (FR)")
        choice = {
            "model": "test",
            "picks": [],
            "requests": 1,
            "input_tokens": 3,
            "output_tokens": 2,
            "cached_input_tokens": 0,
            "cost_usd": 0.1,
        }
        with (
            patch("ground_crew.discovery.search", return_value=([hit("https://example.fr")], 0)),
            patch("ground_crew.agent_runner.agents.select", return_value=choice),
            patch.object(agent, "_run_single_try") as run,
        ):
            result = await agent.run()
            self.assertEqual(result["structured_output"], {"candidate_websites": []})
            self.assertEqual(result["usage_stats"]["total_tokens"], 5)
            run.assert_not_awaited()

    def test_usage_with_two_models(self):
        stats = usage_stats("investigator", Counter(input=4, output=5, requests=1), 0.2)
        add_shortlist_usage(
            stats,
            {
                "model": "local",
                "input_tokens": 5,
                "output_tokens": 1,
                "cached_input_tokens": 3,
                "requests": 1,
                "cost_usd": None,
            },
        )
        self.assertEqual(list(stats["by_model"]), ["investigator", "local"])
        self.assertEqual(stats["total_tokens"], 15)
        self.assertIsNone(stats["total_cost"])

    def test_country_report_isolates_query_gain(self):
        attempts = [
            {"engine": "bing", "query": "first", "hits": [hit("https://example.ch")]},
            {"engine": "bing", "query": "second", "hits": [hit("https://club.ch")]},
        ]
        refs = ["https://club.ch"]
        urls = [a["hits"][0]["url"] for a in attempts]
        row = {
            "country": "CH",
            "query": ["first", "second"],
            "attempts": attempts,
            "hits": [hit(u) for u in urls],
            "reference_urls": refs,
            "runs": {"local": {"score": score(refs, urls, [2])}},
        }
        self.assertIn("| CH | 1/1 | 1 | 0.0% | 100.0% | 100.0% |", discovery_report([row], ["local"]))
