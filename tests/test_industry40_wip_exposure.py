from industry40.wip_exposure import build_wip_exposure


def test_policy_wip_and_suspects():
    doc = build_wip_exposure()
    assert [x["suspect_pcs"] for x in doc["policies"]] == [2530, 1477, 656]
    assert [x["peak_wip_pcs"] for x in doc["policies"]] == [5100, 2400, 1800]


def test_containment_minutes():
    doc = build_wip_exposure()
    assert [x["containment_min"] for x in doc["policies"]] == [177.0, 103.3, 45.9]
    assert doc["policies"][0]["peak_containment_min"] == 356.6
    assert doc["comparison"]["containment_reduction_min"] == 131.1


def test_inventory_value_and_carrying_cost():
    doc = build_wip_exposure()
    assert [x["inventory_value_cny"] for x in doc["policies"]] == [30366.0, 17725.0, 7876.0]
    assert [x["carrying_cost_cny_per_year"] for x in doc["policies"]] == [5466.0, 3191.0, 1418.0]
    assert doc["comparison"]["freed_inventory_value_cny"] == 22490.0
    assert doc["comparison"]["saved_carrying_cost_cny_per_year"] == 4048.0


def test_finding_is_about_quality_not_cash():
    doc = build_wip_exposure()
    assert doc["comparison"]["avg_wip_reduction_pct"] == 74.1
    assert doc["comparison"]["suspect_reduction_pcs"] == 1874
    assert "质量围堵" in doc["finding"]
    assert "不在资金占用" in doc["finding"]
