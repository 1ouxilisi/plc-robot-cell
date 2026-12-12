"""OEE 损失回收顺序：先停机、再性能、后质量、最后可用率。

OEE 94.6% 的损失树已经拆过时间账；本模块把每一块损失折成“还能出多少件”，
再按 12 个月回本反推可接受的改善报价上限。它不假设具体报价，只给上限：
报价低于上限，12 个月内回本；高于上限，回收期超过 12 个月。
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

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "out" / "scenarios" / "baseline" / "result.json"

CALENDAR_MIN = 480.0
PLANNED_STOP_MIN = 96.0
AVAILABLE_MIN = CALENDAR_MIN - PLANNED_STOP_MIN
PLANNED_RECOVERY_MIN = 12.6
UPH = 858.0
MARGIN_PER_PC = 3.0
DAYS_PER_YEAR = 250
TARGET_PAYBACK_MONTHS = 12.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _load_baseline(path: Path = BASELINE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _lever(key: str, label: str, loss_min: float, note: str) -> dict:
    loss_min = max(0.0, float(loss_min))
    pcs = int(round(loss_min * UPH / 60.0))
    annual = pcs * DAYS_PER_YEAR * MARGIN_PER_PC
    # 12 个月回本：capex <= 年贡献（无维护时）。
    ceiling = annual * TARGET_PAYBACK_MONTHS / 12.0
    return {
        "key": key, "label": label,
        "loss_min": _r(loss_min, 1),
        "recovered_pcs_per_shift": pcs,
        "annual_contribution_cny": _r(annual, 0),
        "max_capex_12m_cny": _r(ceiling, 0),
        "note": note,
    }


def build_loss_portfolio(result: dict | None = None) -> dict:
    data = result or _load_baseline()
    oee = data["oee"]
    availability = float(oee["availability"])
    performance = float(oee["performance"])
    quality = float(oee["quality"])

    avail_loss = AVAILABLE_MIN * (1.0 - availability)
    perf_loss = AVAILABLE_MIN * availability * (1.0 - performance)
    qual_loss = AVAILABLE_MIN * availability * performance * (1.0 - quality)

    levers = [
        _lever("planned_stop", "计划停机 96→83.4 min", PLANNED_RECOVERY_MIN,
               "班前点检并行、班中休息有人值守；不占 OEE 可用率"),
        _lever("performance", "性能损失回收", perf_loss,
               "节拍/微停；轨迹速度、挡停放行与上游来料"),
        _lever("quality", "质量损失回收", qual_loss,
               "返修/报废；FPY 与首件废料"),
        _lever("availability", "可用率损失回收", avail_loss,
               "故障/MTTR；备件与快速恢复"),
    ]
    levers.sort(key=lambda x: x["max_capex_12m_cny"], reverse=True)
    total_pcs = sum(x["recovered_pcs_per_shift"] for x in levers)
    total_annual = sum(x["annual_contribution_cny"] for x in levers)
    finding = (
        f"整班 480 min 里，计划停机可回收 {PLANNED_RECOVERY_MIN:.1f} min（约 "
        f"{levers[0]['recovered_pcs_per_shift']} 件）；性能损失 {perf_loss:.1f} min（约 "
        f"{next(x for x in levers if x['key']=='performance')['recovered_pcs_per_shift']} 件）；"
        f"质量损失 {qual_loss:.1f} min（约 "
        f"{next(x for x in levers if x['key']=='quality')['recovered_pcs_per_shift']} 件）；"
        f"可用率损失 {avail_loss:.1f} min（约 "
        f"{next(x for x in levers if x['key']=='availability')['recovered_pcs_per_shift']} 件）。"
        f"按 12 个月回本，报价上限分别是 "
        f"{levers[0]['max_capex_12m_cny']/10000:.1f} 万、"
        f"{next(x for x in levers if x['key']=='performance')['max_capex_12m_cny']/10000:.1f} 万、"
        f"{next(x for x in levers if x['key']=='quality')['max_capex_12m_cny']/10000:.1f} 万、"
        f"{next(x for x in levers if x['key']=='availability')['max_capex_12m_cny']/10000:.1f} 万。"
        f"先做计划停机，性能次之；可用率只有 {avail_loss:.1f} min，不是主战场。"
    )
    return {
        "schema": "plc-scara/loss-portfolio/1.0",
        "generated_at": _now(),
        "positioning": (
            "OEE 损失回收顺序：把计划停机、性能、质量、可用率四块损失折成件数，"
            "按 12 个月回本反推改善报价上限；不是报价、预算或改善承诺。"
        ),
        "source": {
            "calendar_min": CALENDAR_MIN,
            "planned_stop_min": PLANNED_STOP_MIN,
            "available_min": AVAILABLE_MIN,
            "planned_recovery_min": PLANNED_RECOVERY_MIN,
            "uph": UPH,
            "margin_cny_per_pc": MARGIN_PER_PC,
            "days_per_year": DAYS_PER_YEAR,
            "target_payback_months": TARGET_PAYBACK_MONTHS,
            "availability_pct": _r(availability * 100, 2),
            "performance_pct": _r(performance * 100, 2),
            "quality_pct": _r(quality * 100, 2),
            "oee_pct": _r(float(oee["oee"]) * 100, 2),
        },
        "loss_minutes": {
            "planned_stop": PLANNED_RECOVERY_MIN,
            "availability": _r(avail_loss, 1),
            "performance": _r(perf_loss, 1),
            "quality": _r(qual_loss, 1),
        },
        "levers": levers,
        "total_recovered_pcs_per_shift": total_pcs,
        "total_annual_contribution_cny": _r(total_annual, 0),
        "finding": finding,
        "boundaries": [
            "3 元/件是演示毛利；只算增量产能贡献，不含材料、人工、能耗、质量成本与税。",
            "计划停机 12.6 min 来自 TEEP 演示拆分；性能/质量/可用率损失来自 600 s baseline 比例外推到 480 min。",
            "假设回收的每一分钟都能卖出对应件数；需求不足或瓶颈转移时，实际收益会低。",
            "报价上限只按 12 个月简单回本，不含维护、折旧、融资、ramp-up 与风险；不是 NPV/IRR。",
            "四块损失独立可加；实际改善可能互相挤占（例如提节拍后质量下降）。",
        ],
    }


def write_loss_portfolio(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "loss_portfolio") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["key", "label", "loss_min", "recovered_pcs_per_shift",
              "annual_contribution_cny", "max_capex_12m_cny"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["levers"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['loss_min']:.1f}</td>"
        f"<td>{x['recovered_pcs_per_shift']}</td>"
        f"<td>{x['annual_contribution_cny']:,.0f}</td>"
        f"<td>{x['max_capex_12m_cny']/10000:.1f} 万</td></tr>"
        for x in doc["levers"])
    s, f = doc["source"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>OEE 损失回收顺序 · PLC × SCARA</title>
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
<h1>OEE 损失回收顺序：先停机，再性能</h1>
<div class="sub">整班 480 min · OEE {s['oee_pct']:.1f}% · 演示毛利 {s['margin_cny_per_pc']:.0f} 元/件 · 12 个月回本上限</div>
<div class="cards">
<div class="card"><div class="k">计划停机可回收</div><div class="v">{doc['loss_minutes']['planned_stop']:.1f} min</div><div class="s">约 {doc['levers'][0]['recovered_pcs_per_shift']} 件/班</div></div>
<div class="card"><div class="k">性能损失</div><div class="v">{doc['loss_minutes']['performance']:.1f} min</div><div class="s">约 {next(x for x in doc['levers'] if x['key']=='performance')['recovered_pcs_per_shift']} 件/班</div></div>
<div class="card"><div class="k">可用率损失</div><div class="v">{doc['loss_minutes']['availability']:.1f} min</div><div class="s">约 {next(x for x in doc['levers'] if x['key']=='availability')['recovered_pcs_per_shift']} 件/班</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>四块损失与 12 个月报价上限</h2>
<table><tr><th>杠杆</th><th>损失 min</th><th>可回收件/班</th><th>年贡献</th><th>12 个月报价上限</th></tr>{rows}</table>
<p class="note">报价低于上限，12 个月内回本；高于上限，回收期超过 12 个月。上限只含增量产能贡献，不含维护/折旧/融资/ramp-up。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="OEE 损失回收顺序")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_loss_portfolio()
    paths = write_loss_portfolio(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[loss-portfolio] planned={doc['loss_minutes']['planned_stop']}  "
          f"perf={doc['loss_minutes']['performance']}  "
          f"quality={doc['loss_minutes']['quality']}  "
          f"avail={doc['loss_minutes']['availability']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
