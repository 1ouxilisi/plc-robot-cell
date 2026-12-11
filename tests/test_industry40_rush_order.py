"""急单插入测试：单资源承接延期、双资源吸收、产物一致。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.rush_order import build_rush_order, write_rush_order


def test_single_resource_rush_delays_existing_order():
    doc = build_rush_order()
    assert doc["schema"] == "plc-scara/rush-order/1.0"
    assert doc["rush_order"]["order_id"] == "WO-RUSH-006"
    assert doc["rush_order"]["qty"] == 450
    assert doc["rush_order"]["due_min"] == 230
    by = {p["name"]: p for p in doc["plans"]}
    assert set(by) == {"single_no_rush", "single_rush", "dual_no_rush", "dual_rush"}
    single = by["single_rush"]
    assert single["totals"]["wall_clock_min"] == pytest.approx(411.2, abs=0.1)
    assert single["totals"]["late_orders"] == 1
    assert single["totals"]["late_min"] == pytest.approx(25.5, abs=0.1)
    rush = next(r for r in single["rows"] if r.get("rush_inserted"))
    assert rush["order_id"] == "WO-RUSH-006"
    assert rush["start_min"] == pytest.approx(189.1, abs=0.1)
    assert rush["end_min"] == pytest.approx(220.6, abs=0.1)
    assert rush["late_min"] == 0.0


def test_dual_resource_absorbs_rush_without_late():
    doc = build_rush_order()
    by = {p["name"]: p for p in doc["plans"]}
    dual = by["dual_rush"]
    assert dual["totals"]["wall_clock_min"] == pytest.approx(220.6, abs=0.1)
    assert dual["totals"]["late_orders"] == 0
    assert dual["totals"]["late_min"] == 0.0
    rush = next(r for r in dual["rows"] if r.get("rush_inserted"))
    assert rush["resource_id"] == "CELL-01"
    assert rush["start_min"] == pytest.approx(189.1, abs=0.1)
    assert rush["end_min"] == pytest.approx(220.6, abs=0.1)
    assert doc["comparison"]["single_rush_late"] == "1 / 25.5"
    assert doc["comparison"]["dual_rush_late"] == "0 / 0.0"
    assert "双资源" in doc["comparison"]["finding"]


def test_rush_writer_outputs_consistent_rows(tmp_path):
    doc = build_rush_order()
    paths = write_rush_order(doc, tmp_path)
    loaded = json.loads((tmp_path / "rush_order.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "rush_order.html").read_text(encoding="utf-8")
    assert "急单插入" in html
    assert "WO-RUSH-006" in html
    assert "DUAL / 急单插入" in html
    with (tmp_path / "rush_order.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 18
    assert {r["plan"] for r in rows} == {
        "single_no_rush", "single_rush", "dual_no_rush", "dual_rush"}
    assert paths["json"].endswith("rush_order.json")
