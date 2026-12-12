"""生成 1 页边界说明卡：证明什么、不证明什么、编号对照、商业状态。"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "边界与验证.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
GREEN = colors.HexColor("#0f766e")
RED = colors.HexColor("#b91c1c")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9.2,
                      leading=13.6, textColor=INK, spaceAfter=4, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.7, leading=11.0, textColor=MUTED,
                       spaceAfter=2)
h1 = ParagraphStyle("h1", parent=body, fontSize=22, leading=27, spaceAfter=3)
kicker = ParagraphStyle("kicker", parent=body, fontSize=8.2, leading=10.5, textColor=ACCENT,
                        spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=11.2, leading=14.5, textColor=INK,
                    spaceBefore=4, spaceAfter=2)
chip = ParagraphStyle("chip", parent=body, fontSize=8.0, leading=10.5, textColor=GREEN)


def P(t, style=body):
    return Paragraph(t, style)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 11 * mm, A4[0] - 18 * mm, 11 * mm)
    canvas.setFont("CJK", 7); canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 7.2 * mm, "边界与验证 · 设计期仿真 · 现场验证 N/A")
    canvas.drawRightString(A4[0] - 18 * mm, 7.2 * mm, "1 / 1")
    canvas.restoreState()


def cell_table(rows, widths, fs=8.0):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.0,
                                spaceAfter=0)
            if i == 0:
                st = ParagraphStyle("h", parent=st, textColor=colors.white,
                                    fontName="CJK")
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
    ]))
    return t


def build():
    proves = [
        ["它证明", "它不证明"],
        ["能把一个单元拆成节拍、产能、质量、投资四个问题", "不证明真实节拍、OEE、良率"],
        ["同一套 evaluate() 能做参数敏感性、换厂复算、决策边界", "不证明设备可靠性、安全认证、节拍实测"],
        ["283 项测试、7/7 交付自检、JSON → PDF 可复现", "不证明设备调试与交付能力"],
        ["20 个参数分层：演示值、项目假设、标准公式、推导值", "不证明参数可以搬到另一家厂"],
        ["能说清结论何时翻：4,919 / 478 / 5,397", "不证明客户愿意付费，商业价值未验证"],
    ]
    story = [Spacer(1, 7 * mm),
             P("SCOPE & LIMITS / v51", kicker),
             P("这套案例证明什么，不证明什么", h1),
             P("定位：个人自研的设计期仿真作品集。对外用它证明方法和可复现性；"
               "不把它当产线交付记录，也不拿演示参数当承诺。", body),
             P("设计期仿真 · 现场验证 N/A · 无付费客户", chip),
             Spacer(1, 2 * mm),
             cell_table(proves, [85 * mm, 89 * mm], fs=8.2),
             Spacer(1, 3 * mm),
             P("两套编号，一张对照", h2),
             P("以后对外只引用 INC-xx；6.x 只是所在文档的章节号，不是两个版本。", small),
             cell_table([
                 ["稳定 ID", "工业 4.0 说明", "案例说明", "主题"],
                 ["INC-46", "6.46", "6.51", "英文简报"],
                 ["INC-47", "6.47", "6.52", "诊断 API"],
                 ["INC-48", "6.48", "6.53", "多交接窗"],
                 ["INC-49", "6.49", "6.54", "参数台账"],
                 ["INC-50", "6.50", "6.55", "决策边界图"],
             ], [25 * mm, 35 * mm, 30 * mm, 84 * mm], fs=7.8),
             Spacer(1, 3 * mm),
             P("商业化状态：未验证", h2),
             P("没有付费客户、没有真实产线数据、没有第三方复现；"
               "因此不声称任何 ROI 已在某厂实现。当前只按作品集 / 教学样本使用。", body),
             P("如果第三方要用于真实产线，最小验证顺序：", body),
             P("① 用现场 3 个数替换演示值（节拍、计划停机、FPY）；"
               "② 用 1 周历史数据回放，比较预测 vs 实际；"
               "③ 误差超过 10% 就停止，不把模型当结论。", small),
             Spacer(1, 3 * mm),
             P("最短评审路线（约 7 分钟）", h2),
             cell_table([
                 ["顺序", "文件", "时间", "看什么"],
                 ["1", "docs/边界与验证.pdf", "1 分钟", "先看边界，避免把仿真当交付"],
                 ["2", "docs/主线版.pdf", "3 分钟", "三个问题、三个动作"],
                 ["3", "out/industry40/decision_map.html", "1 分钟", "需求×毛利，结论在哪格翻"],
                 ["4", "docs/换厂复算.pdf", "1 分钟", "四个行业，结论会翻、规则不变"],
                 ["5", "out/industry40/api.html", "1 分钟", "用三个数跑一遍"],
             ], [12 * mm, 70 * mm, 18 * mm, 74 * mm], fs=7.8),
             Spacer(1, 2 * mm),
             P("这份说明不证明项目“更强”，只证明它没有被说成比实际更强。", small)]
    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=14 * mm, bottomMargin=14 * mm,
                          title="PLC × SCARA 案例边界与验证 v51")
    frame = Frame(18 * mm, 14 * mm, A4[0] - 36 * mm, A4[1] - 28 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    doc.build(story)
    print(f"boundary pdf -> {OUT}")


if __name__ == "__main__":
    build()
