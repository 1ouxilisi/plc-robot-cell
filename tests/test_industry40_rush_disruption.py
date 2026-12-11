"""急单 + CELL-01 故障测试：固定派工延期、改派吸收、敏感性。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.rush_disruption import FAULT, build_rush_disruption, write_rush_disruption


def _by_plan(doc):
    return {p["name"]: p for p in doc["plans"]}


def test_no_fault_and_fixed_dispatch_numbers():
    doc = build_rush_disruption()
    assert doc["schema"] == "plc-scara/rush-disruption/1.0"
    assert doc["fault"] == FAULT
    by = _by_plan(doc)
    assert by["dual_rush_no_fault"]["totals"]["wall_clock_min"] == pytest.approx(220.6, abs=0.1)
    fixed = by["dual_rush_fixed"]
    assert fixed["totals"]["wall_clock_min"] == pytest.approx(245.6, abs=0.1)
    assert fixed["totals"]["late_orders"] == 1
    assert fixed["totals"]["late_min"] == pytest.approx(15.6, abs=0.1)
    row = next(r for r in fixed["rows"] if r["order_id"] == "WO-RUSH-006")
    assert row["resource_id"] == "CELL-01"
    assert row["start_min"] == pytest.approx(214.1, abs=0.1)
    assert row["end_min"] == pytest.approx(245.6, abs=0.1)
    order5 = next(r for r in fixed["rows"] if r["order_id"] == "WO-DEMO-005")
    assert order5["end_min"] == pytest.approx(206.1, abs=0.1)


def test_reroute_to_cell2_keeps_due_date():
    doc = build_rush_disruption()
    by = _by_plan(doc)
    reroute = by["dual_rush_reroute"]
    assert reroute["totals"]["wall_clock_min"] == pytest.approx(227.1, abs=0.1)
    assert reroute["totals"]["late_orders"] == 0
    row = next(r for r in reroute["rows"] if r["order_id"] == "WO-RUSH-006")
    assert row["resource_id"] == "CELL-02"
    assert row["changeover_min"] == 0
    assert row["start_min"] == pytest.approx(195.6, abs=0.1)
    assert row["end_min"] == pytest.approx(227.1, abs=0.1)
    assert doc["comparison"]["reroute_late"] == "0 / 0.0"
    assert "改派" in doc["comparison"]["finding"]


def test_fault_duration_sensitivity():
    doc = build_rush_disruption()
    sweep = {s["duration_min"]: s for s in doc["sensitivity"]}
    assert sweep[10.0]["fixed_late_min"] == pytest.approx(0.6, abs=0.1)
    assert sweep[25.0]["fixed_late_min"] == pytest.approx(15.6, abs=0.1)
    assert sweep[40.0]["fixed_late_min"] == pytest.approx(21.7, abs=0.1)
    for s in sweep.values():
        assert s["reroute_late_orders"] == 0
        assert s["reroute_makespan_min"] == pytest.approx(227.1, abs=0.1)


def test_writer_outputs_consistent_rows(tmp_path):
    doc = build_rush_disruption()
    paths = write_rush_disruption(doc, tmp_path)
    loaded = json.loads((tmp_path / "rush_disruption.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "rush_disruption.html").read_text(encoding="utf-8")
    assert "急单 + 设备故障" in html
    assert "故障时长敏感性" in html
    with (tmp_path / "rush_disruption.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 15
    assert {r["plan"] for r in rows} == {
        "dual_rush_no_fault", "dual_rush_fixed", "dual_rush_reroute"}
    assert paths["json"].endswith("rush_disruption.json")
