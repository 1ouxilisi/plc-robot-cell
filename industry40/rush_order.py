"""急单插入：营业/客户在班中插入一张高优先级订单，观察单/双资源吸收能力。

口径：
- baseline 使用预齐套物料，隔离“急单插入”变量；
- 120 min 释放急单 WO-RUSH-006，PLATE-01，450 件，due 230 min；
- 已经开工的订单不抢占，只允许在剩余顺序中插入急单；
- 单资源枚举插入位置；双资源枚举插入到哪个单元、哪个位置；
- 结果不回写 PLC，不是实际插单承诺。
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

from .order_run import DEFAULT_CHANGEOVER_MATRIX, PRODUCTS, quality_breakdown
from .order_run_parallel import DEFAULT_OUT, build_parallel_order_run

BASE_UPH = 858.0
BASE_CYCLE_S = 3.55
RELEASE_AT = 120.0
RUSH_ORDER = {
    "order_id": "WO-RUSH-006",
    "product": "PLATE-01",
    "qty": 450,
    "due_min": 230,
    "priority": "RUSH",
    "customer": "RUSH-CUSTOMER",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _run_min(qty: int, product_id: str, base_uph: float, base_cycle_s: float) -> tuple[float, float]:
    product = PRODUCTS[product_id]
    uph = product.uph(base_uph, base_cycle_s)
    return float(qty) / uph * 60.0, uph


def _make_row(order: dict, setup: float, start: float, product_from: str,
              resource_id: str, base_uph: float, base_cycle_s: float) -> dict:
    product = PRODUCTS[order["product"]]
    run, uph = _run_min(int(order["qty"]), product.product_id, base_uph, base_cycle_s)
    quality = quality_breakdown(int(order["qty"]), product, setup)
    end = start + run
    late = max(0.0, end - float(order["due_min"]))
    availability = run / (run + setup) if (run + setup) else 0.0
    return {
        "resource_id": resource_id,
        "resource_label": "SCARA 单元 1" if resource_id == "CELL-01" else "SCARA 单元 2",
        "sequence": 0,
        "order_id": order["order_id"],
        "product": product.product_id,
        "product_name": product.name,
        "qty": int(order["qty"]),
        "due_min": int(order["due_min"]),
        "priority": order.get("priority", "NORMAL"),
        "changeover_from": product_from,
        "changeover_min": setup,
        "run_min": round(run, 1),
        "material_required": int(round(float(order["qty"]) * 1.0)),
        "material_ready_min": round(start, 1),
        "material_wait_min": 0.0,
        "material_shortage_qty": 0,
        "material_status": "READY",
        "setup_wait_for_technician_min": 0.0,
        "start_min": round(start, 1),
        "end_min": round(end, 1),
        "late_min": round(late, 1),
        "uph": round(uph, 0),
        "good": quality["good"],
        "rework": quality["rework"],
        "scrap": quality["scrap"],
        "fpy_pct": round(quality["good"] / float(order["qty"]) * 100.0, 1),
        "oee_pct": round(availability * 0.976 * (quality["good"] / float(order["qty"])) * 100.0, 1),
        "energy_kwh": round(float(order["qty"]) * product.energy_kwh_per_piece + (0.02 if setup else 0.0), 4),
        "status": "LATE" if late > 0 else ("TIGHT" if float(order["due_min"]) - end < 15 else "PLANNED"),
        "rush_inserted": order["order_id"] == RUSH_ORDER["order_id"],
    }


def _append_sequence(committed: list[dict], remaining: list[dict], rush_index: int | None,
                     base_uph: float, base_cycle_s: float,
                     resource_id: str, initial_product: str) -> list[dict]:
    """committed 行保持不动，remaining 按顺序重排；rush_index 是 remaining 中的插入点。"""
    rows = [copy.deepcopy(r) for r in committed]
    state_free = max((r["end_min"] for r in rows), default=0.0)
    product_from = rows[-1]["product"] if rows else initial_product
    queue = [copy.deepcopy(r) for r in remaining]
    if rush_index is not None:
        queue.insert(max(0, min(rush_index, len(queue))), dict(RUSH_ORDER))
    for order in queue:
        setup = DEFAULT_CHANGEOVER_MATRIX.minutes(product_from, order["product"])
        start = state_free + setup
        row = _make_row(order, setup, start, product_from, resource_id, base_uph, base_cycle_s)
        row["sequence"] = len(rows) + 1
        rows.append(row)
        state_free = row["end_min"]
        product_from = row["product"]
    return rows


def _totals(rows: list[dict], resources: int) -> dict:
    setup = sum(r["changeover_min"] for r in rows)
    run = sum(r["run_min"] for r in rows)
    wall = max((r["end_min"] for r in rows), default=0.0)
    qty = sum(r["qty"] for r in rows)
    good = sum(r["good"] for r in rows)
    capacity = 384 * resources
    return {
        "orders": len(rows),
        "qty": qty,
        "setup_min": round(setup, 1),
        "run_min": round(run, 1),
        "load_min": round(setup + run, 1),
        "capacity_min": capacity,
        "capacity_used_pct": round((setup + run) / capacity * 100.0, 1) if capacity else 0.0,
        "wall_clock_min": round(wall, 1),
        "late_orders": sum(1 for r in rows if r["late_min"] > 0),
        "late_min": round(sum(r["late_min"] for r in rows), 1),
        "good": good,
        "rework": sum(r["rework"] for r in rows),
        "scrap": sum(r["scrap"] for r in rows),
        "fpy_pct": round(good / qty * 100.0, 1) if qty else 0.0,
        "oee_pct": round(sum(r["oee_pct"] * r["run_min"] for r in rows) / run, 1) if run else 0.0,
        "material_wait_min": round(sum(r["material_wait_min"] for r in rows), 1),
        "window_overflow": wall > 384,
        "feasible": setup + run <= capacity,
    }


def _resource_plan(resource_id: str, rows: list[dict]) -> dict:
    busy = sum(r["changeover_min"] + r["run_min"] for r in rows)
    return {
        "resource_id": resource_id,
        "label": rows[0]["resource_label"] if rows else resource_id,
        "sequence": [r["order_id"] for r in rows],
        "rows": rows,
        "totals": {
            "orders": len(rows),
            "qty": sum(r["qty"] for r in rows),
            "setup_min": round(sum(r["changeover_min"] for r in rows), 1),
            "run_min": round(sum(r["run_min"] for r in rows), 1),
            "busy_min": round(busy, 1),
            "end_min": round(max((r["end_min"] for r in rows), default=0.0), 1),
        },
    }


def _single_candidates(base_plan: dict, base_uph: float, base_cycle_s: float) -> list[dict]:
    rows = base_plan["rows"]
    committed = [r for r in rows if r["start_min"] < RELEASE_AT]
    remaining = [r for r in rows if r["start_min"] >= RELEASE_AT]
    out = []
    for idx in range(len(remaining) + 1):
        adjusted = _append_sequence(committed, remaining, idx, base_uph, base_cycle_s,
                                    "CELL-01", "PLATE-02")
        out.append({
            "name": "single_rush",
            "label": "单资源 · 急单插入",
            "mode": "single",
            "resources": 1,
            "rows": adjusted,
            "resource_plans": [],
            "rush_index": idx,
            "rush_resource": "CELL-01",
            "totals": _totals(adjusted, 1),
        })
    return out


def _dual_candidates(base_plan: dict, base_uph: float, base_cycle_s: float) -> list[dict]:
    by_resource: dict[str, list[dict]] = {}
    for row in base_plan["rows"]:
        by_resource.setdefault(row["resource_id"], []).append(copy.deepcopy(row))
    out = []
    for rush_resource in ("CELL-01", "CELL-02"):
        other = "CELL-02" if rush_resource == "CELL-01" else "CELL-01"
        committed = [r for r in by_resource.get(rush_resource, []) if r["start_min"] < RELEASE_AT]
        remaining = [r for r in by_resource.get(rush_resource, []) if r["start_min"] >= RELEASE_AT]
        other_rows = copy.deepcopy(by_resource.get(other, []))
        for idx in range(len(remaining) + 1):
            rows = _append_sequence(committed, remaining, idx, base_uph, base_cycle_s,
                                    rush_resource, "PLATE-02")
            all_rows = sorted(rows + other_rows, key=lambda r: r["start_min"])
            rp = [_resource_plan("CELL-01", [r for r in all_rows if r["resource_id"] == "CELL-01"]),
                  _resource_plan("CELL-02", [r for r in all_rows if r["resource_id"] == "CELL-02"])]
            out.append({
                "name": "dual_rush",
                "label": "双资源 · 急单插入",
                "mode": "parallel",
                "resources": 2,
                "rows": all_rows,
                "resource_plans": rp,
                "rush_index": idx,
                "rush_resource": rush_resource,
                "totals": _totals(all_rows, 2),
            })
    return out


def _key(plan: dict) -> tuple:
    t = plan["totals"]
    rush_row = next((r for r in plan["rows"] if r.get("rush_inserted")), None)
    rush_late = rush_row["late_min"] if rush_row else 0.0
    return (t["late_orders"], t["late_min"], rush_late, t["wall_clock_min"], t["setup_min"])


def build_rush_order(parallel_doc: dict | None = None,
                     base_uph: float = BASE_UPH,
                     base_cycle_s: float = BASE_CYCLE_S) -> dict:
    parallel_doc = parallel_doc or build_parallel_order_run(base_uph=base_uph, base_cycle_s=base_cycle_s)
    single_no = next(p for p in parallel_doc["plans"] if p["name"] == "single_kitted")
    dual_no = next(p for p in parallel_doc["plans"] if p["name"] == "parallel_kitted")
    single_no = copy.deepcopy(single_no)
    single_no.update({"name": "single_no_rush", "label": "单资源 · 无急单"})
    dual_no = copy.deepcopy(dual_no)
    dual_no.update({"name": "dual_no_rush", "label": "双资源 · 无急单"})
    single_rush = min(_single_candidates(single_no, base_uph, base_cycle_s), key=_key)
    dual_rush = min(_dual_candidates(dual_no, base_uph, base_cycle_s), key=_key)
    plans = [single_no, single_rush, dual_no, dual_rush]
    by = {p["name"]: p for p in plans}
    rush_single = next(r for r in by["single_rush"]["rows"] if r.get("rush_inserted"))
    rush_dual = next(r for r in by["dual_rush"]["rows"] if r.get("rush_inserted"))
    c = {
        "rush_order_id": RUSH_ORDER["order_id"],
        "rush_qty": RUSH_ORDER["qty"],
        "rush_due_min": RUSH_ORDER["due_min"],
        "release_at_min": RELEASE_AT,
        "single_no_end": single_no["totals"]["wall_clock_min"],
        "single_rush_end": single_rush["totals"]["wall_clock_min"],
        "dual_no_end": dual_no["totals"]["wall_clock_min"],
        "dual_rush_end": dual_rush["totals"]["wall_clock_min"],
        "single_no_late": f"{single_no['totals']['late_orders']} / {single_no['totals']['late_min']:.1f}",
        "single_rush_late": f"{single_rush['totals']['late_orders']} / {single_rush['totals']['late_min']:.1f}",
        "dual_no_late": f"{dual_no['totals']['late_orders']} / {dual_no['totals']['late_min']:.1f}",
        "dual_rush_late": f"{dual_rush['totals']['late_orders']} / {dual_rush['totals']['late_min']:.1f}",
        "single_rush_row": {"start": rush_single["start_min"], "end": rush_single["end_min"],
                            "late": rush_single["late_min"], "index": single_rush["rush_index"]},
        "dual_rush_row": {"start": rush_dual["start_min"], "end": rush_dual["end_min"],
                          "late": rush_dual["late_min"], "resource": dual_rush["rush_resource"],
                          "index": dual_rush["rush_index"]},
        "single_delay_min": round(single_rush["totals"]["wall_clock_min"]
                                  - single_no["totals"]["wall_clock_min"], 1),
        "dual_delay_min": round(dual_rush["totals"]["wall_clock_min"]
                                - dual_no["totals"]["wall_clock_min"], 1),
        "finding": (
            f"急单 {RUSH_ORDER['order_id']} 在 120 min 释放、due 230 min；"
            f"双资源在 {rush_dual['end_min']:.1f} min 完成，0 延期；"
            f"单资源把急单放在 {rush_single['start_min']:.1f}–{rush_single['end_min']:.1f} min，"
            f"但把既有订单推到 {single_rush['totals']['late_orders']} 单 / "
            f"{single_rush['totals']['late_min']:.1f} min 延期。"
        ),
    }
    return {
        "schema": "plc-scara/rush-order/1.0",
        "generated_at": _now(),
        "positioning": (
            "班中急单插入 what-if：120 min 释放 450 件 PLATE-01，due 230 min；"
            "预齐套物料；已开工订单不抢占；单/双资源枚举插入位置；不是实际插单承诺。"
        ),
        "rush_order": dict(RUSH_ORDER, release_at_min=RELEASE_AT),
        "plans": plans,
        "comparison": c,
        "recommended_reading": "dual_absorbs_rush",
    }


def write_rush_order(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                     stem: str = "rush_order") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["plan", "mode", "resource_id", "sequence", "order_id", "product", "qty",
              "due_min", "changeover_from", "changeover_min", "run_min", "start_min",
              "end_min", "late_min", "rush_inserted", "oee_pct", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"], "mode": plan["mode"],
                                 **{k: row.get(k) for k in fields if k not in {"plan", "mode"}}})
    c = doc["comparison"]
    cards = f"""
<div class="cards">
<div class="card"><div class="k">SINGLE / 无急单</div><div class="v">{c['single_no_end']:.1f} min</div>
<div class="s">延期 {c['single_no_late']}</div></div>
<div class="card"><div class="k">SINGLE / 急单插入</div><div class="v">{c['single_rush_end']:.1f} min</div>
<div class="s">延期 {c['single_rush_late']} · 急单 {c['single_rush_row']['start']:.1f}–{c['single_rush_row']['end']:.1f}</div></div>
<div class="card"><div class="k">DUAL / 急单插入</div><div class="v">{c['dual_rush_end']:.1f} min</div>
<div class="s">延期 {c['dual_rush_late']} · 急单 {c['dual_rush_row']['start']:.1f}–{c['dual_rush_row']['end']:.1f}</div></div>
</div>"""
    plan_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['resources']}</td>"
        f"<td>{p['totals']['setup_min']:.0f}</td><td>{p['totals']['wall_clock_min']:.1f}</td>"
        f"<td>{p['totals']['late_orders']} / {p['totals']['late_min']:.1f}</td>"
        f"<td>{p['totals']['oee_pct']:.1f}%</td></tr>"
        for p in doc["plans"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>急单插入 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>急单插入 · 单/双资源吸收能力</h1>
<div class="sub">WO-RUSH-006 · 450 件 PLATE-01 · 120 min 释放 · due 230 min · 预齐套 · 已开工订单不抢占</div>
{cards}
<table><tr><th>方案</th><th>资源</th><th>换型 min</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<p class="note">双资源在 {c['dual_rush_row']['end']:.1f} min 完成急单、0 延期；单资源急单在 {c['single_rush_row']['start']:.1f}–{c['single_rush_row']['end']:.1f} min 完成，但既有订单被推到 {c['single_rush_late']} 延期。结果不回写 PLC，不代表实际插单承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="班中急单插入 what-if（固定 450 件 / due 230 min / 120 min 释放）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_rush_order()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_rush_order(doc, out)
    c = doc["comparison"]
    print(f"[rush] single_no={c['single_no_end']} min  single_rush={c['single_rush_end']} min  "
          f"late={c['single_rush_late']}")
    print(f"  dual_no={c['dual_no_end']} min  dual_rush={c['dual_rush_end']} min  late={c['dual_rush_late']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
