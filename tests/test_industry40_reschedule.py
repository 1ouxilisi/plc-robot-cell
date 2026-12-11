"""事件驱动重排测试：冻结前缀、剩余订单重排与产物一致性。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.reschedule import build_reschedule, write_reschedule


def test_reschedule_freezes_prefix_and_improves_late():
    doc = build_reschedule()
    assert doc["schema"] == "plc-scara/reschedule/1.0"
    event = doc["event"]
    assert event["freeze_after_order"] == "WO-DEMO-002"
    assert event["frozen_qty"] == 1800
    assert event["event_min"] == pytest.approx(135.8, abs=0.1)
    assert event["restart_min"] == pytest.approx(165.8, abs=0.1)
    assert event["downtime_min"] == 30.0
    assert event["overtime_min"] == 70.0
    assert event["material_on_hand_at_restart"] == 2300

    hold = next(p for p in doc["plans"] if p["name"] == "hold")
    resched = next(p for p in doc["plans"] if p["name"] == "reschedule")
    assert hold["totals"]["late_orders"] == 1
    assert hold["totals"]["late_min"] == pytest.approx(24.0, abs=0.1)
    assert resched["totals"]["late_orders"] == 0
    assert resched["totals"]["late_min"] == 0.0
    assert resched["sequence"] == ["WO-DEMO-003", "WO-DEMO-004", "WO-DEMO-005"]
    assert doc["recommended"] == "reschedule"
    assert doc["comparison"]["late_reduction_pct"] == 100.0
    assert doc["comparison"]["reschedule_end_min"] == pytest.approx(449.9, abs=0.1)
    # 冻结的 002 不应出现在剩余订单行里。
    assert all(r["order_id"] != "WO-DEMO-002" for r in resched["rows"])
    assert all(r["start_min"] >= 165.8 for r in resched["rows"])


def test_reschedule_writer_outputs_consistent_rows(tmp_path):
    doc = build_reschedule()
    paths = write_reschedule(doc, tmp_path)
    loaded = json.loads((tmp_path / "reschedule.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "reschedule.html").read_text(encoding="utf-8")
    assert "事件驱动重排" in html
    assert "WO-DEMO-003" in html
    with (tmp_path / "reschedule.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 6
    assert {r["plan"] for r in rows} == {"hold", "reschedule"}
    assert paths["json"].endswith("reschedule.json")


def test_custom_downtime_can_be_evaluated():
    doc = build_reschedule(downtime_min=45.0, overtime_min=70.0)
    assert doc["event"]["restart_min"] == pytest.approx(180.8, abs=0.1)
    assert doc["comparison"]["hold_late_orders"] >= 1
    assert doc["comparison"]["reschedule_late_orders"] <= doc["comparison"]["hold_late_orders"]
