"""需求追溯矩阵：每条需求 → 来源 → 验证方法 → 证据路径 → 状态 → 责任。

不是新仿真：只把“客户会问的每一条”摊开，标出哪条有证据、哪条只有方法、哪条没有。
边界：`verified` 只表示“有可复现证据”，不表示“客户已验收”。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/traceability/1.0"
OUT = Path("out/delivery/traceability")

METHOD_LABEL = {
    "calc": "计算", "sim": "仿真", "test": "自动化测试",
    "review": "文档评审", "site": "现场实测", "third_party": "第三方认证",
}
STATUS_LABEL = {"verified": "已验证", "partial": "部分证据", "none": "无证据", "na": "不承接"}
STATUS_ORDER = ["verified", "partial", "none", "na"]

REQS = [
    {"id": "REQ-01", "req": "单件搬运节拍 P95 ≤ 3.6 s",
     "source": "客户节拍要求", "method": "sim", "status": "verified", "dimension": "robot",
     "evidence": "out/scenarios/baseline/result.json → cycle.p95_s = 3.55", "owner": "机器人工程师"},
    {"id": "REQ-02", "req": "UPH ≥ 800 件/小时",
     "source": "客户产能要求", "method": "sim", "status": "verified", "dimension": "robot",
     "evidence": "baseline 600 s → placed 143 / UPH 858", "owner": "机器人工程师"},
    {"id": "REQ-03", "req": "OEE ≥ 0.90",
     "source": "验收口径", "method": "sim", "status": "verified", "dimension": "scope",
     "evidence": "baseline → OEE 0.9457（A 0.989 / P 0.976 / Q 0.979）", "owner": "项目经理"},
    {"id": "REQ-04", "req": "控制周期固定 10 ms，扫描不丢拍",
     "source": "控制设计约束", "method": "test", "status": "verified", "dimension": "plc",
     "evidence": "tests → 283 passed；扫描周期断言", "owner": "控制工程师"},
    {"id": "REQ-05", "req": "I/O 点表与信号映射齐全",
     "source": "集成要求", "method": "review", "status": "verified", "dimension": "plc",
     "evidence": "docs/I-O清单 + 参数台账 20 行", "owner": "控制工程师"},
    {"id": "REQ-06", "req": "挡停/料箱/互锁逻辑可复现",
     "source": "单元工艺", "method": "sim", "status": "verified", "dimension": "plc",
     "evidence": "baseline 3 次换箱、1 次重试；互锁用例", "owner": "控制工程师"},
    {"id": "REQ-07", "req": "传感器抖动 120 ms 去抖后不误停",
     "source": "现场噪声假设", "method": "sim", "status": "verified", "dimension": "plc",
     "evidence": "chatter 场景：127 次抖动 → placed 145 / OEE 0.9525", "owner": "控制工程师"},
    {"id": "REQ-08", "req": "6 类故障注入后可恢复",
     "source": "可靠性要求", "method": "sim", "status": "verified", "dimension": "plc",
     "evidence": "fault_storm：5 次故障 / MTTR 3.02 s / A 0.9732", "owner": "控制工程师"},
    {"id": "REQ-09", "req": "急停切断输出、锁存、复位后恢复",
     "source": "安全要求", "method": "sim", "status": "partial", "dimension": "safety",
     "evidence": "estop 场景 180 s 触发 5 s → 恢复；仿真逻辑，非真实安全回路",
     "owner": "安全工程师"},
    {"id": "REQ-10", "req": "安全距离按 ISO 13855 简化计算",
     "source": "标准", "method": "calc", "status": "partial", "dimension": "safety",
     "evidence": "简化距离计算；未做风险评估与现场测量", "owner": "安全工程师"},
    {"id": "REQ-11", "req": "安全速度 / STO / SS1 监控",
     "source": "安全要求", "method": "sim", "status": "verified", "dimension": "safety",
     "evidence": "sto_ss1.py 时序：STO 30 ms 切转矩、SS1 90 ms 减速后 STO、总 120 ms；差动 20 ms 检出", "owner": "你"},
    {"id": "REQ-12", "req": "PL/SIL 目标与第三方认证（不在服务范围）",
     "source": "客户安全交付", "method": "third_party", "status": "na", "dimension": "safety",
     "evidence": "认证由客户/认证机构执行；我方只出逻辑审查与 gap 清单", "owner": "客户 + 认证机构"},
    {"id": "REQ-13", "req": "遥测数据通过六道质量门（仿真或客户提供）",
     "source": "数据接入", "method": "test", "status": "verified", "dimension": "drill",
     "evidence": "plant_sim 5.3 万行 + 9 类注入，9/9 检出；clean 0 拒绝", "owner": "你"},
    {"id": "REQ-14", "req": "MES / 历史库只读接口",
     "source": "IT 集成", "method": "review", "status": "partial", "dimension": "mes_it",
     "evidence": "OPC UA 快照 / MQTT 104 点 / 只读 REST；无客户接口", "owner": "IT/OT 工程师"},
    {"id": "REQ-15", "req": "FAT 6 用例在仿真/测试台可执行",
     "source": "验收计划", "method": "sim", "status": "verified", "dimension": "fat",
     "evidence": "out/delivery/fat_sat + out/scenarios 实际值判定 6/6 PASS", "owner": "项目经理"},
    {"id": "REQ-16", "req": "SAT 现场安装、点检、连续运行（不在服务范围）",
     "source": "验收计划", "method": "site", "status": "na", "dimension": "sat",
     "evidence": "不承接现场；由客户/第三方执行，我方出远程支持包", "owner": "客户现场团队"},
    {"id": "REQ-17", "req": "操作/维护培训与移交包",
     "source": "交付要求", "method": "review", "status": "partial", "dimension": "handover",
     "evidence": "文档包与演示脚本；无培训记录与签字", "owner": "交付工程师"},
    {"id": "REQ-18", "req": "SLA、故障分级、备件、远程支持边界",
     "source": "运维要求", "method": "review", "status": "partial", "dimension": "support",
     "evidence": "om_support.py：3 档 SLA / P1–P4 / 8 类备件 / 远程只读边界；无合同",
     "owner": "服务经理"},
    {"id": "REQ-19", "req": "SOW、付款节点、变更流程、责任上限",
     "source": "商务要求", "method": "review", "status": "partial", "dimension": "commercial",
     "evidence": "commercial.py：12 条 SOW / 4 个付款节点 / 变更单流程；未签",
     "owner": "商务 + 客户"},
    {"id": "REQ-20", "req": "客户验收确认（远程书面）",
     "source": "验收计划", "method": "review", "status": "partial", "dimension": "acceptance",
     "evidence": "邮件确认结论页 + 付款视为验收；无客户实例", "owner": "客户 + 项目经理"},
    {"id": "REQ-21", "req": "知识产权与保密边界",
     "source": "合同要求", "method": "review", "status": "partial", "dimension": "commercial",
     "evidence": "模板条款：背景 IP 归各自、项目 IP 归属可选；未签", "owner": "商务"},
    {"id": "REQ-22", "req": "数据最小化与日志保留",
     "source": "数据合规", "method": "review", "status": "partial", "dimension": "support",
     "evidence": "远程只读、90 天日志、可随时撤销；无客户数据实际处理记录", "owner": "服务经理"},
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_traceability() -> dict:
    rows = [dict(r) for r in REQS]
    counts = {k: sum(r["status"] == k for r in rows) for k in STATUS_ORDER}
    in_scope = [r for r in rows if r["status"] != "na"]
    methods: dict[str, int] = {}
    for r in in_scope:
        methods[r["method"]] = methods.get(r["method"], 0) + 1
    coverage = counts["verified"] / len(in_scope) * 100
    gaps = [r["id"] for r in rows if r["status"] == "none"]
    partials = [r["id"] for r in rows if r["status"] == "partial"]
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "stats": {
            "total": len(rows), "in_scope": len(in_scope), "by_status": counts,
            "verified_coverage": round(coverage, 1),
            "by_method": methods,
            "gap_ids": gaps, "partial_ids": partials,
            "na_ids": [r["id"] for r in rows if r["status"] == "na"],
        },
        "requirements": rows,
        "finding": (
            f"{len(rows)} 条需求，{len(in_scope)} 条在范围内：{counts['verified']} 条有可复现证据、"
            f"{counts['partial']} 条只有方法或样例、{counts['none']} 条没有证据"
            + (f"（{'、'.join(gaps)}）" if gaps else "（无）")
            + f"；{counts['na']} 条明确不承接（SAT、PL/SIL 认证）。"
            f"覆盖 {coverage:.1f}%；范围外责任已摘出，范围内无未建模项。"
        ),
        "boundary": (
            "`verified` = 有可复现证据（计算/仿真/测试/文档），不代表客户已验收；"
            "`partial` = 有方法或样例但缺客户侧闭环；`none` = 范围内没有真实记录；"
            "`na` = 明确不承接（现场 SAT、第三方认证），不计入覆盖率分母。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>需求追溯矩阵 · 20 条在范围</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1240px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:900px}
.stats{display:flex;gap:22px;margin:20px 0 8px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px;position:sticky;top:0}
td{padding:7px 8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.id{color:#7fb2e6;font-family:ui-monospace,monospace;white-space:nowrap}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.verified{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.none{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.na{background:#1e293b;color:#94a3b8;border:1px solid #334155}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / TRACEABILITY / V55</div>
<h1>需求追溯矩阵：22 条需求，证据在哪</h1>
<div class="lead">{finding}</div>
<div class="stats">{stats}</div>
<table><tr><th>ID</th><th>需求</th><th>来源</th><th>验证方法</th><th>证据</th><th>状态</th><th>责任</th></tr>{rows}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    stats = "".join(
        f'<div class="stat"><div class="n">{doc["stats"]["by_status"][k]}</div>'
        f'<div class="l">{STATUS_LABEL[k]}</div></div>' for k in STATUS_ORDER)
    stats += (f'<div class="stat"><div class="n">{doc["stats"]["verified_coverage"]}%</div>'
              f'<div class="l">有证据覆盖</div></div>')
    rows = "".join(
        f'<tr><td class="id">{r["id"]}</td><td>{html.escape(r["req"])}</td>'
        f'<td>{html.escape(r["source"])}</td>'
        f'<td>{html.escape(METHOD_LABEL.get(r["method"], r["method"]))}</td>'
        f'<td>{html.escape(r["evidence"])}</td>'
        f'<td><span class="badge {r["status"]}">{STATUS_LABEL[r["status"]]}</span></td>'
        f'<td>{html.escape(r["owner"])}</td></tr>'
        for r in doc["requirements"])
    return (TEMPLATE.replace("{stats}", stats).replace("{rows}", rows)
            .replace("{finding}", html.escape(doc["finding"]))
            .replace("{boundary}", html.escape(doc["boundary"])))


def write_traceability(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "traceability.json"
    hp = out / "traceability.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="需求追溯矩阵")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_traceability()
    paths = write_traceability(doc, args.out)
    print(f"[traceability] reqs={doc['stats']['total']} coverage={doc['stats']['verified_coverage']}%")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
