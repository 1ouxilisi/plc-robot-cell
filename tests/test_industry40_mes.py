"""MES-lite 测试：工单、物料呼叫、质量放行、班次与只读 API。"""
from __future__ import annotations

import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from industry40.gateway import GatewayArtifacts, make_server
from industry40.run import run_scenario
from industry40.counts import CORE_TESTS


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    out = tmp_path_factory.mktemp("i40-mes")
    a = run_scenario("baseline", out, sample_dt=30.0)
    yield a
    if a.historian:
        a.historian.close()


@pytest.fixture(scope="module")
def mes(artifacts):
    return artifacts.twin["mes"]


def test_order_matches_baseline_counts(mes):
    o = mes["order"]
    assert o["order_id"] == "WO-DEMO-001"
    assert o["planned_qty"] == 160
    assert (o["produced_qty"], o["good_qty"], o["rework_qty"], o["scrap_qty"], o["wip_qty"]) == (143, 140, 3, 2, 17)
    assert o["completion_pct"] == pytest.approx(89.4, abs=0.1)
    assert o["first_pass_yield_pct"] == pytest.approx(97.9, abs=0.1)
    assert o["status"] == "IN_PROGRESS"


def test_material_calls_reflect_bin_changes(mes):
    calls = mes["material_calls"]
    assert len(calls) == 4
    assert [c["call_id"] for c in calls] == ["MC-001", "MC-002", "MC-003", "MC-004"]
    assert sum(c["status"] == "DELIVERED" for c in calls) == 3
    assert calls[-1]["bin_id"] == "B"
    assert calls[-1]["status"] == "OPEN"
    inv = mes["inventory"]
    raw, rework = inv["items"]
    assert (raw["opening_qty"], raw["receipt_qty"], raw["issued_qty"], raw["on_hand_qty"]) == (52, 108, 160, 0)
    assert raw["status"] == "REORDER"
    assert (rework["receipt_qty"], rework["on_hand_qty"], rework["open_demand_qty"], rework["shortage_qty"]) == (3, 3, 36, 33)
    assert rework["status"] == "SHORTAGE"
    assert inv["totals"]["shortage_qty"] == 33


def test_quality_release_is_conditional(mes):
    q = mes["quality"]
    assert q["lot_id"] == "LOT-DEMO-001"
    assert (q["inspected_qty"], q["released_qty"], q["rework_qty"], q["scrap_qty"]) == (143, 140, 3, 2)
    assert q["disposition"] == "CONDITIONAL_RELEASE"
    assert q["first_pass_yield_pct"] == pytest.approx(97.9, abs=0.1)


def test_shift_report_matches_twin(mes, artifacts):
    s = mes["shift"]
    k = artifacts.twin["kpi"]
    assert s["oee_pct"] == pytest.approx(k["oee_pct"], abs=0.1)
    assert s["uph"] == pytest.approx(k["uph"], abs=1)
    assert s["health_score"] == pytest.approx(artifacts.twin["maintenance"]["health_score"], abs=0.1)
    assert s["trace_coverage_pct"] == pytest.approx(100.0, abs=0.1)


def test_mes_workbook_export(artifacts):
    from openpyxl import load_workbook

    path = artifacts.out_dir / "MES运营分析.xlsx"
    assert path.exists()
    wb = load_workbook(path, data_only=False)
    assert wb.sheetnames == ["MES总览", "工单", "物料呼叫", "库存齐套", "质量放行", "班次KPI",
                             "APS排产", "OEE损失", "ISA95", "口径与校验"]
    assert wb["工单"]["I3"].value == "=IF(C3=0,0,D3/C3)"
    assert wb["APS排产"]["B13"].value == "=COUNTA(B7:B10)"
    assert wb["OEE损失"]["B13"].value == "=SUM(B8:B12)"
    assert wb["库存齐套"]["E5"].value == "=B5+C5-D5"
    assert wb["库存齐套"]["H6"].value == "=MAX(0,G6-E6)"
    assert wb["口径与校验"]["B5"].value.startswith("=IF(ABS(")
    wb.close()

    # AOI 页：把已提交的 5 折指标复制到临时 out，验证 11 表分支。
    from industry40.mes_export import export_mes_workbook

    repo = Path(__file__).resolve().parents[1]
    aoi_root = artifacts.out_dir.parent / "aoi-workbook"
    (aoi_root / "industry40").mkdir(parents=True, exist_ok=True)
    (aoi_root / "ai" / "aoi_cv").mkdir(parents=True, exist_ok=True)
    for name in ("metrics.json", "threshold_policy.json", "quality_policy.json",
                 "oof_predictions.csv"):
        shutil.copyfile(repo / "out" / "ai" / "aoi_cv" / name,
                        aoi_root / "ai" / "aoi_cv" / name)
    aoi_path = export_mes_workbook(artifacts.twin, aoi_root / "industry40" / "MES运营分析.xlsx")
    wb_aoi = load_workbook(aoi_path, data_only=False)
    assert len(wb_aoi.sheetnames) == 11
    assert wb_aoi.sheetnames[-1] == "AOI模型"
    assert wb_aoi["AOI模型"]["B6"].value == pytest.approx(0.9457, abs=1e-4)
    assert wb_aoi["AOI模型"]["E38"].value == "=C39/(C38+C39)"
    assert wb_aoi["MES总览"]["B17"].value.startswith("=TEXT('AOI模型'!B6")
    assert wb_aoi["MES总览"]["A19"].value == "AOI 处置清单"
    assert "99 条" in wb_aoi["MES总览"]["B19"].value
    wb_aoi.close()


def test_isa95_layers(mes):
    layers = {x["level"]: x for x in mes["isa95"]}
    assert set(layers) == {"L0", "L1", "L2", "L3", "L4"}
    assert "MES-lite" in layers["L3"]["implementation"]
    assert "ERP" in layers["L4"]["implementation"]


def test_mes_gateway_endpoints(artifacts):
    repo = Path(__file__).resolve().parents[1]
    api_out = artifacts.out_dir.parent / "aoi-api-out"
    (api_out / "ai" / "aoi_cv").mkdir(parents=True, exist_ok=True)
    for name in ("metrics.json", "threshold_policy.json", "quality_policy.json",
                 "oof_predictions.csv"):
        shutil.copyfile(repo / "out" / "ai" / "aoi_cv" / name,
                        api_out / "ai" / "aoi_cv" / name)
    api = GatewayArtifacts(out_dir=api_out, twin=artifacts.twin, aas=artifacts.aas,
                           trace_summary=artifacts.trace_summary,
                           trace_records=artifacts.trace_records,
                           integration=artifacts.integration, historian=artifacts.historian)
    httpd = make_server(api, port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        for path in ["/api/v1/mes", "/api/v1/aoi", "/api/v1/aoi/gate", "/api/v1/orders", "/api/v1/materials",
                     "/api/v1/quality", "/api/v1/shift", "/api/v1/schedule",
                     "/api/v1/order-run", "/api/v1/order-run-rolling",
                     "/api/v1/order-run-parallel", "/api/v1/staffing",
                     "/api/v1/rush-order", "/api/v1/rush-disruption",
                     "/api/v1/common-cause", "/api/v1/common-scope",
                     "/api/v1/recovery-matrix", "/api/v1/split-recovery",
                     "/api/v1/split-overhead", "/api/v1/config-scan",
                     "/api/v1/yield-capacity", "/api/v1/schedule-risk",
                     "/api/v1/promise-buffer", "/api/v1/ctp-quote", "/api/v1/insertion-cost", "/api/v1/material-promise", "/api/v1/rework-promise", "/api/v1/maintenance-window", "/api/v1/material-quantity", "/api/v1/quality-gate-staffing", "/api/v1/teep-capacity", "/api/v1/mix-capacity", "/api/v1/evidence-length", "/api/v1/release-policy", "/api/v1/capacity-roi", "/api/v1/min-lot", "/api/v1/loss-portfolio", "/api/v1/data-freshness", "/api/v1/wip-exposure", "/api/v1/decision-cockpit", "/api/v1/cockpit-lab", "/api/v1/diagnostic-entry", "/api/v1/overview", "/api/v1/pm-policy", "/api/v1/shift-pattern", "/api/v1/incoming-sampling", "/api/v1/setup-learning", "/api/v1/skills-matrix", "/api/v1/mainline", "/api/v1/recompute", "/api/v1/audit",
                     "/api/v1/reschedule",
                     "/api/v1/losses", "/api/v1/inventory"]:
            with urllib.request.urlopen(base + path, timeout=5) as resp:
                assert resp.status == 200
                data = json.loads(resp.read().decode("utf-8"))
                assert data
        with urllib.request.urlopen(base + "/api/v1/orders", timeout=5) as resp:
            order = json.loads(resp.read().decode("utf-8"))
            assert order["order_id"] == "WO-DEMO-001"
        with urllib.request.urlopen(base + "/api/v1/schedule", timeout=5) as resp:
            plan = json.loads(resp.read().decode("utf-8"))
            assert plan["plan_id"] == "APS-DEMO-01"
            assert plan["totals"]["orders"] == 4
        with urllib.request.urlopen(base + "/api/v1/order-run", timeout=5) as resp:
            orun = json.loads(resp.read().decode("utf-8"))
            assert orun["recommended"] == "balanced"
            assert orun["comparison"]["balanced_setup_min"] == 14
            assert orun["capacity"]["available_min"] == 384
            assert orun["material"]["material_id"] == "KIT-M3"
            selected = next(p for p in orun["plans"] if p["name"] == orun["recommended"])
            assert selected["totals"]["feasible"] is True
            assert selected["totals"]["material_wait_min"] == 20.0
        with urllib.request.urlopen(base + "/api/v1/order-run-rolling", timeout=5) as resp:
            rolling = json.loads(resp.read().decode("utf-8"))
            assert rolling["schema"] == "plc-scara/order-run-rolling/1.0"
            cur = rolling["current"]
            fast = rolling["split_receipt"]
            cur_plan = next(p for p in cur["plans"] if p["name"] == cur["recommended"])
            fast_plan = next(p for p in fast["plans"] if p["name"] == fast["recommended"])
            assert cur_plan["totals"]["shift_count"] == 2
            assert cur_plan["totals"]["late_orders"] == 1
            assert fast_plan["totals"]["shift_count"] == 1
            assert fast_plan["totals"]["late_orders"] == 0
        with urllib.request.urlopen(base + "/api/v1/order-run-parallel", timeout=5) as resp:
            par = json.loads(resp.read().decode("utf-8"))
            assert par["schema"] == "plc-scara/order-run-parallel/1.0"
            assert par["comparison"]["current_gain_min"] == 0.0
            assert par["comparison"]["parallel_kitted_end"] == 195.6
        with urllib.request.urlopen(base + "/api/v1/staffing", timeout=5) as resp:
            staff = json.loads(resp.read().decode("utf-8"))
            assert staff["schema"] == "plc-scara/staffing/1.0"
            assert staff["comparison"]["single_handover_end"] == 389.7
            assert staff["comparison"]["dual_handover_end"] == 195.6
        with urllib.request.urlopen(base + "/api/v1/rush-order", timeout=5) as resp:
            rush = json.loads(resp.read().decode("utf-8"))
            assert rush["schema"] == "plc-scara/rush-order/1.0"
            assert rush["comparison"]["single_rush_end"] == 411.2
            assert rush["comparison"]["dual_rush_end"] == 220.6
        with urllib.request.urlopen(base + "/api/v1/rush-disruption", timeout=5) as resp:
            disruption = json.loads(resp.read().decode("utf-8"))
            assert disruption["schema"] == "plc-scara/rush-disruption/1.0"
            assert disruption["comparison"]["fixed_end"] == 245.6
            assert disruption["comparison"]["reroute_end"] == 227.1
        with urllib.request.urlopen(base + "/api/v1/common-cause", timeout=5) as resp:
            common = json.loads(resp.read().decode("utf-8"))
            assert common["schema"] == "plc-scara/common-cause/1.0"
            assert common["comparison"]["fixed_end"] == 245.6
            assert common["comparison"]["reroute_end"] == 252.1
            assert common["comparison"]["reserve_end"] == 287.4
        with urllib.request.urlopen(base + "/api/v1/common-scope", timeout=5) as resp:
            scope = json.loads(resp.read().decode("utf-8"))
            assert scope["schema"] == "plc-scara/common-scope/1.0"
            by = {x["name"]: x for x in scope["scopes"]}
            assert by["network"]["fixed_end"] == 245.6
            assert by["fixture"]["fixed_late_orders"] == 0
        with urllib.request.urlopen(base + "/api/v1/recovery-matrix", timeout=5) as resp:
            matrix = json.loads(resp.read().decode("utf-8"))
            assert matrix["schema"] == "plc-scara/recovery-matrix/1.0"
            rec = {x["scope"]: x for x in matrix["comparison"]["recommendations"]}
            assert rec["network"]["due_first"] == "reserve"
            assert rec["fixture"]["due_first"] == "fixed"
        with urllib.request.urlopen(base + "/api/v1/split-recovery", timeout=5) as resp:
            split = json.loads(resp.read().decode("utf-8"))
            assert split["schema"] == "plc-scara/split-recovery/1.0"
            rec = {x["scope"]: x for x in split["comparison"]["recommendations"]}
            assert rec["network"]["flow_first"] == "split"
            assert rec["fixture"]["due_first"] == "fixed"
            by = {x["scope"]: x for x in split["comparison"]["split"]}
            assert by["network"]["qty_cell1"] == 270
            assert by["network"]["makespan_min"] == 233.2
        with urllib.request.urlopen(base + "/api/v1/split-overhead", timeout=5) as resp:
            overhead = json.loads(resp.read().decode("utf-8"))
            assert overhead["schema"] == "plc-scara/split-overhead/1.0"
            hd = {x["scope"]: x for x in overhead["comparison"]["headroom"]}
            assert hd["network"]["verdict"] == "split"
            assert hd["power"]["verdict"] == "fixed"
            assert hd["power"]["late_headroom"] == 4.4
        with urllib.request.urlopen(base + "/api/v1/config-scan", timeout=5) as resp:
            config = json.loads(resp.read().decode("utf-8"))
            assert config["schema"] == "plc-scara/config-scan/1.0"
            cur = config["comparison"]["current"]
            assert cur["single_load_min"] == 396.6
            assert cur["verdict"] == "需双台"
            sens = {x["setup_min"]: x for x in config["comparison"]["setup_sensitivity"]}
            assert sens[5.0]["verdict"] == "单台可行"
        with urllib.request.urlopen(base + "/api/v1/yield-capacity", timeout=5) as resp:
            yc = json.loads(resp.read().decode("utf-8"))
            assert yc["schema"] == "plc-scara/yield-capacity/1.0"
            cur = yc["comparison"]["current"]
            assert cur["load_good_min"] == 404.9
            assert cur["hidden_gap_min"] == 8.3
            assert yc["comparison"]["breakeven"]["setup10"]["good_max"] == 4807
        with urllib.request.urlopen(base + "/api/v1/schedule-risk", timeout=5) as resp:
            risk = json.loads(resp.read().decode("utf-8"))
            assert risk["schema"] == "plc-scara/schedule-risk/1.0"
            assert risk["comparison"]["best_on_time"] == "edd"
            assert risk["comparison"]["balanced_on_time_pct"] == 57.2
            by = {p["name"]: p for p in risk["plans"]}
            assert by["edd"]["risk"]["on_time_pct"] == 80.8
        with urllib.request.urlopen(base + "/api/v1/promise-buffer", timeout=5) as resp:
            buffer_doc = json.loads(resp.read().decode("utf-8"))
            assert buffer_doc["schema"] == "plc-scara/promise-buffer/1.0"
            t90 = buffer_doc["thresholds"]["target_90"]
            assert t90["edd_buffer_min"] == 10.4
            assert t90["balanced_buffer_min"] == 18.7
            assert t90["saving_vs_balanced_min"] == 8.3
        with urllib.request.urlopen(base + "/api/v1/ctp-quote", timeout=5) as resp:
            ctp = json.loads(resp.read().decode("utf-8"))
            assert ctp["schema"] == "plc-scara/ctp-quote/1.0"
            assert ctp["deterministic"]["inquiry_end_min"] == 511.5
            assert ctp["requested_service"]["inquiry_on_time_pct"] == 57.6
            assert ctp["thresholds"]["target_90"]["due_min"] == 605.3
            assert ctp["quote"]["recommended_due_min"] == 610
        with urllib.request.urlopen(base + "/api/v1/insertion-cost", timeout=5) as resp:
            ins = json.loads(resp.read().decode("utf-8"))
            assert ins["schema"] == "plc-scara/insertion-cost/1.0"
            assert ins["pareto_positions"] == [3, 4]
            assert ins["comparison"]["no_harm_due_min"] == 511.5
            assert ins["comparison"]["tail"]["inquiry_on_time_pct"] == 2.8
            assert ins["comparison"]["same_family"]["existing_late_min"] == 139.7
        with urllib.request.urlopen(base + "/api/v1/material-promise", timeout=5) as resp:
            mat = json.loads(resp.read().decode("utf-8"))
            assert mat["schema"] == "plc-scara/material-promise/1.0"
            assert mat["deterministic"]["latest_zero_late_receipt_min"] == 340
            assert mat["comparison"]["nominal_on_time_pct"] == 57.2
            assert mat["comparison"]["best_on_time_pct"] == 68.4
            assert mat["comparison"]["still_below_90"] is True
        with urllib.request.urlopen(base + "/api/v1/rework-promise", timeout=5) as resp:
            rw = json.loads(resp.read().decode("utf-8"))
            assert rw["schema"] == "plc-scara/rework-promise/1.0"
            assert rw["cases"][0]["rework_units"] == 110
            assert rw["cases"][2]["load_min"] == 440.0
            assert rw["cases"][2]["over_min"] == 56.0
            assert rw["thresholds"]["max_rework_min_per_pc"] == 3.49
        with urllib.request.urlopen(base + "/api/v1/maintenance-window", timeout=5) as resp:
            mw = json.loads(resp.read().decode("utf-8"))
            assert mw["schema"] == "plc-scara/maintenance-window/1.0"
            assert mw["clean_start_min"] == 294
            assert mw["early"]["late_min"] == 24.0
            assert mw["tail"]["late_orders"] == 0
            assert mw["dual_early"]["wall_clock_min"] == 225.6
        with urllib.request.urlopen(base + "/api/v1/material-quantity", timeout=5) as resp:
            mq = json.loads(resp.read().decode("utf-8"))
            assert mq["schema"] == "plc-scara/material-quantity/1.0"
            assert mq["thresholds"]["safety_at_bom_qty"] == 82
            assert mq["thresholds"]["receipt_for_full_safety_qty"] == 1318
            assert mq["thresholds"]["receipt_for_order_only_qty"] == 1118
            assert mq["cases"][0]["fill_rate_pct"] == 97.7
        with urllib.request.urlopen(base + "/api/v1/quality-gate-staffing", timeout=5) as resp:
            qg = json.loads(resp.read().decode("utf-8"))
            assert qg["schema"] == "plc-scara/quality-gate-staffing/1.0"
            assert qg["action_counts"] == {"review": 343, "reject": 416, "escape": 49}
            assert qg["cases"][0]["staff_required"] == 2
            assert qg["cases"][2]["load_min"] == 1347.0
            assert qg["cases"][2]["staff_required"] == 4
        with urllib.request.urlopen(base + "/api/v1/teep-capacity", timeout=5) as resp:
            tp = json.loads(resp.read().decode("utf-8"))
            assert tp["schema"] == "plc-scara/teep-capacity/1.0"
            assert tp["teep"]["oee_pct"] == 94.6
            assert tp["teep"]["teep_pct"] == 75.7
            assert tp["single_machine"]["over_min"] == 12.6
            assert tp["single_machine"]["stop_needed_min"] == 83.4
        with urllib.request.urlopen(base + "/api/v1/mix-capacity", timeout=5) as resp:
            mx = json.loads(resp.read().decode("utf-8"))
            assert mx["schema"] == "plc-scara/mix-capacity/1.0"
            assert mx["range"]["run_swing_min"] == 46.2
            assert mx["range"]["all_p02_over_min"] == 0.8
            assert mx["scenarios"][0]["name"] == "current"
        with urllib.request.urlopen(base + "/api/v1/evidence-length", timeout=5) as resp:
            ev = json.loads(resp.read().decode("utf-8"))
            assert ev["schema"] == "plc-scara/evidence-length/1.0"
            assert ev["interval"]["fpy_low_pct"] == 94.0
            assert ev["interval"]["oee_low_pct"] == 90.8
            assert ev["sample_scan"][1]["sample_pcs"] == 790
        with urllib.request.urlopen(base + "/api/v1/release-policy", timeout=5) as resp:
            rl = json.loads(resp.read().decode("utf-8"))
            assert rl["schema"] == "plc-scara/release-policy/1.0"
            assert rl["policies"][0]["avg_wip_pcs"] == 2530.5
            assert rl["policies"][2]["avg_wip_pcs"] == 656.3
            assert rl["comparison"]["avg_wip_reduction_pct"] == 74.1
        with urllib.request.urlopen(base + "/api/v1/capacity-roi", timeout=5) as resp:
            roi = json.loads(resp.read().decode("utf-8"))
            assert roi["schema"] == "plc-scara/capacity-roi/1.0"
            assert roi["cases"][0]["payback_months"] == 49.7
            assert roi["cases"][1]["payback_months"] == 1.8
            assert roi["comparison"]["demand_for_24m"] == 5255
        with urllib.request.urlopen(base + "/api/v1/min-lot", timeout=5) as resp:
            ml = json.loads(resp.read().decode("utf-8"))
            assert ml["schema"] == "plc-scara/min-lot/1.0"
            assert [x["break_even_pcs"] for x in ml["products"]] == [143, 133, 151]
            assert ml["cases"][0]["net_cny"] == -45.0
            assert ml["cases"][1]["net_cny"] == 99.0
        with urllib.request.urlopen(base + "/api/v1/loss-portfolio", timeout=5) as resp:
            lp = json.loads(resp.read().decode("utf-8"))
            assert lp["schema"] == "plc-scara/loss-portfolio/1.0"
            assert lp["loss_minutes"]["planned_stop"] == 12.6
            assert lp["levers"][0]["max_capex_12m_cny"] == 135000.0
            assert lp["total_recovered_pcs_per_shift"] == 478
        with urllib.request.urlopen(base + "/api/v1/data-freshness", timeout=5) as resp:
            fr = json.loads(resp.read().decode("utf-8"))
            assert fr["schema"] == "plc-scara/data-freshness/1.0"
            assert [x["max_stale_pieces"] for x in fr["layers"]] == [1, 2, 15, 72, 858, 5100]
            assert fr["comparison"]["plc_to_dashboard_ratio"] == 500
            assert fr["layers"][0]["can_stop_line"] is True
        with urllib.request.urlopen(base + "/api/v1/wip-exposure", timeout=5) as resp:
            we = json.loads(resp.read().decode("utf-8"))
            assert we["schema"] == "plc-scara/wip-exposure/1.0"
            assert [x["suspect_pcs"] for x in we["policies"]] == [2530, 1477, 656]
            assert we["comparison"]["freed_inventory_value_cny"] == 22490.0
            assert we["comparison"]["saved_carrying_cost_cny_per_year"] == 4048.0
        with urllib.request.urlopen(base + "/api/v1/decision-cockpit", timeout=5) as resp:
            cp = json.loads(resp.read().decode("utf-8"))
            assert cp["schema"] == "plc-scara/decision-cockpit/1.0"
            assert cp["constraint"]["gap_pcs"] == 181
            assert cp["levers"][0]["key"] == "plan_stop"
            assert cp["top_action"]["payback_months"] == 1.8
            assert cp["bundle"]["one_off_cash_release_cny"] == 22490.0
        with urllib.request.urlopen(base + "/api/v1/cockpit-lab", timeout=5) as resp:
            lab = json.loads(resp.read().decode("utf-8"))
            assert lab["schema"] == "plc-scara/cockpit-lab/1.0"
            assert len(lab["grid"]) == 42
            assert lab["thresholds"]["second_24m_margin_cny"] == 5.57
            assert lab["base"]["top_action"]["payback_months"] == 1.8
            g = next(x for x in lab["grid"] if x["demand"] == 6000 and x["margin"] == 3.0)
            assert g["top"] == "second_machine" and g["payback_months"] == 6.9
        with urllib.request.urlopen(base + "/api/v1/diagnostic-entry", timeout=5) as resp:
            dg = json.loads(resp.read().decode("utf-8"))
            assert dg["schema"] == "plc-scara/diagnostic-entry/1.0"
            assert len(dg["presets"]) == 4
            assert dg["base"]["gap_pcs"] == 181
            assert dg["base"]["top_action"]["key"] == "plan_stop"
        with urllib.request.urlopen(base + "/api/v1/overview", timeout=5) as resp:
            ov = json.loads(resp.read().decode("utf-8"))
            assert ov["schema"] == "plc-scara/overview/1.0"
            assert ov["stats"]["tests"] == CORE_TESTS
            assert ov["stats"]["pages"] == 54
            assert len(ov["stops"]) == 3 and len(ov["capabilities"]) == 6
        with urllib.request.urlopen(base + "/api/v1/pm-policy", timeout=5) as resp:
            pm = json.loads(resp.read().decode("utf-8"))
            assert pm["schema"] == "plc-scara/pm-policy/1.0"
            assert pm["current"]["interval_h"] == 72.0
            assert 100 <= pm["optimal"]["interval_h"] <= 200
            assert pm["comparison"]["saving_cny_per_year"] > 0
        with urllib.request.urlopen(base + "/api/v1/shift-pattern", timeout=5) as resp:
            sp = json.loads(resp.read().decode("utf-8"))
            assert sp["schema"] == "plc-scara/shift-pattern/1.0"
            assert [p["shifts"] for p in sp["patterns"]] == [1, 2, 3]
            assert sp["comparison"]["capacity_ratio_3v1"] == 2.79
            assert sp["patterns"][1]["unit_cost_at_capacity"] < sp["patterns"][0]["unit_cost_at_capacity"]
        with urllib.request.urlopen(base + "/api/v1/incoming-sampling", timeout=5) as resp:
            sa = json.loads(resp.read().decode("utf-8"))
            assert sa["schema"] == "plc-scara/incoming-sampling/1.0"
            assert sa["thresholds"]["pa_at_aql_pct"] == 95.3
            assert sa["capacity"]["full_inspection_shifts"] == 10.0
        with urllib.request.urlopen(base + "/api/v1/setup-learning", timeout=5) as resp:
            sl = json.loads(resp.read().decode("utf-8"))
            assert sl["schema"] == "plc-scara/setup-learning/1.0"
            assert len(sl["scenarios"]) == 4
            assert sl["scenarios"][0]["steady_avg_min"] < sl["scenarios"][-1]["steady_avg_min"]
        with urllib.request.urlopen(base + "/api/v1/skills-matrix", timeout=5) as resp:
            sk = json.loads(resp.read().decode("utf-8"))
            assert sk["schema"] == "plc-scara/skills-matrix/1.0"
            assert len(sk["states"]) == 3
            assert sk["states"][1]["payback_months"] < 12
        with urllib.request.urlopen(base + "/api/v1/mainline", timeout=5) as resp:
            ml = json.loads(resp.read().decode("utf-8"))
            assert ml["schema"] == "plc-scara/mainline/1.0"
            assert len(ml["acts"]) == 3
            assert ml["stats"]["mainline_pages"] == 12
        with urllib.request.urlopen(base + "/api/v1/recompute", timeout=5) as resp:
            rc = json.loads(resp.read().decode("utf-8"))
            assert rc["schema"] == "plc-scara/recompute/1.0"
            assert len(rc["profiles"]) == 4
        with urllib.request.urlopen(base + "/api/v1/audit", timeout=5) as resp:
            au = json.loads(resp.read().decode("utf-8"))
            assert au["schema"] == "plc-scara/delivery-audit/1.0"
            assert au["status"] == "PASS"
        with urllib.request.urlopen(base + "/api/v1/diagnose?demand=5500&margin=2&setup=8", timeout=5) as resp:
            dg = json.loads(resp.read().decode("utf-8"))
            assert dg["schema"] == "plc-scara/diagnose/1.0"
            assert dg["gap_pcs"] == 560
            assert dg["top_action"]["key"] == "second_machine"
        with pytest.raises(urllib.error.HTTPError) as bad:
            urllib.request.urlopen(base + "/api/v1/diagnose?margin=0", timeout=5)
        assert bad.value.code == 400
        with urllib.request.urlopen(base + "/api/v1/parameters", timeout=5) as resp:
            pl = json.loads(resp.read().decode("utf-8"))
            assert pl["schema"] == "plc-scara/parameter-ledger/1.0"
            assert pl["stats"]["total"] == 20
        with urllib.request.urlopen(base + "/api/v1/openapi.json", timeout=5) as resp:
            op = json.loads(resp.read().decode("utf-8"))
            assert "/api/v1/diagnose" in op["paths"]
        with urllib.request.urlopen(base + "/api/v1/reschedule", timeout=5) as resp:
            rs = json.loads(resp.read().decode("utf-8"))
            assert rs["event"]["freeze_after_order"] == "WO-DEMO-002"
            assert rs["event"]["downtime_min"] == 30.0
            assert rs["recommended"] == "reschedule"
            assert rs["comparison"]["reschedule_late_orders"] == 0
        with urllib.request.urlopen(base + "/api/v1/losses", timeout=5) as resp:
            loss = json.loads(resp.read().decode("utf-8"))
            assert loss["check_sum_s"] == 600.0
            assert loss["productive_s"] == 533.4
        with urllib.request.urlopen(base + "/api/v1/aoi", timeout=5) as resp:
            aoi = json.loads(resp.read().decode("utf-8"))
            assert aoi["available"] is True
            assert aoi["dataset"]["unique_images"] == 626
            assert aoi["oof"]["confusion"]["tp"] == 42
            assert aoi["threshold_policy"]["cross_fitted"]["confusion"]["tp"] == 46
        with urllib.request.urlopen(base + "/api/v1/aoi/gate", timeout=5) as resp:
            gate = json.loads(resp.read().decode("utf-8"))
            assert gate["available"] is True
            assert gate["policy"]["threshold"] == 0.18
            assert gate["decisions"] == {"pass": 527, "review": 42, "reject": 51, "escape": 6}
            assert gate["cost"]["basis"] == "in_sample_global_threshold_scan"
            assert gate["cost"]["relative"] == 102
            assert gate["cost"]["baseline_0_29"] == 122
            assert gate["cost"]["cross_fitted"]["cost"] == 142
            assert gate["cost"]["cross_fitted"]["savings_vs_fixed_0_29_pct"] == -16.4
            assert gate["cost"]["cross_fitted"]["thresholds"] == [0.19, 0.18, 0.07, 0.18, 0.07]
            assert gate["rates"]["escape_rate_pct"] == 10.53
            assert [x["decision"] for x in gate["disposition_plan"]] == [
                "PASS", "REVIEW", "REJECT", "ESCAPE"]
            assert gate["action_summary"]["total"] == 99
            assert gate["action_summary"]["matches_gate"] is True
            assert len(gate["actions"]) == 99
            assert {x["decision"] for x in gate["actions"]} == {"REVIEW", "REJECT", "ESCAPE"}
        with urllib.request.urlopen(base + "/api/v1/aoi/actions?decision=ESCAPE", timeout=5) as resp:
            actions = json.loads(resp.read().decode("utf-8"))
            assert actions["count"] == 6
            assert all(x["decision"] == "ESCAPE" for x in actions["actions"])
            assert actions["summary"]["by_decision"]["ESCAPE"] == 6
        with urllib.request.urlopen(base + "/api/v1/mes", timeout=5) as resp:
            mes_api = json.loads(resp.read().decode("utf-8"))
            assert mes_api["order"]["order_id"] == "WO-DEMO-001"
            assert mes_api["aoi"]["available"] is True
            assert mes_api["aoi_gate"]["decisions"]["escape"] == 6
        with urllib.request.urlopen(base + "/api/v1/summary", timeout=5) as resp:
            summary = json.loads(resp.read().decode("utf-8"))
            assert summary["mes"]["aoi"]["dataset"]["unique_images"] == 626
            assert summary["mes"]["aoi_gate"]["available"] is True
        with urllib.request.urlopen(base + "/api/v1/quality", timeout=5) as resp:
            quality_api = json.loads(resp.read().decode("utf-8"))
            assert quality_api["aoi_gate"]["quality_lot"]["lot_id"] == "AOI-REPLAY-001"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
