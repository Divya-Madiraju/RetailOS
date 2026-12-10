"""Unit verification for Safety stock reorder threshold rule."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.ml.forecasting import _festival_multiplier

RULE_FILE = Path(__file__).resolve().parents[3] / "backend/app/rules/rule_10_reorder_safety_buffer.json"


def test_rule_10_reorder_safety_buffer_matches_multiplier() -> None:
    spec = json.loads(RULE_FILE.read_text(encoding="utf-8"))
    d = date(2026, spec["sample_month"], spec["sample_day"])
    assert _festival_multiplier(d) == spec["expected_multiplier"]
