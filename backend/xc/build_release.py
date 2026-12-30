"""Build only allowlisted Hub files into a fresh directory. No network access."""

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from glideator_xc import XCModel
from glideator_xc.model import HOURS, SITE, TARGETS

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def build(dest, repo_id=None):
    local = repo_id is None
    repo_id = repo_id or f"./{dest.name}"
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "examples").mkdir()
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
    sources = {
        "model.onnx": PROJECT / "backend/app/models/model.onnx",
        "sites.csv": PROJECT / "backend/app/data/sites.csv",
        "weather_schema.json": PROJECT / "gfs/gfs/schema.json",
    }
    hashes = {}
    for name, src in sources.items():
        shutil.copyfile(src, dest / name)
        hashes[name] = hashlib.sha256(src.read_bytes()).hexdigest()
    for name in ("evaluation.json", "examples/weather.csv"):
        shutil.copyfile(ROOT / "release" / name, dest / name)
    evaluation = json.loads((dest / "evaluation.json").read_text())
    if evaluation["model_sha256"] != hashes["model.onnx"]:
        raise ValueError("Update the evaluation before releasing different weights")
    write(
        dest / "config.json",
        {
            "model_type": "glideator_xc",
            "model_version": "1.0.0",
            "schema_version": 1,
            "weather_hours_utc": HOURS,
            "site_features": SITE,
            "targets": TARGETS,
            "date_features": ["weekend", "year", "day_of_year_sin", "day_of_year_cos"],
            "target_unit": "xc_points",
            "sha256": hashes,
        },
    )
    model = XCModel.from_pretrained(dest)
    weather = model.example_weather()
    scores = model.predict_batch(weather)
    scores["date"] = scores.date.astype(str)
    write(dest / "examples/predictions.json", scores.to_dict("records"))
    np.savez(dest / "examples/inputs.npz", **model.onnx_inputs(model._prepare(weather)))
    card = (ROOT / "release/README.md").read_text().replace("OWNER/xc", repo_id)
    if not local:
        # Keep the inference package available alongside the matching weights.
        for name in (
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "glideator_xc/__init__.py",
            "glideator_xc/model.py",
            "glideator_xc/weather.py",
        ):
            target = dest / "python" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        start = card.index("Install `glideator-xc`")
        end = card.index("The sample contains", start)
        card = (
            card[:start]
            + f"""Install the [Python package](python/README.md) from this repository
in a fresh environment with Python 3.10 or later.

```bash
python -m pip install huggingface_hub
hf download {repo_id} --include 'python/*' --local-dir glideator-release
python -m pip install './glideator-release/python[gfs]'
```

Omit `[gfs]` for offline scoring. See the [quickstart notebook](examples/quickstart.ipynb).

"""
            + card[end:]
        )
    (dest / "README.md").write_text(card)
    example = card.split("```python\n")[1].split("```")[0]
    if local:
        # Jupyter runs from examples/ inside the release directory.
        example = example.replace(f'"{repo_id}"', '".."')
    cells = [
        *(
            []
            if local
            else [
                "%pip install huggingface_hub",
                "from huggingface_hub import snapshot_download\n"
                f"snapshot_download('{repo_id}', allow_patterns=['python/*'], local_dir='glideator-release')",
                "%pip install ./glideator-release/python",
            ]
        ),
        example,
        "model.search_sites('Rana')",
        "model.example_weather().T",
    ]
    write(
        dest / "examples/quickstart.ipynb",
        {
            "nbformat": 4,
            "nbformat_minor": 4,
            "metadata": {},
            "cells": [
                {
                    "cell_type": "code",
                    "execution_count": None,
                    "metadata": {},
                    "source": code,
                    "outputs": [],
                }
                for code in cells
            ],
        },
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "repo_id", nargs="?", help="Hub owner/name. Omit for local use."
    )
    args = parser.parse_args()
    build(args.destination, args.repo_id)
