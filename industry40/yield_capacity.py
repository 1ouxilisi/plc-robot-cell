"""良品口径产能：客户承诺的是良品，不是放行件。

前面的配置拐点用 858 UPH（放行件）做容量账。baseline 的 FPY 是
140/143 = 97.9%，还有 4 次换型带来的首件废料；按良品承诺 5,100 件/班，
真实需要投 5,218 件，单台负荷从 396.6 min 升到 404.9 min。

口径：
- 需求按“良品件”计；投料 = ceil(良品需求 / FPY + 换型首件废料)；
- FPY 取自 baseline 600 s：140 良品 / 143 放行；首件废料按 2 件/次换型；
- 换型 10 min/次，4 次/班；单班可用 384 min；
- 只做产能与质量口径校正，不做价格/ROI，不回写 PLC。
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

SHIFT_MIN = 384.0
SETUP_MIN = 10.0
SETUP_COUNT = 4
SETUP_SCRAP_PCS = 2
DEMAND_GOOD = 5100
PLACED = 143
GOOD = 140
DURATION_S = 600.0
PLACED_UPH = 858.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _fpy(placed: int = PLACED, good: int = GOOD) -> float:
    return good / placed if placed else 0.0


def _placed_required(demand_good: int, fpy: float,
                     setup_count: int = SETUP_COUNT,
                     setup_scrap_pcs: int = SETUP_SCRAP_PCS) -> int:
    """满足良品需求所需投料：良品/FPY + 换型首件废料。"""
    return int(math.ceil(demand_good / max(fpy, 1e-9) + setup_count * setup_scrap_pcs))


def _load_min(placed: int, setup_min: float = SETUP_MIN,
              setup_count: int = SETUP_COUNT, uph: float = PLACED_UPH) -> float:
    return round(placed / uph * 60.0 + setup_count * setup_min, 1)


def _verdict(load: float) -> str:
    return "单台可行" if load <= SHIFT_MIN else "单台不可行"


def _max_good(setup_min: float, fpy: float,
              setup_count: int = SETUP_COUNT,
              setup_scrap_pcs: int = SETUP_SCRAP_PCS,
              uph: float = PLACED_UPH) -> tuple[int, int]:
    """单台在给定换型时间下的放行上限与良品上限（按件取整）。"""
    production_min = max(0.0, SHIFT_MIN - setup_count * setup_min)
    placed_max = int(math.floor(production_min * uph / 60.0))
    good_max = int(math.floor(max(0, placed_max - setup_count * setup_scrap_pcs) * fpy))
    return placed_max, good_max


def build_yield_capacity(placed: int = PLACED, good: int = GOOD,
                         demand_good: int = DEMAND_GOOD,
                         setup_min: float = SETUP_MIN,
                         setup_count: int = SETUP_COUNT,
                         uph: float = PLACED_UPH,
                         setup_scrap_pcs: int = SETUP_SCRAP_PCS) -> dict:
    fpy = _fpy(placed, good)
    placed_req = _placed_required(demand_good, fpy, setup_count, setup_scrap_pcs)
    load_good = _load_min(placed_req, setup_min, setup_count, uph)
    load_gross = _load_min(demand_good, setup_min, setup_count, uph)
    gap = round(max(0.0, load_good - SHIFT_MIN), 1)
    hidden = round(load_good - load_gross, 1)

    setup_sens = []
    for s in (5.0, 10.0, 15.0):
        p = _placed_required(demand_good, fpy, setup_count, setup_scrap_pcs)
        load = _load_min(p, s, setup_count, uph)
        setup_sens.append({
            "setup_min": s,
            "load_min": load,
            "gap_min": round(max(0.0, load - SHIFT_MIN), 1),
            "verdict": _verdict(load),
        })

    yield_sens = []
    for f in (0.97, 0.979, 0.985, 0.99, 1.0):
        p = _placed_required(demand_good, f, setup_count, setup_scrap_pcs)
        load = _load_min(p, 5.0, setup_count, uph)
        yield_sens.append({
            "fpy_pct": round(f * 100.0, 1),
            "placed_required": p,
            "load_min_at_setup5": load,
            "gap_min": round(max(0.0, load - SHIFT_MIN), 1),
            "verdict": _verdict(load),
        })

    p10, g10 = _max_good(10.0, fpy, setup_count, setup_scrap_pcs, uph)
    p5, g5 = _max_good(5.0, fpy, setup_count, setup_scrap_pcs, uph)
    production_min = SHIFT_MIN - setup_count * 5.0
    placed_cap_5 = int(math.floor(production_min * uph / 60.0))
    fpy_needed_5 = demand_good / max(1, placed_cap_5 - setup_count * setup_scrap_pcs)
    placed_cap_now = int(math.floor((SHIFT_MIN - setup_count * setup_min) * uph / 60.0))
    need_min = (demand_good / max(fpy, 1e-9) + setup_count * setup_scrap_pcs) / uph * 60.0
    setup_needed = (SHIFT_MIN - need_min) / setup_count

    current = {
        "demand_good_pcs": demand_good,
        "fpy_pct": round(fpy * 100.0, 1),
        "placed_required": placed_req,
        "extra_placed_pcs": placed_req - demand_good,
        "load_gross_min": load_gross,
        "load_good_min": load_good,
        "hidden_gap_min": hidden,
        "gap_over_shift_min": gap,
        "verdict": _verdict(load_good),
    }
    finding = (
        f"按良品承诺 {demand_good:,} 件/班、FPY {fpy*100:.1f}%、{setup_count} 次换型，"
        f"需投 {placed_req:,} 件；单台负荷 {load_good:.1f} min，比放行口径 {load_gross:.1f} min "
        f"多 {hidden:.1f} min，超 384 min 共 {gap:.1f} min。"
        f"换型压到 5 min 仍有 {setup_sens[0]['gap_min']:.1f} min；"
        f"要么 FPY 提到 {fpy_needed_5*100:.2f}%，要么换型压到 {setup_needed:.1f} min 以下。"
        f"换型 10 min 时，即使 FPY=100%，单台也只能做 {g10:,} 件良品，必须动换型或加第二台。"
    )
    return {
        "schema": "plc-scara/yield-capacity/1.0",
        "generated_at": _now(),
        "positioning": (
            "良品口径产能：把 FPY 与换型首件废料算进单台容量；"
            "只做产能/质量口径校正，不做价格/ROI，不是对现场良率的承诺。"
        ),
        "source": {
            "duration_s": DURATION_S,
            "placed": placed,
            "good": good,
            "rework": 3,
            "scrap": 2,
            "placed_uph": uph,
            "good_uph": round(uph * fpy, 1),
            "fpy_pct": round(fpy * 100.0, 1),
            "setup_scrap_pcs": setup_scrap_pcs,
            "setup_count": setup_count,
            "setup_min": setup_min,
        },
        "comparison": {
            "current": current,
            "setup_sensitivity": setup_sens,
            "yield_sensitivity_at_setup5": yield_sens,
            "breakeven": {
                "setup10": {"placed_max": p10, "good_max": g10},
                "setup5": {"placed_max": p5, "good_max": g5},
            },
            "thresholds": {
                "fpy_needed_at_setup5_pct": round(fpy_needed_5 * 100.0, 2),
                "setup_needed_at_current_fpy_min": round(setup_needed, 2),
                "placed_capacity_at_setup5": placed_cap_5,
                "placed_capacity_at_current_setup": placed_cap_now,
            },
            "finding": finding,
        },
        "recommended_reading": "yield_and_setup_jointly",
    }


def write_yield_capacity(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "yield_capacity") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    c = doc["comparison"]
    fields = ["setup_min", "load_min", "gap_min", "verdict"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in c["setup_sensitivity"]:
            writer.writerow({k: x.get(k) for k in fields})
    cur = c["current"]
    setup5 = c["setup_sensitivity"][0]
    be10 = c["breakeven"]["setup10"]
    cards = f"""
<div class="card"><div class="k">CURRENT · 5,100 良品 / 4 换型</div>
<div class="v">{cur['load_good_min']:.1f} min 单台</div>
<div class="s">放行口径 {cur['load_gross_min']:.1f} · 隐藏缺口 +{cur['hidden_gap_min']:.1f} · 超 384 共 {cur['gap_over_shift_min']:.1f}</div></div>
<div class="card"><div class="k">IF SETUP 10 → 5 min</div>
<div class="v">{setup5['load_min']:.1f} min 单台</div>
<div class="s">仍差 {setup5['gap_min']:.1f} min · FPY {cur['fpy_pct']:.1f}%</div></div>
<div class="card"><div class="k">SETUP 10 · FPY 100%</div>
<div class="v">{be10['good_max']:,} 件良品</div>
<div class="s">单台上限 · 仍低于 5,100 · 换型必须动</div></div>"""
    setup_rows = "".join(
        f"<tr><td>{x['setup_min']:.0f}</td><td>{x['load_min']:.1f}</td>"
        f"<td>{x['gap_min']:.1f}</td><td>{x['verdict']}</td></tr>"
        for x in c["setup_sensitivity"])
    yield_rows = "".join(
        f"<tr><td>{x['fpy_pct']:.1f}%</td><td>{x['placed_required']:,}</td>"
        f"<td>{x['load_min_at_setup5']:.1f}</td><td>{x['gap_min']:.1f}</td>"
        f"<td>{x['verdict']}</td></tr>"
        for x in c["yield_sensitivity_at_setup5"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>良品口径产能 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:20px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>良品口径产能 · 5,100 件承诺不是 5,100 件放行</h1>
<div class="sub">FPY {cur['fpy_pct']:.1f}% · 4 次换型 × 2 件首件废料 · 858 放行 UPH · 384 min/班</div>
<div class="cards">{cards}</div>
<h2>换型时间敏感性（5,100 良品）</h2>
<table><tr><th>换型 min/次</th><th>单台负荷</th><th>缺口</th><th>判定</th></tr>{setup_rows}</table>
<h2>良率敏感性（换型 5 min）</h2>
<table><tr><th>FPY</th><th>需投料</th><th>单台负荷</th><th>缺口</th><th>判定</th></tr>{yield_rows}</table>
<p class="note">{html.escape(c['finding'])} 只做产能/质量口径校正，不做价格/ROI。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="良品口径产能")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_yield_capacity()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_yield_capacity(doc, out)
    cur = doc["comparison"]["current"]
    print(f"[yield] demand={cur['demand_good_pcs']} good  placed={cur['placed_required']}  "
          f"load={cur['load_good_min']} min  gap={cur['gap_over_shift_min']} min")
    for x in doc["comparison"]["setup_sensitivity"]:
        print(f"  SETUP {x['setup_min']:.0f} -> {x['load_min']} min ({x['verdict']})")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
