"""返修清尾：良品口径没算的第二块产能。

yield_capacity 只算“投多少料能出 5,100 良品”，没有算返修件还要占用
一个返修工位。baseline 143 件里 3 件返修（2.1%），按 5,218 件投放
折算约 110 件返修；扫描 2/3/4/6 min/件的返修节拍，看单班 384 min
能不能清完，并给出“单工位压进班内”的三个阈值。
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
from .yield_capacity import build_yield_capacity

SHIFT_MIN = 384.0
BASE_PLACED = 143
BASE_REWORK = 3
REWORK_SHARE = BASE_REWORK / BASE_PLACED
SCENARIOS = (2.0, 3.0, 4.0, 6.0)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ceil(x: float) -> int:
    return int(-(-x // 1))


def _scenario(minutes: float, units: int, stations: int = 1) -> dict:
    load = minutes * units
    per_station = load / stations
    cap_units = int(SHIFT_MIN // minutes) * stations
    return {
        "rework_min_per_pc": float(minutes),
        "stations": stations,
        "rework_units": units,
        "load_min": round(load, 1),
        "per_station_load_min": round(per_station, 1),
        "capacity_units_per_shift": cap_units,
        "short_units": max(0, units - cap_units),
        "over_min": round(max(0.0, per_station - SHIFT_MIN), 1),
        "fit_in_shift": per_station <= SHIFT_MIN + 1e-9,
        "clearance_min": round(max(per_station, SHIFT_MIN), 1) if per_station > SHIFT_MIN else round(per_station, 1),
    }


def build_rework_promise() -> dict:
    y = build_yield_capacity()
    placed = int(y["comparison"]["current"]["placed_required"])
    good = int(y["comparison"]["current"]["demand_good_pcs"])
    units = _ceil(placed * REWORK_SHARE)
    rows = [_scenario(t, units, 1) for t in SCENARIOS]
    four = next(x for x in rows if x["rework_min_per_pc"] == 4.0)
    two_station_four = _scenario(4.0, units, 2)
    max_service = SHIFT_MIN / units
    max_share = (int(SHIFT_MIN // 4.0)) / placed
    stations_needed = _ceil(four["load_min"] / SHIFT_MIN)
    finding = (
        f"承诺 {good:,} 件良品需投 {placed:,} 件；按 baseline 返修率 "
        f"{REWORK_SHARE*100:.1f}% 折算 {units} 件返修。单工位 4 min/件要 "
        f"{four['load_min']:.0f} min，比 384 min 多 {four['over_min']:.0f} min，"
        f"单班清不完；要把单工位压进班内，返修节拍须 ≤{max_service:.2f} min/件，"
        f"或返修率 ≤{max_share*100:.2f}%，否则至少 {stations_needed} 个返修工位。"
        f"返修不是免费的：它不占主线的投放，但占第二块产能和交期尾部。"
    )
    return {
        "schema": "plc-scara/rework-promise/1.0",
        "generated_at": _now(),
        "positioning": (
            "返修清尾账：把良品口径漏掉的返修工位占用补上；只算返修节拍与工位数量，"
            "不做返修成本、客户退换或质量逃逸。"
        ),
        "source": {
            "yield_schema": y.get("schema"),
            "placed_required": placed,
            "good_demand": good,
            "fpy_pct": y["comparison"]["current"]["fpy_pct"],
            "baseline_placed": BASE_PLACED,
            "baseline_rework": BASE_REWORK,
            "rework_share_pct": round(REWORK_SHARE * 100, 2),
        },
        "shift": {"available_min": SHIFT_MIN, "stations_baseline": 1},
        "cases": rows,
        "two_station_at_4min": two_station_four,
        "thresholds": {
            "max_rework_min_per_pc": round(max_service, 2),
            "max_rework_share_pct": round(max_share * 100, 2),
            "stations_needed_at_4min": stations_needed,
        },
        "finding": finding,
        "boundaries": [
            "返修工位独立于主单元；返修不回到主线重新排队，也不重复计入 5,218 件投放。",
            "返修件数按 baseline 3/143 的返修事件比例线性外推；不建模返修失败、二次报废与批次集中返修。",
            "返修节拍是扫描参数，不是设备实测；2/3/4/6 min 只用于找阈值。",
            "单班 384 min 可用，不含加班、第二班与返修工位之间的负荷均衡；清尾时间是工作量下界，不是排程仿真。",
        ],
    }


def write_rework_promise(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "rework_promise") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["rework_min_per_pc", "rework_units", "load_min", "capacity_units_per_shift",
              "short_units", "over_min", "fit_in_shift"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["cases"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{x['rework_min_per_pc']:.0f}</td><td>{x['rework_units']}</td>"
        f"<td>{x['load_min']:.1f}</td><td>{x['capacity_units_per_shift']}</td>"
        f"<td>{x['short_units']}</td>"
        f"<td>{'可行' if x['fit_in_shift'] else '超班 ' + str(x['over_min'])}</td></tr>"
        for x in doc["cases"])
    s, th, two = doc["source"], doc["thresholds"], doc["two_station_at_4min"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>返修清尾 · PLC × SCARA</title>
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
<h1>返修清尾 · 良品口径没算的第二块产能</h1>
<div class="sub">5,100 良品 / {s['placed_required']:,} 投放 · 返修 {s['rework_share_pct']:.1f}% 派生 {doc['cases'][0]['rework_units']} 件 · 单班 384 min</div>
<div class="cards">
<div class="card"><div class="k">返修件数</div><div class="v">{doc['cases'][0]['rework_units']}</div><div class="s">按 3/143 返修事件外推</div></div>
<div class="card"><div class="k">单工位 4 min/件</div><div class="v">{doc['cases'][2]['load_min']:.0f} min</div><div class="s">超单班 {doc['cases'][2]['over_min']:.0f} min</div></div>
<div class="card"><div class="k">单工位压进班内上限</div><div class="v">{th['max_rework_min_per_pc']:.2f} min/件</div><div class="s">或返修率 ≤{th['max_rework_share_pct']:.2f}%</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>返修节拍扫描（单工位）</h2>
<table><tr><th>min/件</th><th>返修件</th><th>负荷 min</th><th>班内可做件</th><th>缺口件</th><th>判定</th></tr>{rows}</table>
<p class="note">4 min/件、2 个工位时负荷 {two['per_station_load_min']:.0f} min/工位，{'可清完' if two['fit_in_shift'] else '仍超班'}；返修节拍是扫描参数，不是设备实测。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="返修清尾")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_rework_promise()
    paths = write_rework_promise(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[rework] units={doc['cases'][0]['rework_units']}  "
          f"4min={doc['cases'][2]['load_min']}min over={doc['cases'][2]['over_min']}  "
          f"max={doc['thresholds']['max_rework_min_per_pc']}min/pc")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
