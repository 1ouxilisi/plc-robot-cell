from industry40.config_scan import build_config_scan


def test_config_scan_shape():
    doc = build_config_scan()
    assert doc["schema"] == "plc-scara/config-scan/1.0"
    c = doc["comparison"]
    assert len(c["cases"]) == 54
    assert len(c["breakeven"]) == 6
    assert c["current"]["demand_pcs"] == 5100


def test_current_case_needs_second_cell():
    c = build_config_scan()["comparison"]
    cur = c["current"]
    assert cur["single_load_min"] == 396.6
    assert cur["single_over_min"] == 12.6
    assert cur["dual_load_min"] == 198.3
    assert cur["verdict"] == "需双台"


def test_setup_reduction_removes_second_cell():
    c = build_config_scan()["comparison"]
    sens = {x["setup_min"]: x for x in c["setup_sensitivity"]}
    assert sens[5.0]["load_min"] == 376.6
    assert sens[5.0]["verdict"] == "单台可行"
    assert sens[10.0]["load_min"] == 396.6
    assert sens[15.0]["verdict"] == "需双台"
    be = {x["changeovers"]: x for x in c["breakeven"]}
    assert be[4]["single_max"] == 4910
    assert be[4]["dual_max"] == 10410


def test_uph_sensitivity_moves_configuration_boundary():
    c = build_config_scan()["comparison"]
    rows = {(x["uph"], x["demand_pcs"]): x for x in c["uph_sensitivity"]}
    assert rows[(600.0, 4000)]["load_min"] == 440.0
    assert rows[(600.0, 4000)]["verdict"] == "需双台"
    assert rows[(700.0, 4000)]["load_min"] == 382.9
    assert rows[(700.0, 4000)]["verdict"] == "单台可行"
    assert rows[(858.0, 4000)]["verdict"] == "单台可行"
