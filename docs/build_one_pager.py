"""生成一页英文案例卡（作品集/申请用）。"""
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
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LIGHT = colors.HexColor("#f2f6fb")
LINE = colors.HexColor("#d5dde7")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.2,
                      leading=11.3, textColor=INK, spaceAfter=2.2)
small = ParagraphStyle("small", parent=body, fontSize=7.1, leading=9.6, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=19, leading=23, spaceAfter=1)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.6, leading=13.5, textColor=ACCENT,
                    spaceBefore=5, spaceAfter=2.4)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=7, bulletIndent=1, spaceAfter=1.6)


def build() -> Path:
    base = json.loads((ROOT / "out/scenarios/baseline/result.json").read_text(encoding="utf-8"))
    o, c, cyc = base["oee"], base["counts"], base["cycle"]
    robot = base["robot"]
    safety = json.loads((ROOT / "out/safety/assessment.json").read_text(encoding="utf-8"))
    sf = {f["sf_id"]: f for f in safety["functions"]}

    left = [
        Paragraph("What it is", h2),
        Paragraph(
            "A complete pick-and-place cell: the conveyor indexes a part to a stopper, a photoelectric "
            "sensor confirms position, a soft PLC issues a 100 ms start pulse, a SCARA robot picks and "
            "places it into A/B bins, then the PLC counts, releases the stopper and changes bins when full. "
            "Every number here is produced by the repository, not estimated.", body),
        Paragraph("Control design", h2),
        Paragraph("- IEC 61131-3 IL runtime, 10 ms scan: input image → program → output image; TON, CTU, R_TRIG, latches, interlocks.", bullet),
        Paragraph("- 17 networks / 140 lines: start latch, fault latch, 120 ms debounce, permissive chain, start pulse, 8 s Done timeout, counting, bin change, stack light.", bullet),
        Paragraph("- Dual protection: robot Fault bit plus a PLC timeout; reset requires safety conditions restored. Robot interface is only 5 bits.", bullet),
        Paragraph("Robot &amp; dynamics", h2),
        Paragraph("- 2R inverse kinematics (elbow-down) with workspace, joint and Z checks; Cartesian straight-line interpolation with trapezoidal profiles at 10 ms.", bullet),
        Paragraph("- Joint speed limit triggers 0.85× replanning. Rigid-body dynamics M(q)qdd + C(q,qd)qd + F(qd) = τ with 1.2 kg payload; joint limit 31.2 N·m.", bullet),
        Paragraph(f"• Peak torque {robot['max_torque_nm']:.1f} N·m ({robot['max_torque_ratio']*100:.0f}% of limit) on the B-bin return; speed remains the cycle-time constraint.", bullet),
        Paragraph("AI operations layer", h2),
        Paragraph("- ModelScope API-Inference: Qwen3.5-27B shift diagnosis; InternVL3.5-241B returns 401, auto-fallback to Qwen3.5-122B-A10B for 24-image AOI review.", bullet),
        Paragraph("- 24-image zero-shot after label repair: 20 returned, 60.0% accuracy, 100% NG recall, 55.6% precision; old 70.8% is invalid due to duplicate label folders.", bullet),
        Paragraph("- Local CPU binary model (ResNet18, 626 unique images, 5-fold CV): OOF 94.6% accuracy, F1(NG) 0.712, AUC 0.966; 96.8% / 0.769 on a single 94-image holdout as a pipeline demo; validation only.", bullet),
        Paragraph("- AOI quality-gate replay: 527 PASS / 42 REVIEW / 51 REJECT / 6 ESCAPE; 0.18 is recall-first; cross-fitted cost 142, not a universal saving claim.", bullet),
        Paragraph("- Optional: CoppeliaSim 3D replay (visual only); Modbus TCP HIL-lite matches baseline (143 parts, 94.6% OEE).", bullet),
    ]
    ev_path = ROOT / "out/ai/diagnosis_eval.json"
    if ev_path.exists():
        ev = json.loads(ev_path.read_text(encoding="utf-8"))
        left.insert(-1, Paragraph(
            f"- Diagnosis guardrail: {ev['agreement']}/{ev['live_calls']} live bottleneck labels agree with the rule engine; "
            f"{ev['fallbacks']} network fallback; {ev['total_tokens']:,} tokens.", bullet))

    result_rows = [
        ["Baseline, 600 s, seed 7", ""],
        ["Output / good", f"{c['placed']} / {c['good']} parts"],
        ["Throughput", f"{o['uph']:.0f} UPH"],
        ["Cycle P50 / P95", f"{cyc['p50_s']:.2f} / {cyc['p95_s']:.2f} s"],
        ["Availability / performance / quality", f"{o['availability']*100:.1f}% / {o['performance']*100:.1f}% / {o['quality']*100:.1f}%"],
        ["OEE", f"{o['oee']*100:.1f}%"],
        ["Faults / MTTR", f"{c['faults']} / {base['faults']['mttr_s']:.1f} s"],
    ]
    table = Table(result_rows, colWidths=[47 * mm, 33 * mm])
    table.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef6")),
        ("FONTNAME", (0, 0), (-1, -1), "CJK"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.4),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
    ]))

    right = [
        Paragraph("Acceptance snapshot", h2), table, Spacer(1, 1.5 * mm),
        Paragraph("Verification", h2),
        Paragraph(f"• 82 automated tests (PLC 7, kinematics 7, dynamics 4, safety 4, cell 6, HMI 2, AI 16, Coppelia 5, HIL 4, Industry 4.0 27); 5 acceptance scenarios.", bullet),
        Paragraph("- Industry 4.0 layer: 7 AAS-style assets, 94 UNS/OPC UA mappings, SQLite historian, hash-chained traceability, digital twin dashboard/API, startable OPC UA server/MQTT publisher.", bullet),
        Paragraph("- Starved infeed: 666 UPH / OEE 74.3% — bottleneck moves upstream. 127 injected 30 ms sensor glitches: no false starts.", bullet),
        Paragraph("- 3% fault storm: 93.2% OEE, 97.3% availability; 5 s E-stop: latch, reset and restart verified.", bullet),
        Paragraph("Safety (simplified, not certified)", h2),
        Paragraph(f"• SF1/SF2: Category 3, PL d, MTTFd 40 years, DCavg 90%, PFHd ≈ {sf['SF1']['pfhd_per_h']:.1e}/h.", bullet),
        Paragraph(f"• Response chain {safety['response']['total_ms']:.0f} ms &lt; 250 ms; ISO 13855 distance {safety['response']['safety_distance_mm']:.0f} mm &lt; 600 mm fence.", bullet),
        Paragraph("- Modbus TCP read-only HMI (FC01/02/03/04) with a live terminal dashboard; HMI never writes to the PLC.", bullet),
        Paragraph("Scope", h2),
        Paragraph("- Self-initiated simulation; no employer, production line or proprietary data is claimed.", bullet),
        Paragraph("- Rigid-body dynamics only: no joint compliance, backlash or friction identification.", bullet),
        Paragraph("- Safety assessment uses typical MTTFd and simplified PFHd; mass production needs component data and third-party review.", bullet),
        Paragraph("Reproduce", h2),
        Paragraph("python -m pytest tests -q&nbsp;&nbsp;·&nbsp;&nbsp;python analysis/run_scenarios.py<br/>"
                  "python safety/assessment.py&nbsp;&nbsp;·&nbsp;&nbsp;python viz/animate.py", small),
    ]

    story = [
        Paragraph("PLC × SCARA Flexible Sorting Cell", h1),
        Paragraph("Soft PLC · robot integration · cycle-time and OEE acceptance", ParagraphStyle(
            "sub", parent=body, fontSize=9.5, leading=12, textColor=MUTED)),
        Paragraph("Self-initiated simulation case · 2026 · ~8,680 lines Python + 140 lines IEC 61131-3 IL", small),
        Spacer(1, 2 * mm),
    ]

    kpi = Table([[
        Paragraph("<font size=16 color='#0b6bcb'>94.6%</font><br/><font size=6.8 color='#6b7785'>OEE</font>", body),
        Paragraph("<font size=16 color='#0b6bcb'>858</font><br/><font size=6.8 color='#6b7785'>UPH</font>", body),
        Paragraph("<font size=16 color='#0b6bcb'>3.55 s</font><br/><font size=6.8 color='#6b7785'>cycle P50</font>", body),
        Paragraph("<font size=16 color='#0b6bcb'>82</font><br/><font size=6.8 color='#6b7785'>tests</font>", body),
        Paragraph("<font size=16 color='#0b6bcb'>71%</font><br/><font size=6.8 color='#6b7785'>torque limit</font>", body),
    ]], colWidths=[34 * mm] * 5)
    kpi.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.4, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    story.append(kpi)
    story.append(Spacer(1, 2 * mm))

    cols = Table([[left, right]], colWidths=[88 * mm, 88 * mm])
    cols.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 5),
        ("LEFTPADDING", (1, 0), (1, 0), 5),
        ("RIGHTPADDING", (1, 0), (1, 0), 0),
    ]))
    story.append(cols)
    story.append(Spacer(1, 1 * mm))
    story.append(Paragraph(
        "<b>Repository</b> plc/program.il · plc/runtime.py · plc/modbus_server.py · robot/scara.py + trajectory.py + dynamics.py · "
        "cell/simulate.py · safety/assessment.py · hmi/watch.py · ai/ · industry40/ · tests/ (82)", small))
    story.append(Paragraph(
        "All metrics and figures are generated by the repository; no employer, production line or proprietary data is claimed.", small))

    out = ROOT / "docs" / "one-pager-en.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=17 * mm, rightMargin=17 * mm,
                            topMargin=10 * mm, bottomMargin=9 * mm,
                            title="PLC x SCARA Flexible Sorting Cell", author="Self-initiated simulation case")
    doc.build(story)
    return out


if __name__ == "__main__":
    print("pdf ->", build())
