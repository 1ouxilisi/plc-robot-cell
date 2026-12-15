"""交付自检：在发出去之前，用机器把“文件在、页数对、链接通、计数一致”验一遍。

不是新计算器，也不改任何业务口径；只检查已经生成的交付物。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .counts import CORE_TESTS, INDUSTRIAL40_TESTS as I40_TESTS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "industry40"
SCHEMA = "plc-scara/delivery-audit/1.0"
INCREMENTS = 51
TESTS = CORE_TESTS
INDUSTRIAL40_TESTS = I40_TESTS
MAINLINE_PAGES = 12
RECOMPUTE_PAGES = 2
APPENDIX_PAGES = 54
AUDIT_PAGES = 1
BOUNDARY_PAGES = 1
V52_PAGES = 4
V55_PAGES = 9
V56_PAGES = 10

PDFS = {
    "docs/主线版.pdf": MAINLINE_PAGES,
    "docs/边界与验证.pdf": BOUNDARY_PAGES,
    "docs/换厂复算.pdf": RECOMPUTE_PAGES,
    "docs/案例说明.pdf": APPENDIX_PAGES,
    "docs/Executive-Brief-EN.pdf": 6,
    "docs/上架包/一页案例-中文.pdf": 1,
    "docs/上架包/One-Pager-EN.pdf": 1,
    "docs/项目升级-v52-投递版.pdf": V52_PAGES,
    "docs/工业交付升级-v55.pdf": V55_PAGES,
    "docs/工业交付升级-v56.pdf": V56_PAGES,
}


def _pages(path: Path) -> int | None:
    try:
        r = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else None


def _missing_links(path: Path) -> list[str]:
    if not path.exists():
        return ["<missing html>"]
    text = path.read_text(encoding="utf-8", errors="ignore")
    missing = []
    for href in re.findall(r'href="([^"]+)"', text):
        if href.startswith(("http://", "https://", "#", "mailto:", "javascript:")):
            continue
        target = (path.parent / href.split("#")[0].split("?")[0]).resolve()
        if not target.exists():
            missing.append(href)
    return sorted(set(missing))


def _check(cid: str, label: str, ok: bool, detail: str) -> dict:
    return {"id": cid, "label": label, "ok": bool(ok), "detail": detail}


def build_audit(root: Path = ROOT) -> dict:
    checks = []

    missing = [rel for rel in PDFS if not (root / rel).exists()]
    checks.append(_check("files", "核心 PDF 齐全", not missing,
                         f"{len(PDFS)} 份 PDF 都在" if not missing else "缺：" + "、".join(missing)))

    page_rows = []
    pages_ok = True
    for rel, expected in PDFS.items():
        p = root / rel
        got = _pages(p) if p.exists() else None
        page_rows.append({"file": rel, "expected": expected, "actual": got})
        pages_ok = pages_ok and got == expected
    checks.append(_check("pages", "PDF 页数正确", pages_ok,
                         "；".join(f"{Path(x['file']).name}={x['actual']}/{x['expected']}"
                                  for x in page_rows)))

    schema_ok = False
    schema_detail = "缺 JSON"
    try:
        ml = json.loads((root / "out/industry40/mainline.json").read_text(encoding="utf-8"))
        rc = json.loads((root / "out/industry40/recompute.json").read_text(encoding="utf-8"))
        schema_ok = (ml.get("schema") == "plc-scara/mainline/1.0"
                     and rc.get("schema") == "plc-scara/recompute/1.0")
        schema_detail = f"{ml.get('schema')} / {rc.get('schema')}"
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    checks.append(_check("schema", "核心 JSON schema", schema_ok, schema_detail))

    readme = (root / "README.md").read_text(encoding="utf-8", errors="ignore")
    readme_ok = f"{TESTS} 项" in readme and f"{INCREMENTS} 个增量" in readme
    checks.append(_check("readme", "README 计数", readme_ok,
                         f"{INCREMENTS} 个增量 / {TESTS} 项测试" if readme_ok else "计数不一致"))

    stats_ok = False
    stats_detail = "缺产物"
    try:
        ml = json.loads((root / "out/industry40/mainline.json").read_text(encoding="utf-8"))
        rc = json.loads((root / "out/industry40/recompute.json").read_text(encoding="utf-8"))
        ov = (root / "out/industry40/overview.html").read_text(encoding="utf-8", errors="ignore")
        stats_ok = (ml["stats"]["increments"] == INCREMENTS
                    and ml["stats"]["tests"] == TESTS
                    and rc["stats"]["increments"] == INCREMENTS
                    and rc["stats"]["tests"] == TESTS
                    and str(TESTS) in ov and str(INCREMENTS) in ov)
        stats_detail = f"mainline/recompute/overview = {INCREMENTS}/{TESTS}"
    except (OSError, KeyError, json.JSONDecodeError):
        pass
    checks.append(_check("stats", "主线/复算/总览计数", stats_ok, stats_detail))

    html_files = sorted((root / "out/industry40").glob("*.html"))
    broken = {p.name: _missing_links(p) for p in html_files}
    broken = {k: v for k, v in broken.items() if v}
    checks.append(_check("links", "本地链接可达", not broken,
                         "；".join(f"{k}: {','.join(v)}" for k, v in broken.items()) or
                         f"{len(html_files)} 个 HTML 本地链接全通"))

    acceptance = (root / "docs/验收报告.md").read_text(encoding="utf-8", errors="ignore")
    accept_ok = f"{TESTS} passed" in acceptance and f"工业 4.0 {INDUSTRIAL40_TESTS}" in acceptance
    checks.append(_check("accept", "验收报告计数", accept_ok,
                         f"{TESTS} passed / 工业 4.0 {INDUSTRIAL40_TESTS}" if accept_ok else "计数不一致"))

    passed = sum(1 for c in checks if c["ok"])
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "stats": {"increments": INCREMENTS, "tests": TESTS,
                  "industrial40_tests": INDUSTRIAL40_TESTS,
                  "mainline_pages": MAINLINE_PAGES, "recompute_pages": RECOMPUTE_PAGES,
                  "appendix_pages": APPENDIX_PAGES, "audit_pages": AUDIT_PAGES,
                  "v52_pages": V52_PAGES, "v55_pages": V55_PAGES, "v56_pages": V56_PAGES},
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "status": "PASS" if passed == len(checks) else "FAIL",
        "finding": (f"{passed}/{len(checks)} 项通过。"
                    "这份包不是“我觉得交付了”，而是“文件、页数、链接、计数都被机器验过”。"),
        "page_rows": page_rows,
        "boundary": ("自检只验交付物是否齐全、页数是否正确、相对链接是否可达、计数是否一致；"
                     "不验证业务结论是否正确，也不替代真实产线数据。"),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>交付自检 · 发出去之前先验一遍</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:980px;margin:0 auto;padding:0 22px}
.hero{padding:54px 0 26px;background:radial-gradient(800px 380px at 12% -10%,#15365c 0%,transparent 62%)}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:36px;line-height:1.22;margin:10px 0 10px;letter-spacing:-.4px}
.lead{color:#a9bfd6;font-size:15px;max-width:760px}
.status{display:inline-block;border-radius:8px;padding:5px 12px;font-weight:800;letter-spacing:.06em;margin:14px 0 0}
.ok{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}.bad{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
table{width:100%;border-collapse:collapse;font-size:13px;margin:14px 0 0}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa}
td.s{font-weight:800;color:#6ee7b7}td.f{font-weight:800;color:#fca5a5}
section{padding:26px 0;border-top:1px solid #16263a}h2{font-size:21px;margin:0 0 8px}
.sub{color:#8ea5bf;font-size:13px}.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:14px}
.btn{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:9px;padding:10px 15px;font-size:13.5px;margin:14px 8px 0 0}
.btn.ghost{background:#101d30;border:1px solid #27476b;color:#cfe3fa}
</style></head><body>
<div class="hero"><div class="wrap">
<div class="eyebrow">PLC × SCARA / 交付自检 v51</div>
<h1>发出去之前，先让机器验一遍</h1>
<div class="lead">{finding}</div>
<div class="status {cls}">{status} · {passed}/{total}</div><br>
<a class="btn" href="mainline.html">回到 12 页主线</a>
<a class="btn ghost" href="recompute.html">看换厂复算</a>
</div></div>
<div class="wrap"><section><h2>七项检查</h2><div class="sub">文件在不在、页数对不对、链接通不通、计数一致不一致。</div>
<table><tr><th>检查</th><th>结果</th><th>证据</th></tr>{rows}</table>
</section>
<section><h2>页数账</h2><div class="sub">每份 PDF 的实际页数与承诺页数。</div>
<table><tr><th>文件</th><th>实际</th><th>承诺</th></tr>{page_rows}</table>
<div class="note">{boundary}</div>
</section></div>
</body></html>"""


def render_html(doc: dict) -> str:
    rows = "".join(
        f'<tr><td>{html.escape(c["label"])}</td>'
        f'<td class="{"s" if c["ok"] else "f"}">{"PASS" if c["ok"] else "FAIL"}</td>'
        f'<td>{html.escape(c["detail"])}</td></tr>'
        for c in doc["checks"])
    pages = "".join(
        f'<tr><td>{html.escape(Path(x["file"]).name)}</td><td>{x["actual"]}</td>'
        f'<td>{x["expected"]}</td></tr>' for x in doc["page_rows"])
    out = TEMPLATE
    for k, v in {
        "finding": html.escape(doc["finding"]),
        "cls": "ok" if doc["status"] == "PASS" else "bad",
        "status": doc["status"], "passed": doc["passed"], "total": doc["total"],
        "rows": rows, "page_rows": pages, "boundary": html.escape(doc["boundary"]),
    }.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def write_audit(doc: dict, out_dir: Path = OUT) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    jp = out_dir / "audit.json"
    hp = out_dir / "audit.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="交付自检")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_audit()
    paths = write_audit(doc, Path(args.out) if args.out else OUT)
    print(f"[audit] {doc['status']} {doc['passed']}/{doc['total']}")
    for c in doc["checks"]:
        print(f"  {'PASS' if c['ok'] else 'FAIL'} {c['id']}: {c['detail']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
