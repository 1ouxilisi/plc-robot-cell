"""APS-lite 排产测试：EDD 顺序、换型、总量与不重叠。"""
from __future__ import annotations

from industry40.scheduler import build_schedule


def test_schedule_edd_and_totals():
    s = build_schedule({"uph": 858})
    assert s["plan_id"] == "APS-DEMO-01"
    assert [o["order_id"] for o in s["orders"]] == [
        "WO-DEMO-002", "WO-DEMO-003", "WO-DEMO-004", "WO-DEMO-005"]
    t = s["totals"]
    assert t["orders"] == 4
    assert t["qty"] == 5100
    assert t["changeover_min"] == 27
    assert t["load_min"] == 383.6
    assert t["load_pct"] == 79.9
    assert t["late_orders"] == 0
    assert t["on_time_pct"] == 100.0


def test_schedule_has_no_overlap_and_includes_changeover():
    s = build_schedule({"uph": 858})
    prev_end = 0.0
    for o in s["orders"]:
        assert o["changeover_start_min"] >= prev_end - 0.01
        assert o["start_min"] >= o["changeover_start_min"] + o["changeover_min"] - 0.01
        assert o["end_min"] > o["start_min"]
        assert o["due_min"] <= s["horizon_min"]
        prev_end = o["end_min"]
