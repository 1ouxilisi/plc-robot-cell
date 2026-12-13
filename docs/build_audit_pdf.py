"""生成 1 页交付自检卡，数据来自 out/industry40/audit.json。"""
from __future__ import annotations

import json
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
DATA = ROOT / "out" / "industry40" / "audit.json"
OUT = ROOT / "docs" / "交付自检.pdf"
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
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9.6,
                      leading=14.8, textColor=INK, spaceAfter=6, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=8.0, leading=11.6, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=23, leading=29, spaceAfter=5)
kicker = ParagraphStyle("kicker", parent=body, fontSize=8.4, leading=11, textColor=ACCENT,
                        spaceAfter=2)
status = ParagraphStyle("status", parent=body, fontSize=26, leading=31, textColor=GREEN,
                        spaceBefore=4, spaceAfter=2)


def P(t, style=body):
    return Paragraph(t, style)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 12 * mm, A4[0] - 18 * mm, 12 * mm)
    canvas.setFont("CJK", 7); canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 8.2 * mm, "交付自检 · 文件、页数、链接、计数")
    canvas.drawRightString(A4[0] - 18 * mm, 8.2 * mm, "1 / 1")
    canvas.restoreState()


def table(rows, widths, fs=7.6):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.0)
            if i == 0:
                st = ParagraphStyle("h", parent=st, textColor=colors.white)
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
    d = json.loads(DATA.read_text(encoding="utf-8"))
    rows = [["检查", "结果", "证据"]]
    for c in d["checks"]:
        rows.append([c["label"], "PASS" if c["ok"] else "FAIL", c["detail"]])
    story = [Spacer(1, 9 * mm),
             P("交付自检 / Release Audit v56", kicker),
             P("发出去之前，先让机器验一遍", h1),
             P(f"{d['passed']}/{d['total']} 项通过。这份包不是“我觉得交付了”，"
               "而是“文件、页数、链接、计数都被机器验过”。", body),
             P(f"{d['status']} · {d['passed']}/{d['total']}",
               ParagraphStyle("st", parent=status,
                              textColor=GREEN if d["status"] == "PASS" else RED)),
             Spacer(1, 4 * mm),
             table(rows, [35 * mm, 18 * mm, 121 * mm]),
             Spacer(1, 6 * mm),
             P("这页检查了什么", ParagraphStyle("h2", parent=body, fontSize=13, leading=17)),
             P("• PDF 是否都在、页数是否等于承诺值（主线 12、复算 2、边界 1、英文 6、附录 54、v52 投递版 4、v55 工业交付 9、v56 工业交付 10、一页纸各 1）。", body),
             P("• 主线/复算 JSON 的 schema 是否正确，README、总览、验收报告的计数是否一致。", body),
             P("• 看板、主线、复算、总览之间的相对链接是否都能落到真实文件。", body),
             P("• 用 `0/1` 结果，不靠“我记得”；任何一项 FAIL 都会在页面上直接露出来。", body),
             Spacer(1, 4 * mm),
             P("边界：自检只验交付物是否齐全、页数是否正确、相对链接是否可达、计数是否一致；"
               "不验证业务结论是否正确，也不替代真实产线数据。", small)]
    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=15 * mm, bottomMargin=15 * mm,
                          title="PLC × SCARA 交付自检 v51")
    frame = Frame(18 * mm, 15 * mm, A4[0] - 36 * mm, A4[1] - 30 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    doc.build(story)
    print(f"audit pdf -> {OUT}")


if __name__ == "__main__":
    build()
