from industry40.incoming_sampling import (ACCEPT, AQL_PCT, LOT, SAMPLE,
                                          acceptance_probability, aoq, ati,
                                          build_incoming_sampling, evaluate_plan,
                                          ltpd)


def test_oc_curve_falls_with_defect_rate():
    assert acceptance_probability(0.002) > acceptance_probability(0.01)
    assert acceptance_probability(0.01) > acceptance_probability(0.03)
    assert abs(acceptance_probability(AQL_PCT / 100) - 0.953) < 0.002
    assert 6.0 < ltpd() * 100 < 7.0


def test_aoq_peaks_then_falls():
    assert aoq(0.01) < aoq(0.03)
    assert aoq(0.05) < aoq(0.03)
    assert abs(aoq(0.01) * 100 - 0.89) < 0.02


def test_tightening_trades_acceptance_for_escapes():
    loose = evaluate_plan("80/2", 80, 2)
    tight = evaluate_plan("80/1", 80, 1)
    assert tight["pa_at_aql_pct"] < loose["pa_at_aql_pct"]
    assert tight["escapes_at_aql"] < loose["escapes_at_aql"]
    assert tight["ati_at_aql"] > loose["ati_at_aql"]


def test_capacity_and_cost_regimes():
    doc = build_incoming_sampling()
    cap = doc["capacity"]
    assert cap["full_inspection_shifts"] == 10.0
    assert cap["sample_inspection_shifts"] == 0.67
    assert cap["shifts_saved"] > 9
    cheapest = {x["defect_pct"]: x["cheapest"] for x in doc["cost"]}
    assert cheapest[0.5] == "免检"
    assert cheapest[1.0] == "抽检"
    assert cheapest[2.0] == "全检"
    assert ati(0.01) < LOT
    assert SAMPLE < LOT and ACCEPT >= 0
