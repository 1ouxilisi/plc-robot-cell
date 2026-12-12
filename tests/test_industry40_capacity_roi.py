from industry40.capacity_roi import (
    CAPACITY_1,
    DEMAND_PER_SHIFT,
    SHORTFALL,
    build_capacity_roi,
)


def test_single_machine_capacity_and_shortfall():
    doc = build_capacity_roi()
    src = doc["source"]
    assert CAPACITY_1 == 4919
    assert src["capacity_1"] == 4919
    assert src["capacity_2"] == 9838
    assert DEMAND_PER_SHIFT == 5100
    assert SHORTFALL == 181
    assert doc["source"]["shortfall_pcs"] == 181


def test_second_machine_payback():
    doc = build_capacity_roi()
    buy = doc["cases"][0]
    assert buy["incremental_pcs_per_shift"] == 181
    assert buy["annual_incremental_pcs"] == 45250
    assert buy["annual_net_cny"] == 108750
    assert buy["payback_months"] == 49.7
    assert buy["within_24m"] is False


def test_plan_stop_is_faster_than_second_machine():
    doc = build_capacity_roi()
    buy, stop = doc["cases"]
    assert stop["incremental_pcs_per_shift"] == 180
    assert stop["payback_months"] == 1.8
    assert stop["within_24m"] is True
    assert stop["payback_months"] * 10 < buy["payback_months"]
    assert doc["comparison"]["second_vs_stop_ratio"] >= 20.0


def test_demand_and_margin_sensitivity():
    doc = build_capacity_roi()
    demand = {x["demand_per_shift"]: x for x in doc["demand_scan"]}
    assert demand[5255]["payback_months"] == 24.0
    assert demand[5255]["within_24m"] is True
    assert demand[5100]["payback_months"] > 24.0
    assert demand[7000]["payback_months"] < demand[6000]["payback_months"] < demand[5500]["payback_months"]
    margins = [x["payback_months"] for x in doc["margin_scan"]]
    assert margins == sorted(margins, reverse=True)
    assert margins[0] > 200.0
    assert margins[-1] < 25.0
    assert doc["comparison"]["demand_for_24m"] == 5255
