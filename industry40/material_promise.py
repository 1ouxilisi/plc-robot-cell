"""来料承诺窗口：供应商早到多少，才能把交期准时率抬起来。

当前排产假设物料齐套；实际通用料 4,100 期初 + 1,500 分批到料，标称
320 min 到。把到料中心从 220 扫到 340 min，叠加 5% UPH、8% 换型与
±25 min 到料扰动，比较全单准时；同时用确定性扫描找“0 延期最晚到料”。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import (DEFAULT_CHANGEOVER_MATRIX, DEFAULT_ORDERS,
                        CapacitySpec, ChangeoverMatrix, MaterialReceipt,
                        MaterialSpec, build_order_run, evaluate_sequence)
from .order_run_parallel import DEFAULT_OUT
from .schedule_risk import SEED, SETUP_SIGMA, TRIALS, UPH_SIGMA

CENTERS = (220, 240, 260, 280, 300, 320, 340)
NOMINAL_CENTER = 320
MATERIAL_SIGMA = 25.0
CAPACITY = CapacitySpec(shifts=1)
OPENING_QTY = 4100
RECEIPT_QTY = 1500
SAFETY_QTY = 200
RECEIPT_LOT = "RCV-M3-001"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _base_sequence() -> tuple[list[dict], dict]:
    base = build_order_run()
    name = base["recommended"]
    plan = next(p for p in base["plans"] if p["name"] == name)
    seq = [next(o for o in DEFAULT_ORDERS if o["order_id"] == oid) for oid in plan["sequence"]]
    return seq, plan


def _material(at_min: float) -> MaterialSpec:
    return MaterialSpec(
        opening_qty=OPENING_QTY, safety_stock_qty=SAFETY_QTY,
        receipts=(MaterialReceipt(int(round(at_min)), RECEIPT_QTY, RECEIPT_LOT),),
    )


def _deterministic_at(seq: list[dict], at_min: float) -> dict:
    plan = evaluate_sequence(seq, name="material", capacity=CAPACITY,
                             material=_material(at_min))
    t = plan["totals"]
    return {
        "receipt_at_min": float(at_min),
        "late_orders": t["late_orders"],
        "late_min": t["late_min"],
        "material_wait_min": t["material_wait_min"],
        "feasible": t["feasible"],
    }


def _latest_zero_late(seq: list[dict]) -> int:
    latest = 0
    for at in range(0, 601):
        if _deterministic_at(seq, at)["late_orders"] == 0:
            latest = at
        elif at > latest + 1:
            break
    return latest


def _simulate_center(seq: list[dict], center: float,
                     trials: int, seed: int) -> dict:
    rng = random.Random(seed)
    hit = 0
    waits: list[float] = []
    lates: list[float] = []
    for _ in range(max(1, trials)):
        uph = 858.0 * max(0.8, min(1.2, rng.gauss(1.0, UPH_SIGMA)))
        scale = max(0.7, min(1.3, rng.gauss(1.0, SETUP_SIGMA)))
        arrival = max(180.0, min(500.0, rng.gauss(center, MATERIAL_SIGMA)))
        matrix = ChangeoverMatrix(scale=scale,
                                  pair_extra_min=DEFAULT_CHANGEOVER_MATRIX.pair_extra_min)
        plan = evaluate_sequence(seq, name="material", base_uph=uph,
                                 matrix=matrix, capacity=CAPACITY,
                                 material=_material(arrival))
        t = plan["totals"]
        waits.append(float(t["material_wait_min"]))
        lates.append(float(t["late_min"]))
        if t["late_orders"] == 0:
            hit += 1
    n = max(1, trials)
    waits.sort()
    lates.sort()
    return {
        "center_min": float(center),
        "on_time_pct": round(hit / n * 100.0, 1),
        "avg_wait_min": round(sum(waits) / n, 1),
        "p95_wait_min": round(waits[min(n - 1, int(n * 0.95))], 1),
        "p95_late_min": round(lates[min(n - 1, int(n * 0.95))], 1),
    }


def build_material_promise(trials: int = TRIALS, seed: int = SEED) -> dict:
    seq, base_plan = _base_sequence()
    curve = [_simulate_center(seq, c, trials, seed) for c in CENTERS]
    nominal = next(x for x in curve if x["center_min"] == NOMINAL_CENTER)
    best = max(curve, key=lambda x: x["on_time_pct"])
    latest_zero = _latest_zero_late(seq)
    det_nominal = _deterministic_at(seq, NOMINAL_CENTER)
    delta = round(best["on_time_pct"] - nominal["on_time_pct"], 1)
    finding = (
        f"标称 {NOMINAL_CENTER} min 到料时，确定性 0 延期但物料等待 "
        f"{det_nominal['material_wait_min']:.0f} min；叠加 5% 节拍与 ±25 min 到料扰动后，"
        f"全单准时只有 {nominal['on_time_pct']:.1f}%。把到料中心提前到 {best['center_min']:.0f} min，"
        f"准时率最多到 {best['on_time_pct']:.1f}%（+{delta:.1f} 个百分点），仍不到 90%。"
        f"确定性 0 延期最晚到料是 {latest_zero} min，只比标称多 "
        f"{latest_zero - NOMINAL_CENTER} min；这段物料缓冲不足以买来 90% 服务。"
    )
    return {
        "schema": "plc-scara/material-promise/1.0",
        "generated_at": _now(),
        "positioning": (
            "来料承诺窗口：把供应商到料中心从 220 扫到 340 min，量化来料提前"
            "对交期准时率的边际贡献；设计期仿真，不是供应商考核或合同 SLA。"
        ),
        "base": {
            "sequence_ids": [o["order_id"] for o in seq],
            "load_min": base_plan["totals"]["load_min"],
            "late_orders": base_plan["totals"]["late_orders"],
            "capacity": CAPACITY.to_dict(),
        },
        "material": {
            "opening_qty": OPENING_QTY, "receipt_qty": RECEIPT_QTY,
            "safety_stock_qty": SAFETY_QTY, "receipt_lot": RECEIPT_LOT,
            "nominal_center_min": NOMINAL_CENTER,
            "arrival_sigma_min": MATERIAL_SIGMA,
        },
        "assumptions": {
            "trials": trials, "seed": seed,
            "uph_sigma_pct": round(UPH_SIGMA * 100, 1),
            "setup_sigma_pct": round(SETUP_SIGMA * 100, 1),
            "centers_min": list(CENTERS),
        },
        "curve": curve,
        "deterministic": {
            "nominal": det_nominal,
            "latest_zero_late_receipt_min": latest_zero,
            "buffer_vs_nominal_min": latest_zero - NOMINAL_CENTER,
        },
        "comparison": {
            "nominal_on_time_pct": nominal["on_time_pct"],
            "best_center_min": best["center_min"],
            "best_on_time_pct": best["on_time_pct"],
            "delta_best_vs_nominal_pct": delta,
            "still_below_90": best["on_time_pct"] < 90.0,
            "finding": finding,
        },
        "boundaries": [
            "单班 384 min 可用窗口；不排第二班、不加班、不外协，物料只影响本班承诺。",
            "只模拟一种通用料，期初 4,100 + 1,500 到料；缺料、分批多供应商与替代料未建模。",
            "到料中心±25 min 是演示假设，不是供应商实测分布；换真实数据要重跑。",
            "500 次配对扰动，样本误差约 ±2 个百分点；不是供应商考核或合同 SLA。",
        ],
    }


def write_material_promise(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                           stem: str = "material_promise") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["center_min", "on_time_pct", "avg_wait_min", "p95_wait_min", "p95_late_min"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["curve"]:
            writer.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{x['center_min']:.0f}</td><td>{x['on_time_pct']:.1f}%</td>"
        f"<td>{x['avg_wait_min']:.1f}</td><td>{x['p95_wait_min']:.1f}</td>"
        f"<td>{x['p95_late_min']:.1f}</td></tr>"
        for x in doc["curve"])
    cmp, det = doc["comparison"], doc["deterministic"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>来料承诺窗口 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:16px 0;font-size:14px}}
</style></head><body><div class="wrap">
<h1>来料承诺窗口 · 提前到料也买不到 90%</h1>
<div class="sub">标称 {doc['material']['nominal_center_min']} min · 到料 σ {doc['material']['arrival_sigma_min']:.0f} min · 500 次配对扰动 · 单班 384 min</div>
<div class="cards">
<div class="card"><div class="k">标称到料 · 全单准时</div><div class="v">{cmp['nominal_on_time_pct']:.1f}%</div><div class="s">物料等待 {det['nominal']['material_wait_min']:.0f} min</div></div>
<div class="card"><div class="k">提前到料 · 最好准时</div><div class="v">{cmp['best_on_time_pct']:.1f}%</div><div class="s">到料中心 {cmp['best_center_min']:.0f} min · 仍 &lt;90%</div></div>
<div class="card"><div class="k">确定性 0 延期最晚到料</div><div class="v">{det['latest_zero_late_receipt_min']} min</div><div class="s">只比标称多 {det['buffer_vs_nominal_min']} min</div></div>
</div>
<div class="verdict">{html.escape(cmp['finding'])}</div>
<h2>到料中心 vs 准时率</h2>
<table><tr><th>到料中心 min</th><th>全单准时</th><th>平均等待</th><th>P95 等待</th><th>P95 延期</th></tr>{rows}</table>
<p class="note">单班承诺；不排第二班、不加班。到料分布与 500 次样本均为演示假设，不是供应商考核或合同 SLA。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="来料承诺窗口")
    ap.add_argument("--trials", type=int, default=TRIALS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_material_promise(trials=args.trials)
    paths = write_material_promise(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[material] nominal={doc['comparison']['nominal_on_time_pct']}%  "
          f"best={doc['comparison']['best_on_time_pct']}%  "
          f"latest_zero={doc['deterministic']['latest_zero_late_receipt_min']} min")
    print(f"  {doc['comparison']['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
