from industry40.schedule_risk import build_schedule_risk


def test_schedule_risk_shape_and_deterministic_base():
    doc = build_schedule_risk()
    assert doc["schema"] == "plc-scara/schedule-risk/1.0"
    assert doc["deterministic_recommended"] == "balanced"
    assert len(doc["plans"]) == 3
    by = {p["name"]: p for p in doc["plans"]}
    assert by["balanced"]["deterministic"]["load_min"] == 379.7
    assert by["balanced"]["deterministic"]["late_orders"] == 0
    assert doc["assumptions"]["trials"] == 500


def test_balanced_has_only_57pct_all_on_time():
    by = {p["name"]: p for p in build_schedule_risk()["plans"]}
    bal = by["balanced"]["risk"]
    assert bal["on_time_pct"] == 57.2
    assert bal["p95_max_late_min"] == 24.5
    assert bal["expected_late_orders"] == 0.52
    assert bal["feasible_pct"] == 57.4


def test_edd_beats_balanced_under_same_disturbance():
    c = build_schedule_risk()["comparison"]
    by = {p["name"]: p for p in build_schedule_risk()["plans"]}
    assert by["edd"]["risk"]["on_time_pct"] == 80.8
    assert by["edd"]["risk"]["p95_max_late_min"] == 19.5
    assert c["best_on_time"] == "edd"
    assert c["delta_vs_balanced_pct"] == 23.6
    assert by["setup_min"]["risk"]["on_time_pct"] == 0.0


def test_on_time_probability_falls_with_cycle_variance():
    sens = {x["uph_sigma_pct"]: x["plans"] for x in build_schedule_risk()["sensitivity"]}
    assert sens[2.0]["balanced"]["on_time_pct"] == 69.4
    assert sens[5.0]["balanced"]["on_time_pct"] == 57.2
    assert sens[8.0]["balanced"]["on_time_pct"] == 52.2
    assert sens[2.0]["edd"]["on_time_pct"] > sens[2.0]["balanced"]["on_time_pct"]
    assert sens[8.0]["setup_min"]["on_time_pct"] == 0.0
