"""参数台账：把案例里真正会影响结论的假设，连同来源和敏感边界摊开。

不是新计算：数值来自现有模块常量、600 s baseline 与已落盘的敏感性结果。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

SCHEMA = "plc-scara/parameter-ledger/1.0"

# id, 参数, 值, 单位, 类型, 用在哪, 敏感边界
PARAMETERS = [
    ("demand", "需求", "5,100", "件/班", "演示参数", "诊断/总控台/复算",
     "4,919 件是单台可行线；5,255 件是第二台 24 个月线"),
    ("margin", "单件毛利", "3.0", "元/件", "演示参数", "产能回收/诊断",
     "食品 2.0→20.5 个月；3.0→13.2 个月"),
    ("setup", "换型时间", "10", "min", "演示参数", "排产/最小批量",
     "10 min→最小批量 143 件；压到 5 min 单台可行"),
    ("shift", "班次时长", "480", "min", "项目假设", "可用产能/人员交接",
     "整班 480 min；可用 384 min"),
    ("downtime", "计划停机", "96（20+36+20+20）", "min/班", "项目假设", "TEEP/产能",
     "每压 12.6 min，多 180 件/班"),
    ("available", "可用产能", "384", "min/班", "推导值", "排产/回收期",
     "5,100 件需 396.6 min，超 12.6 min"),
    ("performance", "性能率", "97.6", "%", "仿真结果", "OEE/产能",
     "baseline 97.6%；600 s 性能损失 13.13 s"),
    ("fpy", "一次通过率", "97.9", "%", "仿真结果", "良品口径/质量门",
     "5,100 良品需投 5,218 件"),
    ("fault_rate", "故障率", "0.4", "%/循环", "演示参数", "baseline/故障场景",
     "baseline 2 次/600 s；fault_storm 5 次"),
    ("defect_rate", "不良率", "1.8", "%", "演示参数", "质量/OEE",
     "PLATE-01 1.8%；PLATE-02 2.4%"),
    ("second_capex", "第二台 capex", "450,000", "元", "演示参数", "第二台回收期",
     "5,100 件需求下 49.7 个月"),
    ("second_maint", "第二台维护", "27,000", "元/年", "演示参数", "第二台回收期",
     "已计入 49.7 个月回收期"),
    ("days", "年工作天", "250", "天/年", "项目假设", "年化收益/回收期",
     "年化口径；不是客户合同"),
    ("handover", "班中交接", "10 min @ 240 min", "—", "演示参数", "人员班次/多交接窗",
     "单窗 389.7 min；三窗 409.7 / 延 14.0"),
    ("min_batch", "最小批量", "≈143", "件", "推导值", "换型经济性",
     "14.3×setup；低于门槛的小单不经济"),
    ("aoi_unique", "AOI 唯一图", "626（569 OK / 57 NG）", "张", "公开数据", "AOI 评估/质量门",
     "仅作复核辅助，不是产线精度"),
    ("aql", "AQL", "1.0", "—", "演示假设", "来料抽检",
     "1% 不良时接收 95.3%，每批漏 10.7"),
    ("safety_distance", "安全距离", "342（围栏 600）", "mm", "标准公式（简化）", "安全评估",
     "ISO 13855 简化；未做第三方认证"),
    ("sim_window", "验收窗口", "600 / seed=7", "s", "验收配置", "baseline/场景对比",
     "600 s 产出 143 件；不是 8 小时"),
    ("joint_speed", "最大关节速度", "271（限值 540）", "°/s", "仿真结果", "运动/安全",
     "271 < 540；力矩 71% 限值"),
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_ledger() -> dict:
    rows = []
    for pid, name, value, unit, kind, used_in, sensitivity in PARAMETERS:
        rows.append({
            "id": pid, "name": name, "value": value, "unit": unit,
            "type": kind, "used_in": used_in, "sensitivity": sensitivity,
        })
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["type"]] = counts.get(r["type"], 0) + 1
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "stats": {"total": len(rows), "by_type": counts},
        "positioning": (
            "设计期仿真的参数台账：区分演示参数、项目假设、仿真结果、公开数据与标准公式；"
            "不把演示值写成现场承诺。"
        ),
        "parameters": rows,
        "finding": (
            "真正会改变结论的是需求、毛利、换型、第二台 capex 与计划停机；"
            "其余是边界条件。演示值没有客户数据背书，复现时请换成自己的数。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>参数台账 · 哪些是演示值</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:860px}
.stats{display:flex;gap:22px;margin:20px 0 8px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px;position:sticky;top:0}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}td.value{color:#ffd166;white-space:nowrap}
.badge{display:inline-block;border:1px solid #2a4b70;border-radius:999px;padding:1px 7px;font-size:11px;color:#9fd0ff}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / PARAMETER LEDGER / V50</div>
<h1>哪些是演示值，哪些是标准</h1>
<div class="lead">20 个参数，逐条标来源、用途和敏感边界。不是新计算，是把现有模块里的缺省值和已算过的敏感性摊开，免得把演示值当成现场承诺。</div>
<div class="stats">{stats}</div>
<table><tr><th>参数</th><th>值</th><th>类型</th><th>用在哪</th><th>敏感边界</th></tr>{rows}</table>
<p class="note">{finding} 设计期仿真，不是现场验收；参数换成客户数据后，结论可能翻。</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    stats = "".join(
        f'<div class="stat"><div class="n">{v}</div><div class="l">{html.escape(k)}</div></div>'
        for k, v in doc["stats"]["by_type"].items())
    stats += f'<div class="stat"><div class="n">{doc["stats"]["total"]}</div><div class="l">合计</div></div>'
    rows = "".join(
        f'<tr><td class="name">{html.escape(r["name"])}</td>'
        f'<td class="value">{html.escape(r["value"])} <span style="color:#8ea5bf">{html.escape(r["unit"])}</span></td>'
        f'<td><span class="badge">{html.escape(r["type"])}</span></td>'
        f'<td>{html.escape(r["used_in"])}</td><td>{html.escape(r["sensitivity"])}</td></tr>'
        for r in doc["parameters"])
    return (TEMPLATE.replace("{stats}", stats).replace("{rows}", rows)
            .replace("{finding}", html.escape(doc["finding"])))


def write_ledger(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "parameters.json"
    cp = out / "parameters.csv"
    hp = out / "parameters.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    fields = ["id", "name", "value", "unit", "type", "used_in", "sensitivity"]
    with cp.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(doc["parameters"])
    return {"json": str(jp), "csv": str(cp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="参数台账")
    ap.parse_args(list(argv) if argv is not None else None)
    doc = build_ledger()
    paths = write_ledger(doc)
    print(f"[parameters] total={doc['stats']['total']} types={doc['stats']['by_type']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
