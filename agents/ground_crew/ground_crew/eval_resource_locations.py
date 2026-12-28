"""Replay live captures against their original targets and same-country controls."""

import asyncio
import json
from pathlib import Path

from .agent_runner.identity import ResourceLocationJudge
from .eval_pipeline import stage
from .eval_recovery import ROOT


def cases(pages, sites):
    if not pages.is_dir():
        raise FileNotFoundError(f"Missing capture directory {pages}")
    for path in sorted(pages.glob("*/*-*.json")):
        if not path.stem.endswith(("-judge", "-retry")):
            continue
        if json.loads(path.read_text()).get("live") is not True:
            continue
        feature = path.stem.split("-")[1]
        original = sites[int(path.parent.name)]
        yield path, feature, original, "original"
        # Rotate within a country without using labels or model predictions.
        peers = [s for s in sites.values() if s["country"] == original["country"]]
        if len(peers) > 1:
            yield path, feature, peers[(peers.index(original) + 1) % len(peers)], "control"


# Other places listed on the live page. These pass a simple name check.
MENU_CONTROLS = {
    "3/3-meteostation-judge": ["Raná", "Ještěd", "Krupka", "Černá Hora"],
    "70/0-webcam-retry": ["Samerberg", "Kampenwand", "Schleching"],
    "69/0-webcam-judge": ["Frauenau"],
}


def with_menus(pages, sites):
    for path, feature, site, group in cases(pages, sites):
        yield path, feature, site, group
        if group == "original" and pages.parent.name == "e2e30":
            key = f"{path.parent.name}/{path.stem}"
            for index, name in enumerate(MENU_CONTROLS.get(key, [])):
                yield path, feature, dict(name=name, country=site["country"], aliases=[]), f"menu{index}"


async def replay():
    sites = {s["site_id"]: s for s in json.loads(Path("outputs/e2e-sites.json").read_text())}
    judge = ResourceLocationJudge()
    for run in (ROOT.parent / "e2e30", ROOT):
        for path, feature, site, group in with_menus(run / "pages", sites):
            folder = run / "locations" / path.parent.name
            folder.mkdir(parents=True, exist_ok=True)
            result = folder / f"{path.stem}-{group}.json"
            target = {key: site[key] for key in ("name", "country", "aliases")}
            snapshot = json.loads(path.with_suffix(".page").read_text())
            image = path.with_suffix(".jpg").read_bytes()

            async def decide():
                return {"verdict": await judge.decide(snapshot, image, feature=feature, **target)}

            await stage(result, decide, feature=feature, site=site, captured=snapshot["time"])


if __name__ == "__main__":
    asyncio.run(replay())
