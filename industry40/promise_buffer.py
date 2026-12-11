"""交期承诺缓冲：要达到 90%/95% 全单准时，due 要往后留多少。

排产鲁棒性说明 0 延期不是概率；这一节把概率翻成可报价的缓冲分钟：
把全部订单 due 统一后移 B min，重跑同一组配对扰动，找 90%/95% 服务
水平对应的最小 B。只比较 EDD 与平衡序列；换型优先在 5% 波动下没有
可用服务水平，不纳入承诺曲线。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import DEFAULT_ORDERS
from .order_run_parallel import DEFAULT_OUT
from .schedule_risk import (SEED, TRIALS, UPH_SIGMA, _plan_sequences,
                            _simulate)

BUFFERS = (0, 5, 10, 15, 20, 25, 30, 45, 60)
TARGETS = (90.0, 95.0)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _threshold(curve: list[dict], key: str, target: float) -> float | None:
    for prev, cur in zip(curve, curve[1:]):
        y0, y1 = float(prev[key]), float(cur[key])
        if y0 < target <= y1 and y1 > y0:
            x0, x1 = float(prev["buffer_min"]), float(cur["buffer_min"])
            return round(x0 + (target - y0) / (y1 - y0) * (x1 - x0), 1)
    if curve and float(curve[0][key]) >= target:
        return float(curve[0]["buffer_min"])
    return None


def build_promise_buffer(trials: int = TRIALS, seed: int = SEED,
                         uph_sigma: float = UPH_SIGMA) -> dict:
    seqs, base = _plan_sequences()
    keep = [n for n in ("edd", "balanced") if n in seqs]
    seqs = {n: seqs[n] for n in keep}
    orders = {o["order_id"]: o for o in DEFAULT_ORDERS}
    curve = []
    for b in BUFFERS:
        r = _simulate(seqs, orders, trials, seed, uph_sigma, due_buffer_min=float(b))
        curve.append({
            "buffer_min": float(b),
            "edd_on_time_pct": r["edd"]["on_time_pct"],
            "balanced_on_time_pct": r["balanced"]["on_time_pct"],
        })
    thresholds = {}
    for target in TARGETS:
        e = _threshold(curve, "edd_on_time_pct", target)
        b = _threshold(curve, "balanced_on_time_pct", target)
        thresholds[f"target_{int(target)}"] = {
            "target_pct": target,
            "edd_buffer_min": e,
            "balanced_buffer_min": b,
            "saving_vs_balanced_min": round(b - e, 1) if e is not None and b is not None else None,
        }
    zero = curve[0]
    t90 = thresholds["target_90"]
    t95 = thresholds["target_95"]
    finding = (
        f"5% 节拍波动下，0 缓冲的全单准时：EDD {zero['edd_on_time_pct']:.1f}%、"
        f"平衡 {zero['balanced_on_time_pct']:.1f}%。"
        f"要做到 90% 全单准时，EDD 约留 {t90['edd_buffer_min']:.1f} min、平衡约 "
        f"{t90['balanced_buffer_min']:.1f} min；95% 分别是 {t95['edd_buffer_min']:.1f} / "
        f"{t95['balanced_buffer_min']:.1f} min。先改序列再谈加缓冲，EDD 在 90%/95% 都少留约 "
        f"{t90['saving_vs_balanced_min']:.1f}/{t95['saving_vs_balanced_min']:.1f} min。"
    )
    return {
        "schema": "plc-scara/promise-buffer/1.0",
        "generated_at": _now(),
        "positioning": (
            "把全单准时概率翻成 due 缓冲分钟：同一组扰动下扫 0–60 min，"
            "线性插值 90%/95% 服务水平；设计期假设，不是对客户交期的保证。"
        ),
        "assumptions": {
            "trials": trials,
            "seed": seed,
            "uph_sigma_pct": round(uph_sigma * 100.0, 1),
            "buffer_grid_min": list(BUFFERS),
            "targets_pct": list(TARGETS),
            "note": "所有订单 due 统一后移；订单、数量、换型矩阵结构不变。",
        },
        "curve": curve,
        "thresholds": thresholds,
        "comparison": {
            "zero_buffer_edd_pct": zero["edd_on_time_pct"],
            "zero_buffer_balanced_pct": zero["balanced_on_time_pct"],
            "delta_zero_pct": round(zero["edd_on_time_pct"] - zero["balanced_on_time_pct"], 1),
            "finding": finding,
        },
        "boundaries": [
            "due 统一后移是报价缓冲，不是实际排产松弛；没有把缓冲转成库存、加班或产能成本。",
            "节拍/换型/到料分布是演示假设，不是现场拟合；换真实数据后要重跑。",
            "只比较 EDD 与平衡；换型优先序列在 5% 波动下没有可用服务水平。",
            "概率来自 500 次配对 Monte Carlo；样本误差约 ±2 个百分点，不应当作合同 SLA。",
        ],
    }


def write_promise_buffer(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "promise_buffer") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["buffer_min", "edd_on_time_pct", "balanced_on_time_pct"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["curve"]:
            writer.writerow({k: x.get(k) for k in fields})
    t90 = doc["thresholds"]["target_90"]
    t95 = doc["thresholds"]["target_95"]
    cards = f"""
<div class="card"><div class="k">0 缓冲 · 5% 波动</div>
<div class="v">EDD {doc['comparison']['zero_buffer_edd_pct']:.1f}% vs 平衡 {doc['comparison']['zero_buffer_balanced_pct']:.1f}%</div>
<div class="s">全单准时 · 不加 due 缓冲</div></div>
<div class="card"><div class="k">90% 全单准时 · due 缓冲</div>
<div class="v">EDD {t90['edd_buffer_min']:.1f} min</div>
<div class="s">平衡 {t90['balanced_buffer_min']:.1f} min · 少留 {t90['saving_vs_balanced_min']:.1f} min</div></div>
<div class="card"><div class="k">95% 全单准时 · due 缓冲</div>
<div class="v">EDD {t95['edd_buffer_min']:.1f} min</div>
<div class="s">平衡 {t95['balanced_buffer_min']:.1f} min · 少留 {t95['saving_vs_balanced_min']:.1f} min</div></div>"""
    rows = "".join(
        f"<tr><td>{x['buffer_min']:.0f}</td><td>{x['edd_on_time_pct']:.1f}%</td>"
        f"<td>{x['balanced_on_time_pct']:.1f}%</td></tr>"
        for x in doc["curve"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>交期承诺缓冲 · PLC × SCARA</title>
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
<h1>交期承诺缓冲 · 先改序列，再谈加缓冲</h1>
<div class="sub">{doc['assumptions']['trials']} 次配对 Monte Carlo · UPH σ {doc['assumptions']['uph_sigma_pct']:.0f}% · due 统一后移 0–60 min</div>
<div class="cards">{cards}</div>
<h2>全单准时概率 vs due 缓冲</h2>
<table><tr><th>due 缓冲 min</th><th>EDD</th><th>平衡序列</th></tr>{rows}</table>
<p class="note">{html.escape(doc['comparison']['finding'])} 分布是演示假设；不是合同 SLA。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="交期承诺缓冲")
    ap.add_argument("--trials", type=int, default=TRIALS)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_promise_buffer(trials=args.trials)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_promise_buffer(doc, out)
    for k, v in doc["thresholds"].items():
        print(f"[buffer] {k}: EDD {v['edd_buffer_min']} min, balanced {v['balanced_buffer_min']} min, "
              f"saving {v['saving_vs_balanced_min']} min")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
