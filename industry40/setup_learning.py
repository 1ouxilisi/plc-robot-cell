"""换型学习曲线：SMED 的收益能不能留住，取决于换型频次。

单位学习曲线 T_n = max(T1 · n^b, floor)，b = ln(LR)/ln2；
两次换型间隔 g 小时的遗忘：R = exp(-g/τ)，有效换型时间
T_eff = T_n + (T1 - T_n)(1 - R)。

学习率、遗忘常数、下限都是演示假设；结论用于比较频次与标准化水平，不是现场承诺。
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

SCHEMA = "plc-scara/setup-learning/1.0"

T1_MIN = 10.0
LEARNING_RATE = 0.85
FLOOR_MIN = 3.0
TAU_H = 168.0
UPH = 858.0
DAYS_YEAR = 300

SCENARIOS = (
    ("4 次/日", 4.0, 2.0),
    ("1 次/日", 1.0, 24.0),
    ("2 次/周", 2.0 / 6.0, 60.0),
    ("1 次/周", 1.0 / 6.0, 168.0),
)

TRAJECTORY = (1, 5, 10, 25, 50, 100, 250, 500, 1200)


def exponent(learning_rate: float = LEARNING_RATE) -> float:
    return math.log(learning_rate) / math.log(2.0)


def unit_time(n: int, t1: float = T1_MIN, lr: float = LEARNING_RATE,
              floor: float = FLOOR_MIN) -> float:
    if n < 1:
        raise ValueError("n 从 1 开始")
    return max(t1 * n ** exponent(lr), floor)


def retention(gap_h: float, tau_h: float = TAU_H) -> float:
    return math.exp(-gap_h / tau_h)


def effective_time(n: int, gap_h: float, tau_h: float = TAU_H,
                   t1: float = T1_MIN, lr: float = LEARNING_RATE,
                   floor: float = FLOOR_MIN) -> float:
    t = unit_time(n, t1, lr, floor)
    r = retention(gap_h, tau_h)
    return t + (t1 - t) * (1.0 - r)


def _avg(start: int, end: int, gap_h: float, tau_h: float = TAU_H) -> float:
    return sum(effective_time(n, gap_h, tau_h) for n in range(start, end + 1)) / (end - start + 1)


def scenario(name: str, per_day: float, gap_h: float, tau_h: float = TAU_H) -> dict:
    annual = max(1, int(round(per_day * DAYS_YEAR)))
    first = _avg(1, annual, gap_h, tau_h)
    steady = _avg(10 * annual + 1, 11 * annual, gap_h, tau_h)
    saved_min = (T1_MIN - steady) * annual
    return {
        "name": name,
        "per_day": round(per_day, 2),
        "gap_h": gap_h,
        "annual_changeovers": annual,
        "first_year_avg_min": round(first, 2),
        "steady_avg_min": round(steady, 2),
        "threshold_pcs": round(steady * UPH / 60.0, 0),
        "annual_saved_min": round(saved_min, 0),
        "annual_saved_h": round(saved_min / 60.0, 1),
        "annual_saved_pcs": round(saved_min / 60.0 * UPH, 0),
    }


def build_setup_learning() -> dict:
    rows = [scenario(*s) for s in SCENARIOS]

    traj = []
    for n in TRAJECTORY:
        traj.append({
            "n": n,
            "unit_min": round(unit_time(n), 2),
            "gap2h_min": round(effective_time(n, 2.0), 2),
            "gap24h_min": round(effective_time(n, 24.0), 2),
            "gap168h_min": round(effective_time(n, 168.0), 2),
        })

    sens = []
    for tau in (72.0, 168.0, 336.0):
        steady = _avg(10 * 50 + 1, 11 * 50, 168.0, tau)
        sens.append({"tau_h": tau, "weekly_steady_min": round(steady, 2),
                     "threshold_pcs": round(steady * UPH / 60.0, 0)})

    fast, slow = rows[0], rows[-1]
    finding = (
        f"学习曲线不是自动发生的：4 次/日时换型稳定在 {fast['steady_avg_min']:.1f} min、"
        f"门槛 {fast['threshold_pcs']:.0f} 件、年省 {fast['annual_saved_h']:.0f} h；"
        f"1 次/周时长期也停在 {slow['steady_avg_min']:.1f} min、"
        f"门槛 {slow['threshold_pcs']:.0f} 件、年省 {slow['annual_saved_h']:.1f} h。"
        f"换型频次低时，先把换型标准化/视频化、拉长遗忘常数，再谈学习率；"
        f"否则学了也留不住。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "assumptions": {
            "t1_min": T1_MIN, "learning_rate": LEARNING_RATE, "floor_min": FLOOR_MIN,
            "tau_h": TAU_H, "uph": UPH, "days_per_year": DAYS_YEAR,
            "note": ("85% 学习率、3 min 下限、168 h 遗忘常数是演示假设；"
                     "换型复杂度按同一产品族处理，不含多品种交叉学习。"),
        },
        "scenarios": rows,
        "trajectory": traj,
        "sensitivity": sens,
        "finding": finding,
        "boundary": (
            "只算换型时间对产能的机会成本；不含换型质量损失、首件报废、人员轮换与多品种交叉学习；"
            "学习率/遗忘常数要用换型录像与工时记录拟合，不能照抄 85%/168 h。"
        ),
    }


def write_setup_learning(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "setup_learning") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "per_day", "gap_h", "annual_changeovers", "first_year_avg_min",
                    "steady_avg_min", "threshold_pcs", "annual_saved_h", "annual_saved_pcs"])
        for row in doc["scenarios"]:
            w.writerow([row["name"], row["per_day"], row["gap_h"], row["annual_changeovers"],
                        row["first_year_avg_min"], row["steady_avg_min"], row["threshold_pcs"],
                        row["annual_saved_h"], row["annual_saved_pcs"]])
    return {"json": str(json_path), "csv": str(csv_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="换型学习曲线")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_setup_learning()
    paths = write_setup_learning(doc, Path(args.out) if args.out else DEFAULT_OUT)
    for x in doc["scenarios"]:
        print(f"[setup] {x['name']} steady={x['steady_avg_min']}min "
              f"threshold={x['threshold_pcs']}pcs save={x['annual_saved_h']}h")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
