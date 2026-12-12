from industry40.skills_matrix import (MATRICES, added_pairs, build_skills_matrix,
                                      coverage, missing_probability)


def test_single_points_are_counted():
    cur = coverage(MATRICES["现状"])
    assert cur["setup"] == 1 and cur["first_piece"] == 1 and cur["troubleshooting"] == 1
    two = coverage(MATRICES["两深覆盖"])
    assert two["setup"] == 2 and two["troubleshooting"] == 2
    assert min(two.values()) >= 2


def test_missing_probability_falls_with_cross_training():
    cur = missing_probability(MATRICES["现状"])
    two = missing_probability(MATRICES["两深覆盖"])
    three = missing_probability(MATRICES["三深覆盖"])
    assert 0.07 < cur < 0.09
    assert 0.002 < two < 0.005
    assert three < two
    assert added_pairs(MATRICES["两深覆盖"]) == 4
    assert added_pairs(MATRICES["三深覆盖"]) == 9


def test_two_deep_pays_back_but_three_deep_does_not():
    doc = build_skills_matrix()
    cur, two, three = doc["states"]
    assert two["payback_months"] < 12
    assert three["payback_months"] > 24
    assert two["annual_saved_vs_prev"] > 90_000
    assert three["annual_saved_vs_prev"] < 5_000


def test_absence_sensitivity_orders():
    doc = build_skills_matrix()
    cur = [x["current_missing_pct"] for x in doc["sensitivity"]]
    two = [x["two_deep_missing_pct"] for x in doc["sensitivity"]]
    assert cur == sorted(cur)
    assert two == sorted(two)
    assert all(c > t for c, t in zip(cur, two))
