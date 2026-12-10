"""把 SolDef_AI 的 polygon 标注裁成元件 ROI，供 AOI 域外评估使用。

SolDef_AI 原始图是 2560×1440 的整板/多视角图，不能直接喂给近距离焊点
分类器。这里按 Labeled/*.json 的 polygon 外接框裁切，并把 6 类标签折叠成
二分类：good → OK；no_good / exc_solder / poor_solder / spike → NG。

用法：
    python -m ai.aoi_soldef_roi \
        --dataset-root /path/to/SolDef_AI \
        --out /tmp/soldef_roi

输出：
    images/*.jpg      671 个 ROI 裁图
    labels.csv        path,label,defect_type,source,bbox,crop_w,crop_h
    meta.json         数据集来源、许可、计数

注意：SolDef_AI 是 GPL-3.0，仅用于研究复现；不要把它当作产线数据。
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image

DEFECT_LABELS = {"no_good", "exc_solder", "poor_solder", "spike"}
SOURCE_URL = "https://www.kaggle.com/datasets/mauriziocalabrese/soldef-ai-pcb-dataset-for-defect-detection"
PAPER_URL = "https://doi.org/10.3390/jmmp8030117"


def _find_labeled(root: Path) -> Path:
    candidates = [root / "Labeled", root / "SolDef_AI" / "Labeled", root]
    for candidate in candidates:
        if candidate.is_dir() and list(candidate.glob("*.json")):
            return candidate
    raise SystemExit(f"找不到 Labeled/*.json：{root}")


def _crop_box(points: list[list[float]], width: int, height: int, margin: float) -> tuple[int, int, int, int] | None:
    if len(points) < 3:
        return None
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    bw, bh = x1 - x0, y1 - y0
    if bw < 8 or bh < 8:
        return None
    mx, my = max(6.0, bw * margin), max(6.0, bh * margin)
    return (
        max(0, int(x0 - mx)),
        max(0, int(y0 - my)),
        min(width, int(x1 + mx)),
        min(height, int(y1 + my)),
    )


def build(dataset_root: Path, out: Path, margin: float = 0.18, quality: int = 95) -> dict[str, Any]:
    labeled = _find_labeled(dataset_root)
    images_dir = out / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    type_counts: Counter[str] = Counter()
    images = 0
    skipped = 0

    for json_path in sorted(labeled.glob("*.json")):
        image_path = json_path.with_suffix(".jpg")
        if not image_path.exists():
            continue
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        with Image.open(image_path) as source:
            image = source.convert("RGB")
        images += 1
        for index, shape in enumerate(payload.get("shapes") or []):
            label = str(shape.get("label") or "")
            box = _crop_box(shape.get("points") or [], image.width, image.height, margin)
            if box is None:
                skipped += 1
                continue
            crop = image.crop(box)
            name = f"{json_path.stem}__s{index:03d}.jpg"
            crop.save(images_dir / name, quality=quality)
            binary = "OK" if label == "good" else "NG"
            type_counts[label] += 1
            rows.append({
                "path": name,
                "label": binary,
                "defect_type": label,
                "source": image_path.name,
                "bbox": ",".join(str(v) for v in box),
                "crop_w": crop.width,
                "crop_h": crop.height,
            })

    with (out / "labels.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["path", "label", "defect_type", "source", "bbox", "crop_w", "crop_h"])
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(row["label"] for row in rows)
    meta = {
        "dataset": "SolDef_AI",
        "source": SOURCE_URL,
        "paper": PAPER_URL,
        "license": "GPL-3.0",
        "note": "仅用于公开数据研究复现；不是产线数据，不能当产线精度。",
        "labeled_images": images,
        "roi_crops": len(rows),
        "ok": counts.get("OK", 0),
        "ng": counts.get("NG", 0),
        "defect_counts": dict(type_counts),
        "skipped_shapes": skipped,
        "margin": margin,
        "crop_rule": "polygon 外接框 + 18% 边距，原图 2560×1440",
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="把 SolDef_AI polygon 标注裁成 AOI ROI")
    parser.add_argument("--dataset-root", required=True, type=Path, help="SolDef_AI 根目录或 Labeled 目录")
    parser.add_argument("--out", required=True, type=Path, help="输出目录")
    parser.add_argument("--margin", type=float, default=0.18, help="polygon 外接框扩展比例，默认 0.18")
    parser.add_argument("--quality", type=int, default=95, help="JPEG 质量，默认 95")
    args = parser.parse_args()
    meta = build(args.dataset_root, args.out, args.margin, args.quality)
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
