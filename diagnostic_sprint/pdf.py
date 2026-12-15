"""诊断 sprint 的两页 PDF：一页结论 + 一页数据质量报告。"""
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

FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
GREEN = colors.HexColor("#0f766e")
LIGHT = colors.HexColor("#f3f7fb")
LINE = colors.HexColor("#d7e0ea")
PALE_GREEN = colors.HexColor("#ecfdf5")
PALE_AMBER = colors.HexColor("#fffbeb")
PALE_RED = colors.HexColor("#fef2f2")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.6,
                      leading=12.2, textColor=INK, spaceAfter=3, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.2, leading=10.0, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=17, leading=22, spaceAfter=2)
kicker = ParagraphStyle("kicker", parent=body, fontSize=7.6, leading=9.8, textColor=ACCENT,
                        spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.2, leading=13.0, spaceBefore=4, spaceAfter=2)
chip = ParagraphStyle("chip", parent=body, fontSize=7.4, leading=9.6, textColor=GREEN)
tiny = ParagraphStyle("tiny", parent=body, fontSize=6.9, leading=9.2, textColor=MUTED)


def P(t, style=body):
    return Paragraph(t, style)


def cell_table(rows, widths, fs=7.2, header_bg=ACCENT):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 2.6, spaceAfter=0)
            if i == 0:
                st = ParagraphStyle("h", parent=st, textColor=colors.white)
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.2),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
    ]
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


def _fmt_money(v) -> str:
    if v is None:
        return "—"
    return f"{v:,.0f} 元"


def _footer(code: str, label: str, total: int = 1):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
        canvas.setFont("CJK", 6.8)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 7.0 * mm, f"诊断 sprint · {code} · {label}")
        canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"{canvas.getPageNumber()} / {total}")
        canvas.restoreState()
    return draw


def _page_conclusion(s: dict):
    c = s["case"]
    d = s["diagnosis"]
    levers = s["levers"]
    story = [Spacer(1, 6 * mm)]
    story += [
        P(f"DIAGNOSTIC SPRINT / 一页结论 · {c['client_code']}", kicker),
        P(d["headline"], h1),
        P(f"{c['client_label']} · {c['industry']} · 生成 {s['generated_at'][:10]} · "
          f"数据状态：{s['data']['status']}", chip),
        Spacer(1, 3 * mm),
        P("输入（仿真口径，未现场核实）" if c["is_demo"] else "输入（客户提供，未现场核实）", h2),
        cell_table([
            ["需求", "单件毛利", "换型时间", "班次 / 年天数"],
            [f"{c['demand_pcs_per_shift']:,.0f} 件/班",
             f"{c['margin_cny_per_piece']:.2f} 元/件",
             f"{c['changeover_min']:.0f} min",
             f"1 班 / {c['days_per_year']:.0f} 天"],
        ], [50 * mm, 42 * mm, 34 * mm, 52 * mm], fs=8.2),
        Spacer(1, 3 * mm),
        P("关键数", h2),
        cell_table([
            ["缺口", "年损失贡献", "首选动作", "回收期"],
            [f"{d['gap_pcs']:,.0f} 件/班（{d['gap_pct']:.1f}%）",
             _fmt_money(d["annual_lost_contribution_cny"]),
             d["top_action"]["label"],
             f"{d['top_action']['payback_months']} 个月"
             if d["top_action"].get("payback_months") else "—"],
        ], [50 * mm, 46 * mm, 46 * mm, 36 * mm], fs=8.2),
        Spacer(1, 3 * mm),
        P("四条杠杆：做哪条、值多少、多久回本", h2),
    ]
    rows = [["动作", "增量（件/班）", "年化（元）", "投入（元）", "回收（月）", "说明"]]
    for lv in levers:
        rows.append([
            lv["label"],
            f"{lv['gain_value']:,.0f}" if lv.get("gain_value") else "—",
            _fmt_money(lv.get("annual_gain_cny")),
            _fmt_money(lv.get("capex_cny")) if lv.get("capex_cny") is not None else "—",
            f"{lv['payback_months']}" if lv.get("payback_months") else "—",
            lv.get("note", ""),
        ])
    story.append(cell_table(rows, [42 * mm, 20 * mm, 28 * mm, 24 * mm, 16 * mm, 42 * mm],
                            fs=6.6))
    story += [
        Spacer(1, 3 * mm),
        P("结论在哪翻：需求 ±400 件", h2),
    ]
    sens = [["需求（件/班）", "缺口/余量（件）", "判定", "首选动作", "回收期", "年损失"]]
    for r in s["sensitivity"]:
        sens.append([f"{r['demand']:,.0f}", f"{r['gap_pcs']:,.0f}", r["verdict"],
                     r["top_action"], f"{r['payback_months']}" if r["payback_months"] else "—",
                     _fmt_money(r["annual_lost_cny"])])
    story.append(cell_table(sens, [30 * mm, 26 * mm, 26 * mm, 50 * mm, 22 * mm, 30 * mm], fs=7.0))
    rank = s.get("sensitivity_rank") or []
    if rank:
        parts = [f"{r['label']} ±{r['impact_cny']/10000:.1f} 万" for r in rank]
        flip = next((r for r in rank if r["flips_verdict"]), None)
        line = "先确认哪个数（单因子 ±10%，按年损失影响排序）：" + " ＞ ".join(parts) + "。"
        if flip:
            line += f"其中{flip['label']}一变，结论会翻。"
        story.append(P(line, small))
    story += [
        Spacer(1, 3 * mm),
        P("30 天动作（不改设备，先验证）", h2),
    ]
    for i, a in enumerate(d["next_30d"], 1):
        story.append(P(f"{i}. {a}"))
    story += [
        Spacer(1, 3 * mm),
        note_box("交付方式：远程交付，不含现场。验收 = 交付物邮件确认或付款；"
                 "现场安装、SAT、安全认证、设备采购均不在范围内。<br/>"
                 "边界：结论只基于输入口径的三数与数据，未做现场核实、未测真实节拍；"
                 "四类损失不可相加，缺口封顶；不承诺产量或收益。",
                 bg=PALE_RED, border=colors.HexColor("#f0a8a8")),
        Spacer(1, 2 * mm),
        P("下一步：① build sprint（2–4 周，模型 + FAT 用例 + 差异清单）；"
          "② 直接进入 O&M 远程支持。复算方式见同包 recompute 脚本与计算轨迹 JSON。", tiny),
    ]
    return story


def _page_data(s: dict):
    data = s["data"]
    c = s["case"]
    story = [Spacer(1, 6 * mm)]
    if data["status"] == "未提供数据":
        story += [
            P(f"DATA QUALITY / 数据质量报告 · {c['client_code']}", kicker),
            P("数据质量报告：未收到数据", h1),
            P("这一页先给接入要求；数据到位后 1 个工作日内替换成真实统计与门禁结果。", body),
            Spacer(1, 3 * mm),
            P("需要客户提供", h2),
            cell_table([
                ["项目", "要求"],
                ["格式", "CSV 或 JSON，一行一个点"],
                ["必需列", "ts / asset_id / signal / value；unit 可选"],
                ["时间", "连续 1 周，或至少 3 个班次"],
                ["粒度", "≤ 1 s；至少覆盖一个完整换型与一次故障"],
                ["口径", "信号名对照表、单位、班次日历"],
            ], [30 * mm, 148 * mm], fs=7.6),
            Spacer(1, 3 * mm),
            P("六道质量门（数据到位后逐条判）", h2),
            cell_table([
                ["门", "查什么", "不通过怎么处理"],
                ["schema", "必需列是否齐", "缺列直接拒绝，不猜"],
                ["timestamps", "是否数字、是否单调", "确认单位是 s 还是 ms"],
                ["duplicates", "同 ts+asset+signal 重复", "去重保留首行，告警"],
                ["units", "单位与期望是否一致", "告警，客户确认后改"],
                ["missing", "缺失率", ">5% 告警，不插值"],
                ["outliers", "|z|>4 的异常点", "先查量程/单位，不直接删"],
            ], [26 * mm, 66 * mm, 86 * mm], fs=7.4),
            Spacer(1, 3 * mm),
            note_box(data["boundary"], bg=PALE_AMBER),
            Spacer(1, 2 * mm),
            P("交付边界：数据质量报告只描述数据可用性，不代表工艺或安全结论。", tiny),
        ]
        return story

    st = data["stats"]
    story += [
        P(f"DATA QUALITY / 数据质量报告 · {c['client_code']}", kicker),
        P(f"数据质量报告：{st['rows_valid']}/{st['rows_total']} 行通过，"
          f"{st['rows_rejected']} 行拒绝", h1),
        P(f"来源：{c['data_note'] or data['status']}；先过门，再进诊断。", body),
        Spacer(1, 3 * mm),
        cell_table([
            ["总行", "有效", "拒绝", "资产", "信号", "跨度", "缺失率", "异常"],
            [f"{st['rows_total']}", f"{st['rows_valid']}", f"{st['rows_rejected']}",
             f"{st['assets']}", f"{st['signals']}", f"{st['time_span_s']:g} s",
             f"{st['missing_rate'] * 100:.1f}%", f"{st['outliers']}"],
        ], [20 * mm, 20 * mm, 20 * mm, 18 * mm, 18 * mm, 24 * mm, 30 * mm, 22 * mm], fs=7.8),
        Spacer(1, 3 * mm),
        P("六道质量门", h2),
    ]
    gates = [["质量门", "状态", "说明"]]
    for g in data["gates"]:
        gates.append([g["label"], g["status"].upper(), g["detail"]])
    story.append(cell_table(gates, [30 * mm, 20 * mm, 128 * mm], fs=7.4))
    issues = data["errors"] + data["warnings"]
    story += [Spacer(1, 3 * mm), P("错误与告警（按代码汇总）", h2)]
    if issues:
        agg = {}
        for it in issues:
            agg[it["code"]] = agg.get(it["code"], 0) + 1
        story.append(P("；".join(f"{c} × {n}" for c, n in agg.items()), small))
    else:
        story.append(P("无错误、无告警：样例通过全部门。注意“通过门”不等于“数据可用于验收”。"))
    det = data.get("detection") or []
    if det:
        story += [Spacer(1, 3 * mm), P("演练：注入 9 类缺陷，门禁检出几类", h2)]
        d_rows = [["缺陷", "注入行", "检出", "证据"]]
        for d in det:
            d_rows.append([d["code"], d["injected"], "是" if d["detected"] else "否", d["evidence"]])
        story.append(cell_table(d_rows, [34 * mm, 20 * mm, 16 * mm, 88 * mm], fs=6.8))
        hit = sum(1 for d in det if d["detected"])
        story.append(P(f"检出 {hit}/{len(det)} 类；未检出的会在报告里明确标“否”，不掩饰。", small))
    story += [
        Spacer(1, 3 * mm),
        P("需要客户书面确认的三件事", h2),
        P("1. 信号名与现场测点一一对应（asset_id / signal 对照表）。"),
        P("2. 单位与量程（尤其是 s 与 ms、pcs 与件）。"),
        P("3. 缺失与异常的处置口径：剔除、插值还是保留并标注。"),
        Spacer(1, 3 * mm),
        note_box(data["boundary"], bg=PALE_AMBER),
        Spacer(1, 2 * mm),
        P("复算入口：同包 `计算轨迹-%s.json` 与 `recompute-%s.py`；"
          "脚本不依赖本项目仓库，对方可自行验证。" % (c["client_code"], c["client_code"]),
          tiny),
    ]
    return story


def build_pdfs(sprint: dict, out_dir: str | Path) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    c = sprint["case"]
    names = sprint["deliverables"]
    paths = {}
    for key, pages in (("conclusion_pdf", [_page_conclusion]),
                       ("data_pdf", [_page_data])):
        path = out / names[key]
        doc = BaseDocTemplate(str(path), pagesize=A4,
                              leftMargin=16 * mm, rightMargin=16 * mm,
                              topMargin=12 * mm, bottomMargin=13 * mm,
                              title=f"诊断 sprint · {c['client_code']}")
        frame = Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)
        doc.addPageTemplates([PageTemplate(id="all", frames=[frame],
                                           onPage=_footer(c["client_code"], c["client_label"], 1))])
        story = []
        for i, page in enumerate(pages):
            if i:
                story.append(PageBreak())
            story.extend(page(sprint))
        doc.build(story)
        paths[key] = str(path)
    return paths


def _trial_page(s: dict):
    """试算版：只给结论与量级，不给动作清单、翻转表、复算脚本。"""
    c, d = s["case"], s["diagnosis"]
    gap = f"{d['gap_pcs']:,.0f}"
    if d["top_action"]["key"] == "second_machine":
        head = f"缺口 {gap} 件/班：四条损失全叠也补不上，该进设备预算了"
    elif d["gap_pcs"] <= 0:
        head = f"产能有余（余 {abs(d['gap_pcs']):,.0f} 件/班）：这台先别买"
    else:
        head = f"缺口 {gap} 件/班：先把现有损失吃干，别急着买第二台"
    story = [Spacer(1, 8 * mm),
             P(f"TRIAL / 试算结论 · {c['client_code']} · 未付费", kicker),
             P(head, h1),
             P(f"{c['client_label']} · {c['industry']} · 生成 {s['generated_at'][:10]} · 远程试算",
               chip),
             Spacer(1, 4 * mm),
             P("你给的三个数", h2),
             cell_table([["需求", "单件毛利", "换型时间"],
                         [f"{c['demand_pcs_per_shift']:,.0f} 件/班",
                          f"{c['margin_cny_per_piece']:.2f} 元/件",
                          f"{c['changeover_min']:.0f} min"]],
                        [58 * mm, 58 * mm, 58 * mm], fs=8.6),
             Spacer(1, 4 * mm),
             P("算出什么", h2),
             cell_table([["产能缺口", "折年损失贡献", "结论"],
                         [f"{d['gap_pcs']:,.0f} 件/班（{d['gap_pct']:.1f}%）",
                          _fmt_money(d["annual_lost_contribution_cny"]),
                          "扩产" if d["verdict"].startswith("扩产") else "先改善"]],
                        [52 * mm, 52 * mm, 70 * mm], fs=8.6),
             Spacer(1, 5 * mm),
             note_box("这份试算只回答一个问题：该不该花那笔钱。"
                      "<br/>完整版（基础档 4,800 元）另有：四条杠杆各值多少与多久回本、"
                      "需求在哪儿让结论翻转、30 天动作清单、数据质量页、复算脚本、20 分钟复盘。",
                      bg=PALE_AMBER, border=colors.HexColor("#f0c36a")),
             Spacer(1, 4 * mm),
             P("口径：缺口按 480 min/班、换型线性折算；四类损失不可相加，缺口封顶；"
               "只基于你给的三个数，未做现场核实，不承诺产量或收益。", small)]
    return story


def build_trial_pdf(sprint: dict, out_dir: str | Path) -> str:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    c = sprint["case"]
    path = out / f"试算结论-{c['client_code']}.pdf"

    def watermark(canvas, doc):
        _footer(c["client_code"], c["client_label"], 1)(canvas, doc)
        canvas.saveState()
        canvas.setFont("CJK", 44)
        canvas.setFillColor(colors.Color(0.6, 0.6, 0.6, alpha=0.13))
        canvas.translate(A4[0] / 2, A4[1] / 2)
        canvas.rotate(30)
        canvas.drawCentredString(0, 0, "试算版 · 未付费 · 仅供判断")
        canvas.restoreState()

    doc = BaseDocTemplate(str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=12 * mm, bottomMargin=13 * mm,
                          title=f"试算结论 · {c['client_code']}")
    frame = Frame(16 * mm, 13 * mm, A4[0] - 32 * mm, A4[1] - 25 * mm)
    doc.addPageTemplates([PageTemplate(id="t", frames=[frame], onPage=watermark)])
    doc.build(_trial_page(sprint))
    return str(path)
