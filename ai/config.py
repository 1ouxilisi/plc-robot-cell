"""AI 层配置：模型、路径与 API Key 解析（不在日志中输出密钥）。

默认走魔搭 ModelScope；设置 AI_PROVIDER=siliconflow 或启动时传
--provider siliconflow 可切到硅基流动的 OpenAI 兼容端点。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "ai"
DATA = ROOT / "data" / "modelscope"

# 魔搭默认模型
TEXT_MODEL = os.environ.get("MODELSCOPE_TEXT_MODEL", "Qwen/Qwen3.5-27B")
VLM_MODEL = os.environ.get("MODELSCOPE_VLM_MODEL", "OpenGVLab/InternVL3_5-241B-A28B")
VLM_FALLBACK_MODEL = os.environ.get("MODELSCOPE_VLM_FALLBACK", "Qwen/Qwen3.5-122B-A10B")
BASE_URL = os.environ.get("MODELSCOPE_BASE_URL", "https://api-inference.modelscope.cn/v1")

# 硅基流动：文本诊断用 Qwen3.5-27B；AOI 用专用视觉模型 Qwen3-VL-32B-Instruct
SILICONFLOW_BASE_URL = os.environ.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
SILICONFLOW_TEXT_MODEL = os.environ.get("SILICONFLOW_TEXT_MODEL", "Qwen/Qwen3.5-27B")
SILICONFLOW_VLM_MODEL = os.environ.get("SILICONFLOW_VLM_MODEL", "Qwen/Qwen3-VL-32B-Instruct")
SILICONFLOW_VLM_FALLBACK = os.environ.get("SILICONFLOW_VLM_FALLBACK", "").strip() or None

AOI_REPO = "mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset"
AOI_DIR = DATA / "aoi"

PROVIDERS = ("modelscope", "siliconflow")
LIVE_MODES = frozenset(PROVIDERS)


def provider_name(name: str | None = None) -> str:
    value = (name or os.environ.get("AI_PROVIDER") or "modelscope").strip().lower()
    if value not in PROVIDERS:
        raise ValueError(f"未知 AI provider: {value}，可选：{', '.join(PROVIDERS)}")
    return value


def provider_spec(provider: str | None = None) -> dict:
    name = provider_name(provider)
    if name == "siliconflow":
        return {
            "name": name,
            "label": "SiliconFlow",
            "base_url": SILICONFLOW_BASE_URL.rstrip("/"),
            "text_model": SILICONFLOW_TEXT_MODEL,
            "vlm_model": SILICONFLOW_VLM_MODEL,
            "vlm_fallback": SILICONFLOW_VLM_FALLBACK,
            "key_env": "SILICONFLOW_API_KEY",
            "key_paths": (Path.home() / ".siliconflow" / "api_key", ROOT / ".siliconflow_key"),
        }
    return {
        "name": "modelscope",
        "label": "ModelScope",
        "base_url": BASE_URL.rstrip("/"),
        "text_model": TEXT_MODEL,
        "vlm_model": VLM_MODEL,
        "vlm_fallback": VLM_FALLBACK_MODEL,
        "key_env": "MODELSCOPE_API_KEY",
        "key_paths": (Path.home() / ".modelscope" / "api_key", ROOT / ".modelscope_key"),
    }


def base_url(provider: str | None = None) -> str:
    return provider_spec(provider)["base_url"]


def api_key(provider: str | None = None) -> str | None:
    """按 环境变量 → 用户目录 → 项目文件 查找；不打印密钥内容。"""
    spec = provider_spec(provider)
    env = os.environ.get(spec["key_env"], "").strip()
    if env:
        return env
    for path in spec["key_paths"]:
        try:
            key = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if key:
            return key
    return None


def has_key(provider: str | None = None) -> bool:
    return bool(api_key(provider))
