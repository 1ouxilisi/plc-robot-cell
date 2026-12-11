from industry40.split_recovery import build_split_recovery


def test_split_recovery_matrix_shape():
    doc = build_split_recovery()
    assert doc["schema"] == "plc-scara/split-recovery/1.0"
    assert len(doc["plans"]) == 13
    matrix = doc["comparison"]["matrix"]
    assert len(matrix) == 12
    assert {x["action"] for x in matrix} == {"fixed", "reroute", "reserve", "split"}
    assert all(x["scope"] in {"network", "power", "fixture"} for x in matrix)


def test_split_restores_flow_but_not_due_in_resource_scopes():
    doc = build_split_recovery()
    split = {x["scope"]: x for x in doc["comparison"]["split"]}
    assert split["network"]["qty_cell1"] == 270
    assert split["network"]["qty_cell2"] == 180
    assert split["network"]["makespan_min"] == 233.2
    assert split["network"]["late_min"] == 6.2
    assert split["power"]["makespan_min"] == 238.2
    assert split["power"]["late_min"] == 16.2
    network = next(x for x in doc["comparison"]["matrix"]
                   if x["scope"] == "network" and x["action"] == "split")
    assert network["late_orders"] == 1
    assert network["oee_pct"] > 0


def test_fixture_scope_still_prefers_fixed_over_split():
    doc = build_split_recovery()
    items = {x["action"]: x for x in doc["comparison"]["matrix"] if x["scope"] == "fixture"}
    assert items["fixed"]["pareto"] is True
    assert items["fixed"]["makespan_min"] == 220.6
    assert items["split"]["pareto"] is False
    assert items["split"]["makespan_min"] == 224.1
    assert items["split"]["late_orders"] == 0
    assert items["reserve"]["pareto"] is False


def test_split_ratio_sweep_covers_lot_granularity():
    doc = build_split_recovery()
    sweep = doc["comparison"]["sweep"]
    assert len(sweep) == 27
    for x in sweep:
        assert x["qty_cell1"] + x["qty_cell2"] == 450
        assert x["qty_cell1"] % 10 == 0
    for scope in ("network", "power", "fixture"):
        items = [x for x in sweep if x["scope"] == scope]
        assert len(items) == 9
        best = min(items, key=lambda x: (x["late_min"], x["makespan_min"]))
        expected = 0.9 if scope == "fixture" else 0.6
        assert best["share_cell1"] == expected
    network = [x for x in sweep if x["scope"] == "network"]
    assert min(x["makespan_min"] for x in network) == 233.2
