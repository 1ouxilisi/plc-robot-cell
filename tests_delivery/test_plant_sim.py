"""仿真产线演练：生成、注入、门禁检出。"""
import json
from pathlib import Path

from diagnostic_sprint.plant_sim import build, generate_clean
from industrial_delivery.data_intake import read_csv, validate_rows


def test_generate_clean_shape():
    rows = generate_clean(days=1, interval_s=120)
    assert len(rows) == 7920          # 720 步 × 11 信号
    assert len({r["asset_id"] for r in rows}) == 4
    assert len({(r["asset_id"], r["signal"]) for r in rows}) == 11


def test_inject_nine_types(tmp_path: Path):
    doc = build(tmp_path, days=1, interval_s=120)
    assert doc["stats"]["injected_types"] == 9
    assert {t["code"] for t in doc["truth"]} == {
        "duplicate_key", "bad_ts", "empty_key", "bad_value", "unknown_signal",
        "unit_mismatch", "out_of_order", "outlier", "missing",
    }
    assert doc["stats"]["raw_rows"] > doc["stats"]["clean_rows"] - 4000


def test_clean_passes_and_raw_is_caught(tmp_path: Path):
    doc = build(tmp_path, days=1, interval_s=120)
    clean = validate_rows(read_csv(doc["files"]["clean"]), expected_interval_s=120)
    assert clean["stats"]["rows_rejected"] == 0
    assert clean["stats"]["missing_rate"] == 0

    raw = validate_rows(read_csv(doc["files"]["raw"]), expected_interval_s=120)
    assert raw["stats"]["rows_rejected"] > 0
    codes = {e["code"] for e in raw["errors"] + raw["warnings"]}
    assert {"bad_ts", "bad_value", "unknown_signal", "outlier"} <= codes
    assert raw["stats"]["missing_rate"] > 0.005


def test_case_rate_scales_output():
    fast = generate_clean(days=1, interval_s=120)
    slow = generate_clean(days=1, interval_s=120, rate_pcs_per_s=4800 / 28800)
    def last(rows):
        return max(float(r["value"]) for r in rows
                   if r["asset_id"] == "Line-01" and r["signal"] == "OperationalData/Count")
    assert last(slow) < last(fast) * 0.8


def test_detection_maps_all_nine(tmp_path: Path):
    doc = build(tmp_path, days=1, interval_s=120)
    from diagnostic_sprint.engine import _detect
    raw = validate_rows(read_csv(doc["files"]["raw"]), expected_interval_s=120)
    rows = _detect(raw, doc["truth"])
    assert len(rows) == 9
    assert all(r["detected"] for r in rows)
