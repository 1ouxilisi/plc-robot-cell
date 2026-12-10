"""OEE 损失树测试：时间账平衡与关键损失。"""
from __future__ import annotations

import json
from pathlib import Path

from industry40.oee_loss import build_oee_loss

ROOT = Path(__file__).resolve().parents[1]


def _baseline() -> dict:
    return json.loads((ROOT / "out/scenarios/baseline/result.json").read_text(encoding="utf-8"))


def test_loss_tree_balances_to_calendar_time():
    loss = build_oee_loss(_baseline())
    assert loss["calendar_s"] == 600.0
    assert loss["planned_stop_s"] == 36.0
    assert loss["planned_production_s"] == 564.0
    assert loss["productive_s"] == 533.4
    assert loss["oee_loss_s"] == 30.6
    assert loss["total_accounted_s"] == 600.0
    assert loss["check_sum_s"] == 600.0
    assert loss["oee_pct"] == 94.6


def test_loss_items_reflect_faults_and_quality():
    loss = build_oee_loss(_baseline())
    items = {x["key"]: x for x in loss["items"]}
    assert items["availability"]["seconds"] == 6.04
    assert "2 次故障" in items["availability"]["note"]
    assert items["performance"]["seconds"] == 13.13
    assert items["quality"]["seconds"] == 11.43
    assert "3 返修" in items["quality"]["note"]
    assert "2 报废" in items["quality"]["note"]
