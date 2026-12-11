"""共因范围测试：网络/电源打两台，夹具只打 PLATE-01。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.common_scope import build_common_scope, write_common_scope


def _scopes(doc):
    return {s["name"]: s for s in doc["scopes"]}


def test_network_scope_invalidates_reroute():
    doc = build_common_scope()
    assert doc["schema"] == "plc-scara/common-scope/1.0"
    s = _scopes(doc)["network"]
    assert s["duration_min"] == 25
    assert s["fixed_end"] == pytest.approx(245.6, abs=0.1)
    assert s["fixed_late_min"] == pytest.approx(15.6, abs=0.1)
    assert s["reroute_end"] == pytest.approx(252.1, abs=0.1)
    assert s["reroute_late_min"] == pytest.approx(22.1, abs=0.1)
    assert s["best"] == "fixed"


def test_power_scope_adds_restart_and_gets_worse():
    doc = build_common_scope()
    s = _scopes(doc)["power"]
    assert s["duration_min"] == 30
    assert s["restart_min"] == 5
    assert s["fixed_end"] == pytest.approx(250.6, abs=0.1)
    assert s["fixed_late_min"] == pytest.approx(20.6, abs=0.1)
    assert s["reroute_end"] == pytest.approx(257.1, abs=0.1)
    assert s["reroute_late_min"] == pytest.approx(27.1, abs=0.1)


def test_fixture_scope_is_absorbed_by_product_mix():
    doc = build_common_scope()
    s = _scopes(doc)["fixture"]
    assert s["products"] == ["PLATE-01"]
    assert s["fixed_end"] == pytest.approx(220.6, abs=0.1)
    assert s["fixed_late_orders"] == 0
    assert s["reroute_end"] == pytest.approx(252.1, abs=0.1)
    assert s["reroute_late_min"] == pytest.approx(22.1, abs=0.1)
    assert s["best"] == "fixed"
    by = {p["name"]: p for p in doc["plans"]}
    rush = next(r for r in by["fixture_fixed"]["rows"] if r["order_id"] == "WO-RUSH-006")
    assert rush["start_min"] == pytest.approx(189.1, abs=0.1)
    assert rush["end_min"] == pytest.approx(220.6, abs=0.1)
    assert "故障范围" in doc["comparison"]["finding"]


def test_writer_outputs_consistent_rows(tmp_path):
    doc = build_common_scope()
    paths = write_common_scope(doc, tmp_path)
    loaded = json.loads((tmp_path / "common_scope.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "common_scope.html").read_text(encoding="utf-8")
    assert "共因范围" in html
    assert "较优" in html
    with (tmp_path / "common_scope.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 35
    assert {r["plan"] for r in rows} == {
        "scope_no_fault", "network_fixed", "network_reroute",
        "power_fixed", "power_reroute", "fixture_fixed", "fixture_reroute"}
    assert paths["json"].endswith("common_scope.json")
