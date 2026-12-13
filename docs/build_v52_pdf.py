"""生成 v52 投递版 4 页卡：总览 + Emulate3D 迁移 + Agent 评测 + Connector 权限。"""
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
OUT = ROOT / "docs" / "项目升级-v52-投递版.pdf"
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

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.8,
                      leading=12.6, textColor=INK, spaceAfter=3, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=10.6, textColor=MUTED,
                       spaceAfter=2)
tiny = ParagraphStyle("tiny", parent=body, fontSize=7.0, leading=9.6, textColor=MUTED,
                      spaceAfter=1)
h1 = ParagraphStyle("h1", parent=body, fontSize=20, leading=25, spaceAfter=3)
kicker = ParagraphStyle("kicker", parent=body, fontSize=7.8, leading=10, textColor=ACCENT,
                        spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.6, leading=13.6, textColor=INK,
                    spaceBefore=4, spaceAfter=2)
chip = ParagraphStyle("chip", parent=body, fontSize=7.6, leading=10, textColor=GREEN)
quote = ParagraphStyle("quote", parent=body, fontSize=8.4, leading=12.0, textColor=INK,
                       leftIndent=6, rightIndent=6, spaceBefore=2, spaceAfter=2)


def P(t, style=body):
    return Paragraph(t, style)


def cell_table(rows, widths, fs=7.6, header_bg=ACCENT, zebra=True):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 2.8,
                                spaceAfter=0)
            if i == 0:
                st = ParagraphStyle("h", parent=st, textColor=colors.white,
                                    fontName="CJK")
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TOPPADDING", (0, 0), (-1, -1), 3.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.6),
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
    canvas.drawString(16 * mm, 7.0 * mm, "PLC × SCARA · v52 投递版 · 设计期仿真 · 现场验证 N/A")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / 4")
    canvas.restoreState()


def page1():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("PROJECT STATUS / v52 · 2026-12-13", kicker),
        P("从“作品集”升级为“岗位证据包”", h1),
        P("不是再加第 52 个增量；把 51 个增量收成 3 张岗位卡，让招聘方在 7 分钟内看懂。", body),
        P("设计期仿真 · 现场验证 N/A · 无付费客户 · 不冒充产线交付", chip),
        Spacer(1, 3 * mm),
        P("这轮升级改了什么", h2),
        cell_table([
            ["项目状态", "现在是什么"],
            ["版本", "v51.2 → v52 投递版；仿真逻辑与 600 s baseline 不变"],
            ["核心模型", "PLC × SCARA 设计期仿真；10 ms 软 PLC；600 s baseline 143 件 / UPH 858 / OEE 94.6%"],
            ["证据", "283 项测试；7/7 交付自检；225 项工业 4.0 检查；5 个验收场景"],
            ["决策层", "诊断 API；20 参数台账；156 格需求×毛利图；四行业复算"],
            ["新增", "A Emulate3D 迁移卡；B Agent 评测卡；C Connector 权限卡"],
            ["边界", "设计期仿真；现场验证 N/A；不冒充产线交付；商业价值未验证"],
        ], [30 * mm, 148 * mm], fs=7.8),
        Spacer(1, 3 * mm),
        P("三条岗位线，各自缺什么、用哪张卡补", h2),
        cell_table([
            ["岗位线", "代表岗位", "这轮补的证据", "怎么用"],
            ["工业仿真 / 数字孪生", "BairesDev — Controls Automation Engineer (Emulate3D)", "A 卡：现有模型 → Emulate3D/Unity 等价映射 + 10 天 ramp", "第一附件；技术面讲 10 分钟"],
            ["工业 AI / Agent", "Bjak — Applied AI Engineer；Mapping Intelligence", "B 卡：eval + guardrails；C 卡：Connector 权限矩阵", "B 线简历；技术面 demo"],
            ["Python 后端 / AI 平台", "云体科技；BairesDev — Senior GenAI", "API / 测试 / 可观测性；B 卡", "简历 bullet；作品集附件"],
        ], [32 * mm, 55 * mm, 60 * mm, 31 * mm], fs=7.4),
        Spacer(1, 3 * mm),
        P("7 分钟评审路线", h2),
        cell_table([
            ["顺序", "看什么", "时间", "目的"],
            ["1", "docs/边界与验证.pdf", "1 分钟", "先看边界，避免把仿真当交付"],
            ["2", "docs/主线版.pdf", "3 分钟", "三个问题、三个动作"],
            ["3", "docs/项目升级-v52-投递版.pdf 第 2–4 页", "3 分钟", "三条岗位线各自缺什么、怎么补"],
        ], [12 * mm, 74 * mm, 20 * mm, 72 * mm], fs=7.6),
        Spacer(1, 3 * mm),
        note_box("这次升级不改变项目结论，只改变招聘方看到结论的速度。<br/>"
                 "项目仍然是设计期仿真；它证明方法、测试和边界，不证明某家厂一定怎样。",
                 bg=PALE_GREEN, border=colors.HexColor("#8fd3bd")),
        Spacer(1, 3 * mm),
        P("投递使用说明：不同岗位只看不同卡，不要第一封就发整包", h2),
        cell_table([
            ["岗位线", "第一封附件", "不要发"],
            ["A 工业仿真", "主线版 + 边界卡 + A 卡", "54 页案例、40 文件整包"],
            ["B 工业 AI / Agent", "主线版 + B 卡 + C 卡 + Connector 样例", "51 个增量清单"],
            ["C Python 后端", "主线版 + B 卡 + API 样例", "全套代码、训练数据"],
        ], [32 * mm, 96 * mm, 50 * mm], fs=7.4),
    ]
    return story


def page2():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("CARD A / INDUSTRIAL SIMULATION", kicker),
        P("没有 Emulate3D 商用经验，怎么讲成可执行迁移", h1),
        P("不冒充会用；把“我有什么、缺什么、10 天怎么补”写成一张表。", body),
        Spacer(1, 2 * mm),
        P("现有模型 → Emulate3D / Unity 对应物", h2),
        cell_table([
            ["现有模型（Python）", "Emulate3D / Unity 对应物", "迁移难点", "现有证据"],
            ["10 ms 软 PLC 扫描", "PLC logic / signal mapping / scan cycle", "扫描顺序、I/O 刷新、任务优先级", "600 s baseline 143 件"],
            ["输送 / 挡停 / 料箱", "conveyor / photo-eye / stop pin / box generator", "传感器时序、去抖、堵料/满箱", "5 个验收场景"],
            ["SCARA 运动学 / 轨迹", "robot joint/linear axes, target, reach", "关节限位、奇异点、节拍", "P50/P95 3.55 s"],
            ["安全互锁", "safety logic / fault injection / reset", "安全回路、锁存、复位", "急停/故障场景"],
            ["OEE / 验收", "KPI dashboard / scenario tests / report", "口径、数据源、可复现", "OEE 94.6%"],
        ], [37 * mm, 64 * mm, 48 * mm, 29 * mm], fs=7.4),
        Spacer(1, 3 * mm),
        P("10 天 ramp：先交第一版可运行模型，不承诺产线节拍", h2),
        cell_table([
            ["天", "交付", "验收"],
            ["1–2", "装许可、导布局、列 I/O 与信号表", "场景能空跑"],
            ["3–4", "输送/挡停/料箱 + PLC I/O", "143 件 baseline 逻辑复现"],
            ["5–6", "SCARA 取放 + 节拍", "单次取放 3.55 s 对齐"],
            ["7–8", "故障注入 + 安全互锁", "急停/停机能复位"],
            ["9–10", "5 个验收场景 + OEE 报告", "差异清单 + 未建模项"],
        ], [12 * mm, 96 * mm, 70 * mm], fs=7.6),
        Spacer(1, 3 * mm),
        P("不能承诺的", h2),
        P("不承诺 10 天达到客户产线节拍；不承诺商用 Emulate3D 项目经历；不承诺替代现场调试。"
          "只承诺第一版可运行模型、差异清单和可复现的验收脚本。", body),
        Spacer(1, 2 * mm),
        note_box("30 秒答法：我没有商用 Emulate3D，但我有等价的 PLC / 输送 / 机器人 / 互锁模型和 283 项测试。"
                 "给我许可和 10 天，我先交一版可运行模型和差异清单；达不到基线，不浪费你们时间。",
                 bg=LIGHT, border=LINE),
        Spacer(1, 3 * mm),
        P("技术面 5 个追问，先准备好答法", h2),
        cell_table([
            ["追问", "答法"],
            ["为什么不用 Emulate3D？", "许可/环境不在我手里；我先用 Python 证明控制逻辑和验收口径，工具层是可迁移的。"],
            ["10 天怎么保证？", "按 layout → I/O → 输送 → 机器人 → 故障 → 验收拆里程碑；第 10 天交差异清单，不承诺产线节拍。"],
            ["你懂 Unity / C# 吗？", "不冒充商用经验；我能读结构、改脚本，但迁移难点在信号时序和节拍，不在按钮。"],
            ["你怎么验收？", "5 个场景 + JSON 产物 + OEE 报告；和现有 283 项测试同一套 eval-first 口径。"],
            ["会不会拖期？", "10 天付费试点，按里程碑付款；达不到基线不进入第二期。"],
        ], [34 * mm, 144 * mm], fs=7.4),
    ]
    return story


def page3():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("CARD B / AI AGENT", kicker),
        P("把“283 项测试”翻译成 Agent 评测与 guardrails", h1),
        P("不是“我会调 LLM”，是“我能证明它不胡说、不越权、可回退”。", body),
        Spacer(1, 2 * mm),
        P("Agent 风险 → 本项目证据 → 面试口径", h2),
        cell_table([
            ["Agent 风险", "本项目证据", "面试怎么讲"],
            ["数字幻觉", "所有数字从 JSON / 工具返回；LLM 只解释", "tool-first, LLM explains"],
            ["工具调用错", "tool schema、错误码、重试 / 回退", "validate args before execution"],
            ["越权 / 危险动作", "只读 API、人工确认、审计", "read-only + confirmation + audit"],
            ["回归 / 质量", "283 tests、7/7 audit、5 scenarios", "eval-first, not demo-first"],
            ["成本 / 延迟", "10 ms scan、600 s replay、JSON artifacts", "measure, don't guess"],
        ], [38 * mm, 92 * mm, 48 * mm], fs=7.5),
        Spacer(1, 3 * mm),
        P("最小 eval 表：6 个指标就够面试讲", h2),
        cell_table([
            ["指标", "最小口径", "本项目可给的值"],
            ["task success", "5 个验收场景通过率", "5/5"],
            ["tool-call success", "schema 校验 + 执行成功", "283 项测试覆盖"],
            ["numeric consistency", "输出数字与 JSON 一致", "100% 由产物读取"],
            ["unauthorized action", "只读 / 写操作边界", "只读 + 人工确认"],
            ["p95 latency", "诊断 API 响应", "本地 API，可复现"],
            ["cost / run", "单次诊断 token / 计算", "规则回退可零 LLM"],
        ], [43 * mm, 75 * mm, 60 * mm], fs=7.5),
        Spacer(1, 3 * mm),
        P("10 分钟面试 demo：三段就够", h2),
        P("① 输入 3 个数（需求 / 毛利 / 换型）→ 工具返回 JSON；<br/>"
          "② Agent 只解释 JSON，每个结论带 source_id；<br/>"
          "③ 注入坏输入 / 越权请求 → 触发错误码或拒绝，不编数字。", body),
        Spacer(1, 2 * mm),
        note_box("边界：不是企业级 LLM 平台；没有多租户生产经验；不冒充。"
                 "这张卡证明的是 eval-first 的方法，不是生产规模。",
                 bg=PALE_AMBER, border=colors.HexColor("#f0c36a")),
        Spacer(1, 3 * mm),
        P("90 词 pitch（B 线冷邮件 / LinkedIn）", h2),
        note_box("I build evaluation-first AI applications for industrial operations: Python, RAG, agent workflows, "
                 "and reproducible artifacts. My current project ships with 283 automated tests and a 7/7 release audit; "
                 "it turns PLC, conveyor, robot, and safety constraints into tool calls with explicit guardrails. "
                 "I’m looking for a remote role where messy manufacturing assumptions need to become tools your team can actually use.",
                 bg=LIGHT, border=LINE),
        Spacer(1, 3 * mm),
        P("三个必问问题，答不上来就不要编", h2),
        cell_table([
            ["问题", "可用答法"],
            ["你有生产级 Agent 吗？", "没有企业级生产规模；我有 eval-first 的设计、283 项测试和可复现产物。生产规模需要团队补。"],
            ["怎么防幻觉？", "数字只从工具/JSON 返回；LLM 只解释；每个结论带 source_id；写动作要人工确认。"],
            ["怎么评估？", "6 个指标：task success、tool-call success、numeric consistency、unauthorized action、p95、cost/run。"],
        ], [42 * mm, 136 * mm], fs=7.4),
    ]
    return story


def page4():
    story = [Spacer(1, 5 * mm)]
    story += [
        P("CARD C / CONNECTOR", kicker),
        P("从“只读 Connector 样例”到“多租户权限矩阵”", h1),
        P("企业级 Connector 的难点不是调 API，是 schema、权限、空结果、超时、重试、审计。", body),
        Spacer(1, 2 * mm),
        P("六层最小实现与验收", h2),
        cell_table([
            ["层", "最小实现", "验收"],
            ["Auth", "OAuth / API key + tenant_id + role", "401 / 403"],
            ["Tool schema", "name / input / output / error codes", "schema validation"],
            ["Data scope", "tenant_id + object filter", "cross-tenant test"],
            ["Audit", "who / what / when / source_id", "trace one decision"],
            ["Human-in-loop", "write actions require confirmation", "no silent write"],
            ["Observability", "latency / error rate / cost", "p95 + error budget"],
        ], [30 * mm, 92 * mm, 56 * mm], fs=7.6),
        Spacer(1, 3 * mm),
        P("样例链路：PLM BOM 变更 → 影响分析 → ECO 草稿", h2),
        P("get_bom_revision → diff_bom → find_affected_items → draft_eco (no commit) → audit", body),
        P("除 draft_eco 外全部只读；draft_eco 只生成草稿，不提交；每一步返回 JSON 和 source_id。", small),
        Spacer(1, 2 * mm),
        P("多租户最小测试集", h2),
        cell_table([
            ["用例", "期望"],
            ["A 租户读 B 租户对象", "403 / 404，不泄露存在性"],
            ["viewer 调 write", "403"],
            ["token 过期", "401 + 错误码"],
            ["对象不存在", "404 + 结构化错误"],
            ["部分失败", "207 / 结构化错误，不吞"],
            ["审计追溯", "能追到 who / what / when / source_id"],
        ], [76 * mm, 102 * mm], fs=7.6),
        Spacer(1, 3 * mm),
        P("边界", h2),
        P("这是样例，不是 Mapping Intelligence 真实 API；没有生产多租户；"
          "只证明设计思路和测试口径。", body),
        Spacer(1, 2 * mm),
        note_box("面试口径：我没做过企业级 Connector，但我知道它会死在哪——权限、空结果、超时、重试、审计。"
                 "给我一个只读接口和两个场景，两周做一版 Connector + 3 个评测用例；做不出来不用付第二期。",
                 bg=LIGHT, border=LINE),
        Spacer(1, 3 * mm),
        P("两周付费试点：先证明能接通，再谈生产", h2),
        cell_table([
            ["阶段", "交付", "验收"],
            ["第 1 周", "只读 Connector：auth、schema、tenant filter、错误码", "A 租户不能读 B；空结果/超时可控"],
            ["第 2 周", "3 个评测用例 + 审计日志 + 交接文档", "每个结论可追 source_id；失败有结构化错误"],
            ["不承诺", "生产多租户、写操作、SLA", "这些要你们的规范和基础设施"],
        ], [26 * mm, 96 * mm, 56 * mm], fs=7.4),
        Spacer(1, 3 * mm),
        P("见面前先问对方三个问题", h2),
        cell_table([
            ["问题", "为什么问"],
            ["1.0 最缺哪个 Connector？", "决定先接 PLM、MES 还是 ERP；不要泛泛做“万能连接器”。"],
            ["哪些对象必须只读？", "先划权限边界；写操作一律人工确认，不做静默写。"],
            ["多租户现在是共享库还是独立 schema？", "决定 tenant_id 过滤、审计和测试怎么写。"],
        ], [62 * mm, 116 * mm], fs=7.4),
    ]
    return story


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title="PLC × SCARA 项目升级 v52 投递版")
    frame = Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    story = []
    for i, page in enumerate([page1, page2, page3, page4]):
        if i:
            story.append(PageBreak())
        story.extend(page())
    doc.build(story)
    print(f"v52 pdf -> {OUT}")


if __name__ == "__main__":
    build()
