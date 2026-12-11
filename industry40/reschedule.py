"""事件驱动重排：冻结已完成订单，只重排故障后的剩余订单。

这是规划层 what-if，不是现场事件回放：
- 事件是合成的“重大停机”，默认发生在 WO-DEMO-002 完成后；
- 冻结前缀按 baseline 订单方案的已完成数量；
- 恢复窗口允许 70 min 加班，只用于演示故障后的追赶；
- 结果不回写 PLC，也不替代 APS/ERP。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import (
    CapacitySpec,
    DEFAULT_CAPACITY,
    DEFAULT_CHANGEOVER_MATRIX,
    DEFAULT_MATERIAL,
    MaterialReceipt,
    MaterialSpec,
    build_order_run,
    evaluate_sequence,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "industry40"
DEFAULT_FREEZE_AFTER = "WO-DEMO-002"
DEFAULT_DOWNTIME_MIN = 30.0
DEFAULT_OVERTIME_MIN = 70.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _pick_plan(doc: dict, name: str | None = None) -> dict:
    target = name or doc.get("recommended", "balanced")
    return next((p for p in doc["plans"] if p["name"] == target), doc["plans"][0])


def _material_at_restart(base_material: MaterialSpec, frozen_qty: int,
                         restart_min: float) -> tuple[MaterialSpec, int, list[dict]]:
    """按冻结数量和在恢复时点前已到的批次，重建剩余物料状态。"""
    on_hand = max(0, int(base_material.opening_qty) - int(frozen_qty))
    kept: list[MaterialReceipt] = []
    arrived: list[dict] = []
    for receipt in base_material.receipts:
        if receipt.at_min <= restart_min:
            on_hand += int(receipt.qty)
            arrived.append(receipt.to_dict())
        else:
            kept.append(receipt)
    spec = replace(base_material, opening_qty=on_hand, receipts=tuple(kept))
    return spec, on_hand, arrived


def _rank(plan: dict) -> tuple:
    t = plan["totals"]
    return (0 if t.get("feasible") else 1, t.get("late_orders", 0),
            t.get("late_min", 0.0), t.get("setup_min", 0.0),
            t.get("load_min", 0.0))


def build_reschedule(base_doc: dict | None = None, plan_name: str = "balanced",
                     freeze_after: str = DEFAULT_FREEZE_AFTER,
                     downtime_min: float = DEFAULT_DOWNTIME_MIN,
                     overtime_min: float = DEFAULT_OVERTIME_MIN) -> dict:
    base = base_doc or build_order_run()
    selected = _pick_plan(base, plan_name)
    rows = selected["rows"]
    frozen_end = next((i for i, row in enumerate(rows) if row["order_id"] == freeze_after), None)
    if frozen_end is None:
        raise ValueError(f"订单 {freeze_after} 不在方案 {selected['name']} 中")
    frozen_rows = rows[:frozen_end + 1]
    remaining_rows = rows[frozen_end + 1:]
    if not remaining_rows:
        raise ValueError("冻结订单之后没有剩余订单")

    event_min = float(frozen_rows[-1]["end_min"])
    restart_min = event_min + float(downtime_min)
    frozen_qty = sum(int(row["qty"]) for row in frozen_rows)
    material, on_hand, arrived = _material_at_restart(
        DEFAULT_MATERIAL, frozen_qty, restart_min)
    order_by_id = {order["order_id"]: order for order in base["orders"]}
    remaining_orders = [order_by_id[row["order_id"]] for row in remaining_rows]
    hold_sequence = [order_by_id[row["order_id"]] for row in remaining_rows]
    initial_product = frozen_rows[-1]["product"]
    capacity = replace(DEFAULT_CAPACITY, overtime_allowed_min=float(overtime_min))
    baseline = base["baseline"]

    def evaluate(sequence: list[dict], name: str, label: str) -> dict:
        return evaluate_sequence(
            sequence, name=name, label=label,
            base_uph=float(baseline["uph"]),
            base_cycle_s=float(baseline["cycle_p50_s"]),
            performance=float(baseline["performance"]),
            initial_product=initial_product,
            matrix=DEFAULT_CHANGEOVER_MATRIX,
            capacity=capacity, material=material,
            start_at=restart_min,
        )

    hold = evaluate(hold_sequence, "hold", "沿用原顺序")
    candidates = [
        evaluate(list(perm), f"candidate-{i}", "候选")
        for i, perm in enumerate(itertools.permutations(remaining_orders), 1)
    ]
    best = min(candidates, key=_rank)
    resched = evaluate(
        [next(o for o in remaining_orders if o["order_id"] == oid)
         for oid in best["sequence"]],
        "reschedule", "剩余订单重排",
    )
    # 给逐单行补上“相对故障前的位置”，方便看板阅读。
    for plan in (hold, resched):
        for i, row in enumerate(plan["rows"], 1):
            row["sequence"] = i
            row["from_restart_min"] = round(float(row["start_min"]) - restart_min, 1)
    hold_t, resched_t = hold["totals"], resched["totals"]
    comparison = {
        "hold_sequence": hold["sequence"],
        "reschedule_sequence": resched["sequence"],
        "hold_late_orders": hold_t["late_orders"],
        "hold_late_min": hold_t["late_min"],
        "reschedule_late_orders": resched_t["late_orders"],
        "reschedule_late_min": resched_t["late_min"],
        "late_reduction_min": round(hold_t["late_min"] - resched_t["late_min"], 1),
        "late_reduction_pct": (round((hold_t["late_min"] - resched_t["late_min"])
                                     / hold_t["late_min"] * 100.0, 1)
                               if hold_t["late_min"] else 0.0),
        "hold_setup_min": hold_t["setup_min"],
        "reschedule_setup_min": resched_t["setup_min"],
        "hold_end_min": hold_t["wall_clock_min"],
        "reschedule_end_min": resched_t["wall_clock_min"],
        "recommended": "reschedule" if _rank(resched) < _rank(hold) else "hold",
    }
    return {
        "schema": "plc-scara/reschedule/1.0",
        "generated_at": _now(),
        "positioning": (
            "合成重大停机事件的事件驱动重排演示；单机、单班 + 加班恢复窗口；"
            "不是现场事件回放，不回写 PLC，也不替代 APS/ERP。"
        ),
        "event": {
            "freeze_after_order": freeze_after,
            "frozen_orders": [row["order_id"] for row in frozen_rows],
            "frozen_qty": frozen_qty,
            "event_min": round(event_min, 1),
            "downtime_min": float(downtime_min),
            "restart_min": round(restart_min, 1),
            "initial_product": initial_product,
            "material_id": material.material_id,
            "material_on_hand_at_restart": on_hand,
            "receipts_before_restart": arrived,
            "overtime_min": float(overtime_min),
        },
        "base_plan": {
            "name": selected["name"],
            "label": selected["label"],
            "sequence": selected["sequence"],
            "load_min": selected["totals"]["load_min"],
            "late_orders": selected["totals"]["late_orders"],
        },
        "frozen": [
            {"order_id": row["order_id"], "product": row["product"],
             "qty": row["qty"], "end_min": row["end_min"],
             "due_min": row["due_min"], "late_min": row["late_min"]}
            for row in frozen_rows
        ],
        "material": material.to_dict(),
        "capacity": capacity.to_dict(),
        "plans": [hold, resched],
        "recommended": comparison["recommended"],
        "comparison": comparison,
    }


def write_reschedule(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                     stem: str = "reschedule") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    fields = ["plan", "sequence", "order_id", "product", "qty", "due_min",
              "changeover_from", "changeover_min", "material_wait_min",
              "start_min", "end_min", "late_min", "shift_index",
              "shift_wait_min", "fpy_pct", "oee_pct", "energy_kwh", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"], **{k: row.get(k) for k in fields if k != "plan"}})

    cmp = doc["comparison"]
    event = doc["event"]
    hold_rows = doc["plans"][0]["rows"]
    resched_rows = doc["plans"][1]["rows"]
    hold_late_row = next((r for r in hold_rows if r["late_min"] > 0), hold_rows[0])
    resched_late_row = next((r for r in resched_rows if r["late_min"] > 0), resched_rows[0])
    cards = f"""
<div class="cards">
<div class="card"><div class="k">EVENT</div><div class="v">{event['event_min']:.1f} min</div>
<div class="s">冻结 {event['freeze_after_order']} · 停机 {event['downtime_min']:.0f} min · {event['restart_min']:.1f} min 恢复</div></div>
<div class="card"><div class="k">HOLD / 原顺序</div><div class="v">{cmp['hold_late_orders']} 单延 {cmp['hold_late_min']:.1f} min</div>
<div class="s">换型 {cmp['hold_setup_min']:.0f} min · 结束 {cmp['hold_end_min']:.1f} min</div></div>
<div class="card"><div class="k">RESCHEDULE / 重排</div><div class="v">{cmp['reschedule_late_orders']} 单延 {cmp['reschedule_late_min']:.1f} min</div>
<div class="s">换型 {cmp['reschedule_setup_min']:.0f} min · 结束 {cmp['reschedule_end_min']:.1f} min</div></div>
</div>"""
    plan_tables = []
    for plan in doc["plans"]:
        rows_html = "".join(
            f"<tr><td>{r['sequence']}</td><td>{html.escape(str(r['order_id']))}</td>"
            f"<td>{html.escape(str(r['product']))}</td><td>{r['qty']}</td>"
            f"<td>{r['changeover_min']:.0f}</td><td>{r['material_wait_min']:.1f}</td>"
            f"<td>{r['start_min']:.1f}</td><td>{r['end_min']:.1f}</td>"
            f"<td>{r['late_min']:.1f}</td><td>{r['status']}</td></tr>"
            for r in plan["rows"])
        plan_tables.append(
            f"<h2>{html.escape(plan['label'])} · {' → '.join(x.replace('WO-DEMO-', '') for x in plan['sequence'])}</h2>"
            f"<table><tr><th>#</th><th>订单</th><th>产品</th><th>数量</th><th>换型</th>"
            f"<th>物料等待</th><th>开始</th><th>结束</th><th>延期</th><th>状态</th></tr>{rows_html}</table>")
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>事件驱动重排 · PLC × SCARA</title>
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
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}} .bad{{color:#ff6b6b}} .ok{{color:#39d98a}}
</style></head><body><div class="wrap">
<h1>事件驱动重排 · 故障后只重排剩余订单</h1>
<div class="sub">冻结前缀 + {event['downtime_min']:.0f} min 重大停机 + {event['overtime_min']:.0f} min 加班恢复窗口 · 合成 planning what-if，不是现场事件</div>
{cards}
<div class="note">事件后恢复：先冻结 {event['frozen_qty']:,} 件；剩余订单从 {event['restart_min']:.1f} min 重新排。物料期初 {event['material_on_hand_at_restart']:,} 套，恢复时点前到料 {len(event['receipts_before_restart'])} 批。</div>
{''.join(plan_tables)}
<p class="note">读数：原顺序首个延期单 {html.escape(str(hold_late_row['order_id']))} 在 {hold_late_row['end_min']:.1f} min 结束、延 {hold_late_row['late_min']:.1f} min；重排后首个延期单 {html.escape(str(resched_late_row['order_id']))} 在 {resched_late_row['start_min']:.1f} min 开工、延 {resched_late_row['late_min']:.1f} min。重排多花 {cmp['reschedule_setup_min'] - cmp['hold_setup_min']:.0f} min 换型，换回 {cmp['late_reduction_min']:.1f} min 延期。结果不回写 PLC，也不代表现场处置。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="事件驱动重排：冻结前缀，只排剩余订单")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--base", default=None, help="已有 order_run.json；不传则重新构建")
    ap.add_argument("--plan", default="balanced", choices=["edd", "setup_min", "balanced"])
    ap.add_argument("--freeze-after", default=DEFAULT_FREEZE_AFTER)
    ap.add_argument("--downtime", type=float, default=DEFAULT_DOWNTIME_MIN)
    ap.add_argument("--overtime", type=float, default=DEFAULT_OVERTIME_MIN)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    base = (json.loads(Path(args.base).read_text(encoding="utf-8"))
            if args.base else build_order_run())
    doc = build_reschedule(base, plan_name=args.plan, freeze_after=args.freeze_after,
                           downtime_min=args.downtime, overtime_min=args.overtime)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_reschedule(doc, out)
    cmp = doc["comparison"]
    print(f"[reschedule] event={doc['event']['event_min']} min restart={doc['event']['restart_min']} min")
    print(f"  hold={cmp['hold_late_orders']}/{cmp['hold_late_min']} min  "
          f"reschedule={cmp['reschedule_late_orders']}/{cmp['reschedule_late_min']} min  "
          f"recommended={doc['recommended']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
