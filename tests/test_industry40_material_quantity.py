from industry40.material_quantity import build_material_quantity


def test_material_quantity_thresholds():
    doc = build_material_quantity()
    assert doc["schema"] == "plc-scara/material-quantity/1.0"
    th = doc["thresholds"]
    assert th["bom_receipt_qty"] == 1200
    assert th["safety_at_bom_qty"] == 82
    assert th["safety_used_at_bom_qty"] == 118
    assert th["receipt_for_full_safety_qty"] == 1318
    assert th["receipt_for_order_only_qty"] == 1118


def test_material_quantity_bom_case():
    rows = {x["receipt_qty"]: x for x in build_material_quantity()["cases"]}
    bom = rows[1200]
    assert bom["short_good_qty"] == 0
    assert bom["fill_rate_pct"] == 100.0
    assert bom["safety_remaining_qty"] == 82
    assert bom["meets_good_demand"] is True


def test_material_quantity_shortage_case():
    rows = {x["receipt_qty"]: x for x in build_material_quantity()["cases"]}
    low = rows[1000]
    assert low["short_placed_qty"] == 118
    assert low["short_good_qty"] == 116
    assert low["fill_rate_pct"] == 97.7
    assert low["safety_remaining_qty"] == 0
    assert low["meets_good_demand"] is False


def test_material_quantity_full_safety_case_and_finding():
    doc = build_material_quantity()
    rows = {x["receipt_qty"]: x for x in doc["cases"]}
    full = rows[1318]
    assert full["safety_remaining_qty"] == 200
    assert full["fill_rate_pct"] == 100.0
    assert "按 BOM 买 1,200 套" in doc["finding"]
    assert "到料须 ≥1,318 套" in doc["finding"]
    assert any("不做到货时间" in b for b in doc["boundaries"])
