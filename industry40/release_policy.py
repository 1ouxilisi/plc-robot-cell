"""释放策略与在制：一次投 4 单 vs 逐单开工投放。

单机串行时，节拍由设备决定，不由释放策略决定；释放策略改变的是
“已释放未完工”的 WIP。用推荐平衡序列的 4 个订单窗口，按线性消耗
工件算 WIP-time，比较 push、CONWIP=2 与开工投放。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

# 推荐平衡序列：WO-002 P02 / WO-005 P02 / WO-003 P01 / WO-004 P03
ROWS = [
    ("WO-DEMO-002", 1800, 0.0, 135.8),
    ("WO-DEMO-005", 600, 135.8, 45.3),
    ("WO-DEMO-003", 1500, 189.1, 104.9),
    ("WO-DEMO-004", 1200, 320.0, 79.7),
]
MAKESPAN = 399.7
TOTAL = 5100


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _policy(name: str, label: str, release_mode: str) -> dict:
    """release_mode: push（0 全投）、cap2（前两单 0，后续完工释放）、pull（开工释放）。"""
    wip_time = 0.0
    queue_wait = 0.0
    peak = 0
    rows = []
    prev_end = 0.0
    for idx, (oid, qty, start, run) in enumerate(ROWS):
        if release_mode == "push":
            release = 0.0
        elif release_mode == "cap2":
            release = 0.0 if idx < 2 else (ROWS[0][2] + ROWS[0][3] if idx == 2 else ROWS[1][2] + ROWS[1][3])
        else:
            release = start
        wait = max(0.0, start - release)
        # 释放后到开工前满 WIP；加工期间线性降到 0。
        integral = qty * (wait + run / 2.0)
        wip_time += integral
        queue_wait += qty * wait
        # 峰值按释放事件累加：简化用“释放时未完工批量”口径，push 为全量。
        peak = TOTAL if release_mode == "push" else max(peak, qty + (ROWS[idx - 1][1] if idx > 0 and release_mode == "cap2" and idx == 1 else 0))
        rows.append({"order_id": oid, "qty": qty, "release_min": release,
                     "start_min": start, "run_min": run,
                     "queue_wait_min": _r(wait), "wip_time_pcs_min": _r(integral)})
        prev_end = start + run
    return {
        "name": name, "label": label, "rows": rows,
        "peak_wip_pcs": peak,
        "avg_wip_pcs": _r(wip_time / MAKESPAN),
        "wip_time_pcs_min": _r(wip_time),
        "avg_queue_wait_min": _r(queue_wait / TOTAL),
        "makespan_min": MAKESPAN,
        "late_orders": 0,
    }


def build_release_policy() -> dict:
    push = _policy("push", "一次投放 4 单（push）", "push")
    cap2 = _policy("cap2", "CONWIP=2（仍提前排队）", "cap2")
    pull = _policy("pull", "逐单开工投放（pull）", "pull")
    reduction = (1.0 - pull["wip_time_pcs_min"] / push["wip_time_pcs_min"]) * 100.0
    cap2_reduction = (1.0 - cap2["wip_time_pcs_min"] / push["wip_time_pcs_min"]) * 100.0
    finding = (
        f"一次投放 4 单：峰值 WIP {push['peak_wip_pcs']:,} 件、平均 "
        f"{push['avg_wip_pcs']:.0f} 件；逐单开工投放：峰值 {pull['peak_wip_pcs']:,} 件、平均 "
        f"{pull['avg_wip_pcs']:.0f} 件。逐单开工投放把平均 WIP 降 {reduction:.1f}%，makespan 仍是 "
        f"{MAKESPAN:.1f} min、0 延期。CONWIP=2 只能降 {cap2_reduction:.1f}%，第二单仍在排队；"
        f"逐单开工投放才把排队清零。"
    )
    return {
        "schema": "plc-scara/release-policy/1.0",
        "generated_at": _now(),
        "positioning": (
            "释放策略与在制：同一推荐序列、同一设备节拍，只改释放时点；"
            "算 WIP-time、峰值/平均 WIP 与排队等待，不涉及现金与仓储成本。"
        ),
        "source": {
            "orders": len(ROWS), "total_pcs": TOTAL, "makespan_min": MAKESPAN,
            "sequence": [oid for oid, _, _, _ in ROWS],
            "wip_convention": "释放后未开工按整批计；加工期间按线性消耗降到 0",
        },
        "policies": [push, cap2, pull],
        "comparison": {
            "avg_wip_reduction_pct": _r(reduction),
            "peak_wip_reduction_pct": _r((1.0 - pull["peak_wip_pcs"] / push["peak_wip_pcs"]) * 100.0),
            "cap2_vs_push_wip_pct": _r((1.0 - cap2["wip_time_pcs_min"] / push["wip_time_pcs_min"]) * 100.0),
        },
        "finding": finding,
        "boundaries": [
            "WIP 按“已释放未完工”计，加工期间线性消耗；不是财务库存或在制品估值。",
            "开工投放要求物料、程序、夹具在开工时已就绪；任一延迟会把等待转成停线，本模块不建模。",
            "单机串行，CONWIP=2 仍允许一单排队，WIP 高于开工投放；多机/并行工位下结论会变。",
            "不建模批次追溯、先进先出、质量隔离与仓储空间；不回写 MES。",
        ],
    }


def write_release_policy(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "release_policy") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "peak_wip_pcs", "avg_wip_pcs", "wip_time_pcs_min",
              "avg_queue_wait_min", "makespan_min", "late_orders"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["policies"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['peak_wip_pcs']:,}</td>"
        f"<td>{x['avg_wip_pcs']:,.0f}</td><td>{x['wip_time_pcs_min']:,.0f}</td>"
        f"<td>{x['avg_queue_wait_min']:.1f}</td><td>{x['makespan_min']:.1f}</td>"
        f"<td>{x['late_orders']}</td></tr>"
        for x in doc["policies"])
    c = doc["comparison"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>释放策略与在制 · PLC × SCARA</title>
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
<h1>释放策略：一次投 4 单，平均在制 2,530 件</h1>
<div class="sub">同一推荐序列 · makespan {MAKESPAN:.1f} min · 0 延期 · 单机串行</div>
<div class="cards">
<div class="card"><div class="k">push 峰值 WIP</div><div class="v">{doc['policies'][0]['peak_wip_pcs']:,} 件</div><div class="s">平均 {doc['policies'][0]['avg_wip_pcs']:,.0f} 件</div></div>
<div class="card"><div class="k">pull 峰值 WIP</div><div class="v">{doc['policies'][2]['peak_wip_pcs']:,} 件</div><div class="s">平均 {doc['policies'][2]['avg_wip_pcs']:,.0f} 件</div></div>
<div class="card"><div class="k">平均 WIP 降幅</div><div class="v">{c['avg_wip_reduction_pct']:.1f}%</div><div class="s">节拍与交期不变</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>三种释放策略</h2>
<table><tr><th>策略</th><th>峰值 WIP</th><th>平均 WIP</th><th>WIP-time</th><th>平均排队 min</th><th>makespan</th><th>延期单</th></tr>{rows}</table>
<p class="note">WIP 按“已释放未完工”计，加工期间线性消耗；开工投放要求物料、程序、夹具在开工时已就绪。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="释放策略与在制")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_release_policy()
    paths = write_release_policy(doc, Path(args.out) if args.out else DEFAULT_OUT)
    push, pull = doc["policies"][0], doc["policies"][2]
    print(f"[release] push avg-wip={push['avg_wip_pcs']}  pull avg-wip={pull['avg_wip_pcs']}  "
          f"reduction={doc['comparison']['avg_wip_reduction_pct']}%")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
