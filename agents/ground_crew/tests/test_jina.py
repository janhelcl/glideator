import os
import unittest
from unittest.mock import patch

import httpx

from ground_crew import jina
from ground_crew.discovery import Discovery


def mock_response(status_code, **kwargs):
    response = httpx.Response(status_code, request=httpx.Request("GET", "https://s.jina.ai/"), **kwargs)
    response.read()
    return response


class JinaSearchTests(unittest.IsolatedAsyncioTestCase):
    @patch("ground_crew.jina.httpx.AsyncClient.get")
    async def test_search_returns_hits_and_tokens(self, get):
        get.return_value = mock_response(
            200,
            headers={"x-usage-tokens": "10000"},
            json={
                "data": [
                    {
                        "url": "https://club.it",
                        "title": "Club",
                        "description": "summary",
                        "content": "omit",
                    }
                ]
            },
        )
        with patch.dict(os.environ, {"JINA_API_KEY": "fake-key"}):
            hits, tokens = await jina.search("club rules", "it")
        self.assertEqual(hits, [{"title": "Club", "url": "https://club.it", "snippet": "summary"}])
        self.assertEqual(tokens, 10000)
        self.assertEqual(get.await_args.args[0], "https://s.jina.ai/")
        self.assertEqual(get.await_args.kwargs["params"], {"q": "club rules", "gl": "it", "num": 20})
        self.assertEqual(get.await_args.kwargs["headers"]["X-Respond-With"], "no-content")

    @patch("ground_crew.jina.httpx.AsyncClient.get")
    async def test_unauthorized_raises_permission_error(self, get):
        get.return_value = mock_response(401, text="invalid api key fake-secret-key")
        secret = "fake-secret-key"
        with patch.dict(os.environ, {"JINA_API_KEY": secret}), self.assertRaises(PermissionError) as ctx:
            await jina.search("club rules", "it")
        self.assertNotIn(secret, str(ctx.exception))

    @patch("ground_crew.jina.search")
    async def test_explicit_one_query_and_short_site_name(self, search):
        self.assertEqual(Discovery().engines, ("jina",))
        search.return_value = ([{"title": "Lot na górze Żar", "url": "https://club.pl"}], 10000)
        data = await Discovery(["jina"]).discover({"name": "Żar", "country": "PL"})
        search.assert_awaited_once_with("Żar paralotnictwo", "PL")
        self.assertEqual(len(data["hits"]), 1)
        self.assertEqual(data["attempts"][0]["search_tokens"], 10000)

    @patch("ground_crew.jina.search")
    async def test_pair_uses_two_queries_even_with_both_flags(self, search):
        search.return_value = ([{"title": "Club parapente", "url": "https://club.fr"}], 10000)
        data = await Discovery(["jina", "jina-pair"]).discover({"name": "Hill", "country": "FR"})
        self.assertEqual(
            [c.args for c in search.await_args_list],
            [("Hill parapente", "FR"), ("Hill club parapente", "FR")],
        )
        self.assertEqual(len(data["hits"]), 1)
        self.assertEqual(sum(a["search_tokens"] for a in data["attempts"]), 20000)

    @patch("ground_crew.jina.search", side_effect=PermissionError)
    async def test_no_second_charge_after_block(self, search):
        data = await Discovery(["jina-pair"]).discover({"name": "Hill", "country": "FR"})
        search.assert_awaited_once()
        self.assertIn("Skipped", data["attempts"][1]["error"])
