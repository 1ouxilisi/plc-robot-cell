"""交期承诺卡：给定新询单，按当前底座计划回答“能不能按这个 due 承诺”。

定位是 ISA-95 L3 的 CTP（capable-to-promise）演示，不是报价系统：
- 底座是订单换型模块推荐的平衡序列（4 单 / 5,100 件），新单按“不插队”排在其后；
- 产能用 3 个连续班次窗口（每班 384 min 可用），允许新单落到第二班；
- 物料按齐套处理，不把缺料混进交期结论；
- 5% UPH、8% 换型扰动做 500 次配对 Monte Carlo，扫 due 求 90%/95% 全单准时；
- 输出“确定性完工看似可行、但服务概率不够”的差距，避免拿单点排程当承诺。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import random
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import (DEFAULT_CHANGEOVER_MATRIX, DEFAULT_ORDERS,
                        CapacitySpec, ChangeoverMatrix, MaterialSpec,
                        PRODUCTS, build_order_run, evaluate_sequence)
from .order_run_parallel import DEFAULT_OUT
from .schedule_risk import SEED, SETUP_SIGMA, TRIALS, UPH_SIGMA

DEFAULT_INQUIRY = {"product": "PLATE-01", "qty": 450, "due_min": 540}
QUOTE_CAPACITY = CapacitySpec(shifts=3)
QUOTE_MATERIAL = MaterialSpec(opening_qty=8000, safety_stock_qty=200, receipts=())
DUE_STEP = 5
TARGETS = (90.0, 95.0)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _base_sequence() -> tuple[list[dict], dict]:
    base = build_order_run()
    name = base["recommended"]
    plan = next(p for p in base["plans"] if p["name"] == name)
    seq = [next(o for o in DEFAULT_ORDERS if o["order_id"] == oid) for oid in plan["sequence"]]
    return seq, plan


def _inquiry(product: str, qty: int, due_min: float) -> dict:
    if product not in PRODUCTS:
        raise ValueError(f"unknown product: {product}")
    return {
        "order_id": "INQ-001",
        "product": product,
        "qty": max(0, int(qty)),
        "due_min": float(due_min),
        "priority": "NORMAL",
    }


def _one_due(base_seq: list[dict], inq: dict, due: float,
             trials: int, seed: int) -> dict:
    rng = random.Random(seed)
    hit = 0
    existing_hit = 0
    ends: list[float] = []
    for _ in range(max(1, trials)):
        uph = 858.0 * max(0.8, min(1.2, rng.gauss(1.0, UPH_SIGMA)))
        scale = max(0.7, min(1.3, rng.gauss(1.0, SETUP_SIGMA)))
        matrix = ChangeoverMatrix(scale=scale,
                                  pair_extra_min=DEFAULT_CHANGEOVER_MATRIX.pair_extra_min)
        plan = evaluate_sequence(
            base_seq + [dict(inq, due_min=float(due))], name="ctp",
            base_uph=uph, matrix=matrix, capacity=QUOTE_CAPACITY,
            material=QUOTE_MATERIAL)
        row = next(r for r in plan["rows"] if r["order_id"] == "INQ-001")
        ends.append(float(row["end_min"]))
        if row["late_min"] == 0:
            hit += 1
        if all(r["late_min"] == 0 for r in plan["rows"] if r["order_id"] != "INQ-001"):
            existing_hit += 1
    n = max(1, trials)
    return {
        "due_min": float(due),
        "inquiry_on_time_pct": round(hit / n * 100.0, 1),
        "existing_on_time_pct": round(existing_hit / n * 100.0, 1),
        "inquiry_end_p50_min": round(sorted(ends)[len(ends) // 2], 1),
        "inquiry_end_p95_min": round(sorted(ends)[min(len(ends) - 1, int(len(ends) * 0.95))], 1),
    }


def _threshold(curve: list[dict], target: float) -> float | None:
    for a, b in zip(curve, curve[1:]):
        y0, y1 = a["inquiry_on_time_pct"], b["inquiry_on_time_pct"]
        if y0 < target <= y1 and y1 > y0:
            return round(a["due_min"] + (target - y0) / (y1 - y0) * (b["due_min"] - a["due_min"]), 1)
    if curve and curve[0]["inquiry_on_time_pct"] >= target:
        return float(curve[0]["due_min"])
    return None


def build_quote(product: str = DEFAULT_INQUIRY["product"],
                qty: int = DEFAULT_INQUIRY["qty"],
                due_min: float = DEFAULT_INQUIRY["due_min"],
                trials: int = TRIALS, seed: int = SEED) -> dict:
    base_seq, base_plan = _base_sequence()
    inq = _inquiry(product, qty, due_min)
    det = evaluate_sequence(base_seq + [dict(inq)], name="ctp-det",
                            capacity=QUOTE_CAPACITY, material=QUOTE_MATERIAL)
    det_row = next(r for r in det["rows"] if r["order_id"] == "INQ-001")
    det_end = float(det_row["end_min"])
    start = max(0, int(math.floor(det_end / DUE_STEP) * DUE_STEP))
    dues = list(range(start, start + 151, DUE_STEP))
    curve = [_one_due(base_seq, inq, d, trials, seed) for d in dues]
    req = _one_due(base_seq, inq, due_min, trials, seed)
    t90 = _threshold(curve, 90.0)
    t95 = _threshold(curve, 95.0)
    rec_due = int(math.ceil(t90 / DUE_STEP) * DUE_STEP) if t90 is not None else None
    rec_row = next((x for x in curve if x["due_min"] == rec_due), None)
    gap = round(rec_due - due_min, 1) if rec_due is not None else None
    ok = t90 is not None and due_min >= t90
    verdict = (
        f"请求 due {due_min:.0f} min 可达到 90% 全单准时。" if ok else
        f"请求 due {due_min:.0f} min 只有 {req['inquiry_on_time_pct']:.1f}% 全单准时，"
        f"不能按 90% 承诺；建议报到 {rec_due} min（+{gap:.0f} min）。"
    )
    finding = (
        f"确定性排程在 {det_end:.1f} min 完工，离请求 due {due_min:.0f} 看似有 "
        f"{due_min - det_end:.1f} min 余量；但 5% 节拍波动下只有 "
        f"{req['inquiry_on_time_pct']:.1f}% 全单准时。90%/95% 服务水平分别要报到 "
        f"{t90:.1f}/{t95:.1f} min。原因是新单接在既有 4 单之后，底座计划的尾部波动会顺延到新单；"
        "承诺必须从服务曲线取，不能从单点完工取。"
    )
    return {
        "schema": "plc-scara/ctp-quote/1.0",
        "generated_at": _now(),
        "positioning": (
            "给定新询单，按当前底座计划做 500 次配对扰动的交期承诺卡；"
            "设计期 CTP 演示，不是合同报价或现场验收。"
        ),
        "policy": {
            "base_sequence": [o["order_id"] for o in base_seq],
            "insertion": "新单排在本班既有订单之后，不插队、不抢占已承诺订单。",
            "capacity": QUOTE_CAPACITY.to_dict(),
            "material": "假设物料齐套；缺料另算，不混进交期结论。",
            "priority": "NORMAL",
        },
        "inquiry": {
            "order_id": "INQ-001", "product": product, "qty": int(qty),
            "requested_due_min": float(due_min),
            "requested_priority": "NORMAL",
        },
        "assumptions": {
            "trials": trials, "seed": seed,
            "uph_sigma_pct": round(UPH_SIGMA * 100, 1),
            "setup_sigma_pct": round(SETUP_SIGMA * 100, 1),
            "due_step_min": DUE_STEP,
            "targets_pct": list(TARGETS),
        },
        "deterministic": {
            "base_load_min": base_plan["totals"]["load_min"],
            "base_late_orders": base_plan["totals"]["late_orders"],
            "inquiry_start_min": det_row["start_min"],
            "inquiry_end_min": det_row["end_min"],
            "inquiry_slack_min": round(due_min - det_end, 1),
            "inquiry_late_min": det_row["late_min"],
        },
        "requested_service": req,
        "curve": curve,
        "thresholds": {
            "target_90": {"due_min": t90, "recommended_due_min": rec_due,
                          "service_at_recommended_pct": rec_row["inquiry_on_time_pct"] if rec_row else None},
            "target_95": {"due_min": t95,
                          "recommended_due_min": int(math.ceil(t95 / DUE_STEP) * DUE_STEP) if t95 is not None else None},
        },
        "quote": {
            "verdict": verdict,
            "recommended_due_min": rec_due,
            "gap_vs_requested_min": gap,
            "meets_90pct": ok,
        },
        "comparison": {"finding": finding},
        "boundaries": [
            "底座是推荐平衡序列；换序列会改变新单的服务曲线，不能直接套用。",
            "新单不插队，排在既有 4 单之后；插队/急单要另算对既有订单的挤占。",
            "产能按 3 个连续班次、每班 384 min 可用；没有加班、外协与物料缺料。",
            "UPH/换型扰动是演示假设；500 次样本误差约 ±2 个百分点，不是合同 SLA。",
        ],
    }


def write_quote(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                stem: str = "ctp_quote") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["due_min", "inquiry_on_time_pct", "existing_on_time_pct",
              "inquiry_end_p50_min", "inquiry_end_p95_min"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["curve"]:
            writer.writerow({k: x.get(k) for k in fields})
    q, det, req = doc["quote"], doc["deterministic"], doc["requested_service"]
    t90 = doc["thresholds"]["target_90"]
    rows = "".join(
        f"<tr><td>{x['due_min']:.0f}</td><td>{x['inquiry_on_time_pct']:.1f}%</td>"
        f"<td>{x['existing_on_time_pct']:.1f}%</td><td>{x['inquiry_end_p50_min']:.1f}</td></tr>"
        for x in doc["curve"] if x["due_min"] in (500, 520, 540, 560, 580, 600, 610, 620, 640))
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>交期承诺卡 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}}
.s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #5ab0ff;padding:12px 14px;margin:16px 0;font-size:15px}}
</style></head><body><div class="wrap">
<h1>交期承诺卡 · 新单 450 件</h1>
<div class="sub">{doc['inquiry']['product']} · 请求 due {doc['inquiry']['requested_due_min']:.0f} min · 500 次配对扰动 · 不插队</div>
<div class="cards">
<div class="card"><div class="k">确定性完工</div><div class="v">{det['inquiry_end_min']:.1f} min</div><div class="s">看似余量 {det['inquiry_slack_min']:.1f} min</div></div>
<div class="card"><div class="k">请求 due 的全单准时</div><div class="v">{req['inquiry_on_time_pct']:.1f}%</div><div class="s">不能按 90% 承诺</div></div>
<div class="card"><div class="k">90% 服务建议报到</div><div class="v">{q['recommended_due_min']} min</div><div class="s">比请求晚 {q['gap_vs_requested_min']:.0f} min</div></div>
</div>
<div class="verdict">{html.escape(q['verdict'])}</div>
<h2>due 扫描</h2>
<table><tr><th>due min</th><th>新单全单准时</th><th>既有订单全单准时</th><th>新单 P50 完工</th></tr>{rows}</table>
<p class="note">{html.escape(doc['comparison']['finding'])}</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="交期承诺卡")
    ap.add_argument("--product", default=DEFAULT_INQUIRY["product"])
    ap.add_argument("--qty", type=int, default=DEFAULT_INQUIRY["qty"])
    ap.add_argument("--due", type=float, default=DEFAULT_INQUIRY["due_min"])
    ap.add_argument("--trials", type=int, default=TRIALS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_quote(args.product, args.qty, args.due, trials=args.trials)
    paths = write_quote(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[ctp] det_end={doc['deterministic']['inquiry_end_min']} min  "
          f"requested={doc['requested_service']['inquiry_on_time_pct']}%  "
          f"p90={doc['thresholds']['target_90']['due_min']}  "
          f"recommend={doc['quote']['recommended_due_min']} min")
    print(f"  {doc['quote']['verdict']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
