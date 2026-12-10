"""炉前 AOI 本地模型的 5 折分层交叉验证（CPU 可跑）。

每个唯一图只做一次测试折；每折从剩余折里再取一折做验证集选阈值。
输出 OOF 预测、逐折指标、均值/标准差与 bootstrap 置信区间。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from .aoi_train import (CLASSES, DEFAULT_MIXED, DEFAULT_NG, ROOT, Sample,
                        _binary_metrics, _class_weights, build_manifest,
                        build_model, build_transforms, evaluate, manifest_stats,
                        resolve_device, AoiDataset)
from .aoi_train import choose_threshold

DEFAULT_OUT = ROOT / "out" / "ai" / "aoi_cv"


def assign_folds(samples: list[Sample], k: int, seed: int) -> dict[str, int]:
    rng = random.Random(seed)
    by_label: dict[str, list[Sample]] = defaultdict(list)
    for s in samples:
        by_label[s.label].append(s)
    folds: dict[str, int] = {}
    for label, rows in by_label.items():
        rng.shuffle(rows)
        for i, s in enumerate(rows):
            folds[s.path] = i % k
    return folds


def run_fold(samples: list[Sample], folds: dict[str, int], fold: int,
             args: argparse.Namespace, device: str) -> dict:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, WeightedRandomSampler

    k = args.folds
    test = [s for s in samples if folds[s.path] == fold]
    val = [s for s in samples if folds[s.path] == (fold + 1) % k]
    train = [s for s in samples if folds[s.path] not in (fold, (fold + 1) % k)]
    if not train or not val or not test:
        raise RuntimeError(f"fold {fold} 划分不完整：{[len(train), len(val), len(test)]}")

    torch.manual_seed(args.seed + fold)
    random.seed(args.seed + fold)
    train_tf, eval_tf = build_transforms(*args.image_size)
    if args.sampler == "balanced":
        counts = Counter(s.label for s in train)
        sample_weights = [1.0 / counts[s.label] for s in train]
        sampler = WeightedRandomSampler(sample_weights, num_samples=len(train), replacement=True)
        train_loader = DataLoader(AoiDataset(train, train_tf), batch_size=args.batch_size,
                                  sampler=sampler, num_workers=args.num_workers)
    else:
        train_loader = DataLoader(AoiDataset(train, train_tf), batch_size=args.batch_size,
                                  shuffle=True, num_workers=args.num_workers)
    val_loader = DataLoader(AoiDataset(val, eval_tf), batch_size=args.batch_size,
                            shuffle=False, num_workers=args.num_workers)
    test_loader = DataLoader(AoiDataset(test, eval_tf), batch_size=args.batch_size,
                             shuffle=False, num_workers=args.num_workers)

    model = build_model(args.arch, args.pretrained).to(device)
    weights = (_class_weights(train)
               if args.class_weight == "balanced" and args.sampler != "balanced" else None)
    criterion = nn.CrossEntropyLoss(
        weight=torch.tensor(weights, device=device) if weights else None,
        label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))

    best = {"f1": -1.0, "epoch": 0, "state": None, "val": None}
    history = []
    start = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss, seen = 0.0, 0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * labels.size(0)
            seen += labels.size(0)
        scheduler.step()
        val_m, _ = evaluate(model, val_loader, device, threshold=0.5)
        history.append({"epoch": epoch, "train_loss": round(total_loss / max(1, seen), 4),
                        "val_f1_ng": val_m["f1_ng"], "val_recall_ng": val_m["recall_ng"],
                        "val_balanced_accuracy": val_m["balanced_accuracy"]})
        if val_m["f1_ng"] > best["f1"] + 1e-6:
            best = {"f1": val_m["f1_ng"], "epoch": epoch,
                    "state": {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
                    "val": val_m}
        if args.patience and epoch - best["epoch"] >= args.patience:
            break

    model.load_state_dict(best["state"])
    val_at_05, val_rows = evaluate(model, val_loader, device, threshold=0.5)
    threshold, val_metrics, _ = choose_threshold(val_rows)
    test_metrics, test_rows = evaluate(model, test_loader, device, threshold=threshold)
    for s, r in zip(test, test_rows):
        r["path"] = s.path
        r["fold"] = fold
        r["threshold"] = threshold
    return {
        "fold": fold,
        "counts": {"train": dict(Counter(s.label for s in train)),
                   "val": dict(Counter(s.label for s in val)),
                   "test": dict(Counter(s.label for s in test))},
        "best_epoch": best["epoch"],
        "threshold": threshold,
        "val_at_0.5": val_at_05,
        "val_at_tuned": val_metrics,
        "test": test_metrics,
        "elapsed_s": round(time.time() - start, 2),
        "history": history,
        "test_rows": test_rows,
    }


def bootstrap_ci(rows: list[dict], n: int = 1000, seed: int = 7) -> dict:
    rng = random.Random(seed)
    labels = [r["label"] for r in rows]
    preds = [r["pred"] for r in rows]
    metrics = {"accuracy": [], "recall_ng": [], "precision_ng": [], "f1_ng": []}
    for _ in range(n):
        idx = [rng.randrange(len(rows)) for _ in range(len(rows))]
        m = _binary_metrics([1 if labels[i] == "NG" else 0 for i in idx],
                            [1 if preds[i] == "NG" else 0 for i in idx])
        for key in metrics:
            metrics[key].append(m[key])

    def interval(values: list[float]) -> list[float]:
        values = sorted(values)
        lo = values[int(0.025 * (len(values) - 1))]
        hi = values[int(0.975 * (len(values) - 1))]
        return [round(lo, 4), round(hi, 4)]

    return {key: interval(vals) for key, vals in metrics.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description="炉前 AOI 5 折分层交叉验证（CPU）")
    ap.add_argument("--mixed-dir", type=Path, default=DEFAULT_MIXED)
    ap.add_argument("--ng-dir", type=Path, default=DEFAULT_NG)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--arch", choices=("mobilenet_v3_small", "resnet18"),
                    default="resnet18")
    ap.add_argument("--image-size", type=lambda s: tuple(int(x) for x in s.lower().split("x")),
                    default=(128, 224))
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--weight-decay", type=float, default=1e-3)
    ap.add_argument("--device", choices=("auto", "cpu", "cuda"), default="cpu")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--num-workers", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sampler", choices=("shuffle", "balanced"), default="balanced")
    ap.add_argument("--class-weight", choices=("balanced", "none"), default="none")
    ap.add_argument("--label-smoothing", type=float, default=0.05)
    ap.add_argument("--pretrained", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    args = ap.parse_args()
    if args.folds < 3:
        ap.error("--folds 至少为 3；每折需要独立的验证折和训练折")

    import torch
    if args.threads:
        torch.set_num_threads(args.threads)
    device = resolve_device(args.device)
    args.out.mkdir(parents=True, exist_ok=True)
    samples = build_manifest(args.mixed_dir, args.ng_dir, args.seed)
    folds = assign_folds(samples, args.folds, args.seed)
    stats = manifest_stats(samples)
    stats.pop("by_split", None)
    stats.pop("matrix", None)
    stats["folds"] = {
        str(fold): dict(Counter(s.label for s in samples if folds[s.path] == fold))
        for fold in range(args.folds)
    }
    with (args.out / "folds.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "label", "fold"])
        for s in sorted(samples, key=lambda x: (folds[x.path], x.label, x.path)):
            w.writerow([s.path, s.label, folds[s.path]])

    print(json.dumps(stats, ensure_ascii=False, indent=2), flush=True)
    start = time.time()
    fold_results, oof_rows = [], []
    for fold in range(args.folds):
        res = run_fold(samples, folds, fold, args, device)
        fold_results.append({k: v for k, v in res.items() if k not in ("test_rows", "history")})
        fold_results[-1]["history"] = res["history"]
        oof_rows.extend(res["test_rows"])
        print(f"[fold {fold}] test={res['test']} threshold={res['threshold']:.2f} "
              f"best_epoch={res['best_epoch']} ({res['elapsed_s']}s)", flush=True)
        (args.out / f"fold_{fold}.json").write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    y_true = [1 if r["label"] == "NG" else 0 for r in oof_rows]
    y_pred = [1 if r["pred"] == "NG" else 0 for r in oof_rows]
    probs = [r["prob_ng"] for r in oof_rows]
    oof_metrics = _binary_metrics(y_true, y_pred, probs)
    fold_keys = ("accuracy", "precision_ng", "recall_ng", "f1_ng", "balanced_accuracy", "roc_auc")
    fold_summary = {}
    for key in fold_keys:
        values = [f["test"][key] for f in fold_results]
        fold_summary[key] = {"mean": round(statistics.fmean(values), 4),
                             "std": round(statistics.pstdev(values), 4),
                             "min": round(min(values), 4), "max": round(max(values), 4)}
    result = {
        "dataset": stats,
        "config": {"folds": args.folds, "arch": args.arch, "pretrained": args.pretrained,
                   "image_size": list(args.image_size), "epochs": args.epochs,
                   "patience": args.patience, "sampler": args.sampler,
                   "class_weight": args.class_weight, "label_smoothing": args.label_smoothing,
                   "seed": args.seed, "device": device, "torch": torch.__version__,
                   "torch_threads": torch.get_num_threads()},
        "fold_results": fold_results,
        "fold_summary": fold_summary,
        "oof": oof_metrics,
        "oof_bootstrap_95ci": bootstrap_ci(oof_rows, n=args.bootstrap, seed=args.seed),
        "elapsed_s": round(time.time() - start, 2),
        "notes": [
            "5 折分层交叉验证：每个唯一图只做一次测试折，测试折之间不重叠。",
            "每折从剩余折中取一折做验证，阈值只在验证折上选，再用于测试折。",
            "OOF 指标汇总 626 张唯一图的预测；仍只有 57 张 NG，置信区间较宽。",
            "只验证本地 CPU 训练链路，不代表产线精度。",
        ],
    }
    (args.out / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    with (args.out / "oof_predictions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "label", "pred", "prob_ng", "fold", "threshold"])
        for r in sorted(oof_rows, key=lambda x: (x["fold"], x["path"])):
            w.writerow([r["path"], r["label"], r["pred"], r["prob_ng"], r["fold"], r["threshold"]])
    print("\n[OOF]", json.dumps(oof_metrics, ensure_ascii=False), flush=True)
    print("[CI]", json.dumps(result["oof_bootstrap_95ci"], ensure_ascii=False), flush=True)
    print(f"[done] {args.out / 'metrics.json'} ({result['elapsed_s']}s)", flush=True)


if __name__ == "__main__":
    main()
