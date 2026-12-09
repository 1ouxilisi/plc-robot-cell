"""AI 层配置：模型、路径与 API Key 解析（不在日志中输出密钥）。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "ai"
DATA = ROOT / "data" / "modelscope"

TEXT_MODEL = os.environ.get("MODELSCOPE_TEXT_MODEL", "Qwen/Qwen3.5-27B")
VLM_MODEL = os.environ.get("MODELSCOPE_VLM_MODEL", "OpenGVLab/InternVL3_5-241B-A28B")
VLM_FALLBACK_MODEL = os.environ.get("MODELSCOPE_VLM_FALLBACK", "Qwen/Qwen3.5-122B-A10B")
BASE_URL = os.environ.get("MODELSCOPE_BASE_URL", "https://api-inference.modelscope.cn/v1")

AOI_REPO = "mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset"
AOI_DIR = DATA / "aoi"


def api_key() -> str | None:
    """按 环境变量 → ~/.modelscope/api_key → 项目 .modelscope_key 查找。"""
    env = os.environ.get("MODELSCOPE_API_KEY", "").strip()
    if env:
        return env
    for path in (Path.home() / ".modelscope" / "api_key", ROOT / ".modelscope_key"):
        try:
            key = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if key:
            return key
    return None


def has_key() -> bool:
    return bool(api_key())
