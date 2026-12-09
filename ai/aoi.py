"""魔搭 SMT 炉前 AOI 数据集：下载、分层抽样与 VLM 零样本评估。"""
from __future__ import annotations

import argparse
import base64
import json
import random
from pathlib import Path

from .client import ModelScopeClient, ModelScopeError
from .config import AOI_DIR, AOI_REPO, OUT, VLM_MODEL, api_key

PROMPT = """这是 SMT 产线炉前 AOI 的元件局部图。请判断贴装状态。
只输出 JSON：{"label":"OK" 或 "NG","confidence":0到1,"defect":"无/偏移/立碑/缺件/异物/连锡/其他","reason":"一句话"}
不要输出 Markdown。"""


def download(dest: Path = AOI_DIR) -> Path:
    from modelscope.hub.snapshot_download import dataset_snapshot_download
    dest.mkdir(parents=True, exist_ok=True)
    dataset_snapshot_download(AOI_REPO, allow_patterns=["README.md", "*.jpg"],
                              local_dir=str(dest))
    return dest


def collect(dest: Path = AOI_DIR) -> list[dict]:
    items = []
    for label, sub in (("OK", "炉前AOI_OK"), ("NG", "炉前AOI_NG")):
        for p in sorted((dest / sub).rglob("*.jpg")):
            items.append({"path": p, "label": label})
    return items


def balanced_sample(items: list[dict], limit: int = 12, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    per = max(1, limit // 2)
    out = []
    for label in ("OK", "NG"):
        pool = [x for x in items if x["label"] == label]
        out += rng.sample(pool, min(per, len(pool)))
    rng.shuffle(out)
    return out


def _metrics(rows: list[dict]) -> dict:
    tp = sum(r["pred"] == "NG" and r["label"] == "NG" for r in rows)
    tn = sum(r["pred"] == "OK" and r["label"] == "OK" for r in rows)
    fp = sum(r["pred"] == "NG" and r["label"] == "OK" for r in rows)
    fn = sum(r["pred"] == "OK" and r["label"] == "NG" for r in rows)
    n = max(1, len(rows))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"n": len(rows), "accuracy": round((tp + tn) / n, 3),
            "precision_ng": round(precision, 3), "recall_ng": round(recall, 3),
            "f1_ng": round(f1, 3), "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn}}


def evaluate(limit: int = 12, client: ModelScopeClient | None = None,
             model: str = VLM_MODEL, dest: Path = AOI_DIR) -> dict:
    if not api_key():
        raise RuntimeError("缺少 MODELSCOPE_API_KEY，无法做视觉评估")
    client = client or ModelScopeClient()
    samples = balanced_sample(collect(dest), limit=limit)
    rows, errors = [], []
    for i, s in enumerate(samples, 1):
        try:
            pred, chat = client.vision_json(s["path"], PROMPT, model=model)
            label = str(pred.get("label", "")).upper()
            if label not in ("OK", "NG"):
                raise ValueError(f"非法 label: {label}")
            rows.append({"file": s["path"].name, "label": s["label"], "pred": label,
                         "confidence": round(float(pred.get("confidence", 0)), 3),
                         "defect": str(pred.get("defect", ""))[:20],
                         "reason": str(pred.get("reason", ""))[:120],
                         "latency_s": round(chat.latency_s, 2),
                         "path": str(s["path"])})
        except (ModelScopeError, ValueError, TypeError) as exc:
            errors.append({"file": s["path"].name, "error": str(exc)[:160]})
        print(f"  [{i}/{len(samples)}] {s['label']} -> {rows[-1]['pred'] if rows and rows[-1]['file']==s['path'].name else 'ERR'}")
    result = {"repo": AOI_REPO, "model": model, "prompt": PROMPT,
              "metrics": _metrics(rows), "rows": rows, "errors": errors,
              "note": "零样本冒烟评估，仅验证数据/模型链路，不代表工业精度。"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "aoi_eval.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    return result


def thumb(path: str) -> str:
    data = Path(path).read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--model", default=VLM_MODEL)
    args = ap.parse_args()
    if args.download:
        print("downloaded ->", download())
    res = evaluate(args.limit, model=args.model)
    print(json.dumps(res["metrics"], ensure_ascii=False))
    print("->", OUT / "aoi_eval.json")


if __name__ == "__main__":
    main()
