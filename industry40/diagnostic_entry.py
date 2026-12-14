"""远程诊断入口：填三个数，30 秒得到“先改哪件事”。

cockpit_lab 是内部实验台（全表 + 滑块）；本模块做对外版：
行业预设、诊断卡、风险清单、30 天动作、可分享链接、可打印成 PDF。
口径仍复用 cockpit_lab.evaluate，保证与总控台一致。
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .cockpit_lab import (DAYS_PER_YEAR, SECOND_CAPEX_CNY, SECOND_MAINT_CNY, evaluate)
from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/diagnostic-entry/1.0"

PRESETS = [
    {"key": "3c", "label": "3C 装配", "demand": 5100, "margin": 3.0, "setup": 10,
     "note": "多品种小批量，3 元/件"},
    {"key": "auto", "label": "汽车零部件", "demand": 6000, "margin": 4.5, "setup": 12,
     "note": "大批量、换型偏长"},
    {"key": "food", "label": "食品包装", "demand": 5500, "margin": 2.0, "setup": 8,
     "note": "薄毛利、快换型"},
    {"key": "pharma", "label": "医药包装", "demand": 5255, "margin": 5.5, "setup": 15,
     "note": "高毛利、强追溯"},
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def diagnose(demand: float = 5100, margin: float = 3.0, setup: float = 10) -> dict:
    e = evaluate(demand, margin, setup)
    gap = e["constraint"]["gap_pcs"]
    th = e["thresholds"]
    top = e["top_action"]
    risks = []
    actions = []

    if gap <= 0:
        headline = "产能够，先做释放与质量围堵，别买设备"
        risks.append({"level": "info", "text": "需求低于 4,919 件/班，产能不是约束；买设备只会增加折旧。"})
        risks.append({"level": "warn", "text": "关注换型与小单经济性：换型越长，最小批量门槛越高。"})
        actions = [
            "把投放策略从一次 4 单改为逐单开工，设 WIP 上限。",
            "用一次真实质量事件复盘：要围堵多少件、追多久。",
            "小单先过最小批量门槛，再谈接不接。",
        ]
    elif margin < (th["plan_12m_margin_cny"] or 0):
        headline = "毛利太薄，连 2 万的压停机都不划算"
        risks.append({"level": "high",
                      "text": f"毛利 {margin:.1f} 元/件低于压停机 12 个月线 {th['plan_12m_margin_cny']} 元/件。"})
        risks.append({"level": "warn", "text": "先谈价、降材料/返修成本，或换更高毛利的产品组合。"})
        actions = [
            "算清单件毛利：材料 + 人工 + 返修/报废 + 物流。",
            "挑一个高毛利产品做小批试产，验证组合能否改善。",
            "暂缓设备与自动化投入，先守住现金。",
        ]
    elif gap > 478 and top["key"] == "second_machine":
        headline = f"缺口 {gap:.0f} 件超出损失可补范围，第二台 {top['payback_months']} 个月"
        risks.append({"level": "warn",
                      "text": "四档损失全叠 478 件也补不上缺口；第二台是主选项，但要先确认订单可持续。"})
        fallback_net = 181.0 * margin * DAYS_PER_YEAR - SECOND_MAINT_CNY
        fallback_pay = SECOND_CAPEX_CNY / fallback_net * 12.0 if fallback_net > 0 else None
        fallback_txt = f"{fallback_pay:.1f} 个月" if fallback_pay else "回不了本"
        risks.append({"level": "high",
                      "text": f"45 万 capex 不是小数；需求掉回 5,100，回收期会拉到 {fallback_txt}。"})
        actions = [
            "锁定未来 3 个月订单，确认缺口不是临时波动。",
            "拿第二台报价、维护合同与占地/电/气条件。",
            f"按 {th['second_24m_margin_cny']} 元/件毛利线复核；低于它先别买。",
        ]
    elif gap > 478:
        headline = f"缺口 {gap:.0f} 件，第二台也不划算，先压停机止损"
        risks.append({"level": "high",
                      "text": f"第二台回收 {top['payback_months'] or '—'} 个月，超过 24 个月线。"})
        risks.append({"level": "warn", "text": "缺口靠加班/外协/多班更现实，或重谈交期与产品组合。"})
        actions = [
            "先压 12.6 min 计划停机，把能拿的 180 件拿到。",
            "评估加班/外协的単件成本，与第二台折旧对比。",
            "和客户重谈交期或批量，别用设备补临时缺口。",
        ]
    else:
        headline = f"先压停机：{top['payback_months']} 个月，缺口剩 {max(gap - 180, 0):.0f} 件"
        risks.append({"level": "warn",
                      "text": f"压停机补 180 件，仍差 {max(gap - 180, 0):.0f} 件；用性能/质量微调补，不再上设备。"})
        risks.append({"level": "info", "text": "四条产能杠杆不可相加；缺口填上后，再抠损失只对冲波动。"})
        actions = [
            "拆 12.6 min 计划停机：点检、休息、换型各占多少。",
            "做班前点检并行与班中休息值守，两周后复测班产。",
            "同步把投放改为逐单，降质量隔离半径。",
        ]

    if setup >= 12:
        risks.append({"level": "info",
                      "text": f"换型 {setup:.0f} min 偏长，最小批量门槛约 {round(14.3*setup)} 件；小单先过门槛。"})

    return {
        "inputs": {"demand": demand, "margin": margin, "setup": setup},
        "headline": headline,
        "verdict": e["verdict"],
        "gap_pcs": gap,
        "annual_lost_contribution_cny": e["constraint"]["annual_lost_contribution_cny"],
        "top_action": top,
        "thresholds": th,
        "risks": risks,
        "next_30d": actions,
        "share_query": f"d={demand:g}&m={margin:g}&s={setup:g}",
    }


def build_diagnostic_entry() -> dict:
    base = diagnose()
    presets = []
    for p in PRESETS:
        r = diagnose(p["demand"], p["margin"], p["setup"])
        presets.append({**p,
                        "gap_pcs": r["gap_pcs"],
                        "top": r["top_action"]["key"],
                        "top_label": r["top_action"]["label"],
                        "payback_months": r["top_action"]["payback_months"]})
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "positioning": (
            "对外诊断入口：填需求/毛利/换型，给出先改哪件事、风险与 30 天动作；"
            "可分享链接、可打印成 PDF，不替代正式诊断与报价。"
        ),
        "presets": presets,
        "base": base,
        "finding": (
            "同一套口径，换三个数就换结论：5,100 件先压停机 1.8 个月；"
            "5,500 件轮到第二台 13.2 个月；毛利低于 0.44 元/件时，连 2 万都不该花。"
        ),
        "boundaries": [
            "行业预设是演示值，不是行业基准；真实诊断要替换成客户自己的需求、毛利与换型时间。",
            "容量按换型折算（10 min 基准 4,919 件/班）、单班 250 天；多班、加班、外协不在模型内。",
            "第二台回收期不含税/折旧/融资/ramp-up；45 万是演示 capex。",
            "诊断卡只做量级判断与行动排序，不替代现场调研、正式报价与投资评审。",
        ],
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>柔性分拣线 · 30 秒诊断</title>
<style>
body{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:940px;margin:0 auto;padding:30px 20px 44px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 10px;color:#9fd0ff}
.sub,.note{color:#8ea5bf;font-size:12px}
.presets{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 10px}
.chip{background:#132139;border:1px solid #24405f;color:#bcd6f2;border-radius:16px;padding:6px 12px;font-size:12px;cursor:pointer}
.chip:hover{border-color:#4da3ff}.chip.on{background:#123a2a;border-color:#2f7a55;color:#7ef0b4}
.inputs{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px;margin:10px 0 16px}
.field label{display:block;color:#8ea5bf;font-size:11px;letter-spacing:.1em;margin-bottom:5px}
.field input{width:100%;box-sizing:border-box;background:#0b1524;border:1px solid #24405f;color:#ffd166;font-size:19px;font-weight:700;border-radius:7px;padding:7px 9px}
.diag{background:linear-gradient(135deg,#12233a,#101a2b);border:1px solid #2b4d70;border-radius:12px;padding:20px 22px;margin:14px 0}
.diag .big{font-size:25px;font-weight:800;line-height:1.35;margin:2px 0 12px}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.metric{background:#0d1828;border:1px solid #20344f;border-radius:8px;padding:10px 12px}
.metric .k{color:#8ea5bf;font-size:11px}.metric .v{font-size:19px;font-weight:700;margin-top:2px}
.actions{display:flex;gap:10px;margin:14px 0}
.btn{background:#1d4ed8;color:#fff;border:0;border-radius:8px;padding:9px 14px;font-size:13px;cursor:pointer}
.btn.ghost{background:#132139;border:1px solid #24405f;color:#bcd6f2}
ul.risk{margin:6px 0 0 18px;padding:0}ul.risk li{margin:6px 0;font-size:13px}
.high{color:#ff8a8a}.warn{color:#ffd166}.info{color:#8fc4ff}
ol.acts{margin:6px 0 0 20px;padding:0}ol.acts li{margin:7px 0;font-size:13.5px}
.foot{border-top:1px solid #1b2b42;margin-top:26px;padding-top:12px;color:#7d93ad;font-size:11.5px}
@media print{
 body{background:#fff;color:#111}.wrap{max-width:none;padding:0}
 .presets,.inputs,.actions,.btn,.sub,.foot{display:none!important}
 .diag{background:#fff;border:1px solid #999}.metric{background:#fff;border:1px solid #ccc}
 h2{color:#111}.note{color:#555}.high{color:#b00}.warn{color:#8a5a00}.info{color:#045}
}
</style></head><body><div class="wrap">
<h1>柔性分拣线 · 30 秒诊断</h1>
<div class="sub">填需求、毛利、换型，得到“先改哪件事、风险、30 天动作” · 与 Python 总控台同口径</div>
<div class="presets" id="presets"></div>
<div class="inputs">
<div class="field"><label>需求（件/班）</label><input id="demand" type="number" min="1000" max="20000" step="5" value="5100"></div>
<div class="field"><label>毛利（元/件）</label><input id="margin" type="number" min="0.1" max="20" step="0.1" value="3"></div>
<div class="field"><label>换型（min）</label><input id="setup" type="number" min="1" max="60" step="1" value="10"></div>
</div>
<div class="diag">
<div class="sub">诊断结论</div>
<div class="big" id="headline"></div>
<div class="metrics">
<div class="metric"><div class="k">产能缺口</div><div class="v" id="mGap">—</div></div>
<div class="metric"><div class="k">年损失贡献</div><div class="v" id="mLoss">—</div></div>
<div class="metric"><div class="k">第一动作回收</div><div class="v" id="mPay">—</div></div>
</div>
</div>
<div class="actions">
<button class="btn" onclick="window.print()">打印 / 存 PDF</button>
<button class="btn ghost" onclick="copyLink()">复制诊断链接</button>
<button class="btn ghost" onclick="copySummary()">复制文字摘要</button>
</div>
<h2>风险清单</h2><ul class="risk" id="risks"></ul>
<h2>30 天动作</h2><ol class="acts" id="acts"></ol>
<div class="foot" id="foot"></div>
</div>
<script>
const PRESETS = __PRESETS__, BASE = __BASE__;
const CAP = BASE.capacity, DAYS = BASE.days, PLAN_CAPEX = BASE.plan_capex,
      SECOND_CAPEX = BASE.second_capex, SECOND_MAINT = BASE.second_maint;
const fmtW = v => v >= 10000 ? (v/10000).toFixed(1) + " 万" : v.toFixed(0);
const fmtM = v => v === null || v === undefined ? "—" : v.toFixed(1);
function payback(capex, annual){ return (!annual || annual <= 0) ? null : +(capex/annual*12).toFixed(1); }
function diagnose(demand, margin, setup){
  let gap = demand - CAP, levers = [];
  const push = (key,label,tier,gain,annual,capex,pay) => levers.push({key,label,tier,gain,annual,capex,pay});
  [["plan_stop","压计划停机 12.6 min",180,PLAN_CAPEX,true],
   ["performance","回收性能损失 8.9 min",128,null,false],
   ["quality","回收质量损失 7.8 min",111,null,false],
   ["availability","回收可用率损失 4.1 min",59,null,false]].forEach(([key,label,cap,capex,isPlan])=>{
    const take = Math.min(Math.max(gap,0), cap);
    const annual = take > 0 ? take * margin * DAYS : 0;
    const pay = capex === null ? null : payback(capex, annual);
    const tier = isPlan ? (pay !== null && pay <= 6 ? "now" : (pay !== null ? "this_year" : "watch"))
                        : (take > 0 ? "this_year" : "watch");
    push(key,label,tier,take,annual,capex,pay);
  });
  const sg = Math.min(Math.max(gap,0), CAP);
  const snet = sg > 0 ? sg * margin * DAYS - SECOND_MAINT : 0;
  const spay = payback(SECOND_CAPEX, snet);
  push("second_machine","买第二台（45 万）", spay !== null && spay <= 6 ? "now" : (spay !== null && spay <= 24 ? "this_year" : "watch"), sg, snet, SECOND_CAPEX, spay);
  push("release_pull","逐单开工投放（pull）","now",null,4048,0,0);
  const by = Object.fromEntries(levers.map(x=>[x.key,x]));
  const s24 = gap > 0 ? +(((SECOND_CAPEX/2 + SECOND_MAINT)/(gap*DAYS)).toFixed(2)) : null;
  const p12 = gap > 0 ? +((PLAN_CAPEX/(Math.min(180,gap)*DAYS)).toFixed(2)) : null;
  const d3 = CAP + Math.ceil((SECOND_CAPEX/2 + SECOND_MAINT)/(3*DAYS));
  let top, headline, risks = [], acts = [];
  if (gap <= 0) {
    top = by.release_pull; headline = "产能够，先做释放与质量围堵，别买设备";
    risks.push(["info","需求低于 4,919 件/班，产能不是约束；买设备只会增加折旧。"]);
    risks.push(["warn","关注换型与小单经济性：换型越长，最小批量门槛越高。"]);
    acts = ["把投放策略从一次 4 单改为逐单开工，设 WIP 上限。","用一次真实质量事件复盘：要围堵多少件、追多久。","小单先过最小批量门槛，再谈接不接。"];
  } else if (p12 !== null && margin < p12) {
    top = by.plan_stop; headline = "毛利太薄，连 2 万的压停机都不划算";
    risks.push(["high",`毛利 ${margin} 元/件低于压停机 12 个月线 ${p12} 元/件。`]);
    risks.push(["warn","先谈价、降材料/返修成本，或换更高毛利的产品组合。"]);
    acts = ["算清单件毛利：材料 + 人工 + 返修/报废 + 物流。","挑一个高毛利产品做小批试产，验证组合能否改善。","暂缓设备与自动化投入，先守住现金。"];
  } else if (gap > 478 && by.second_machine.pay !== null && by.second_machine.pay <= 24) {
    top = by.second_machine; headline = `缺口 ${gap} 件超出损失可补范围，第二台 ${fmtM(top.pay)} 个月`;
    risks.push(["warn","四档损失全叠 478 件也补不上缺口；第二台是主选项，但要先确认订单可持续。"]);
    const fbNet = 181*margin*DAYS - SECOND_MAINT;
    const fbPay = payback(SECOND_CAPEX, fbNet);
    risks.push(["high",`45 万 capex 不是小数；需求掉回 5,100，回收期会拉到 ${fbPay === null ? "回不了本" : fmtM(fbPay) + " 个月"}。`]);
    acts = ["锁定未来 3 个月订单，确认缺口不是临时波动。","拿第二台报价、维护合同与占地/电/气条件。",`按 ${s24} 元/件毛利线复核；低于它先别买。`];
  } else if (gap > 478) {
    top = by.plan_stop; headline = `缺口 ${gap} 件，第二台也不划算，先压停机止损`;
    risks.push(["high",`第二台回收 ${fmtM(by.second_machine.pay)} 个月，超过 24 个月线。`]);
    risks.push(["warn","缺口靠加班/外协/多班更现实，或重谈交期与产品组合。"]);
    acts = ["先压 12.6 min 计划停机，把能拿的 180 件拿到。","评估加班/外协的单件成本，与第二台折旧对比。","和客户重谈交期或批量，别用设备补临时缺口。"];
  } else {
    top = by.plan_stop; headline = `先压停机：${fmtM(top.pay)} 个月，缺口剩 ${Math.max(gap-180,0)} 件`;
    risks.push(["warn",`压停机补 180 件，仍差 ${Math.max(gap-180,0)} 件；用性能/质量微调补，不再上设备。`]);
    risks.push(["info","四条产能杠杆不可相加；缺口填上后，再抠损失只对冲波动。"]);
    acts = ["拆 12.6 min 计划停机：点检、休息、换型各占多少。","做班前点检并行与班中休息值守，两周后复测班产。","同步把投放改为逐单，降质量隔离半径。"];
  }
  if (setup >= 12) risks.push(["info",`换型 ${setup} min 偏长，最小批量门槛约 ${Math.round(14.3*setup)} 件；小单先过门槛。`]);
  return {gap, top, headline, risks, acts, s24, p12, d3,
          loss: Math.max(gap,0)*margin*DAYS,
          verdict: gap<=0 ? "产能够" : (gap<=478 ? `先压停机：${fmtM(top.pay)} 个月` : `缺口 ${gap} 件`)};
}
function current(){ return {d:+document.getElementById("demand").value, m:+document.getElementById("margin").value, s:+document.getElementById("setup").value}; }
function render(){
  const {d,m,s} = current();
  const r = diagnose(d,m,s);
  document.getElementById("headline").textContent = r.headline;
  document.getElementById("mGap").textContent = r.gap > 0 ? r.gap + " 件/班" : "0（产能够）";
  document.getElementById("mLoss").textContent = fmtW(r.loss) + " 元/年";
  document.getElementById("mPay").textContent = fmtM(r.top.pay) + " 个月";
  document.getElementById("risks").innerHTML = r.risks.map(([lv,t]) => `<li class="${lv}">${t}</li>`).join("");
  document.getElementById("acts").innerHTML = r.acts.map(t => `<li>${t}</li>`).join("");
  document.getElementById("foot").textContent = `默认口径：容量 4,919 件/班、单班 250 天；第二台 24 个月线 ${r.s24 ?? "—"} 元/件、压停机 12 个月线 ${r.p12 ?? "—"} 元/件、需求拐点 ${r.d3.toLocaleString()} 件/班。演示假设，不替代正式诊断。`;
  document.querySelectorAll(".chip").forEach(c => c.classList.toggle("on", +c.dataset.d===d && +c.dataset.m===m && +c.dataset.s===s));
}
function setInputs(d,m,s){ document.getElementById("demand").value=d; document.getElementById("margin").value=m; document.getElementById("setup").value=s; render(); }
function copyLink(){
  const {d,m,s} = current();
  const url = location.href.split("?")[0] + `?d=${d}&m=${m}&s=${s}`;
  navigator.clipboard?.writeText(url).then(()=>alert("诊断链接已复制：\\n" + url)).catch(()=>prompt("复制链接", url));
}
function copySummary(){
  const {d,m,s} = current(); const r = diagnose(d,m,s);
  const txt = `柔性分拣线诊断（演示）：需求 ${d} 件/班、毛利 ${m} 元/件、换型 ${s} min。\\n${r.headline}\\n缺口 ${r.gap} 件，年损失贡献 ${fmtW(r.loss)} 元。\\n下一步：${r.acts[0]}`;
  navigator.clipboard?.writeText(txt).then(()=>alert("文字摘要已复制")).catch(()=>prompt("复制摘要", txt));
}
document.getElementById("presets").innerHTML = PRESETS.map(p =>
  `<button class="chip" data-d="${p.demand}" data-m="${p.margin}" data-s="${p.setup}" onclick="setInputs(${p.demand},${p.margin},${p.setup})">${p.label}</button>`).join("");
document.querySelectorAll("input").forEach(el => el.addEventListener("input", render));
(function init(){
  const q = new URLSearchParams(location.search);
  if (q.get("d")) document.getElementById("demand").value = q.get("d");
  if (q.get("m")) document.getElementById("margin").value = q.get("m");
  if (q.get("s")) document.getElementById("setup").value = q.get("s");
  render();
})();
</script></body></html>"""


def render_html(doc: dict) -> str:
    base = {
        "capacity": 4919, "days": 250, "plan_capex": 20000,
        "second_capex": 450000, "second_maint": 27000,
    }
    return (TEMPLATE
            .replace("__PRESETS__", json.dumps(doc["presets"], ensure_ascii=False))
            .replace("__BASE__", json.dumps(base, ensure_ascii=False)))


def write_diagnostic_entry(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                           stem: str = "diagnostic_entry") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="远程诊断入口")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_diagnostic_entry()
    paths = write_diagnostic_entry(doc, Path(args.out) if args.out else DEFAULT_OUT)
    b = doc["base"]
    print(f"[diagnostic-entry] presets={len(doc['presets'])}  "
          f"headline={b['headline']}  gap={b['gap_pcs']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
