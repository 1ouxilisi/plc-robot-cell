from industry40.quality_gate_staffing import build_quality_gate_staffing


def test_quality_gate_counts():
    doc = build_quality_gate_staffing()
    assert doc["schema"] == "plc-scara/quality-gate-staffing/1.0"
    assert doc["action_counts"] == {"review": 343, "reject": 416, "escape": 49}
    assert doc["rates_per_1000"]["review"] == 67.1
    assert doc["rates_per_1000"]["reject"] == 81.5
    assert doc["rates_per_1000"]["escape"] == 9.6


def test_quality_gate_cases():
    rows = {x["name"]: x for x in build_quality_gate_staffing()["cases"]}
    assert rows["review_only"]["load_min"] == 686.0
    assert rows["review_only"]["staff_required"] == 2
    assert rows["review_reject"]["load_min"] == 1102.0
    assert rows["review_reject"]["staff_required"] == 3
    assert rows["full"]["load_min"] == 1347.0
    assert rows["full"]["staff_required"] == 4


def test_quality_gate_review_time_sensitivity():
    doc = build_quality_gate_staffing()
    scan = {x["minutes_per_pc"]["review"]: x for x in doc["sensitivity"]}
    assert scan[1.0]["load_min"] == 1004.0 and scan[1.0]["staff_required"] == 3
    assert scan[2.0]["load_min"] == 1347.0 and scan[2.0]["staff_required"] == 4
    assert scan[3.0]["load_min"] == 1690.0 and scan[3.0]["staff_required"] == 5


def test_quality_gate_finding_and_boundaries():
    doc = build_quality_gate_staffing()
    assert "AI 质量门不是无人门" in doc["finding"]
    assert any("不代表 AOI 线实际产能" in b for b in doc["boundaries"])
    assert any("不是工时实测" in b for b in doc["boundaries"])
