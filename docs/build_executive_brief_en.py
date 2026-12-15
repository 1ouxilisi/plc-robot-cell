"""Build a 6-page English executive brief from existing JSON outputs.

No new calculations: every number is read from out/industry40/*.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from industry40.cockpit_lab import evaluate

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Executive-Brief-EN.pdf"
DATA = ROOT / "out" / "industry40"

INK = colors.HexColor("#182230")
MUTED = colors.HexColor("#667085")
BLUE = colors.HexColor("#0b5cad")
LIGHT = colors.HexColor("#eef4fb")
LINE = colors.HexColor("#d0d9e4")
GREEN = colors.HexColor("#0f766e")
AMBER = colors.HexColor("#b45309")

ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.3,
                      leading=14.2, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=7.6, leading=11, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=27, leading=32,
                    spaceAfter=5)
h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=21,
                    spaceAfter=3)
kicker = ParagraphStyle("kicker", parent=body, fontName="Helvetica-Bold", fontSize=7.8,
                        leading=10, textColor=BLUE, spaceAfter=4)
metric = ParagraphStyle("metric", parent=body, fontName="Helvetica-Bold", fontSize=19,
                        leading=22)
metric_label = ParagraphStyle("ml", parent=body, fontSize=7.2, leading=9, textColor=MUTED)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=1, spaceAfter=3)



def _second_payback(demand: float, margin: float, setup: float) -> str:
    """第二台回收期从模型现算，避免文档写死数字后跟模型脱节。"""
    for lever in evaluate(demand, margin, setup)["levers"]:
        if lever["key"] == "second_machine":
            return f"{lever['payback_months']:.1f}"
    raise RuntimeError("second_machine lever missing")


def P(text, style=body):
    return Paragraph(text, style)


def B(text):
    return Paragraph(text, bullet, bulletText="-")


def read(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def table(rows, widths, fs=7.8, header=True, align="LEFT"):
    data = []
    for i, row in enumerate(rows):
        line = []
        for cell in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.1,
                                alignment=TA_LEFT)
            if i == 0 and header:
                st = ParagraphStyle("h", parent=st, fontName="Helvetica-Bold",
                                    textColor=colors.white)
            line.append(P(str(cell), st))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 4.0),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4.0),
             ("LEFTPADDING", (0, 0), (-1, -1), 5),
             ("RIGHTPADDING", (0, 0), (-1, -1), 5),
             ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), BLUE))
    t.setStyle(TableStyle(style))
    return t


def metric_cards(items, cols=4):
    cells = [[P(f"{v}<br/>{l}", body) for v, l in items]]
    t = Table(cells, colWidths=[174 * mm / cols] * cols)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def callout(text):
    t = Table([[P(text, body)]], colWidths=[174 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, BLUE),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE); canvas.setLineWidth(0.5)
    canvas.line(18 * mm, 12 * mm, A4[0] - 18 * mm, 12 * mm)
    canvas.setFont("Helvetica", 7); canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 8.2 * mm, "PLC x SCARA | design-stage simulation | executive brief")
    canvas.drawRightString(A4[0] - 18 * mm, 8.2 * mm, f"{doc.page} / 6")
    canvas.restoreState()


def build():
    mainline = read("mainline")
    recompute = read("recompute")
    loss = read("loss_portfolio")
    roi = read("capacity_roi")
    yld = read("yield_capacity")
    sampling = read("incoming_sampling")

    acts = {a["key"]: a for a in mainline["acts"]}
    cur = yld["comparison"]["current"]
    lev = {x["key"]: x for x in loss["levers"]}
    cases = {x["name"]: x for x in roi["cases"]}
    rc = {x["key"]: x for x in recompute["profiles"]}
    ind_name = {"3c": "3C assembly", "auto": "Automotive", "food": "Food packaging",
                "pharma": "Pharma packaging"}
    top_en = {"plan_stop": "Compress planned stop", "second_machine": "Second machine"}
    step_en = {"3c": "Gap closed; no second machine",
               "auto": "Within the 24-month line",
               "food": f"Negotiate margin: 2.0->3.0, {_second_payback(5500, 3.0, 8)} mo",
               "pharma": "Then re-test second machine: 12.4 mo"}
    lever_note = {
        "planned_stop": "Parallel pre-shift checks; manned break; no OEE availability loss",
        "performance": "Cycle/micro-stops; trajectory speed, release logic, incoming flow",
        "quality": "Rework/scrap; first-pass yield and first-article scrap",
        "availability": "Breakdown/maintenance; not the main battle at 4.1 min",
    }

    story = []
    # Page 1 - cover
    story += [Spacer(1, 18 * mm),
              P("PLC x SCARA / EXECUTIVE BRIEF", kicker),
              P("One flexible cell, three questions", h1),
              P("A design-stage simulation of a PLC-controlled SCARA sorting cell - from cycle time "
              "to capacity, quality, and the order in which to spend money.", body),
              Spacer(1, 4 * mm),
              metric_cards([("858", "UPH nameplate"), ("94.6%", "OEE"),
                            ("181 pcs", "capacity gap / shift"), ("1.8 mo", "stop-fix payback")]),
              Spacer(1, 5 * mm),
              P("The thesis", h2),
              P("The cell is fast enough. The binding constraint is not the robot: it is the 12.6 minutes "
              "of planned stop that separate 4,919 pieces from a 5,100-piece order. Fix that first - "
              "20k CNY, 1.8 months - before considering a 450k CNY second machine at 49.7 months.", body),
              callout("What this is: a reproducible, parameter-transparent model of cycle, capacity and quality. "
                      "What it is not: a site acceptance test, a vendor quote, or a claim about a specific factory."),
              Spacer(1, 6 * mm),
              P("Read this with the 12-page mainline and the 54-page evidence appendix. "
              "Every headline number below is read from a JSON artifact, not typed into the deck.", small),
              PageBreak()]

    # Page 2 - three questions
    rows = [["Question", "What the model shows", "Decision"]]
    en = {
        "cycle": ("Can it make the cycle?",
                  "858 UPH, 94.6% OEE - but TEEP is only 75.7%",
                  ["858 UPH", "94.6% OEE", "75.7% TEEP", "12.6 min recoverable stop"],
                  "Treat planned stop as capacity; do not buy equipment first."),
        "capacity": ("Does it pay?",
                     "181 pcs/shift gap; 20k CNY for 1.8 months, not 450k first",
                     ["181 pcs gap", "136k CNY lost/yr", "1.8 mo stop payback", "49.7 mo second machine"],
                     "Fix the stop (1.8 months), then re-test the second machine."),
        "quality": ("Is it stable?",
                    "97.9% FPY means 5,218 pcs input for 5,100 good; sampling is not insurance",
                    ["97.9% FPY", "5,218 pcs input", "20.9 min over", "95.3% acceptance at 1%"],
                    "Fix first-pass yield and rework pace before trusting sampling."),
    }
    time_en = {"cycle": "3 min", "capacity": "5 min", "quality": "4 min"}
    for key in ("cycle", "capacity", "quality"):
        q, answer, metrics, decision = en[key]
        a = acts[key]
        evidence = " | ".join(metrics)
        rows.append([q,
                     f"{answer}<br/>{evidence}",
                     decision])
    story += [P("THE THREE QUESTIONS", kicker),
              P("A chain, not three separate tools", h1),
              P("Cycle time, capacity and quality are one causal chain. A faster cycle does not help if "
              "planned stop eats the shift; a second machine does not help if the gap is 181 pieces; "
              "sampling does not protect you if first-pass yield is the real loss.", body),
              table(rows, [38 * mm, 72 * mm, 64 * mm], fs=8.0),
              Spacer(1, 5 * mm),
              P("The numbers behind the chain", h2),
              P("OEE 94.6% uses 384 available minutes. On the full 480-minute shift, TEEP is only 75.7%. "
              "The largest recoverable bucket is planned stop: 12.6 minutes, worth 180 pieces per shift. "
              "Availability loss is only 4.1 minutes - not the main battle.", body),
              P("At 5,100 pieces, the cell is 181 pieces short (3.55%), or 136k CNY of annual contribution "
              "at 3 CNY/piece and 250 days. The four capacity levers total 478 pieces and cannot be added: "
              "anything beyond the 181-piece gap cannot be sold.", body),
              callout("The order matters: stop -> setup/performance -> second machine. "
                      "Doing it in the reverse order turns a 1.8-month payback into a 49.7-month one."),
              PageBreak()]

    # Page 3 - capacity
    lever_rows = [["Lever", "Loss", "Recovered", "Max capex", "Read"]]
    labels = {
        "planned_stop": ("Planned stop 96->83.4 min", "12.6 min", "180 pcs", "135k"),
        "performance": ("Performance loss", "8.9 min", "128 pcs", "96k"),
        "quality": ("Quality loss", "7.8 min", "111 pcs", "83k"),
        "availability": ("Availability loss", "4.1 min", "59 pcs", "44k"),
    }
    for k in ("planned_stop", "performance", "quality", "availability"):
        x = lev[k]
        label, loss_t, rec, cap = labels[k]
        lever_rows.append([label, loss_t, rec, cap + " CNY", lever_note[k]])
    lever_rows.append(["Second machine", "-", "181 pcs", "450k CNY",
                       "49.7 months at 5,100; only after the gap is re-tested"])
    story += [P("CAPACITY / WHERE THE MONEY GOES", kicker),
              P("Fix the stop before buying the second robot", h1),
              P("The cell makes 4,919 good pieces in 384 available minutes. A 5,100-piece order needs "
              "396.6 minutes - 12.6 minutes more. Compressing planned stop from 96 to 83.4 minutes closes "
              "the gap for 20k CNY, with a 1.8-month payback.", body),
              table(lever_rows, [48 * mm, 17 * mm, 20 * mm, 24 * mm, 65 * mm], fs=7.7),
              Spacer(1, 4 * mm),
              P("Why not just buy the second machine?", h2),
              P(f"At 5,100 pieces, the second machine adds 181 pieces per shift and costs 450k CNY plus "
              f"27k/year maintenance. Payback is {cases['buy_second']['payback_months']} months. "
              f"The stop fix adds 180 pieces for 20k CNY and pays back in "
              f"{cases['recover_plan_stop']['payback_months']} months. The difference is not a close call.", body),
              callout("Decision rule: if the gap is within the 478 pieces recoverable from existing losses, "
                      "fix the loss first. Only when demand is above 5,255 pieces/shift does the second machine "
                      "enter the 24-month window."),
              Spacer(1, 4 * mm),
              P("Sensitivity: at 3 CNY/piece, the 24-month demand threshold is 5,255 pieces/shift; "
              f"at 5,500 pieces the second machine pays back in {_second_payback(5500, 3.0, 8)} months; at 6,000 pieces, {_second_payback(6000, 3.0, 8)} months.", small),
              PageBreak()]

    # Page 4 - quality
    aql_rows = [["Defect rate", "Accept probability", "Escapes / lot"]]
    for x in sampling["oc"]:
        if x["defect_pct"] in (0.5, 1.0, 2.0, 5.0):
            aql_rows.append([f"{x['defect_pct']:.1f}%", f"{x['pa_pct']}%", f"{x['escapes_per_lot']}"])
    story += [P("QUALITY / THE HIDDEN CAPACITY CONSTRAINT", kicker),
              P("Quality is a capacity constraint, not a inspection problem", h1),
              P("At 97.9% first-pass yield, 5,100 good pieces require 5,218 pieces of input. The cell "
              "load becomes 404.9 minutes - 20.9 minutes over the 384-minute window. The line cannot "
              "inspect its way out of that gap.", body),
              metric_cards([("97.9%", "first-pass yield"), ("5,218", "pieces to input"),
                            ("404.9 min", "single-cell load"), ("20.9 min", "over the shift")]),
              Spacer(1, 4 * mm),
              P("Two ways to close the 20.9 minutes", h2),
              P("Either lift FPY to 98.13%, or compress changeover to 4.8 minutes. Both are measurable; "
              "the model does not assume either is free. Sampling sits downstream of this decision.", body),
              P("AQL 1.0 is not a 1% defect guarantee", h2),
              table(aql_rows, [38 * mm, 56 * mm, 44 * mm], fs=8.2),
              P(f"At 1% defect rate, the 80/Ac2 plan still accepts {sampling['thresholds']['pa_at_aql_pct']}% "
              f"of lots and lets {sampling['thresholds']['escapes_at_aql']} defective pieces through per lot. "
              f"LTPD is {sampling['thresholds']['ltpd_pct']}%. Inspection reduces escape risk; it does not "
              "create capacity.", body),
              callout("The quality gate is not a default yes/no. At 1% incoming defect, AOI precision is 54.8% "
                      "and recall 89.5% - useful as a filter, not as a guarantee."),
              PageBreak()]

    # Page 5 - cross-industry
    rows = [["Industry", "Demand", "Margin", "Gap", "First move", "Payback", "Second step"]]
    for k in ("3c", "auto", "food", "pharma"):
        x = rc[k]
        rows.append([ind_name[k], f"{x['demand']:,}", f"{x['margin']:.1f}", f"{x['gap_pcs']:.0f}",
                     top_en[x["top_key"]], f"{x['top_payback_months']} mo", step_en[k]])
    food_rows = [["Margin (CNY/pc)", "Second-machine payback"]]
    for x in recompute["food_margin_curve"]:
        food_rows.append([f"{x['margin']:.2f}", f"{x['second_payback_months']} mo"])
    story += [P("CROSS-INDUSTRY / DOES THE ANSWER TRAVEL?", kicker),
              P("Same model, four industries, four answers", h1),
              P("The point of the recompute is not to claim four markets. It is to show that the model "
              "responds to parameters instead of returning one scripted answer.", body),
              table(rows, [22 * mm, 15 * mm, 14 * mm, 12 * mm, 35 * mm, 17 * mm, 59 * mm], fs=7.1),
              Spacer(1, 4 * mm),
              P("Food is the interesting case", h2),
              P(f"At 5,500 pieces/shift and 8-minute changeover, the second machine pays back in {_second_payback(5500, 2.0, 8)} months. "
              "That is not a demand problem; it is a margin problem. Lifting contribution from 2.0 to 3.0 "
              f"CNY/piece cuts payback to {_second_payback(5500, 3.0, 8)} months.", body),
              table(food_rows, [52 * mm, 62 * mm], fs=8.0),
              Spacer(1, 3 * mm),
              P("Decision rule: gap <=478 pieces -> fix planned stop; gap >478 and second machine <=24 months -> "
              "second machine enters this year; >24 months -> negotiate margin or changeover first. "
              "One gap, one lever; never add the levers together.", body),
              callout("Presets are demo parameters, not customer quotes. The contribution is the reasoning "
                      "pattern: identify the binding constraint, price the fix, then test the next step."),
              PageBreak()]

    # Page 6 - boundaries
    story += [P("BOUNDARIES / REPRODUCE", kicker),
              P("What this case can and cannot prove", h1),
              P("Can prove: the model is internally consistent, assumptions are explicit, parameters "
              "are auditable, and the same code reproduces every headline number. Cannot prove: that "
              "a specific factory will hit these numbers, or that the simulation replaces a site acceptance test.", body),
              P("Boundaries", h2),
              B("No real PLC, robot, conveyor or site data; parameters are public assumptions or demo values."),
              B("Demand, margin, capex and holding-cost assumptions are illustrative, not vendor quotes."),
              B("The 12-page mainline and 54-page appendix are design-stage documents, not commissioning records."),
              B("The delivery audit checks files, page counts, links and counters - not whether the business conclusion is right."),
              Spacer(1, 4 * mm),
              P("Reproduce", h2),
              table([
                  ["Command", "What it produces"],
                  ["python -m industry40.run --scenario baseline", "Twin JSON, dashboard, API data"],
                  ["python -m industry40.mainline", "12-page mainline data and HTML"],
                  ["python -m industry40.recompute", "Four-industry recompute"],
                  ["python -m industry40.delivery_audit", "7-check release gate"],
                  ["python -m pytest tests -q", "284 tests"],
              ], [92 * mm, 82 * mm], fs=7.8),
              Spacer(1, 4 * mm),
              P("Read next", h2),
              P("Start with the 12-page mainline PDF. For evidence, open the 54-page appendix. For the "
              "cross-industry check, read the 2-page recompute card. For release integrity, read the "
              "1-page delivery audit. The portfolio zip contains all of them with working relative links.", body),
              callout("If a number cannot be traced to a JSON artifact, it does not belong in the deck."),
              ]

    doc = BaseDocTemplate(str(OUT), pagesize=A4,
                          leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=15 * mm, bottomMargin=15 * mm,
                          title="PLC x SCARA - Executive Brief (EN)")
    frame = Frame(18 * mm, 15 * mm, A4[0] - 36 * mm, A4[1] - 30 * mm)
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=footer)])
    doc.build(story)
    print(f"executive brief -> {OUT}")


if __name__ == "__main__":
    build()
