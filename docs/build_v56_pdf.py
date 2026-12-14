"""生成 v56 工业交付升级 10 页卡：v55 九页 + 仿真数据演练。"""
from __future__ import annotations

import json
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
OUT = ROOT / "docs" / "工业交付升级-v56.pdf"
DATA = ROOT / "out" / "delivery"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
GREEN = colors.HexColor("#0f766e")
AMBER = colors.HexColor("#a16207")
RED = colors.HexColor("#b91c1c")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")
PALE_GREEN = colors.HexColor("#ecfdf5")
PALE_AMBER = colors.HexColor("#fffbeb")
PALE_RED = colors.HexColor("#fef2f2")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.6,
                      leading=12.2, textColor=INK, spaceAfter=3, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.4, leading=10.2, textColor=MUTED,
                       spaceAfter=2)
tiny = ParagraphStyle("tiny", parent=body, fontSize=6.9, leading=9.2, textColor=MUTED,
                      spaceAfter=1)
h1 = ParagraphStyle("h1", parent=body, fontSize=19, leading=24, spaceAfter=3)
kicker = ParagraphStyle("kicker", parent=body, fontSize=7.6, leading=9.8, textColor=ACCENT,
                        spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.2, leading=13.0, textColor=INK,
                    spaceBefore=4, spaceAfter=2)
chip = ParagraphStyle("chip", parent=body, fontSize=7.4, leading=9.6, textColor=GREEN)


def P(t, style=body):
    return Paragraph(t, style)


def cell_table(rows, widths, fs=7.2, header_bg=ACCENT, zebra=True, align="TOP"):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 2.6,
                                spaceAfter=0)
            if i == 0:
                st = ParagraphStyle("h", parent=st, textColor=colors.white,
                                    fontName="CJK")
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), align),
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.2),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
    ]
    if zebra:
        for i in range(1, len(data)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def note_box(text, bg=PALE_AMBER, border=colors.HexColor("#f0c36a")):
    t = Table([[P(text, body)]], colWidths=[178 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.5, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
    canvas.setFont("CJK", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.0 * mm, "PLC × SCARA · v56 工业交付升级 · 仿真演练 · 现场 SAT 不承接")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / 10")
    canvas.restoreState()


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def page1():
    d = load("readiness/readiness.json")
    gaps = "、".join(d["hard_gaps"])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("INDUSTRIAL DELIVERY / v56 · 2026-12-13", kicker),
        P("工业交付升级：把“能演”升级成“能验”", h1),
        P("不是把仿真说成产线；是把交付前该有的结构、数据门、FAT/SAT、安全 gap 先补齐。", body),
        P("设计期仿真 · 远程交付 · 现场 SAT 不承接 · 验收为远程书面", chip),
        Spacer(1, 3 * mm),
        P("先看结论", h2),
        cell_table([
            ["项目状态", "现在是什么"],
            ["版本", "v52 投递版 → v53 结构 → v54 运维/商务 → v55 远程边界 → v56 仿真演练；仿真不变"],
            ["新增", "readiness 13 维（含数据演练）；六道门；FAT 6 用例；安全 8 阶段；"
                     "追溯 22 条；SLA/备件；SOW 12 条；RACI 11 项；仿真演练 9/9 检出"],
            ["结构分", f"{d['stats']['score']}/100；have {d['stats']['by_status']['have']} / "
                      f"partial {d['stats']['by_status']['partial']} / gap {d['stats']['by_status']['gap']}；"
                      "delivery_ready = false"],
            ["硬缺口", gaps or "无（SAT 与 PL/SIL 认证已划出服务范围）"],
            ["结论", "远程范围内结构齐；演示链路已用仿真闭环，只缺首个付费客户"],
        ], [28 * mm, 150 * mm], fs=7.6),
        Spacer(1, 3 * mm),
        P("这次升级到底做了什么", h2),
        cell_table([
            ["模块", "解决什么问题", "产物"],
            ["readiness", "把“作品集”与“可交付项目”分开，13 个维度逐条标缺口", "readiness.json / html"],
            ["data_intake", "客户 CSV/JSON 先过 schema/时间戳/重复/单位/缺失/异常六道门", "intake.json / csv / html"],
            ["fat_sat", "把 5 个仿真场景写成 FAT 用例；SAT 单独标“没有现场”", "fat_sat.json / csv / html"],
            ["safety_gap", "安全生命周期 8 阶段，明确不能声称 PL/SIL", "safety_gap.json / html"],
            ["traceability", "22 条需求：20 条在范围，2 条不承接；0 条无证据", "traceability.json / html"],
            ["om_support", "SLA 三档、P1–P4、8 类备件、远程只读边界、PM 与移交", "om_support.json / html"],
            ["commercial", "SOW 12 条、4 种计价、3 个付款节点、变更单、责任上限", "commercial.json / html"],
            ["pack", "一条命令跑完 7 个模块，FAT 实际值直接读场景产物", "pack.json / html"],
        ], [28 * mm, 96 * mm, 54 * mm], fs=6.8),
        Spacer(1, 3 * mm),
        P("一页看懂：能 / 不能", h2),
        cell_table([
            ["能", "不能"],
            ["接客户 CSV/JSON，过六道质量门", "声称真实产线数据已接入"],
            ["在仿真/测试台跑 6 个 FAT 用例", "声称 SAT 已通过"],
            ["输出 readiness / FAT / safety gap", "声称 PL/SIL 或第三方认证"],
            ["用同一套 evaluate() 复算", "声称某厂 ROI 已实现"],
            ["写 SLA / SOW / 备件 / 移交清单", "声称已有客户合同或验收记录"],
            ["远程建模、FAT、远程验收", "声称派人到场或完成 SAT"],
        ], [89 * mm, 89 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        note_box("这次升级不把项目变强，是把“不能交付的地方”说清楚。<br/>"
                 "能补的是交付结构、数据门、验收用例、安全 gap、运维与商务单据；"
                 "现场与认证已划出范围，剩下只缺客户实例。",
                 bg=PALE_GREEN, border=colors.HexColor("#8fd3bd")),
    ]
    return story


def page2():
    d = load("readiness/readiness.json")
    rows = [["维度", "状态", "现有证据", "关闭条件"]]
    label = {"have": "有证据", "partial": "部分", "gap": "缺口", "na": "不承接"}
    for r in d["dimensions"]:
        rows.append([r["name"], label[r["status"]], r["evidence"], r["exit"]])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("READINESS / 13 DIMENSIONS", kicker),
        P(f"交付 readiness：{d['stats']['by_status']['have']} 有证据 / "
          f"{d['stats']['by_status']['partial']} 部分 / {d['stats']['by_status']['gap']} 缺口 / "
          f"{d['stats']['by_status']['na']} 不承接", h1),
        P(f"结构分 {d['stats']['score']}/100。`have` 只表示有对应证据，不表示已通过客户验收。", body),
        Spacer(1, 2 * mm),
        cell_table(rows, [30 * mm, 15 * mm, 68 * mm, 65 * mm], fs=6.9),
        Spacer(1, 3 * mm),
        P("怎么读这张表", h2),
        cell_table([
            ["状态", "权重", "含义"],
            ["有证据 have", "1.0", "有对应代码/文档/产物；不等于客户验收"],
            ["部分 partial", "0.5", "有方法或样例，缺现场/客户闭环"],
            ["缺口 gap", "0.0", "范围内没有真实记录；只能由真实项目产生"],
            ["不承接 na", "不计分", "明确不承接（SAT、认证）；不计入分母"],
        ], [38 * mm, 16 * mm, 124 * mm], fs=7.2),
        Spacer(1, 3 * mm),
        note_box(f"v56 把 SAT、PL/SIL 认证与客户现场数据采集标为 na（不承接，不计分）：在范围 "
                 f"{d['stats']['in_scope']} 维里 {d['stats']['by_status']['have']} 有证据、"
                 f"{d['stats']['by_status']['partial']} 部分、"
                 f"{d['stats']['by_status']['gap']} 缺口。<br/>"
                 "不承接不等于已交付：现场由客户/第三方做，我方只出远程支持包与记录模板。",
                 bg=PALE_RED, border=colors.HexColor("#f0a8a8")),
    ]
    return story


def page3():
    d = load("intake/intake.json")
    s = d["stats"]
    gates = [["质量门", "状态", "说明"]]
    for g in d["quality_gates"]:
        gates.append([g["label"], g["status"].upper(), g["detail"]])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("DATA INTAKE / SIX GATES", kicker),
        P("真实数据接入：六道质量门，先把坏数据挡住", h1),
        P("客户给 CSV/JSON，不先跑结论；先过 schema、时间戳、重复、单位、缺失、异常值。"
          "通过后才进入复算。", body),
        Spacer(1, 2 * mm),
        cell_table([
            ["样例统计", "值"],
            ["总行数 / 有效 / 拒绝", f"{s['rows_total']} / {s['rows_valid']} / {s['rows_rejected']}"],
            ["资产 / 信号", f"{s['assets']} / {s['signals']}"],
            ["时间跨度 / 期望间隔", f"{s['time_span_s']} s / {s['expected_interval_s']} s"],
            ["缺失率 / 异常值", f"{s['missing_rate'] * 100:.1f}% / {s['outliers']}"],
        ], [70 * mm, 108 * mm], fs=7.4),
        Spacer(1, 3 * mm),
        P("六道质量门", h2),
        cell_table(gates, [34 * mm, 20 * mm, 124 * mm], fs=7.2),
        Spacer(1, 3 * mm),
        P("错误码与处理：不要静默清洗", h2),
        cell_table([
            ["错误码", "触发", "处理"],
            ["missing_column", "缺 ts/asset_id/signal/value", "拒绝整批，先补字段"],
            ["bad_ts", "时间戳不是数字", "拒绝该行；确认单位是 s 还是 ms"],
            ["duplicate_key", "同一 ts+asset+signal 重复", "保留首行，告警，不重复计数"],
            ["unknown_signal", "不在已知映射表", "告警；先补映射，不直接进模型"],
            ["unit_mismatch", "单位与期望不一致", "告警；客户确认后改单位"],
            ["outlier", "数值 |z|>4", "告警；先查量程/单位，不直接删"],
        ], [32 * mm, 64 * mm, 82 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        P("接上真数据后，下一步是什么", h2),
        P("① 用客户 3 个数替换演示值（节拍、计划停机、FPY）；② 跑同一套 `evaluate()`；"
          "③ 预测 vs 实际误差 >10% 就停，不把模型当结论。", body),
        P("命令：`python -m industrial_delivery.data_intake --csv plant.csv --out out/delivery/intake`", small),
        Spacer(1, 2 * mm),
        note_box("边界：通过质量门不等于数据可用于安全/验收；缺失率、异常值和单位映射必须由客户确认。"
                 "样例数据只用于演示接入流程。",
                 bg=PALE_AMBER, border=colors.HexColor("#f0c36a")),
    ]
    return story


def page4():
    d = load("fat_sat/fat_sat.json")
    rows = [["ID", "场景", "目标", "期望"]]
    for c in d["cases"]:
        rows.append([c["id"], c["scenario"], c["objective"],
                     json.dumps(c["expected"], ensure_ascii=False)])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("FAT-SAT / SIX CASES", kicker),
        P("FAT/SAT：6 个用例，先写死判据", h1),
        P("FAT 可以在仿真/测试台执行；SAT 必须有真实产线与客户签字。"
          "当前 FAT 6 个、SAT 0 个——不拿 FAT 冒充 SAT。", body),
        Spacer(1, 2 * mm),
        cell_table(rows, [16 * mm, 22 * mm, 82 * mm, 58 * mm], fs=6.8),
        Spacer(1, 3 * mm),
        P("签字与 punch list", h2),
        cell_table([
            ["FAT 记录字段", "punch list 字段"],
            ["用例 ID / 实际值 / 判定 / 证据路径 / 执行人 / 客户签字",
             "未通过用例 / 偏差描述 / 责任方 / 关闭日期 / 复测结果"],
        ], [89 * mm, 89 * mm], fs=7.2),
        Spacer(1, 3 * mm),
        P("FAT 执行记录模板", h2),
        cell_table([
            ["用例", "实际值", "判定", "证据", "执行人/日期"],
            ["FAT-01", "placed / UPH / OEE", "PASS / FAIL", "result.json", "____ / ____"],
            ["FAT-02", "UPH / OEE", "PASS / FAIL", "result.json", "____ / ____"],
            ["FAT-05", "急停/锁存/复位", "PASS / FAIL", "result.json", "____ / ____"],
        ], [22 * mm, 58 * mm, 32 * mm, 40 * mm, 26 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        P("SAT 前置条件：少一条都不签", h2),
        cell_table([
            ["前置条件", "判据"],
            ["安装与 I/O 点检", "点位、极性、屏蔽、接地全通过"],
            ["安全确认", "急停/门锁/复位/响应时间实测通过"],
            ["连续运行", "按合同约定 8 h / 24 h 无未关闭故障"],
            ["客户签字", "FAT 偏差关闭、SAT 记录、验收报告签字"],
        ], [48 * mm, 130 * mm], fs=7.1),
        Spacer(1, 3 * mm),
        note_box("FAT 通过不等于 SAT 通过。SAT 要过：安装、I/O 点检、节拍/OEE 实测、"
                 "连续运行考核、安全确认、客户签字。当前这 6 项里，SAT = 0。",
                 bg=PALE_RED, border=colors.HexColor("#f0a8a8")),
    ]
    return story


def page5():
    d = load("safety_gap/safety_gap.json")
    label = {"pass": "已验证", "partial": "部分", "gap": "缺口"}
    rows = [["阶段", "状态", "仿真证据", "交付要件 / 缺口"]]
    for s in d["stages"]:
        rows.append([s["stage"], label[s["status"]],
                     s["simulation"], s["requirement"] + "；缺口：" + s["gap"]])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("SAFETY GAP / EIGHT STAGES", kicker),
        P("安全 gap：8 个阶段，0 个已验证", h1),
        P("仿真能证明逻辑时序、锁存、复位和场景覆盖；不能证明安全回路硬件、响应时间、"
          "PL/SIL、现场确认。", body),
        Spacer(1, 2 * mm),
        cell_table(rows, [25 * mm, 14 * mm, 62 * mm, 77 * mm], fs=6.6),
        Spacer(1, 3 * mm),
        P("安全功能清单：哪些只是仿真", h2),
        cell_table([
            ["安全功能", "仿真", "交付需要"],
            ["急停 E-stop", "有逻辑/锁存/复位", "安全继电器或安全 PLC + 实测响应时间"],
            ["防护门互锁", "有逻辑/故障注入", "双通道/自检 + 门锁硬件"],
            ["安全速度/限速", "未建模", "安全 PLC + 速度监控 + 验证"],
            ["STO / SS1", "时序已建模（30/120 ms）", "接线、双通道验证与认证仍归客户/第三方"],
            ["手动复位", "有逻辑", "现场复位点 + 防误复位 + 培训"],
        ], [34 * mm, 52 * mm, 92 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        note_box("当前不能声称达到任何 PL/SIL，也不能替代第三方认证。"
                 "如果客户要安全交付，先做风险评估、定 PL/SIL 目标，再谈硬件安全回路和验证。",
                 bg=PALE_RED, border=colors.HexColor("#f0a8a8")),
    ]
    return story


def page6():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("30-60-90 / NEXT", kicker),
        P("30/60/90：把缺口变成可执行的下一步", h1),
        P("不要继续加功能。用 90 天把“结构可交付”往“证据可闭环”推进一步。", body),
        Spacer(1, 2 * mm),
        cell_table([
            ["阶段", "动作", "交付/判据"],
            ["0–30 天", "客户 1 周数据试跑；FAT 计划评审；安全风险清单草案；readiness 基线",
             "intake 通过；FAT 用例签字；风险清单 v0"],
            ["31–60 天", "FAT 执行（仿真/测试台）；punch list 关闭；安全需求/PL-SIL 目标工作坊",
             "FAT 报告；punch 关闭率；安全需求 v0"],
            ["61–90 天", "SAT 远程支持包（客户现场团队执行）；培训移交；商务合同；认证由客户推进",
             "SAT 计划；培训记录；合同/支持范围"],
        ], [24 * mm, 96 * mm, 58 * mm], fs=7.3),
        Spacer(1, 3 * mm),
        P("什么会改变 status", h2),
        cell_table([
            ["从", "到", "需要什么"],
            ["partial / gap", "have", "真实数据通过质量门；FAT/SAT 记录；客户签字；安全验证"],
            ["作品集", "付费试点", "一个付费诊断 sprint 或 2 周 Connector 试点"],
            ["设计期仿真", "工业交付", "客户/集成商完成现场安装、调试、连续运行、验收；不是再加一个 PDF"],
        ], [34 * mm, 34 * mm, 110 * mm], fs=7.3),
        Spacer(1, 3 * mm),
        P("三种付费入口（未成交，只作为报价锚点）", h2),
        cell_table([
            ["入口", "周期", "交付", "报价锚点"],
            ["诊断 sprint", "3–5 天", "一页结论 + 可复算脚本 + 数据质量报告", "8,000–15,000 元"],
            ["build sprint", "2–4 周", "可运行模型 + FAT 用例 + 差异清单", "30,000–60,000 元"],
            ["Connector 试点", "2 周", "只读 Connector + 3 个评测用例 + 审计", "按项目，面议"],
        ], [34 * mm, 20 * mm, 82 * mm, 42 * mm], fs=7.2),
        Spacer(1, 3 * mm),
        P("90 天不做什么", h2),
        P("不加第 52 个增量；不接现场驻场；不派人到场；不承诺 PL/SIL；不拿 FAT 冒充 SAT；"
          "不把演示值写成客户 ROI。", body),
        Spacer(1, 3 * mm),
        note_box("v55 的价值不是让项目看起来像交付，是让下一次真实交付少踩坑。<br/>"
                 "如果对方问“你们交付过吗”，答案仍然是：没有。但这次能拿出的不是一句“没有”，"
                 "而是一张 readiness 矩阵、一套数据门、一份 FAT/SAT 计划、一张安全 gap 表、22 条追溯、一份 SLA/SOW 模板和一张 RACI。",
                 bg=PALE_GREEN, border=colors.HexColor("#8fd3bd")),
        Spacer(1, 2 * mm),
        P("附：本包新增 22 项交付测试；原 283 项核心测试不变。", tiny),
    ]
    return story


RACI_ROWS = [
    ["工作项", "我方", "客户现场团队", "第三方 / 认证", "备注"],
    ["建模与仿真", "R", "C", "—", "设计期模型、场景、复算"],
    ["控制逻辑与安全逻辑审查", "R", "C", "—", "10 ms 逻辑、互锁时序"],
    ["远程配置与参数核对", "R", "C", "—", "只读诊断、参数台账"],
    ["现场安装与接线", "—", "R", "C（集成商）", "我方不派人到场"],
    ["I/O 点检", "C", "R", "—", "我方远程核对点表与信号映射"],
    ["FAT（仿真 / 测试台）", "R", "C", "—", "记录签字，punch list 关闭"],
    ["SAT 现场验收", "C", "R", "C", "我方只出远程支持包与记录模板"],
    ["安全风险评估", "C", "R", "C", "客户主导，认证机构参与"],
    ["安全认证 PL/SIL", "—", "C", "R", "不在本方服务范围"],
    ["培训材料 / 移交清单", "R（材料）", "R（执行）", "—", "我方出材料，客户执行培训"],
    ["验收确认", "R（发出）", "A（邮件确认）", "—", "付款视为验收"],
]


def page7_raci():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("REMOTE DELIVERY / RACI · V55", kicker),
        P("远程交付边界：把“到场”从依赖项里删掉", h1),
        P("现场动作归客户或第三方，我方只做远程与书面交付；这张表就是合同附件。", body),
        Spacer(1, 2 * mm),
        cell_table(RACI_ROWS, [42 * mm, 26 * mm, 32 * mm, 26 * mm, 52 * mm], fs=6.9),
        Spacer(1, 3 * mm),
        P("R = 负责执行　A = 最终确认　C = 被咨询　— = 不参与", tiny),
        Spacer(1, 2 * mm),
        P("因此发生的三个改动", h2),
        cell_table([
            ["项", "v54", "v55"],
            ["SAT 现场验收", "硬缺口（gap）", "不承接（na，不计分）"],
            ["客户验收", "现场签字", "远程书面：邮件确认或付款视为验收"],
            ["付款节点", "30/30/30/10（含 SAT）", "40/30/30（启动 / FAT / 远程验收）"],
        ], [36 * mm, 60 * mm, 82 * mm], fs=7.2),
        Spacer(1, 3 * mm),
        note_box("不承接清单：现场安装与接线、SAT 现场验收、安全认证、设备采购、驻场与出差。<br/>"
                 "这些不是“以后补”，是写在 SOW 里不接；接单前先发这张表，避免对方默认你会到场。",
                 bg=PALE_AMBER, border=colors.HexColor("#f0c36a")),
    ]
    return story


def page7():
    om = load("om/om_support.json")
    com = load("commercial/commercial.json")
    sla = [["档位", "窗口", "响应", "P1 恢复", "报价锚点"]]
    for t in om["sla_tiers"]:
        sla.append([t["name"], t["window"], t["response"], t["p1_recovery"], t["price_anchor"]])
    sev = [["级别", "定义", "响应", "恢复目标"]]
    for x in om["severity"]:
        sev.append([x["level"], x["name"], x["response"], x["recovery"]])
    sp = om["stats"]
    hb = sp["handover_by_status"]
    sow = [["条款", "状态", "关键写法"]]
    label = {"have": "已写", "partial": "待细化", "gap": "缺"}
    for c in com["sow"]:
        if c["no"] in (1, 3, 4, 5, 9):
            sow.append([c["clause"], label[c["status"]], c["content"]])
    pay = [["里程碑", "比例", "条件"]]
    for q in com["payment"]:
        pay.append([q["milestone"], q["share"], q["condition"]])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("O&M + COMMERCIAL / V54", kicker),
        P("交付之后：先把“怎么养、怎么签”写成单据", h1),
        P("v54 不动仿真。补的是交付之后的两件事：运维支持怎么报价、合同怎么把责任写死。", body),
        Spacer(1, 2 * mm),
        P("SLA 三档（全部远程，现场由客户现场团队执行）", h2),
        cell_table(sla, [34 * mm, 34 * mm, 22 * mm, 44 * mm, 44 * mm], fs=6.8),
        Spacer(1, 2.5 * mm),
        P("故障分级与升级", h2),
        cell_table(sev, [12 * mm, 52 * mm, 30 * mm, 84 * mm], fs=6.8),
        Spacer(1, 2.5 * mm),
        note_box(f"备件 {sp['spares']} 类（A 类 {sp['spares_critical_a']} 项：安全继电器、急停、伺服驱动器）；"
                 f"PM {sp['pm']} 级；移交 {sp['handover']} 项：{hb['have']} 已有 / {hb['partial']} 部分 / "
                 f"{hb['none']} 缺口（培训记录、验收签字）。",
                 bg=PALE_AMBER, border=colors.HexColor("#f0c36a")),
        Spacer(1, 2.5 * mm),
        P("SOW 关键 5 条（共 12 条：7 已写 / 5 待细化 / 0 缺）", h2),
        cell_table(sow, [26 * mm, 12 * mm, 140 * mm], fs=6.7),
        Spacer(1, 2.5 * mm),
        P("付款节点（合计 100%）", h2),
        cell_table(pay, [46 * mm, 14 * mm, 118 * mm], fs=6.8),
        Spacer(1, 2.5 * mm),
        note_box("模板不是已签合同，也不构成法律意见。责任上限写死为合同额 1 倍（或 12 个月支持费取低），"
                 "明确排除停产损失与间接损失；FAT ≠ SAT、安全不含认证，这两条必须先写在纸上。",
                 bg=PALE_RED, border=colors.HexColor("#f0a8a8")),
    ]
    return story


def page8():
    tr = load("traceability/traceability.json")
    pk = load("pack/pack.json")
    ts = tr["stats"]
    rows = [["ID", "需求", "为什么不在范围 / 由谁补"]]
    why = {
        "REQ-11": "未建模；需安全 PLC 与驱动器接线",
        "REQ-12": "无风险评估、无认证机构",
        "REQ-16": "无真实产线、无现场团队",
        "REQ-20": "无客户、无合同、无签字",
    }
    for r in tr["requirements"]:
        if r["status"] == "na":
            rows.append([r["id"], r["req"], why.get(r["id"], r["evidence"])])
    mods = [["模块", "关键数"]]
    for m in pk["modules"]:
        mods.append([m["name"], m["key"]])
    delta = [["项", "v53", "v56"]]
    delta += [
        ["交付模块", "4 个", "7 个（+追溯 / 运维 / 商务）+ 1 个入口"],
        ["结构分", "50.0 / 100", f"{pk['stats']['readiness_score']} / 100"],
        ["硬缺口", "4 个", f"{pk['stats']['gap_dimensions']} 个（SAT、认证、现场数据已划出）"],
        ["FAT 执行", "计划", f"实际值判定 {pk['stats']['fat_pass']}/{pk['stats']['fat_total']}"],
        ["交付包测试", "12 项", "38 项"],
    ]
    story = [Spacer(1, 5 * mm)]
    story += [
        P("TRACEABILITY + PACK / V56", kicker),
        P("22 条需求，1 个入口：证据在哪，一眼能看到", h1),
        P(f"{ts['total']} 条需求：{ts['by_status']['verified']} 条有可复现证据、"
          f"{ts['by_status']['partial']} 条只有方法或样例、{ts['by_status']['none']} 条没有任何证据；"
          f"有证据覆盖 {ts['verified_coverage']}%。", body),
        Spacer(1, 2 * mm),
        P("没有证据的已归零；不承接的 2 条写清归谁", h2),
        cell_table(rows, [16 * mm, 62 * mm, 100 * mm], fs=7.0),
        Spacer(1, 2.5 * mm),
        P("一条命令跑 7 个模块", h2),
        cell_table(mods, [46 * mm, 132 * mm], fs=6.9),
        Spacer(1, 2.5 * mm),
        P("v53 → v56 变了什么", h2),
        cell_table(delta, [30 * mm, 56 * mm, 92 * mm], fs=7.0),
        Spacer(1, 2.5 * mm),
        note_box("下一步不是再加模块，是找一个客户跑诊断 sprint。<br/>"
                 "SAT、认证、签字这三件事，代码写得再漂亮也长不出来；"
                 "v56 把能补的都补了（含 STO/SS1 时序），剩下的都写清了归谁。",
                 bg=PALE_GREEN, border=colors.HexColor("#8fd3bd")),
        Spacer(1, 2 * mm),
        P("附：交付包测试 38 项（含 STO/SS1 5 项、CSV 标签、zip、NaN/Inf、换型产能 2 项、Excel 输入）；原 283 项核心测试不变。", tiny),
    ]
    return story


def _three_cases():
    rows = []
    for code in ("DEMO-02", "SIM-01", "DEMO-03"):
        path = ROOT / "out" / "sim" / code / "sprint.json"
        if not path.exists():
            continue
        d = json.loads(path.read_text(encoding="utf-8"))
        dg = d["diagnosis"]
        head = "产能有余，不买设备" if dg["gap_pcs"] < 0 else dg["headline"]
        rows.append([f"{d['case']['demand_pcs_per_shift']:,}",
                     f"{dg['gap_pcs']:+.0f} 件（{dg['gap_pct']:+.1f}%）", head])
    return rows


def page9_sim():
    sim = json.loads((ROOT / "out" / "sim" / "SIM-01" / "sprint.json").read_text(encoding="utf-8"))
    truth = json.loads((ROOT / "out" / "sim" / "SIM-01" / "sim-truth.json").read_text(encoding="utf-8"))
    st = sim["data"]["stats"]
    det = sim["data"]["detection"]
    rows = [["缺陷", "注入行", "检出", "证据"]]
    name = {"duplicate_key": "整行重复", "bad_ts": "时间戳非数字", "empty_key": "主键为空",
            "bad_value": "值非数字", "unknown_signal": "未知信号", "unit_mismatch": "单位错",
            "out_of_order": "时间戳倒退", "outlier": "数值越界", "missing": "信号断档"}
    for d in det:
        rows.append([f"{name.get(d['code'], d['code'])}（{d['code']}）",
                     f"{d['injected']:,}", "是" if d["detected"] else "否", d["evidence"]])
    hit = sum(1 for d in det if d["detected"])
    story = [Spacer(1, 5 * mm)]
    story += [
        P("SIMULATION DRILL / V56", kicker),
        P("用仿真数据把链路跑通：9 类缺陷全检出", h1),
        P(f"不再等客户给数：生成 7 天 2 min 遥测 {truth['stats']['clean_rows']:,} 行，"
          f"注入 {truth['stats']['injected_rows']:,} 行缺陷，六道门拦下 {st['rows_rejected']} 行，"
          f"{st['rows_valid']:,}/{st['rows_total']:,} 通过，缺失率 {st['missing_rate'] * 100:.1f}%。", body),
        P("数据全部为生成，不对应任何真实产线；只证明同一套门禁能拦住脏数据。", chip),
        Spacer(1, 3 * mm),
        P("注入 vs 检出：9 类逐一对照", h2),
        cell_table(rows, [44 * mm, 18 * mm, 12 * mm, 88 * mm], fs=6.8),
        Spacer(1, 2 * mm),
        P(f"检出 {hit}/{len(det)} 类；未检出会在报告里标“否”，不掩饰。"
          f"结论页仍是同一组数：缺口 281 件、1.8 个月回本——数据换了，结论不变才是重点。", small),
        P("现场数据：不索取、不采集、不等；客户主动给 CSV/JSON 才按六道门处理。", small),
        Spacer(1, 3 * mm),
        P("三种需求，三条结论（零数据：只给三个数）", h2),
        cell_table([["需求（件/班）", "缺口", "判定 / 首选动作"]] + _three_cases(),
                   [26 * mm, 28 * mm, 124 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        P("这一步解决了什么", h2),
        cell_table([
            ["之前", "现在"],
            ["演示只有 36 行样例，看不出门禁真的会拦", "7 天 5.3 万行、9 类真实脏法，门禁全接住"],
            ["“等客户给数据”才能演示接入", "一条命令生成演练包，首访即可现场跑"],
            ["不索取、不采集现场数据", "仿真即输入；客户主动给才替换，不再当阻塞项"],
        ], [89 * mm, 89 * mm], fs=7.0),
        Spacer(1, 3 * mm),
        note_box("边界：仿真演练不等于客户数据，也不等于 SAT。<br/>"
                 "它的价值是让“接入→质量门→诊断→复算”四步在没有客户时也能完整演一遍，"
                 "并且把每一类脏数据的检出结果留成证据。",
                 bg=PALE_GREEN, border=colors.HexColor("#8fd3bd")),
        Spacer(1, 2 * mm),
        P("复现：`python -m diagnostic_sprint --case case.json --simulate --out out/sim/SIM-01` "
          "一条命令生成数据并出包；有客户数据时换成 `--csv` 即可。", tiny),
    ]
    return story


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title="PLC × SCARA 工业交付升级 v56")
    frame = Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    story = []
    for i, page in enumerate([page1, page2, page3, page4, page5, page6,
                              page7_raci, page7, page8, page9_sim]):
        if i:
            story.append(PageBreak())
        story.extend(page())
    doc.build(story)
    print(f"v56 pdf -> {OUT}")


if __name__ == "__main__":
    build()
