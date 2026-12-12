import math

from industry40.pm_policy import (BETA, CM_CNY, CURRENT_INTERVAL_H, ETA_H,
                                  HOURS_PER_YEAR, PM_CNY, build_pm_policy,
                                  cost_rate, evaluate_interval, mean_life,
                                  optimize, run_to_failure)


def test_interval_cost_matches_hand_calc():
    r = cost_rate(72.0)
    h = (72.0 / ETA_H) ** BETA
    expect = (PM_CNY + CM_CNY * h) / (72.0 + 0.5 + 4.0 * h)
    assert abs(r - expect) < 1e-9
    row = evaluate_interval(72.0)
    assert row["interval_h"] == CURRENT_INTERVAL_H
    assert abs(row["annual_cost_cny"] - r * HOURS_PER_YEAR) <= 1.0
    assert 0 < row["availability_pct"] < 100


def test_optimal_beats_current_and_run_to_failure():
    doc = build_pm_policy()
    opt, cur, rtf = doc["optimal"], doc["current"], doc["run_to_failure"]
    assert opt["cost_rate_cny_per_h"] < cur["cost_rate_cny_per_h"]
    assert opt["cost_rate_cny_per_h"] < rtf["cost_rate_cny_per_h"]
    assert 100 <= opt["interval_h"] <= 200
    assert doc["comparison"]["saving_cny_per_year"] > 0
    assert opt["availability_pct"] > cur["availability_pct"]


def test_higher_failure_cost_shortens_interval():
    for beta in (1.8, 2.5, 3.2):
        cheap = optimize(beta=beta, cm_cny=8_000.0)
        dear = optimize(beta=beta, cm_cny=30_000.0)
        assert dear["interval_h"] < cheap["interval_h"]


def test_counts_and_mean_life_consistent():
    row = evaluate_interval(120.0)
    assert abs(row["pm_per_year"] * 120.0 - HOURS_PER_YEAR) < 0.5
    h = (120.0 / ETA_H) ** BETA
    assert abs(row["failures_per_year"] - h * row["pm_per_year"]) < 5e-4
    assert row["stops_per_year"] > row["pm_per_year"] > 0
    life = mean_life()
    assert abs(life - ETA_H * math.gamma(1 + 1 / BETA)) < 1e-9
    rtf = run_to_failure()
    assert abs(rtf["mean_life_h"] - life) < 0.1
    assert rtf["pm_per_year"] == 0
