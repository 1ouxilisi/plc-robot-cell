"""插单代价卡：急单要提前，插在哪里、牺牲哪些已承诺订单。

续接交期承诺卡（CTP）的“不插队”假设：客户要求 450 件 PLATE-01
提前到 due 480 min，而既有 4 单已经承诺。枚举新单在推荐平衡序列中的
5 个插入位置，比较确定性延期、500 次配对扰动下的服务率，并给 Pareto：
不插队保既有订单，还是同族插入保新单，二选一。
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
                        CapacitySpec, ChangeoverMatrix, MaterialSpec,
                        build_order_run, evaluate_sequence)
from .order_run_parallel import DEFAULT_OUT
from .schedule_risk import SEED, SETUP_SIGMA, TRIALS, UPH_SIGMA

INQUIRY = {"order_id": "INQ-RUSH-001", "product": "PLATE-01",
           "qty": 450, "due_min": 480, "priority": "HIGH"}
CAPACITY = CapacitySpec(shifts=3)
MATERIAL = MaterialSpec(opening_qty=8000, safety_stock_qty=200, receipts=())
POLICY_LABELS = (
    ("rush_first", "急单最前"),
    ("after_002", "002 后"),
    ("after_005", "005 后"),
    ("after_003", "003 后（同族）"),
    ("tail", "不插队（队尾）"),
)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _base_sequence() -> tuple[list[dict], dict]:
    base = build_order_run()
    name = base["recommended"]
    plan = next(p for p in base["plans"] if p["name"] == name)
    seq = [next(o for o in DEFAULT_ORDERS if o["order_id"] == oid) for oid in plan["sequence"]]
    return seq, plan


def _positions(base_seq: list[dict]) -> list[dict]:
    out = []
    inq = dict(INQUIRY)
    for pos, (key, label) in enumerate(POLICY_LABELS):
        seq = base_seq[:pos] + [dict(inq)] + base_seq[pos:]
        out.append({"position": pos, "policy": key, "label": label, "sequence": seq})
    return out


def _deterministic(item: dict) -> dict:
    plan = evaluate_sequence(item["sequence"], name=item["policy"],
                             capacity=CAPACITY, material=MATERIAL)
    row = next(r for r in plan["rows"] if r["order_id"] == INQUIRY["order_id"])
    existing = [r for r in plan["rows"] if r["order_id"] != INQUIRY["order_id"]]
    return {
        "inquiry_start_min": row["start_min"],
        "inquiry_end_min": row["end_min"],
        "inquiry_late_min": row["late_min"],
        "existing_late_orders": sum(1 for r in existing if r["late_min"] > 0),
        "existing_late_min": round(sum(r["late_min"] for r in existing), 1),
        "total_load_min": plan["totals"]["load_min"],
        "oee_pct": plan["totals"]["oee_pct"],
        "sequence_ids": [r["order_id"] for r in plan["rows"]],
    }


def _robust(item: dict, trials: int, seed: int) -> dict:
    rng = random.Random(seed)
    inq_hit = existing_hit = both_hit = 0
    existing_late: list[float] = []
    for _ in range(max(1, trials)):
        uph = 858.0 * max(0.8, min(1.2, rng.gauss(1.0, UPH_SIGMA)))
        scale = max(0.7, min(1.3, rng.gauss(1.0, SETUP_SIGMA)))
        matrix = ChangeoverMatrix(scale=scale,
                                  pair_extra_min=DEFAULT_CHANGEOVER_MATRIX.pair_extra_min)
        plan = evaluate_sequence(item["sequence"], name=item["policy"],
                                 base_uph=uph, matrix=matrix,
                                 capacity=CAPACITY, material=MATERIAL)
        row = next(r for r in plan["rows"] if r["order_id"] == INQUIRY["order_id"])
        existing = [r for r in plan["rows"] if r["order_id"] != INQUIRY["order_id"]]
        ex_late = sum(r["late_min"] for r in existing)
        existing_late.append(ex_late)
        ok_inq = row["late_min"] == 0
        ok_ex = all(r["late_min"] == 0 for r in existing)
        inq_hit += int(ok_inq)
        existing_hit += int(ok_ex)
        both_hit += int(ok_inq and ok_ex)
    n = max(1, trials)
    existing_late.sort()
    p95 = existing_late[min(len(existing_late) - 1, int(len(existing_late) * 0.95))]
    return {
        "inquiry_on_time_pct": round(inq_hit / n * 100.0, 1),
        "existing_on_time_pct": round(existing_hit / n * 100.0, 1),
        "both_on_time_pct": round(both_hit / n * 100.0, 1),
        "p95_existing_late_min": round(p95, 1),
    }


def _pareto(rows: list[dict]) -> list[int]:
    out = []
    for row in rows:
        a = row["deterministic"]
        dominated = False
        for other in rows:
            if other is row:
                continue
            b = other["deterministic"]
            if (b["inquiry_late_min"] <= a["inquiry_late_min"]
                    and b["existing_late_min"] <= a["existing_late_min"]
                    and (b["inquiry_late_min"] < a["inquiry_late_min"]
                         or b["existing_late_min"] < a["existing_late_min"])):
                dominated = True
                break
        if not dominated:
            out.append(row["position"])
    return out


def build_insertion_cost(trials: int = TRIALS, seed: int = SEED) -> dict:
    base_seq, base_plan = _base_sequence()
    positions = _positions(base_seq)
    rows = []
    for item in positions:
        det = _deterministic(item)
        rob = _robust(item, trials, seed)
        rows.append({
            "position": item["position"],
            "policy": item["policy"],
            "label": item["label"],
            "sequence_ids": det.pop("sequence_ids"),
            "deterministic": det,
            "robust": rob,
        })
    pareto = _pareto(rows)
    tail = next(r for r in rows if r["policy"] == "tail")
    same = next(r for r in rows if r["policy"] == "after_003")
    no_harm_due = tail["deterministic"]["inquiry_end_min"]
    gap = round(no_harm_due - INQUIRY["due_min"], 1)
    rec = (
        f"due {INQUIRY['due_min']} 与“既有订单 0 延期”不能同时成立："
        f"不插队最早 {no_harm_due:.1f} min 完工，新单晚 {gap:.1f} min；"
        f"同族插在 003 后能保新单（{same['robust']['inquiry_on_time_pct']:.1f}% 准时），"
        f"但会把 WO-DEMO-004 推晚 {same['deterministic']['existing_late_min']:.1f} min，"
        f"既有订单准时率降到 {same['robust']['existing_on_time_pct']:.1f}%。"
    )
    return {
        "schema": "plc-scara/insertion-cost/1.0",
        "generated_at": _now(),
        "positioning": (
            "急单插单代价卡：在既有 4 单已承诺的前提下，枚举新单 5 个插入位置，"
            "比较确定性延期、500 次扰动服务率与 Pareto；设计期决策演示，不是合同承诺。"
        ),
        "inquiry": dict(INQUIRY),
        "base": {
            "sequence_ids": [o["order_id"] for o in base_seq],
            "load_min": base_plan["totals"]["load_min"],
            "late_orders": base_plan["totals"]["late_orders"],
        },
        "assumptions": {
            "trials": trials, "seed": seed,
            "uph_sigma_pct": round(UPH_SIGMA * 100, 1),
            "setup_sigma_pct": round(SETUP_SIGMA * 100, 1),
            "capacity": CAPACITY.to_dict(),
            "material": "假设齐套，缺料另算。",
        },
        "positions": rows,
        "pareto_positions": pareto,
        "comparison": {
            "no_harm_due_min": no_harm_due,
            "gap_vs_requested_min": gap,
            "same_family_setup_saving_min": round(
                tail["deterministic"]["total_load_min"]
                - same["deterministic"]["total_load_min"], 1),
            "tail": {
                "inquiry_on_time_pct": tail["robust"]["inquiry_on_time_pct"],
                "existing_on_time_pct": tail["robust"]["existing_on_time_pct"],
            },
            "same_family": {
                "inquiry_on_time_pct": same["robust"]["inquiry_on_time_pct"],
                "existing_on_time_pct": same["robust"]["existing_on_time_pct"],
                "existing_late_min": same["deterministic"]["existing_late_min"],
            },
            "recommendation": rec,
        },
        "boundaries": [
            "新单整单插入，不拆批、不加班、不外协；物料按齐套处理。",
            "既有订单不重谈 due；插单造成的延期按原 due 计，不做商业补偿。",
            "3 个连续班次窗口，每班 384 min 可用；插队只改变顺序，不增加设备。",
            "500 次扰动是演示假设，样本误差约 ±2 个百分点，不是合同 SLA。",
        ],
    }


def write_insertion_cost(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "insertion_cost") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["position", "policy", "label", "inquiry_late_min", "existing_late_min",
              "existing_late_orders", "inquiry_on_time_pct", "existing_on_time_pct",
              "both_on_time_pct", "p95_existing_late_min"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["positions"]:
            d, r = x["deterministic"], x["robust"]
            writer.writerow({
                "position": x["position"], "policy": x["policy"], "label": x["label"],
                "inquiry_late_min": d["inquiry_late_min"],
                "existing_late_min": d["existing_late_min"],
                "existing_late_orders": d["existing_late_orders"],
                "inquiry_on_time_pct": r["inquiry_on_time_pct"],
                "existing_on_time_pct": r["existing_on_time_pct"],
                "both_on_time_pct": r["both_on_time_pct"],
                "p95_existing_late_min": r["p95_existing_late_min"],
            })
    cmp = doc["comparison"]
    rows = "".join(
        f"<tr><td>{x['label']}</td><td>{x['deterministic']['inquiry_late_min']:.1f}</td>"
        f"<td>{x['deterministic']['existing_late_orders']}</td>"
        f"<td>{x['deterministic']['existing_late_min']:.1f}</td>"
        f"<td>{x['robust']['inquiry_on_time_pct']:.1f}%</td>"
        f"<td>{x['robust']['existing_on_time_pct']:.1f}%</td></tr>"
        for x in doc["positions"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>插单代价卡 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1080px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:16px 0;font-size:14px}}
</style></head><body><div class="wrap">
<h1>插单代价卡 · 450 件急单要 480 min</h1>
<div class="sub">既有 4 单已承诺 · 5 个插入位置 · 500 次配对扰动 · 不拆批</div>
<div class="cards">
<div class="card"><div class="k">不插队 · 新单</div><div class="v">晚 {doc['comparison']['tail']['inquiry_on_time_pct']:.1f}%</div><div class="s">最早 {cmp['no_harm_due_min']:.1f} min 完工</div></div>
<div class="card"><div class="k">同族插 003 后 · 新单</div><div class="v">{cmp['same_family']['inquiry_on_time_pct']:.1f}% 准时</div><div class="s">省 {cmp['same_family_setup_saving_min']:.1f} min 换型</div></div>
<div class="card"><div class="k">同族插 003 后 · 既有订单</div><div class="v">{cmp['same_family']['existing_late_min']:.1f} min 延期</div><div class="s">准时率 {cmp['same_family']['existing_on_time_pct']:.1f}%</div></div>
</div>
<div class="verdict">{html.escape(cmp['recommendation'])}</div>
<h2>5 个插入位置</h2>
<table><tr><th>策略</th><th>新单延期</th><th>既有延期单数</th><th>既有延期分钟</th><th>新单准时</th><th>既有准时</th></tr>{rows}</table>
<p class="note">Pareto：{doc['pareto_positions']}；0 位置=急单最前，4=不插队。500 次演示分布，不是合同 SLA。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="插单代价卡")
    ap.add_argument("--trials", type=int, default=TRIALS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_insertion_cost(trials=args.trials)
    paths = write_insertion_cost(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[insert] no_harm_due={doc['comparison']['no_harm_due_min']} min  "
          f"pareto={doc['pareto_positions']}")
    print(f"  {doc['comparison']['recommendation']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
