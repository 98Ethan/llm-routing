# src/utils/config_loader.py

from pathlib import Path
from typing import Any, Dict

import yaml

_DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "config.yaml"

def load_config(path: str | None = None) -> Dict[str, Any]:
    config_path = Path(path) if path else _DEFAULT_CONFIG
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}
