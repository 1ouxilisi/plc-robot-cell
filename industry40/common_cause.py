"""共因故障：同一停机窗同时打掉两个 SCARA 单元，验证“改派恢复”是否还成立。

口径：
- 沿用 `rush_order` 的双资源急单场景：120 min 释放 WO-RUSH-006，450 件 PLATE-01，due 230 min；
- 共因故障 150 min 开始、停 25 min，CELL-01/CELL-02 同时不可用；
- 四个方案：无故障、共因后固定派工、共因后改派 CELL-02、90 min 预告并预留 CELL-02；
- 已开工订单不抢占；预齐套物料；结果不回写 PLC，不是实际故障恢复承诺。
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
from .rush_order import RUSH_ORDER, _run_min
from .rush_disruption import FAULT, _apply_fault, _base_rush_rows, _plan, _retime

COMMON_FAULT = {
    "start_min": 150.0,
    "duration_min": 25.0,
    "resources": ["CELL-01", "CELL-02"],
    "cause": "同一电源/网络/夹具共因",
}
NOTICE_AT = 90.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _common_rows(base_rows: list[dict], duration: float = COMMON_FAULT["duration_min"]) -> list[dict]:
    out: list[dict] = []
    for rid in COMMON_FAULT["resources"]:
        rows = [r for r in base_rows if r["resource_id"] == rid]
        out += _apply_fault(rows, dict(FAULT, resource_id=rid, duration_min=duration))
    return sorted(out, key=lambda r: (r["resource_id"], r["start_min"]))


def _reroute_rows(base_rows: list[dict], duration: float) -> list[dict]:
    faulted = _common_rows(base_rows, duration)
    without_rush = [copy.deepcopy(r) for r in faulted if r["order_id"] != RUSH_ORDER["order_id"]]
    cell2 = sorted((r for r in without_rush if r["resource_id"] == "CELL-02"),
                   key=lambda r: r["start_min"])
    last = cell2[-1]
    rush_row = next(r for r in base_rows if r["order_id"] == RUSH_ORDER["order_id"])
    setup = DEFAULT_CHANGEOVER_MATRIX.minutes(last["product"], RUSH_ORDER["product"])
    start = last["end_min"] + setup
    end = start + float(rush_row["run_min"])
    row = _retime(rush_row, start, end, setup=setup, product_from=last["product"])
    row["resource_id"] = "CELL-02"
    row["resource_label"] = "SCARA 单元 2"
    row["sequence"] = len(cell2) + 1
    return sorted([r for r in without_rush if r["resource_id"] != "CELL-02"] + cell2 + [row],
                  key=lambda r: (r["resource_id"], r["start_min"]))


def _reserve_rows(base_rows: list[dict], duration: float) -> list[dict]:
    """90 min 预告：CELL-02 在 004 后不启动 003，等 120 min 急单释放后先做急单。

    这是反事实对照，不是当前 release-only 策略；用于量化“预留窗口”需要付出多少 makespan。
    """
    cell1 = [r for r in base_rows if r["resource_id"] == "CELL-01"
             and r["order_id"] != RUSH_ORDER["order_id"]]
    cell2 = sorted((r for r in base_rows if r["resource_id"] == "CELL-02"),
                   key=lambda r: r["start_min"])
    order4, order3 = cell2[0], cell2[1]
    rush_row = next(r for r in base_rows if r["order_id"] == RUSH_ORDER["order_id"])
    f0 = float(FAULT["start_min"])
    f1 = f0 + duration
    setup_rush = DEFAULT_CHANGEOVER_MATRIX.minutes(order4["product"], RUSH_ORDER["product"])
    rush_start = 120.0 + setup_rush
    rush_end = rush_start + float(rush_row["run_min"])
    pause = 0.0
    if rush_start < f1 and rush_end > f0:
        pause = min(duration, f1 - max(rush_start, f0))
    rush_end += pause
    rush = _retime(rush_row, rush_start, rush_end, setup=setup_rush, product_from=order4["product"])
    rush["resource_id"] = "CELL-02"
    rush["resource_label"] = "SCARA 单元 2"
    rush["sequence"] = 2
    setup3 = DEFAULT_CHANGEOVER_MATRIX.minutes(RUSH_ORDER["product"], order3["product"])
    start3 = rush_end + setup3
    end3 = start3 + float(order3["run_min"])
    order3_new = _retime(order3, start3, end3, setup=setup3, product_from=RUSH_ORDER["product"])
    order3_new["sequence"] = 3
    cell2_new = [copy.deepcopy(order4), rush, order3_new]
    cell1_faulted = _apply_fault(cell1, dict(FAULT, resource_id="CELL-01", duration_min=duration))
    return sorted(cell1_faulted + cell2_new, key=lambda r: (r["resource_id"], r["start_min"]))


def _late(rows: list[dict]) -> tuple[int, float, float]:
    late = [r for r in rows if r["late_min"] > 0]
    return len(late), round(sum(r["late_min"] for r in late), 1), round(
        max(r["end_min"] for r in rows), 1)


def _sweep(base_rows: list[dict], durations: tuple[float, ...] = (10.0, 25.0, 40.0)) -> list[dict]:
    out = []
    for duration in durations:
        fixed = _common_rows(base_rows, duration)
        reroute = _reroute_rows(base_rows, duration)
        reserve = _reserve_rows(base_rows, duration)
        f_n, f_late, f_end = _late(fixed)
        r_n, r_late, r_end = _late(reroute)
        v_n, v_late, v_end = _late(reserve)
        out.append({
            "duration_min": duration,
            "fixed_late_orders": f_n, "fixed_late_min": f_late, "fixed_makespan_min": f_end,
            "reroute_late_orders": r_n, "reroute_late_min": r_late, "reroute_makespan_min": r_end,
            "reserve_late_orders": v_n, "reserve_late_min": v_late, "reserve_makespan_min": v_end,
        })
    return out


def build_common_cause(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    no_fault = _plan("common_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    fixed = _plan("common_fixed", "共因 25 min · 固定派工", _common_rows(base_rows), 2,
                  "两台同时停 25 min；CELL-01 的 005 顺延，急单继续排在 005 后。")
    reroute = _plan("common_reroute", "共因 25 min · 改派 CELL-02", _reroute_rows(base_rows, 25.0), 2,
                    "CELL-02 的 003 也被同一故障顺延到 220.6 min，改派不再占优。")
    reserve = _plan("common_reserve", "共因 25 min · 预告预留 CELL-02", _reserve_rows(base_rows, 25.0), 2,
                    "反事实：90 min 预告，CELL-02 预留窗口先做急单；以 makespan 换交期。")
    plans = [no_fault, fixed, reroute, reserve]
    by = {p["name"]: p for p in plans}
    fixed_rush = next(r for r in by["common_fixed"]["rows"] if r["order_id"] == RUSH_ORDER["order_id"])
    reroute_rush = next(r for r in by["common_reroute"]["rows"] if r["order_id"] == RUSH_ORDER["order_id"])
    reserve_rush = next(r for r in by["common_reserve"]["rows"] if r["order_id"] == RUSH_ORDER["order_id"])
    fn, fl, fe = _late(by["common_fixed"]["rows"])
    rn, rl, re = _late(by["common_reroute"]["rows"])
    vn, vl, ve = _late(by["common_reserve"]["rows"])
    c = {
        "fault_start_min": COMMON_FAULT["start_min"],
        "fault_duration_min": COMMON_FAULT["duration_min"],
        "fault_scope": COMMON_FAULT["resources"],
        "no_fault_end": no_fault["totals"]["wall_clock_min"],
        "fixed_end": fe,
        "reroute_end": re,
        "reserve_end": ve,
        "fixed_late": f"{fn} / {fl:.1f}",
        "reroute_late": f"{rn} / {rl:.1f}",
        "reserve_late": f"{vn} / {vl:.1f}",
        "fixed_rush_row": {"resource": fixed_rush["resource_id"], "start": fixed_rush["start_min"],
                           "end": fixed_rush["end_min"], "late": fixed_rush["late_min"]},
        "reroute_rush_row": {"resource": reroute_rush["resource_id"], "start": reroute_rush["start_min"],
                             "end": reroute_rush["end_min"], "late": reroute_rush["late_min"],
                             "setup": reroute_rush["changeover_min"]},
        "reserve_rush_row": {"resource": reserve_rush["resource_id"], "start": reserve_rush["start_min"],
                             "end": reserve_rush["end_min"], "late": reserve_rush["late_min"],
                             "setup": reserve_rush["changeover_min"]},
        "reroute_premium_vs_fixed": round(re - fe, 1),
        "reserve_premium_vs_no_fault": round(ve - no_fault["totals"]["wall_clock_min"], 1),
        "finding": (
            f"共因停 25 min 后，固定派工把急单拖到 {fixed_rush['end_min']:.1f} min、延 {fixed_rush['late_min']:.1f} min；"
            f"改派 CELL-02 反而拖到 {reroute_rush['end_min']:.1f} min（003 也被同一故障顺延），"
            f"比固定派工多晚 {re - fe:.1f} min。只有 90 min 预告并预留 CELL-02 才能 0 延期，"
            f"代价是末单 {ve:.1f} min、比无故障多 {ve - no_fault['totals']['wall_clock_min']:.1f} min。"
        ),
    }
    return {
        "schema": "plc-scara/common-cause/1.0",
        "generated_at": _now(),
        "positioning": (
            "共因故障 what-if：150 min 起两台 SCARA 同时停 25 min；"
            "比较固定派工、改派与预告预留；已开工订单不抢占，预齐套物料；"
            "不是实际故障恢复或插单承诺。"
        ),
        "common_fault": dict(COMMON_FAULT),
        "rush_order": dict(RUSH_ORDER, release_at_min=120.0),
        "plans": plans,
        "sensitivity": _sweep(base_rows),
        "comparison": c,
        "recommended_reading": "common_cause_invalidates_reroute",
    }


def write_common_cause(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                       stem: str = "common_cause") -> dict[str, str]:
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
<div class="card"><div class="k">COMMON 25 min / 固定派工</div><div class="v">{c['fixed_end']:.1f} min</div>
<div class="s">延期 {c['fixed_late']} · 急单 {c['fixed_rush_row']['start']:.1f}–{c['fixed_rush_row']['end']:.1f}</div></div>
<div class="card"><div class="k">COMMON 25 min / 改派 CELL-02</div><div class="v">{c['reroute_end']:.1f} min</div>
<div class="s">延期 {c['reroute_late']} · 急单 {c['reroute_rush_row']['start']:.1f}–{c['reroute_rush_row']['end']:.1f}</div></div>
</div>"""
    plan_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['resources']}</td>"
        f"<td>{p['totals']['setup_min']:.0f}</td><td>{p['totals']['wall_clock_min']:.1f}</td>"
        f"<td>{p['totals']['late_orders']} / {p['totals']['late_min']:.1f}</td>"
        f"<td>{p['totals']['oee_pct']:.1f}%</td></tr>"
        for p in doc["plans"])
    sweep_rows = "".join(
        f"<tr><td>{s['duration_min']:.0f}</td>"
        f"<td>{s['fixed_late_orders']} / {s['fixed_late_min']:.1f}</td><td>{s['fixed_makespan_min']:.1f}</td>"
        f"<td>{s['reroute_late_orders']} / {s['reroute_late_min']:.1f}</td><td>{s['reroute_makespan_min']:.1f}</td>"
        f"<td>{s['reserve_late_orders']} / {s['reserve_late_min']:.1f}</td><td>{s['reserve_makespan_min']:.1f}</td></tr>"
        for s in doc["sensitivity"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>共因故障 · PLC × SCARA</title>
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
<h1>共因故障 · 改派路径为什么会失效</h1>
<div class="sub">150 min 起 CELL-01/CELL-02 同时停 25 min · 急单 450 件 PLATE-01 · 120 min 释放 · due 230 min · 预齐套 · 已开工订单不抢占</div>
{cards}
<table><tr><th>方案</th><th>资源</th><th>换型 min</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<h2>共因时长敏感性</h2>
<table><tr><th>停机 min</th><th>固定 延期</th><th>固定 末单</th><th>改派 延期</th><th>改派 末单</th><th>预留 延期</th><th>预留 末单</th></tr>{sweep_rows}</table>
<p class="note">共因停 25 min 后，固定派工急单 {c['fixed_rush_row']['start']:.1f}–{c['fixed_rush_row']['end']:.1f} min、延 {c['fixed_rush_row']['late']:.1f} min；改派 CELL-02 反而 {c['reroute_rush_row']['start']:.1f}–{c['reroute_rush_row']['end']:.1f} min、延 {c['reroute_rush_row']['late']:.1f} min，因为 003 也被同一故障顺延。只有 90 min 预告并预留 CELL-02 才能 0 延期，代价是末单 {c['reserve_end']:.1f} min，比无故障多 {c['reserve_premium_vs_no_fault']:.1f} min。结果不回写 PLC，不代表实际故障恢复承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="共因故障 what-if：两台同时停 25 min")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_common_cause()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_common_cause(doc, out)
    c = doc["comparison"]
    print(f"[common-cause] no_fault={c['no_fault_end']} min  fixed={c['fixed_end']} late={c['fixed_late']}  "
          f"reroute={c['reroute_end']} late={c['reroute_late']}  reserve={c['reserve_end']} late={c['reserve_late']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
