"""最小 OpenAI 兼容客户端（标准库），支持魔搭 ModelScope 与硅基流动。

默认端点：https://api-inference.modelscope.cn/v1
切换硅基流动：provider="siliconflow"，端点 https://api.siliconflow.cn/v1
"""
from __future__ import annotations

import base64
import http.client
import json
import mimetypes
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import api_key, provider_name, provider_spec


class MissingAPIKey(RuntimeError):
    pass


class ModelScopeError(RuntimeError):
    pass


class InvalidJSON(ModelScopeError):
    pass


@dataclass
class ChatResult:
    content: str
    model: str
    latency_s: float
    usage: dict = field(default_factory=dict)
    reasoning: str = ""
    raw: dict = field(default_factory=dict)


Transport = Callable[[str, dict, dict], dict]


def _default_transport(url: str, headers: dict, payload: dict, timeout: float = 300.0) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read(400).decode("utf-8", "ignore")
        raise ModelScopeError(f"HTTP {exc.code}: {body[:300]}") from None
    except urllib.error.URLError as exc:
        raise ModelScopeError(f"网络错误: {exc.reason}") from None
    except (http.client.HTTPException, TimeoutError, ConnectionError) as exc:
        raise ModelScopeError(f"网络中断: {type(exc).__name__}") from None


def extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise InvalidJSON("响应中没有 JSON 对象")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise InvalidJSON(f"JSON 解析失败: {exc}") from None


class ModelScopeClient:
    """兼容旧名字；实际是 OpenAI 兼容客户端，provider 决定端点与默认模型。"""

    def __init__(self, key: str | None = None, transport: Transport | None = None,
                 base_url: str | None = None, provider: str | None = None):
        self.provider = provider_name(provider)
        self.spec = provider_spec(self.provider)
        self.label = self.spec["label"]
        self.key = api_key(self.provider) if key is None else key
        self.transport = transport or _default_transport
        self.base_url = (base_url or self.spec["base_url"]).rstrip("/")
        self.text_model = self.spec["text_model"]
        self.vlm_model = self.spec["vlm_model"]
        self.vlm_fallback = self.spec["vlm_fallback"]

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _post(self, payload: dict) -> dict:
        if not self.key:
            raise MissingAPIKey(
                f"未配置 {self.label} API Key（{self.spec['key_env']} 或 {self.spec['key_paths'][0]}）")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        return self.transport(self.endpoint, headers, payload)

    def chat(self, messages: list[dict], model: str | None = None, temperature: float = 0.0,
             max_tokens: int = 900, extra: dict | None = None) -> ChatResult:
        model = model or self.text_model
        payload = {"model": model, "messages": messages, "temperature": temperature,
                   "max_tokens": max_tokens}
        if extra:
            payload.update(extra)
        t0 = time.perf_counter()
        data = self._post(payload)
        latency = time.perf_counter() - t0
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError):
            raise ModelScopeError(f"响应结构异常: {str(data)[:200]}") from None
        return ChatResult(content=msg.get("content") or "", model=model, latency_s=latency,
                          usage=data.get("usage", {}), reasoning=msg.get("reasoning_content") or "",
                          raw=data)

    def chat_json(self, messages: list[dict], model: str | None = None,
                  max_tokens: int = 800, extra: dict | None = None) -> tuple[dict, ChatResult]:
        result = self.chat(messages, model=model, max_tokens=max_tokens, extra=extra)
        try:
            return extract_json(result.content), result
        except InvalidJSON:
            repair = messages + [
                {"role": "assistant", "content": result.content[:1200]},
                {"role": "user", "content": "只输出合法 JSON，不要 Markdown，不要解释。"},
            ]
            result = self.chat(repair, model=model, max_tokens=max_tokens, temperature=0.0,
                               extra=extra)
            return extract_json(result.content), result

    def vision_json(self, image_path: str | Path, prompt: str,
                    model: str | None = None, max_tokens: int = 500,
                    extra: dict | None = None) -> tuple[dict, ChatResult]:
        path = Path(image_path)
        mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        content = [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            {"type": "text", "text": prompt},
        ]
        return self.chat_json([{"role": "user", "content": content}], model=model or self.vlm_model,
                              max_tokens=max_tokens, extra=extra)
