"""双资源并行排产测试：物料门、预齐套收益、技师数量与产物。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.order_run_parallel import build_parallel_order_run, write_parallel_order_run


def test_parallel_current_material_is_gated_by_receipt():
    doc = build_parallel_order_run()
    assert doc["schema"] == "plc-scara/order-run-parallel/1.0"
    by = {p["name"]: p for p in doc["plans"]}
    assert set(by) == {"single_current", "parallel_current", "single_kitted", "parallel_kitted"}
    single = by["single_current"]
    dual = by["parallel_current"]
    assert single["totals"]["wall_clock_min"] == pytest.approx(399.7, abs=0.1)
    assert dual["totals"]["wall_clock_min"] == pytest.approx(399.7, abs=0.1)
    assert dual["totals"]["material_wait_min"] == pytest.approx(125.9, abs=0.1)
    assert dual["totals"]["late_orders"] == 0
    assert doc["comparison"]["current_gain_min"] == pytest.approx(0.0, abs=0.1)
    assert doc["comparison"]["finding"].startswith("当前物料下")


def test_kitted_material_unlocks_parallel_gain():
    doc = build_parallel_order_run()
    by = {p["name"]: p for p in doc["plans"]}
    single = by["single_kitted"]
    dual = by["parallel_kitted"]
    assert single["totals"]["wall_clock_min"] == pytest.approx(379.6, abs=0.1)
    assert dual["totals"]["wall_clock_min"] == pytest.approx(195.6, abs=0.1)
    assert dual["totals"]["material_wait_min"] == 0.0
    assert dual["totals"]["late_orders"] == 0
    assert doc["comparison"]["kitted_gain_min"] == pytest.approx(184.0, abs=0.1)
    assert len(dual["resource_plans"]) == 2
    assert {r["resource_id"] for r in dual["resource_plans"]} == {"CELL-01", "CELL-02"}
    assert all(r["totals"]["end_min"] <= 195.6 + 0.1 for r in dual["resource_plans"])


def test_second_technician_does_not_change_kitted_makespan():
    one = build_parallel_order_run(operators=1)
    two = build_parallel_order_run(operators=2)
    assert one["staffing"]["changeover_technicians"] == 1
    assert two["staffing"]["changeover_technicians"] == 2
    assert one["comparison"]["parallel_kitted_end"] == pytest.approx(
        two["comparison"]["parallel_kitted_end"], abs=0.1)
    assert one["staffing"]["note"].startswith("换型/首件由技师执行")


def test_parallel_writer_outputs_consistent_rows(tmp_path):
    doc = build_parallel_order_run()
    paths = write_parallel_order_run(doc, tmp_path)
    loaded = json.loads((tmp_path / "order_run_parallel.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "order_run_parallel.html").read_text(encoding="utf-8")
    assert "双资源并行" in html
    assert "设备并行不等于交付提前" in html
    assert "CELL-01" in html and "CELL-02" in html
    with (tmp_path / "order_run_parallel.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 8
    assert {r["plan"] for r in rows} == {"parallel_current", "parallel_kitted"}
    assert paths["json"].endswith("order_run_parallel.json")
