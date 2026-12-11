"""现场板级评估：把 ROI 分数汇总成板级质量门指标。

现场 AOI 的模型是在 ROI 上打分的，但质量门通常按“板”放行。这个脚本只做
聚合与统计，不训练、不改模型：

    python -m ai.aoi_field_board_eval \
        --roi-scores out/ai/field_eval/field_eval.csv \
        --roi-labels data/field/labels.csv \
        --boards data/field/capture.csv \
        --threshold 0.5 \
        --aggregate max \
        --out out/ai/field_board_eval

输入约定：
- roi-scores: 至少 path,score_ng（或 score）；可带 board_id/label/defect_type/lot/shift/product
- roi-labels: 至少 path,board_id；可带 label/defect_type/lot/shift/product
- boards: 至少 board_id；可带 board_label_final/lot/shift/dataset_split

板级分数默认取该板所有 ROI 的最大 score_ng；板级标签优先取 boards 的
board_label_final，没有时按“任一 ROI 为 NG”推断。输出 JSON/CSV/HTML。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai.aoi_train import _binary_metrics

SCHEMA = "plc-scara/aoi-field-board-eval/1.0"
LABELS = {"OK", "NG"}


def _norm_label(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().upper()
    if v in {"OK", "PASS", "GOOD", "0"}:
        return "OK"
    if v in {"NG", "REJECT", "BAD", "1"}:
        return "NG"
    return None


def _norm_path(value: str | None) -> str:
    return (value or "").strip().replace("\\", "/").lstrip("./")


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise SystemExit(f"CSV 没有表头：{path}")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]


def _first(row: dict[str, str], names: tuple[str, ...]) -> str:
    for name in names:
        if row.get(name):
            return row[name]
    return ""


def _score_of(row: dict[str, str]) -> float | None:
    raw = _first(row, ("score_ng", "score", "prob_ng", "probability"))
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


@dataclass
class Roi:
    path: str
    board_id: str = ""
    label: str | None = None
    score: float | None = None
    defect_type: str = ""
    lot: str = ""
    shift: str = ""
    product: str = ""
    issue: list[str] = field(default_factory=list)


@dataclass
class Board:
    board_id: str
    label: str | None = None
    label_source: str = "none"
    lot: str = ""
    shift: str = ""
    split: str = ""
    roi_count: int = 0
    roi_ng: int = 0
    score: float | None = None
    pred: int | None = None
    issues: list[str] = field(default_factory=list)


def _merge_rois(scores_path: Path, labels_path: Path | None,
                board_col: str | None = None) -> tuple[list[Roi], dict[str, Any]]:
    score_rows = _read_csv(scores_path)
    label_rows = _read_csv(labels_path) if labels_path else []

    by_path: dict[str, dict[str, str]] = {}
    by_name: dict[str, dict[str, str]] = {}
    for row in label_rows:
        p = _norm_path(row.get("path"))
        if not p:
            continue
        by_path[p] = row
        by_name.setdefault(Path(p).name, row)

    rois: list[Roi] = []
    missing_label_rows = 0
    for row in score_rows:
        p = _norm_path(row.get("path"))
        if not p:
            continue
        meta = by_path.get(p) or by_name.get(Path(p).name) or {}
        score = _score_of(row)
        label = _norm_label(_first(row, ("label", "true_label", "gt"))) or _norm_label(
            _first(meta, ("label", "true_label", "gt")))
        board_id = _first(row, ("board_id", "board", "source")) if board_col is None else row.get(board_col, "")
        board_id = board_id or _first(meta, ("board_id", "board", "source"))
        roi = Roi(
            path=p,
            board_id=board_id.strip(),
            label=label,
            score=score,
            defect_type=_first(row, ("defect_type", "defect")) or _first(meta, ("defect_type", "defect")),
            lot=_first(row, ("lot", "batch")) or _first(meta, ("lot", "batch")),
            shift=_first(row, ("shift",)) or _first(meta, ("shift",)),
            product=_first(row, ("product", "sku")) or _first(meta, ("product", "sku")),
        )
        if score is None:
            roi.issue.append("missing_score")
        if not roi.board_id:
            roi.issue.append("missing_board_id")
        if label not in LABELS:
            roi.issue.append("missing_label")
            missing_label_rows += 1
        rois.append(roi)

    # 有标签但没有对应分数：计数但不进入板级聚合，避免把缺图当成 0 分。
    scored_paths = {r.path for r in rois}
    scored_names = {Path(r.path).name for r in rois}
    unscored = []
    for row in label_rows:
        p = _norm_path(row.get("path"))
        if p and p not in scored_paths and Path(p).name not in scored_names:
            unscored.append(p)

    meta = {
        "score_rows": len(score_rows),
        "label_rows": len(label_rows),
        "unscored_labeled_rois": unscored,
        "rois_missing_label": missing_label_rows,
    }
    return rois, meta


def _read_boards(path: Path | None) -> tuple[dict[str, dict[str, str]], list[str]]:
    if not path:
        return {}, []
    rows = _read_csv(path)
    boards: dict[str, dict[str, str]] = {}
    duplicates: list[str] = []
    for row in rows:
        bid = _first(row, ("board_id", "board", "id")).strip()
        if not bid:
            continue
        if bid in boards:
            duplicates.append(bid)
            continue
        boards[bid] = row
    return boards, duplicates


def _aggregate(scores: list[float], method: str) -> float | None:
    if not scores:
        return None
    if method == "mean":
        return sum(scores) / len(scores)
    if method == "top2mean":
        top = sorted(scores, reverse=True)[:2]
        return sum(top) / len(top)
    return max(scores)


def _build_boards(rois: list[Roi], board_meta: dict[str, dict[str, str]],
                  aggregate: str, threshold: float,
                  min_roi: int = 5) -> tuple[list[Board], dict[str, Any]]:
    groups: dict[str, list[Roi]] = defaultdict(list)
    orphan: list[str] = []
    for roi in rois:
        if roi.board_id:
            groups[roi.board_id].append(roi)
        else:
            orphan.append(roi.path)

    boards: list[Board] = []
    conflicts: list[dict[str, str]] = []
    for bid in sorted(set(groups) | set(board_meta)):
        rows = groups.get(bid, [])
        meta = board_meta.get(bid, {})
        label = _norm_label(_first(meta, ("board_label_final", "board_label", "label")))
        source = "capture" if label in LABELS else "none"
        roi_ng = sum(1 for r in rows if r.label == "NG")
        roi_ok = sum(1 for r in rows if r.label == "OK")
        inferred = "NG" if roi_ng else ("OK" if roi_ok else None)
        if label is None and inferred:
            label, source = inferred, "roi_any"
        if label and inferred and label != inferred:
            conflicts.append({"board_id": bid, "capture": label, "roi_any": inferred})
        scores = [r.score for r in rows if r.score is not None]
        score = _aggregate(scores, aggregate)
        board = Board(
            board_id=bid,
            label=label,
            label_source=source,
            lot=_first(meta, ("lot", "batch")) or next((r.lot for r in rows if r.lot), ""),
            shift=_first(meta, ("shift",)) or next((r.shift for r in rows if r.shift), ""),
            split=_first(meta, ("dataset_split", "split", "set")),
            roi_count=len(rows),
            roi_ng=roi_ng,
            score=score,
            pred=None if score is None else int(score >= threshold),
        )
        if not rows:
            board.issues.append("board_without_roi")
        elif len(rows) < min_roi:
            board.issues.append("roi_lt_5")
        if label is None:
            board.issues.append("missing_board_label")
        if score is None:
            board.issues.append("missing_board_score")
        if any("missing_label" in r.issue for r in rows):
            board.issues.append("roi_missing_label")
        if any("missing_score" in r.issue for r in rows):
            board.issues.append("roi_missing_score")
        boards.append(board)

    # 同一板号在 boards 表里重复、ROI 找不到板、板级标签冲突都属于阻断项。
    issues = {
        "orphan_rois": orphan,
        "boards_without_roi": [b.board_id for b in boards if b.roi_count == 0],
        "board_label_conflicts": conflicts,
        "roi_lt_5": [b.board_id for b in boards if "roi_lt_5" in b.issues],
        "missing_board_label": [b.board_id for b in boards if "missing_board_label" in b.issues],
        "missing_board_score": [b.board_id for b in boards if "missing_board_score" in b.issues],
    }
    return boards, issues


def _metrics(boards: list[Board]) -> dict[str, Any] | None:
    labeled = [b for b in boards if b.label in LABELS and b.score is not None and b.pred is not None]
    if not labeled:
        return None
    y_true = [1 if b.label == "NG" else 0 for b in labeled]
    y_pred = [int(b.pred) for b in labeled]
    probs = [float(b.score) for b in labeled]
    metrics = _binary_metrics(y_true, y_pred, probs)
    if "specificity" not in metrics and "specificity_ok" in metrics:
        metrics["specificity"] = metrics["specificity_ok"]
    if "auc" not in metrics and "roc_auc" in metrics:
        metrics["auc"] = metrics["roc_auc"]
    metrics["n_boards"] = len(labeled)
    metrics["ng_boards"] = sum(y_true)
    metrics["ok_boards"] = len(labeled) - sum(y_true)
    return metrics


def _best_f1(boards: list[Board]) -> dict[str, Any] | None:
    labeled = [b for b in boards if b.label in LABELS and b.score is not None]
    if not labeled:
        return None
    best = None
    for i in range(5, 96):
        t = i / 100
        m = _binary_metrics(
            [1 if b.label == "NG" else 0 for b in labeled],
            [1 if (b.score or 0) >= t else 0 for b in labeled],
            [float(b.score or 0) for b in labeled],
        )
        if best is None or m.get("f1_ng", 0) > best.get("f1_ng", 0):
            best = {"threshold": t, **m}
    return best


def _group_metrics(boards: list[Board], key: str) -> dict[str, Any]:
    groups: dict[str, list[Board]] = defaultdict(list)
    for b in boards:
        name = getattr(b, key) or "(未填)"
        groups[name].append(b)
    out: dict[str, Any] = {}
    for name, group in sorted(groups.items()):
        m = _metrics(group)
        out[name] = m or {
            "n_boards": len(group),
            "ng_boards": sum(1 for b in group if b.label == "NG"),
            "ok_boards": sum(1 for b in group if b.label == "OK"),
            "note": "单类或无标签，AUC/特异性不可估",
        }
    return out


def _score_summary(vals: list[float]) -> dict[str, Any]:
    if not vals:
        return {"n": 0}
    vals = sorted(vals)

    def q(p: float) -> float:
        idx = min(len(vals) - 1, max(0, int(round(p * (len(vals) - 1)))))
        return round(vals[idx], 4)

    return {"n": len(vals), "min": round(vals[0], 4), "p50": q(0.5), "p90": q(0.9),
            "max": round(vals[-1], 4), "mean": round(sum(vals) / len(vals), 4)}


def _html(payload: dict[str, Any], boards: list[Board], png: Path | None) -> str:
    m = payload.get("metrics") or {}
    cards = [
        ("boards", payload["boards"]),
        ("labeled", payload["labeled_boards"]),
        ("roi", payload["roi"]),
        ("threshold", f"{payload['threshold']:.2f}"),
        ("aggregate", payload["aggregate"]),
    ]
    if m:
        cards += [("accuracy", f"{m.get('accuracy', 0)*100:.2f}%"),
                  ("recall NG", f"{m.get('recall_ng', 0)*100:.2f}%"),
                  ("specificity", f"{m.get('specificity', 0)*100:.2f}%"),
                  ("F1 NG", f"{m.get('f1_ng', 0):.4f}")]
    card_html = "".join(f"<div class='card'><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>"
                        for k, v in cards)
    board_rows_html: list[str] = []
    for b in boards[:400]:
        score = "" if b.score is None else f"{b.score:.4f}"
        pred = "" if b.pred is None else ("NG" if b.pred else "OK")
        board_rows_html.append(
            "<tr>"
            f"<td>{html.escape(b.board_id)}</td><td>{html.escape(b.label or '')}</td>"
            f"<td>{score}</td><td>{pred}</td><td>{b.roi_count}</td>"
            f"<td>{html.escape(b.lot)}</td><td>{html.escape(b.split)}</td>"
            f"<td>{html.escape(', '.join(b.issues))}</td></tr>")
    board_html = "".join(board_rows_html)

    lot_rows_html: list[str] = []
    for name, v in (payload.get("by_lot") or {}).items():
        recall = "—" if v.get("recall_ng") is None else f"{v['recall_ng'] * 100:.2f}%"
        spec = "—" if v.get("specificity") is None else f"{v['specificity'] * 100:.2f}%"
        f1 = "—" if v.get("f1_ng") is None else f"{v['f1_ng']:.4f}"
        lot_rows_html.append(
            "<tr>"
            f"<td>{html.escape(str(name))}</td><td>{v.get('n_boards', 0)}</td>"
            f"<td>{recall}</td><td>{spec}</td><td>{f1}</td>"
            f"<td>{html.escape(str(v.get('note', '')))}</td></tr>")
    lot_html = "".join(lot_rows_html)

    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>AOI 板级评估</title>
<style>body{{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans CJK SC",sans-serif;color:#1f2933;max-width:1180px;margin:28px auto;padding:0 18px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:24px 0 8px}}.muted{{color:#6b7785}}
.cards{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}}.card{{background:#f2f6fb;border:1px solid #d5dde7;border-radius:8px;padding:10px 14px;min-width:110px}}
.card b{{display:block;font-size:18px;color:#0b6bcb}}.card span{{font-size:11px;color:#6b7785}}
table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{border-bottom:1px solid #d5dde7;padding:6px;text-align:left}}th{{color:#6b7785;font-weight:600}}</style></head><body>
<h1>AOI 板级评估</h1>
<p class="muted">schema {html.escape(payload['schema'])} · generated {html.escape(payload['generated_at'])} · threshold {payload['threshold']:.2f} · aggregate {html.escape(payload['aggregate'])}</p>
<div class="cards">{card_html}</div>
<h2>按批次</h2><table><thead><tr><th>lot</th><th>boards</th><th>recall NG</th><th>specificity</th><th>F1 NG</th><th>note</th></tr></thead><tbody>{lot_html or '<tr><td colspan="6" class="muted">无</td></tr>'}</tbody></table>
<h2>板级明细（前 400 块）</h2><table><thead><tr><th>board</th><th>label</th><th>score</th><th>pred</th><th>ROI</th><th>lot</th><th>split</th><th>issue</th></tr></thead><tbody>{board_html or '<tr><td colspan="8" class="muted">无</td></tr>'}</tbody></table>
<p class="muted">板级分数是 ROI 分数的聚合，不是整板图像端到端模型；板级标签必须由质量工程师确认。该报告不替代现场验收。</p>
</body></html>"""


def evaluate(scores: Path, labels: Path | None, boards_path: Path | None,
             threshold: float = 0.5, aggregate: str = "max",
             board_col: str | None = None, out_dir: Path | None = None,
             dataset_name: str = "", min_roi: int = 5) -> dict[str, Any]:
    if aggregate not in {"max", "mean", "top2mean"}:
        raise ValueError("aggregate 只能是 max / mean / top2mean")
    rois, roi_meta = _merge_rois(scores, labels, board_col=board_col)
    board_meta, duplicate_boards = _read_boards(boards_path)
    boards, issues = _build_boards(rois, board_meta, aggregate, threshold, min_roi=min_roi)
    metrics = _metrics(boards)
    labeled = [b for b in boards if b.label in LABELS and b.score is not None]
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "dataset_name": dataset_name or scores.parent.name,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "scores": str(scores),
        "labels": str(labels) if labels else None,
        "boards_table": str(boards_path) if boards_path else None,
        "threshold": threshold,
        "aggregate": aggregate,
        "roi": len(rois),
        "roi_scored": sum(1 for r in rois if r.score is not None),
        "roi_labeled": sum(1 for r in rois if r.label in LABELS),
        "boards": len(boards),
        "labeled_boards": len(labeled),
        "metrics": metrics,
        "best_f1": _best_f1(boards),
        "score_summary": _score_summary([b.score for b in boards if b.score is not None]),
        "by_lot": _group_metrics(boards, "lot"),
        "by_split": _group_metrics(boards, "split"),
        "issues": {
            "duplicate_board_ids": duplicate_boards,
            "orphan_rois": issues["orphan_rois"],
            "boards_without_roi": issues["boards_without_roi"],
            "board_label_conflicts": issues["board_label_conflicts"],
            "roi_lt_5": issues["roi_lt_5"],
            "missing_board_label": issues["missing_board_label"],
            "missing_board_score": issues["missing_board_score"],
            "unscored_labeled_rois": roi_meta["unscored_labeled_rois"],
        },
        "blocking": [],
        "board_rows": [
            {"board_id": b.board_id, "label": b.label or "", "label_source": b.label_source,
             "score": b.score, "pred": b.pred, "roi_count": b.roi_count, "roi_ng": b.roi_ng,
             "lot": b.lot, "shift": b.shift, "split": b.split, "issues": ";".join(b.issues)}
            for b in boards
        ],
    }
    if duplicate_boards:
        payload["blocking"].append("duplicate_board_ids")
    if issues["orphan_rois"]:
        payload["blocking"].append("orphan_rois")
    if issues["board_label_conflicts"]:
        payload["blocking"].append("board_label_conflicts")
    if issues["boards_without_roi"]:
        payload["blocking"].append("boards_without_roi")
    if issues["roi_lt_5"]:
        payload["blocking"].append("roi_lt_5")
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "board_eval.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out_dir / "board_eval.csv").open("w", newline="", encoding="utf-8") as fh:
            fields = ["board_id", "label", "label_source", "score", "pred", "roi_count",
                      "roi_ng", "lot", "shift", "split", "issues"]
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(payload["board_rows"])
        (out_dir / "board_eval.html").write_text(_html(payload, boards, None), encoding="utf-8")
        payload["out"] = str(out_dir)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="现场板级评估（ROI 分数聚合，不训练）")
    parser.add_argument("--roi-scores", required=True, type=Path,
                        help="ROI 分数 CSV：path,score_ng[,board_id,label,...]")
    parser.add_argument("--roi-labels", type=Path, default=None,
                        help="ROI 标签 CSV：path,board_id[,label,...]")
    parser.add_argument("--boards", type=Path, default=None,
                        help="板级 CSV：board_id[,board_label_final,lot,shift,dataset_split]")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--aggregate", choices=["max", "mean", "top2mean"], default="max")
    parser.add_argument("--board-col", default=None,
                        help="分数表里直接作为板号的列名（公开数据干跑可用 source）")
    parser.add_argument("--out", type=Path, default=Path("out/ai/field_board_eval"))
    parser.add_argument("--dataset-name", default="")
    parser.add_argument("--min-roi", type=int, default=5,
                        help="每板最少 ROI 数；现场默认 5，公开数据干跑可设 1")
    parser.add_argument("--strict", action="store_true", help="有阻断项时退出码 2")
    args = parser.parse_args()
    if not math.isfinite(args.threshold) or not 0 <= args.threshold <= 1:
        raise SystemExit("threshold 必须在 0..1")
    payload = evaluate(args.roi_scores, args.roi_labels, args.boards,
                       threshold=args.threshold, aggregate=args.aggregate,
                       board_col=args.board_col, out_dir=args.out,
                       dataset_name=args.dataset_name, min_roi=args.min_roi)
    print(json.dumps({
        "boards": payload["boards"],
        "labeled_boards": payload["labeled_boards"],
        "roi": payload["roi"],
        "metrics": payload["metrics"],
        "best_f1": payload["best_f1"],
        "blocking": payload["blocking"],
        "out": payload.get("out"),
    }, ensure_ascii=False, indent=2))
    if args.strict and payload["blocking"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
