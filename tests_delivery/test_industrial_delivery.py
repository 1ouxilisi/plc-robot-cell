from __future__ import annotations

import json
from pathlib import Path

from industrial_delivery.data_intake import (
    sample_rows, validate_rows, write_intake,
)
from industrial_delivery.fat_sat import build_fat_plan, evaluate_fat, write_fat
from industrial_delivery.readiness import build_readiness, write_readiness
from industrial_delivery.safety_gap import build_safety_gap, write_safety_gap


def test_readiness_has_13_dimensions_and_no_false_delivery_claim():
    doc = build_readiness()
    assert doc["schema"] == "plc-scara/industrial-delivery-readiness/1.0"
    assert doc["stats"]["total"] == 13
    assert 0 <= doc["stats"]["score"] <= 100
    assert doc["stats"]["delivery_ready"] is False
    names = {d["id"]: d["status"] for d in doc["dimensions"]}
    assert names["sat"] == "na"
    assert names["support"] == "partial"
    assert names["commercial"] == "partial"
    assert names["acceptance"] == "partial"
    assert names["drill"] == "have"
    assert doc["hard_gaps"] == []
    assert doc["out_of_scope"] == ["客户现场数据采集", "SAT 现场验收"]
    assert doc["stats"]["in_scope"] == 11
    assert doc["stats"]["by_status"] == {"have": 5, "partial": 6, "gap": 0, "na": 2}
    assert doc["stats"]["score"] == 72.7


def test_readiness_writes_json_and_html(tmp_path: Path):
    paths = write_readiness(build_readiness(), tmp_path)
    assert Path(paths["json"]).exists()
    assert Path(paths["html"]).exists()
    assert "工业交付 readiness" in Path(paths["html"]).read_text(encoding="utf-8")


def test_data_intake_accepts_clean_sample():
    doc = validate_rows(sample_rows())
    assert doc["accepted"] is True
    assert doc["stats"]["rows_total"] == 36
    assert doc["stats"]["rows_valid"] == 36
    assert doc["stats"]["rows_rejected"] == 0
    assert not doc["errors"]
    assert doc["stats"]["missing_rate"] == 0


def test_data_intake_rejects_missing_column():
    doc = validate_rows([{"ts": 0, "asset_id": "Line-01", "value": 1}])
    assert doc["accepted"] is False
    assert any(e["code"] == "missing_column" for e in doc["errors"])


def test_data_intake_dedupes_and_flags_unknown_unit():
    rows = [
        {"ts": 0, "asset_id": "Line-01", "signal": "OperationalData/Count", "value": 1, "unit": "count"},
        {"ts": 0, "asset_id": "Line-01", "signal": "OperationalData/Count", "value": 1, "unit": "count"},
        {"ts": 1, "asset_id": "Line-01", "signal": "OperationalData/Count", "value": 2, "unit": "widget"},
        {"ts": 1, "asset_id": "Line-01", "signal": "NewSignal", "value": 2, "unit": "widget"},
    ]
    doc = validate_rows(rows)
    assert doc["accepted"] is True
    assert doc["stats"]["rows_valid"] == 3
    codes = {w["code"] for w in doc["warnings"]}
    assert "duplicate_key" in codes
    assert "unknown_signal" in codes
    assert "unit_mismatch" in codes


def test_data_intake_flags_outlier():
    values = [10.0 + (i % 2) * 0.1 for i in range(20)] + [100.0]
    rows = [
        {"ts": i, "asset_id": "Robot-01", "signal": "Kinematics/Q1",
         "value": v, "unit": "deg"}
        for i, v in enumerate(values)
    ]
    doc = validate_rows(rows)
    assert doc["stats"]["outliers"] >= 1
    assert any(w["code"] == "outlier" for w in doc["warnings"])


def test_data_intake_writes_files(tmp_path: Path):
    paths = write_intake(validate_rows(sample_rows()), tmp_path)
    assert Path(paths["json"]).exists()
    assert Path(paths["csv"]).exists()
    assert Path(paths["html"]).exists()
    data = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
    assert data["stats"]["rows_valid"] == 36


def test_fat_plan_has_six_cases_and_signoff():
    plan = build_fat_plan()
    assert plan["schema"] == "plc-scara/fat-sat/1.0"
    assert plan["stats"]["total"] == 6
    assert plan["stats"]["fat"] == 6
    assert plan["stats"]["sat"] == 0
    assert "客户签字" in plan["signoff"]["required_fields"]


def test_fat_pass_and_fail_and_not_run():
    plan = build_fat_plan()
    passing = {
        "FAT-01": {"placed": 143, "uph": 858, "oee": 0.946},
        "FAT-02": {"uph": 666, "oee": 0.743},
        "FAT-03": {"placed": 145, "oee": 0.952},
        "FAT-04": {"faults": 5, "availability": 0.973},
        "FAT-05": {"estop_tripped": True, "reset_ok": True},
        "FAT-06": {"accepted": True},
    }
    ok = evaluate_fat(passing, plan)
    assert ok["stats"] == {"pass": 6, "fail": 0, "not_run": 0}

    bad = dict(passing)
    bad["FAT-01"] = {"placed": 100, "uph": 858, "oee": 0.946}
    failed = evaluate_fat(bad, plan)
    assert failed["stats"]["fail"] == 1
    assert failed["punches"][0]["id"] == "FAT-01"

    missing = dict(passing)
    missing.pop("FAT-06")
    partial = evaluate_fat(missing, plan)
    assert partial["stats"]["not_run"] == 1


def test_fat_writes_files(tmp_path: Path):
    paths = write_fat(build_fat_plan(), tmp_path)
    assert Path(paths["json"]).exists()
    assert Path(paths["csv"]).exists()
    assert Path(paths["html"]).exists()


def test_safety_gap_has_eight_stages_and_no_certification_claim():
    doc = build_safety_gap()
    assert doc["schema"] == "plc-scara/safety-gap/1.0"
    assert doc["stats"]["total"] == 8
    assert "由客户/第三方关闭" in doc["finding"]
    assert "不能声称达到任何 PL/SIL" in doc["boundary"]
    assert "风险评估" in doc["hard_gaps"]
    assert "安全需求 / PL-SIL 目标" in doc["hard_gaps"]
    assert "安全确认" in doc["hard_gaps"]
    assert doc["stats"]["by_status"]["gap"] >= 3


def test_safety_gap_writes_files(tmp_path: Path):
    paths = write_safety_gap(build_safety_gap(), tmp_path)
    assert Path(paths["json"]).exists()
    assert Path(paths["html"]).exists()


def test_traceability_covers_all_requirements_with_counts():
    from industrial_delivery.traceability import build_traceability, write_traceability

    doc = build_traceability()
    assert doc["schema"] == "plc-scara/traceability/1.0"
    assert doc["stats"]["total"] == 22
    assert sum(doc["stats"]["by_status"].values()) == 22
    assert doc["stats"]["by_status"]["none"] == 0
    assert doc["stats"]["by_status"]["verified"] == 11
    assert doc["stats"]["by_status"]["na"] == 2
    assert doc["stats"]["gap_ids"] == []
    assert doc["stats"]["na_ids"] == ["REQ-12", "REQ-16"]
    expected = round(doc["stats"]["by_status"]["verified"] / doc["stats"]["in_scope"] * 100, 1)
    assert doc["stats"]["verified_coverage"] == expected
    assert doc["stats"]["in_scope"] == 20
    paths = write_traceability(doc, Path("/tmp/_trace_test"))
    assert Path(paths["json"]).exists() and Path(paths["html"]).exists()


def test_om_support_is_remote_only_with_spares_and_handover():
    from industrial_delivery.om_support import build_om_support, write_om_support

    doc = build_om_support()
    assert doc["schema"] == "plc-scara/om-support/1.0"
    assert doc["stats"]["sla"] == 3
    for tier in doc["sla_tiers"]:
        assert "现场" in tier["excludes"]
    assert doc["stats"]["spares"] == 8
    assert doc["stats"]["spares_critical_a"] == 3
    assert doc["stats"]["handover"] == 12
    assert doc["stats"]["handover_by_status"]["none"] == 1
    forbidden = " ".join(doc["remote_policy"]["forbidden"])
    assert "旁路互锁" in forbidden and "写入 PLC" in forbidden
    paths = write_om_support(doc, Path("/tmp/_om_test"))
    assert Path(paths["json"]).exists() and Path(paths["html"]).exists()


def test_commercial_sow_and_payment_add_up():
    from industrial_delivery.commercial import build_commercial, write_commercial

    doc = build_commercial()
    assert doc["schema"] == "plc-scara/commercial/1.0"
    assert doc["stats"]["sow"] == 12
    assert doc["stats"]["payment_share"] == 100
    assert doc["stats"]["payment"] == 3
    assert doc["stats"]["sow_by_status"]["gap"] == 0
    terms = {t["term"]: t["value"] for t in doc["key_terms"]}
    assert "合同额 1 倍" in terms["责任上限"]
    assert terms["FAT vs SAT"] == "FAT ≠ SAT"
    paths = write_commercial(doc, Path("/tmp/_com_test"))
    assert Path(paths["json"]).exists() and Path(paths["html"]).exists()


def test_pack_runs_seven_modules_and_reads_fat_actuals():
    from industrial_delivery.pack import build_pack, fat_actuals

    actuals = fat_actuals()
    assert set(actuals) == {"FAT-01", "FAT-02", "FAT-03", "FAT-04", "FAT-05"}
    assert actuals["FAT-01"]["placed"] == 143
    pack = build_pack(Path("/tmp/_pack_test"))
    assert pack["schema"] == "plc-scara/delivery-pack/1.0"
    assert pack["stats"]["modules"] == 7
    assert pack["stats"]["fat_pass"] == 6
    assert pack["stats"]["sat"] == 0
    assert pack["stats"]["gap_dimensions"] == 0
    assert pack["stats"]["out_of_scope"] == 2
    assert len(pack["blockers"]) == 1
    assert "不索取现场数据" in pack["data_policy"]
    out = Path("/tmp/_pack_test")
    for name in ("pack/pack.json", "pack/pack.html", "readiness/readiness.json",
                 "traceability/traceability.json", "om/om_support.json",
                 "commercial/commercial.json"):
        assert (out / name).exists()


def test_nan_and_inf_are_rejected():
    rows = [{"ts": 0, "asset_id": "Line-01", "signal": "OperationalData/Count",
             "value": "NaN", "unit": "count"},
            {"ts": 1, "asset_id": "Line-01", "signal": "OperationalData/Count",
             "value": "inf", "unit": "count"},
            {"ts": 2, "asset_id": "Line-01", "signal": "OperationalData/Count",
             "value": 12, "unit": "count"}]
    doc = validate_rows(rows)
    assert doc["stats"]["rows_rejected"] == 2
    assert doc["stats"]["rows_valid"] == 1
