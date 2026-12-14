"""生成《远程产能诊断服务确认书》模板（2 页）。"""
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
OUT = ROOT / "docs" / "远程诊断-服务确认书-v56.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.8,
                      leading=13.0, textColor=INK, spaceAfter=4, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.4, leading=10.2, textColor=MUTED,
                       spaceAfter=3)
h1 = ParagraphStyle("h1", parent=body, fontSize=18, leading=23, spaceAfter=6)
h2 = ParagraphStyle("h2", parent=body, fontSize=9.8, leading=13, textColor=ACCENT,
                    spaceAfter=4, spaceBefore=5)
bullet = ParagraphStyle("b", parent=body, leftIndent=10, bulletIndent=0, spaceAfter=2)


def P(t, s=body):
    return Paragraph(t, s)


def B(t):
    return Paragraph(t, bullet, bulletText="•")


def kv_table(rows, widths, fs=8.2):
    cooked = [[Paragraph(str(c), ParagraphStyle("c", parent=body, fontSize=fs,
                                                leading=fs + 3.2, spaceAfter=0))
               for c in row] for row in rows]
    t = Table(cooked, colWidths=widths)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f7fb")),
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
    canvas.drawString(16 * mm, 7.0 * mm,
                      "远程产能诊断服务确认书 v56 · 模板 · 不构成法律意见")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / 2")
    canvas.restoreState()


def page1():
    return [
        Spacer(1, 5 * mm),
        P("REMOTE DIAGNOSTIC / SERVICE CONFIRMATION · v56", ParagraphStyle(
            "k", parent=body, fontSize=7.3, textColor=ACCENT, spaceAfter=5)),
        P("远程产能诊断服务确认书", h1),
        P("本确认书用于邮件确认范围、交付物、时间与付款；双方回复“确认”即生效。"
          "本文件是模板，不替代正式合同；签约前建议由双方法务审阅。", small),
        Spacer(1, 3 * mm),
        kv_table([
            ["编号", "RD-SIM-2026-____"],
            ["甲方（客户）", "____________________（可用匿名代号）"],
            ["乙方（服务方）", "张鸿鑫（个人服务方）"],
            ["服务档位", "[ ] 基础 8,000　[ ] 首单验证 4,800（限前 2 家，须勾选第 9 节案例引用）　[ ] 标准 12,000　[ ] 深入 15,000（在所选档位前打勾；含税口径另议）"],
            ["交付周期", "3–5 个工作日（自首付款到账与三数齐备起算）"],
        ], [30 * mm, 148 * mm]),
        Spacer(1, 3 * mm),
        P("1  服务范围", h2),
        B("输入：每班需求（件）、单件毛利（元/件）、换型时间（min）；客户 CSV 可选。"),
        B("工作：口径确认 → 计算与仿真 → 质量门（如有数据）→ 结论页与复算 → 远程评审（按档位）。"),
        B("方式：全部远程；<b>不索取现场数据、不派人到场、不装采集设备</b>。"),
        B("不含：安装、接线、I/O 点检、SAT、安全评估与 PL/SIL 认证、设备采购、停产损失。"),
        Spacer(1, 2 * mm),
        P("2  交付物（按档位）", h2),
        kv_table([
            ["基础", "结论页 PDF / 数据质量报告 PDF / 计算轨迹 JSON / 独立复算脚本 / 交付说明 MD"],
            ["标准", "基础档 + 客户 CSV/Excel 过六道质量门 + ±400 敏感性 + 30 天动作清单"],
            ["深入", "标准档 + build sprint 范围书 + FAT 用例映射 + 1 次 2 小时远程评审"],
        ], [22 * mm, 156 * mm]),
        Spacer(1, 2 * mm),
        P("注：没有客户数据时使用仿真演练数据，报告标注“仿真口径”；有 CSV 时替换文件重跑。", small),
        Spacer(1, 2 * mm),
        P("3  时间表", h2),
        kv_table([
            ["T0", "邮件确认本确认书与报价，甲方支付 40% 首付款"],
            ["T+1", "口径确认：三个数、数据是否提供、报告收件人"],
            ["T+3", "初版结论页与数据质量报告（基础/标准）"],
            ["T+5", "终版交付物与复算说明（标准/深入）；不含等待客户反馈的时间"],
        ], [16 * mm, 162 * mm]),
        Spacer(1, 2 * mm),
        P("4  双方责任", h2),
        B("甲方：提供三个数与可选数据；指定一名接口人；对初版在 5 个工作日内反馈。"),
        B("乙方：按约定交付；对客户数据只读使用；不转包；未经同意不披露甲方名称，对外用匿名代号。"),
        Spacer(1, 2 * mm),
        P("5  验收", h2),
        P("交付物邮件确认，或付款视为验收；不含现场签字。异议应在收到后 5 个工作日内提出，"
          "乙方做一次整改；超出原范围的部分走变更单。诊断结论是决策参考，不是验收或收益保证。", body),
    ]


def page2():
    return [
        Spacer(1, 5 * mm),
        P("6  付款", h2),
        kv_table([
            ["启动 40%", "邮件确认范围与报价后支付，用于排期"],
            ["中期 30%", "初版结论页与数据质量报告发出后支付"],
            ["交付 30%", "终版交付物邮件确认后支付；逾期 10 个工作日可暂停后续支持"],
        ], [26 * mm, 152 * mm]),
        Spacer(1, 2 * mm),
        P("7  变更", h2),
        P("任何范围、档位、交付时间变化，以书面变更单确认并评估工期与费用；口头或聊天中的临时要求不生效。", body),
        Spacer(1, 2 * mm),
        P("8  数据与知识产权", h2),
        P("客户数据归客户；乙方仅诊断期只读使用，90 天后删除。交付物使用权归甲方；"
          "乙方保留方法论、通用模型与模板的权利。乙方不得反向工程或转售客户数据。", body),
        Spacer(1, 2 * mm),
        P("9  保密与案例引用", h2),
        P("双方对接触到的业务、工艺与价格信息保密，期限 2 年；对外交付使用匿名代号（如 SIM-01）。", body),
        P("案例引用（首单验证价的前提，可单独勾选）：甲方同意乙方以匿名方式引用本次结论，"
          "仅限代号、行业、结论口径，不含公司名、产线照片、真实产量与人员信息；"
          "甲方可随时书面撤回，乙方在 5 个工作日内下架。未勾选视为不同意引用。", body),
        Spacer(1, 2 * mm),
        P("10  责任限制", h2),
        P("乙方责任上限为合同额 1 倍（或 12 个月支持费取低）；排除间接损失、停产损失与利润损失；"
          "现场安全、SAT 与认证由甲方或第三方负责，乙方不承担人身伤害与认证责任。", body),
        Spacer(1, 2 * mm),
        P("11  终止", h2),
        P("任一方可提前 7 天书面通知终止；已完成工作量按里程碑结算，未完成部分退回对应款项。", body),
        Spacer(1, 2 * mm),
        P("12  生效", h2),
        P("双方邮件回复确认（含本确认书与报价单）即生效；扫描件或电子签名与原件同等。", body),
        Spacer(1, 5 * mm),
        kv_table([
            ["甲方签字 / 日期", "________________________　____年__月__日"],
            ["乙方签字 / 日期", "________________________　____年__月__日"],
        ], [38 * mm, 140 * mm]),
        Spacer(1, 3 * mm),
        P("附件：① 报价单 v56　② SIM-01 结论页　③ SIM-01 数据质量报告　④ 交付说明", small),
        P("本确认书为模板，不构成法律意见；正式签约请按双方合同流程审阅。", small),
    ]


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title="远程产能诊断服务确认书 v56")
    doc.addPageTemplates([PageTemplate(id="all", frames=[
        Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)], onPage=footer)])
    story = page1() + [PageBreak()] + page2()
    doc.build(story)
    print(f"sow -> {OUT}")


if __name__ == "__main__":
    build()
