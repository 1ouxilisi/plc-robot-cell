from industry40.shift_pattern import (BASE_PCS, DEMAND_MISMATCH, build_shift_pattern,
                                      evaluate)


def test_three_shifts_is_not_triple():
    three = evaluate(3)
    assert three["capacity_pcs_per_day"] < 3 * BASE_PCS
    assert 2.7 < three["capacity_ratio_vs_single"] < 2.9
    assert three["handoff_loss_pcs"] > 0
    assert three["night_loss_pcs"] > 0
    assert three["maintenance_loss_pcs"] > 0
    assert (three["gross_pcs"] - three["handoff_loss_pcs"] - three["night_loss_pcs"]
            - three["maintenance_loss_pcs"]) == three["capacity_pcs_per_day"]


def test_unit_cost_is_u_shaped():
    one, two, three = evaluate(1), evaluate(2), evaluate(3)
    assert two["unit_cost_at_capacity"] < one["unit_cost_at_capacity"]
    assert two["unit_cost_at_capacity"] < three["unit_cost_at_capacity"]
    assert three["unit_cost_at_capacity"] > two["unit_cost_at_capacity"] * 1.05


def test_demand_mismatch_is_expensive():
    three = evaluate(3, demand=DEMAND_MISMATCH)
    one = evaluate(1, demand=DEMAND_MISMATCH)
    assert three["load_pct"] < 40
    assert three["unit_cost_at_demand"] > 0.8
    assert three["unit_cost_at_demand"] / one["unit_cost_at_demand"] > 2.5


def test_demand_bands_follow_capacity():
    doc = build_shift_pattern()
    bands = doc["demand_bands"]
    assert [b["shifts"] for b in bands] == [1, 2, 3]
    assert bands[0]["max_demand_pcs_per_day"] == evaluate(1)["capacity_pcs_per_day"]
    assert bands[1]["max_demand_pcs_per_day"] == evaluate(2)["capacity_pcs_per_day"]
    assert bands[2]["max_demand_pcs_per_day"] == evaluate(3)["capacity_pcs_per_day"]
    assert doc["comparison"]["third_shift_marginal_unit_cost"] > \
        doc["patterns"][1]["unit_cost_at_capacity"]
