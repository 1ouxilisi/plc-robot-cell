"""事件驱动重排测试：部分 WIP、恢复策略、产物与自定义事件。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.reschedule import build_reschedule, write_reschedule


def test_reschedule_partial_wip_and_improves_late():
    doc = build_reschedule()
    assert doc["schema"] == "plc-scara/reschedule/1.1"
    event = doc["event"]
    assert event["freeze_after_order"] == "WO-DEMO-002"
    assert event["event_order"] == "WO-DEMO-002"
    assert event["event_min"] == pytest.approx(100.0, abs=0.1)
    assert event["completed_qty"] == 1325
    assert event["wip_qty"] == 475
    assert event["frozen_qty"] == 1325
    assert event["material_issued_qty"] == 1800
    assert event["restart_min"] == pytest.approx(130.0, abs=0.1)
    assert event["downtime_min"] == 30.0
    assert event["overtime_min"] == 70.0
    assert event["material_on_hand_at_restart"] == 2300

    hold = next(p for p in doc["plans"] if p["name"] == "hold")
    resched = next(p for p in doc["plans"] if p["name"] == "reschedule")
    assert hold["totals"]["late_orders"] == 1
    assert hold["totals"]["late_min"] == pytest.approx(24.0, abs=0.1)
    assert resched["totals"]["late_orders"] == 0
    assert resched["totals"]["late_min"] == 0.0
    assert resched["sequence"] == ["WO-DEMO-002", "WO-DEMO-003",
                                  "WO-DEMO-004", "WO-DEMO-005"]
    assert doc["recommended"] == "reschedule"
    assert doc["comparison"]["late_reduction_pct"] == 100.0
    assert doc["comparison"]["reschedule_end_min"] == pytest.approx(449.9, abs=0.1)
    partial = resched["rows"][0]
    assert partial["order_id"] == "WO-DEMO-002"
    assert partial["qty"] == 475
    assert partial["material_preissued_qty"] == 475
    assert partial["material_required"] == 0
    assert all(r["start_min"] >= 130.0 for r in resched["rows"])


def test_recovery_policies_compare_wip_handling():
    doc = build_reschedule()
    by_policy = {p["policy"]: p for p in doc["policies"]}
    assert set(by_policy) == {"resume", "scrap", "rework"}
    assert by_policy["resume"]["material_extra_qty"] == 0
    assert by_policy["scrap"]["scrap_qty"] == 475
    assert by_policy["scrap"]["material_extra_qty"] == 475
    assert by_policy["rework"]["recovered_qty"] == 261
    assert by_policy["rework"]["production_qty"] == 214
    assert by_policy["rework"]["material_extra_qty"] == 214
    # 三种策略在默认规则下都能把延期压到 0；续做 WIP 的物料代价最小。
    for p in by_policy.values():
        assert p["reschedule"]["late_orders"] == 0
    assert by_policy["resume"]["reschedule"]["end_min"] <= by_policy["scrap"]["reschedule"]["end_min"]
    assert by_policy["resume"]["reschedule"]["end_min"] <= by_policy["rework"]["reschedule"]["end_min"]


def test_reschedule_writer_outputs_consistent_rows(tmp_path):
    doc = build_reschedule()
    paths = write_reschedule(doc, tmp_path)
    loaded = json.loads((tmp_path / "reschedule.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "reschedule.html").read_text(encoding="utf-8")
    assert "事件驱动重排" in html
    assert "部分 WIP" in html
    assert "恢复策略" in html
    assert "WO-DEMO-002" in html
    with (tmp_path / "reschedule.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8
    assert {r["plan"] for r in rows} == {"hold", "reschedule"}
    assert paths["json"].endswith("reschedule.json")


def test_event_at_order_end_keeps_whole_order_freeze():
    doc = build_reschedule(event_at=135.8)
    event = doc["event"]
    assert event["completed_qty"] == 1800
    assert event["wip_qty"] == 0
    assert event["frozen_qty"] == 1800
    assert event["material_on_hand_at_restart"] == 2300
    resched = next(p for p in doc["plans"] if p["name"] == "reschedule")
    assert resched["sequence"] == ["WO-DEMO-003", "WO-DEMO-004", "WO-DEMO-005"]
    assert resched["totals"]["late_orders"] == 0
    assert resched["totals"]["wall_clock_min"] == pytest.approx(449.9, abs=0.1)


def test_custom_downtime_and_invalid_event_time():
    doc = build_reschedule(downtime_min=45.0, overtime_min=70.0)
    assert doc["event"]["restart_min"] == pytest.approx(145.0, abs=0.1)
    assert doc["comparison"]["hold_late_orders"] >= 1
    assert doc["comparison"]["reschedule_late_orders"] <= doc["comparison"]["hold_late_orders"]
    with pytest.raises(ValueError):
        build_reschedule(event_at=200.0)
