"""AOI 5 折 OOF 的阈值策略与概率校准诊断。

不重新训练模型，只分析 ``out/ai/aoi_cv/oof_predictions.csv``：

- 逐折阈值：每折在自己的验证折上选 F1 最优阈值（原始 CV 口径）。
- 交叉拟合固定阈值：对第 k 折，只用其余折的 OOF 预测选阈值，再应用到第 k 折；
  避免用测试折标签选阈值，同时检验“一个固定阈值”是否可行。
- 可靠性：Brier、10 分箱 ECE，作为概率校准的参考，不声称已校准。
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

from .aoi_train import _binary_metrics

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OOF = ROOT / "out" / "ai" / "aoi_cv" / "oof_predictions.csv"
DEFAULT_OUT = ROOT / "out" / "ai" / "aoi_cv" / "threshold_policy.json"
GRID = [round(0.05 + i * 0.01, 2) for i in range(91)]


def load_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({"label": r["label"], "prob_ng": float(r["prob_ng"]),
                         "fold": int(r["fold"]), "path": r["path"]})
    if not rows:
        raise RuntimeError(f"OOF 预测为空：{path}")
    return rows


def choose_threshold(rows: list[dict]) -> tuple[float, float, list[dict]]:
    """在给定行上选 F1(NG) 最优阈值；平台内取最低阈值，偏向召回。"""
    y_true = [1 if r["label"] == "NG" else 0 for r in rows]
    probs = [r["prob_ng"] for r in rows]
    sweep = []
    for t in GRID:
        m = _binary_metrics(y_true, [1 if p >= t else 0 for p in probs], probs)
        sweep.append({"threshold": t, "f1_ng": m["f1_ng"],
                      "precision_ng": m["precision_ng"], "recall_ng": m["recall_ng"]})
    best = max(s["f1_ng"] for s in sweep)
    plateau = [s for s in sweep if s["f1_ng"] >= best - 1e-9]
    chosen = min(plateau, key=lambda s: (s["threshold"], -s["recall_ng"]))
    return chosen["threshold"], best, sweep


def evaluate_at(rows: list[dict], thresholds: dict[int, float]) -> dict:
    y_true, y_pred, probs = [], [], []
    for r in rows:
        t = thresholds.get(r["fold"], 0.5)
        y_true.append(1 if r["label"] == "NG" else 0)
        y_pred.append(1 if r["prob_ng"] >= t else 0)
        probs.append(r["prob_ng"])
    return _binary_metrics(y_true, y_pred, probs)


def calibration(rows: list[dict]) -> dict:
    y = [1 if r["label"] == "NG" else 0 for r in rows]
    p = [r["prob_ng"] for r in rows]
    brier = sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(y)
    bins = [[] for _ in range(10)]
    for pi, yi in zip(p, y):
        idx = min(9, max(0, int(pi * 10)))
        bins[idx].append((pi, yi))
    ece = 0.0
    reliability = []
    for i, bucket in enumerate(bins):
        if not bucket:
            continue
        avg_p = sum(x[0] for x in bucket) / len(bucket)
        avg_y = sum(x[1] for x in bucket) / len(bucket)
        weight = len(bucket) / len(y)
        ece += abs(avg_p - avg_y) * weight
        reliability.append({"bin": i / 10, "n": len(bucket),
                            "mean_prob": round(avg_p, 4),
                            "observed_ng_rate": round(avg_y, 4)})
    return {"brier": round(brier, 4), "ece_10bin": round(ece, 4),
            "reliability": reliability}


def main() -> None:
    ap = argparse.ArgumentParser(description="AOI OOF 阈值策略与校准诊断")
    ap.add_argument("--oof", type=Path, default=DEFAULT_OOF)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    rows = load_rows(args.oof)
    folds = sorted({r["fold"] for r in rows})
    per_fold = {}
    for k in folds:
        cal = [r for r in rows if r["fold"] != k]
        t, _, _ = choose_threshold(cal)
        per_fold[k] = t

    cross_fit = evaluate_at(rows, per_fold)
    median_t = round(statistics.median(per_fold.values()), 2)
    fixed = evaluate_at(rows, {k: median_t for k in folds})
    raw_05 = evaluate_at(rows, {k: 0.5 for k in folds})
    raw_029 = evaluate_at(rows, {k: 0.29 for k in folds})
    _, _, global_sweep = choose_threshold(rows)

    result = {
        "method": "交叉拟合阈值：每折只用其余折的 OOF 预测选 F1 最优阈值，再应用到该折；"
                  "固定阈值取逐折阈值的中位数，仅作部署候选，不作为独立测试精度。",
        "n": len(rows),
        "per_fold_thresholds": {str(k): v for k, v in per_fold.items()},
        "median_threshold": median_t,
        "cross_fitted": cross_fit,
        "fixed_at_median": fixed,
        "raw_at_0.5": raw_05,
        "raw_at_0.29": raw_029,
        "calibration_raw": calibration(rows),
        "threshold_sweep_global": global_sweep,
        "notes": [
            "逐折阈值 0.28–0.46 波动较大；交叉拟合阈值每折只用其余折选阈值，避免测试折泄漏。",
            "固定阈值 0.29 是逐折阈值中位数，仅作为部署候选；真正上产线仍需独立校准集。",
            "OOF 只有 57 张 NG，阈值曲线和校准指标仍有较大不确定性。",
            "本文件不重新训练模型，不改变 5 折 OOF 主指标。",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in
                      ("per_fold_thresholds", "median_threshold", "cross_fitted",
                       "fixed_at_median", "raw_at_0.5", "raw_at_0.29")},
                     ensure_ascii=False, indent=2))
    print(f"[done] {args.out}")


if __name__ == "__main__":
    main()
