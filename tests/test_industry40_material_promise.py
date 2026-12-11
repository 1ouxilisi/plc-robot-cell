from industry40.material_promise import build_material_promise


def test_material_nominal_and_latest_zero():
    doc = build_material_promise()
    assert doc["schema"] == "plc-scara/material-promise/1.0"
    det = doc["deterministic"]
    assert det["nominal"]["late_orders"] == 0
    assert det["nominal"]["material_wait_min"] == 20.0
    assert det["latest_zero_late_receipt_min"] == 340
    assert det["buffer_vs_nominal_min"] == 20


def test_material_nominal_and_best_service():
    cmp = build_material_promise()["comparison"]
    assert cmp["nominal_on_time_pct"] == 57.2
    assert cmp["best_center_min"] == 220
    assert cmp["best_on_time_pct"] == 68.4
    assert cmp["delta_best_vs_nominal_pct"] == 11.2
    assert cmp["still_below_90"] is True


def test_material_curve_monotonic_and_waits():
    doc = build_material_promise()
    curve = doc["curve"]
    assert len(curve) == 7
    vals = [x["on_time_pct"] for x in curve]
    assert vals == sorted(vals, reverse=True)
    assert curve[0]["center_min"] == 220
    assert curve[-1]["center_min"] == 340
    assert curve[5]["avg_wait_min"] == 20.9
    assert curve[-1]["on_time_pct"] == 40.0


def test_material_finding_says_material_alone_not_enough():
    doc = build_material_promise()
    assert "仍不到 90%" in doc["comparison"]["finding"]
    assert "只比标称多 20 min" in doc["comparison"]["finding"]
    assert any("不排第二班" in b for b in doc["boundaries"])
