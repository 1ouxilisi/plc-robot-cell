#!/usr/bin/env python3
"""Compute Brier / ECE / score saturation for SolDef adaptation OOF files.

This is a diagnostic, not a calibration method: it only reports how far the
fixed-0.5 probabilities are from calibrated. Do not fit temperature on the same
OOF used for evaluation.
"""
from __future__ import annotations

import argparse
import csv
import json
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


def calibration(path: Path) -> dict:
    rows = list(csv.DictReader(path.open(newline="")))
    y = np.array([1.0 if r["label"] == "NG" else 0.0 for r in rows])
    s = np.array([float(r["score"]) for r in rows])
    brier = float(np.mean((s - y) ** 2))

    edges = np.linspace(0.0, 1.0, 11)
    ece = 0.0
    bins = []
    for i in range(10):
        lo, hi = edges[i], edges[i + 1]
        m = (s >= lo) & (s <= hi) if i == 9 else (s >= lo) & (s < hi)
        n = int(m.sum())
        if n == 0:
            continue
        conf = float(s[m].mean())
        acc = float(y[m].mean())
        ece += n / len(y) * abs(acc - conf)
        bins.append(
            {
                "bin": [round(float(lo), 1), round(float(hi), 1)],
                "n": n,
                "conf": round(conf, 3),
                "acc": round(acc, 3),
            }
        )

    return {
        "n": len(y),
        "brier": round(brier, 4),
        "ece10": round(float(ece), 4),
        "exact0": int((s == 0).sum()),
        "exact1": int((s == 1).sum()),
        "frac_exact_extreme": round(float(((s == 0) | (s == 1)).mean()), 3),
        "bins": bins,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="out/ai/public_model")
    ap.add_argument("--out", default="out/ai/public_model/soldef_adapt/calibration_by_size.json")
    args = ap.parse_args()

    root = Path(args.root)
    out = {task: {size: calibration(root / rel) for size, rel in sizes.items()} for task, sizes in TASKS.items()}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2))
    for task, sizes in out.items():
        for size, m in sizes.items():
            print(
                f"{task:9s} {size:>3s}  n={m['n']:3d}  brier={m['brier']:.4f}  "
                f"ece10={m['ece10']:.4f}  exact0/1={m['exact0']}/{m['exact1']}"
            )


if __name__ == "__main__":
    main()
