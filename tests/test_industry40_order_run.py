"""订单驱动换型排产测试：序列比较、KPI 口径与产物。"""
from __future__ import annotations

import csv
import json

from industry40.order_run import build_order_run, write_order_run


def test_order_run_returns_three_plans():
    doc = build_order_run()
    names = {p["name"] for p in doc["plans"]}
    assert names == {"edd", "setup_min", "balanced"}
    assert doc["recommended"] == "balanced"
    selected = next(p for p in doc["plans"] if p["name"] == doc["recommended"])
    assert selected["totals"]["orders"] == 4
    assert selected["totals"]["qty"] == 5100
    assert selected["totals"]["late_orders"] == 0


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


def test_order_run_writer_outputs_consistent_rows(tmp_path):
    doc = build_order_run()
    paths = write_order_run(doc, tmp_path)
    loaded = json.loads((tmp_path / "order_run.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == "plc-scara/order-run/1.0"
    assert (tmp_path / "order_run.html").exists()
    assert "WO-DEMO-002" in (tmp_path / "order_run.html").read_text(encoding="utf-8")

    with (tmp_path / "order_run.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 4
    for row in rows:
        assert int(row["good"]) + int(row["rework"]) + int(row["scrap"]) == int(row["qty"])
    assert paths["json"].endswith("order_run.json")
