from industry40.loss_portfolio import build_loss_portfolio


def test_loss_minutes_from_baseline():
    doc = build_loss_portfolio()
    m = doc["loss_minutes"]
    assert m["planned_stop"] == 12.6
    assert m["performance"] == 8.9
    assert m["quality"] == 7.8
    assert m["availability"] == 4.1


def test_recovered_pieces_and_annual_contribution():
    doc = build_loss_portfolio()
    got = {x["key"]: x for x in doc["levers"]}
    assert got["planned_stop"]["recovered_pcs_per_shift"] == 180
    assert got["performance"]["recovered_pcs_per_shift"] == 128
    assert got["quality"]["recovered_pcs_per_shift"] == 111
    assert got["availability"]["recovered_pcs_per_shift"] == 59
    assert got["planned_stop"]["annual_contribution_cny"] == 135000.0
    assert got["availability"]["annual_contribution_cny"] == 44250.0


def test_twelve_month_capex_ceiling_and_order():
    doc = build_loss_portfolio()
    assert [x["key"] for x in doc["levers"]] == [
        "planned_stop", "performance", "quality", "availability"]
    assert [x["max_capex_12m_cny"] for x in doc["levers"]] == [
        135000.0, 96000.0, 83250.0, 44250.0]


def test_total_and_finding():
    doc = build_loss_portfolio()
    assert doc["total_recovered_pcs_per_shift"] == 478
    assert doc["total_annual_contribution_cny"] == 358500.0
    assert "先做计划停机" in doc["finding"]
    assert "不是主战场" in doc["finding"]
