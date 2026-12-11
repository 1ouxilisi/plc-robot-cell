"""TEEP 与计划停机杠杆：OEE 94.6% 之外，班次日历时间去哪了。

OEE 的分母是“可用时间”384 min；TEEP 的分母是整班 480 min。单台做
5,100 件要 396.6 min，只差 12.6 min：先把 96 min 计划停机压到 83.4 min，
还是直接买第二台？本模块只算时间账，不做价格与 ROI。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SHIFT_MIN = 480.0
DOWNTIME_ITEMS = (
    ("startup", "班前点检 / 预热", 20.0),
    ("maintenance", "计划保养", 36.0),
    ("break", "班中休息", 20.0),
    ("handover", "班末清场 / 交接", 20.0),
)
DOWNTIME_MIN = sum(x[2] for x in DOWNTIME_ITEMS)
AVAILABLE_MIN = SHIFT_MIN - DOWNTIME_MIN
DEMAND_PCS = 5100
CHANGEOVERS = 4
SETUP_MIN = 10.0
UPH = 858.0
LOAD_MIN = 396.6
OEE = 0.9457446808510505
AVAILABILITY = 0.9892907801418437
PERFORMANCE = 0.9764678471574887
QUALITY = 0.9790209790209791


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _scan_row(stop_min: float) -> dict:
    available = SHIFT_MIN - stop_min
    over = max(0.0, LOAD_MIN - available)
    teep = OEE * available / SHIFT_MIN
    rate = DEMAND_PCS / LOAD_MIN
    capacity = available * rate
    return {
        "planned_stop_min": _r(stop_min),
        "available_min": _r(available),
        "single_load_min": LOAD_MIN,
        "over_min": _r(over),
        "single_feasible": over <= 0.0,
        "teep_pct": _r(teep * 100.0),
        "output_capacity_pcs": int(round(capacity)),
        "short_pcs": max(0, int(round(DEMAND_PCS - capacity))),
    }


def build_teep_capacity() -> dict:
    productive = AVAILABLE_MIN * OEE
    availability_loss = AVAILABLE_MIN * (1.0 - AVAILABILITY)
    performance_loss = AVAILABLE_MIN * AVAILABILITY * (1.0 - PERFORMANCE)
    quality_loss = AVAILABLE_MIN * AVAILABILITY * PERFORMANCE * (1.0 - QUALITY)
    teep = productive / SHIFT_MIN
    stop_needed = SHIFT_MIN - LOAD_MIN
    stop_saving = DOWNTIME_MIN - stop_needed
    rate = DEMAND_PCS / LOAD_MIN
    output_now = AVAILABLE_MIN * rate
    scan = [_scan_row(x) for x in (96, 90, 85, 83.4, 80, 70, 60)]
    finding = (
        f"OEE {OEE*100:.1f}% 的分母是可用 {AVAILABLE_MIN:.0f} min；按整班 "
        f"{SHIFT_MIN:.0f} min 算，TEEP 只有 {teep*100:.1f}%。单台做 {DEMAND_PCS:,} 件要 "
        f"{LOAD_MIN:.1f} min，只差 {LOAD_MIN-AVAILABLE_MIN:.1f} min：把计划停机从 "
        f"{DOWNTIME_MIN:.0f} min 压到 {stop_needed:.1f} min，单台就能吃下，不必先买第二台。"
        f"按当前节拍，384 min 只能做 {int(round(output_now)):,} 件，差 "
        f"{DEMAND_PCS-int(round(output_now))} 件；压到 83.4 min 刚好 {DEMAND_PCS:,} 件。"
    )
    return {
        "schema": "plc-scara/teep-capacity/1.0",
        "generated_at": _now(),
        "positioning": (
            "班次日历产能：把 OEE 的可用时间口径扩到整班 480 min，比较 TEEP、计划停机与"
            "单台/双台拐点；只算时间账，不做设备价格与 ROI。"
        ),
        "source": {
            "shift_min": SHIFT_MIN, "downtime_min": DOWNTIME_MIN,
            "available_min": AVAILABLE_MIN, "oee_pct": _r(OEE * 100.0),
            "availability_pct": _r(AVAILABILITY * 100.0),
            "performance_pct": _r(PERFORMANCE * 100.0),
            "quality_pct": _r(QUALITY * 100.0),
            "demand_pcs": DEMAND_PCS, "changeovers": CHANGEOVERS,
            "setup_min": SETUP_MIN, "uph": UPH, "load_min": LOAD_MIN,
        },
        "downtime_items": [
            {"key": k, "label": label, "minutes": minutes}
            for k, label, minutes in DOWNTIME_ITEMS
        ],
        "teep": {
            "oee_pct": _r(OEE * 100.0), "teep_pct": _r(teep * 100.0),
            "productive_min": _r(productive), "planned_stop_min": DOWNTIME_MIN,
            "availability_loss_min": _r(availability_loss),
            "performance_loss_min": _r(performance_loss),
            "quality_loss_min": _r(quality_loss),
            "non_productive_min": _r(SHIFT_MIN - productive),
        },
        "single_machine": {
            "load_min": LOAD_MIN, "available_min": AVAILABLE_MIN,
            "over_min": _r(LOAD_MIN - AVAILABLE_MIN),
            "stop_needed_min": _r(stop_needed), "stop_saving_min": _r(stop_saving),
            "capacity_at_384_pcs": int(round(output_now)),
            "short_at_384_pcs": DEMAND_PCS - int(round(output_now)),
        },
        "scan": scan,
        "finding": finding,
        "boundaries": [
            "TEEP 用 baseline OEE 比例外推；压计划停机后 OEE 是否保持，要用实际班次验证。",
            "计划停机 96 min 是 20/36/20/20 的演示拆分，不是工时实测；保养压缩受安全与设备条件约束。",
            "5,100 件按订单件计，未叠加 FPY 与返修二次占用；买第二台的资本账不在本模块。",
            "不建模多班、加班、人员排班与休息法规；不回写 MES/APS。",
        ],
    }


def write_teep_capacity(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                        stem: str = "teep_capacity") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["planned_stop_min", "available_min", "over_min", "single_feasible",
              "teep_pct", "output_capacity_pcs", "short_pcs"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["scan"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{x['planned_stop_min']:.1f}</td><td>{x['available_min']:.1f}</td>"
        f"<td>{x['over_min']:.1f}</td><td>{'是' if x['single_feasible'] else '否'}</td>"
        f"<td>{x['teep_pct']:.1f}%</td><td>{x['output_capacity_pcs']:,}</td>"
        f"<td>{x['short_pcs']}</td></tr>"
        for x in doc["scan"])
    t = doc["teep"]; sm = doc["single_machine"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>TEEP 与计划停机 · PLC × SCARA</title>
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
<h1>TEEP：OEE 94.6% 之外，24.4% 的班次去哪了</h1>
<div class="sub">整班 {SHIFT_MIN:.0f} min · 计划停机 {DOWNTIME_MIN:.0f} min · 可用 {AVAILABLE_MIN:.0f} min · 单台做 {DEMAND_PCS:,} 件要 {LOAD_MIN:.1f} min</div>
<div class="cards">
<div class="card"><div class="k">OEE（384 min 口径）</div><div class="v">{t['oee_pct']:.1f}%</div><div class="s">可用时间内的效率</div></div>
<div class="card"><div class="k">TEEP（480 min 口径）</div><div class="v">{t['teep_pct']:.1f}%</div><div class="s">整班日历时间内的效率</div></div>
<div class="card"><div class="k">单台差多少</div><div class="v">{sm['over_min']:.1f} min</div><div class="s">计划停机压到 {sm['stop_needed_min']:.1f} min 即可</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>计划停机扫描</h2>
<table><tr><th>计划停机 min</th><th>可用 min</th><th>超时 min</th><th>单台可行</th><th>TEEP</th><th>产出能力</th><th>缺口</th></tr>{rows}</table>
<h2>整班时间账</h2>
<table><tr><th>项目</th><th>min</th><th>占整班</th></tr>
<tr><td>计划停机</td><td>{DOWNTIME_MIN:.1f}</td><td>{DOWNTIME_MIN/SHIFT_MIN*100:.1f}%</td></tr>
<tr><td>可用率损失</td><td>{t['availability_loss_min']:.1f}</td><td>{t['availability_loss_min']/SHIFT_MIN*100:.1f}%</td></tr>
<tr><td>性能损失</td><td>{t['performance_loss_min']:.1f}</td><td>{t['performance_loss_min']/SHIFT_MIN*100:.1f}%</td></tr>
<tr><td>质量损失</td><td>{t['quality_loss_min']:.1f}</td><td>{t['quality_loss_min']/SHIFT_MIN*100:.1f}%</td></tr>
<tr><td>有效产出</td><td>{t['productive_min']:.1f}</td><td>{t['productive_min']/SHIFT_MIN*100:.1f}%</td></tr></table>
<p class="note">TEEP 用 baseline OEE 比例外推；压计划停机后 OEE 是否保持，要用实际班次验证。计划停机 20/36/20/20 是演示拆分，不是工时实测。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="TEEP 与计划停机杠杆")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_teep_capacity()
    paths = write_teep_capacity(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[teep] oee={doc['teep']['oee_pct']}%  teep={doc['teep']['teep_pct']}%  "
          f"over={doc['single_machine']['over_min']}min  stop-needed={doc['single_machine']['stop_needed_min']}min")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
