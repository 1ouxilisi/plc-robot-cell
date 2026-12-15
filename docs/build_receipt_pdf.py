"""生成两页《收款收据 + 交付确认单》：签完确认书、收到钱、交完货各用一次。"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "收款收据与交付确认单-v56.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9,
                      leading=13.4, textColor=INK, spaceAfter=4, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.4, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=19, leading=24, spaceAfter=6)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.5, leading=14, textColor=ACCENT,
                    spaceAfter=5)


def P(t, s=body):
    return Paragraph(t, s)


def grid(rows, widths, fs=8.6, header=False):
    cooked = []
    for i, r in enumerate(rows):
        cells = [Paragraph(str(c), ParagraphStyle(
            "c", parent=body, fontSize=fs, leading=fs + 4.2, spaceAfter=0,
            textColor=colors.white if header and i == 0 else INK)) for c in r]
        cooked.append(cells)
    t = Table(cooked, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.5, LINE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 7),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
             ("LEFTPADDING", (0, 0), (-1, -1), 8)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
    else:
        style.append(("BACKGROUND", (0, 0), (0, -1), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def footer(canvas, doc, label):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 11 * mm, A4[0] - 16 * mm, 11 * mm)
    canvas.setFont("CJK", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.4 * mm, label)
    canvas.drawRightString(A4[0] - 16 * mm, 7.4 * mm, f"{canvas.getPageNumber()} / 2")
    canvas.restoreState()


def page_receipt():
    W = 178 * mm
    return [
        Spacer(1, 8 * mm),
        P("REMOTE DIAGNOSTIC / RECEIPT v56", ParagraphStyle(
            "k", parent=body, fontSize=7.6, textColor=ACCENT)),
        P("收 款 收 据", h1),
        P("本收据用于远程诊断服务收款，与《远程诊断服务确认书》配套使用；"
          "不需要发票的客户，凭此收据即可入账。", small),
        Spacer(1, 5 * mm),
        grid([["项目", "远程产能诊断（诊断 sprint）"],
              ["合同编号", "RD-SIM-2026-____"],
              ["付款方（甲方）", "　"],
              ["收款方（乙方）", "张鸿鑫（个人服务方）"],
              ["收款金额（大写）", "　"],
              ["收款金额（小写）", "￥ ____________ 元"],
              ["款项性质", "□ 预付 40%　　□ 中期 30%　　□ 结项 30%"],
              ["收款方式", "□ 银行转账　□ 微信　□ 支付宝"],
              ["收款日期", "2026 年 ____ 月 ____ 日"],
              ["备注", "含税情况：□ 不含税　□ 已代开发票（票号 ____________）"]],
             [38 * mm, W - 38 * mm]),
        Spacer(1, 6 * mm),
        P("乙方签章：____________________　　　　日期：2026 年 ____ 月 ____ 日", body),
        Spacer(1, 8 * mm),
        P("说明：① 本收据仅证明款项已收，不代表验收；验收以《交付确认单》为准。"
          "② 若需发票，请提前告知，代开发票的税费另计，抬头与合同主体一致。"
          "③ 客户资料自交付日起 90 天内删除，删除后可书面申请一次延期。", small),
    ]


def page_acceptance():
    W = 178 * mm
    return [
        Spacer(1, 8 * mm),
        P("REMOTE DIAGNOSTIC / ACCEPTANCE v56", ParagraphStyle(
            "k", parent=body, fontSize=7.6, textColor=ACCENT)),
        P("交 付 确 认 单", h1),
        P("签这张单，等于确认“东西收到了、内容看过了”。它替代现场签字，"
          "也是尾款支付的依据。", small),
        Spacer(1, 5 * mm),
        grid([["合同编号", "RD-SIM-2026-____"],
              ["交付日期", "2026 年 ____ 月 ____ 日"],
              ["交付方式", "邮件发送 zip 包，收件邮箱 ______________________"]],
             [38 * mm, W - 38 * mm]),
        Spacer(1, 4 * mm),
        P("交付清单（逐项打勾）", h2),
        grid([["#", "文件", "已收到"],
              ["1", "诊断结论 PDF（1 页）", "□"],
              ["2", "数据质量报告 PDF（1 页）", "□"],
              ["3", "计算轨迹 JSON（全量中间值）", "□"],
              ["4", "独立复算脚本 recompute-*.py", "□"],
              ["5", "交付说明 MD（口径、边界、复算方法）", "□"]],
             [10 * mm, 120 * mm, W - 130 * mm], header=True),
        Spacer(1, 4 * mm),
        P("验收项", h2),
        grid([["检查", "结果"],
              ["复算脚本可独立运行，四项校验通过", "□ 通过　□ 未通过"],
              ["结论页数字与复算结果一致", "□ 一致　□ 不一致"],
              ["缺口、年损失、回收期三项口径清楚", "□ 清楚　□ 有疑问"],
              ["边界段在（远程、不含现场/SAT/认证）", "□ 在　□ 不在"]],
             [120 * mm, W - 120 * mm], header=True),
        Spacer(1, 4 * mm),
        P("甲方确认", h2),
        P("以上交付物已收到并核对，服务内容与本单及《服务确认书》一致，"
          "同意按约定支付尾款。", body),
        Spacer(1, 10 * mm),
        grid([["甲方（签字/盖章）", "　"], ["日期", "2026 年 ____ 月 ____ 日"]],
             [44 * mm, W - 44 * mm]),
        Spacer(1, 6 * mm),
        P("异议期：自本单发出起 5 个工作日内未提出书面异议，视为验收通过。"
          "异议请具体到条目与数字，便于复核。", small),
    ]


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=14 * mm,
                          title="收款收据与交付确认单 v56", author="张鸿鑫")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(
        id="p", frames=[frame],
        onPage=lambda c, d: footer(c, d, "收款收据与交付确认单 v56 · 模板 · 不构成法律意见"))])
    doc.build(page_receipt() + [PageBreak()] + page_acceptance())
    print("receipt ->", OUT)


if __name__ == "__main__":
    build()