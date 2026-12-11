from industry40.rework_promise import build_rework_promise


def test_rework_units_and_share():
    doc = build_rework_promise()
    assert doc["schema"] == "plc-scara/rework-promise/1.0"
    assert doc["source"]["placed_required"] == 5218
    assert doc["source"]["rework_share_pct"] == 2.1
    assert doc["cases"][0]["rework_units"] == 110


def test_rework_single_station_scenarios():
    rows = {x["rework_min_per_pc"]: x for x in build_rework_promise()["cases"]}
    assert rows[2.0]["load_min"] == 220.0 and rows[2.0]["fit_in_shift"] is True
    assert rows[3.0]["load_min"] == 330.0 and rows[3.0]["fit_in_shift"] is True
    assert rows[4.0]["load_min"] == 440.0
    assert rows[4.0]["over_min"] == 56.0
    assert rows[4.0]["short_units"] == 14
    assert rows[4.0]["fit_in_shift"] is False
    assert rows[6.0]["over_min"] == 276.0


def test_rework_thresholds():
    th = build_rework_promise()["thresholds"]
    assert th["max_rework_min_per_pc"] == 3.49
    assert th["max_rework_share_pct"] == 1.84
    assert th["stations_needed_at_4min"] == 2


def test_rework_two_station_fits_and_finding():
    doc = build_rework_promise()
    two = doc["two_station_at_4min"]
    assert two["per_station_load_min"] == 220.0
    assert two["fit_in_shift"] is True
    assert "返修不是免费的" in doc["finding"]
    assert any("返修工位独立于主单元" in b for b in doc["boundaries"])
