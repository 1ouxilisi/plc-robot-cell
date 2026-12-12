"""三数诊断的只读 HTTP 契约：把 diagnostic_entry.diagnose 暴露成可调用 API。

不新增计算：参数校验后调用同一个 diagnose()；返回 JSON + 可分享链接。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping

from .diagnostic_entry import diagnose

SCHEMA = "plc-scara/diagnose/1.0"
OPENAPI_VERSION = "3.1.0"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "industry40"

LIMITS = {
    "demand": (1000.0, 10000.0, 5100.0),
    "margin": (0.1, 20.0, 3.0),
    "setup": (1.0, 60.0, 10.0),
}


class DiagnosticParamError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def _number(query: Mapping[str, list[str]], key: str) -> float:
    lo, hi, default = LIMITS[key]
    raw = query.get(key, [str(default)])[0]
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise DiagnosticParamError(key, f"{key} must be a number")
    if not lo <= value <= hi:
        raise DiagnosticParamError(key, f"{key} must be between {lo:g} and {hi:g}")
    return value


def build_diagnostic_response(query: Mapping[str, list[str]]) -> dict:
    demand = _number(query, "demand")
    margin = _number(query, "margin")
    setup = _number(query, "setup")
    r = diagnose(demand, margin, setup)
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "request": {"demand": demand, "margin": margin, "setup": setup},
        "headline": r["headline"],
        "verdict": r["verdict"],
        "gap_pcs": r["gap_pcs"],
        "annual_lost_contribution_cny": r["annual_lost_contribution_cny"],
        "top_action": r["top_action"],
        "thresholds": r["thresholds"],
        "risks": r["risks"],
        "next_30d": r["next_30d"],
        "share_url": f"diagnostic_entry.html?{r['share_query']}",
    }


def build_openapi() -> dict:
    return {
        "openapi": OPENAPI_VERSION,
        "info": {
            "title": "PLC x SCARA decision API",
            "version": "1.0",
            "description": "Read-only endpoints for the design-stage simulation case. "
                           "No auth; no write operations.",
        },
        "paths": {
            "/healthz": {"get": {"summary": "Liveness", "responses": {"200": {"description": "ok"}}}},
            "/api/v1/diagnose": {
                "get": {
                    "summary": "Three-number diagnosis",
                    "parameters": [
                        {"name": "demand", "in": "query", "schema": {"type": "number", "default": 5100,
                                                                      "minimum": 1000, "maximum": 10000}},
                        {"name": "margin", "in": "query", "schema": {"type": "number", "default": 3.0,
                                                                      "minimum": 0.1, "maximum": 20}},
                        {"name": "setup", "in": "query", "schema": {"type": "number", "default": 10,
                                                                     "minimum": 1, "maximum": 60}},
                    ],
                    "responses": {
                        "200": {"description": "Diagnosis",
                                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Diagnosis"}}}},
                        "400": {"description": "Invalid parameter"},
                    },
                }
            },
            "/api/v1/mainline": {"get": {"summary": "12-page mainline data", "responses": {"200": {"description": "ok"}}}},
            "/api/v1/recompute": {"get": {"summary": "Cross-industry recompute", "responses": {"200": {"description": "ok"}}}},
            "/api/v1/audit": {"get": {"summary": "Delivery audit", "responses": {"200": {"description": "ok"}}}},
            "/api/v1/parameters": {"get": {"summary": "Parameter ledger", "responses": {"200": {"description": "ok"}}}},
        },
        "components": {
            "schemas": {
                "Diagnosis": {
                    "type": "object",
                    "required": ["schema", "request", "headline", "gap_pcs", "top_action"],
                    "properties": {
                        "schema": {"type": "string"},
                        "request": {"type": "object"},
                        "headline": {"type": "string"},
                        "gap_pcs": {"type": "number"},
                        "top_action": {"type": "object"},
                        "share_url": {"type": "string"},
                    },
                }
            }
        },
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>三数诊断 API · 让 Agent 直接调用</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:980px;margin:0 auto;padding:0 22px}
.hero{padding:52px 0 26px;background:radial-gradient(800px 380px at 12% -10%,#15365c 0%,transparent 62%)}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:35px;line-height:1.22;margin:10px 0 10px;letter-spacing:-.4px}
.lead{color:#a9bfd6;font-size:15px;max-width:760px}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
pre{background:#0a1422;border:1px solid #1d314a;border-radius:10px;padding:14px;overflow:auto;font-size:13px;color:#cfe3fa}
.btn{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:9px;padding:10px 15px;font-size:13.5px;margin:14px 8px 0 0}
.btn.ghost{background:#101d30;border:1px solid #27476b;color:#cfe3fa}
section{padding:26px 0;border-top:1px solid #16263a}h2{font-size:21px;margin:0 0 8px}
.sub{color:#8ea5bf;font-size:13px;margin-bottom:12px}
table{width:100%;border-collapse:collapse;font-size:13px}th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:14px}
</style></head><body>
<div class="hero"><div class="wrap">
<div class="eyebrow">PLC x SCARA / DIAGNOSTIC API v48</div>
<h1>三个数，一个 URL</h1>
<div class="lead">把需求、毛利、换型填进 query，直接拿到“先改哪件事、回本多久、30 天做什么”。同一个 diagnose()，不另写一套口径。</div>
<a class="btn" href="diagnostic_entry.html">打开交互版</a>
<a class="btn ghost" href="mainline.html">回到 12 页主线</a>
</div></div>
<div class="wrap"><section><h2>请求</h2><div class="sub">GET，只读，无鉴权；参数范围固定，越界返回 400。</div>
<pre>curl "http://127.0.0.1:8770/api/v1/diagnose?demand=5500&amp;margin=2&amp;setup=8"</pre>
</section>
<section><h2>响应字段</h2>
<table><tr><th>字段</th><th>含义</th></tr>{fields}</table>
<div class="note">完整契约：<code>/api/v1/openapi.json</code>；示例响应：<code>out/industry40/diagnose_sample.json</code>。</div>
</section>
<section><h2>四个预设的返回</h2>
<table><tr><th>预设</th><th>需求</th><th>毛利</th><th>换型</th><th>缺口</th><th>第一动作</th><th>回本</th></tr>{presets}</table>
</section></div>
</body></html>"""


def render_api_html(sample: dict, openapi: dict) -> str:
    fields = [
        ("schema", "响应版本"), ("request", "回显三个输入"), ("headline", "一句话结论"),
        ("gap_pcs", "缺口件/班"), ("top_action", "第一动作（key/label/payback）"),
        ("risks", "风险清单"), ("next_30d", "30 天动作"), ("share_url", "可分享的诊断页链接"),
    ]
    rows = "".join(f"<tr><td><code>{k}</code></td><td>{v}</td></tr>" for k, v in fields)
    presets = []
    for p in (
        {"label": "3C 装配", "demand": 5100, "margin": 3.0, "setup": 10},
        {"label": "汽车零部件", "demand": 6000, "margin": 4.5, "setup": 12},
        {"label": "食品包装", "demand": 5500, "margin": 2.0, "setup": 8},
        {"label": "医药包装", "demand": 5255, "margin": 5.5, "setup": 15},
    ):
        r = diagnose(p["demand"], p["margin"], p["setup"])
        presets.append(f"<tr><td>{p['label']}</td><td>{p['demand']:,}</td><td>{p['margin']:.1f}</td>"
                        f"<td>{p['setup']}</td><td>{r['gap_pcs']:.0f}</td>"
                        f"<td>{html.escape(r['top_action']['label'])}</td>"
                        f"<td>{r['top_action']['payback_months']} 月</td></tr>")
    out = TEMPLATE
    for k, v in {"fields": rows, "presets": "".join(presets)}.items():
        out = out.replace("{" + k + "}", v)
    return out


def write_api(out_dir: Path = DEFAULT_OUT, docs_dir: Path = ROOT / "docs") -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    sample = build_diagnostic_response({"demand": ["5500"], "margin": ["2"], "setup": ["8"]})
    openapi = build_openapi()
    paths = {
        "sample": out_dir / "diagnose_sample.json",
        "html": out_dir / "api.html",
        "openapi": docs_dir / "openapi.json",
    }
    paths["sample"].write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["html"].write_text(render_api_html(sample, openapi), encoding="utf-8")
    paths["openapi"].write_text(json.dumps(openapi, ensure_ascii=False, indent=2), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="diagnostic API artifacts")
    ap.parse_args(list(argv) if argv is not None else None)
    paths = write_api()
    print("[diagnostic-api] GET /api/v1/diagnose")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
