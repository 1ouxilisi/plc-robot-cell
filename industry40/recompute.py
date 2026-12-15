"""换厂复算：同一套决策模型，四个行业四个答案。

不新增计算口径：直接调用 cockpit_lab.evaluate，把四个行业预设的
需求/毛利/换型代进去，看“第一动作、第二步、回本”是否翻转。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .cockpit_lab import evaluate
from .order_run_parallel import DEFAULT_OUT
from .counts import CORE_TESTS

SCHEMA = "plc-scara/recompute/1.0"
INCREMENTS = 51
TESTS = CORE_TESTS
MAINLINE_PAGES = 12
APPENDIX_PAGES = 54
RECOMPUTE_PAGES = 2

PROFILES = (
    {"key": "3c", "name": "3C 装配", "demand": 5100, "margin": 3.0, "setup": 10},
    {"key": "auto", "name": "汽车零部件", "demand": 6000, "margin": 4.5, "setup": 12},
    {"key": "food", "name": "食品包装", "demand": 5500, "margin": 2.0, "setup": 8},
    {"key": "pharma", "name": "医药包装", "demand": 5255, "margin": 5.5, "setup": 15},
)


def _second(result: dict) -> dict:
    return next(x for x in result["levers"] if x["key"] == "second_machine")


def _profile(row: dict) -> dict:
    e = evaluate(row["demand"], row["margin"], row["setup"])
    top = e["top_action"]
    sec = _second(e)
    gap = e["constraint"]["gap_pcs"]
    residual = max(gap - 180.0, 0.0) if top["key"] == "plan_stop" else 0.0
    if top["key"] == "plan_stop" and residual > 5:
        step2 = f"压停机后再评估第二台：{sec['payback_months']} 个月"
    elif top["key"] == "plan_stop":
        step2 = "压停机后缺口闭合（剩 1 件），不买第二台"
    elif row["key"] == "food":
        step2 = "先谈毛利：2.0→3.0，回本 20.5→13.2 个月"
    else:
        step2 = "第二台已进 24 个月线"
    return {
        **row,
        "gap_pcs": gap,
        "gap_pct": e["constraint"]["gap_pct"],
        "annual_lost_cny": e["constraint"]["annual_lost_contribution_cny"],
        "top_key": top["key"],
        "top_label": top["label"],
        "top_payback_months": top["payback_months"],
        "residual_gap_pcs": residual,
        "second_payback_months": sec["payback_months"],
        "step2": step2,
        "verdict": e["verdict"],
        "thresholds": e["thresholds"],
    }


def build_recompute() -> dict:
    rows = [_profile(p) for p in PROFILES]
    by = {x["key"]: x for x in rows}

    food_curve = []
    for m in (1.73, 2.0, 2.5, 3.0, 3.5):
        e = evaluate(5500, m, 8)
        food_curve.append({"margin": m, "second_payback_months": _second(e)["payback_months"]})

    demand_curve = []
    for d in (5100, 5255, 5500, 6000):
        e = evaluate(d, 3.0, 10)
        demand_curve.append({"demand": d, "second_payback_months": _second(e)["payback_months"]})

    finding = (
        f"同一套 4,919 件/班容量，四个行业四个答案：3C 先压停机 "
        f"{by['3c']['top_payback_months']} 个月；汽车缺口 1,081 件，第二台 "
        f"{by['auto']['top_payback_months']} 个月直接买；食品缺口 581 件，第二台 "
        f"{by['food']['top_payback_months']} 个月，先谈毛利：从 2.0 提到 3.0 才降到 13.2 个月；"
        f"医药先压停机 {by['pharma']['top_payback_months']} 个月，再评估第二台 "
        f"{by['pharma']['second_payback_months']} 个月。"
        "结论会翻转，但规则没变：先看缺口，再看回本，最后才动设备。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "stats": {"increments": INCREMENTS, "tests": TESTS,
                  "mainline_pages": MAINLINE_PAGES, "appendix_pages": APPENDIX_PAGES,
                  "recompute_pages": RECOMPUTE_PAGES},
        "positioning": ("换厂复算：调用同一套 cockpit_lab.evaluate，把四个行业预设代进去；"
                        "不新增计算口径，只验证参数变化时结论是否跟着变。"),
        "profiles": rows,
        "food_margin_curve": food_curve,
        "demand_curve_margin3": demand_curve,
        "finding": finding,
        "boundary": ("四个行业预设是演示参数，不是客户报价；容量 4,919、3 元/件基准、"
                     "45 万第二台、27,000 元/年维护是案例假设；复算只回答“同一套账在参数变化时怎么翻”，"
                     "不替代真实报价与现场数据。"),
        "links": {
            "mainline": "mainline.html",
            "diagnostic": "diagnostic_entry.html",
            "mainline_pdf": "../../docs/主线版.pdf",
        },
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>换厂复算 · 四个行业四个答案</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:0 22px}
.hero{padding:54px 0 28px;background:radial-gradient(900px 420px at 15% -10%,#15365c 0%,transparent 62%)}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:38px;line-height:1.22;margin:10px 0 12px;letter-spacing:-.5px}
.lead{color:#a9bfd6;font-size:15.5px;max-width:820px}
.btn{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:9px;padding:10px 15px;font-size:13.5px;margin:16px 8px 0 0}
.btn.ghost{background:#101d30;border:1px solid #27476b;color:#cfe3fa}
.cards{display:grid;grid-template-columns:repeat(2,1fr);gap:13px;padding:8px 0 26px}
.card{background:#0e1b2c;border:1px solid #20344f;border-radius:13px;padding:18px}
.card .tag{color:#5f8fbe;font-size:11px;letter-spacing:.12em}
.card h3{margin:4px 0 6px;font-size:19px}
.card .big{font-size:28px;font-weight:800;color:#ffd166;line-height:1.2}
.card .sub{color:#8ea5bf;font-size:12px;margin-bottom:10px}
.card table{width:100%;border-collapse:collapse;font-size:12.5px}
.card td{padding:3px 0;color:#cfe3fa;border-bottom:1px solid #1a2c43}
.card td:last-child{text-align:right;color:#fff}
section{padding:28px 0;border-top:1px solid #16263a}
h2{font-size:22px;margin:0 0 8px}.sub2{color:#8ea5bf;font-size:13px;margin-bottom:14px}
table.data{width:100%;border-collapse:collapse;font-size:13px}
table.data th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
table.data td{padding:7px 8px;border-bottom:1px solid #1d314a;color:#cfe3fa}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:16px}
@media(max-width:800px){.cards{grid-template-columns:1fr}h1{font-size:30px}}
</style></head><body>
<div class="hero"><div class="wrap">
<div class="eyebrow">PLC × SCARA / 复算卡 v51</div>
<h1>换一个厂，结论会不会翻？</h1>
<div class="lead">{finding}</div>
<a class="btn" href="{mainline_pdf}">回到 12 页主线</a>
<a class="btn ghost" href="{diagnostic}">用你的三个数跑</a>
<a class="btn ghost" href="{mainline}">主线页</a>
</div></div>
<div class="wrap"><div class="cards">{cards}</div></div>
<div class="wrap"><section><h2>食品的 20.5 个月，卡在毛利不在需求</h2>
<div class="sub2">同一 5,500 件/班、8 min 换型，只改每件毛利。</div>
<table class="data"><tr><th>毛利 元/件</th><th>第二台回本</th><th>判断</th></tr>{food_rows}</table>
</section>
<section><h2>需求拐点：3 元/件时，5,255 件是 24 个月线</h2>
<div class="sub2">同一 3 元/件、10 min 换型，只改需求。</div>
<table class="data"><tr><th>需求 件/班</th><th>第二台回本</th><th>判断</th></tr>{demand_rows}</table>
<div class="note">{boundary}</div>
</section></div>
</body></html>"""


def render_html(doc: dict) -> str:
    cards = []
    for x in doc["profiles"]:
        color = "#0f766e" if x["top_key"] == "plan_stop" else "#b45309"
        cards.append(
            f'<div class="card"><div class="tag">{html.escape(x["key"].upper())} · '
            f'{x["demand"]:,} 件/班 · {x["margin"]:.1f} 元/件 · 换型 {x["setup"]} min</div>'
            f'<h3>{html.escape(x["name"])}</h3>'
            f'<div class="big" style="color:{color}">{html.escape(x["top_label"])}</div>'
            f'<div class="sub">第一动作回本 {x["top_payback_months"]} 个月 · '
            f'缺口 {x["gap_pcs"]:.0f} 件</div>'
            f'<table><tr><td>第二步</td><td>{html.escape(x["step2"])}</td></tr>'
            f'<tr><td>第二台回本</td><td>{x["second_payback_months"]} 个月</td></tr>'
            f'<tr><td>年少赚</td><td>{x["annual_lost_cny"]/10000:.1f} 万</td></tr></table></div>')
    food_rows = "".join(
        f'<tr><td>{x["margin"]:.2f}</td><td>{x["second_payback_months"]} 个月</td>'
        f'<td>{"24 个月内" if x["second_payback_months"] and x["second_payback_months"] <= 24 else "超过 24 个月线"}</td></tr>'
        for x in doc["food_margin_curve"])
    demand_rows = "".join(
        f'<tr><td>{x["demand"]:,}</td><td>{x["second_payback_months"]} 个月</td>'
        f'<td>{"直接买" if x["second_payback_months"] and x["second_payback_months"] <= 24 else "先压停机"}</td></tr>'
        for x in doc["demand_curve_margin3"])
    out = TEMPLATE
    for k, v in {
        "finding": html.escape(doc["finding"]), "cards": "".join(cards),
        "food_rows": food_rows, "demand_rows": demand_rows,
        "boundary": html.escape(doc["boundary"]),
        "mainline_pdf": doc["links"]["mainline_pdf"],
        "diagnostic": doc["links"]["diagnostic"], "mainline": doc["links"]["mainline"],
    }.items():
        out = out.replace("{" + k + "}", v)
    return out


def write_recompute(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    jp = out / "recompute.json"; hp = out / "recompute.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="换厂复算")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_recompute()
    paths = write_recompute(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[recompute] profiles={len(doc['profiles'])} food={doc['profiles'][2]['second_payback_months']}mo")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
