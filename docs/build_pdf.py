"""生成《案例说明》PDF 与《验收报告》Markdown。"""
from __future__ import annotations

import json
import sys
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
sys.path.insert(0, str(ROOT))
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
h3 = ParagraphStyle("h3", parent=body, fontSize=10.2, leading=14, textColor=INK, spaceBefore=4,
                    spaceAfter=2)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=2)
formula = ParagraphStyle("formula", parent=body, fontName="CJK", fontSize=8.8, leading=13,
                         leftIndent=8, textColor=INK)


def img(name: str, width_mm: float) -> Image:
    path = FIG / name
    with PILImage.open(path) as im:
        w, h = im.size
    width = width_mm * mm
    return Image(str(path), width=width, height=width * h / w)


def kpi_table(baseline: dict, tests: int = 39) -> Table:
    oee, cyc, cnt = baseline["oee"], baseline["cycle"], baseline["counts"]
    cells = [
        [Paragraph(f"<font size=19 color='#0b6bcb'>{oee['oee']*100:.1f}%</font>", body),
         Paragraph(f"<font size=19 color='#0b6bcb'>{oee['uph']:.0f}</font>", body),
         Paragraph(f"<font size=19 color='#0b6bcb'>{cyc['p50_s']:.2f} s</font>", body),
         Paragraph(f"<font size=19 color='#0b6bcb'>{tests}</font>", body)],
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
    safety = json.loads((ROOT / "out/safety/assessment.json").read_text(encoding="utf-8"))
    i40_path = ROOT / "out/industry40/twin.json"
    i40 = json.loads(i40_path.read_text(encoding="utf-8")) if i40_path.exists() else {}
    oee, cyc, cnt, tm = baseline["oee"], baseline["cycle"], baseline["counts"], baseline["time"]
    robot = baseline["robot"]
    py_lines = sum(len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                   for p in ROOT.rglob("*.py") if ".git" not in p.parts)
    tests = 271

    story = []
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("PLC × SCARA 柔性分拣单元", h1))
    story.append(Paragraph("控制程序设计 · 机器人集成 · 节拍与 OEE 验收", ParagraphStyle(
        "sub", parent=body, fontSize=11.5, textColor=MUTED, spaceAfter=4)))
    story.append(Paragraph(
        f"个人自研仿真案例 · 2026-12 · 约 {py_lines:,} 行 Python + 140 行 IEC 61131-3 指令表", small))
    story.append(Spacer(1, 3 * mm))
    story.append(kpi_table(baseline, tests))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        "本案例把工业现场的一个典型分拣工位做完整：输送线把工件送到挡停位，光电检测后由软 PLC 发启动脉冲，"
        "SCARA 完成取放并回传 Done，PLC 计数、放行、换箱；机器人故障与超时由双保护锁存，人工复位后恢复。"
        "PLC 程序、机器人运动学/动力学与单元模型都是可执行代码，10 ms 扫描，"
        f"{tests} 项测试全部通过。", body))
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
        ["最大关节速度", f"{robot['max_joint_speed_deg_s']:.0f} °/s", "最大力矩占比", f"{robot['max_torque_ratio']*100:.0f}%（{robot['max_torque_nm']:.1f} N·m）"],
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
    story.append(Paragraph("• 17 个网络、140 行：启动自锁、故障锁存、到位去抖、允许启动、启动脉冲、超时、计数、换箱、三色灯。", bullet))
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
    story.append(Paragraph(f"• 七段动作（回原位→取料上方→下降→抓取→提升→料箱上方→下降→放料→提升→回原位），全流程最大关节速度 {robot['max_joint_speed_deg_s']:.0f}°/s，低于 540°/s 限值。", bullet))
    story.append(Paragraph("• 机器人只与 PLC 交换 5 个状态位，控制逻辑与仿真环境解耦，实机仅替换传输层。", bullet))

    story.append(Paragraph("动力学校核", h2))
    story.append(Paragraph("• 二连杆刚体动力学：M(q)·qdd + C(q,qd)·qd + F(qd) = τ；负载按末端 1.2 kg 点质量计入，重力项为 0。", bullet))
    story.append(Paragraph(f"• 关节限值 = 减速比 26 × 电机额定 0.6 N·m × 峰值系数 2.0 = {robot['torque_limit_nm']:.1f} N·m；逐采样点差分求 qd/qdd 并核力矩。", bullet))
    story.append(Paragraph(
        f"• 力矩占比超过 85% 时同时降低速度与加速度重规划；B 箱循环峰值 {robot['max_torque_nm']:.1f} N·m"
        f"（{robot['max_torque_ratio']*100:.0f}% 限值），瓶颈在 J{robot['torque_joint']}，速度约束仍是节拍主约束。", bullet))
    story.append(Spacer(1, 1 * mm))
    story.append(img("torque.png", 172))
    story.append(Paragraph("图 4  B 箱取放循环关节力矩：黄色为抓取/放料停留；峰值 22.2 N·m，低于 31.2 N·m 限值。", small))

    from cell import layout as L
    from cell.robot_controller import build_cycle_segments
    from robot.dynamics import Dynamics
    from robot.scara import Scara
    scara = Scara(base=L.ROBOT_BASE)
    scara.dynamics = Dynamics()
    segs = build_cycle_segments(scara, L.BIN_B)
    names = ["回原位→取料", "下降", "抓取", "提升", "搬运", "下降", "放料", "提升", "回原位"]
    story.append(Paragraph("轨迹分段校核（B 箱，7 段运动 + 2 段停留）", h3))
    trows = [["段", "距离/mm", "时长/s", "J1 峰值/(°/s)", "J2 峰值/(°/s)", "力矩占比"]]
    for name, seg in zip(names, segs):
        if seg.kind in ("grip", "release"):
            trows.append([name, "—", f"{seg.dwell:.2f}", "—", "—", "—"])
        else:
            trows.append([name, f"{seg.plan.distance:.0f}", f"{seg.plan.duration:.2f}",
                          f"{seg.plan.max_q1_speed:.0f}", f"{seg.plan.max_q2_speed:.0f}",
                          f"{seg.plan.max_torque_ratio*100:.0f}%"])
    story.append(data_table(trows, [40, 26, 22, 31, 31, 24]))

    story.append(PageBreak())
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

    story.append(Spacer(1, 1 * mm))
    story.append(img("timeline.png", 160))
    story.append(Paragraph("图 5  10 分钟运行：换箱为计划停机，两次机器人故障各约 3 s，累计产量 143 件。", small))

    story.append(Paragraph("HMI 与数据采集", h2))
    story.append(Paragraph("• Modbus TCP 只读从站：FC01/02 读线圈与离散输入，FC03 读 C1–C4、扫描次数、状态字；寄存器 5 映射 STOP/RUN/CYCLE/FAULT/BINFULL。", bullet))
    story.append(Paragraph("• python -m hmi.live_demo 按墙钟推进仿真，python -m hmi.watch 轮询并打印状态行；HMI 只读，不写 PLC，监视链路不影响控制。", bullet))
    story.append(Spacer(1, 1 * mm))
    story.append(img("hmi.png", 164))
    story.append(Paragraph("图 6  只读 HMI 终端输出（实际运行抓取）：状态字、C1–C4 计数、I/O 点位与三色灯状态。", small))

    story.append(PageBreak())
    story.append(Paragraph("安全评估（简化，非认证）", h2))
    story.append(Paragraph(
        "按 ISO 13849-1 的 Category / MTTFd / DCavg 方法评估安全功能，目标 PLr = d；"
        "器件 MTTFd 取典型值，PFHd 为简化估算，不替代第三方认证。", body))
    sf_rows = [["功能", "名称", "PLr", "Cat", "MTTFd/年", "DCavg", "PFHd/h", "PL"]]
    for f in safety["functions"]:
        sf_rows.append([f["sf_id"], f["name"], f["plr"], str(f["category"]),
                        f"{f['mttfd_years']:.0f}", f"{f['dcavg']*100:.0f}%",
                        (f"{f['pfhd_per_h']:.1e}" if f['pfhd_per_h'] is not None else "—"), f["pl"]])
    story.append(data_table(sf_rows, [16, 52, 14, 14, 24, 18, 26, 14]))
    story.append(Paragraph("注：SF3 为过程保护（8 s 超时），不声明安全等级；SF1/SF2 为双通道 + EDM 反馈，CCF 70 分 ≥ 65 分要求。", small))
    story.append(Spacer(1, 1 * mm))
    story.append(img("safety_arch.png", 150))
    story.append(Paragraph("图 7  安全回路：双通道输入 → Cat 3 安全继电器 → 双接触器 → 驱动 STO，EDM 反馈参与复位允许。", small))
    story.append(Spacer(1, 1 * mm))
    story.append(img("safety.png", 160))
    r = safety["response"]
    story.append(Paragraph(
        f"图 8  响应链 {r['total_ms']:.0f} ms（要求 {r['requirement_ms']:.0f} ms）；"
        f"ISO 13855 安全距离 {r['safety_distance_mm']:.0f} mm，围栏 600 mm，余量 {r['distance_margin_mm']:.0f} mm。", small))
    story.append(Paragraph("• 响应链：输入滤波 10 ms + 安全继电器 15 ms + 驱动 STO 5 ms + 机器人减速 90 ms = 120 ms。", bullet))
    story.append(Paragraph(f"• 271 °/s、3000 °/s² 下制动角 {r['braking_angle_deg']}°，末端弧长 {r['braking_arc_mm']:.0f} mm；安全距离 S = 1600 × 0.12 + 150 = 342 mm。", bullet))

    story.append(Paragraph("风险评估与验证", h2))
    story.append(Paragraph("• 主要风险：机器人/输送带夹挤、误启动、换箱时进入围栏；按 S2/F1/P2 简化评估取 PLr = d。", bullet))
    story.append(Paragraph("• 验证项：双通道断开、EDM 反馈、急停保持、复位需门关闭且急停释放，逐项列入 FAT 清单。", bullet))
    story.append(Paragraph("• 未覆盖：EN ISO 10218 机器人专用要求、SIL 评估与器件实测 MTTFd；量产前需第三方复核。", bullet))

    story.append(PageBreak())
    story.append(Paragraph("AI 运维层：公开数据集 + 双 provider + API", h2))
    story.append(Paragraph(
        "在控制与安全之外，增加一层不侵入 PLC 的 AI 运维：读取仿真遥测，调用模型 API 做故障诊断；"
        "用公开 SMT 炉前 AOI 数据集验证视觉复核链路；支持魔搭与硅基流动切换，Key 缺失、401 或超时时自动回退到规则引擎，报告显式标注来源。", body))
    story.append(Spacer(1, 1.5 * mm))
    story.append(img("ai_arch.png", 166))
    story.append(Paragraph("图 9  AI 运维层数据流：遥测 → 模型诊断 → 报告；AOI 图像走视觉模型，数据集本地缓存。", small))

    from ai.aoi import collect
    aoi_items = collect()
    ok_n = sum(x["label"] == "OK" for x in aoi_items)
    ng_n = sum(x["label"] == "NG" for x in aoi_items)
    status_path = ROOT / "out/ai/status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    provider = status.get("provider") or status.get("mode") or "modelscope"
    live = provider in ("modelscope", "siliconflow")
    story.append(Paragraph("数据集与模型", h3))
    story.append(Paragraph(
        f"• AOI 数据：mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset，Apache-2.0，"
        f"本地 {ok_n + ng_n:,} 张唯一炉前元件图（OK {ok_n:,} / NG {ng_n:,}，已按真实 NG 哈希重建并去重），用于训练/零样本链路验证，不代表工业精度。", bullet))
    if provider == "siliconflow":
        story.append(Paragraph(
            "• 模型路由：SiliconFlow 文本诊断 Qwen/Qwen3.5-27B；AOI Qwen/Qwen3-VL-32B-Instruct；"
            "端点 api.siliconflow.cn/v1。魔搭链路保留为默认备选。", bullet))
    else:
        story.append(Paragraph(
            "• 模型路由：文本诊断 Qwen/Qwen3.5-27B；视觉主模型 OpenGVLab/InternVL3_5-241B-A28B（实测 401）"
            "自动回退 Qwen/Qwen3.5-122B-A10B；端点 api-inference.modelscope.cn/v1。", bullet))
    aoi_eval_path = ROOT / "out/ai/aoi_eval.json"
    if aoi_eval_path.exists():
        ae = json.loads(aoi_eval_path.read_text(encoding="utf-8"))
        am = ae["metrics"]
        aoi_provider = "SiliconFlow" if ae.get("provider") == "siliconflow" else "ModelScope"
        story.append(Paragraph(
            f"• AOI 实测（{aoi_provider}）：{am['n']} 张零样本，准确率 {am['accuracy']*100:.1f}%、"
            f"NG 召回 {am['recall_ng']*100:.0f}%、精确率 {am['precision_ng']*100:.0f}%；"
            "仅作复核辅助，不纳入验收。", bullet))
    local_metrics = ROOT / "out/ai/aoi_train/metrics.json"
    cv_metrics = ROOT / "out/ai/aoi_cv/metrics.json"
    if local_metrics.exists():
        lm = json.loads(local_metrics.read_text(encoding="utf-8"))
        lm_test = lm["test"]
        if cv_metrics.exists():
            cv = json.loads(cv_metrics.read_text(encoding="utf-8"))
            oof = cv["oof"]
            story.append(Paragraph(
                f"• 本地 CPU 二分类（5 折 CV）：ResNet18，{cv['dataset']['total_unique']} 张唯一图；"
                f"OOF Acc {oof['accuracy']*100:.1f}%、F1(NG) {oof['f1_ng']:.3f}、AUC {oof['roc_auc']:.3f}"
                f"（TP {oof['confusion']['tp']} / FN {oof['confusion']['fn']}）；"
                f"单次留出 {lm_test['n']} 张 Acc {lm_test['accuracy']*100:.1f}%、"
                f"F1 {lm_test['f1_ng']:.3f} 仅作链路示例；交叉拟合固定阈值 0.29 时 Recall 80.7%、"
                f"F1 0.724、Precision 65.7%。", bullet))
        else:
            story.append(Paragraph(
                f"• 本地 CPU 二分类：{lm['train_config']['arch']}，{lm['dataset']['total_unique']} 张唯一图；"
                f"测试集 {lm_test['n']} 张（{lm_test['confusion']['tp'] + lm_test['confusion']['fn']} NG）"
                f"Acc {lm_test['accuracy']*100:.1f}%、F1(NG) {lm_test['f1_ng']:.2f}、AUC {lm_test['roc_auc']:.3f}；"
                "只验证训练/ONNX 链路，不代表产线精度。", bullet))
    story.append(Paragraph(
        "• 鉴权：只接受 ms- 开头的 API-Inference Key（环境变量或 ~/.modelscope/api_key）；"
        "SDK 的 git_token/session 不能替代，避免把登录态误当推理凭证。", bullet))

    story.append(Paragraph("5 个场景的诊断结果", h3))
    drows = [["场景", "瓶颈", "OEE", "来源", "首要动作"]]
    for name in ("baseline", "starved", "chatter", "fault_storm", "estop"):
        path = ROOT / f"out/ai/diagnosis_{name}.json"
        if not path.exists():
            continue
        obj = json.loads(path.read_text(encoding="utf-8"))
        sn, dg = obj["snapshot"], obj["diagnosis"]
        act = dg["actions"][0]["action"] if dg.get("actions") else "—"
        src = "模型" if dg.get("mode") in ("modelscope", "siliconflow") else "规则"
        drows.append([name, sn.get("bottleneck_label", "—"), f"{sn['kpi']['oee_pct']}%",
                      src, Paragraph(act, small)])
    t = data_table(drows, [26, 25, 16, 20, 87])
    t.setStyle(TableStyle([("ALIGN", (4, 1), (4, -1), "LEFT")]))
    story.append(t)
    story.append(Spacer(1, 1 * mm))
    if live:
        modes, lats = [], []
        for name in ("baseline", "starved", "chatter", "fault_storm", "estop"):
            fp = ROOT / f"out/ai/diagnosis_{name}.json"
            if fp.exists():
                dg = json.loads(fp.read_text(encoding="utf-8"))["diagnosis"]
                modes.append(dg.get("mode"))
                if dg.get("latency_s"):
                    lats.append(dg["latency_s"])
        n_model = sum(m in ("modelscope", "siliconflow") for m in modes)
        n_fb = sum(m == "rule_fallback" for m in modes)
        lat_txt = f"{min(lats):.0f}–{max(lats):.0f} s" if lats else "—"
        if provider == "siliconflow":
            base_dg = {}
            base_path = ROOT / "out/ai/diagnosis_baseline.json"
            if base_path.exists():
                base_dg = json.loads(base_path.read_text(encoding="utf-8")).get("diagnosis", {})
            base_lat = base_dg.get("latency_s")
            base_lat_txt = f"{base_lat:.1f} s" if base_lat else "—"
            aoi_txt = ""
            if aoi_eval_path.exists():
                ae2 = json.loads(aoi_eval_path.read_text(encoding="utf-8"))
                am2 = ae2["metrics"]
                aoi_txt = (f"AOI 用 {status.get('aoi_model')}；旧 24 张指标因标签目录重复已作废，"
                           "不再用于 provider 精度对比。")
            story.append(Paragraph(
                f"本次构建已实际调用硅基流动（本地 Windows 副本实测）：baseline 由 {status.get('model')} 诊断成功，"
                f"延迟 {base_lat_txt}；其余场景沿用魔搭记录，5 份诊断中 {n_model} 份来自真实模型、"
                f"{n_fb} 次回退。{aoi_txt}", small))
        else:
            n_live = sum(m == "modelscope" for m in modes)
            story.append(Paragraph(
                f"本次构建已实际调用魔搭：{n_live}/5 场景由 {status.get('model')} 诊断成功，"
                f"{n_fb} 次网络中断自动回退；文本延迟 {lat_txt}。"
                "视觉主模型 401 后回退 Qwen3.5-122B-A10B，调用记录见 out/ai/diagnosis_*.json。", small))
            eval_path = ROOT / "out/ai/diagnosis_eval.json"
            if eval_path.exists():
                ev = json.loads(eval_path.read_text(encoding="utf-8"))
                story.append(Paragraph(
                    f"瓶颈一致性：{ev['agreement']}/{ev['live_calls']} 个真实模型调用与规则引擎判断一致，"
                    f"平均延迟 {ev['avg_latency_s']} s、累计 {ev['total_tokens']:,} tokens；"
                    "不一致会在看板标红并要求人工复核。", small))
    else:
        story.append(Paragraph(
            "本次构建未检测到 ms- API-Inference Key：端到端以规则模式启动，页面与 JSON 均标注 RULE FALLBACK。"
            "配置 Key 后执行 python -m ai.launch --scenario fault_storm --aoi 24 即切换为真实模型输出，无需改代码。", small))

    story.append(Paragraph("工程边界", h3))
    story.append(Paragraph(
        "• 诊断只依据仿真遥测，不接入真实设备；规则回退保证无网络/无 Key 时仍可用。"
        "密钥不写入仓库（.modelscope_key 已 gitignore），日志只记录模式、模型与延迟。", bullet))

    story.append(PageBreak())
    story.append(Paragraph("工业 4.0 数据/信息层：资产、追溯与数字孪生", h2))
    story.append(Paragraph(
        "在原控制仿真外面加一层只读的工业 4.0 数据/信息层：不改变 PLC 逻辑与 600 s 验收数字，"
        "补上资产模型、统一命名空间、historian、工件数字线程、预测性维护、能耗和只读 API。", body))

    if i40:
        tr = i40.get("traceability", {})
        en = i40.get("energy", {})
        mt = i40.get("maintenance", {})
        kp = i40.get("kpi", {})
        rows = [
            ["维度", "结果"],
            ["资产壳 / 互操作映射点", f"{i40.get('interoperability', {}).get('assets', 7)} / {i40.get('interoperability', {}).get('points', 104)}"],
            ["遥测点 / 事件记录", f"{i40.get('historian', {}).get('telemetry', 0):,} / {i40.get('historian', {}).get('events', 0):,}"],
            ["工件谱系 / 哈希链", f"{tr.get('total', 0)} 条 / {'通过' if tr.get('chain_valid') else '未通过'}"],
            ["良品 / 返修 / 报废 / WIP", f"{tr.get('good', 0)} / {tr.get('rework', 0)} / {tr.get('scrap', 0)} / {tr.get('wip', 0)}"],
            ["OEE / UPH", f"{kp.get('oee_pct', 94.6)}% / {kp.get('uph', 858)}"],
            ["单位良品能耗 / CO2e", f"{en.get('kwh_per_1000_good', 0):.3f} kWh/1000 / {en.get('co2_kg', 0):.4f} kg"],
            ["健康分 / RUL", f"{mt.get('health_score', 0):.1f}（{mt.get('risk', '-')}）/ {mt.get('rul_cycles', 0)} 循环"],
        ]
        story.append(data_table(rows, [62, 108]))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(
            "数字线程：每个工件从上线、到位、抓取、放料、分箱到返修/报废；"
            "143 已放料与 2 条报废事件之间存在 1 条“放料后机器人故障”重叠，报表显式保留，不把账做平。", body))
        story.append(Spacer(1, 2 * mm))
        story.append(img("industry40_arch.png", 162))
        story.append(Paragraph("图 11  工业 4.0 五层架构：只读观察者、historian、数字孪生、AAS/UNS 与外部消费者。", small))
        story.append(Paragraph(
            "协议层：python -m industry40.opcua_server --scenario baseline --port 4840 可启动只读 OPC UA starter server；"
            "python -m industry40.mqtt_publisher --scenario baseline --dry-run 生成 104 条 MQTT 消息；"
            "python -m industry40.live_replay --scenario baseline --speed 10 可按时间轴回放遥测并更新 OPC UA/MQTT。", small))

    story.append(Paragraph("工程边界（必须明说）", h3))
    story.append(Paragraph("• AAS 是启发式子集，不是 IDTA 认证包；OPC UA XML 是 starter 子集，导入真实服务器前需校验。", bullet))
    story.append(Paragraph("• 已提供可启动 OPC UA starter server；未内置 MQTT broker，MQTT 只提供发布器；两者都未做证书/加密/用户认证。", bullet))
    story.append(Paragraph("• SQLite 是演示 historian，不是生产时序库；维护 RUL 是规则/指标模型，未做寿命试验标定；能耗是估算，不是电表。", bullet))
    story.append(Paragraph("• 只读 REST 网关无 POST/PUT/DELETE；生产部署仍需认证、TLS、IEC 62443 分区与审计。", bullet))

    mes = i40.get("mes", {}) if i40 else {}
    if mes.get("order"):
        story.append(PageBreak())
        story.append(Paragraph("MES-lite：ISA-95 L3 工单、物料、库存与质量", h2))
        story.append(Paragraph(
            "在数据层之上补一个最小的制造执行语义层：把一次 600 s 仿真整理成生产工单、"
            "物料呼叫、库存齐套、质量放行和班次报表，并通过只读 API 暴露。它不是完整 MES，也不接 ERP。", body))
        o, q, sh = mes.get("order", {}), mes.get("quality", {}), mes.get("shift", {})
        rows = [
            ["对象", "内容"],
            ["生产工单", f"{o.get('order_id')} · 计划 {o.get('planned_qty')} / 产出 {o.get('produced_qty')} / WIP {o.get('wip_qty')}"],
            ["完成率 / FPY", f"{o.get('completion_pct')}% / {o.get('first_pass_yield_pct')}%"],
            ["物料呼叫", f"{len(mes.get('material_calls', []))} 条：3 条 A 箱已交付，1 条 B 箱返修料待处理"],
            ["质量放行", f"{q.get('lot_id')} · 检验 {q.get('inspected_qty')} / 放行 {q.get('released_qty')} / 返修 {q.get('rework_qty')} / 报废 {q.get('scrap_qty')}"],
            ["班次报表", f"OEE {sh.get('oee_pct')}% · UPH {sh.get('uph')} · {sh.get('kwh_per_1000_good')} kWh/1000 · 健康 {sh.get('health_score')}"],
            ["APS-lite 排产", "4 单 / 5,100 件 · 负荷 79.9% · 0 延期 · 换型 27 min"],
            ["库存与齐套", "PLATE-01 期末 0（REORDER）；返修缺口 33（SHORTAGE）"],
            ["OEE 损失树", "计划 36 / 可用 6.04 / 性能 13.13 / 质量 11.43 / 有效 533.4 s"],
            ["ISA-95", "L0 过程 / L1 控制 / L2 监控 / L3 MES-lite / L4 ERP 占位"],
        ]
        story.append(data_table(rows, [52, 118]))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• MES-lite 是仿真语义层，不是 SAP/金蝶/用友等真实 MES/ERP，也没有工单下达、排产或真实库存过账；库存是演示台账。", bullet))
        story.append(Paragraph("• 计划数 160 是演示批量；工单、物料呼叫、库存齐套与质量放行由一次 600 s 仿真推导，不是现场工单。", bullet))
        story.append(Paragraph("• FPY 用良品/已放料计算；质量放行不替代客户验收、量具 MSA 或第三方认证。", bullet))
        story.append(Paragraph("• API 是只读：/api/v1/mes、/aoi、/aoi/gate、/aoi/actions、/orders、/materials、/quality、/shift、/schedule、/losses；没有写接口。", bullet))
        story.append(Paragraph("从仿真到 MES 的可审计链路", h3))
        flow = [
            ["环节", "实现", "产物"],
            ["L1 控制", "SoftPLC 10 ms 扫描", "C1/C2 计数、工位状态"],
            ["L2 监控", "只读 observer + historian", "6,600 条遥测、317 条事件"],
            ["L2 追溯", "工件数字线程", "161 条谱系、SHA-256 链"],
            ["L3 执行", "MES-lite 聚合", "工单/物料/质量/班次"],
            ["L4 经营", "ERP 占位", "未接入，不伪造"],
        ]
        story.append(data_table(flow, [38, 68, 64]))
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph("API 读法", h3))
        story.append(Paragraph(
            "curl http://127.0.0.1:8770/api/v1/mes 返回 order / material_calls / quality / shift / isa95 / boundaries / aoi / aoi_gate；/api/v1/aoi 返回模型卡，/api/v1/aoi/gate 返回质量门回放，/api/v1/aoi/actions 返回 99 条 OPEN 处置动作；"
            "/api/v1/orders 等子端点返回对应对象；库存走 /api/v1/inventory。所有端点只读，适合接内网看板或课程演示。", body))
        story.append(Spacer(1, 3 * mm))
        story.append(img("industry40_mes.png", 92))
        story.append(Paragraph("MES-lite 看板局部：工单、物料呼叫、库存齐套、质量放行与班次报表同屏。", small))
        story.append(Spacer(1, 2 * mm))
        story.append(img("mes_aoi_sheet.png", 165))
        story.append(Paragraph("MES 工作簿 AOI 模型页：5 折 OOF 指标、阈值策略、逐折结果与混淆矩阵；质量门回放为 626 检验 / 527 放行 / 42 复检 / 51 拦截 / 6 漏放。完整 11 表见 xlsx / 飞书在线版。", small))
        story.append(Paragraph("• 核心：626 张唯一图，OOF Acc 94.6% / F1(NG) 0.712；固定 0.29 阈值候选的交叉拟合 Acc 94.4% / F1 0.724。", bullet))
        story.append(Paragraph("• 矩阵：TP 42 / TN 550 / FP 19 / FN 15；Recall(NG) 73.7%、Precision(NG) 68.9%，适合先筛后人工复判。", bullet))
        story.append(Paragraph("• 边界：57 张 NG，Bootstrap CI 较宽；未做温度校准，不把 OOF 指标当成产线精度承诺。", bullet))
        story.append(PageBreak())
        story.append(Paragraph("AOI 质量门：评分层与整板质量门的分界", h3))
        story.append(Paragraph(
            "AOI 不是独立项目，而是分拣单元的可选质量门工位：PLC 触发相机 → ROI 裁切 → 模型打分 → "
            "质量策略（PASS/REVIEW/REJECT）→ PLC 分流 → SCARA 取放 → MES 记录板号/模型版本/分数/处置。", body))
        aoi_layers = [
            ["层级", "做什么", "对应产物"],
            ["评分层", "ROI 裁切、模型推理、分数输出", "SJD 基线 / SolDef 试点"],
            ["策略层", "阈值、REVIEW 带、漏放/误报代价", "quality_policy.json"],
            ["执行层", "PLC 握手、分流、SCARA 节拍", "本案例 PLC/SCARA"],
            ["追溯层", "板号、模型版本、分数、处置", "MES / Historian"],
        ]
        story.append(data_table(aoi_layers, [30, 82, 58]))
        story.append(Paragraph(
            "公开数据线只证明“ROI 排序可学、域差真实”，不能证明“整板质量门可上线”。现场试点门槛："
            "300 块板 / 80 块 NG / 220 块 OK，每板 ≥5 个 ROI，按批留独立 test；板级漏放 ≤2%、误报 ≤8%、"
            "复核率 ≤15%，并报告逐批最差值和 95% 置信区间。完整采集 SOP 见 docs/AOI现场数据采集与验收清单.md。", bullet))
        story.append(Paragraph("• 边界：当前没有现场图，也没有板级/批次级元数据；以上是采集与试点方案，不是产线验收。", bullet))
        story.append(Spacer(1, 3 * mm))
        compare = [
            ["维度", "公开数据线（已完成）", "现场试点（待采集）"],
            ["数据", "SJD 3,389 ROI / SolDef 671 ROI", "300 块板 / 80 NG / 220 OK"],
            ["标签", "ROI 级为主，焊点/元件分开", "板级 + ROI 级，质量工程师裁决"],
            ["划分", "按源图分组 5 折", "按板/批/时间留出独立 test"],
            ["回答", "排序可学、域差真实", "板级漏放/误报/复核率可接受"],
            ["结论", "不能直接换域、不能当概率", "达标才进入影子运行，不称产线验收"],
        ]
        story.append(data_table(compare, [26, 72, 72]))
        story.append(Paragraph(
            "作品集讲法：不是“我训了一个 99% 的模型”，而是“我把公开数据做成可复现基线，用双向域差证明它不能直接换域，"
            "再把现场采集、板级指标和试点门槛写成可执行清单”。前者是模型指标，后者是工程判断。", body))

    orun = mes.get("order_run", {}) if mes else {}
    if orun.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("订单驱动换型：有限产能 + 物料约束 + 参数化矩阵", h2))
        story.append(Paragraph(
            "APS-lite 只回答“4 个工单按 EDD 排下来是什么样”；订单驱动换型再往前一步：客户订单先映射为产品变体"
            "（节拍、缺陷率、返修/报废、单位能耗代理），再叠加单班 384 min 可用产能、通用料整单齐套与可参数化换型矩阵，"
            "枚举 24 种顺序，比较交期、换型、产能、物料等待、OEE 与能耗。本切片假设上一班末件为 PLATE-02（与 WO-DEMO-005 同族），"
            "用于演示同族连排；不是 baseline 仿真的末件。", body))
        plan_rows = [["方案", "顺序（省略 WO-DEMO-）", "换型/min", "负荷/min", "产能", "物料等待", "延期", "OEE"]]
        for plan in orun["plans"]:
            t = plan["totals"]
            seq = "→".join(x.replace("WO-DEMO-", "") for x in plan["sequence"])
            cap = "可行" if t.get("feasible") else f"超 {t['capacity_overload_min']:.1f}"
            plan_rows.append([plan["label"], seq, f"{t['setup_min']:.0f}", f"{t['load_min']:.1f}",
                              cap, f"{t['material_wait_min']:.1f}", f"{t['late_orders']} 单/{t['late_min']:.1f}",
                              f"{t['oee_pct']:.1f}%"])
        story.append(data_table(plan_rows, [36, 46, 18, 20, 18, 20, 26, 16]))
        story.append(Paragraph(
            "EDD 虽然 0 延期，但 384.7 min 超过 384 min 可用产能，不能当成可执行方案；换型优先压到 11 min，"
            "却让 WO-DEMO-003 延 124.9 min；推荐方案用 14 min 换型、20 min 物料等待，换来 0 延期、98.9% 产能占用和 92.2% OEE。", small))
        story.append(Paragraph("本次新增的三个约束", h3))
        param_rows = [
            ["参数", "默认值", "说明"],
            ["班次 / 计划停机", "480 / 96 min", "可用产能 384 min；超产能只标不可行，不自动排下一班"],
            ["通用料 KIT-M3", "期初 4,100 / 安全 200", "320 min 到 1,500 套；整单齐套才开工，等待进入交期判断"],
            ["换型矩阵", "2 + 2 + 1 + 1 + 额外", "01↔02 8；01↔03 6；02↔03 5；未登记 10 min，可 JSON 覆盖"],
        ]
        story.append(data_table(param_rows, [38, 48, 114]))
        story.append(Spacer(1, 2 * mm))
        selected = next(p for p in orun["plans"] if p["name"] == orun["recommended"])
        orows = [["#", "订单", "产品", "数量", "换型", "物料等待", "运行", "结束", "延期", "FPY", "OEE"]]
        for r in selected["rows"]:
            orows.append([str(r["sequence"]), r["order_id"].replace("WO-DEMO-", ""), r["product"],
                          str(r["qty"]), str(r["changeover_min"]), f"{r.get('material_wait_min', 0):.1f}",
                          f"{r['run_min']:.1f}", f"{r['end_min']:.1f}", f"{r['late_min']:.1f}",
                          f"{r['fpy_pct']:.1f}%", f"{r['oee_pct']:.1f}%"])
        story.append(Paragraph("推荐方案逐单明细", h3))
        story.append(data_table(orows, [9, 21, 24, 20, 16, 22, 18, 18, 16, 18, 18]))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 单机、单班 480 min；计划停机 96 min；可用产能 384 min；单班文档只标记超产能，不自动排下一班；跨班视图见下页。", bullet))
        story.append(Paragraph("• 物料约束用 M3 紧固件套件演示，整单齐套才开工；不建模采购在途、库位、批次成本、替代料。", bullet))
        story.append(Paragraph("• 产品变体差异是节拍/质量/能耗代理；换型矩阵可参数化但仍是示例参数，不是几何、夹具、焊点或换型机构的物理仿真。", bullet))
        story.append(Paragraph("• 首件 scrap 按固定 2 件计；结果不回写 PLC，也不自动下达工单；不能替代 APS/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/order_run.json / order_run.csv / order_run.html；看板“订单驱动换型”区块；只读 /api/v1/order-run。", small))

    rolling = mes.get("order_run_rolling", {}) if mes else {}
    rolling_fast = mes.get("order_run_rolling_fast", {}) if mes else {}
    if rolling.get("plans") and rolling_fast.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("跨班滚动：单班 0 延期不等于可交付", h2))
        story.append(Paragraph(
            "单班模型只按机器负荷判定产能，物料等待不进负荷；但真实班次有墙钟边界。把同一批订单放进两个 480 min 班次窗口"
            "（每班扣 96 min 计划停机，可用 384 min；订单不拆分），推荐方案会暴露一个被单班表掩盖的问题："
            "WO-DEMO-004 等料 20 min，320 min 开工、399.7 min 结束，已经超出第一班 384 min 窗口，只能落到第二班；"
            "跨班后 480 min 开工、559.7 min 结束，相对 420 min 交期延 139.7 min。", body))
        rows = [["口径", "方案", "班次", "换型", "物料等待", "跨班等待", "延期", "末单结束", "OEE"]]
        for tag, doc in (("当前到料", rolling), ("分批提前", rolling_fast)):
            for name in ("edd", "balanced"):
                plan = next((p for p in doc["plans"] if p["name"] == name), None)
                if not plan:
                    continue
                t = plan["totals"]
                rows.append([tag, plan["label"], str(t["shift_count"]), f"{t['setup_min']:.0f}",
                             f"{t['material_wait_min']:.0f}", f"{t['shift_wait_min']:.0f}",
                             f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                             f"{max((r['end_min'] for r in plan['rows']), default=0):.1f}",
                             f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [26, 38, 10, 12, 20, 20, 28, 20, 14]))
        story.append(Paragraph(
            "修复动作不碰 PLC，只改物料到料节奏：首批 1,200 套提前到 304 min，剩余 300 套仍在 320 min 到料。"
            "004 在 304 min 开工、383.7 min 结束，回到第一班内，推荐方案恢复 0 延期、单班完成、物料等待 4 min、OEE 92.2%。"
            "EDD 仍有 1 单延期 45.3 min，换型优先仍延 284.9 min：分批提前只解决 004 的班次边界，不会自动修好所有序列。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 两个连续班次窗口，订单不拆分；人员班次交接见 6.6、双资源并行见 6.5；本节不建模加班审批与供应商承诺。", bullet))
        story.append(Paragraph("• 304 min 是 what-if 时点，不是采购已确认交期；结论只说明“负荷可行 ≠ 班次可交付”。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/order_run_rolling.json / .csv / .html；order_run_rolling_fast.*；看板“跨班滚动”区块；只读 /api/v1/order-run-rolling。", small))

    rs = mes.get("reschedule", {}) if mes else {}
    if rs.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("事件驱动重排：部分 WIP 与恢复策略", h2))
        ev = rs["event"]
        story.append(Paragraph(
            f"事件是合成的 planning what-if：{ev['event_order']} 执行到 {ev['event_min']:.1f} min 时发生 "
            f"{ev['downtime_min']:.0f} min 重大停机。当时已完成 {ev['completed_qty']:,} 件，"
            f"剩余 {ev['wip_qty']:,} 件为 WIP；从 {ev['restart_min']:.1f} min 恢复，"
            f"恢复窗口给 {ev['overtime_min']:.0f} min 加班，物料按已领用重算为 "
            f"{ev['material_on_hand_at_restart']:,} 套。", body))
        story.append(data_table([
            ["事件时点", "当前订单", "原单 / 完成 / WIP", "已领料 / 恢复可用"],
            [f"{ev['event_min']:.1f} min", ev['event_order'],
             f"{ev['event_order_qty']:,} / {ev['completed_qty']:,} / {ev['wip_qty']:,} 件",
             f"{ev['material_issued_qty']:,} / {ev['material_on_hand_at_restart']:,} 套"],
        ], [32, 40, 62, 46]))
        rows = [["方案", "剩余顺序（省略 WO-DEMO-）", "换型", "物料等待", "末单结束", "延期", "OEE"]]
        for plan in rs["plans"]:
            t = plan["totals"]
            rows.append([plan["label"],
                         "→".join(x.replace("WO-DEMO-", "") for x in plan["sequence"]),
                         f"{t['setup_min']:.0f}", f"{t['material_wait_min']:.0f}",
                         f"{t['wall_clock_min']:.1f}", f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                         f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [40, 46, 14, 20, 20, 28, 16]))
        c = rs["comparison"]
        hold_row = next((r for r in rs["plans"][0]["rows"] if r["late_min"] > 0), None)
        resched_row = next((r for r in rs["plans"][1]["rows"] if r["late_min"] > 0), None)
        if hold_row:
            hold_text = (f"原顺序首个延期单 {hold_row['order_id']} 在 {hold_row['end_min']:.1f} min 结束、"
                         f"延 {hold_row['late_min']:.1f} min")
        else:
            hold_text = "原顺序 0 单延期"
        if resched_row:
            resched_text = (f"重排后首个延期单 {resched_row['order_id']} 在 {resched_row['start_min']:.1f} min "
                            f"开工、延 {resched_row['late_min']:.1f} min")
        else:
            first = rs["plans"][1]["rows"][0]
            resched_text = (f"重排后 0 单延期；首单 {first['order_id']} 在 "
                            f"{first['start_min']:.1f}–{first['end_min']:.1f} min")
        story.append(Paragraph(
            f"续做 WIP 时，{hold_text}；{resched_text}。"
            f"重排多花 {c['reschedule_setup_min'] - c['hold_setup_min']:.0f} min 换型、末单晚 "
            f"{c['reschedule_end_min'] - c['hold_end_min']:.1f} min，但把延期从 "
            f"{c['hold_late_orders']} 单 / {c['hold_late_min']:.1f} min 压到 "
            f"{c['reschedule_late_orders']} 单 / {c['reschedule_late_min']:.1f} min；"
            f"OEE {rs['plans'][1]['totals']['oee_pct']:.1f}% 低于原顺序 "
            f"{rs['plans'][0]['totals']['oee_pct']:.1f}%，因为多出的换型没有产出。", body))
        policy_rows = [["恢复策略", "WIP", "本次生产", "返修回收", "报废", "开工", "延期", "末单结束"]]
        for p in rs.get("policies", []):
            b = p["reschedule"]
            policy_rows.append([p["label"], f"{p['wip_qty']:,}", f"{p['production_qty']:,}",
                                f"{p['recovered_qty']:,}", f"{p['scrap_qty']:,}",
                                f"{p['start_at']:.1f}", f"{b['late_orders']} / {b['late_min']:.1f}",
                                f"{b['end_min']:.1f}"])
        story.append(Paragraph("恢复策略对比（每种策略取最好剩余顺序）", h3))
        story.append(data_table(policy_rows, [34, 14, 18, 18, 14, 14, 26, 20]))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 合成事件，不是 historian 真实故障；WIP 按“事件时已领料、尚未产出”简化，不建模在制品转运、分批流转、返修工艺路线、人员到位与备件等待。", bullet))
        story.append(Paragraph("• 70 min 加班是恢复窗口假设，不是排班承诺；清线报废/离线返修是策略 what-if，不代表现场处置；结果不回写 PLC，也不替代 APS/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/reschedule.json / .csv / .html；看板“事件驱动重排 · 部分 WIP 与恢复策略”区块；只读 /api/v1/reschedule。", small))

    ps = mes.get("order_run_parallel", {}) if mes else {}
    if ps.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("双资源并行：先看物料，再看第二台设备", h2))
        pc = ps["comparison"]
        story.append(Paragraph(
            "把同一订单池整单分配到两个同构 SCARA 单元，共享同一批物料与换型技师，"
            "枚举 16 种分配 × 各自顺序，共 384 种组合。这是规划层 what-if，"
            "不是现场增加第二台机器人。", body))
        rows = [["方案", "资源", "换型", "物料等待", "末单结束", "延期", "OEE"]]
        for plan in ps["plans"]:
            t = plan["totals"]
            rows.append([plan["label"], str(plan["resources"]), f"{t['setup_min']:.0f}",
                         f"{t['material_wait_min']:.1f}", f"{t['wall_clock_min']:.1f}",
                         f"{t['late_orders']} 单 / {t['late_min']:.1f}", f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [58, 18, 18, 24, 24, 30, 20]))
        story.append(Paragraph(
            f"当前物料下，单资源末单 {pc['single_current_end']:.1f} min，双资源仍是 "
            f"{pc['parallel_current_end']:.1f} min，改善 {pc['current_gain_min']:.1f} min；"
            f"物料等待从 {pc['single_current_material_wait']:.1f} min 升到 "
            f"{pc['parallel_current_material_wait']:.1f} min。原因是 WO-DEMO-004 的 1,200 套"
            "被 320 min 到料门卡住，第二台设备只能提前做别的单。", body))
        story.append(Paragraph(
            f"预齐套后，单资源末单 {pc['single_kitted_end']:.1f} min，双资源压到 "
            f"{pc['parallel_kitted_end']:.1f} min，改善 {pc['kitted_gain_min']:.1f} min；"
            f"换型技师从 1 名加到 2 名，末单仍是 {pc['two_technician_kitted_end']:.1f} min，"
            "说明当前瓶颈不是换型人力。设备投资要按“物料 + 换型 + 设备”联合仿真，"
            "不能只看单机节拍。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 双资源是同一订单池的规划层对照，不是设备采购承诺；订单整单不拆分，不建模设备间转运、共享夹具排队、班次交接与故障相关性。", bullet))
        story.append(Paragraph("• operators=2 只改变换型技师数量，不改变产能与物料约束；结果不回写 PLC，也不替代 APS/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/order_run_parallel.json / .csv / .html；看板“双资源并行 · 设备并行不等于交付提前”区块；只读 /api/v1/order-run-parallel。", small))

    st = mes.get("staffing", {}) if mes else {}
    if st.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("人员班次：10 min 班中交接只打单资源", h2))
        sc = st["comparison"]
        story.append(Paragraph(
            "把“人员班次”从表头字段变成时间窗约束：480 min 班次、384 min 可用；"
            "在 240 min 做一次 10 min 的 4 小时轮换交接，交接窗内换型/生产暂停；"
            "订单不拆分，物料用预齐套，隔离“人员交接”这一个变量。", body))
        rows = [["方案", "资源", "受影响单", "交接暂停", "末单结束", "延期", "OEE"]]
        for plan in st["plans"]:
            t = plan["totals"]
            rows.append([plan["label"], str(plan["resources"]),
                         str(t.get("handover_affected_orders", 0)),
                         f"{t.get('handover_pause_min', 0):.1f}",
                         f"{t['wall_clock_min']:.1f}",
                         f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                         f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [58, 18, 24, 24, 24, 30, 20]))
        story.append(Paragraph(
            f"单资源无交接末单 {sc['single_no_end']:.1f} min、0 延期；班中交接后 "
            f"{sc['single_handover_end']:.1f} min，新增 {sc['single_handover_late']} 延期，"
            f"并滑出 384 min 可用窗口 {sc['single_handover_end'] - 384:.1f} min。"
            f"双资源在 {sc['dual_no_end']:.1f} min 已完成，交接窗没有打到它，"
            f"末单仍是 {sc['dual_handover_end']:.1f} min、0 延期。", body))
        story.append(Paragraph(
            "读法：10 min 交接对单资源是“延期 + 窗口溢出”，对双资源是“没影响”。"
            "这不是说双资源一定更好，而是说班次交接必须和排产窗口一起算；"
            "只加一个“班次数”字段看不到这 10 min。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 合成 planning what-if，不是真实排班、考勤或劳动法合规模型；只有一个交接窗，不建模技能矩阵、交接排队、多班组交接、请假和工位走动。", bullet))
        story.append(Paragraph("• 240 min 是 4 小时轮换的演示时点；8 小时班制可改 480 min，结果会不同。结果不回写 PLC，也不替代 APS/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/staffing.json / .csv / .html；看板“人员班次 · 交接黑窗”区块；只读 /api/v1/staffing。", small))

    rush = mes.get("rush_order", {}) if mes else {}
    if rush.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("班中急单：双资源吸收，单资源把延期转给既有订单", h2))
        rc = rush["comparison"]
        story.append(Paragraph(
            "急单 WO-RUSH-006 在 120 min 释放，PLATE-01，450 件，due 230 min；"
            "预齐套物料，已经开工的订单不抢占，只允许在剩余顺序中插入。"
            "这是班中插单 what-if，不是实际订单承诺。", body))
        rows = [["方案", "资源", "换型", "末单结束", "延期", "OEE"]]
        for plan in rush["plans"]:
            t = plan["totals"]
            rows.append([plan["label"], str(plan["resources"]), f"{t['setup_min']:.0f}",
                         f"{t['wall_clock_min']:.1f}",
                         f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                         f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [64, 18, 18, 24, 30, 20]))
        story.append(Paragraph(
            f"单资源无急单末单 {rc['single_no_end']:.1f} min、0 延期；插入急单后，"
            f"急单在 {rc['single_rush_row']['start']:.1f}–{rc['single_rush_row']['end']:.1f} min "
            f"完成、本身 0 延期，但既有订单被推到 {rc['single_rush_late']} 延期，"
            f"末单 {rc['single_rush_end']:.1f} min。", body))
        story.append(Paragraph(
            f"双资源无急单末单 {rc['dual_no_end']:.1f} min；急单放到 CELL-01 的 005 之后，"
            f"在 {rc['dual_rush_row']['start']:.1f}–{rc['dual_rush_row']['end']:.1f} min 完成，"
            f"CELL-02 的 003 不受影响，全部 {rc['dual_rush_late']} 延期，"
            f"末单 {rc['dual_rush_end']:.1f} min。", body))
        story.append(Paragraph(
            "读法：急单本身在两种资源下都能赶上 230 min，差别是“谁承担插入代价”。"
            "单资源把 31.5 min 的急单生产塞进既有序列，延期转给 003；"
            "双资源用另一台设备的空闲窗口吸收，不牺牲既有交期。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• baseline 订单顺序冻结，已开工订单不抢占；不重排既有订单之外的全空间；物料预齐套，不建模急单专用夹具/程序、来料加急和客户违约金。", bullet))
        story.append(Paragraph("• 急单参数固定在 450 件 / 230 min；换数量或 due 会得到不同结论。结果不回写 PLC，也不替代 APS/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/rush_order.json / .csv / .html；看板“急单插入 · 单/双资源吸收能力”区块；只读 /api/v1/rush-order。", small))

    disruption = mes.get("rush_disruption", {}) if mes else {}
    if disruption.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("急单 + 设备故障：有冗余不等于可恢复", h2))
        dc = disruption["comparison"]
        story.append(Paragraph(
            f"急单执行前，CELL-01 在 150 min 停机 25 min，覆盖 WO-DEMO-005 的加工；"
            " 比较“急单留 CELL-01”和“改派 CELL-02”两种恢复动作。", body))
        rows = [["方案", "资源", "换型", "末单结束", "延期", "OEE"]]
        for plan in disruption["plans"]:
            t = plan["totals"]
            rows.append([plan["label"], str(plan["resources"]), f"{t['setup_min']:.0f}",
                         f"{t['wall_clock_min']:.1f}",
                         f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                         f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [74, 18, 18, 24, 30, 20]))
        story.append(Paragraph(
            f"固定派工：005 结束从 181.1 推到 206.1 min，急单 {dc['fixed_rush_row']['start']:.1f}–"
            f"{dc['fixed_rush_row']['end']:.1f} min 才完成，错过 230 min 交期 "
            f"{dc['fixed_rush_row']['late']:.1f} min。", body))
        story.append(Paragraph(
            f"改派 CELL-02：003 已在 90.7 min 开工、195.6 min 结束；急单与 003 同属 PLATE-01，"
            f"零换型接续到 {dc['reroute_rush_row']['start']:.1f}–{dc['reroute_rush_row']['end']:.1f} min，"
            f"0 延期，末单只比无故障晚 {dc['reroute_delay_vs_no_fault']:.1f} min。", body))
        story.append(Paragraph(
            "敏感性：CELL-01 停 10 / 25 / 40 min，固定派工延期 "
            + " / ".join(f"{x['fixed_late_min']:.1f}" for x in disruption["sensitivity"])
            + " min；改派始终 0 延期、末单 227.1 min，因为 CELL-02 不受 CELL-01 故障影响。", body))
        story.append(Paragraph(
            "读法：双资源的价值不只是多一台产能，而是故障后还有一条可改派的订单路径。"
            "但这条路径依赖另一台设备健康、急单与目标设备当前产品同族；少一个条件，结论就会变。"
            "有冗余不等于可恢复。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只停 CELL-01 一台设备，不建模共因故障（同一电源/气源/网络/夹具）、维修时间分布、故障后精度漂移。", bullet))
        story.append(Paragraph("• 改派假设 CELL-02 可立即接受同族产品，零换型、零等待；不建模急单改派后的程序验证和操作员确认。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/rush_disruption.json / .csv / .html；看板“急单 + 设备故障 · 双资源还能不能吸收”区块；只读 /api/v1/rush-disruption。", small))

    common = mes.get("common_cause", {}) if mes else {}
    if common.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("共因故障：上一节的改派恢复会失效", h2))
        cc = common["comparison"]
        story.append(Paragraph(
            "CELL-01/CELL-02 在 150 min 同时停 25 min，模拟同一电源/网络/夹具的共因；"
            "两台同时顺延，改派没有健康设备可去。", body))
        rows = [["方案", "资源", "换型", "末单结束", "延期", "OEE"]]
        for plan in common["plans"]:
            t = plan["totals"]
            rows.append([plan["label"], str(plan["resources"]), f"{t['setup_min']:.0f}",
                         f"{t['wall_clock_min']:.1f}",
                         f"{t['late_orders']} 单 / {t['late_min']:.1f}",
                         f"{t['oee_pct']:.1f}%"])
        story.append(data_table(rows, [80, 18, 18, 24, 30, 20]))
        story.append(Paragraph(
            f"固定派工：005 顺延到 206.1 min，急单 {cc['fixed_rush_row']['start']:.1f}–"
            f"{cc['fixed_rush_row']['end']:.1f} min 完成，延 {cc['fixed_rush_row']['late']:.1f} min。", body))
        story.append(Paragraph(
            f"改派 CELL-02：003 也被同一故障顺延到 220.6 min；急单虽同属 PLATE-01、零换型，"
            f"仍要到 {cc['reroute_rush_row']['end']:.1f} min，比固定派工还晚 "
            f"{cc['reroute_premium_vs_fixed']:.1f} min。上一节有效的改派动作，在共因下反而变差。", body))
        story.append(Paragraph(
            f"预告预留：90 min 预告、CELL-02 预留窗口先做急单，急单 "
            f"{cc['reserve_rush_row']['start']:.1f}–{cc['reserve_rush_row']['end']:.1f} min，0 延期；"
            f"003 顺延到 {cc['reserve_end']:.1f} min（due 300 仍满足），末单比无故障多 "
            f"{cc['reserve_premium_vs_no_fault']:.1f} min。", body))
        story.append(Paragraph(
            "敏感性：共因停 10 / 25 / 40 min，固定派工延期 "
            + " / ".join(f"{x['fixed_late_min']:.1f}" for x in common["sensitivity"])
            + " min，改派 " + " / ".join(f"{x['reroute_late_min']:.1f}" for x in common["sensitivity"])
            + " min，预留 " + " / ".join(f"{x['reserve_late_min']:.1f}" for x in common["sensitivity"])
            + " min——预留窗口只覆盖约 25 min 的共因，40 min 仍破防。", body))
        story.append(Paragraph(
            "读法：单点故障下“改派到另一台”是有效启发式；共因下这个启发式失效，甚至比原地恢复更差。"
            "冗余设备不等于可恢复能力，相关故障会把冗余一起打掉；要保交期只能提前预留产能或接受延期。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只建模一个同时停机窗，不是真实 FMEA/故障树；不含共因范围差异、维修排队、备件、降级运行和恢复后精度漂移。", bullet))
        story.append(Paragraph("• 预告预留是反事实对照，要求 90 min 前拿到确定急单；实际销售/客户未必给得出。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/common_cause.json / .csv / .html；看板“共因故障 · 改派路径为什么会失效”区块；只读 /api/v1/common-cause。", small))

    scope = mes.get("common_scope", {}) if mes else {}
    if scope.get("scopes"):
        story.append(PageBreak())
        story.append(Paragraph("共因范围：不是所有 25 min 都打掉改派路径", h2))
        story.append(Paragraph(
            "固定同一个 150 min 起始窗，把共因范围拆成网络、电源、夹具三种；"
            "每个范围都比较固定派工和改派 CELL-02。", body))
        rows = [["范围", "停机", "固定末单", "固定延期", "改派末单", "改派延期"]]
        for x in scope["scopes"]:
            rows.append([x["label"], f"{x['duration_min']:.0f} min",
                         f"{x['fixed_end']:.1f}",
                         f"{x['fixed_late_orders']} 单 / {x['fixed_late_min']:.1f}",
                         f"{x['reroute_end']:.1f}",
                         f"{x['reroute_late_orders']} 单 / {x['reroute_late_min']:.1f}"])
        story.append(data_table(rows, [44, 18, 23, 32, 23, 32]))
        story.append(Paragraph(
            "网络/电源：资源范围，两台同时不可用；改派没有健康设备，固定派工反而更少延期。"
            "电源多 5 min 回零/重启，固定派工再差 5 min。", body))
        story.append(Paragraph(
            "夹具：产品范围，只停 PLATE-01；CELL-01 的 005 是 PLATE-02，继续跑到 181.1 min；"
            "003 被顺延到 220.6 min；急单 189.1 min 才开工，此时夹具已恢复，仍 189.1–220.6 min、0 延期。", body))
        story.append(Paragraph(
            "同样 25 min，网络延期 15.6 min，夹具 0 延期：决定能不能恢复的不是停机时长，"
            "而是故障范围——它是否同时打掉两台设备，以及是否打掉急单所需的产品族。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 网络中断被简化为两台都停；真实产线可能本地继续运动、只断调度/遥测。", bullet))
        story.append(Paragraph("• 电源重启固定 5 min，未建模 UPS、回零失败；夹具只建模 PLATE-01 夹紧回路，故障窗在急单开工前结束。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/common_scope.json / .csv / .html；看板“共因范围 · 什么决定改派还能不能活”区块；只读 /api/v1/common-scope。", small))

    matrix = mes.get("recovery_matrix", {}) if mes else {}
    if matrix.get("comparison"):
        story.append(PageBreak())
        story.append(Paragraph("恢复策略矩阵：先判范围，再选目标", h2))
        mc = matrix["comparison"]
        story.append(Paragraph(
            "把三种共因范围和三种恢复动作压成一张表；Pareto 标记表示在“延期/末单”两目标下"
            "没有被其他动作同时占优。", body))
        rows = [["范围", "动作", "末单", "延期", "Pareto"]]
        for x in mc["matrix"]:
            rows.append([x["scope_label"], x["action_label"], f"{x['makespan_min']:.1f}",
                         f"{x['late_orders']} 单 / {x['late_min']:.1f}",
                         "是" if x["pareto"] else "—"])
        story.append(data_table(rows, [50, 34, 26, 38, 18]))
        story.append(Paragraph(
            "资源范围（网络/电源）：固定派工保节拍但延期；预告预留保交期，末单比无故障多 "
            "66.8 / 71.8 min。两者都在 Pareto 集上，选哪个取决于交期罚金与节拍损失。", body))
        story.append(Paragraph(
            "产品范围（夹具）：固定派工 220.6 min、0 延期，严格优于改派和预留；Pareto 集只有固定。", body))
        story.append(Paragraph(
            "改派在三种范围都不在 Pareto 集上：单点故障时它有效，共因/范围场景下既不能保交期，"
            "也不能保节拍。恢复动作要跟范围绑定，不能当成通用解。", body))
        story.append(Paragraph(
            "决策顺序：先判“资源范围还是产品范围”，再判“保交期还是保节拍”。"
            "资源范围且保交期才需要预留；产品范围直接固定；改派不是默认动作。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 矩阵只比较固定/改派/预留三种动作，不含加班、拆批、外协、换线等策略。", bullet))
        story.append(Paragraph("• 预留要求 90 min 前拿到确定急单；Pareto 只按“延期/末单”两目标，不含罚金、加班成本、质量损失和客户关系。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/recovery_matrix.json / .csv / .html；看板“恢复策略矩阵 · 先判范围，再选目标”区块；只读 /api/v1/recovery-matrix。", small))

    split = mes.get("split_recovery", {}) if mes else {}
    if split.get("comparison"):
        story.append(PageBreak())
        story.append(Paragraph("拆批恢复：第四种动作的边界", h2))
        sc = split["comparison"]
        story.append(Paragraph(
            "把 450 件急单按 10 件粒度拆到两台，比例限制 10%–90%，先保延期、再保节拍；"
            "与固定/改派/预留三种动作同表比较。", body))
        rows = [["范围", "固定", "改派", "预留", "拆批", "Pareto"]]
        by = {}
        for x in sc["matrix"]:
            by.setdefault(x["scope"], {})[x["action"]] = x
        for name in ("network", "power", "fixture"):
            g = by[name]
            label = g["fixed"]["scope_label"]
            def txt(a):
                x = g[a]
                return f"{x['makespan_min']:.1f} / {x['late_min']:.1f}"
            rows.append([label, txt("fixed"), txt("reroute"), txt("reserve"),
                         f"{txt('split')}", "、".join(
                             {"fixed": "固定", "reroute": "改派", "reserve": "预留", "split": "拆批"}[a]
                             for a in sc["recommendations"][("network", "power", "fixture").index(name)]["pareto"])])
        story.append(data_table(rows, [42, 27, 27, 27, 27, 30]))
        story.append(Paragraph(
            "资源范围：拆批把末单从固定 245.6/250.6 min 拉到 233.2/238.2 min，少 12.4 min；"
            "延期从 15.6/20.6 min 降到 6.2/16.2 min。但 0 延期仍要预告预留，拆批只能保节拍。", body))
        story.append(Paragraph(
            "为什么到不了无故障 220.6 min：网络/电源同时推后了 CELL-01 的 005 和 CELL-02 的 003；"
            "拆批后两台分别在 214.1/220.6 min（电源 219.1/225.6 min）才空出来，加 8 min 换型和 "
            "31.5 min 总加工，已没有余量在 due 230 min 前收完。", body))
        story.append(Paragraph(
            "产品范围：固定 220.6 min/0 延期仍严格最优；拆批 224.1 min/0 延期，慢 3.5 min，"
            "因为 50 件分给 CELL-02 要等 003 到 220.6 min。", body))
        story.append(Paragraph("拆批明细（10 件粒度）", h3))
        drow = [["范围", "CELL-01/02 件数", "CELL-01 结束", "CELL-02 结束", "末单", "延期"]]
        for x in sc["split"]:
            drow.append([x["scope_label"], f"{x['qty_cell1']}+{x['qty_cell2']}",
                         f"{x['cell1_end']:.1f}", f"{x['cell2_end']:.1f}",
                         f"{x['makespan_min']:.1f}", f"{x['late_orders']} 单 / {x['late_min']:.1f}"])
        story.append(data_table(drow, [50, 38, 30, 30, 24, 30]))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 加工时间按件数线性分摊，未建模拆批后的额外换型、首件确认、质量追溯与 WIP 搬运。", bullet))
        story.append(Paragraph("• 10 件批次粒度与 10%–90% 比例是演示假设；拆批不改变 due，也不回写 PLC。", bullet))
        story.append(Paragraph("• 结果不是实际拆批承诺；真实产线要先确认批次追溯、夹具重复定位与混批质量风险。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/split_recovery.json / .csv、split_recovery_sweep.csv；看板“拆批恢复 · 把急单摊到两条资源上”区块；只读 /api/v1/split-recovery。", small))

    oh = mes.get("split_overhead", {}) if mes else {}
    if oh.get("comparison"):
        story.append(PageBreak())
        story.append(Paragraph("拆批固定开销：首件、追溯与搬运", h2))
        oc = oh["comparison"]
        story.append(Paragraph(
            "给每个拆分批加固定开销，默认 4 min/批（首件 2 + 追溯 1 + WIP 搬运 1），"
            "再对 0–12 min/批做敏感性。", body))
        rows = [["范围", "固定", "预留", "h=0", "h=4", "h=8", "h=12"]]
        for x in oc["headroom"]:
            items = {y["overhead_min"]: y for y in oc["sweep"] if y["scope"] == x["scope"]}
            def cell(h):
                y = items[h]
                return f"{y['makespan_min']:.1f}/{y['late_min']:.1f}"
            short = {"network": "网络 25", "power": "电源 25+5", "fixture": "夹具 25/P-01"}[x["scope"]]
            rows.append([short, f"{x['fixed_makespan']:.1f}/{x['fixed_late']:.1f}",
                         f"{x['reserve_makespan']:.1f}/0.0", cell(0.0), cell(4.0),
                         cell(8.0), cell(12.0)])
        story.append(data_table(rows, [34, 26, 26, 23, 23, 23, 23]))
        story.append(Paragraph(
            "默认 4 min/批：网络拆批 237.2/延 14.2，仍比固定 245.6/15.6 快 8.4 min、少 1.4 min 延期，"
            "勉强值得；电源 242.2/24.2 虽快 8.4 min，但延期多 3.6 min，综合不如固定；"
            "夹具 228.1/0，比固定慢 7.5 min，不要拆。", body))
        story.append(Paragraph(
            "阈值：拆批的延期优势在每批开销超过网络 9.4 min、电源 4.4 min 时消失；"
            "默认 4 min/批 已超过电源阈值。末单优势的阈值两者都是 12.4 min/批。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 开销按“每批固定分钟”处理，不随批量大小变化，也不含学习曲线。", bullet))
        story.append(Paragraph("• 不含质量逃逸、重复定位失败与追溯系统录入工时；4 min/批是演示假设，真实值要用现场首件/追溯流程标定。", bullet))
        story.append(Paragraph("• 延期为两个拆分批分别累计的 tardiness；结果不回写 PLC。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/split_overhead.json / .csv；看板“拆批固定开销 · 首件、追溯与搬运”区块；只读 /api/v1/split-overhead。", small))

    cfg = mes.get("config_scan", {}) if mes else {}
    if cfg.get("comparison"):
        story.append(PageBreak())
        story.append(Paragraph("配置拐点：先压换型，再买第二台", h2))
        cc = cfg["comparison"]
        cur = cc["current"]
        story.append(Paragraph(
            "前面的增量都在回答“已经有双台怎么恢复”；这一页反过来回答买设备前的问题："
            "384 min/班、858 UPH、10 min/次换型，到底需不需要第二台。", body))
        story.append(Paragraph(
            f"当前 5,100 件/班、4 次换型：单台负荷 {cur['single_load_min']:.1f} min，"
            f"超 384 min 共 {cur['single_over_min']:.1f} min，产能上需要第二台；"
            f"双台负荷 {cur['dual_load_min']:.1f} min。", body))
        be = [["换型次数/班", "单台上限（件/班）", "双台上限（件/班）"]]
        for x in cc["breakeven"]:
            be.append([str(x["changeovers"]), f"{x['single_max']:,}", f"{x['dual_max']:,}"])
        story.append(data_table(be, [50, 65, 65]))
        story.append(Paragraph("换型时间敏感性（当前 5,100 件/4 换型）", h3))
        ss = [["换型 min/次", "单台负荷", "判定"]]
        for x in cc["setup_sensitivity"]:
            ss.append([f"{x['setup_min']:.0f}", f"{x['load_min']:.1f}", x["verdict"]])
        story.append(data_table(ss, [55, 60, 65]))
        story.append(Paragraph(
            "换型 10 → 5 min，单台降到 376.6 min，单台就能吃下当前订单，余 7.4 min；"
            "换型 15 min 则 416.6 min，仍要双台。换型 10 min 时，单台/双台拐点约 "
            "4,910 / 10,410 件/班，当前需求只比单台上限高 190 件。", body))
        story.append(Paragraph(
            "来料 UPH 也会移动拐点：4,000 件/班、4 次换型，858 UPH 单台 319.7 min 可行；"
            "700 UPH 单台 382.9 min 刚好可行；600 UPH 则 440 min，必须双台。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只按 384 min 班次和平均 UPH 做容量账，不含设备价格、折旧、人工、排队、故障与换型分布。", bullet))
        story.append(Paragraph("• 双台假设负荷可均分、换型可分摊；不是 ROI，也不是投资回报承诺，不回写 PLC。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/config_scan.json / .csv；看板“配置拐点 · 先压换型，再买第二台”区块；只读 /api/v1/config-scan。", small))

    yc_doc = mes.get("yield_capacity", {}) if mes else {}
    if yc_doc.get("comparison"):
        story.append(PageBreak())
        story.append(Paragraph("良品口径：5,100 件承诺不是 5,100 件放行", h2))
        yc = yc_doc["comparison"]
        cur = yc["current"]
        story.append(Paragraph(
            "上一页的配置拐点用 858 UPH 放行件做容量账；但客户签收的是良品。"
            "baseline 的 FPY 是 97.9%，4 次换型每次还有 2 件首件废料；"
            "按 5,100 件良品承诺，真实要投 5,218 件。", body))
        story.append(Paragraph(
            f"单台负荷从放行口径 {cur['load_gross_min']:.1f} min 升到 {cur['load_good_min']:.1f} min，"
            f"隐藏缺口 {cur['hidden_gap_min']:.1f} min，超 384 min 共 {cur['gap_over_shift_min']:.1f} min。"
            f"这不是把数字变保守，而是把“放行”与“可交付”分开。", body))
        ss = [["换型 min/次", "单台负荷", "缺口", "判定"]]
        for x in yc["setup_sensitivity"]:
            ss.append([f"{x['setup_min']:.0f}", f"{x['load_min']:.1f}",
                       f"{x['gap_min']:.1f}", x["verdict"]])
        story.append(data_table(ss, [48, 52, 45, 55]))
        story.append(Paragraph(
            f"换型压到 5 min，单台仍要 {yc['setup_sensitivity'][0]['load_min']:.1f} min，"
            f"差 {yc['setup_sensitivity'][0]['gap_min']:.1f} min；"
            f"按当前 FPY，换型必须压到 {yc['thresholds']['setup_needed_at_current_fpy_min']:.2f} min 以下，"
            f"或把 FPY 提到 {yc['thresholds']['fpy_needed_at_setup5_pct']:.2f}%。", body))
        story.append(Paragraph("良率敏感性（换型 5 min，5,100 良品）", h3))
        ys = [["FPY", "需投料", "单台负荷", "缺口", "判定"]]
        for x in yc["yield_sensitivity_at_setup5"]:
            ys.append([f"{x['fpy_pct']:.1f}%", f"{x['placed_required']:,}",
                       f"{x['load_min_at_setup5']:.1f}", f"{x['gap_min']:.1f}", x["verdict"]])
        story.append(data_table(ys, [35, 40, 40, 32, 48]))
        story.append(Paragraph(
            f"反过来，换型仍为 10 min 时，即使 FPY=100%，单台也只能做 "
            f"{yc['breakeven']['setup10']['good_max']:,} 件良品，低于 5,100；"
            "所以换型与良率必须一起动，单靠提良率救不了 10 min 换型。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• FPY 取自 600 s baseline 的 140/143，不是长期良率承诺；换型 2 件首件废料是演示假设。", bullet))
        story.append(Paragraph("• 只算一次返修前的投料与容量，不含返修二次占用、质量逃逸与客户退换；不做价格/ROI。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/yield_capacity.json / .csv；看板“良品口径 · 5,100 件承诺不是 5,100 件放行”区块；只读 /api/v1/yield-capacity。", small))

    risk = mes.get("schedule_risk", {}) if mes else {}
    if risk.get("plans"):
        story.append(PageBreak())
        story.append(Paragraph("排产鲁棒性：0 延期只是均值", h2))
        rk = risk["comparison"]
        by = {p["name"]: p for p in risk["plans"]}
        b = by.get("balanced", risk["plans"][0])
        e = by.get("edd", risk["plans"][0])
        story.append(Paragraph(
            "前面的排产都是确定性单点：平衡序列 379.7 min、0 延期。这个“0”没有概率含义。"
            "用 500 次配对 Monte Carlo，对三种序列施加同一组节拍、换型与到料扰动："
            "UPH σ=5%、换型 σ=8%、到料 320±25 min。", body))
        story.append(Paragraph(
            f"在 5% 节拍波动下，平衡序列的全单准时概率只有 {rk['balanced_on_time_pct']:.1f}%，"
            f"P95 最大延期 {b['risk']['p95_max_late_min']:.1f} min；EDD 为 "
            f"{e['risk']['on_time_pct']:.1f}% / {e['risk']['p95_max_late_min']:.1f} min，"
            f"高 {rk['delta_vs_balanced_pct']:.1f} 个百分点。", body))
        rows = [["序列", "确定性负荷 / 延期", "全单准时", "负荷可行", "P95 最大延期"]]
        for p in risk["plans"]:
            rows.append([p["label"], f"{p['deterministic']['load_min']:.1f} / {p['deterministic']['late_orders']}",
                         f"{p['risk']['on_time_pct']:.1f}%", f"{p['risk']['feasible_pct']:.1f}%",
                         f"{p['risk']['p95_max_late_min']:.1f} min"])
        story.append(data_table(rows, [58, 38, 24, 22, 28]))
        story.append(Paragraph(
            "负荷可行不等于交期可承诺：EDD 的 P95 负荷 417.4 min，单看容量会判不可行，"
            "但它把高交期风险订单放前面，全单准时反而更高。节拍波动从 2% 升到 8%，"
            "平衡序列准时率从 69.4% 降到 52.2%，EDD 仍在 79.6%–80.8%。", body))
        story.append(Paragraph(
            "结论：对外承诺要先说波动假设与服务水平；单点 0 延期不能直接当成交期承诺。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 节拍/换型/到料分布是演示假设，不是现场拟合；换真实数据后要重跑。", bullet))
        story.append(Paragraph("• 订单、due、换型矩阵结构固定；没有插单、故障、缺勤与多班滚动；全单准时是 trial 内所有订单均不晚于 due。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/schedule_risk.json / .csv；看板“排产鲁棒性 · 0 延期只是均值”区块；只读 /api/v1/schedule-risk。", small))

    promise = mes.get("promise_buffer", {}) if mes else {}
    if promise.get("curve"):
        story.append(PageBreak())
        story.append(Paragraph("交期承诺缓冲：90% 服务要留多少 due", h2))
        pb = promise["comparison"]
        t90 = promise["thresholds"]["target_90"]
        t95 = promise["thresholds"]["target_95"]
        story.append(Paragraph(
            "鲁棒性回答“准时概率是多少”，报价还要回答“due 要往后留多少”。把全部订单 due "
            "统一后移 B min，用同一组 500 次配对扰动重跑，线性插值 90%/95% 全单准时对应的最小 B。", body))
        story.append(Paragraph(
            f"0 缓冲时 EDD {pb['zero_buffer_edd_pct']:.1f}%、平衡 {pb['zero_buffer_balanced_pct']:.1f}%。"
            f"要做到 90% 全单准时，EDD 约留 {t90['edd_buffer_min']:.1f} min，平衡要 "
            f"{t90['balanced_buffer_min']:.1f} min；95% 分别是 {t95['edd_buffer_min']:.1f} / "
            f"{t95['balanced_buffer_min']:.1f} min。同样服务水平，EDD 在 90%/95% 少留 "
            f"{t90['saving_vs_balanced_min']:.1f}/{t95['saving_vs_balanced_min']:.1f} min。", body))
        rows = [["服务水平", "EDD 缓冲", "平衡序列缓冲", "EDD 少留"]]
        for t in (t90, t95):
            rows.append([f"{t['target_pct']:.0f}%", f"{t['edd_buffer_min']:.1f} min",
                         f"{t['balanced_buffer_min']:.1f} min", f"{t['saving_vs_balanced_min']:.1f} min"])
        story.append(data_table(rows, [40, 42, 48, 40]))
        story.append(Paragraph("全单准时概率 vs due 缓冲（500 次配对 Monte Carlo）", h3))
        rows = [["due 缓冲 min", "EDD", "平衡序列"]]
        for x in promise["curve"]:
            if x["buffer_min"] in (0, 5, 10, 15, 20, 25, 30, 60):
                rows.append([f"{x['buffer_min']:.0f}", f"{x['edd_on_time_pct']:.1f}%",
                             f"{x['balanced_on_time_pct']:.1f}%"])
        story.append(data_table(rows, [50, 45, 52]))
        story.append(Paragraph(
            "结论：先改序列，再谈加 due 缓冲。缓冲是报价参数，不是实际排产松弛；它没有转成库存、"
            "加班或产能成本。概率来自 500 次演示分布，样本误差约 ±2 个百分点，不能直接当合同 SLA。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 所有订单 due 统一后移，订单、数量、换型矩阵结构不变；没有把缓冲转成库存/加班/产能成本。", bullet))
        story.append(Paragraph("• 节拍/换型/到料分布是演示假设；换真实数据后要重跑；全单准时是 trial 内所有订单均不晚于 due。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/promise_buffer.json / .csv；看板“交期承诺缓冲 · 先改序列，再谈加缓冲”区块；只读 /api/v1/promise-buffer。", small))

    ctp = mes.get("ctp_quote", {}) if mes else {}
    if ctp.get("curve"):
        story.append(PageBreak())
        story.append(Paragraph("交期承诺卡：511 min 完工不等于 540 min 能承诺", h2))
        q = ctp["quote"]
        det = ctp["deterministic"]
        req = ctp["requested_service"]
        t90 = ctp["thresholds"]["target_90"]
        t95 = ctp["thresholds"]["target_95"]
        story.append(Paragraph(
            "前面回答“底座计划要留多少缓冲”，客户真正问的是“新单能不能按这个 due 接”。"
            "默认询单 PLATE-01 / 450 件 / due 540 min；按推荐平衡序列、不插队排在既有 4 单之后；"
            "3 个连续班次，每班 384 min 可用；500 次配对扰动。", body))
        rows = [["口径", "数值"],
                ["确定性开工 / 完工", f"480.0 / {det['inquiry_end_min']:.1f} min"],
                ["离请求 due 的余量", f"{det['inquiry_slack_min']:.1f} min"],
                ["540 min 的全单准时", f"{req['inquiry_on_time_pct']:.1f}%"],
                ["P50 / P95 完工", f"{req['inquiry_end_p50_min']:.1f} / {req['inquiry_end_p95_min']:.1f} min"],
                ["90% / 95% 服务 due", f"{t90['due_min']:.1f} / {t95['due_min']:.1f} min"],
                ["5 min 档建议报到", f"{q['recommended_due_min']} min（+{q['gap_vs_requested_min']:.0f} min，"
                                     f"实测 {t90['service_at_recommended_pct']:.1f}%）"]]
        story.append(data_table(rows, [62, 100]))
        story.append(Paragraph("due 扫描（新单 / 既有订单的全单准时）", h3))
        rows = [["due min", "新单准时", "既有订单准时", "新单 P50 完工"]]
        for x in ctp["curve"]:
            if x["due_min"] in (520, 540, 560, 580, 600, 610, 620, 640):
                rows.append([f"{x['due_min']:.0f}", f"{x['inquiry_on_time_pct']:.1f}%",
                             f"{x['existing_on_time_pct']:.1f}%", f"{x['inquiry_end_p50_min']:.1f}"])
        story.append(data_table(rows, [36, 38, 43, 45]))
        story.append(Paragraph(
            f"结论：确定性完工 {det['inquiry_end_min']:.1f} min 看似有 {det['inquiry_slack_min']:.1f} min 余量，"
            f"但 540 min 只有 {req['inquiry_on_time_pct']:.1f}% 全单准时；90% 服务要报到 "
            f"{t90['due_min']:.1f} min。新单接在既有 4 单之后，会继承底座计划的尾部波动；"
            "承诺要从服务曲线取，不能从单点完工取。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 新单不插队；插队/急单要另算对既有订单的挤占；物料按齐套处理。", bullet))
        story.append(Paragraph("• 3 班连续窗口，不含加班/外协；扰动是演示假设，500 次样本误差约 ±2 个百分点，不是合同 SLA。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/ctp_quote.json / .csv；看板“交期承诺卡 · 511 min 完工不等于 540 min 能承诺”区块；只读 /api/v1/ctp-quote。", small))

    insertion = mes.get("insertion_cost", {}) if mes else {}
    if insertion.get("positions"):
        story.append(PageBreak())
        story.append(Paragraph("插单代价卡：480 min 急单要牺牲谁", h2))
        ic = insertion["comparison"]
        story.append(Paragraph(
            "客户把同一张 450 件 PLATE-01 提前到 due 480 min，既有 4 单已经承诺。"
            "把新单插到推荐平衡序列的 5 个位置，比较确定性延期与 500 次扰动下的服务率。", body))
        rows = [["策略", "新单延期", "既有延期单数", "既有延期分钟", "新单准时", "既有准时"]]
        for x in insertion["positions"]:
            d, r = x["deterministic"], x["robust"]
            rows.append([x["label"], f"{d['inquiry_late_min']:.1f}", str(d["existing_late_orders"]),
                         f"{d['existing_late_min']:.1f}", f"{r['inquiry_on_time_pct']:.1f}%",
                         f"{r['existing_on_time_pct']:.1f}%"])
        story.append(data_table(rows, [36, 24, 26, 28, 24, 24]))
        story.append(Paragraph(
            f"不插队最早 {ic['no_harm_due_min']:.1f} min 完工，due 480 必然晚 "
            f"{ic['gap_vs_requested_min']:.1f} min，但既有 4 单保持 0 延期；同族插在 003 后"
            f"能省 {ic['same_family_setup_saving_min']:.1f} min 换型、新单 "
            f"{ic['same_family']['inquiry_on_time_pct']:.1f}% 准时，代价是 WO-004 延 "
            f"{ic['same_family']['existing_late_min']:.1f} min、既有订单准时率降到 "
            f"{ic['same_family']['existing_on_time_pct']:.1f}%。", body))
        story.append(Paragraph(
            "结论：Pareto 只有两个选择——保新单（003 后）或保既有订单（队尾）。"
            "due 480 与“既有 0 延期”不能同时成立；急单要先说牺牲谁。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 新单整单插入，不拆批、不加班、不外协；既有订单不重谈 due。", bullet))
        story.append(Paragraph("• 3 班连续窗口；500 次演示分布，样本误差约 ±2 个百分点，不是合同 SLA。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/insertion_cost.json / .csv；看板“插单代价卡 · 480 min 急单要牺牲谁”区块；只读 /api/v1/insertion-cost。", small))

    material = mes.get("material_promise", {}) if mes else {}
    if material.get("curve"):
        story.append(PageBreak())
        story.append(Paragraph("来料承诺窗口：提前到料也买不到 90%", h2))
        mc, md = material["comparison"], material["deterministic"]
        story.append(Paragraph(
            "前面几张承诺卡都假设物料齐套。把通用料到货中心从 220 min 扫到 340 min，"
            "叠加 5% 节拍、8% 换型与 ±25 min 到料扰动，500 次配对仿真，看全单准时。", body))
        rows = [["到料中心 min", "全单准时", "平均等待", "P95 等待", "P95 延期"]]
        for x in material["curve"]:
            rows.append([f"{x['center_min']:.0f}", f"{x['on_time_pct']:.1f}%",
                         f"{x['avg_wait_min']:.1f}", f"{x['p95_wait_min']:.1f}",
                         f"{x['p95_late_min']:.1f}"])
        story.append(data_table(rows, [36, 38, 35, 35, 35]))
        story.append(Paragraph(
            f"标称 {material['material']['nominal_center_min']} min 到料，确定性 0 延期、物料等待 "
            f"{md['nominal']['material_wait_min']:.0f} min；加扰动后全单准时只有 "
            f"{mc['nominal_on_time_pct']:.1f}%。把到料中心提前到 {mc['best_center_min']:.0f} min，"
            f"准时率最高 {mc['best_on_time_pct']:.1f}%（+{mc['delta_best_vs_nominal_pct']:.1f} 个百分点），"
            f"仍不到 90%。确定性 0 延期最晚到料 {md['latest_zero_late_receipt_min']} min，"
            f"只比标称多 {md['buffer_vs_nominal_min']} min。", body))
        story.append(Paragraph(
            "结论：来料提前是必要条件，不是充分条件。物料的边际贡献被节拍与换型波动吃掉；"
            "要 90% 承诺，必须同时改排产顺序或加交期缓冲，单靠催供应商不够。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 单班 384 min，不排第二班、不加班、不外协；只模拟一种通用料。", bullet))
        story.append(Paragraph("• 到料 ±25 min 是演示假设，不是供应商实测分布；500 次样本误差约 ±2 个百分点，不是供应商考核或合同 SLA。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/material_promise.json / .csv；看板“来料承诺窗口 · 提前到料也买不到 90%”区块；只读 /api/v1/material-promise。", small))

    rework = mes.get("rework_promise", {}) if mes else {}
    if rework.get("cases"):
        story.append(PageBreak())
        story.append(Paragraph("返修清尾：良品口径没算的第二块产能", h2))
        rd = rework["cases"][2]
        th = rework["thresholds"]
        story.append(Paragraph(
            "良品口径只算“投 5,218 件出 5,100 件”，没算返修件还要占用返修工位。"
            "baseline 143 件里 3 件返修（2.1%），按 5,218 件投放折算 110 件返修；"
            "扫描 2/3/4/6 min/件的返修节拍。", body))
        rows = [["返修 min/件", "负荷 min", "班内可做件", "缺口件", "判定"]]
        for x in rework["cases"]:
            rows.append([f"{x['rework_min_per_pc']:.0f}", f"{x['load_min']:.1f}",
                         str(x["capacity_units_per_shift"]), str(x["short_units"]),
                         "可行" if x["fit_in_shift"] else f"超班 {x['over_min']:.1f}"])
        story.append(data_table(rows, [40, 40, 36, 30, 44]))
        story.append(Paragraph(
            f"4 min/件、单工位要 {rd['load_min']:.0f} min，比 384 min 多 {rd['over_min']:.0f} min，"
            f"单班清不完。单工位要压进班内：返修节拍 ≤{th['max_rework_min_per_pc']:.2f} min/件，"
            f"或返修率 ≤{th['max_rework_share_pct']:.2f}%，否则至少 "
            f"{th['stations_needed_at_4min']} 个返修工位。4 min/件、2 个工位时每工位 "
            f"{rework['two_station_at_4min']['per_station_load_min']:.0f} min，可清完。", body))
        story.append(Paragraph(
            "结论：返修不是免费的。它不占主线投放，但占第二块产能和交期尾部；"
            "良品承诺不只要报投放和 FPY，还要报返修工位。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 返修工位独立于主单元，不回到主线重排；返修件数按 3/143 线性外推。", bullet))
        story.append(Paragraph("• 不建模返修失败、二次报废与批次集中返修；返修节拍是扫描参数，不是设备实测；清尾时间是工作量下界，不是排程仿真。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/rework_promise.json / .csv；看板“返修清尾 · 良品口径没算的第二块产能”区块；只读 /api/v1/rework-promise。", small))

    maint = mes.get("maintenance_window", {}) if mes else {}
    if maint.get("positions"):
        story.append(PageBreak())
        story.append(Paragraph("计划维护窗口：30 min 插在哪不伤交期", h2))
        me, mt, md = maint["early"], maint["tail"], maint["dual_early"]
        story.append(Paragraph(
            f"单资源预齐套方案 {maint['base']['single_wall_clock_min']:.1f} min，班内只剩 "
            f"{maint['base']['single_slack_min']:.1f} min。把 30 min 计划维护插到不同位置，"
            "比较延期与班后时间；再扫 10–45 min 维护时长。", body))
        rows = [["维护起点 min", "延期单", "延期 min", "末单 min", "班后 min"]]
        for x in maint["positions"]:
            rows.append([f"{x['at_min']:.0f}", str(x["late_orders"]), f"{x['late_min']:.1f}",
                         f"{x['wall_clock_min']:.1f}", f"{x['overtime_min']:.1f}"])
        story.append(data_table(rows, [40, 28, 30, 34, 32]))
        story.append(Paragraph(
            f"30 min 维护插在 0–240 min，WO-DEMO-003（due 300）被拖晚 {me['late_min']:.0f} min；"
            f"插到紧单完工后的 {maint['clean_start_min']} min 才 0 延期，但末单 "
            f"{mt['wall_clock_min']:.1f} min，班后 {mt['overtime_min']:.1f} min。"
            "45 min 维护即使放尾段也把 WO-DEMO-004 拖晚 4.7 min；"
            f"双资源同时停 30 min 仍 0 延、末单 {md['wall_clock_min']:.1f} min。", body))
        story.append(Paragraph(
            "结论：维护窗口不是随便插。单资源没有 30 min 空档：排在紧单之后吃 25.7 min 班后，"
            "或用第二台吸收。维护计划必须和班次承诺一起排。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 维护窗内单元完全停机，不并行换型/首件；维护时长是计划值，不含备件等待与维修超时。", bullet))
        story.append(Paragraph("• 双资源同停是保守口径；不建模维护后的精度恢复、故障率下降与 PdM 收益；不回写 PLC。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/maintenance_window.json / .csv；看板“计划维护窗口 · 30 min 插在哪不伤交期”区块；只读 /api/v1/maintenance-window。", small))

    matq = mes.get("material_quantity", {}) if mes else {}
    if matq.get("cases"):
        story.append(PageBreak())
        story.append(Paragraph("物料数量门：按 BOM 买够，不等于能交够良品", h2))
        th = matq["thresholds"]
        story.append(Paragraph(
            f"采购按“订单 5,100 + 安全库存 200 − 期初 4,100 = {th['bom_receipt_qty']:,} 套”下单；"
            f"但良品口径要投 {matq['source']['placed_required']:,} 件。扫描到料数量，"
            "看订单满足率与安全库存余量。", body))
        rows = [["到料套数", "可用总数", "良品缺口", "满足率", "安全库存剩余", "交满"]]
        for x in matq["cases"]:
            rows.append([f"{x['receipt_qty']:,}", f"{x['available_qty']:,}",
                         str(x["short_good_qty"]), f"{x['fill_rate_pct']:.1f}%",
                         str(x["safety_remaining_qty"]), "是" if x["meets_good_demand"] else "否"])
        story.append(data_table(rows, [34, 34, 30, 28, 34, 20]))
        story.append(Paragraph(
            f"按 BOM 买 {th['bom_receipt_qty']:,} 套，订单能交满，但安全库存从 200 降到 "
            f"{th['safety_at_bom_qty']}，吃掉 {th['safety_used_at_bom_qty']} 套。"
            f"要保住 200 套安全库存，到料须 ≥{th['receipt_for_full_safety_qty']:,} 套；"
            f"不保安全库存、只保订单，最低 {th['receipt_for_order_only_qty']:,} 套；"
            f"低于这个数才开始缺交，1,000 套时少交约 116 件、满足率 97.7%。", body))
        story.append(Paragraph(
            "结论：按 BOM 买够≠按良品口径买够。采购数量要把 FPY 与换型首件废料算进去；"
            "1,200 套是数量账刚好，不是安全库存不动的可承诺量。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只算数量账，不做到货时间；到货晚到另见来料承诺窗口。", bullet))
        story.append(Paragraph("• 假设来料全部可用，不建模来料不良、批次拒收、替代料与补货提前期；缺交按 FPY 线性折算；不回写 ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/material_quantity.json / .csv；看板“物料数量门 · 按 BOM 买够，不等于能交够良品”区块；只读 /api/v1/material-quantity。", small))

    qg = mes.get("quality_gate_staffing", {}) if mes else {}
    if qg.get("cases"):
        story.append(PageBreak())
        story.append(Paragraph("AOI 质量门：AI 初筛之后还要几个人", h2))
        c = qg["action_counts"]
        story.append(Paragraph(
            f"质量门回放 626 件：PASS 527、REVIEW {qg['source']['review']}、"
            f"REJECT {qg['source']['reject']}、ESCAPE {qg['source']['escape']}。"
            f"把比例外推到 {qg['source']['units']:,} 件：REVIEW {c['review']} 次、"
            f"REJECT {c['reject']} 次、ESCAPE {c['escape']} 次。", body))
        rows = [["口径", "人工 min", "复核员", "利用率", "单人可完成"]]
        for x in qg["cases"]:
            rows.append([x["label"], f"{x['load_min']:.1f}", str(x["staff_required"]),
                         f"{x['utilization_pct']:.1f}%", "是" if x["fits_one_shift"] else "否"])
        story.append(data_table(rows, [78, 38, 30, 30, 32]))
        rows = [["复判节拍", "人工 min", "复核员", "利用率"]]
        for x in qg["sensitivity"]:
            rows.append([x["label"], f"{x['load_min']:.1f}", str(x["staff_required"]),
                         f"{x['utilization_pct']:.1f}%"])
        story.append(data_table(rows, [58, 42, 34, 34]))
        story.append(Paragraph(
            "只复判 REVIEW（2 min/件）要 686 min、至少 2 人；加上拒收确认（1 min/件）要 "
            "1,102 min、3 人；再加逃逸追溯（5 min/件）要 1,347 min、4 人。复判 1/2/3 min 时，"
            "含拒收与逃逸的总负荷为 1,004/1,347/1,690 min，需要 3/4/5 人。", body))
        story.append(Paragraph(
            "结论：AI 质量门不是无人门。检测结论要变成放行速度，必须同时配复判、拒收确认与"
            "逃逸追溯的人工产能；否则 REVIEW 会堆在队列里，AI 的召回率换不来交付。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 5,100 件是与主案例对齐的批量口径，不代表 AOI 线实际产能或实际板数。", bullet))
        story.append(Paragraph("• 比例来自 626 件 OOF 回放，不是产线抽检；2/1/5 min per pc 是扫描参数，不是工时实测。", bullet))
        story.append(Paragraph("• 不含批次采样、复判升级、客户沟通与返工；不建模复核员技能差异、交接与疲劳。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/quality_gate_staffing.json / .csv；看板“AOI 质量门 · AI 初筛之后还要几个人”区块；只读 /api/v1/quality-gate-staffing。", small))

    tp = mes.get("teep_capacity", {}) if mes else {}
    if tp.get("scan"):
        story.append(PageBreak())
        story.append(Paragraph("TEEP：OEE 94.6% 之外，24.4% 的班次去哪了", h2))
        t, sm = tp["teep"], tp["single_machine"]
        story.append(Paragraph(
            f"OEE {t['oee_pct']:.1f}% 的分母是可用 384 min；TEEP 的分母是整班 480 min，"
            f"折算 {t['teep_pct']:.1f}%。单台做 5,100 件要 {sm['load_min']:.1f} min，"
            f"只差 {sm['over_min']:.1f} min；384 min 只能做 {sm['capacity_at_384_pcs']:,} 件，"
            f"差 {sm['short_at_384_pcs']} 件。", body))
        rows = [["项目", "min", "占整班"]]
        for label, value in (("计划停机", t["planned_stop_min"]),
                             ("可用率损失", t["availability_loss_min"]),
                             ("性能损失", t["performance_loss_min"]),
                             ("质量损失", t["quality_loss_min"]),
                             ("有效产出", t["productive_min"])):
            rows.append([label, f"{value:.1f}", f"{value/480*100:.1f}%"])
        story.append(data_table(rows, [70, 34, 34]))
        rows = [["计划停机", "可用", "超时", "单台可行", "TEEP", "产出能力", "缺口"]]
        for x in tp["scan"]:
            rows.append([f"{x['planned_stop_min']:.1f}", f"{x['available_min']:.1f}",
                         f"{x['over_min']:.1f}", "是" if x["single_feasible"] else "否",
                         f"{x['teep_pct']:.1f}%", f"{x['output_capacity_pcs']:,}",
                         str(x["short_pcs"])])
        story.append(data_table(rows, [30, 28, 24, 28, 24, 30, 20]))
        story.append(Paragraph(
            "结论：单台只差 12.6 min，不必先买第二台。把计划停机从 96 min 压到 83.4 min"
            "（例如班前点检并行化 10 min + 班中休息有人值守 2.6 min，示例不是承诺），"
            "单台就能吃下 5,100 件；压到 80 min 还有 44 件余量。OEE 94.6% 不是整班利用率 "
            "94.6%，TEEP 75.7% 才回答班次日历时间有多少变成良品。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• TEEP 用 baseline OEE 比例外推；压停机后 OEE 是否保持，要用实际班次验证。", bullet))
        story.append(Paragraph("• 计划停机 96 min 是 20/36/20/20 的演示拆分，不是工时实测；保养压缩受安全与设备条件约束。", bullet))
        story.append(Paragraph("• 5,100 件按订单件计，未叠加 FPY 与返修；买第二台的资本账不在本模块。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/teep_capacity.json / .csv；看板“TEEP · OEE 94.6% 之外，24.4% 的班次去哪了”区块；只读 /api/v1/teep-capacity。", small))

    mx = mes.get("mix_capacity", {}) if mes else {}
    if mx.get("scenarios"):
        story.append(PageBreak())
        story.append(Paragraph("产品组合产能：同样 5,100 件，换组合就差 46.2 min", h2))
        r = mx["range"]
        story.append(Paragraph(
            f"固定 5,100 件、单班 384 min，只换产品组合：纯运行时间从 {r['run_min_min']:.1f} min "
            f"摆到 {r['run_min_max']:.1f} min，差 {r['run_swing_min']:.1f} min。", body))
        rows = [["组合", "运行 min", "换型 min", "负荷 min", "余量", "超时", "单班可行"]]
        for x in mx["scenarios"]:
            rows.append([x["label"], f"{x['run_min']:.1f}", f"{x['setup_min']:.1f}",
                         f"{x['load_min']:.1f}", f"{x['slack_min']:.1f}",
                         f"{x['over_min']:.1f}", "是" if x["fits"] else "否"])
        story.append(data_table(rows, [62, 24, 22, 22, 18, 18, 22]))
        story.append(Paragraph(
            "当前组合按最优换型顺序（P02→P02→P03→P01）负荷 376.6 min、只余 7.4 min；"
            "全 PLATE-02 加厚板即使不换型也要 384.8 min、超 0.8 min；全 PLATE-03 薄板只要 "
            "338.6 min、余 40.4 min。订单排产推荐序列因 due 为 379.7 min，两者差 3.1 min "
            "是排序目标不同。", body))
        story.append(Paragraph(
            "结论：接单不能只看总件数，要先看产品组合。同样 5,100 件，全薄板能余 40 min，"
            "全加厚板连单班都装不下；组合摆幅 46.2 min，比 TEEP 的 12.6 min 缺口大 3 倍。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只算单班、齐套、无延期；不建模多班、加班、插单与 due。", bullet))
        story.append(Paragraph("• 换型按 6 min 基数 + 产品对附加分钟，顺序取枚举最优；实际换型受人员与程序验证影响。", bullet))
        story.append(Paragraph("• 5,100 件按订单件计，未叠加 FPY 与返修；cycle_time 是演示变体，不是实测；不接报价与毛利率。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/mix_capacity.json / .csv；看板“产品组合产能 · 同样 5,100 件，差 46.2 min”区块；只读 /api/v1/mix-capacity。", small))

    ev = mes.get("evidence_length", {}) if mes else {}
    if ev.get("sample_scan"):
        story.append(PageBreak())
        story.append(Paragraph("验收证据长度：600 s 能把 OEE 94.6% 说到多准", h2))
        it = ev["interval"]
        story.append(Paragraph(
            f"600 s baseline 只做了 {ev['source']['n']} 件、{ev['source']['good']} 良品，"
            f"FPY {ev['source']['fpy_pct']:.1f}%。Wilson 95% 区间：FPY "
            f"{it['fpy_low_pct']:.1f}–{it['fpy_high_pct']:.1f}%，半宽 ±{it['fpy_half_width_pp']:.2f} pp；"
            f"把质量项乘回 OEE，区间 {it['oee_low_pct']:.1f}–{it['oee_high_pct']:.1f}%，"
            f"半宽 ±{it['oee_half_width_pp']:.2f} pp。", body))
        rows = [["FPY 误差目标", "样本件数", "分钟", "等效班次"]]
        for x in ev["sample_scan"]:
            rows.append([f"±{x['margin_pp']:.2f} pp", f"{x['sample_pcs']:,}",
                         f"{x['minutes']:.0f}", f"{x['shifts']:.2f}"])
        story.append(data_table(rows, [45, 40, 30, 34]))
        story.append(Paragraph(
            "结论：600 s 验收只能证明“大约 91–96%”，不能证明 94.6% 这个点值。要报一位小数，"
            "至少 790 件 / 55 min；要 ±0.5 pp 要 3,157 件 / 221 min。项目保留 600 s baseline，"
            "但报告必须同时给区间，不能拿点值当承诺。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只对质量项（140/143）做区间；可用率、性能来自时间账，未计入抽样误差。", bullet))
        story.append(Paragraph("• Wilson 区间假设过程稳定、无趋势、无批次相关性；真实产线要按班次/批次分层。", bullet))
        story.append(Paragraph("• 样本件数按当前 FPY 与节拍外推，不是承诺；600 s 仍是筛选测试，不替代 FAT/SAT 与 SPC。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/evidence_length.json / .csv；看板“验收证据长度 · 600 s 能把 OEE 94.6% 说到多准”区块；只读 /api/v1/evidence-length。", small))

    rl = mes.get("release_policy", {}) if mes else {}
    if rl.get("policies"):
        story.append(PageBreak())
        story.append(Paragraph("释放策略与在制：一次投 4 单，平均在制 2,530 件", h2))
        story.append(Paragraph(
            "同一推荐序列、同一设备节拍、makespan 399.7 min、0 延期，只改释放时点；"
            "WIP 按“已释放未完工”计，加工期间线性消耗。", body))
        rows = [["策略", "峰值 WIP", "平均 WIP", "WIP-time", "平均排队", "延期单"]]
        for x in rl["policies"]:
            rows.append([x["label"], f"{x['peak_wip_pcs']:,}", f"{x['avg_wip_pcs']:,.0f}",
                         f"{x['wip_time_pcs_min']:,.0f}", f"{x['avg_queue_wait_min']:.1f}",
                         str(x["late_orders"])])
        story.append(data_table(rows, [62, 30, 30, 34, 28, 20]))
        story.append(Paragraph(
            "一次投放把 4 单全部变成“已释放未完工”，平均在制 2,530 件；CONWIP=2 只能降 "
            "41.6%，第二单仍在排队；逐单开工投放降到 656 件、降 74.1%，节拍和交期不变。", body))
        story.append(Paragraph(
            "结论：单机串行时，释放策略不改节拍，只改在制。一次投放让平均 2,530 件在线上等；"
            "逐单开工投放降到 656 件。代价是物料、程序、夹具必须在开工时已就绪，"
            "任一延迟会把等待转成停线。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• WIP 按“已释放未完工”计，加工期间线性消耗；不是财务库存或在制品估值。", bullet))
        story.append(Paragraph("• 开工投放要求物料/程序/夹具就绪；本模块不建模释放延迟、批次追溯、FIFO、质量隔离与仓储空间。", bullet))
        story.append(Paragraph("• 单机串行；多机/并行工位下结论会变；不回写 MES。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/release_policy.json / .csv；看板“释放策略 · 一次投 4 单，平均在制 2,530 件”区块；只读 /api/v1/release-policy。", small))

    roi = mes.get("capacity_roi", {}) if mes else {}
    if roi.get("cases"):
        story.append(PageBreak())
        story.append(Paragraph("产能投资回收：第二台 49.7 个月，先压停机 1.8 个月", h2))
        story.append(Paragraph(
            "单台 384 min/班、858 UPH、4 次换型共 40 min，容量 4,919 件/班；需求 5,100 件，差 181 件。"
            "把两条路放进同一投资口径（45 万设备、2.7 万/年维护、3 元/件毛利、250 天/年，均为演示假设）。", body))
        rows = [["选项", "投入", "增量", "年净贡献", "回收期"]]
        for x in roi["cases"]:
            rows.append([x["label"], f"{x['capex_cny']/10000:.1f} 万",
                         f"{x['incremental_pcs_per_shift']} 件/班",
                         f"{x['annual_net_cny']/10000:.1f} 万",
                         f"{x['payback_months']:.1f} 个月"])
        story.append(data_table(rows, [78, 34, 34, 34, 30]))
        story.append(Paragraph(
            "第二台设备 96% 时间闲置，只为补 181 件/班，回收 49.7 个月；TEEP 里的班前点检并行与班中有人值守"
            "回收 12.6 min，投入按 2 万演示，回收 1.8 个月。单班下第二台要进 24 个月，需求需超过 "
            "5,255 件/班（比单台多 336 件）；当前只多 181 件，不够。", body))
        d_rows = [["需求件/班", "增量件/班", "回收月", "≤24 个月"]]
        for x in roi["demand_scan"][:5]:
            d_rows.append([f"{x['demand_per_shift']:,}", f"{x['incremental_pcs_per_shift']:,}",
                           f"{x['payback_months']:.1f}", "是" if x["within_24m"] else "否"])
        story.append(data_table(d_rows, [46, 40, 32, 34]))
        story.append(Paragraph(
            "毛利敏感性（当前 5,100 件）：1 元/件约 296 个月、2 元 85.0 个月、3 元 49.7 个月、"
            "4 元 35.1 个月、5 元 27.1 个月。", body))
        story.append(Paragraph(
            "结论：当前需求下先压计划停机，不先买第二台。第二台只在需求跨过 5,255 件/班或毛利足够高时才成立。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 45 万设备、2.7 万维护、3 元/件毛利、250 天、2 万停机改善投入都是演示假设，不是报价。", bullet))
        story.append(Paragraph("• 只算增量产能贡献，不含税、折旧、融资、厂房、人员、营运资金与 ramp-up；不是完整 NPV/IRR。", bullet))
        story.append(Paragraph("• 第二台按同 UPH、同换型、独立运行估算；不建模线平衡、上下料共用与故障相关性；不回写 MES/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/capacity_roi.json / .csv；看板“产能投资回收 · 第二台 49.7 个月，先压停机 1.8 个月”区块；只读 /api/v1/capacity-roi。", small))

    ml = mes.get("min_lot", {}) if mes else {}
    if ml.get("products"):
        story.append(PageBreak())
        story.append(Paragraph("最小批量：换型 10 min 等于 143 件", h2))
        story.append(Paragraph(
            "换型不占料、不占人，但占掉本可以出件的产能。把换型分钟按 incoming 产品的 UPH 折成件数，"
            "就是小单要跨过的门槛（演示毛利 3 元/件）。", body))
        rows = [["产品", "UPH", "10 min 门槛", "机会成本"]]
        for x in ml["products"]:
            rows.append([f"{x['product']} {x['name']}", f"{x['uph']:.1f}",
                         f"{x['break_even_pcs']} 件", f"{x['opportunity_cny']:.0f} 元"])
        story.append(data_table(rows, [78, 30, 38, 38]))
        story.append(Paragraph("同样 100 件，换型时间不同，结论会翻：", body))
        crows = [["样例", "换型", "门槛", "毛利", "机会成本", "净贡献"]]
        for x in ml["cases"]:
            crows.append([x["label"], f"{x['setup_min']} min", f"{x['break_even_pcs']}",
                          f"{x['contribution_cny']:.0f}", f"{x['setup_opportunity_cny']:.0f}",
                          f"{x['net_cny']:.0f}"])
        story.append(data_table(crows, [86, 26, 26, 24, 28, 28]))
        story.append(Paragraph(
            "100 件 PLATE-01 从 PLATE-02 换 8 min，门槛 115 件，净 -45 元；"
            "100 件 PLATE-02 从 PLATE-03 换 5 min，门槛 67 件，净 +99 元。"
            "同样 100 件，5 min 能接、8 min 不能接；当前 600 件远高于门槛。", body))
        srows = [["换型", "PLATE-01", "PLATE-02", "PLATE-03"]]
        for x in ml["setup_sensitivity"]:
            srows.append([f"{x['setup_min']} min", f"{x['p01_break_even']}",
                          f"{x['p02_break_even']}", f"{x['p03_break_even']}"])
        story.append(data_table(srows, [40, 42, 42, 42]))
        story.append(Paragraph(
            "结论：换型 10 min 的机会成本是 133–151 件；少量多品种的小单，先看换型时间，不要只看单价。"
            "换型压到 5 min，门槛减半到 67–76 件。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 3 元/件是演示毛利，不是客户价格或成本；只算换型占用的产能机会成本。", bullet))
        story.append(Paragraph("• 不含材料、人工、能耗、质量损失；假设需求足够填满被换型占掉的产能。", bullet))
        story.append(Paragraph("• 不建模首件废料、学习曲线、批量折扣、交期溢价与插单竞争；不回写 MES/ERP。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/min_lot.json / .csv；看板“最小批量 · 换型 10 min 等于 143 件”区块；只读 /api/v1/min-lot。", small))

    lp = mes.get("loss_portfolio", {}) if mes else {}
    if lp.get("levers"):
        story.append(PageBreak())
        story.append(Paragraph("OEE 损失回收顺序：先停机，再性能", h2))
        story.append(Paragraph(
            "整班 480 min、OEE 94.6%，把四块损失按 858 UPH 折成件数，再按 12 个月回本反推改善报价上限"
            "（演示毛利 3 元/件、250 天/年）。", body))
        rows = [["杠杆", "损失 min", "可回收件/班", "年贡献", "12 个月报价上限"]]
        for x in lp["levers"]:
            rows.append([x["label"], f"{x['loss_min']:.1f}", f"{x['recovered_pcs_per_shift']}",
                         f"{x['annual_contribution_cny']/10000:.1f} 万",
                         f"{x['max_capex_12m_cny']/10000:.1f} 万"])
        story.append(data_table(rows, [86, 30, 34, 30, 44]))
        story.append(Paragraph(
            "四块合计 478 件/班、35.9 万/年。计划停机 12.6 min 是最大可回收项，约 180 件/班；"
            "性能损失 8.9 min 约 128 件；质量损失 7.8 min 约 111 件；可用率损失只有 4.1 min、约 59 件。", body))
        story.append(Paragraph(
            "结论：先做计划停机，再谈性能；质量和可用率按报价上限决定，不按感觉排序。"
            "报价低于表中上限，12 个月内回本；高于上限，回收期超过 12 个月。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 3 元/件是演示毛利；只算增量产能贡献，不含材料、人工、能耗、质量成本与税。", bullet))
        story.append(Paragraph("• 计划停机 12.6 min 来自 TEEP 演示拆分；性能/质量/可用率损失由 600 s baseline 比例外推到 480 min。", bullet))
        story.append(Paragraph("• 假设回收的每一分钟都能卖出对应件数；报价上限只按 12 个月简单回本，不含维护、折旧、融资、ramp-up 与风险。", bullet))
        story.append(Paragraph("• 四块损失独立可加；实际改善可能互相挤占（例如提节拍后质量下降）。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/loss_portfolio.json / .csv；看板“OEE 损失回收顺序 · 先停机，再性能”区块；只读 /api/v1/loss-portfolio。", small))

    fr = mes.get("data_freshness", {}) if mes else {}
    if fr.get("layers"):
        story.append(PageBreak())
        story.append(Paragraph("数据新鲜度：看板 5 s = 72 件", h2))
        story.append(Paragraph(
            "同一事件在不同层的最长可见延迟，按 858 UPH 折成“可能已经流过的件数”（封顶单班 5,100 件）。", body))
        rows = [["层", "周期", "可能流过件数", "占整班", "用途", "能停机"]]
        for x in fr["layers"]:
            rows.append([x["label"], x["period_label"], f"{x['max_stale_pieces']:,}",
                         f"{x['share_of_shift_pct']:.2f}%", x["decision"],
                         "是" if x["can_stop_line"] else "否"])
        story.append(data_table(rows, [62, 26, 38, 28, 30, 20]))
        story.append(Paragraph(
            "控制层 10 ms 最多 1 件；看板 5 s 已经 72 件；historian 60 s 858 件；班报是整班。"
            "控制层与信息层差 3 个数量级：PLC 与看板相差 500 倍，与 historian 相差 6,000 倍。", body))
        story.append(Paragraph(
            "结论：“实时”不是一个词，是一个分层指标。安全/联锁必须在安全回路或安全 PLC；"
            "MES/看板只做监督、追溯与复盘，不能拿 5 s 刷新的页面做停机或放行判断。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 10 ms 是配置扫描周期，不是实测端到端时延；网络抖动、broker 排队、浏览器渲染都未计入。", bullet))
        story.append(Paragraph("• 件数按 858 UPH 线速折算并封顶单班 5,100 件；实际停机/降速时会少。", bullet))
        story.append(Paragraph("• 5 s 看板、60 s historian 是演示配置，不是现场承诺；不是安全认证。", bullet))
        story.append(Paragraph("• 不建模时钟同步、丢包、重传与乱序；不回写 PLC/MES。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/data_freshness.json / .csv；看板“数据新鲜度 · 看板 5 s = 72 件”区块；只读 /api/v1/data-freshness。", small))

    we = mes.get("wip_exposure", {}) if mes else {}
    if we.get("policies"):
        story.append(PageBreak())
        story.append(Paragraph("在制暴露：WIP 2,530→656，隔离半径也降 74%", h2))
        story.append(Paragraph(
            "释放策略把平均 WIP 从 2,530 降到 656 件；同一组 WIP 折成质量围堵、追溯时间与资金占用"
            "（12 元/件、18%/年，演示假设）。", body))
        rows = [["策略", "平均 WIP", "隔离件数", "追溯 min", "库存价值", "年持有成本"]]
        for x in we["policies"]:
            rows.append([x["label"], f"{x['avg_wip_pcs']:,.0f}", f"{x['suspect_pcs']:,}",
                         f"{x['containment_min']:.0f}", f"{x['inventory_value_cny']:,.0f}",
                         f"{x['carrying_cost_cny_per_year']:,.0f}"])
        story.append(data_table(rows, [68, 32, 30, 28, 32, 34]))
        story.append(Paragraph(
            "平均 WIP 降 74.1%，质量隔离半径从 2,530 降到 656 件（少 1,874 件），"
            "追溯时间从 177 min 降到 46 min；但只释放 2.2 万资金、每年省 0.4 万利息。", body))
        story.append(Paragraph(
            "结论：释放策略的价值主要在质量围堵与异常响应，不在资金占用。"
            "用“省利息”给项目背书会低估它；用“隔离半径”才说到点上。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 12 元/件是演示单位成本（材料+已投入转换），不是财务在制品估值；18%/年是演示持有成本率。", bullet))
        story.append(Paragraph("• suspect_pcs 按平均 WIP 全量计入，是最坏情况；实际可按批次/时间窗缩小围堵。", bullet))
        story.append(Paragraph("• containment_min 按 858 UPH 折算的生产时间，不是实际追溯工时或墙钟时间。", bullet))
        story.append(Paragraph("• 只算在制，不含成品、在途、退货与客户端库存；不建模批次追溯粒度、隔离区容量与放行规则。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/wip_exposure.json / .csv；看板“在制暴露 · WIP 2,530→656，隔离半径也降 74%”区块；只读 /api/v1/wip-exposure。", small))

    cc = mes.get("decision_cockpit", {}) if mes else {}
    if cc.get("levers"):
        story.append(PageBreak())
        story.append(Paragraph("经营决策总控台：只差 181 件，先压停机", h2))
        story.append(Paragraph(
            "前 33 个增量各算各的账，缺一张“到底先改哪个”的总表。总控台先诊断主约束，"
            "再把 8 个杠杆放进同一张回收期排序表，并显式去重。", body))
        rows = [["#", "杠杆", "档位", "增量", "年收益", "投入", "回收月"]]
        tier_label = {"now": "立即", "this_year": "本年度", "watch": "观察", "enabler": "使能"}
        for x in cc["levers"]:
            gain = "—" if x["gain_value"] is None else f"{x['gain_value']} {x['gain_unit']}"
            rows.append([str(x["rank"]), x["label"], tier_label.get(x["tier"], x["tier"]),
                         gain,
                         "—" if x["annual_gain_cny"] is None else f"{x['annual_gain_cny']/10000:.1f} 万",
                         "—" if x["capex_cny"] is None else f"{x['capex_cny']/10000:.1f} 万",
                         "—" if x["payback_months"] is None else f"{x['payback_months']:.1f}"])
        story.append(data_table(rows, [8, 52, 18, 40, 20, 20, 16]))
        story.append(Paragraph("三条去重规则（总控台的核心，不是表格装饰）", h3))
        story.append(Paragraph("• 同一缺口只选一个：压停机补 180/181、1.8 个月；第二台补 181、49.7 个月。", bullet))
        story.append(Paragraph("• 同一计划停机不重复计：换型 10→5 min 的 20 min 本就含在计划停机 96 min 内。", bullet))
        story.append(Paragraph("• 产能收益封顶于缺口：四条合计 478 件，但需求只有 5,100 件，超出卖不掉，不能按 478×3×250 折钱。", bullet))
        sc_rows = [["需求 件/班", "缺口", "第二台回收月", "判断"]]
        for x in cc["scenarios"]:
            sc_rows.append([f"{x['demand_per_shift']:,}", f"{x['gap_pcs']:,}",
                            f"{x['second_machine_payback_months']:.1f}", x["verdict"]])
        story.append(Paragraph("需求情景：什么时候才该买第二台", h3))
        story.append(data_table(sc_rows, [26, 18, 24, 106]))
        story.append(Paragraph(
            "结论：先花 2 万压 12.6 min 停机，1.8 个月回本，缺口从 181 降到 1 件；"
            "买第二台要 49.7 个月，不是第一动作。产能杠杆的收益封顶于缺口——缺口填上后，"
            "再抠损失只对冲波动，不再新增贡献。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 需求 5,100 件/班、3 元/件毛利、单班 250 天/年是演示口径，换真实订单要重跑。", bullet))
        story.append(Paragraph("• 478 件是四条损失各自独立折算的上限，不是可叠加的承诺。", bullet))
        story.append(Paragraph("• 第二台回收期沿用 capacity_roi，不含税/折旧/融资/ramp-up；45 万是演示 capex。", bullet))
        story.append(Paragraph("• 只做单班、单产品族、无加班/外协/价格弹性；不替代排产器、财务模型或投资决策。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/decision_cockpit.json / .csv；看板“经营决策总控台”区块；只读 /api/v1/decision-cockpit。", small))

    lab = mes.get("cockpit_lab", {}) if mes else {}
    if lab.get("base"):
        story.append(PageBreak())
        story.append(Paragraph("交互版总控台：改三个数，结论跟着变", h2))
        story.append(Paragraph(
            "上一版总控台是一张固定表；这一版把需求、毛利、换型参数化，实时重排 8 个杠杆。"
            "固定表会过时，阈值不会。", body))
        th = lab["thresholds"]
        t_rows = [["阈值", "当前值", "怎么用"],
                  ["第二台 24 个月线", f"{th['second_24m_margin_cny']} 元/件",
                   "5,100 件/班时，毛利低于它，第二台 24 个月回不了本"],
                  ["压停机 12 个月线", f"{th['plan_12m_margin_cny']} 元/件",
                   "毛利低于它，连 2 万的压停机都不值得做"],
                  ["第二台需求拐点（3 元/件）", f"{th['demand_at_margin3_pcs']:,} 件/班",
                   "低于它先压停机，高于它第二台进 24 个月"]]
        story.append(data_table(t_rows, [44, 32, 98]))
        story.append(Paragraph("需求情景（毛利 3 元/件）", h3))
        sc_rows = [["需求 件/班", "缺口", "第一动作", "回收月"]]
        for x in lab["grid"]:
            if x["margin"] == 3.0:
                sc_rows.append([f"{x['demand']:,}", f"{x['gap']:,.0f}", x["top_label"],
                                "—" if x["payback_months"] is None else f"{x['payback_months']:.1f}"])
        story.append(data_table(sc_rows, [32, 22, 96, 24]))
        story.append(Paragraph(
            "规则很稳定：缺口 ≤478 件（四条损失可补范围）先压停机；超过 478 件才轮到第二台；"
            "毛利低于阈值时，连低成本动作都不做。变的只是参数，不是判断逻辑。", body))
        story.append(Paragraph(
            "交互页 out/industry40/cockpit_lab.html 是自包含单页，三个滑块在前端重算并重排表格，"
            "默认 5,100/3.0/10 与 Python 总控台同口径；只读 API /api/v1/cockpit-lab 返回 7×6=42 格决策网格。", small))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 容量按换型折算：10 min 基准 4,919 件/班，480 min/班线性扣减。", bullet))
        story.append(Paragraph("• 第二台增量按缺口封顶、年净扣 2.7 万维护；不含税/折旧/融资/ramp-up。", bullet))
        story.append(Paragraph("• 毛利 1–6 元/件是演示区间；交互页只做量级判断，不替代正式报价与投资评审。", bullet))

    dg = mes.get("diagnostic_entry", {}) if mes else {}
    if dg.get("base"):
        story.append(PageBreak())
        story.append(Paragraph("远程诊断入口：填三个数，30 秒给结论", h2))
        story.append(Paragraph(
            "交互版总控台是内部实验台；这一版做对外入口：行业预设、诊断卡、风险清单、30 天动作、"
            "可分享链接、可打印成 PDF。口径复用同一套 evaluate，不另起一套账。", body))
        p_rows = [["预设", "需求 件/班", "毛利 元/件", "换型 min", "第一动作", "回收月"]]
        for x in dg["presets"]:
            p_rows.append([x["label"], f"{x['demand']:,}", f"{x['margin']:.1f}", f"{x['setup']:.0f}",
                           x["top_label"], "—" if x["payback_months"] is None else f"{x['payback_months']:.1f}"])
        story.append(data_table(p_rows, [34, 26, 24, 20, 46, 24]))
        story.append(Paragraph("诊断卡六段（打印时只留前四段）", h3))
        story.append(Paragraph("① 一句结论：先改什么、多久回本。② 三个数：缺口、年损失、第一动作回收。", bullet))
        story.append(Paragraph("③ 风险清单：高/中/提示三级，低于毛利线、capex 过大、换型过长都会触发。", bullet))
        story.append(Paragraph("④ 30 天动作三条。⑤ 复制诊断链接（参数进 URL）。⑥ 打印/存 PDF。", bullet))
        story.append(Paragraph("同一套口径，换参数就换结论", h3))
        story.append(Paragraph("• 5,500 件/2.0 元：第二台 20.5 个月；风险提示“需求掉回 5,100 会拉到 85.0 个月”。", bullet))
        story.append(Paragraph("• 5,100 件/0.3 元：毛利太薄，连 2 万压停机都不划算；动作变成“先算单件毛利、暂缓设备”。", bullet))
        story.append(Paragraph("• 4,900 件：产能够，先做释放与质量围堵，不买设备。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/diagnostic_entry.html（预设/URL 参数/复制链接/打印）、"
            "diagnostic_entry.json；看板“对外诊断入口”区块；只读 /api/v1/diagnostic-entry。", small))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 行业预设是演示值，不是行业基准；真实诊断要替换成客户自己的需求、毛利与换型。", bullet))
        story.append(Paragraph("• 容量按换型折算（10 min 基准 4,919 件/班）、单班 250 天；多班、加班、外协不在模型内。", bullet))
        story.append(Paragraph("• 诊断卡只做量级判断与行动排序，不替代现场调研、正式报价与投资评审。", bullet))

    ov = mes.get("overview", {}) if mes else {}
    if ov.get("stops"):
        story.append(PageBreak())
        story.append(Paragraph("3 分钟总览：把三站入口串成一条路", h2))
        story.append(Paragraph(
            "37 个增量之后，外部读者缺的不是更多模块，而是一个入口：先看什么、再看什么、每站花多久。"
            "总览页只做导航与证据摘要，不改任何计算口径。", body))
        s_rows = [["站", "时间", "入口", "看到什么"]]
        for x in ov["stops"]:
            s_rows.append([f"{x['no']} {x['title']}", x["time"], x["href"], x["short"]])
        story.append(data_table(s_rows, [34, 20, 58, 62]))
        story.append(Paragraph("六项能力证据", h3))
        story.append(Paragraph("• 实时数据平面：600 帧 / 6,600 条遥测；PLC 10 ms 到看板 5 s，滞后差 500 倍。", bullet))
        story.append(Paragraph("• 订单换型：4 单 / 5,100 件、OEE 92.2%、0 延期；换型 10 min 时最小批量 143 件。", bullet))
        story.append(Paragraph("• 故障恢复：共因 25 min，固定 245.6/延 15.6 vs 预留 287.4/0。", bullet))
        story.append(Paragraph("• 质量门：626 条 OOF → 343 REVIEW / 416 REJECT / 49 ESCAPE；AI 质量门不是无人门。", bullet))
        story.append(Paragraph("• 经营账：压停机 1.8 个月 vs 第二台 49.7 个月；顺序错了，ROI 差 27 倍。", bullet))
        story.append(Paragraph("• 在制暴露：WIP 2,530→656，隔离半径 -1,874 件；价值在质量围堵，不在利息。", bullet))
        story.append(Paragraph("边界先说清楚", h3))
        story.append(Paragraph(ov["boundary"], body))
        story.append(Paragraph(
            "产物：out/industry40/overview.html（三站 / 六卡 / 边界 / 文件入口）；看板顶部“← 3 分钟总览”；"
            "只读 /api/v1/overview。相对链接在整包解压后可用，在线预览请从交付清单进入对应文件。", small))

    pm = mes.get("pm_policy", {}) if mes else {}
    if pm.get("optimal"):
        story.append(PageBreak())
        story.append(Paragraph("PM 周期优化：72 h 一保不如 135 h", h2))
        story.append(Paragraph(
            "“计划维护窗口”只回答维护插在哪，这一节回答多久保一次。按 Weibull 更新过程算"
            "单位运行小时总成本：R(T)=(C_pm+C_cm·H(T))/(T+T_pm+T_cm·H(T))，"
            "H(T)=(T/η)^β；β=2.5、η=400 h、故障 1.5 万/次（含 4 h 停机）、保养 1,500 元/次，"
            "单班 2,400 h/年。全部为演示假设。", body))
        cur, opt, rtf = pm["current"], pm["optimal"], pm["run_to_failure"]
        rows = [["策略", "保养/年", "故障/年", "停机/年", "可用率", "元/h", "年成本"]]
        pick = [pm["intervals"][1], cur, opt, pm["intervals"][3], rtf]
        for x in pick:
            label = "事后维修" if x["interval_h"] is None else f"{x['interval_h']:.0f} h"
            rows.append([label, f"{x['pm_per_year']:.1f}", f"{x['failures_per_year']:.2f}",
                         f"{x['stops_per_year']:.1f}", f"{x['availability_pct']:.2f}%",
                         f"{x['cost_rate_cny_per_h']:.2f}", f"{x['annual_cost_cny']:,.0f}"])
        story.append(data_table(rows, [42, 28, 26, 26, 28, 24, 34]))
        story.append(Paragraph(
            f"现行 72 h 一保年成本 {cur['annual_cost_cny']/10000:.1f} 万、可用率 "
            f"{cur['availability_pct']:.2f}%；最优 {opt['interval_h']:.0f} h 年成本 "
            f"{opt['annual_cost_cny']/10000:.1f} 万、可用率 {opt['availability_pct']:.2f}%，"
            f"一年省 {pm['comparison']['saving_cny_per_year']/10000:.1f} 万（"
            f"{pm['comparison']['saving_pct']:.1f}%）、少停 "
            f"{pm['comparison']['stops_reduction_per_year']:.1f} 次。", body))
        story.append(Paragraph(
            "代价是故障从 0.46 升到 1.18 次/年：用可计划的 0.5 h 保养，换不可计划的 4 h 故障停机。"
            "8 h 一保年成本 42.4 万、事后维修 10.0 万，两头都不是答案。", body))
        story.append(Paragraph("敏感性：别照抄 135 h", h3))
        story.append(Paragraph(
            "• 故障成本 0.8→3 万，最优周期 174→102 h（β=2.5）；β=1.8/3.2 时 179→85 h、185→123 h。", bullet))
        story.append(Paragraph(
            "• 故障越贵、磨损越强，越要勤保；β 低（随机故障为主）时先修可靠性，加保养只是多停机。", bullet))
        story.append(Paragraph(
            "• 真实周期要用维修记录拟合 β/η，并随备件价格、停机损失滚动复核；本节只给方法与量级。", bullet))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只算单台设备的 PM/故障成本，不含备件库存、产能机会成本、批量停机与学习效应。", bullet))
        story.append(Paragraph("• β/η、1.5 万故障成本、1,500 元保养费都是演示假设，不是现场寿命试验或财务口径。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/pm_policy.json / .csv；看板“PM 周期优化 · 72 h 一保不如 135 h”区块；只读 /api/v1/pm-policy。", small))

    sp = mes.get("shift_pattern", {}) if mes else {}
    if sp.get("patterns"):
        story.append(PageBreak())
        story.append(Paragraph("班次模式：三班不是三倍，双班最便宜", h2))
        story.append(Paragraph(
            "前面的产能账都按单班 4,919 件算；这一节回答开二班/三班到底多出多少。"
            "加一个班不是简单乘 2/3：交接 10 min 折 143 件，第三班夜班 -4% 折 197 件/日，"
            "三班时每周 240 min 维护窗压进生产日折 572 件/日；人工 4 人/班×8 h×30 元/h，"
            "夜班 +20%，能耗 300 元/班，折旧 300 元/日。", body))
        rows = [["班次", "净产能", "倍数", "交接损失", "夜班损失", "维护损失", "日成本", "单位成本"]]
        for x in sp["patterns"]:
            rows.append([f"{x['shifts']} 班", f"{x['capacity_pcs_per_day']:,.0f}",
                         f"{x['capacity_ratio_vs_single']:.2f}×",
                         f"{x['handoff_loss_pcs']:.0f}", f"{x['night_loss_pcs']:.0f}",
                         f"{x['maintenance_loss_pcs']:.0f}", f"{x['cost_cny_per_day']:,.0f}",
                         f"{x['unit_cost_at_capacity']:.3f}"])
        story.append(data_table(rows, [22, 26, 20, 24, 24, 24, 24, 26]))
        sc = sp["comparison"]
        story.append(Paragraph(
            f"三班产能 {sp['patterns'][2]['capacity_pcs_per_day']:,.0f} 件/日，是单班的 "
            f"{sc['capacity_ratio_3v1']:.2f} 倍，不是 3 倍；第三班边际产出 "
            f"{sc['third_shift_marginal_pcs']:,.0f} 件/日、边际成本 "
            f"{sc['third_shift_marginal_cost_cny']:,.0f} 元/日，边际单位成本 "
            f"{sc['third_shift_marginal_unit_cost']:.3f} 元/件。", body))
        story.append(Paragraph(
            "单位成本是 U 形：单班 0.317、双班 0.291、三班 0.312 元/件。双班最低；"
            "三班因夜班溢价与维护挤压回升 7.2%，它买到的是产能，不是更低的单位成本。", body))
        story.append(Paragraph("班次跟着需求走，不跟着“想多做”走", h3))
        story.append(Paragraph(
            f"• 需求 5,100 件/日却开三班：单位成本 {sc['mismatch_unit_cost']:.2f} 元/件，"
            f"是单班的 {sc['mismatch_vs_single']:.1f} 倍——需求不变时加班次只是把同一批活摊到更多人身上。", bullet))
        story.append(Paragraph("• 分档：≤4,919 单班；≤9,695 双班；≤13,702 三班；超过才轮到第二台或外协。", bullet))
        story.append(Paragraph("• 三班适合“需求已经在那儿、设备一时买不到/没场地”的场景，不适合用来救低需求。", bullet))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 单台单元、单产品族、固定节拍；不含加班/外协/多品种换型、招聘与培训周期、夜班长期健康成本。", bullet))
        story.append(Paragraph("• 4,919 件/班、4 人/班、30 元/人·时、夜班 +20%、折旧 300 元/日都是演示假设，替换成当地工资与设备报价再算。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/shift_pattern.json / .csv；看板“班次模式 · 三班不是三倍，双班最便宜”区块；只读 /api/v1/shift-pattern。", small))

    sa = mes.get("incoming_sampling", {}) if mes else {}
    if sa.get("oc"):
        story.append(PageBreak())
        story.append(Paragraph("来料抽检：AQL 1.0 不是 1% 不良的保证", h2))
        story.append(Paragraph(
            "来料 1,200 套、样本 80、Ac=2/Re=3（GB/T 2828.1 一次抽样思路，二项近似），AQL=1.0%。"
            "抽检回答的不是“有没有不良”，而是“这批有多大概率被接收、放过去多少不良、"
            "要花多少检验产能”。", body))
        rows = [["来料不良", "接收概率", "AOQ", "批均检验", "每批漏件"]]
        for x in sa["oc"]:
            rows.append([f"{x['defect_pct']:.1f}%", f"{x['pa_pct']:.1f}%",
                         f"{x['aoq_pct']:.2f}%", f"{x['ati_pcs']:.0f}",
                         f"{x['escapes_per_lot']:.1f}"])
        story.append(data_table(rows, [30, 34, 30, 34, 34]))
        th = sa["thresholds"]
        story.append(Paragraph(
            f"AQL 1.0 的含义是“1% 不良时仍有 {th['pa_at_aql_pct']:.1f}% 接收概率”，"
            f"不是“保证不超过 1%”；AOQ {th['aoq_at_aql_pct']:.2f}%、每批漏 "
            f"{th['escapes_at_aql']:.1f} 件；LTPD（10% 接收）约 {th['ltpd_pct']:.1f}%。"
            "AOQ 在 3% 附近见顶 1.59%，再差反而更多批被拒收、全检。", body))
        story.append(Paragraph("方案对比（1% 不良时）", h3))
        prows = [["方案", "样本", "接收概率", "AOQ", "漏件", "检验 min"]]
        for x in sa["plans"]:
            prows.append([x["name"], str(x["sample_size"]), f"{x['pa_at_aql_pct']:.1f}%",
                          f"{x['aoq_at_aql_pct']:.2f}%", f"{x['escapes_at_aql']:.1f}",
                          f"{x['inspection_min']:.0f}"])
        story.append(data_table(prows, [58, 18, 30, 24, 22, 30]))
        cap = sa["capacity"]
        story.append(Paragraph(
            f"全检 1,200 件 × 4 min = {cap['full_inspection_min']:,.0f} min = "
            f"{cap['full_inspection_shifts']:.0f} 个班；抽检 80 件 = "
            f"{cap['sample_inspection_min']:,.0f} min = {cap['sample_inspection_shifts']:.2f} 个班，"
            f"省 {cap['shifts_saved']:.1f} 个班。抽检省的是检验班次，不是质量："
            "1% 不良时只比免检少漏 1.3 件（12 → 10.7）。", body))
        story.append(Paragraph(
            "成本三档（2 元/件、200 元/漏件）：0.5% 不良时免检最省（1,200 元）；"
            "1% 时抽检最省（2,296 元，免检/全检各 2,400 元）；2% 时全检最省"
            "（2,400 元，抽检 3,674 元）。抽检只在 AQL 附近有窗口，不是万能默认。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 单批、单次抽样、二项近似；不含加严/放宽切换规则、破坏性检验、供应商品质历史与批内聚集。", bullet))
        story.append(Paragraph("• 4 min/件、2 元/件、200 元/漏件是演示假设；真实方案要按标准表与检验成本重算。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/incoming_sampling.json / .csv；看板“来料抽检 · AQL 1.0 不是 1% 的保证”区块；只读 /api/v1/incoming-sampling。", small))

    sl = mes.get("setup_learning", {}) if mes else {}
    if sl.get("scenarios"):
        story.append(PageBreak())
        story.append(Paragraph("换型学习曲线：频次低，学了也留不住", h2))
        story.append(Paragraph(
            "最小批量只回答“换型 10 min 值多少件”，没回答“第 100 次还是 10 min 吗”。"
            "单位学习曲线 T_n=max(10·n^b, 3)，b=ln0.85/ln2；间隔 g 小时的遗忘 R=e^(-g/168)，"
            "有效时间 T_eff=T_n+(10-T_n)(1-R)。", body))
        rows = [["频次", "次/年", "首年均值", "稳定值", "门槛件", "年省 h"]]
        for x in sl["scenarios"]:
            rows.append([x["name"], f"{x['annual_changeovers']:,}", f"{x['first_year_avg_min']:.1f}",
                         f"{x['steady_avg_min']:.1f}", f"{x['threshold_pcs']:.0f}",
                         f"{x['annual_saved_h']:.1f}"])
        story.append(data_table(rows, [34, 26, 30, 26, 22, 22]))
        story.append(Paragraph("学习与遗忘的赛跑", h3))
        trows = [["累计次数", "纯学习", "间隔 2 h", "间隔 168 h"]]
        for x in sl["trajectory"]:
            if x["n"] in (1, 10, 100, 250, 1200):
                trows.append([str(x["n"]), f"{x['unit_min']:.1f}", f"{x['gap2h_min']:.1f}",
                              f"{x['gap168h_min']:.1f}"])
        story.append(data_table(trows, [34, 34, 34, 34]))
        story.append(Paragraph(
            "4 次/日时学习跑赢遗忘，稳定 3.1 min；1 次/周时遗忘把学习拉回 7.4 min，"
            "累计几百次也到不了 3 min 下限。遗忘常数比学习率更值得投入：τ 从 168 h 缩到 72 h，"
            "周换型退到 9.3 min、门槛 133 件；拉到 336 h，稳定 5.75 min、门槛 82 件。", body))
        story.append(Paragraph(
            "结论：换型频次低时，先做标准化/视频化/换型车，把“遗忘”压下去，再谈学习曲线；"
            "4 次/日的高频场景，学习曲线才真正值 138 h/年。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只算换型时间对产能的机会成本；不含换型质量损失、首件报废、人员轮换与多品种交叉学习。", bullet))
        story.append(Paragraph("• 85% 学习率、3 min 下限、168 h 遗忘常数是演示假设，要用换型录像与工时记录拟合。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/setup_learning.json / .csv；看板“换型学习曲线”区块；只读 /api/v1/setup-learning。", small))

    sk = mes.get("skills_matrix", {}) if mes else {}
    if sk.get("states"):
        story.append(PageBreak())
        story.append(Paragraph("多能工矩阵：一个请假，不该让整班减产", h2))
        story.append(Paragraph(
            "4 个人、5 个技能。现状换型/首件/异常各只有 1 人会，B 或 C 任一人请假，"
            "当班就缺关键技能。对 4 人的 16 种缺勤组合精确枚举；缺勤 4%、缺技能减产 30%、"
            "每件毛利 3 元，单班损失 4,919×30%×3=4,427 元。", body))
        rows = [["状态", "新增培训对", "覆盖 上料/换型/首件/异常/包装", "缺技能概率", "年减产班", "年损失", "回本"]]
        for x in sk["states"]:
            cov = "/".join(str(x["coverage"][k]) for k in
                           ("loading", "setup", "first_piece", "troubleshooting", "packaging"))
            rows.append([x["name"], str(x["added_pairs"]), cov, f"{x['missing_prob_pct']:.2f}%",
                         f"{x['missing_shifts_year']:.1f}", f"{x['annual_loss']/10000:.1f} 万",
                         "—" if x["payback_months"] is None else f"{x['payback_months']:.1f} 月"])
        story.append(data_table(rows, [28, 24, 42, 26, 22, 20, 20]))
        story.append(Paragraph(
            "两深足够，三深是过度冗余：补 4 对（A 首件、B 异常、C 换型、D 首件）花 0.8 万元，"
            "年损失从 10.6 万压到 0.4 万，0.9 个月回本；再从两深补到三深，多花 1.0 万元只多省 0.4 万元，"
            "回本 30.6 个月。", body))
        story.append(Paragraph(
            "缺勤率敏感性：2%/4%/6% 时，现状缺技能概率 4.0%/7.99%/11.96%，"
            "两深 0.08%/0.32%/0.72%——缺勤越高，交叉培训越值。", body))
        story.append(Paragraph("工程边界（必须明说）", h3))
        story.append(Paragraph("• 只算缺勤导致的减产，不含招聘/离职/培训期间产量损失与技能退化。", bullet))
        story.append(Paragraph("• 缺勤在节假日会扎堆，尾部风险更高；4% 缺勤、30% 减产、2,000 元/对都是演示假设。", bullet))
        story.append(Paragraph(
            "产物：out/industry40/skills_matrix.json / .csv；看板“多能工矩阵”区块；只读 /api/v1/skills-matrix。", small))

    story.append(PageBreak())
    story.append(Paragraph("INC-46–INC-50 索引：最近五个增量在回答什么", h2))
    story.append(Paragraph(
        "54 页里前 53 页以多能工矩阵收尾；最近五个增量（INC-46–INC-50）——英文简报、诊断 API、"
        "多交接窗、参数台账、决策边界——在此补一页索引。详细推导分别在 docs/工业4.0升级说明.md "
        "的 6.46–6.50 与 docs/案例说明.md 的 6.51–6.55，本页只保留结论和关键数。", body))
    rows = [["稳定 ID / 两处章节", "增量", "一句话结论", "关键数"]]
    rows += [
        ["INC-46<br/>6.46 / 6.51", "英文执行简报", "6 页，把三幕压成海外读者能读完的版本", "858 UPH；94.6% OEE；缺口 181 件；1.8 个月"],
        ["INC-47<br/>6.47 / 6.52", "诊断 API", "只读 GET，三参数，越界返回 400 并指出字段", "demand 1,000–10,000；margin 0.1–20；setup 1–60"],
        ["INC-48<br/>6.48 / 6.53", "多交接窗", "窗越多，单资源越慢；双资源把影响压到 0–2 单", "389.7→399.7→409.7 min；双资源 195.6→205.6 min"],
        ["INC-49<br/>6.49 / 6.54", "参数台账", "20 个参数按来源分四类，维护费是 2.7 万/年不是 2 万", "20 项；2.7 万元/年；最小批量 ≈143 件；FPY 97.9%"],
        ["INC-50<br/>6.50 / 6.55", "决策边界图", "156 格里四区域：有余 48、压停机 24、第二台 72、谈毛利 12", "容量线 4,919；损失上限 478；3 元/件边界 5,397"],
    ]
    def pcell(text: str):
        return Paragraph(text, small)
    rows = [[pcell(c) for c in row] for row in rows]
    story.append(data_table(rows, [30, 21, 63, 56]))
    story.append(Paragraph(
        "对外只引用 INC-xx；6.x 是所在文档的章节号。为什么前 53 页不逐节展开：证据附录，保持单条主线；这五个增量是同一套 "
        "evaluate() 的不同切面。把索引放进 PDF，是为了让只看 PDF 的读者知道后面还有哪五件事、"
        "数字在哪里核对。", body))
    story.append(Paragraph("边界（必须明说）", h3))
    story.append(Paragraph("• 五个增量都没有新增现场数据；仍是设计期仿真，现场验证 N/A。", bullet))
    story.append(Paragraph("• 页面页数、计数与链接由交付自检把关；章节覆盖由本页索引补足，不声称前 53 页已逐节收录。", bullet))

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
    story.append(Paragraph("图 10  来料不足时 UPH 降至 666，说明瓶颈在上游；抖动场景与基线基本一致（145 件 / OEE 95.2%），验证去抖有效。", small))

    story.append(Paragraph("复现与交付物", h2))
    story.append(Paragraph(f"• 测试：python -m pytest tests -q，{tests} passed（PLC 7、运动学 7、动力学 4、安全 4、单元 6、HMI 2、AI 16、Coppelia 5、HIL 4、工业 4.0 225、AOI 板级 3）。", bullet))
    story.append(Paragraph("• 场景：python analysis/run_scenarios.py，约 15 s 跑完 5 个 10 分钟场景。", bullet))
    story.append(Paragraph("• 可选 3D：python -m coppeliasim.build_scene 建场景，python -m sim.coppeliasim --scenario baseline --speed 10 回放；仅可视化，不改变验收指标。", bullet))
    story.append(Paragraph("• 可选 HIL-lite：python -m plc.hil --scenario baseline --port 15021 --out out/hil；PLC 线程与单元通过 Modbus TCP 交换 I/O，600 s 143 件 / OEE 94.6%，与本地基线逐项一致。", bullet))
    story.append(Paragraph("• 安全评估：python safety/assessment.py，输出 out/safety/assessment.json 与 docs/安全评估.md。", bullet))
    story.append(Paragraph("• 代码与工作簿：plc/program.il、plc/runtime.py、robot/scara.py + trajectory.py + dynamics.py、cell/simulate.py、ai/；out/industry40/MES运营分析.xlsx（11 表，公式化，飞书在线版随本轮交付）。", bullet))
    story.append(Paragraph("边界与下一步", h2))
    story.append(Paragraph("• 动力学为刚体模型，未含关节柔性、减速器背隙与摩擦辨识；下一步可做参数辨识或硬件在环。", bullet))
    story.append(Paragraph("• 抓取假设工件位置固定，实机需要视觉纠偏与真空压力反馈（程序已预留重试分支）。", bullet))
    story.append(Paragraph("• 安全评估为 ISO 13849-1 简化计算，未做第三方认证；量产需按实际器件手册与完整验证流程复核。", bullet))
    story.append(Paragraph("• 可扩展：多工位节拍平衡、双机器人协同、MES 追溯；HIL 驱动可替换为 OpenPLC/CODESYS。", bullet))
    story.append(Paragraph(
        f"结论：10 分钟产出 {cnt['placed']} 件，OEE {oee['oee']*100:.1f}%；压力场景指标按预期退化并可恢复，"
        "控制、节拍、力矩与安全约束均达标。所有指标由仓库代码生成。", body))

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
        "## 动力学与安全", "",
        f"- 最大关节速度 {baseline['robot']['max_joint_speed_deg_s']:.0f} °/s，最大力矩 {baseline['robot']['max_torque_nm']:.1f} N·m"
        f"（{baseline['robot']['max_torque_ratio']*100:.0f}% 限值，J{baseline['robot']['torque_joint']}）。",
        "- 安全功能 SF1/SF2 达到 PL d（简化评估，非认证）；响应链 120 ms，安全距离 342 mm < 600 mm 围栏。",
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
    status_path = ROOT / "out/ai/status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    provider = status.get("provider") or status.get("mode") or "modelscope"
    aoi_path = ROOT / "out/ai/aoi_eval.json"
    lines += [
        "",
        "## AI 运维层",
        "",
        f"- 运行模式：{status.get('mode', '未运行')}；provider：{provider}；API Key：{'已配置' if status.get('api_key_present') else '未配置'}。",
        "- 数据集：mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset（Apache-2.0），旧 OK/NG 目录同图异标，已按真实 NG 哈希重建并去重为 626 张唯一图（569 OK / 57 NG）。",
    ]
    if provider == "siliconflow":
        lines.append(f"- 模型：SiliconFlow 文本诊断 {status.get('model', 'Qwen/Qwen3.5-27B')}；"
                     f"AOI {status.get('aoi_model', 'Qwen/Qwen3-VL-32B-Instruct')}；端点 api.siliconflow.cn/v1。")
    else:
        lines.append("- 模型：Qwen/Qwen3.5-27B（文本诊断）；OpenGVLab/InternVL3_5-241B-A28B（主，401）→ Qwen/Qwen3.5-122B-A10B（视觉回退）。")
    eval_path = ROOT / "out/ai/diagnosis_eval.json"
    if eval_path.exists() and provider != "siliconflow":
        ev = json.loads(eval_path.read_text(encoding="utf-8"))
        lines.append(f"- 诊断评测：{ev['agreement']}/{ev['live_calls']} 个真实模型调用的瓶颈判断与规则一致；"
                     f"{ev['fallbacks']} 个场景回退；平均 {ev['avg_latency_s']} s。")
    if aoi_path.exists():
        aoi = json.loads(aoi_path.read_text(encoding="utf-8"))
        m = aoi["metrics"]
        if aoi.get("provider") == "siliconflow":
            lines.append(f"- SiliconFlow AOI：旧 {m['n']} 张指标因标签目录重复已作废，"
                         "不再用于 provider 精度对比；仅保留真实调用记录。"
                         "（本地 Windows 副本实测；云主机仓库不保存 Key。）")
        else:
            lines.append(f"- AOI 零样本抽样 {m['n']} 张：准确率 {m['accuracy']*100:.1f}%，NG 精确率 {m['precision_ng']*100:.1f}%，召回率 {m['recall_ng']*100:.0f}%。仅作复核辅助。")
    else:
        lines.append("- AOI：数据集已就位，视觉评估未运行（需 API Key）。")
    local_metrics = ROOT / "out/ai/aoi_train/metrics.json"
    cv_metrics = ROOT / "out/ai/aoi_cv/metrics.json"
    if local_metrics.exists():
        lm = json.loads(local_metrics.read_text(encoding="utf-8"))
        lt = lm["test"]
        if cv_metrics.exists():
            cv = json.loads(cv_metrics.read_text(encoding="utf-8"))
            oof = cv["oof"]
            lines.append(f"- 本地 CPU 二分类（5 折 CV）：{cv['dataset']['total_unique']} 张唯一图，"
                         f"OOF Acc {oof['accuracy']*100:.1f}%、F1(NG) {oof['f1_ng']:.3f}、"
                         f"AUC {oof['roc_auc']:.3f}（TP {oof['confusion']['tp']} / FN {oof['confusion']['fn']}）；"
                         f"单次留出 {lt['n']} 张 Acc {lt['accuracy']*100:.1f}%、F1 {lt['f1_ng']:.3f} 仅作链路示例；"
                         f"交叉拟合固定阈值 0.29 时 Recall 80.7%、F1 0.724、Precision 65.7%。")
        else:
            lines.append(f"- 本地 CPU 二分类：{lm['dataset']['total_unique']} 张唯一图，测试集 {lt['n']} 张"
                         f"（{lt['confusion']['tp'] + lt['confusion']['fn']} NG）Acc {lt['accuracy']*100:.1f}%、"
                         f"F1(NG) {lt['f1_ng']:.2f}、AUC {lt['roc_auc']:.3f}；只验证训练/ONNX 链路，不代表产线精度。")
    hil_path = ROOT / "out/hil/baseline/result.json"
    if hil_path.exists():
        hil = json.loads(hil_path.read_text(encoding="utf-8"))
        hc, ho = hil["counts"], hil["oee"]
        meta = hil.get("hil", {})
        lines += [
            "",
            "## HIL-lite 一致性",
            "",
            f"- 600 s HIL：{hc['placed']} 件、{ho['uph']:.0f} 件/小时、OEE {ho['oee']*100:.1f}%、{hc['faults']} 次故障；与本地基线逐项一致。",
            f"- Modbus TCP 扫描 {meta.get('plc_scans', '—')} 次 / 单元 {meta.get('cell_steps', '—')} 步；末步截断，差 1 次。",
            "- 边界：本机回环、软件层 HIL，不含真实 PLC、电气回路与硬实时；当前 PLC 侧是 LocalPLCDriver 包装的 SoftPLC，不是 OpenPLC runtime。",
        ]
    lines += [
        "",
        "## 工业 4.0 数据/信息层",
        "",
        "- 只读观察者挂在 10 ms 仿真循环上，默认不改变控制结果；关闭观察者时原有行为不变。",
        "- AAS 风格资产壳 7 个、UNS/OPC UA/MQTT 映射点 104 个；AAS 为启发式子集，OPC UA XML 为 starter 子集，均未做认证。",
        "- SQLite historian 保存 telemetry / events / kpi / traceability；事件与工件谱系带 SHA-256 哈希链。",
        "- 工件数字线程 161 条：143 已放料 / 140 良品 / 3 返修 / 2 报废 / 17 WIP；1 条放料后故障重叠显式保留。",
        "- 预测性维护：baseline 87.5 低风险、RUL≈149 循环；fault_storm 65.5 高风险、RUL≈61；规则模型，未做寿命标定。",
        "- 能源估算：1.749 kWh/1000 良品、0.1423 kg CO2e、示例电费 0.16 元；不是电表计量。",
        "- 只读 REST `/api/v1/*` 与自包含看板 `out/industry40/index.html`；无 POST/PUT/DELETE。",
        "- OPC UA starter server 可启动（需 asyncua）；MQTT 发布器生成 104 条消息（需 paho-mqtt，不内置 broker）。",
        "- MES-lite：工单 WO-DEMO-001（计划 160 / 产出 143 / WIP 17 / 完成 89.4%）、质量放行 LOT-DEMO-001（FPY 97.9%）、班次 KPI 与 ISA-95 L0–L4 映射；新增 /api/v1/mes、/orders、/materials、/quality、/shift。",
        "- APS-lite：下一班 4 单 / 5,100 件，EDD + 顺序相关换型，负荷 79.9%、0 延期；新增 /api/v1/schedule 与看板甘特图。",
        "- 订单驱动换型：4 单 / 5,100 件，推荐 002→005→003→004，换型 14 min、负荷 379.7 / 384 min、物料等待 20 min、0 延期、OEE 92.2%；EDD 超产能 0.7 min；换型优先 11 min 但 1 单延期 124.9 min；新增 /api/v1/order-run 与看板区块。",
        "- 跨班滚动：两个 384 min 可用窗口下，当前到料推荐方案滑到第二班、1 单延期 139.7 min；首批 1,200 套提前到 304 min 后回到单班、0 延期、物料等待 4 min；新增 /api/v1/order-run-rolling。",
        "- 部分 WIP 事件重排：WO-DEMO-002 执行到 100 min 时 30 min 停机，完成 1,325 件、WIP 475 件；续做 WIP 原顺序 1 单延 24.0 min，重排 002→003→004→005 后 0 延期，代价是多 5 min 换型、末单晚 40.2 min；新增 /api/v1/reschedule。",
        "- 双资源并行：当前物料下双资源末单仍 399.7 min（0 改善，物料等待 125.9 min）；预齐套后双资源 195.6 min，较单资源预齐套省 184.0 min；换型技师 1→2 名末单不变；新增 /api/v1/order-run-parallel。",
        "- 人员班次：480 min 班次内 240 min 做 10 min 交接；单资源从 379.6 min 推到 389.7 min、新增 1 单/4.0 min 延期并滑出可用窗口 5.7 min；双资源 195.6 min 已完成、0 影响；新增 /api/v1/staffing。",
        "- 班中急单：WO-RUSH-006 在 120 min 释放、450 件、due 230 min；单资源末单 411.2 min、1 单/25.5 min 延期；双资源 220.6 min、0 延期；新增 /api/v1/rush-order。",
        "- 急单 + 故障：CELL-01 在 150 min 停 25 min；固定派工 245.6 min、1 单/15.6 min 延期；改派 CELL-02 后 227.1 min、0 延期；新增 /api/v1/rush-disruption。",
        "- 共因故障：两台同停 25 min；固定 245.6 min、1 单/15.6 min 延期；改派反而 252.1 min、1 单/22.1 min；预告预留在 287.4 min 实现 0 延期；新增 /api/v1/common-cause。",
        "- 共因范围：网络 25 min 固定 245.6/延 15.6、改派 252.1/延 22.1；电源 25+5 min 固定 250.6/延 20.6；夹具仅 PLATE-01 停 25 min，固定 220.6/0；新增 /api/v1/common-scope。",
        "- 恢复矩阵：资源范围 Pareto 为固定/预留，保交期选预留、保节拍选固定；产品范围固定严格最优，改派在三种范围均不占优；新增 /api/v1/recovery-matrix。",
        "- 拆批恢复：270+180 件拆批把网络/电源末单压到 233.2/238.2 min、延期 6.2/16.2 min，仍不如预留 0 延；夹具固定 220.6/0 最优；新增 /api/v1/split-recovery。",
        "- 拆批开销：默认 4 min/批后网络 237.2/14.2 勉强优于固定，电源 242.2/24.2 延期反超固定，夹具 228.1/0 不如固定；新增 /api/v1/split-overhead。",
        "- 配置拐点：当前 5,100 件/4 换型单台 396.6 min、超 12.6 min；换型压到 5 min 后单台 376.6 min 可行；单台/双台拐点 4,910/10,410 件/班；新增 /api/v1/config-scan。",
        "- 良品口径：5,100 件良品、FPY 97.9%、4 次换型需投 5,218 件，单台 404.9 min、隐藏缺口 8.3 min、超 20.9 min；换型 5 min 仍差 0.9 min；FPY 需 98.13% 或换型 ≤4.8 min；新增 /api/v1/yield-capacity。",
        "- 排产鲁棒性：500 次配对 Monte Carlo（UPH σ5%、换型 σ8%、到料 ±25 min）；平衡序列全单准时 57.2%，EDD 80.8%，差 23.6 个百分点；P95 最大延期 24.5 vs 19.5 min；新增 /api/v1/schedule-risk。",
        "- 库存与齐套：PLATE-01 期末 0（REORDER）；返修料可用 3、申请 36、缺口 33（SHORTAGE）；新增 /api/v1/inventory。",
        "- OEE 损失树：600 s 拆成计划停机 36 s、可用率 6.04 s、性能 13.13 s、质量 11.43 s、有效 533.4 s；新增 /api/v1/losses。",
        "- Excel 导出：MES运营分析.xlsx 共 11 个工作表，含库存齐套与 AOI 模型，派生列公式化，便于生产/质量/计划继续核对。",
        "- AOI 质量门回放：626 条 OOF → PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6；策略阈值 0.18、成本比 10:1；全局扫描样本内成本 102 vs 122，交叉拟合成本 142（+16.4%），不声称普适降本；离线回放，不并入 WO-DEMO-001 的 143 件。",
        "- AOI 处置清单：99 条 OPEN（REVIEW 42 / REJECT 51 / ESCAPE 6），quality_actions.csv 可下载；是回放台账，不是真实返修工单。",
        "- 边界：MES-lite 是仿真语义层，不是 SAP/金蝶/用友；计划数 160 为演示批量，质量放行不替代客户验收/MSA。",
        "",
        "## 测试",
        "",
        "`python -m pytest tests -q`：284 passed（PLC 7、运动学/轨迹 7、动力学 4、安全 4、单元集成 6、HMI 2、AI 16、Coppelia 5、HIL 4、工业 4.0 225、AOI 板级 3）。",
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
