from industry40.cockpit_lab import build_cockpit_lab, evaluate, render_lab_html


def test_default_matches_decision_cockpit():
    e = evaluate()
    assert e["constraint"]["gap_pcs"] == 181
    assert e["top_action"]["key"] == "plan_stop"
    assert e["top_action"]["payback_months"] == 1.8
    assert e["top_action"]["annual_gain_cny"] == 135000
    pull = next(x for x in e["levers"] if x["key"] == "release_pull")
    assert pull["annual_gain_cny"] == 4048
    assert next(x for x in e["levers"] if x["key"] == "performance")["gain_value"] == 128
    assert next(x for x in e["levers"] if x["key"] == "quality")["gain_value"] == 111


def test_capacity_edges():
    assert evaluate(4900)["top_action"]["key"] == "release_pull"
    assert evaluate(4900)["constraint"]["gap_pcs"] == -19
    assert evaluate(4900)["constraint"]["annual_lost_contribution_cny"] == 0
    assert evaluate(4919)["top_action"]["key"] == "release_pull"
    assert evaluate(4919)["constraint"]["gap_pcs"] == 0


def test_second_machine_switch():
    assert evaluate(5255)["top_action"]["key"] == "plan_stop"
    assert evaluate(5500)["top_action"]["key"] == "second_machine"
    assert evaluate(5500)["top_action"]["payback_months"] == 13.2
    assert evaluate(6000)["top_action"]["payback_months"] == 6.9


def test_thresholds_and_lab_html():
    e = evaluate()
    assert e["thresholds"]["second_24m_margin_cny"] == 5.57
    assert e["thresholds"]["plan_12m_margin_cny"] == 0.44
    assert e["thresholds"]["demand_at_margin3_pcs"] == 5255
    assert evaluate(5100, 1.0)["top_action"]["payback_months"] == 5.3
    assert evaluate(5100, 0.5)["top_action"]["payback_months"] == 10.7
    html = render_lab_html(build_cockpit_lab())
    assert 'type="range"' in html and "function evaluate" in html
    assert 'id="thresholds"' in html
    assert "SECOND_CAPEX/2 + SECOND_MAINT" in html


def test_setup_time_eats_capacity():
    from industry40.cockpit_lab import capacity_pcs
    assert capacity_pcs(10) == 4919
    assert round(capacity_pcs(40), 1) == 4605.0
    e = evaluate(5200, 3.0, 40.0)
    assert e["constraint"]["gap_pcs"] == 595
    assert e["top_action"]["key"] == "second_machine"
