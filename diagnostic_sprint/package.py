"""把一次 sprint 的五个交付文件打成一个客户 zip。"""
from __future__ import annotations

import zipfile
from pathlib import Path

DELIVERABLE_KEYS = ("conclusion_pdf", "data_pdf", "trail_json", "recompute_py", "readme_md")


def build_zip(client_code: str, paths: dict, out_dir: str | Path) -> str:
    out = Path(out_dir)
    target = out / f"{client_code}-诊断包.zip"
    missing = [k for k in DELIVERABLE_KEYS if not Path(paths[k]).exists()]
    if missing:
        raise FileNotFoundError(f"交付文件缺失: {', '.join(missing)}")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for key in DELIVERABLE_KEYS:
            src = Path(paths[key])
            zf.write(src, arcname=f"{client_code}/{src.name}")
    return str(target)
