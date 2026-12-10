"""公开 SMT 焊点数据专用二分类模型。

定位：不碰原 SMT 炉前模型，单独用公开焊点数据训练一个“近距离焊点”专用头。
- 骨干：ImageNet ResNet18，冻结，只训练线性头；CPU 可跑。
- 验证：按 dHash/精确哈希聚类分组，做 5 折分组交叉验证，避免近重复图泄漏。
- 输出：OOF 指标、ONNX 模型、策略 JSON、报告 PNG/HTML。

这不是产线模型。SJD 同数据集交叉验证的高分不能当现场精度；SolDef_AI 671 ROI
外部零样本 AUC 0.5263，已证明它不能跨公开采集域复用。
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
import torchvision.models as models
from torchvision import transforms

from ai.aoi_train import _binary_metrics

ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
SCHEMA = "plc-scara/aoi-public-model/1.0"


def _sha256(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm_label(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().upper()
    if v in {"OK", "PASS", "GOOD", "0"}:
        return "OK"
    if v in {"NG", "REJECT", "BAD", "1"}:
        return "NG"
    return None


def _load_rows(images: Path, labels: Path) -> list[dict[str, Any]]:
    if not images.exists():
        raise SystemExit(f"图片目录不存在：{images}")
    with labels.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields = set(reader.fieldnames or [])
        if not {"path", "label"} <= fields:
            raise SystemExit("labels.csv 需要 path,label 两列")
        items = {}
        for row in reader:
            raw = (row.get("path") or "").strip()
            label = _norm_label(row.get("label"))
            if not raw or label is None:
                continue
            p = Path(raw)
            if p.is_absolute():
                try:
                    rel = str(p.resolve().relative_to(images.resolve())).replace("\\", "/")
                except ValueError:
                    rel = raw.replace("\\", "/")
            else:
                rel = raw.replace("\\", "/").lstrip("./")
            items[rel] = {
                "path": rel,
                "label": label,
                "defect_type": (row.get("defect_type") or "").strip(),
                "lot": (row.get("lot") or "").strip(),
                "shift": (row.get("shift") or "").strip(),
                "product": (row.get("product") or "").strip(),
            }
    rows = []
    for p in sorted(images.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        rel = str(p.relative_to(images)).replace("\\", "/")
        if rel in items:
            rows.append({**items[rel], "abs": p})
    missing = len(items) - len(rows)
    if missing:
        print(f"[warn] {missing} 条标签没有对应图片，已忽略", flush=True)
    if not rows:
        raise SystemExit("没有找到可用图片")
    return rows


class _ImageDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]]):
        self.rows = rows
        self.tf = transforms.Compose([
            transforms.Resize((128, 224)),
            transforms.ToTensor(),
            transforms.Normalize(MEAN.tolist(), STD.tolist()),
        ])

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int):
        row = self.rows[i]
        with Image.open(row["abs"]) as im:
            x = self.tf(im.convert("RGB"))
        return x, (1 if row["label"] == "NG" else 0)


def _extract_features(rows: list[dict[str, Any]], cache: Path,
                      rebuild: bool = False) -> np.ndarray:
    if cache.exists() and not rebuild:
        data = np.load(cache, allow_pickle=False)
        paths = np.array([r["path"] for r in rows])
        labels = np.array([1 if r["label"] == "NG" else 0 for r in rows])
        if (len(data["X"]) == len(rows) and len(data["y"]) == len(rows)
                and "paths" in data.files
                and np.array_equal(data["paths"], paths)
                and np.array_equal(data["y"], labels)):
            print(f"[features] 复用 {cache}", flush=True)
            return data["X"].astype(np.float32)
        print("[features] 缓存与当前标签/路径不一致，重建", flush=True)
    print("[features] 提取 ImageNet ResNet18 特征（冻结骨干）", flush=True)
    backbone = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    backbone.fc = nn.Identity()
    backbone.eval()
    loader = DataLoader(_ImageDataset(rows), batch_size=64, shuffle=False, num_workers=0)
    feats, labels = [], []
    started = time.time()
    with torch.no_grad():
        for i, (x, y) in enumerate(loader, 1):
            feats.append(backbone(x).numpy())
            labels.append(y.numpy())
            if i % 10 == 0:
                print(f"[features] batch {i}/{len(loader)}", flush=True)
    X = np.concatenate(feats).astype(np.float32)
    y = np.concatenate(labels).astype(np.int64)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, X=X, y=y, paths=np.array([r["path"] for r in rows]))
    print(f"[features] {X.shape}，{time.time() - started:.1f}s", flush=True)
    return X


def _dhash(path: Path) -> int:
    with Image.open(path) as im:
        arr = np.asarray(im.convert("L").resize((9, 8), Image.Resampling.LANCZOS),
                         dtype=np.int16)
    bits = (arr[:, 1:] > arr[:, :-1]).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def _build_groups(rows: list[dict[str, Any]]) -> tuple[list[int], list[int]]:
    """按精确哈希 + dHash 近重复聚类；返回 cluster_id 和 cluster_size。"""
    n = len(rows)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    sha_to_i: dict[str, int] = {}
    hashes = np.zeros(n, dtype=np.uint64)
    for i, row in enumerate(rows):
        digest = _sha256(row["abs"])
        if digest in sha_to_i:
            union(i, sha_to_i[digest])
        else:
            sha_to_i[digest] = i
        hashes[i] = np.uint64(_dhash(row["abs"]))

    # dHash Hamming <= 4/64 视为近重复；3k 量级直接分块算。
    lut = np.array([bin(k).count("1") for k in range(65536)], dtype=np.uint8)
    for start in range(0, n, 256):
        block = hashes[start:start + 256, None] ^ hashes[None, :]
        dist = np.zeros(block.shape, dtype=np.uint8)
        for shift in (0, 16, 32, 48):
            dist += lut[((block >> np.uint64(shift)) & np.uint64(0xFFFF)).astype(np.uint32)]
        for i_local, j in zip(*np.where(dist <= 4)):
            i = start + int(i_local)
            if i < int(j):
                union(i, int(j))

    ids = [find(i) for i in range(n)]
    remap = {old: new for new, old in enumerate(sorted(set(ids)))}
    cluster_id = [remap[x] for x in ids]
    sizes = Counter(cluster_id)
    return cluster_id, [sizes[x] for x in cluster_id]


def _assign_folds(rows: list[dict[str, Any]], cluster_id: list[int],
                  folds: int, seed: int) -> list[list[int]]:
    groups: dict[int, list[int]] = defaultdict(list)
    for i, cid in enumerate(cluster_id):
        groups[cid].append(i)
    rng = np.random.default_rng(seed)
    order = sorted(groups, key=lambda g: (-len(groups[g]), -sum(1 for i in groups[g] if rows[i]["label"] == "NG")))
    rng.shuffle(order)  # 同尺寸组打散，避免固定偏置
    order.sort(key=lambda g: -len(groups[g]))
    buckets: list[list[int]] = [[] for _ in range(folds)]
    bucket_ng = [0] * folds
    for g in order:
        j = min(range(folds), key=lambda k: (len(buckets[k]), bucket_ng[k]))
        buckets[j].extend(groups[g])
        bucket_ng[j] += sum(1 for i in groups[g] if rows[i]["label"] == "NG")
    for k, bucket in enumerate(buckets):
        labels = {rows[i]["label"] for i in bucket}
        if labels != {"OK", "NG"}:
            raise RuntimeError(f"第 {k} 折只有一个类别：{labels}")
    return [np.array(sorted(b), dtype=np.int64) for b in buckets]


def _group_train_val(rest: np.ndarray, rows: list[dict[str, Any]],
                     cluster_id: list[int]) -> tuple[np.ndarray, np.ndarray]:
    groups: dict[int, list[int]] = defaultdict(list)
    for i in rest.tolist():
        groups[cluster_id[i]].append(i)
    order = sorted(groups, key=lambda g: -len(groups[g]))
    val: list[int] = []
    train: list[int] = []
    for j, g in enumerate(order):
        (val if j % 7 == 0 else train).extend(groups[g])
    if len({rows[i]["label"] for i in val}) < 2:
        # 从训练组里搬一个少数类组到验证集
        need = "NG" if all(rows[i]["label"] == "OK" for i in val) else "OK"
        for g in order:
            if any(rows[i]["label"] == need for i in groups[g]):
                val.extend(groups[g])
                train = [i for i in train if i not in set(groups[g])]
                break
    return np.array(sorted(train), dtype=np.int64), np.array(sorted(val), dtype=np.int64)


def _standardize(X: np.ndarray, train_idx: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = X[train_idx].mean(axis=0)
    sd = X[train_idx].std(axis=0) + 1e-6
    return (X - mu) / sd, mu, sd


def _train_head(X: np.ndarray, y: np.ndarray, train_idx: np.ndarray, epochs: int,
                seed: int) -> tuple[nn.Linear, np.ndarray, np.ndarray]:
    torch.manual_seed(seed)
    Xn, mu, sd = _standardize(X, train_idx)
    xt = torch.tensor(Xn, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.long)
    clf = nn.Linear(X.shape[1], 2)
    opt = torch.optim.AdamW(clf.parameters(), lr=1e-2, weight_decay=1e-3)
    n = len(train_idx)
    n_ok = max(1, int((y[train_idx] == 0).sum()))
    n_ng = max(1, int((y[train_idx] == 1).sum()))
    weights = torch.tensor([n / (2 * n_ok), n / (2 * n_ng)], dtype=torch.float32)
    loss_fn = nn.CrossEntropyLoss(weight=weights)
    for _ in range(epochs):
        clf.train()
        opt.zero_grad()
        loss = loss_fn(clf(xt[train_idx]), yt[train_idx])
        loss.backward()
        opt.step()
    clf.eval()
    return clf, mu, sd


def _predict(clf: nn.Linear, X: np.ndarray, mu: np.ndarray, sd: np.ndarray) -> np.ndarray:
    clf.eval()
    with torch.no_grad():
        logits = clf(torch.tensor((X - mu) / sd, dtype=torch.float32))
        prob = torch.softmax(logits, dim=1)[:, 1].numpy()
    return prob.astype(np.float64)


def _best_threshold(y: np.ndarray, prob: np.ndarray) -> tuple[float, dict[str, Any]]:
    best_f1 = -1.0
    rows = []
    for i in range(5, 96):
        t = i / 100
        m = _binary_metrics(y.tolist(), (prob >= t).astype(int).tolist(), prob.tolist())
        rows.append((t, m))
        best_f1 = max(best_f1, m["f1_ng"])
    plateau = [x for x in rows if x[1]["f1_ng"] >= best_f1 - 1e-9]
    return min(plateau, key=lambda x: x[0])


class PublicSolderModel(nn.Module):
    def __init__(self, backbone: nn.Module, head: nn.Linear,
                 mean: np.ndarray, sd: np.ndarray):
        super().__init__()
        self.backbone = backbone
        self.head = head
        self.register_buffer("feat_mean", torch.tensor(mean, dtype=torch.float32))
        self.register_buffer("feat_std", torch.tensor(sd, dtype=torch.float32))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feat = self.backbone(x)
        feat = (feat - self.feat_mean) / self.feat_std
        return self.head(feat)


def _roc_points(y: np.ndarray, prob: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    order = np.argsort(-prob, kind="mergesort")
    yy = y[order]
    tp = np.cumsum(yy == 1)
    fp = np.cumsum(yy == 0)
    pos = max(1, int((yy == 1).sum()))
    neg = max(1, int((yy == 0).sum()))
    tpr = np.r_[0, tp / pos]
    fpr = np.r_[0, fp / neg]
    keep = np.r_[True, np.diff(fpr) > 0]
    tpr, fpr = tpr[keep], fpr[keep]
    auc = float(np.trapezoid(tpr, fpr))
    return fpr, tpr, auc


def _plot(rows: list[dict[str, Any]], y: np.ndarray, prob: np.ndarray,
          threshold: float, out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 8), dpi=150)
    for i, row in enumerate(rows):
        row["_pred"] = "REJECT" if prob[i] >= threshold else "PASS"
    ax = axes[0, 0]
    for label, color in (("OK", "#2e7d32"), ("NG", "#c62828")):
        vals = prob[np.array([r["label"] == label for r in rows])]
        ax.hist(vals, bins=np.linspace(0, 1, 21), alpha=0.55, label=label, color=color)
    ax.axvline(threshold, color="#1f2933", ls="--", lw=1)
    ax.set_title("score_ng distribution")
    ax.set_xlabel("score_ng")
    ax.set_ylabel("images")
    ax.legend()

    ax = axes[0, 1]
    fpr, tpr, auc = _roc_points(y, prob)
    auc_metric = _binary_metrics(
        y.tolist(), (prob >= threshold).astype(int).tolist(), prob.tolist()).get("roc_auc", auc)
    ax.plot(fpr, tpr, color="#1565c0", lw=2, label=f"AUC={auc_metric:.4f}")
    ax.plot([0, 1], [0, 1], "--", color="#9aa5b1", lw=1)
    ax.set_title("ROC (grouped 5-fold OOF)")
    ax.set_xlabel("false positive rate")
    ax.set_ylabel("true positive rate")
    ax.legend(loc="lower right")

    ax = axes[1, 0]
    pred = (prob >= threshold).astype(int)
    tp = int(((y == 1) & (pred == 1)).sum())
    tn = int(((y == 0) & (pred == 0)).sum())
    fp = int(((y == 0) & (pred == 1)).sum())
    fn = int(((y == 1) & (pred == 0)).sum())
    mat = np.array([[tn, fp], [fn, tp]])
    im = ax.imshow(mat, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(mat[i, j]), ha="center", va="center",
                    color="white" if mat[i, j] > max(1, mat.max()) / 2 else "#1f2933")
    ax.set_xticks([0, 1], ["pred OK", "pred NG"])
    ax.set_yticks([0, 1], ["true OK", "true NG"])
    ax.set_title(f"confusion matrix @ {threshold:.2f}")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    ax = axes[1, 1]
    names = []
    rates = []
    for name in sorted({r["defect_type"] or "(未标注)" for r in rows}):
        vals = [r for r in rows if (r["defect_type"] or "(未标注)") == name]
        if not vals:
            continue
        if all(r["label"] == "OK" for r in vals):
            rate = sum(1 for r in vals if r["_pred"] == "PASS") / len(vals)
        else:
            rate = sum(1 for r in vals if r["_pred"] == "REJECT") / len(vals)
        names.append(name)
        rates.append(rate)
    ax.barh(names, rates, color="#1565c0", alpha=0.8)
    for i, v in enumerate(rates):
        ax.text(v + 0.01, i, f"{v * 100:.2f}%", va="center", fontsize=8)
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("pass rate (OK) / recall (NG)")
    ax.set_title("per-defect-type decision rate")

    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)


def _html(payload: dict[str, Any], png: Path) -> str:
    b64 = base64.b64encode(png.read_bytes()).decode("ascii") if png.exists() else ""
    m = payload["metrics_cross_fitted"]
    cards = [
        ("n", payload["n"]),
        ("OK", payload["n_ok"]),
        ("NG", payload["n_ng"]),
        ("groups", payload["n_groups"]),
        ("accuracy", f"{m['accuracy'] * 100:.2f}%"),
        ("recall NG", f"{m['recall_ng'] * 100:.2f}%"),
        ("specificity", f"{m['specificity_ok'] * 100:.2f}%"),
        ("F1 NG", f"{m['f1_ng']:.4f}"),
    ]
    card_html = "".join(
        f"<div class='card'><b>{v}</b><span>{k}</span></div>" for k, v in cards)
    fold_rows = "".join(
        "<tr><td>{fold}</td><td>{n}</td><td>{ng}</td><td>{threshold:.2f}</td>"
        "<td>{accuracy:.4f}</td><td>{recall_ng:.4f}</td><td>{specificity_ok:.4f}</td>"
        "<td>{f1_ng:.4f}</td></tr>".format(**f) for f in payload["folds"])
    type_rows = "".join(
        f"<tr><td>{name}</td><td>{v['n']}</td><td>{v['ng']}</td>"
        f"<td>{v['mean_score']:.4f}</td>"
        f"<td>{'—' if v['recall_ng'] is None else f'{v["recall_ng"]:.4f}'}</td></tr>"
        for name, v in payload["by_defect_type"].items())
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>公开 SMT 焊点专用模型</title>
<style>
body{{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans CJK SC",sans-serif;color:#1f2933;max-width:1180px;margin:28px auto;padding:0 18px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:24px 0 8px}}
.muted{{color:#6b7785}}.cards{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}}
.card{{background:#f2f6fb;border:1px solid #d5dde7;border-radius:8px;padding:10px 14px;min-width:110px}}
.card b{{display:block;font-size:18px;color:#0b6bcb}}.card span{{font-size:11px;color:#6b7785}}
table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{border-bottom:1px solid #d5dde7;padding:6px;text-align:left}}
th{{color:#6b7785;font-weight:600}}img{{max-width:100%;border:1px solid #d5dde7;border-radius:8px;margin-top:8px}}
.note{{background:#fff7e6;border-left:4px solid #f0a020;padding:8px 12px;margin:12px 0}}
</style></head><body>
<h1>公开 SMT 焊点专用模型</h1>
<p class="muted">schema {payload['schema']} · generated {payload['generated_at']} · backbone ImageNet ResNet18 + linear head</p>
<div class="cards">{card_html}</div>
<div class="note"><b>边界：</b>这是公开焊点数据的同分布分组交叉验证，不是现场精度。模型只对近距离 SMT 焊点数据负责；不能替代原 SMT 炉前模型，也不能直接上线。</div>
<img src="data:image/png;base64,{b64}" alt="report">
<h2>逐折结果（分组 5 折，阈值在折内验证集选）</h2>
<table><thead><tr><th>fold</th><th>n</th><th>NG</th><th>threshold</th><th>Acc</th><th>Recall NG</th><th>Specificity</th><th>F1 NG</th></tr></thead><tbody>{fold_rows}</tbody></table>
<h2>分缺陷类型</h2>
<table><thead><tr><th>type</th><th>n</th><th>NG</th><th>mean score</th><th>recall NG</th></tr></thead><tbody>{type_rows}</tbody></table>
<h2>口径</h2>
<ul>
<li>按精确哈希 + dHash 近重复聚类分组，5 折；同一簇只出现在一个测试折。</li>
<li>每折在训练组内再留 15% 组做阈值选择；测试折不参与训练/选阈。</li>
<li>主指标是跨拟合阈值的 OOF；固定 0.5 的 OOF 也一并给出。</li>
<li>同分布分组交叉验证仍偏乐观；没有现场数据，不声称产线精度。</li>
</ul>
</body></html>"""


def run(args: argparse.Namespace) -> int:
    images = Path(args.images)
    rows = _load_rows(images, Path(args.labels))
    if args.limit and args.limit < len(rows):
        rng = np.random.default_rng(args.seed)
        ok = [i for i, r in enumerate(rows) if r["label"] == "OK"]
        ng = [i for i, r in enumerate(rows) if r["label"] == "NG"]
        n_ok = min(len(ok), int(args.limit * len(ok) / len(rows)))
        n_ng = min(len(ng), args.limit - n_ok)
        keep = sorted(rng.choice(ok, n_ok, replace=False).tolist() +
                      rng.choice(ng, n_ng, replace=False).tolist())
        rows = [rows[i] for i in keep]
    y = np.array([1 if r["label"] == "NG" else 0 for r in rows], dtype=np.int64)
    print(f"[data] {len(rows)} 张，OK {int((y == 0).sum())} / NG {int((y == 1).sum())}", flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    X = _extract_features(rows, out / "features_imagenet_resnet18.npz", args.rebuild_features)
    cluster_id, cluster_size = _build_groups(rows)
    n_groups = len(set(cluster_id))
    print(f"[groups] {n_groups} 个簇（含近重复）", flush=True)
    with (out / "groups.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["path", "label", "defect_type", "group", "group_size"])
        writer.writeheader()
        for row, cid, size in zip(rows, cluster_id, cluster_size):
            writer.writerow({"path": row["path"], "label": row["label"],
                             "defect_type": row["defect_type"], "group": cid, "group_size": size})

    folds = _assign_folds(rows, cluster_id, args.folds, args.seed)
    oof_prob = np.zeros(len(rows), dtype=np.float64)
    fold_thresholds = []
    fold_metrics = []
    fold_ids = np.zeros(len(rows), dtype=np.int32)
    for k, test_idx in enumerate(folds):
        rest = np.array([i for i in range(len(rows)) if i not in set(test_idx.tolist())], dtype=np.int64)
        train_idx, val_idx = _group_train_val(rest, rows, cluster_id)
        clf, mu, sd = _train_head(X, y, train_idx, args.epochs, args.seed + k)
        val_prob = _predict(clf, X[val_idx], mu, sd)
        threshold, _ = _best_threshold(y[val_idx], val_prob)
        test_prob = _predict(clf, X[test_idx], mu, sd)
        oof_prob[test_idx] = test_prob
        fold_ids[test_idx] = k
        fold_thresholds.append(threshold)
        metrics = _binary_metrics(y[test_idx].tolist(),
                                  (test_prob >= threshold).astype(int).tolist(),
                                  test_prob.tolist())
        fold_metrics.append({
            "fold": k, "n": len(test_idx), "ng": int(y[test_idx].sum()),
            "threshold": round(threshold, 2), **metrics,
        })
        print(f"[fold {k}] n={len(test_idx)} ng={int(y[test_idx].sum())} "
              f"th={threshold:.2f} acc={metrics['accuracy']:.4f} "
              f"recall={metrics['recall_ng']:.4f} f1={metrics['f1_ng']:.4f}", flush=True)

    cross_pred = np.array([int(oof_prob[i] >= fold_thresholds[fold_ids[i]]) for i in range(len(rows))])
    metrics_cross = _binary_metrics(y.tolist(), cross_pred.tolist(), oof_prob.tolist())
    metrics_fixed = _binary_metrics(y.tolist(), (oof_prob >= 0.5).astype(int).tolist(),
                                    oof_prob.tolist())
    best_threshold, best_metrics = _best_threshold(y, oof_prob)
    policy_threshold = float(np.median(fold_thresholds))
    metrics_policy = _binary_metrics(
        y.tolist(), (oof_prob >= policy_threshold).astype(int).tolist(), oof_prob.tolist())

    by_type: dict[str, Any] = {}
    for name in sorted({r["defect_type"] or "(未标注)" for r in rows}):
        idx = [i for i, r in enumerate(rows) if (r["defect_type"] or "(未标注)") == name]
        ngs = [i for i in idx if y[i] == 1]
        by_type[name] = {
            "n": len(idx),
            "ng": len(ngs),
            "mean_score": round(float(oof_prob[idx].mean()), 4) if idx else 0.0,
            "recall_ng": round(float((cross_pred[ngs] == 1).mean()), 4) if ngs else None,
        }

    # OOF CSV
    with (out / "oof.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "path", "label", "defect_type", "group", "fold", "score_ng",
            "pred_ng", "decision", "correct"])
        writer.writeheader()
        for i, row in enumerate(rows):
            pred = int(cross_pred[i])
            writer.writerow({
                "path": row["path"], "label": row["label"],
                "defect_type": row["defect_type"], "group": cluster_id[i],
                "fold": int(fold_ids[i]), "score_ng": round(float(oof_prob[i]), 6),
                "pred_ng": pred, "decision": "REJECT" if pred else "PASS",
                "correct": int(pred == int(y[i])),
            })

    payload = {
        "schema": SCHEMA,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "dataset": str(images.resolve()),
        "n": len(rows), "n_ok": int((y == 0).sum()), "n_ng": int((y == 1).sum()),
        "n_groups": n_groups,
        "protocol": {
            "backbone": "ImageNet ResNet18 (frozen) + linear head",
            "input": "128x224",
            "folds": args.folds,
            "grouping": "exact SHA-256 + dHash Hamming<=4",
            "threshold": "inner validation per fold; OOF cross-fitted",
            "epochs": args.epochs,
        },
        "folds": fold_metrics,
        "fold_thresholds": [round(t, 4) for t in fold_thresholds],
        "metrics_cross_fitted": metrics_cross,
        "metrics_fixed_0_5": metrics_fixed,
        "metrics_at_policy": {"threshold": round(policy_threshold, 4), **metrics_policy},
        "best_f1_diagnostic": {"threshold": best_threshold, **best_metrics},
        "by_defect_type": by_type,
        "score_summary_by_label": {
            label: {
                "n": int((y == (1 if label == "NG" else 0)).sum()),
                "mean": round(float(oof_prob[y == (1 if label == "NG" else 0)].mean()), 4),
                "p50": round(float(np.percentile(oof_prob[y == (1 if label == "NG" else 0)], 50)), 4),
            } for label in ("OK", "NG")
        },
    }
    (out / "metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _plot(rows, y, oof_prob, float(np.median(fold_thresholds)), out / "report.png")
    (out / "report.html").write_text(_html(payload, out / "report.png"), encoding="utf-8")

    if args.no_export:
        print(json.dumps({"metrics_cross_fitted": metrics_cross,
                          "metrics_fixed_0_5": metrics_fixed,
                          "out": str(out)}, ensure_ascii=False, indent=2))
        return 0

    # 全量训练最终头；导出 ONNX（骨干 + 标准化 + 头）。
    print("[export] 全量训练最终头", flush=True)
    all_idx = np.arange(len(rows), dtype=np.int64)
    head, mu, sd = _train_head(X, y, all_idx, args.epochs, args.seed + 100)
    backbone = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    backbone.fc = nn.Identity()
    model = PublicSolderModel(backbone, head, mu, sd).eval()
    dummy = torch.randn(1, 3, 128, 224)
    onnx_path = out / "public_solder_joint.onnx"
    torch.onnx.export(
        model, dummy, str(onnx_path), input_names=["input"], output_names=["logits"],
        opset_version=17, dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        dynamo=False,
    )
    version = _sha256(onnx_path)[:16]
    torch.save({
        "arch": "resnet18_linear_probe",
        "state_dict": model.state_dict(),
        "threshold": float(np.median(fold_thresholds)),
        "model_version": version,
        "source": "public solder joint dataset",
    }, out / "public_solder_joint.pt")
    policy = {
        "schema": "plc-scara/aoi-public-policy/1.0",
        "selected": {
            "threshold": round(float(np.median(fold_thresholds)), 4),
            "basis": "public_solder_joint_grouped_cv_median_fold_threshold",
            "note": "public-data-only model; not field validated",
        },
        "metrics_cross_fitted": metrics_cross,
        "metrics_fixed_0_5": metrics_fixed,
        "metrics_at_policy": {"threshold": round(policy_threshold, 4), **metrics_policy},
        "fold_thresholds": [round(t, 4) for t in fold_thresholds],
        "model_version": version,
    }
    (out / "public_policy.json").write_text(json.dumps(policy, ensure_ascii=False, indent=2),
                                             encoding="utf-8")

    # ONNX 自检
    import onnxruntime as ort
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    sample_x = torch.stack([_ImageDataset(rows)[i][0] for i in range(min(5, len(rows)))])
    with torch.no_grad():
        torch_prob = torch.softmax(model(sample_x), dim=1)[:, 1].numpy()
    onnx_logits = sess.run(["logits"], {"input": sample_x.numpy()})[0]
    onnx_prob = torch.softmax(torch.tensor(onnx_logits), dim=1)[:, 1].numpy()
    diff = float(np.max(np.abs(torch_prob - onnx_prob)))
    print(f"[export] {onnx_path} {onnx_path.stat().st_size / 1e6:.1f} MB version={version} "
          f"max_prob_diff={diff:.2e}", flush=True)

    print(json.dumps({
        "n": len(rows), "n_groups": n_groups,
        "metrics_cross_fitted": metrics_cross,
        "metrics_fixed_0_5": metrics_fixed,
        "metrics_at_policy": {"threshold": round(policy_threshold, 4), **metrics_policy},
        "best_f1_diagnostic": {"threshold": best_threshold, **best_metrics},
        "model": str(onnx_path), "model_version": version,
        "onnx_max_prob_diff": diff,
        "out": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="公开 SMT 焊点数据专用模型（ImageNet 特征 + 线性头）")
    ap.add_argument("--images", required=True)
    ap.add_argument("--labels", required=True, help="CSV: path,label[,defect_type]")
    ap.add_argument("--out", default="out/ai/public_model")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--limit", type=int, default=0, help="冒烟用，按类别抽样")
    ap.add_argument("--rebuild-features", action="store_true")
    ap.add_argument("--no-export", action="store_true")
    args = ap.parse_args()
    if args.folds < 2:
        raise SystemExit("folds 至少 2")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
