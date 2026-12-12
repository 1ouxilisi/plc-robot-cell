import csv
import json

from industry40.parameter_ledger import build_ledger, render_html, write_ledger


def test_ledger_has_twenty_rows_and_sources():
    doc = build_ledger()
    assert doc["schema"] == "plc-scara/parameter-ledger/1.0"
    assert doc["stats"]["total"] == 20
    assert len(doc["parameters"]) == 20
    kinds = {r["type"] for r in doc["parameters"]}
    assert "演示参数" in kinds and "公开数据" in kinds and "标准公式（简化）" in kinds


def test_key_values_match_existing_model():
    by = {r["id"]: r for r in build_ledger()["parameters"]}
    assert by["demand"]["value"] == "5,100"
    assert by["second_capex"]["value"] == "450,000"
    assert by["second_maint"]["value"] == "27,000"
    assert by["min_batch"]["value"] == "≈143"
    assert by["fpy"]["value"] == "97.9"
    assert by["handover"]["value"] == "10 min @ 240 min"


def test_writer_outputs_csv_and_html(tmp_path):
    doc = build_ledger()
    paths = write_ledger(doc, tmp_path)
    loaded = json.loads((tmp_path / "parameters.json").read_text(encoding="utf-8"))
    assert loaded["stats"]["total"] == 20
    with (tmp_path / "parameters.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 20
    assert rows[0]["id"] == "demand"
    html = (tmp_path / "parameters.html").read_text(encoding="utf-8")
    assert "参数台账" in html or "哪些是演示值" in html
    assert "450,000" in html
    assert paths["html"].endswith("parameters.html")


def test_html_badges_and_finding():
    doc = build_ledger()
    html = render_html(doc)
    assert "演示参数" in html
    assert "真正会改变结论" in html
    assert "公开数据" in html
