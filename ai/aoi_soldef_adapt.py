"""SolDef_AI 目标域适应试点：只微调 ResNet18 的 layer4 + 分类头。

目的不是产出可部署 AOI 模型，而是回答一个方法问题：
    SJD 公开模型在 SolDef_AI 上零样本 AUC 只有 0.5263；
    如果给少量目标域标注，冻结浅层、只微调 layer4+head，能恢复多少？

协议：
    - 按 SolDef 原始整图（source）分组，5 折；同一张整板/同一视角不会跨折。
    - 每折用 4/5 源图训练，1/5 源图测试；OOF 汇总。
    - 固定训练 4 epoch，不按测试折选 epoch、不按测试折调阈值。
    - 主口径阈值 0.5；best-F1 只作诊断，不作为部署阈值。
    - 初始化来自 out/ai/public_model/public_solder_joint.pt。

用法：
    python -m ai.aoi_soldef_adapt \
        --images /tmp/public_eval/soldef_crops/images \
        --labels out/ai/public_model/soldef_roi_eval/labels.csv \
        --model out/ai/public_model/public_solder_joint.pt \
        --out out/ai/public_model/soldef_adapt

注意：SolDef_AI 为 GPL-3.0，仅研究复现；该试点不导出 ONNX，不作为交付模型。
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms

from ai.aoi_public_model import PublicSolderModel
from ai.aoi_train import _binary_metrics

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


class _ROIDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]], augment: bool,
                 size: tuple[int, int] = (128, 224)):
        self.rows = rows
        ops: list[Any] = [transforms.Resize(size)]
        if augment:
            ops += [
                transforms.RandomHorizontalFlip(0.5),
                transforms.ColorJitter(0.15, 0.15, 0.10, 0.03),
            ]
        ops += [transforms.ToTensor(), transforms.Normalize(MEAN, STD)]
        self.tf = transforms.Compose(ops)

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int):
        row = self.rows[index]
        with Image.open(row["abs"]) as image:
            x = self.tf(image.convert("RGB"))
        y = 1 if row["label"] == "NG" else 0
        return x, torch.tensor(y, dtype=torch.long)


def _load_rows(images: Path, labels: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with labels.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            path = (row.get("path") or "").strip()
            label = (row.get("label") or "").strip().upper()
            if not path or label not in {"OK", "NG"}:
                continue
            absolute = images / path
            if not absolute.exists():
                continue
            rows.append({
                "path": path,
                "label": label,
                "defect_type": (row.get("defect_type") or "").strip(),
                "source": (row.get("source") or path).strip(),
                "abs": absolute,
            })
    if not rows:
        raise SystemExit("没有读到可用 ROI；检查 --images/--labels")
    return rows


def _task_map(rows: list[dict[str, Any]]) -> dict[str, str]:
    """按 source 图的标注类型推断子任务：元件位置 vs 焊点质量。"""
    by_source: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        by_source[row["source"]].add(row["defect_type"])
    out: dict[str, str] = {}
    solder = {"exc_solder", "poor_solder", "spike"}
    for source, types in by_source.items():
        if types & solder:
            out[source] = "solder_joint"
        elif "no_good" in types or types == {"good"}:
            out[source] = "component_position"
        else:
            out[source] = "other"
    return out


def _filter_task(rows: list[dict[str, Any]], task: str) -> list[dict[str, Any]]:
    if task == "all":
        return rows
    mapping = _task_map(rows)
    return [row for row in rows if mapping.get(row["source"]) == task]


def _build_folds(rows: list[dict[str, Any]], k: int) -> list[list[int]]:
    """按 source 分组做 k 折：先按总 ROI 数轮转，再兼顾 NG 数。"""
    y = np.array([1 if row["label"] == "NG" else 0 for row in rows])
    groups: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        groups[row["source"]].append(index)
    ordered = sorted(groups.values(), key=lambda idx: (-int(y[idx].sum()), -len(idx)))
    folds: list[list[int]] = [[] for _ in range(k)]
    for idx in ordered:
        target = min(
            range(k),
            key=lambda j: (len(folds[j]), int(y[folds[j]].sum()) if folds[j] else 0),
        )
        folds[target].extend(idx)
    return [sorted(fold) for fold in folds]


def _make_model(checkpoint: Path) -> PublicSolderModel:
    backbone = models.resnet18(weights=None)
    backbone.fc = nn.Identity()
    model = PublicSolderModel(
        backbone,
        nn.Linear(512, 2),
        np.zeros(512, dtype=np.float32),
        np.ones(512, dtype=np.float32),
    )
    payload = torch.load(checkpoint, map_location="cpu", weights_only=False)
    model.load_state_dict(payload["state_dict"])
    for parameter in model.parameters():
        parameter.requires_grad = False
    for parameter in model.backbone.layer4.parameters():
        parameter.requires_grad = True
    for parameter in model.head.parameters():
        parameter.requires_grad = True
    return model


def _predict(model: nn.Module, loader: DataLoader) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    probabilities: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    with torch.no_grad():
        for x, y in loader:
            logits = model(x)
            probabilities.append(torch.softmax(logits, dim=1)[:, 1].numpy())
            labels.append(y.numpy())
    return np.concatenate(probabilities), np.concatenate(labels)


def _predict_logits(model: nn.Module, loader: DataLoader) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    logits: list[np.ndarray] = []
    labels: list[np.ndarray] = []
    with torch.no_grad():
        for x, y in loader:
            logits.append(model(x).numpy())
            labels.append(y.numpy())
    return np.concatenate(logits), np.concatenate(labels)


def _split_calibration(rows: list[dict[str, Any]], train_idx: np.ndarray,
                       frac: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Hold out whole source images for temperature fitting.

    Sources are stratified into mixed (OK+NG), only-OK and only-NG so the
    calibration split keeps both classes. A fold's test sources never enter
    this split because train_idx already excludes them.
    """
    groups: dict[str, list[int]] = defaultdict(list)
    for index in train_idx.tolist():
        groups[rows[index]["source"]].append(index)
    strata: dict[str, list[list[int]]] = {"mixed": [], "ok": [], "ng": []}
    for idx in groups.values():
        labels = {rows[i]["label"] for i in idx}
        if labels == {"OK", "NG"}:
            strata["mixed"].append(idx)
        elif labels == {"OK"}:
            strata["ok"].append(idx)
        elif labels == {"NG"}:
            strata["ng"].append(idx)

    calib: list[int] = []
    for name, items in strata.items():
        if len(items) <= 1:
            continue
        take = max(1, int(round(len(items) * frac)))
        take = min(take, len(items) - 1)
        chosen = rng.choice(len(items), size=take, replace=False)
        for j in chosen:
            calib.extend(items[int(j)])
    calib_set = set(calib)
    fit = np.array([i for i in train_idx.tolist() if i not in calib_set], dtype=np.int64)
    calib_arr = np.array(sorted(calib_set), dtype=np.int64)
    if len(calib_arr) == 0 or len({rows[i]["label"] for i in calib_arr}) < 2:
        raise SystemExit("校准集为空或只有单一类别；检查 --calib-frac")
    if len(fit) == 0 or len({rows[i]["label"] for i in fit}) < 2:
        raise SystemExit("去掉校准集后训练集为空或只有单一类别")
    return fit, calib_arr


def _fit_temperature(logits: np.ndarray, y: np.ndarray) -> float:
    """Grid-search one temperature on a held-out calibration split."""
    logits_t = torch.tensor(logits, dtype=torch.float32)
    y_t = torch.tensor(y, dtype=torch.long)
    best_t, best_nll = 1.0, float("inf")
    for t in np.arange(0.5, 5.01, 0.05):
        probs = torch.softmax(logits_t / float(t), dim=1)[:, 1].clamp(1e-7, 1 - 1e-7)
        nll = float(-torch.log(torch.where(y_t == 1, probs, 1 - probs)).mean())
        if nll < best_nll:
            best_t, best_nll = float(t), nll
    return best_t


def _apply_temperature(logits: np.ndarray, temperature: float) -> np.ndarray:
    return torch.softmax(torch.tensor(logits, dtype=torch.float32) / temperature,
                         dim=1)[:, 1].numpy()



def _per_type_recall(rows: list[dict[str, Any]], y: np.ndarray,
                     pred: np.ndarray) -> dict[str, dict[str, float | int]]:
    out: dict[str, dict[str, float | int]] = {}
    for defect in sorted({row["defect_type"] for row in rows if row["label"] == "NG"}):
        idx = [i for i, row in enumerate(rows) if row["defect_type"] == defect and row["label"] == "NG"]
        if not idx:
            continue
        hit = int(sum(int(pred[i]) == 1 for i in idx))
        out[defect] = {
            "n": len(idx),
            "recall": hit / len(idx),
            "miss": len(idx) - hit,
        }
    return out


def _bootstrap_auc(y: np.ndarray, prob: np.ndarray, rounds: int = 1000,
                   seed: int = 7) -> list[float]:
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(rounds):
        idx = rng.integers(0, len(y), len(y))
        if len(set(y[idx].tolist())) < 2:
            continue
        metrics = _binary_metrics(y[idx].tolist(), (prob[idx] >= 0.5).astype(int).tolist(),
                                  prob[idx].tolist())
        values.append(metrics["roc_auc"])
    values.sort()
    if not values:
        return [0.0, 0.0]
    return [float(values[int(0.025 * len(values))]), float(values[int(0.975 * len(values)) - 1])]


def _plot(out: Path, y: np.ndarray, prob: np.ndarray, metrics: dict[str, Any],
          per_type: dict[str, dict[str, float | int]], folds: list[dict[str, Any]]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    ax = axes[0, 0]
    ax.hist(prob[y == 0], bins=24, alpha=0.65, label="OK", color="#3b82f6")
    ax.hist(prob[y == 1], bins=24, alpha=0.65, label="NG", color="#ef4444")
    ax.axvline(0.5, color="#111827", linestyle="--", linewidth=1)
    ax.set_title("OOF score distribution (threshold 0.5)")
    ax.set_xlabel("p(NG)")
    ax.legend()

    ax = axes[0, 1]
    order = np.argsort(-prob, kind="mergesort")
    yy = y[order]
    tp = np.cumsum(yy == 1)
    fp = np.cumsum(yy == 0)
    tpr = np.r_[0, tp / max(1, int((yy == 1).sum()))]
    fpr = np.r_[0, fp / max(1, int((yy == 0).sum()))]
    ax.plot(fpr, tpr, color="#111827", linewidth=2)
    ax.plot([0, 1], [0, 1], color="#9ca3af", linestyle=":")
    ax.set_title(f"ROC · AUC {metrics['roc_auc']:.4f}")
    ax.set_xlabel("FPR")
    ax.set_ylabel("TPR")

    ax = axes[1, 0]
    cm = metrics["confusion"]
    matrix = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
    ax.imshow(matrix, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=14,
                    color="#111827")
    ax.set_xticks([0, 1], ["OK", "NG"])
    ax.set_yticks([0, 1], ["OK", "NG"])
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title("Confusion matrix · OOF @0.5")

    ax = axes[1, 1]
    names = list(per_type)
    recalls = [per_type[n]["recall"] for n in names]
    ax.barh(names, recalls, color="#f59e0b")
    ax.set_xlim(0, 1.02)
    ax.set_title("NG recall by defect type @0.5")
    for i, value in enumerate(recalls):
        ax.text(min(value + 0.01, 0.96), i, f"{value:.1%}", va="center", fontsize=9)

    fig.suptitle("SolDef_AI target adaptation pilot · layer4 fine-tune · grouped 5-fold OOF",
                 fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "adapt_report.png", dpi=160)
    plt.close(fig)


def run(images: Path, labels: Path, checkpoint: Path, out: Path,
        epochs: int, folds_n: int, seed: int, task: str = "all",
        size: tuple[int, int] = (128, 224),
        calibrate: bool = False, calib_frac: float = 0.2) -> dict[str, Any]:
    rows = _filter_task(_load_rows(images, labels), task)
    y = np.array([1 if row["label"] == "NG" else 0 for row in rows])
    folds = _build_folds(rows, folds_n)
    print(f"[data] {len(rows)} ROI · {len({r['source'] for r in rows})} source 图 · "
          f"{int(y.sum())} NG / {int((y == 0).sum())} OK", flush=True)
    print("[fold] " + " | ".join(f"n={len(f)} ng={int(y[f].sum())}" for f in folds), flush=True)

    rng = np.random.default_rng(seed)
    oof = np.zeros(len(rows), dtype=np.float64)
    oof_raw = np.zeros(len(rows), dtype=np.float64)
    fold_rows: list[dict[str, Any]] = []
    started = time.time()
    for fold, test_idx in enumerate(folds):
        test_idx = np.array(test_idx, dtype=np.int64)
        test_set = set(test_idx.tolist())
        train_idx = np.array([i for i in range(len(rows)) if i not in test_set], dtype=np.int64)
        train_rows = [rows[i] for i in train_idx]
        test_rows = [rows[i] for i in test_idx]

        if calibrate:
            fit_idx, calib_idx = _split_calibration(rows, train_idx, calib_frac, rng)
        else:
            fit_idx, calib_idx = train_idx, np.array([], dtype=np.int64)
        fit_rows = [rows[i] for i in fit_idx]
        calib_rows = [rows[i] for i in calib_idx]

        torch.manual_seed(seed + fold)
        model = _make_model(checkpoint)
        model.train()
        train_loader = DataLoader(_ROIDataset(fit_rows, augment=True, size=size),
                                  batch_size=24, shuffle=True, num_workers=0)
        test_loader = DataLoader(_ROIDataset(test_rows, augment=False, size=size),
                                 batch_size=48, shuffle=False, num_workers=0)
        calib_loader = DataLoader(_ROIDataset(calib_rows, augment=False, size=size),
                                  batch_size=48, shuffle=False, num_workers=0) if calibrate else None
        n = len(fit_idx)
        n_ok = max(1, int((y[fit_idx] == 0).sum()))
        n_ng = max(1, int((y[fit_idx] == 1).sum()))
        loss_fn = nn.CrossEntropyLoss(weight=torch.tensor(
            [n / (2 * n_ok), n / (2 * n_ng)], dtype=torch.float32))
        optimizer = torch.optim.AdamW([
            {"params": model.backbone.layer4.parameters(), "lr": 3e-4},
            {"params": model.head.parameters(), "lr": 1e-3},
        ], weight_decay=1e-3)

        fold_started = time.time()
        for epoch in range(1, epochs + 1):
            model.train()
            total = 0.0
            for x, target in train_loader:
                optimizer.zero_grad()
                loss = loss_fn(model(x), target)
                loss.backward()
                optimizer.step()
                total += float(loss.detach())
            if epoch == epochs:
                print(f"[fold {fold}] epoch {epoch}/{epochs} loss={total / len(train_loader):.4f}",
                      flush=True)

        if calibrate:
            test_logits, test_y = _predict_logits(model, test_loader)
            calib_logits, calib_y = _predict_logits(model, calib_loader)
            temperature = _fit_temperature(calib_logits, calib_y)
            prob = _apply_temperature(test_logits, temperature)
            raw_prob = _apply_temperature(test_logits, 1.0)
            calib_n = int(len(calib_idx))
            calib_ng = int((y[calib_idx] == 1).sum())
        else:
            prob, test_y = _predict(model, test_loader)
            raw_prob = prob
            temperature = 1.0
            calib_n = calib_ng = 0
        oof[test_idx] = prob
        oof_raw[test_idx] = raw_prob
        metrics = _binary_metrics(test_y.tolist(), (prob >= 0.5).astype(int).tolist(),
                                  prob.tolist())
        fold_rows.append({
            "fold": fold,
            "n": int(len(test_idx)),
            "ng": int(test_y.sum()),
            "auc": metrics["roc_auc"],
            "accuracy": metrics["accuracy"],
            "f1_ng": metrics["f1_ng"],
            "specificity_ok": metrics["specificity_ok"],
            "recall_ng": metrics["recall_ng"],
            "temperature": round(float(temperature), 3),
            "calib_n": calib_n,
            "calib_ng": calib_ng,
            "seconds": round(time.time() - fold_started, 1),
        })
        print(f"[fold {fold}] auc={metrics['roc_auc']:.4f} f1={metrics['f1_ng']:.4f} "
              f"spec={metrics['specificity_ok']:.4f} rec={metrics['recall_ng']:.4f} "
              f"T={temperature:.2f} ({time.time() - fold_started:.1f}s)", flush=True)

    main = _binary_metrics(y.tolist(), (oof >= 0.5).astype(int).tolist(), oof.tolist())
    best_threshold, best = 0.5, None
    for t in range(5, 96):
        threshold = t / 100
        candidate = _binary_metrics(y.tolist(), (oof >= threshold).astype(int).tolist(),
                                     oof.tolist())
        if best is None or candidate["f1_ng"] > best["f1_ng"]:
            best_threshold, best = threshold, candidate
    per_type = _per_type_recall(rows, y, (oof >= 0.5).astype(int))
    payload = {
        "dataset": "SolDef_AI",
        "task": task,
        "input_size": list(size),
        "role": "target-domain adaptation pilot, not a production model",
        "source_model": str(checkpoint),
        "source_model_version": "318b4b534ecbbf0f",
        "protocol": {
            "group": "source image",
            "folds": folds_n,
            "epochs": epochs,
            "fine_tune": "layer4 + head; conv1-layer3 frozen",
            "threshold": 0.5,
            "threshold_tuning": "none; best-F1 is diagnostic only",
            "calibration": ("source-group calibration holdout; temperature grid 0.5-5.0"
                            if calibrate else "none"),
            "calib_frac": calib_frac if calibrate else None,
        },
        "n": len(rows),
        "ok": int((y == 0).sum()),
        "ng": int(y.sum()),
        "source_images": len({row["source"] for row in rows}),
        "metrics_at_0_5": main,
        "raw_metrics_at_0_5": _binary_metrics(
            y.tolist(), (oof_raw >= 0.5).astype(int).tolist(), oof_raw.tolist()
        ) if calibrate else main,
        "calibration": {
            "method": "temperature scaling",
            "fit": "held-out source groups inside each training fold",
            "temperatures": [row["temperature"] for row in fold_rows],
            "calib_n": [row["calib_n"] for row in fold_rows],
            "calib_ng": [row["calib_ng"] for row in fold_rows],
        } if calibrate else None,
        "best_f1_diagnostic": {"threshold": best_threshold, **best},
        "auc_bootstrap_95": _bootstrap_auc(y, oof),
        "per_defect_recall_at_0_5": per_type,
        "folds": fold_rows,
        "seconds_total": round(time.time() - started, 1),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    with (out / "oof.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["path", "source", "label", "defect_type", "score", "raw_score", "pred_0_5"])
        for row, score, raw in zip(rows, oof, oof_raw):
            writer.writerow([row["path"], row["source"], row["label"], row["defect_type"],
                             f"{score:.6f}", f"{raw:.6f}", int(score >= 0.5)])
    with (out / "fold_metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fold_rows[0]))
        writer.writeheader()
        writer.writerows(fold_rows)
    _plot(out, y, oof, main, per_type, fold_rows)
    print(json.dumps({k: payload[k] for k in ("n", "metrics_at_0_5", "best_f1_diagnostic",
                                               "auc_bootstrap_95", "per_defect_recall_at_0_5")},
                     ensure_ascii=False, indent=2), flush=True)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="SolDef_AI 目标域适应试点")
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--task", choices=["all", "component_position", "solder_joint"],
                        default="all", help="按 SolDef 子任务过滤；默认混合")
    parser.add_argument("--size", nargs=2, type=int, default=[128, 224],
                        metavar=("HEIGHT", "WIDTH"), help="输入尺寸，默认 128 224")
    parser.add_argument("--calibrate", action="store_true",
                        help="每个训练折内留出 source 分组做温度缩放；默认关闭")
    parser.add_argument("--calib-frac", type=float, default=0.2,
                        help="校准集占训练 source 分组的比例，默认 0.2")
    args = parser.parse_args()
    run(args.images, args.labels, args.model, args.out, args.epochs, args.folds, args.seed,
        args.task, tuple(args.size), args.calibrate, args.calib_frac)


if __name__ == "__main__":
    main()
