"""把《30 条私信》Markdown 渲染成手机可读的 A4 PDF。"""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "30条私信-可直接发.md"
OUT = ROOT / "docs" / "30条私信-可直接发-v56.pdf"
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LINE = colors.HexColor("#d7e0ea")
PALE = colors.HexColor("#f3f7fb")

styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="CJK", fontSize=8.6,
                      leading=13.2, textColor=INK, spaceAfter=3, wordWrap="CJK")
small = ParagraphStyle("small", parent=body, fontSize=7.4, leading=10.4, textColor=MUTED)
h1 = ParagraphStyle("h1", parent=body, fontSize=17, leading=22, spaceAfter=4)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.4, leading=14, textColor=colors.white,
                    backColor=ACCENT, borderPadding=(3, 5, 3, 5), spaceBefore=9,
                    spaceAfter=6)
label = ParagraphStyle("label", parent=body, fontSize=8.8, leading=12.6,
                       textColor=ACCENT, spaceBefore=5, spaceAfter=2)
msg = ParagraphStyle("msg", parent=body, fontSize=8.6, leading=13.4, backColor=PALE,
                     borderPadding=(6, 7, 6, 7), borderColor=LINE, borderWidth=0.5,
                     spaceAfter=1)
label.keepWithNext = 1
bullet = ParagraphStyle("bullet", parent=body, leftIndent=9, firstLineIndent=-9,
                        spaceAfter=2)


def em(text: str) -> str:
    """**x** -> 主题色强调（CJK 字体没有粗体，用颜色代替）。"""
    return re.sub(r"\*\*(.+?)\*\*", r'<font color="#0b6bcb">\1</font>', text)


def md_table(rows: list[list[str]], fs: float = 7.6):
    cooked = []
    for i, row in enumerate(rows):
        cells = []
        for c in row:
            st = ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.4, spaceAfter=0,
                                textColor=colors.white if i == 0 else INK)
            cells.append(Paragraph(c, st))
        cooked.append(cells)
    n = len(rows[0])
    widths = [A4[0] - 32 * mm] if n == 1 else None
    t = Table(cooked, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def flows():
    lines = SRC.read_text(encoding="utf-8").splitlines()
    out: list = []
    buf: list[str] = []
    tbl: list[list[str]] = []

    def flush_msg():
        if buf:
            out.append(Paragraph(em("<br/>".join(buf)), msg))
            buf.clear()

    def flush_tbl():
        if tbl:
            out.append(md_table([r[:] for r in tbl]))
            out.append(Spacer(1, 5))
            tbl.clear()

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("|"):
            flush_msg()
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            tbl.append(cells)
            continue
        flush_tbl()
        if line.startswith("# "):
            flush_msg()
            out.append(Paragraph(line[2:], h1))
        elif line.startswith("## "):
            flush_msg()
            out.append(Paragraph(line[3:], h2))
        elif re.match(r"^\*\*\d-\d", line):
            flush_msg()
            out.append(Paragraph(line.strip("*").replace("**", "", 1), label))
        elif line.startswith(">"):
            txt = line[1:].strip()
            buf.append(txt if txt else "")
        elif line.startswith("- "):
            flush_msg()
            out.append(Paragraph("· " + em(line[2:]), bullet))
        elif line.startswith("---"):
            flush_msg()
            out.append(Spacer(1, 4))
        elif line.strip() == "":
            flush_msg()
        else:
            flush_msg()
            out.append(Paragraph(em(line), body))
    flush_msg()
    flush_tbl()
    return out


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
    canvas.setFont("CJK", 6.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.0 * mm, "30 条私信 · v56 · 远程工业诊断 · 只发一次，不追问")
    canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"第 {canvas.getPageNumber()} 页")
    canvas.restoreState()


def build():
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=14 * mm, bottomMargin=15 * mm,
                          title="30 条私信：填两个空就能发",
                          author="张鸿鑫")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=footer)])
    doc.build(flows())
    print("dm ->", OUT)


if __name__ == "__main__":
    build()