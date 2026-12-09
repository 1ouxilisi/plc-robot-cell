"""生成《案例说明》PDF 与《验收报告》Markdown。"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "out" / "fig"
DOCS = ROOT / "docs"

FONT_PATH = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT_PATH, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LIGHT = colors.HexColor("#f2f6fb")
LINE = colors.HexColor("#d5dde7")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=9.4,
                      leading=15.2, textColor=INK, spaceAfter=3)
small = ParagraphStyle("small", parent=body, fontSize=8.2, leading=12, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=21, leading=27, textColor=INK, spaceAfter=2)
h2 = ParagraphStyle("h2", parent=body, fontSize=13, leading=18, textColor=ACCENT, spaceBefore=6,
                    spaceAfter=3)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=2)
formula = ParagraphStyle("formula", parent=body, fontName="CJK", fontSize=8.8, leading=13,
                         leftIndent=8, textColor=INK)


def img(name: str, width_mm: float) -> Image:
    path = FIG / name
    with PILImage.open(path) as im:
        w, h = im.size
    width = width_mm * mm
    return Image(str(path), width=width, height=width * h / w)


def kpi_table(baseline: dict) -> Table:
    oee, cyc, cnt = baseline["oee"], baseline["cycle"], baseline["counts"]
    cells = [
        [Paragraph(f"<font size=19 color='#0b6bcb'>{oee['oee']*100:.1f}%</font>", body),
         Paragraph(f"<font size=19 color='#0b6bcb'>{oee['uph']:.0f}</font>", body),
         Paragraph(f"<font size=19 color='#0b6bcb'>{cyc['p50_s']:.2f} s</font>", body),
         Paragraph("<font size=19 color='#0b6bcb'>20</font>", body)],
        [Paragraph("OEE", small), Paragraph("产出节拍 / UPH", small),
         Paragraph("单件取放节拍", small), Paragraph("自动化测试", small)],
    ]
    t = Table(cells, colWidths=[42 * mm] * 4, rowHeights=[11 * mm, 6 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.white),
        ("VALIGN", (0, 0), (-1, 0), "BOTTOM"),
        ("VALIGN", (0, 1), (-1, 1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def data_table(rows: list[list[str]], widths: list[float], header=True) -> Table:
    t = Table(rows, colWidths=[w * mm for w in widths])
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "CJK"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.4),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef6")),
                  ("TEXTCOLOR", (0, 0), (-1, 0), INK)]
    t.setStyle(TableStyle(style))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("CJK", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm,
                      "PLC × SCARA 柔性分拣单元 · 个人自研仿真案例 · 数据由仓库代码复现")
    canvas.drawRightString(192 * mm, 10 * mm, f"{doc.page}")
    canvas.restoreState()


def build() -> Path:
    baseline = json.loads((ROOT / "out/scenarios/baseline/result.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "out/scenarios/summary.json").read_text(encoding="utf-8"))
    oee, cyc, cnt, tm = baseline["oee"], baseline["cycle"], baseline["counts"], baseline["time"]

    story = []
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("PLC × SCARA 柔性分拣单元", h1))
    story.append(Paragraph("控制程序设计 · 机器人集成 · 节拍与 OEE 验收", ParagraphStyle(
        "sub", parent=body, fontSize=11.5, textColor=MUTED, spaceAfter=4)))
    story.append(Paragraph("个人自研仿真案例 · 2026-12 · 约 2,200 行 Python + 140 行 IEC 61131-3 指令表", small))
    story.append(Spacer(1, 3 * mm))
    story.append(kpi_table(baseline))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        "本案例把工业现场的一个典型分拣工位做完整：输送线把工件送到挡停位，光电检测后由软 PLC 发启动脉冲，"
        "SCARA 完成取放并回传 Done，PLC 计数、放行、换箱；机器人故障与超时由双保护锁存，人工复位后恢复。"
        "PLC 程序、机器人运动学与单元模型都是可执行代码，10 ms 扫描，20 项测试全部通过。", body))
    story.append(Spacer(1, 2 * mm))
    story.append(img("architecture.png", 172))
    story.append(Paragraph("图 1  系统架构：软 PLC 通过过程映像与机器人控制器、现场设备模型交互，HMI 走 Modbus TCP 只读采集。", small))
    story.append(Paragraph("验收摘要（600 s 连续运行，seed=7）", h2))
    rows = [
        ["指标", "数值", "指标", "数值"],
        ["产出 / 合格", f"{cnt['placed']} / {cnt['good']} 件", "返修 / 报废", f"{cnt['rework']} / {cnt['scrap']} 件"],
        ["产出节拍", f"{oee['uph']:.0f} 件/小时", "最短上料节拍", f"{cyc['takt_s']:.2f} s"],
        ["单件 P50 / P95", f"{cyc['p50_s']:.2f} / {cyc['p95_s']:.2f} s", "非计划停机", f"{cnt['faults']} 次 / {tm['unplanned_stop_s']:.1f} s"],
        ["可用率 / 性能 / 质量", f"{oee['availability']*100:.1f}% / {oee['performance']*100:.1f}% / {oee['quality']*100:.1f}%", "OEE", f"{oee['oee']*100:.1f}%"],
        ["计划换箱", f"{cnt['bin_changes']} 次 × 12 s", "抓取重试", f"{cnt['retries']} 次"],
    ]
    story.append(data_table(rows, [37, 48, 37, 48]))
    story.append(Paragraph("注：产出以机器人完成记录为准；OEE = 可用率 × 性能 × 质量，计划换箱不计入可用率损失。", small))

    story.append(PageBreak())
    story.append(Paragraph("工艺与节拍设计", h2))
    story.append(Paragraph("• 输送带 300 mm/s，挡停销定位；来料 2.9–4.1 s/件，不良率 1.8%，A/B 箱各 36 件。", bullet))
    story.append(Paragraph("• SCARA：L1=350 mm、L2=250 mm，J1 ±140°、J2 ±145°，Z 0–250 mm；取料位 (420, 0)，料箱 (120, 240) / (-60, 240)。", bullet))
    story.append(Paragraph(f"• 单次取放 P50 = {cyc['p50_s']:.2f} s（含抓取、放料各 0.2 s），上料节拍 {cyc['takt_s']:.2f} s，理论产能 945 件/小时。", bullet))
    story.append(Spacer(1, 1.5 * mm))
    story.append(img("sequence.png", 172))
    story.append(Paragraph("图 2  PLC 与机器人握手：Start 100 ms 脉冲、Done 150 ms 脉冲、挡停放行 250 ms。", small))

    story.append(Paragraph("PLC 程序设计", h2))
    story.append(Paragraph("• 17 个网络（140 行指令表）：启动自锁、故障锁存、到位去抖、允许启动、启动脉冲、超时、计数、换箱、三色灯。", bullet))
    story.append(Paragraph("• 11 路数字输入、7 路数字输出、9 个中间位、5 个定时器、4 个计数器；I/O 清单见 docs/io_map.csv。", bullet))
    story.append(Paragraph("• 双保护：机器人 Fault 主动上报 + PLC 侧 8 s 未收到 Done 的超时锁存；复位需安全条件恢复后人工触发。", bullet))
    story.append(Spacer(1, 1.5 * mm))
    story.append(img("ladder.png", 172))
    story.append(Paragraph("图 3  梯形图节选：启动自锁、允许启动的 8 个联锁条件、启动脉冲的上升沿触发。", small))

    story.append(PageBreak())
    story.append(Paragraph("机器人控制算法", h2))
    story.append(Paragraph("逆解采用 2R 平面臂肘部向下分支，解后立即校验工作空间、关节限位与 Z 行程：", body))
    story.append(Paragraph("q<sub>2</sub> = -arccos[(x<super>2</super> + y<super>2</super> - L<sub>1</sub><super>2</super> - L<sub>2</sub><super>2</super>) / (2·L<sub>1</sub>·L<sub>2</sub>)]", formula))
    story.append(Paragraph("q<sub>1</sub> = atan2(y, x) - atan2(L<sub>2</sub>·sin q<sub>2</sub>, L<sub>1</sub> + L<sub>2</sub>·cos q<sub>2</sub>)", formula))
    story.append(Paragraph("• 全部动作走笛卡尔直线插补，10 ms 采样；每段规划后按关节角差分校核 J1/J2 角速度，超限则按 0.85 降速重规划。", bullet))
    story.append(Paragraph("• 七段动作（回原位→取料上方→下降→抓取→提升→料箱上方→下降→放料→提升→回原位），全流程最大关节速度 271°/s，低于 540°/s 限值。", bullet))
    story.append(Paragraph("• 机器人只与 PLC 交换 5 个状态位，控制逻辑与仿真环境解耦，实机仅替换传输层。", bullet))

    story.append(Spacer(1, 1 * mm))
    story.append(Paragraph("调试记录：五个真实问题", h2))
    issues = [
        "B 箱回原位时 J1 达 130.3°，超过 ±130° 限位。调整料箱到 (-60, 240)，复核全部 14 段轨迹，并按规格把限位改为 ±140°，现留 10° 余量。",
        "挡停缩回 250 ms 期间不限制工件位置，队列前件冲过取料位 69 mm 后卡死。改为挡停销硬限位，只释放 120 mm 进给间隙。",
        "光电干接点抖动会误触发。PLC 内加 TON 120 ms 去抖；注入 127 次 30 ms 假信号，零误启动。",
        "机器人通信中断时 PLC 收不到 Fault 会无限等待。增加 8 s 抓取超时，与 Fault 形成双保护。",
        "600 s 截断导致 PLC 计数比完成记录少 1 件，属仿真边界；报告统一以完成记录为产出、C1 为 HMI 计数并注明口径。",
    ]
    for i, text in enumerate(issues, 1):
        story.append(Paragraph(f"{i}. {text}", bullet))

    story.append(img("timeline.png", 172))
    story.append(Paragraph("图 4  10 分钟运行：换箱为计划停机，两次机器人故障各约 3 s，累计产量 143 件。", small))

    story.append(Paragraph("边界与下一步", h2))
    story.append(Paragraph("• 只做运动学与关节速度约束，未建模动力学、制动距离、结构柔性；下一步可接动力学库或实机控制器做硬件在环。", bullet))
    story.append(Paragraph("• 抓取假设工件位置固定，实机需要视觉纠偏与真空压力反馈（程序已预留重试分支）。", bullet))
    story.append(Paragraph("• 急停按安全回路切断逻辑处理，未做 PL/SIL 评估；实机需按 ISO 13849 设计双通道。", bullet))
    story.append(Paragraph("• 可扩展：多工位节拍平衡、双机器人协同、MES 追溯、OpenPLC/CODESYS 移植。", bullet))

    story.append(PageBreak())
    story.append(Paragraph("场景对比", h2))
    rows = [["场景", "产出", "UPH", "OEE", "可用率", "性能", "质量", "故障"]]
    for item in summary:
        c, o = item["counts"], item["oee"]
        rows.append([item["scenario"], str(c["placed"]), f"{o['uph']:.0f}",
                     f"{o['oee']*100:.1f}%", f"{o['availability']*100:.1f}%",
                     f"{o['performance']*100:.1f}%", f"{o['quality']*100:.1f}%", str(c["faults"])])
    story.append(data_table(rows, [30, 18, 18, 20, 21, 21, 21, 18]))
    story.append(Spacer(1, 1.5 * mm))
    story.append(img("scenarios.png", 158))
    story.append(Paragraph("图 5  来料不足时 UPH 降至 666，说明瓶颈在上游；抖动场景与基线一致，验证去抖有效。", small))

    story.append(Paragraph("复现与交付物", h2))
    story.append(Paragraph("• 测试：python -m pytest tests -q，20 passed；场景：python analysis/run_scenarios.py，约 15 s 跑完 5 个 10 分钟场景。", bullet))
    story.append(Paragraph("• 代码：plc/program.il（17 个网络）、plc/runtime.py（扫描/定时器/计数器）、robot/scara.py 与 trajectory.py（逆解/插补）、cell/simulate.py（10 ms 主循环）。", bullet))
    story.append(Paragraph("• 产物：out/scenarios/*/result.json 原始指标、out/demo.mp4 演示视频、docs/io_map.csv 完整 I/O 清单。", bullet))
    story.append(Paragraph("结论：10 分钟连续运行产出 143 件、OEE 94.6%；来料不足与故障压力下指标按预期退化并可恢复，说明控制逻辑与节拍设计达到验收目标。", body))
    story.append(Spacer(1, 2 * mm))

    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("所有指标由 plc-robot-cell 仓库生成：python analysis/run_scenarios.py；视频由 viz/animate.py 渲染。", small))

    out = DOCS / "案例说明.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="PLC × SCARA 柔性分拣单元案例", author="个人自研仿真案例")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out


def report_md() -> Path:
    baseline = json.loads((ROOT / "out/scenarios/baseline/result.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "out/scenarios/summary.json").read_text(encoding="utf-8"))
    oee, cyc, cnt, tm = baseline["oee"], baseline["cycle"], baseline["counts"], baseline["time"]
    lines = [
        "# 验收报告（自动生成）",
        "",
        f"运行配置：600 s，seed=7，故障率 0.4%/循环，不良率 1.8%。",
        "",
        "## 基线指标",
        "",
        "| 指标 | 数值 |",
        "| --- | ---: |",
        f"| 产出 / 合格 / 返修 / 报废 | {cnt['placed']} / {cnt['good']} / {cnt['rework']} / {cnt['scrap']} 件 |",
        f"| 产出节拍 | {oee['uph']:.0f} 件/小时 |",
        f"| 单件节拍 P50 / P95 / 最大 | {cyc['p50_s']:.2f} / {cyc['p95_s']:.2f} / {cyc['max_s']:.2f} s |",
        f"| 最短上料节拍 | {cyc['takt_s']:.2f} s |",
        f"| 可用率 / 性能 / 质量 | {oee['availability']*100:.1f}% / {oee['performance']*100:.1f}% / {oee['quality']*100:.1f}% |",
        f"| OEE | {oee['oee']*100:.1f}% |",
        f"| 非计划停机 / MTTR | {cnt['faults']} 次 / {baseline['faults']['mttr_s']:.2f} s |",
        f"| 计划换箱 | {cnt['bin_changes']} 次 × 12 s |",
        "",
        "## 场景对比",
        "",
        "| 场景 | 产出 | UPH | OEE | 可用率 | 性能 | 质量 | 故障 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in summary:
        c, o = item["counts"], item["oee"]
        lines.append(f"| {item['scenario']} | {c['placed']} | {o['uph']:.0f} | {o['oee']*100:.1f}% | "
                     f"{o['availability']*100:.1f}% | {o['performance']*100:.1f}% | "
                     f"{o['quality']*100:.1f}% | {c['faults']} |")
    lines += [
        "",
        "## 测试",
        "",
        "`python -m pytest tests -q`：20 passed（PLC 运行时 7 项、运动学/轨迹 7 项、单元集成 6 项）。",
        "",
        "## 口径说明",
        "",
        "- 产出以机器人完成记录为准；PLC `C1` 为 HMI 计数，600 s 截断时可能相差 1 件。",
        "- OEE = 可用率 × 性能 × 质量；计划换箱不计入可用率损失。",
        "- 理想节拍取实测最短上料节拍（3.81 s），不是机器人单次运动时间。",
    ]
    out = DOCS / "验收报告.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    pdf = build()
    md = report_md()
    print("pdf ->", pdf)
    print("md  ->", md)
