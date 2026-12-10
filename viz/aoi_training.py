"""AOI 本地训练结果图：损失、验证曲线、阈值扫描与测试混淆矩阵。"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out" / "ai" / "aoi_train"
BG = "#ffffff"
INK = "#1f2933"
MUTED = "#6b7785"
ACCENT = "#0b6bcb"
GREEN = "#1f9d55"
AMBER = "#c77700"
RED = "#c0392b"


def main() -> None:
    metrics = json.loads((RUN / "metrics.json").read_text(encoding="utf-8"))
    history = json.loads((RUN / "training_history.json").read_text(encoding="utf-8"))
    sweep = json.loads((RUN / "threshold_sweep_val.json").read_text(encoding="utf-8"))

    epochs = [r["epoch"] for r in history]
    losses = [r["train_loss"] for r in history]
    val_f1 = [r["val"]["f1_ng"] for r in history]
    val_recall = [r["val"]["recall_ng"] for r in history]
    val_bal = [r["val"]["balanced_accuracy"] for r in history]
    best_epoch = metrics["best_epoch"]

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.2), dpi=150)
    fig.suptitle("炉前 AOI 本地训练报告 · 626 张去重子集 · CPU",
                 fontsize=15, color=INK, fontweight="bold", y=0.98)

    ax = axes[0][0]
    ax.plot(epochs, losses, color=ACCENT, linewidth=2.0, marker="o", markersize=3)
    ax.axvline(best_epoch, color=GREEN, linestyle="--", linewidth=1.2,
               label=f"best epoch {best_epoch}")
    ax.set_title("训练损失", fontsize=11, color=INK)
    ax.set_xlabel("epoch", color=MUTED)
    ax.set_ylabel("CrossEntropy", color=MUTED)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.5)

    ax = axes[0][1]
    ax.plot(epochs, val_f1, color=GREEN, linewidth=2.0, marker="o", markersize=3, label="F1(NG)")
    ax.plot(epochs, val_recall, color=AMBER, linewidth=1.5, marker="s", markersize=3, label="Recall(NG)")
    ax.plot(epochs, val_bal, color=ACCENT, linewidth=1.5, marker="^", markersize=3, label="Balanced Acc")
    ax.axvline(best_epoch, color=GREEN, linestyle="--", linewidth=1.0, alpha=0.6)
    ax.set_title("验证集曲线（9 张 NG）", fontsize=11, color=INK)
    ax.set_xlabel("epoch", color=MUTED)
    ax.set_ylim(0, 1.02)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.2, loc="lower right")

    ax = axes[1][0]
    ts = [s["threshold"] for s in sweep]
    ax.plot(ts, [s["f1_ng"] for s in sweep], color=GREEN, linewidth=1.8, label="F1(NG)")
    ax.plot(ts, [s["precision_ng"] for s in sweep], color=ACCENT, linewidth=1.2, label="Precision")
    ax.plot(ts, [s["recall_ng"] for s in sweep], color=AMBER, linewidth=1.2, label="Recall")
    chosen = metrics["threshold_tuned_on_val"]
    ax.axvline(chosen, color=RED, linestyle="--", linewidth=1.2,
               label=f"chosen {chosen:.2f}")
    ax.set_title("验证集阈值扫描（取 F1 平台最低阈值）", fontsize=11, color=INK)
    ax.set_xlabel("threshold", color=MUTED)
    ax.set_ylim(0, 1.02)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.2, loc="lower left")

    ax = axes[1][1]
    conf = metrics["test"]["confusion"]
    matrix = [[conf["tn"], conf["fp"]], [conf["fn"], conf["tp"]]]
    cmap = LinearSegmentedColormap.from_list("aoi", ["#f2f7fd", "#0b6bcb"])
    im = ax.imshow(matrix, cmap=cmap, vmin=0, vmax=max(1, max(max(r) for r in matrix)))
    for i in range(2):
        for j in range(2):
            value = matrix[i][j]
            color = "white" if value > max(1, max(max(r) for r in matrix)) * 0.55 else INK
            ax.text(j, i, str(value), ha="center", va="center", fontsize=20,
                    color=color, fontweight="bold")
    ax.set_xticks([0, 1], ["pred OK", "pred NG"])
    ax.set_yticks([0, 1], ["true OK", "true NG"])
    ax.set_title(f"测试集混淆矩阵 · Acc {metrics['test']['accuracy']:.1%} · "
                 f"F1(NG) {metrics['test']['f1_ng']:.2f}", fontsize=11, color=INK)
    ax.tick_params(colors=MUTED)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    fig.text(0.5, 0.012,
             "本地 626 张去重子集，验证 9 张 NG / 测试 8 张 NG；只验证训练链路，不代表产线精度。",
             ha="center", fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0.035, 1, 0.96))
    out = RUN / "training_report.png"
    fig.savefig(out, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    main()
