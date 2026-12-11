from industry40.ctp_quote import build_quote


def test_ctp_deterministic_looks_feasible():
    doc = build_quote()
    assert doc["schema"] == "plc-scara/ctp-quote/1.0"
    det = doc["deterministic"]
    assert det["base_load_min"] == 379.7
    assert det["base_late_orders"] == 0
    assert det["inquiry_start_min"] == 480.0
    assert det["inquiry_end_min"] == 511.5
    assert det["inquiry_slack_min"] == 28.5


def test_ctp_requested_due_only_57_6pct():
    doc = build_quote()
    req = doc["requested_service"]
    assert req["due_min"] == 540.0
    assert req["inquiry_on_time_pct"] == 57.6
    assert req["existing_on_time_pct"] == 57.6
    assert doc["quote"]["meets_90pct"] is False


def test_ctp_90_and_95_thresholds():
    t = build_quote()["thresholds"]
    assert t["target_90"]["due_min"] == 605.3
    assert t["target_95"]["due_min"] == 608.6
    assert t["target_90"]["recommended_due_min"] == 610
    assert t["target_90"]["service_at_recommended_pct"] == 97.0
    assert t["target_95"]["recommended_due_min"] == 610
    assert build_quote()["quote"]["gap_vs_requested_min"] == 70


def test_ctp_curve_monotonic_and_recommendation():
    doc = build_quote()
    curve = doc["curve"]
    vals = [x["inquiry_on_time_pct"] for x in curve]
    assert vals == sorted(vals)
    assert curve[0]["due_min"] == 510
    assert curve[-1]["due_min"] == 660
    points = {x["due_min"]: x["inquiry_on_time_pct"] for x in curve}
    assert points[605.0] == 89.6
    assert points[610.0] == 97.0
    assert doc["quote"]["recommended_due_min"] == 610
    assert "不能按 90% 承诺" in doc["quote"]["verdict"]
