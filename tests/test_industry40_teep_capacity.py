from industry40.teep_capacity import build_teep_capacity


def test_teep_and_oee_difference():
    doc = build_teep_capacity()
    assert doc["schema"] == "plc-scara/teep-capacity/1.0"
    assert doc["teep"]["oee_pct"] == 94.6
    assert doc["teep"]["teep_pct"] == 75.7
    assert doc["teep"]["planned_stop_min"] == 96.0
    assert doc["teep"]["productive_min"] == 363.2


def test_single_machine_gap():
    sm = build_teep_capacity()["single_machine"]
    assert sm["load_min"] == 396.6
    assert sm["over_min"] == 12.6
    assert sm["stop_needed_min"] == 83.4
    assert sm["stop_saving_min"] == 12.6
    assert sm["capacity_at_384_pcs"] == 4938
    assert sm["short_at_384_pcs"] == 162


def test_planned_stop_scan():
    scan = {x["planned_stop_min"]: x for x in build_teep_capacity()["scan"]}
    assert scan[96.0]["single_feasible"] is False
    assert scan[96.0]["short_pcs"] == 162
    assert scan[85.0]["single_feasible"] is False
    assert scan[83.4]["single_feasible"] is True
    assert scan[83.4]["output_capacity_pcs"] == 5100
    assert scan[83.4]["short_pcs"] == 0
    assert scan[60.0]["single_feasible"] is True


def test_teep_boundaries_and_finding():
    doc = build_teep_capacity()
    assert "不必先买第二台" in doc["finding"]
    assert any("不是工时实测" in b for b in doc["boundaries"])
    assert any("资本账" in b for b in doc["boundaries"])
