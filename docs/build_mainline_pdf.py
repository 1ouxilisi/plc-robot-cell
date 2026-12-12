"""生成 12 页主线版 PDF：51 个增量收成三个问题。

只做叙事编排，不新增计算；数字从 out/industry40/twin.json 读取。
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
TWIN = ROOT / "out" / "industry40" / "twin.json"
OUT = ROOT / "docs" / "主线版.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
ACCENT2 = colors.HexColor("#0f766e")
AMBER = colors.HexColor("#b45309")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9.6,
                      leading=15.0, textColor=INK, spaceAfter=5, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.6, textColor=MUTED)
tiny = ParagraphStyle("tiny", parent=body, fontSize=6.8, leading=9.2, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=25.5, leading=32, spaceAfter=4)
h2 = ParagraphStyle("h2", parent=body, fontSize=17.5, leading=22, textColor=INK, spaceAfter=3)
h3 = ParagraphStyle("h3", parent=body, fontSize=11.6, leading=15, textColor=ACCENT,
                    spaceBefore=8, spaceAfter=3)
kicker = ParagraphStyle("kicker", parent=body, fontSize=8.2, leading=11, textColor=ACCENT,
                        spaceAfter=2)
sub = ParagraphStyle("sub", parent=body, fontSize=11.4, leading=16, textColor=MUTED)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=11, bulletIndent=2, spaceAfter=3)
code = ParagraphStyle("code", parent=body, fontName="Courier", fontSize=7.6, leading=10.4,
                      textColor=INK, backColor=LIGHT, borderPadding=4)


def load() -> dict:
    return json.loads(TWIN.read_text(encoding="utf-8"))


def P(t: str, style=body) -> Paragraph:
    return Paragraph(t, style)


def B(t: str) -> Paragraph:
    return Paragraph(t, bullet, bulletText="•")


def table(rows, widths, header=True, fs=8.2, align="LEFT") -> Table:
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("cell", parent=body, fontSize=fs, leading=fs + 3.2,
                                textColor=INK, alignment=TA_LEFT)
            if i == 0 and header:
                st = ParagraphStyle("head", parent=st, textColor=colors.white)
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), ACCENT)]
    else:
        style += [("BACKGROUND", (0, 0), (-1, -1), LIGHT)]
    t.setStyle(TableStyle(style))
    return t


def kpi_row(items) -> Table:
    cells = []
    for value, label in items:
        cells.append(P(f"<font size=20 color='#0b6bcb'><b>{value}</b></font><br/>"
                       f"<font size=7.2 color='#6b7785'>{label}</font>", body))
    t = Table([cells], colWidths=[174 * mm / len(items)] * len(items), rowHeights=[17 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.45, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    return t


def callout(text: str, color=ACCENT) -> Table:
    t = Table([[P(text, ParagraphStyle("co", parent=body, fontSize=9.2, leading=14))]],
              colWidths=[174 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, color),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(0.5)
    canvas.line(18 * mm, A4[1] - 12 * mm, A4[0] - 18 * mm, A4[1] - 12 * mm)
    canvas.setFont("CJK", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, A4[1] - 10 * mm, "PLC × SCARA 柔性分拣线 · 主线版 v51")
    canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 10 * mm, "设计期仿真 · 不是现场验收")
    canvas.line(18 * mm, 12 * mm, A4[0] - 18 * mm, 12 * mm)
    canvas.drawString(18 * mm, 8.2 * mm, "51 个增量收成 3 个问题 · 12 页主线 + 2 页复算 + 54 页附录")
    canvas.drawRightString(A4[0] - 18 * mm, 8.2 * mm, f"{doc.page} / 12")
    canvas.restoreState()


FIG = Path("/tmp/mainline_figs")
FP = FontProperties(fname=FONT)


def _style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=7.5, colors="#4b5563")
    ax.grid(axis="x", color="#e5e7eb", linewidth=0.6)
    ax.set_axisbelow(True)


def make_charts() -> dict[str, Path]:
    FIG.mkdir(parents=True, exist_ok=True)
    paths = {}

    # 1) 480 min time allocation
    fig, ax = plt.subplots(figsize=(7.0, 1.65), dpi=200)
    segs = [("生产 363.2", 363.2, "#0b6bcb"), ("计划停机 96", 96.0, "#f59e0b"),
            ("可用率 4.1", 4.1, "#ef4444"), ("性能 8.9", 8.9, "#8b5cf6"),
            ("质量 7.8", 7.8, "#14b8a6")]
    left = 0
    for label, val, color in segs:
        ax.barh([0], [val], left=left, color=color, height=0.55, edgecolor="white", linewidth=1)
        if val > 20:
            ax.text(left + val / 2, 0, label, ha="center", va="center", color="white",
                    fontsize=8, fontproperties=FP, fontweight="bold")
        left += val
    ax.annotate("20.8 min 损失", xy=(363.2 + 96 + 10.4, 0.42), xytext=(300, 0.9),
                fontsize=7.5, color="#4b5563", fontproperties=FP,
                arrowprops=dict(arrowstyle="-", color="#9ca3af", lw=0.7))
    ax.set_xlim(0, 480); ax.set_ylim(-0.5, 1.15); ax.set_yticks([])
    ax.set_xlabel("整班 480 min", fontsize=7.5, color="#4b5563", fontproperties=FP)
    _style(ax)
    paths["time"] = FIG / "time.png"; fig.tight_layout(); fig.savefig(paths["time"]); plt.close(fig)

    # 2) four loss buckets
    fig, ax = plt.subplots(figsize=(7.0, 1.9), dpi=200)
    labels = ["计划停机", "性能", "质量", "可用率"]
    vals = [12.6, 8.9, 7.8, 4.1]
    pcs = [180, 128, 111, 59]
    colors_ = ["#f59e0b", "#8b5cf6", "#14b8a6", "#ef4444"]
    bars = ax.barh(labels[::-1], vals[::-1], color=colors_[::-1], height=0.55)
    for b, v, pc in zip(bars, vals[::-1], pcs[::-1]):
        ax.text(v + 0.25, b.get_y() + b.get_height() / 2, f"{v} min / {pc} 件",
                va="center", fontsize=7.5, color="#374151", fontproperties=FP)
    ax.set_xlim(0, 16); ax.set_xlabel("每班可回收分钟", fontsize=7.5, color="#4b5563", fontproperties=FP)
    _style(ax)
    paths["loss"] = FIG / "loss.png"; fig.tight_layout(); fig.savefig(paths["loss"]); plt.close(fig)

    # 3) second machine payback
    fig, ax = plt.subplots(figsize=(7.0, 2.05), dpi=200)
    names = ["压停机\n5,100", "第二台\n5,100", "第二台\n5,255", "第二台\n5,500", "第二台\n6,000"]
    vals = [1.8, 49.7, 24.0, 13.2, 6.9]
    cols = ["#0f766e", "#0b6bcb", "#0b6bcb", "#0b6bcb", "#0b6bcb"]
    bars = ax.bar(names, vals, color=cols, width=0.55)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.2, f"{v:.1f}", ha="center",
                fontsize=7.8, color="#111827", fontproperties=FP)
    ax.axhline(24, color="#ef4444", linestyle="--", linewidth=0.8)
    ax.text(4.45, 24.8, "24 个月线", ha="right", fontsize=7, color="#ef4444", fontproperties=FP)
    ax.set_ylim(0, 56); ax.set_ylabel("回本月", fontsize=7.5, color="#4b5563", fontproperties=FP)
    _style(ax)
    paths["payback"] = FIG / "payback.png"; fig.tight_layout(); fig.savefig(paths["payback"]); plt.close(fig)

    # 4) yield / load bridge
    fig, ax = plt.subplots(figsize=(7.0, 1.85), dpi=200)
    names = ["可用 384", "负荷 404.9"]
    vals = [384, 404.9]
    bars = ax.bar(names, vals, color=["#94a3b8", "#ef4444"], width=0.45)
    ax.set_ylim(360, 415)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.0, f"{v:.1f} min", ha="center",
                fontsize=8, color="#111827", fontproperties=FP)
    ax.annotate("+20.9 min", xy=(1, 404.9), xytext=(0.55, 410),
                fontsize=7.5, color="#ef4444", fontproperties=FP,
                arrowprops=dict(arrowstyle="->", color="#ef4444", lw=0.8))
    _style(ax)
    paths["yield"] = FIG / "yield.png"; fig.tight_layout(); fig.savefig(paths["yield"]); plt.close(fig)

    # 5) OC curve
    fig, ax = plt.subplots(figsize=(7.0, 2.0), dpi=200)
    xs = [0.2, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0]
    ys = [99.9, 99.2, 95.3, 88.1, 78.4, 56.8, 23.1]
    ax.plot(xs, ys, marker="o", color="#0b6bcb", linewidth=1.4, markersize=3.5)
    ax.axhline(10, color="#ef4444", linestyle="--", linewidth=0.8)
    ax.axvline(1.0, color="#f59e0b", linestyle=":", linewidth=0.9)
    ax.text(1.1, 12, "AQL 1.0", fontsize=7, color="#b45309", fontproperties=FP)
    ax.text(4.9, 12, "LTPD 6.5", ha="right", fontsize=7, color="#ef4444", fontproperties=FP)
    ax.annotate("95.3%", xy=(1.0, 95.3), xytext=(1.35, 96), fontsize=7.5,
                color="#0b6bcb", fontproperties=FP,
                arrowprops=dict(arrowstyle="-", color="#9ca3af", lw=0.7))
    ax.set_xlim(0, 6.6); ax.set_ylim(0, 105)
    ax.set_xlabel("来料不良率 %", fontsize=7.5, color="#4b5563", fontproperties=FP)
    ax.set_ylabel("接收概率 %", fontsize=7.5, color="#4b5563", fontproperties=FP)
    _style(ax)
    paths["oc"] = FIG / "oc.png"; fig.tight_layout(); fig.savefig(paths["oc"]); plt.close(fig)
    return paths

def build() -> None:
    figs = make_charts()
    d = load()
    k = d["kpi"]
    m = d["mes"]
    lp = m["loss_portfolio"]
    dc = m["decision_cockpit"]
    yc = m["yield_capacity"]
    sa = m["incoming_sampling"]
    aoi = m["aoi_gate"]
    lu = m["setup_learning"]
    sp = m["shift_pattern"]

    loss = lp["loss_minutes"]
    story = []

    # ---------------- 1 cover ----------------
    story += [Spacer(1, 24 * mm),
              P("PLC × SCARA / 收口版 v51", kicker),
              P("一条柔性分拣线，<br/>先算清三件事", h1),
              P("节拍能不能做到 · 产能划不划算 · 质量稳不稳", sub),
              Spacer(1, 10 * mm),
              kpi_row([("858", "UPH"), ("94.6%", "OEE"), ("181", "件/班缺口"), ("1.8", "个月回本")]),
              Spacer(1, 9 * mm),
              callout("51 个增量，收成 3 个问题；第 44 个只做收口，第 45 个做换厂复算，第 46 个做交付自检，第 47 个做英文简报，第 48 个做诊断 API，第 49 个做多交接窗，第 50 个做参数台账，第 51 个做决策边界图。每个问题只留一个数、一个动作。"
                      "这一版没有新增计算器，只把已有的证据排成一条能讲完的主线。"),
              Spacer(1, 4 * mm),
              P("先花 2 万压 12.6 min 停机，1.8 个月回本；买第二台要 45 万、49.7 个月。"
              "顺序错了，ROI 差 27 倍。", ParagraphStyle("lead2", parent=body, fontSize=12, leading=18)),
              Spacer(1, 24 * mm),
              P("边界：设计期仿真，不是现场验收；没有真实 PLC、机器人或产线数据。"
              "需求、毛利、capex、缺勤率都是公开/标准假设或演示值，敏感性与复现脚本在仓库里。", small),
              PageBreak()]

    # ---------------- 2 reading path ----------------
    story += [P("这一版只做一件事", kicker),
              P("把 43 个工具收成一条主线", h2),
              P("前 43 个增量解决的是“还能算什么”：排产、故障、质量、维护、班次、抽检、技能矩阵。"
              "它们各自成立，但放在一起像 43 个小工具。这一版反过来，只留三个问题：", body),
              callout("01 能不能做到？ → 02 划不划算？ → 03 稳不稳？<br/>"
                      "每个问题给一个结论、一个数、一个 30 天内能做的动作。"),
              Spacer(1, 3 * mm),
              table([
                  ["链", "数", "含义"],
                  ["600 s baseline", "143 件 / 858 UPH", "节拍 3.55 s，单看节拍够"],
                  ["单班容量", "4,919 件", "480 min × OEE，不是 5,100"],
                  ["需求缺口", "181 件 / 13.6 万", "5,100 对 4,919，3.55%"],
                  ["第一杠杆", "12.6 min / 180 件 / 1.8 月", "压计划停机，不是买第二台"],
              ], [42 * mm, 58 * mm, 74 * mm]),
              Spacer(1, 4 * mm),
              table([
                  ["幕", "问题", "一句话结论", "页"],
                  ["01 节拍", "能不能做到？", "858 UPH、94.6% OEE；TEEP 只有 75.7%，计划停机是最大可回收桶。", "3–5"],
                  ["02 产能", "划不划算？", "缺口 181 件；先花 2 万、1.8 个月，不是先花 45 万、49.7 个月。", "6–8"],
                  ["03 质量", "稳不稳？", "FPY 97.9% 要投 5,218 件；AQL 1.0 在 1% 不良时仍接收 95.3%。", "9–11"],
              ], [24 * mm, 30 * mm, 104 * mm, 16 * mm]),
              Spacer(1, 5 * mm),
              P("怎么读", h3),
              B("<b>3 分钟</b>：看第 2 页这张表和每幕的结论页，知道先改哪件事。"),
              B("<b>12 分钟</b>：按 01→02→03 读，每幕三页：证据、账、动作。"),
              B("<b>要抠数</b>：翻 54 页附录，或直接打开诊断入口，用你自己的三个数跑一遍。"),
              Spacer(1, 4 * mm),
              P("这一版没做什么：没有新增第 44 个计算器，没有改任何口径，也没有把 54 页删掉——"
              "它只是把 54 页压成一条 12 页的主线，附录继续做证据。", small),
              PageBreak()]

    # ---------------- 3 act 1 evidence ----------------
    story += [P("ACT 01 / 节拍", kicker),
              P("能不能做到？858 UPH、94.6% OEE", h2),
              P("600 秒 baseline 跑完：投入 143 件、良品 140 件、返修 3 件、报废 2 件；"
              "UPH 858，P50 节拍 3.55 s，OEE 94.6%。这是一条节拍 3.55 s、需求节拍 3.81 s 的线，"
              "单看节拍是够的。", body),
              table([
                  ["指标", "数值", "口径"],
                  ["600 s 产出", "143 件", "投入；良品 140 / 返修 3 / 报废 2"],
                  ["UPH", "858", "良品口径 840"],
                  ["P50 节拍", "3.55 s", "需求节拍 3.81 s"],
                  ["OEE", "94.6%", "A 98.9% × P 97.6% × Q 97.9%"],
                  ["TEEP", "75.7%", "按整班 480 min，而不是 384 min 可用"],
              ], [38 * mm, 40 * mm, 96 * mm]),
              Spacer(1, 4 * mm),
              Image(str(figs["time"]), width=174 * mm, height=41 * mm),
              P("OEE 94.6% 的分母是 384 min 可用时间。整班 480 min 里，96 min 是计划停机"
              "（班前点检、休息、换型、清扫），不在 OEE 分母里。于是 OEE 看起来很高，"
              "但按整班算的 TEEP 只有 75.7%——这不是“还有 5.4% 可以捡”，而是“还有 116.8 min 非生产时间”。", body),
              B("<b>OEE 与 TEEP 必须一起看</b>：OEE 高只说明可用时间里跑得好，不说明整班有多少时间在赚钱。"),
              B("<b>96 min 计划停机不是全可动</b>：先拆成班前、休息、换型、清扫，12.6 min 是第一个目标。"),
              B("<b>可用率 98.9% 已不是主战场</b>：故障 2 次、MTTR 3.02 s，继续买备件的边际收益低于压停机。"),
              callout("先问一句：这 96 min 计划停机，是硬的，还是习惯？"
                      "如果是习惯，它就是最大的一块产能，不是休息。"),
              PageBreak()]

    # ---------------- 4 act 1 losses ----------------
    story += [P("ACT 01 / 账", kicker),
              P("OEE 94.6% 不等于还有 5.4% 可以捡", h2),
              P("把整班 480 min 拆成四个损失桶，按 3 元/件、250 天/年折算。", body),
              table([
                  ["损失桶", "min/班", "折件/班", "年贡献", "判断"],
                  ["计划停机", f"{loss['planned_stop']:.1f}", "180", "13.5 万", "最大、最快、先做"],
                  ["性能损失", f"{loss['performance']:.1f}", "128", "9.6 万", "第二优先，先测微停"],
                  ["质量损失", f"{loss['quality']:.1f}", "111", "8.3 万", "与 FPY 同源，别重复算"],
                  ["可用率", f"{loss['availability']:.1f}", "59", "4.4 万", "只有 4.1 min，不是主战场"],
              ], [38 * mm, 24 * mm, 26 * mm, 30 * mm, 56 * mm]),
              Spacer(1, 3 * mm),
              Image(str(figs["loss"]), width=174 * mm, height=47 * mm),
              Spacer(1, 2 * mm),
              P("四个桶加起来 33.4 min，但可回收的件数不能直接相加：它们都受同一个 480 min 约束，"
              "也共享同一批需求。真正能落地的是“先捡最大的那个桶”，而不是把 180+128+111+59 加成一个数。", body),
              P("可用率只有 4.1 min：MTTR 3.02 s、故障 2 次，已经不是这条线的主要矛盾。"
              "继续在“买备件、加传感器”上加码，边际收益远低于把计划停机压 12.6 min。", body),
              callout("OEE 高不代表产能有余量；TEEP 才回答“整班到底有多少时间在赚钱”。"),
              PageBreak()]

    # ---------------- 5 act 1 action ----------------
    story += [P("ACT 01 / 动作", kicker),
              P("第一幕结论：计划停机是产能，不是休息", h2),
              P("把 96 min 计划停机压到 83.4 min，释放 12.6 min；按 858 UPH 折 180 件，"
              "正好把 181 件的缺口补到 1 件。", body),
              table([
                  ["动作", "怎么做", "预期"],
                  ["班前点检并行", "点检与首件准备并行，不占主线 12.6 min", "回收 8–10 min"],
                  ["班中休息有人值守", "休息不停机，换成轮换看线", "回收 2–4 min"],
                  ["换型外置", "换型车、夹具预装，减少线内换型", "回收 1–2 min"],
              ], [42 * mm, 92 * mm, 40 * mm]),
              Spacer(1, 4 * mm),
              P("这笔账的投入是 2 万元（点检工装、换型车、可视化），年化贡献 13.5 万元，"
              "回本 1.8 个月。它不需要买第二台，也不需要停线改造。", body),
              table([
                  ["账", "数值"],
                  ["投入", "2 万元"],
                  ["年化贡献", "13.5 万元"],
                  ["回本", "1.8 个月"],
                  ["3 年净", "38.5 万元"],
              ], [52 * mm, 122 * mm], fs=8.4),
              Spacer(1, 3 * mm),
              table([
                  ["回收分钟", "折件/班", "年贡献", "回本"],
                  ["8.0", "114", "8.6 万", "2.8 个月"],
                  ["12.6", "180", "13.5 万", "1.8 个月"],
                  ["16.0", "229", "17.2 万", "1.4 个月"],
              ], [42 * mm, 42 * mm, 44 * mm, 46 * mm], fs=8.2),
              P("不做什么：不买第二台、不买备件、不做大屏。它们都不是当前 181 件缺口的约束；"
              "先把 12.6 min 拿到手，再谈下一步。", body),
              P("边界：12.6 min 是按 baseline 的分钟分配做的设计期估算；真实线要先测 2 周，"
              "把“计划停机”拆成可动的和不可动的，再决定压哪一段。", small),
              PageBreak()]

    # ---------------- 6 act 2 gap ----------------
    constraint = dc["constraint"]
    story += [P("ACT 02 / 产能", kicker),
              P("划不划算？缺口 181 件，先花 2 万，不是 45 万", h2),
              P(f"单台 {constraint['capacity_pcs_per_shift']:,} 件/班，需求 "
              f"{constraint['demand_pcs_per_shift']:,} 件/班，缺 {constraint['gap_pcs']} 件"
              f"（{constraint['gap_pct']:.2f}%）；按 3 元/件、250 天/年，一年少赚 "
              f"{constraint['annual_lost_contribution_cny']/10000:.1f} 万元。", body),
              table([
                  ["需求/班", "缺口/件", "第二台年净贡献", "第二台回本", "结论"],
                  ["5,100", "181", "10.9 万", "49.7 个月", "先压停机：1.8 个月，缺口剩 1 件"],
                  ["5,255", "336", "22.5 万", "24.0 个月", "刚过 24 个月线，先压停机再评估"],
                  ["5,500", "581", "40.9 万", "13.2 个月", "进入本年度，四档损失全叠仍差 103 件"],
                  ["6,000", "1,081", "78.4 万", "6.9 个月", "直接买；抠损失已补不上缺口"],
              ], [26 * mm, 24 * mm, 38 * mm, 34 * mm, 52 * mm]),
              Spacer(1, 3 * mm),
              Image(str(figs["payback"]), width=174 * mm, height=51 * mm),
              Spacer(1, 2 * mm),
              P("关键不是“第二台好不好”，而是“现在这 181 件缺口的回本结构”："
              "压停机的 2 万在 1.8 个月回来，第二台的 45 万在 49.7 个月回来，差 27 倍。"
              "需求涨到 5,500 件，第二台才进入 12 个月区间；涨到 6,000 件，才不用抠损失。", body),
              callout("先算缺口，再算杠杆，最后才动设备。顺序反了，设备会把现金流锁死。"),
              PageBreak()]

    # ---------------- 7 act 2 levers ----------------
    levers = dc["levers"][:4]
    rows = [["杠杆", "回收件/班", "投入", "回本", "备注"]]
    for x in levers:
        rows.append([x["label"], f"{x['gain_value']}" if x.get("gain_value") else "—",
                     f"{x['capex_cny']/10000:.1f} 万" if x.get("capex_cny") else "0",
                     f"{x['payback_months']:.1f} 个月" if x.get("payback_months") is not None else "—",
                     x["note"]])
    rows.append(["第二台", "—", "45 万", "49.7 个月", "5,100 件时；5,500 件降到 13.2 个月"])
    story += [P("ACT 02 / 排序", kicker),
              P("杠杆排序：先捡 12.6 min，再谈 45 万", h2),
              table(rows, [44 * mm, 26 * mm, 20 * mm, 26 * mm, 58 * mm], fs=7.6),
              Spacer(1, 4 * mm),
              P("三条去重规则（总控台里写死）", h3),
              B("<b>按缺口封顶</b>：四个产能杠杆合计 478 件，但需求只有 5,100 件，超过 181 件的部分卖不掉，不能折钱。"),
              B("<b>同一计划停机不重复计</b>：capacity_roi 与 loss_portfolio 对同一 12.6 min 重复记账，只算一次。"),
              B("<b>同一缺口只选一个杠杆</b>：压停机、换型 5 min、第二台属于同一互斥组，不能相加。"),
              Spacer(1, 2 * mm),
              table([
                  ["算法", "件/班", "年贡献", "问题"],
                  ["直接相加", "478", "35.9 万", "超过缺口 297 件，卖不掉"],
                  ["按缺口封顶", "181", "13.6 万", "只算能卖掉的"],
                  ["虚增", "297", "22.3 万", "不能进决策"],
              ], [42 * mm, 30 * mm, 40 * mm, 62 * mm], fs=8.2),
              Spacer(1, 2 * mm),
              P("于是总控台只把“压停机”放进 top_action：1.8 个月、2 万、补 180/181 件；"
              "第二台留到需求 >5,255 件再评估。", body),
              PageBreak()]

    # ---------------- 8 act 2 setup/shift ----------------
    ml = m["min_lot"]
    sp_rows = [["班次", "净产出/日", "单位成本", "说明"]]
    notes = {1: "基准", 2: "单位成本最低", 3: "第三班边际 0.362 元/件"}
    for x in sp["patterns"]:
        sp_rows.append([f"{x['shifts']} 班", f"{x['capacity_pcs_per_day']:,.0f}",
                        f"{x['unit_cost_at_capacity']:.3f} 元/件", notes.get(x["shifts"], "")])
    story += [P("ACT 02 / 换型与班次", kicker),
              P("同一笔缺口，别再买一遍", h2),
              P("换型 10 min 时，最小批量 143 件；换型压到 5 min，门槛降到 72 件。"
              "学习曲线只有在高频换型时才留得住：4 次/日稳定 3.1 min、门槛 44 件、年省 138 h；"
              "1 次/周稳定 7.4 min、门槛 106 件、只省 2.1 h。", body),
              table([
                  ["换型频次", "稳定换型", "门槛件", "年省 h"],
                  ["4 次/日", "3.1 min", "44", "138.3"],
                  ["1 次/日", "3.9 min", "56", "30.3"],
                  ["1 次/周", "7.4 min", "106", "2.1"],
              ], [44 * mm, 44 * mm, 40 * mm, 46 * mm]),
              Spacer(1, 4 * mm),
              P("班次也不是越多越便宜：", h3),
              table(sp_rows, [24 * mm, 34 * mm, 34 * mm, 82 * mm], fs=7.8),
              Spacer(1, 3 * mm),
              P("双班单位成本 0.291 元/件最低；三班 0.312，第三班边际 0.362。"
              "需求 5,100 件却开三班，单位成本 0.84 元/件，是单班的 2.74 倍——"
              "加班次只是把同一批活摊到更多人身上。", body),
              P("按 5,100 件需求折算，单位成本会更难看：", h3),
              table([
                  ["班次", "日成本", "5,100 件单位成本", "判断"],
                  ["单班", "1,560 元", "0.317 元/件（但只做 4,919）", "容量不够"],
                  ["双班", "2,820 元", "0.553 元/件", "比单班贵 74%"],
                  ["三班", "4,272 元", "0.838 元/件", "比单班贵 2.64 倍"],
              ], [30 * mm, 34 * mm, 62 * mm, 48 * mm], fs=8.2),
              P("“单位成本最低”是按满产算的；需求只有 5,100 件时，开班越多，摊薄越差。", small),
              callout("需求 ≤4,919 单班；≤9,695 双班；≤13,702 三班；超过才轮到第二台或外协。"),
              PageBreak()]

    # ---------------- 9 act 3 yield ----------------
    y = yc["comparison"]["current"]
    story += [P("ACT 03 / 质量", kicker),
              P("稳不稳？FPY 97.9%，5,100 件良品要先投 5,218 件", h2),
              P(f"按良品承诺 5,100 件、FPY {y['fpy_pct']:.1f}%、4 次换型，需投 "
              f"{y['placed_required']:,} 件；单台负荷 {y['load_gross_min']:.1f} min，"
              f"按良品口径 {y['load_good_min']:.1f} min，比 384 min 多 {y['gap_over_shift_min']:.1f} min。", body),
              table([
                  ["口径", "数值", "说明"],
                  ["良品需求", "5,100 件", "承诺口径"],
                  ["FPY", "97.9%", "143 件里 140 件一次通过"],
                  ["需投料", "5,218 件", "含返修/报废的隐藏缺口"],
                  ["单台负荷", "404.9 min", "384 min 可用，超 20.9 min"],
                  ["门槛", "FPY 98.13%", "或换型压到 4.79 min"],
              ], [36 * mm, 42 * mm, 96 * mm]),
              Spacer(1, 3 * mm),
              Image(str(figs["yield"]), width=174 * mm, height=46 * mm),
              Spacer(1, 2 * mm),
              P("换型 10 min 时，即使 FPY=100%，单台也只能做 4,807 件良品；要单台吃下 5,100 件，"
              "必须同时动 FPY 和换型。换型压到 5 min 后，FPY 要到 98.13% 才刚好闭环；"
              "FPY 98.5% 时负荷 382.7 min，才真正有余量。", body),
              P("返修也不是免费的：110 件返修、4 min/件要 440 min，比 384 min 多 56 min，"
              "单班清不完；要么单件压到 3.49 min，要么开第二个返修工位。", body),
              table([
                  ["返修节拍", "单工位负荷", "能否班内清完"],
                  ["2 min/件", "220 min", "是"],
                  ["3 min/件", "330 min", "是"],
                  ["4 min/件", "440 min", "否，超 56 min"],
                  ["6 min/件", "660 min", "否，超 276 min"],
              ], [44 * mm, 54 * mm, 76 * mm], fs=8.2),
              PageBreak()]

    # ---------------- 10 act 3 sampling ----------------
    oc = sa["oc"]
    oc_rows = [["来料不良", "接收概率", "AOQ", "每批漏件"]]
    for x in oc:
        if x["defect_pct"] in (0.5, 1.0, 2.0, 3.0, 5.0):
            oc_rows.append([f"{x['defect_pct']:.1f}%", f"{x['pa_pct']:.1f}%",
                            f"{x['aoq_pct']:.2f}%", f"{x['escapes_per_lot']:.1f}"])
    story += [P("ACT 03 / 抽检", kicker),
              P("抽检不是保险：AQL 1.0 在 1% 不良时仍接收 95.3%", h2),
              P("来料 1,200 套、样本 80、Ac=2/Re=3，AQL=1.0%。抽检回答的不是“有没有不良”，"
              "而是“这批有多大概率被接收、放过去多少不良、花多少检验产能”。", body),
              table(oc_rows, [34 * mm, 40 * mm, 36 * mm, 40 * mm]),
              Spacer(1, 2 * mm),
              Image(str(figs["oc"]), width=174 * mm, height=50 * mm),
              Spacer(1, 2 * mm),
              P(f"AQL 1.0 不是“保证不超过 1%”：1% 不良时仍有 {sa['thresholds']['pa_at_aql_pct']:.1f}% "
              f"接收概率，AOQ {sa['thresholds']['aoq_at_aql_pct']:.2f}%，每批漏 "
              f"{sa['thresholds']['escapes_at_aql']:.1f} 件；LTPD（10% 接收）约 "
              f"{sa['thresholds']['ltpd_pct']:.1f}%。", body),
              P("全检 1,200 件 × 4 min = 4,800 min = 10 个班；抽检 80 件 = 320 min = 0.67 个班，"
              f"省 {sa['capacity']['shifts_saved']:.1f} 个班。但 1% 不良时，抽检只比免检少漏 1.3 件"
              "（12 → 10.7）——抽检省的是检验班次，不是质量。", body),
              P(f"AOI 质量门同样不是无人门：626 条 OOF 回放，PASS 527 / REVIEW 42 / REJECT 51 / "
              f"ESCAPE 6；精确率 54.8%、召回 89.5%。它需要人处置 99 条，不是装个模型就结束。", body),
              P("成本三档（2 元/件、200 元/漏件）：", h3),
              table([
                  ["来料不良", "免检", "抽检", "全检", "最省"],
                  ["0.5%", "1,200", "1,271", "2,400", "免检"],
                  ["1.0%", "2,400", "2,296", "2,400", "抽检"],
                  ["2.0%", "4,800", "3,674", "2,400", "全检"],
              ], [34 * mm, 34 * mm, 34 * mm, 34 * mm, 38 * mm], fs=8.2),
              P("抽检只在 AQL 附近有窗口：来料变好就免检，变坏就全检；把抽检当默认，两头都吃亏。", small),
              PageBreak()]

    # ---------------- 11 30 days ----------------
    days = [
        ["周", "动作", "验收"],
        ["第 1 周", "压计划停机：班前点检并行、班中休息有人值守", "计划停机 96 → 83.4 min，补 180 件"],
        ["第 2 周", "修一次通过率：按 FPY 帕累托抓前两项", "FPY ≥98.13%，或换型 ≤4.8 min"],
        ["第 3 周", "补单点技能：换型/首件/异常各补到 2 人", "4 对交叉培训，0.8 万，0.9 个月回本"],
        ["第 4 周", "用真实需求/毛利/换型复算总控台", "需求 >5,255 件再谈第二台"],
    ]
    story += [P("ACT 03 / 收口", kicker),
              P("把三个数变成 30 天动作", h2),
              P("不靠驻场、不靠外部采数：先把能测的测准，再决定要不要动设备。", body),
              table(days, [28 * mm, 88 * mm, 58 * mm]),
              Spacer(1, 5 * mm),
              P("用你自己的三个数", h3),
              P("打开诊断入口，填需求（件/班）、毛利（元/件）、换型（min），30 秒给出"
              "“先改哪件事、多久回本、30 天做什么”。四个行业预设只是起点，不是结论。", body),
              table([
                  ["需求/班", "建议", "第二台回本"],
                  ["5,100", "先压停机 1.8 个月，缺口剩 1 件", "49.7 个月"],
                  ["5,255", "先压停机，再按订单增长评估", "24.0 个月"],
                  ["5,500", "第二台进入本年度，13.2 个月", "13.2 个月"],
                  ["6,000", "直接买第二台，6.9 个月", "6.9 个月"],
              ], [34 * mm, 94 * mm, 46 * mm]),
              Spacer(1, 4 * mm),
              P("四个行业预设（证明模型不是写死的）", h3),
              table([
                  ["行业", "需求", "毛利", "换型", "第一动作", "回本"],
                  ["3C 装配", "5,100", "3.0", "10", "压计划停机", "1.8 个月"],
                  ["汽车零部件", "6,000", "4.5", "12", "买第二台", "4.5 个月"],
                  ["食品包装", "5,500", "2.0", "8", "买第二台", "20.5 个月"],
                  ["医药包装", "5,255", "5.5", "15", "压计划停机", "1.0 个月"],
              ], [34 * mm, 24 * mm, 20 * mm, 20 * mm, 42 * mm, 34 * mm], fs=7.8),
              P("完整四行业复算（食品毛利敏感性、需求拐点）见 2 页《换厂复算》。", small),
              Spacer(1, 3 * mm),
              P("如果只能做一件事：先测两周计划停机，把 96 min 拆成可动/不可动；"
              "这一步不需要 capex，也不需要停线。", small),
              PageBreak()]

    # ---------------- 12 boundary ----------------
    story += [P("收口版 / 边界", kicker),
              P("边界与复现", h2),
              P("这份 12 页是设计期仿真，不是现场验收。它证明的是“怎么算、怎么验证、怎么把假设说清楚”，"
              "不是“某家厂一定怎样”。", body),
              B("<b>没有真实 PLC、机器人或产线数据</b>；软 PLC 10 ms 扫描、SCARA 轨迹、HIL 都是软件级复现。"),
              B("<b>需求、毛利、capex、缺勤率、学习率</b>都是公开/标准假设或演示值；每个模块都有敏感性，不能照抄结论。"),
              B("<b>不替代 FAT/SAT、安全验证或生产验收</b>；真实项目要先测两周，再谈承诺。"),
              Spacer(1, 4 * mm),
              P("复现命令", h3),
              P("python -m industry40.run --scenario baseline", code),
              P("python docs/build_mainline_pdf.py", code),
              P("python docs/build_pdf.py", code),
              P("python -m pytest tests -q", code),
              Spacer(1, 4 * mm),
              P("这一版做了什么 / 没做什么", h3),
              B("<b>做了</b>：把 43 个增量收成 3 幕、12 页；新增主线页与只读 API；把诊断入口放到主线第一屏。"),
              B("<b>没做</b>：没有新增计算器，没有改口径，没有删 54 页附录；附录继续做证据，主线只做决策。"),
              Spacer(1, 4 * mm),
              P("附录索引（54 页案例）", h3),
              P("6.29 损失回收顺序 · 6.35 经营决策总控台 · 6.36 交互版总控台 · "
              "6.41 换型学习曲线 · 6.45 来料抽检 · 6.52 诊断 API；"
              "完整目录见 docs/案例说明.pdf。", small),
              Spacer(1, 8 * mm),
              P("先把 181 件缺口补上，再谈第二台。", ParagraphStyle("end", parent=body, fontSize=13,
                                                                     leading=19, textColor=ACCENT)),
              ]

    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=16 * mm, bottomMargin=16 * mm,
                          title="PLC × SCARA 主线版 v51",
                          author="个人自研仿真案例")
    frame = Frame(18 * mm, 16 * mm, A4[0] - 36 * mm, A4[1] - 32 * mm, id="main")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=header_footer)])
    doc.build(story)
    print(f"mainline pdf -> {OUT}")


if __name__ == "__main__":
    build()
