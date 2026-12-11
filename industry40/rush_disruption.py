"""急单 + 单台设备故障：双资源能否把故障吸收掉，取决于派工是否可改。

口径：
- 沿用 `rush_order` 的双资源急单场景：120 min 释放 WO-RUSH-006，450 件 PLATE-01，due 230 min；
- CELL-01 在 150 min 停机 25 min，覆盖 WO-DEMO-005 的加工；
- 三个方案：无故障、故障后固定派工（急单仍留 CELL-01）、故障后改派 CELL-02；
- 已开工订单不抢占；预齐套物料；结果不回写 PLC，不是实际插单承诺。
"""
from __future__ import annotations

import argparse
import copy
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import DEFAULT_CHANGEOVER_MATRIX
from .order_run_parallel import DEFAULT_OUT
from .rush_order import RUSH_ORDER, build_rush_order, _resource_plan, _totals

FAULT = {
    "resource_id": "CELL-01",
    "start_min": 150.0,
    "duration_min": 25.0,
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _retime(row: dict, start: float, end: float, setup: float | None = None,
            product_from: str | None = None) -> dict:
    out = copy.deepcopy(row)
    out["start_min"] = round(start, 1)
    out["end_min"] = round(end, 1)
    if setup is not None:
        out["changeover_min"] = round(setup, 1)
    if product_from is not None:
        out["changeover_from"] = product_from
    out["late_min"] = round(max(0.0, end - float(out["due_min"])), 1)
    out["status"] = "LATE" if out["late_min"] > 0 else (
        "TIGHT" if float(out["due_min"]) - end < 15 else "PLANNED")
    return out


def _apply_fault(rows: list[dict], fault: dict = FAULT) -> list[dict]:
    """按资源序列平移：与故障窗重叠的工序在故障开始处暂停，后续工序整体顺延。"""
    own = sorted((copy.deepcopy(r) for r in rows if r["resource_id"] == fault["resource_id"]),
                 key=lambda r: r["start_min"])
    others = [copy.deepcopy(r) for r in rows if r["resource_id"] != fault["resource_id"]]
    f0 = float(fault["start_min"])
    f1 = f0 + float(fault["duration_min"])
    delay = 0.0
    out = []
    for row in own:
        start = row["start_min"] + delay
        end = row["end_min"] + delay
        # 全停窗内损失的是“从进入故障到恢复”的整段时间，不是与工序的交集。
        if start < f1 and end > f0:
            pause = min(float(fault["duration_min"]), f1 - max(start, f0))
            end += pause
            delay += pause
        out.append(_retime(row, start, end))
    return sorted(out + others, key=lambda r: (r["resource_id"], r["start_min"]))


def _plan(name: str, label: str, rows: list[dict], resources: int, note: str) -> dict:
    all_rows = sorted(rows, key=lambda r: (r["start_min"], r["resource_id"]))
    by_resource: dict[str, list[dict]] = {}
    for row in all_rows:
        by_resource.setdefault(row["resource_id"], []).append(row)
    return {
        "name": name,
        "label": label,
        "mode": "what-if",
        "resources": resources,
        "note": note,
        "rows": all_rows,
        "resource_plans": [
            _resource_plan(rid, by_resource.get(rid, []))
            for rid in ("CELL-01", "CELL-02")
        ],
        "totals": _totals(all_rows, resources),
    }


def _base_rush_rows() -> list[dict]:
    rush = build_rush_order()
    plan = next(p for p in rush["plans"] if p["name"] == "dual_rush")
    return copy.deepcopy(plan["rows"])


def _fixed_plan(base_rows: list[dict]) -> list[dict]:
    return _apply_fault(base_rows)


def _reroute_plan(base_rows: list[dict]) -> list[dict]:
    without_rush = [copy.deepcopy(r) for r in base_rows if r["order_id"] != RUSH_ORDER["order_id"]]
    faulted = _apply_fault(without_rush)
    cell2 = sorted((r for r in faulted if r["resource_id"] == "CELL-02"),
                   key=lambda r: r["start_min"])
    last = cell2[-1]
    rush_row = next(r for r in base_rows if r["order_id"] == RUSH_ORDER["order_id"])
    setup = DEFAULT_CHANGEOVER_MATRIX.minutes(last["product"], RUSH_ORDER["product"])
    start = last["end_min"] + setup
    end = start + float(rush_row["run_min"])
    retimed = _retime(rush_row, start, end, setup=setup, product_from=last["product"])
    retimed["resource_id"] = "CELL-02"
    retimed["resource_label"] = "SCARA 单元 2"
    retimed["sequence"] = len(cell2) + 1
    rows = [r for r in faulted if r["resource_id"] != "CELL-02"] + cell2 + [retimed]
    return sorted(rows, key=lambda r: (r["resource_id"], r["start_min"]))


def _late_summary(rows: list[dict]) -> tuple[int, float]:
    late = [r for r in rows if r["late_min"] > 0]
    return len(late), round(sum(r["late_min"] for r in late), 1)


def _sweep(base_rows: list[dict], durations: tuple[float, ...] = (10.0, 25.0, 40.0)) -> list[dict]:
    out = []
    for duration in durations:
        fault = dict(FAULT, duration_min=duration)
        fixed = _apply_fault(base_rows, fault)
        fixed_late_n, fixed_late = _late_summary(fixed)
        reroute = _reroute_plan(base_rows)
        reroute_late_n, reroute_late = _late_summary(reroute)
        out.append({
            "duration_min": duration,
            "fixed_late_orders": fixed_late_n,
            "fixed_late_min": fixed_late,
            "fixed_makespan_min": max(r["end_min"] for r in fixed),
            "reroute_late_orders": reroute_late_n,
            "reroute_late_min": reroute_late,
            "reroute_makespan_min": max(r["end_min"] for r in reroute),
        })
    return out


def build_rush_disruption(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    no_fault = _plan("dual_rush_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    fixed_rows = _fixed_plan(base_rows)
    fixed = _plan("dual_rush_fixed", "故障后 · 急单留 CELL-01", fixed_rows, 2,
                  "CELL-01 停 25 min，005 结束从 181.1 推到 206.1，急单顺延。")
    reroute_rows = _reroute_plan(base_rows)
    reroute = _plan("dual_rush_reroute", "故障后 · 急单改派 CELL-02", reroute_rows, 2,
                    "003 已在 CELL-02 加工到 195.6；急单同属 PLATE-01，零换型接续。")
    plans = [no_fault, fixed, reroute]
    by = {p["name"]: p for p in plans}
    fixed_rush = next(r for r in by["dual_rush_fixed"]["rows"] if r["order_id"] == RUSH_ORDER["order_id"])
    reroute_rush = next(r for r in by["dual_rush_reroute"]["rows"] if r["order_id"] == RUSH_ORDER["order_id"])
    fixed_late_n, fixed_late = _late_summary(by["dual_rush_fixed"]["rows"])
    reroute_late_n, reroute_late = _late_summary(by["dual_rush_reroute"]["rows"])
    c = {
        "fault_resource": FAULT["resource_id"],
        "fault_start_min": FAULT["start_min"],
        "fault_duration_min": FAULT["duration_min"],
        "no_fault_end": no_fault["totals"]["wall_clock_min"],
        "fixed_end": fixed["totals"]["wall_clock_min"],
        "reroute_end": reroute["totals"]["wall_clock_min"],
        "fixed_late": f"{fixed_late_n} / {fixed_late:.1f}",
        "reroute_late": f"{reroute_late_n} / {reroute_late:.1f}",
        "fixed_rush_row": {"resource": fixed_rush["resource_id"],
                           "start": fixed_rush["start_min"], "end": fixed_rush["end_min"],
                           "late": fixed_rush["late_min"]},
        "reroute_rush_row": {"resource": reroute_rush["resource_id"],
                             "start": reroute_rush["start_min"], "end": reroute_rush["end_min"],
                             "late": reroute_rush["late_min"],
                             "setup": reroute_rush["changeover_min"]},
        "fixed_delay_vs_no_fault": round(fixed["totals"]["wall_clock_min"]
                                         - no_fault["totals"]["wall_clock_min"], 1),
        "reroute_delay_vs_no_fault": round(reroute["totals"]["wall_clock_min"]
                                           - no_fault["totals"]["wall_clock_min"], 1),
        "finding": (
            f"CELL-01 在 150 min 停 25 min 后，急单留 CELL-01 会拖到 "
            f"{fixed_rush['end_min']:.1f} min、延 {fixed_rush['late_min']:.1f} min；"
            f"改派 CELL-02 后 003 已加工到 195.6 min，急单零换型接续到 "
            f"{reroute_rush['end_min']:.1f} min，0 延期，末单只晚 "
            f"{reroute['totals']['wall_clock_min'] - no_fault['totals']['wall_clock_min']:.1f} min。"
        ),
    }
    return {
        "schema": "plc-scara/rush-disruption/1.0",
        "generated_at": _now(),
        "positioning": (
            "急单 + 单台设备故障 what-if：CELL-01 在 150 min 停 25 min；"
            "比较固定派工与改派 CELL-02；已开工订单不抢占，预齐套物料；"
            "不是实际故障恢复或插单承诺。"
        ),
        "fault": dict(FAULT),
        "rush_order": dict(RUSH_ORDER, release_at_min=120.0),
        "plans": plans,
        "sensitivity": _sweep(base_rows),
        "comparison": c,
        "recommended_reading": "reroute_preserves_due_date",
    }


def write_rush_disruption(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                          stem: str = "rush_disruption") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["plan", "resource_id", "sequence", "order_id", "product", "qty", "due_min",
              "changeover_from", "changeover_min", "run_min", "start_min", "end_min",
              "late_min", "rush_inserted", "oee_pct", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"],
                                 **{k: row.get(k) for k in fields if k != "plan"}})
    c = doc["comparison"]
    cards = f"""
<div class="cards">
<div class="card"><div class="k">NO FAULT</div><div class="v">{c['no_fault_end']:.1f} min</div>
<div class="s">0 延期 · 急单 CELL-01</div></div>
<div class="card"><div class="k">FAULT 25 min / 固定派工</div><div class="v">{c['fixed_end']:.1f} min</div>
<div class="s">延期 {c['fixed_late']} · 急单 {c['fixed_rush_row']['start']:.1f}–{c['fixed_rush_row']['end']:.1f}</div></div>
<div class="card"><div class="k">FAULT 25 min / 改派 CELL-02</div><div class="v">{c['reroute_end']:.1f} min</div>
<div class="s">延期 {c['reroute_late']} · 急单 {c['reroute_rush_row']['start']:.1f}–{c['reroute_rush_row']['end']:.1f}</div></div>
</div>"""
    plan_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['resources']}</td>"
        f"<td>{p['totals']['setup_min']:.0f}</td><td>{p['totals']['wall_clock_min']:.1f}</td>"
        f"<td>{p['totals']['late_orders']} / {p['totals']['late_min']:.1f}</td>"
        f"<td>{p['totals']['oee_pct']:.1f}%</td></tr>"
        for p in doc["plans"])
    sweep_rows = "".join(
        f"<tr><td>{s['duration_min']:.0f}</td><td>{s['fixed_late_orders']} / {s['fixed_late_min']:.1f}</td>"
        f"<td>{s['fixed_makespan_min']:.1f}</td><td>{s['reroute_late_orders']} / {s['reroute_late_min']:.1f}</td>"
        f"<td>{s['reroute_makespan_min']:.1f}</td></tr>"
        for s in doc["sensitivity"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>急单 + 设备故障 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>急单 + 设备故障 · 双资源还能不能吸收</h1>
<div class="sub">CELL-01 在 150 min 停 25 min · 急单 450 件 PLATE-01 · 120 min 释放 · due 230 min · 预齐套 · 已开工订单不抢占</div>
{cards}
<table><tr><th>方案</th><th>资源</th><th>换型 min</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<h2>故障时长敏感性</h2>
<table><tr><th>停机 min</th><th>固定派工 延期</th><th>固定派工 末单</th><th>改派 延期</th><th>改派 末单</th></tr>{sweep_rows}</table>
<p class="note">故障后急单留 CELL-01 会被 005 的停机顺延拖到 {c['fixed_rush_row']['end']:.1f} min，延 {c['fixed_rush_row']['late']:.1f} min；改派 CELL-02 时 003 已在加工，195.6 min 结束后急单同属 PLATE-01，零换型接续。结果不回写 PLC，不代表实际故障恢复承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="急单 + CELL-01 故障 what-if")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_rush_disruption()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_rush_disruption(doc, out)
    c = doc["comparison"]
    print(f"[rush-disruption] no_fault={c['no_fault_end']} min  fixed={c['fixed_end']} min "
          f"late={c['fixed_late']}  reroute={c['reroute_end']} min late={c['reroute_late']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
