"""MES-lite 运营分析工作簿导出。

把 twin 里的工单、物料、质量、班次、APS 排产和 OEE 损失树写成可编辑 Excel；
派生列用公式，便于在表格里继续核对，而不是一份静态截图。
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

NAVY = "17365D"
BLUE = "1F4E78"
LIGHT = "D9EAF7"
GREY = "F2F2F2"
WHITE = "FFFFFF"
THIN = Side(style="thin", color="B7C9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _title(ws, text: str, width: int = 10):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=width)
    c = ws.cell(1, 1, text)
    c.font = Font(bold=True, size=14, color=WHITE)
    c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 28


def _sub(ws, text: str, row: int, width: int = 10):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width)
    c = ws.cell(row, 1, text)
    c.font = Font(size=9, color="6B7785")
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[row].height = 28


def _header(ws, row: int, headers: list[str]):
    for col, text in enumerate(headers, 1):
        c = ws.cell(row, col, text)
        c.font = Font(bold=True, color=WHITE, size=10)
        c.fill = PatternFill("solid", fgColor=BLUE)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[row].height = 26


def _widths(ws, widths: list[float]):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _print(ws, landscape: bool = False):
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True
    ws.print_area = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"


def _body(ws, row: int, values: list, pct_cols: set[int] | None = None,
          num_cols: set[int] | None = None, text_cols: set[int] | None = None):
    pct_cols = pct_cols or set()
    num_cols = num_cols or set()
    text_cols = text_cols or set()
    for col, value in enumerate(values, 1):
        c = ws.cell(row, col, value)
        c.border = BORDER
        c.alignment = Alignment(vertical="top", wrap_text=col in text_cols, indent=1)
        if col in pct_cols:
            c.number_format = "0.0%"
            c.alignment = Alignment(horizontal="center", vertical="top")
        elif col in num_cols:
            c.number_format = "#,##0.00"
    return row + 1


def _section(ws, row: int, text: str, width: int = 8):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width)
    c = ws.cell(row, 1, text)
    c.font = Font(bold=True, size=10, color=NAVY)
    c.fill = PatternFill("solid", fgColor=LIGHT)
    c.border = BORDER
    return row + 1


def export_mes_workbook(twin: dict, out_path: str | Path) -> Path:
    """把 MES 快照导出为带公式的 xlsx。"""
    mes = twin.get("mes") or {}
    order = mes.get("order") or {}
    quality = mes.get("quality") or {}
    shift = mes.get("shift") or {}
    calls = mes.get("material_calls") or []
    inventory = mes.get("inventory") or {}
    schedule = mes.get("schedule") or {}
    losses = mes.get("losses") or {}
    schedule_orders = schedule.get("orders") or []
    loss_items = losses.get("items") or []
    isa95 = mes.get("isa95") or []

    wb = Workbook()
    wb.calculation.fullCalcOnLoad = True
    ws = wb.active
    ws.title = "MES总览"

    # ---------- 总览 ----------
    _title(ws, "MES-lite 运营分析 · PLC × SCARA 柔性分拣单元", 6)
    _sub(ws, f"场景 {twin.get('scenario', '-')} · 600 s 仿真 · 数据源 out/industry40/twin.json；"
             "所有产出为仿真语义，不是现场 MES/ERP。", 2, 6)
    _header(ws, 4, ["指标", "数值", "单位", "口径"])
    rows = [
        ("生产工单", "=工单!A3", "", "当前工单"),
        ("计划数 / 产出 / WIP", "=工单!C3&\" / \"&工单!D3&\" / \"&工单!H3", "件", "计划、已放料、在制"),
        ("完成率", "=工单!I3", "", "产出 / 计划"),
        ("FPY", "=工单!J3", "", "良品 / 产出"),
        ("OEE", "=班次KPI!B3", "", "可用率 × 性能 × 质量"),
        ("UPH", "=班次KPI!B4", "件/小时", "600 s 折算"),
        ("单位良品能耗", "=班次KPI!B8", "kWh/1000", "估算，不是电表"),
        ("健康分", "=班次KPI!B9", "分", "规则模型"),
        ("APS 工单数 / 负荷", "=APS排产!B13&\" 单 / \"&TEXT(APS排产!B15,\"0.0%\")", "", "下一班演示排产"),
        ("OEE 损失合计", "=OEE损失!B13", "s", "计划停机 + 三项损失 + 有效"),
        ("质量放行", "=质量放行!H3", "", "条件放行"),
        ("库存风险", "=库存齐套!B11&\" 项缺口 / \"&库存齐套!B12&\" 件\"", "", "演示物料账"),
    ]
    r = 5
    for label, value, unit, note in rows:
        r = _body(ws, r, [label, value, unit, note], pct_cols={2} if label in {"完成率", "FPY", "OEE"} else set())
    ws.freeze_panes = "A5"
    _widths(ws, [24, 34, 13, 42])
    _print(ws, landscape=False)
    ws.sheet_view.showGridLines = False

    # ---------- 工单 ----------
    ws = wb.create_sheet("工单")
    _title(ws, "生产工单", 12)
    _header(ws, 2, ["工单号", "产品", "计划数", "产出", "良品", "返修", "报废", "WIP",
                     "完成率", "FPY", "状态", "交期"])
    r = 3
    _body(ws, r, [
        order.get("order_id", ""), order.get("product", ""), order.get("planned_qty", 0),
        order.get("produced_qty", 0), order.get("good_qty", 0), order.get("rework_qty", 0),
        order.get("scrap_qty", 0), order.get("wip_qty", 0),
        "=IF(C3=0,0,D3/C3)", "=IF(D3=0,0,E3/D3)", order.get("status", ""), order.get("due_date", ""),
    ], pct_cols={9, 10})
    ws.freeze_panes = "A3"
    _widths(ws, [16, 13, 10, 10, 10, 9, 9, 9, 10, 9, 16, 12])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- 物料 ----------
    ws = wb.create_sheet("物料呼叫")
    _title(ws, "物料呼叫与换箱", 9)
    _header(ws, 2, ["呼叫号", "箱", "物料", "申请数", "已交付", "交付率", "状态", "原因", "触发"])
    r = 3
    for c in calls:
        r = _body(ws, r, [
            c.get("call_id", ""), c.get("bin_id", ""), c.get("material", ""),
            c.get("requested_qty", 0), c.get("delivered_qty", 0),
            f"=IF(D{r}=0,0,E{r}/D{r})", c.get("status", ""), c.get("reason", ""), c.get("trigger", ""),
        ], pct_cols={6})
    ws.freeze_panes = "A3"
    _widths(ws, [11, 7, 20, 10, 10, 10, 13, 20, 17])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- 库存齐套 ----------
    ws = wb.create_sheet("库存齐套")
    _title(ws, "库存与齐套 · 演示物料账", 10)
    _sub(ws, "PLATE-01 期初按“已发料 = 已放料 + WIP”反推；安全库存为示例值，不是现场盘点或 ERP 主数据。", 2, 10)
    _header(ws, 4, ["物料", "期初", "入库", "已发料", "在库", "安全库存",
                     "未满足需求", "缺口", "状态", "口径"])
    inv_items = inventory.get("items") or []
    r = 5
    for item in inv_items:
        _body(ws, r, [
            item.get("material", ""), item.get("opening_qty", 0), item.get("receipt_qty", 0),
            item.get("issued_qty", 0), f"=B{r}+C{r}-D{r}", item.get("safety_stock_qty", 0),
            item.get("open_demand_qty", 0), f"=MAX(0,G{r}-E{r})",
            f'=IF(H{r}>0,"SHORTAGE",IF(E{r}<F{r},"REORDER","OK"))', item.get("note", ""),
        ], num_cols={2, 3, 4, 5, 6, 7, 8}, text_cols={10})
        for col in range(2, 9):
            ws.cell(r, col).number_format = "#,##0"
        ws.cell(r, 8).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(r, 9).alignment = Alignment(horizontal="center", vertical="top")
        r += 1
    ws.cell(9, 1, "物料项数"); ws.cell(9, 2, "=COUNTA(A5:A6)")
    ws.cell(10, 1, "补货项"); ws.cell(10, 2, '=COUNTIF(I5:I6,"REORDER")')
    ws.cell(11, 1, "缺口项"); ws.cell(11, 2, '=COUNTIF(I5:I6,"SHORTAGE")')
    ws.cell(12, 1, "缺口合计"); ws.cell(12, 2, "=SUM(H5:H6)")
    ws.cell(13, 1, "当前工单"); ws.cell(13, 2, "=工单!A3")
    for row in range(9, 14):
        ws.cell(row, 1).font = Font(bold=True)
        ws.cell(row, 1).fill = PatternFill("solid", fgColor=GREY)
        ws.cell(row, 1).border = BORDER
        ws.cell(row, 2).border = BORDER
        ws.cell(row, 2).alignment = Alignment(horizontal="right", indent=1)
    note_row = 15
    for note in inventory.get("boundaries", []):
        ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=10)
        c = ws.cell(note_row, 1, "• " + note)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.border = BORDER
        ws.row_dimensions[note_row].height = 30
        note_row += 1
    ws.freeze_panes = "A5"
    _widths(ws, [24, 10, 10, 10, 10, 10, 13, 10, 13, 50])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- 质量 ----------
    ws = wb.create_sheet("质量放行")
    _title(ws, "质量放行", 9)
    _header(ws, 2, ["批次", "工单", "检验", "放行", "返修", "报废", "FPY", "处置", "说明"])
    r = 3
    _body(ws, r, [
        quality.get("lot_id", ""), quality.get("order_id", ""), quality.get("inspected_qty", 0),
        quality.get("released_qty", 0), quality.get("rework_qty", 0), quality.get("scrap_qty", 0),
        "=IF(C3=0,0,D3/C3)", quality.get("disposition", ""), quality.get("note", ""),
    ], pct_cols={7}, text_cols={9})
    ws.row_dimensions[3].height = 34
    ws.freeze_panes = "A3"
    _widths(ws, [16, 16, 10, 10, 10, 10, 9, 26, 40])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- 班次 ----------
    ws = wb.create_sheet("班次KPI")
    _title(ws, "班次 KPI", 4)
    _header(ws, 2, ["指标", "数值", "单位", "口径"])
    shift_rows = [
        ("OEE", shift.get("oee_pct", 0) / 100.0, "", "可用率 × 性能 × 质量"),
        ("UPH", shift.get("uph", 0), "件/小时", "600 s 折算"),
        ("良品", shift.get("good_qty", 0), "件", "完成记录"),
        ("报废", shift.get("scrap_qty", 0), "件", "完成记录"),
        ("总电耗", shift.get("energy_kwh", 0), "kWh", "机器人+输送+控制+待机估算"),
        ("单位良品能耗", shift.get("kwh_per_1000_good", 0), "kWh/1000", "越低越好"),
        ("健康分", shift.get("health_score", 0), "分", f"风险 {shift.get('health_risk', '-')}"),
        ("追溯记录", shift.get("trace_records", 0), "条", "工件数字线程"),
        ("追溯覆盖", shift.get("trace_coverage_pct", 0) / 100.0, "", "记录 / 上线"),
    ]
    r = 3
    for label, value, unit, note in shift_rows:
        r = _body(ws, r, [label, value, unit, note],
                  pct_cols={2} if label in {"OEE", "追溯覆盖"} else set())
    ws.freeze_panes = "A3"
    _widths(ws, [20, 14, 13, 40])
    _print(ws, landscape=False)
    ws.sheet_view.showGridLines = False

    # ---------- APS ----------
    ws = wb.create_sheet("APS排产")
    _title(ws, "APS-lite 下一班排产与换型", 11)
    ws["A2"] = "UPH"; ws["B2"] = schedule.get("uph", 858)
    ws["A3"] = "规划时长(min)"; ws["B3"] = schedule.get("horizon_min", 480)
    ws["A4"] = "规则"; ws["B4"] = schedule.get("rule", "")
    for c in ("A2", "A3", "A4", "B2", "B3", "B4"):
        ws[c].fill = PatternFill("solid", fgColor=GREY)
        ws[c].border = BORDER
    ws.merge_cells("B4:K4")
    _header(ws, 6, ["顺序", "工单", "产品", "数量", "交期(min)", "换型(min)",
                     "换型开始", "加工开始", "加工结束", "余量(min)", "状态"])
    r = 7
    for o in schedule_orders:
        _body(ws, r, [
            o.get("sequence", 0), o.get("order_id", ""), o.get("product", ""), o.get("qty", 0),
            o.get("due_min", 0), o.get("changeover_min", 0),
            0 if r == 7 else f"=I{r-1}",
            f"=G{r}+F{r}",
            f"=H{r}+D{r}/$B$2*60",
            f"=E{r}-I{r}",
            f'=IF(J{r}<0,"LATE",IF(J{r}<15,"TIGHT","PLANNED"))',
        ], num_cols={8, 9, 10})
        r += 1
    # summary
    ws["A12"] = "合计数量"; ws["B12"] = "=SUM(D7:D10)"
    ws["A13"] = "工单数"; ws["B13"] = "=COUNTA(B7:B10)"
    ws["A14"] = "负荷(min)"; ws["B14"] = "=I10"
    ws["A15"] = "负荷率"; ws["B15"] = "=B14/B3"
    ws["B15"].number_format = "0.0%"
    ws["A16"] = "延期单数"; ws["B16"] = '=COUNTIF(K7:K10,"LATE")'
    for row in range(12, 17):
        ws.cell(row, 1).font = Font(bold=True)
        ws.cell(row, 1).fill = PatternFill("solid", fgColor=GREY)
        ws.cell(row, 1).border = BORDER
        ws.cell(row, 2).border = BORDER
        ws.cell(row, 2).alignment = Alignment(horizontal="right", indent=1)
    for row in range(7, 11):
        ws.cell(row, 1).alignment = Alignment(horizontal="center")
        ws.cell(row, 11).alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A7"
    _widths(ws, [14, 16, 13, 10, 11, 11, 11, 11, 11, 11, 13])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- OEE 损失 ----------
    ws = wb.create_sheet("OEE损失")
    _title(ws, "OEE 损失树 · 600 s 时间账", 4)
    ws["A2"] = "日历时间(s)"; ws["B2"] = losses.get("calendar_s", 600)
    ws["A3"] = "计划停机(s)"; ws["B3"] = losses.get("planned_stop_s", 0)
    ws["A4"] = "计划生产(s)"; ws["B4"] = "=B2-B3"
    ws["A5"] = "OEE"; ws["B5"] = losses.get("oee_pct", 0) / 100.0
    ws["B5"].number_format = "0.0%"
    for row in range(2, 6):
        ws.cell(row, 1).fill = PatternFill("solid", fgColor=GREY)
        ws.cell(row, 1).border = BORDER
        ws.cell(row, 1).font = Font(bold=True)
        ws.cell(row, 2).border = BORDER
    _header(ws, 7, ["项目", "秒", "占日历", "说明"])
    r = 8
    for x in loss_items:
        _body(ws, r, [x.get("label", ""), x.get("seconds", 0), f"=B{r}/$B$2", x.get("note", "")],
              pct_cols={3}, num_cols={2}, text_cols={4})
        r += 1
    # productive + total + check
    _body(ws, r, ["完全有效时间", f"=B2-SUM(B8:B{r-1})", f"=B{r}/$B$2", "日历时间 - 全部损失"],
          pct_cols={3}, num_cols={2}, text_cols={4})
    prod_row = r
    r += 1
    _body(ws, r, ["合计", f"=SUM(B8:B{prod_row})", f"=B{r}/$B$2", "应等于日历时间"],
          pct_cols={3}, num_cols={2}, text_cols={4})
    total_row = r
    r += 1
    _body(ws, r, ["OEE 损失(不含计划停机)", f"=B{total_row}-B{prod_row}-B3", f"=B{r}/$B$2",
                  "可用率 + 性能 + 质量"], pct_cols={3}, num_cols={2}, text_cols={4})
    ws.freeze_panes = "A8"
    _widths(ws, [30, 12, 12, 50])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- ISA95 ----------
    ws = wb.create_sheet("ISA95")
    _title(ws, "ISA-95 分层映射", 4)
    _header(ws, 2, ["层级", "名称", "本项目的实现", "边界"])
    r = 3
    bounds = {
        "L0": "仿真过程", "L1": "SoftPLC，不是真实 PLC",
        "L2": "观察者/historian，不是生产 SCADA",
        "L3": "MES-lite 语义层，不是完整 MES",
        "L4": "ERP 占位，未接入",
    }
    for x in isa95:
        _body(ws, r, [x.get("level", ""), x.get("name", ""), x.get("implementation", ""),
                      bounds.get(x.get("level", ""), "")], text_cols={3, 4})
        r += 1
    ws.freeze_panes = "A3"
    _widths(ws, [8, 14, 38, 34])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # ---------- 口径与校验 ----------
    ws = wb.create_sheet("口径与校验")
    _title(ws, "口径与校验", 4)
    r = 3
    r = _section(ws, r, "自动校验")
    _header(ws, r, ["检查项", "结果", "期望", "说明"])
    r += 1
    checks = [
        ("OEE 损失合计", "=IF(ABS(OEE损失!B13-600)<0.01,\"PASS\",\"CHECK\")", "600 s", "时间账闭合"),
        ("APS 负荷不超规划", "=IF(APS排产!B14<=APS排产!B3,\"PASS\",\"CHECK\")", "<=480 min", "排产落在班次内"),
        ("质量放行 = 良品", "=IF(质量放行!D3=工单!E3,\"PASS\",\"CHECK\")", "140", "放行数与工单一致"),
        ("物料呼叫数", "=IF(COUNTA(物料呼叫!A3:A6)=4,\"PASS\",\"CHECK\")", "4", "3 条交付 + 1 条待处理"),
        ("库存账平衡", "=IF(ABS(库存齐套!B5+库存齐套!C5-库存齐套!D5-库存齐套!E5)<0.01,\"PASS\",\"CHECK\")", "0", "期初 + 入库 - 发料 = 在库"),
        ("返修缺口", "=IF(库存齐套!H6=33,\"PASS\",\"CHECK\")", "33", "MC-004 申请 36 - 返修 3"),
    ]
    for name, result, expect, note in checks:
        r = _body(ws, r, [name, result, expect, note], text_cols={4})
    r += 1
    r = _section(ws, r, "边界（必须明说）")
    notes = [
        "MES-lite 是仿真语义层，不是 SAP/金蝶/用友；没有工单下达、排产优化、库存过账。",
        "APS-lite 是合成工单、单机、无限产能；换型时间为示例值，不回写 PLC。",
        "OEE 损失按理想节拍折算，不是财务成本或工时系统；计划停机单列。",
        "质量放行不替代客户验收、量具 MSA 或第三方认证。",
        "工作簿由 twin.json 生成；派生列是公式，修改源值后 Excel 会重算。",
    ]
    for n in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        c = ws.cell(r, 1, "• " + n)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.border = BORDER
        ws.row_dimensions[r].height = 30
        r += 1
    _widths(ws, [24, 18, 16, 52])
    _print(ws, landscape=True)
    ws.sheet_view.showGridLines = False

    # tab colors
    out_path = Path(out_path)
    _export_aoi_sheet(wb, out_path)
    for name, color in {"MES总览": "1F4E78", "AOI模型": "00B0F0", "工单": "2E75B6", "物料呼叫": "2E75B6",
                        "库存齐套": "C55A11", "质量放行": "7030A0", "班次KPI": "548235", "APS排产": "BF8F00",
                        "OEE损失": "C00000", "ISA95": "7F7F7F", "口径与校验": "404040"}.items():
        if name in wb.sheetnames:
            wb[name].sheet_properties.tabColor = color

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def _export_aoi_sheet(wb, out_path: Path) -> bool:
    """把 AOI 5 折 CV、阈值策略与质量门回放写成结果页；缺结果文件时静默跳过。"""
    import json

    from .aoi_loop import build_aoi_gate

    base = Path(out_path).resolve().parents[1]
    cv_path = base / "ai" / "aoi_cv" / "metrics.json"
    thr_path = base / "ai" / "aoi_cv" / "threshold_policy.json"
    if not cv_path.exists():
        return False
    cv = json.loads(cv_path.read_text(encoding="utf-8"))
    thr = json.loads(thr_path.read_text(encoding="utf-8")) if thr_path.exists() else {}
    ds = cv.get("dataset", {})
    oof = cv.get("oof", {})
    ci = cv.get("oof_bootstrap_95ci", {})
    cfg = cv.get("config", {})
    folds = cv.get("fold_results", [])
    cf = thr.get("cross_fitted", {})
    cal = thr.get("calibration_raw", {})
    reliability = cal.get("reliability", [])
    median = float(thr.get("median_threshold", 0))
    per_fold_thr = thr.get("per_fold_thresholds", {})
    thr_text = " / ".join(f"{float(per_fold_thr.get(str(i), 0)):.2f}" for i in range(5))
    n = int(ds.get("total_unique", oof.get("n", 0)))
    ng = int((ds.get("by_label") or {}).get("NG", 0))
    ok = int((ds.get("by_label") or {}).get("OK", 0))

    ws = wb.create_sheet("AOI模型")
    _title(ws, "AOI 视觉检测模型 · CPU 5 折交叉验证", 10)
    _sub(ws, f"ResNet18 · {n} 张唯一图（{ok} OK / {ng} NG）· 主指标用逐折验证阈值（0.28–0.46）· "
             f"阈值区为交叉拟合 · CPU {float(cv.get('elapsed_s', 0)):.2f} s", 2, 10)
    ws.row_dimensions[2].height = 30

    # 核心指标
    r = _section(ws, 4, f"核心指标 · 5 折 OOF（逐折验证阈值；{n} 张）", 10)
    _header(ws, r, ["指标", "数值", "95% CI 下限", "95% CI 上限", "说明"])
    for col in range(1, 11):
        ws.cell(r, col).border = BORDER
    ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=10)
    r += 1
    kpi_rows = [
        ("OOF Accuracy", oof.get("accuracy"), ci.get("accuracy", [None, None])[0],
         ci.get("accuracy", [None, None])[1], "准确率 = (TP+TN)/N；Bootstrap 95% CI"),
        ("Precision(NG)", oof.get("precision_ng"), ci.get("precision_ng", [None, None])[0],
         ci.get("precision_ng", [None, None])[1], "TP/(TP+FP)，误报代价"),
        ("Recall(NG)", oof.get("recall_ng"), ci.get("recall_ng", [None, None])[0],
         ci.get("recall_ng", [None, None])[1], "TP/(TP+FN)，漏检代价"),
        ("F1(NG)", oof.get("f1_ng"), ci.get("f1_ng", [None, None])[0],
         ci.get("f1_ng", [None, None])[1], "2PR/(P+R)"),
        ("AUC", oof.get("roc_auc"), None, None, "阈值无关的排序能力"),
        ("Balanced Acc", oof.get("balanced_accuracy"), None, None, "（Recall + Specificity）/2"),
        ("Specificity(OK)", oof.get("specificity_ok"), None, None, "TN/(TN+FP)，OK 不误报"),
    ]
    for label, val, lo, hi, note in kpi_rows:
        r = _body(ws, r, [label, val, lo, hi, "\u3000" + note], text_cols={5})
        for col in (2, 3, 4):
            cell = ws.cell(r - 1, col)
            if isinstance(cell.value, (int, float)):
                cell.number_format = "0.000" if label == "AUC" else "0.0%"
        ws.cell(r - 1, 2).alignment = Alignment(horizontal="center", vertical="top")
        row = r - 1
        for col in range(1, 11):
            ws.cell(row, col).border = BORDER
        ws.merge_cells(start_row=row, start_column=5, end_row=row, end_column=10)
        ws.row_dimensions[row].height = 24
    c = oof.get("confusion", {})
    r = _body(ws, r, ["混淆矩阵",
                      f"TP {c.get('tp', 0)} / TN {c.get('tn', 0)} / FP {c.get('fp', 0)} / FN {c.get('fn', 0)}",
                      "", "", "TP=NG→NG；FP=OK→NG；FN=NG→OK"], text_cols={5})
    row = r - 1
    for col in range(1, 11):
        ws.cell(row, col).border = BORDER
    ws.merge_cells(start_row=row, start_column=5, end_row=row, end_column=10)
    ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
    ws.row_dimensions[row].height = 24

    # 阈值策略
    r = _section(ws, r + 1, "阈值策略 · 交叉拟合（不重新训练；与上方逐折阈值口径不同）", 10)
    _header(ws, r, ["项目", "值", "说明"])
    for col in range(1, 11):
        ws.cell(r, col).border = BORDER
    ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=10)
    r += 1
    thr_rows = [
        ("固定阈值候选", median, f"逐折阈值 {thr_text} 的中位数；部署候选"),
        ("交叉拟合 OOF Acc", cf.get("accuracy"), "每折只用其余折选阈值，避免测试折泄漏"),
        ("交叉拟合 Precision(NG)", cf.get("precision_ng"), "TP/(TP+FP)"),
        ("交叉拟合 Recall(NG)", cf.get("recall_ng"), "TP/(TP+FN)"),
        ("交叉拟合 F1(NG)", cf.get("f1_ng"), "2PR/(P+R)"),
        ("交叉拟合 Balanced Acc", cf.get("balanced_accuracy"), "（Recall + Specificity）/2"),
        ("Brier", cal.get("brier"), "概率校准误差，越低越好；未做温度校准"),
        ("ECE(10 分箱)", cal.get("ece_10bin"), "分箱可靠性误差，仅参考；57 张 NG 下波动大"),
        ("逐折阈值", "见说明", f"{thr_text}；每折只用其余折选阈值"),
    ]
    for label, val, note in thr_rows:
        r = _body(ws, r, [label, val, "\u3000" + note], text_cols={3})
        cell = ws.cell(r - 1, 2)
        if label == "固定阈值候选":
            cell.number_format = "0.00"
        elif label in {"Brier", "ECE(10 分箱)"}:
            cell.number_format = "0.0000"
        elif isinstance(cell.value, (int, float)):
            cell.number_format = "0.0%"
        cell.alignment = Alignment(horizontal="center", vertical="top")
        row = r - 1
        for col in range(1, 11):
            ws.cell(row, col).border = BORDER
        ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=10)
        ws.row_dimensions[row].height = 26

    # 逐折
    r = _section(ws, r + 1, "逐折测试（测试折只评一次）", 10)
    _header(ws, r, ["折", "测试数", "NG", "阈值", "Acc", "Precision(NG)",
                    "Recall(NG)", "F1(NG)", "AUC", "最佳 epoch"])
    r += 1
    for f in folds:
        cnt = f.get("counts", {}).get("test", {})
        test_n = int(cnt.get("OK", 0)) + int(cnt.get("NG", 0))
        t = f.get("test", {})
        r = _body(ws, r, [
            f.get("fold"), test_n, cnt.get("NG", 0), f.get("threshold"),
            t.get("accuracy"), t.get("precision_ng"), t.get("recall_ng"),
            t.get("f1_ng"), t.get("roc_auc"), f.get("best_epoch"),
        ])
        row = r - 1
        ws.cell(row, 1).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row, 2).number_format = "#,##0"
        ws.cell(row, 3).number_format = "#,##0"
        ws.cell(row, 4).number_format = "0.00"
        for col in (5, 6, 7, 8):
            ws.cell(row, col).number_format = "0.0%"
            ws.cell(row, col).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row, 9).number_format = "0.000"
        ws.cell(row, 10).alignment = Alignment(horizontal="center", vertical="top")
    r = _body(ws, r, ["OOF 汇总", n, ng, "—", oof.get("accuracy"), oof.get("precision_ng"),
                      oof.get("recall_ng"), oof.get("f1_ng"), oof.get("roc_auc"), "—"])
    row = r - 1
    for col in range(1, 11):
        ws.cell(row, col).fill = PatternFill("solid", fgColor=GREY)
        ws.cell(row, col).font = Font(bold=True, color=NAVY)
    ws.cell(row, 2).number_format = "#,##0"
    ws.cell(row, 3).number_format = "#,##0"
    for col in (5, 6, 7, 8):
        ws.cell(row, col).number_format = "0.0%"
        ws.cell(row, col).alignment = Alignment(horizontal="center", vertical="top")
    ws.cell(row, 9).number_format = "0.000"

    # 混淆矩阵 + 公式派生
    r = _section(ws, r + 1, "OOF 混淆矩阵（逐折验证阈值）", 10)
    _header(ws, r, ["实际 \\ 预测", "预测 OK", "预测 NG", "派生指标", "公式值", "说明"])
    for col in range(1, 11):
        ws.cell(r, col).border = BORDER
    ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=10)
    r += 1
    ok_row, ng_row = r, r + 1
    _body(ws, ok_row, ["实际 OK", c.get("tn", 0), c.get("fp", 0),
                       "Precision(NG)", f"=C{ng_row}/(C{ok_row}+C{ng_row})", "\u3000TP/(TP+FP)"])
    _body(ws, ng_row, ["实际 NG", c.get("fn", 0), c.get("tp", 0),
                       "Recall(NG)", f"=C{ng_row}/(B{ng_row}+C{ng_row})", "\u3000TP/(TP+FN)"])
    _body(ws, ng_row + 1, ["", "", "", "Specificity(OK)",
                           f"=B{ok_row}/(B{ok_row}+C{ok_row})", "\u3000TN/(TN+FP)"])
    _body(ws, ng_row + 2, ["", "", "", "Accuracy",
                           f"=(B{ok_row}+C{ng_row})/SUM(B{ok_row}:C{ng_row})", "\u3000(TP+TN)/N"])
    _body(ws, ng_row + 3, ["", "", "", "F1(NG)",
                           f"=2*C{ng_row}/(2*C{ng_row}+C{ok_row}+B{ng_row})", "\u30002TP/(2TP+FP+FN)"])
    for row in (ok_row, ng_row):
        ws.cell(row, 1).font = Font(bold=True)
        for col in (2, 3):
            ws.cell(row, col).number_format = "#,##0"
            ws.cell(row, col).alignment = Alignment(horizontal="center", vertical="top")
    for row in range(ok_row, ng_row + 4):
        ws.cell(row, 5).number_format = "0.000" if row == ng_row + 3 else "0.0%"
        ws.cell(row, 5).alignment = Alignment(horizontal="center", vertical="top")
        for col in range(1, 11):
            ws.cell(row, col).border = BORDER
        ws.merge_cells(start_row=row, start_column=6, end_row=row, end_column=10)
        ws.row_dimensions[row].height = 24

    # 可靠性
    r = _section(ws, ng_row + 5, "OOF 可靠性分箱（10 箱，仅参考）", 10)
    _header(ws, r, ["概率箱", "样本数", "平均预测概率", "实际 NG 率", "偏差（实际-预测）"])
    r += 1
    for item in reliability:
        b = float(item.get("bin", 0))
        r = _body(ws, r, [f"{b:.1f}–{b + 0.1:.1f}", item.get("n"), item.get("mean_prob"),
                          item.get("observed_ng_rate"), f"=D{r}-C{r}"])
        row = r - 1
        ws.cell(row, 2).number_format = "#,##0"
        for col in (3, 4):
            ws.cell(row, col).number_format = "0.0%"
        ws.cell(row, 5).number_format = "+0.0%;-0.0%;0.0%"
        ws.cell(row, 5).alignment = Alignment(horizontal="right", vertical="top")
        ws.row_dimensions[row].height = 18
    _body(ws, r, ["合计", sum(int(x.get("n", 0)) for x in reliability), "", "", ""])
    ws.row_dimensions[r].height = 18

    # 数据与边界
    r = _section(ws, r + 2, "数据与边界（必须明说）", 10)
    notes = [
        "数据：炉前 AOI 混合集 1,324 文件；按真实 NG 哈希重建标签，SHA-256 去重后 626 张（569 OK / 57 NG），移除 36 张重复图。",
        "真实 NG：data/modelscope/aoi_ng/炉前NG图片/炉前NG，64 个 jpg / 57 个唯一哈希；本地已全部使用，远程仓库未暴露更多已标注 NG。",
        "主口径：5 折 OOF 每张只测一次；固定 0.29 是逐折阈值中位数、部署候选；交叉拟合 OOF 94.41% / F1 0.724，固定 0.29 的 94.89% 是描述性，不当作独立测试。",
        "可靠性：Brier 0.0378 / ECE 0.0309，未做温度校准；57 张 NG 使 CI 较宽，不能宣称产线精度。",
        "复现：python -m ai.aoi_cv --folds 5 --arch resnet18 --epochs 12 --patience 4 --bootstrap 1000；python -m ai.aoi_threshold。",
        "产物：out/ai/aoi_cv/metrics.json、threshold_policy.json、threshold_report.png；看板 out/ai/index.html。",
        "口径：核心/矩阵为逐折验证阈值累计；交叉拟合 0.29 为 TP46/TN545/FP24/FN11；默认 0.5 为 TP35/TN555/FP14/FN22，三者不可混用。",
        "质量门回放（策略视图）：阈值 0.18，TP51/FP42/FN6/TN527；全局扫描成本 102 vs 固定 0.29 的 122（-16.4%），但这是样本内结果；交叉拟合成本 142（+16.4%），不声称普适降本；离线 OOF 回放，不与原工单 143 件混算。",
    ]
    for note in notes:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
        cell = ws.cell(r, 1, "• " + note)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.border = BORDER
        ws.row_dimensions[r].height = 34
        r += 1
    ws.row_dimensions[r - 1].height = 46

    ws.freeze_panes = "A6"
    _widths(ws, [24, 14, 14, 14, 22, 14, 14, 14, 14, 14])
    _print(ws, landscape=True)
    ws.page_setup.fitToHeight = 2
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = "00B0F0"

    # 总览追加 AOI 模型与质量门回放
    ov = wb["MES总览"]
    row = ov.max_row + 1
    _body(ov, row, [
        "AOI 模型（5 折 OOF）",
        "=TEXT('AOI模型'!B6,\"0.0%\")&\" / \"&TEXT('AOI模型'!B9,\"0.000\")",
        "Acc / F1(NG)",
        "ResNet18 CPU；626 图；逐折阈值 0.28–0.46",
    ], text_cols={4})
    gate = build_aoi_gate(base)
    row = ov.max_row + 1
    if gate.get("available"):
        d = gate["decisions"]
        _body(ov, row, [
            "AOI 质量门回放",
            f"626 检验 / {d['pass']} 放行 / {d['review']} 复检 / {d['reject']} 拦截 / {d['escape']} 漏放",
            "PASS / REVIEW / REJECT / ESCAPE",
            f"离线 OOF 回放；阈值 {gate['policy']['threshold']:.2f}；成本比 {gate['policy']['cost_ratio']:.0f}:1",
        ], text_cols={4})
    else:
        _body(ov, row, ["AOI 质量门回放", "未生成", "PASS / REVIEW / REJECT / ESCAPE",
                        f"缺 {gate.get('source', 'quality_policy.json')}"], text_cols={4})
    ov.row_dimensions[row].height = 34
    if gate.get("available"):
        summary = gate.get("action_summary", {})
        by = summary.get("by_decision", {})
        row = ov.max_row + 1
        _body(ov, row, [
            "AOI 处置清单",
            f"{summary.get('total', 0)} 条 / {by.get('REVIEW', 0)} 复检 / "
            f"{by.get('REJECT', 0)} 返修报废 / {by.get('ESCAPE', 0)} 漏放",
            "OPEN",
            "quality_actions.csv；离线回放",
        ], text_cols={4})
        ov.row_dimensions[row].height = 34
    ov.print_area = f"A1:F{row}"
    return True
