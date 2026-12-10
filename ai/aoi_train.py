"""炉前 AOI 二分类：标签修复、分层划分、CPU/GPU 训练与指标导出。

背景：数据集根目录下的 ``炉前AOI_OK`` 与 ``炉前AOI_NG`` 是同一批混合图
（本地 662 张逐张同哈希），不能直接按目录名训练。真正的 NG 清单在
``炉前NG图片/炉前NG``。本脚本以 NG 图片的 SHA-256 为准重建标签：

- 与 NG 图同哈希的混合图 -> NG
- 其余混合图 -> OK
- 按哈希去重，避免同一张图跨 train/val/test 泄漏

输出：manifest.csv、metrics.json、model.pt、model.onnx、training_history.json。
默认只使用 CPU；有 CUDA 时可用 ``--device cuda``。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
AOI_DIR = ROOT / "data" / "modelscope" / "aoi"
DEFAULT_MIXED = AOI_DIR / "炉前AOI_OK"
DEFAULT_NG = ROOT / "data" / "modelscope" / "aoi_ng"
DEFAULT_OUT = ROOT / "out" / "ai" / "aoi_train"

CLASSES = ("OK", "NG")
CLASS_TO_IDX = {name: i for i, name in enumerate(CLASSES)}


@dataclass
class Sample:
    path: str
    label: str
    split: str = ""
    sha256: str = ""
    width: int = 0
    height: int = 0
    duplicates: int = 0


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _image_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size


def collect_ng_hashes(ng_dir: Path) -> tuple[set[str], dict[str, Path]]:
    if not ng_dir.exists():
        raise FileNotFoundError(
            f"缺少真实 NG 清单目录：{ng_dir}。先运行：\n"
            "python -c \"from modelscope.hub.snapshot_download import dataset_snapshot_download as d;"
            "d('mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset',"
            "allow_patterns=['炉前NG图片/**'],local_dir='data/modelscope/aoi_ng')\""
        )
    hashes: set[str] = set()
    by_hash: dict[str, Path] = {}
    for p in sorted(ng_dir.rglob("*.jpg")):
        h = sha256_file(p)
        hashes.add(h)
        by_hash.setdefault(h, p)
    if not hashes:
        raise RuntimeError(f"NG 目录里没有 jpg：{ng_dir}")
    return hashes, by_hash


def build_manifest(mixed_dir: Path, ng_dir: Path, seed: int) -> list[Sample]:
    ng_hashes, ng_examples = collect_ng_hashes(ng_dir)

    groups: dict[str, list[Path]] = defaultdict(list)
    for p in sorted(mixed_dir.rglob("*.jpg")):
        groups[sha256_file(p)].append(p)
    if not groups:
        raise RuntimeError(f"混合图目录里没有 jpg：{mixed_dir}")

    found_ng = set(groups) & ng_hashes
    missing_ng = ng_hashes - set(groups)
    if missing_ng:
        print(f"[warn] {len(missing_ng)} 张 NG 不在混合集中，将忽略；示例："
              f"{[p.name for p in list(ng_examples.values())[:3]]}")

    samples: list[Sample] = []
    for h, paths in groups.items():
        # 优先保留没有“复制”后缀、文件名更短的那一张
        best = sorted(paths, key=lambda p: ("复制" in p.name, len(p.name), p.name))[0]
        label = "NG" if h in found_ng else "OK"
        width, height = _image_size(best)
        samples.append(Sample(
            path=str(best.relative_to(ROOT)),
            label=label,
            sha256=h,
            width=width,
            height=height,
            duplicates=len(paths) - 1,
        ))

    _stratified_split(samples, seed=seed, fractions=(0.70, 0.15, 0.15))
    samples.sort(key=lambda s: (s.split, s.label, s.path))
    return samples


def _stratified_split(samples: list[Sample], seed: int,
                      fractions: tuple[float, float, float]) -> None:
    rng = random.Random(seed)
    by_label: dict[str, list[Sample]] = defaultdict(list)
    for s in samples:
        by_label[s.label].append(s)
    for label, rows in by_label.items():
        rng.shuffle(rows)
        n = len(rows)
        n_train = max(1, int(round(n * fractions[0])))
        n_val = max(1, int(round(n * fractions[1]))) if n >= 3 else 0
        n_test = n - n_train - n_val
        if n_test < 1:
            n_test = 1
            n_train = max(1, n - n_val - n_test)
        for i, s in enumerate(rows):
            s.split = "train" if i < n_train else "val" if i < n_train + n_val else "test"


def write_manifest(samples: list[Sample], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "label", "split", "sha256", "width", "height", "duplicates"])
        for s in samples:
            w.writerow([s.path, s.label, s.split, s.sha256[:16], s.width, s.height, s.duplicates])


def read_manifest(path: Path) -> list[Sample]:
    with path.open(newline="", encoding="utf-8") as f:
        return [Sample(path=r["path"], label=r["label"], split=r["split"],
                       sha256=r["sha256"], width=int(r["width"] or 0),
                       height=int(r["height"] or 0), duplicates=int(r["duplicates"] or 0))
                for r in csv.DictReader(f)]


def manifest_stats(samples: list[Sample]) -> dict:
    total = Counter((s.split, s.label) for s in samples)
    return {
        "total_unique": len(samples),
        "by_label": dict(Counter(s.label for s in samples)),
        "by_split": {split: dict(Counter(s.label for s in samples if s.split == split))
                     for split in ("train", "val", "test")},
        "matrix": {f"{split}/{label}": total[(split, label)]
                   for split in ("train", "val", "test") for label in CLASSES},
        "duplicates_removed": sum(s.duplicates for s in samples),
        "image_size_range": {
            "min_w": min(s.width for s in samples), "max_w": max(s.width for s in samples),
            "min_h": min(s.height for s in samples), "max_h": max(s.height for s in samples),
        },
    }


class AoiDataset:
    def __init__(self, samples: list[Sample], transform):
        self.samples = samples
        self.transform = transform

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        import torch
        s = self.samples[index]
        with Image.open(ROOT / s.path) as im:
            image = im.convert("RGB")
        return self.transform(image), torch.tensor(CLASS_TO_IDX[s.label], dtype=torch.long)


def build_transforms(height: int, width: int):
    from torchvision import transforms
    normalize = transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                     std=[0.229, 0.224, 0.225])
    train_tf = transforms.Compose([
        transforms.Resize((height, width)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomAffine(degrees=4, translate=(0.03, 0.03), scale=(0.95, 1.05)),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.08),
        transforms.ToTensor(),
        normalize,
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((height, width)),
        transforms.ToTensor(),
        normalize,
    ])
    return train_tf, eval_tf


def build_model(arch: str, pretrained: bool):
    from torch import nn
    from torchvision import models
    if arch == "mobilenet_v3_small":
        weights = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        model = models.mobilenet_v3_small(weights=weights)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(CLASSES))
    elif arch == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT if pretrained else None
        model = models.resnet18(weights=weights)
        model.fc = nn.Linear(model.fc.in_features, len(CLASSES))
    else:
        raise ValueError(f"不支持的模型：{arch}")
    return model


def resolve_device(name: str) -> str:
    import torch
    if name == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    if name == "cuda" and not torch.cuda.is_available():
        print("[warn] 没有可用 CUDA，回退 CPU")
        return "cpu"
    return name


def _binary_metrics(y_true: list[int], y_pred: list[int],
                    probs: list[float] | None = None) -> dict:
    tp = sum(t == 1 and p == 1 for t, p in zip(y_true, y_pred))
    tn = sum(t == 0 and p == 0 for t, p in zip(y_true, y_pred))
    fp = sum(t == 0 and p == 1 for t, p in zip(y_true, y_pred))
    fn = sum(t == 1 and p == 0 for t, p in zip(y_true, y_pred))
    n = max(1, len(y_true))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accuracy = (tp + tn) / n
    out = {
        "n": len(y_true),
        "accuracy": round(accuracy, 4),
        "precision_ng": round(precision, 4),
        "recall_ng": round(recall, 4),
        "specificity_ok": round(specificity, 4),
        "f1_ng": round(f1, 4),
        "balanced_accuracy": round((recall + specificity) / 2, 4),
        "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
    }
    if probs is not None:
        # 小样本直接算成对 AUC，避免引入 sklearn
        pos = [p for t, p in zip(y_true, probs) if t == 1]
        neg = [p for t, p in zip(y_true, probs) if t == 0]
        if pos and neg:
            wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
            out["roc_auc"] = round(wins / (len(pos) * len(neg)), 4)
    return out


def evaluate(model, loader, device: str, threshold: float = 0.5) -> tuple[dict, list[dict]]:
    import torch
    model.eval()
    y_true, y_pred, probs, rows = [], [], [], []
    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device)
            logits = model(images)
            prob = torch.softmax(logits, dim=1)[:, 1]
            pred = (prob >= threshold).long().cpu()
            y_true.extend(labels.tolist())
            y_pred.extend(pred.tolist())
            probs.extend(prob.cpu().tolist())
            for t, p, q in zip(labels.tolist(), pred.tolist(), prob.cpu().tolist()):
                rows.append({"label": CLASSES[t], "pred": CLASSES[p], "prob_ng": round(q, 6)})
    return _binary_metrics(y_true, y_pred, probs), rows


def choose_threshold(rows: list[dict]) -> tuple[float, dict, list[dict]]:
    """在验证集上选 F1(NG) 平台内最低阈值，偏向召回，减少漏检。"""
    sweep = []
    for i in range(5, 96):
        t = i / 100
        metrics = _binary_metrics(
            [1 if r["label"] == "NG" else 0 for r in rows],
            [1 if r["prob_ng"] >= t else 0 for r in rows],
            [r["prob_ng"] for r in rows],
        )
        sweep.append({"threshold": t, "f1_ng": metrics["f1_ng"],
                      "precision_ng": metrics["precision_ng"],
                      "recall_ng": metrics["recall_ng"]})
    best_f1 = max(s["f1_ng"] for s in sweep)
    plateau = [s for s in sweep if s["f1_ng"] >= best_f1 - 1e-9]
    chosen = min(plateau, key=lambda s: (s["threshold"], -s["recall_ng"]))
    t = chosen["threshold"]
    metrics = _binary_metrics(
        [1 if r["label"] == "NG" else 0 for r in rows],
        [1 if r["prob_ng"] >= t else 0 for r in rows],
        [r["prob_ng"] for r in rows],
    )
    return t, metrics, sweep


def _class_weights(samples: list[Sample]) -> list[float]:
    counts = Counter(s.label for s in samples)
    total = len(samples)
    return [round(total / (len(CLASSES) * max(1, counts[c])), 4) for c in CLASSES]


def train(args: argparse.Namespace, samples: list[Sample]) -> dict:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, WeightedRandomSampler

    torch.manual_seed(args.seed)
    random.seed(args.seed)
    if args.threads:
        torch.set_num_threads(args.threads)
    device = resolve_device(args.device)
    height, width = args.image_size
    train_tf, eval_tf = build_transforms(height, width)
    splits = {name: [s for s in samples if s.split == name] for name in ("train", "val", "test")}
    if not splits["train"] or not splits["val"] or not splits["test"]:
        raise RuntimeError(f"划分不完整：{[len(v) for v in splits.values()]}")
    if args.limit and len(splits["train"]) > args.limit:
        # 保持类别比例地截断训练集，便于 CPU 冒烟
        rng = random.Random(args.seed)
        keep = []
        for label in CLASSES:
            pool = [s for s in splits["train"] if s.label == label]
            rng.shuffle(pool)
            n = max(1, round(args.limit * len(pool) / len(splits["train"])))
            keep += pool[:n]
        splits["train"] = keep

    train_ds = AoiDataset(splits["train"], train_tf)
    val_ds = AoiDataset(splits["val"], eval_tf)
    test_ds = AoiDataset(splits["test"], eval_tf)
    if args.sampler == "balanced":
        counts = Counter(s.label for s in splits["train"])
        sample_weights = [1.0 / counts[s.label] for s in splits["train"]]
        sampler = WeightedRandomSampler(sample_weights, num_samples=len(splits["train"]),
                                        replacement=True)
        train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=sampler,
                                  num_workers=args.num_workers)
    else:
        train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                                  num_workers=args.num_workers)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=args.num_workers)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False,
                             num_workers=args.num_workers)

    model = build_model(args.arch, args.pretrained).to(device)
    weights = (_class_weights(splits["train"])
               if args.class_weight == "balanced" and args.sampler != "balanced" else None)
    criterion = nn.CrossEntropyLoss(
        weight=torch.tensor(weights, device=device) if weights else None,
        label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))

    args.out.mkdir(parents=True, exist_ok=True)
    history = []
    best = {"f1_ng": -1.0, "epoch": 0, "state": None, "metrics": None}
    start = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss, correct, seen = 0.0, 0, 0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * labels.size(0)
            correct += (logits.argmax(dim=1) == labels).sum().item()
            seen += labels.size(0)
        scheduler.step()
        val_metrics, _ = evaluate(model, val_loader, device)
        row = {
            "epoch": epoch,
            "train_loss": round(total_loss / max(1, seen), 4),
            "train_acc": round(correct / max(1, seen), 4),
            "val": val_metrics,
            "lr": round(optimizer.param_groups[0]["lr"], 8),
            "elapsed_s": round(time.time() - start, 2),
        }
        history.append(row)
        print(f"[{epoch:02d}/{args.epochs}] loss={row['train_loss']:.4f} "
              f"train_acc={row['train_acc']:.3f} val_f1_ng={val_metrics['f1_ng']:.3f} "
              f"val_recall_ng={val_metrics['recall_ng']:.3f} "
              f"val_bal_acc={val_metrics['balanced_accuracy']:.3f} "
              f"({row['elapsed_s']}s)", flush=True)
        if val_metrics["f1_ng"] > best["f1_ng"] + 1e-6:
            best = {"f1_ng": val_metrics["f1_ng"], "epoch": epoch,
                    "state": {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
                    "metrics": val_metrics}
            torch.save({
                "state_dict": best["state"], "arch": args.arch,
                "classes": CLASSES, "image_size": [height, width],
                "pretrained": args.pretrained, "epoch": epoch,
                "val": val_metrics,
            }, args.out / "model.pt")
        (args.out / "training_history.json").write_text(
            json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.patience and epoch - best["epoch"] >= args.patience:
            print(f"[early-stop] best epoch={best['epoch']}，连续 {args.patience} 轮未提升", flush=True)
            break

    if best["state"] is None:
        raise RuntimeError("训练没有产生有效模型")
    model.load_state_dict(best["state"])
    val_metrics, val_rows = evaluate(model, val_loader, device, threshold=0.5)
    default_test_metrics, default_test_rows = evaluate(model, test_loader, device, threshold=0.5)
    threshold, val_tuned, threshold_sweep = choose_threshold(val_rows)
    test_metrics, test_rows = evaluate(model, test_loader, device, threshold=threshold)
    print(f"[threshold] 验证集最优 F1(NG) 阈值={threshold:.2f}，"
          f"val_f1={val_tuned.get('f1_ng', 0):.3f}；测试集同步使用该阈值", flush=True)


    if args.onnx:
        try:
            model.eval()
            dummy = torch.randn(1, 3, height, width, device=device)
            torch.onnx.export(
                model, dummy, str(args.out / "model.onnx"),
                input_names=["input"], output_names=["logits"],
                dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
                opset_version=17, dynamo=False,
            )
            print(f"[onnx] -> {args.out / 'model.onnx'}", flush=True)
        except Exception as exc:  # ONNX 是附加产物，不阻塞训练
            print(f"[warn] ONNX 导出失败：{type(exc).__name__}: {exc}", flush=True)

    result = {
        "dataset": manifest_stats(samples),
        "train_config": {
            "arch": args.arch, "pretrained": args.pretrained,
            "image_size": [height, width], "batch_size": args.batch_size,
            "epochs_requested": args.epochs, "sampler": args.sampler,
            "class_weight": args.class_weight, "label_smoothing": args.label_smoothing,
            "lr": args.lr, "weight_decay": args.weight_decay, "seed": args.seed,
            "device": device, "torch": torch.__version__,
            "torch_threads": torch.get_num_threads(),
            "train_samples_used": len(splits["train"]),
        },
        "best_epoch": best["epoch"],
        "best_val_at_0.5": val_metrics,
        "val_at_tuned": val_tuned,
        "threshold_tuned_on_val": threshold,
        "test": test_metrics,
        "test_at_0.5": default_test_metrics,
        "elapsed_s": round(time.time() - start, 2),
        "artifacts": {
            "checkpoint": str(args.out / "model.pt"),
            "onnx": str(args.out / "model.onnx") if args.onnx and (args.out / "model.onnx").exists() else None,
            "history": str(args.out / "training_history.json"),
            "manifest": str(args.out / "manifest.csv"),
            "threshold_sweep": str(args.out / "threshold_sweep_val.json"),
        },
        "notes": [
            "本地子集去重后 626 张（569 OK / 57 NG），不是完整 52 万张炉前 AOI；指标只用于验证训练链路，不代表工业精度。",
            "标签按真实 NG 图片哈希重建，并已按 SHA-256 去重，避免同图跨集泄漏。",
            "测试集在训练与选型中未使用；模型选择只看验证集 F1(NG)，分类阈值也只在验证集上选，再原样用于测试集。",
            "验证集只有 9 张 NG、测试集只有 8 张 NG，单次指标波动大；单次留出只作链路示例，不能当成产线精度。",
            f"CPU 训练使用 {args.arch} + ImageNet 预训练；GPU 上可用同一命令加 --device cuda 提速。",
        ],
    }
    (args.out / "metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    (args.out / "threshold_sweep_val.json").write_text(
        json.dumps(threshold_sweep, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "predictions_test.json").write_text(
        json.dumps(test_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "predictions_test_at_0.5.json").write_text(
        json.dumps(default_test_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out / "predictions_val.json").write_text(
        json.dumps(val_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return result



def parse_size(value: str) -> tuple[int, int]:
    if "x" in value.lower():
        h, w = value.lower().split("x", 1)
        return int(h), int(w)
    n = int(value)
    return n, n


def main() -> None:
    ap = argparse.ArgumentParser(description="炉前 AOI OK/NG 二分类训练（默认 CPU）")
    ap.add_argument("--mixed-dir", type=Path, default=DEFAULT_MIXED)
    ap.add_argument("--ng-dir", type=Path, default=DEFAULT_NG)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--arch", choices=("mobilenet_v3_small", "resnet18"),
                    default="resnet18")
    ap.add_argument("--image-size", type=parse_size, default=(128, 224),
                    help="高x宽，默认 128x224，贴近原图 105x59 的宽高比")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--weight-decay", type=float, default=1e-3)
    ap.add_argument("--device", choices=("auto", "cpu", "cuda"), default="cpu")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--num-workers", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--limit", type=int, default=0, help="只取部分训练集做 CPU 冒烟")
    ap.add_argument("--patience", type=int, default=4)
    ap.add_argument("--sampler", choices=("shuffle", "balanced"), default="balanced")
    ap.add_argument("--class-weight", choices=("balanced", "none"), default="none")
    ap.add_argument("--label-smoothing", type=float, default=0.05)
    ap.add_argument("--pretrained", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--onnx", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--manifest-only", action="store_true", help="只重建清单，不训练")
    ap.add_argument("--manifest", type=Path, default=None)
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    samples = build_manifest(args.mixed_dir, args.ng_dir, args.seed)
    manifest_path = args.manifest or (args.out / "manifest.csv")
    write_manifest(samples, manifest_path)
    stats = manifest_stats(samples)
    print(json.dumps(stats, ensure_ascii=False, indent=2), flush=True)
    print(f"[manifest] {len(samples)} 张（去重 {stats['duplicates_removed']} 张）-> {manifest_path}",
          flush=True)
    if args.manifest_only:
        return
    result = train(args, samples)
    print("\n[test]", json.dumps(result["test"], ensure_ascii=False), flush=True)
    print(f"[done] {args.out / 'metrics.json'}", flush=True)


if __name__ == "__main__":
    main()
