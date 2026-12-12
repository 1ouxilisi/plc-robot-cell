from industry40.min_lot import build_min_lot


def test_generic_break_even_by_product():
    doc = build_min_lot()
    got = {x["product"]: x["break_even_pcs"] for x in doc["products"]}
    assert got == {"PLATE-01": 143, "PLATE-02": 133, "PLATE-03": 151}
    assert doc["products"][0]["opportunity_cny"] == 429.0
    assert doc["products"][1]["opportunity_cny"] == 399.0


def test_pair_specific_threshold():
    doc = build_min_lot()
    pair = next(x for x in doc["pairs"] if x["from"] == "PLATE-02" and x["to"] == "PLATE-01")
    assert pair["setup_min"] == 8
    assert pair["break_even_pcs"] == 115
    assert pair["opportunity_cny"] == 345.0
    assert pair["sample_100_net_cny"] == -45.0


def test_same_100_pcs_can_flip_by_setup_time():
    doc = build_min_lot()
    bad, good, unknown, current = doc["cases"]
    assert bad["net_cny"] == -45.0 and bad["above_break_even"] is False
    assert good["net_cny"] == 99.0 and good["above_break_even"] is True
    assert unknown["break_even_pcs"] == 143 and unknown["net_cny"] == -129.0
    assert current["qty"] == 600 and current["net_cny"] == 1455.0
    assert current["above_break_even"] is True


def test_setup_sensitivity_monotonic():
    doc = build_min_lot()
    rows = {x["setup_min"]: x for x in doc["setup_sensitivity"]}
    assert rows[5]["p01_break_even"] == 72
    assert rows[8]["p01_break_even"] == 115
    assert rows[10]["p01_break_even"] == 143
    assert rows[15]["p01_break_even"] == 215
    thresholds = [rows[s]["p02_break_even"] for s in (5, 8, 10, 15)]
    assert thresholds == sorted(thresholds)
