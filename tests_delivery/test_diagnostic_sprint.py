"""诊断 sprint 交付包测试：数字、边界、PDF 页数、独立复算。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pypdf import PdfReader

from diagnostic_sprint.engine import (CaseError, build_sprint, load_case, sensitivity,
                                      validate_case, write_case_template, write_demo_csv)
from diagnostic_sprint.pdf import build_pdfs
from diagnostic_sprint.readme import write_readme
from diagnostic_sprint.recompute import write_recompute


@pytest.fixture()
def case_file(tmp_path: Path) -> Path:
    return Path(write_case_template(tmp_path / "case.json"))


def test_case_validation_rejects_bad_code_and_range(case_file: Path):
    case = json.loads(case_file.read_text(encoding="utf-8"))
    bad = dict(case, client_code="客户甲")
    with pytest.raises(CaseError):
        validate_case(bad)
    bad = dict(case, demand_pcs_per_shift=200)
    with pytest.raises(CaseError):
        validate_case(bad)


def test_sprint_numbers_match_diagnose(case_file: Path, tmp_path: Path):
    s = build_sprint(load_case(case_file), None, tmp_path / "out")
    assert s["schema"] == "plc-scara/diagnostic-sprint/1.0"
    assert s["diagnosis"]["gap_pcs"] == 281.0
    assert s["diagnosis"]["annual_lost_contribution_cny"] == 210750.0
    assert s["diagnosis"]["top_action"]["payback_months"] == 1.8
    second = next(x for x in s["levers"] if x["key"] == "second_machine")
    assert second["payback_months"] == 29.4
    assert s["data"]["status"] == "未提供数据"
    assert len(s["boundary"]) == 4


def test_sensitivity_switches_verdict(case_file: Path):
    case = load_case(case_file)
    rows = sensitivity(case)
    assert [r["demand"] for r in rows] == [4800.0, 5200.0, 5600.0]
    assert rows[0]["verdict_key"] == "idle"
    assert rows[1]["verdict_key"] == "plan"
    assert rows[2]["verdict_key"] == "second"


def test_sprint_pdfs_are_one_page_each(case_file: Path, tmp_path: Path):
    s = build_sprint(load_case(case_file), write_demo_csv(tmp_path / "d.csv"), tmp_path / "out")
    paths = build_pdfs(s, tmp_path / "out")
    for key in ("conclusion_pdf", "data_pdf"):
        reader = PdfReader(paths[key])
        assert len(reader.pages) == 1
    assert s["data"]["stats"]["rows_valid"] == 36


def test_recompute_script_runs_standalone(case_file: Path, tmp_path: Path):
    s = build_sprint(load_case(case_file), None, tmp_path)
    write_recompute("DEMO-01", str(tmp_path / "recompute-DEMO-01.py"))
    r = subprocess.run([sys.executable, str(tmp_path / "recompute-DEMO-01.py")],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "数字一致" in r.stdout


def test_readme_lists_five_files_and_boundary(case_file: Path, tmp_path: Path):
    s = build_sprint(load_case(case_file), None, tmp_path)
    path = write_readme(s, tmp_path)
    text = Path(path).read_text(encoding="utf-8")
    for name in s["deliverables"].values():
        assert name in text
    assert "未做现场核实" in text
    assert "不代表任何真实企业" in text


def test_client_csv_is_labelled_customer_data(case_file: Path, tmp_path: Path):
    """标准档走客户 CSV 时，不得再标“仿真数据”。"""
    case = json.loads(case_file.read_text(encoding="utf-8"))
    case.update(client_code="CLIENT-01", is_demo=False, client_label="匿名客户")
    csv_path = write_demo_csv(tmp_path / "client.csv")
    s = build_sprint(validate_case(case), csv_path, tmp_path / "out")
    assert s["data"]["status"] == "客户数据"
    assert s["data"]["stats"]["rows_valid"] == 36


def test_zip_contains_five_deliverables(case_file: Path, tmp_path: Path):
    from diagnostic_sprint.__main__ import run
    import zipfile
    s = run(str(case_file), str(write_demo_csv(tmp_path / "d.csv")),
            str(tmp_path / "out"), make_zip=True)
    zpath = s["paths"]["zip"]
    with zipfile.ZipFile(zpath) as zf:
        names = zf.namelist()
    assert len(names) == 5
    assert all(n.startswith("DEMO-01/") for n in names)
    assert any(n.endswith("recompute-DEMO-01.py") for n in names)


def test_sensitivity_rank_orders_inputs(case_file: Path):
    from diagnostic_sprint.engine import sensitivity_rank
    rows = sensitivity_rank(load_case(case_file))
    assert [r["rank"] for r in rows] == [1, 2, 3]
    assert rows[0]["impact_cny"] >= rows[1]["impact_cny"] >= rows[2]["impact_cny"]
    assert rows[0]["key"] == "demand_pcs_per_shift"
    assert any(r["flips_verdict"] for r in rows)


def test_recompute_matches_at_long_changeover(case_file: Path, tmp_path: Path):
    case = json.loads(case_file.read_text(encoding="utf-8"))
    case.update(client_code="SETUP-40", changeover_min=40.0)
    s = build_sprint(validate_case(case), None, tmp_path)
    path = write_recompute("SETUP-40", str(tmp_path / "recompute-SETUP-40.py"))
    r = subprocess.run([sys.executable, path], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "数字一致" in r.stdout


def test_xlsx_input_matches_csv(case_file: Path, tmp_path: Path):
    from openpyxl import Workbook

    csv_path = Path(write_demo_csv(tmp_path / "d.csv"))
    import csv as _csv
    rows = list(_csv.DictReader(csv_path.open(encoding="utf-8-sig")))
    wb = Workbook(); ws = wb.active
    ws.append(["ts", "asset_id", "signal", "value", "unit"])
    for r in rows:
        ws.append([float(r["ts"]), r["asset_id"], r["signal"], float(r["value"]), r["unit"]])
    xlsx_path = tmp_path / "d.xlsx"
    wb.save(xlsx_path)

    a = build_sprint(load_case(case_file), str(csv_path), tmp_path / "a")
    b = build_sprint(load_case(case_file), str(xlsx_path), tmp_path / "b")
    assert a["data"]["stats"] == b["data"]["stats"]
    assert b["data"]["stats"]["rows_valid"] == 36


def test_new_case_cli_builds_from_three_numbers(tmp_path: Path):
    from diagnostic_sprint.__main__ import main
    out = tmp_path / "CLIENT-09"
    main(["--new-case", "CLIENT-09", "--demand", "5400", "--margin", "2.5",
          "--setup", "15", "--out", str(out), "--simulate", "--zip"])
    case = json.loads((out / "case.json").read_text(encoding="utf-8"))
    assert case["client_code"] == "CLIENT-09"
    assert case["is_demo"] is False
    assert (out / "CLIENT-09-诊断包.zip").exists()


def test_trial_pdf_is_one_page_and_hides_payback(tmp_path: Path):
    from diagnostic_sprint.__main__ import main
    out = tmp_path / "TRIAL"
    main(["--new-case", "TR-01", "--demand", "5200", "--margin", "3",
          "--setup", "10", "--out", str(out), "--trial"])
    pdf = out / "试算结论-TR-01.pdf"
    assert pdf.exists()
    import pymupdf
    doc = pymupdf.open(pdf)
    assert doc.page_count == 1
    text = doc[0].get_text()
    assert "281" in text and "试算" in text
    assert "1.8 个月" not in text          # 回收期属于付费档
    assert "四条杠杆" not in text.split("完整版")[0]


def test_zero_data_page_stacks_tables_on_phones():
    """手机宽度下六列表格必须折成卡片，否则整页横向溢出。"""
    html = (Path(__file__).resolve().parents[1] / "diagnostic_sprint" / "web" /
            "zero-data.html").read_text(encoding="utf-8")
    assert 'class="stack"' in html
    assert "data-label" in html and "labelize" in html
    assert "@media (max-width:560px)" in html
    assert "tablewrap" in html


def test_zero_data_page_has_share_metadata():
    """微信/群里贴链接时要有标题和摘要，否则只剩一个裸域名。"""
    html = (Path(__file__).resolve().parents[1] / "diagnostic_sprint" / "web" /
            "zero-data.html").read_text(encoding="utf-8")
    assert '<meta name="description"' in html
    assert 'property="og:title"' in html and 'property="og:description"' in html
    assert "三个数" in html.split("</title>")[0]
