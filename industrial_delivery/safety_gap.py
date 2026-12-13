"""安全生命周期 gap 分析：仿真能证明逻辑，但不能替代安全回路、PL/SIL 与认证。

不是新安全评估：只把 ISO 12100 / ISO 13849 / IEC 62061 的交付要件摊开，
标出“仿真证据”和“真实验收要件”的差距。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/safety-gap/1.0"
OUT = Path("out/delivery/safety_gap")

STAGES = [
    {
        "id": "hazard", "stage": "危险识别", "status": "partial",
        "simulation": "急停、防护门互锁、故障注入场景；能列出夹点/碰撞/误启动路径",
        "requirement": "正式危险清单、任务/工况/人员覆盖、客户现场走查",
        "gap": "没有客户现场危险清单；仿真只覆盖已建模场景",
    },
    {
        "id": "risk", "stage": "风险评估", "status": "gap",
        "simulation": "无正式风险评估；只有 ISO 13855 简化距离计算",
        "requirement": "ISO 12100 风险评估、风险矩阵、剩余风险与告知",
        "gap": "缺正式风险评估报告与客户确认",
    },
    {
        "id": "requirements", "stage": "安全需求 / PL-SIL 目标", "status": "gap",
        "simulation": "未分配 PL/SIL；没有安全功能规格书",
        "requirement": "按风险评估定 PL d / SIL 2 等目标，定义安全功能与响应时间",
        "gap": "目标未定；不能声称达到任何 PL/SIL",
    },
    {
        "id": "design", "stage": "安全设计", "status": "partial",
        "simulation": "软 PLC 急停/互锁；STO/SS1 时序已建模（30/120 ms）；不是安全继电器回路",
        "requirement": "双通道/自检、安全继电器或安全 PLC、STO/SS1、接线与冗余",
        "gap": "缺硬件安全回路、双通道验证、STO 接线",
    },
    {
        "id": "verification", "stage": "安全验证", "status": "partial",
        "simulation": "仿真里能验证逻辑时序、锁存、复位；有 5 个场景",
        "requirement": "PL/SIL 验证、故障注入/共因、响应时间实测、证明测试",
        "gap": "缺硬件在环与实测响应时间；仿真不能替代验证",
    },
    {
        "id": "validation", "stage": "安全确认", "status": "gap",
        "simulation": "无现场确认；没有操作/维护/异常处置演练",
        "requirement": "SAT 安全确认、操作员/维护培训、剩余风险告知",
        "gap": "没有真实现场与客户签字",
    },
    {
        "id": "modification", "stage": "变更管理", "status": "partial",
        "simulation": "Git 提交、参数台账、版本化 PDF；有变更记录",
        "requirement": "MOC 流程、变更风险评估、回归验证、批准记录",
        "gap": "缺客户侧 MOC 与批准链",
    },
    {
        "id": "documentation", "stage": "文档与培训", "status": "partial",
        "simulation": "README、边界卡、参数台账、演示脚本",
        "requirement": "安全手册、接线图、维护手册、培训记录、备件清单",
        "gap": "缺安全手册/接线图/培训签字",
    },
]

STATUS_WEIGHT = {"pass": 1.0, "partial": 0.5, "gap": 0.0}
STATUS_LABEL = {"pass": "已验证", "partial": "部分", "gap": "缺口"}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_safety_gap() -> dict:
    rows = [dict(s) for s in STAGES]
    counts = {"pass": 0, "partial": 0, "gap": 0}
    for r in rows:
        counts[r["status"]] += 1
    hard_gaps = [r["stage"] for r in rows if r["status"] == "gap"]
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "stats": {"total": len(rows), "by_status": counts},
        "stages": rows,
        "hard_gaps": hard_gaps,
        "finding": (
            f"安全生命周期 {len(rows)} 个阶段：{counts['pass']} 个已验证、"
            f"{counts['partial']} 个部分、{counts['gap']} 个缺口。"
            "3 个缺口（风险评估、PL/SIL 目标、安全确认）由客户/第三方关闭，不在本方服务范围。"
        ),
        "boundary": (
            "仿真能证明逻辑时序、锁存、复位和场景覆盖；"
            "不能证明安全回路硬件、响应时间、PL/SIL、现场确认；不能声称达到任何 PL/SIL。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>安全生命周期 gap · 8 个阶段</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:900px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.pass{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.gap{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / SAFETY GAP / V55</div>
<h1>安全生命周期：8 个阶段，哪些不能靠仿真</h1>
<div class="lead">{finding}</div>
<table><tr><th>阶段</th><th>状态</th><th>仿真证据</th><th>交付要件</th><th>缺口</th></tr>{rows}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    rows = "".join(
        f'<tr><td class="name">{html.escape(r["stage"])}</td>'
        f'<td><span class="badge {r["status"]}">{STATUS_LABEL[r["status"]]}</span></td>'
        f'<td>{html.escape(r["simulation"])}</td>'
        f'<td>{html.escape(r["requirement"])}</td>'
        f'<td>{html.escape(r["gap"])}</td></tr>' for r in doc["stages"])
    return (TEMPLATE.replace("{rows}", rows).replace("{finding}", html.escape(doc["finding"]))
            .replace("{boundary}", html.escape(doc["boundary"])))


def write_safety_gap(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "safety_gap.json"
    hp = out / "safety_gap.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="安全生命周期 gap")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_safety_gap()
    paths = write_safety_gap(doc, args.out)
    print(f"[safety_gap] stages={doc['stats']['total']} gaps={len(doc['hard_gaps'])}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
