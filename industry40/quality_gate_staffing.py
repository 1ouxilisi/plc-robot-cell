"""AOI 质量门人工产能：AI 初筛之后，REVIEW/REJECT/ESCAPE 还要人。

按 626 件 OOF 回放的质量门比例（PASS 527 / REVIEW 42 / REJECT 51 /
ESCAPE 6），外推到 5,100 件批量，算复判、拒收确认与逃逸追溯的人工分钟，
看一条质量门要几个复核员。动作时长是扫描参数，不是工时实测。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

N = 626
PASS = 527
REVIEW = 42
REJECT = 51
ESCAPE = 6
UNITS = 5100
SHIFT_MIN = 384.0
REVIEW_MIN_PER_PC = 2.0
REJECT_MIN_PER_PC = 1.0
ESCAPE_MIN_PER_PC = 5.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _count(rate: float, units: int = UNITS) -> int:
    return int(math.ceil(units * rate))


def _load(count: int, minutes: float) -> float:
    return round(count * minutes, 1)


def _staff(load: float) -> int:
    return max(1, int(math.ceil(load / SHIFT_MIN)))


def _case(name: str, label: str, counts: dict, minutes: dict) -> dict:
    load = round(sum(counts[k] * minutes[k] for k in counts), 1)
    staff = _staff(load)
    return {
        "name": name, "label": label, "counts": counts, "minutes_per_pc": minutes,
        "load_min": load, "staff_required": staff,
        "utilization_pct": round(load / (staff * SHIFT_MIN) * 100.0, 1),
        "fits_one_shift": load <= SHIFT_MIN,
    }


def build_quality_gate_staffing() -> dict:
    review_n = _count(REVIEW / N)
    reject_n = _count(REJECT / N)
    escape_n = _count(ESCAPE / N)
    counts = {"review": review_n, "reject": reject_n, "escape": escape_n}
    review_only = _case("review_only", "只复判 REVIEW",
                        {"review": review_n}, {"review": REVIEW_MIN_PER_PC})
    review_reject = _case("review_reject", "复判 + 拒收确认",
                          {"review": review_n, "reject": reject_n},
                          {"review": REVIEW_MIN_PER_PC, "reject": REJECT_MIN_PER_PC})
    full = _case("full", "复判 + 拒收 + 逃逸追溯",
                 counts, {"review": REVIEW_MIN_PER_PC, "reject": REJECT_MIN_PER_PC,
                          "escape": ESCAPE_MIN_PER_PC})
    sensitivity = []
    for r in (1.0, 2.0, 3.0):
        row = _case(f"review_{r:.0f}", f"复判 {r:.0f} min/件", counts,
                    {"review": r, "reject": REJECT_MIN_PER_PC, "escape": ESCAPE_MIN_PER_PC})
        sensitivity.append(row)
    per_1000 = {
        "review": round(REVIEW / N * 1000.0, 1),
        "reject": round(REJECT / N * 1000.0, 1),
        "escape": round(ESCAPE / N * 1000.0, 1),
    }
    finding = (
        f"按 OOF 回放比例外推到 {UNITS:,} 件：REVIEW {review_n} 次、REJECT {reject_n} 次、"
        f"ESCAPE {escape_n} 次。只复判 REVIEW（2 min/件）要 {review_only['load_min']:.0f} min，"
        f"至少 {review_only['staff_required']} 人；加上拒收确认（1 min/件）要 "
        f"{review_reject['load_min']:.0f} min、{review_reject['staff_required']} 人；"
        f"再加逃逸追溯（5 min/件）要 {full['load_min']:.0f} min、{full['staff_required']} 人。"
        f"AI 质量门不是无人门：复判与处置能力不配够，REVIEW 会堆在队列里，"
        f"检测结论变不成放行速度。"
    )
    return {
        "schema": "plc-scara/quality-gate-staffing/1.0",
        "generated_at": _now(),
        "positioning": (
            "AOI 质量门人工产能：把 OOF 回放的 REVIEW/REJECT/ESCAPE 比例外推到批量，"
            "算复判与处置工时；不是 AOI 精度评估，也不是实际工时定额。"
        ),
        "source": {
            "n": N, "pass": PASS, "review": REVIEW, "reject": REJECT, "escape": ESCAPE,
            "units": UNITS, "shift_min": SHIFT_MIN,
            "review_min_per_pc": REVIEW_MIN_PER_PC,
            "reject_min_per_pc": REJECT_MIN_PER_PC,
            "escape_min_per_pc": ESCAPE_MIN_PER_PC,
        },
        "rates_per_1000": per_1000,
        "action_counts": counts,
        "cases": [review_only, review_reject, full],
        "sensitivity": sensitivity,
        "finding": finding,
        "boundaries": [
            "5,100 件是与主案例对齐的批量口径，不代表 AOI 线实际产能或实际板数。",
            "REVIEW/REJECT/ESCAPE 比例来自 626 件 OOF 回放，不是产线抽检分布；外推会放大样本误差。",
            "2/1/5 min per pc 是扫描参数，不是工时实测；不含批次采样、复判升级、客户沟通与返工。",
            "不建模复核员的技能差异、班次交接与疲劳；不回写 MES 或质量系统。",
        ],
    }


def write_quality_gate_staffing(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                                stem: str = "quality_gate_staffing") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "load_min", "staff_required", "utilization_pct", "fits_one_shift"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["cases"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['load_min']:.1f}</td>"
        f"<td>{x['staff_required']}</td><td>{x['utilization_pct']:.1f}%</td>"
        f"<td>{'是' if x['fits_one_shift'] else '否'}</td></tr>"
        for x in doc["cases"])
    srows = "".join(
        f"<tr><td>{x['label']}</td><td>{x['load_min']:.1f}</td>"
        f"<td>{x['staff_required']}</td><td>{x['utilization_pct']:.1f}%</td></tr>"
        for x in doc["sensitivity"])
    s, c, f = doc["source"], doc["action_counts"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AOI 质量门人工产能 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:16px 0;font-size:14px}}
</style></head><body><div class="wrap">
<h1>AOI 质量门 · AI 初筛之后还要几个人</h1>
<div class="sub">626 件 OOF 回放 · REVIEW {s['review']} / REJECT {s['reject']} / ESCAPE {s['escape']} · 外推 {s['units']:,} 件 · 单班 {s['shift_min']:.0f} min</div>
<div class="cards">
<div class="card"><div class="k">REVIEW 复判</div><div class="v">{c['review']} 次</div><div class="s">2 min/件 → {doc['cases'][0]['staff_required']} 人</div></div>
<div class="card"><div class="k">REJECT 拒收确认</div><div class="v">{c['reject']} 次</div><div class="s">1 min/件</div></div>
<div class="card"><div class="k">ESCAPE 逃逸追溯</div><div class="v">{c['escape']} 次</div><div class="s">5 min/件</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>质量门动作负荷</h2>
<table><tr><th>口径</th><th>人工 min</th><th>复核员</th><th>利用率</th><th>单人可完成</th></tr>{rows}</table>
<h2>复判时长敏感性（含拒收+逃逸）</h2>
<table><tr><th>复判节拍</th><th>人工 min</th><th>复核员</th><th>利用率</th></tr>{srows}</table>
<p class="note">比例来自 626 件 OOF 回放，不是产线抽检；动作时长是扫描参数，不是工时实测。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="AOI 质量门人工产能")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_quality_gate_staffing()
    paths = write_quality_gate_staffing(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[quality-gate] review={doc['action_counts']['review']}  "
          f"staff review-only={doc['cases'][0]['staff_required']}  "
          f"full={doc['cases'][2]['staff_required']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
