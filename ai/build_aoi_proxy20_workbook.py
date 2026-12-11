from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out/ai/field_aoi/AOI-20板代理试点执行包-2026-12-11.xlsx"

NAVY = "0B3D6B"
BLUE = "0B6BCB"
LIGHT = "E8EEF6"
PALE = "F4F8FD"
GREEN = "E8F5E9"
GREEN_FONT = "1B5E20"
YELLOW = "FFF8E6"
ORANGE = "FFE0B2"
RED = "FFEBEE"
RED_FONT = "B71C1C"
GRAY = "6B7785"
BORDER = Side(style="thin", color="D5DDE7")

thin = Border(left=BORDER, right=BORDER, top=BORDER, bottom=BORDER)
header_fill = PatternFill("solid", fgColor=NAVY)
header_font = Font(name="Microsoft YaHei", bold=True, color="FFFFFF", size=10)
body_font = Font(name="Microsoft YaHei", size=10)
small_font = Font(name="Microsoft YaHei", size=9, color=GRAY)
title_font = Font(name="Microsoft YaHei", bold=True, color=NAVY, size=18)
sub_font = Font(name="Microsoft YaHei", bold=True, color=BLUE, size=10)

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
TOP_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)


def setup_sheet(ws, widths: dict[str, float], freeze: str = "A2", landscape: bool = True):
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = freeze
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True


def style_header(ws, row: int, ncols: int):
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = CENTER
        cell.border = thin
    ws.row_dimensions[row].height = 28


def style_body(ws, first_row: int, last_row: int, ncols: int, center_cols: set[int] | None = None):
    center_cols = center_cols or set()
    for row in range(first_row, last_row + 1):
        for col in range(1, ncols + 1):
            cell = ws.cell(row=row, column=col)
            cell.font = body_font
            cell.border = thin
            cell.alignment = CENTER if col in center_cols else LEFT
        ws.row_dimensions[row].height = 24


def add_list_validation(ws, formula: str, rng: str, title: str, prompt: str):
    dv = DataValidation(type="list", formula1=formula, allow_blank=True, showDropDown=False)
    dv.error = "请从下拉列表中选择"
    dv.errorTitle = title
    dv.prompt = prompt
    dv.promptTitle = title
    dv.showErrorMessage = True
    dv.showInputMessage = True
    ws.add_data_validation(dv)
    dv.add(rng)


def build():
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.creator = "PLC x SCARA AOI case"
    wb.properties.title = "AOI 20 板代理试点执行包"
    wb.properties.subject = "10 OK / 10 NG, 5 ROI per board, C-plan proxy pilot"
    wb.properties.description = "20-board proxy pilot workbook for field AOI capture, labeling, board-level evaluation and gate check."

    # 00 使用说明
    ws = wb.create_sheet("00 使用说明")
    setup_sheet(ws, {"A": 18, "B": 24, "C": 24, "D": 24, "E": 24, "F": 24}, freeze="A5", landscape=False)
    ws.merge_cells("A1:F1")
    ws["A1"] = "AOI 20 板代理试点执行包"
    ws["A1"].font = title_font
    ws["A1"].alignment = LEFT
    ws.row_dimensions[1].height = 34

    ws.merge_cells("A2:F2")
    ws["A2"] = "10 OK / 10 NG · 每板 ≥5 ROI · 先验光路、标签、板级聚合，不调公开阈值"
    ws["A2"].font = sub_font
    ws["A2"].alignment = LEFT
    ws.row_dimensions[2].height = 24

    ws.merge_cells("A3:F3")
    ws["A3"] = "版本 2026-12-11 · 对应 C 方案“20 板代理试点” · 不是产线验收"
    ws["A3"].font = small_font
    ws["A3"].alignment = LEFT

    blocks = [
        (5, "用途", "在不去现场的前提下，先用 10 块 OK / 10 块 NG 的代理板验证：光路能不能拍清、ROI 标签能不能对齐、ROI 分数能不能聚合成板级结论。通过后再按 300 板清单扩样；不通过就停在 C 方案。"),
        (7, "先做什么", "1) 按“03 拍摄位与命名”固定 5 个机位，每板拍 5 张；2) 在“01 板级清单”填板号、终判、图像目录；3) 在“02 ROI标注”填 ROI 标签与缺陷类型；4) 跑两条命令；5) 把 board_score 回填“04 结果回填”；6) 看“05 通过判定”。"),
        (9, "通过条件", "20 板、10 OK + 10 NG、每板 ≥5 ROI、终判完整、图像目录完整、ROI 标签完整、板级一致、结果回填完整、板级评估已跑、阻断项为 0。"),
        (11, "停止条件", "任一项不通过：不扩到 300 板、不写“整板质量门可上线”、不用公开数据 AUC 代替现场结论。先修光路/标签/路径，再重跑同一批 20 板。"),
        (13, "两条命令", "python -m ai.aoi_field_eval --images data/proxy20/images --labels data/proxy20/labels.csv --out out/ai/field_eval/proxy20\npython -m ai.aoi_field_board_eval --roi-scores out/ai/field_eval/proxy20/field_eval.csv --roi-labels data/proxy20/labels.csv --boards data/proxy20/capture.csv --threshold 0.5 --aggregate max --min-roi 5 --out out/ai/field_board_eval/proxy20"),
        (15, "阈值口径", "0.5 只用于链路 sanity check，不是现场阈值；正式阈值按试点模型卡填写，不沿用 SJD 的 0.89，也不在这批 20 板上调参。"),
        (17, "边界", "代理板不是产线抽样；20 板只能验证“链路能跑、标签能对、聚合能算”，不能估计整板漏放/误报率，也不能替代 MSA、安全验证与商务签字。"),
    ]
    for row, label, text in blocks:
        ws.cell(row=row, column=1, value=label).font = Font(name="Microsoft YaHei", bold=True, color=NAVY, size=10)
        ws.cell(row=row, column=1).alignment = TOP_LEFT
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
        c = ws.cell(row=row, column=2, value=text)
        c.font = body_font
        c.alignment = TOP_LEFT
        c.fill = PatternFill("solid", fgColor=PALE)
        for col in range(2, 7):
            ws.cell(row=row, column=col).border = thin
        ws.row_dimensions[row].height = 58 if row in (7, 13) else 44

    # 01 板级清单
    ws = wb.create_sheet("01 板级清单")
    headers = [
        "板号", "批次", "计划标签", "终判标签", "采集时间", "采集人",
        "相机/镜头", "光源", "图像目录", "ROI数", "ROI数达标",
        "标签状态", "采集状态", "ROI一致性", "备注",
    ]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 10, "B": 12, "C": 10, "D": 10, "E": 18, "F": 10, "G": 18, "H": 14, "I": 30, "J": 8, "K": 10, "L": 10, "M": 10, "N": 14, "O": 24})

    for i in range(1, 21):
        board = f"B{i:03d}"
        batch = "代理批-1" if i <= 10 else "代理批-2"
        plan = "OK" if i <= 10 else "NG"
        ws.append([board, batch, plan, None, None, None, None, None, None, None, None, None, None, None, None])

    for r in range(2, 22):
        ws.cell(row=r, column=10, value=f"=COUNTIF('02 ROI标注'!$B$2:$B$101,$A{r})")
        ws.cell(row=r, column=11, value=f'=IF(J{r}>=5,"是","否")')
        ws.cell(row=r, column=12, value=f'=IF(D{r}="","待终判",IF(D{r}="OK","OK",IF(D{r}="NG","NG","待定")))')
        ws.cell(row=r, column=13, value=f'=IF(AND(D{r}<>"",J{r}>=5,I{r}<>""),"可评估","待补")')
        ws.cell(row=r, column=14, value=(
            f'=IF(COUNTIFS(\'02 ROI标注\'!$B$2:$B$101,$A{r},\'02 ROI标注\'!$I$2:$I$101,"<>")<5,"待标注",'
            f'IF(AND(C{r}="OK",COUNTIFS(\'02 ROI标注\'!$B$2:$B$101,$A{r},\'02 ROI标注\'!$I$2:$I$101,"NG")>0),"OK板含NG",'
            f'IF(AND(C{r}="NG",COUNTIFS(\'02 ROI标注\'!$B$2:$B$101,$A{r},\'02 ROI标注\'!$I$2:$I$101,"NG")=0),"NG板无NG","一致")))'
        ))
    style_body(ws, 2, 21, len(headers), center_cols={1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14})
    for r in range(2, 22):
        ws.cell(row=r, column=5).number_format = "yyyy-mm-dd hh:mm"

    add_list_validation(ws, '"OK,NG,待定"', "D2:D21", "终判标签", "拍完并复核后填 OK / NG / 待定")
    ws.auto_filter.ref = "A1:O21"
    ws.conditional_formatting.add("K2:K21", CellIsRule(operator="equal", formula=['"否"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))
    ws.conditional_formatting.add("K2:K21", CellIsRule(operator="equal", formula=['"是"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT)))
    for text, fill, color in [("OK板含NG", RED, RED_FONT), ("NG板无NG", RED, RED_FONT), ("一致", GREEN, GREEN_FONT), ("待标注", YELLOW, "5B4A1F")]:
        ws.conditional_formatting.add("N2:N21", FormulaRule(formula=[f'$N2="{text}"'], fill=PatternFill("solid", fgColor=fill), font=Font(color=color)))

    # 02 ROI标注
    ws = wb.create_sheet("02 ROI标注")
    headers = [
        "ROI_ID", "板号", "ROI序号", "图像路径", "ROI_X", "ROI_Y", "ROI_W", "ROI_H",
        "标签", "缺陷类型", "标注来源", "标注人", "复核人", "复核状态", "备注",
        "计划标签", "路径重复", "标签/缺陷冲突",
    ]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 14, "B": 10, "C": 8, "D": 34, "E": 8, "F": 8, "G": 8, "H": 8, "I": 8, "J": 14, "K": 10, "L": 10, "M": 10, "N": 10, "O": 22, "P": 10, "Q": 10, "R": 20})

    for i in range(1, 21):
        board = f"B{i:03d}"
        for j in range(1, 6):
            ws.append([f"{board}-R{j}", board, j, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None])

    for r in range(2, 102):
        ws.cell(row=r, column=16, value=f"=IFERROR(VLOOKUP($B{r},'01 板级清单'!$A$2:$C$21,3,FALSE),\"\")")
        ws.cell(row=r, column=17, value=f'=IF($D{r}="","",IF(COUNTIF($D$2:$D$101,$D{r})>1,"重复",""))')
        ws.cell(row=r, column=18, value=(
            f'=IF($I{r}="","",IF(AND($I{r}="OK",$J{r}<>"",$J{r}<>"无"),"OK标签有缺陷类型",'
            f'IF(AND($I{r}="NG",OR($J{r}="",$J{r}="无")),"NG标签无缺陷类型","")))'
        ))
    style_body(ws, 2, 101, len(headers), center_cols={1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 18})
    for r in range(2, 102):
        ws.cell(row=r, column=4).alignment = LEFT
        ws.cell(row=r, column=15).alignment = LEFT

    add_list_validation(ws, '"OK,NG"', "I2:I101", "ROI 标签", "OK 或 NG")
    add_list_validation(ws, '"无,no_good,exc_solder,poor_solder,spike,other"', "J2:J101", "缺陷类型", "OK 选“无”；NG 选具体类型")
    add_list_validation(ws, '"初标,复核,仲裁"', "K2:K101", "标注来源", "初标 / 复核 / 仲裁")
    add_list_validation(ws, '"待复核,通过,退回"', "N2:N101", "复核状态", "待复核 / 通过 / 退回")
    ws.auto_filter.ref = "A1:R101"
    ws.conditional_formatting.add("I2:I101", FormulaRule(formula=['LEN($I2)=0'], fill=PatternFill("solid", fgColor=YELLOW)))
    ws.conditional_formatting.add("Q2:Q101", FormulaRule(formula=['$Q2="重复"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))
    ws.conditional_formatting.add("R2:R101", FormulaRule(formula=['LEN($R2)>0'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))

    # 03 拍摄位与命名
    ws = wb.create_sheet("03 拍摄位与命名")
    headers = ["位置", "拍什么", "取景要求", "命名示例", "排除项"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 12, "B": 26, "C": 40, "D": 22, "E": 30}, landscape=False)
    rows = [
        ["R1 板角/基准点", "板边两个基准点 + 板号", "基准点完整、不反光、板号可读；每板同机位", "B001-R1.jpg", "遮挡、过曝、切边"],
        ["R2 左上焊点区", "5–8 个焊点，覆盖焊盘与引脚", "焊点占画面 1/3 以上；对焦在焊点平面", "B001-R2.jpg", "虚焦、反光、倾斜"],
        ["R3 中心主芯片/连接器", "主芯片四边引脚或连接器", "引脚完整、不切边；避免阴影压住焊点", "B001-R3.jpg", "阴影、过曝、遮挡"],
        ["R4 右下焊点区", "与 R2 对称的焊点区", "与 R2 同距离、同角度；每板固定", "B001-R4.jpg", "机位漂移、反光"],
        ["R5 整板俯视", "整板 + 板号 + 批次标签", "全板入画；用于板号/追溯，不用于 ROI 评分", "B001-R5.jpg", "透视过大、反光"],
    ]
    for row in rows:
        ws.append(row)
    style_body(ws, 2, 6, len(headers), center_cols={1, 4})
    for r in range(2, 7):
        ws.row_dimensions[r].height = 48
    ws.merge_cells("A8:E8")
    ws["A8"] = "固定 5 个机位，不因缺陷临时改机位；NG 板至少 1 个 ROI 标 NG 并填缺陷类型；同一 ROI 的坐标必须能回溯到原图。"
    ws["A8"].font = Font(name="Microsoft YaHei", size=9, color=GRAY)
    ws["A8"].alignment = TOP_LEFT
    ws["A8"].fill = PatternFill("solid", fgColor=PALE)
    ws.row_dimensions[8].height = 34

    # 04 结果回填
    ws = wb.create_sheet("04 结果回填")
    headers = ["板号", "板级分数", "阈值", "预测标签", "终判标签", "判对", "错误类型", "需复核", "复核结果", "备注"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 10, "B": 12, "C": 10, "D": 12, "E": 12, "F": 8, "G": 10, "H": 10, "I": 10, "J": 30})
    ws.page_setup.fitToHeight = 1
    for i in range(1, 21):
        ws.append([f"B{i:03d}", None, None, None, None, None, None, None, None, None])
    for r in range(2, 22):
        ws.cell(row=r, column=4, value=f'=IF(OR($B{r}="",$C{r}=""),"",IF($B{r}>=$C{r},"NG","OK"))')
        ws.cell(row=r, column=5, value=(
            f'=IFERROR(IF(VLOOKUP($A{r},\'01 板级清单\'!$A$2:$D$21,4,FALSE)="","",'
            f'VLOOKUP($A{r},\'01 板级清单\'!$A$2:$D$21,4,FALSE)),"")'
        ))
        ws.cell(row=r, column=6, value=f'=IF(OR($D{r}="",$E{r}=""),"",IF($D{r}=$E{r},"是","否"))')
        ws.cell(row=r, column=7, value=f'=IF($F{r}<>"否","",IF(AND($E{r}="NG",$D{r}="OK"),"漏放",IF(AND($E{r}="OK",$D{r}="NG"),"误报","")))')
        ws.cell(row=r, column=8, value=f'=IF(OR($B{r}="",$C{r}=""),"待定",IF($F{r}="否","是","否"))')
    style_body(ws, 2, 21, len(headers), center_cols={1, 2, 3, 4, 5, 6, 7, 8, 9})
    for r in range(2, 22):
        ws.cell(row=r, column=2).number_format = "0.000"
        ws.cell(row=r, column=3).number_format = "0.00"
    add_list_validation(ws, '"通过,退回,改判"', "I2:I21", "复核结果", "通过 / 退回 / 改判")
    ws.auto_filter.ref = "A1:J21"
    ws.conditional_formatting.add("F2:F21", CellIsRule(operator="equal", formula=['"否"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))
    ws.conditional_formatting.add("F2:F21", CellIsRule(operator="equal", formula=['"是"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT)))
    ws.conditional_formatting.add("G2:G21", FormulaRule(formula=['LEN($G2)>0'], fill=PatternFill("solid", fgColor=ORANGE), font=Font(color=RED_FONT)))
    ws.conditional_formatting.add("H2:H21", CellIsRule(operator="equal", formula=['"是"'], fill=PatternFill("solid", fgColor=YELLOW)))

    # 05 通过判定
    ws = wb.create_sheet("05 通过判定")
    headers = ["检查项", "门槛", "当前值", "判定", "说明"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 20, "B": 10, "C": 10, "D": 10, "E": 44})
    checks = [
        ("板数", 20, "=COUNTA('01 板级清单'!A2:A21)", '=IF(C2>=B2,"通过","待补")', "20 块代理板；少一块都不扩样"),
        ("OK 板数", 10, "=COUNTIF('01 板级清单'!C2:C21,\"OK\")", '=IF(C3>=B3,"通过","待补")', "计划 10 块 OK"),
        ("NG 板数", 10, "=COUNTIF('01 板级清单'!C2:C21,\"NG\")", '=IF(C4>=B4,"通过","待补")', "计划 10 块 NG"),
        ("每板 ROI≥5", 20, "=COUNTIF('01 板级清单'!K2:K21,\"是\")", '=IF(C5>=B5,"通过","待补")', "每板 5 个固定机位"),
        ("终判完整", 20, "=COUNTA('01 板级清单'!D2:D21)", '=IF(C6>=B6,"通过","待补")', "OK/NG 必须由复核人确认"),
        ("图像目录完整", 20, "=COUNTA('01 板级清单'!I2:I21)", '=IF(C7>=B7,"通过","待补")', "每板一个目录，路径唯一"),
        ("ROI 标签完整", 100, "=COUNTA('02 ROI标注'!I2:I101)", '=IF(C8>=B8,"通过","待补")', "20 × 5 = 100 个 ROI"),
        ("板级一致性", 20, "=COUNTIF('01 板级清单'!N2:N21,\"一致\")", '=IF(C9>=B9,"通过","待补")', "OK 板不能含 NG；NG 板至少 1 个 NG"),
        ("结果回填完整", 20, "=COUNTA('04 结果回填'!B2:B21)", '=IF(C10>=B10,"通过","待补")', "board_score 从 board_eval 回填"),
        ("板级评估已跑", 1, "否", '=IF(C11="是","通过","待补")', "跑完 aoi_field_board_eval 后改“是”"),
        ("阻断项", 0, "=COUNTIFS('06 问题记录'!D2:D31,\"阻断\",'06 问题记录'!G2:G31,\"OPEN\")", '=IF(C12<=B12,"通过","阻断")', "任一条 OPEN 阻断项即停止扩样"),
    ]
    for row in checks:
        ws.append(row)
    style_body(ws, 2, 12, len(headers), center_cols={2, 3, 4})
    for r in range(2, 13):
        ws.row_dimensions[r].height = 30
    add_list_validation(ws, '"是,否"', "C11", "板级评估", "跑完 board_eval 后改“是”")
    ws.conditional_formatting.add("D2:D12", CellIsRule(operator="equal", formula=['"通过"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT)))
    ws.conditional_formatting.add("D2:D12", CellIsRule(operator="equal", formula=['"待补"'], fill=PatternFill("solid", fgColor=YELLOW), font=Font(color="5B4A1F")))
    ws.conditional_formatting.add("D2:D12", CellIsRule(operator="equal", formula=['"阻断"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))

    # 06 问题记录
    ws = wb.create_sheet("06 问题记录")
    headers = ["日期", "板号", "类型", "严重度", "描述", "处理", "状态", "关闭日期", "备注"]
    ws.append(headers)
    style_header(ws, 1, len(headers))
    setup_sheet(ws, {"A": 12, "B": 10, "C": 12, "D": 10, "E": 42, "F": 32, "G": 10, "H": 12, "I": 24})
    for _ in range(10):
        ws.append([None, None, None, None, None, None, None, None, None])
    style_body(ws, 2, 11, len(headers), center_cols={1, 2, 3, 4, 7, 8})
    for r in range(2, 12):
        ws.row_dimensions[r].height = 30
        ws.cell(row=r, column=1).number_format = "yyyy-mm-dd"
        ws.cell(row=r, column=8).number_format = "yyyy-mm-dd"
    add_list_validation(ws, '"光路,标签,路径,模型,节拍,其他"', "C2:C11", "问题类型", "光路/标签/路径/模型/节拍/其他")
    add_list_validation(ws, '"阻断,警告"', "D2:D11", "严重度", "阻断=停止扩样；警告=记录后继续")
    add_list_validation(ws, '"OPEN,CLOSED"', "G2:G11", "状态", "OPEN / CLOSED")
    ws.auto_filter.ref = "A1:I11"
    ws.conditional_formatting.add("D2:D11", CellIsRule(operator="equal", formula=['"阻断"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)))
    ws.conditional_formatting.add("G2:G11", CellIsRule(operator="equal", formula=['"OPEN"'], fill=PatternFill("solid", fgColor=ORANGE), font=Font(color="5B4A1F")))


    # 07 干跑样例（模拟数据，仅验证公式/接口）
    demo_csv = ROOT / "out/ai/field_board_eval/proxy20_demo/board_eval.csv"
    ws = wb.create_sheet("07 干跑样例")
    setup_sheet(ws, {"A": 10, "B": 10, "C": 12, "D": 8, "E": 10, "F": 8, "G": 10, "H": 34}, freeze="A4")
    ws.page_setup.fitToHeight = 1
    ws.print_title_rows = "1:3"
    ws.merge_cells("A1:H1")
    ws["A1"] = "20 板干跑样例（模拟数据）"
    ws["A1"].fill = PatternFill("solid", fgColor=NAVY)
    ws["A1"].font = Font(name="Microsoft YaHei", bold=True, color="FFFFFF", size=16)
    ws["A1"].alignment = LEFT
    ws.row_dimensions[1].height = 38

    ws.merge_cells("A2:H2")
    ws["A2"] = "仅验证表内公式与 board_eval 接口，不是模型评估，不代表现场精度；真实数据请填 01/02。"
    ws["A2"].fill = PatternFill("solid", fgColor=YELLOW)
    ws["A2"].font = Font(name="Microsoft YaHei", size=9, color="5B4A1F")
    ws["A2"].alignment = LEFT
    ws.row_dimensions[2].height = 30

    headers = ["板号", "真值", "板级分数", "阈值", "预测", "判对", "错误类型", "说明"]
    for col, value in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col, value=value)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = CENTER
        cell.border = thin
    ws.row_dimensions[3].height = 28

    if demo_csv.exists():
        with demo_csv.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        for idx, row in enumerate(rows, start=4):
            label = row["label"]
            score = float(row["score"])
            pred = "NG" if row["pred"] == "1" else "OK"
            correct = "是" if label == pred else "否"
            err = "" if correct == "是" else ("误报" if label == "OK" else "漏放")
            note = "模拟误报" if err == "误报" else ("模拟漏放" if err == "漏放" else "—")
            values = [row["board_id"], label, score, 0.5, pred, correct, err, note]
            for col, value in enumerate(values, 1):
                cell = ws.cell(row=idx, column=col, value=value)
                cell.font = body_font
                cell.border = thin
                cell.alignment = CENTER if col <= 7 else LEFT
            ws.cell(row=idx, column=3).number_format = "0.000"
            ws.cell(row=idx, column=4).number_format = "0.00"
        ws.auto_filter.ref = "A3:H23"
    else:
        ws.merge_cells("A4:H4")
        ws["A4"] = "未找到 out/ai/field_board_eval/proxy20_demo/board_eval.csv；先跑 board_eval 再生成此页。"
        ws["A4"].font = small_font
        ws["A4"].alignment = LEFT

    ws.merge_cells("A25:B25")
    ws["A25"] = "汇总"
    ws["A25"].fill = PatternFill("solid", fgColor=LIGHT)
    ws["A25"].font = Font(name="Microsoft YaHei", bold=True, color=NAVY, size=10)
    ws["A25"].alignment = CENTER
    ws["A25"].border = thin
    ws.merge_cells("C25:H25")
    ws["C25"] = "模拟数据，仅用于对照；不进入 05 通过判定"
    ws["C25"].fill = PatternFill("solid", fgColor=YELLOW)
    ws["C25"].font = Font(name="Microsoft YaHei", size=9, color="5B4A1F")
    ws["C25"].alignment = LEFT
    ws["C25"].border = thin

    summary = [
        ("板数", "=COUNTA(A4:A23)"),
        ("判对", '=COUNTIF(F4:F23,"是")'),
        ("误报", '=COUNTIF(G4:G23,"误报")'),
        ("漏放", '=COUNTIF(G4:G23,"漏放")'),
        ("准确率", "=IF(B26=0,0,B27/B26)"),
    ]
    for offset, (label, formula) in enumerate(summary, start=26):
        a = ws.cell(row=offset, column=1, value=label)
        a.font = Font(name="Microsoft YaHei", bold=True, color=NAVY, size=10)
        a.alignment = CENTER
        a.border = thin
        b = ws.cell(row=offset, column=2, value=formula)
        b.font = body_font
        b.alignment = CENTER
        b.border = thin
    ws["B30"].number_format = "0.0%"

    ws["A31"] = "结论"
    ws["A31"].font = Font(name="Microsoft YaHei", bold=True, color=NAVY, size=10)
    ws["A31"].alignment = CENTER
    ws["A31"].border = thin
    ws.merge_cells("B31:H31")
    ws["B31"] = "模拟数据，不进入 05 通过判定；真实试点必须用 01/02 的现场记录。"
    ws["B31"].fill = PatternFill("solid", fgColor=PALE)
    ws["B31"].font = Font(name="Microsoft YaHei", size=9, color=GRAY)
    ws["B31"].alignment = LEFT
    ws["B31"].border = thin

    ws.conditional_formatting.add(
        "G4:G23",
        CellIsRule(operator="equal", formula=['"误报"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)),
    )
    ws.conditional_formatting.add(
        "G4:G23",
        CellIsRule(operator="equal", formula=['"漏放"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT)),
    )
    ws.sheet_properties.tabColor = "6B7785"

    # tab colors
    for name, color in {
        "00 使用说明": "0B3D6B",
        "01 板级清单": "0B6BCB",
        "02 ROI标注": "0B6BCB",
        "03 拍摄位与命名": "6B7785",
        "04 结果回填": "2E7D32",
        "05 通过判定": "F9A825",
        "06 问题记录": "B71C1C",
    }.items():
        wb[name].sheet_properties.tabColor = color

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(OUT)
    print(f"sheets={len(wb.sheetnames)} size={OUT.stat().st_size} bytes")


if __name__ == "__main__":
    build()
