"""订单驱动换型排产测试：序列比较、有限产能、物料齐套与参数化矩阵。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.order_run import (
    CapacitySpec,
    ChangeoverMatrix,
    MaterialReceipt,
    MaterialSpec,
    build_order_run,
    load_changeover_matrix,
    write_order_run,
)


def test_order_run_returns_three_plans():
    doc = build_order_run()
    names = {p["name"] for p in doc["plans"]}
    assert names == {"edd", "setup_min", "balanced"}
    assert doc["recommended"] == "balanced"
    selected = next(p for p in doc["plans"] if p["name"] == doc["recommended"])
    assert selected["totals"]["orders"] == 4
    assert selected["totals"]["qty"] == 5100
    assert selected["totals"]["late_orders"] == 0
    assert selected["totals"]["feasible"] is True
    assert selected["totals"]["capacity_min"] == 384
    assert selected["totals"]["capacity_used_pct"] <= 100


def test_balanced_reduces_setup_without_late():
    doc = build_order_run()
    edd = next(p for p in doc["plans"] if p["name"] == "edd")
    balanced = next(p for p in doc["plans"] if p["name"] == "balanced")
    setup_only = next(p for p in doc["plans"] if p["name"] == "setup_min")

    assert balanced["totals"]["setup_min"] < edd["totals"]["setup_min"]
    assert balanced["totals"]["late_orders"] == 0
    assert balanced["totals"]["oee_pct"] > edd["totals"]["oee_pct"]
    assert setup_only["totals"]["setup_min"] <= balanced["totals"]["setup_min"]
    assert setup_only["totals"]["late_orders"] >= 1
    # 有限产能让 EDD 超班次，不再把“负荷 384.7 min”当成可行。
    assert edd["totals"]["feasible"] is False
    assert edd["totals"]["capacity_overload_min"] > 0


def test_material_constraint_is_explicit_and_rows_reconcile():
    doc = build_order_run()
    selected = next(p for p in doc["plans"] if p["name"] == doc["recommended"])
    assert doc["material"]["material_id"] == "KIT-M3"
    assert doc["material"]["opening_qty"] == 4100
    assert doc["material"]["receipts"][0]["at_min"] == 320
    assert selected["totals"]["material_wait_min"] > 0
    assert any(r["material_wait_min"] > 0 for r in selected["rows"])
    for row in selected["rows"]:
        assert int(row["good"]) + int(row["rework"]) + int(row["scrap"]) == int(row["qty"])


def test_custom_changeover_matrix_changes_setup():
    matrix = ChangeoverMatrix(
        base_min=10, fixture_min=5, program_min=2, first_article_min=3,
        unknown_min=20,
        pair_extra_min={
            ("PLATE-01", "PLATE-02"): 2,
            ("PLATE-01", "PLATE-03"): 0,
            ("PLATE-02", "PLATE-03"): -1,
        },
    )
    assert matrix.minutes("PLATE-01", "PLATE-02") == 22
    default = build_order_run()
    custom = build_order_run(changeover_matrix=matrix)
    default_plan = next(p for p in default["plans"] if p["name"] == "edd")
    custom_plan = next(p for p in custom["plans"] if p["name"] == "edd")
    assert custom["changeover"]["components"]["base_min"] == 10
    assert custom_plan["totals"]["setup_min"] > default_plan["totals"]["setup_min"]


def test_changeover_matrix_json_loader(tmp_path):
    path = tmp_path / "changeover.json"
    path.write_text(json.dumps({
        "base_min": 3,
        "fixture_min": 2,
        "program_min": 1,
        "first_article_min": 1,
        "unknown_min": 12,
        "pairs": [{"from": "PLATE-01", "to": "PLATE-02", "extra_min": 4}],
    }, ensure_ascii=False), encoding="utf-8")
    matrix = load_changeover_matrix(path)
    assert matrix.minutes("PLATE-01", "PLATE-02") == 11
    assert matrix.minutes("PLATE-01", "PLATE-03") == 12


def test_order_run_writer_outputs_consistent_rows(tmp_path):
    doc = build_order_run()
    paths = write_order_run(doc, tmp_path)
    loaded = json.loads((tmp_path / "order_run.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == "plc-scara/order-run/1.1"
    assert (tmp_path / "order_run.html").exists()
    assert "WO-DEMO-002" in (tmp_path / "order_run.html").read_text(encoding="utf-8")
    assert "物料等待" in (tmp_path / "order_run.html").read_text(encoding="utf-8")

    with (tmp_path / "order_run.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 4
    assert "material_wait_min" in rows[0]
    for row in rows:
        assert int(row["good"]) + int(row["rework"]) + int(row["scrap"]) == int(row["qty"])
    assert paths["json"].endswith("order_run.json")


def test_two_shift_rolling_exposes_material_boundary():
    doc = build_order_run(capacity=CapacitySpec(shifts=2))
    assert doc["capacity"]["shifts"] == 2
    assert doc["capacity"]["available_per_shift"] == 384
    assert doc["capacity"]["available_min"] == 768
    selected = next(p for p in doc["plans"] if p["name"] == doc["recommended"])
    assert selected["totals"]["shift_count"] == 2
    assert selected["totals"]["late_orders"] == 1
    assert selected["totals"]["late_min"] == pytest.approx(139.7, abs=0.1)
    assert selected["totals"]["shift_wait_min"] > 0


def test_split_receipt_restores_single_shift_delivery():
    material = MaterialSpec(receipts=(
        MaterialReceipt(304, 1200, "RCV-M3-A"),
        MaterialReceipt(320, 300, "RCV-M3-B"),
    ))
    doc = build_order_run(capacity=CapacitySpec(shifts=2), material=material)
    selected = next(p for p in doc["plans"] if p["name"] == doc["recommended"])
    assert selected["name"] == "balanced"
    assert selected["totals"]["shift_count"] == 1
    assert selected["totals"]["late_orders"] == 0
    assert selected["totals"]["material_wait_min"] == pytest.approx(4.0, abs=0.1)
