from industry40.mix_capacity import build_mix_capacity


def test_mix_range():
    doc = build_mix_capacity()
    assert doc["schema"] == "plc-scara/mix-capacity/1.0"
    assert doc["range"]["run_min_min"] == 338.6
    assert doc["range"]["run_min_max"] == 384.8
    assert doc["range"]["run_swing_min"] == 46.2


def test_current_mix_fits():
    rows = {x["name"]: x for x in build_mix_capacity()["scenarios"]}
    cur = rows["current"]
    assert cur["run_min"] == 365.6
    assert cur["setup_min"] == 11.0
    assert cur["load_min"] == 376.6
    assert cur["slack_min"] == 7.4
    assert cur["fits"] is True


def test_all_p02_over_shift():
    rows = {x["name"]: x for x in build_mix_capacity()["scenarios"]}
    p02 = rows["all_p02"]
    assert p02["run_min"] == 384.8
    assert p02["setup_min"] == 0.0
    assert p02["over_min"] == 0.8
    assert p02["fits"] is False
    assert rows["all_p03"]["run_min"] == 338.6


def test_mix_finding_and_boundaries():
    doc = build_mix_capacity()
    assert "接单不能只看总件数" in doc["finding"]
    assert any("单班 384 min" in b for b in doc["boundaries"])
    assert any("未叠加 FPY" in b for b in doc["boundaries"])
