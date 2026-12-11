"""生成 AOI 现场采集与 ROI 标注模板（Excel + CSV 表头）。

产物：
  out/ai/field_aoi/AOI现场采集与标注模板-2026-12-11.xlsx
  out/ai/field_aoi/templates/capture_template.csv
  out/ai/field_aoi/templates/labels_template.csv
"""
from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "ai" / "field_aoi"
TEMPLATES = OUT / "templates"

NAVY = "0B3D6B"
HEADER = "1F4E79"
SECTION = "D9E2F3"
INPUT = "FFF2CC"
FORMULA = "E2EFDA"
NOTE = "F2F2F2"
WHITE = "FFFFFF"
TEXT = "1F2933"
LINE = "D5DDE7"
RED = "F8CBAD"
GREEN = "C6EFCE"
AMBER = "FFE699"

FONT = "Microsoft YaHei"
thin = Side(style="thin", color=LINE)
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

TYPE_LIST = [
    "good", "short", "insufficient_solder", "shifted_component",
    "excessive_solder", "no_good", "exc_solder", "poor_solder",
    "spike", "mixed", "other",
]
SHIFT_LIST = ["早班", "中班", "晚班"]
STATUS_LIST = ["未标", "已标", "已复核", "有争议"]
DISPOSITION_LIST = ["PASS", "REVIEW", "REJECT", "REWORK", "SCRAP"]
SEVERITY_LIST = ["minor", "major", "critical"]
QUALITY_LIST = ["OK", "失焦", "过曝", "欠曝", "遮挡", "其他"]
ISSUE_LIST = ["无", "缺图", "失焦", "过曝", "欠曝", "遮挡", "其他"]
SPLIT_LIST = ["待定", "train", "val", "cal", "test"]
YESNO_LIST = ["是", "否"]


def fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def title(ws, text: str, ncols: int) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(1, 1, text)
    c.font = Font(name=FONT, size=15, bold=True, color=WHITE)
    c.fill = fill(NAVY)
    c.alignment = Alignment(vertical="center", horizontal="left", indent=1)
    ws.row_dimensions[1].height = 30


def section(ws, row: int, text: str, ncols: int) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    c = ws.cell(row, 1, text)
    c.font = Font(name=FONT, size=10, bold=True, color=NAVY)
    c.fill = fill(SECTION)
    c.alignment = Alignment(vertical="center", indent=1)
    ws.row_dimensions[row].height = 21


def header_row(ws, row: int, headers: list[str], widths: list[float]) -> None:
    for i, (h, w) in enumerate(zip(headers, widths), start=1):
        c = ws.cell(row, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 34


def body_style(ws, min_row: int, max_row: int, min_col: int, max_col: int,
               input_cols: set[int] | None = None, formula_cols: set[int] | None = None) -> None:
    input_cols = input_cols or set()
    formula_cols = formula_cols or set()
    for r in range(min_row, max_row + 1):
        for c in range(min_col, max_col + 1):
            cell = ws.cell(r, c)
            cell.font = Font(name=FONT, size=9, color=TEXT)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if c in formula_cols:
                cell.fill = fill(FORMULA)
            elif c in input_cols:
                cell.fill = fill(INPUT)


def add_dv(ws, values: list[str], cell_range: str, title: str) -> None:
    dv = DataValidation(
        type="list",
        formula1='"' + ",".join(values) + '"',
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="输入不合法",
        error=f"请从下拉列表选择，或先在数据字典中扩展允许值。",
        promptTitle=title,
        prompt="从下拉列表选择",
    )
    ws.add_data_validation(dv)
    dv.add(cell_range)


def add_board_ref_dv(ws, cell_range: str) -> None:
    dv = DataValidation(
        type="list",
        formula1="'01 采集记录'!$A$2:$A$301",
        allow_blank=True,
        showErrorMessage=False,
    )
    ws.add_data_validation(dv)
    dv.add(cell_range)


def style_notes(ws, row: int, ncols: int, text: str) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    c = ws.cell(row, 1, text)
    c.font = Font(name=FONT, size=9, color="6B7785")
    c.fill = fill(NOTE)
    c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[row].height = 32


def build_instructions(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "00 使用说明"
    ws.sheet_properties.tabColor = "6B7785"
    ws.sheet_view.showGridLines = False
    title(ws, "AOI 现场采集与 ROI 标注模板", 7)
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 7
    ws.column_dimensions["F"].width = 7
    ws.column_dimensions["G"].width = 10

    rows = [
        ("", ""),
        ("用途", "把《AOI 现场数据采集与验收清单》落成现场可填写的表；一块板一行，一个 ROI 一行。"),
        ("试点规模", "300 块板 / ≥80 块 NG / ≥220 块 OK；每板 ≥5 个 ROI，覆盖 3 批次 × 3 班次。"),
        ("", ""),
    ]
    r = 2
    for label, text in rows:
        if label:
            ws.cell(r, 2, label).font = Font(name=FONT, size=10, bold=True, color=NAVY)
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
            c = ws.cell(r, 3, text)
            c.font = Font(name=FONT, size=9, color=TEXT)
            c.alignment = Alignment(vertical="top", wrap_text=True)
            ws.row_dimensions[r].height = 30
        r += 1

    section(ws, 6, "五步流程", 7)
    steps = [
        ("1", "锁配置", "先填 `07 采集配置`：相机、镜头、光源、工作距离、曝光/增益、触发方式、产品/料号。"),
        ("2", "采板", "每块板在 `01 采集记录` 填一行；板号唯一，图像目录写相对路径。"),
        ("3", "标 ROI", "每个 ROI 在 `02 ROI标注` 填一行；前 6 列 path/label/defect_type/lot/shift/product 就是 labels.csv 的最小字段。"),
        ("4", "查质量", "先看 `08 数据质检` 的阻断项；再看 `04 进度看板` 的板数、ROI 数、标注完整率和分布。"),
        ("5", "验门槛", "模型跑完后，把指标填进 `05 验收录入`；门槛判定自动给 PASS/FAIL/待录入。"),
    ]
    r = 7
    for n, name, text in steps:
        c0 = ws.cell(r, 2, f"{n}  {name}")
        c0.font = Font(name=FONT, size=9, bold=True, color=NAVY)
        c0.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
        c = ws.cell(r, 3, text)
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        ws.row_dimensions[r].height = 32
        r += 1

    section(ws, 13, "颜色约定", 7)
    legend = [
        ("手工填写", INPUT, "浅黄 = 需要人填；不要留空关键字段。"),
        ("公式/自动", FORMULA, "浅绿 = 公式自动算；不要覆盖公式，除非确认要改成手工值。"),
        ("说明/示例", NOTE, "浅灰 = 说明或示例；不要填正式数据。"),
    ]
    r = 14
    for label, color, note in legend:
        c = ws.cell(r, 2, label)
        c.fill = fill(color)
        c.border = BORDER
        c.font = Font(name=FONT, size=9, bold=True, color=TEXT)
        c.alignment = Alignment(horizontal="center")
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
        c2 = ws.cell(r, 3, note)
        c2.font = Font(name=FONT, size=9, color="6B7785")
        c2.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        r += 1

    section(ws, 18, "labels.csv 最小字段示例", 7)
    headers = ["path", "label", "defect_type", "lot", "shift", "product"]
    for i, h in enumerate(headers, start=2):
        c = ws.cell(19, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
    samples = [
        ["rois/B0001_R01.png", "OK", "good", "LOT-A", "早班", "P1"],
        ["rois/B0002_R01.png", "NG", "insufficient_solder", "LOT-A", "早班", "P1"],
    ]
    for ri, row in enumerate(samples, start=20):
        for ci, val in enumerate(row, start=2):
            c = ws.cell(ri, ci, val)
            c.font = Font(name=FONT, size=9, color=TEXT)
            c.border = BORDER
            c.fill = fill(NOTE)
            c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.merge_cells(start_row=22, start_column=2, end_row=22, end_column=7)
    c = ws.cell(22, 2, "导出 `02 ROI标注` 时保留表头；前 6 列可直接给 `ai/aoi_field_eval.py` 使用，后面的列用于审计和复核。")
    c.font = Font(name=FONT, size=9, color="6B7785")
    c.fill = fill(NOTE)
    c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[22].height = 30

    section(ws, 24, "必须守住的边界", 7)
    notes = [
        "• 不要用模型分数反推标签；板级 NG 必须由质量工程师确认。",
        "• test 批先锁死，不参与调参、选阈、早停；校准集独立。",
        "• 画面不出现人脸、工牌、客户保密信息；板号如需脱敏，保留受控映射表。",
        "• 模板预置 300 板 / 3,000 ROI；超出时复制最后一行公式和格式，不要改表头。",
        "• `08 数据质检` 全部 PASS（或只剩“待补”样本量）才进入模型评估；有 FAIL 先修数据。",
    ]
    r = 25
    for text in notes:
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=7)
        c = ws.cell(r, 2, text)
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
        ws.row_dimensions[r].height = 24
        r += 1

    ws.freeze_panes = "A2"
    ws.page_setup.fitToHeight = 1


def build_capture(wb: Workbook) -> None:
    ws = wb.create_sheet("01 采集记录")
    ws.sheet_properties.tabColor = "0B6BCB"
    headers = [
        "board_id", "lot_id", "product", "recipe", "shift", "capture_time",
        "camera_id", "exposure_us", "gain_db", "light_level", "conveyor_speed",
        "image_dir", "roi_total", "roi_ng", "board_label_auto", "board_label_final",
        "defect_type", "defect_location", "disposition", "label_status",
        "reviewer", "review_time", "data_issue", "dataset_split", "notes",
        "板号重复", "ROI数<5", "板级标签冲突", "终判缺失",
    ]
    widths = [13, 11, 10, 10, 8, 20, 10, 10, 9, 10, 12, 26, 9, 9, 12, 14, 20, 14, 10, 10, 10, 20, 10, 10, 28, 9, 9, 14, 10]
    title(ws, "01 采集记录（一块板一行）", len(headers))
    header_row(ws, 2, headers, widths)
    body_style(ws, 3, 302, 1, len(headers),
               input_cols=set(range(1, 13)) | {16, 17, 18, 19, 20, 21, 22, 23, 24, 25},
               formula_cols={13, 14, 15, 26, 27, 28, 29})
    for r in range(3, 303):
        ws.cell(r, 13, f'=IF($A{r}="","",COUNTIF(\'02 ROI标注\'!$G$3:$G$3002,$A{r}))')
        ws.cell(r, 14, f'=IF($A{r}="","",COUNTIFS(\'02 ROI标注\'!$G$3:$G$3002,$A{r},\'02 ROI标注\'!$B$3:$B$3002,"NG"))')
        ws.cell(r, 15, f'=IF($A{r}="","",IF($N{r}>0,"NG","OK"))')
        ws.cell(r, 16, f'=IF($A{r}="","",$O{r})')
        ws.cell(r, 26, f'=IF($A{r}="","",IF(COUNTIF($A$3:$A$302,$A{r})>1,"重复",""))')
        ws.cell(r, 27, f'=IF($A{r}="","",IF($M{r}<5,"ROI不足",""))')
        ws.cell(r, 28, f'=IF($A{r}="","",IF(AND($P{r}="OK",$N{r}>0),"OK但ROI NG",IF(AND($P{r}="NG",$N{r}=0),"NG但ROI全OK","")))')
        ws.cell(r, 29, f'=IF($A{r}="","",IF($P{r}="","缺终判",""))')
        ws.cell(r, 6).number_format = "@"
        ws.cell(r, 22).number_format = "@"
        ws.cell(r, 8).number_format = "0"
        ws.cell(r, 9).number_format = "0.0"
        ws.cell(r, 11).number_format = "0"
    add_dv(ws, SHIFT_LIST, "E3:E302", "班次")
    add_dv(ws, ["OK", "NG"], "P3:P302", "板级终判")
    add_dv(ws, TYPE_LIST, "Q3:Q302", "缺陷类型")
    add_dv(ws, DISPOSITION_LIST, "S3:S302", "处置")
    add_dv(ws, STATUS_LIST, "T3:T302", "标注状态")
    add_dv(ws, ISSUE_LIST, "W3:W302", "数据问题")
    add_dv(ws, SPLIT_LIST, "X3:X302", "数据划分")
    ws.conditional_formatting.add("P3:P302", CellIsRule(operator="equal", formula=['"NG"'], fill=fill(RED)))
    ws.conditional_formatting.add("P3:P302", CellIsRule(operator="equal", formula=['"OK"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("T3:T302", CellIsRule(operator="equal", formula=['"有争议"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("W3:W302", CellIsRule(operator="notEqual", formula=['"无"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("Z3:Z302", CellIsRule(operator="equal", formula=['"重复"'], fill=fill(RED)))
    ws.conditional_formatting.add("AA3:AA302", CellIsRule(operator="equal", formula=['"ROI不足"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("AB3:AB302", CellIsRule(operator="notEqual", formula=['""'], fill=fill(RED)))
    ws.conditional_formatting.add("AC3:AC302", CellIsRule(operator="equal", formula=['"缺终判"'], fill=fill(AMBER)))
    ws.auto_filter.ref = "A2:AC302"
    ws.freeze_panes = "C3"
    ws.sheet_view.showGridLines = False


def build_roi(wb: Workbook) -> None:
    ws = wb.create_sheet("02 ROI标注")
    ws.sheet_properties.tabColor = "2E7D32"
    headers = [
        "path", "label", "defect_type", "lot", "shift", "product",
        "board_id", "roi_id", "severity", "disposition", "labeler", "reviewer",
        "label_ts", "label_status", "image_quality", "is_difficult_negative",
        "public_type_map", "notes", "路径重复", "板号关联", "标签/缺陷冲突",
    ]
    widths = [30, 8, 22, 11, 8, 10, 13, 8, 9, 11, 10, 10, 21, 10, 10, 12, 18, 28, 9, 14, 18]
    title(ws, "02 ROI标注（一个 ROI 一行，前 6 列兼容 labels.csv）", len(headers))
    header_row(ws, 2, headers, widths)
    body_style(ws, 3, 3002, 1, len(headers),
               input_cols={1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18},
               formula_cols={4, 5, 6, 19, 20, 21})
    for r in range(3, 3003):
        ws.cell(r, 4, f'=IFERROR(VLOOKUP($G{r},\'01 采集记录\'!$A:$F,2,FALSE),"")')
        ws.cell(r, 5, f'=IFERROR(VLOOKUP($G{r},\'01 采集记录\'!$A:$F,5,FALSE),"")')
        ws.cell(r, 6, f'=IFERROR(VLOOKUP($G{r},\'01 采集记录\'!$A:$F,3,FALSE),"")')
        ws.cell(r, 19, f'=IF($A{r}="","",IF(COUNTIF($A$3:$A$3002,$A{r})>1,"重复",""))')
        ws.cell(r, 20, f'=IF($A{r}="","",IF($G{r}="","缺board_id",IF(COUNTIF(\'01 采集记录\'!$A$3:$A$302,$G{r})=0,"未关联","")))')
        ws.cell(r, 21, f'=IF($A{r}="","",IF(AND($B{r}="OK",$C{r}<>"good",$C{r}<>""),"OK但缺陷非good",IF(AND($B{r}="NG",$C{r}="good"),"NG但good","")))')
        ws.cell(r, 13).number_format = "@"
    add_board_ref_dv(ws, "G3:G3002")
    add_dv(ws, ["OK", "NG"], "B3:B3002", "ROI 标签")
    add_dv(ws, TYPE_LIST, "C3:C3002", "缺陷类型")
    add_dv(ws, SEVERITY_LIST, "I3:I3002", "严重度")
    add_dv(ws, DISPOSITION_LIST, "J3:J3002", "处置")
    add_dv(ws, STATUS_LIST, "N3:N3002", "标注状态")
    add_dv(ws, QUALITY_LIST, "O3:O3002", "图像质量")
    add_dv(ws, YESNO_LIST, "P3:P3002", "困难负样本")
    ws.conditional_formatting.add("B3:B3002", CellIsRule(operator="equal", formula=['"NG"'], fill=fill(RED)))
    ws.conditional_formatting.add("B3:B3002", CellIsRule(operator="equal", formula=['"OK"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("N3:N3002", CellIsRule(operator="equal", formula=['"有争议"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("O3:O3002", CellIsRule(operator="notEqual", formula=['"OK"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("S3:S3002", CellIsRule(operator="equal", formula=['"重复"'], fill=fill(RED)))
    ws.conditional_formatting.add("T3:T3002", CellIsRule(operator="notEqual", formula=['""'], fill=fill(AMBER)))
    ws.conditional_formatting.add("U3:U3002", CellIsRule(operator="notEqual", formula=['""'], fill=fill(RED)))
    ws.auto_filter.ref = "A2:U3002"
    ws.freeze_panes = "C3"
    ws.sheet_view.showGridLines = False


def build_dictionary(wb: Workbook) -> None:
    ws = wb.create_sheet("03 数据字典")
    ws.sheet_properties.tabColor = "6B7785"
    headers = ["字段", "所在表", "类型", "必填", "允许值 / 口径", "说明", "示例"]
    widths = [20, 14, 8, 8, 38, 38, 24]
    title(ws, "03 数据字典", len(headers))
    header_row(ws, 2, headers, widths)
    rows = [
        ("board_id", "01/02", "文本", "是", "唯一，建议日期+批次+序号", "板级主键；ROI 通过它关联", "B0001"),
        ("lot_id", "01/02", "文本", "是", "生产批次", "按批留出 test 的依据", "LOT-A"),
        ("product", "01/02", "文本", "是", "一个料号/产品", "首轮不要混料号", "P1"),
        ("recipe", "01", "文本", "是", "产线配方/程序名", "换配方视为新域", "RCP-P1-V3"),
        ("shift", "01/02", "枚举", "是", "早班/中班/晚班", "用于逐班稳定性", "早班"),
        ("capture_time", "01", "文本", "是", "ISO 8601", "保留时区", "2026-12-11T09:00:00+08:00"),
        ("camera_id", "01", "文本", "是", "相机编号/序列号", "换相机必须重新基线", "CAM-A"),
        ("exposure_us", "01", "数值", "是", "微秒", "与光源一起锁定", "8000"),
        ("gain_db", "01", "数值", "是", "dB", "不要自动增益", "0.0"),
        ("conveyor_speed", "01", "数值", "否", "mm/s", "有运动模糊时记录", "300"),
        ("image_dir", "01", "文本", "是", "相对目录", "整板图/ROI 图所在目录", "data/field/2026-12-11/images"),
        ("roi_total", "01", "公式", "自动", "COUNTIF", "按 board_id 统计 ROI 数", "8"),
        ("roi_ng", "01", "公式", "自动", "COUNTIFS", "按 board_id 统计 NG ROI", "1"),
        ("board_label_auto", "01", "公式", "自动", "NG if roi_ng>0 else OK", "仅辅助，不替代质量终判", "NG"),
        ("board_label_final", "01", "枚举", "是", "OK/NG", "质量工程师确认的板级终判", "NG"),
        ("defect_type", "01/02", "枚举", "是", "见下拉列表", "现场缺陷代码；可扩展", "insufficient_solder"),
        ("defect_location", "01/02", "文本", "否", "ROI 编号/坐标/丝印位号", "便于复核定位", "R01 / U3"),
        ("disposition", "01/02", "枚举", "是", "PASS/REVIEW/REJECT/REWORK/SCRAP", "质量门处置", "REJECT"),
        ("label_status", "01/02", "枚举", "是", "未标/已标/已复核/有争议", "争议样本先裁决再训练", "已复核"),
        ("reviewer", "01/02", "文本", "是", "复核员代号", "不要写个人敏感信息", "QA01"),
        ("data_issue", "01", "枚举", "是", "无/缺图/失焦/过曝/欠曝/遮挡/其他", "有问题的板不进入 test", "无"),
        ("dataset_split", "01", "枚举", "是", "待定/train/val/cal/test", "按板/批/时间划分", "test"),
        ("path", "02", "文本", "是", "相对 images/ 的路径", "labels.csv 第一列", "rois/B0001_R01.png"),
        ("label", "02", "枚举", "是", "OK/NG", "ROI 级标签", "NG"),
        ("roi_id", "02", "文本", "是", "板内唯一", "建议 R01/R02", "R01"),
        ("severity", "02", "枚举", "是", "minor/major/critical", "按客户质量定义", "major"),
        ("image_quality", "02", "枚举", "是", "OK/失焦/过曝/欠曝/遮挡/其他", "坏图不进入训练/测试", "OK"),
        ("is_difficult_negative", "02", "枚举", "是", "是/否", "外观像缺陷但实际 OK", "是"),
        ("public_type_map", "02", "文本", "否", "映射到公开数据集类别", "只用于分析，不改现场标签", "insufficient_solder"),
        ("板号重复", "01", "公式", "自动", "重复/空", "同一 board_id 出现多次时标红", "重复"),
        ("ROI数<5", "01", "公式", "自动", "ROI不足/空", "每板 ROI 少于 5 个时提示", "ROI不足"),
        ("板级标签冲突", "01", "公式", "自动", "OK但ROI NG / NG但ROI全OK", "板级终判与 ROI 汇总不一致", "OK但ROI NG"),
        ("终判缺失", "01", "公式", "自动", "缺终判/空", "有板号但没有 board_label_final", "缺终判"),
        ("路径重复", "02", "公式", "自动", "重复/空", "同一 ROI path 出现多次时标红", "重复"),
        ("板号关联", "02", "公式", "自动", "缺board_id/未关联/空", "ROI 找不到对应板号时提示", "未关联"),
        ("标签/缺陷冲突", "02", "公式", "自动", "OK但缺陷非good / NG但good", "标签与缺陷类型不一致", "NG但good"),
    ]
    for r, row in enumerate(rows, start=3):
        for c, val in enumerate(row, start=1):
            cell = ws.cell(r, c, val)
            cell.font = Font(name=FONT, size=9, color=TEXT)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if c == 7:
                cell.fill = fill(NOTE)
    ws.auto_filter.ref = f"A2:G{2 + len(rows)}"
    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False


def build_dashboard(wb: Workbook) -> None:
    ws = wb.create_sheet("04 进度看板")
    ws.sheet_properties.tabColor = "F9A825"
    ws.sheet_view.showGridLines = False
    title(ws, "04 进度看板", 6)
    for col, w in {"A": 24, "B": 14, "C": 12, "D": 12, "E": 12, "F": 32}.items():
        ws.column_dimensions[col].width = w

    section(ws, 3, "一、采集与标注进度", 6)
    rows = [
        ("总板数", "=COUNTA('01 采集记录'!$A$3:$A$302)", "板级记录非空行"),
        ("已采集 ROI 数", "=COUNTA('02 ROI标注'!$A$3:$A$3002)", "ROI 记录非空行"),
        ("已标注 ROI 数", '=COUNTIF(\'02 ROI标注\'!$N$3:$N$3002,"已标")+COUNTIF(\'02 ROI标注\'!$N$3:$N$3002,"已复核")+COUNTIF(\'02 ROI标注\'!$N$3:$N$3002,"有争议")', "含已标/已复核/有争议"),
        ("已复核 ROI 数", '=COUNTIF(\'02 ROI标注\'!$N$3:$N$3002,"已复核")', "质量工程师已复核"),
        ("板级已终判", '=COUNTIF(\'01 采集记录\'!$P$3:$P$302,"OK")+COUNTIF(\'01 采集记录\'!$P$3:$P$302,"NG")', "board_label_final 非空"),
        ("板级 OK / NG", '=COUNTIF(\'01 采集记录\'!$P$3:$P$302,"OK")&" / "&COUNTIF(\'01 采集记录\'!$P$3:$P$302,"NG")', "用于检查 80 NG 是否够"),
        ("数据问题板数", '=COUNTIFS(\'01 采集记录\'!$W$3:$W$302,"<>无",\'01 采集记录\'!$W$3:$W$302,"<>")', "缺图/失焦/过曝等"),
        ("ROI 标注完整率", "=IFERROR(B6/B5,\"待采集\")", "已标注 ROI / 已采集 ROI"),
        ("板级终判率", "=IFERROR(B8/B4,\"待采集\")", "已终判板 / 总板"),
        ("测试批板数", '=COUNTIF(\'01 采集记录\'!$X$3:$X$302,"test")', "dataset_split=test"),
    ]
    r = 4
    for label, formula, note in rows:
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, formula)
        c.font = Font(name=FONT, size=10, bold=True, color=NAVY)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        ws.cell(r, 3, note).font = Font(name=FONT, size=9, color="6B7785")
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=6)
        ws.cell(r, 3).alignment = Alignment(vertical="center", wrap_text=True)
        r += 1
    ws["B11"].number_format = "0.0%"
    ws["B12"].number_format = "0.0%"

    section(ws, 16, "二、ROI 标签分布", 6)
    for i, h in enumerate(["标签", "数量", "占比"], start=1):
        c = ws.cell(17, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
    for r, label, formula in [
        (18, "OK", '=COUNTIF(\'02 ROI标注\'!$B$3:$B$3002,"OK")'),
        (19, "NG", '=COUNTIF(\'02 ROI标注\'!$B$3:$B$3002,"NG")'),
        (20, "未填", '=COUNTIFS(\'02 ROI标注\'!$A$3:$A$3002,"<>",\'02 ROI标注\'!$B$3:$B$3002,"")'),
        (21, "合计", "=SUM(B18:B20)"),
    ]:
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, formula)
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        ws.cell(r, 3, f"=IFERROR(B{r}/$B$21,\"\")").number_format = "0.0%"
        ws.cell(r, 3).border = BORDER
        ws.cell(r, 3).alignment = Alignment(horizontal="center")

    section(ws, 23, "三、缺陷类型分布（ROI 级）", 6)
    for i, h in enumerate(["缺陷类型", "数量", "占 NG 比例"], start=1):
        c = ws.cell(24, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
    for r, t in enumerate(TYPE_LIST, start=25):
        ws.cell(r, 1, t).font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, f'=COUNTIF(\'02 ROI标注\'!$C$3:$C$3002,$A{r})')
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        ws.cell(r, 3, f"=IFERROR(B{r}/$B$19,0)").number_format = "0.0%"
        ws.cell(r, 3).border = BORDER
        ws.cell(r, 3).alignment = Alignment(horizontal="center")

    section(ws, 37, "四、班次分布（板级）", 6)
    for i, h in enumerate(["班次", "板数"], start=1):
        c = ws.cell(38, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
    for r, s in enumerate(SHIFT_LIST, start=39):
        ws.cell(r, 1, s).font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, f'=COUNTIF(\'01 采集记录\'!$E$3:$E$302,$A{r})')
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")

    ws.freeze_panes = "A3"
    ws.page_setup.fitToHeight = 1


def build_acceptance(wb: Workbook) -> None:
    ws = wb.create_sheet("05 验收录入")
    ws.sheet_properties.tabColor = "C62828"
    ws.sheet_view.showGridLines = False
    title(ws, "05 验收录入（模型跑完后填）", 7)
    for col, w in {"A": 26, "B": 16, "C": 12, "D": 12, "E": 34, "F": 12, "G": 12}.items():
        ws.column_dimensions[col].width = w

    section(ws, 3, "一、测试集信息（手工填写）", 5)
    inputs = [
        ("模型版本", "模型卡版本/ONNX hash"),
        ("阈值", "部署阈值"),
        ("评估日期", "ISO 8601"),
        ("测试集板数", "独立 test 批"),
        ("测试集 NG 板数", "≥80 为试点门槛"),
        ("测试集 OK 板数", "≥220 为试点门槛"),
        ("NG 漏放板数", "NG 板被判 PASS"),
        ("OK 误报板数", "OK 板被判 REVIEW/REJECT/REWORK/SCRAP"),
        ("REVIEW 板数", "进入复核的板"),
        ("单 ROI 时延 P95 (ms)", "目标边缘硬件"),
        ("整板端到端 P95 (ms)", "含触发/裁切/推理/PLC 握手"),
        ("重复性（同板 3 次一致率）", "0–1"),
        ("ECE(10)", "概率校准误差"),
        ("数据完整性", "0–1；缺图/坏图/标签缺失计数"),
        ("分类型最低召回", "0–1；样本 ≥20 的类型"),
    ]
    for r, (label, note) in enumerate(inputs, start=4):
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2)
        c.fill = fill(INPUT)
        c.border = BORDER
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.alignment = Alignment(horizontal="center")
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
        ws.cell(r, 3, note).font = Font(name=FONT, size=8.5, color="6B7785")
        ws.cell(r, 3).alignment = Alignment(vertical="center", wrap_text=True)
    for cell in ["B6", "B7", "B8", "B9", "B10", "B11", "B12", "B13", "B14", "B15", "B16", "B17"]:
        ws[cell].number_format = "General"
    ws["B15"].number_format = "0.0%"
    ws["B16"].number_format = "0.000"
    ws["B17"].number_format = "0.0%"
    ws["B18"].number_format = "0.0%"

    section(ws, 21, "二、试点门槛判定", 7)
    for i, h in enumerate(["门槛", "实测", "门槛值", "判定", "说明"], start=1):
        c = ws.cell(22, i, h)
        c.font = Font(name=FONT, size=9, bold=True, color=WHITE)
        c.fill = fill(HEADER)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
    gates = [
        ("NG 板漏放率", "=IFERROR(B10/B8,\"待录入\")", 0.02, "≤2%", "max"),
        ("OK 板误报率", "=IFERROR(B11/B9,\"待录入\")", 0.08, "≤8%", "max"),
        ("复核率", "=IFERROR(B12/B7,\"待录入\")", 0.15, "≤15%", "max"),
        ("分类型最低召回", '=IF(B18="","",B18)', 0.90, "≥90%", "min"),
        ("单 ROI 时延 P95", '=IF(B13="","",B13)', 200, "≤200 ms", "max"),
        ("整板端到端 P95", '=IF(B14="","",B14)', 1000, "≤1 s", "max"),
        ("重复性", '=IF(B15="","",B15)', 0.99, "≥99%", "min"),
        ("ECE(10)", '=IF(B16="","",B16)', 0.05, "≤0.05", "max"),
        ("数据完整性", '=IF(B17="","",B17)', 0.98, "≥98%", "min"),
    ]
    for r, (label, formula, limit, note, direction) in enumerate(gates, start=23):
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, formula)
        c.font = Font(name=FONT, size=9, color=TEXT)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        c2 = ws.cell(r, 3, limit)
        c2.font = Font(name=FONT, size=9, color=TEXT)
        c2.border = BORDER
        c2.alignment = Alignment(horizontal="center")
        if label == "ECE(10)":
            c2.number_format = "0.000"
            c.number_format = "0.000"
        elif limit < 1 and label not in ("单 ROI 时延 P95", "整板端到端 P95"):
            c2.number_format = "0.0%"
            c.number_format = "0.0%"
        else:
            c2.number_format = "0"
            c.number_format = "0"
        cmp = "<=" if direction == "max" else ">="
        d = ws.cell(r, 4, f'=IF(OR(B{r}="",NOT(ISNUMBER(B{r}))),"待录入",IF(B{r}{cmp}{chr(67)}{r},"PASS","FAIL"))')
        d.font = Font(name=FONT, size=9, bold=True, color=TEXT)
        d.border = BORDER
        d.alignment = Alignment(horizontal="center")
        ws.cell(r, 5, note).font = Font(name=FONT, size=8.5, color="6B7785")
        ws.cell(r, 5).border = BORDER

    ws.cell(33, 1, "总体结论").font = Font(name=FONT, size=10, bold=True, color=NAVY)
    ws.cell(33, 1).border = BORDER
    ws.merge_cells("B33:E33")
    c = ws.cell(33, 2, '=IF(COUNTIF($D$23:$D$31,"FAIL")>0,"FAIL",IF(COUNTIF($D$23:$D$31,"PASS")=9,"PASS","待录入"))')
    c.font = Font(name=FONT, size=11, bold=True, color=NAVY)
    c.fill = fill(FORMULA)
    c.border = BORDER
    c.alignment = Alignment(horizontal="center")
    ws.conditional_formatting.add("D23:D31", CellIsRule(operator="equal", formula=['"PASS"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("D23:D31", CellIsRule(operator="equal", formula=['"FAIL"'], fill=fill(RED)))
    ws.conditional_formatting.add("B33:E33", CellIsRule(operator="equal", formula=['"PASS"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("B33:E33", CellIsRule(operator="equal", formula=['"FAIL"'], fill=fill(RED)))

    style_notes(ws, 35, 5,
                "提示：这些是试点门槛，不是产线验收。PASS 只代表可以进入影子运行；"
                "产线验收还要补 MSA/GR&R、误判成本、停线恢复、安全互锁、模型回滚与数据审计。")
    ws.freeze_panes = "A4"
    ws.page_setup.fitToHeight = 1


def build_checklist(wb: Workbook) -> None:
    ws = wb.create_sheet("06 班次点检")
    ws.sheet_properties.tabColor = "6A1B9A"
    headers = ["日期", "班次", "点检时间", "检查项", "标准 / 方法", "实测 / 结果", "判定", "点检人", "备注"]
    widths = [12, 8, 10, 22, 36, 24, 8, 10, 26]
    title(ws, "06 班次点检（每班至少一轮；换灯/清洁/维修后加一轮）", len(headers))
    header_row(ws, 2, headers, widths)
    body_style(ws, 3, 22, 1, len(headers),
               input_cols={1, 2, 3, 4, 6, 7, 8, 9},
               formula_cols={5})
    items = [
        ("镜头清洁", "无灰尘/油污；用指定清洁流程"),
        ("光源亮度/角度", "与采集配置一致；无闪烁"),
        ("焦距/工作距离", "标定板/基准点清晰；景深覆盖 ROI"),
        ("曝光/增益", "与配置一致；无过曝/欠曝"),
        ("白平衡", "与配置一致；无色偏"),
        ("触发信号", "PLC/编码器触发正常；无丢帧"),
        ("图像无遮挡", "视场无遮挡、无报警"),
        ("标定/基准点", "Mark 点可识别；偏移在允许范围"),
        ("环境光", "无明显外部光变化"),
        ("相机温度/存储", "温度正常；磁盘/网络可写"),
    ]
    for r, (item, standard) in enumerate(items, start=3):
        ws.cell(r, 4, item).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 4).border = BORDER
        ws.cell(r, 5, standard).font = Font(name=FONT, size=9, color="6B7785")
        ws.cell(r, 5).border = BORDER
        ws.cell(r, 5).fill = fill(NOTE)
        ws.cell(r, 5).alignment = Alignment(vertical="center", wrap_text=True)
    add_dv(ws, SHIFT_LIST, "B3:B22", "班次")
    add_dv(ws, ["PASS", "FAIL", "N/A"], "G3:G22", "判定")
    ws.conditional_formatting.add("G3:G22", CellIsRule(operator="equal", formula=['"FAIL"'], fill=fill(RED)))
    ws.conditional_formatting.add("G3:G22", CellIsRule(operator="equal", formula=['"PASS"'], fill=fill(GREEN)))
    ws.auto_filter.ref = "A2:I22"
    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False


def build_config(wb: Workbook) -> None:
    ws = wb.create_sheet("07 采集配置")
    ws.sheet_properties.tabColor = "00838F"
    headers = ["配置项", "值", "说明"]
    widths = [24, 38, 48]
    title(ws, "07 采集配置（一次填好，整批复用）", len(headers))
    header_row(ws, 2, headers, widths)
    rows = [
        ("产线 / 工位", "", "例如 SMT-01 / 炉前 AOI"),
        ("产品 / 料号", "", "首轮只做一个料号"),
        ("相机型号", "", "固定一台，不混用"),
        ("相机序列号", "", "换相机必须重新基线"),
        ("镜头", "", "焦距/型号"),
        ("光圈", "", "固定值"),
        ("工作距离", "", "mm"),
        ("光源型号", "", "环形/条形/同轴"),
        ("光源角度", "", "度"),
        ("光源亮度", "", "百分比/档位"),
        ("曝光", "", "us"),
        ("增益", "", "dB；建议固定 0"),
        ("白平衡", "", "固定值/关闭自动"),
        ("触发方式", "", "PLC 硬触发 / 编码器"),
        ("触发位置", "", "工位/编码器计数"),
        ("图像分辨率", "", "宽 × 高"),
        ("图像格式", "", "PNG/BMP/TIFF；避免二次压缩"),
        ("标定日期", "", "ISO 8601"),
        ("标定板 / 基准", "", "型号/编号"),
        ("采集开始", "", "ISO 8601"),
        ("采集结束", "", "ISO 8601"),
        ("采集负责人", "", "代号即可"),
        ("质量负责人", "", "代号即可"),
        ("备注", "", "光路改造、异常、许可限制"),
    ]
    for r, (label, _, note) in enumerate(rows, start=3):
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2)
        c.fill = fill(INPUT)
        c.border = BORDER
        c.font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 3, note).font = Font(name=FONT, size=9, color="6B7785")
        ws.cell(r, 3).border = BORDER
    ws.freeze_panes = "A3"
    ws.sheet_view.showGridLines = False


def build_qc(wb: Workbook) -> None:
    ws = wb.create_sheet("08 数据质检")
    ws.sheet_properties.tabColor = "EF6C00"
    ws.sheet_view.showGridLines = False
    title(ws, "08 数据质检（结构完整性 + 试点样本量）", 5)
    for col, w in {"A": 28, "B": 14, "C": 22, "D": 10, "E": 40}.items():
        ws.column_dimensions[col].width = w

    section(ws, 3, "一、结构完整性（FAIL = 阻断，先修数据）", 5)
    rows = [
        ("总板数", "=COUNTA('01 采集记录'!$A$3:$A$302)", "≥300（试点）", "=IF(B4>=300,\"PASS\",\"待补\")", "不足则继续采；不是结构错误"),
        ("总 ROI 数", "=COUNTA('02 ROI标注'!$A$3:$A$3002)", "≥1,500（300×5）", "=IF(B5>=1500,\"PASS\",\"待补\")", "每板至少 5 个 ROI"),
        ("重复板号", '=COUNTIF(\'01 采集记录\'!$Z$3:$Z$302,"重复")', "=0", "=IF(B6=0,\"PASS\",\"FAIL\")", "板号必须唯一；重复会让 ROI 汇总翻倍"),
        ("ROI path 重复", '=COUNTIF(\'02 ROI标注\'!$S$3:$S$3002,"重复")', "=0", "=IF(B7=0,\"PASS\",\"FAIL\")", "同一路径只能出现一次"),
        ("ROI 未关联/缺板号", '=COUNTIF(\'02 ROI标注\'!$T$3:$T$3002,"未关联")+COUNTIF(\'02 ROI标注\'!$T$3:$T$3002,"缺board_id")', "=0", "=IF(B8=0,\"PASS\",\"FAIL\")", "每个 ROI 必须能追到板"),
        ("板级终判缺失", '=COUNTIF(\'01 采集记录\'!$AC$3:$AC$302,"缺终判")', "=0", "=IF(B9=0,\"PASS\",\"FAIL\")", "有板号但没填 board_label_final"),
        ("板级标签冲突", '=COUNTIF(\'01 采集记录\'!$AB$3:$AB$302,"OK但ROI NG")+COUNTIF(\'01 采集记录\'!$AB$3:$AB$302,"NG但ROI全OK")', "=0", "=IF(B10=0,\"PASS\",\"FAIL\")", "板级终判与 ROI 汇总不一致；先裁决"),
        ("每板 ROI<5", '=COUNTIF(\'01 采集记录\'!$AA$3:$AA$302,"ROI不足")', "=0", "=IF(B11=0,\"PASS\",\"FAIL\")", "板级聚合至少要有多个 ROI"),
        ("数据问题板", '=COUNTIFS(\'01 采集记录\'!$W$3:$W$302,"<>无",\'01 采集记录\'!$W$3:$W$302,"<>")', "=0", "=IF(B12=0,\"PASS\",\"FAIL\")", "缺图/失焦/过曝等先剔除或重拍"),
        ("未完成 ROI 标注", '=COUNTIFS(\'02 ROI标注\'!$A$3:$A$3002,"<>",\'02 ROI标注\'!$N$3:$N$3002,"")+COUNTIF(\'02 ROI标注\'!$N$3:$N$3002,"未标")', "=0", "=IF(B13=0,\"PASS\",\"FAIL\")", "有 ROI 没填 label/status"),
    ]
    for r, (label, formula, rule, status, note) in enumerate(rows, start=4):
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, formula)
        c.font = Font(name=FONT, size=9, bold=True, color=NAVY)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        ws.cell(r, 3, rule).font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 3).border = BORDER
        ws.cell(r, 3).alignment = Alignment(horizontal="center")
        d = ws.cell(r, 4, status)
        d.font = Font(name=FONT, size=9, bold=True, color=TEXT)
        d.border = BORDER
        d.alignment = Alignment(horizontal="center")
        ws.cell(r, 5, note).font = Font(name=FONT, size=8.5, color="6B7785")
        ws.cell(r, 5).border = BORDER

    section(ws, 16, "二、试点样本量（待补 = 还没采够，不是结构错误）", 5)
    sample_rows = [
        ("NG 板数", '=COUNTIF(\'01 采集记录\'!$P$3:$P$302,"NG")', "≥80", "=IF(B17>=80,\"PASS\",\"待补\")", "板级终判为 NG"),
        ("OK 板数", '=COUNTIF(\'01 采集记录\'!$P$3:$P$302,"OK")', "≥220", "=IF(B18>=220,\"PASS\",\"待补\")", "板级终判为 OK"),
        ("测试批板数", '=COUNTIF(\'01 采集记录\'!$X$3:$X$302,"test")', ">0", "=IF(B19>0,\"PASS\",\"待补\")", "dataset_split=test；先锁死"),
    ]
    for r, (label, formula, rule, status, note) in enumerate(sample_rows, start=17):
        ws.cell(r, 1, label).font = Font(name=FONT, size=9, bold=True, color=TEXT)
        ws.cell(r, 1).border = BORDER
        c = ws.cell(r, 2, formula)
        c.font = Font(name=FONT, size=9, bold=True, color=NAVY)
        c.fill = fill(FORMULA)
        c.border = BORDER
        c.alignment = Alignment(horizontal="center")
        ws.cell(r, 3, rule).font = Font(name=FONT, size=9, color=TEXT)
        ws.cell(r, 3).border = BORDER
        ws.cell(r, 3).alignment = Alignment(horizontal="center")
        d = ws.cell(r, 4, status)
        d.font = Font(name=FONT, size=9, bold=True, color=TEXT)
        d.border = BORDER
        d.alignment = Alignment(horizontal="center")
        ws.cell(r, 5, note).font = Font(name=FONT, size=8.5, color="6B7785")
        ws.cell(r, 5).border = BORDER

    section(ws, 22, "三、阻断项结论", 5)
    ws.cell(23, 1, "阻断项数（FAIL）").font = Font(name=FONT, size=10, bold=True, color=NAVY)
    ws.cell(23, 1).border = BORDER
    c = ws.cell(23, 2, '=COUNTIF($D$4:$D$19,"FAIL")')
    c.font = Font(name=FONT, size=11, bold=True, color=NAVY)
    c.fill = fill(FORMULA)
    c.border = BORDER
    c.alignment = Alignment(horizontal="center")
    ws.cell(23, 3, "=0").font = Font(name=FONT, size=9, color=TEXT)
    ws.cell(23, 3).border = BORDER
    d = ws.cell(23, 4, '=IF(B23=0,"PASS","FAIL")')
    d.font = Font(name=FONT, size=10, bold=True, color=TEXT)
    d.border = BORDER
    d.alignment = Alignment(horizontal="center")
    ws.merge_cells("E23:E23")
    ws.cell(23, 5, "有 FAIL 先修数据，不要跑模型").font = Font(name=FONT, size=8.5, color="6B7785")

    ws.cell(24, 1, "结论").font = Font(name=FONT, size=10, bold=True, color=NAVY)
    ws.cell(24, 1).border = BORDER
    ws.merge_cells("B24:E24")
    c = ws.cell(24, 2, '=IF(B23>0,"存在阻断项：先修数据，不要跑模型","结构通过；样本量不足的项按“待补”继续采集")')
    c.font = Font(name=FONT, size=10, bold=True, color=NAVY)
    c.fill = fill(FORMULA)
    c.border = BORDER
    c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)

    ws.conditional_formatting.add("D4:D19", CellIsRule(operator="equal", formula=['"PASS"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("D4:D19", CellIsRule(operator="equal", formula=['"FAIL"'], fill=fill(RED)))
    ws.conditional_formatting.add("D4:D19", CellIsRule(operator="equal", formula=['"待补"'], fill=fill(AMBER)))
    ws.conditional_formatting.add("D23", CellIsRule(operator="equal", formula=['"PASS"'], fill=fill(GREEN)))
    ws.conditional_formatting.add("D23", CellIsRule(operator="equal", formula=['"FAIL"'], fill=fill(RED)))
    style_notes(ws, 26, 5,
                "说明：这是结构质检，不替代图像质量复核、标签裁决和模型评估。"
                "结构通过后，再把 field_eval.json 的指标填到 `05 验收录入`。")
    ws.freeze_panes = "A3"


def write_csvs() -> None:
    TEMPLATES.mkdir(parents=True, exist_ok=True)
    labels_header = [
        "path", "label", "defect_type", "lot", "shift", "product",
        "board_id", "roi_id", "severity", "disposition", "labeler", "reviewer",
        "label_ts", "label_status", "image_quality", "is_difficult_negative",
        "public_type_map", "notes",
    ]
    capture_header = [
        "board_id", "lot_id", "product", "recipe", "shift", "capture_time",
        "camera_id", "exposure_us", "gain_db", "light_level", "conveyor_speed",
        "image_dir", "board_label_final", "defect_type", "defect_location",
        "disposition", "label_status", "reviewer", "review_time", "data_issue",
        "dataset_split", "notes",
    ]
    with (TEMPLATES / "labels_template.csv").open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(labels_header)
    with (TEMPLATES / "capture_template.csv").open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(capture_header)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    build_instructions(wb)
    build_capture(wb)
    build_roi(wb)
    build_dictionary(wb)
    build_dashboard(wb)
    build_acceptance(wb)
    build_checklist(wb)
    build_config(wb)
    build_qc(wb)

    fit_one_page = {"00 使用说明", "04 进度看板", "05 验收录入", "08 数据质检"}
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 1 if ws.title in fit_one_page else 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    wb.properties.title = "AOI 现场采集与标注模板"
    wb.properties.creator = "PLC x SCARA AOI case"
    wb.properties.description = "300 板 / 80 NG 试点采集表 + labels.csv 兼容标注表"

    xlsx = OUT / "AOI现场采集与标注模板-2026-12-11.xlsx"
    wb.save(xlsx)
    write_csvs()
    print(xlsx)
    print(TEMPLATES / "capture_template.csv")
    print(TEMPLATES / "labels_template.csv")


if __name__ == "__main__":
    main()
