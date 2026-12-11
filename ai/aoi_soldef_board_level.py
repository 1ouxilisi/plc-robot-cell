#!/usr/bin/env python3
"""Aggregate SolDef adaptation OOF scores to source-image (board) level.

Board label = any NG ROI on the source image.
Board score = max ROI score on the source image.
This is a diagnostic, not a board-level validation set: SolDef solder source
images all contain at least one NG ROI, so board specificity is undefined.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

TASKS = {
    "solder": {
        "128": "soldef_adapt_solder/oof.csv",
        "160": "soldef_adapt_solder_160/oof.csv",
        "192": "soldef_adapt_solder_192/oof.csv",
    },
    "component": {
        "128": "soldef_adapt_component/oof.csv",
        "160": "soldef_adapt_component_160/oof.csv",
        "192": "soldef_adapt_component_192/oof.csv",
    },
}


def auc(y: np.ndarray, s: np.ndarray) -> float | None:
    if len(set(y.tolist())) < 2:
        return None
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), float)
    ranks[order] = np.arange(1, len(s) + 1)
    sorted_scores = s[order]
    i = 0
    while i < len(sorted_scores):
        j = i
        while j + 1 < len(sorted_scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2
        i = j + 1
    npos = int(y.sum())
    nneg = len(y) - npos
    return float((ranks[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def board_metrics(path: Path) -> dict:
    rows = list(csv.DictReader(path.open(newline="")))
    by_source: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_source[row["source"]].append(row)

    y = np.array([1 if any(r["label"] == "NG" for r in rs) else 0 for rs in by_source.values()])
    s = np.array([max(float(r["score"]) for r in rs) for rs in by_source.values()])
    pred = (s >= 0.5).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return {
        "n_boards": len(y),
        "ng_boards": int(y.sum()),
        "ok_boards": int((y == 0).sum()),
        "auc": None if auc(y, s) is None else round(auc(y, s), 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "precision": round(precision, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "roi_per_board_median": float(np.median([len(v) for v in by_source.values()])),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="out/ai/public_model")
    ap.add_argument("--out", default="out/ai/public_model/soldef_adapt/board_level_metrics.json")
    args = ap.parse_args()

    root = Path(args.root)
    out = {task: {size: board_metrics(root / rel) for size, rel in sizes.items()}
           for task, sizes in TASKS.items()}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    for task, sizes in out.items():
        for size, m in sizes.items():
            print(
                f"{task:9s} {size:>3s} boards={m['n_boards']:3d} "
                f"NG/OK={m['ng_boards']}/{m['ok_boards']} recall={m['recall']:.4f} "
                f"spec={m['specificity']:.4f} auc={m['auc']}"
            )


if __name__ == "__main__":
    main()
