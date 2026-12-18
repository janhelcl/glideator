from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}

    if not isinstance(config, dict):
        raise TypeError("Config must be a mapping")
    if "task" not in config:
        raise ValueError("Missing config section: task")
    return config


def require_sections(config: dict[str, Any], *sections: str) -> None:
    missing = sorted(section for section in sections if section not in config)
    if missing:
        label = "section" if len(missing) == 1 else "sections"
        raise ValueError(f"Missing config {label}: {', '.join(missing)}")
    for section in sections:
        if not isinstance(config[section], dict):
            raise TypeError(f"Config section {section} must be a mapping")


def flatten_config(value: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, item in value.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(item, dict):
            flat.update(flatten_config(item, name))
        elif isinstance(item, (list, tuple)):
            flat[name] = ",".join(str(part) for part in item)
        else:
            flat[name] = item
    return flat
