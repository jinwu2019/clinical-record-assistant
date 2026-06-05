"""Small JSON rule loader with PyInstaller-friendly paths."""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict


def get_project_root() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_rules_dir() -> str:
    return os.path.join(get_project_root(), "rules")


def get_templates_dir() -> str:
    return os.path.join(get_project_root(), "templates")


def load_rule_file(filename: str) -> Dict[str, Any]:
    path = os.path.join(get_rules_dir(), filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

