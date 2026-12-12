"""最小批量与换型机会成本：换型 10 min 等于多少件。

换型不占料、不占人，但占掉本可以出件的产能。把换型分钟按 incoming
产品的 UPH 折成件数，就是这批小单要跨过的门槛；低于门槛的订单，
贡献毛利还不够补换型机会成本。价格与毛利是演示假设。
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

from .order_run import DEFAULT_CHANGEOVER_MATRIX, PRODUCTS
from .order_run_parallel import DEFAULT_OUT

BASE_UPH = 858.0
BASE_CYCLE_S = 3.55
MARGIN_PER_PC = 3.0
GENERIC_SETUP_MIN = 10
SAMPLE_QTY = 100
CURRENT_QTY = 600


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _uph(product_id: str) -> float:
    p = PRODUCTS[product_id]
    return BASE_UPH * BASE_CYCLE_S / max(p.cycle_time_s, 0.001)


def _pcs_per_min(product_id: str) -> float:
    return _uph(product_id) / 60.0


def _break_even(setup_min: int, product_id: str) -> int:
    return int(math.ceil(setup_min * _pcs_per_min(product_id) - 1e-9))


def _opportunity(setup_min: int, product_id: str) -> float:
    return round(_break_even(setup_min, product_id) * MARGIN_PER_PC, 1)


def _case(name: str, label: str, from_product: str, to_product: str,
          qty: int = SAMPLE_QTY, setup_min: int | None = None) -> dict:
    setup = (DEFAULT_CHANGEOVER_MATRIX.minutes(from_product, to_product)
             if setup_min is None else int(setup_min))
    be = _break_even(setup, to_product)
    contribution = qty * MARGIN_PER_PC
    opportunity = _opportunity(setup, to_product)
    return {
        "name": name, "label": label,
        "from": from_product, "to": to_product,
        "setup_min": setup, "qty": qty,
        "uph": _r(_uph(to_product), 1),
        "break_even_pcs": be,
        "contribution_cny": _r(contribution, 0),
        "setup_opportunity_cny": opportunity,
        "net_cny": _r(contribution - opportunity, 0),
        "above_break_even": qty >= be,
    }


def _pair_row(a: str, b: str) -> dict:
    setup = DEFAULT_CHANGEOVER_MATRIX.minutes(a, b)
    be = _break_even(setup, b)
    return {
        "from": a, "to": b, "setup_min": setup,
        "break_even_pcs": be,
        "opportunity_cny": _opportunity(setup, b),
        "sample_100_net_cny": _r(SAMPLE_QTY * MARGIN_PER_PC - _opportunity(setup, b), 0),
    }


def build_min_lot() -> dict:
    products = []
    for pid in ("PLATE-01", "PLATE-02", "PLATE-03"):
        products.append({
            "product": pid,
            "name": PRODUCTS[pid].name,
            "uph": _r(_uph(pid), 1),
            "pcs_per_min": _r(_pcs_per_min(pid), 2),
            "generic_setup_min": GENERIC_SETUP_MIN,
            "break_even_pcs": _break_even(GENERIC_SETUP_MIN, pid),
            "opportunity_cny": _opportunity(GENERIC_SETUP_MIN, pid),
        })
    pairs = [_pair_row(a, b) for a in ("PLATE-01", "PLATE-02", "PLATE-03")
             for b in ("PLATE-01", "PLATE-02", "PLATE-03") if a != b]
    cases = [
        _case("p01_8min_100", "P02→P01，8 min，100 件", "PLATE-02", "PLATE-01"),
        _case("p02_5min_100", "P03→P02，5 min，100 件", "PLATE-03", "PLATE-02"),
        _case("p01_10min_100", "未知对，10 min，100 件", "PLATE-02", "PLATE-01", setup_min=10),
        _case("p01_8min_600", "P02→P01，8 min，600 件", "PLATE-02", "PLATE-01", qty=CURRENT_QTY),
    ]
    sensitivity = []
    for s in (5, 8, 10, 15):
        sensitivity.append({
            "setup_min": s,
            "p01_break_even": _break_even(s, "PLATE-01"),
            "p02_break_even": _break_even(s, "PLATE-02"),
            "p03_break_even": _break_even(s, "PLATE-03"),
        })
    small_bad = cases[0]
    small_good = cases[1]
    finding = (
        f"换型 {GENERIC_SETUP_MIN} min 的机会成本：PLATE-01 {_break_even(10,'PLATE-01')} 件、"
        f"PLATE-02 {_break_even(10,'PLATE-02')} 件、PLATE-03 {_break_even(10,'PLATE-03')} 件。"
        f"100 件 PLATE-01 从 PLATE-02 换 8 min，门槛 {small_bad['break_even_pcs']} 件，"
        f"净贡献 {small_bad['net_cny']:.0f} 元，不够补换型；100 件 PLATE-02 从 PLATE-03 换 5 min，"
        f"门槛 {small_good['break_even_pcs']} 件，净贡献 {small_good['net_cny']:.0f} 元。"
        f"同样 100 件，换型 5 min 能接、8 min 不能接；当前 600 件远高于门槛。"
    )
    return {
        "schema": "plc-scara/min-lot/1.0",
        "generated_at": _now(),
        "positioning": (
            "最小批量：把换型时间折成 incoming 产品的件数，算小单的贡献是否够补换型机会成本；"
            "只做产能机会成本，不是报价、成本会计或客户折扣政策。"
        ),
        "source": {
            "base_uph": BASE_UPH, "base_cycle_s": BASE_CYCLE_S,
            "margin_cny_per_pc": MARGIN_PER_PC,
            "generic_setup_min": GENERIC_SETUP_MIN,
            "sample_qty": SAMPLE_QTY, "current_qty": CURRENT_QTY,
            "matrix": DEFAULT_CHANGEOVER_MATRIX.to_dict(),
        },
        "products": products,
        "pairs": pairs,
        "cases": cases,
        "setup_sensitivity": sensitivity,
        "finding": finding,
        "boundaries": [
            "3 元/件是演示毛利，不是客户价格或成本；只算换型占用的产能机会成本，不含材料、人工、能耗与质量损失。",
            "UPH 来自产品变体节拍；换型矩阵是演示参数，不是设备厂商实测。",
            "假设产线有足够需求填满被换型占掉的产能；需求不足时机会成本会被高估。",
            "不建模首件废料、换型学习曲线、批量折扣、交期溢价与插单竞争；不回写 MES/ERP。",
        ],
    }


def write_min_lot(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                  stem: str = "min_lot") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["from", "to", "setup_min", "break_even_pcs", "opportunity_cny", "sample_100_net_cny"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["pairs"]:
            w.writerow({k: x.get(k) for k in fields})
    prows = "".join(
        f"<tr><td>{html.escape(x['product'])} {html.escape(x['name'])}</td>"
        f"<td>{x['uph']:.1f}</td><td>{x['break_even_pcs']}</td>"
        f"<td>{x['opportunity_cny']:.0f}</td></tr>" for x in doc["products"])
    pair_rows = "".join(
        f"<tr><td>{html.escape(x['from'])}→{html.escape(x['to'])}</td>"
        f"<td>{x['setup_min']}</td><td>{x['break_even_pcs']}</td>"
        f"<td>{x['opportunity_cny']:.0f}</td><td>{x['sample_100_net_cny']:.0f}</td></tr>"
        for x in doc["pairs"])
    crows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['setup_min']}</td>"
        f"<td>{x['break_even_pcs']}</td><td>{x['contribution_cny']:.0f}</td>"
        f"<td>{x['setup_opportunity_cny']:.0f}</td><td>{x['net_cny']:.0f}</td>"
        f"<td>{'是' if x['above_break_even'] else '否'}</td></tr>" for x in doc["cases"])
    srows = "".join(
        f"<tr><td>{x['setup_min']} min</td><td>{x['p01_break_even']}</td>"
        f"<td>{x['p02_break_even']}</td><td>{x['p03_break_even']}</td></tr>"
        for x in doc["setup_sensitivity"])
    s, f = doc["source"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>最小批量与换型机会成本 · PLC × SCARA</title>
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
<h1>最小批量：换型 10 min 等于 143 件</h1>
<div class="sub">换型占掉的产能 × 毛利 · 演示毛利 3 元/件 · 不是报价</div>
<div class="cards">
<div class="card"><div class="k">PLATE-01 门槛</div><div class="v">{doc['products'][0]['break_even_pcs']} 件</div><div class="s">10 min × 858 UPH</div></div>
<div class="card"><div class="k">PLATE-02 门槛</div><div class="v">{doc['products'][1]['break_even_pcs']} 件</div><div class="s">10 min × 795 UPH</div></div>
<div class="card"><div class="k">PLATE-03 门槛</div><div class="v">{doc['products'][2]['break_even_pcs']} 件</div><div class="s">10 min × 903 UPH</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>各产品 10 min 换型门槛</h2>
<table><tr><th>产品</th><th>UPH</th><th>门槛件数</th><th>机会成本</th></tr>{prows}</table>
<h2>产品对换型门槛（100 件时净贡献）</h2>
<table><tr><th>换型</th><th>min</th><th>门槛件</th><th>机会成本</th><th>100 件净贡献</th></tr>{pair_rows}</table>
<h2>样例订单</h2>
<table><tr><th>订单</th><th>换型 min</th><th>门槛</th><th>毛利</th><th>机会成本</th><th>净贡献</th><th>过门槛</th></tr>{crows}</table>
<h2>换型时间敏感性</h2>
<table><tr><th>换型</th><th>PLATE-01</th><th>PLATE-02</th><th>PLATE-03</th></tr>{srows}</table>
<p class="note">3 元/件是演示毛利；只算换型占用的产能机会成本，不含材料、人工、能耗与质量损失；假设有足够需求填满被换型占掉的产能。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="最小批量与换型机会成本")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_min_lot()
    paths = write_min_lot(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[min-lot] p01={doc['products'][0]['break_even_pcs']}  "
          f"p02={doc['products'][1]['break_even_pcs']}  "
          f"p03={doc['products'][2]['break_even_pcs']}  "
          f"case100={doc['cases'][0]['net_cny']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
