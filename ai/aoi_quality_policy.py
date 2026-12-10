"""从 AOI OOF 预测生成质量成本阈值策略（策略视图，不是主精度口径）。

口径：
- 输入是 5 折 OOF 的 626 条逐图概率，每条只出现一次；
- 阈值在这一份 OOF 概率上全局扫描，因此和“逐折验证阈值”矩阵不是同一口径；
- 成本 = FP + cost_ratio × FN，默认 10:1，表示漏检比误报更贵；
- recall 下限默认 0.85，先保证漏检可接受，再在可行阈值里选成本最低的。
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def _confusion(y: list[int], probs: list[float], threshold: float) -> dict:
    tp = fp = fn = tn = 0
    for label, p in zip(y, probs):
        pred = p >= threshold
        if label and pred:
            tp += 1
        elif label and not pred:
            fn += 1
        elif not label and pred:
            fp += 1
        else:
            tn += 1
    return {"tp": tp, "tn": tn, "fp": fp, "fn": fn}


def _metrics(c: dict) -> dict:
    tp, tn, fp, fn = c["tp"], c["tn"], c["fp"], c["fn"]
    n = tp + tn + fp + fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "n": n,
        "accuracy": round((tp + tn) / n, 4) if n else 0.0,
        "precision_ng": round(precision, 4),
        "recall_ng": round(recall, 4),
        "specificity_ok": round(specificity, 4),
        "f1_ng": round(f1, 4),
        "balanced_accuracy": round((recall + specificity) / 2, 4),
    }


def _load(path: Path) -> tuple[list[int], list[float], list[int]]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise SystemExit(f"空预测文件：{path}")
    y = [1 if row["label"].strip().upper() == "NG" else 0 for row in rows]
    probs = [float(row["prob_ng"]) for row in rows]
    folds = [int(row["fold"]) for row in rows]
    return y, probs, folds


def _cross_fitted(y: list[int], probs: list[float], folds: list[int],
                  cost_ratio: float, recall_floor: float) -> dict:
    """逐折在其余折上选阈值，再应用到留出折；避免全局扫描的乐观偏差。"""
    c = {"tp": 0, "tn": 0, "fp": 0, "fn": 0}
    picks = []
    for k in sorted(set(folds)):
        train = [i for i, f in enumerate(folds) if f != k]
        test = [i for i, f in enumerate(folds) if f == k]
        if not train or not test:
            raise SystemExit(f"折 {k} 训练/测试为空，无法交叉拟合")
        pick = _pick([y[i] for i in train], [probs[i] for i in train],
                     cost_ratio, recall_floor)
        part = _confusion([y[i] for i in test], [probs[i] for i in test],
                          pick["threshold"])
        for key in c:
            c[key] += part[key]
        picks.append({"fold": k, "threshold": pick["threshold"],
                      "train_n": len(train), "test_n": len(test),
                      "test_confusion": part})
    m = _metrics(c)
    cost = c["fp"] + cost_ratio * c["fn"]
    return {"confusion": c, **m, "cost": round(cost, 2),
            "cost_per_1000": round(cost / max(1, len(y)) * 1000, 2),
            "folds": picks,
            "thresholds": [p["threshold"] for p in picks]}


def _candidate(y: list[int], probs: list[float], threshold: float,
               cost_ratio: float) -> dict:
    c = _confusion(y, probs, threshold)
    m = _metrics(c)
    cost = c["fp"] + cost_ratio * c["fn"]
    return {"threshold": round(threshold, 2), "confusion": c, **m,
            "cost": round(cost, 2),
            "cost_per_1000": round(cost / max(1, len(y)) * 1000, 2)}


def _pick(y: list[int], probs: list[float], cost_ratio: float,
          recall_floor: float) -> dict:
    candidates = []
    for i in range(5, 96):
        item = _candidate(y, probs, i / 100, cost_ratio)
        if item["recall_ng"] >= recall_floor:
            candidates.append(item)
    if not candidates:  # 数据极端时退回召回最高点
        candidates = [_candidate(y, probs, i / 100, cost_ratio) for i in range(5, 96)]
        return max(candidates, key=lambda x: (x["recall_ng"], -x["cost"]))
    return min(candidates, key=lambda x: (x["cost"], x["confusion"]["fp"], -x["recall_ng"], x["threshold"]))


def build_policy(base: Path, cost_ratio: float = 10.0,
                 recall_floor: float = 0.85) -> dict:
    pred_path = base / "oof_predictions.csv"
    if not pred_path.exists():
        raise SystemExit(f"缺 OOF 预测：{pred_path}")
    y, probs, folds = _load(pred_path)
    selected = _pick(y, probs, cost_ratio, recall_floor)
    baseline = _candidate(y, probs, 0.29, cost_ratio)
    cross = _cross_fitted(y, probs, folds, cost_ratio, recall_floor)
    cross_savings = (1 - cross["cost"] / baseline["cost"]) * 100 if baseline["cost"] else 0.0
    cross["savings_vs_fixed_0_29_pct"] = round(cross_savings, 1)
    sensitivity = []
    for ratio in (2, 5, 10, 20):
        item = _pick(y, probs, float(ratio), recall_floor)
        sensitivity.append({
            "cost_ratio": ratio,
            "threshold": item["threshold"],
            "recall_ng": item["recall_ng"],
            "precision_ng": item["precision_ng"],
            "confusion": item["confusion"],
            "cost": item["cost"],
        })
    savings = (1 - selected["cost"] / baseline["cost"]) * 100 if baseline["cost"] else 0.0
    return {
        "schema": "plc-scara/aoi-quality-policy/1.0",
        "method": "OOF 概率回放；成本 = FP + cost_ratio × FN；先满足 recall 下限，再选成本最低阈值。",
        "n": len(y),
        "cost_ratio": cost_ratio,
        "recall_floor": recall_floor,
        "selected": selected,
        "baseline_fixed_0_29": baseline,
        "savings_vs_fixed_0_29_pct": round(savings, 1),
        "cross_fitted": cross,
        "sensitivity": sensitivity,
        "notes": [
            "selected 是策略视图：阈值在整份 OOF 概率上全局扫描，不是独立测试精度，也不替代 5 折 OOF 主指标。",
            "cross_fitted 逐折在其余折选阈值、留出折只评一次，用于估计策略真实表现；它通常比 selected 差，对外引用应同时给出。",
            "成本比 10:1 是演示假设，不是客户质量成本；上产线需用真实返工/报废/漏检成本重算。",
            "626 条 OOF、57 张 NG；阈值和成本结论仍有较大不确定性。",
            "本文件不重新训练模型，不改变 metrics.json 与 threshold_policy.json。",
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="out/ai/aoi_cv")
    ap.add_argument("--cost-ratio", type=float, default=10.0)
    ap.add_argument("--recall-floor", type=float, default=0.85)
    args = ap.parse_args()
    base = Path(args.base)
    policy = build_policy(base, args.cost_ratio, args.recall_floor)
    out = base / "quality_policy.json"
    out.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"quality policy -> {out}")
    print(f"  threshold={policy['selected']['threshold']} "
          f"recall={policy['selected']['recall_ng']:.2%} "
          f"cost={policy['selected']['cost']} "
          f"savings={policy['savings_vs_fixed_0_29_pct']}%")


if __name__ == "__main__":
    main()
