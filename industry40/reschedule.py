"""事件驱动重排：部分 WIP 冻结、恢复策略与剩余订单重排。

这是规划层 what-if，不是现场事件回放：
- 事件是合成的“重大停机”，默认发生在 WO-DEMO-002 执行到 100 min 时；
- 冻结“已完成的前缀 + 当前订单已完成数量”，并把未完成数量记为 WIP；
- 恢复策略支持续做（resume）、清线报废（scrap）、离线返修（rework）；
- 恢复窗口允许 70 min 加班，只用于演示故障后的追赶；
- 结果不回写 PLC，也不替代 APS/ERP。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
import math
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import (
    DEFAULT_CAPACITY,
    DEFAULT_CHANGEOVER_MATRIX,
    DEFAULT_MATERIAL,
    MaterialReceipt,
    MaterialSpec,
    PRODUCTS,
    build_order_run,
    evaluate_sequence,
    quality_breakdown,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "industry40"
DEFAULT_FREEZE_AFTER = "WO-DEMO-002"
DEFAULT_EVENT_AT_MIN = 100.0
DEFAULT_DOWNTIME_MIN = 30.0
DEFAULT_OVERTIME_MIN = 70.0
DEFAULT_POLICY = "resume"
POLICY_LABELS = {
    "resume": "续做 WIP",
    "scrap": "清线报废",
    "rework": "离线返修后续做",
}
SCRAP_CLEAR_MIN = 6.0
WIP_REWORK_YIELD = 0.55
WIP_REWORK_MIN_PER_100 = 4.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _pick_plan(doc: dict, name: str | None = None) -> dict:
    target = name or doc.get("recommended", "balanced")
    return next((p for p in doc["plans"] if p["name"] == target), doc["plans"][0])


def _material_at_restart(base_material: MaterialSpec, issued_qty: int,
                         restart_min: float) -> tuple[MaterialSpec, int, list[dict]]:
    """按事件时已领料数量和恢复时点前已到批次，重建剩余物料状态。

    issued_qty = 已完成数量 + 在制 WIP 数量。WIP 的料已经领用，不能再算作可用库存；
    不同恢复策略只在“这批 WIP 是否回收/报废”上不同。
    """
    on_hand = max(0, int(base_material.opening_qty) - int(issued_qty))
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
            t.get("load_min", 0.0), t.get("wall_clock_min", 0.0))


def _summary(plan: dict) -> dict:
    t = plan["totals"]
    return {
        "sequence": plan["sequence"],
        "late_orders": t["late_orders"],
        "late_min": t["late_min"],
        "setup_min": t["setup_min"],
        "material_wait_min": t["material_wait_min"],
        "load_min": t["load_min"],
        "end_min": t["wall_clock_min"],
        "oee_pct": t["oee_pct"],
        "feasible": t["feasible"],
    }


def _event_split(selected: dict, freeze_after: str,
                 event_at: float | None) -> dict:
    """把“冻结订单”拆成已完成前缀 + 当前订单已完成数量 + WIP。"""
    rows = selected["rows"]
    idx = next((i for i, row in enumerate(rows) if row["order_id"] == freeze_after), None)
    if idx is None:
        raise ValueError(f"订单 {freeze_after} 不在方案 {selected['name']} 中")
    current = rows[idx]
    prior = rows[:idx]
    following = rows[idx + 1:]
    if event_at is None:
        event_min = float(current["end_min"])
    else:
        event_min = float(event_at)
    if event_min < float(current["start_min"]) - 1e-9 or event_min > float(current["end_min"]) + 1e-9:
        raise ValueError(
            f"event_at={event_min} 必须落在 {freeze_after} 的 "
            f"[{current['start_min']}, {current['end_min']}] 内"
        )
    if event_min >= float(current["end_min"]) - 1e-9:
        event_min = float(current["end_min"])
        completed_qty = int(current["qty"])
    else:
        run_min = max(float(current["run_min"]), 1e-9)
        elapsed = max(0.0, event_min - float(current["start_min"]))
        completed_qty = int(math.floor(float(current["qty"]) * elapsed / run_min + 1e-9))
        completed_qty = max(0, min(int(current["qty"]), completed_qty))
    remaining_qty = int(current["qty"]) - completed_qty
    wip_qty = remaining_qty if event_min > float(current["start_min"]) + 1e-9 else 0
    product = PRODUCTS[current["product"]]
    partial_quality = quality_breakdown(completed_qty, product, current["changeover_min"])
    if completed_qty == 0:
        partial_quality = {"good": 0, "rework": 0, "scrap": 0}
    return {
        "idx": idx,
        "current": current,
        "prior": prior,
        "following": following,
        "event_min": round(event_min, 1),
        "elapsed_min": round(max(0.0, event_min - float(current["start_min"])), 1),
        "completed_qty": completed_qty,
        "remaining_qty": remaining_qty,
        "wip_qty": wip_qty,
        "partial_quality": partial_quality,
        "initial_product": current["product"],
    }


def _policy_inputs(split: dict, policy: str) -> dict:
    """按恢复策略生成剩余首单、预领料和恢复等待。"""
    current = split["current"]
    remaining_qty = int(split["remaining_qty"])
    wip_qty = int(split["wip_qty"])
    recovered = 0
    scrap_qty = 0
    rework_min = 0.0
    clear_min = 0.0
    if policy == "resume":
        preissued = wip_qty
        production_qty = remaining_qty
    elif policy == "scrap":
        preissued = 0
        production_qty = remaining_qty
        scrap_qty = wip_qty
        clear_min = SCRAP_CLEAR_MIN
    elif policy == "rework":
        recovered = int(math.floor(wip_qty * WIP_REWORK_YIELD + 1e-9))
        scrap_qty = max(0, wip_qty - recovered)
        production_qty = max(0, remaining_qty - recovered)
        rework_min = math.ceil(wip_qty / 100.0 * WIP_REWORK_MIN_PER_100)
        preissued = 0
    else:
        raise ValueError(f"未知恢复策略: {policy}")
    partial_order = None
    if production_qty > 0:
        partial_order = dict(current)
        partial_order.update({
            "qty": int(production_qty),
            "order_qty_original": int(current["qty"]),
            "completed_qty": int(split["completed_qty"]),
            "wip_qty": wip_qty,
            "rework_recovered_qty": recovered,
            "scrap_qty": scrap_qty,
            "material_preissued_qty": preissued,
            "event_partial": True,
        })
    return {
        "policy": policy,
        "label": POLICY_LABELS[policy],
        "partial_order": partial_order,
        "production_qty": production_qty,
        "preissued_qty": preissued,
        "recovered_qty": recovered,
        "scrap_qty": scrap_qty,
        "rework_min": float(rework_min),
        "clear_min": float(clear_min),
        "start_at": float(split["event_min"]) + float(split.get("downtime_min", 0)) + rework_min + clear_min,
    }


def build_reschedule(base_doc: dict | None = None, plan_name: str = "balanced",
                     freeze_after: str = DEFAULT_FREEZE_AFTER,
                     event_at: float | None = DEFAULT_EVENT_AT_MIN,
                     downtime_min: float = DEFAULT_DOWNTIME_MIN,
                     overtime_min: float = DEFAULT_OVERTIME_MIN,
                     policy: str = DEFAULT_POLICY) -> dict:
    base = base_doc or build_order_run()
    selected = _pick_plan(base, plan_name)
    split = _event_split(selected, freeze_after, event_at)
    split["downtime_min"] = float(downtime_min)
    restart_min = float(split["event_min"]) + float(downtime_min)
    frozen_qty = sum(int(row["qty"]) for row in split["prior"]) + int(split["completed_qty"])
    material_issued_qty = frozen_qty + int(split["wip_qty"])
    material, on_hand, arrived = _material_at_restart(DEFAULT_MATERIAL, material_issued_qty, restart_min)
    order_by_id = {order["order_id"]: order for order in base["orders"]}
    following_orders = [order_by_id[row["order_id"]] for row in split["following"]]
    capacity = replace(DEFAULT_CAPACITY, overtime_allowed_min=float(overtime_min))
    baseline = base["baseline"]

    def evaluate(sequence: list[dict], name: str, label: str, start_at: float) -> dict:
        return evaluate_sequence(
            sequence, name=name, label=label,
            base_uph=float(baseline["uph"]),
            base_cycle_s=float(baseline["cycle_p50_s"]),
            performance=float(baseline["performance"]),
            initial_product=split["initial_product"],
            matrix=DEFAULT_CHANGEOVER_MATRIX,
            capacity=capacity, material=material,
            start_at=start_at,
        )

    policy_results: dict[str, dict] = {}
    for key in POLICY_LABELS:
        inputs = _policy_inputs(split, key)
        remaining_orders = ([inputs["partial_order"]] if inputs["partial_order"] else []) + following_orders
        if not remaining_orders:
            continue
        hold_sequence = list(remaining_orders)
        hold = evaluate(hold_sequence, "hold", "沿用原顺序", inputs["start_at"])
        candidates = [
            evaluate(list(perm), f"candidate-{i}", "候选", inputs["start_at"])
            for i, perm in enumerate(itertools.permutations(remaining_orders), 1)
        ]
        best = min(candidates, key=_rank)
        resched = evaluate(
            [next(o for o in remaining_orders if o["order_id"] == oid)
             for oid in best["sequence"]],
            "reschedule", "剩余订单重排", inputs["start_at"],
        )
        for plan in (hold, resched):
            for i, row in enumerate(plan["rows"], 1):
                row["sequence"] = i
                row["from_restart_min"] = round(float(row["start_min"]) - restart_min, 1)
                row["policy"] = key
        comparison = {
            "hold_sequence": hold["sequence"],
            "reschedule_sequence": resched["sequence"],
            "hold_late_orders": hold["totals"]["late_orders"],
            "hold_late_min": hold["totals"]["late_min"],
            "reschedule_late_orders": resched["totals"]["late_orders"],
            "reschedule_late_min": resched["totals"]["late_min"],
            "late_reduction_min": round(hold["totals"]["late_min"] - resched["totals"]["late_min"], 1),
            "late_reduction_pct": (round((hold["totals"]["late_min"] - resched["totals"]["late_min"])
                                         / hold["totals"]["late_min"] * 100.0, 1)
                                   if hold["totals"]["late_min"] else 0.0),
            "hold_setup_min": hold["totals"]["setup_min"],
            "reschedule_setup_min": resched["totals"]["setup_min"],
            "hold_end_min": hold["totals"]["wall_clock_min"],
            "reschedule_end_min": resched["totals"]["wall_clock_min"],
            "recommended": "reschedule" if _rank(resched) < _rank(hold) else "hold",
        }
        policy_results[key] = {
            "policy": key,
            "label": inputs["label"],
            "start_at": round(inputs["start_at"], 1),
            "wip_qty": int(split["wip_qty"]),
            "production_qty": int(inputs["production_qty"]),
            "recovered_qty": int(inputs["recovered_qty"]),
            "scrap_qty": int(inputs["scrap_qty"]),
            "rework_min": round(inputs["rework_min"], 1),
            "clear_min": round(inputs["clear_min"], 1),
            "material_extra_qty": int(inputs["scrap_qty"]),
            "hold": _summary(hold),
            "reschedule": _summary(resched),
            "recommended": comparison["recommended"],
            "comparison": comparison,
            "plans": [hold, resched],
        }
    if not policy_results:
        raise ValueError("事件之后没有可排的剩余订单")
    if policy not in policy_results:
        raise ValueError(f"策略 {policy} 没有可排订单")
    chosen = policy_results[policy]
    hold, resched = chosen["plans"]
    comparison = chosen["comparison"]
    comparison["policy"] = policy
    comparison["policy_label"] = chosen["label"]
    comparison["wip_qty"] = int(split["wip_qty"])
    comparison["frozen_qty"] = int(frozen_qty)
    comparison["material_issued_qty"] = int(material_issued_qty)
    comparison["material_on_hand_at_restart"] = int(on_hand)
    # 给逐单行补上“相对故障前的位置”，方便看板阅读。
    frozen_rows = []
    for row in split["prior"]:
        frozen_rows.append({
            "order_id": row["order_id"], "product": row["product"],
            "qty": row["qty"], "end_min": row["end_min"],
            "due_min": row["due_min"], "late_min": row["late_min"],
            "good": row["good"], "rework": row["rework"], "scrap": row["scrap"],
            "partial": False,
        })
    if split["completed_qty"] > 0:
        quality = split["partial_quality"]
        frozen_rows.append({
            "order_id": split["current"]["order_id"], "product": split["current"]["product"],
            "qty": int(split["completed_qty"]), "end_min": split["event_min"],
            "due_min": split["current"]["due_min"],
            "late_min": max(0.0, round(split["event_min"] - float(split["current"]["due_min"]), 1)),
            "good": quality["good"], "rework": quality["rework"], "scrap": quality["scrap"],
            "partial": True,
        })
    frozen_good = sum(int(x["good"]) for x in frozen_rows)
    frozen_rework = sum(int(x["rework"]) for x in frozen_rows)
    frozen_scrap = sum(int(x["scrap"]) for x in frozen_rows)
    event = {
        "freeze_after_order": freeze_after,
        "event_order": freeze_after,
        "frozen_orders": [x["order_id"] for x in frozen_rows],
        "event_at_min": split["event_min"],
        "event_min": split["event_min"],
        "event_in_order_min": split["elapsed_min"],
        "event_order_qty": int(split["current"]["qty"]),
        "completed_qty": int(split["completed_qty"]),
        "wip_qty": int(split["wip_qty"]),
        "remaining_qty": int(split["remaining_qty"]),
        "prior_frozen_qty": int(sum(int(row["qty"]) for row in split["prior"])),
        "frozen_qty": int(frozen_qty),
        "frozen_good": frozen_good,
        "frozen_rework": frozen_rework,
        "frozen_scrap": frozen_scrap,
        "downtime_min": float(downtime_min),
        "restart_min": round(restart_min, 1),
        "initial_product": split["initial_product"],
        "material_id": material.material_id,
        "material_issued_qty": int(material_issued_qty),
        "material_on_hand_at_restart": int(on_hand),
        "receipts_before_restart": arrived,
        "overtime_min": float(overtime_min),
    }
    return {
        "schema": "plc-scara/reschedule/1.1",
        "generated_at": _now(),
        "positioning": (
            "合成重大停机事件的事件驱动重排演示；单机、单班 + 加班恢复窗口；"
            "包含部分 WIP、三种恢复策略与冻结前缀；不是现场事件回放，不回写 PLC，也不替代 APS/ERP。"
        ),
        "event": event,
        "base_plan": {
            "name": selected["name"],
            "label": selected["label"],
            "sequence": selected["sequence"],
            "load_min": selected["totals"]["load_min"],
            "late_orders": selected["totals"]["late_orders"],
        },
        "frozen": frozen_rows,
        "material": material.to_dict(),
        "capacity": capacity.to_dict(),
        "policy": policy,
        "policy_label": chosen["label"],
        "policies": [
            {k: v for k, v in p.items() if k != "plans"}
            for p in policy_results.values()
        ],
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

    fields = ["plan", "policy", "sequence", "order_id", "product", "qty",
              "order_qty_original", "completed_qty", "wip_qty",
              "material_preissued_pieces", "material_preissued_qty",
              "due_min", "changeover_from", "changeover_min", "material_wait_min",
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
    hold_late_row = next((r for r in hold_rows if r["late_min"] > 0), None)
    resched_late_row = next((r for r in resched_rows if r["late_min"] > 0), None)
    hold_text = (
        f"原顺序首个延期单 {html.escape(str(hold_late_row['order_id']))} 在 "
        f"{hold_late_row['end_min']:.1f} min 结束、延 {hold_late_row['late_min']:.1f} min"
        if hold_late_row else "原顺序 0 单延期"
    )
    resched_text = (
        f"重排后首个延期单 {html.escape(str(resched_late_row['order_id']))} 在 "
        f"{resched_late_row['start_min']:.1f} min 开工、延 {resched_late_row['late_min']:.1f} min"
        if resched_late_row else
        f"重排后 0 单延期；首单 {html.escape(str(resched_rows[0]['order_id']))} 在 "
        f"{resched_rows[0]['start_min']:.1f}–{resched_rows[0]['end_min']:.1f} min"
    )
    cards = f"""
<div class="cards">
<div class="card"><div class="k">EVENT / 部分 WIP</div><div class="v">{event['event_min']:.1f} min</div>
<div class="s">冻结 {event['frozen_qty']:,} 件 · 完成 {event['completed_qty']:,} · WIP {event['wip_qty']:,} · 停机 {event['downtime_min']:.0f} min</div></div>
<div class="card"><div class="k">HOLD / 原顺序</div><div class="v">{cmp['hold_late_orders']} 单延 {cmp['hold_late_min']:.1f} min</div>
<div class="s">换型 {cmp['hold_setup_min']:.0f} min · 结束 {cmp['hold_end_min']:.1f} min · 策略 {html.escape(doc['policy_label'])}</div></div>
<div class="card"><div class="k">RESCHEDULE / 重排</div><div class="v">{cmp['reschedule_late_orders']} 单延 {cmp['reschedule_late_min']:.1f} min</div>
<div class="s">换型 {cmp['reschedule_setup_min']:.0f} min · 结束 {cmp['reschedule_end_min']:.1f} min</div></div>
</div>"""
    plan_tables = []
    for plan in doc["plans"]:
        rows_html = "".join(
            f"<tr><td>{r['sequence']}</td><td>{html.escape(str(r['order_id']))}</td>"
            f"<td>{html.escape(str(r['product']))}</td><td>{r['qty']}</td>"
            f"<td>{r.get('order_qty_original', r['qty'])}</td>"
            f"<td>{r.get('completed_qty', 0)}</td><td>{r.get('wip_qty', 0)}</td>"
            f"<td>{r['changeover_min']:.0f}</td><td>{r['material_wait_min']:.1f}</td>"
            f"<td>{r['start_min']:.1f}</td><td>{r['end_min']:.1f}</td>"
            f"<td>{r['late_min']:.1f}</td><td>{r['status']}</td></tr>"
            for r in plan["rows"])
        plan_tables.append(
            f"<h2>{html.escape(plan['label'])} · {' → '.join(x.replace('WO-DEMO-', '') for x in plan['sequence'])}</h2>"
            f"<table><tr><th>#</th><th>订单</th><th>产品</th><th>本次生产</th><th>原单量</th>"
            f"<th>完成</th><th>WIP</th><th>换型</th><th>物料等待</th><th>开始</th><th>结束</th><th>延期</th><th>状态</th></tr>{rows_html}</table>")
    policy_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['wip_qty']:,}</td>"
        f"<td>{p['production_qty']:,}</td><td>{p['recovered_qty']:,}</td>"
        f"<td>{p['scrap_qty']:,}</td><td>{p['start_at']:.1f}</td>"
        f"<td>{p['reschedule']['late_orders']} / {p['reschedule']['late_min']:.1f}</td>"
        f"<td>{p['reschedule']['end_min']:.1f}</td></tr>"
        for p in doc["policies"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>事件驱动重排 · 部分 WIP · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1240px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}} .bad{{color:#ff6b6b}} .ok{{color:#39d98a}}
</style></head><body><div class="wrap">
<h1>事件驱动重排 · 部分 WIP 与恢复策略</h1>
<div class="sub">事件落在 {html.escape(str(event['event_order']))} 执行中 · 冻结 {event['frozen_qty']:,} 件 · WIP {event['wip_qty']:,} 件 · 停机 {event['downtime_min']:.0f} min · 合成 planning what-if</div>
{cards}
<div class="note">事件前已完成 {event['prior_frozen_qty']:,} 件；当前订单 {event['event_order']} 原单 {event['event_order_qty']:,} 件，事件时完成 {event['completed_qty']:,} 件、WIP {event['wip_qty']:,} 件。恢复时点物料可用 {event['material_on_hand_at_restart']:,} 套（已扣除已完成与 WIP 领料）。</div>
<h2>恢复策略对比（每种策略取最好剩余顺序）</h2>
<table><tr><th>策略</th><th>WIP</th><th>本次生产</th><th>返修回收</th><th>报废</th><th>恢复开工</th><th>延期单 / min</th><th>末单结束</th></tr>{policy_rows}</table>
{''.join(plan_tables)}
<p class="note">读数：{hold_text}；{resched_text}。重排多花 {cmp['reschedule_setup_min'] - cmp['hold_setup_min']:.0f} min 换型，换回 {cmp['late_reduction_min']:.1f} min 延期。结果不回写 PLC，也不代表现场处置。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="事件驱动重排：部分 WIP，只排剩余订单")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--base", default=None, help="已有 order_run.json；不传则重新构建")
    ap.add_argument("--plan", default="balanced", choices=["edd", "setup_min", "balanced"])
    ap.add_argument("--freeze-after", default=DEFAULT_FREEZE_AFTER)
    ap.add_argument("--event-at", type=float, default=DEFAULT_EVENT_AT_MIN,
                    help="事件发生时刻；必须落在 freeze-after 订单的执行区间内")
    ap.add_argument("--downtime", type=float, default=DEFAULT_DOWNTIME_MIN)
    ap.add_argument("--overtime", type=float, default=DEFAULT_OVERTIME_MIN)
    ap.add_argument("--policy", default=DEFAULT_POLICY, choices=list(POLICY_LABELS))
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    base = (json.loads(Path(args.base).read_text(encoding="utf-8"))
            if args.base else build_order_run())
    doc = build_reschedule(base, plan_name=args.plan, freeze_after=args.freeze_after,
                           event_at=args.event_at, downtime_min=args.downtime,
                           overtime_min=args.overtime, policy=args.policy)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_reschedule(doc, out)
    cmp = doc["comparison"]
    print(f"[reschedule] event={doc['event']['event_min']} min "
          f"order={doc['event']['event_order']} frozen={doc['event']['frozen_qty']} "
          f"wip={doc['event']['wip_qty']}")
    print(f"  hold={cmp['hold_late_orders']}/{cmp['hold_late_min']} min  "
          f"reschedule={cmp['reschedule_late_orders']}/{cmp['reschedule_late_min']} min  "
          f"recommended={doc['recommended']}  policy={doc['policy']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
