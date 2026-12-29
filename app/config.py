from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = ROOT / "config.yaml"
EXAMPLE_CONFIG_PATH = ROOT / "config.example.yaml"


def ensure_config(path: str | Path | None = None) -> Path:
    config_path = Path(path or os.getenv("FLIP_RADAR_CONFIG", DEFAULT_CONFIG_PATH))
    if not config_path.exists():
        shutil.copyfile(EXAMPLE_CONFIG_PATH, config_path)
    return config_path


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = ensure_config(path)
    with config_path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def save_config(config: dict[str, Any], path: str | Path | None = None) -> Path:
    config_path = ensure_config(path)
    with config_path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(config, handle, sort_keys=False, allow_unicode=True)
    return config_path


def get_categories(config: dict[str, Any]) -> list[dict[str, Any]]:
    return list(config.get("categories", []))


def category_by_name(config: dict[str, Any], name: str | None) -> dict[str, Any] | None:
    if not name:
        return None
    lowered = name.lower()
    for category in get_categories(config):
        if category.get("name", "").lower() == lowered:
            return category
    return None
