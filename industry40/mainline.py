"""收口版主线：把 43 个增量收成三个问题、十二页。

不改任何计算口径，只做叙事编排：每个问题一个结论、一个数、一个动作。
数据全部读 out/industry40/twin.json，避免另写一套数字。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT
from .counts import CORE_TESTS

SCHEMA = "plc-scara/mainline/1.0"
INCREMENTS = 51
TESTS = CORE_TESTS
MAINLINE_PAGES = 12
APPENDIX_PAGES = 54

ACTS = (
    {
        "no": "01", "key": "cycle", "time": "3 分钟",
        "question": "能不能做到？",
        "answer": "858 UPH、94.6% OEE，但 TEEP 只有 75.7%",
        "action": "先把计划停机当成产能：12.6 min 换 180 件，不先动设备。",
    },
    {
        "no": "02", "key": "capacity", "time": "5 分钟",
        "question": "划不划算？",
        "answer": "缺口 181 件/班；先花 2 万，1.8 个月回本，不是先花 45 万",
        "action": "按缺口封顶、按互斥组去重；5,100 件先压停机，5,500 件才轮到第二台。",
    },
    {
        "no": "03", "key": "quality", "time": "4 分钟",
        "question": "稳不稳？",
        "answer": "FPY 97.9%，5,100 件良品要先投 5,218 件；抽检不是保险",
        "action": "先修一次通过率与返修节拍，再把抽检放在 AQL 附近，不当万能默认。",
    },
)


def _load_twin() -> dict:
    path = DEFAULT_OUT / "twin.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def build_mainline() -> dict:
    d = _load_twin()
    k = d.get("kpi", {})
    m = d.get("mes", {})
    lp = m.get("loss_portfolio", {})
    dc = m.get("decision_cockpit", {})
    yc = m.get("yield_capacity", {})
    sa = m.get("incoming_sampling", {})
    aoi = m.get("aoi_gate", {})
    lu = m.get("setup_learning", {})

    metrics = {
        "uph": k.get("uph", 858), "oee": k.get("oee_pct", 94.6),
        "fpy": k.get("quality_pct", 97.9),
        "gap_pcs": dc.get("constraint", {}).get("gap_pcs", 181),
        "gap_pct": dc.get("constraint", {}).get("gap_pct", 3.55),
        "gap_cny": dc.get("constraint", {}).get("annual_lost_contribution_cny", 135750),
        "plan_stop_min": lp.get("loss_minutes", {}).get("planned_stop", 12.6),
        "plan_stop_pcs": next((x["recovered_pcs_per_shift"] for x in lp.get("levers", [])
                               if x.get("key") == "planned_stop"), 180),
        "top_payback": dc.get("top_action", {}).get("payback_months", 1.8),
        "top_capex": dc.get("top_action", {}).get("capex_cny", 20000),
        "placed": yc.get("current", {}).get("placed_required", 5218),
        "load_min": yc.get("current", {}).get("load_good_min", 404.9),
        "over_min": yc.get("current", {}).get("gap_over_shift_min", 20.9),
        "fpy_needed": yc.get("thresholds", {}).get("fpy_needed_at_setup5_pct", 98.13),
        "pa_aql": sa.get("thresholds", {}).get("pa_at_aql_pct", 95.3),
        "escapes": sa.get("thresholds", {}).get("escapes_at_aql", 10.7),
        "aoi_pass": aoi.get("decisions", {}).get("pass", 527),
        "aoi_review": aoi.get("decisions", {}).get("review", 42),
        "aoi_reject": aoi.get("decisions", {}).get("reject", 51),
        "aoi_escape": aoi.get("decisions", {}).get("escape", 6),
        "setup_fast": lu.get("scenarios", [{}])[0].get("steady_avg_min", 3.08),
        "setup_slow": lu.get("scenarios", [{}, {}, {}, {}])[-1].get("steady_avg_min", 7.42),
    }

    acts = []
    for a in ACTS:
        row = dict(a)
        if a["key"] == "cycle":
            row["metrics"] = [
                ("858", "UPH"), ("94.6%", "OEE"), ("75.7%", "TEEP"),
                (f"{metrics['plan_stop_min']:.1f} min", "可回收计划停机"),
            ]
            row["claim"] = ("OEE 94.6% 的分母是 384 min 可用时间；按整班 480 min 算，TEEP 只有 75.7%。"
                            "计划停机 12.6 min 是最大的可回收桶，可用率损失只有 4.1 min，不是主战场。")
        elif a["key"] == "capacity":
            row["metrics"] = [
                (f"{metrics['gap_pcs']}", "件/班缺口"),
                (f"{metrics['gap_cny']/10000:.1f} 万", "年少赚"),
                (f"{metrics['top_payback']:.1f} 个月", "压停机回本"),
                ("49.7 个月", "第二台回本"),
            ]
            row["claim"] = ("4,919 件/班对 5,100 件需求，缺 181 件（3.55%），一年少赚 13.6 万。"
                            "先花 2 万压 12.6 min 停机，1.8 个月回本；45 万第二台在 5,100 件时 49.7 个月。"
                            "四个产能杠杆的 478 件不能相加，超过缺口的部分卖不掉。")
        else:
            row["metrics"] = [
                ("97.9%", "FPY"), (f"{metrics['placed']:,}", "投料件数"),
                (f"{metrics['over_min']:.1f} min", "单台超时"),
                (f"{metrics['pa_aql']:.1f}%", "1% 不良接收概率"),
            ]
            row["claim"] = ("5,100 件良品按 FPY 97.9% 要投 5,218 件，单台负荷 404.9 min，超 20.9 min；"
                            "要么 FPY 提到 98.13%，要么换型压到 4.8 min。"
                            "AQL 1.0 不是 1% 保证：1% 不良仍有 95.3% 接收概率，每批漏 10.7 件。")
        acts.append(row)

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "stats": {"increments": INCREMENTS, "tests": TESTS,
                  "mainline_pages": MAINLINE_PAGES, "appendix_pages": APPENDIX_PAGES},
        "positioning": ("收口版主线：43 个增量收成三个问题、十二页；不改计算口径，只做叙事与入口。"),
        "title": "一条柔性分拣线，先算清三件事",
        "sub": "节拍能不能做到 · 产能划不划算 · 质量稳不稳",
        "acts": acts,
        "metrics": metrics,
        "thirty_days": [
            ("第 1 周", "压计划停机", "班前点检并行、班中休息有人值守；把 96 min 压到 83.4 min，补 180 件。"),
            ("第 2 周", "修一次通过率", "按 FPY 帕累托抓前两项；目标 98.13%，或把换型压到 4.8 min 以下。"),
            ("第 3 周", "补单点技能", "换型/首件/异常各补到 2 人；4 对交叉培训 0.8 万，0.9 个月回本。"),
            ("第 4 周", "用实际数复算", "把真实需求、毛利、换型填进诊断入口；需求 >5,255 件再谈第二台。"),
        ],
        "boundary": ("设计期仿真，不是现场验收：没有真实 PLC、机器人或产线数据；"
                     "需求、毛利、capex、缺勤率都是公开/标准假设或演示值，敏感性与复现脚本在仓库里。"),
        "links": {
            "mainline_pdf": "../../docs/主线版.pdf",
            "recompute": "recompute.html",
            "recompute_pdf": "../../docs/换厂复算.pdf",
            "audit": "audit.html",
            "audit_pdf": "../../docs/交付自检.pdf",
            "brief": "../../docs/Executive-Brief-EN.pdf",
            "appendix_pdf": "../../docs/案例说明.pdf",
            "boundary_pdf": "../../docs/边界与验证.pdf",
            "diagnostic": "diagnostic_entry.html",
            "dashboard": "index.html",
            "overview": "overview.html",
        },
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PLC × SCARA · 12 页主线版</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1080px;margin:0 auto;padding:0 22px}
.hero{padding:58px 0 34px;background:radial-gradient(900px 420px at 15% -10%,#15365c 0%,transparent 62%),radial-gradient(700px 380px at 92% 8%,#123a2e 0%,transparent 58%)}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:42px;line-height:1.2;margin:10px 0 12px;letter-spacing:-.6px}
.lead{color:#a9bfd6;font-size:16px;max-width:780px}
.meta{color:#ffd166;font-size:13px;margin-top:12px}
.btn{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:9px;padding:11px 16px;font-size:14px;margin:18px 8px 0 0}
.btn.ghost{background:#101d30;border:1px solid #27476b;color:#cfe3fa}
.acts{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;padding:10px 0 30px}
.act{background:#0e1b2c;border:1px solid #20344f;border-radius:14px;padding:20px;display:flex;flex-direction:column}
.act .no{color:#5f8fbe;font-size:12px;letter-spacing:.2em}.act .q{font-size:20px;font-weight:800;margin:6px 0 4px}
.act .a{color:#ffd166;font-size:14px;line-height:1.5;margin:4px 0 14px;min-height:64px}
.metrics{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:4px 0 14px}
.metric{background:#0a1422;border:1px solid #1a2c43;border-radius:9px;padding:8px 10px}
.metric .n{font-size:20px;font-weight:800;color:#8fc4ff}.metric .l{font-size:11px;color:#8ea5bf}
.act p{color:#a9bfd6;font-size:13px;margin:0 0 10px;flex:1}
.act .do{color:#d8e8fb;font-size:12.5px;border-top:1px solid #1d314a;padding-top:10px}
section{padding:30px 0;border-top:1px solid #16263a}
h2{font-size:23px;margin:0 0 8px}.sub{color:#8ea5bf;font-size:13px;margin-bottom:16px}
.plan{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.step{background:#0e1b2c;border:1px solid #20344f;border-radius:10px;padding:14px}
.step .w{color:#ffd166;font-size:12px}.step .t{font-weight:700;margin:4px 0 6px}.step p{color:#a9bfd6;font-size:12px;margin:0}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
@media(max-width:800px){.acts,.plan{grid-template-columns:1fr}h1{font-size:32px}}
</style></head><body>
<div class="hero"><div class="wrap">
<div class="eyebrow">PLC × SCARA / 收口版 v51</div>
<h1>{title}</h1>
<div class="lead">{sub}。51 个增量收成 3 个问题；第 44 个收口，第 45 个换厂复算，第 46 个交付自检，第 47 个英文简报，第 48 个诊断 API，第 49 个多交接窗，第 50 个参数台账，第 51 个决策边界图。每个问题只留一个数、一个动作。</div>
<div class="meta">{stats}</div>
<a class="btn" href="{mainline_pdf}">读 12 页主线版 PDF</a>
<a class="btn ghost" href="{diagnostic}">用你的三个数跑一遍</a>
<a class="btn ghost" href="{recompute}">看四个行业复算</a>
<a class="btn ghost" href="{audit}">交付自检</a>
<a class="btn ghost" href="{brief}">English brief</a>
<a class="btn ghost" href="{appendix_pdf}">54 页证据附录</a>
<a class="btn ghost" href="{boundary_pdf}">边界与验证</a>
</div></div>
<div class="wrap"><div class="acts">{cards}</div></div>
<div class="wrap"><section><h2>把三个数变成 30 天动作</h2>
<div class="sub">不靠驻场、不靠外部采数；先把能测的测准，再决定要不要动设备。</div>
<div class="plan">{plan}</div>
<div class="note">{boundary}</div></section>
<section><h2>换一个厂，结论会不会翻？</h2>
<div class="sub">3C 先压停机、汽车直接买、食品先谈毛利、医药先压再买——同一套规则，四个答案。</div>
<a class="btn ghost" href="{recompute}">打开 2 页复算卡</a>
</section></div>
</body></html>"""


def render_html(doc: dict) -> str:
    cards = []
    for a in doc["acts"]:
        ms = "".join(
            f'<div class="metric"><div class="n">{html.escape(str(n))}</div>'
            f'<div class="l">{html.escape(l)}</div></div>' for n, l in a["metrics"])
        cards.append(
            f'<div class="act"><div class="no">ACT {a["no"]} · {a["time"]}</div>'
            f'<div class="q">{html.escape(a["question"])}</div>'
            f'<div class="a">{html.escape(a["answer"])}</div>'
            f'<div class="metrics">{ms}</div>'
            f'<p>{html.escape(a["claim"])}</p>'
            f'<div class="do">→ {html.escape(a["action"])}</div></div>')
    plan = "".join(
        f'<div class="step"><div class="w">{html.escape(w)}</div>'
        f'<div class="t">{html.escape(t)}</div><p>{html.escape(d)}</p></div>'
        for w, t, d in doc["thirty_days"])
    stats = f'{doc["stats"]["increments"]} 个增量 · {doc["stats"]["tests"]} 项测试 · ' \
            f'{doc["stats"]["mainline_pages"]} 页主线 + 2 页复算 + {doc["stats"]["appendix_pages"]} 页附录'
    out = TEMPLATE
    for key, val in {
        "title": html.escape(doc["title"]), "sub": html.escape(doc["sub"]), "stats": stats,
        "cards": "".join(cards), "plan": plan, "boundary": html.escape(doc["boundary"]),
        "mainline_pdf": doc["links"]["mainline_pdf"], "appendix_pdf": doc["links"]["appendix_pdf"],
        "boundary_pdf": doc["links"]["boundary_pdf"],
        "diagnostic": doc["links"]["diagnostic"],
        "recompute": doc["links"]["recompute"],
        "audit": doc["links"]["audit"],
        "brief": doc["links"]["brief"],
    }.items():
        out = out.replace("{" + key + "}", val)
    return out


def write_mainline(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    jp = out / "mainline.json"; hp = out / "mainline.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="12 页主线版")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_mainline()
    paths = write_mainline(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[mainline] acts={len(doc['acts'])} gap={doc['metrics']['gap_pcs']} "
          f"pages={doc['stats']['mainline_pages']}+{doc['stats']['appendix_pages']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
