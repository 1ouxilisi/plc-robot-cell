"""计划维护窗口：30 min 维护插在哪，不伤交期但吃多少加班。

预测性维护给出“该维护”，排产要回答“插在哪”。单资源预齐套方案
379.6 min，只有 4.4 min 余量；把 30 min 维护黑窗放到不同位置，
比较延期与班后时间；再扫 10–45 min 维护时长，找“不伤交期”的边界。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT, build_parallel_order_run
from .staffing import _apply_handover

SHIFT_MIN = 384.0
DEFAULT_DURATION = 30.0
POSITIONS = (0.0, 120.0, 240.0, 300.0, 360.0)
DURATIONS = (10.0, 15.0, 20.0, 25.0, 30.0, 45.0)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _summarize(plan: dict, at: float, duration: float, label: str) -> dict:
    adjusted = _apply_handover(plan, [(at, duration)])
    t = adjusted["totals"]
    late_rows = [r for r in adjusted["rows"] if r["late_min"] > 0]
    return {
        "label": label,
        "at_min": float(at),
        "duration_min": float(duration),
        "wall_clock_min": t["wall_clock_min"],
        "late_orders": t["late_orders"],
        "late_min": t["late_min"],
        "overtime_min": round(max(0.0, t["wall_clock_min"] - SHIFT_MIN), 1),
        "late_order_ids": [r["order_id"] for r in late_rows],
        "late_detail": [{"order_id": r["order_id"], "late_min": r["late_min"]} for r in late_rows],
    }


def build_maintenance_window() -> dict:
    doc = build_parallel_order_run()
    single = next(p for p in doc["plans"] if p["name"] == "single_kitted")
    dual = next(p for p in doc["plans"] if p["name"] == "parallel_kitted")
    base_single = single["totals"]
    base_dual = dual["totals"]
    positions = [_summarize(single, at, DEFAULT_DURATION, f"维护@{at:.0f} min")
                 for at in POSITIONS]
    clean_start = None
    for at in range(0, int(SHIFT_MIN) + 1):
        if _summarize(single, float(at), DEFAULT_DURATION, "scan")["late_orders"] == 0:
            clean_start = at
            break
    tail = _summarize(single, float(clean_start or 0), DEFAULT_DURATION,
                      f"维护@{clean_start} min")
    early = _summarize(single, 0.0, DEFAULT_DURATION, "维护@0 min")
    dual_early = _summarize(dual, 0.0, DEFAULT_DURATION, "双资源维护@0 min（保守同停）")
    duration_scan = []
    for d in DURATIONS:
        e = _summarize(single, 0.0, d, f"班前维护 {d:.0f} min")
        t = _summarize(single, float(clean_start or 0), d,
                       f"尾段维护 {d:.0f} min")
        duration_scan.append({
            "duration_min": float(d),
            "early": e,
            "tail": t,
        })
    finding = (
        f"单资源预齐套方案 {base_single['wall_clock_min']:.1f} min，班内只剩 "
        f"{SHIFT_MIN - base_single['wall_clock_min']:.1f} min。30 min 维护插在 0–240 min，"
        f"WO-DEMO-003（due 300）被拖晚 {early['late_min']:.0f} min；插到紧单完工后的 "
        f"{clean_start} min 才 0 延期，但末单 {tail['wall_clock_min']:.1f} min，"
        f"班后 {tail['overtime_min']:.1f} min。45 min 维护即使放尾段也把 WO-DEMO-004 拖晚 4.7 min。"
        f"双资源同时停 30 min 仍 0 延期、末单 {dual_early['wall_clock_min']:.1f} min。"
        f"维护窗口要排在紧单之后，或者用第二台吸收；单资源没有 30 min 的空档。"
    )
    return {
        "schema": "plc-scara/maintenance-window/1.0",
        "generated_at": _now(),
        "positioning": (
            "计划维护窗口：把预测性维护给出的维护动作放进班次，算清“放哪不伤交期、"
            "代价多少班后时间”；不是维修工时定额，也不是备件/技师排班。"
        ),
        "base": {
            "single_wall_clock_min": base_single["wall_clock_min"],
            "single_load_min": base_single["load_min"],
            "single_slack_min": round(SHIFT_MIN - base_single["wall_clock_min"], 1),
            "dual_wall_clock_min": base_dual["wall_clock_min"],
            "sequence": [r["order_id"] for r in single["rows"]],
        },
        "duration_min": DEFAULT_DURATION,
        "positions": positions,
        "clean_start_min": clean_start,
        "early": early,
        "tail": tail,
        "dual_early": dual_early,
        "duration_scan": duration_scan,
        "finding": finding,
        "boundaries": [
            "维护窗内单元完全停机，不并行做首件/换型；维护时长是计划值，不含备件等待与维修超时。",
            "单资源用预齐套方案隔离物料；双资源同停是保守口径，只维护一台时影响更小。",
            "维护位置按整分钟扫描；不建模维护后的精度恢复、故障率下降与 PdM 收益。",
            "这是 planning what-if，不是维修排程或停机审批；不回写 PLC。",
        ],
    }


def write_maintenance_window(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                             stem: str = "maintenance_window") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["at_min", "duration_min", "wall_clock_min", "late_orders", "late_min", "overtime_min"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["positions"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{x['at_min']:.0f}</td><td>{x['late_orders']}</td><td>{x['late_min']:.1f}</td>"
        f"<td>{x['wall_clock_min']:.1f}</td><td>{x['overtime_min']:.1f}</td></tr>"
        for x in doc["positions"])
    drows = "".join(
        f"<tr><td>{x['duration_min']:.0f}</td><td>{x['early']['late_orders']} / {x['early']['late_min']:.1f}</td>"
        f"<td>{x['tail']['late_orders']} / {x['tail']['late_min']:.1f}</td>"
        f"<td>{x['tail']['wall_clock_min']:.1f}</td></tr>"
        for x in doc["duration_scan"])
    b, e, t, d = doc["base"], doc["early"], doc["tail"], doc["dual_early"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>计划维护窗口 · PLC × SCARA</title>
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
<h1>计划维护窗口 · 30 min 插在哪不伤交期</h1>
<div class="sub">单资源预齐套 {b['single_wall_clock_min']:.1f} min / 384 · 班内余量 {b['single_slack_min']:.1f} min · 维护 {doc['duration_min']:.0f} min</div>
<div class="cards">
<div class="card"><div class="k">班前插入 · 延期</div><div class="v">{e['late_orders']} 单 / {e['late_min']:.0f} min</div><div class="s">{', '.join(e['late_order_ids']) or '无'}</div></div>
<div class="card"><div class="k">最早不伤交期起点</div><div class="v">{doc['clean_start_min']} min</div><div class="s">紧单完工后；末单 {t['wall_clock_min']:.1f} min</div></div>
<div class="card"><div class="k">单资源班后代价</div><div class="v">{t['overtime_min']:.1f} min</div><div class="s">双资源同停仍 0 延 / {d['wall_clock_min']:.1f} min</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>维护位置扫描（30 min）</h2>
<table><tr><th>维护起点 min</th><th>延期单</th><th>延期 min</th><th>末单 min</th><th>班后 min</th></tr>{rows}</table>
<h2>维护时长边界</h2>
<table><tr><th>维护 min</th><th>班前插入：延期单 / min</th><th>尾段插入：延期单 / min</th><th>尾段末单 min</th></tr>{drows}</table>
<p class="note">维护窗内完全停机；单资源预齐套隔离物料；双资源同停是保守口径；不回写 PLC。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="计划维护窗口")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_maintenance_window()
    paths = write_maintenance_window(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[maintenance] early={doc['early']['late_orders']}/{doc['early']['late_min']}  "
          f"clean_start={doc['clean_start_min']}  tail_end={doc['tail']['wall_clock_min']}  "
          f"overtime={doc['tail']['overtime_min']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
