from industry40.decision_cockpit import build_decision_cockpit


def test_constraint_is_capacity_gap():
    doc = build_decision_cockpit()
    c = doc["constraint"]
    assert c["bottleneck"] == "capacity"
    assert (c["capacity_pcs_per_shift"], c["demand_pcs_per_shift"], c["gap_pcs"]) == (4919, 5100, 181)
    assert c["gap_pct"] == 3.55
    assert c["annual_lost_contribution_cny"] == 135750.0
    assert "产能" in c["statement"]


def test_rank_and_top_action():
    doc = build_decision_cockpit()
    assert doc["levers"][0]["key"] == "plan_stop"
    assert doc["tiers"]["now"] == ["plan_stop", "release_pull"]
    t = doc["top_action"]
    assert (t["key"], t["payback_months"], t["residual_gap_pcs"]) == ("plan_stop", 1.8, 1)
    assert t["capex_cny"] == 20000.0
    assert doc["bundle"]["annual_carrying_saving_cny"] == 4048.0
    assert doc["bundle"]["one_off_cash_release_cny"] == 22490.0


def test_exclusive_groups_and_not_additive():
    doc = build_decision_cockpit()
    groups = {g["group"]: g for g in doc["exclusive_groups"]}
    assert groups["capacity_gap"]["pick"] == "plan_stop"
    assert "second_machine" in groups["capacity_gap"]["members"]
    assert groups["planned_stop"]["pick"] == "plan_stop"
    assert "setup_5min" in groups["planned_stop"]["members"]
    caps = [x["gain_value"] for x in doc["levers"]
            if x["key"] in ("plan_stop", "performance", "quality_loss", "availability")]
    assert sum(caps) == 478
    assert "不能相加" in doc["not_additive"]
    assert "封顶" in doc["finding"]


def test_demand_scenarios_and_release_value():
    doc = build_decision_cockpit()
    sc = {x["demand_per_shift"]: x for x in doc["scenarios"]}
    assert sc[5100]["second_machine_payback_months"] == 49.7
    assert sc[5500]["second_machine_payback_months"] == 13.2
    assert sc[6000]["second_machine_payback_months"] == 6.9
    assert "差 103 件" in sc[5500]["verdict"]
    pull = next(x for x in doc["levers"] if x["key"] == "release_pull")
    assert pull["tier"] == "now" and pull["capex_cny"] == 0.0
    assert "-1,874" in pull["non_financial_gain"] and "-131" in pull["non_financial_gain"]
    en = next(x for x in doc["levers"] if x["key"] == "data_freshness")
    assert en["tier"] == "enabler" and en["annual_gain_cny"] is None
