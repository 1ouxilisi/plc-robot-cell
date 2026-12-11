"""共因故障测试：改派失效、预留代价、时长敏感性。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.common_cause import build_common_cause, write_common_cause


def _by_plan(doc):
    return {p["name"]: p for p in doc["plans"]}


def test_common_fault_fixed_dispatch_numbers():
    doc = build_common_cause()
    assert doc["schema"] == "plc-scara/common-cause/1.0"
    assert doc["common_fault"]["resources"] == ["CELL-01", "CELL-02"]
    by = _by_plan(doc)
    assert by["common_no_fault"]["totals"]["wall_clock_min"] == pytest.approx(220.6, abs=0.1)
    fixed = by["common_fixed"]
    assert fixed["totals"]["wall_clock_min"] == pytest.approx(245.6, abs=0.1)
    assert fixed["totals"]["late_orders"] == 1
    assert fixed["totals"]["late_min"] == pytest.approx(15.6, abs=0.1)
    rush = next(r for r in fixed["rows"] if r["order_id"] == "WO-RUSH-006")
    assert rush["resource_id"] == "CELL-01"
    assert rush["start_min"] == pytest.approx(214.1, abs=0.1)
    assert rush["end_min"] == pytest.approx(245.6, abs=0.1)


def test_reroute_is_worse_than_fixed_under_common_cause():
    doc = build_common_cause()
    by = _by_plan(doc)
    reroute = by["common_reroute"]
    assert reroute["totals"]["wall_clock_min"] == pytest.approx(252.1, abs=0.1)
    assert reroute["totals"]["late_orders"] == 1
    assert reroute["totals"]["late_min"] == pytest.approx(22.1, abs=0.1)
    rush = next(r for r in reroute["rows"] if r["order_id"] == "WO-RUSH-006")
    assert rush["resource_id"] == "CELL-02"
    assert rush["start_min"] == pytest.approx(220.6, abs=0.1)
    assert doc["comparison"]["reroute_premium_vs_fixed"] == pytest.approx(6.5, abs=0.1)
    assert "反而" in doc["comparison"]["finding"]


def test_reserve_protects_due_date_with_bounded_buffer():
    doc = build_common_cause()
    by = _by_plan(doc)
    reserve = by["common_reserve"]
    assert reserve["totals"]["wall_clock_min"] == pytest.approx(287.4, abs=0.1)
    assert reserve["totals"]["late_orders"] == 0
    rush = next(r for r in reserve["rows"] if r["order_id"] == "WO-RUSH-006")
    assert rush["start_min"] == pytest.approx(126.0, abs=0.1)
    assert rush["end_min"] == pytest.approx(182.5, abs=0.1)
    order3 = next(r for r in reserve["rows"] if r["order_id"] == "WO-DEMO-003")
    assert order3["start_min"] == pytest.approx(182.5, abs=0.1)
    assert order3["end_min"] == pytest.approx(287.4, abs=0.1)
    assert doc["comparison"]["reserve_premium_vs_no_fault"] == pytest.approx(66.8, abs=0.1)
    sweep = {s["duration_min"]: s for s in doc["sensitivity"]}
    assert sweep[40.0]["reserve_late_orders"] == 1
    assert sweep[40.0]["reserve_late_min"] == pytest.approx(2.4, abs=0.1)
    assert sweep[40.0]["fixed_late_min"] == pytest.approx(30.6, abs=0.1)


def test_writer_outputs_consistent_rows(tmp_path):
    doc = build_common_cause()
    paths = write_common_cause(doc, tmp_path)
    loaded = json.loads((tmp_path / "common_cause.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "common_cause.html").read_text(encoding="utf-8")
    assert "共因故障" in html
    assert "共因时长敏感性" in html
    with (tmp_path / "common_cause.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 20
    assert {r["plan"] for r in rows} == {
        "common_no_fault", "common_fixed", "common_reroute", "common_reserve"}
    assert paths["json"].endswith("common_cause.json")
