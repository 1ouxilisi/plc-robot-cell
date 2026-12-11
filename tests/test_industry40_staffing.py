"""人员班次交接黑窗测试：单资源被打击、双资源提前完成、产物一致。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.staffing import build_staffing, write_staffing


def test_handover_hits_single_resource_not_dual():
    doc = build_staffing()
    assert doc["schema"] == "plc-scara/staffing/1.0"
    assert doc["staffing"]["handover_at_min"] == 240.0
    assert doc["staffing"]["handover_min"] == 10.0
    by = {p["name"]: p for p in doc["plans"]}
    assert set(by) == {"single_no_handover", "single_handover",
                       "dual_no_handover", "dual_handover"}
    single_no = by["single_no_handover"]
    single_h = by["single_handover"]
    dual_no = by["dual_no_handover"]
    dual_h = by["dual_handover"]
    assert single_no["totals"]["wall_clock_min"] == pytest.approx(379.6, abs=0.1)
    assert single_h["totals"]["wall_clock_min"] == pytest.approx(389.7, abs=0.1)
    assert single_h["totals"]["late_orders"] == 1
    assert single_h["totals"]["late_min"] == pytest.approx(4.0, abs=0.1)
    assert single_h["totals"]["handover_affected_orders"] == 1
    assert single_h["totals"]["window_overflow"] is True
    assert dual_h["totals"]["wall_clock_min"] == pytest.approx(195.6, abs=0.1)
    assert dual_h["totals"]["late_orders"] == 0
    assert dual_h["totals"]["handover_affected_orders"] == 0
    assert doc["comparison"]["single_handover_cost_min"] == pytest.approx(10.1, abs=0.1)
    assert doc["comparison"]["dual_handover_cost_min"] == 0.0
    assert "双资源" in doc["comparison"]["finding"]


def test_handover_outside_schedule_has_no_effect():
    doc = build_staffing(handover_at=600.0, handover_min=10.0)
    by = {p["name"]: p for p in doc["plans"]}
    assert by["single_handover"]["totals"]["wall_clock_min"] == pytest.approx(379.6, abs=0.1)
    assert by["single_handover"]["totals"]["late_orders"] == 0
    assert by["single_handover"]["totals"]["handover_pause_min"] == 0.0
    assert by["dual_handover"]["totals"]["wall_clock_min"] == pytest.approx(195.6, abs=0.1)


def test_staffing_writer_outputs_consistent_rows(tmp_path):
    doc = build_staffing()
    paths = write_staffing(doc, tmp_path)
    loaded = json.loads((tmp_path / "staffing.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "staffing.html").read_text(encoding="utf-8")
    assert "人员班次" in html
    assert "交接黑窗" in html
    assert "DUAL / 班中交接" in html
    with (tmp_path / "staffing.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 16
    assert {r["plan"] for r in rows} == {
        "single_no_handover", "single_handover", "dual_no_handover", "dual_handover"}
    assert paths["json"].endswith("staffing.json")
