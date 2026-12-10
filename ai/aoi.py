"""魔搭 SMT 炉前 AOI 数据集：下载、分层抽样与 VLM 零样本评估。"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import tempfile
from pathlib import Path

from .client import ModelScopeClient, ModelScopeError
from .config import AOI_DIR, AOI_REPO, DATA, OUT, has_key, provider_name

PROMPT = """这是 SMT 产线炉前 AOI 的元件局部图。请判断贴装状态。
只输出 JSON：{"label":"OK" 或 "NG","confidence":0到1,"defect":"无/偏移/立碑/缺件/异物/连锡/其他","reason":"一句话"}
不要输出 Markdown。"""


def download(dest: Path = AOI_DIR) -> Path:
    from modelscope.hub.snapshot_download import dataset_snapshot_download
    dest.mkdir(parents=True, exist_ok=True)
    dataset_snapshot_download(AOI_REPO,
                              allow_patterns=["README.md", "炉前AOI_OK/**", "炉前NG图片/**"],
                              local_dir=str(dest))
    return dest


def _sha256(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect(dest: Path = AOI_DIR) -> list[dict]:
    """按真实 NG 图哈希重建标签，避免旧 OK/NG 目录同图异标。

    优先使用 ``dest/炉前AOI_OK`` 的混合图 + ``data/modelscope/aoi_ng``
    的真实 NG 清单；下载目录里没有单独 NG 时，也接受
    ``dest/炉前NG图片``。只有找不到 NG 清单时才回退旧目录，并打印警告。
    """
    mixed = dest / "炉前AOI_OK"
    ng_dir = DATA / "aoi_ng"
    if not ng_dir.exists():
        ng_dir = dest / "炉前NG图片"
    if mixed.exists() and ng_dir.exists():
        ng_hashes = {_sha256(p) for p in ng_dir.rglob("*.jpg")}
        seen: dict[str, dict] = {}
        for p in sorted(mixed.rglob("*.jpg")):
            h = _sha256(p)
            seen.setdefault(h, {"path": p, "label": "NG" if h in ng_hashes else "OK"})
        return list(seen.values())

    print("[warn] 未找到真实 NG 清单，回退旧 OK/NG 目录；若两目录同图异标，评估无效")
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


def prepare_image(path: str | Path, size: tuple[int, int] = (420, 236)) -> Path:
    """把 105×59 的元件裁切图放大并轻提对比度，提升小图零样本识别。"""
    try:
        from PIL import Image, ImageEnhance
    except ImportError:
        return Path(path)
    im = Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
    im = ImageEnhance.Contrast(im).enhance(1.15)
    fd, name = tempfile.mkstemp(prefix="aoi_", suffix=".jpg")
    os.close(fd)
    im.save(name, quality=95)
    return Path(name)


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
             model: str | None = None, fallback_model: str | None = None,
             dest: Path = AOI_DIR, provider: str | None = None) -> dict:
    provider = client.provider if client is not None else provider_name(provider)
    key_present = bool(client.key) if client is not None else has_key(provider)
    if not key_present:
        raise RuntimeError(f"缺少 {provider.upper()} API Key，无法做视觉评估")
    client = client or ModelScopeClient(provider=provider)
    model = model or client.vlm_model
    if fallback_model is None:
        fallback_model = client.vlm_fallback
    samples = balanced_sample(collect(dest), limit=limit)
    rows, errors = [], []
    active_model = model
    fallback_reason = None
    for i, s in enumerate(samples, 1):
        pred = chat = None
        prepared = prepare_image(s["path"])
        try:
            pred, chat = client.vision_json(prepared, PROMPT, model=active_model,
                                            extra={"enable_thinking": False})
        except (ModelScopeError, ValueError, TypeError) as exc:
            if fallback_model and active_model != fallback_model:
                fallback_reason = str(exc)[:200]
                active_model = fallback_model
                print(f"  primary model failed, fallback -> {active_model}: {fallback_reason[:80]}")
                try:
                    pred, chat = client.vision_json(prepared, PROMPT, model=active_model,
                                            extra={"enable_thinking": False})
                except (ModelScopeError, ValueError, TypeError) as exc2:
                    errors.append({"file": s["path"].name, "error": str(exc2)[:160]})
                    print(f"  [{i}/{len(samples)}] {s['label']} -> ERR")
                    continue
            else:
                errors.append({"file": s["path"].name, "error": str(exc)[:160]})
                print(f"  [{i}/{len(samples)}] {s['label']} -> ERR")
                continue
        try:
            label = str(pred.get("label", "")).upper()
            if label not in ("OK", "NG"):
                raise ValueError(f"非法 label: {label}")
            rows.append({"file": s["path"].name, "label": s["label"], "pred": label,
                         "confidence": round(float(pred.get("confidence", 0)), 3),
                         "defect": str(pred.get("defect", ""))[:20],
                         "reason": str(pred.get("reason", ""))[:120],
                         "latency_s": round(chat.latency_s, 2),
                         "path": str(s["path"])})
            print(f"  [{i}/{len(samples)}] {s['label']} -> {label}")
        except (ValueError, TypeError) as exc:
            errors.append({"file": s["path"].name, "error": str(exc)[:160]})
            print(f"  [{i}/{len(samples)}] {s['label']} -> ERR")
        finally:
            if prepared != Path(s["path"]):
                prepared.unlink(missing_ok=True)
    result = {"repo": AOI_REPO, "provider": provider, "model": active_model,
              "model_primary": model, "fallback_reason": fallback_reason, "prompt": PROMPT,
              "metrics": _metrics(rows), "rows": rows, "errors": errors,
              "note": "零样本冒烟评估：105×59 原图放大到 420×236；仅验证数据/模型链路，不代表工业精度。"}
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
    ap.add_argument("--model", default=None)
    ap.add_argument("--fallback-model", default=None)
    ap.add_argument("--provider", choices=("modelscope", "siliconflow"), default=None)
    args = ap.parse_args()
    if args.download:
        print("downloaded ->", download())
    res = evaluate(args.limit, model=args.model, fallback_model=args.fallback_model,
                   provider=args.provider)
    print(json.dumps(res["metrics"], ensure_ascii=False))
    print("->", OUT / "aoi_eval.json")


if __name__ == "__main__":
    main()
