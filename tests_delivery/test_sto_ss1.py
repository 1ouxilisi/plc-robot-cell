"""STO / SS1 时序模型：4 个用例 + 双通道差动。"""
from industrial_delivery.sto_ss1 import build_report, build_stop


def test_sto_torque_off_within_30ms():
    doc = build_stop("sto")
    r = doc["result"]
    assert r["torque_off_ms"] == 30.0
    assert r["stop_ms"] == 120.0
    assert r["within_120ms"] is True
    assert doc["boundary"].startswith("时序仿真")


def test_ss1_decel_then_sto():
    doc = build_stop("ss1")
    ids = [e["id"] for e in doc["events"]]
    assert ids == ["t0", "debounce", "relay", "ss1_decel", "ss1_decel_end", "sto"]
    assert doc["result"]["torque_off_ms"] == 120.0


def test_channel_discrepancy_detected():
    doc = build_stop("ss1", channel_skew_ms=20.0)
    assert doc["result"]["channel_discrepancy"] is True
    assert doc["result"]["discrepancy_detected"] is True
    assert doc["result"]["within_120ms"] is False   # 晚 20 ms，如实标超时


def test_decel_timeout_flagged():
    doc = build_stop("ss1", decel_ms=130.0)
    assert doc["result"]["within_120ms"] is False
    assert doc["result"]["safe_state"] is True


def test_report_four_cases():
    rep = build_report()
    assert rep["summary"]["total"] == 4
    assert rep["summary"]["within_120ms"] == 2
    assert rep["summary"]["discrepancy_detected"] == 1
    assert rep["summary"]["all_stopped"] is True
