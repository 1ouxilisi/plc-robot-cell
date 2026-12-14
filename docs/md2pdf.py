"""通用 Markdown → A4 PDF（中文，reportlab）。供私信稿、长文等复用。"""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
pdfmetrics.registerFont(TTFont("CJK", FONT, subfontIndex=0))

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#6b7785")
ACCENT = colors.HexColor("#0b6bcb")
LINE = colors.HexColor("#d7e0ea")
PALE = colors.HexColor("#f3f7fb")

_styles = getSampleStyleSheet()
body = ParagraphStyle("body", parent=_styles["BodyText"], fontName="CJK", fontSize=8.6,
                      leading=13.2, textColor=INK, spaceAfter=3, wordWrap="CJK")
h1 = ParagraphStyle("h1", parent=body, fontSize=18, leading=24, spaceAfter=4)
h2 = ParagraphStyle("h2", parent=body, fontSize=10.4, leading=14.4, textColor=colors.white,
                    backColor=ACCENT, borderPadding=(3, 5, 3, 5), spaceBefore=10,
                    spaceAfter=6)
label = ParagraphStyle("label", parent=body, fontSize=8.8, leading=12.6,
                       textColor=ACCENT, spaceBefore=5, spaceAfter=2)
label.keepWithNext = 1
msg = ParagraphStyle("msg", parent=body, fontSize=8.6, leading=13.4, backColor=PALE,
                     borderPadding=(6, 7, 6, 7), borderColor=LINE, borderWidth=0.5,
                     spaceAfter=1)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=9, firstLineIndent=-9, spaceAfter=2)
numbered = ParagraphStyle("num", parent=body, leftIndent=13, firstLineIndent=-13,
                          spaceAfter=3)
sub = ParagraphStyle("sub", parent=body, fontSize=11, leading=15.5, textColor=MUTED,
                     spaceAfter=10)


def em(text: str) -> str:
    """**x** → 主题色强调（CJK 字体无粗体，用颜色代替）。"""
    return re.sub(r"\*\*(.+?)\*\*", r'<font color="#0b6bcb">\1</font>', text)


def _table(rows: list[list[str]], width: float, fs: float = 7.6):
    cooked = []
    for i, row in enumerate(rows):
        cells = [Paragraph(c, ParagraphStyle("c", parent=body, fontSize=fs, leading=fs + 3.4,
                                            spaceAfter=0,
                                            textColor=colors.white if i == 0 else INK))
                 for c in row]
        cooked.append(cells)
    t = Table(cooked, colWidths=[width] if len(rows[0]) == 1 else None, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def flows(src: Path, width: float):
    out: list = []
    buf: list[str] = []
    tbl: list[list[str]] = []

    def flush_msg():
        if buf:
            out.append(Paragraph(em("<br/>".join(buf)), msg))
            buf.clear()

    def flush_tbl():
        if tbl:
            out.append(_table([r[:] for r in tbl], width))
            out.append(Spacer(1, 5))
            tbl.clear()

    for raw in src.read_text(encoding="utf-8").splitlines():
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
            out.append(Paragraph(em(line[2:]), h1))
        elif line.startswith("## "):
            flush_msg()
            out.append(Paragraph(em(line[3:]), h2))
        elif line.startswith("> "):
            buf.append(line[2:].strip())
        elif re.match(r"^\*\*\d-\d", line):
            flush_msg()
            out.append(Paragraph(line.strip("*").replace("**", "", 1), label))
        elif re.match(r"^\d+\. ", line):
            flush_msg()
            out.append(Paragraph(em(line), numbered))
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


def render(src: str | Path, out: str | Path, footer_left: str, title: str = "") -> Path:
    src, out = Path(src), Path(out)
    doc = BaseDocTemplate(str(out), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                          topMargin=14 * mm, bottomMargin=15 * mm,
                          title=title or src.stem, author="张鸿鑫")

    def deco(canvas, _doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(16 * mm, 10.5 * mm, A4[0] - 16 * mm, 10.5 * mm)
        canvas.setFont("CJK", 6.8)
        canvas.setFillColor(MUTED)
        canvas.drawString(16 * mm, 7.0 * mm, footer_left)
        canvas.drawRightString(A4[0] - 16 * mm, 7.0 * mm, f"第 {canvas.getPageNumber()} 页")
        canvas.restoreState()

    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=deco)])
    doc.build(flows(src, doc.width))
    print("pdf ->", out)
    return out


if __name__ == "__main__":
    import sys
    render(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")