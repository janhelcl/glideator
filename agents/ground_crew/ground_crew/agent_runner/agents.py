import json
import os
import re
from collections import Counter
from time import monotonic
from urllib.parse import quote_plus

from browser_use import Agent, Browser

from ..discovery import Discovery, host, require_results
from ..queries import queries
from . import prompts, schemas, utils
from .models import DEFAULT_MODEL, resolve_model
from .shortlist import select


def usage_stats(model, usage, cost):
    """Translate Browser Use 1.x counters into the existing JSONL and SQL fields."""
    total = usage["input"] + usage["output"]
    requests = usage["requests"]
    return {
        "total_prompt_tokens": usage["input"],
        "total_prompt_cost": None,
        "total_prompt_cached_tokens": usage["cache_read"],
        "total_prompt_cached_cost": None,
        "total_completion_tokens": usage["output"],
        "total_completion_cost": None,
        "total_tokens": total,
        "total_cost": cost,
        "entry_count": requests,
        "by_model": {
            model: {
                "model": model,
                "prompt_tokens": usage["input"],
                "completion_tokens": usage["output"],
                "total_tokens": total,
                "cost": cost,
                "invocations": requests,
                "average_tokens_per_invocation": total / requests if requests else 0,
            }
        },
    }


class BrowserUseBaseAgent:
    n_tries = 3

    def __init__(self, model: str | None = None):
        self.llm, self.use_vision = resolve_model(model)
        self.headed = (model or os.getenv("GROUND_CREW_MODEL", DEFAULT_MODEL)).strip() == "qwen"
        self.steps = 0
        self.judgement = None
        self.run_options = {}

    async def run(self) -> dict:
        usage = Counter()
        cost = 0.0
        self.steps = 0
        self.judgement = None
        self.attempts = []
        duration = 0.0
        for _ in range(self.n_tries):
            history = await self._run_single_try()
            self.steps += history.steps
            self.judgement = history.judgement
            usage.update(history.usage)
            duration += history.total_duration_seconds()
            cost = None if cost is None or history.cost_usd is None else cost + history.cost_usd
            output = history.structured_output
            verdict = history.is_successful()
            valid = isinstance(output, self.output_model_schema)
            self.attempts.append({
                "status": history.status, "success": verdict, "valid_output": valid,
                "found": getattr(output, "found", None) if valid else None,
            })
            successful = (
                history.is_done()
                and verdict is not False
                and valid
            )
            if successful or history.status == "error":
                break

        return {
            "structured_output": output.model_dump() if successful else None,
            "usage_stats": usage_stats(self.llm.model, usage, cost),
            "is_successful": successful,
            "duration_seconds": duration,
        }

    def browser_options(self):
        return {}

    async def _run_single_try(self):
        # Browser Use enables screenshots automatically and only accepts an explicit opt-out.
        vision_options = {} if self.use_vision else {"use_vision": False}
        agent = Agent(
            task=self.task,
            browser=Browser("chromium", headless=not self.headed, **self.browser_options()),
            llm=self.llm,
            extend_system_message=(
                "Use only the current browser and built-in browser helpers for this task. "
                "Do not import os or subprocess, run shell commands, use http_get or network libraries, "
                "read local files, or launch another browser. If a page is inaccessible, "
                "continue with the other evidence or report failure."
            ),
            output_model_schema=self.output_model_schema,
            **vision_options,
        )
        return await agent.run(**self.run_options)


class CandidateRetrievalAgent(BrowserUseBaseAgent):
    """Agent for retrieving candidate websites."""

    output_model_schema = schemas.RetrievalResult
    task_prompt = prompts.retrieval_instructions
    browser_prompt = prompts.browser_search_instructions

    def __init__(self, model=None, *, shortlist_model=None, engines=None):
        self.browser_only = engines is not None and tuple(engines) == ("browser",)
        integrated = engines is None or self.browser_only
        if self.browser_only and shortlist_model:
            raise ValueError("In-browser search has no separate shortlist")
        super().__init__(model)
        self.explicit_shortlist = shortlist_model
        self.shortlist_model = shortlist_model or os.getenv("GROUND_CREW_SHORTLIST_MODEL", "qwen")
        self.discovery = None if integrated else Discovery(engines)
        self.headed = self.headed or integrated

    def browser_options(self):
        if self.allowed_hosts is None:
            return {"block_ip_addresses": True}
        domains = [d for h in sorted(self.allowed_hosts) for d in (h, "www." + h)]
        return {"allowed_domains": domains, "block_ip_addresses": True}

    def set_task(self, site_details: str, *, name=None, country=None, aliases=None):
        self.site_details = site_details
        first = site_details.splitlines()[0]
        match = re.fullmatch(r"(.+) \(([A-Za-z]{2})\)", first)
        self.case = {
            "name": name or (match[1] if match else first),
            "country": country or (match[2] if match else ""),
            "aliases": aliases or [],
        }
        self.trace = {}

    async def run(self, *, search=None):
        if self.browser_only and search is not None:
            raise ValueError("In-browser search cannot replay saved results")
        if self.discovery is None and search is None:
            if self.explicit_shortlist:
                raise ValueError("Select a separate engine to use a shortlist")
            self.allowed_hosts = None
            query = queries(**self.case)[0]
            self.trace = {"engine": "browser", "query": query}
            self.task = self.browser_prompt.substitute(
                site_details=self.site_details, query=query, current_date=utils.get_current_date(),
                search_url="https://duckduckgo.com/?q=" + quote_plus(query),
            )
            result = await super().run()
            self.trace["steps"] = self.steps
            self.trace["browser_review"] = self.judgement.model_dump() if self.judgement else None
            return result
        started = monotonic()
        self.trace = dict(search) if search is not None else await self.discovery.discover(self.case)
        hits = require_results(self.trace)
        selection = await select(self.shortlist_model, self.case, hits) if hits else None
        self.trace["selection"] = selection
        picks = selection["picks"] if selection else []
        if any(not 1 <= i <= len(hits) for i in picks):
            raise ValueError("Invalid shortlist index")
        sites = [
            [hits[i - 1]["url"], *[p["url"] for p in hits[i - 1]["alternatives"][:3]]]
            for i in dict.fromkeys(picks)
        ]
        if not sites:
            return {
                "structured_output": {"candidate_websites": []},
                "usage_stats": shortlist_usage(selection)
                if selection
                else usage_stats(self.llm.model, Counter(), 0),
                "is_successful": True,
                "duration_seconds": monotonic() - started,
            }
        self.task = self.task_prompt.substitute(
            site_details=self.site_details,
            shortlist=json.dumps(sites, ensure_ascii=False),
            current_date=utils.get_current_date(),
        )
        self.allowed_hosts = {host(urls[0]) for urls in sites}
        result = await super().run()
        result["duration_seconds"] = monotonic() - started
        add_shortlist_usage(result["usage_stats"], selection)
        if result["is_successful"]:
            candidates = result["structured_output"]["candidate_websites"]
            if any(host(c["url"]) not in self.allowed_hosts for c in candidates):
                raise ValueError("Investigation returned an unlisted host")
        return result


def shortlist_usage(selection):
    return usage_stats(
        selection["model"],
        {
            "input": selection["input_tokens"],
            "output": selection["output_tokens"],
            "cache_read": selection["cached_input_tokens"],
            "requests": selection["requests"],
        },
        selection["cost_usd"],
    )


def add_shortlist_usage(stats, selection):
    """Keep the investigating model first for legacy SQL consumers."""
    extra = shortlist_usage(selection)
    for key in (
        "total_prompt_tokens",
        "total_prompt_cached_tokens",
        "total_completion_tokens",
        "total_tokens",
        "entry_count",
    ):
        stats[key] += extra[key]
    costs = (stats["total_cost"], extra["total_cost"])
    stats["total_cost"] = None if None in costs else sum(costs)
    model = selection["model"]
    if model in stats["by_model"]:
        stats["by_model"] = usage_stats(
            model,
            {
                "input": stats["total_prompt_tokens"],
                "output": stats["total_completion_tokens"],
                "cache_read": stats["total_prompt_cached_tokens"],
                "requests": stats["entry_count"],
            },
            stats["total_cost"],
        )["by_model"]
    else:
        stats["by_model"].update(extra["by_model"])


class WebcamExtractorAgent(BrowserUseBaseAgent):
    """Agent for extracting webcam information from a website."""

    output_model_schema = schemas.WebcamExtractionResult
    task_prompt = prompts.webcam_extraction_instructions

    def set_task(self, website_url: str):
        self.task = self.task_prompt.safe_substitute(
            website_url=website_url,
            verification=prompts.verification(self.use_vision),
        )


class MeteostationExtractorAgent(BrowserUseBaseAgent):
    """Agent for extracting meteostation information from a website."""

    output_model_schema = schemas.MeteostationExtractionResult
    task_prompt = prompts.meteostation_extraction_instructions

    def set_task(self, website_url: str):
        self.task = self.task_prompt.safe_substitute(
            website_url=website_url,
            verification=prompts.verification(self.use_vision),
        )
