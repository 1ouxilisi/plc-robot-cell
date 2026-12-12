from industry40.data_freshness import build_data_freshness


def test_layer_stale_pieces():
    doc = build_data_freshness()
    got = [x["max_stale_pieces"] for x in doc["layers"]]
    assert got == [1, 2, 15, 72, 858, 5100]
    assert doc["layers"][-1]["share_of_shift_pct"] == 100.0


def test_period_labels():
    doc = build_data_freshness()
    labels = [x["period_label"] for x in doc["layers"]]
    assert labels == ["10 ms", "100 ms", "1 s", "5 s", "1 min", "480 min"]


def test_only_control_layer_can_stop():
    doc = build_data_freshness()
    assert [x["can_stop_line"] for x in doc["layers"]] == [True, False, False, False, False, False]
    assert doc["layers"][0]["decision"] == "控制/联锁"


def test_ratios_and_finding():
    doc = build_data_freshness()
    c = doc["comparison"]
    assert c["plc_to_dashboard_ratio"] == 500
    assert c["plc_to_historian_ratio"] == 6000
    assert c["dashboard_pieces"] == 72
    assert c["control_layer_max_pieces"] == 1
    assert "不能做急停" in doc["finding"]
    assert "3 个数量级" in doc["finding"]
