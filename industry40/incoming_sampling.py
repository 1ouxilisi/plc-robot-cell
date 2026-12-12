"""来料抽检：AQL 1.0 到底保证什么。

按 GB/T 2828.1 的一次抽样思路（lot 1,200、样本 80、Ac=2/Re=3）算 OC 曲线、
AOQ、ATI 与检验产能。结论不是“抽检更便宜”，而是“抽检省检验班次，代价是
AOQ 与漏件；AQL 不是质量保证书”。

二项分布近似，未加切换规则、不适用于破坏性检验。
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

SCHEMA = "plc-scara/incoming-sampling/1.0"

LOT = 1_200
SAMPLE = 80
ACCEPT = 2
REJECT = 3
AQL_PCT = 1.0
INSPECT_MIN_PER_PC = 4.0
SHIFT_MIN = 480.0
INSPECT_COST_CNY = 2.0
ESCAPE_COST_CNY = 200.0

PLANS = (
    ("现行 80/Ac2", 80, 2),
    ("加严 80/Ac1", 80, 1),
    ("加样本 125/Ac3", 125, 3),
    ("双加严 200/Ac1", 200, 1),
    ("加样本 200/Ac3", 200, 3),
)
OC_POINTS = (0.2, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0)


def acceptance_probability(p: float, n: int = SAMPLE, ac: int = ACCEPT) -> float:
    """二项分布 P(X<=Ac)，p 为不良率（0–1）。"""
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if ac >= n else 0.0
    return sum(math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(ac + 1))


def aoq(p: float, n: int = SAMPLE, ac: int = ACCEPT, lot: int = LOT) -> float:
    """平均检出质量（放行批中的不良率）。"""
    return p * acceptance_probability(p, n, ac) * (lot - n) / lot


def ati(p: float, n: int = SAMPLE, ac: int = ACCEPT, lot: int = LOT) -> float:
    """平均总检验数：样本 + 拒收批全检。"""
    return n + (1.0 - acceptance_probability(p, n, ac)) * (lot - n)


def ltpd(ac: int = ACCEPT, n: int = SAMPLE, target: float = 0.10,
         lot: int = LOT) -> float:
    """接收概率降到 target 的不良率（数值搜索）。"""
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if acceptance_probability(mid, n, ac) > target:
            lo = mid
        else:
            hi = mid
    return hi


def evaluate_plan(name: str, n: int, ac: int, p: float = AQL_PCT / 100) -> dict:
    pa = acceptance_probability(p, n, ac)
    return {
        "name": name, "sample_size": n, "accept": ac, "reject": ac + 1,
        "inspection_min": round(n * INSPECT_MIN_PER_PC, 0),
        "inspection_shifts": round(n * INSPECT_MIN_PER_PC / SHIFT_MIN, 2),
        "pa_at_aql_pct": round(100 * pa, 1),
        "aoq_at_aql_pct": round(100 * aoq(p, n, ac), 2),
        "escapes_at_aql": round(p * (LOT - n) * pa, 1),
        "ati_at_aql": round(ati(p, n, ac), 0),
    }


def build_incoming_sampling() -> dict:
    oc = []
    for pct in OC_POINTS:
        p = pct / 100
        pa = acceptance_probability(p)
        oc.append({
            "defect_pct": pct,
            "pa_pct": round(100 * pa, 1),
            "aoq_pct": round(100 * aoq(p), 2),
            "ati_pcs": round(ati(p), 0),
            "escapes_per_lot": round(p * (LOT - SAMPLE) * pa, 1),
        })

    aql = AQL_PCT / 100
    full_min = LOT * INSPECT_MIN_PER_PC
    sample_min = SAMPLE * INSPECT_MIN_PER_PC
    capacity = {
        "full_inspection_min": round(full_min, 0),
        "full_inspection_shifts": round(full_min / SHIFT_MIN, 2),
        "sample_inspection_min": round(sample_min, 0),
        "sample_inspection_shifts": round(sample_min / SHIFT_MIN, 2),
        "shifts_saved": round((full_min - sample_min) / SHIFT_MIN, 2),
    }

    cost = []
    for pct in (0.5, 1.0, 2.0):
        p = pct / 100
        skip = p * LOT * ESCAPE_COST_CNY
        sample = SAMPLE * INSPECT_COST_CNY + p * (LOT - SAMPLE) * acceptance_probability(p) * ESCAPE_COST_CNY
        full = LOT * INSPECT_COST_CNY
        cost.append({"defect_pct": pct, "skip_cny": round(skip, 0),
                     "sample_cny": round(sample, 0), "full_cny": round(full, 0),
                     "cheapest": min((skip, "免检"), (sample, "抽检"), (full, "全检"))[1]})

    plan_rows = [evaluate_plan(name, n, ac) for name, n, ac in PLANS]

    finding = (
        f"AQL {AQL_PCT:.1f} 不是 1% 不良的保证：来料 1% 不良时，80/Ac2 仍有 "
        f"{100*acceptance_probability(aql):.1f}% 接收概率，AOQ "
        f"{100*aoq(aql):.2f}%，每批漏 {aql*(LOT-SAMPLE)*acceptance_probability(aql):.1f} 件；"
        f"LTPD（10% 接收）约 {100*ltpd():.1f}%。抽检把全检的 "
        f"{full_min/SHIFT_MIN:.0f} 个班压到 {sample_min/SHIFT_MIN:.1f} 个班，"
        f"省 {capacity['shifts_saved']:.1f} 个班，但省不出质量：1% 不良时只比免检少漏 "
        f"{aql*LOT-aql*(LOT-SAMPLE)*acceptance_probability(aql):.1f} 件。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "plan": {
            "lot_size": LOT, "sample_size": SAMPLE, "accept": ACCEPT, "reject": REJECT,
            "aql_pct": AQL_PCT, "inspection_min_per_pc": INSPECT_MIN_PER_PC,
            "inspection_cost_cny_per_pc": INSPECT_COST_CNY,
            "escape_cost_cny_per_pc": ESCAPE_COST_CNY,
            "note": "GB/T 2828.1 一次抽样思路；二项近似；未加切换规则。",
        },
        "oc": oc,
        "thresholds": {
            "pa_at_aql_pct": round(100 * acceptance_probability(aql), 1),
            "aoq_at_aql_pct": round(100 * aoq(aql), 2),
            "escapes_at_aql": round(aql * (LOT - SAMPLE) * acceptance_probability(aql), 1),
            "ltpd_pct": round(100 * ltpd(), 1),
        },
        "plans": plan_rows,
        "capacity": capacity,
        "cost": cost,
        "finding": finding,
        "boundary": (
            "单批、单次抽样、二项近似；不含加严/放宽切换规则、破坏性检验、供应商品质历史与"
            "批内聚集；4 min/件、2 元/件、200 元/漏件是演示假设，真实方案要按标准表与检验成本重算。"
        ),
    }


def write_incoming_sampling(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                            stem: str = "incoming_sampling") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["defect_pct", "pa_pct", "aoq_pct", "ati_pcs", "escapes_per_lot"])
        for row in doc["oc"]:
            w.writerow([row["defect_pct"], row["pa_pct"], row["aoq_pct"],
                        row["ati_pcs"], row["escapes_per_lot"]])
    return {"json": str(json_path), "csv": str(csv_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="来料抽检方案")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_incoming_sampling()
    paths = write_incoming_sampling(doc, Path(args.out) if args.out else DEFAULT_OUT)
    th = doc["thresholds"]
    print(f"[sampling] Pa@1%={th['pa_at_aql_pct']}%  AOQ={th['aoq_at_aql_pct']}%  "
          f"LTPD={th['ltpd_pct']}%  escapes={th['escapes_at_aql']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
