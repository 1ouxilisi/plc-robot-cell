"""生成 2 页换厂复算卡：四个行业，同一套模型。"""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "out" / "industry40" / "recompute.json"
OUT = ROOT / "docs" / "换厂复算.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
GREEN = colors.HexColor("#0f766e")
AMBER = colors.HexColor("#b45309")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9.8,
                      leading=15.4, textColor=INK, spaceAfter=6, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.8, leading=11, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=25, leading=31, spaceAfter=4)
h2 = ParagraphStyle("h2", parent=body, fontSize=17, leading=22, spaceAfter=4)
kicker = ParagraphStyle("kicker", parent=body, fontSize=8.2, leading=11, textColor=ACCENT,
                        spaceAfter=2)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=11, bulletIndent=2, spaceAfter=3)


def P(t, style=body):
    return Paragraph(t, style)


def B(t):
    return Paragraph(t, bullet, bulletText="•")


def table(rows, widths, fs=8.0, header=True):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.0)
            if i == 0 and header:
                st = ParagraphStyle("h", parent=st, textColor=colors.white)
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4.5),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
             ("LEFTPADDING", (0, 0), (-1, -1), 5),
             ("RIGHTPADDING", (0, 0), (-1, -1), 5),
             ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
    t.setStyle(TableStyle(style))
    return t


def callout(text):
    t = Table([[P(text, ParagraphStyle("co", parent=body, fontSize=9.4, leading=14.6))]],
              colWidths=[174 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 12 * mm, A4[0] - 18 * mm, 12 * mm)
    canvas.setFont("CJK", 7); canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 8.2 * mm, "换厂复算 · 同一套模型，四个行业四个答案")
    canvas.drawRightString(A4[0] - 18 * mm, 8.2 * mm, f"{doc.page} / 2")
    canvas.restoreState()


def build():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    rows = d["profiles"]
    story = []

    story += [Spacer(1, 10 * mm),
              P("换厂复算 / 复算卡 v45", kicker),
              P("换一个厂，结论会不会翻？", h1),
              P("同一套 4,919 件/班容量、45 万第二台、27,000 元/年维护，只改需求、毛利、换型。"
              "四个行业预设不是客户报价，是用来检查“模型有没有写死”。", body),
              table([
                  ["行业", "需求", "毛利", "换型", "缺口", "第一动作", "回本", "第二步"],
                  *[[x["name"], f"{x['demand']:,}", f"{x['margin']:.1f}", f"{x['setup']} min",
                     f"{x['gap_pcs']:.0f}", x["top_label"], f"{x['top_payback_months']} 月",
                     x["step2"]] for x in rows],
              ], [24 * mm, 17 * mm, 14 * mm, 15 * mm, 15 * mm, 40 * mm, 15 * mm, 34 * mm], fs=7.4),
              Spacer(1, 5 * mm),
              callout(d["finding"]),
              Spacer(1, 5 * mm),
              P("四个答案，一条规则", h2),
              B("<b>3C 5,100 件/3.0 元/10 min</b>：缺口 181 件，压停机 1.8 个月补 180 件，剩 1 件；第二台 49.7 个月，不买。"),
              B("<b>汽车 6,000 件/4.5 元/12 min</b>：缺口 1,081 件，四条损失全叠也补不上；第二台 4.5 个月，直接买。"),
              B("<b>食品 5,500 件/2.0 元/8 min</b>：缺口 581 件，第二台 20.5 个月；先谈毛利，2.0→3.0 降到 13.2 个月。"),
              B("<b>医药 5,255 件/5.5 元/15 min</b>：先压停机 1.0 个月，剩 156 件；第二台 12.4 个月，压完再买。"),
              PageBreak()]

    food = d["food_margin_curve"]
    demand = d["demand_curve_margin3"]
    story += [P("复算 / 敏感度", kicker),
              P("食品的 20.5 个月，卡在毛利不在需求", h2),
              P("同一 5,500 件/班、8 min 换型，只改每件毛利。第二台的 24 个月线在 1.73 元/件；"
              "毛利提到 3.0 元/件，回本从 20.5 个月降到 13.2 个月。", body),
              table([
                  ["毛利 元/件", "第二台回本", "判断"],
                  *[[f"{x['margin']:.2f}", f"{x['second_payback_months']} 个月",
                     "超过 24 个月线" if x["second_payback_months"] and x["second_payback_months"] > 24 else "24 个月内，偏慢"]
                    for x in food],
              ], [46 * mm, 54 * mm, 74 * mm], fs=8.4),
              Spacer(1, 6 * mm),
              P("需求拐点：3 元/件时，5,255 件是 24 个月线", h2),
              P("同一 3 元/件、10 min 换型，只改需求。5,100 件第二台 49.7 个月；"
              "5,255 件刚好 24.0 个月；5,500 件 13.2 个月；6,000 件 6.9 个月。", body),
              table([
                  ["需求 件/班", "第二台回本", "判断"],
                  *[[f"{x['demand']:,}", f"{x['second_payback_months']} 个月",
                     "先压停机" if x["second_payback_months"] > 24 else "直接买"]
                    for x in demand],
              ], [46 * mm, 54 * mm, 74 * mm], fs=8.4),
              Spacer(1, 6 * mm),
              P("规则没变：先看缺口，再看回本，最后才动设备", h2),
              B("<b>缺口 ≤478 件</b>（四条损失可补范围）：先压停机；180 件补不上再谈第二台。"),
              B("<b>缺口 >478 件、第二台 ≤24 个月</b>：第二台进入今年；>24 个月先谈毛利/换型。"),
              B("<b>同一缺口只选一个杠杆</b>：压停机、换型 5 min、第二台不能相加；超过缺口的部分卖不掉。"),
              Spacer(1, 5 * mm),
              callout("这就是“收口版”要证明的事：结论会随参数翻转，但规则不变。"
                      "如果四个行业都给同一个答案，模型才是写死的。"),
              Spacer(1, 4 * mm),
              P("边界：四个行业预设是演示参数，不是客户报价；容量 4,919、3 元/件基准、45 万第二台、"
              "27,000 元/年维护都是案例假设；复算只回答“同一套账在参数变化时怎么翻”，不替代真实报价与现场数据。", small)]

    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=16 * mm, bottomMargin=16 * mm,
                          title="PLC × SCARA 换厂复算卡 v45")
    frame = Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 32 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    doc.build(story)
    print(f"recompute pdf -> {OUT}")


if __name__ == "__main__":
    build()
