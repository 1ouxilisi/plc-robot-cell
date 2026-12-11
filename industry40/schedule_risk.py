"""排产鲁棒性：0 延期只是均值，不是承诺概率。

用现有订单池和换型矩阵做配对 Monte Carlo：每个 trial 对三种序列施加同一组
节拍、换型与到料扰动，比较“全单准时概率”、P95 最大延期与负荷分布。

口径：
- 节拍 UPH 按 N(1, 5%) 截断到 ±20%；换型时间按 N(1, 8%) 截断到 ±30%；
- 物料到料时刻按 N(320, 25) min 截断到 260–380 min；
- 订单数量、due、换型矩阵结构不变；单机、单班 384 min；
- 这是设计期鲁棒性分析，不是现场数据回放，也不是对客户交期的保证。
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

from .order_run import (DEFAULT_CHANGEOVER_MATRIX, DEFAULT_ORDERS, ChangeoverMatrix,
                        MaterialReceipt, MaterialSpec, build_order_run,
                        evaluate_sequence)
from .order_run_parallel import DEFAULT_OUT

TRIALS = 500
SEED = 20261211
UPH_SIGMA = 0.05
SETUP_SIGMA = 0.08
MATERIAL_SIGMA_MIN = 25.0
MATERIAL_MEAN_MIN = 320.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((len(ordered) - 1) * q))
    return ordered[max(0, min(len(ordered) - 1, idx))]


def _plan_sequences() -> tuple[dict[str, list[str]], dict]:
    base = build_order_run()
    seqs = {p["name"]: list(p["sequence"]) for p in base["plans"]}
    return seqs, base


def _one_trial(sequences: dict[str, list[str]], orders: dict[str, dict],
               rng: random.Random, uph_sigma: float,
               setup_sigma: float, material_sigma: float,
               due_buffer_min: float = 0.0) -> dict[str, dict]:
    uph = 858.0 * max(0.8, min(1.2, rng.gauss(1.0, uph_sigma)))
    scale = max(0.7, min(1.3, rng.gauss(1.0, setup_sigma)))
    arrival = max(260.0, min(380.0, rng.gauss(MATERIAL_MEAN_MIN, material_sigma)))
    matrix = ChangeoverMatrix(scale=scale,
                              pair_extra_min=DEFAULT_CHANGEOVER_MATRIX.pair_extra_min)
    material = MaterialSpec(receipts=(
        MaterialReceipt(int(round(arrival)), 1500, "RCV-MC"),
    ))
    out = {}
    for name, seq in sequences.items():
        selected = [orders[o] for o in seq]
        if due_buffer_min:
            selected = [dict(o, due_min=float(o["due_min"]) + due_buffer_min) for o in selected]
        plan = evaluate_sequence(selected, name=name,
                                 base_uph=uph, matrix=matrix, material=material)
        totals = plan["totals"]
        out[name] = {
            "late_orders": int(totals["late_orders"]),
            "late_min": float(totals["late_min"]),
            "max_late_min": max((float(r["late_min"]) for r in plan["rows"]), default=0.0),
            "load_min": float(totals["load_min"]),
            "feasible": bool(totals["feasible"]),
            "material_wait_min": float(totals["material_wait_min"]),
        }
    return out


def _simulate(sequences: dict[str, list[str]], orders: dict[str, dict],
              trials: int, seed: int, uph_sigma: float,
              setup_sigma: float = SETUP_SIGMA,
              material_sigma: float = MATERIAL_SIGMA_MIN,
              due_buffer_min: float = 0.0) -> dict[str, dict]:
    rng = random.Random(seed)
    rows: dict[str, list[dict]] = {k: [] for k in sequences}
    for _ in range(max(1, trials)):
        one = _one_trial(sequences, orders, rng, uph_sigma, setup_sigma,
                         material_sigma, due_buffer_min=due_buffer_min)
        for name in sequences:
            rows[name].append(one[name])
    result = {}
    for name, rs in rows.items():
        n = len(rs)
        result[name] = {
            "trials": n,
            "on_time_pct": round(sum(1 for x in rs if x["late_orders"] == 0) / n * 100.0, 1),
            "feasible_pct": round(sum(1 for x in rs if x["feasible"]) / n * 100.0, 1),
            "expected_late_orders": round(sum(x["late_orders"] for x in rs) / n, 2),
            "p95_max_late_min": round(_pct([x["max_late_min"] for x in rs], 0.95), 1),
            "p95_load_min": round(_pct([x["load_min"] for x in rs], 0.95), 1),
            "p95_material_wait_min": round(_pct([x["material_wait_min"] for x in rs], 0.95), 1),
            "max_late_min": round(max(x["max_late_min"] for x in rs), 1),
        }
    return result


def build_schedule_risk(trials: int = TRIALS, seed: int = SEED,
                        uph_sigma: float = UPH_SIGMA) -> dict:
    seqs, base = _plan_sequences()
    orders = {o["order_id"]: o for o in DEFAULT_ORDERS}
    labels = {p["name"]: p["label"] for p in base["plans"]}
    det = {
        p["name"]: {
            "label": p["label"],
            "sequence": list(p["sequence"]),
            "load_min": p["totals"]["load_min"],
            "late_orders": p["totals"]["late_orders"],
            "late_min": p["totals"]["late_min"],
            "material_wait_min": p["totals"]["material_wait_min"],
        }
        for p in base["plans"]
    }
    risk = _simulate(seqs, orders, trials, seed, uph_sigma)
    plans = []
    for name in seqs:
        plans.append({
            "name": name,
            "label": labels.get(name, name),
            "sequence": seqs[name],
            "deterministic": det[name],
            "risk": risk[name],
        })
    by = {p["name"]: p for p in plans}
    best = max(plans, key=lambda p: (p["risk"]["on_time_pct"],
                                     -p["risk"]["p95_max_late_min"]))
    balanced = by.get("balanced") or plans[0]
    delta = round(best["risk"]["on_time_pct"] - balanced["risk"]["on_time_pct"], 1)
    sens = []
    for sigma in (0.02, 0.05, 0.08):
        r = _simulate(seqs, orders, trials, seed, sigma)
        sens.append({
            "uph_sigma_pct": round(sigma * 100.0, 1),
            "plans": {name: {
                "on_time_pct": r[name]["on_time_pct"],
                "p95_max_late_min": r[name]["p95_max_late_min"],
            } for name in ("edd", "balanced", "setup_min") if name in r},
        })
    finding = (
        f"确定性推荐 {balanced['name']}（{balanced['deterministic']['load_min']:.1f} min、"
        f"{balanced['deterministic']['late_orders']} 单延期）在 {uph_sigma*100:.0f}% 节拍波动下，"
        f"全单准时概率只有 {balanced['risk']['on_time_pct']:.1f}%，P95 最大延期 "
        f"{balanced['risk']['p95_max_late_min']:.1f} min；"
        f"EDD 的全单准时概率 {by['edd']['risk']['on_time_pct']:.1f}%，高 {delta:.1f} 个百分点。"
        "0 延期是均值结论，不是对客户承诺的概率；对外承诺要先说波动假设与服务水平。"
    )
    return {
        "schema": "plc-scara/schedule-risk/1.0",
        "generated_at": _now(),
        "positioning": (
            "排产鲁棒性：对 EDD、平衡、换型优先三种序列做配对 Monte Carlo；"
            "设计期假设分析，不是现场回放或交期保证。"
        ),
        "assumptions": {
            "trials": trials,
            "seed": seed,
            "uph_sigma_pct": round(uph_sigma * 100.0, 1),
            "setup_sigma_pct": round(SETUP_SIGMA * 100.0, 1),
            "material_sigma_min": MATERIAL_SIGMA_MIN,
            "material_mean_min": MATERIAL_MEAN_MIN,
            "capacity_min": 384.0,
            "note": "UPH 与换型按正态截断；到料时刻正态截断；订单与 due 固定。",
        },
        "deterministic_recommended": base["recommended"],
        "plans": plans,
        "sensitivity": sens,
        "comparison": {
            "best_on_time": best["name"],
            "best_on_time_pct": best["risk"]["on_time_pct"],
            "balanced_on_time_pct": balanced["risk"]["on_time_pct"],
            "delta_vs_balanced_pct": delta,
            "finding": finding,
        },
        "boundaries": [
            "节拍/换型/到料分布是演示假设，不是从现场数据拟合；换真实数据后要重跑。",
            "订单数量、due、换型矩阵结构固定；没有插单、故障、人员缺勤与多班滚动。",
            "全单准时是“该 trial 内所有订单均不晚于 due”；不是单件交付概率。",
            "结果不回写 PLC，也不自动改排产；用于说明确定性排产与概率承诺的差距。",
        ],
    }


def write_schedule_risk(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                        stem: str = "schedule_risk") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "on_time_pct", "feasible_pct", "expected_late_orders",
              "p95_max_late_min", "p95_load_min"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for p in doc["plans"]:
            row = {"name": p["name"], "label": p["label"], **p["risk"]}
            writer.writerow({k: row.get(k) for k in fields})
    c = doc["comparison"]
    by = {p["name"]: p for p in doc["plans"]}
    b = by.get("balanced", doc["plans"][0])
    e = by.get("edd", doc["plans"][0])
    cards = f"""
<div class="card"><div class="k">DETERMINISTIC · 平衡序列</div>
<div class="v">{b['deterministic']['load_min']:.1f} min / {b['deterministic']['late_orders']} 单延期</div>
<div class="s">0 延期是均值 · 不是承诺概率</div></div>
<div class="card"><div class="k">5% 节拍波动 · 全单准时</div>
<div class="v">EDD {e['risk']['on_time_pct']:.1f}% vs 平衡 {b['risk']['on_time_pct']:.1f}%</div>
<div class="s">同一组扰动下配对比较</div></div>
<div class="card"><div class="k">P95 最大延期</div>
<div class="v">EDD {e['risk']['p95_max_late_min']:.1f} min</div>
<div class="s">平衡 {b['risk']['p95_max_late_min']:.1f} min · 越短越稳</div></div>"""
    rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['risk']['on_time_pct']:.1f}%</td>"
        f"<td>{p['risk']['feasible_pct']:.1f}%</td><td>{p['risk']['expected_late_orders']:.2f}</td>"
        f"<td>{p['risk']['p95_max_late_min']:.1f}</td><td>{p['risk']['p95_load_min']:.1f}</td></tr>"
        for p in doc["plans"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>排产鲁棒性 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:20px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>排产鲁棒性 · 0 延期只是均值</h1>
<div class="sub">{doc['assumptions']['trials']} 次配对 Monte Carlo · UPH σ {doc['assumptions']['uph_sigma_pct']:.0f}% · 换型 σ {doc['assumptions']['setup_sigma_pct']:.0f}% · 到料 σ {doc['assumptions']['material_sigma_min']:.0f} min</div>
<div class="cards">{cards}</div>
<h2>三种序列的鲁棒性</h2>
<table><tr><th>序列</th><th>全单准时</th><th>负荷可行</th><th>期望延期单</th><th>P95 最大延期</th><th>P95 负荷</th></tr>{rows}</table>
<p class="note">{html.escape(c['finding'])} 分布是演示假设；换真实数据后要重跑。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="排产鲁棒性 Monte Carlo")
    ap.add_argument("--trials", type=int, default=TRIALS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_schedule_risk(trials=args.trials)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_schedule_risk(doc, out)
    c = doc["comparison"]
    print(f"[risk] trials={args.trials} best={c['best_on_time']} {c['best_on_time_pct']}% "
          f"balanced={c['balanced_on_time_pct']}% delta={c['delta_vs_balanced_pct']}pp")
    for p in doc["plans"]:
        print(f"  {p['name']}: on_time={p['risk']['on_time_pct']}% "
              f"p95_late={p['risk']['p95_max_late_min']} min p95_load={p['risk']['p95_load_min']} min")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
