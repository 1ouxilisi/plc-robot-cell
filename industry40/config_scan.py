"""配置拐点：单台 vs 双台 SCARA，在多少需求/换型下第二台才必要。

口径：
- 班次可用 384 min，baseline 有效产能 858 UPH（143 件/600 s）；
- 每次换型 10 min（演示假设），换型次数按整班计；
- 单台容量 = 384 min，双台容量 = 768 min；
- 需求 2,000–10,000 件/班 × 换型 1–6 次/班，判断需要几台；
- 不做设备价格与 ROI，只回答“产能上需不需要第二台”；
- 结果不回写 PLC，不是实际投资承诺。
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

UPH = 858.0
SHIFT_MIN = 384.0
SETUP_MIN = 10.0
DEMANDS = tuple(range(2000, 10001, 1000))
CHANGEOVERS = tuple(range(1, 7))
CURRENT_DEMAND = 5100
CURRENT_CHANGEOVERS = 4


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _load(demand: int, changeovers: int, uph: float = UPH, setup: float = SETUP_MIN) -> float:
    return round(demand * 60.0 / uph + changeovers * setup, 1)


def _verdict(load: float) -> str:
    if load <= SHIFT_MIN:
        return "单台可行"
    if load <= SHIFT_MIN * 2:
        return "需双台"
    return "双台也不够"


def _max_demand(changeovers: int, resources: int, uph: float = UPH,
                setup: float = SETUP_MIN) -> int:
    minutes = SHIFT_MIN * resources - changeovers * setup
    if minutes <= 0:
        return 0
    return int(math.floor(minutes * uph / 60.0 / 10.0) * 10)


def build_config_scan() -> dict:
    cases = []
    for demand in DEMANDS:
        for n in CHANGEOVERS:
            load = _load(demand, n)
            need = max(1, math.ceil(load / SHIFT_MIN))
            cases.append({
                "demand_pcs": demand,
                "changeovers": n,
                "load_min": load,
                "resources_needed": need,
                "single_util_pct": round(load / SHIFT_MIN * 100.0, 1),
                "dual_util_pct": round(load / (SHIFT_MIN * 2) * 100.0, 1),
                "verdict": _verdict(load),
            })
    breakeven = [{
        "changeovers": n,
        "single_max": _max_demand(n, 1),
        "dual_max": _max_demand(n, 2),
    } for n in CHANGEOVERS]
    single_load = _load(CURRENT_DEMAND, CURRENT_CHANGEOVERS)
    dual_load = round(single_load / 2.0, 1)
    setup_sens = [{
        "setup_min": s,
        "load_min": _load(CURRENT_DEMAND, CURRENT_CHANGEOVERS, setup=s),
        "verdict": _verdict(_load(CURRENT_DEMAND, CURRENT_CHANGEOVERS, setup=s)),
    } for s in (5.0, 10.0, 15.0)]
    uph_sens = []
    for uph in (600.0, 700.0, UPH):
        for demand in (CURRENT_DEMAND, 4000):
            load = _load(demand, CURRENT_CHANGEOVERS, uph=uph)
            uph_sens.append({
                "uph": uph,
                "demand_pcs": demand,
                "load_min": load,
                "verdict": _verdict(load),
            })
    current = {
        "demand_pcs": CURRENT_DEMAND,
        "changeovers": CURRENT_CHANGEOVERS,
        "setup_min": SETUP_MIN,
        "uph": UPH,
        "single_load_min": single_load,
        "single_over_min": round(max(0.0, single_load - SHIFT_MIN), 1),
        "dual_load_min": dual_load,
        "dual_slack_min": round(SHIFT_MIN * 2 - single_load, 1),
        "verdict": _verdict(single_load),
    }
    be4 = next(x for x in breakeven if x["changeovers"] == CURRENT_CHANGEOVERS)
    c = {
        "shift_min": SHIFT_MIN,
        "uph": UPH,
        "setup_min": SETUP_MIN,
        "current": current,
        "breakeven": breakeven,
        "cases": cases,
        "setup_sensitivity": setup_sens,
        "uph_sensitivity": uph_sens,
        "finding": (
            f"当前 {CURRENT_DEMAND:,} 件/班、{CURRENT_CHANGEOVERS} 次换型、{SETUP_MIN:.0f} min/次："
            f"单台负荷 {single_load:.1f} min，超 384 min 共 {single_load - SHIFT_MIN:.1f} min，产能上需要第二台；"
            f"但把换型压到 5 min/次，单台负荷 {setup_sens[0]['load_min']:.1f} min，单台就能吃下。"
            f"换型 10 min 时，单台/双台的拐点约 {be4['single_max']:,} / {be4['dual_max']:,} 件/班；"
            f"第二台不是第一选择，先压换型，再买设备。"
        ),
    }
    return {
        "schema": "plc-scara/config-scan/1.0",
        "generated_at": _now(),
        "positioning": (
            "配置拐点：2,000–10,000 件/班 × 1–6 次换型，比较单台/双台容量；"
            "只做产能可行域，不做设备价格与 ROI；不是投资承诺。"
        ),
        "comparison": c,
        "recommended_reading": "setup_before_second_cell",
    }


def write_config_scan(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                      stem: str = "config_scan") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["demand_pcs", "changeovers", "load_min", "resources_needed",
              "single_util_pct", "dual_util_pct", "verdict"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["comparison"]["cases"]:
            writer.writerow({k: x.get(k) for k in fields})
    c = doc["comparison"]
    cur = c["current"]
    best_setup = c["setup_sensitivity"][0]
    cards = f"""
<div class="card"><div class="k">CURRENT · 5,100 件 / 4 换型</div>
<div class="v">{cur['single_load_min']:.1f} min 单台负荷</div>
<div class="s">超 384 min 共 {cur['single_over_min']:.1f} min · 判定 {cur['verdict']}</div></div>
<div class="card"><div class="k">IF SETUP 10 → 5 min</div>
<div class="v">{best_setup['load_min']:.1f} min 单台负荷</div>
<div class="s">单台余 {384 - best_setup['load_min']:.1f} min · 判定 {best_setup['verdict']}</div></div>
<div class="card"><div class="k">BREAKEVEN · 4 换型</div>
<div class="v">{next(x for x in c['breakeven'] if x['changeovers'] == 4)['single_max']:,} 件/班</div>
<div class="s">单台上限 · 双台上限 {next(x for x in c['breakeven'] if x['changeovers'] == 4)['dual_max']:,} 件/班</div></div>"""
    be_rows = "".join(
        f"<tr><td>{x['changeovers']}</td><td>{x['single_max']:,}</td>"
        f"<td>{x['dual_max']:,}</td></tr>"
        for x in c["breakeven"])
    setup_rows = "".join(
        f"<tr><td>{x['setup_min']:.0f}</td><td>{x['load_min']:.1f}</td><td>{x['verdict']}</td></tr>"
        for x in c["setup_sensitivity"])
    uph_rows = "".join(
        f"<tr><td>{x['uph']:.0f}</td><td>{x['demand_pcs']:,}</td><td>{x['load_min']:.1f}</td>"
        f"<td>{x['verdict']}</td></tr>"
        for x in c["uph_sensitivity"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>配置拐点 · PLC × SCARA</title>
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
<h1>配置拐点 · 先压换型，再买第二台</h1>
<div class="sub">384 min/班 · 858 UPH · 10 min/次换型 · 需求 2,000–10,000 件/班 × 1–6 次换型</div>
<div class="cards">{cards}</div>
<h2>单台/双台产能拐点</h2>
<table><tr><th>换型次数/班</th><th>单台上限（件/班）</th><th>双台上限（件/班）</th></tr>{be_rows}</table>
<h2>换型时间敏感性（当前 5,100 件/4 换型）</h2>
<table><tr><th>换型 min/次</th><th>单台负荷</th><th>判定</th></tr>{setup_rows}</table>
<h2>来料 UPH 敏感性</h2>
<table><tr><th>UPH</th><th>需求</th><th>单台负荷</th><th>判定</th></tr>{uph_rows}</table>
<p class="note">{html.escape(c['finding'])} 不做设备价格与 ROI；结果不回写 PLC，不是投资承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="配置拐点：单台 vs 双台")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_config_scan()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_config_scan(doc, out)
    cur = doc["comparison"]["current"]
    print(f"[config] current {cur['demand_pcs']} pcs / {cur['changeovers']} setups -> "
          f"single {cur['single_load_min']} min, {cur['verdict']}")
    for x in doc["comparison"]["setup_sensitivity"]:
        print(f"  SETUP {x['setup_min']:.0f} -> {x['load_min']} min ({x['verdict']})")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
