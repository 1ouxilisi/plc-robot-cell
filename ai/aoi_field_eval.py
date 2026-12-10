"""现场相机图导入与域外评估。

用途：把现场相机图片按同一套模型跑一遍，输出 CSV/JSON/HTML，先回答
“现有模型在真实图像上还成不成立”，不训练、不改模型。

用法：
    python -m ai.aoi_field_eval --images ./data/field/2026-12-11 \
        --labels ./data/field/labels.csv --out out/ai/field_eval

labels.csv 至少两列：path,label；label 取 OK/NG（也接受 PASS/REJECT）。
没有 labels.csv 时只输出无标签推理分布和复核队列。
"""
from __future__ import annotations

import argparse
import base64
import csv
import html
import io
import json
import math
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai.aoi_edge import AOIModel, DEFAULT_MODEL, DEFAULT_POLICY
from ai.aoi_train import _binary_metrics

ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
SCHEMA = "plc-scara/aoi-field-eval/1.0"


@dataclass
class FieldSample:
    path: Path
    label: str | None = None
    defect_type: str = ""
    lot: str = ""
    shift: str = ""
    product: str = ""


def _norm_label(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().upper()
    if v in {"OK", "PASS", "GOOD", "0"}:
        return "OK"
    if v in {"NG", "REJECT", "BAD", "1"}:
        return "NG"
    return None


def _discover(images: Path) -> list[Path]:
    return sorted(p for p in images.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def _load_labels(path: Path, images: Path) -> dict[str, dict[str, str]]:
    by_rel: dict[str, dict[str, str]] = {}
    by_name: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "path" not in reader.fieldnames or "label" not in reader.fieldnames:
            raise SystemExit("labels.csv 需要 path,label 两列")
        for row in reader:
            raw = (row.get("path") or "").strip()
            if not raw:
                continue
            p = Path(raw)
            if p.is_absolute():
                try:
                    rel = str(p.resolve().relative_to(images.resolve())).replace("\\", "/")
                except ValueError:
                    rel = raw.replace("\\", "/")
            else:
                rel = raw.replace("\\", "/").lstrip("./")
            item = {
                "label": _norm_label(row.get("label")) or "",
                "defect_type": (row.get("defect_type") or "").strip(),
                "lot": (row.get("lot") or "").strip(),
                "shift": (row.get("shift") or "").strip(),
                "product": (row.get("product") or "").strip(),
            }
            by_rel[rel] = item
            by_name.setdefault(Path(rel).name, item)
    out: dict[str, dict[str, str]] = {}
    for p in _discover(images):
        rel = str(p.relative_to(images)).replace("\\", "/")
        item = by_rel.get(rel) or by_name.get(p.name)
        if item:
            out[rel] = item
    return out


def _infer_dir_label(path: Path, images: Path) -> str | None:
    rel = path.relative_to(images)
    parts = {p.lower() for p in rel.parts[:-1]}
    if parts & {"ng", "reject", "bad", "defect"}:
        return "NG"
    if parts & {"ok", "pass", "good"}:
        return "OK"
    return None


def _quantile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    vals = sorted(vals)
    idx = min(len(vals) - 1, max(0, int(round(q * (len(vals) - 1)))))
    return round(vals[idx], 4)


def _score_summary(scores: list[float]) -> dict[str, Any]:
    if not scores:
        return {"n": 0}
    return {
        "n": len(scores),
        "min": round(min(scores), 4),
        "p50": _quantile(scores, 0.5),
        "p90": _quantile(scores, 0.9),
        "p95": _quantile(scores, 0.95),
        "max": round(max(scores), 4),
        "mean": round(sum(scores) / len(scores), 4),
    }


def _best_f1(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    labeled = [r for r in rows if r.get("label") in {"OK", "NG"}]
    if not labeled:
        return None
    best = None
    for i in range(5, 96):
        t = i / 100
        metrics = _binary_metrics(
            [1 if r["label"] == "NG" else 0 for r in labeled],
            [1 if r["score_ng"] >= t else 0 for r in labeled],
            [r["score_ng"] for r in labeled],
        )
        if best is None or metrics["f1_ng"] > best["f1_ng"]:
            best = {"threshold": t, **metrics}
    return best


def _plot(rows: list[dict[str, Any]], labels_present: bool, out_png: Path) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=140)
    ax = axes[0]
    if labels_present:
        for label, color in (("OK", "#2e7d32"), ("NG", "#c62828")):
            vals = [r["score_ng"] for r in rows if r.get("label") == label]
            if vals:
                ax.hist(vals, bins=20, range=(0, 1), alpha=0.55, label=label, color=color)
        ax.legend()
    else:
        ax.hist([r["score_ng"] for r in rows], bins=20, range=(0, 1), color="#1565c0", alpha=0.8)
    ax.set_title("score_ng distribution")
    ax.set_xlabel("score_ng")
    ax.set_ylabel("images")

    ax = axes[1]
    if labels_present:
        labeled = [r for r in rows if r.get("label") in {"OK", "NG"}]
        tp = sum(r["label"] == "NG" and r["pred_ng"] == 1 for r in labeled)
        tn = sum(r["label"] == "OK" and r["pred_ng"] == 0 for r in labeled)
        fp = sum(r["label"] == "OK" and r["pred_ng"] == 1 for r in labeled)
        fn = sum(r["label"] == "NG" and r["pred_ng"] == 0 for r in labeled)
        mat = [[tn, fp], [fn, tp]]
        im = ax.imshow(mat, cmap="Blues")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(mat[i][j]), ha="center", va="center",
                        color="white" if mat[i][j] > max(1, max(map(max, mat))) / 2 else "#1f2933")
        ax.set_xticks([0, 1], ["pred OK", "pred NG"])
        ax.set_yticks([0, 1], ["true OK", "true NG"])
        ax.set_title("confusion matrix")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    else:
        counts = Counter(r["decision"] for r in rows)
        keys = ["PASS", "REVIEW", "REJECT"]
        vals = [counts.get(k, 0) for k in keys]
        ax.bar(keys, vals, color=["#2e7d32", "#f9a825", "#c62828"])
        ax.set_title("decision counts")
        ax.set_ylabel("images")
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)
    return True


def _html_report(payload: dict[str, Any], rows: list[dict[str, Any]], png: Path | None) -> str:
    m = payload.get("metrics") or {}
    cards = [
        ("images", payload["images"]),
        ("labeled", payload["labeled"]),
        ("threshold", f"{payload['threshold']:.2f}"),
        ("model", payload["model_version"]),
    ]
    if m:
        cards += [
            ("accuracy", f"{m['accuracy']*100:.2f}%"),
            ("recall NG", f"{m['recall_ng']*100:.2f}%"),
            ("precision NG", f"{m['precision_ng']*100:.2f}%"),
            ("F1 NG", f"{m['f1_ng']:.4f}"),
        ]
    card_html = "".join(f"<div class='card'><b>{html.escape(str(v))}</b><span>{html.escape(k)}</span></div>"
                        for k, v in cards)
    img_html = ""
    if png and png.exists():
        b64 = base64.b64encode(png.read_bytes()).decode("ascii")
        img_html = f"<img src='data:image/png;base64,{b64}' alt='report'>"
    review_rows = [
        r for r in rows if r["decision"] in {"REVIEW", "REJECT"}
    ][:60]
    review_html = "".join(
        "<tr>"
        f"<td>{html.escape(r['path'])}</td><td>{html.escape(str(r.get('label') or ''))}</td>"
        f"<td>{r['score_ng']:.4f}</td><td>{html.escape(r['decision'])}</td>"
        f"<td>{r['latency_ms']:.1f}</td></tr>"
        for r in review_rows)
    errors = [r for r in rows if r.get("label") in {"OK", "NG"} and r.get("correct") is False]
    errors.sort(key=lambda r: abs(r["score_ng"] - payload["threshold"]), reverse=True)
    error_html = "".join(
        "<tr>"
        f"<td>{html.escape(r['path'])}</td><td>{html.escape(r['label'])}</td>"
        f"<td>{r['score_ng']:.4f}</td><td>{html.escape(r['decision'])}</td></tr>"
        for r in errors[:30])
    type_html = "".join(
        "<tr>"
        f"<td>{html.escape(str(name))}</td><td>{v['n']}</td><td>{v['ok']}</td><td>{v['ng']}</td>"
        f"<td>{v['score_summary']['mean']:.4f}</td>"
        f"<td>{(f'{v["recall_ng"]*100:.2f}%' if v.get('recall_ng') is not None else '—')}</td>"
        f"</tr>"
        for name, v in (payload.get("by_defect_type") or {}).items())
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>AOI 域外评估</title>
<style>
body{{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans CJK SC",sans-serif;color:#1f2933;max-width:1180px;margin:28px auto;padding:0 18px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:24px 0 8px}}
.muted{{color:#6b7785}}.cards{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}}
.card{{background:#f2f6fb;border:1px solid #d5dde7;border-radius:8px;padding:10px 14px;min-width:110px}}
.card b{{display:block;font-size:18px;color:#0b6bcb}}.card span{{font-size:11px;color:#6b7785}}
table{{border-collapse:collapse;width:100%;font-size:12px}}th,td{{border-bottom:1px solid #d5dde7;padding:6px;text-align:left}}
th{{color:#6b7785;font-weight:600}}code{{background:#f2f6fb;padding:1px 4px;border-radius:3px}}
img{{max-width:100%;border:1px solid #d5dde7;border-radius:8px;margin-top:8px}}
</style></head><body>
<h1>AOI 域外评估</h1>
<p class="muted">dataset {html.escape(payload.get('dataset_name',''))} · schema {html.escape(payload['schema'])} · generated {html.escape(payload['generated_at'])} · threshold {payload['threshold']:.2f}</p>
<div class="cards">{card_html}</div>
{img_html}
<h2>复核/剔除队列（前 60 条）</h2>
<table><thead><tr><th>path</th><th>label</th><th>score_ng</th><th>decision</th><th>ms</th></tr></thead><tbody>{review_html or '<tr><td colspan="5" class="muted">无</td></tr>'}</tbody></table>
<h2>按缺陷类型</h2>
<table><thead><tr><th>defect_type</th><th>n</th><th>OK</th><th>NG</th><th>mean score</th><th>recall NG</th></tr></thead><tbody>{type_html or '<tr><td colspan="6" class="muted">无</td></tr>'}</tbody></table>
<h2>错误样本（有标签时，按离阈值距离排序，前 30 条）</h2>
<table><thead><tr><th>path</th><th>true</th><th>score_ng</th><th>decision</th></tr></thead><tbody>{error_html or '<tr><td colspan="4" class="muted">无</td></tr>'}</tbody></table>
<p class="muted">这是域外评估（现场图或公开数据集），不是产线验收；样本少或跨域时不要据此承诺精度。</p>
</body></html>"""


def _by_defect_type(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        name = (r.get("defect_type") or "").strip() or "(未标注)"
        groups.setdefault(name, []).append(r)
    out: dict[str, Any] = {}
    for name in sorted(groups):
        group = groups[name]
        ngs = [r for r in group if r["label"] == "NG"]
        out[name] = {
            "n": len(group),
            "ok": sum(1 for r in group if r["label"] == "OK"),
            "ng": len(ngs),
            "score_summary": _score_summary([r["score_ng"] for r in group]),
            "recall_ng": (round(sum(1 for r in ngs if r["pred_ng"] == 1) / len(ngs), 4)
                          if ngs else None),
        }
    return out


def run(args: argparse.Namespace) -> int:
    images = Path(args.images)
    if not images.exists():
        raise SystemExit(f"图片目录不存在：{images}")
    paths = _discover(images)
    if not paths:
        raise SystemExit(f"没有找到图片：{images}")
    labels = _load_labels(Path(args.labels), images) if args.labels else {}
    model = AOIModel(args.model, args.policy, args.threshold, args.review_low)
    rows: list[dict[str, Any]] = []
    started = time.time()
    for i, p in enumerate(paths, 1):
        rel = str(p.relative_to(images)).replace("\\", "/")
        item = labels.get(rel, {})
        label = item.get("label") or (_infer_dir_label(p, images) if args.infer_dir_labels else None)
        try:
            result = model.predict(p.read_bytes(), image_id=rel, metadata={"path": rel})
        except Exception as exc:
            rows.append({"path": rel, "label": label, "error": str(exc)})
            continue
        score = float(result["score_ng"])
        pred_ng = int(score >= model.threshold)
        correct = None if label not in {"OK", "NG"} else (pred_ng == (1 if label == "NG" else 0))
        rows.append({
            "path": rel,
            "label": label or "",
            "score_ng": score,
            "pred_ng": pred_ng,
            "decision": result["decision"],
            "binary": result["binary"],
            "correct": correct,
            "latency_ms": result["latency_ms"],
            "width": result["image_width"],
            "height": result["image_height"],
            "defect_type": item.get("defect_type", ""),
            "lot": item.get("lot", ""),
            "shift": item.get("shift", ""),
            "product": item.get("product", ""),
        })
        if i % 50 == 0:
            print(f"[{i}/{len(paths)}] {rel} score={score:.4f} {result['decision']}", flush=True)

    labeled_rows = [r for r in rows if r.get("label") in {"OK", "NG"}]
    y_true = [1 if r["label"] == "NG" else 0 for r in labeled_rows]
    y_pred = [int(r["pred_ng"]) for r in labeled_rows]
    probs = [r["score_ng"] for r in labeled_rows]
    metrics = _binary_metrics(y_true, y_pred, probs) if labeled_rows else None
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "dataset_name": getattr(args, "dataset_name", None) or images.name,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "images_root": str(images.resolve()),
        "images": len(rows),
        "labeled": len(labeled_rows),
        "failed": sum(1 for r in rows if r.get("error")),
        "threshold": model.threshold,
        "review_low": model.review_low,
        "model": str(model.model_path),
        "model_version": model.version,
        "elapsed_s": round(time.time() - started, 2),
        "metrics": metrics,
        "decision_counts": dict(Counter(r["decision"] for r in rows if r.get("decision"))),
        "label_counts": dict(Counter(r["label"] for r in labeled_rows)),
        "score_summary": _score_summary([r["score_ng"] for r in rows if "score_ng" in r]),
        "score_summary_by_label": {
            label: _score_summary([r["score_ng"] for r in labeled_rows if r["label"] == label])
            for label in ("OK", "NG")
        },
        "best_f1": _best_f1(rows),
        "by_defect_type": _by_defect_type(labeled_rows, model.threshold),
        "errors": [r for r in rows if r.get("error")][:50],
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "field_eval.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    fieldnames = ["path", "label", "score_ng", "pred_ng", "decision", "binary", "correct",
                  "latency_ms", "width", "height", "defect_type", "lot", "shift", "product"]
    with (out / "field_eval.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    png = out / "field_eval.png"
    labels_present = bool(labeled_rows)
    if _plot([r for r in rows if "score_ng" in r], labels_present, png):
        (out / "field_eval.html").write_text(_html_report(payload, rows, png), encoding="utf-8")
    else:
        (out / "field_eval.html").write_text(_html_report(payload, rows, None), encoding="utf-8")
    print(json.dumps({
        "images": payload["images"],
        "labeled": payload["labeled"],
        "failed": payload["failed"],
        "threshold": payload["threshold"],
        "metrics": metrics,
        "best_f1": payload["best_f1"],
        "out": str(out),
    }, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="现场相机图域外评估（不训练）")
    parser.add_argument("--images", required=True)
    parser.add_argument("--labels", default=None, help="CSV: path,label[,defect_type,lot,shift,product]")
    parser.add_argument("--out", default="out/ai/field_eval")
    parser.add_argument("--dataset-name", default=None, help="报告里的数据集名称")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--review-low", type=float, default=None)
    parser.add_argument("--infer-dir-labels", action="store_true",
                        help="没有 labels.csv 时，按父目录 OK/NG 推断标签")
    args = parser.parse_args()
    if args.threshold is not None and not math.isfinite(args.threshold):
        raise SystemExit("threshold 非法")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
