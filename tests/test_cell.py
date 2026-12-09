"""单元仿真集成测试：握手、计数、抖动过滤、故障恢复、确定性。"""
from __future__ import annotations

from cell.simulate import SimConfig, Simulation


def run(duration=90, **kwargs):
    sim = Simulation(SimConfig(duration=duration, record_timeline=False, **kwargs))
    result = sim.run()
    return sim, result


def test_baseline_produces_parts_with_correct_counts():
    sim, result = run(duration=90, seed=3, fault_rate=0.0, defect_rate=0.0)
    assert result["counts"]["placed"] >= 18
    assert result["counts"]["scrap"] == 0
    assert result["counts"]["good"] == result["counts"]["placed"]
    assert all(p["bin"] == "A" for p in sim.cell.state.placements)
    assert result["cycle"]["max_s"] - result["cycle"]["min_s"] < 0.01
    assert result["final_counters"]["C1"] >= result["counts"]["placed"] - 1


def test_defect_part_goes_to_rework_bin():
    sim, result = run(duration=90, seed=11, fault_rate=0.0, defect_rate=0.3)
    bins = {p["bin"] for p in sim.cell.state.placements}
    assert "B" in bins and "A" in bins
    assert result["counts"]["rework"] > 0


def test_sensor_chatter_is_filtered():
    _, clean = run(duration=90, seed=5, fault_rate=0.0, defect_rate=0.0, chatter_per_s=0.0)
    _, noisy = run(duration=90, seed=5, fault_rate=0.0, defect_rate=0.0, chatter_per_s=0.3)
    assert noisy["counts"]["chatter_events"] > 10
    assert noisy["counts"]["placed"] >= 1
    # 抖动只造成至多一两个节拍的延迟，不应产生虚假启动或错误计数
    assert abs(noisy["counts"]["placed"] - clean["counts"]["placed"]) <= 2


def test_robot_fault_is_recovered():
    sim, result = Simulation(
        SimConfig(duration=150, seed=9, fault_rate=0.08, defect_rate=0.0, record_timeline=False)
    ), None
    result = sim.run()
    assert result["counts"]["faults"] >= 1
    assert result["faults"]["mttr_s"] < 6
    assert result["counts"]["placed"] > 10
    assert result["oee"]["availability"] < 1.0


def test_simulation_is_deterministic():
    _, a = run(duration=60, seed=21, fault_rate=0.02, defect_rate=0.05)
    _, b = run(duration=60, seed=21, fault_rate=0.02, defect_rate=0.05)
    assert a["counts"] == b["counts"]
    assert a["cycle"]["p50_s"] == b["cycle"]["p50_s"]


def test_estop_stops_line_and_requires_restart():
    sim, result = run(duration=200, seed=13, fault_rate=0.0, defect_rate=0.0,
                      estop_at=100.0, estop_hold=3.0)
    assert result["counts"]["faults"] >= 1
    intervals = result["faults"]["intervals"]
    assert intervals and 100 <= intervals[0][0] <= 102
    assert result["counts"]["placed"] > 20
