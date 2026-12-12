from industry40.evidence_length import build_evidence_length


def test_evidence_interval():
    doc = build_evidence_length()
    assert doc["schema"] == "plc-scara/evidence-length/1.0"
    assert doc["source"]["n"] == 143
    assert doc["source"]["good"] == 140
    assert doc["interval"]["fpy_low_pct"] == 94.0
    assert doc["interval"]["fpy_high_pct"] == 99.3
    assert doc["interval"]["oee_low_pct"] == 90.8
    assert doc["interval"]["oee_high_pct"] == 95.9


def test_evidence_sample_scan():
    scan = {x["margin_pp"]: x for x in build_evidence_length()["sample_scan"]}
    assert scan[2.0]["sample_pcs"] == 198
    assert scan[1.0]["sample_pcs"] == 790
    assert scan[1.0]["minutes"] == 55.2
    assert scan[0.5]["sample_pcs"] == 3157
    assert scan[0.5]["minutes"] == 220.8
    assert scan[0.25]["shifts"] == 2.3


def test_evidence_finding():
    doc = build_evidence_length()
    assert "不能证明 94.6% 这个点值" in doc["finding"]
    assert "±1 个百分点" in doc["finding"]
    assert "3,157" in doc["finding"]


def test_evidence_boundaries():
    doc = build_evidence_length()
    assert any("只对质量项" in b for b in doc["boundaries"])
    assert any("不是能力验收" in b for b in doc["boundaries"])
    assert any("批次相关性" in b for b in doc["boundaries"])
