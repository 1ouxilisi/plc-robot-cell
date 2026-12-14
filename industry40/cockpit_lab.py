"""交互版总控台：改需求、毛利、换型时间，实时重排 8 个杠杆。

上一版总控台给的是一张固定结论表；本模块把同一套口径参数化：
需求 4,500–7,000 件/班、毛利 1–6 元/件、换型 5–15 min，
输出“只改一件事”怎么变、第二台什么时候才划算。

页面是自包含 HTML，滑块在前端重算，不依赖后端；Python 侧同时给出
7×6 的决策网格与三个阈值，供报告和 API 引用。
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/cockpit-lab/1.0"
CAPACITY_PCS = 4919          # 换型 10 min 时的单班净产能
SETUP_REF_MIN = 10.0         # 基准换型时间
SHIFT_MIN = 480.0            # 单班可用时间
DAYS_PER_YEAR = 250
PLAN_CAPEX_CNY = 20000.0
SECOND_CAPEX_CNY = 450000.0
SECOND_MAINT_CNY = 27000.0
LOSS_PCS = [("plan", 180), ("performance", 128), ("quality", 111), ("availability", 59)]
DEMANDS = [4500, 4919, 5100, 5255, 5500, 6000, 6500]
MARGINS = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x, n: int = 1):
    return None if x is None else round(float(x), n)


def _payback(capex: float, annual: float | None):
    if annual is None or annual <= 0:
        return None
    return _r(capex / annual * 12.0, 1)


def capacity_pcs(setup_min: float) -> float:
    """换型时间直接吃产能：以 10 min / 4919 件为基准线性折算。"""
    setup = max(0.0, float(setup_min))
    cap = CAPACITY_PCS * (SHIFT_MIN - setup) / (SHIFT_MIN - SETUP_REF_MIN)
    return max(cap, CAPACITY_PCS * 0.3)


def evaluate(demand: float = 5100, margin: float = 3.0, setup_min: float = 10.0) -> dict:
    """按需求/毛利/换型时间重算杠杆。默认值与 decision_cockpit 完全一致。"""
    demand = float(demand)
    margin = float(margin)
    setup_min = float(setup_min)
    cap = capacity_pcs(setup_min)
    gap = demand - cap

    levers = []

    def add(key, label, tier, gain, unit, annual, capex, payback, note):
        levers.append({
            "key": key, "label": label, "tier": tier,
            "gain_value": _r(gain, 0) if gain is not None else None,
            "gain_unit": unit,
            "annual_gain_cny": _r(annual, 0) if annual is not None else None,
            "capex_cny": capex,
            "payback_months": payback,
            "note": note,
        })

    for key, loss_cap in LOSS_PCS:
        # 独立口径：每条都按“缺口 vs 自身可补上限”算，互不扣减；表格下方声明不可相加。
        take = min(max(gap, 0.0), float(loss_cap))
        annual = take * margin * DAYS_PER_YEAR if take > 0 else 0.0
        if key == "plan":
            pay = _payback(PLAN_CAPEX_CNY, annual)
            tier = "now" if pay is not None and pay <= 6 else ("this_year" if pay is not None else "watch")
            note = f"补 {take:.0f}/{gap:.0f}，差 {max(gap - loss_cap, 0):.0f} 件" if gap > 0 else "产能已够，无增量"
            add("plan_stop", "压计划停机 12.6 min", tier, take, "pcs_per_shift",
                annual, PLAN_CAPEX_CNY, pay, note)
        else:
            label = {"performance": "回收性能损失 8.9 min",
                     "quality": "回收质量损失 7.8 min",
                     "availability": "回收可用率损失 4.1 min"}[key]
            tier = "this_year" if take > 0 else "watch"
            note = "独立口径、缺口封顶；四条不可相加" if take > 0 else "无产能缺口，边际为 0"
            add(key, label, tier, take, "pcs_per_shift", annual, None, None, note)

    second_gain = min(max(gap, 0.0), float(cap))
    second_net = second_gain * margin * DAYS_PER_YEAR - SECOND_MAINT_CNY if second_gain > 0 else 0.0
    second_pay = _payback(SECOND_CAPEX_CNY, second_net)
    if second_pay is not None and second_pay <= 6:
        second_tier = "now"
    elif second_pay is not None and second_pay <= 24:
        second_tier = "this_year"
    else:
        second_tier = "watch"
    add("second_machine", "买第二台（45 万）", second_tier, second_gain, "pcs_per_shift",
        second_net, SECOND_CAPEX_CNY, second_pay,
        f"补 {second_gain:.0f} 件/班，扣维护 {SECOND_MAINT_CNY/10000:.1f} 万/年")

    add("release_pull", "逐单开工投放（pull）", "now", None, "wip_pcs",
        4048.0, 0.0, 0.0, "不解决产能缺口；零投入，价值在质量围堵")
    setup_lot = int(round(14.3 * setup_min))
    add("setup_5min", f"换型 {setup_min:.0f} min", "watch", setup_lot, "min_lot_pcs",
        None, None, None,
        f"最小批量门槛约 {setup_lot} 件；换型每多 10 min 少约 "
        f"{CAPACITY_PCS * 10 / (SHIFT_MIN - SETUP_REF_MIN):.0f} 件/班（P01，近似）")
    add("data_freshness", "看板 5 s 新鲜度", "enabler", 72, "stale_pcs",
        None, None, None, "只做监督/追溯，不做急停/质量门")

    order = {"now": 0, "this_year": 1, "watch": 2, "enabler": 3}
    levers.sort(key=lambda x: (
        order[x["tier"]],
        0 if x["key"] in ("plan_stop", "second_machine") else 1,
        x["payback_months"] if x["payback_months"] is not None else 999,
        -(x["annual_gain_cny"] or 0),
    ))
    for i, x in enumerate(levers, 1):
        x["rank"] = i

    by_key = {x["key"]: x for x in levers}
    plan, second = by_key["plan_stop"], by_key["second_machine"]

    if gap <= 0:
        top = by_key["release_pull"]
        verdict = "产能够，先做释放与质量围堵，不买设备"
        top_reason = "缺口为 0；零投入的释放策略优先"
    elif gap <= sum(c for _, c in LOSS_PCS):
        top = plan
        verdict = f"先压停机：{plan['payback_months']} 个月，缺口剩 {max(gap - 180, 0):.0f} 件"
        top_reason = "缺口在四条损失的可补范围内，先做投入最小的压停机"
    elif second["payback_months"] is not None and second["payback_months"] <= 24:
        top = second
        verdict = f"缺口 {gap:.0f} 件超出损失可补范围，第二台 {second['payback_months']} 个月"
        top_reason = "四档损失全叠也补不上，第二台进入 24 个月线"
    else:
        top = plan
        verdict = f"缺口 {gap:.0f} 件且第二台回收 {second['payback_months'] or '—'} 个月，先压停机止损"
        top_reason = "第二台不划算，先把零成本/低成本的产能释放做掉"

    second_24m_margin = None
    if gap > 0:
        second_24m_margin = _r((SECOND_CAPEX_CNY / 2.0 + SECOND_MAINT_CNY) / (gap * DAYS_PER_YEAR), 2)
    plan_12m_margin = None
    if gap > 0:
        plan_12m_margin = _r(PLAN_CAPEX_CNY / (min(180.0, gap) * DAYS_PER_YEAR), 2)
    demand_at_margin3 = cap + int(
        -(-(SECOND_CAPEX_CNY / 2.0 + SECOND_MAINT_CNY) // (3.0 * DAYS_PER_YEAR)))

    return {
        "schema": SCHEMA,
        "inputs": {"demand_pcs_per_shift": demand, "margin_cny_per_pc": margin,
                   "setup_min": setup_min, "capacity_pcs_per_shift": round(cap, 1),
                   "setup_ref_min": SETUP_REF_MIN, "shift_min": SHIFT_MIN,
                   "days_per_year": DAYS_PER_YEAR},
        "constraint": {
            "capacity_pcs_per_shift": _r(cap, 1),
            "setup_min": _r(setup_min, 1),
            "gap_pcs": _r(gap, 0),
            "gap_pct": _r(gap / demand * 100.0, 2) if demand else 0.0,
            "annual_lost_contribution_cny": _r(max(gap, 0.0) * margin * DAYS_PER_YEAR, 0),
            "statement": (f"{cap:,.0f} 件/班对 {demand:,.0f} 件需求，"
                          f"缺 {max(gap, 0):.0f} 件；按 {margin:.1f} 元/件、{DAYS_PER_YEAR} 天/年，"
                          f"一年 {'少赚' if gap > 0 else '无损失'} "
                          f"{abs(max(gap, 0.0) * margin * DAYS_PER_YEAR)/10000:.1f} 万。"),
        },
        "levers": levers,
        "top_action": {
            "key": top["key"], "label": top["label"], "payback_months": top["payback_months"],
            "annual_gain_cny": top["annual_gain_cny"], "capex_cny": top["capex_cny"],
            "residual_gap_pcs": _r(max(gap - 180, 0), 0) if top["key"] == "plan_stop" else 0,
            "reason": top_reason,
        },
        "verdict": verdict,
        "thresholds": {
            "second_24m_margin_cny": second_24m_margin,
            "plan_12m_margin_cny": plan_12m_margin,
            "demand_at_margin3_pcs": demand_at_margin3,
            "note": "第二台 24 个月线对应毛利；压停机 12 个月线对应毛利；margin3 下第二台进 24 个月的需求拐点。",
        },
    }


def build_grid() -> list[dict]:
    grid = []
    for d in DEMANDS:
        for m in MARGINS:
            e = evaluate(d, m)
            grid.append({
                "demand": d, "margin": m, "gap": e["constraint"]["gap_pcs"],
                "top": e["top_action"]["key"], "top_label": e["top_action"]["label"],
                "payback_months": e["top_action"]["payback_months"],
            })
    return grid


def build_cockpit_lab() -> dict:
    base = evaluate()
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "positioning": (
            "交互版总控台：需求/毛利/换型三个参数驱动同一套杠杆口径，输出‘只改一件事’与阈值；"
            "页面自包含、前端重算，不是排产器或财务模型。"
        ),
        "base": base,
        "grid": build_grid(),
        "thresholds": base["thresholds"],
        "finding": (
            f"5,100 件/班、3 元/件时先压停机（{base['top_action']['payback_months']} 个月）；"
            f"第二台要 24 个月回本，毛利需 ≥ {base['thresholds']['second_24m_margin_cny']} 元/件，"
            f"或需求 ≥ {base['thresholds']['demand_at_margin3_pcs']:,} 件/班。"
            "毛利低于 0.44 元/件时，连 2 万的压停机都不值得做。"
        ),
        "boundaries": [
            "容量按换型折算（10 min 基准 4,919 件/班，480 min/班线性扣减）；换真实产线要重跑容量模型。",
            "第二台增量按缺口封顶，年净扣 2.7 万维护；不含税/折旧/融资/ramp-up。",
            "毛利 1–6 元/件是演示区间，不是报价；需求 4,500–7,000 件/班是单班口径。",
            "交互页的 JS 与 Python 共用同一组公式，但只做量级判断，不替代正式报价与投资评审。",
        ],
    }


LAB_TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>总控台实验室 · PLC × SCARA</title>
<style>
body{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1060px;margin:0 auto;padding:28px 20px 40px}
h1{font-size:25px;margin:0 0 4px} h2{font-size:16px;margin:24px 0 10px;color:#9fd0ff}
.sub,.note{color:#8ea5bf;font-size:12px}
.controls{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;background:#111d31;border:1px solid #20344f;border-radius:10px;padding:16px;margin:18px 0}
.ctl label{display:block;color:#8ea5bf;font-size:11px;letter-spacing:.1em;margin-bottom:6px}
.ctl .val{font-size:20px;font-weight:700;color:#ffd166}
input[type=range]{width:100%;accent-color:#4da3ff}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:14px 0}
.card{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}
.k{color:#8ea5bf;font-size:11px;letter-spacing:.12em}.v{font-size:21px;font-weight:700;margin:4px 0}.s{color:#8ea5bf;font-size:12px}
table{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:10px 0}
th,td{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}
th{background:#132139;color:#9fd0ff}tr:last-child td{border-bottom:0}
.verdict{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:14px 0;font-size:14px}
.tag{display:inline-block;padding:1px 7px;border-radius:8px;font-size:11px}
.now{background:#123a2a;color:#5ee0a0}.this_year{background:#3a3112;color:#ffd166}.watch{background:#2a2f3a;color:#9fb3cc}.enabler{background:#1c2a44;color:#8fc4ff}
</style></head><body><div class="wrap">
<h1>总控台实验室：改三个数，看先改哪件事</h1>
<div class="sub">需求 / 毛利 / 换型时间 → 实时重排 8 个杠杆 · 与 Python 同口径</div>
<div class="controls">
<div class="ctl"><label>需求（件/班）</label><div class="val" id="vDemand">5,100</div><input id="demand" type="range" min="4500" max="7000" step="5" value="5100"></div>
<div class="ctl"><label>毛利（元/件）</label><div class="val" id="vMargin">3.0</div><input id="margin" type="range" min="1" max="6" step="0.5" value="3"></div>
<div class="ctl"><label>换型（min）</label><div class="val" id="vSetup">10</div><input id="setup" type="range" min="5" max="15" step="1" value="10"></div>
</div>
<div class="cards">
<div class="card"><div class="k">产能缺口</div><div class="v" id="cGap">181 件/班</div><div class="s" id="cGapSub">4,919 对 5,100</div></div>
<div class="card"><div class="k">年损失贡献</div><div class="v" id="cLoss">13.6 万</div><div class="s" id="cLossSub">3.0 元/件、250 天/年</div></div>
<div class="card"><div class="k">第一动作</div><div class="v" id="cTop">1.8 个月</div><div class="s" id="cTopSub">压计划停机 12.6 min</div></div>
</div>
<div class="verdict" id="verdict"></div>
<table><thead><tr><th>#</th><th>杠杆</th><th>档位</th><th>增量</th><th>年收益</th><th>投入</th><th>回收月</th></tr></thead><tbody id="rows"></tbody></table>
<h2>三个阈值</h2>
<table><thead><tr><th>阈值</th><th>当前值</th><th>怎么用</th></tr></thead><tbody id="thresholds"></tbody></table>
<p class="note" id="note"></p>
</div>
<script>
const BASE = __DATA__;
const CAP10 = BASE.capacity, SHIFT = 480, SETUP_REF = 10, DAYS = BASE.days, PLAN_CAPEX = BASE.plan_capex,
      SECOND_CAPEX = BASE.second_capex, SECOND_MAINT = BASE.second_maint;
const TIER_CN = {now:"立即", this_year:"本年度", watch:"观察", enabler:"使能"};
const UNIT_CN = {pcs_per_shift:"件/班", wip_pcs:"件", min_lot_pcs:"件", stale_pcs:"件"};
const fmtW = v => v === null || v === undefined ? "—" : (Math.abs(v) >= 10000 ? (v/10000).toFixed(1) + " 万" : v.toFixed(0));
const fmtM = v => v === null || v === undefined ? "—" : v.toFixed(1);
function payback(capex, annual){ return (!annual || annual <= 0) ? null : +(capex/annual*12).toFixed(1); }
function evaluate(demand, margin, setup){
  const CAP = Math.max(CAP10*(SHIFT-setup)/(SHIFT-SETUP_REF), CAP10*0.3);
  let gap = demand - CAP, levers = [];
  const push = (key,label,tier,gain,unit,annual,capex,pay,note) => levers.push({key,label,tier,gain,unit,annual,capex,pay,note});
  const loss = [["plan_stop","压计划停机 12.6 min",180,PLAN_CAPEX,true],
                ["performance","回收性能损失 8.9 min",128,null,false],
                ["quality","回收质量损失 7.8 min",111,null,false],
                ["availability","回收可用率损失 4.1 min",59,null,false]];
  loss.forEach(([key,label,cap,capex,isPlan]) => {
    const take = Math.min(Math.max(gap,0), cap);
    const annual = take > 0 ? take * margin * DAYS : 0;
    const pay = capex === null ? null : payback(capex, annual);
    let tier = isPlan ? (pay !== null && pay <= 6 ? "now" : (pay !== null ? "this_year" : "watch"))
                      : (take > 0 ? "this_year" : "watch");
    push(key,label,tier,take,"pcs_per_shift",annual,capex,pay,isPlan ? `补 ${take}/${Math.max(gap,0)} 件` : "独立口径、缺口封顶");
  });
  const sg = Math.min(Math.max(gap,0), CAP);
  const snet = sg > 0 ? sg * margin * DAYS - SECOND_MAINT : 0;
  const spay = payback(SECOND_CAPEX, snet);
  const stier = spay !== null && spay <= 6 ? "now" : (spay !== null && spay <= 24 ? "this_year" : "watch");
  push("second_machine","买第二台（45 万）",stier,sg,"pcs_per_shift",snet,SECOND_CAPEX,spay,`补 ${sg} 件/班`);
  push("release_pull","逐单开工投放（pull）","now",null,"wip_pcs",4048,0,0,"不解决产能缺口");
  const lot = Math.round(14.3*setup);
  push("setup_5min",`换型 ${setup} min`,"watch",lot,"min_lot_pcs",null,null,null,`门槛约 ${lot} 件`);
  push("data_freshness","看板 5 s 新鲜度","enabler",72,"stale_pcs",null,null,null,"只做监督/追溯");
  const order = {now:0,this_year:1,watch:2,enabler:3};
  levers.sort((a,b) => order[a.tier]-order[b.tier] ||
    ((a.key==="plan_stop"||a.key==="second_machine")?0:1)-((b.key==="plan_stop"||b.key==="second_machine")?0:1) ||
    (a.pay===null?999:a.pay)-(b.pay===null?999:b.pay) || (b.annual||0)-(a.annual||0));
  levers.forEach((x,i)=>x.rank=i+1);
  const by = Object.fromEntries(levers.map(x=>[x.key,x]));
  let top, verdict;
  if (gap <= 0) { top = by.release_pull; verdict = "产能够，先做释放与质量围堵，不买设备"; }
  else if (gap <= 478) { top = by.plan_stop; verdict = `先压停机：${fmtM(top.pay)} 个月，缺口剩 ${Math.max(gap-180,0)} 件`; }
  else if (by.second_machine.pay !== null && by.second_machine.pay <= 24) { top = by.second_machine; verdict = `缺口 ${gap} 件超出损失可补范围，第二台 ${fmtM(top.pay)} 个月`; }
  else { top = by.plan_stop; verdict = `缺口 ${gap} 件且第二台回收 ${fmtM(by.second_machine.pay)} 个月，先压停机止损`; }
  const s24 = gap > 0 ? +(((SECOND_CAPEX/2 + SECOND_MAINT)/(gap*DAYS)).toFixed(2)) : null;
  const p12 = gap > 0 ? +((PLAN_CAPEX/(Math.min(180,gap)*DAYS)).toFixed(2)) : null;
  const d3 = CAP + Math.ceil((SECOND_CAPEX/2 + SECOND_MAINT)/(3*DAYS));
  return {gap, levers, top, verdict, s24, p12, d3};
}
function render(){
  const demand = +document.getElementById("demand").value;
  const margin = +document.getElementById("margin").value;
  const setup = +document.getElementById("setup").value;
  const r = evaluate(demand, margin, setup);
  document.getElementById("vDemand").textContent = demand.toLocaleString();
  document.getElementById("vMargin").textContent = margin.toFixed(1);
  document.getElementById("vSetup").textContent = setup;
  document.getElementById("cGap").textContent = r.gap > 0 ? r.gap + " 件/班" : "0（产能够）";
  document.getElementById("cGapSub").textContent = "4,919 对 " + demand.toLocaleString();
  document.getElementById("cLoss").textContent = (Math.max(r.gap,0)*margin*DAYS/10000).toFixed(1) + " 万";
  document.getElementById("cLossSub").textContent = margin.toFixed(1) + " 元/件、250 天/年";
  document.getElementById("cTop").textContent = fmtM(r.top.pay) + " 个月";
  document.getElementById("cTopSub").textContent = r.top.label;
  document.getElementById("verdict").textContent = r.verdict;
  document.getElementById("rows").innerHTML = r.levers.map(x =>
    `<tr><td>${x.rank}</td><td>${x.label}</td><td><span class="tag ${x.tier}">${TIER_CN[x.tier]}</span></td>` +
    `<td>${x.gain === null ? "—" : x.gain + " " + (UNIT_CN[x.unit]||x.unit)}</td>` +
    `<td>${fmtW(x.annual)}</td><td>${fmtW(x.capex)}</td><td>${fmtM(x.pay)}</td></tr>`).join("");
  document.getElementById("thresholds").innerHTML =
    `<tr><td>第二台 24 个月线</td><td>${r.s24 === null ? "—" : r.s24 + " 元/件"}</td><td>毛利低于它，第二台 24 个月回不了本</td></tr>` +
    `<tr><td>压停机 12 个月线</td><td>${r.p12 === null ? "—" : r.p12 + " 元/件"}</td><td>毛利低于它，连 2 万的压停机都不值得</td></tr>` +
    `<tr><td>第二台需求拐点（3 元/件）</td><td>${r.d3.toLocaleString()} 件/班</td><td>需求低于它，先压停机不买第二台</td></tr>`;
  document.getElementById("note").textContent = "默认 5,100 件/班、3 元/件、10 min 换型与 Python 总控台同口径；四条产能杠杆按缺口封顶、不可相加；换型按 10 min / 4,919 件基准线性折算产能（480 min/班）。";
}
document.querySelectorAll("input[type=range]").forEach(el=>el.addEventListener("input", render));
render();
</script></body></html>"""


def render_lab_html(doc: dict) -> str:
    data = {
        "capacity": doc.get("capacity", CAPACITY_PCS),
        "days": DAYS_PER_YEAR,
        "plan_capex": PLAN_CAPEX_CNY,
        "second_capex": SECOND_CAPEX_CNY,
        "second_maint": SECOND_MAINT_CNY,
    }
    return LAB_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))


def write_cockpit_lab(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                      stem: str = "cockpit_lab") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["demand", "margin", "gap", "top", "top_label", "payback_months"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["grid"]:
            w.writerow({k: x.get(k) for k in fields})
    html_path.write_text(render_lab_html(doc), encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="交互版总控台")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_cockpit_lab()
    paths = write_cockpit_lab(doc, Path(args.out) if args.out else DEFAULT_OUT)
    b = doc["base"]
    print(f"[cockpit-lab] gap={b['constraint']['gap_pcs']}  "
          f"top={b['top_action']['key']}  payback={b['top_action']['payback_months']}  "
          f"grid={len(doc['grid'])}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
