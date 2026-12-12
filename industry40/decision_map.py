"""决策边界图：需求 × 毛利，哪些格子该修损失、买第二台，或先谈毛利。

不新增口径：逐格调用 cockpit_lab.evaluate；分类只看缺口、478 件上限与第二台回收期。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .cockpit_lab import evaluate
from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/decision-map/1.0"
DEMANDS = list(range(4200, 6800, 200))   # 4,200..6,600
MARGINS = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0]
LABELS = {
    "idle": ("产能有余", "idle"),
    "plan": ("先压停机", "plan"),
    "second": ("买第二台", "second"),
    "negotiate": ("先谈毛利", "negotiate"),
}
SHORT = {"idle": "有余", "plan": "压停机", "second": "第二台", "negotiate": "谈毛利"}


def _classify(e: dict) -> dict:
    gap = e["constraint"]["gap_pcs"]
    second = next((x for x in e["levers"] if x["key"] == "second_machine"), {})
    plan = next((x for x in e["levers"] if x["key"] == "plan_stop"), {})
    if gap <= 0:
        key, pay = "idle", None
    elif gap <= 478:
        key, pay = "plan", plan.get("payback_months")
    elif (second.get("payback_months") or 999) <= 24:
        key, pay = "second", second.get("payback_months")
    else:
        key, pay = "negotiate", second.get("payback_months")
    label, css = LABELS[key]
    return {"action": key, "label": label, "css": css, "payback_months": pay}


def build_map() -> dict:
    cells = []
    counts = {k: 0 for k in LABELS}
    for demand in DEMANDS:
        row = []
        for margin in MARGINS:
            e = evaluate(float(demand), float(margin), 10.0)
            c = _classify(e)
            counts[c["action"]] += 1
            row.append({
                "demand": demand, "margin": margin,
                "gap_pcs": e["constraint"]["gap_pcs"],
                **c,
            })
        cells.append(row)
    first_second = next((d for d in DEMANDS
                         if all(c["action"] == "second" for c in cells[DEMANDS.index(d)]
                                if c["margin"] >= 3.0)), None)
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "demands": DEMANDS,
        "margins": MARGINS,
        "cells": cells,
        "stats": counts,
        "finding": (
            f"4,919 件以下产能有余；4,919–5,397 件先压停机；再往上才轮到第二台。"
            f"3 元/件下，网格里 {first_second:,} 件起第二台进入 24 个月线；"
            "毛利越低，第二台越晚进入可行区，甚至 6,400 件仍要先谈毛利。"
        ),
        "boundary": {
            "capacity_line_pcs": 4919,
            "loss_ceiling_pcs": 478,
            "second_line_at_margin3_pcs": 5397,
            "grid_first_second_at_margin3_pcs": first_second,
        },
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>决策边界图 · 需求 × 毛利</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1200px;margin:0 auto;padding:40px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:900px}
.legend{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0 8px;font-size:12px;color:#a9bfd6}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
table{border-collapse:separate;border-spacing:2px;margin-top:12px;font-size:10.5px;width:100%;table-layout:fixed}
th{color:#8ea5bf;font-weight:500;padding:2px}th.row{text-align:right;padding-right:6px;white-space:nowrap}
td{height:28px;text-align:center;border-radius:4px;color:#fff;font-variant-numeric:tabular-nums}
.idle{background:#143b33;color:#9fe3c8}.plan{background:#123b63;color:#bcdcff}
.second{background:#7a3f12;color:#ffe0b8}.negotiate{background:#4a2330;color:#ffc9d4}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:16px}
.stats{display:flex;gap:22px;flex-wrap:wrap;margin-top:14px}.stat .n{font-size:24px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / DECISION MAP / V51</div>
<h1>需求 × 毛利：结论在哪一格翻</h1>
<div class="lead">每格调用同一个 evaluate()：缺口 ≤0 不买；缺口 ≤478 先压停机；再往上、第二台 ≤24 个月才买，否则先谈毛利。不是新模型，是把决策规则铺成一张图。</div>
<div class="legend">
<span><i class="sw idle"></i>产能有余</span><span><i class="sw plan"></i>先压停机</span>
<span><i class="sw second"></i>买第二台</span><span><i class="sw negotiate"></i>先谈毛利</span>
</div>
<table><tr><th></th>{headers}</tr>{rows}</table>
<div class="stats">{stats}</div>
<p class="note">{finding} 网格分辨率为 200 件 / 0.5 元；边界值以连续模型为准。设计期仿真，不是现场验收。</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    headers = "".join(f"<th>{m:g} 元</th>" for m in doc["margins"])
    rows = ""
    for demand, row in zip(doc["demands"], doc["cells"]):
        tds = "".join(
            f'<td class="{c["css"]}" title="需求 {demand} / 毛利 {c["margin"]:g} / 缺口 {c["gap_pcs"]:.0f}">'
            f'{SHORT[c["action"]]}<br>{c["payback_months"] if c["payback_months"] is not None else "—"}</td>'
            for c in row)
        rows += f'<tr><th class="row">{demand:,}</th>{tds}</tr>'
    stats = "".join(
        f'<div class="stat"><div class="n">{doc["stats"][k]}</div><div class="l">{LABELS[k][0]}</div></div>'
        for k in ("idle", "plan", "second", "negotiate"))
    return (TEMPLATE.replace("{headers}", headers).replace("{rows}", rows)
            .replace("{stats}", stats).replace("{finding}", html.escape(doc["finding"])))


def write_map(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "decision_map.json"
    cp = out / "decision_map.csv"
    hp = out / "decision_map.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    with cp.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["demand", "margin", "gap_pcs", "action", "label", "payback_months"])
        for row in doc["cells"]:
            for c in row:
                w.writerow([c["demand"], c["margin"], c["gap_pcs"], c["action"], c["label"], c["payback_months"]])
    return {"json": str(jp), "csv": str(cp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="决策边界图")
    ap.parse_args(list(argv) if argv is not None else None)
    doc = build_map()
    paths = write_map(doc)
    print(f"[decision-map] {len(DEMANDS)}x{len(MARGINS)} stats={doc['stats']}")
    print("  " + doc["finding"])
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
