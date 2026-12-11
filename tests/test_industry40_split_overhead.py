from industry40.split_overhead import DEFAULT_OVERHEAD, LEVELS, build_split_overhead


def test_split_overhead_shape():
    doc = build_split_overhead()
    assert doc["schema"] == "plc-scara/split-overhead/1.0"
    assert len(doc["plans"]) == 28
    assert len(doc["comparison"]["sweep"]) == 21
    assert {x["scope"] for x in doc["comparison"]["sweep"]} == {"network", "power", "fixture"}
    assert DEFAULT_OVERHEAD == 4.0


def test_default_overhead_keeps_network_but_kills_power_split():
    doc = build_split_overhead()
    by = {x["scope"]: x for x in doc["comparison"]["headroom"]}
    assert by["network"]["default_makespan"] == 237.2
    assert by["network"]["default_late"] == 14.2
    assert by["network"]["default_delta_late"] == -1.4
    assert by["network"]["verdict"] == "split"
    assert by["power"]["default_makespan"] == 242.2
    assert by["power"]["default_late"] == 24.2
    assert by["power"]["default_delta_late"] == 3.6
    assert by["power"]["verdict"] == "fixed"
    assert by["fixture"]["default_makespan"] == 228.1
    assert by["fixture"]["verdict"] == "fixed"


def test_headroom_is_scope_dependent():
    doc = build_split_overhead()
    by = {x["scope"]: x for x in doc["comparison"]["headroom"]}
    assert by["network"]["makespan_headroom"] == 12.4
    assert by["network"]["late_headroom"] == 9.4
    assert by["power"]["makespan_headroom"] == 12.4
    assert by["power"]["late_headroom"] == 4.4
    assert by["fixture"]["makespan_headroom"] == -3.5
    assert by["fixture"]["late_headroom"] == 0.0


def test_overhead_sweep_is_monotonic_and_keeps_lot_sum():
    doc = build_split_overhead()
    sweep = doc["comparison"]["sweep"]
    assert [x["overhead_min"] for x in sweep[:7]] == list(LEVELS)
    for scope in ("network", "power", "fixture"):
        items = sorted((x for x in sweep if x["scope"] == scope), key=lambda x: x["overhead_min"])
        assert [x["overhead_min"] for x in items] == list(LEVELS)
        assert all(x["qty_cell1"] + x["qty_cell2"] == 450 for x in items)
        ends = [x["makespan_min"] for x in items]
        assert ends == sorted(ends)
