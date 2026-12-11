"""板级评估：用合成 CSV 验证聚合、指标与阻断项。"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from ai.aoi_field_board_eval import evaluate


def _write(path: Path, header: list[str], rows: list[list[object]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_board_metrics_and_lot_breakdown(tmp_path: Path):
    scores = _write(
        tmp_path / "scores.csv",
        ["path", "board_id", "label", "score_ng"],
        [
            ["b1_r1.png", "B1", "OK", 0.10],
            ["b1_r2.png", "B1", "OK", 0.20],
            ["b2_r1.png", "B2", "NG", 0.80],
            ["b2_r2.png", "B2", "NG", 0.90],
            ["b3_r1.png", "B3", "OK", 0.70],
            ["b4_r1.png", "B4", "NG", 0.30],
        ],
    )
    boards = _write(
        tmp_path / "boards.csv",
        ["board_id", "board_label_final", "lot", "dataset_split"],
        [
            ["B1", "OK", "L1", "test"],
            ["B2", "NG", "L1", "test"],
            ["B3", "OK", "L2", "test"],
            ["B4", "NG", "L2", "test"],
        ],
    )
    out = tmp_path / "out"
    payload = evaluate(scores, None, boards, threshold=0.5, aggregate="max", out_dir=out)

    assert payload["boards"] == 4
    assert payload["labeled_boards"] == 4
    assert payload["metrics"]["confusion"] == {"tp": 1, "tn": 1, "fp": 1, "fn": 1}
    assert payload["metrics"]["f1_ng"] == 0.5
    assert payload["metrics"]["specificity"] == 0.5
    assert payload["metrics"]["auc"] == 0.75
    assert payload["by_lot"]["L1"]["f1_ng"] == 1.0
    assert payload["by_lot"]["L2"]["f1_ng"] == 0.0
    assert payload["blocking"] == ["roi_lt_5"]
    assert set(payload["issues"]["roi_lt_5"]) == {"B1", "B2", "B3", "B4"}
    assert (out / "board_eval.json").exists()
    assert (out / "board_eval.csv").exists()
    assert (out / "board_eval.html").exists()


def test_roi_labels_merge_conflict_and_orphan(tmp_path: Path):
    scores = _write(
        tmp_path / "scores.csv",
        ["path", "score_ng"],
        [
            ["b1_r1.png", 0.10],
            ["b2_r1.png", 0.90],
            ["orphan.png", 0.20],
        ],
    )
    labels = _write(
        tmp_path / "labels.csv",
        ["path", "board_id", "label", "defect_type"],
        [
            ["b1_r1.png", "B1", "OK", "good"],
            ["b2_r1.png", "B2", "NG", "insufficient_solder"],
        ],
    )
    boards = _write(
        tmp_path / "boards.csv",
        ["board_id", "board_label_final"],
        [["B1", "NG"], ["B2", "NG"]],
    )
    payload = evaluate(scores, labels, boards, threshold=0.5, aggregate="max")

    # B1 板级标签取 capture=NG，ROI 分数 0.10 判 OK，因此是一例板级漏放。
    assert payload["metrics"]["confusion"] == {"tp": 1, "tn": 0, "fp": 0, "fn": 1}
    assert payload["issues"]["board_label_conflicts"] == [
        {"board_id": "B1", "capture": "NG", "roi_any": "OK"}
    ]
    assert payload["issues"]["orphan_rois"] == ["orphan.png"]
    assert "board_label_conflicts" in payload["blocking"]
    assert "orphan_rois" in payload["blocking"]


def test_mean_aggregation_changes_board_score(tmp_path: Path):
    scores = _write(
        tmp_path / "scores.csv",
        ["path", "board_id", "label", "score_ng"],
        [
            ["b1_r1.png", "B1", "OK", 0.10],
            ["b1_r2.png", "B1", "OK", 0.90],
            ["b2_r1.png", "B2", "NG", 0.60],
            ["b2_r2.png", "B2", "NG", 0.60],
        ],
    )
    boards = _write(
        tmp_path / "boards.csv",
        ["board_id", "board_label_final"],
        [["B1", "OK"], ["B2", "NG"]],
    )
    payload = evaluate(scores, None, boards, threshold=0.5, aggregate="mean", min_roi=1)
    rows = {r["board_id"]: r for r in payload["board_rows"]}
    assert rows["B1"]["score"] == 0.5
    assert rows["B2"]["score"] == 0.6
    assert rows["B1"]["pred"] == 1  # 0.5 >= 0.5，均值聚合把 B1 推到 NG
    assert payload["metrics"]["confusion"] == {"tp": 1, "tn": 0, "fp": 1, "fn": 0}
