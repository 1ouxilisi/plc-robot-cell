from industry40.setup_learning import (FLOOR_MIN, T1_MIN, UPH, build_setup_learning,
                                       effective_time, retention, scenario,
                                       unit_time)


def test_learning_curve_falls_to_floor():
    assert unit_time(1) == T1_MIN
    assert unit_time(5) < unit_time(1)
    assert unit_time(500) >= FLOOR_MIN
    assert unit_time(5000) == FLOOR_MIN


def test_forgetting_grows_with_gap():
    assert retention(2.0) > retention(24.0) > retention(168.0)
    assert effective_time(100, 2.0) < effective_time(100, 24.0)
    assert effective_time(100, 24.0) < effective_time(100, 168.0)
    assert effective_time(100, 1e6) > T1_MIN - 1e-6


def test_frequent_changeovers_retain_more():
    fast = scenario("4 次/日", 4.0, 2.0)
    slow = scenario("1 次/周", 1.0 / 6.0, 168.0)
    assert fast["steady_avg_min"] < slow["steady_avg_min"]
    assert fast["threshold_pcs"] < slow["threshold_pcs"]
    assert fast["annual_saved_h"] > slow["annual_saved_h"]


def test_threshold_and_tau_sensitivity():
    doc = build_setup_learning()
    row = doc["scenarios"][0]
    assert abs(row["threshold_pcs"] - row["steady_avg_min"] * UPH / 60) <= 1
    sens = {x["tau_h"]: x["weekly_steady_min"] for x in doc["sensitivity"]}
    assert sens[72.0] > sens[168.0] > sens[336.0]
    assert doc["scenarios"][2]["steady_avg_min"] < doc["scenarios"][3]["steady_avg_min"]
