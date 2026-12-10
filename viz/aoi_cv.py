"""AOI 5 折交叉验证结果图：逐折指标、OOF ROC/PR 与混淆矩阵。"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out" / "ai" / "aoi_cv"
BG = "#ffffff"
INK = "#1f2933"
MUTED = "#6b7785"
ACCENT = "#0b6bcb"
GREEN = "#1f9d55"
AMBER = "#c77700"
RED = "#c0392b"


def curve(y_true: np.ndarray, probs: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    order = np.argsort(-probs)
    y, p = y_true[order], probs[order]
    tp = np.cumsum(y == 1)
    fp = np.cumsum(y == 0)
    tpr = tp / max(1, int((y == 1).sum()))
    fpr = fp / max(1, int((y == 0).sum()))
    precision = tp / np.maximum(1, tp + fp)
    recall = tpr
    return fpr, tpr, np.column_stack([recall, precision])


def main() -> None:
    metrics = json.loads((RUN / "metrics.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((RUN / "oof_predictions.csv").open(encoding="utf-8")))
    y_true = np.array([1 if r["label"] == "NG" else 0 for r in rows])
    probs = np.array([float(r["prob_ng"]) for r in rows])
    fpr, tpr, pr = curve(y_true, probs)
    oof = metrics["oof"]
    folds = metrics["fold_results"]

    fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.4), dpi=150)
    fig.suptitle("炉前 AOI 5 折交叉验证 · ResNet18 · CPU · 626 张唯一图",
                 fontsize=15, color=INK, fontweight="bold", y=0.98)

    ax = axes[0][0]
    labels = [f"F{i}" for i in range(len(folds))]
    x = np.arange(len(folds))
    width = 0.26
    f1 = [f["test"]["f1_ng"] for f in folds]
    recall = [f["test"]["recall_ng"] for f in folds]
    precision = [f["test"]["precision_ng"] for f in folds]
    ax.bar(x - width, f1, width, color=GREEN, label="F1(NG)")
    ax.bar(x, recall, width, color=AMBER, label="Recall(NG)")
    ax.bar(x + width, precision, width, color=ACCENT, label="Precision(NG)")
    ax.axhline(oof["f1_ng"], color=GREEN, linestyle="--", linewidth=1.2,
               label=f"OOF F1 {oof['f1_ng']:.3f}")
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.02)
    ax.set_title("逐折测试指标（每折 11–12 张 NG）", fontsize=11, color=INK)
    ax.grid(axis="y", alpha=0.22)
    ax.legend(frameon=False, fontsize=8.0, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.12))

    ax = axes[0][1]
    ax.plot(fpr, tpr, color=ACCENT, linewidth=2.0, label=f"OOF AUC {oof['roc_auc']:.3f}")
    ax.plot([0, 1], [0, 1], color=MUTED, linestyle=":", linewidth=1.0)
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("False Positive Rate", color=MUTED)
    ax.set_ylabel("True Positive Rate", color=MUTED)
    ax.set_title("OOF ROC（626 张，每张只测一次）", fontsize=11, color=INK)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=9, loc="lower right")

    ax = axes[1][0]
    ax.plot(pr[:, 0], pr[:, 1], color=GREEN, linewidth=2.0,
            label="OOF PR 曲线")
    ax.scatter([oof["recall_ng"]], [oof["precision_ng"]], color=RED, zorder=3,
               label=f"工作点 R={oof['recall_ng']:.2f}, P={oof['precision_ng']:.2f}")
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("Recall(NG)", color=MUTED)
    ax.set_ylabel("Precision(NG)", color=MUTED)
    ax.set_title("OOF Precision–Recall（逐折阈值 0.28–0.46）", fontsize=11, color=INK)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left")

    ax = axes[1][1]
    conf = oof["confusion"]
    matrix = np.array([[conf["tn"], conf["fp"]], [conf["fn"], conf["tp"]]])
    cmap = LinearSegmentedColormap.from_list("aoi", ["#eef5fc", "#0b6bcb"])
    ax.imshow(matrix, cmap=cmap, vmin=0, vmax=matrix.max())
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(matrix[i, j]), ha="center", va="center",
                    fontsize=20, fontweight="bold",
                    color="white" if matrix[i, j] > matrix.max() * 0.55 else INK)
    ax.set_xticks([0, 1], ["预测 OK", "预测 NG"])
    ax.set_yticks([0, 1], ["实际 OK", "实际 NG"])
    ax.set_title(f"OOF 混淆矩阵 · Acc {oof['accuracy']*100:.1f}% · "
                 f"Balanced Acc {oof['balanced_accuracy']*100:.1f}%", fontsize=11, color=INK)

    fig.text(0.5, 0.01,
             "数据：炉前 AOI 混合集按真实 NG 哈希重建标签并去重；单次留出 94 张测试仅作链路示例，主口径以本 5 折 OOF 为准。",
             ha="center", fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    out = RUN / "cv_report.png"
    fig.savefig(out, facecolor=BG)
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    main()
