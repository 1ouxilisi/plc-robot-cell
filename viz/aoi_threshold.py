"""AOI OOF 阈值策略与可靠性图：阈值扫描 + 逐折阈值 + 可靠性分箱。"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "out" / "ai" / "aoi_cv"
INK = "#1f2933"
MUTED = "#6b7785"
ACCENT = "#0b6bcb"
GREEN = "#1f9d55"
AMBER = "#c77700"
RED = "#c0392b"


def main() -> None:
    m = json.loads((RUN / "threshold_policy.json").read_text(encoding="utf-8"))
    sweep = m["threshold_sweep_global"]
    ts = [x["threshold"] for x in sweep]
    folds = m["per_fold_thresholds"]
    chosen = m["median_threshold"]

    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.6), dpi=150)
    fig.suptitle("炉前 AOI OOF 阈值策略与可靠性 · 626 张唯一图 · CPU",
                 fontsize=14, color=INK, fontweight="bold", y=1.00)

    ax = axes[0]
    ax.plot(ts, [x["f1_ng"] for x in sweep], color=GREEN, linewidth=2.0, label="F1(NG)")
    ax.plot(ts, [x["recall_ng"] for x in sweep], color=AMBER, linewidth=1.4, label="Recall(NG)")
    ax.plot(ts, [x["precision_ng"] for x in sweep], color=ACCENT, linewidth=1.4, label="Precision(NG)")
    for k, t in folds.items():
        ax.axvline(t, color=RED, alpha=0.22, linewidth=1.0)
    ax.axvline(chosen, color=RED, linestyle="--", linewidth=1.4,
               label=f"固定阈值 {chosen:.2f}")
    ax.set_xlim(0.05, 0.95)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("threshold", color=MUTED)
    ax.set_title("OOF 阈值扫描（红线为逐折阈值）", fontsize=11, color=INK)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left")

    ax = axes[1]
    rel = m["calibration_raw"]["reliability"]
    ax.plot([0, 1], [0, 1], color=MUTED, linestyle=":", linewidth=1.0, label="perfect")
    ax.plot([r["mean_prob"] for r in rel], [r["observed_ng_rate"] for r in rel],
            color=ACCENT, linewidth=1.7, marker="o", markersize=4, label="OOF bins")
    for r in rel:
        ax.annotate(f"n={r['n']}", (r["mean_prob"], r["observed_ng_rate"]),
                    textcoords="offset points", xytext=(4, 5), fontsize=6.5, color=MUTED)
    cal = m["calibration_raw"]
    ax.text(0.03, 0.95, f"Brier {cal['brier']:.4f}\nECE(10 bins) {cal['ece_10bin']:.4f}",
            transform=ax.transAxes, va="top", fontsize=9, color=INK,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#f4f7fb", edgecolor="#d7e1ec"))
    ax.set_xlim(0, 1.02)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("mean predicted P(NG)", color=MUTED)
    ax.set_ylabel("observed NG rate", color=MUTED)
    ax.set_title("OOF 可靠性（未做温度校准）", fontsize=11, color=INK)
    ax.grid(alpha=0.22)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")

    fig.text(0.5, 0.01,
             "阈值选择：每折只用其余折的 OOF 预测选 F1 最优阈值；红色虚线取逐折阈值中位数，仅作部署候选。",
             ha="center", fontsize=8.3, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    out = RUN / "threshold_report.png"
    fig.savefig(out, facecolor="#ffffff")
    plt.close(fig)
    print(out)


if __name__ == "__main__":
    main()
