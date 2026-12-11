"""把 SolDef_AI 的 671 个 ROI 拆成两个标注子任务，分别评估。

SolDef_AI 原始标注不是单一“焊点好/坏”任务：
    - dataset_1：顶视元件位置，good / no_good（no_good 是元件偏移，不是焊点缺陷）
    - dataset_2：45° 焊点质量，good / exc_solder / poor_solder / spike

本脚本按 source 整图的标注类型分组，重算：
    1. SJD 公开模型零样本（阈值 0.89）
    2. SolDef 目标域适应模型（混合训练，阈值 0.5）

输出 subtask_metrics.json/csv 与 subtask_roc.png。不是新模型，只是口径更正。

用法：
    python -m ai.aoi_soldef_tasks \
        --dataset-root /path/to/SolDef_AI \
        --labels out/ai/public_model/soldef_roi_eval/labels.csv \
        --zero out/ai/public_model/soldef_roi_eval/field_eval.csv \
        --adapt out/ai/public_model/soldef_adapt/oof.csv \
        --out out/ai/public_model/soldef_subtasks
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from ai.aoi_public_model import _roc_points
from ai.aoi_train import _binary_metrics

TASKS = ("component_position", "solder_joint")
TASK_LABEL = {
    "component_position": "元件位置（顶视 good/no_good）",
    "solder_joint": "焊点质量（45° good/exc/poor/spike）",
}


def _task_map(dataset_root: Path) -> dict[str, str]:
    labeled = dataset_root / "Labeled"
    if not labeled.is_dir():
        labeled = dataset_root / "SolDef_AI" / "Labeled"
    if not labeled.is_dir():
        raise SystemExit(f"找不到 Labeled/*.json：{dataset_root}")
    out: dict[str, str] = {}
    for path in sorted(labeled.glob("*.json")):
        labels = {str(shape.get("label") or "") for shape in
                  json.loads(path.read_text(encoding="utf-8")).get("shapes", [])}
        if "no_good" in labels or labels == {"good"}:
            out[path.with_suffix(".jpg").name] = "component_position"
        elif labels & {"exc_solder", "poor_solder", "spike"}:
            out[path.with_suffix(".jpg").name] = "solder_joint"
        else:
            out[path.with_suffix(".jpg").name] = "other"
    return out


def _metrics(y: list[int], prob: list[float], threshold: float) -> dict[str, Any]:
    return _binary_metrics(y, [1 if value >= threshold else 0 for value in prob], prob)


def _subset(rows: list[dict[str, str]], task: str, score_col: str,
            threshold: float, path_to_source: dict[str, str],
            source_task: dict[str, str]) -> dict[str, Any] | None:
    items = []
    for row in rows:
        source = path_to_source.get(row["path"], "")
        if source_task.get(source) != task:
            continue
        if score_col not in row or row.get("label") not in {"OK", "NG"}:
            continue
        items.append(row)
    if not items:
        return None
    y = [1 if row["label"] == "NG" else 0 for row in items]
    prob = [float(row[score_col]) for row in items]
    metrics = _metrics(y, prob, threshold)
    per_type: dict[str, Any] = {}
    for defect in sorted({row.get("defect_type", "") for row in items if row["label"] == "NG"}):
        idx = [i for i, row in enumerate(items)
               if row["label"] == "NG" and row.get("defect_type") == defect]
        hit = sum(1 for i in idx if prob[i] >= threshold)
        per_type[defect] = {"n": len(idx), "recall": hit / len(idx), "miss": len(idx) - hit}
    return {
        "items": items,
        "n": len(items),
        "ok": y.count(0),
        "ng": y.count(1),
        "threshold": threshold,
        "metrics": metrics,
        "per_defect_recall": per_type,
    }


def _plot(out: Path, result: dict[str, Any]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    colors = {"zero": "#9ca3af", "adapt": "#dc2626"}

    for ax, task in zip(axes[:2], TASKS):
        for name, label in (("zero", "SJD zero-shot @0.89"), ("adapt", "adapted mixed @0.5")):
            block = result[name][task]
            y = np.array([1 if row["label"] == "NG" else 0 for row in block["items"]])
            prob = np.array([float(row[block["score_col"]]) for row in block["items"]])
            tpr, fpr, _ = _roc_points(y, prob)
            auc_value = block["metrics"]["roc_auc"]
            ax.plot(fpr, tpr, color=colors[name], linewidth=2,
                    label=f"{label} · AUC {auc_value:.3f}")
        ax.plot([0, 1], [0, 1], color="#d1d5db", linestyle=":")
        ax.set_title(TASK_LABEL[task], fontsize=10)
        ax.set_xlabel("FPR")
        ax.set_ylabel("TPR")
        ax.legend(fontsize=7, loc="lower right")

    ax = axes[2]
    names, values = [], []
    for task in TASKS:
        for defect, info in result["adapt"][task]["per_defect_recall"].items():
            names.append(f"{task}:{defect}")
            values.append(info["recall"])
    ax.barh(names, values, color="#f59e0b")
    ax.set_xlim(0, 1.02)
    ax.set_title("Adapted model · recall by label @0.5", fontsize=10)
    for i, value in enumerate(values):
        ax.text(min(value + 0.01, 0.96), i, f"{value:.1%}", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "subtask_roc.png", dpi=160)
    plt.close(fig)


def run(dataset_root: Path, labels: Path, zero: Path, adapt: Path, out: Path) -> dict[str, Any]:
    source_task = _task_map(dataset_root)
    path_to_source = {
        row["path"]: row["source"]
        for row in csv.DictReader(labels.open(encoding="utf-8-sig"))
        if row.get("path") and row.get("source")
    }
    zero_rows = list(csv.DictReader(zero.open(encoding="utf-8-sig")))
    adapt_rows = list(csv.DictReader(adapt.open(encoding="utf-8-sig")))

    result: dict[str, Any] = {
        "dataset": "SolDef_AI",
        "note": "按 source 图拆分；no_good 属于元件位置任务，不是焊点缺陷",
        "source_task_counts": dict(Counter(source_task.values())),
        "zero": {},
        "adapt": {},
    }
    for task in TASKS:
        zero_block = _subset(zero_rows, task, "score_ng", 0.89, path_to_source, source_task)
        adapt_block = _subset(adapt_rows, task, "score", 0.5, path_to_source, source_task)
        if zero_block:
            zero_block["score_col"] = "score_ng"
            result["zero"][task] = zero_block
        if adapt_block:
            adapt_block["score_col"] = "score"
            result["adapt"][task] = adapt_block

    out.mkdir(parents=True, exist_ok=True)
    # 精简 JSON：去掉 items，保留指标
    public = json.loads(json.dumps(result, ensure_ascii=False, default=str))
    for name in ("zero", "adapt"):
        for task in public[name]:
            public[name][task].pop("items", None)
    (out / "subtask_metrics.json").write_text(
        json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")

    with (out / "subtask_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["model", "task", "n", "ok", "ng", "threshold", "accuracy",
                         "precision_ng", "recall_ng", "specificity_ok", "f1_ng", "auc",
                         "tp", "tn", "fp", "fn"])
        for name in ("zero", "adapt"):
            for task in TASKS:
                block = result[name].get(task)
                if not block:
                    continue
                m = block["metrics"]
                cm = m["confusion"]
                writer.writerow([name, task, block["n"], block["ok"], block["ng"],
                                 block["threshold"], m["accuracy"], m["precision_ng"],
                                 m["recall_ng"], m["specificity_ok"], m["f1_ng"],
                                 m["roc_auc"], cm["tp"], cm["tn"], cm["fp"], cm["fn"]])
    _plot(out, result)
    print(json.dumps(public, ensure_ascii=False, indent=2), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="SolDef_AI 子任务拆分评估")
    parser.add_argument("--dataset-root", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--zero", required=True, type=Path)
    parser.add_argument("--adapt", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    run(args.dataset_root, args.labels, args.zero, args.adapt, args.out)


if __name__ == "__main__":
    main()
