"""一键运行工业 4.0 升级层：仿真 → 资产模型 → historian → 数字孪生 → 看板/API。"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from analysis.run_scenarios import SCENARIOS
from cell.simulate import SimConfig, Simulation

from .aas import aas_document, build_asset_shells, nodeset_xml, write_aas
from .aoi_loop import build_aoi_gate
from .dashboard import write as write_dashboard
from .energy import estimate_energy
from .gateway import GatewayArtifacts, serve
from .historian import Historian
from .maintenance import assess_maintenance
from .mes import build_mes
try:
    from .mes_export import export_mes_workbook
except ImportError:  # openpyxl 是可选依赖
    export_mes_workbook = None
from .observer import Industry40Observer
from .order_run import (CapacitySpec, MaterialReceipt, MaterialSpec,
                        build_order_run, write_order_run)
from .reschedule import build_reschedule, write_reschedule
from .order_run_parallel import build_parallel_order_run, write_parallel_order_run
from .staffing import build_staffing, write_staffing
from .rush_order import build_rush_order, write_rush_order
from .rush_disruption import build_rush_disruption, write_rush_disruption
from .common_cause import build_common_cause, write_common_cause
from .common_scope import build_common_scope, write_common_scope
from .recovery_matrix import build_recovery_matrix, write_recovery_matrix
from .config_scan import build_config_scan, write_config_scan
from .yield_capacity import build_yield_capacity, write_yield_capacity
from .schedule_risk import build_schedule_risk, write_schedule_risk
from .promise_buffer import build_promise_buffer, write_promise_buffer
from .ctp_quote import build_quote, write_quote
from .insertion_cost import build_insertion_cost, write_insertion_cost
from .material_promise import build_material_promise, write_material_promise
from .rework_promise import build_rework_promise, write_rework_promise
from .maintenance_window import build_maintenance_window, write_maintenance_window
from .material_quantity import build_material_quantity, write_material_quantity
from .quality_gate_staffing import build_quality_gate_staffing, write_quality_gate_staffing
from .teep_capacity import build_teep_capacity, write_teep_capacity
from .mix_capacity import build_mix_capacity, write_mix_capacity
from .evidence_length import build_evidence_length, write_evidence_length
from .release_policy import build_release_policy, write_release_policy
from .capacity_roi import build_capacity_roi, write_capacity_roi
from .min_lot import build_min_lot, write_min_lot
from .loss_portfolio import build_loss_portfolio, write_loss_portfolio
from .data_freshness import build_data_freshness, write_data_freshness
from .wip_exposure import build_wip_exposure, write_wip_exposure
from .decision_cockpit import build_decision_cockpit, write_decision_cockpit
from .cockpit_lab import build_cockpit_lab, write_cockpit_lab
from .diagnostic_entry import build_diagnostic_entry, write_diagnostic_entry
from .overview_page import build_overview, write_overview
from .mainline import build_mainline, write_mainline
from .recompute import build_recompute, write_recompute
from .pm_policy import build_pm_policy, write_pm_policy
from .shift_pattern import build_shift_pattern, write_shift_pattern
from .incoming_sampling import build_incoming_sampling, write_incoming_sampling
from .setup_learning import build_setup_learning, write_setup_learning
from .skills_matrix import build_skills_matrix, write_skills_matrix
from .split_overhead import build_split_overhead, write_split_overhead
from .split_recovery import build_split_recovery, write_split_recovery
from .traceability import build_traceability, export_csv, export_json, summarize
from .twin import build_twin
from .uns import build_integration_points

ROOT = Path(__file__).resolve().parents[1]


def _load_baseline(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_scenario(scenario: str = "baseline", out_dir: str | Path | None = None,
                 baseline_path: str | Path | None = None,
                 sample_dt: float = 1.0) -> GatewayArtifacts:
    if scenario not in SCENARIOS:
        raise SystemExit(f"未知场景 {scenario}，可选：{', '.join(SCENARIOS)}")
    out = Path(out_dir) if out_dir else ROOT / "out" / "industry40"
    out.mkdir(parents=True, exist_ok=True)

    # 每次运行生成独立快照，避免重复运行把 historian 计数累加。
    historian_path = out / "historian.sqlite"
    if historian_path.exists():
        historian_path.unlink()
    historian = Historian(historian_path)
    observer = Industry40Observer(historian, sample_dt=sample_dt)
    cfg = dict(SCENARIOS[scenario])
    cfg["record_timeline"] = False
    sim = Simulation(SimConfig(**cfg), observer=observer)
    result = sim.run()
    sim.export(out, result)

    records = build_traceability(sim)
    trace_summary = summarize(records)
    export_json(records, out / "traceability.json", trace_summary)
    export_csv(records, out / "traceability.csv")
    historian.write_traceability(records)

    energy = estimate_energy(result)
    baseline = result if scenario == "baseline" else _load_baseline(
        Path(baseline_path) if baseline_path else ROOT / "out" / "scenarios" / "baseline" / "result.json"
    )
    maintenance = assess_maintenance(result, baseline=baseline, scenario=scenario)
    mes = build_mes(result, trace_summary, energy, maintenance, scenario)
    base_uph = float(result.get("oee", {}).get("uph", 858.0))
    base_cycle_s = float(result.get("cycle", {}).get("p50_s", 3.55))
    order_run = build_order_run(base_uph=base_uph, base_cycle_s=base_cycle_s)
    write_order_run(order_run, out)
    mes["order_run"] = order_run

    # 跨班滚动：同一批订单放进两个 480 min 班次窗口；订单不拆分。
    # 现在的到料时刻是 320 min，004 等料后会滑出第一班；这是“单班表 0 延期”的隐藏风险。
    rolling = build_order_run(base_uph=base_uph, base_cycle_s=base_cycle_s,
                              capacity=CapacitySpec(shifts=2))
    write_order_run(rolling, out, stem="order_run_rolling")
    mes["order_run_rolling"] = rolling
    # 分批提前到料：1,200 套在 304 min、剩余 300 套仍在 320 min，用来验证跨班修复。
    split_material = MaterialSpec(receipts=(
        MaterialReceipt(304, 1200, "RCV-M3-A"),
        MaterialReceipt(320, 300, "RCV-M3-B"),
    ))
    rolling_fast = build_order_run(base_uph=base_uph, base_cycle_s=base_cycle_s,
                                   capacity=CapacitySpec(shifts=2),
                                   material=split_material)
    write_order_run(rolling_fast, out, stem="order_run_rolling_fast")
    mes["order_run_rolling_fast"] = rolling_fast

    # 事件驱动重排：冻结 WO-DEMO-002 之后，模拟 30 min 重大停机，只排剩余订单。
    # 这是 planning what-if，不是现场事件回放；恢复窗口给 70 min 加班。
    reschedule = build_reschedule(order_run)
    write_reschedule(reschedule, out)
    mes["reschedule"] = reschedule

    # 双资源并行：同一订单池放到两个同构单元；当前物料 vs 预齐套。
    parallel = build_parallel_order_run(base_uph=base_uph, base_cycle_s=base_cycle_s)
    write_parallel_order_run(parallel, out)
    mes["order_run_parallel"] = parallel

    # 人员班次：480 min 班次内 240 min 做 10 min 班中交接；只打单资源。
    staffing = build_staffing(parallel)
    write_staffing(staffing, out)
    mes["staffing"] = staffing

    # 班中急单：120 min 释放 450 件 PLATE-01，看单/双资源吸收能力。
    rush = build_rush_order(parallel, base_uph=base_uph, base_cycle_s=base_cycle_s)
    write_rush_order(rush, out)
    mes["rush_order"] = rush

    # 急单 + 单台设备故障：CELL-01 停 25 min，比较固定派工与改派。
    disruption = build_rush_disruption()
    write_rush_disruption(disruption, out)
    mes["rush_disruption"] = disruption

    # 共因故障：同一停机窗同时打掉两个单元，验证改派恢复是否失效。
    common = build_common_cause()
    write_common_cause(common, out)
    mes["common_cause"] = common

    # 共因范围：同一停机窗分别打网络、电源、夹具，判断改派路径何时失效。
    scope = build_common_scope()
    write_common_scope(scope, out)
    mes["common_scope"] = scope

    # 恢复策略矩阵：把范围与动作压成一张决策表。
    matrix = build_recovery_matrix()
    write_recovery_matrix(matrix, out)
    mes["recovery_matrix"] = matrix

    # 拆批恢复：把急单按 10 件粒度分到两台，比较第四种动作。
    split = build_split_recovery()
    write_split_recovery(split, out)
    mes["split_recovery"] = split

    # 拆批固定开销：首件/追溯/搬运 4 min/批，看拆批优势何时消失。
    overhead = build_split_overhead()
    write_split_overhead(overhead, out)
    mes["split_overhead"] = overhead

    # 配置拐点：单台 vs 双台，先压换型还是先买第二台。
    config = build_config_scan()
    write_config_scan(config, out)
    mes["config_scan"] = config

    # 良品口径产能：客户承诺的是良品，FPY 与首件废料会把隐藏缺口放大。
    yield_cap = build_yield_capacity()
    write_yield_capacity(yield_cap, out)
    mes["yield_capacity"] = yield_cap

    # 排产鲁棒性：确定性 0 延期 vs 5% 节拍波动下的全单准时概率。
    risk = build_schedule_risk()
    write_schedule_risk(risk, out)
    mes["schedule_risk"] = risk

    # 交期承诺缓冲：把全单准时概率翻成 due 需要留多少分钟。
    promise = build_promise_buffer()
    write_promise_buffer(promise, out)
    mes["promise_buffer"] = promise

    # 交期承诺卡：给定新询单，按当前底座计划给出可承诺 due。
    ctp = build_quote()
    write_quote(ctp, out)
    mes["ctp_quote"] = ctp

    # 插单代价卡：due 480 急单插在哪里，牺牲哪些既有订单。
    insertion = build_insertion_cost()
    write_insertion_cost(insertion, out)
    mes["insertion_cost"] = insertion

    # 来料承诺窗口：供应商提前到料能买来多少交期服务。
    material = build_material_promise()
    write_material_promise(material, out)
    mes["material_promise"] = material

    # 返修清尾：良品口径未计入的返修工位占用。
    rework = build_rework_promise()
    write_rework_promise(rework, out)
    mes["rework_promise"] = rework

    # 计划维护窗口：30 min 维护插在哪不伤交期、吃多少班后时间。
    maint = build_maintenance_window()
    write_maintenance_window(maint, out)
    mes["maintenance_window"] = maint

    # 物料数量门：按 BOM 买够不等于能交够良品。
    matq = build_material_quantity()
    write_material_quantity(matq, out)
    mes["material_quantity"] = matq

    # AOI 质量门人工产能：REVIEW/REJECT/ESCAPE 的复判工时。
    qgate = build_quality_gate_staffing()
    write_quality_gate_staffing(qgate, out)
    mes["quality_gate_staffing"] = qgate

    # TEEP 与计划停机杠杆：OEE 的 384 min 口径扩到整班 480 min。
    teep = build_teep_capacity()
    write_teep_capacity(teep, out)
    mes["teep_capacity"] = teep

    # 产品组合产能：同样 5,100 件，换组合后的单班负荷。
    mix = build_mix_capacity()
    write_mix_capacity(mix, out)
    mes["mix_capacity"] = mix

    # 验收证据长度：600 s / 143 件能把 FPY 与 OEE 说到多准。
    evidence = build_evidence_length()
    write_evidence_length(evidence, out)
    mes["evidence_length"] = evidence

    # 释放策略与在制：push / CONWIP=2 / 开工投放。
    release = build_release_policy()
    write_release_policy(release, out)
    mes["release_policy"] = release

    # 产能投资回收：第二台设备 vs 先压计划停机。
    roi = build_capacity_roi()
    write_capacity_roi(roi, out)
    mes["capacity_roi"] = roi

    # 最小批量：换型机会成本折成件数。
    min_lot = build_min_lot()
    write_min_lot(min_lot, out)
    mes["min_lot"] = min_lot

    # OEE 损失回收顺序：四块损失折成件数与 12 个月报价上限。
    loss_portfolio = build_loss_portfolio(result)
    write_loss_portfolio(loss_portfolio, out)
    mes["loss_portfolio"] = loss_portfolio

    # 数据新鲜度：各层刷新周期折成可能流过的件数。
    freshness = build_data_freshness()
    write_data_freshness(freshness, out)
    mes["data_freshness"] = freshness

    # 在制暴露：WIP 折质量隔离半径与资金占用。
    wip_exposure = build_wip_exposure()
    write_wip_exposure(wip_exposure, out)
    mes["wip_exposure"] = wip_exposure

    # 经营决策总控台：把杠杆汇成“只改一件事”的排序。
    cockpit = build_decision_cockpit()
    write_decision_cockpit(cockpit, out)
    mes["decision_cockpit"] = cockpit

    # 交互版总控台：需求/毛利/换型参数化，输出 7×6 决策网格。
    lab = build_cockpit_lab()
    write_cockpit_lab(lab, out)
    mes["cockpit_lab"] = lab

    # 对外诊断入口：行业预设 + 诊断卡 + 可分享链接。
    diag = build_diagnostic_entry()
    write_diagnostic_entry(diag, out)
    mes["diagnostic_entry"] = diag

    # 3 分钟总览：三站阅读路径与六项能力证据。
    overview = build_overview()
    write_overview(overview, out)
    mes["overview"] = overview

    mainline = build_mainline()
    write_mainline(mainline, out)
    mes["mainline"] = mainline

    recompute = build_recompute()
    write_recompute(recompute, out)
    mes["recompute"] = recompute

    # PM 周期优化：保养不是越勤越好，按运行小时算总成本。
    pm = build_pm_policy()
    write_pm_policy(pm, out)
    mes["pm_policy"] = pm

    # 班次模式：三班不是三倍，双班才是单位成本最低点。
    shifts = build_shift_pattern()
    write_shift_pattern(shifts, out)
    mes["shift_pattern"] = shifts

    # 来料抽检：AQL 1.0 不是 1% 不良的保证。
    sampling = build_incoming_sampling()
    write_incoming_sampling(sampling, out)
    mes["incoming_sampling"] = sampling

    # 换型学习曲线：频次低，学了也留不住。
    learning = build_setup_learning()
    write_setup_learning(learning, out)
    mes["setup_learning"] = learning

    # 多能工：技能单点会让一个请假变成整班减产。
    skills = build_skills_matrix()
    write_skills_matrix(skills, out)
    mes["skills_matrix"] = skills

    aoi_gate = build_aoi_gate(out)
    if aoi_gate.get("available"):
        mes["aoi_gate"] = aoi_gate

    shells = build_asset_shells(result, scenario, maintenance, energy, trace_summary)
    write_aas(shells, out / "aas.json", scenario)
    (out / "opcua_nodeset.xml").write_text(nodeset_xml(shells), encoding="utf-8")
    integration = build_integration_points(shells)
    (out / "integration.json").write_text(json.dumps({
        "schema": "plc-scara/integration/1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "points": [p.to_dict() for p in integration],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    stats = historian.stats()
    twin = build_twin(result, scenario, maintenance, energy, trace_summary,
                      shells, integration, historian_stats=stats, mes=mes)
    (out / "twin.json").write_text(json.dumps(twin, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    events = historian.query_events(100)
    trace_dicts = [r.to_dict() for r in records]
    write_dashboard(twin, shells, integration, trace_summary, trace_dicts, events,
                    out / "index.html")
    xlsx_path = None
    if export_mes_workbook:
        xlsx_path = export_mes_workbook(twin, out / "MES运营分析.xlsx")
    historian.write_kpi(result["time"]["total_s"], {
        "oee": round(result["oee"]["oee"], 4),
        "uph": round(result["oee"]["uph"], 1),
        "energy_kwh": energy.total_kwh,
        "health": maintenance.health_score,
        "trace_records": trace_summary["total"],
    })

    print(f"[industry40] scenario={scenario} out={out}")
    print(f"  OEE={result['oee']['oee']*100:.1f}%  UPH={result['oee']['uph']:.0f}  "
          f"energy={energy.kwh_per_1000_good:.2f} kWh/1000  "
          f"health={maintenance.health_score:.0f} ({maintenance.risk})  "
          f"trace={trace_summary['total']} chain={'OK' if trace_summary['chain_valid'] else 'BAD'}")
    print(f"  assets={len(shells)}  integration_points={len(integration)}  "
          f"events={stats['events']}  telemetry={stats['telemetry']}")
    print(f"  MES={mes['order']['order_id']}  order={mes['order']['completion_pct']}%  "
          f"FPY={mes['quality']['first_pass_yield_pct']}%  "
          f"material_calls={len(mes['material_calls'])}")
    sch = mes["schedule"]["totals"]
    print(f"  APS={sch['orders']} orders  qty={sch['qty']}  load={sch['load_pct']}%  "
          f"late={sch['late_orders']}")
    orun = next(p for p in order_run["plans"] if p["name"] == order_run["recommended"])
    ot = orun["totals"]
    print(f"  ORDER-RUN={order_run['recommended']}  setup={ot['setup_min']} min  "
          f"load={ot['load_min']}/{ot['capacity_min']} min  feasible={ot['feasible']}  "
          f"late={ot['late_orders']}  material_wait={ot['material_wait_min']} min  "
          f"OEE={ot['oee_pct']}%")
    roll_plan = next(p for p in rolling["plans"] if p["name"] == rolling["recommended"])
    roll_t = roll_plan["totals"]
    fast_plan = next(p for p in rolling_fast["plans"] if p["name"] == rolling_fast["recommended"])
    fast_t = fast_plan["totals"]
    print(f"  ROLLING={rolling['recommended']}  shifts={roll_t['shift_count']}  "
          f"late={roll_t['late_orders']}/{roll_t['late_min']} min  "
          f"shift_wait={roll_t['shift_wait_min']} min")
    print(f"  ROLLING-FAST={rolling_fast['recommended']}  shifts={fast_t['shift_count']}  "
          f"late={fast_t['late_orders']}/{fast_t['late_min']} min  "
          f"material_wait={fast_t['material_wait_min']} min")
    rc = reschedule["comparison"]
    ev = reschedule["event"]
    print(f"  RESCHEDULE event={ev['event_min']} min frozen={ev['frozen_qty']} "
          f"wip={ev['wip_qty']}  hold={rc['hold_late_orders']}/{rc['hold_late_min']} min  "
          f"replan={rc['reschedule_late_orders']}/{rc['reschedule_late_min']} min  "
          f"recommended={reschedule['recommended']}")
    pc = parallel["comparison"]
    print(f"  PARALLEL single={pc['single_current_end']} min  dual_current={pc['parallel_current_end']} min  "
          f"dual_kitted={pc['parallel_kitted_end']} min  gain={pc['kitted_gain_min']} min")
    st = staffing["comparison"]
    print(f"  STAFFING single_no={st['single_no_end']} min  single_handover={st['single_handover_end']} min  "
          f"late={st['single_handover_late']}  dual={st['dual_handover_end']} min")
    rg = rush["comparison"]
    print(f"  RUSH single={rg['single_rush_end']} min late={rg['single_rush_late']}  "
          f"dual={rg['dual_rush_end']} min late={rg['dual_rush_late']}")
    rd = disruption["comparison"]
    print(f"  RUSH+FAULT fixed={rd['fixed_end']} min late={rd['fixed_late']}  "
          f"reroute={rd['reroute_end']} min late={rd['reroute_late']}")
    cc = common["comparison"]
    print(f"  COMMON fixed={cc['fixed_end']} late={cc['fixed_late']}  "
          f"reroute={cc['reroute_end']} late={cc['reroute_late']}  reserve={cc['reserve_end']} late={cc['reserve_late']}")
    for s in scope["scopes"]:
        print(f"  SCOPE {s['name']} fixed={s['fixed_end']} late={s['fixed_late_orders']}/{s['fixed_late_min']}  "
              f"reroute={s['reroute_end']} late={s['reroute_late_orders']}/{s['reroute_late_min']}")
    for r in matrix["comparison"]["recommendations"]:
        print(f"  MATRIX {r['scope']} due={r['due_first']} flow={r['flow_first']}")
    for x in split["comparison"]["split"]:
        print(f"  SPLIT {x['scope']} {x['qty_cell1']}+{x['qty_cell2']} -> "
              f"{x['makespan_min']} min late={x['late_min']}")
    for x in overhead["comparison"]["headroom"]:
        print(f"  OVERHEAD {x['scope']} default={x['default_makespan']} late={x['default_late']} "
              f"verdict={x['verdict']}")
    cc = config["comparison"]["current"]
    print(f"  CONFIG current single={cc['single_load_min']} min over={cc['single_over_min']} "
          f"verdict={cc['verdict']}")
    yc = yield_cap["comparison"]["current"]
    print(f"  YIELD good={yc['demand_good_pcs']} placed={yc['placed_required']} "
          f"load={yc['load_good_min']} min gap={yc['gap_over_shift_min']} min")
    rk = risk["comparison"]
    rb = {p["name"]: p for p in risk["plans"]}
    print(f"  RISK best={rk['best_on_time']} {rk['best_on_time_pct']}%  "
          f"balanced={rk['balanced_on_time_pct']}%  delta={rk['delta_vs_balanced_pct']}pp  "
          f"p95_late={rb['balanced']['risk']['p95_max_late_min']} min")
    bt = promise["thresholds"]
    print(f"  BUFFER 90%: EDD {bt['target_90']['edd_buffer_min']} / "
          f"balanced {bt['target_90']['balanced_buffer_min']} min  "
          f"95%: {bt['target_95']['edd_buffer_min']} / {bt['target_95']['balanced_buffer_min']} min")
    cq, cd = ctp["quote"], ctp["deterministic"]
    print(f"  CTP det={cd['inquiry_end_min']} min  due540={ctp['requested_service']['inquiry_on_time_pct']}%  "
          f"p90={ctp['thresholds']['target_90']['due_min']}  recommend={cq['recommended_due_min']} min")
    ic = insertion["comparison"]
    print(f"  INSERT no-harm={ic['no_harm_due_min']} min  pareto={insertion['pareto_positions']}  "
          f"tail={ic['tail']['inquiry_on_time_pct']}%  same-family={ic['same_family']['inquiry_on_time_pct']}%")
    mc = material["comparison"]
    print(f"  MATERIAL nominal={mc['nominal_on_time_pct']}%  best={mc['best_on_time_pct']}%  "
          f"latest-zero={material['deterministic']['latest_zero_late_receipt_min']} min")
    rw = rework["cases"][2]
    print(f"  REWORK units={rework['cases'][0]['rework_units']}  4min={rw['load_min']}min  "
          f"over={rw['over_min']}  max={rework['thresholds']['max_rework_min_per_pc']}min/pc")
    mw = maint
    print(f"  MAINT early={mw['early']['late_orders']}/{mw['early']['late_min']}min  "
          f"clean-start={mw['clean_start_min']}  tail-end={mw['tail']['wall_clock_min']}min  "
          f"overtime={mw['tail']['overtime_min']}min")
    mtq = matq
    print(f"  MATQTY bom-safety={mtq['thresholds']['safety_at_bom_qty']}  "
          f"full-safety={mtq['thresholds']['receipt_for_full_safety_qty']}  "
          f"order-only={mtq['thresholds']['receipt_for_order_only_qty']}")
    qg = qgate
    print(f"  QGATE review={qg['action_counts']['review']}  "
          f"staff review-only={qg['cases'][0]['staff_required']}  full={qg['cases'][2]['staff_required']}")
    tp = teep
    print(f"  TEEP oee={tp['teep']['oee_pct']}%  teep={tp['teep']['teep_pct']}%  "
          f"over={tp['single_machine']['over_min']}min  stop-needed={tp['single_machine']['stop_needed_min']}min")
    mx = mix
    print(f"  MIX run={mx['range']['run_min_min']}-{mx['range']['run_min_max']}min  "
          f"swing={mx['range']['run_swing_min']}min  all-p02-over={mx['range']['all_p02_over_min']}min")
    ev = evidence
    print(f"  EVID n={ev['source']['n']}  fpy={ev['source']['fpy_pct']}%  "
          f"oee-ci={ev['interval']['oee_low_pct']}-{ev['interval']['oee_high_pct']}%")
    rl = release
    print(f"  RELEASE push={rl['policies'][0]['avg_wip_pcs']}  "
          f"cap2={rl['policies'][1]['avg_wip_pcs']}  pull={rl['policies'][2]['avg_wip_pcs']}  "
          f"reduction={rl['comparison']['avg_wip_reduction_pct']}%")
    ro = roi
    print(f"  ROI second={ro['cases'][0]['payback_months']}m  "
          f"stop={ro['cases'][1]['payback_months']}m  "
          f"demand24={ro['comparison']['demand_for_24m']}")
    ml = min_lot
    print(f"  MINLOT p01={ml['products'][0]['break_even_pcs']}  "
          f"p02={ml['products'][1]['break_even_pcs']}  "
          f"p03={ml['products'][2]['break_even_pcs']}  "
          f"case100={ml['cases'][0]['net_cny']}")
    lp = loss_portfolio
    print(f"  LOSSPORT planned={lp['loss_minutes']['planned_stop']}  "
          f"perf={lp['loss_minutes']['performance']}  ceil={lp['levers'][0]['max_capex_12m_cny']/10000:.1f}w")
    fr = freshness
    print(f"  FRESH plc={fr['layers'][0]['max_stale_pieces']}  "
          f"mqtt={fr['layers'][2]['max_stale_pieces']}  "
          f"dash={fr['layers'][3]['max_stale_pieces']}")
    we = wip_exposure
    print(f"  WIPEXP push={we['policies'][0]['suspect_pcs']}  "
          f"pull={we['policies'][2]['suspect_pcs']}  "
          f"freed={we['comparison']['freed_inventory_value_cny']}")
    cp = cockpit
    print(f"  COCKPIT gap={cp['constraint']['gap_pcs']}  "
          f"top={cp['top_action']['key']}  "
          f"payback={cp['top_action']['payback_months']}")
    g6000 = next(x for x in lab["grid"] if x["demand"] == 6000 and x["margin"] == 3.0)
    print(f"  LAB grid={len(lab['grid'])}  top6000={g6000['top']}  "
          f"payback={g6000['payback_months']}")
    print(f"  DIAG presets={len(diag['presets'])}  gap={diag['base']['gap_pcs']}  "
          f"headline={diag['base']['headline']}")
    rc = {x['key']: x for x in recompute['profiles']}
    print(f"  RECOMPUTE 3C={rc['3c']['top_payback_months']} auto={rc['auto']['top_payback_months']} "
          f"food={rc['food']['second_payback_months']} pharma={rc['pharma']['top_payback_months']}->{rc['pharma']['second_payback_months']}")
    print(f"  MAINLINE acts={len(mainline['acts'])} gap={mainline['metrics']['gap_pcs']} "
          f"pages={mainline['stats']['mainline_pages']}+{mainline['stats']['appendix_pages']}")
    print(f"  OVERVIEW tests={overview['stats']['tests']}  "
          f"pages={overview['stats']['pages']}  stops={len(overview['stops'])}")
    print(f"  PM optimal={pm['optimal']['interval_h']}h  current={pm['current']['interval_h']}h  "
          f"save={pm['comparison']['saving_cny_per_year']:.0f}  "
          f"avail={pm['current']['availability_pct']}->{pm['optimal']['availability_pct']}%")
    sk = skills["states"]
    print(f"  SKILLS cur={sk[0]['missing_prob_pct']}% two={sk[1]['missing_prob_pct']}% "
          f"payback={sk[1]['payback_months']}mo")
    sl = learning["scenarios"]
    print(f"  SETUP 4/day={sl[0]['steady_avg_min']}min save={sl[0]['annual_saved_h']}h  "
          f"weekly={sl[3]['steady_avg_min']}min save={sl[3]['annual_saved_h']}h")
    sa = sampling["thresholds"]
    print(f"  SAMPLING Pa@1%={sa['pa_at_aql_pct']}%  AOQ={sa['aoq_at_aql_pct']}%  "
          f"LTPD={sa['ltpd_pct']}%  escapes={sa['escapes_at_aql']}")
    sp = shifts["comparison"]
    print(f"  SHIFT 3v1={sp['capacity_ratio_3v1']}x  "
          f"unit 1/2/3={shifts['patterns'][0]['unit_cost_at_capacity']}/"
          f"{shifts['patterns'][1]['unit_cost_at_capacity']}/"
          f"{shifts['patterns'][2]['unit_cost_at_capacity']}  gap3v2={sp['unit_cost_gap_3v2_pct']}%")
    if xlsx_path:
        print(f"  workbook={xlsx_path}")

    return GatewayArtifacts(
        out_dir=out, twin=twin, aas=shells, trace_summary=trace_summary,
        trace_records=trace_dicts, integration=integration, historian=historian,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="PLC × SCARA 工业 4.0 升级层")
    ap.add_argument("--scenario", default="baseline", choices=list(SCENARIOS))
    ap.add_argument("--out", default=None, help="输出目录，默认 out/industry40")
    ap.add_argument("--baseline", default=None, help="用于节拍漂移对比的 baseline result.json")
    ap.add_argument("--sample-dt", type=float, default=1.0, help="遥测采样周期，默认 1 s")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    args = ap.parse_args()

    artifacts = run_scenario(args.scenario, args.out, args.baseline, args.sample_dt)
    if args.serve:
        serve(artifacts, host=args.host, port=args.port)
    else:
        print(f"  dashboard: {artifacts.out_dir / 'index.html'}")
        print(f"  api:       python -m industry40.run --scenario {args.scenario} --serve --port {args.port}")
        if artifacts.historian:
            artifacts.historian.close()


if __name__ == "__main__":
    main()
