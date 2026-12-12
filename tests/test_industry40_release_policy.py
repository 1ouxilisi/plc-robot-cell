from industry40.release_policy import build_release_policy


def test_release_push_and_pull():
    doc = build_release_policy()
    assert doc["schema"] == "plc-scara/release-policy/1.0"
    pol = {x["name"]: x for x in doc["policies"]}
    assert pol["push"]["peak_wip_pcs"] == 5100
    assert pol["push"]["avg_wip_pcs"] == 2530.5
    assert pol["push"]["avg_queue_wait_min"] == 146.9
    assert pol["pull"]["peak_wip_pcs"] == 1800
    assert pol["pull"]["avg_wip_pcs"] == 656.3
    assert pol["pull"]["avg_queue_wait_min"] == 0.0


def test_release_cap2_between_push_and_pull():
    doc = build_release_policy()
    pol = {x["name"]: x for x in doc["policies"]}
    assert pol["cap2"]["avg_wip_pcs"] == 1477.1
    assert pol["cap2"]["wip_time_pcs_min"] == 590415.0
    assert doc["comparison"]["cap2_vs_push_wip_pct"] == 41.6
    assert doc["comparison"]["avg_wip_reduction_pct"] == 74.1


def test_release_makespan_unchanged():
    doc = build_release_policy()
    for x in doc["policies"]:
        assert x["makespan_min"] == 399.7
        assert x["late_orders"] == 0


def test_release_finding_and_boundaries():
    doc = build_release_policy()
    assert "平均 WIP 降 74.1%" in doc["finding"]
    assert "CONWIP=2 只能降 41.6%" in doc["finding"]
    assert any("开工时已就绪" in b for b in doc["boundaries"])
    assert any("不是财务库存" in b for b in doc["boundaries"])
