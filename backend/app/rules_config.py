"""Loads config/rules.yaml and the prompt files. Threshold changes made in the app are applied on top."""

import hashlib
from dataclasses import dataclass, fields
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@dataclass(frozen=True)
class Thresholds:
    identification_warning_days: int
    completion_warning_days: int
    stale_case_days: int
    near_closing_days: int
    min_confidence_percent: int


THRESHOLD_NAMES = [f.name for f in fields(Thresholds)]


@lru_cache
def rules() -> dict:
    return yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text())


def default_thresholds() -> Thresholds:
    return Thresholds(**rules()["thresholds"])


@lru_cache
def prompt(name: str) -> tuple[str, str]:
    """Return the prompt text and a version that changes whenever the text does."""
    text = (CONFIG_DIR / "prompts" / f"{name}.md").read_text()
    return text, f"{name}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def business_date(moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(rules()["business_timezone"])).date()
