"""生成《首单执行手册：诊断 sprint 远程交付》2 页。"""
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
OUT = ROOT / "docs" / "首单执行手册-v56.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))
MONO = "Courier"

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LINE = colors.HexColor("#d7e0ea")
PALE = colors.HexColor("#f3f7fb")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.8,
                      leading=13.0, textColor=INK, spaceAfter=4, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.4, leading=10.2, textColor=MUTED,
                       spaceAfter=3)
h1 = ParagraphStyle("h1", parent=body, fontSize=18, leading=23, spaceAfter=6)
h2 = ParagraphStyle("h2", parent=body, fontSize=9.6, leading=13, textColor=ACCENT,
                    spaceAfter=4, spaceBefore=4)


def P(t, s=body):
    return Paragraph(t, s)


def code(t):
    return Paragraph(t, ParagraphStyle("code", parent=body, fontName="CJK", fontSize=7.6,
                                       leading=11.0, textColor=INK, backColor=PALE,
                                       borderPadding=3, spaceAfter=3))


def table(rows, widths, fs=8.4):
    cooked = []
    for i, row in enumerate(rows):
        cells = []
        for c in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.2,
                                spaceAfter=0,
                                textColor=colors.white if i == 0 else INK)
            cells.append(Paragraph(str(c), st))
        cooked.append(cells)
    t = Table(cooked, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
    canvas.setFont("CJK", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.0 * mm, "首单执行手册 v56 · 诊断 sprint · 远程交付")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / 2")
    canvas.restoreState()


def page1():
    return [
        Spacer(1, 5 * mm),
        P("FIRST ORDER RUNBOOK / DIAGNOSTIC SPRINT · v56", ParagraphStyle(
            "k", parent=body, fontSize=7.3, textColor=ACCENT, spaceAfter=5)),
        P("首单执行手册：从“对方回三个数”到“交付 + 收款”", h1),
        P("适用：基础 / 标准 / 深入三档，全部远程。一个人按下面顺序做，不需要第二个人配合。", small),
        Spacer(1, 2 * mm),
        P("0  接单前确认（邮件一次问清）", h2),
        table([
            ["项", "确认什么", "不确认的后果"],
            ["三数", "每班需求、单件毛利、换型时间", "算出来的结论不是对方口径"],
            ["档位", "基础 / 标准 / 深入；是否给 CSV 或 Excel", "交付物与报价对不上"],
            ["接口人", "一个能拍板的人 + 收件邮箱", "初版发出去没人回"],
            ["付款", "40% 首付款到账再排期", "干完收不到钱"],
        ], [18 * mm, 95 * mm, 65 * mm]),
        Spacer(1, 2 * mm),
        P("1  建 case 与跑数（本机一条命令）", h2),
        code("python -m diagnostic_sprint --new-case CLIENT-01 --demand 5200 --margin 3 --setup 10 --simulate --zip"),
        code("python -m diagnostic_sprint --new-case CLIENT-01 --demand 5200 --margin 3 --setup 10 --csv telemetry.xlsx --zip"),
        P("客户没听过你，先走试算版（一页结论、0 元、48 小时），满意再走基础档 4,800。三个数直接建 case 并出包，不用手改 JSON：没数据加 --simulate，有数据把 --simulate 换成 "
          "--csv（CSV 或 Excel）。产出 CLIENT-01-诊断包.zip（五个文件，解压即可复算）。", small),
        Spacer(1, 2 * mm),
        P("2  五天时间线", h2),
        table([
            ["时间", "动作", "产出", "检查"],
            ["T0", "邮件确认 + 收 40%", "确认书、报价单", "编号、档位、收件人"],
            ["T+1", "口径确认；跑数", "case.json、初算", "缺口/损失/动作是否反直觉"],
            ["T+3", "初版两页 PDF", "结论页、数据质量报告", "数字与快算页一致；缺失率写清"],
            ["T+4", "自检 + 打包", "复算脚本、轨迹、说明", "对方不装环境能跑通"],
            ["T+5", "终版 + 30% + 30%", "zip + 邮件", "附件齐、边界页在、匿名"],
        ], [14 * mm, 58 * mm, 62 * mm, 44 * mm]),
        Spacer(1, 2 * mm),
        P("3  交付包目录（发给对方的就是这一个 zip）", h2),
        code("CLIENT-01/ 诊断结论-CLIENT-01.pdf（1 页）· 数据质量报告-CLIENT-01.pdf（1 页）"),
        code("计算轨迹-CLIENT-01.json（全量中间值）· recompute-CLIENT-01.py（独立复算）· 交付说明-CLIENT-01.md"),
        Spacer(1, 2 * mm),
        P("4  发出去前的 8 项自检", h2),
        table([
            ["#", "检查", "命令 / 标准"],
            ["1", "复算脚本能独立跑", "python recompute-*.py → 四项 OK，退出码 0"],
            ["2", "结论页与快算页数字一致", "缺口、年损失、回收期三项对得上"],
            ["3", "PDF 页数正确", "结论 1 页、数据 1 页；页脚 1/1"],
            ["4", "缺失率与拒绝行写清", "没有数据就写“未提供”，不要编"],
            ["5", "边界段在", "远程、不含现场/SAT/认证、不承诺收益"],
            ["6", "匿名", "文件名与正文只用代号，不写客户真名"],
            ["7", "附件齐", "5 个文件；zip 解压可读"],
            ["8", "邮件正文 ≤150 字", "结论 + 附件 + 下一步，不写长信"],
        ], [10 * mm, 66 * mm, 102 * mm]),
    ]


def page2():
    return [
        Spacer(1, 5 * mm),
        P("5  三封邮件（直接改名字用）", h2),
        P("<b>启动确认：</b>“收到三个数与首付款，按基础档排期，T+3 给初版。口径：需求 X 件/班、"
          "毛利 Y 元、换型 Z min；结论只基于这三个数，不含现场核实。”", body),
        P("<b>初版交付：</b>“附件是初版结论页与数据质量报告。缺口 X 件、首选动作 Y、回收 Z 个月；"
          "复算脚本在同包，可自行核对。请 5 个工作日内回复意见，一次整改包含在报价内。”", body),
        P("<b>终版与验收：</b>“终版 5 个文件见附件。邮件回复‘确认’或支付尾款即视为验收；"
          "不含现场签字。需要下一阶段（build sprint）另出范围书。”", body),
        Spacer(1, 2 * mm),
        P("6  常见坑（都踩过）", h2),
        table([
            ["坑", "处理"],
            ["信号不在对照表", "报 unknown_signal；先补对照表，不要静默丢行"],
            ["单位 ms 与 s 混用", "报 unit_mismatch；先确认量程再算"],
            ["缺失率被稀疏组拉偏", "未知信号不参与缺失率；只看已登记信号"],
            ["页脚写死 /2", "两份 PDF 各自独立，各写 /1"],
            ["结论与快算页不一致", "以 recompute 的四项为准，回改 PDF"],
            ["对方要“保证收益”", "拒绝；只给测算与边界，写进确认书"],
        ], [56 * mm, 122 * mm]),
        Spacer(1, 2 * mm),
        P("7  交付后 20 分钟复盘（首单验证价的条件）", h2),
        table([
            ["时间", "问什么", "记在哪"],
            ["0–5 min", "结论里哪一条跟你原来的判断相反？为什么", "复盘记录：反直觉点 1 条"],
            ["5–12 min", "这三个数里，哪个最不确定？实际值大概多少", "复盘记录：口径偏差（若>10% 要重算）"],
            ["12–17 min", "下一步你会先动哪件事？卡在哪", "复盘记录：客户自选动作"],
            ["17–20 min", "要不要进深入档（范围书 + FAT 映射）", "结论：续单 / 观察 / 不做"],
        ], [22 * mm, 104 * mm, 52 * mm]),
        P("复盘只做记录，不现场改结论；要改口径就重跑一次，另出版本。", small),
        Spacer(1, 2 * mm),
        P("8  收尾", h2),
        P("归档：case.json、原始/清洗数据（如有）、5 个交付文件、邮件确认、付款记录；"
          "客户数据 90 天后删除。把本次 case 代号与结论写进 `out/sprint/` 索引，下一次直接复用。", body),
        Spacer(1, 3 * mm),
        P("一个人、一台机器、一条命令；不进场、不索取数据、不承诺收益。", small),
    ]


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title="首单执行手册 v56")
    doc.addPageTemplates([PageTemplate(id="all", frames=[
        Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)], onPage=footer)])
    doc.build(page1() + [PageBreak()] + page2())
    print(f"runbook -> {OUT}")


if __name__ == "__main__":
    build()
