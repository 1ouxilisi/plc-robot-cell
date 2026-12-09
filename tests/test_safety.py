"""安全评估计算测试。"""
from __future__ import annotations

from safety.assessment import CHAIN, assess, series_mttfd


def test_series_mttfd():
    assert series_mttfd([100.0, 100.0]) == 50.0


def test_safety_functions_meet_plr():
    data = assess()
    by_id = {f["sf_id"]: f for f in data["functions"]}
    for sf in ("SF1", "SF2"):
        assert by_id[sf]["pl"] == "d"
        assert by_id[sf]["pl_ok"] is True
        assert by_id[sf]["pfhd_per_h"] < 1e-6
    assert by_id["SF3"]["pl_ok"] is None  # 过程保护，不声明 PL


def test_response_time_budget():
    assert CHAIN.total_ms == 120.0
    assert CHAIN.margin_ms >= 100.0


def test_safety_distance_margin():
    assert CHAIN.safety_distance_mm < CHAIN.fence_distance_mm
    assert CHAIN.distance_margin_mm > 200.0
    assert 0 < CHAIN.braking_arc_mm < 200.0
