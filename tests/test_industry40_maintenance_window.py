from industry40.maintenance_window import build_maintenance_window


def test_maintenance_base_and_clean_start():
    doc = build_maintenance_window()
    assert doc["schema"] == "plc-scara/maintenance-window/1.0"
    assert doc["base"]["single_wall_clock_min"] == 379.6
    assert doc["base"]["single_slack_min"] == 4.4
    assert doc["clean_start_min"] == 294


def test_maintenance_position_matters():
    rows = {x["at_min"]: x for x in build_maintenance_window()["positions"]}
    assert rows[0.0]["late_orders"] == 1
    assert rows[0.0]["late_min"] == 24.0
    assert rows[0.0]["late_order_ids"] == ["WO-DEMO-003"]
    assert rows[300.0]["late_orders"] == 0
    assert rows[300.0]["wall_clock_min"] == 409.7
    assert rows[300.0]["overtime_min"] == 25.7


def test_maintenance_duration_edge():
    doc = build_maintenance_window()
    scan = {x["duration_min"]: x for x in doc["duration_scan"]}
    assert scan[10.0]["early"]["late_min"] == 4.0
    assert scan[30.0]["early"]["late_min"] == 24.0
    assert scan[30.0]["tail"]["late_orders"] == 0
    assert scan[45.0]["tail"]["late_orders"] == 1
    assert scan[45.0]["tail"]["late_min"] == 4.7


def test_maintenance_dual_absorbs_and_finding():
    doc = build_maintenance_window()
    assert doc["dual_early"]["late_orders"] == 0
    assert doc["dual_early"]["wall_clock_min"] == 225.6
    assert "没有 30 min 的空档" in doc["finding"]
    assert any("维护窗内单元完全停机" in b for b in doc["boundaries"])
