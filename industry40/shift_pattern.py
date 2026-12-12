"""班次模式：三班不是三倍，双班才是单位成本最低点。

单班基准 4,919 件/班（baseline 口径）。加一个班不是简单乘 2/3：
- 班次交接 10 min/次，折 143 件；
- 第三班夜班性能 -4%，折 197 件/日；
- 三班时每周 240 min 维护窗只能压进生产日，折 572 件/日；
- 人工 4 人/班 × 8 h × 30 元/h，夜班 +20%；能耗 300 元/班；折旧 300 元/日。

所有单价是演示假设，用来比较班次结构，不是某家厂的工资单。
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/shift-pattern/1.0"

BASE_PCS = 4_919.0        # baseline 单班良品
UPH = 858.0
HANDOFF_MIN = 10.0
NIGHT_PERF = 0.96
MAINT_MIN_WEEK = 240.0
DAYS_WEEK = 6.0
HEADS = 4
LABOR_RATE = 30.0         # 元/人·小时
NIGHT_PREMIUM = 0.20
ENERGY_PER_SHIFT = 300.0
DEPRECIATION_DAY = 300.0  # 45 万 / 5 年 / 300 天，演示
DAYS_YEAR = 300
DEMAND_MISMATCH = 5_100.0


def _pieces(minutes: float) -> float:
    return minutes * UPH / 60.0


def evaluate(shifts: int, demand: float | None = None) -> dict:
    if shifts not in (1, 2, 3):
        raise ValueError("shifts 只能是 1/2/3")
    handoffs = shifts - 1
    handoff_loss = _pieces(HANDOFF_MIN) * handoffs
    night_loss = BASE_PCS * (1.0 - NIGHT_PERF) if shifts == 3 else 0.0
    maint_loss = _pieces(MAINT_MIN_WEEK / DAYS_WEEK) if shifts == 3 else 0.0
    capacity = shifts * BASE_PCS - handoff_loss - night_loss - maint_loss

    labor = HEADS * 8.0 * LABOR_RATE * shifts
    if shifts == 3:
        labor += HEADS * 8.0 * LABOR_RATE * NIGHT_PREMIUM
    energy = ENERGY_PER_SHIFT * shifts
    cost = labor + energy + DEPRECIATION_DAY

    out = {
        "shifts": shifts,
        "gross_pcs": round(shifts * BASE_PCS, 0),
        "handoff_loss_pcs": round(handoff_loss, 0),
        "night_loss_pcs": round(night_loss, 0),
        "maintenance_loss_pcs": round(maint_loss, 0),
        "capacity_pcs_per_day": round(capacity, 0),
        "capacity_ratio_vs_single": round(capacity / BASE_PCS, 2),
        "labor_cny_per_day": round(labor, 0),
        "energy_cny_per_day": round(energy, 0),
        "depreciation_cny_per_day": round(DEPRECIATION_DAY, 0),
        "cost_cny_per_day": round(cost, 0),
        "unit_cost_at_capacity": round(cost / capacity, 3),
        "annual_capacity_pcs": round(capacity * DAYS_YEAR, 0),
        "annual_cost_cny": round(cost * DAYS_YEAR, 0),
    }
    if demand is not None:
        out["demand_pcs_per_day"] = demand
        out["load_pct"] = round(100.0 * demand / capacity, 1)
        out["unit_cost_at_demand"] = round(cost / demand, 3)
    return out


def build_shift_pattern() -> dict:
    pats = [evaluate(s) for s in (1, 2, 3)]
    one, two, three = pats
    marginal_pcs = three["capacity_pcs_per_day"] - two["capacity_pcs_per_day"]
    marginal_cost = three["cost_cny_per_day"] - two["cost_cny_per_day"]
    mismatch = evaluate(3, demand=DEMAND_MISMATCH)
    single_at_demand = evaluate(1, demand=DEMAND_MISMATCH)

    finding = (
        f"三班产能 {three['capacity_pcs_per_day']:,.0f} 件/日，是单班的 "
        f"{three['capacity_ratio_vs_single']:.2f} 倍，不是 3 倍；单位成本单班 "
        f"{one['unit_cost_at_capacity']:.3f}、双班 {two['unit_cost_at_capacity']:.3f}、"
        f"三班 {three['unit_cost_at_capacity']:.3f} 元/件——双班最低，三班因夜班溢价与维护挤压"
        f"回升 {100*(three['unit_cost_at_capacity']/two['unit_cost_at_capacity']-1):.1f}%。"
        f"班次只该跟着需求走：{DEMAND_MISMATCH:,.0f} 件/日却开三班，单位成本 "
        f"{mismatch['unit_cost_at_demand']:.2f} 元/件，是单班的 "
        f"{mismatch['unit_cost_at_demand']/single_at_demand['unit_cost_at_demand']:.1f} 倍。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "assumptions": {
            "base_pcs_per_shift": BASE_PCS, "uph": UPH, "handoff_min": HANDOFF_MIN,
            "night_perf": NIGHT_PERF, "maintenance_min_per_week": MAINT_MIN_WEEK,
            "heads_per_shift": HEADS, "labor_rate_cny_per_h": LABOR_RATE,
            "night_premium": NIGHT_PREMIUM, "energy_cny_per_shift": ENERGY_PER_SHIFT,
            "depreciation_cny_per_day": DEPRECIATION_DAY, "days_per_year": DAYS_YEAR,
            "note": ("单班 4,919 件来自 baseline；人工/能耗/折旧为演示单价，"
                     "不含加班、外协、税与融资。"),
        },
        "patterns": pats,
        "comparison": {
            "capacity_ratio_3v1": three["capacity_ratio_vs_single"],
            "unit_cost_gap_3v2_pct": round(
                100.0 * (three["unit_cost_at_capacity"] / two["unit_cost_at_capacity"] - 1), 1),
            "third_shift_marginal_pcs": round(marginal_pcs, 0),
            "third_shift_marginal_cost_cny": round(marginal_cost, 0),
            "third_shift_marginal_unit_cost": round(marginal_cost / marginal_pcs, 3),
            "mismatch_demand": DEMAND_MISMATCH,
            "mismatch_unit_cost": mismatch["unit_cost_at_demand"],
            "mismatch_vs_single": round(
                mismatch["unit_cost_at_demand"] / single_at_demand["unit_cost_at_demand"], 2),
        },
        "demand_bands": [
            {"max_demand_pcs_per_day": one["capacity_pcs_per_day"], "shifts": 1,
             "label": "单班"},
            {"max_demand_pcs_per_day": two["capacity_pcs_per_day"], "shifts": 2,
             "label": "双班"},
            {"max_demand_pcs_per_day": three["capacity_pcs_per_day"], "shifts": 3,
             "label": "三班"},
        ],
        "finding": finding,
        "boundary": (
            "只算单台单元、单产品族、固定节拍；不含加班/外协/多品种换型、招聘与培训周期、"
            "夜班长期健康成本；人工与折旧是演示单价，真实决策要替换成当地工资与设备报价。"
        ),
    }


def write_shift_pattern(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                        stem: str = "shift_pattern") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["shifts", "capacity_pcs_per_day", "capacity_ratio_vs_single",
                    "labor_cny_per_day", "energy_cny_per_day", "cost_cny_per_day",
                    "unit_cost_at_capacity"])
        for row in doc["patterns"]:
            w.writerow([row["shifts"], row["capacity_pcs_per_day"],
                        row["capacity_ratio_vs_single"], row["labor_cny_per_day"],
                        row["energy_cny_per_day"], row["cost_cny_per_day"],
                        row["unit_cost_at_capacity"]])
    return {"json": str(json_path), "csv": str(csv_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="班次模式核算")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_shift_pattern()
    paths = write_shift_pattern(doc, Path(args.out) if args.out else DEFAULT_OUT)
    for p in doc["patterns"]:
        print(f"[shift] {p['shifts']}班 capacity={p['capacity_pcs_per_day']} "
              f"unit={p['unit_cost_at_capacity']} ratio={p['capacity_ratio_vs_single']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
