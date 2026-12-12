"""经营决策总控台：把并列的杠杆汇成一张“只改一件事”的排序表。

前面 34 个增量各算各的账，评审会问“那我到底先改哪个”。本模块做三件事：
1) 诊断当前主约束（产能缺口 181 件/班，年损失贡献 13.6 万）；
2) 把产能、批量、在制、数据四类杠杆放进同一张表，按回收期分档；
3) 显式去重：同一缺口、同一计划停机不重复计收益，产能收益封顶于缺口。

结论：先花 2 万压 12.6 min 计划停机，1.8 个月回本，缺口从 181 降到 1 件；
买第二台要 49.7 个月，不是第一动作。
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

SCHEMA = "plc-scara/decision-cockpit/1.0"

CAPACITY_PCS = 4919
DEMAND_PCS = 5100
GAP_PCS = DEMAND_PCS - CAPACITY_PCS          # 181
LOST_CONTRIBUTION_CNY = 135750.0             # capacity_roi.comparison
GROSS_MARGIN_CNY = 3.0
SHIFTS_PER_DAY = 1
DAYS_PER_YEAR = 250


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x, n: int = 1):
    return None if x is None else round(float(x), n)


def _lever(key: str, label: str, bucket: str, action: str,
           gain_value, gain_unit: str, annual_gain_cny, capex_cny,
           payback_months, effort: str, overlap_group: str,
           evidence: str, note: str, tier: str,
           max_capex_12m_cny=None, non_financial_gain: str = "",
           cash_release_cny=None, resolves_constraint: bool = False) -> dict:
    return {
        "key": key,
        "label": label,
        "bucket": bucket,
        "action": action,
        "gain_value": gain_value,
        "gain_unit": gain_unit,
        "annual_gain_cny": annual_gain_cny,
        "capex_cny": capex_cny,
        "max_capex_12m_cny": max_capex_12m_cny,
        "payback_months": payback_months,
        "effort": effort,
        "overlap_group": overlap_group,
        "evidence": evidence,
        "note": note,
        "tier": tier,
        "non_financial_gain": non_financial_gain,
        "cash_release_cny": cash_release_cny,
        "resolves_constraint": resolves_constraint,
    }


def _levers() -> list[dict]:
    return [
        _lever(
            "plan_stop", "压计划停机 12.6 min", "capacity",
            "班前点检并行、班中休息有人值守",
            180, "pcs_per_shift", 135000.0, 20000.0, 1.8, "低",
            "capacity_gap", "capacity_roi.recover_plan_stop",
            "补 180/181，差 1 件；再压 0.1 min 或叠加性能微调即闭环。",
            "now", resolves_constraint=True,
        ),
        _lever(
            "performance", "回收性能损失 8.9 min", "capacity",
            "轨迹速度、挡停放行、上游来料节拍",
            128, "pcs_per_shift", 96000.0, None, None, "中",
            "performance", "loss_portfolio.performance",
            "投入待报价；9.6 万是 12 个月回收允许的预算帽，不是报价。",
            "this_year", max_capex_12m_cny=96000.0,
        ),
        _lever(
            "quality_loss", "回收质量损失 7.8 min", "capacity",
            "FPY 与首件废料、返修/报废",
            111, "pcs_per_shift", 83250.0, None, None, "中",
            "quality", "loss_portfolio.quality",
            "投入待报价；8.3 万是 12 个月回收允许的预算帽，不是报价。",
            "this_year", max_capex_12m_cny=83250.0,
        ),
        _lever(
            "availability", "回收可用率损失 4.1 min", "capacity",
            "备件与快速恢复、降 MTTR",
            59, "pcs_per_shift", 44250.0, None, None, "中",
            "availability", "loss_portfolio.availability",
            "投入待报价；4.4 万是 12 个月回收允许的预算帽，不是报价。",
            "this_year", max_capex_12m_cny=44250.0,
        ),
        _lever(
            "second_machine", "买第二台（45 万）", "capacity",
            "同 UPH、同换型的第二台设备",
            181, "pcs_per_shift", 108750.0, 450000.0, 49.7, "高",
            "capacity_gap", "capacity_roi.buy_second",
            "只补 181 缺口，年净 10.9 万；需求 ≥5,255 件/班才进 24 个月。",
            "watch", resolves_constraint=True,
        ),
        _lever(
            "release_pull", "逐单开工投放（pull）", "working_capital",
            "一次投 4 单改为逐单开工",
            None, "wip_pcs", 4048.0, 0.0, 0.0, "低",
            "release", "wip_exposure.pull",
            "不解决产能缺口；零投入、可与其他杠杆并行，价值在质量围堵。",
            "now", non_financial_gain="隔离半径 -1,874 件；追溯 -131 min",
            cash_release_cny=22490.0,
        ),
        _lever(
            "setup_5min", "换型 10→5 min", "batch",
            "快换夹具、外置准备、参数配方",
            None, "min_lot_pcs", None, None, None, "中",
            "planned_stop", "min_lot.setup_5min",
            "最小批量门槛 143→72 件（P01）；换型时间含在计划停机内，不与 plan_stop 重复计钱。",
            "watch", non_financial_gain="最小批量 143→72 件",
        ),
        _lever(
            "data_freshness", "看板 5 s 新鲜度", "enabler",
            "分层刷新：控制 10 ms、看板 5 s、historian 60 s",
            None, "stale_pcs", None, None, None, "低",
            "none", "data_freshness.layers",
            "看板 5 s 滞后 72 件；只做监督/追溯，不做急停/质量门，不进钱排序。",
            "enabler", non_financial_gain="看板滞后 72 件",
        ),
    ]


def _rank(levers: list[dict]) -> list[dict]:
    order = {"now": 0, "this_year": 1, "watch": 2, "enabler": 3}
    ranked = sorted(
        levers,
        key=lambda x: (
            order[x["tier"]],
            0 if x["resolves_constraint"] else 1,
            x["payback_months"] if x["payback_months"] is not None else 999,
            -(x["annual_gain_cny"] or 0),
        ),
    )
    for i, x in enumerate(ranked, 1):
        x["rank"] = i
    return ranked


def _scenarios() -> list[dict]:
    scan = [
        (5100, 181, 108750.0, 49.7),
        (5255, 336, 225000.0, 24.0),
        (5500, 581, 408750.0, 13.2),
        (6000, 1081, 783750.0, 6.9),
    ]
    verdicts = {
        5100: "先压停机：1.8 个月，缺口只剩 1 件；第二台 49.7 个月不划算。",
        5255: "第二台刚过 24 个月线；先压停机，再按订单增长评估。",
        5500: "四档损失全叠 478 件仍差 103 件；第二台 13.2 个月，进入本年度。",
        6000: "第二台 6.9 个月，直接买；抠损失已补不上缺口。",
    }
    out = []
    for demand, gap, annual_net, payback in scan:
        out.append({
            "demand_per_shift": demand,
            "gap_pcs": gap,
            "second_machine_annual_net_cny": annual_net,
            "second_machine_payback_months": payback,
            "verdict": verdicts[demand],
        })
    return out


def build_decision_cockpit() -> dict:
    levers = _rank(_levers())
    by_key = {x["key"]: x for x in levers}
    top = by_key["plan_stop"]
    bundle_contribution = top["annual_gain_cny"]
    bundle_carry = by_key["release_pull"]["annual_gain_cny"]
    bundle_capex = top["capex_cny"]

    diagnostics = [
        {
            "key": "mix",
            "label": "产品组合",
            "value": "当前组合 376.6/384 min，余 7.4；全 P02 384.8 超 0.8",
            "note": "组合摆幅 46.2 min——接单先看组合，再看总量。",
            "evidence": "mix_capacity.range",
        },
        {
            "key": "maintenance",
            "label": "维护窗口",
            "value": "最早安全起点 294 min；插 0/120/240 会让 WO-003 延 24 min",
            "note": "维护不是随便插；尾段插 300/360 不延交期但末单 409.7。",
            "evidence": "maintenance_window.clean_start_min",
        },
        {
            "key": "batch",
            "label": "最小批量",
            "value": "换型 10 min 门槛 143 件；8 min 115；5 min 72（P01）",
            "note": "小单接不接，先看换型时间和毛利，不看设备空不空。",
            "evidence": "min_lot.setup_sensitivity",
        },
        {
            "key": "wip",
            "label": "在制暴露",
            "value": "push 平均 2,530 件，pull 656；隔离半径差 1,874 件",
            "note": "释放策略不解决产能，但决定一次质量事件要围堵多少件。",
            "evidence": "wip_exposure.comparison",
        },
    ]

    finding = (
        f"当前只差 {GAP_PCS} 件/班，却因此每年少赚 {LOST_CONTRIBUTION_CNY/10000:.1f} 万。"
        f"先花 {bundle_capex/10000:.0f} 万压 12.6 min 计划停机，"
        f"{top['payback_months']:.1f} 个月回本，缺口从 {GAP_PCS} 降到 1 件；"
        f"买第二台要 49.7 个月，不是第一动作。"
        "产能杠杆的收益封顶于缺口——缺口填上后，再抠损失只对冲波动，不再新增贡献。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "positioning": (
            "经营决策总控台：诊断主约束，把产能/批量/在制/数据杠杆放进同一张回收期排序表，"
            "显式处理重叠与封顶；只做单班、单产品族的经营排序，不是投资建议或排产器。"
        ),
        "inputs": {
            "capacity_pcs_per_shift": CAPACITY_PCS,
            "demand_pcs_per_shift": DEMAND_PCS,
            "gap_pcs": GAP_PCS,
            "gap_pct": _r(GAP_PCS / DEMAND_PCS * 100.0, 2),
            "shift_min": 480,
            "gross_margin_cny_per_pc": GROSS_MARGIN_CNY,
            "shifts_per_day": SHIFTS_PER_DAY,
            "days_per_year": DAYS_PER_YEAR,
        },
        "constraint": {
            "bottleneck": "capacity",
            "capacity_pcs_per_shift": CAPACITY_PCS,
            "demand_pcs_per_shift": DEMAND_PCS,
            "gap_pcs": GAP_PCS,
            "gap_pct": _r(GAP_PCS / DEMAND_PCS * 100.0, 2),
            "annual_lost_contribution_cny": LOST_CONTRIBUTION_CNY,
            "statement": (
                f"主约束是产能：{CAPACITY_PCS:,} 件/班对 {DEMAND_PCS:,} 件需求，"
                f"缺 {GAP_PCS} 件（{GAP_PCS/DEMAND_PCS*100:.1f}%），"
                f"按 {GROSS_MARGIN_CNY:.0f} 元/件、{DAYS_PER_YEAR} 天/年，"
                f"一年少赚 {LOST_CONTRIBUTION_CNY/10000:.1f} 万。"
            ),
        },
        "levers": levers,
        "tiers": {
            "now": [x["key"] for x in levers if x["tier"] == "now"],
            "this_year": [x["key"] for x in levers if x["tier"] == "this_year"],
            "watch": [x["key"] for x in levers if x["tier"] == "watch"],
            "enablers": [x["key"] for x in levers if x["tier"] == "enabler"],
            "rule": "now=≤6 个月回收且投入≤5 万；this_year=6–18 个月或投入待报价但 12 个月内可回收；watch=>18 个月或当前约束不在该维度；enabler 不进钱排序。",
        },
        "exclusive_groups": [
            {
                "group": "capacity_gap",
                "members": ["plan_stop", "second_machine"],
                "rule": "同一个 181 件缺口，只选一个：压停机 1.8 个月 vs 第二台 49.7 个月。",
                "pick": "plan_stop",
            },
            {
                "group": "planned_stop",
                "members": ["plan_stop", "setup_5min"],
                "rule": "换型时间包含在计划停机 96 min 内；两条年收益不重复计，只取 plan_stop。",
                "pick": "plan_stop",
            },
            {
                "group": "capacity_stack",
                "members": ["plan_stop", "performance", "quality_loss", "availability"],
                "rule": "四条都作用于同一班产能，合计 478 件；需求只有 5,100，超出部分卖不掉，年收益按缺口封顶，不能相加。",
                "pick": "plan_stop",
            },
        ],
        "top_action": {
            "key": "plan_stop",
            "label": top["label"],
            "why": (
                "唯一在 6 个月内回收、且能把缺口从 181 压到 1 件的杠杆；"
                "投入 2 万，年化 13.5 万，1.8 个月回本。"
            ),
            "gain_pcs_per_shift": 180,
            "residual_gap_pcs": GAP_PCS - 180,
            "capex_cny": top["capex_cny"],
            "payback_months": top["payback_months"],
            "annual_gain_cny": top["annual_gain_cny"],
        },
        "bundle": {
            "keys": ["plan_stop", "release_pull"],
            "label": "最小可行动作：压停机 + 逐单开工",
            "annual_contribution_cny": bundle_contribution,
            "annual_carrying_saving_cny": bundle_carry,
            "capex_cny": bundle_capex,
            "payback_months": top["payback_months"],
            "one_off_cash_release_cny": by_key["release_pull"]["cash_release_cny"],
            "residual_gap_pcs": GAP_PCS - 180,
            "note": "两条不互斥：一条补产能，一条降隔离半径；合计投入 2 万，不把持有成本节省冒充贡献。",
        },
        "scenarios": _scenarios(),
        "diagnostics": diagnostics,
        "not_additive": (
            "四个产能杠杆的 478 件不能相加折钱：需求只有 5,100 件/班，超出缺口的部分卖不掉；"
            "且 plan_stop 与 setup_5min 同属计划停机，capacity_roi 与 loss_portfolio 对同一 12.6 min 重复记账。"
            "总控台按缺口封顶、按互斥组去重，只把 plan_stop 计入 top_action。"
        ),
        "finding": finding,
        "boundaries": [
            "需求 5,100 件/班、3 元/件毛利、单班 250 天/年是演示口径；换真实订单要重跑，不能直接引用结论。",
            "产能杠杆的年收益封顶于缺口；478 件是四条损失各自独立折算的上限，不是可叠加的承诺。",
            "plan_stop 与 loss_portfolio 的 planned_stop 是同一 12.6 min；setup_5min 也包含在计划停机内，均不重复计。",
            "第二台回收期沿用 capacity_roi：不含税、折旧、融资成本与 ramp-up；45 万是演示 capex。",
            "只做单班、单产品族、无加班/外协/价格弹性；不替代排产器、财务模型或投资决策。",
        ],
    }


def write_decision_cockpit(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                           stem: str = "decision_cockpit") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["rank", "key", "label", "bucket", "tier", "gain_value", "gain_unit",
              "annual_gain_cny", "capex_cny", "payback_months", "effort", "evidence"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["levers"]:
            w.writerow({k: x.get(k) for k in fields})
    unit_cn = {"pcs_per_shift": "件/班", "wip_pcs": "件", "min_lot_pcs": "件", "stale_pcs": "件"}

    def _gain(x):
        return "—" if x["gain_value"] is None else f"{x['gain_value']} {unit_cn.get(x['gain_unit'], x['gain_unit'])}"

    def _money(v):
        return "—" if v is None else f"{v:,.0f}"

    def _months(v):
        return "—" if v is None else f"{v:.1f}"

    rows = "".join(
        f"<tr><td>{x['rank']}</td><td>{html.escape(x['label'])}</td>"
        f"<td>{html.escape(x['bucket'])}</td><td>{html.escape(x['tier'])}</td>"
        f"<td>{_gain(x)}</td><td>{_money(x['annual_gain_cny'])}</td>"
        f"<td>{_money(x['capex_cny'])}</td><td>{_months(x['payback_months'])}</td></tr>"
        for x in doc["levers"])
    sc_rows = "".join(
        f"<tr><td>{x['demand_per_shift']:,}</td><td>{x['gap_pcs']:,}</td>"
        f"<td>{x['second_machine_payback_months']:.1f}</td><td>{html.escape(x['verdict'])}</td></tr>"
        for x in doc["scenarios"])
    c, t, b = doc["constraint"], doc["top_action"], doc["bundle"]
    groups = "".join(
        f"<li><b>{html.escape(g['group'])}</b>：{html.escape(g['rule'])}</li>"
        for g in doc["exclusive_groups"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>经营决策总控台 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1040px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:16px 0;font-size:14px}}
ul{{margin:8px 0 0 18px;padding:0}} li{{margin:4px 0;font-size:13px}}
</style></head><body><div class="wrap">
<h1>经营决策总控台：只差 181 件，先压停机</h1>
<div class="sub">8 个杠杆 · 按回收期分档 · 同一缺口不重复计</div>
<div class="cards">
<div class="card"><div class="k">产能缺口</div><div class="v">{c['gap_pcs']} 件/班</div><div class="s">{c['capacity_pcs_per_shift']:,} 对 {c['demand_pcs_per_shift']:,}，缺 {c['gap_pct']:.1f}%</div></div>
<div class="card"><div class="k">年损失贡献</div><div class="v">{c['annual_lost_contribution_cny']/10000:.1f} 万</div><div class="s">3 元/件、250 天/年（演示）</div></div>
<div class="card"><div class="k">第一动作</div><div class="v">{t['payback_months']:.1f} 个月</div><div class="s">投入 {t['capex_cny']/10000:.0f} 万，缺口剩 {t['residual_gap_pcs']} 件</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>杠杆排序（回收期优先）</h2>
<table><tr><th>#</th><th>杠杆</th><th>类别</th><th>档位</th><th>增量</th><th>年收益</th><th>投入</th><th>回收月</th></tr>{rows}</table>
<p class="note">{html.escape(doc['not_additive'])}</p>
<h2>互斥与去重</h2><ul>{groups}</ul>
<h2>需求情景：什么时候才该买第二台</h2>
<table><tr><th>需求 件/班</th><th>缺口</th><th>第二台回收月</th><th>判断</th></tr>{sc_rows}</table>
<h2>最小可行动作</h2>
<p>{html.escape(b['label'])}：年化贡献 {b['annual_contribution_cny']/10000:.1f} 万 + 持有成本省 {b['annual_carrying_saving_cny']/10000:.1f} 万，投入 {b['capex_cny']/10000:.0f} 万，{b['payback_months']:.1f} 个月；一次性释放资金 {b['one_off_cash_release_cny']/10000:.1f} 万。</p>
<p class="note">{html.escape(b['note'])}</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="经营决策总控台")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_decision_cockpit()
    paths = write_decision_cockpit(doc, Path(args.out) if args.out else DEFAULT_OUT)
    t = doc["top_action"]
    print(f"[decision-cockpit] gap={doc['constraint']['gap_pcs']}  "
          f"top={t['key']}  payback={t['payback_months']}  "
          f"residual={t['residual_gap_pcs']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
