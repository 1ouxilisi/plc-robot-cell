from industry40.insertion_cost import build_insertion_cost


def test_insertion_five_positions_and_tail():
    doc = build_insertion_cost()
    assert doc["schema"] == "plc-scara/insertion-cost/1.0"
    assert len(doc["positions"]) == 5
    tail = doc["positions"][4]
    assert tail["policy"] == "tail"
    assert tail["deterministic"]["inquiry_start_min"] == 480.0
    assert tail["deterministic"]["inquiry_end_min"] == 511.5
    assert tail["deterministic"]["inquiry_late_min"] == 31.5
    assert tail["deterministic"]["existing_late_orders"] == 0


def test_insertion_same_family_costs_one_order():
    same = build_insertion_cost()["positions"][3]
    assert same["policy"] == "after_003"
    assert same["deterministic"]["inquiry_end_min"] == 325.4
    assert same["deterministic"]["existing_late_orders"] == 1
    assert same["deterministic"]["existing_late_min"] == 139.7
    assert same["deterministic"]["total_load_min"] == 411.2


def test_insertion_pareto_and_no_harm_due():
    doc = build_insertion_cost()
    assert doc["pareto_positions"] == [3, 4]
    cmp = doc["comparison"]
    assert cmp["no_harm_due_min"] == 511.5
    assert cmp["gap_vs_requested_min"] == 31.5
    assert cmp["same_family_setup_saving_min"] == 6.0


def test_insertion_service_rates_and_recommendation():
    doc = build_insertion_cost()
    tail, same = doc["comparison"]["tail"], doc["comparison"]["same_family"]
    assert tail["inquiry_on_time_pct"] == 2.8
    assert tail["existing_on_time_pct"] == 57.6
    assert same["inquiry_on_time_pct"] == 99.8
    assert same["existing_on_time_pct"] == 6.0
    assert "不能同时成立" in doc["comparison"]["recommendation"]
    assert "WO-DEMO-004" in doc["comparison"]["recommendation"]
