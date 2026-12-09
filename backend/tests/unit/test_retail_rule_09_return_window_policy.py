"""Unit verification for Omnichannel 30-day return window rule."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.ml.forecasting import _festival_multiplier

RULE_FILE = Path(__file__).resolve().parents[3] / "backend/app/rules/rule_09_return_window_policy.json"


def test_rule_09_return_window_policy_matches_multiplier() -> None:
    spec = json.loads(RULE_FILE.read_text(encoding="utf-8"))
    d = date(2026, spec["sample_month"], spec["sample_day"])
    assert _festival_multiplier(d) == spec["expected_multiplier"]
