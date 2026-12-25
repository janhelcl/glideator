from collections import Counter

from browser_use import Agent, Browser

from . import prompts, schemas, utils
from .models import resolve_model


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

    async def run(self) -> dict:
        usage = Counter()
        cost = 0.0
        duration = 0.0
        for _ in range(self.n_tries):
            history = await self._run_single_try()
            usage.update(history.usage)
            duration += history.total_duration_seconds()
            cost = None if cost is None or history.cost_usd is None else cost + history.cost_usd
            output = history.structured_output
            successful = (
                history.is_done()
                and history.is_successful() is not False
                and isinstance(output, self.output_model_schema)
            )
            if successful or history.status == "error":
                break

        return {
            "structured_output": output.model_dump() if successful else None,
            "usage_stats": usage_stats(self.llm.model, usage, cost),
            "is_successful": successful,
            "duration_seconds": duration,
        }

    async def _run_single_try(self):
        # Browser Use enables screenshots automatically and only accepts an explicit opt-out.
        vision_options = {} if self.use_vision else {"use_vision": False}
        agent = Agent(
            task=self.task,
            browser=Browser("chromium", headless=True),
            llm=self.llm,
            output_model_schema=self.output_model_schema,
            **vision_options,
        )
        return await agent.run()


class CandidateRetrievalAgent(BrowserUseBaseAgent):
    """Agent for retrieving candidate websites."""

    output_model_schema = schemas.RetrievalResult
    task_prompt = prompts.retrieval_instructions

    def set_task(self, site_details: str):
        self.task = self.task_prompt.safe_substitute(
            site_details=site_details,
            current_date=utils.get_current_date(),
        )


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
