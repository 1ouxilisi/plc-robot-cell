"""多能工技能矩阵：4 个人 5 个技能，缺一个人会不会停线。

对每个班次的缺勤组合做精确枚举（4 人，16 种组合），
判断 5 个技能是否都至少有一名在岗人员覆盖；未覆盖则按减产 30% 计损失。
训练成本、缺勤率、减产比例都是演示假设。
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/skills-matrix/1.0"

PEOPLE = ("A", "B", "C", "D")
SKILLS = ("loading", "setup", "first_piece", "troubleshooting", "packaging")
SKILL_CN = {
    "loading": "上料",
    "setup": "换型",
    "first_piece": "首件检验",
    "troubleshooting": "异常处理",
    "packaging": "包装入库",
}

ABSENCE_P = 0.04
SHIFTS_YEAR = 300
UPH = 4_919.0
MARGIN_PER_PCS = 3.0
LOSS_FRACTION = 0.30
TRAINING_COST = 2_000.0

MATRICES = {
    "现状": {
        "A": {"loading", "packaging"},
        "B": {"setup", "first_piece"},
        "C": {"troubleshooting"},
        "D": {"loading", "packaging"},
    },
    "两深覆盖": {
        "A": {"loading", "packaging", "first_piece"},
        "B": {"setup", "first_piece", "troubleshooting"},
        "C": {"setup", "troubleshooting"},
        "D": {"loading", "packaging", "first_piece"},
    },
    "三深覆盖": {
        "A": {"loading", "packaging", "first_piece", "troubleshooting"},
        "B": {"setup", "first_piece", "troubleshooting", "loading"},
        "C": {"setup", "troubleshooting", "first_piece", "packaging"},
        "D": {"loading", "packaging", "first_piece", "setup"},
    },
}


def coverage(matrix: dict[str, set[str]]) -> dict[str, int]:
    return {s: sum(s in matrix[p] for p in PEOPLE) for s in SKILLS}


def missing_probability(matrix: dict[str, set[str]], p: float = ABSENCE_P) -> float:
    total = 0.0
    for k in range(len(PEOPLE) + 1):
        for absent in itertools.combinations(PEOPLE, k):
            present = [x for x in PEOPLE if x not in absent]
            ok = all(any(s in matrix[x] for x in present) for s in SKILLS)
            if not ok:
                total += p ** k * (1 - p) ** (len(PEOPLE) - k)
    return total


def added_pairs(matrix: dict[str, set[str]], base: dict[str, set[str]] | None = None) -> int:
    base = base or MATRICES["现状"]
    return sum(len(matrix[p] - base[p]) for p in PEOPLE)


def build_skills_matrix() -> dict:
    base = MATRICES["现状"]
    loss_per_shift = UPH * LOSS_FRACTION * MARGIN_PER_PCS
    rows = []
    prev = None
    total_pairs = 0
    for name, matrix in MATRICES.items():
        adds = added_pairs(matrix, base) if name != "现状" else 0
        total_pairs = adds
        prob = missing_probability(matrix)
        shifts = prob * SHIFTS_YEAR
        loss = shifts * loss_per_shift
        cost = total_pairs * TRAINING_COST
        if prev is None:
            saved, payback = 0.0, None
        else:
            saved = prev["annual_loss"] - loss
            delta_cost = cost - prev["training_cost"]
            payback = round(delta_cost / saved * 12, 1) if saved > 0 else None
        rows.append({
            "name": name,
            "added_pairs": adds,
            "total_pairs": total_pairs,
            "training_cost": round(cost, 0),
            "coverage": coverage(matrix),
            "missing_prob_pct": round(prob * 100, 3),
            "missing_shifts_year": round(shifts, 2),
            "annual_loss": round(loss, 0),
            "annual_saved_vs_prev": round(saved, 0),
            "payback_months": payback,
        })
        prev = rows[-1]

    sens = []
    for p in (0.02, 0.04, 0.06):
        sens.append({
            "absence_pct": round(p * 100, 1),
            "current_missing_pct": round(missing_probability(base, p) * 100, 2),
            "two_deep_missing_pct": round(missing_probability(MATRICES["两深覆盖"], p) * 100, 2),
        })

    one_deep = [SKILL_CN[s] for s, c in coverage(base).items() if c == 1]
    cur, two, three = rows
    finding = (
        f"现状 5 个技能里有 {len(one_deep)} 个只有 1 人会（{'、'.join(one_deep)}），"
        f"每班至少缺一个技能的概率 {cur['missing_prob_pct']:.2f}%，"
        f"一年 {cur['missing_shifts_year']:.0f} 个班减产，损失 {cur['annual_loss']/10000:.1f} 万元。"
        f"补 4 对交叉培训、花 {two['training_cost']/10000:.1f} 万元，"
        f"把概率压到 {two['missing_prob_pct']:.2f}%、年损失 {two['annual_loss']/10000:.1f} 万元，"
        f"{two['payback_months']:.1f} 个月回本。"
        f"再补到三深只多省 {three['annual_saved_vs_prev']/10000:.1f} 万元、"
        f"却要再花 {(three['training_cost']-two['training_cost'])/10000:.1f} 万元，"
        f"回本 {three['payback_months']:.0f} 个月——两深足够，三深是过度冗余。"
    )

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "assumptions": {
            "absence_p": ABSENCE_P,
            "shifts_per_year": SHIFTS_YEAR,
            "uph": UPH,
            "margin_per_pcs": MARGIN_PER_PCS,
            "loss_fraction_when_uncovered": LOSS_FRACTION,
            "training_cost_per_pair": TRAINING_COST,
            "note": ("缺勤独立同分布、每班 4 人、缺一个技能即减产 30%；"
                     "训练成本 2,000 元/对为演示值。"),
        },
        "skill_labels": SKILL_CN,
        "states": rows,
        "sensitivity": sens,
        "finding": finding,
        "boundary": (
            "只算缺勤导致的减产，不含招聘、离职、培训期间产量损失与技能退化；"
            "缺勤相关性（节假日、发薪日）会放大尾部风险；4% 缺勤率、30% 减产、2,000 元/对都是演示假设。"
        ),
    }


def write_skills_matrix(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                        stem: str = "skills_matrix") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    jp = out / f"{stem}.json"; cp = out / f"{stem}.csv"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    with cp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "added_pairs", "training_cost", "missing_prob_pct",
                    "missing_shifts_year", "annual_loss", "payback_months"])
        for x in doc["states"]:
            w.writerow([x["name"], x["added_pairs"], x["training_cost"], x["missing_prob_pct"],
                        x["missing_shifts_year"], x["annual_loss"], x["payback_months"]])
    return {"json": str(jp), "csv": str(cp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="多能工技能矩阵")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_skills_matrix()
    paths = write_skills_matrix(doc, Path(args.out) if args.out else DEFAULT_OUT)
    for x in doc["states"]:
        print(f"[skills] {x['name']} missing={x['missing_prob_pct']}% "
              f"loss={x['annual_loss']} payback={x['payback_months']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
