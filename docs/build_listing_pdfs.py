"""生成上架用一页案例（中文 / 英文）。"""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "上架包"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LIGHT = colors.HexColor("#f2f6fb")
LINE = colors.HexColor("#d5dde7")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.4,
                      leading=12.4, textColor=INK, spaceAfter=2.4)
small = ParagraphStyle("small", parent=body, fontSize=7.0, leading=9.8, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=20.5, leading=24.5, spaceAfter=1)
sub = ParagraphStyle("sub", parent=body, fontSize=10.4, leading=13.6, textColor=MUTED,
                     spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.5, leading=13.2, textColor=ACCENT,
                    spaceBefore=4.8, spaceAfter=2.2)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=8, bulletIndent=1, spaceAfter=1.8)


def P(text: str, style=body) -> Paragraph:
    return Paragraph(text, style)


def b(text: str) -> Paragraph:
    return Paragraph(text, bullet, bulletText="•")


def kpi_table(values: list[tuple[str, str]]) -> Table:
    cells = [[P(f"<font size=16.5 color='#0b6bcb'><b>{v}</b></font><br/>"
                f"<font size=6.2 color='#6b7785'>{label}</font>", body)
              for v, label in values]]
    t = Table(cells, colWidths=[34 * mm] * len(values), rowHeights=[16.5 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.45, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
    ]))
    return t


def two_col(left: list, right: list) -> Table:
    t = Table([[left, right]], colWidths=[87 * mm, 87 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 4),
        ("LEFTPADDING", (1, 0), (1, 0), 4),
        ("RIGHTPADDING", (1, 0), (1, 0), 0),
    ]))
    return t


def band(text: str) -> Table:
    t = Table([[P(f"<b>{text}</b>", ParagraphStyle(
        "band", parent=body, fontSize=9.0, leading=12, textColor=ACCENT))]],
        colWidths=[180 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.45, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def sku_table(rows: list[tuple[str, str, str]], headers: tuple[str, str, str]) -> Table:
    data = [[P(f"<b>{h}</b>", small) for h in headers]]
    for name, days, price in rows:
        data.append([P(name, small), P(days, small), P(price, small)])
    t = Table(data, colWidths=[91 * mm, 28 * mm, 61 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef6")),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.4),
    ]))
    return t


def make_cn(path: Path) -> None:
    left = [
        P("你得到什么", h2),
        b("节拍与产能：按你的布局、工件和目标 UPH，输出节拍表、UPH/OEE 估算、瓶颈排序和 3 条改善建议。"),
        b("机器人可达性：2R 逆解、关节限速、直线插补，提前标出够不到、超限和干涉风险。"),
        b("AI 质检/诊断：24–100 张样本，输出准确率、召回率、误判成本和回退方案。"),
        P("适合谁", h2),
        b("自动化集成商：投标前验证方案，少一次现场试错。"),
        b("设备商/机器人厂商：把应用案例做成可演示的仿真材料。"),
        b("职业院校/培训：现成的 PLC × SCARA × AI 实训案例。"),
    ]
    right = [
        P("已验证的底稿", h2),
        b("600 秒 baseline：143 件产出 / 140 合格 / 3 返修 / 2 报废；UPH 858，OEE 94.6%。"),
        b("P50 节拍 3.55 s；HIL-lite 与 baseline 逐项一致，PLC 扫描 59,999/60,000。"),
        b("AI 层双 provider 真实调用 + 失败回退；本地 5 折与质量门回放，不冒充验收。"),
        b("AOI 质量门回放：626 条 OOF → PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6；0.18 只作召回优先工作点，交叉拟合成本 142 不支持普适降本。"),
        b("工业 4.0 层：7 个 AAS 风格资产、104 个 UNS/OPC UA 映射点、SQLite historian、哈希链追溯、数字孪生看板/API；订单换型 4 单/5,100 件、OEE 92.2%；部分 WIP 重排 1,325 完成/475 WIP，重排后 0 延期；双资源预齐套 195.6 min，较单资源 379.6 min 省 184.0 min，但当前物料下双资源仍 399.7 min、无改善；班中交接 10 min 让单资源 389.7 min/1 单延 4.0 min，双资源 195.6 min/0 延期；班中急单让单资源 411.2 min/1 单延 25.5 min，双资源 220.6 min/0 延期。"),
        P("交付物", h2),
        b("5–10 页 PDF 报告：假设、方法、结果、风险、建议。"),
        b("90 秒演示视频 + 可复现代码/脚本。"),
        b("验收表：指标口径、边界、未验证项。"),
        b("MES 运营分析 Excel：11 表，新增库存齐套与 AOI 模型；覆盖工单/物料/质量/班次/APS/OEE 损失/校验，派生列公式化。"),
        P("边界", h2),
        b("软件层仿真，不含真实 PLC、机器人、电气回路和现场调试。"),
        b("不能替代 FAT/SAT、安全认证和产线验收。"),
    ]

    story = [
        Table([[""]], colWidths=[180 * mm], rowHeights=[2.2 * mm],
              style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT)])),
        Spacer(1, 4 * mm),
        P("PLC × SCARA 柔性分拣仿真 PoC", h1),
        P("在买设备之前，先把节拍、可达性和 AI 质检跑一遍", sub),
        P("个人自研仿真案例 · 600 秒 baseline 可复现 · 111 项自动化测试", small),
        Spacer(1, 3.5 * mm),
        kpi_table([("858", "UPH"), ("94.6%", "OEE"), ("3.55 s", "P50 节拍"),
                   ("143", "600 s 产出"), ("111", "自动化测试")]),
        Spacer(1, 3.5 * mm),
        two_col(left, right),
        Spacer(1, 2.0 * mm),
        P("三个入口（固定范围，按需报价）", h2),
        sku_table([
            ("A 节拍与布局仿真", "3–5 天", "¥1,500 起 / $200 起"),
            ("B 可达性/离线编程检查", "3–5 天", "¥2,000 起 / $300 起"),
            ("C AI 质检/诊断 PoC", "3–7 天", "¥3,000 起 / $500 起"),
        ], ("入口", "周期", "起价")),
        Spacer(1, 1.4 * mm),
        band("下一步：发我布局截图、工件尺寸/重量、目标 UPH、机器人型号；24 小时内回固定价和周期。"),
        Spacer(1, 1.0 * mm),
        P("完整 18 页案例与可复现脚本可应要求提供；数字由仓库代码复现。", small),
    ]

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=10 * mm,
                            title="PLC × SCARA 柔性分拣仿真 PoC",
                            author="个人自研仿真案例")
    doc.build(story)


def make_en(path: Path) -> None:
    left = [
        P("What you get", h2),
        b("Cycle time & throughput: cycle-time table, UPH/OEE estimate, bottleneck ranking and three improvement options for your layout, part and target UPH."),
        b("Robot reachability: 2R IK, joint limits and linear interpolation; flag unreachable poses, overspeed and interference before you buy."),
        b("AI inspection/diagnosis: 24–100 images; accuracy, recall, false-positive cost and a fallback plan."),
        P("Who it is for", h2),
        b("System integrators: pre-bid validation, one less site trial."),
        b("Equipment/robot vendors: a demonstrable application case."),
        b("Vocational schools/training: a ready PLC × SCARA × AI teaching case."),
    ]
    right = [
        P("Proof from the build", h2),
        b("600 s baseline: 143 output / 140 good / 3 rework / 2 scrap; 858 UPH; 94.6% OEE; P50 3.55 s; HIL matches baseline item by item. Dual-cell what-if: current material 399.7 min (no gain); pre-kitted 195.6 vs 379.6 min; 10 min handover: single 389.7 min/1 late 4.0 min, dual 195.6 min/0; rush order: single 411.2 min/1 late 25.5 min, dual 220.6 min/0."),
        b("AI layer: dual-provider real calls with automatic fallback; local 5-fold and quality-gate replay, not an acceptance metric."),
        b("AOI quality-gate replay: 626 OOF predictions → 527 PASS / 42 REVIEW / 51 REJECT / 6 ESCAPE; 0.18 is a recall-first operating point; cross-fitted cost 142 does not support a universal saving claim."),
        b("Industry 4.0: 7 AAS assets, 104 mappings, historian/traceability, twin API; changeover 4 orders/5,100 pcs, 0 late; partial-WIP replan 1 late/24 min → 0; dual-cell above."),
        P("Deliverables", h2),
        b("5–9 page PDF report: assumptions, method, results, risks, recommendation."),
        b("90-second demo video + reproducible code/scripts."),
        b("Acceptance sheet: metric definitions, boundaries, unverified items."),
        b("MES operations workbook: 11 sheets—orders, materials, inventory readiness, quality, shifts, APS, OEE losses, ISA-95, checks; formulas included."),
        P("Boundary", h2),
        b("Software-level simulation only: no real PLC, robot, electrical loop or on-site commissioning."),
        b("Not a substitute for FAT/SAT, safety validation or production acceptance."),
    ]

    story = [
        Table([[""]], colWidths=[180 * mm], rowHeights=[2.2 * mm],
              style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT)])),
        Spacer(1, 4 * mm),
        P("PLC × SCARA Flexible Sorting Simulation PoC", h1),
        P("Validate cycle time, reachability and AI inspection before you buy hardware", sub),
        P("Self-initiated simulation case · reproducible 600 s baseline · 111 automated tests", small),
        Spacer(1, 3.5 * mm),
        kpi_table([("858", "UPH"), ("94.6%", "OEE"), ("3.55 s", "P50 cycle"),
                   ("143", "600 s output"), ("111", "tests")]),
        Spacer(1, 3.5 * mm),
        two_col(left, right),
        Spacer(1, 2.0 * mm),
        P("Three entry points (fixed scope, quoted per case)", h2),
        sku_table([
            ("A Cycle time & layout", "3–5 days", "from ¥1,500 / $200"),
            ("B Reachability / offline check", "3–5 days", "from ¥2,000 / $300"),
            ("C AI inspection PoC", "3–7 days", "from ¥3,000 / $500"),
        ], ("Entry", "Lead time", "From")),
        Spacer(1, 1.4 * mm),
        band("Next step: send a layout screenshot, part size/weight, target UPH and robot model; "
             "fixed-scope quote within 24 hours."),
        Spacer(1, 0.2 * mm),
        P("Full 15-page case, live dashboard and reproducible scripts available on request. "
          "All numbers are generated by the repository; no employer, production line or proprietary data is claimed.", small),
    ]

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=10 * mm,
                            title="PLC × SCARA Flexible Sorting Simulation PoC",
                            author="Self-initiated simulation case")
    doc.build(story)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_cn(OUT / "一页案例-中文.pdf")
    make_en(OUT / "One-Pager-EN.pdf")
    print("ok", OUT)


if __name__ == "__main__":
    main()
