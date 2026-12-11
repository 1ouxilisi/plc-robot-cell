"""物料数量门：按 BOM 买够数量，不等于能交够良品。

采购常按“订单 5,100 + 安全库存 200 − 期初 4,100 = 1,200 套”下单；
但良品口径要投 5,218 件。把到料数量从 1,000 扫到 1,500，算清
“保安全库存 / 保订单 / 开始缺交”的三个数量门。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT
from .yield_capacity import build_yield_capacity

OPENING_QTY = 4100
SAFETY_QTY = 200
DEMAND_GOOD = 5100
BOM_RECEIPT = 1200
SCENARIOS = (1000, 1100, 1118, 1200, 1318, 1500)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _case(receipt: int, placed_req: int, fpy: float) -> dict:
    available = OPENING_QTY + receipt
    short_placed = max(0, placed_req - available)
    short_good = int(math.ceil(short_placed * fpy)) if short_placed else 0
    safety_remaining = max(0, min(SAFETY_QTY, available - placed_req))
    fill_pct = round((DEMAND_GOOD - short_good) / DEMAND_GOOD * 100.0, 1)
    return {
        "receipt_qty": int(receipt),
        "available_qty": available,
        "placed_required": placed_req,
        "short_placed_qty": short_placed,
        "short_good_qty": short_good,
        "fill_rate_pct": fill_pct,
        "safety_remaining_qty": safety_remaining,
        "safety_used_qty": SAFETY_QTY - safety_remaining,
        "meets_good_demand": short_good == 0,
        "bom_qty": receipt >= BOM_RECEIPT,
    }


def build_material_quantity() -> dict:
    y = build_yield_capacity()
    placed_req = int(y["comparison"]["current"]["placed_required"])
    fpy = y["comparison"]["current"]["fpy_pct"] / 100.0
    cases = [_case(q, placed_req, fpy) for q in SCENARIOS]
    at_bom = next(x for x in cases if x["receipt_qty"] == BOM_RECEIPT)
    at_safety = next(x for x in cases if x["receipt_qty"] == 1318)
    at_min = next(x for x in cases if x["receipt_qty"] == 1118)
    at_1000 = next(x for x in cases if x["receipt_qty"] == 1000)
    receipt_for_safety = placed_req + SAFETY_QTY - OPENING_QTY
    receipt_for_order = placed_req - OPENING_QTY
    finding = (
        f"按 BOM 买 {BOM_RECEIPT:,} 套，账上刚好覆盖 5,100 件订单 + 200 套安全库存；"
        f"但良品口径要投 {placed_req:,} 件，{BOM_RECEIPT:,} 套会让安全库存从 200 降到 "
        f"{at_bom['safety_remaining_qty']}（吃掉 {at_bom['safety_used_qty']} 套），订单仍能交满。"
        f"要保住 200 套安全库存，到料须 ≥{receipt_for_safety:,} 套；"
        f"不保安全库存、只保 5,100 件订单，最低 {receipt_for_order:,} 套；"
        f"低于这个数才开始缺交，1,000 套时少交约 {at_1000['short_good_qty']} 件、"
        f"满足率 {at_1000['fill_rate_pct']:.1f}%。"
    )
    return {
        "schema": "plc-scara/material-quantity/1.0",
        "generated_at": _now(),
        "positioning": (
            "物料数量门：把‘按 BOM 买够’与‘按良品口径买够’分开算；"
            "只做数量账，不做到货时间、供应商考核或采购价格。"
        ),
        "source": {
            "opening_qty": OPENING_QTY,
            "safety_qty": SAFETY_QTY,
            "demand_good": DEMAND_GOOD,
            "placed_required": placed_req,
            "fpy_pct": round(fpy * 100.0, 1),
            "bom_receipt": BOM_RECEIPT,
        },
        "cases": cases,
        "thresholds": {
            "bom_receipt_qty": BOM_RECEIPT,
            "safety_at_bom_qty": at_bom["safety_remaining_qty"],
            "safety_used_at_bom_qty": at_bom["safety_used_qty"],
            "receipt_for_full_safety_qty": receipt_for_safety,
            "receipt_for_order_only_qty": receipt_for_order,
            "receipt_at_full_safety_qty": at_safety["receipt_qty"],
            "receipt_at_zero_safety_qty": at_min["receipt_qty"],
        },
        "finding": finding,
        "boundaries": [
            "只算数量账，不做到货时间；到货晚到的影响另见 material_promise。",
            "假设来料全部可用，不建模来料不良、批次拒收、替代料与安全库存补货提前期。",
            "缺交按 FPY 线性折算为良品缺口；实际缺交还受排产顺序、拆批与客户协商影响。",
            "安全库存是策略参数，不是财务库存价值；不回写 ERP 或采购系统。",
        ],
    }


def write_material_quantity(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                            stem: str = "material_quantity") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["receipt_qty", "available_qty", "short_placed_qty", "short_good_qty",
              "fill_rate_pct", "safety_remaining_qty", "safety_used_qty", "meets_good_demand"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["cases"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{x['receipt_qty']:,}</td><td>{x['available_qty']:,}</td>"
        f"<td>{x['short_good_qty']}</td><td>{x['fill_rate_pct']:.1f}%</td>"
        f"<td>{x['safety_remaining_qty']}</td><td>{'是' if x['meets_good_demand'] else '否'}</td></tr>"
        for x in doc["cases"])
    th = doc["thresholds"]; s = doc["source"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>物料数量门 · PLC × SCARA</title>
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
<h1>物料数量门 · 按 BOM 买够，不等于能交够良品</h1>
<div class="sub">5,100 良品 · 需投 {s['placed_required']:,} 件 · FPY {s['fpy_pct']:.1f}% · 期初 {s['opening_qty']:,} · 安全库存 {s['safety_qty']}</div>
<div class="cards">
<div class="card"><div class="k">按 BOM 到料</div><div class="v">{th['bom_receipt_qty']:,} 套</div><div class="s">安全库存只剩 {th['safety_at_bom_qty']} 套</div></div>
<div class="card"><div class="k">保住 200 套安全库存</div><div class="v">≥{th['receipt_for_full_safety_qty']:,} 套</div><div class="s">良品口径要含质量损耗</div></div>
<div class="card"><div class="k">只保订单最低到料</div><div class="v">{th['receipt_for_order_only_qty']:,} 套</div><div class="s">低于此开始缺交</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>到料数量 vs 订单满足率</h2>
<table><tr><th>到料套数</th><th>可用总数</th><th>良品缺口</th><th>满足率</th><th>安全库存剩余</th><th>交满</th></tr>{rows}</table>
<p class="note">只算数量账，不做到货时间；缺交按 FPY 线性折算；不回写 ERP。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="物料数量门")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_material_quantity()
    paths = write_material_quantity(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[material-qty] bom_safety={doc['thresholds']['safety_at_bom_qty']}  "
          f"full_safety={doc['thresholds']['receipt_for_full_safety_qty']}  "
          f"order_only={doc['thresholds']['receipt_for_order_only_qty']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
