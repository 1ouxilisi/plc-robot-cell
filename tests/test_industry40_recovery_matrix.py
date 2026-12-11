"""恢复策略矩阵测试：范围 × 动作，Pareto 与双目标推荐。"""
from __future__ import annotations

import csv
import json

import pytest

from industry40.recovery_matrix import build_recovery_matrix, write_recovery_matrix


def _rows(doc, scope):
    return [x for x in doc["comparison"]["matrix"] if x["scope"] == scope]


def _rec(doc, scope):
    return next(x for x in doc["comparison"]["recommendations"] if x["scope"] == scope)


def test_network_matrix_has_two_pareto_actions():
    doc = build_recovery_matrix()
    assert doc["schema"] == "plc-scara/recovery-matrix/1.0"
    rows = {x["action"]: x for x in _rows(doc, "network")}
    assert rows["fixed"]["makespan_min"] == pytest.approx(245.6, abs=0.1)
    assert rows["fixed"]["late_min"] == pytest.approx(15.6, abs=0.1)
    assert rows["reserve"]["makespan_min"] == pytest.approx(287.4, abs=0.1)
    assert rows["reserve"]["late_min"] == 0.0
    assert rows["fixed"]["pareto"] is True
    assert rows["reserve"]["pareto"] is True
    assert rows["reroute"]["pareto"] is False
    r = _rec(doc, "network")
    assert r["due_first"] == "reserve"
    assert r["flow_first"] == "fixed"


def test_power_reserve_costs_more_than_network():
    doc = build_recovery_matrix()
    rows = {x["action"]: x for x in _rows(doc, "power")}
    assert rows["fixed"]["makespan_min"] == pytest.approx(250.6, abs=0.1)
    assert rows["reserve"]["makespan_min"] == pytest.approx(292.4, abs=0.1)
    assert rows["reserve"]["late_min"] == 0.0
    assert rows["fixed"]["late_min"] == pytest.approx(20.6, abs=0.1)


def test_fixture_scope_fixed_dominates():
    doc = build_recovery_matrix()
    rows = {x["action"]: x for x in _rows(doc, "fixture")}
    assert rows["fixed"]["makespan_min"] == pytest.approx(220.6, abs=0.1)
    assert rows["fixed"]["late_min"] == 0.0
    assert rows["fixed"]["pareto"] is True
    assert rows["reroute"]["pareto"] is False
    assert rows["reserve"]["pareto"] is False
    r = _rec(doc, "fixture")
    assert r["due_first"] == "fixed"
    assert r["flow_first"] == "fixed"
    assert r["pareto"] == ["fixed"]
    assert "先判范围" in doc["comparison"]["finding"]


def test_writer_outputs_matrix_rows(tmp_path):
    doc = build_recovery_matrix()
    paths = write_recovery_matrix(doc, tmp_path)
    loaded = json.loads((tmp_path / "recovery_matrix.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == doc["schema"]
    html = (tmp_path / "recovery_matrix.html").read_text(encoding="utf-8")
    assert "恢复策略矩阵" in html
    assert "Pareto" in html
    with (tmp_path / "recovery_matrix.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 9
    assert {r["scope"] for r in rows} == {"network", "power", "fixture"}
    assert paths["json"].endswith("recovery_matrix.json")
