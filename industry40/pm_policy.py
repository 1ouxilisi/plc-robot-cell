"""预防性维护周期优化：保养不是越勤越好。

按 Weibull 更新过程算“单位运行小时总成本”：
    R(T) = (C_pm + C_cm · H(T)) / (T + T_pm + T_cm · H(T))
其中 H(T) = (T/η)^β 是到年龄 T 的期望故障次数。T→∞ 即事后维修。

所有参数是演示假设，不是某台设备的寿命试验结果；方法可复现，结论只用于排序。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/pm-policy/1.0"

BETA = 2.5            # Weibull 形状：>1 才有磨损趋势
ETA_H = 400.0         # Weibull 尺度，小时
CM_CNY = 15_000.0     # 一次非计划故障总成本：停机损失 + 备件 + 抢修
CM_DOWN_H = 4.0       # 一次故障停机小时
PM_CNY = 1_500.0      # 一次计划保养成本
PM_DOWN_H = 0.5       # 一次保养停机小时
HOURS_PER_YEAR = 2_400.0   # 300 天 × 8 h，单班
CURRENT_INTERVAL_H = 72.0
GRID = (8.0, 24.0, 72.0, 168.0, 336.0, 720.0)


def expected_failures(t_h: float, beta: float = BETA, eta_h: float = ETA_H) -> float:
    """Weibull 累积故障数 H(T)=(T/η)^β。"""
    if t_h <= 0:
        return 0.0
    return (t_h / eta_h) ** beta


def cost_rate(t_h: float, beta: float = BETA, eta_h: float = ETA_H,
              cm_cny: float = CM_CNY, cm_down_h: float = CM_DOWN_H,
              pm_cny: float = PM_CNY, pm_down_h: float = PM_DOWN_H) -> float:
    """单位运行小时总成本（元/h）。t_h 必须 > 0。"""
    h = expected_failures(t_h, beta, eta_h)
    return (pm_cny + cm_cny * h) / (t_h + pm_down_h + cm_down_h * h)


def mean_life(beta: float = BETA, eta_h: float = ETA_H) -> float:
    return eta_h * math.gamma(1.0 + 1.0 / beta)


def evaluate_interval(t_h: float, beta: float = BETA, eta_h: float = ETA_H,
                      cm_cny: float = CM_CNY, cm_down_h: float = CM_DOWN_H,
                      pm_cny: float = PM_CNY, pm_down_h: float = PM_DOWN_H,
                      hours_per_year: float = HOURS_PER_YEAR) -> dict:
    h = expected_failures(t_h, beta, eta_h)
    pm_per_year = hours_per_year / t_h
    failures_per_year = h * pm_per_year
    stops = pm_per_year + failures_per_year
    downtime_h = pm_per_year * pm_down_h + failures_per_year * cm_down_h
    rate = cost_rate(t_h, beta, eta_h, cm_cny, cm_down_h, pm_cny, pm_down_h)
    return {
        "interval_h": round(t_h, 1),
        "pm_per_year": round(pm_per_year, 2),
        "expected_failures_per_interval": round(h, 4),
        "failures_per_year": round(failures_per_year, 3),
        "stops_per_year": round(stops, 2),
        "downtime_h_per_year": round(downtime_h, 1),
        "availability_pct": round(100.0 * (1.0 - downtime_h / hours_per_year), 3),
        "cost_rate_cny_per_h": round(rate, 2),
        "annual_cost_cny": round(rate * hours_per_year, 0),
    }


def run_to_failure(beta: float = BETA, eta_h: float = ETA_H,
                   cm_cny: float = CM_CNY, cm_down_h: float = CM_DOWN_H,
                   hours_per_year: float = HOURS_PER_YEAR) -> dict:
    life = mean_life(beta, eta_h)
    rate = cm_cny / (life + cm_down_h)
    failures_per_year = hours_per_year / life
    downtime_h = failures_per_year * cm_down_h
    return {
        "interval_h": None,
        "pm_per_year": 0.0,
        "expected_failures_per_interval": 1.0,
        "failures_per_year": round(failures_per_year, 3),
        "stops_per_year": round(failures_per_year, 2),
        "downtime_h_per_year": round(downtime_h, 1),
        "availability_pct": round(100.0 * (1.0 - downtime_h / hours_per_year), 3),
        "cost_rate_cny_per_h": round(rate, 2),
        "annual_cost_cny": round(rate * hours_per_year, 0),
        "mean_life_h": round(life, 1),
    }


def optimize(beta: float = BETA, eta_h: float = ETA_H,
             cm_cny: float = CM_CNY, cm_down_h: float = CM_DOWN_H,
             pm_cny: float = PM_CNY, pm_down_h: float = PM_DOWN_H,
             lo: float = 2.0, hi: float = 1000.0, step: float = 0.1) -> dict:
    best_t, best_r = lo, cost_rate(lo, beta, eta_h, cm_cny, cm_down_h, pm_cny, pm_down_h)
    t = lo
    while t <= hi:
        r = cost_rate(t, beta, eta_h, cm_cny, cm_down_h, pm_cny, pm_down_h)
        if r < best_r:
            best_t, best_r = t, r
        t += step
    out = evaluate_interval(best_t, beta, eta_h, cm_cny, cm_down_h, pm_cny, pm_down_h)
    out["search_step_h"] = step
    return out


def build_pm_policy() -> dict:
    cur = evaluate_interval(CURRENT_INTERVAL_H)
    opt = optimize()
    rtf = run_to_failure()
    intervals = [evaluate_interval(t) for t in GRID]

    sens = []
    for beta in (1.8, 2.5, 3.2):
        for cm in (8_000.0, 15_000.0, 30_000.0):
            o = optimize(beta=beta, cm_cny=cm)
            sens.append({"beta": beta, "cm_cny": cm,
                         "optimal_interval_h": o["interval_h"],
                         "cost_rate_cny_per_h": o["cost_rate_cny_per_h"],
                         "annual_cost_cny": o["annual_cost_cny"]})

    curve = [{"t_h": t, "cost_rate_cny_per_h": round(cost_rate(t), 2)}
             for t in range(8, 481, 8)]

    save = cur["annual_cost_cny"] - opt["annual_cost_cny"]
    finding = (
        f"保养不是越勤越好：现行 {CURRENT_INTERVAL_H:.0f} h 一保，年成本 "
        f"{cur['annual_cost_cny']/10000:.1f} 万、可用率 {cur['availability_pct']:.2f}%；"
        f"最优 {opt['interval_h']:.0f} h，年成本 {opt['annual_cost_cny']/10000:.1f} 万、"
        f"可用率 {opt['availability_pct']:.2f}%，一年省 {save/10000:.1f} 万、"
        f"少停 {cur['stops_per_year']-opt['stops_per_year']:.1f} 次。"
        f"故障成本越高、磨损越强，周期越短；β 低时先修可靠性，别靠加保养。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "assumptions": {
            "beta": BETA, "eta_h": ETA_H, "cm_cny": CM_CNY, "cm_down_h": CM_DOWN_H,
            "pm_cny": PM_CNY, "pm_down_h": PM_DOWN_H,
            "hours_per_year": HOURS_PER_YEAR, "current_interval_h": CURRENT_INTERVAL_H,
            "note": ("β/η 是演示寿命假设，不是现场寿命试验；C_cm 含 4 h 停机损失与备件，"
                     "C_pm 含 0.5 h 停机；单班 300 天 × 8 h。"),
        },
        "current": cur,
        "optimal": opt,
        "run_to_failure": rtf,
        "intervals": intervals,
        "curve": curve,
        "sensitivity": sens,
        "comparison": {
            "saving_cny_per_year": round(save, 0),
            "saving_pct": round(100.0 * save / cur["annual_cost_cny"], 1),
            "availability_gain_pp": round(opt["availability_pct"] - cur["availability_pct"], 3),
            "stops_reduction_per_year": round(cur["stops_per_year"] - opt["stops_per_year"], 2),
            "failure_increase_per_year": round(opt["failures_per_year"] - cur["failures_per_year"], 3),
            "optimal_vs_rtf_cny_per_year": round(rtf["annual_cost_cny"] - opt["annual_cost_cny"], 0),
        },
        "finding": finding,
        "boundary": (
            "只算单台设备的 PM/故障成本，不含备件库存、产能机会成本、批量停机与学习效应；"
            "Weibull 参数是演示假设，真实周期要用维修记录拟合 β/η 并滚动复核。"
        ),
    }


def write_pm_policy(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                    stem: str = "pm_policy") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["interval_h", "pm_per_year", "failures_per_year", "stops_per_year",
                    "downtime_h_per_year", "availability_pct", "cost_rate_cny_per_h",
                    "annual_cost_cny"])
        for row in doc["intervals"]:
            w.writerow([row["interval_h"], row["pm_per_year"], row["failures_per_year"],
                        row["stops_per_year"], row["downtime_h_per_year"],
                        row["availability_pct"], row["cost_rate_cny_per_h"],
                        row["annual_cost_cny"]])
        r = doc["run_to_failure"]
        w.writerow(["run_to_failure", r["pm_per_year"], r["failures_per_year"],
                    r["stops_per_year"], r["downtime_h_per_year"], r["availability_pct"],
                    r["cost_rate_cny_per_h"], r["annual_cost_cny"]])
    return {"json": str(json_path), "csv": str(csv_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="PM 周期优化")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_pm_policy()
    paths = write_pm_policy(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[pm] optimal={doc['optimal']['interval_h']}h  "
          f"current={doc['current']['interval_h']}h  "
          f"save={doc['comparison']['saving_cny_per_year']:.0f} CNY/y  "
          f"avail={doc['current']['availability_pct']}->{doc['optimal']['availability_pct']}%")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
