"""生成一页《远程诊断 sprint 报价单》：只给三个数，3–5 个工作日出结论。"""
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
OUT = ROOT / "docs" / "远程诊断-报价单-v56.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9,
                      leading=13.2, textColor=INK, spaceAfter=4, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.4, textColor=MUTED,
                       spaceAfter=2)
h1 = ParagraphStyle("h1", parent=body, fontSize=21, leading=26, spaceAfter=8)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.5, leading=14, textColor=ACCENT,
                    spaceAfter=5)


def P(text, style=body):
    return Paragraph(text, style)


def _cell(text, size, color=INK, bold=False):
    style = ParagraphStyle("cell", parent=body, fontSize=size, leading=size + 3.4,
                           textColor=color, spaceAfter=0)
    if bold:
        text = f"<b>{text}</b>"
    return Paragraph(text, style)


def table(rows, widths, fs=8.2, header=True):
    cooked = []
    for i, row in enumerate(rows):
        if header and i == 0:
            cooked.append([_cell(str(c), fs, colors.white, True) for c in row])
        else:
            cooked.append([_cell(str(c), fs) for c in row])
    t = Table(cooked, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [("FONT", (0, 0), (-1, -1), "CJK", fs),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
            ("TOPPADDING", (0, 0), (-1, -1), 5.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5)]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), ACCENT)]
    t.setStyle(TableStyle(cmds))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
    canvas.setFont("CJK", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.0 * mm,
                      "PLC × SCARA · 远程诊断报价单 v56 · 不含现场 / SAT / 认证")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / 1")
    canvas.restoreState()


def build():
    story = [Spacer(1, 4 * mm)]
    story += [
        P("REMOTE DIAGNOSTIC SPRINT / QUOTE v56 · 2026-12-15", ParagraphStyle(
            "k", parent=body, fontSize=7.5, textColor=ACCENT, spaceAfter=6)),
        P("远程产能诊断：三个数，3–5 个工作日出结论", h1),
        P("不用给产线数据、不用进场装采集盒。只给你一个班的需求、单件毛利、换型时间；"
          "我们出缺口、年损失、先做哪一步、几个月回本，附计算轨迹和独立复算脚本，你可以自己核。", body),
        Spacer(1, 2 * mm),
        P("输入与交付", h2),
        table([
            ["你给什么", "我们交什么"],
            ["① 每班需求（件） / ② 单件毛利（元/件） / ③ 换型时间（min）",
             "① 结论页 PDF（1 页） / ② 数据质量报告 PDF（1 页） / "
             "③ 计算轨迹 JSON（全量中间值） / ④ 独立复算脚本（不依赖本仓库） / ⑤ 交付说明 MD"],
        ], [66 * mm, 112 * mm], fs=8.0, header=True),
        Spacer(1, 3 * mm),
        P("报价（0 元试算 + 三档固定价，全程远程）", h2),
        table([
            ["档位", "价格", "包含", "周期"],
            ["试算", "0 元", "一页结论：该不该买 + 缺口量级；每家限 1 次，不含动作清单与复算", "2 个工作日"],
            ["基础", "8,000 元", "三个数 + 7 天仿真遥测（9 类缺陷演练）+ 两页 PDF + 复算脚本", "3 个工作日"],
            ["标准", "12,000 元", "基础档 + 客户 CSV/Excel 过六道质量门 + ±400 敏感性 + 30 天动作清单", "5 个工作日"],
            ["深入", "15,000 元", "标准档 + build sprint 范围书 + FAT 用例映射 + 1 次远程评审（2 小时）", "5 个工作日"],
        ], [18 * mm, 26 * mm, 106 * mm, 28 * mm], fs=7.8, header=True),
        Spacer(1, 2 * mm),
        P("注：数据可选。没有客户数据就用仿真演练数据，报告里会标“仿真口径”；"
          "有 CSV 或 Excel（长表：ts/asset_id/signal/value/unit）就替换文件重跑，结论口径随之更新。"
          "试算版只写结论与量级，具体压哪条损失、多少分钟、回收期与复算脚本留到付费档——"
          "这样试算不作废，付费后直接接着往下走。", small),
        Spacer(1, 2 * mm),
        Table([[_cell("首单验证价 4,800 元（基础档，限前 2 家 / 30 天内）：换三件事——"
                      "① 允许匿名引用（代号 + 行业 + 结论，不出现公司名）；"
                      "② 交付后 20 分钟远程复盘；③ 40% 预付。名额用完即恢复 8,000 元。",
                      7.9, INK)]],
              colWidths=[178 * mm],
              style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                                ("LINEBEFORE", (0, 0), (0, -1), 2.2, ACCENT),
                                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                                ("TOPPADDING", (0, 0), (-1, -1), 5),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])),
        Spacer(1, 3 * mm),
        P("付款与启动", h2),
        table([
            ["节点", "比例", "条件"],
            ["启动", "40%", "邮件确认范围与报价，收到首付款后排期"],
            ["中期", "30%", "初版结论页与数据质量报告发出"],
            ["交付", "30%", "交付物邮件确认，或付款视为验收；不含现场签字"],
        ], [30 * mm, 20 * mm, 128 * mm], fs=8.0, header=True),
        Spacer(1, 1.6 * mm),
        P("收款：对私转账或扫码；合同额为不含税金额，需要发票请提前说明，代开发票的税费另计。"
          "对公账户与发票抬头需与合同主体一致。", small),
        Spacer(1, 2.4 * mm),
        P("不含项（写进报价，避免后面扯皮）", h2),
        P("现场安装、接线、I/O 点检、SAT、安全评估与 PL/SIL 认证、设备采购、停产损失；"
          "也不承诺产量或收益。诊断结论是决策参考，不是验收依据。", body),
        Spacer(1, 2 * mm),
        P("边界与责任", h2),
        P("全部远程交付；不索取现场数据、不派人到场。责任上限为合同额 1 倍（或 12 个月支持费取低），"
          "排除间接损失、停产损失与利润损失。SAT、认证与现场安全由客户或第三方负责。", body),
        Spacer(1, 3 * mm),
        table([
            ["下一步", "回复三个数即可开单；先要看样例，可索取 SIM-01 两页报告（结论页 + 数据质量报告）。"],
        ], [24 * mm, 154 * mm], fs=8.0, header=False),
        Spacer(1, 4 * mm),
        P("本报价单为模板，不构成已签合同；价格有效期 30 天。", small),
    ]
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title="远程诊断 sprint 报价单 v56")
    doc.addPageTemplates([PageTemplate(id="all", frames=[
        Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)], onPage=footer)])
    doc.build(story)
    print(f"quote -> {OUT}")


if __name__ == "__main__":
    build()
