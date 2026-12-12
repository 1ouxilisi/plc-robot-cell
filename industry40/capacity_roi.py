"""产能投资回收：第二台机器人 vs 先压计划停机。

前面配置拐点只做容量账，TEEP 只做时间账；本模块补上投资口径：
同样的 5,100 件/班需求，第二台设备与“先回收 12.6 min 计划停机”
分别要多少钱、多少个月回收。所有价格与毛利都是演示假设，不是报价。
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

SHIFT_MIN = 384.0
UPH = 858.0
SETUP_MIN = 10.0
SETUP_COUNT = 4
DAYS_PER_YEAR = 250
DEMAND_PER_SHIFT = 5100

CAPEX_SECOND = 450000.0
MAINT_SECOND = 27000.0
MARGIN_PER_PC = 3.0
PLAN_STOP_COST = 20000.0
PLAN_STOP_RECOVERY_MIN = 12.6

CAPACITY_1 = int(math.floor((SHIFT_MIN - SETUP_COUNT * SETUP_MIN) * UPH / 60.0))
CAPACITY_2 = CAPACITY_1 * 2
SHORTFALL = max(0, DEMAND_PER_SHIFT - CAPACITY_1)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _incremental(demand: int, capacity_1: int = CAPACITY_1,
                 capacity_2: int = CAPACITY_2) -> int:
    """第二台设备相对单台多做的件数；需求低于单台容量时为 0。"""
    return max(0, min(int(demand), capacity_2) - min(int(demand), capacity_1))


def _payback_months(capex: float, annual_pcs: int, margin: float,
                    maintenance: float) -> float | None:
    net = annual_pcs * margin - maintenance
    if net <= 0:
        return None
    return round(capex / net * 12.0, 1)


def _case(name: str, label: str, demand: int, capex: float,
          margin: float, maintenance: float, shifts: int = 1,
          note: str = "") -> dict:
    inc = _incremental(demand)
    annual_pcs = inc * DAYS_PER_YEAR * shifts
    contribution = annual_pcs * margin
    net = contribution - maintenance
    payback = _payback_months(capex, annual_pcs, margin, maintenance)
    return {
        "name": name, "label": label, "demand_per_shift": int(demand),
        "incremental_pcs_per_shift": inc,
        "shifts_per_day": shifts,
        "annual_incremental_pcs": annual_pcs,
        "annual_contribution_cny": _r(contribution, 0),
        "annual_maintenance_cny": _r(maintenance, 0),
        "annual_net_cny": _r(net, 0),
        "capex_cny": _r(capex, 0),
        "payback_months": payback,
        "within_24m": bool(payback is not None and payback <= 24.0),
        "note": note,
    }


def build_capacity_roi() -> dict:
    buy = _case("buy_second", "买第二台（45 万）", DEMAND_PER_SHIFT,
                CAPEX_SECOND, MARGIN_PER_PC, MAINT_SECOND, 1,
                "第二台同 UPH、同换型；单班 250 天")
    stop = _case("recover_plan_stop", "先压计划停机（2 万）", DEMAND_PER_SHIFT,
                 PLAN_STOP_COST, MARGIN_PER_PC, 0.0, 1,
                 "回收 12.6 min 计划停机，释放约 180 件/班")
    # 计划停机释放的件数按 12.6 min × 858 UPH 折算，取整后略低于第二台的 181 件。
    stop["incremental_pcs_per_shift"] = int(round(PLAN_STOP_RECOVERY_MIN * UPH / 60.0))
    stop["annual_incremental_pcs"] = stop["incremental_pcs_per_shift"] * DAYS_PER_YEAR
    stop["annual_contribution_cny"] = _r(stop["annual_incremental_pcs"] * MARGIN_PER_PC, 0)
    stop["annual_net_cny"] = stop["annual_contribution_cny"]
    stop["payback_months"] = _payback_months(PLAN_STOP_COST, stop["annual_incremental_pcs"],
                                             MARGIN_PER_PC, 0.0)
    stop["within_24m"] = bool(stop["payback_months"] is not None and stop["payback_months"] <= 24.0)

    demand_scan = []
    for d in (5100, 5255, 5500, 6000, 7000, 8000, 9000, 10000):
        demand_scan.append(_case(f"demand_{d}", f"{d:,} 件/班", d,
                                 CAPEX_SECOND, MARGIN_PER_PC, MAINT_SECOND, 1))

    margin_scan = []
    for m in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
        margin_scan.append(_case(f"margin_{m:.0f}", f"毛利 {m:.0f} 元/件", DEMAND_PER_SHIFT,
                                 CAPEX_SECOND, m, MAINT_SECOND, 1))

    capex_scan = []
    for c in (300000.0, 450000.0, 600000.0):
        capex_scan.append(_case(f"capex_{int(c)}", f"设备 {c/10000:.0f} 万", DEMAND_PER_SHIFT,
                                c, MARGIN_PER_PC, MAINT_SECOND, 1))

    shift_scan = []
    for s in (1, 2, 3):
        shift_scan.append(_case(f"shifts_{s}", f"{s} 班/天", DEMAND_PER_SHIFT,
                                CAPEX_SECOND, MARGIN_PER_PC, MAINT_SECOND, s))

    inc_24m = (CAPEX_SECOND * 12.0 / 24.0 + MAINT_SECOND) / (DAYS_PER_YEAR * MARGIN_PER_PC)
    demand_24m = CAPACITY_1 + inc_24m
    margin_24m = (CAPEX_SECOND * 12.0 / 24.0 + MAINT_SECOND) / (
        max(1, SHORTFALL) * DAYS_PER_YEAR)
    finding = (
        f"单台容量 {CAPACITY_1:,} 件/班，需求 {DEMAND_PER_SHIFT:,} 件，差 {SHORTFALL} 件。"
        f"买第二台（{CAPEX_SECOND/10000:.0f} 万、毛利 {MARGIN_PER_PC:.0f} 元/件、单班）"
        f"回收 {buy['payback_months']:.1f} 个月；先花 {PLAN_STOP_COST/10000:.0f} 万压 "
        f"{PLAN_STOP_RECOVERY_MIN:.1f} min 计划停机，回收 {stop['payback_months']:.1f} 个月。"
        f"单班下要把第二台压进 24 个月，需求得超过 {math.ceil(demand_24m):,} 件/班"
        f"（比单台多 {math.ceil(inc_24m)} 件）；当前 5,100 件只多 {SHORTFALL} 件，"
        f"先压停机，不先买设备。"
    )
    return {
        "schema": "plc-scara/capacity-roi/1.0",
        "generated_at": _now(),
        "positioning": (
            "产能投资回收：把“差 12.6 min”翻译成第二台设备与计划停机改善的回收期；"
            "只做产能/投资口径，不是设备报价、财务模型或采购建议。"
        ),
        "source": {
            "shift_min": SHIFT_MIN, "uph": UPH, "setup_min": SETUP_MIN,
            "setup_count": SETUP_COUNT, "days_per_year": DAYS_PER_YEAR,
            "demand_per_shift": DEMAND_PER_SHIFT,
            "capacity_1": CAPACITY_1, "capacity_2": CAPACITY_2,
            "shortfall_pcs": SHORTFALL,
            "capex_second_cny": CAPEX_SECOND,
            "maintenance_second_cny_per_year": MAINT_SECOND,
            "margin_cny_per_pc": MARGIN_PER_PC,
            "plan_stop_cost_cny": PLAN_STOP_COST,
            "plan_stop_recovery_min": PLAN_STOP_RECOVERY_MIN,
        },
        "cases": [buy, stop],
        "comparison": {
            "second_payback_months": buy["payback_months"],
            "plan_stop_payback_months": stop["payback_months"],
            "second_vs_stop_ratio": _r((buy["payback_months"] or 0) / (stop["payback_months"] or 1), 1),
            "demand_for_24m": int(math.ceil(demand_24m)),
            "incremental_for_24m": int(math.ceil(inc_24m)),
            "margin_for_24m_cny": _r(margin_24m, 2),
            "lost_contribution_if_nothing_cny_per_year": _r(SHORTFALL * DAYS_PER_YEAR * MARGIN_PER_PC, 0),
        },
        "demand_scan": demand_scan,
        "margin_scan": margin_scan,
        "capex_scan": capex_scan,
        "shift_scan": shift_scan,
        "finding": finding,
        "boundaries": [
            "45 万设备、2.7 万/年维护、3 元/件毛利、250 天/年都是演示假设，不是报价或客户财务数据。",
            "只算增量产能贡献，不含税、折旧、融资、厂房、人员、营运资金与 ramp-up；不是完整 NPV/IRR。",
            "第二台按同 UPH、同换型、独立运行估算；不建模线平衡、上下料共用、故障相关性与排程冲突。",
            "计划停机回收 12.6 min 来自 TEEP 演示拆分，2 万投入是示例，不是已实施项目。",
            "需求按单班 5,100 件、良品口径未叠 FPY；跨班/多品种组合会改变结论。",
        ],
    }


def write_capacity_roi(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                       stem: str = "capacity_roi") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "demand_per_shift", "incremental_pcs_per_shift",
              "capex_cny", "annual_net_cny", "payback_months", "within_24m"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["cases"] + doc["demand_scan"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['incremental_pcs_per_shift']:,}</td>"
        f"<td>{x['annual_net_cny']:,.0f}</td><td>{x['payback_months']:.1f}</td>"
        f"<td>{'是' if x['within_24m'] else '否'}</td></tr>"
        for x in doc["cases"])
    drows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['incremental_pcs_per_shift']:,}</td>"
        f"<td>{x['payback_months']:.1f}</td><td>{'是' if x['within_24m'] else '否'}</td></tr>"
        for x in doc["demand_scan"])
    mrows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['annual_net_cny']:,.0f}</td>"
        f"<td>{x['payback_months'] if x['payback_months'] is not None else '不回收'}</td></tr>"
        for x in doc["margin_scan"])
    s, c, f = doc["source"], doc["comparison"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>产能投资回收 · PLC × SCARA</title>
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
<h1>产能投资回收：第二台 49.7 个月，先压停机 1.8 个月</h1>
<div class="sub">单台 {s['capacity_1']:,} 件/班 · 需求 {s['demand_per_shift']:,} 件 · 差 {s['shortfall_pcs']} 件 · 演示价格与毛利</div>
<div class="cards">
<div class="card"><div class="k">第二台回收期</div><div class="v">{doc['cases'][0]['payback_months']:.1f} 个月</div><div class="s">设备 {s['capex_second_cny']/10000:.0f} 万 · 毛利 {s['margin_cny_per_pc']:.0f} 元/件</div></div>
<div class="card"><div class="k">先压计划停机</div><div class="v">{doc['cases'][1]['payback_months']:.1f} 个月</div><div class="s">投入 {s['plan_stop_cost_cny']/10000:.0f} 万 · 回收 {s['plan_stop_recovery_min']:.1f} min</div></div>
<div class="card"><div class="k">24 个月门槛</div><div class="v">{c['demand_for_24m']:,} 件/班</div><div class="s">比单台多 {c['incremental_for_24m']} 件</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>两个选项</h2>
<table><tr><th>选项</th><th>增量件/班</th><th>年净贡献</th><th>回收月</th><th>≤24 个月</th></tr>{rows}</table>
<h2>需求扫描（第二台，毛利 3 元/件）</h2>
<table><tr><th>需求</th><th>增量件/班</th><th>回收月</th><th>≤24 个月</th></tr>{drows}</table>
<h2>毛利敏感性（当前 5,100 件）</h2>
<table><tr><th>毛利</th><th>年净贡献</th><th>回收月</th></tr>{mrows}</table>
<p class="note">价格、毛利、维护与 12.6 min 回收都是演示假设；只算增量产能贡献，不含税/折旧/融资/ramp-up。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="产能投资回收")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_capacity_roi()
    paths = write_capacity_roi(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[roi] second={doc['cases'][0]['payback_months']}m  "
          f"stop={doc['cases'][1]['payback_months']}m  "
          f"threshold={doc['comparison']['demand_for_24m']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
