"""诊断 sprint：把“三数诊断”做成可交付、可复算的成品包。

交付物：
- 诊断结论（1 页 PDF）
- 数据质量报告（1 页 PDF）
- 计算轨迹 JSON（全量中间值）
- 独立复算脚本（不依赖本仓库，对方可自行验证）
- 交付说明 Markdown

边界：结论只基于客户提供的三数与数据；未做现场核实，不构成产量/收益保证。
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from industry40.cockpit_lab import evaluate
from industry40.diagnostic_entry import diagnose

from industrial_delivery.data_intake import read_table, validate_rows

SCHEMA = "plc-scara/diagnostic-sprint/1.0"
CODE_RE = re.compile(r"^[A-Z]{2,8}-\d{2,4}[A-Z]?$")

CASE_LIMITS = {
    "demand_pcs_per_shift": (1000.0, 10000.0),
    "margin_cny_per_piece": (0.1, 20.0),
    "changeover_min": (1.0, 60.0),
}


class CaseError(ValueError):
    """客户 case 文件不合法。"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_case(path: str | Path) -> dict:
    p = Path(path)
    case = json.loads(p.read_text(encoding="utf-8"))
    return validate_case(case)


def validate_case(case: dict) -> dict:
    code = str(case.get("client_code", "")).strip()
    if not CODE_RE.match(code):
        raise CaseError("client_code 必须形如 DEMO-01（字母-数字），用于匿名交付，不写客户真名")
    for key, (lo, hi) in CASE_LIMITS.items():
        try:
            value = float(case[key])
        except (KeyError, TypeError, ValueError):
            raise CaseError(f"缺少或非法的 {key}")
        if not lo <= value <= hi:
            raise CaseError(f"{key} 必须在 {lo:g}–{hi:g} 之间")
    interval = float(case.get("sample_interval_s", 1.0))
    if not 0.5 <= interval <= 300:
        raise CaseError("sample_interval_s 必须在 0.5–300 s 之间")
    days = float(case.get("days_per_year", 250))
    if not 200 <= days <= 365:
        raise CaseError("days_per_year 必须在 200–365 之间")
    return {
        "client_code": code,
        "client_label": str(case.get("client_label", "客户")),
        "industry": str(case.get("industry", "未填")),
        "demand_pcs_per_shift": float(case["demand_pcs_per_shift"]),
        "margin_cny_per_piece": float(case["margin_cny_per_piece"]),
        "changeover_min": float(case["changeover_min"]),
        "days_per_year": days,
        "data_note": str(case.get("data_note", "")),
        "sample_interval_s": interval,
        "is_demo": bool(case.get("is_demo", False)),
    }


def _verdict_key(e: dict, gap: float, margin: float) -> str:
    first = e["top_action"]["key"]
    if gap <= 0:
        return "idle"
    if margin < (e["thresholds"]["plan_12m_margin_cny"] or 0):
        return "negotiate"
    if first == "second_machine":
        return "second"
    return "plan"


VERDICT_LABEL = {
    "idle": "产能有余", "plan": "先压停机", "second": "买第二台", "negotiate": "先谈毛利",
}


def sensitivity(case: dict) -> list[dict]:
    demand = case["demand_pcs_per_shift"]
    margin = case["margin_cny_per_piece"]
    deltas = [-400, 0, 400]
    rows = []
    for d in deltas:
        dem = max(1000.0, demand + d)
        e = evaluate(dem, margin, case["changeover_min"])
        gap = e["constraint"]["gap_pcs"]
        rows.append({
            "demand": dem,
            "gap_pcs": round(gap, 1),
            "verdict_key": _verdict_key(e, gap, margin),
            "verdict": VERDICT_LABEL[_verdict_key(e, gap, margin)],
            "top_action": e["top_action"]["label"],
            "payback_months": e["top_action"]["payback_months"],
            "annual_lost_cny": round(e["constraint"]["annual_lost_contribution_cny"], 0),
        })
    return rows


INPUT_LABELS = {
    "demand_pcs_per_shift": ("每班需求", "件/班"),
    "margin_cny_per_piece": ("单件毛利", "元/件"),
    "changeover_min": ("换型时间", "min"),
}


def sensitivity_rank(case: dict, pct: float = 0.10) -> list[dict]:
    """单因子 ±pct 扰动：哪个输入最值得先确认（按年损失变化排序）。"""
    base = evaluate(case["demand_pcs_per_shift"], case["margin_cny_per_piece"],
                    case["changeover_min"])
    base_gap = base["constraint"]["gap_pcs"]
    base_loss = base["constraint"]["annual_lost_contribution_cny"]
    base_key = _verdict_key(base, base_gap, case["margin_cny_per_piece"])

    rows = []
    for key, (label, unit) in INPUT_LABELS.items():
        value = float(case[key])
        low = max(1.0, value * (1 - pct))
        high = value * (1 + pct)
        sides = []
        for v in (low, high):
            kw = {"demand_pcs_per_shift": case["demand_pcs_per_shift"],
                  "margin_cny_per_piece": case["margin_cny_per_piece"],
                  "changeover_min": case["changeover_min"]}
            kw[key] = v
            e = evaluate(kw["demand_pcs_per_shift"], kw["margin_cny_per_piece"],
                         kw["changeover_min"])
            gap = e["constraint"]["gap_pcs"]
            sides.append({"value": v,
                          "gap_pcs": round(gap, 1),
                          "annual_lost_cny": round(e["constraint"]["annual_lost_contribution_cny"], 0),
                          "verdict_key": _verdict_key(e, gap, kw["margin_cny_per_piece"])})
        impact = max(abs(x["annual_lost_cny"] - base_loss) for x in sides)
        flips = any(x["verdict_key"] != base_key for x in sides)
        rows.append({
            "key": key,
            "label": label,
            "unit": unit,
            "base": round(value, 1),
            "low": round(low, 1),
            "high": round(high, 1),
            "impact_cny": round(impact, 0),
            "flips_verdict": flips,
            "sides": sides,
        })
    rows.sort(key=lambda r: r["impact_cny"], reverse=True)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


def _intake(csv_path: str | Path | None, interval_s: float) -> tuple[dict | None, str]:
    if not csv_path:
        return None, "未提供数据"
    doc = validate_rows(read_table(csv_path), expected_interval_s=interval_s)
    return doc, "仿真数据（生成）" if doc.get("simulated") else "客户数据"


def _detect(doc: dict, truth: list[dict]) -> list[dict]:
    """把注入清单与质量门报出的错误/告警对齐。"""
    codes = {}
    for item in doc.get("errors", []) + doc.get("warnings", []):
        codes[item["code"]] = codes.get(item["code"], 0) + 1
    rows = []
    for t in truth:
        if t["code"] == "missing":
            got = doc["stats"]["missing_rate"] > 0.005
            evidence = f"缺失率 {doc['stats']['missing_rate'] * 100:.1f}%"
        else:
            got = codes.get(t["code"], 0) > 0
            evidence = f"报出 {codes.get(t['code'], 0)} 行"
        rows.append({"code": t["code"], "injected": t["injected"], "note": t["note"],
                     "detected": got, "evidence": evidence})
    return rows


def build_sprint(case: dict, csv_path: str | Path | None = None,
                 out_dir: str | Path = "out/sprint",
                 truth_path: str | Path | None = None) -> dict:
    case = validate_case(case)
    d = diagnose(case["demand_pcs_per_shift"], case["margin_cny_per_piece"],
                 case["changeover_min"])
    e = evaluate(case["demand_pcs_per_shift"], case["margin_cny_per_piece"],
                 case["changeover_min"])
    intake, data_status = _intake(csv_path, case["sample_interval_s"])
    if case["is_demo"] and intake:
        data_status = "仿真数据（生成）"
    truth = None
    if truth_path:
        truth = json.loads(Path(truth_path).read_text(encoding="utf-8")).get("truth")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = f"{case['client_code']}"

    sprint = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "case": case,
        "diagnosis": {
            "headline": d["headline"],
            "verdict": d["verdict"],
            "capacity_pcs_per_shift": e["constraint"]["capacity_pcs_per_shift"],
            "gap_pcs": round(d["gap_pcs"], 1),
            "gap_pct": round(e["constraint"]["gap_pct"], 1),
            "annual_lost_contribution_cny": round(d["annual_lost_contribution_cny"], 0),
            "top_action": d["top_action"],
            "thresholds": d["thresholds"],
            "risks": d["risks"],
            "next_30d": d["next_30d"],
        },
        "levers": e["levers"],
        "sensitivity": sensitivity(case),
        "sensitivity_rank": sensitivity_rank(case),
        "data": {
            "status": data_status,
            "accepted": intake["accepted"] if intake else None,
            "stats": intake["stats"] if intake else None,
            "gates": intake["quality_gates"] if intake else [],
            "errors": intake["errors"] if intake else [],
            "warnings": intake["warnings"] if intake else [],
            "boundary": intake["boundary"] if intake else
            "未收到客户数据；本报告只列接入要求，不做数据结论。",
            "simulated": bool(intake and data_status == "仿真数据"),
            "detection": _detect(intake, truth) if (intake and truth) else [],
        },
        "deliverables": {
            "conclusion_pdf": f"诊断结论-{base}.pdf",
            "data_pdf": f"数据质量报告-{base}.pdf",
            "trail_json": f"计算轨迹-{base}.json",
            "recompute_py": f"recompute-{base}.py",
            "readme_md": f"交付说明-{base}.md",
        },
        "scope": {
            "mode": "远程交付（不含现场）",
            "acceptance": "交付物邮件确认或付款视为验收；不含现场签字",
            "out_of_scope": ["现场安装与接线", "SAT 现场验收", "安全认证", "设备采购"],
        },
        "boundary": [
            "结论只基于输入口径的三数与数据；未做现场核实、未测真实节拍。",
            "四类损失口径不可相加；缺口封顶，不承诺产量或收益。",
            "数据只做质量门与诊断用途，不用于安全或验收结论。",
            "本包不含现场、不含改造实施、不含设备采购。",
        ],
    }
    (out / f"计算轨迹-{base}.json").write_text(
        json.dumps(sprint, ensure_ascii=False, indent=2), encoding="utf-8")
    return sprint


def write_case_template(path: str | Path) -> str:
    sample = {
        "client_code": "DEMO-01",
        "client_label": "演示客户（虚拟，非真实）",
        "industry": "3C 装配（示例）",
        "demand_pcs_per_shift": 5200,
        "margin_cny_per_piece": 3.0,
        "changeover_min": 10.0,
        "days_per_year": 250,
        "is_demo": True,
        "data_note": "演示遥测 36 行 / 1 s 间隔，仅用于展示接入格式",
    }
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)


def write_demo_csv(path: str | Path) -> str:
    """生成 36 行演示遥测（2 资产 / 3 信号），只用于展示接入格式。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    signals = [("Line-01", "OperationalData/State", "state"),
               ("Line-01", "OperationalData/Count", "count"),
               ("Robot-01", "OperationalData/State", "state")]
    for i in range(12):
        for j, (asset, signal, unit) in enumerate(signals):
            rows.append({"ts": f"{i * 1.0:.1f}", "asset_id": asset, "signal": signal,
                         "value": str(round(100 + i * 2 + j, 1)), "unit": unit})
    with p.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["ts", "asset_id", "signal", "value", "unit"])
        w.writeheader()
        w.writerows(rows)
    return str(p)


__all__ = ["build_sprint", "load_case", "validate_case", "sensitivity", "sensitivity_rank",
           "write_case_template", "write_demo_csv", "CaseError"]
