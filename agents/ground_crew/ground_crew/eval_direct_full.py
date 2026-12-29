"""Recheck negative webcam verdicts at native screenshot resolution."""

import asyncio
import json

from .agent_runner.judges import WebcamJudge
from .eval_direct import ROOT
from .eval_pipeline import stage


async def replay():
    judge = WebcamJudge()
    judge.preview = (1200, 1800)
    for path in sorted(ROOT.glob("*/webcam/[123].json")):
        check = json.loads(path.read_text())
        if check.get("live") is not False:
            continue
        page = json.loads(path.with_suffix(".page").read_text())
        image = path.with_suffix(".jpg").read_bytes()

        async def decide():
            return {"live": await judge.decide(page, image)}

        await stage(path.with_name(f"{path.stem}-full.json"), decide,
                    url=check["inputs"]["url"], captured=page["time"])


if __name__ == "__main__":
    asyncio.run(replay())
