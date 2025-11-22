# src/utils/config_loader.py

from pathlib import Path
from typing import Any, Dict

import yaml

def load_config(path: str = "config/config.yaml") -> Dict[str, Any]:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with config_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}
