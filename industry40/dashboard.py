"""工业 4.0 数字孪生看板（自包含 HTML，无外部 CDN）。"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path


CSS = """
:root{--bg:#070d14;--panel:#0e1824;--panel2:#0b1420;--line:#1d3144;--txt:#dce9f6;
--dim:#7f97ad;--ok:#38d996;--warn:#ffb020;--bad:#ff5d5d;--accent:#36b7ff;--violet:#9d8cff}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 700px at 15% -10%,#123049 0,#070d14 55%);
color:var(--txt);font-family:"Noto Sans CJK SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.55}
.wrap{max-width:1280px;margin:0 auto;padding:30px 26px 54px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;border-bottom:1px solid var(--line);padding-bottom:18px}
h1{font-size:28px;line-height:1.2;margin:0 0 6px;letter-spacing:.2px}
.sub{color:var(--dim);font-size:12.5px}.badge{display:inline-block;padding:5px 10px;border-radius:99px;font-size:11.5px;font-weight:700}
.live{background:rgba(56,217,150,.10);color:var(--ok);border:1px solid rgba(56,217,150,.35)}
.sim{background:rgba(54,183,255,.10);color:var(--accent);border:1px solid rgba(54,183,255,.30)}
.grid{display:grid;grid-template-columns:repeat(6,1fr);gap:11px;margin:20px 0}
.kpi{background:linear-gradient(180deg,#101d2b,#0c1621);border:1px solid var(--line);border-radius:12px;padding:13px 14px}
.kpi .k{font-size:10.5px;color:var(--dim);letter-spacing:1px;text-transform:uppercase}
.kpi .v{font-size:23px;font-weight:800;margin:2px 0}.kpi .n{font-size:10.5px;color:var(--dim)}
.good{color:var(--ok)}.warnc{color:var(--warn)}.badc{color:var(--bad)}.accent{color:var(--accent)}
section{background:linear-gradient(180deg,#0f1b28,#0b1520);border:1px solid var(--line);border-radius:14px;padding:19px 20px;margin:14px 0}
h2{font-size:13px;letter-spacing:1.4px;text-transform:uppercase;color:#a8c8e6;margin:0 0 12px}
h3{font-size:13px;margin:14px 0 6px;color:#cfe4f8}.two{display:grid;grid-template-columns:1.15fr .85fr;gap:14px}
.three{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.layer{background:#0b1622;border:1px solid var(--line);border-radius:10px;padding:12px}
.layer .n{font-size:10px;color:var(--dim);letter-spacing:1px}.layer .t{font-size:14px;font-weight:700;margin:3px 0}
.layer .d{font-size:11px;color:var(--dim);min-height:34px}.layer .s{font-size:10px;color:var(--ok);margin-top:6px}
.bar{height:8px;background:#162737;border-radius:20px;overflow:hidden;margin:5px 0 10px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2d8cf0,#38d996)}
.bar.p i{background:linear-gradient(90deg,#ffb020,#ff7a45)}.bar.q i{background:linear-gradient(90deg,#9d8cff,#36b7ff)}
table{width:100%;border-collapse:collapse;font-size:11.5px}th,td{padding:7px 8px;border-bottom:1px solid #172839;text-align:left;vertical-align:top}
th{color:#8fa9c1;font-weight:600;font-size:10.5px;letter-spacing:.5px}td.num{text-align:right;font-variant-numeric:tabular-nums}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:10.5px;color:#9bb4cc;word-break:break-all}
.pill{display:inline-block;padding:2px 7px;border-radius:99px;font-size:10px;font-weight:700}
.p-ok{background:rgba(56,217,150,.12);color:var(--ok)}.p-warn{background:rgba(255,176,32,.12);color:var(--warn)}
.p-bad{background:rgba(255,93,93,.12);color:var(--bad)}.p-info{background:rgba(54,183,255,.12);color:var(--accent)}
.alarm{padding:8px 10px;border-left:3px solid var(--warn);background:#12202e;border-radius:0 7px 7px 0;margin:6px 0;font-size:12px}
.alarm.high{border-color:var(--bad)}.alarm.info{border-color:var(--accent)}.alarm.medium{border-color:var(--warn)}
.act{padding:7px 9px;background:#0b1723;border:1px solid #16293b;border-radius:7px;margin:6px 0;font-size:11.5px;color:#c4d7e8}
.driver{display:flex;justify-content:space-between;gap:8px;font-size:11px;border-bottom:1px dashed #172839;padding:5px 0}
.driver b{color:#dce9f6}.note{color:var(--dim);font-size:11px;margin-top:8px}
footer{color:#5d7489;font-size:10.5px;margin-top:22px;line-height:1.8}
code{font-family:ui-monospace,Menlo,Consolas,monospace;color:#a9c8e5;background:#0b1622;padding:1px 4px;border-radius:4px}
.gantt{background:#09131e;border:1px solid var(--line);border-radius:10px;padding:12px 12px 8px;margin-top:10px}
.gantt-axis{display:grid;grid-template-columns:repeat(5,1fr);margin-left:158px;margin-right:62px;color:var(--dim);font-size:10px}
.gantt-row{display:grid;grid-template-columns:150px 1fr 54px;gap:8px;align-items:center;margin:7px 0}
.gantt-label{font-size:10.5px;line-height:1.35}.gantt-label b{color:#dce9f6}.gantt-label span{color:var(--dim);font-size:9.5px}
.gantt-track{position:relative;height:18px;background:#102233;border-radius:4px;overflow:visible}
.gantt-track i{position:absolute;top:0;height:18px;border-radius:3px}
.gantt-bar{background:linear-gradient(90deg,#2d8cf0,#36b7ff);z-index:2}
.gantt-change{background:rgba(255,176,32,.72);z-index:1}
.gantt-due{width:2px!important;height:24px!important;top:-3px!important;background:var(--bad);z-index:3}
.gantt-meta{font-size:9.5px;color:var(--dim);text-align:right;line-height:1.3}
.gantt-legend{display:flex;gap:14px;margin:8px 0 0 158px;color:var(--dim);font-size:10px}
.gantt-legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.lossbar{display:flex;height:20px;border-radius:6px;overflow:hidden;background:#102233;margin:8px 0}
.lossbar i{display:block;height:100%}
.losslegend{display:flex;flex-wrap:wrap;gap:10px;color:var(--dim);font-size:10px;margin:6px 0 10px}
.losslegend i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px;vertical-align:-1px}
@media(max-width:1000px){.grid{grid-template-columns:repeat(3,1fr)}.two{grid-template-columns:1fr}.three{grid-template-columns:1fr}.wrap{padding:20px 14px 40px}h1{font-size:23px}}
@media(max-width:620px){.grid{grid-template-columns:repeat(2,1fr)}header{display:block}table{font-size:10.5px}th,td{padding:6px 5px}}
"""


def _cls(v: float, good: float, warn: float, reverse: bool = False) -> str:
    if reverse:
        return "good" if v <= good else ("warnc" if v <= warn else "badc")
    return "good" if v >= good else ("warnc" if v >= warn else "badc")


def _kpi(label: str, value: str, note: str, cls: str = "") -> str:
    return (f'<div class="kpi"><div class="k">{html.escape(label)}</div>'
            f'<div class="v {cls}">{html.escape(value)}</div>'
            f'<div class="n">{html.escape(note)}</div></div>')


def _pill(text: str, kind: str) -> str:
    return f'<span class="pill p-{kind}">{html.escape(text)}</span>'


def _risk_pill(risk: str) -> str:
    return _pill({"low": "低风险", "medium": "中风险", "high": "高风险"}.get(risk, risk), 
                 {"low": "ok", "medium": "warn", "high": "bad"}.get(risk, "info"))


def _asset_health(shells) -> dict:
    out = {}
    for shell in shells:
        health = risk = None
        for sm in shell.submodels:
            if sm.id_short != "Maintenance":
                continue
            for p in sm.properties:
                if p.id_short == "HealthScore":
                    health = p.value
                elif p.id_short == "Risk":
                    risk = p.value
        out[shell.id_short] = {"health": health, "risk": risk}
    return out


def render(twin: dict, shells, integration, trace_summary: dict,
           trace_records: list[dict], events: list[dict]) -> str:
    k = twin["kpi"]
    e = twin["energy"]
    m = twin["maintenance"]
    trace = twin["traceability"]
    mes = twin.get("mes") or {}
    order = mes.get("order") or {}
    quality = mes.get("quality") or {}
    shift = mes.get("shift") or {}
    calls = mes.get("material_calls") or []
    inventory = mes.get("inventory") or {}
    inv_items = inventory.get("items") or []
    schedule = mes.get("schedule") or {}
    sorders = schedule.get("orders") or []
    order_run = mes.get("order_run") or {}
    or_plans = order_run.get("plans") or []
    losses = mes.get("losses") or {}
    loss_items = losses.get("items") or []
    hs = _asset_health(shells)

    layers = "".join(
        f'<div class="layer"><div class="n">{html.escape(x["layer"])}</div>'
        f'<div class="t">{html.escape(x["standard"])}</div>'
        f'<div class="d">{html.escape(x["implementation"])}</div>'
        f'<div class="s">● implemented</div></div>' for x in twin["layers"])

    principles = "".join(
        f'<tr><td>{html.escape(x["principle"])}</td><td>{html.escape(x["implementation"])}</td></tr>'
        for x in twin["design_principles"])

    alarms = "".join(
        f'<div class="alarm {html.escape(str(a.get("level", "medium")))}">'
        f'<b>{html.escape(str(a.get("code", "")))}</b> · {html.escape(str(a.get("text", "")))}</div>'
        for a in twin["alarms"][:8]) or '<div class="alarm info">无告警，指标在阈值内。</div>'

    drivers = "".join(
        f'<div class="driver"><span>{html.escape(d["label"])}</span>'
        f'<b>{d["penalty"]:.1f}</b></div>' for d in m["drivers"][:5])
    actions = "".join(f'<div class="act">• {html.escape(a)}</div>' for a in m["actions"][:4])

    asset_rows = "".join(
        f'<tr><td><b>{html.escape(s.id_short)}</b><div class="mono">{html.escape(s.global_asset_id)}</div></td>'
        f'<td>{len(s.submodels)}</td><td class="num">{"" if hs[s.id_short]["health"] is None else f"{hs[s.id_short]['health']:.0f}"}</td>'
        f'<td>{_risk_pill(str(hs[s.id_short]["risk"] or "n/a"))}</td>'
        f'<td>{html.escape(", ".join(sm.id_short for sm in s.submodels[:4]))}</td></tr>'
        for s in shells)

    by_status: dict[str, list[dict]] = {}
    for r in trace_records:
        by_status.setdefault(str(r.get("result", "")), []).append(r)
    sample = []
    for status in ("GOOD", "REWORK", "SCRAP", "WIP"):
        sample.extend(by_status.get(status, [])[:3])
    sample = sample[:12]
    trace_rows = "".join(
        f'<tr><td class="num">{r.get("part_id")}</td><td>{_pill(str(r.get("result")), {"GOOD":"ok","REWORK":"warn","SCRAP":"bad","WIP":"info"}.get(str(r.get("result")), "info"))}</td>'
        f'<td>{html.escape(str(r.get("bin") or "-"))}</td><td class="num">{"" if r.get("cycle_s") is None else f"{r.get('cycle_s'):.2f}"}</td>'
        f'<td class="num">{"" if r.get("spawn_t") is None else f"{r.get('spawn_t'):.1f}"}</td>'
        f'<td class="mono">{html.escape(str(r.get("hash", ""))[:14])}…</td></tr>'
        for r in sample)

    int_rows = "".join(
        f'<tr><td>{html.escape(p.asset_id)}</td><td>{html.escape(p.submodel)}.{html.escape(p.property)}</td>'
        f'<td class="mono">{html.escape(p.topic)}</td><td class="mono">{html.escape(p.opcua_node_id)}</td>'
        f'<td>{html.escape(p.opcua_data_type)}</td></tr>'
        for p in integration[:14])

    event_rows = "".join(
        f'<tr><td class="num">{ev.get("ts", 0):.1f}</td><td>{html.escape(str(ev.get("event_type")))}</td>'
        f'<td>{html.escape(str(ev.get("asset_id") or "-"))}</td>'
        f'<td class="mono">{html.escape(str(ev.get("hash", ""))[:12])}…</td></tr>'
        for ev in events[-12:])

    trace_badge = _pill("链有效" if trace.get("chain_valid") else "链异常",
                        "ok" if trace.get("chain_valid") else "bad")
    order_status = str(order.get("status", "NO_ORDER"))
    status_kind = {"COMPLETED": "ok", "COMPLETED_WITH_DEVIATION": "warn",
                   "IN_PROGRESS": "info"}.get(order_status, "info")
    call_rows = "".join(
        f'<tr><td class="mono">{html.escape(str(c.get("call_id", "")))}</td>'
        f'<td>{html.escape(str(c.get("bin_id", "")))}</td>'
        f'<td class="num">{c.get("requested_qty", 0)}</td>'
        f'<td>{_pill(str(c.get("status", "")), "ok" if c.get("status") == "DELIVERED" else "warn")}</td></tr>'
        for c in calls[:4]) or '<tr><td colspan="4" class="note">无物料呼叫</td></tr>'
    inv_rows = "".join(
        f'<tr><td>{html.escape(str(x.get("material", "")))}</td>'
        f'<td class="num">{x.get("opening_qty", 0)}</td><td class="num">{x.get("receipt_qty", 0)}</td>'
        f'<td class="num">{x.get("issued_qty", 0)}</td><td class="num">{x.get("on_hand_qty", 0)}</td>'
        f'<td class="num">{x.get("safety_stock_qty", 0)}</td><td class="num">{x.get("shortage_qty", 0)}</td>'
        f'<td>{_pill(str(x.get("status", "")), {"SHORTAGE": "bad", "REORDER": "warn", "OK": "ok"}.get(str(x.get("status", "")), "info"))}</td></tr>'
        for x in inv_items)
    mes_html = ""
    if order:
        mes_html = f"""<section><h2>MES-lite · ISA-95 L3 工单 / 物料 / 质量</h2>
<div class="three">
<div class="layer"><div class="n">PRODUCTION ORDER</div><div class="t">{html.escape(str(order.get("order_id", "")))} · {_pill(order_status, status_kind)}</div>
<div class="sub">计划 {order.get("planned_qty", 0)} / 产出 {order.get("produced_qty", 0)} / WIP {order.get("wip_qty", 0)}</div>
<div class="bar"><i style="width:{order.get("completion_pct", 0)}%"></i></div>
<div class="sub">完成 {order.get("completion_pct", 0)}% · FPY {order.get("first_pass_yield_pct", 0)}% · 良品 {order.get("good_qty", 0)} · 返修 {order.get("rework_qty", 0)} · 报废 {order.get("scrap_qty", 0)}</div></div>
<div class="layer"><div class="n">MATERIAL CALLS</div><div class="t">{len(calls)} 条物料呼叫</div>
<table><tr><th>呼叫</th><th>箱</th><th>数量</th><th>状态</th></tr>{call_rows}</table></div>
<div class="layer"><div class="n">QUALITY RELEASE</div><div class="t">{html.escape(str(quality.get("lot_id", "-")))} · {html.escape(str(quality.get("disposition", "-")))}</div>
<div class="sub">检验 {quality.get("inspected_qty", 0)} · 放行 {quality.get("released_qty", 0)} · 返修 {quality.get("rework_qty", 0)} · 报废 {quality.get("scrap_qty", 0)}</div>
<div class="sub">FPY {quality.get("first_pass_yield_pct", 0)}% · 工单 {html.escape(str(quality.get("order_id", "-")))}</div>
<div class="note">{html.escape(str(quality.get("note", "")))}</div></div>
</div>
<h3>班次报表</h3>
<table><tr><th>班次</th><th>OEE</th><th>UPH</th><th>良品</th><th>能耗/千良品</th><th>健康分</th><th>追溯覆盖</th></tr>
<tr><td>{html.escape(str(shift.get("shift_id", "-")))}</td><td class="num">{shift.get("oee_pct", 0)}%</td><td class="num">{shift.get("uph", 0)}</td><td class="num">{shift.get("good_qty", 0)}</td>
<td class="num">{shift.get("kwh_per_1000_good", 0)} kWh</td><td class="num">{shift.get("health_score", 0)}（{html.escape(str(shift.get("health_risk", "-")))}）</td><td class="num">{shift.get("trace_coverage_pct", 0)}%</td></tr></table>
<h3>库存与齐套</h3>
<table><tr><th>物料</th><th>期初</th><th>入库</th><th>已发</th><th>在库</th><th>安全</th><th>缺口</th><th>状态</th></tr>{inv_rows}</table>
<p class="note">库存为演示物料账：PLATE-01 期初 52 按物料平衡反推，返修缺口 33 未自动补账；不是现场盘点或 ERP 过账。</p>
<p class="note">ISA-95 L3 语义层：工单/物料/库存/质量/班次。数据由一次 600 s 仿真推导，不是真实 MES/ERP，不替代客户验收。</p>
</section>"""
    horizon = float(schedule.get("horizon_min", 480) or 480)
    srows = []
    for o in sorders:
        change_left = o.get("changeover_start_min", 0) / horizon * 100
        change_w = max(0.35, o.get("changeover_min", 0) / horizon * 100)
        bar_left = o.get("start_min", 0) / horizon * 100
        bar_w = max(0.45, o.get("run_min", 0) / horizon * 100)
        due_left = o.get("due_min", 0) / horizon * 100
        st = str(o.get("status", "PLANNED"))
        st_kind = {"PLANNED": "info", "TIGHT": "warn", "LATE": "bad"}.get(st, "info")
        srows.append(
            f'<div class="gantt-row"><div class="gantt-label"><b>{html.escape(str(o.get("order_id", "")))}</b> {_pill(st, st_kind)}'
            f'<br><span>{html.escape(str(o.get("product", "")))} · {o.get("qty", 0)} 件</span></div>'
            f'<div class="gantt-track"><i class="gantt-change" style="left:{change_left:.2f}%;width:{change_w:.2f}%"></i>'
            f'<i class="gantt-bar" style="left:{bar_left:.2f}%;width:{bar_w:.2f}%"></i>'
            f'<i class="gantt-due" style="left:{due_left:.2f}%"></i></div>'
            f'<div class="gantt-meta">{o.get("end_min", 0):.1f} min<br>余 {o.get("slack_min", 0):.1f}</div></div>'
        )
    stot = schedule.get("totals") or {}
    schedule_html = ""
    if sorders:
        schedule_html = f"""<section><h2>APS-lite · 下一班排产与换型</h2>
<div class="three">
<div class="layer"><div class="n">ORDERS</div><div class="t">{stot.get("orders", len(sorders))} 单 · {stot.get("qty", 0):,} 件</div><div class="sub">EDD + 顺序相关换型</div></div>
<div class="layer"><div class="n">LOAD</div><div class="t">{stot.get("load_pct", 0)}% · {stot.get("load_min", 0)} / {horizon:.0f} min</div><div class="sub">换型 {stot.get("changeover_min", 0)} min · 运行 {stot.get("run_min", 0)} min</div></div>
<div class="layer"><div class="n">DELIVERY</div><div class="t">{stot.get("late_orders", 0)} 单延期 · 准交 {stot.get("on_time_pct", 0)}%</div><div class="sub">平均余量 {stot.get("avg_slack_min", 0)} min</div></div>
</div>
<div class="gantt">
<div class="gantt-axis"><span>0</span><span>120</span><span>240</span><span>360</span><span>480 min</span></div>
{"".join(srows)}
<div class="gantt-legend"><span><i style="background:#36b7ff"></i>加工</span><span><i style="background:#ffb020"></i>换型</span><span><i style="background:#ff5d5d"></i>交期</span></div>
</div>
<p class="note">合成工单，单机、无限产能；不回写 PLC，也不自动下达工单。红色竖线是交期，黄色块是换型，蓝色条是加工。</p>
</section>"""
    orun_html = ""
    if or_plans:
        selected = next((p for p in or_plans if p["name"] == order_run.get("recommended")), or_plans[0])
        t = selected["totals"]
        cmp = order_run.get("comparison") or {}
        balanced_setup = cmp.get("balanced_setup_min")
        if balanced_setup is None:
            balanced_setup = cmp.get("recommended_setup_min", 0)
        setup_only_late = cmp.get("setup_only_late_min")
        setup_only_late_txt = "—" if setup_only_late is None else f"{setup_only_late:.1f} min"
        capacity_info = order_run.get("capacity") or {}
        capacity_min = float(capacity_info.get("available_min", 0) or 0)
        edd_feasible = bool(cmp.get("edd_feasible"))
        edd_capacity_txt = ("可行" if edd_feasible
                            else f"超 {float(cmp.get('edd_capacity_overload_min', 0) or 0):.1f} min")
        recommended_wait = float(cmp.get("recommended_material_wait_min",
                                         t.get("material_wait_min", 0)) or 0)
        plan_cards = "".join(
            f'<div class="layer"><div class="n">{html.escape(p["label"])}</div>'
            f'<div class="t">{p["totals"]["setup_min"]:.0f} min 换型</div>'
            f'<div class="sub">延期 {p["totals"]["late_orders"]} 单 · OEE {p["totals"]["oee_pct"]:.1f}% · '
            f'{"可行" if p["totals"].get("feasible") else "超产能"} · 物料等待 {p["totals"].get("material_wait_min", 0):.0f} min</div></div>'
            for p in or_plans)
        orows = []
        for r in selected["rows"]:
            st = str(r.get("status", "PLANNED"))
            st_kind = {"PLANNED": "info", "TIGHT": "warn", "LATE": "bad"}.get(st, "info")
            slack = float(r["due_min"]) - float(r["end_min"])
            orows.append(
                f'<tr><td>{r["sequence"]}</td><td class="mono">{html.escape(str(r["order_id"]))}</td>'
                f'<td>{html.escape(str(r["product"]))}</td><td class="num">{r["qty"]}</td>'
                f'<td class="num">{r["changeover_min"]}</td><td class="num">{r.get("material_wait_min", 0):.1f}</td>'
                f'<td class="num">{r["run_min"]:.1f}</td><td class="num">{r["end_min"]:.1f}</td><td class="num">{slack:.1f}</td>'
                f'<td class="num">{r["fpy_pct"]:.1f}%</td><td class="num">{r["oee_pct"]:.1f}%</td>'
                f'<td>{_pill(st, st_kind)}</td></tr>')
        orun_html = f"""<section><h2>订单驱动换型 · 客户订单 → 产品变体 → 换型序列</h2>
<div class="three">
<div class="layer"><div class="n">CUSTOMER ORDERS</div><div class="t">{t["orders"]} 单 · {t["qty"]:,} 件</div><div class="sub">初始产品 {html.escape(str(order_run.get("baseline", {}).get("initial_product", "-")))} · 单班 480 / 可用 {capacity_min:.0f} min</div></div>
<div class="layer"><div class="n">RECOMMENDED SEQUENCE</div><div class="t">{html.escape(selected["label"])}</div><div class="sub">换型 {t["setup_min"]:.1f} min · 负荷 {t["load_min"]:.1f} / {capacity_min:.0f} min（{t.get("capacity_used_pct", 0):.1f}%） · 换型占比 {t["setup_ratio_pct"]:.1f}%</div></div>
<div class="layer"><div class="n">DELIVERY / OEE</div><div class="t">{t["late_orders"]} 单延期 · OEE {t["oee_pct"]:.1f}%</div><div class="sub">FPY {t["fpy_pct"]:.1f}% · 物料等待 {recommended_wait:.0f} min · 能耗 {t["energy_kwh"]:.3f} kWh</div></div>
</div>
<div class="three" style="margin-top:10px">{plan_cards}</div>
<table style="margin-top:12px"><tr><th>#</th><th>订单</th><th>产品</th><th>数量</th><th>换型 min</th><th>物料等待</th><th>运行 min</th><th>结束 min</th><th>交期余量</th><th>FPY</th><th>OEE</th><th>状态</th></tr>
{"".join(orows)}
</table>
<p class="note">对比：EDD 换型 {cmp.get("edd_setup_min", 0):.0f} min，产能 {edd_capacity_txt}；换型优先可降到 {cmp.get("best_setup_min", 0):.0f} min，但延期 {setup_only_late_txt}；推荐方案换型 {balanced_setup:.0f} min、{t["late_orders"]} 单延期、物料等待 {recommended_wait:.0f} min。有限产能按可用 {capacity_min:.0f} min 判定；物料按整单齐套开工。变体差异是节拍/质量/能耗代理，不是几何或工艺仿真；结果不回写 PLC，也不替代 APS/ERP。</p>
</section>"""
    rolling_html = ""
    rolling = mes.get("order_run_rolling") or {}
    rolling_fast = mes.get("order_run_rolling_fast") or {}
    if rolling.get("plans") and rolling_fast.get("plans"):
        def _pick(doc):
            return next((p for p in doc["plans"] if p["name"] == doc.get("recommended")),
                        doc["plans"][0])
        current = _pick(rolling)
        fast = _pick(rolling_fast)
        ct, ft = current["totals"], fast["totals"]
        edd_current = next((p for p in rolling["plans"] if p["name"] == "edd"), current)
        edd_fast = next((p for p in rolling_fast["plans"] if p["name"] == "edd"), fast)
        et, eft = edd_current["totals"], edd_fast["totals"]

        def _row(plan, tag):
            t = plan["totals"]
            return (f'<tr><td>{html.escape(tag)}</td><td>{html.escape(plan["label"])}</td>'
                    f'<td class="num">{t["shift_count"]}</td><td class="num">{t["setup_min"]:.0f}</td>'
                    f'<td class="num">{t["material_wait_min"]:.0f}</td>'
                    f'<td class="num">{t["shift_wait_min"]:.0f}</td>'
                    f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                    f'<td class="num">{max((r["end_min"] for r in plan["rows"]), default=0):.1f}</td>'
                    f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        rolling_rows = "".join([
            _row(edd_current, "当前到料 · EDD"),
            _row(current, "当前到料 · 推荐"),
            _row(edd_fast, "分批提前 · EDD"),
            _row(fast, "分批提前 · 推荐"),
        ])
        rolling_html = f"""<section><h2>跨班滚动 · 单班 0 延期不等于可交付</h2>
<div class="three">
<div class="layer"><div class="n">CURRENT 到料</div><div class="t">{ct["late_orders"]} 单延期 · {ct["late_min"]:.1f} min</div><div class="sub">{ct["shift_count"]} 班 · 跨班等待 {ct["shift_wait_min"]:.0f} min · 物料等待 {ct["material_wait_min"]:.0f} min</div></div>
<div class="layer"><div class="n">SPLIT 提前到料</div><div class="t">{ft["late_orders"]} 单延期 · {ft["late_min"]:.1f} min</div><div class="sub">{ft["shift_count"]} 班 · 跨班等待 {ft["shift_wait_min"]:.0f} min · 物料等待 {ft["material_wait_min"]:.0f} min</div></div>
<div class="layer"><div class="n">SHIFT CALENDAR</div><div class="t">384 + 384 min</div><div class="sub">两个 480 min 班次，各扣 96 min 计划停机；订单不拆分</div></div>
</div>
<table style="margin-top:12px"><tr><th>口径</th><th>方案</th><th>班次</th><th>换型 min</th><th>物料等待</th><th>跨班等待</th><th>延期单 / min</th><th>末单结束</th><th>OEE</th></tr>
{rolling_rows}
</table>
<p class="note">单班表按机器负荷判可行，物料等待不进负荷；跨班窗口把等待算进墙钟，004 等料 20 min 后结束会超过 384 min，只能落到第二班。把首批 1,200 套从 320 min 提前到 304 min，004 在 383.7 min 结束，恢复 0 延期。这里只改排产时点，不改 PLC 程序，也不代表供应商已承诺提前。</p>
</section>"""
    reschedule_html = ""
    rs = mes.get("reschedule") or {}
    if rs.get("plans"):
        rc = rs.get("comparison") or {}
        ev = rs.get("event") or {}
        rs_rows = []
        for plan in rs["plans"]:
            t = plan["totals"]
            rs_rows.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="mono">{" → ".join(x.replace("WO-DEMO-", "") for x in plan["sequence"])}</td>'
                f'<td class="num">{t["setup_min"]:.0f}</td><td class="num">{t["material_wait_min"]:.0f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        policy_rows = []
        for p in rs.get("policies", []):
            b = p.get("reschedule", {})
            policy_rows.append(
                f'<tr><td>{html.escape(str(p.get("label", p.get("policy", ""))))}</td>'
                f'<td class="num">{p.get("wip_qty", 0):,}</td>'
                f'<td class="num">{p.get("production_qty", 0):,}</td>'
                f'<td class="num">{p.get("recovered_qty", 0):,}</td>'
                f'<td class="num">{p.get("scrap_qty", 0):,}</td>'
                f'<td class="mono">{" → ".join(x.replace("WO-DEMO-", "") for x in b.get("sequence", []))}</td>'
                f'<td class="num">{b.get("late_orders", 0)} / {b.get("late_min", 0):.1f}</td>'
                f'<td class="num">{b.get("end_min", 0):.1f}</td></tr>')
        policy_table = ""
        if policy_rows:
            policy_table = (
                '<table style="margin-top:12px"><tr><th>恢复策略</th><th>WIP</th><th>本次生产</th>'
                '<th>返修回收</th><th>报废</th><th>最佳剩余顺序</th><th>延期单 / min</th><th>末单结束</th></tr>'
                + "".join(policy_rows) + "</table>")
        reschedule_html = f"""<section><h2>事件驱动重排 · 部分 WIP 与恢复策略</h2>
<div class="three">
<div class="layer"><div class="n">EVENT / 部分 WIP</div><div class="t">{ev.get("event_min", 0):.1f} min</div><div class="sub">事件落在 {html.escape(str(ev.get("event_order", "-")))} 执行中 · 完成 {ev.get("completed_qty", 0):,} · WIP {ev.get("wip_qty", 0):,} · 停机 {ev.get("downtime_min", 0):.0f} min</div></div>
<div class="layer"><div class="n">HOLD / 原顺序</div><div class="t">{rc.get("hold_late_orders", 0)} 单延 {rc.get("hold_late_min", 0):.1f} min</div><div class="sub">策略 {html.escape(str(rs.get("policy_label", "-")))} · 换型 {rc.get("hold_setup_min", 0):.0f} min · 结束 {rc.get("hold_end_min", 0):.1f} min</div></div>
<div class="layer"><div class="n">RESCHEDULE / 重排</div><div class="t">{rc.get("reschedule_late_orders", 0)} 单延 {rc.get("reschedule_late_min", 0):.1f} min</div><div class="sub">换型 {rc.get("reschedule_setup_min", 0):.0f} min · 结束 {rc.get("reschedule_end_min", 0):.1f} min</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>剩余顺序</th><th>换型 min</th><th>物料等待</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(rs_rows)}
</table>
{policy_table}
<p class="note">事件是合成 planning what-if：冻结 {ev.get("frozen_qty", 0):,} 件（完成 {ev.get("completed_qty", 0):,} + WIP {ev.get("wip_qty", 0):,}），恢复时物料 {ev.get("material_on_hand_at_restart", 0):,} 套。默认续做 WIP；清线报废和离线返修只做策略对比。重排把延期从 {rc.get("hold_late_min", 0):.1f} 压到 {rc.get("reschedule_late_min", 0):.1f} min，代价是多 {rc.get("reschedule_setup_min", 0) - rc.get("hold_setup_min", 0):.0f} min 换型。不回写 PLC，不代表现场处置。</p>
</section>"""
    parallel_html = ""
    ps = mes.get("order_run_parallel") or {}
    if ps.get("plans"):
        pc = ps.get("comparison") or {}
        prow = []
        for plan in ps["plans"]:
            t = plan["totals"]
            prow.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="num">{plan["resources"]}</td>'
                f'<td class="num">{t["setup_min"]:.0f}</td>'
                f'<td class="num">{t["material_wait_min"]:.1f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        res_rows = []
        kitted = next((p for p in ps["plans"] if p["name"] == "parallel_kitted"), None)
        if kitted:
            for r in kitted["resource_plans"]:
                res_rows.append(
                    f'<tr><td>{html.escape(r["label"])}</td>'
                    f'<td class="mono">{" → ".join(x.replace("WO-DEMO-", "") for x in r["sequence"])}</td>'
                    f'<td class="num">{r["totals"]["end_min"]:.1f}</td>'
                    f'<td class="num">{r["totals"]["utilization_pct"]:.1f}%</td></tr>')
        parallel_html = f"""<section><h2>双资源并行 · 设备并行不等于交付提前</h2>
<div class="three">
<div class="layer"><div class="n">SINGLE / 单资源</div><div class="t">{pc.get("single_current_end", 0):.1f} min</div><div class="sub">当前物料 · 物料等待 {pc.get("single_current_material_wait", 0):.1f} min · 1 台</div></div>
<div class="layer"><div class="n">DUAL / 当前物料</div><div class="t">{pc.get("parallel_current_end", 0):.1f} min</div><div class="sub">2 台 · 物料等待 {pc.get("parallel_current_material_wait", 0):.1f} min · 改善 {pc.get("current_gain_min", 0):.1f} min</div></div>
<div class="layer"><div class="n">DUAL / 预齐套</div><div class="t">{pc.get("parallel_kitted_end", 0):.1f} min</div><div class="sub">2 台 · 改善 {pc.get("kitted_gain_min", 0):.1f} min · 换型 {pc.get("parallel_kitted_setup", 0):.0f} min</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>资源数</th><th>换型 min</th><th>物料等待</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(prow)}
</table>
<table style="margin-top:12px"><tr><th>预齐套双资源内部分配</th><th>订单顺序</th><th>资源结束</th><th>忙碌占比</th></tr>
{"".join(res_rows)}
</table>
<p class="note">当前物料下，双资源被 320 min 到料门挡住，末单仍约 {pc.get("parallel_current_end", 0):.1f} min；预齐套后双资源末单约 {pc.get("parallel_kitted_end", 0):.1f} min。换型技师从 1 名加到 2 名，末单仍为 {pc.get("two_technician_kitted_end", 0):.1f} min：当前瓶颈不是换型人力。结果不回写 PLC，也不代表现场增加第二台机器人。</p>
</section>"""
    staffing_html = ""
    st = mes.get("staffing") or {}
    if st.get("plans"):
        sc = st.get("comparison") or {}
        strow = []
        for plan in st["plans"]:
            t = plan["totals"]
            strow.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="num">{plan["resources"]}</td>'
                f'<td class="num">{t.get("handover_affected_orders", 0)}</td>'
                f'<td class="num">{t.get("handover_pause_min", 0):.1f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        staffing_html = f"""<section><h2>人员班次 · 交接黑窗</h2>
<div class="three">
<div class="layer"><div class="n">SINGLE / 无交接</div><div class="t">{sc.get("single_no_end", 0):.1f} min</div><div class="sub">0 延期 · 0 交接暂停</div></div>
<div class="layer"><div class="n">SINGLE / 班中交接 10 min</div><div class="t">{sc.get("single_handover_end", 0):.1f} min</div><div class="sub">延期 {sc.get("single_handover_late", "")} · 窗口溢出 {sc.get("single_handover_end", 0) - 384:.1f} min</div></div>
<div class="layer"><div class="n">DUAL / 班中交接 10 min</div><div class="t">{sc.get("dual_handover_end", 0):.1f} min</div><div class="sub">0 延期 · 交接前已完成</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>资源数</th><th>受影响单</th><th>交接暂停</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(strow)}
</table>
<p class="note">480 min 班次内 240 min 做一次 10 min 4 小时轮换交接。单资源 003 的加工跨过交接窗，末单从 {sc.get("single_no_end", 0):.1f} min 推到 {sc.get("single_handover_end", 0):.1f} min，延期由 {sc.get("single_no_late", "")} 变为 {sc.get("single_handover_late", "")}；双资源在 {sc.get("dual_no_end", 0):.1f} min 已完成，交接窗没有打到它。结果不回写 PLC，不代表真实班制或劳动法合规。</p>
</section>"""
    rush_html = ""
    rush = mes.get("rush_order") or {}
    if rush.get("plans"):
        rc = rush.get("comparison") or {}
        rr = []
        for plan in rush["plans"]:
            t = plan["totals"]
            rr.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="num">{plan["resources"]}</td>'
                f'<td class="num">{t["setup_min"]:.0f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        rush_html = f"""<section><h2>急单插入 · 单/双资源吸收能力</h2>
<div class="three">
<div class="layer"><div class="n">SINGLE / 无急单</div><div class="t">{rc.get("single_no_end", 0):.1f} min</div><div class="sub">0 延期 · 预齐套</div></div>
<div class="layer"><div class="n">SINGLE / 急单插入</div><div class="t">{rc.get("single_rush_end", 0):.1f} min</div><div class="sub">延期 {rc.get("single_rush_late", "")} · 急单 {rc.get("single_rush_row", {}).get("start", 0):.1f}–{rc.get("single_rush_row", {}).get("end", 0):.1f}</div></div>
<div class="layer"><div class="n">DUAL / 急单插入</div><div class="t">{rc.get("dual_rush_end", 0):.1f} min</div><div class="sub">0 延期 · 急单 {rc.get("dual_rush_row", {}).get("start", 0):.1f}–{rc.get("dual_rush_row", {}).get("end", 0):.1f}</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>资源数</th><th>换型</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(rr)}
</table>
<p class="note">WO-RUSH-006 在 120 min 释放、450 件 PLATE-01、due 230 min。双资源在 {rc.get("dual_rush_row", {}).get("end", 0):.1f} min 完成，0 延期；单资源急单也在 {rc.get("single_rush_row", {}).get("start", 0):.1f}–{rc.get("single_rush_row", {}).get("end", 0):.1f} min 完成，但把既有订单推到 {rc.get("single_rush_late", "")} 延期。结果不回写 PLC，不代表实际插单承诺。</p>
</section>"""
    disruption_html = ""
    disruption = mes.get("rush_disruption") or {}
    if disruption.get("plans"):
        dc = disruption.get("comparison") or {}
        dr = []
        for plan in disruption["plans"]:
            t = plan["totals"]
            dr.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="num">{plan["resources"]}</td>'
                f'<td class="num">{t["setup_min"]:.0f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        sw = "".join(
            f'<tr><td>{x["duration_min"]:.0f}</td>'
            f'<td>{x["fixed_late_orders"]} / {x["fixed_late_min"]:.1f}</td>'
            f'<td>{x["fixed_makespan_min"]:.1f}</td>'
            f'<td>{x["reroute_late_orders"]} / {x["reroute_late_min"]:.1f}</td>'
            f'<td>{x["reroute_makespan_min"]:.1f}</td></tr>'
            for x in disruption.get("sensitivity", []))
        disruption_html = f"""<section><h2>急单 + 设备故障 · 双资源还能不能吸收</h2>
<div class="three">
<div class="layer"><div class="n">NO FAULT</div><div class="t">{dc.get("no_fault_end", 0):.1f} min</div><div class="sub">0 延期 · 急单 CELL-01</div></div>
<div class="layer"><div class="n">FAULT 25 min / 固定派工</div><div class="t">{dc.get("fixed_end", 0):.1f} min</div><div class="sub">延期 {dc.get("fixed_late", "")} · 急单 {dc.get("fixed_rush_row", {}).get("start", 0):.1f}–{dc.get("fixed_rush_row", {}).get("end", 0):.1f}</div></div>
<div class="layer"><div class="n">FAULT 25 min / 改派 CELL-02</div><div class="t">{dc.get("reroute_end", 0):.1f} min</div><div class="sub">延期 {dc.get("reroute_late", "")} · 急单 {dc.get("reroute_rush_row", {}).get("start", 0):.1f}–{dc.get("reroute_rush_row", {}).get("end", 0):.1f}</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>资源数</th><th>换型</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(dr)}
</table>
<table style="margin-top:12px"><tr><th>CELL-01 停机 min</th><th>固定派工 延期</th><th>固定派工 末单</th><th>改派 延期</th><th>改派 末单</th></tr>
{sw}
</table>
<p class="note">CELL-01 在 150 min 停 25 min。固定派工下 005 被推到 206.1 min，急单顺延到 {dc.get("fixed_rush_row", {}).get("end", 0):.1f} min、延 {dc.get("fixed_rush_row", {}).get("late", 0):.1f} min；改派 CELL-02 时 003 已加工到 195.6 min，急单同属 PLATE-01，零换型接续到 {dc.get("reroute_rush_row", {}).get("end", 0):.1f} min，0 延期，末单只晚 {dc.get("reroute_delay_vs_no_fault", 0):.1f} min。结果不回写 PLC，不代表实际故障恢复承诺。</p>
</section>"""
    common_html = ""
    common = mes.get("common_cause") or {}
    if common.get("plans"):
        cc = common.get("comparison") or {}
        cr = []
        for plan in common["plans"]:
            t = plan["totals"]
            cr.append(
                f'<tr><td>{html.escape(plan["label"])}</td>'
                f'<td class="num">{plan["resources"]}</td>'
                f'<td class="num">{t["setup_min"]:.0f}</td>'
                f'<td class="num">{t["wall_clock_min"]:.1f}</td>'
                f'<td class="num">{t["late_orders"]} / {t["late_min"]:.1f}</td>'
                f'<td class="num">{t["oee_pct"]:.1f}%</td></tr>')
        cs = "".join(
            f'<tr><td>{x["duration_min"]:.0f}</td>'
            f'<td>{x["fixed_late_orders"]} / {x["fixed_late_min"]:.1f}</td><td>{x["fixed_makespan_min"]:.1f}</td>'
            f'<td>{x["reroute_late_orders"]} / {x["reroute_late_min"]:.1f}</td><td>{x["reroute_makespan_min"]:.1f}</td>'
            f'<td>{x["reserve_late_orders"]} / {x["reserve_late_min"]:.1f}</td><td>{x["reserve_makespan_min"]:.1f}</td></tr>'
            for x in common.get("sensitivity", []))
        common_html = f"""<section><h2>共因故障 · 改派路径为什么会失效</h2>
<div class="three">
<div class="layer"><div class="n">NO FAULT</div><div class="t">{cc.get("no_fault_end", 0):.1f} min</div><div class="sub">0 延期 · 急单 CELL-01</div></div>
<div class="layer"><div class="n">COMMON 25 min / 固定派工</div><div class="t">{cc.get("fixed_end", 0):.1f} min</div><div class="sub">延期 {cc.get("fixed_late", "")} · 急单 {cc.get("fixed_rush_row", {}).get("start", 0):.1f}–{cc.get("fixed_rush_row", {}).get("end", 0):.1f}</div></div>
<div class="layer"><div class="n">COMMON 25 min / 改派 CELL-02</div><div class="t">{cc.get("reroute_end", 0):.1f} min</div><div class="sub">延期 {cc.get("reroute_late", "")} · 急单 {cc.get("reroute_rush_row", {}).get("start", 0):.1f}–{cc.get("reroute_rush_row", {}).get("end", 0):.1f}</div></div>
</div>
<table style="margin-top:12px"><tr><th>方案</th><th>资源数</th><th>换型</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>
{"".join(cr)}
</table>
<table style="margin-top:12px"><tr><th>共因停机 min</th><th>固定 延期</th><th>固定 末单</th><th>改派 延期</th><th>改派 末单</th><th>预留 延期</th><th>预留 末单</th></tr>
{cs}
</table>
<p class="note">两台同时停 25 min 后，固定派工急单 {cc.get("fixed_rush_row", {}).get("start", 0):.1f}–{cc.get("fixed_rush_row", {}).get("end", 0):.1f} min、延 {cc.get("fixed_rush_row", {}).get("late", 0):.1f} min；改派 CELL-02 反而 {cc.get("reroute_rush_row", {}).get("start", 0):.1f}–{cc.get("reroute_rush_row", {}).get("end", 0):.1f} min、延 {cc.get("reroute_rush_row", {}).get("late", 0):.1f} min，因为 003 也被同一故障顺延。只有 90 min 预告并预留 CELL-02 才能 0 延期，代价是末单 {cc.get("reserve_end", 0):.1f} min，比无故障多 {cc.get("reserve_premium_vs_no_fault", 0):.1f} min。结果不回写 PLC，不代表实际故障恢复承诺。</p>
</section>"""
    scope_html = ""
    scope = mes.get("common_scope") or {}
    if scope.get("scopes"):
        sc_cards = "".join(
            f'<div class="layer"><div class="n">{html.escape(x["name"].upper())} · {x["duration_min"]:.0f} min</div>'
            f'<div class="t">{x["fixed_end"]:.1f} / {x["reroute_end"]:.1f} min</div>'
            f'<div class="sub">固定 {x["fixed_late_orders"]}/{x["fixed_late_min"]:.1f} · 改派 {x["reroute_late_orders"]}/{x["reroute_late_min"]:.1f}</div></div>'
            for x in scope["scopes"])
        sc_rows = "".join(
            f'<tr><td>{html.escape(x["label"])}</td><td>{x["duration_min"]:.0f}</td>'
            f'<td>{x["fixed_end"]:.1f}</td><td>{x["fixed_late_orders"]} / {x["fixed_late_min"]:.1f}</td>'
            f'<td>{x["reroute_end"]:.1f}</td><td>{x["reroute_late_orders"]} / {x["reroute_late_min"]:.1f}</td>'
            f'<td>{x["best"]}</td></tr>'
            for x in scope["scopes"])
        scope_html = f"""<section><h2>共因范围 · 什么决定改派还能不能活</h2>
<div class="three">{sc_cards}</div>
<table style="margin-top:12px"><tr><th>范围</th><th>停机</th><th>固定 末单</th><th>固定 延期</th><th>改派 末单</th><th>改派 延期</th><th>较优</th></tr>
{sc_rows}
</table>
<p class="note">同样 25 min 窗：网络/电源是资源范围，两台一起停，改派没有健康设备，固定派工反而更少延期；夹具是产品范围，只停 PLATE-01，CELL-01 的 PLATE-02 继续跑，急单等到 189.1 min 夹具已恢复，固定派工 0 延期。决定能不能恢复的不是停机时长，而是故障范围。结果不回写 PLC，不代表实际故障恢复承诺。</p>
</section>"""
    matrix_html = ""
    matrix = mes.get("recovery_matrix") or {}
    if matrix.get("comparison"):
        mc = matrix["comparison"]
        mr_cards = "".join(
            f'<div class="layer"><div class="n">{html.escape(r["scope"].upper())} · {r["scope_type"]}</div>'
            f'<div class="t">{r["due_first"]} / {r["flow_first"]}</div>'
            f'<div class="sub">保交期 {r["due_first"]}（{r["due_first_late"]:.1f} 延） · 保节拍 {r["flow_first"]}（{r["flow_first_end"]:.1f} min）</div></div>'
            for r in mc.get("recommendations", []))
        mr_rows = "".join(
            f'<tr><td>{html.escape(x["scope_label"])}</td><td>{html.escape(x["action_label"])}</td>'
            f'<td>{x["makespan_min"]:.1f}</td><td>{x["late_orders"]} / {x["late_min"]:.1f}</td>'
            f'<td>{x["oee_pct"]:.1f}%</td><td>{"✓" if x["pareto"] else ""}</td></tr>'
            for x in mc.get("matrix", []))
        matrix_html = f"""<section><h2>恢复策略矩阵 · 先判范围，再选目标</h2>
<div class="three">{mr_cards}</div>
<table style="margin-top:12px"><tr><th>范围</th><th>动作</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th><th>Pareto</th></tr>
{mr_rows}
</table>
<p class="note">{html.escape(mc.get("finding", ""))} 结果不回写 PLC，不代表实际故障恢复承诺。</p>
</section>"""
    split_html = ""
    split_doc = mes.get("split_recovery") or {}
    if split_doc.get("comparison"):
        sc = split_doc["comparison"]
        sp_cards = "".join(
            f'<div class="layer"><div class="n">{html.escape(x["scope"].upper())} · 拆批</div>'
            f'<div class="t">{x["makespan_min"]:.1f} min / {x["late_orders"]} 单·{x["late_min"]:.1f} min</div>'
            f'<div class="sub">{x["qty_cell1"]}+{x["qty_cell2"]} 件 · CELL-01 {x["cell1_end"]:.1f} · CELL-02 {x["cell2_end"]:.1f}</div></div>'
            for x in sc.get("split", []))
        sp_rows = "".join(
            f'<tr><td>{html.escape(x["scope_label"])}</td><td>{html.escape(x["action_label"])}</td>'
            f'<td>{x["makespan_min"]:.1f}</td><td>{x["late_orders"]} / {x["late_min"]:.1f}</td>'
            f'<td>{x["oee_pct"]:.1f}%</td><td>{"✓" if x["pareto"] else ""}</td></tr>'
            for x in sc.get("matrix", []))
        split_html = f"""<section><h2>拆批恢复 · 把急单摊到两条资源上</h2>
<div class="three">{sp_cards}</div>
<table style="margin-top:12px"><tr><th>范围</th><th>动作</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th><th>Pareto</th></tr>
{sp_rows}
</table>
<p class="note">{html.escape(sc.get("finding", ""))} 拆批按 10 件粒度、10%–90% 比例寻优；结果不回写 PLC，不代表实际拆批承诺。</p>
</section>"""
    overhead_html = ""
    overhead_doc = mes.get("split_overhead") or {}
    if overhead_doc.get("comparison"):
        oc = overhead_doc["comparison"]
        oh_cards = "".join(
            f'<div class="layer"><div class="n">{html.escape(x["scope"].upper())} · +4 min/批</div>'
            f'<div class="t">{x["makespan_min"]:.1f} min / {x["late_orders"]} 单·{x["late_min"]:.1f} min</div>'
            f'<div class="sub">对固定 {x["default_delta_end"]:+.1f} min / {x["default_delta_late"]:+.1f} min · 判定 {"拆批" if x["verdict"] == "split" else "固定"}</div></div>'
            for x in oc.get("at_default", []))
        oh_rows = "".join(
            f'<tr><td>{html.escape(x["scope_label"])}</td>'
            f'<td>{x["fixed_makespan"]:.1f} / {x["fixed_late"]:.1f}</td>'
            f'<td>{x["reserve_makespan"]:.1f} / 0.0</td>'
            f'<td>{x["split_makespan"]:.1f} / {x["split_late"]:.1f}</td>'
            f'<td>{x["default_makespan"]:.1f} / {x["default_late"]:.1f}</td>'
            f'<td>{x["late_headroom"]:.1f}</td><td>{"拆批" if x["verdict"] == "split" else "固定"}</td></tr>'
            for x in oc.get("headroom", []))
        overhead_html = f"""<section><h2>拆批固定开销 · 首件、追溯与搬运</h2>
<div class="three">{oh_cards}</div>
<table style="margin-top:12px"><tr><th>范围</th><th>固定 末单/延期</th><th>预留 末单/延期</th><th>拆批 h=0</th><th>拆批 h=4</th><th>延期阈值</th><th>默认判定</th></tr>
{oh_rows}
</table>
<p class="note">{html.escape(oc.get("finding", ""))} 默认 4 min/批 = 首件 2 + 追溯 1 + 搬运 1；结果不回写 PLC，不代表实际拆批成本承诺。</p>
</section>"""
    config_html = ""
    config_doc = mes.get("config_scan") or {}
    if config_doc.get("comparison"):
        cc = config_doc["comparison"]
        cur = cc["current"]
        setup5 = next(x for x in cc["setup_sensitivity"] if x["setup_min"] == 5.0)
        be4 = next(x for x in cc["breakeven"] if x["changeovers"] == 4)
        cfg_cards = (
            f'<div class="layer"><div class="n">CURRENT · 5,100 件 / 4 换型</div>'
            f'<div class="t">{cur["single_load_min"]:.1f} min 单台</div>'
            f'<div class="sub">超 384 min 共 {cur["single_over_min"]:.1f} · {cur["verdict"]}</div></div>'
            f'<div class="layer"><div class="n">IF SETUP 10 → 5 min</div>'
            f'<div class="t">{setup5["load_min"]:.1f} min 单台</div>'
            f'<div class="sub">余 {384 - setup5["load_min"]:.1f} min · {setup5["verdict"]}</div></div>'
            f'<div class="layer"><div class="n">BREAKEVEN · 4 换型</div>'
            f'<div class="t">{be4["single_max"]:,} 件/班</div>'
            f'<div class="sub">单台上限 · 双台 {be4["dual_max"]:,} 件/班</div></div>')
        cfg_rows = "".join(
            f'<tr><td>{x["changeovers"]}</td><td>{x["single_max"]:,}</td><td>{x["dual_max"]:,}</td></tr>'
            for x in cc["breakeven"])
        config_html = f"""<section><h2>配置拐点 · 先压换型，再买第二台</h2>
<div class="three">{cfg_cards}</div>
<table style="margin-top:12px"><tr><th>换型次数/班</th><th>单台上限（件/班）</th><th>双台上限（件/班）</th></tr>
{cfg_rows}
</table>
<p class="note">{html.escape(cc.get("finding", ""))} 只做 384 min 班次容量，不做设备价格/ROI；结果不回写 PLC。</p>
</section>"""
    yield_html = ""
    yield_doc = mes.get("yield_capacity") or {}
    if yield_doc.get("comparison"):
        yc = yield_doc["comparison"]
        cur = yc["current"]
        setup5 = next(x for x in yc["setup_sensitivity"] if x["setup_min"] == 5.0)
        be10 = yc["breakeven"]["setup10"]
        y_cards = (
            f'<div class="layer"><div class="n">5,100 良品 · 4 换型</div>'
            f'<div class="t">{cur["load_good_min"]:.1f} min 单台</div>'
            f'<div class="sub">放行口径 {cur["load_gross_min"]:.1f} · 隐藏 +{cur["hidden_gap_min"]:.1f} · 超 {cur["gap_over_shift_min"]:.1f}</div></div>'
            f'<div class="layer"><div class="n">SETUP 10 → 5 min</div>'
            f'<div class="t">{setup5["load_min"]:.1f} min 单台</div>'
            f'<div class="sub">仍差 {setup5["gap_min"]:.1f} min · FPY {cur["fpy_pct"]:.1f}%</div></div>'
            f'<div class="layer"><div class="n">SETUP 10 · FPY 100%</div>'
            f'<div class="t">{be10["good_max"]:,} 件良品</div>'
            f'<div class="sub">单台上限 · 仍低于 5,100 · 换型必须动</div></div>')
        y_rows = "".join(
            f'<tr><td>{x["setup_min"]:.0f}</td><td>{x["load_min"]:.1f}</td>'
            f'<td>{x["gap_min"]:.1f}</td><td>{x["verdict"]}</td></tr>'
            for x in yc["setup_sensitivity"])
        yield_html = f"""<section><h2>良品口径 · 5,100 件承诺不是 5,100 件放行</h2>
<div class="three">{y_cards}</div>
<table style="margin-top:12px"><tr><th>换型 min/次</th><th>单台负荷</th><th>缺口</th><th>判定</th></tr>
{y_rows}
</table>
<p class="note">{html.escape(yc.get("finding", ""))} 只做产能/质量口径校正，不做价格/ROI；结果不回写 PLC。</p>
</section>"""
    risk_html = ""
    risk_doc = mes.get("schedule_risk") or {}
    if risk_doc.get("plans"):
        by_risk = {p["name"]: p for p in risk_doc["plans"]}
        b = by_risk.get("balanced", risk_doc["plans"][0])
        ed = by_risk.get("edd", risk_doc["plans"][0])
        r_cards = (
            f'<div class="layer"><div class="n">DETERMINISTIC · 平衡序列</div>'
            f'<div class="t">{b["deterministic"]["load_min"]:.1f} min / {b["deterministic"]["late_orders"]} 单延期</div>'
            f'<div class="sub">0 延期是均值 · 不是承诺概率</div></div>'
            f'<div class="layer"><div class="n">5% 节拍波动 · 全单准时</div>'
            f'<div class="t">EDD {ed["risk"]["on_time_pct"]:.1f}% vs 平衡 {b["risk"]["on_time_pct"]:.1f}%</div>'
            f'<div class="sub">同一组扰动下配对比较</div></div>'
            f'<div class="layer"><div class="n">P95 最大延期</div>'
            f'<div class="t">EDD {ed["risk"]["p95_max_late_min"]:.1f} min</div>'
            f'<div class="sub">平衡 {b["risk"]["p95_max_late_min"]:.1f} min · 越短越稳</div></div>')
        r_rows = "".join(
            f'<tr><td>{html.escape(p["label"])}</td><td>{p["risk"]["on_time_pct"]:.1f}%</td>'
            f'<td>{p["risk"]["feasible_pct"]:.1f}%</td><td>{p["risk"]["expected_late_orders"]:.2f}</td>'
            f'<td>{p["risk"]["p95_max_late_min"]:.1f}</td><td>{p["risk"]["p95_load_min"]:.1f}</td></tr>'
            for p in risk_doc["plans"])
        risk_html = f"""<section><h2>排产鲁棒性 · 0 延期只是均值</h2>
<div class="three">{r_cards}</div>
<table style="margin-top:12px"><tr><th>序列</th><th>全单准时</th><th>负荷可行</th><th>期望延期单</th><th>P95 最大延期</th><th>P95 负荷</th></tr>
{r_rows}
</table>
<p class="note">{html.escape(risk_doc["comparison"].get("finding", ""))} 分布是演示假设，不回写 PLC。</p>
</section>"""
    promise_html = ""
    promise_doc = mes.get("promise_buffer") or {}
    if promise_doc.get("curve"):
        pb = promise_doc["comparison"]
        t90 = promise_doc["thresholds"]["target_90"]
        t95 = promise_doc["thresholds"]["target_95"]
        pb_cards = (
            f'<div class="layer"><div class="n">0 缓冲 · 5% 波动</div>'
            f'<div class="t">EDD {pb["zero_buffer_edd_pct"]:.1f}% vs 平衡 {pb["zero_buffer_balanced_pct"]:.1f}%</div>'
            f'<div class="sub">全单准时 · 不加 due 缓冲</div></div>'
            f'<div class="layer"><div class="n">90% 全单准时 · due 缓冲</div>'
            f'<div class="t">EDD {t90["edd_buffer_min"]:.1f} min</div>'
            f'<div class="sub">平衡 {t90["balanced_buffer_min"]:.1f} min · 少留 {t90["saving_vs_balanced_min"]:.1f} min</div></div>'
            f'<div class="layer"><div class="n">95% 全单准时 · due 缓冲</div>'
            f'<div class="t">EDD {t95["edd_buffer_min"]:.1f} min</div>'
            f'<div class="sub">平衡 {t95["balanced_buffer_min"]:.1f} min · 少留 {t95["saving_vs_balanced_min"]:.1f} min</div></div>')
        pb_rows = "".join(
            f'<tr><td>{x["buffer_min"]:.0f}</td><td>{x["edd_on_time_pct"]:.1f}%</td>'
            f'<td>{x["balanced_on_time_pct"]:.1f}%</td></tr>'
            for x in promise_doc["curve"])
        promise_html = f"""<section><h2>交期承诺缓冲 · 先改序列，再谈加缓冲</h2>
<div class="three">{pb_cards}</div>
<table style="margin-top:12px"><tr><th>due 缓冲 min</th><th>EDD</th><th>平衡序列</th></tr>
{pb_rows}
</table>
<p class="note">{html.escape(pb.get("finding", ""))} 分布是演示假设，不是合同 SLA。</p>
</section>"""
    ctp_html = ""
    ctp_doc = mes.get("ctp_quote") or {}
    if ctp_doc.get("curve"):
        q = ctp_doc["quote"]
        det = ctp_doc["deterministic"]
        req = ctp_doc["requested_service"]
        ctp_cards = (
            f'<div class="layer"><div class="n">确定性完工 · 看似可行</div>'
            f'<div class="t">{det["inquiry_end_min"]:.1f} min</div>'
            f'<div class="sub">离请求 due 还有 {det["inquiry_slack_min"]:.1f} min</div></div>'
            f'<div class="layer"><div class="n">请求 due 的全单准时</div>'
            f'<div class="t">{req["inquiry_on_time_pct"]:.1f}%</div>'
            f'<div class="sub">5% 节拍波动 · 不能按 90% 承诺</div></div>'
            f'<div class="layer"><div class="n">90% 服务建议报到</div>'
            f'<div class="t">{q["recommended_due_min"]} min</div>'
            f'<div class="sub">比请求晚 {q["gap_vs_requested_min"]:.0f} min</div></div>')
        key_due = (500, 520, 540, 560, 580, 600, 610, 620, 640)
        ctp_rows = "".join(
            f'<tr><td>{x["due_min"]:.0f}</td><td>{x["inquiry_on_time_pct"]:.1f}%</td>'
            f'<td>{x["existing_on_time_pct"]:.1f}%</td><td>{x["inquiry_end_p50_min"]:.1f}</td></tr>'
            for x in ctp_doc["curve"] if x["due_min"] in key_due)
        ctp_html = f"""<section><h2>交期承诺卡 · 511 min 完工不等于 540 min 能承诺</h2>
<div class="three">{ctp_cards}</div>
<table style="margin-top:12px"><tr><th>due min</th><th>新单全单准时</th><th>既有订单全单准时</th><th>新单 P50 完工</th></tr>
{ctp_rows}
</table>
<p class="note">{html.escape(q.get("verdict", ""))} 新单不插队；物料按齐套；500 次演示分布，不是合同 SLA。</p>
</section>"""
    insertion_html = ""
    ins_doc = mes.get("insertion_cost") or {}
    if ins_doc.get("positions"):
        ic = ins_doc["comparison"]
        ins_cards = (
            f'<div class="layer"><div class="n">due 480 与既有 0 延期</div>'
            f'<div class="t">不能同时成立</div>'
            f'<div class="sub">不插队最早 {ic["no_harm_due_min"]:.1f} min 完工 · 新单晚 {ic["gap_vs_requested_min"]:.1f}</div></div>'
            f'<div class="layer"><div class="n">不插队 · 新单 / 既有准时</div>'
            f'<div class="t">{ic["tail"]["inquiry_on_time_pct"]:.1f}% / {ic["tail"]["existing_on_time_pct"]:.1f}%</div>'
            f'<div class="sub">保既有订单，牺牲新单</div></div>'
            f'<div class="layer"><div class="n">同族插 003 后 · 新单 / 既有准时</div>'
            f'<div class="t">{ic["same_family"]["inquiry_on_time_pct"]:.1f}% / {ic["same_family"]["existing_on_time_pct"]:.1f}%</div>'
            f'<div class="sub">WO-004 延 {ic["same_family"]["existing_late_min"]:.1f} min · 省 {ic["same_family_setup_saving_min"]:.1f} min 换型</div></div>')
        ins_rows = "".join(
            f'<tr><td>{x["label"]}</td><td>{x["deterministic"]["inquiry_late_min"]:.1f}</td>'
            f'<td>{x["deterministic"]["existing_late_orders"]}</td>'
            f'<td>{x["deterministic"]["existing_late_min"]:.1f}</td>'
            f'<td>{x["robust"]["inquiry_on_time_pct"]:.1f}%</td>'
            f'<td>{x["robust"]["existing_on_time_pct"]:.1f}%</td></tr>'
            for x in ins_doc["positions"])
        insertion_html = f"""<section><h2>插单代价卡 · 480 min 急单要牺牲谁</h2>
<div class="three">{ins_cards}</div>
<table style="margin-top:12px"><tr><th>策略</th><th>新单延期</th><th>既有延期单数</th><th>既有延期分钟</th><th>新单准时</th><th>既有准时</th></tr>
{ins_rows}
</table>
<p class="note">{html.escape(ic.get("recommendation", ""))} 不拆批、不加班；500 次演示分布，不是合同 SLA。</p>
</section>"""
    material_html = ""
    mat_doc = mes.get("material_promise") or {}
    if mat_doc.get("curve"):
        mc = mat_doc["comparison"]
        md = mat_doc["deterministic"]
        mat_cards = (
            f'<div class="layer"><div class="n">标称 320 min 到料 · 全单准时</div>'
            f'<div class="t">{mc["nominal_on_time_pct"]:.1f}%</div>'
            f'<div class="sub">确定性 0 延 · 物料等待 {md["nominal"]["material_wait_min"]:.0f} min</div></div>'
            f'<div class="layer"><div class="n">提前到料 · 最好准时</div>'
            f'<div class="t">{mc["best_on_time_pct"]:.1f}%</div>'
            f'<div class="sub">到料中心 {mc["best_center_min"]:.0f} min · 仍不到 90%</div></div>'
            f'<div class="layer"><div class="n">确定性 0 延期最晚到料</div>'
            f'<div class="t">{md["latest_zero_late_receipt_min"]} min</div>'
            f'<div class="sub">只比标称多 {md["buffer_vs_nominal_min"]} min</div></div>')
        mat_rows = "".join(
            f'<tr><td>{x["center_min"]:.0f}</td><td>{x["on_time_pct"]:.1f}%</td>'
            f'<td>{x["avg_wait_min"]:.1f}</td><td>{x["p95_wait_min"]:.1f}</td>'
            f'<td>{x["p95_late_min"]:.1f}</td></tr>'
            for x in mat_doc["curve"])
        material_html = f"""<section><h2>来料承诺窗口 · 提前到料也买不到 90%</h2>
<div class="three">{mat_cards}</div>
<table style="margin-top:12px"><tr><th>到料中心 min</th><th>全单准时</th><th>平均等待</th><th>P95 等待</th><th>P95 延期</th></tr>
{mat_rows}
</table>
<p class="note">{html.escape(mc.get("finding", ""))} 单班承诺，不排第二班；500 次演示分布，不是供应商考核。</p>
</section>"""
    rework_html = ""
    rw_doc = mes.get("rework_promise") or {}
    if rw_doc.get("cases"):
        rd = rw_doc["cases"][2]
        th = rw_doc["thresholds"]
        rework_html = f"""<section><h2>返修清尾 · 良品口径没算的第二块产能</h2>
<div class="three">
<div class="layer"><div class="n">返修件数</div>
<div class="t">{rw_doc['cases'][0]['rework_units']}</div>
<div class="sub">按 3/143 返修事件外推</div></div>
<div class="layer"><div class="n">单工位 4 min/件</div>
<div class="t">{rd['load_min']:.0f} min</div>
<div class="sub">超单班 {rd['over_min']:.0f} min</div></div>
<div class="layer"><div class="n">单工位压进班内上限</div>
<div class="t">{th['max_rework_min_per_pc']:.2f} min/件</div>
<div class="sub">或返修率 ≤ {th['max_rework_share_pct']:.2f}%</div></div>
</div>
<table style="margin-top:12px"><tr><th>min/件</th><th>返修件</th><th>负荷 min</th><th>班内可做件</th><th>缺口件</th><th>判定</th></tr>
{''.join(f"<tr><td>{x['rework_min_per_pc']:.0f}</td><td>{x['rework_units']}</td><td>{x['load_min']:.1f}</td><td>{x['capacity_units_per_shift']}</td><td>{x['short_units']}</td><td>{'可行' if x['fit_in_shift'] else '超班 ' + str(x['over_min'])}</td></tr>" for x in rw_doc['cases'])}
</table>
<p class="note">{html.escape(rw_doc.get("finding", ""))} 返修节拍是扫描参数，不是设备实测。</p>
</section>"""
    maint_html = ""
    mw_doc = mes.get("maintenance_window") or {}
    if mw_doc.get("positions"):
        me = mw_doc["early"]; mt = mw_doc["tail"]; md = mw_doc["dual_early"]
        mrows = "".join(
            f"<tr><td>{x['at_min']:.0f}</td><td>{x['late_orders']}</td><td>{x['late_min']:.1f}</td>"
            f"<td>{x['wall_clock_min']:.1f}</td><td>{x['overtime_min']:.1f}</td></tr>"
            for x in mw_doc["positions"])
        drows = "".join(
            f"<tr><td>{x['duration_min']:.0f}</td><td>{x['early']['late_orders']} / {x['early']['late_min']:.1f}</td>"
            f"<td>{x['tail']['late_orders']} / {x['tail']['late_min']:.1f}</td>"
            f"<td>{x['tail']['wall_clock_min']:.1f}</td></tr>"
            for x in mw_doc["duration_scan"])
        maint_html = f"""<section><h2>计划维护窗口 · 30 min 插在哪不伤交期</h2>
<div class="three">
<div class="layer"><div class="n">班前插入 · 延期</div>
<div class="t">{me['late_orders']} 单 / {me['late_min']:.0f} min</div>
<div class="sub">{', '.join(me['late_order_ids']) or '无'}</div></div>
<div class="layer"><div class="n">最早不伤交期起点</div>
<div class="t">{mw_doc['clean_start_min']} min</div>
<div class="sub">末单 {mt['wall_clock_min']:.1f} min</div></div>
<div class="layer"><div class="n">单资源班后代价</div>
<div class="t">{mt['overtime_min']:.1f} min</div>
<div class="sub">双资源同停 {md['wall_clock_min']:.1f} min / 0 延</div></div>
</div>
<table style="margin-top:12px"><tr><th>维护起点 min</th><th>延期单</th><th>延期 min</th><th>末单 min</th><th>班后 min</th></tr>{mrows}</table>
<h3 style="font-size:14px;color:#9fd0ff;margin:14px 0 6px">维护时长边界</h3>
<table><tr><th>维护 min</th><th>班前：延期单/min</th><th>尾段：延期单/min</th><th>尾段末单</th></tr>{drows}</table>
<p class="note">{html.escape(mw_doc.get("finding", ""))} 维护窗内完全停机，不回写 PLC。</p>
</section>"""
    matq_html = ""
    mq_doc = mes.get("material_quantity") or {}
    if mq_doc.get("cases"):
        th = mq_doc["thresholds"]
        qrows = "".join(
            f"<tr><td>{x['receipt_qty']:,}</td><td>{x['available_qty']:,}</td>"
            f"<td>{x['short_good_qty']}</td><td>{x['fill_rate_pct']:.1f}%</td>"
            f"<td>{x['safety_remaining_qty']}</td><td>{'是' if x['meets_good_demand'] else '否'}</td></tr>"
            for x in mq_doc["cases"])
        matq_html = f"""<section><h2>物料数量门 · 按 BOM 买够，不等于能交够良品</h2>
<div class="three">
<div class="layer"><div class="n">按 BOM 到料</div>
<div class="t">{th['bom_receipt_qty']:,} 套</div>
<div class="sub">安全库存只剩 {th['safety_at_bom_qty']} 套</div></div>
<div class="layer"><div class="n">保住 200 套安全库存</div>
<div class="t">≥{th['receipt_for_full_safety_qty']:,} 套</div>
<div class="sub">良品口径要含质量损耗</div></div>
<div class="layer"><div class="n">只保订单最低到料</div>
<div class="t">{th['receipt_for_order_only_qty']:,} 套</div>
<div class="sub">低于此开始缺交</div></div>
</div>
<table style="margin-top:12px"><tr><th>到料套数</th><th>可用总数</th><th>良品缺口</th><th>满足率</th><th>安全库存剩余</th><th>交满</th></tr>{qrows}</table>
<p class="note">{html.escape(mq_doc.get("finding", ""))} 只算数量账，不做到货时间。</p>
</section>"""
    qgate_html = ""
    qg_doc = mes.get("quality_gate_staffing") or {}
    if qg_doc.get("cases"):
        qc = qg_doc["action_counts"]
        qrows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['load_min']:.1f}</td>"
            f"<td>{x['staff_required']}</td><td>{x['utilization_pct']:.1f}%</td>"
            f"<td>{'是' if x['fits_one_shift'] else '否'}</td></tr>"
            for x in qg_doc["cases"])
        srows = "".join(
            f"<tr><td>{x['label']}</td><td>{x['load_min']:.1f}</td>"
            f"<td>{x['staff_required']}</td><td>{x['utilization_pct']:.1f}%</td></tr>"
            for x in qg_doc["sensitivity"])
        qgate_html = f"""<section><h2>AOI 质量门 · AI 初筛之后还要几个人</h2>
<div class="three">
<div class="layer"><div class="n">REVIEW 复判</div>
<div class="t">{qc['review']} 次</div>
<div class="sub">2 min/件 → {qg_doc['cases'][0]['staff_required']} 人</div></div>
<div class="layer"><div class="n">REJECT 拒收确认</div>
<div class="t">{qc['reject']} 次</div>
<div class="sub">1 min/件</div></div>
<div class="layer"><div class="n">ESCAPE 逃逸追溯</div>
<div class="t">{qc['escape']} 次</div>
<div class="sub">5 min/件</div></div>
</div>
<table style="margin-top:12px"><tr><th>口径</th><th>人工 min</th><th>复核员</th><th>利用率</th><th>单人可完成</th></tr>{qrows}</table>
<h3 style="font-size:14px;color:#9fd0ff;margin:14px 0 6px">复判时长敏感性（含拒收+逃逸）</h3>
<table><tr><th>复判节拍</th><th>人工 min</th><th>复核员</th><th>利用率</th></tr>{srows}</table>
<p class="note">{html.escape(qg_doc.get("finding", ""))} 比例来自 626 件 OOF，不是产线抽检。</p>
</section>"""
    teep_html = ""
    tp_doc = mes.get("teep_capacity") or {}
    if tp_doc.get("scan"):
        t = tp_doc["teep"]; sm = tp_doc["single_machine"]
        trows = "".join(
            f"<tr><td>{x['planned_stop_min']:.1f}</td><td>{x['available_min']:.1f}</td>"
            f"<td>{x['over_min']:.1f}</td><td>{'是' if x['single_feasible'] else '否'}</td>"
            f"<td>{x['teep_pct']:.1f}%</td><td>{x['output_capacity_pcs']:,}</td>"
            f"<td>{x['short_pcs']}</td></tr>"
            for x in tp_doc["scan"])
        teep_html = f"""<section><h2>TEEP · OEE 94.6% 之外，24.4% 的班次去哪了</h2>
<div class="three">
<div class="layer"><div class="n">OEE（384 min 口径）</div>
<div class="t">{t['oee_pct']:.1f}%</div>
<div class="sub">可用时间内的效率</div></div>
<div class="layer"><div class="n">TEEP（480 min 口径）</div>
<div class="t">{t['teep_pct']:.1f}%</div>
<div class="sub">整班日历时间内的效率</div></div>
<div class="layer"><div class="n">单台差多少</div>
<div class="t">{sm['over_min']:.1f} min</div>
<div class="sub">计划停机压到 {sm['stop_needed_min']:.1f} min 即可</div></div>
</div>
<table style="margin-top:12px"><tr><th>计划停机 min</th><th>可用 min</th><th>超时 min</th><th>单台可行</th><th>TEEP</th><th>产出能力</th><th>缺口</th></tr>{trows}</table>
<p class="note">{html.escape(tp_doc.get("finding", ""))} TEEP 用 baseline OEE 比例外推，压停机后 OEE 是否保持要用实际班次验证。</p>
</section>"""
    mix_html = ""
    mx_doc = mes.get("mix_capacity") or {}
    if mx_doc.get("scenarios"):
        r = mx_doc["range"]
        mrows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['run_min']:.1f}</td>"
            f"<td>{x['setup_min']:.1f}</td><td>{x['load_min']:.1f}</td>"
            f"<td>{x['slack_min']:.1f}</td><td>{x['over_min']:.1f}</td>"
            f"<td>{'是' if x['fits'] else '否'}</td></tr>"
            for x in mx_doc["scenarios"])
        mix_html = f"""<section><h2>产品组合产能 · 同样 5,100 件，差 46.2 min</h2>
<div class="three">
<div class="layer"><div class="n">纯运行最短</div>
<div class="t">{r['run_min_min']:.1f} min</div>
<div class="sub">全 PLATE-03 薄板</div></div>
<div class="layer"><div class="n">纯运行最长</div>
<div class="t">{r['run_min_max']:.1f} min</div>
<div class="sub">全 PLATE-02 加厚板</div></div>
<div class="layer"><div class="n">组合摆幅</div>
<div class="t">{r['run_swing_min']:.1f} min</div>
<div class="sub">同一批量、同一台设备</div></div>
</div>
<table style="margin-top:12px"><tr><th>组合</th><th>运行 min</th><th>换型 min</th><th>负荷 min</th><th>余量 min</th><th>超时 min</th><th>单班可行</th></tr>{mrows}</table>
<p class="note">{html.escape(mx_doc.get("finding", ""))} 组合按最优换型顺序；实际排产还要看 due。</p>
</section>"""
    evidence_html = ""
    ev_doc = mes.get("evidence_length") or {}
    if ev_doc.get("sample_scan"):
        it = ev_doc["interval"]
        erows = "".join(
            f"<tr><td>±{x['margin_pp']:.2f} pp</td><td>{x['sample_pcs']:,}</td>"
            f"<td>{x['minutes']:.0f}</td><td>{x['shifts']:.2f}</td></tr>"
            for x in ev_doc["sample_scan"])
        evidence_html = f"""<section><h2>验收证据长度 · 600 s 能把 OEE 94.6% 说到多准</h2>
<div class="three">
<div class="layer"><div class="n">FPY 95% 区间</div>
<div class="t">{it['fpy_low_pct']:.1f}–{it['fpy_high_pct']:.1f}%</div>
<div class="sub">±{it['fpy_half_width_pp']:.2f} pp</div></div>
<div class="layer"><div class="n">OEE 95% 区间</div>
<div class="t">{it['oee_low_pct']:.1f}–{it['oee_high_pct']:.1f}%</div>
<div class="sub">±{it['oee_half_width_pp']:.2f} pp</div></div>
<div class="layer"><div class="n">当前样本</div>
<div class="t">{ev_doc['source']['n']} 件</div>
<div class="sub">600 s / 143 件</div></div>
</div>
<table style="margin-top:12px"><tr><th>FPY 误差目标</th><th>样本件数</th><th>分钟</th><th>等效班次</th></tr>{erows}</table>
<p class="note">{html.escape(ev_doc.get("finding", ""))} 只对质量项做区间；可用率、性能来自时间账，未计入抽样误差。</p>
</section>"""
    release_html = ""
    rl_doc = mes.get("release_policy") or {}
    if rl_doc.get("policies"):
        rrows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['peak_wip_pcs']:,}</td>"
            f"<td>{x['avg_wip_pcs']:,.0f}</td><td>{x['wip_time_pcs_min']:,.0f}</td>"
            f"<td>{x['avg_queue_wait_min']:.1f}</td><td>{x['makespan_min']:.1f}</td>"
            f"<td>{x['late_orders']}</td></tr>"
            for x in rl_doc["policies"])
        rc = rl_doc["comparison"]
        release_html = f"""<section><h2>释放策略 · 一次投 4 单，平均在制 2,530 件</h2>
<div class="three">
<div class="layer"><div class="n">push 平均 WIP</div>
<div class="t">{rl_doc['policies'][0]['avg_wip_pcs']:,.0f} 件</div>
<div class="sub">峰值 {rl_doc['policies'][0]['peak_wip_pcs']:,}</div></div>
<div class="layer"><div class="n">CONWIP=2 平均 WIP</div>
<div class="t">{rl_doc['policies'][1]['avg_wip_pcs']:,.0f} 件</div>
<div class="sub">只降 {rc['cap2_vs_push_wip_pct']:.1f}%</div></div>
<div class="layer"><div class="n">开工投放平均 WIP</div>
<div class="t">{rl_doc['policies'][2]['avg_wip_pcs']:,.0f} 件</div>
<div class="sub">降 {rc['avg_wip_reduction_pct']:.1f}%</div></div>
</div>
<table style="margin-top:12px"><tr><th>策略</th><th>峰值 WIP</th><th>平均 WIP</th><th>WIP-time</th><th>平均排队 min</th><th>makespan</th><th>延期单</th></tr>{rrows}</table>
<p class="note">{html.escape(rl_doc.get("finding", ""))} WIP 按“已释放未完工”计，加工期间线性消耗。</p>
</section>"""
    roi_html = ""
    roi_doc = mes.get("capacity_roi") or {}
    if roi_doc.get("cases"):
        buy, stop = roi_doc["cases"]
        rc = roi_doc["comparison"]
        d_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['incremental_pcs_per_shift']:,}</td>"
            f"<td>{x['payback_months']:.1f}</td><td>{'是' if x['within_24m'] else '否'}</td></tr>"
            for x in roi_doc["demand_scan"][:5])
        m_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['annual_net_cny']:,.0f}</td>"
            f"<td>{x['payback_months'] if x['payback_months'] is not None else '不回收'}</td></tr>"
            for x in roi_doc["margin_scan"][:5])
        roi_html = f"""<section><h2>产能投资回收 · 第二台 49.7 个月，先压停机 1.8 个月</h2>
<div class="three">
<div class="layer"><div class="n">第二台回收期</div>
<div class="t">{buy['payback_months']:.1f} 个月</div>
<div class="sub">45 万 · 毛利 3 元/件 · 单班</div></div>
<div class="layer"><div class="n">先压计划停机</div>
<div class="t">{stop['payback_months']:.1f} 个月</div>
<div class="sub">2 万 · 回收 12.6 min</div></div>
<div class="layer"><div class="n">24 个月门槛</div>
<div class="t">{rc['demand_for_24m']:,} 件/班</div>
<div class="sub">比单台多 {rc['incremental_for_24m']} 件</div></div>
</div>
<table style="margin-top:12px"><tr><th>需求</th><th>增量件/班</th><th>回收月</th><th>≤24 个月</th></tr>{d_rows}</table>
<div class="two" style="margin-top:12px">
<div><table><tr><th>毛利</th><th>年净贡献</th><th>回收月</th></tr>{m_rows}</table></div>
<div><p class="note">{html.escape(roi_doc.get("finding", ""))}</p></div>
</div>
<p class="note">45 万设备、2.7 万/年维护、3 元/件毛利、250 天/年都是演示假设；只算增量产能贡献，不含税/折旧/融资/ramp-up。</p>
</section>"""
    ml_html = ""
    ml_doc = mes.get("min_lot") or {}
    if ml_doc.get("products"):
        prods = ml_doc["products"]
        c_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['setup_min']}</td>"
            f"<td>{x['break_even_pcs']}</td><td>{x['contribution_cny']:,.0f}</td>"
            f"<td>{x['setup_opportunity_cny']:,.0f}</td><td>{x['net_cny']:,.0f}</td>"
            f"<td>{'是' if x['above_break_even'] else '否'}</td></tr>"
            for x in ml_doc["cases"])
        ml_html = f"""<section><h2>最小批量 · 换型 10 min 等于 143 件</h2>
<div class="three">
<div class="layer"><div class="n">PLATE-01 门槛</div>
<div class="t">{prods[0]['break_even_pcs']} 件</div>
<div class="sub">10 min × 858 UPH</div></div>
<div class="layer"><div class="n">PLATE-02 门槛</div>
<div class="t">{prods[1]['break_even_pcs']} 件</div>
<div class="sub">10 min × 795 UPH</div></div>
<div class="layer"><div class="n">PLATE-03 门槛</div>
<div class="t">{prods[2]['break_even_pcs']} 件</div>
<div class="sub">10 min × 903 UPH</div></div>
</div>
<table style="margin-top:12px"><tr><th>样例订单</th><th>换型 min</th><th>门槛件</th><th>毛利</th><th>机会成本</th><th>净贡献</th><th>过门槛</th></tr>{c_rows}</table>
<p class="note">{html.escape(ml_doc.get("finding", ""))} 只算换型占用的产能机会成本，不含材料/人工/能耗/质量损失；3 元/件是演示毛利。</p>
</section>"""
    lp_html = ""
    lp_doc = mes.get("loss_portfolio") or {}
    if lp_doc.get("levers"):
        lp_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['loss_min']:.1f}</td>"
            f"<td>{x['recovered_pcs_per_shift']}</td><td>{x['annual_contribution_cny']:,.0f}</td>"
            f"<td>{x['max_capex_12m_cny']/10000:.1f} 万</td></tr>"
            for x in lp_doc["levers"])
        lp_html = f"""<section><h2>OEE 损失回收顺序 · 先停机，再性能</h2>
<div class="three">
<div class="layer"><div class="n">计划停机可回收</div>
<div class="t">{lp_doc['loss_minutes']['planned_stop']:.1f} min</div>
<div class="sub">约 {lp_doc['levers'][0]['recovered_pcs_per_shift']} 件/班</div></div>
<div class="layer"><div class="n">性能损失</div>
<div class="t">{lp_doc['loss_minutes']['performance']:.1f} min</div>
<div class="sub">约 {lp_doc['levers'][1]['recovered_pcs_per_shift']} 件/班</div></div>
<div class="layer"><div class="n">可用率损失</div>
<div class="t">{lp_doc['loss_minutes']['availability']:.1f} min</div>
<div class="sub">约 {next(x for x in lp_doc['levers'] if x['key']=='availability')['recovered_pcs_per_shift']} 件/班</div></div>
</div>
<table style="margin-top:12px"><tr><th>杠杆</th><th>损失 min</th><th>可回收件/班</th><th>年贡献</th><th>12 个月报价上限</th></tr>{lp_rows}</table>
<p class="note">{html.escape(lp_doc.get("finding", ""))} 报价低于上限，12 个月内回本；不含维护/折旧/融资/ramp-up。</p>
</section>"""
    fr_html = ""
    fr_doc = mes.get("data_freshness") or {}
    if fr_doc.get("layers"):
        fr_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{html.escape(x['period_label'])}</td>"
            f"<td>{x['max_stale_pieces']:,}</td><td>{x['share_of_shift_pct']:.2f}%</td>"
            f"<td>{html.escape(x['decision'])}</td><td>{'是' if x['can_stop_line'] else '否'}</td></tr>"
            for x in fr_doc["layers"])
        fr_html = f"""<section><h2>数据新鲜度 · 看板 5 s = 72 件</h2>
<div class="three">
<div class="layer"><div class="n">PLC 10 ms</div>
<div class="t">{fr_doc['layers'][0]['max_stale_pieces']} 件</div>
<div class="sub">控制/联锁</div></div>
<div class="layer"><div class="n">MQTT 1 s</div>
<div class="t">{fr_doc['layers'][2]['max_stale_pieces']} 件</div>
<div class="sub">信息层遥测</div></div>
<div class="layer"><div class="n">看板 5 s</div>
<div class="t">{fr_doc['layers'][3]['max_stale_pieces']} 件</div>
<div class="sub">监督/追溯</div></div>
</div>
<table style="margin-top:12px"><tr><th>层</th><th>周期</th><th>可能流过件数</th><th>占整班</th><th>用途</th><th>能停机</th></tr>{fr_rows}</table>
<p class="note">{html.escape(fr_doc.get("finding", ""))} 件数按 858 UPH 封顶单班 5,100 件；安全功能必须由安全回路/安全 PLC 完成。</p>
</section>"""
    we_html = ""
    we_doc = mes.get("wip_exposure") or {}
    if we_doc.get("policies"):
        we_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['avg_wip_pcs']:,.0f}</td>"
            f"<td>{x['suspect_pcs']:,}</td><td>{x['containment_min']:.0f}</td>"
            f"<td>{x['inventory_value_cny']:,.0f}</td><td>{x['carrying_cost_cny_per_year']:,.0f}</td></tr>"
            for x in we_doc["policies"])
        wc = we_doc["comparison"]
        we_html = f"""<section><h2>在制暴露 · WIP 2,530→656，隔离半径也降 74%</h2>
<div class="three">
<div class="layer"><div class="n">质量隔离半径</div>
<div class="t">{wc['suspect_reduction_pcs']:,} 件</div>
<div class="sub">push {we_doc['policies'][0]['suspect_pcs']:,} → pull {we_doc['policies'][2]['suspect_pcs']:,}</div></div>
<div class="layer"><div class="n">追溯时间</div>
<div class="t">{wc['containment_reduction_min']:.0f} min</div>
<div class="sub">{we_doc['policies'][0]['containment_min']:.0f} → {we_doc['policies'][2]['containment_min']:.0f} min</div></div>
<div class="layer"><div class="n">释放资金</div>
<div class="t">{wc['freed_inventory_value_cny']/10000:.1f} 万</div>
<div class="sub">年省利息 {wc['saved_carrying_cost_cny_per_year']/10000:.1f} 万</div></div>
</div>
<table style="margin-top:12px"><tr><th>策略</th><th>平均 WIP</th><th>隔离件数</th><th>追溯 min</th><th>库存价值</th><th>年持有成本</th></tr>{we_rows}</table>
<p class="note">{html.escape(we_doc.get("finding", ""))} 12 元/件、18%/年是演示假设；suspect 按平均 WIP 全量计入，是最坏情况。</p>
</section>"""
    pm_html = ""
    pm_doc = mes.get("pm_policy") or {}
    if pm_doc.get("optimal"):
        def _pm_rows(items):
            out = []
            for x in items:
                label = "事后维修" if x["interval_h"] is None else f"{x['interval_h']:.0f} h"
                out.append(
                    f"<tr><td>{label}</td><td>{x['pm_per_year']:.1f}</td>"
                    f"<td>{x['failures_per_year']:.2f}</td><td>{x['stops_per_year']:.1f}</td>"
                    f"<td>{x['availability_pct']:.2f}%</td>"
                    f"<td>{x['cost_rate_cny_per_h']:.2f}</td>"
                    f"<td>{x['annual_cost_cny']:,.0f}</td></tr>")
            return "".join(out)

        pm_rows = _pm_rows(pm_doc["intervals"] + [pm_doc["run_to_failure"]])
        op, cu = pm_doc["optimal"], pm_doc["current"]
        pc = pm_doc["comparison"]
        pm_html = f"""<section><h2>PM 周期优化 · 72 h 一保不如 135 h</h2>
<div class="three">
<div class="layer"><div class="n">现行 72 h</div>
<div class="t">{cu['annual_cost_cny']/10000:.1f} 万/年</div>
<div class="sub">可用率 {cu['availability_pct']:.2f}% · {cu['pm_per_year']:.0f} 次保养/年</div></div>
<div class="layer"><div class="n">最优 {op['interval_h']:.0f} h</div>
<div class="t">{op['annual_cost_cny']/10000:.1f} 万/年</div>
<div class="sub">可用率 {op['availability_pct']:.2f}% · 年停 {op['stops_per_year']:.0f} 次</div></div>
<div class="layer"><div class="n">一年省</div>
<div class="t">{pc['saving_cny_per_year']/10000:.1f} 万</div>
<div class="sub">少停 {pc['stops_reduction_per_year']:.0f} 次 · 故障多 {pc['failure_increase_per_year']:.1f} 次</div></div>
</div>
<table style="margin-top:12px"><tr><th>策略</th><th>保养/年</th><th>故障/年</th><th>停机/年</th><th>可用率</th><th>元/h</th><th>年成本</th></tr>{pm_rows}</table>
<p class="note">{html.escape(pm_doc.get('finding', ''))} β={pm_doc['assumptions']['beta']}、η={pm_doc['assumptions']['eta_h']:.0f} h、故障 1.5 万/次、保养 1,500 元/次是演示假设；真实周期要用维修记录拟合，不能照抄 135 h。</p>
</section>"""
    sp_html = ""
    sp_doc = mes.get("shift_pattern") or {}
    if sp_doc.get("patterns"):
        sp_rows = "".join(
            f"<tr><td>{x['shifts']} 班</td><td>{x['capacity_pcs_per_day']:,.0f}</td>"
            f"<td>{x['capacity_ratio_vs_single']:.2f}×</td>"
            f"<td>{x['handoff_loss_pcs']:.0f}</td><td>{x['night_loss_pcs']:.0f}</td>"
            f"<td>{x['maintenance_loss_pcs']:.0f}</td>"
            f"<td>{x['labor_cny_per_day']:,.0f}</td><td>{x['cost_cny_per_day']:,.0f}</td>"
            f"<td>{x['unit_cost_at_capacity']:.3f}</td></tr>"
            for x in sp_doc["patterns"])
        sc = sp_doc["comparison"]
        sp_html = f"""<section><h2>班次模式 · 三班不是三倍，双班最便宜</h2>
<div class="three">
<div class="layer"><div class="n">三班产能</div>
<div class="t">{sp_doc['patterns'][2]['capacity_pcs_per_day']:,.0f} 件/日</div>
<div class="sub">单班的 {sc['capacity_ratio_3v1']:.2f} 倍，不是 3 倍</div></div>
<div class="layer"><div class="n">单位成本 单/双/三</div>
<div class="t">{sp_doc['patterns'][0]['unit_cost_at_capacity']:.3f} / {sp_doc['patterns'][1]['unit_cost_at_capacity']:.3f} / {sp_doc['patterns'][2]['unit_cost_at_capacity']:.3f}</div>
<div class="sub">元/件；双班最低，三班回升 {sc['unit_cost_gap_3v2_pct']:.1f}%</div></div>
<div class="layer"><div class="n">需求错配</div>
<div class="t">{sc['mismatch_unit_cost']:.2f} 元/件</div>
<div class="sub">{sc['mismatch_demand']:,.0f} 件/日开三班，是单班的 {sc['mismatch_vs_single']:.1f} 倍</div></div>
</div>
<table style="margin-top:12px"><tr><th>班次</th><th>净产能</th><th>倍数</th><th>交接损失</th><th>夜班损失</th><th>维护损失</th><th>人工/日</th><th>日成本</th><th>单位成本</th></tr>{sp_rows}</table>
<p class="note">{html.escape(sp_doc.get('finding', ''))} 单班 4,919 件、4 人/班、30 元/人·时、夜班 +20%、折旧 300 元/日均为演示假设；不含加班、外协、招聘周期与夜班长期健康成本。</p>
</section>"""
    sa_html = ""
    sa_doc = mes.get("incoming_sampling") or {}
    if sa_doc.get("oc"):
        oc_rows = "".join(
            f"<tr><td>{x['defect_pct']:.1f}%</td><td>{x['pa_pct']:.1f}%</td>"
            f"<td>{x['aoq_pct']:.2f}%</td><td>{x['ati_pcs']:.0f}</td>"
            f"<td>{x['escapes_per_lot']:.1f}</td></tr>"
            for x in sa_doc["oc"])
        pl_rows = "".join(
            f"<tr><td>{html.escape(x['name'])}</td><td>{x['sample_size']}</td>"
            f"<td>{x['pa_at_aql_pct']:.1f}%</td><td>{x['aoq_at_aql_pct']:.2f}%</td>"
            f"<td>{x['escapes_at_aql']:.1f}</td><td>{x['inspection_min']:.0f}</td></tr>"
            for x in sa_doc["plans"])
        th, cap = sa_doc["thresholds"], sa_doc["capacity"]
        sa_html = f"""<section><h2>来料抽检 · AQL 1.0 不是 1% 的保证</h2>
<div class="three">
<div class="layer"><div class="n">1% 不良时的接收概率</div>
<div class="t">{th['pa_at_aql_pct']}%</div>
<div class="sub">80/Ac2；LTPD {th['ltpd_pct']}%（10% 接收）</div></div>
<div class="layer"><div class="n">AOQ / 每批漏件</div>
<div class="t">{th['aoq_at_aql_pct']:.2f}% / {th['escapes_at_aql']:.1f} 件</div>
<div class="sub">1,200 套里放过去多少不良</div></div>
<div class="layer"><div class="n">检验产能</div>
<div class="t">{cap['full_inspection_shifts']:.0f} 班 → {cap['sample_inspection_shifts']:.1f} 班</div>
<div class="sub">全检 4,800 min；抽检 320 min</div></div>
</div>
<table style="margin-top:12px"><tr><th>来料不良</th><th>接收概率</th><th>AOQ</th><th>批均检验</th><th>每批漏件</th></tr>{oc_rows}</table>
<table style="margin-top:10px"><tr><th>方案</th><th>样本</th><th>1% 接收</th><th>AOQ</th><th>漏件</th><th>检验 min</th></tr>{pl_rows}</table>
<p class="note">{html.escape(sa_doc.get('finding', ''))} 4 min/件、2 元/件、200 元/漏件是演示假设；抽检省的是检验班次，不是质量。</p>
</section>"""
    sl_html = ""
    sl_doc = mes.get("setup_learning") or {}
    if sl_doc.get("scenarios"):
        sl_rows = "".join(
            f"<tr><td>{html.escape(x['name'])}</td><td>{x['annual_changeovers']}</td>"
            f"<td>{x['first_year_avg_min']:.1f}</td><td>{x['steady_avg_min']:.1f}</td>"
            f"<td>{x['threshold_pcs']:.0f}</td><td>{x['annual_saved_h']:.1f}</td></tr>"
            for x in sl_doc["scenarios"])
        fast, slow = sl_doc["scenarios"][0], sl_doc["scenarios"][-1]
        sens = {x["tau_h"]: x for x in sl_doc["sensitivity"]}
        sl_html = f"""<section><h2>换型学习曲线 · 4 次/日省 138 h，1 次/周只省 2 h</h2>
<div class="three">
<div class="layer"><div class="n">4 次/日 · 稳定换型</div>
<div class="t">{fast['steady_avg_min']:.1f} min</div>
<div class="sub">门槛 {fast['threshold_pcs']:.0f} 件 · 年省 {fast['annual_saved_h']:.0f} h</div></div>
<div class="layer"><div class="n">1 次/周 · 稳定换型</div>
<div class="t">{slow['steady_avg_min']:.1f} min</div>
<div class="sub">门槛 {slow['threshold_pcs']:.0f} 件 · 年省 {slow['annual_saved_h']:.1f} h</div></div>
<div class="layer"><div class="n">遗忘常数 τ</div>
<div class="t">{sens[72.0]['weekly_steady_min']:.1f} min</div>
<div class="sub">τ 从 168 h 缩到 72 h，周换型退到 9.3 min</div></div>
</div>
<table style="margin-top:12px"><tr><th>换型频次</th><th>次/年</th><th>首年均值</th><th>稳定值</th><th>门槛件</th><th>年省 h</th></tr>{sl_rows}</table>
<p class="note">{html.escape(sl_doc.get('finding', ''))} 85% 学习率、3 min 下限、168 h 遗忘常数是演示假设；产能收益要在有需求时才算钱。</p>
</section>"""
    sk_html = ""
    sk_doc = mes.get("skills_matrix") or {}
    if sk_doc.get("states"):
        sk_rows = "".join(
            f"<tr><td>{html.escape(x['name'])}</td><td>{x['added_pairs']}</td>"
            f"<td>{'/'.join(str(x['coverage'][k]) for k in ('loading','setup','first_piece','troubleshooting','packaging'))}</td>"
            f"<td>{x['missing_prob_pct']:.2f}%</td><td>{x['missing_shifts_year']:.1f}</td>"
            f"<td>{x['annual_loss']/10000:.1f} 万</td>"
            f"<td>{'—' if x['payback_months'] is None else f"{x['payback_months']:.1f} 月"}</td></tr>"
            for x in sk_doc["states"])
        cur, two, three = sk_doc["states"][0], sk_doc["states"][1], sk_doc["states"][2]
        sk_html = f"""<section><h2>多能工矩阵 · 一个请假不该让整班减产</h2>
<div class="three">
<div class="layer"><div class="n">现状 · 每班缺技能</div>
<div class="t">{cur['missing_prob_pct']:.1f}%</div>
<div class="sub">年 {cur['missing_shifts_year']:.0f} 个班减产 · 损失 {cur['annual_loss']/10000:.1f} 万</div></div>
<div class="layer"><div class="n">两深覆盖 · 补 4 对</div>
<div class="t">{two['missing_prob_pct']:.2f}%</div>
<div class="sub">年损失 {two['annual_loss']/10000:.1f} 万 · 回本 {two['payback_months']:.1f} 个月</div></div>
<div class="layer"><div class="n">三深覆盖 · 过度冗余</div>
<div class="t">{three['missing_prob_pct']:.3f}%</div>
<div class="sub">只多省 {three['annual_saved_vs_prev']/10000:.1f} 万 · 再回本 {three['payback_months']:.0f} 个月</div></div>
</div>
<table style="margin-top:12px"><tr><th>状态</th><th>新增培训对</th><th>覆盖 上料/换型/首件/异常/包装</th><th>缺技能概率</th><th>年减产班</th><th>年损失</th><th>回本</th></tr>{sk_rows}</table>
<p class="note">{html.escape(sk_doc.get('finding', ''))} 4% 缺勤、缺技能减产 30%、2,000 元/对为演示假设；缺勤在节假日会扎堆，尾部风险更高。</p>
</section>"""
    rc_html = ""
    rc_doc = mes.get("recompute") or {}
    if rc_doc.get("profiles"):
        rc_rows = "".join(
            f"<tr><td>{html.escape(x['name'])}</td><td>{x['gap_pcs']:.0f}</td>"
            f"<td>{html.escape(x['top_label'])}</td><td>{x['top_payback_months']} 月</td>"
            f"<td>{html.escape(x['step2'])}</td></tr>"
            for x in rc_doc["profiles"])
        rc_html = f"""<section><h2>换厂复算 · 结论会翻，规则不变</h2>
<table><tr><th>行业</th><th>缺口件</th><th>第一动作</th><th>回本</th><th>第二步</th></tr>{rc_rows}</table>
<p class="note">{html.escape(rc_doc.get('finding', ''))} 预设为演示参数，不是客户报价。</p>
</section>"""
    cockpit_html = ""
    cc = mes.get("decision_cockpit") or {}
    if cc.get("levers"):
        def _m(v):
            if v is None:
                return "—"
            return f"{v/10000:.1f} 万" if abs(v) >= 10000 else f"{v:,.0f}"

        def _mo(v):
            return "—" if v is None else f"{v:.1f}"

        unit_cn = {"pcs_per_shift": "件/班", "wip_pcs": "件", "min_lot_pcs": "件", "stale_pcs": "件"}
        def _g(x):
            return "—" if x["gain_value"] is None else f"{x['gain_value']} {unit_cn.get(x['gain_unit'], x['gain_unit'])}"

        tier_label = {"now": "立即", "this_year": "本年度", "watch": "观察", "enabler": "使能"}
        crows = "".join(
            f"<tr><td>{x['rank']}</td><td>{html.escape(x['label'])}</td>"
            f"<td>{tier_label.get(x['tier'], x['tier'])}</td><td>{_g(x)}</td>"
            f"<td>{_m(x['annual_gain_cny'])}</td><td>{_m(x['capex_cny'])}</td>"
            f"<td>{_mo(x['payback_months'])}</td></tr>"
            for x in cc["levers"])
        cst, cta = cc["constraint"], cc["top_action"]
        cockpit_html = f"""<section><h2>经营决策总控台 · 只差 181 件，先压停机</h2>
<div class="three">
<div class="layer"><div class="n">产能缺口</div>
<div class="t">{cst['gap_pcs']} 件/班</div>
<div class="sub">{cst['capacity_pcs_per_shift']:,} 对 {cst['demand_pcs_per_shift']:,}，缺 {cst['gap_pct']:.1f}%</div></div>
<div class="layer"><div class="n">年损失贡献</div>
<div class="t">{cst['annual_lost_contribution_cny']/10000:.1f} 万</div>
<div class="sub">3 元/件、250 天/年（演示）</div></div>
<div class="layer"><div class="n">第一动作</div>
<div class="t">{cta['payback_months']:.1f} 个月</div>
<div class="sub">投入 {cta['capex_cny']/10000:.0f} 万，缺口剩 {cta['residual_gap_pcs']} 件</div></div>
</div>
<table style="margin-top:12px"><tr><th>#</th><th>杠杆</th><th>档位</th><th>增量</th><th>年收益</th><th>投入</th><th>回收月</th></tr>{crows}</table>
<p class="note">{html.escape(cc['not_additive'])}</p>
</section>"""
    lab_html = ""
    lab = mes.get("cockpit_lab") or {}
    if lab.get("base"):
        lb = lab["base"]
        th = lab["thresholds"]

        def _lmo(v):
            return "—" if v is None else f"{v:.1f}"

        lab_rows = "".join(
            f"<tr><td>{x['demand']:,}</td><td>{x['gap']:,.0f}</td>"
            f"<td>{x['top_label']}</td>"
            f"<td>{_lmo(x['payback_months'])}</td></tr>"
            for x in lab["grid"] if x["margin"] == 3.0)
        lab_html = f"""<section><h2>参数一变，结论就变 · 5,100 只有 1.8 个月，5,500 轮到第二台</h2>
<div class="three">
<div class="layer"><div class="n">第二台 24 个月线</div>
<div class="t">{th['second_24m_margin_cny']} 元/件</div>
<div class="sub">毛利低于它，第二台回不了本</div></div>
<div class="layer"><div class="n">压停机 12 个月线</div>
<div class="t">{th['plan_12m_margin_cny']} 元/件</div>
<div class="sub">毛利低于它，2 万投入也不值</div></div>
<div class="layer"><div class="n">第二台需求拐点</div>
<div class="t">{th['demand_at_margin3_pcs']:,} 件/班</div>
<div class="sub">3 元/件下，低于它先压停机</div></div>
</div>
<table style="margin-top:12px"><tr><th>需求 件/班</th><th>缺口</th><th>第一动作</th><th>回收月</th></tr>{lab_rows}</table>
<p class="note">毛利固定 3 元/件；完整交互页 <a href="cockpit_lab.html" style="color:#8fc4ff">cockpit_lab.html</a> 可拖动需求/毛利/换型三个滑块实时重排。换型按 10 min 基准线性扣产能（480 min/班）。</p>
</section>"""
    diag_html = ""
    dg = mes.get("diagnostic_entry") or {}
    if dg.get("base"):
        def _dmo(v):
            return "—" if v is None else f"{v:.1f}"

        d_rows = "".join(
            f"<tr><td>{html.escape(x['label'])}</td><td>{x['demand']:,}</td>"
            f"<td>{x['margin']:.1f}</td><td>{x['setup']:.0f}</td>"
            f"<td>{html.escape(x['top_label'])}</td><td>{_dmo(x['payback_months'])}</td></tr>"
            for x in dg["presets"])
        db = dg["base"]
        diag_html = f"""<section><h2>对外诊断入口 · 30 秒给结论，链接一发就能看</h2>
<div class="three">
<div class="layer"><div class="n">行业预设</div>
<div class="t">{len(dg['presets'])} 个</div>
<div class="sub">3C / 汽车 / 食品 / 医药（演示值）</div></div>
<div class="layer"><div class="n">默认结论</div>
<div class="t">{db['top_action']['payback_months']:.1f} 个月</div>
<div class="sub">{html.escape(db['headline'])}</div></div>
<div class="layer"><div class="n">可带走</div>
<div class="t">链接 / PDF</div>
<div class="sub">参数进 URL，打印只留诊断卡</div></div>
</div>
<table style="margin-top:12px"><tr><th>预设</th><th>需求</th><th>毛利</th><th>换型</th><th>第一动作</th><th>回收月</th></tr>{d_rows}</table>
<p class="note">交互页 <a href="diagnostic_entry.html" style="color:#8fc4ff">diagnostic_entry.html</a>：改三个数、选行业、复制链接、打印成 PDF；口径与总控台一致，预设为演示值。</p>
</section>"""
    loss_colors = {"planned_stop": "#7f97ad", "availability": "#ff5d5d",
                   "performance": "#ffb020", "quality": "#9d8cff"}
    loss_segments = "".join(
        f'<i style="width:{x.get("pct_calendar", 0)}%;background:{loss_colors.get(x.get("key"), "#7f97ad")}"></i>'
        for x in loss_items)
    loss_segments += f'<i style="width:{losses.get("productive_pct", 0)}%;background:#38d996"></i>'
    loss_rows = "".join(
        f'<tr><td>{html.escape(str(x.get("label", "")))}</td>'
        f'<td class="num">{x.get("seconds", 0):.2f} s</td>'
        f'<td class="num">{x.get("pct_calendar", 0)}%</td>'
        f'<td>{html.escape(str(x.get("note", "")))}</td></tr>'
        for x in loss_items)
    loss_html = ""
    if loss_items:
        loss_html = f"""<h3>OEE 损失树 · 600 s 时间账</h3>
<div class="lossbar">{loss_segments}</div>
<div class="losslegend"><span><i style="background:#7f97ad"></i>计划停机</span><span><i style="background:#ff5d5d"></i>可用率</span><span><i style="background:#ffb020"></i>性能</span><span><i style="background:#9d8cff"></i>质量</span><span><i style="background:#38d996"></i>有效时间</span></div>
<table><tr><th>项目</th><th>秒</th><th>占日历</th><th>说明</th></tr>{loss_rows}
<tr><td><b>完全有效时间</b></td><td class="num"><b>{losses.get("productive_s", 0):.2f} s</b></td><td class="num"><b>{losses.get("productive_pct", 0)}%</b></td><td>OEE {losses.get("oee_pct", 0)}%</td></tr></table>
<p class="note">时间账合计 {losses.get("check_sum_s", 0):.2f} s；计划停机单列，不计入可用率损失。按理想节拍折算，不是财务成本。</p>"""
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>工业 4.0 数字孪生 · PLC × SCARA</title><style>{CSS}</style></head><body><div class="wrap">
<div style="font-size:12px;margin-bottom:10px"><a href="overview.html" style="color:#8fc4ff;text-decoration:none">← 3 分钟总览 / 三站阅读路径</a> · <a href="mainline.html" style="color:#8fc4ff;text-decoration:none">12 页主线版</a></div>
<header><div><h1>工业 4.0 数字孪生</h1>
<div class="sub">PLC × SCARA 柔性分拣单元 · 场景 <b>{html.escape(twin["scenario"])}</b> · 生成于 {datetime.now():%Y-%m-%d %H:%M:%S}</div>
<div class="sub">AAS 风格资产模型 · UNS/OPC UA 映射 · historian · 预测性维护 · 工件谱系 · 能耗</div></div>
<div style="text-align:right"><span class="badge live">SIMULATION ONLY</span><div class="sub" style="margin-top:7px">纯软件仿真，非真实产线</div></div></header>

<div class="grid">
{_kpi("OEE", f"{k['oee_pct']}%", f"UPH {k['uph']}", _cls(k['oee_pct'], 90, 80))}
{_kpi("可用率", f"{k['availability_pct']}%", f"故障 {k['faults']} 次", _cls(k['availability_pct'], 98, 95))}
{_kpi("质量", f"{k['quality_pct']}%", f"报废 {k['scrap']} 件", _cls(k['quality_pct'], 97.5, 96))}
{_kpi("能耗/千良品", f"{e['kwh_per_1000_good']:.1f}", "kWh/1000 pcs", "")}
{_kpi("健康分", f"{m['health_score']:.1f}", f"RUL≈{m['rul_cycles']} 循环", _cls(m['health_score'], 85, 70))}
{_kpi("工件谱系", f"{trace.get('total', 0)}", f"链{'有效' if trace.get('chain_valid') else '异常'}", "good" if trace.get("chain_valid") else "badc")}
</div>

<section><h2>五层架构 · 从控制单元到信息物理系统</h2><div class="three">{layers}</div></section>
{cockpit_html}
{lab_html}
{diag_html}
{mes_html}
{schedule_html}
{orun_html}
{rolling_html}
{reschedule_html}
{parallel_html}
{staffing_html}
{rush_html}
{disruption_html}
{common_html}
{scope_html}
{matrix_html}
{split_html}
{overhead_html}
{config_html}
{yield_html}
{risk_html}
{promise_html}
{ctp_html}
{insertion_html}
{material_html}
{rework_html}
{maint_html}
{matq_html}
{qgate_html}
{teep_html}
{mix_html}
{evidence_html}
{release_html}
{roi_html}
{ml_html}
{lp_html}
{fr_html}
{we_html}
{pm_html}
{sp_html}
{sa_html}
{sl_html}
{sk_html}
{rc_html}

<div class="two">
<section><h2>OEE 与能耗</h2>
<div class="sub">可用率 {k['availability_pct']}%</div><div class="bar"><i style="width:{k['availability_pct']}%"></i></div>
<div class="sub">性能 {k['performance_pct']}%</div><div class="bar p"><i style="width:{k['performance_pct']}%"></i></div>
<div class="sub">质量 {k['quality_pct']}%</div><div class="bar q"><i style="width:{k['quality_pct']}%"></i></div>
{loss_html}
<h3>能源与可持续性</h3>
<table><tr><th>指标</th><th>数值</th><th>口径</th></tr>
<tr><td>总电耗</td><td class="num">{e['total_kwh']:.3f} kWh</td><td>机器人+输送+控制+待机</td></tr>
<tr><td>单位良品能耗</td><td class="num">{e['kwh_per_1000_good']:.2f} kWh/1000</td><td>越低越好</td></tr>
<tr><td>CO2e</td><td class="num">{e['co2_kg']:.3f} kg</td><td>电网因子 {0.581:.3f} kg/kWh</td></tr>
<tr><td>示例电费</td><td class="num">¥{e['cost_cny']:.2f}</td><td>0.65 元/kWh，仅演示</td></tr></table>
<p class="note">不是电表计量；系数可配置。工业 4.0 不只看产量，也看单位良品能源与碳强度。</p>
</section>
<section><h2>预测性维护</h2>
<div style="display:flex;justify-content:space-between;align-items:center">
<div><div class="sub">健康分</div><div style="font-size:34px;font-weight:800" class="{_cls(m['health_score'],85,70)}">{m['health_score']:.1f}</div></div>
<div style="text-align:right">{_risk_pill(m['risk'])}<div class="sub">RUL≈{m['rul_cycles']} 循环</div><div class="sub">异常分 {m['anomaly_score']:.2f}</div></div></div>
<h3>主要驱动</h3>{drivers}
<h3>建议动作</h3>{actions}
<p class="note">{html.escape(m['note'])}</p>
</section></div>

<section><h2>告警与事件</h2>{alarms}</section>

<section><h2>资产壳 · AAS 风格模型</h2>
<table><tr><th>资产</th><th>子模型</th><th>健康分</th><th>风险</th><th>主要子模型</th></tr>{asset_rows}</table>
<p class="note">完整 AAS JSON 与 OPC UA NodeSet starter 子集见 <code>out/industry40/aas.json</code>、<code>opcua_nodeset.xml</code>。</p></section>

<section><h2>工件数字线程 · 哈希链追溯</h2>
<div class="sub" style="margin-bottom:8px">{trace_badge} · 总记录 {trace.get('total',0)} · 已放料 {trace.get('placed',0)} · 良品 {trace.get('good',0)} · 返修 {trace.get('rework',0)} · 报废 {trace.get('scrap',0)} · WIP {trace.get('wip',0)} · 重叠 {trace.get('overlap',0)} · 末哈希 <span class="mono">{html.escape(str(trace.get('last_hash',''))[:18])}…</span></div>
<table><tr><th>工件</th><th>结果</th><th>箱</th><th>循环/s</th><th>上线/s</th><th>记录哈希</th></tr>{trace_rows}</table>
<p class="note">每条记录含 prev_hash + hash；篡改任意字段会导致链校验失败。它不是区块链，但能证明记录完整性。</p></section>

<section><h2>互操作契约 · UNS / MQTT / OPC UA</h2>
<div class="sub" style="margin-bottom:8px">映射点 {twin['interoperability']['points']} · MQTT topics {twin['interoperability']['mqtt_topics']} · OPC UA nodes {twin['interoperability']['opcua_nodes']}</div>
<table><tr><th>资产</th><th>属性</th><th>UNS / MQTT topic</th><th>OPC UA NodeId</th><th>类型</th></tr>{int_rows}</table>
<p class="note">命名规则：enterprise/site/area/line/cell/asset/submodel/property；这是本案例的 UNS 约定，不绑定具体 broker。</p></section>

<div class="two">
<section><h2>设计原则映射</h2><table><tr><th>工业 4.0 原则</th><th>本项目实现</th></tr>{principles}</table></section>
<section><h2>事件审计链</h2>
<table><tr><th>t/s</th><th>事件</th><th>资产</th><th>hash</th></tr>{event_rows}</table>
<p class="note">事件表同样带 prev_hash + hash；由 observer 只读采集，不参与控制。</p></section></div>

<footer>口径：个人自研纯软件仿真，不是企业交付、不是真实产线，不含真实 PLC/机器人/电表；AAS/OPC UA/UNS 为工程化子集与映射示例，不声称认证合规。<br>
复现：<code>python -m industry40.run --scenario baseline --serve</code> · 数据：<code>out/industry40/</code> · 生成器：industry40/dashboard.py</footer>
</div></body></html>"""


def write(twin: dict, shells, integration, trace_summary: dict,
          trace_records: list[dict], events: list[dict], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(twin, shells, integration, trace_summary, trace_records, events),
                    encoding="utf-8")
    return path
