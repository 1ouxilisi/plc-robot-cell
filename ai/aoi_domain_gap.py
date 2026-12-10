"""生成两个 AOI 模型 × 三个数据域的域差矩阵。

只读已有评估 JSON，不训练、不改模型。矩阵同时输出 JSON 与 PNG，
供 `docs/公开焊点专用模型.md` 使用。

用法：
    python -m ai.aoi_domain_gap
    python -m ai.aoi_domain_gap --out out/ai/public_model/domain_gap_3domain.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out/ai/public_model/domain_gap_3domain.png"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _cell(metrics: dict[str, Any], protocol: str, threshold: float | None = None) -> dict[str, Any]:
    cell = {
        "n": metrics.get("n"),
        "accuracy": metrics.get("accuracy"),
        "precision_ng": metrics.get("precision_ng"),
        "recall_ng": metrics.get("recall_ng"),
        "specificity_ok": metrics.get("specificity_ok"),
        "f1_ng": metrics.get("f1_ng"),
        "auc": metrics.get("roc_auc"),
        "confusion": metrics.get("confusion"),
        "protocol": protocol,
    }
    if threshold is not None:
        cell["threshold"] = threshold
    return cell


def build() -> dict[str, Any]:
    public_dir = ROOT / "out/ai/public_model"
    orig_oof = _load(ROOT / "out/ai/aoi_cv/metrics.json")["oof"]
    orig_solder = _load(ROOT / "out/ai/public_eval/solder_joint/field_eval.json")
    orig_soldef = _load(public_dir / "soldef_roi_eval_original/field_eval.json")
    pub_orig = _load(public_dir / "original_smt_eval/field_eval.json")
    pub_solder = _load(public_dir / "metrics.json")["metrics_cross_fitted"]
    pub_soldef = _load(public_dir / "soldef_roi_eval/field_eval.json")

    return {
        "schema": "plc-scara/aoi-domain-gap/2.0",
        "note": (
            "行为模型、列为数据域；对角线/同数据集单元格是同域验证，其余为零样本跨域。"
            "AUC 可比较方向；F1 受类别比例和阈值影响，不应跨列排名。"
        ),
        "datasets": {
            "original_626": {"name": "原炉前 626 张唯一图", "n": 626, "ok": 569, "ng": 57, "protocol": "5-fold OOF"},
            "solder_joint_3389": {"name": "Solder Joint Dataset", "n": 3389, "ok": 2735, "ng": 654, "protocol": "grouped 5-fold OOF"},
            "soldef_roi_671": {"name": "SolDef_AI 671 个标注 ROI", "n": 671, "ok": 186, "ng": 485, "protocol": "external zero-shot"},
        },
        "original_model": {
            "original_626": _cell(orig_oof, "same-domain 5-fold OOF"),
            "solder_joint_3389": _cell(orig_solder["metrics"], "cross-domain zero-shot", orig_solder["threshold"]),
            "soldef_roi_671": _cell(orig_soldef["metrics"], "external zero-shot", orig_soldef["threshold"]),
        },
        "public_model": {
            "original_626": _cell(pub_orig["metrics"], "reverse cross-domain zero-shot", pub_orig["threshold"]),
            "solder_joint_3389": _cell(pub_solder, "same-dataset grouped 5-fold OOF, cross-fitted threshold"),
            "soldef_roi_671": _cell(pub_soldef["metrics"], "external zero-shot", pub_soldef["threshold"]),
        },
    }


def plot(payload: dict[str, Any], out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.patches import Rectangle

    font = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    prop = font_manager.FontProperties(fname=font) if font.exists() else None

    rows = [("原炉前模型", "original_model"), ("公开焊点模型", "public_model")]
    cols = [
        ("原炉前 626\n同域 OOF", "original_626"),
        ("Solder Joint 3,389\n同数据集分组 OOF", "solder_joint_3389"),
        ("SolDef_AI 671 ROI\n外部零样本", "soldef_roi_671"),
    ]
    matrix = [[payload[row_key][col_key] for _, col_key in cols] for _, row_key in rows]
    auc = [[float(cell["auc"]) for cell in row] for row in matrix]
    f1 = [[float(cell["f1_ng"]) for cell in row] for row in matrix]

    fig, ax = plt.subplots(figsize=(10.4, 4.9), dpi=180)
    im = ax.imshow(auc, cmap="RdYlGn", vmin=0.45, vmax=1.0, aspect="auto")
    for i in range(len(rows)):
        for j in range(len(cols)):
            color = "white" if auc[i][j] < 0.62 else "#102a12"
            ax.text(j, i, f"AUC {auc[i][j]:.4f}\nF1  {f1[i][j]:.4f}", ha="center", va="center",
                    fontsize=12, color=color, fontproperties=prop, linespacing=1.5)
            if (i, j) in {(0, 0), (1, 1)}:
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor="#0b3d91", linewidth=2.4))
    ax.set_xticks(range(len(cols)), [label for label, _ in cols], fontproperties=prop, fontsize=10)
    ax.set_yticks(range(len(rows)), [label for label, _ in rows], fontproperties=prop, fontsize=11)
    ax.set_title("AOI 模型域差矩阵：同域能分，换域即失效", fontproperties=prop, fontsize=14, pad=12)
    cbar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cbar.set_label("ROC-AUC", fontproperties=prop)
    note = (
        "蓝框 = 同域/同数据集验证；其余为零样本跨域。SolDef_AI 的 NG 占 72.3%，"
        "F1 受类别比例影响，只看 AUC 方向。"
    )
    fig.text(0.01, 0.015, note, fontsize=9, color="#444444", fontproperties=prop)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 AOI 三域差矩阵")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    payload = build()
    json_path = args.out.with_suffix(".json")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plot(payload, args.out)
    print(f"wrote {json_path} and {args.out}")


if __name__ == "__main__":
    main()
