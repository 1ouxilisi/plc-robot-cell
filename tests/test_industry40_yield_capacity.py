from industry40.yield_capacity import build_yield_capacity


def test_yield_capacity_shape_and_source():
    doc = build_yield_capacity()
    assert doc["schema"] == "plc-scara/yield-capacity/1.0"
    src = doc["source"]
    assert src["placed"] == 143
    assert src["good"] == 140
    assert src["fpy_pct"] == 97.9
    assert src["good_uph"] == 840.0


def test_good_view_adds_hidden_gap():
    c = build_yield_capacity()["comparison"]["current"]
    assert c["placed_required"] == 5218
    assert c["extra_placed_pcs"] == 118
    assert c["load_gross_min"] == 396.6
    assert c["load_good_min"] == 404.9
    assert c["hidden_gap_min"] == 8.3
    assert c["gap_over_shift_min"] == 20.9
    assert c["verdict"] == "单台不可行"


def test_setup5_still_short_at_current_yield():
    c = build_yield_capacity()["comparison"]
    sens = {x["setup_min"]: x for x in c["setup_sensitivity"]}
    assert sens[5.0]["load_min"] == 384.9
    assert sens[5.0]["gap_min"] == 0.9
    assert sens[5.0]["verdict"] == "单台不可行"
    assert c["breakeven"]["setup10"]["good_max"] == 4807
    assert c["breakeven"]["setup5"]["good_max"] == 5087


def test_yield_and_setup_must_move_together():
    c = build_yield_capacity()["comparison"]
    th = c["thresholds"]
    assert th["fpy_needed_at_setup5_pct"] == 98.13
    assert th["setup_needed_at_current_fpy_min"] == 4.79
    by = {x["fpy_pct"]: x for x in c["yield_sensitivity_at_setup5"]}
    assert by[97.9]["verdict"] == "单台不可行"
    assert by[98.5]["verdict"] == "单台可行"
