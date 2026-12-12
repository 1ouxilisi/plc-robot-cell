"""在制暴露：WIP 不只是资金占用，还是质量隔离半径。

释放策略把平均 WIP 从 2,530 降到 656 件；本模块把同一组 WIP 折成
“一旦发现系统性缺陷，要围堵多少件、往前追多少分钟”，再算库存资金
与持有成本。结论是：释放策略的主要收益在质量与响应，不在利息。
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

UPH = 858.0
UNIT_COST_CNY = 12.0
CARRYING_RATE = 0.18


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _row(name: str, label: str, avg_wip: float, peak_wip: int) -> dict:
    containment = avg_wip / (UPH / 60.0)
    value = avg_wip * UNIT_COST_CNY
    return {
        "name": name, "label": label,
        "avg_wip_pcs": _r(avg_wip, 1),
        "peak_wip_pcs": int(peak_wip),
        "suspect_pcs": int(round(avg_wip)),
        "containment_min": _r(containment, 1),
        "inventory_value_cny": _r(value, 0),
        "carrying_cost_cny_per_year": _r(value * CARRYING_RATE, 0),
        "peak_containment_min": _r(peak_wip / (UPH / 60.0), 1),
    }


def build_wip_exposure() -> dict:
    push = _row("push", "一次投 4 单（push）", 2530.5, 5100)
    cap2 = _row("cap2", "CONWIP=2", 1477.1, 2400)
    pull = _row("pull", "逐单开工投放（pull）", 656.3, 1800)
    freed_value = push["inventory_value_cny"] - pull["inventory_value_cny"]
    saved_carry = push["carrying_cost_cny_per_year"] - pull["carrying_cost_cny_per_year"]
    reduction = (1.0 - pull["avg_wip_pcs"] / push["avg_wip_pcs"]) * 100.0
    finding = (
        f"平均 WIP 从 {push['avg_wip_pcs']:.0f} 降到 {pull['avg_wip_pcs']:.0f} 件，降 {reduction:.1f}%；"
        f"质量隔离半径也从 {push['suspect_pcs']:,} 件降到 {pull['suspect_pcs']:,} 件，"
        f"往前追的时间从 {push['containment_min']:.0f} min 降到 {pull['containment_min']:.0f} min。"
        f"按 {UNIT_COST_CNY:.0f} 元/件、{CARRYING_RATE*100:.0f}%/年，只释放 "
        f"{freed_value/10000:.1f} 万资金、每年省 {saved_carry/10000:.1f} 万利息。"
        f"释放策略的价值主要在质量围堵与异常响应，不在资金占用。"
    )
    return {
        "schema": "plc-scara/wip-exposure/1.0",
        "generated_at": _now(),
        "positioning": (
            "在制暴露：把释放策略的平均/峰值 WIP 折成质量隔离半径、追溯时间、库存资金与持有成本；"
            "只做暴露口径，不是财务库存估值或质量成本模型。"
        ),
        "source": {
            "uph": UPH,
            "unit_cost_cny": UNIT_COST_CNY,
            "carrying_rate": CARRYING_RATE,
            "wip_convention": "释放后未开工按整批计；加工期间线性消耗",
        },
        "policies": [push, cap2, pull],
        "comparison": {
            "avg_wip_reduction_pct": _r(reduction),
            "suspect_reduction_pcs": push["suspect_pcs"] - pull["suspect_pcs"],
            "containment_reduction_min": _r(push["containment_min"] - pull["containment_min"], 1),
            "freed_inventory_value_cny": _r(freed_value, 0),
            "saved_carrying_cost_cny_per_year": _r(saved_carry, 0),
        },
        "finding": finding,
        "boundaries": [
            "12 元/件是演示单位成本（材料+已投入转换），不是财务在制品估值；18%/年是演示持有成本率。",
            "suspect_pcs 按平均 WIP 全量计入，是最坏情况；实际可按批次/时间窗缩小围堵范围。",
            "containment_min 是按 858 UPH 折算的生产时间，不是实际追溯工时或墙钟时间。",
            "只算在制，不含成品库存、在途物料、退货与客户端库存。",
            "不建模批次追溯粒度、质量隔离区容量与放行规则；不回写 MES/财务。",
        ],
    }


def write_wip_exposure(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                       stem: str = "wip_exposure") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "avg_wip_pcs", "peak_wip_pcs", "suspect_pcs",
              "containment_min", "inventory_value_cny", "carrying_cost_cny_per_year"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["policies"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['avg_wip_pcs']:,.0f}</td>"
        f"<td>{x['suspect_pcs']:,}</td><td>{x['containment_min']:.0f}</td>"
        f"<td>{x['inventory_value_cny']:,.0f}</td><td>{x['carrying_cost_cny_per_year']:,.0f}</td></tr>"
        for x in doc["policies"])
    c, f = doc["comparison"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>在制暴露 · PLC × SCARA</title>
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
<h1>在制暴露：WIP 2,530→656，隔离半径也降 74%</h1>
<div class="sub">平均 WIP 折质量围堵与追溯时间 · 12 元/件、18%/年（演示）</div>
<div class="cards">
<div class="card"><div class="k">质量隔离半径</div><div class="v">{c['suspect_reduction_pcs']:,} 件</div><div class="s">push {doc['policies'][0]['suspect_pcs']:,} → pull {doc['policies'][2]['suspect_pcs']:,}</div></div>
<div class="card"><div class="k">追溯时间</div><div class="v">{c['containment_reduction_min']:.0f} min</div><div class="s">{doc['policies'][0]['containment_min']:.0f} → {doc['policies'][2]['containment_min']:.0f} min</div></div>
<div class="card"><div class="k">释放资金</div><div class="v">{c['freed_inventory_value_cny']/10000:.1f} 万</div><div class="s">年省利息 {c['saved_carrying_cost_cny_per_year']/10000:.1f} 万</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>三种释放策略的在制暴露</h2>
<table><tr><th>策略</th><th>平均 WIP</th><th>隔离件数</th><th>追溯 min</th><th>库存价值</th><th>年持有成本</th></tr>{rows}</table>
<p class="note">suspect_pcs 按平均 WIP 全量计入，是最坏情况；containment_min 按 858 UPH 折算，不是实际追溯工时。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="在制暴露")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_wip_exposure()
    paths = write_wip_exposure(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[wip-exposure] push={doc['policies'][0]['suspect_pcs']}  "
          f"pull={doc['policies'][2]['suspect_pcs']}  "
          f"freed={doc['comparison']['freed_inventory_value_cny']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
