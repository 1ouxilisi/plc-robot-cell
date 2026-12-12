"""多交接窗对比卡：同一班次，1 / 2 / 3 次交接的累积代价。"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT
from .staffing import build_staffing

SCHEMA = "plc-scara/staffing-windows/1.0"
SCENARIOS = [
    ("单窗 240", [240.0]),
    ("双窗 120 / 360", [120.0, 360.0]),
    ("三窗 120 / 240 / 360", [120.0, 240.0, 360.0]),
]


def build_windows_doc() -> dict:
    rows = []
    for label, ats in SCENARIOS:
        d = build_staffing(handover_at=ats)
        c = d["comparison"]
        rows.append({
            "label": label,
            "windows": ats,
            "handover_count": len(ats),
            "single_no_end": c["single_no_end"],
            "single_end": c["single_handover_end"],
            "single_cost": c["single_handover_cost_min"],
            "single_late": c["single_handover_late"],
            "single_affected": c["single_affected_orders"],
            "dual_end": c["dual_handover_end"],
            "dual_affected": c["dual_affected_orders"],
        })
    one, three = rows[0], rows[-1]
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "positioning": (
            "同一天 4 单、同一次预齐套，只改交接窗数量；"
            "每个窗 10 min，窗内换型/生产暂停。"
        ),
        "rows": rows,
        "finding": (
            f"从 1 窗到 3 窗，单资源末单 {one['single_end']:.1f} → {three['single_end']:.1f} min，"
            f"延期 {one['single_late']} → {three['single_late']}；"
            f"双资源 {one['dual_end']:.1f} → {three['dual_end']:.1f} min，"
            f"受影响单 {one['dual_affected']} → {three['dual_affected']}。"
        ),
        "reading": "交接次数不是免费变量；先看一天几次，再谈双资源能不能吸收。",
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>交接窗 1 / 2 / 3 次 · 累积代价</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:980px;margin:0 auto;padding:42px 22px 48px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:760px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0 8px}
.card{background:#0e1b2c;border:1px solid #20344f;border-radius:12px;padding:16px}
.card .k{color:#7fb2e6;font-size:11px;letter-spacing:.1em}.card .v{font-size:25px;font-weight:800;color:#ffd166;margin:5px 0}
.card .s{color:#8ea5bf;font-size:12px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:13px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:9px}td{padding:9px;border-bottom:1px solid #1d314a;color:#cfe3fa}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / STAFFING WINDOWS / V49</div>
<h1>交接一次是 10 分钟，三次不是</h1>
<div class="lead">同一班 4 单、同一套预齐套，只改交接窗数量。每个窗 10 min，窗内换型与生产暂停；看单/双资源各自被吃掉多少。</div>
<div class="cards">{cards}</div>
<table><tr><th>方案</th><th>交接次数</th><th>单资源末单</th><th>单资源延期</th><th>双资源末单</th><th>双资源受影响单</th></tr>{rows}</table>
<p class="note">{finding} {reading} 这是 planning what-if，不是真实排班或劳动法合规模型。</p>
</div></body></html>"""


def render_windows_html(doc: dict) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(r['label'])}</td><td>{r['handover_count']}</td>"
        f"<td>{r['single_end']:.1f} min</td><td>{r['single_late']}</td>"
        f"<td>{r['dual_end']:.1f} min</td><td>{r['dual_affected']}</td></tr>"
        for r in doc["rows"])
    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(r["label"])}</div>'
        f'<div class="v">{r["single_end"]:.1f} min</div>'
        f'<div class="s">单资源末单 · 延期 {r["single_late"]} · 双资源 {r["dual_end"]:.1f} min</div></div>'
        for r in doc["rows"])
    return (TEMPLATE.replace("{cards}", cards).replace("{rows}", rows)
            .replace("{finding}", html.escape(doc["finding"]))
            .replace("{reading}", html.escape(doc["reading"])))


def write_windows(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "staffing_windows.json"
    hp = out / "staffing_windows.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_windows_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="多交接窗对比卡")
    ap.parse_args(list(argv) if argv is not None else None)
    doc = build_windows_doc()
    paths = write_windows(doc)
    print(f"[staffing-windows] rows={len(doc['rows'])}")
    print("  " + doc["finding"])
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
