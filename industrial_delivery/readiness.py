"""工业交付 readiness 矩阵：把“作品集”与“可交付项目”分开打分。

不是新仿真：只把真实交付需要的 12 个维度摊开，标出 have / partial / gap。
边界：`have` 只表示“有对应证据”，不表示“已通过客户验收”。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/industrial-delivery-readiness/1.0"
OUT = Path("out/delivery/readiness")

STATUS_WEIGHT = {"have": 1.0, "partial": 0.5, "gap": 0.0, "na": None}
STATUS_LABEL = {"have": "有证据", "partial": "部分", "gap": "缺口", "na": "不承接"}

DIMENSIONS = [
    {
        "id": "scope", "name": "范围与验收口径", "status": "have",
        "evidence": "边界卡、5 个验收场景、FAT/SAT 模板、参数台账",
        "exit": "客户书面确认范围、节拍/OEE 口径、验收边界",
        "owner": "项目经理 + 客户",
    },
    {
        "id": "data", "name": "真实数据接入", "status": "partial",
        "evidence": "data_intake.py 可接 CSV/JSON；OPC UA/MQTT 有回放适配器",
        "exit": "客户给 1 周历史数据，通过六道质量门（可先用仿真演练占位，替换文件即复算）",
        "owner": "客户 + 你",
    },
    {
        "id": "drill", "name": "数据演练（仿真替代）", "status": "have",
        "evidence": "plant_sim 生成 7 天 55,440 行；注入 9 类 3,870 行；门禁 9/9 检出、5.9% 缺失拦下",
        "exit": "客户数据到位后同一条命令重跑，用真实统计替换演练结论",
        "owner": "你",
    },
    {
        "id": "plc", "name": "PLC 控制逻辑", "status": "have",
        "evidence": "10 ms 软 PLC、I/O 清单、挡停/料箱/互锁、故障注入",
        "exit": "在客户 PLC 或授权仿真器上复现 I/O 与扫描周期",
        "owner": "控制工程师",
    },
    {
        "id": "robot", "name": "机器人运动与节拍", "status": "have",
        "evidence": "SCARA 运动学/轨迹/动力学、P50/P95 3.55 s、关节限位",
        "exit": "用客户机器人型号/负载/工具坐标复算，误差 <10%",
        "owner": "机器人工程师",
    },
    {
        "id": "safety", "name": "安全生命周期", "status": "partial",
        "evidence": "急停/安全互锁仿真、ISO 13855 简化距离计算；认证由客户/第三方负责",
        "exit": "客户风险评估、PL/SIL 目标、安全回路验证、第三方认证（均不在本方范围）",
        "owner": "安全工程师 + 客户",
    },
    {
        "id": "mes_it", "name": "MES/IT 集成", "status": "partial",
        "evidence": "AAS/UNS、OPC UA 快照、MQTT 104 点、只读 REST 网关",
        "exit": "客户 MES/历史库接口、网络分区、账号权限、数据保留策略",
        "owner": "IT/OT 工程师",
    },
    {
        "id": "fat", "name": "FAT 工厂验收", "status": "have",
        "evidence": "v53 FAT/SAT 计划：6 个用例、判据、证据、punch list 模板",
        "exit": "客户在仿真/测试台执行 FAT，签字确认偏差",
        "owner": "项目经理 + 客户",
    },
    {
        "id": "sat", "name": "SAT 现场验收", "status": "na",
        "evidence": "不在服务范围：现场安装/调试/SAT 由客户或第三方执行；我方只出远程支持包与记录模板",
        "exit": "客户或第三方现场执行并签字；我方不派人到场",
        "owner": "客户 / 第三方",
    },
    {
        "id": "handover", "name": "培训与移交", "status": "partial",
        "evidence": "README、参数台账、演示脚本、边界卡",
        "exit": "客户操作/维护培训、备份恢复、报警/故障处理、移交清单",
        "owner": "交付工程师",
    },
    {
        "id": "support", "name": "运维与支持", "status": "partial",
        "evidence": "v55 om_support：SLA 3 档、P1–P4、8 类备件、远程只读边界、PM 计划",
        "exit": "签下 SLA 档位、备件库存落地、客户账号与接入授权",
        "owner": "服务经理",
    },
    {
        "id": "commercial", "name": "商务与合同", "status": "partial",
        "evidence": "v55 commercial：SOW 12 条、4 种计价、3 个付款节点、变更单流程、责任上限",
        "exit": "按客户法务定稿并签字、首笔付款、发票与结算通道确认",
        "owner": "商务 + 客户",
    },
    {
        "id": "acceptance", "name": "客户验收与确认", "status": "partial",
        "evidence": "远程书面验收已定义：结论页邮件确认 + 付款节点视为验收；无客户实例",
        "exit": "客户书面（邮件）确认交付物并付款；无现场签字环节",
        "owner": "客户 + 项目经理",
    },
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_readiness() -> dict:
    rows = [dict(d) for d in DIMENSIONS]
    counts = {k: 0 for k in STATUS_WEIGHT}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    in_scope = [r for r in rows if r["status"] != "na"]
    score = sum(STATUS_WEIGHT[r["status"]] for r in in_scope) / len(in_scope) * 100
    hard_gaps = [r["name"] for r in rows if r["status"] == "gap"]
    na_items = [r["name"] for r in rows if r["status"] == "na"]
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "stats": {"total": len(rows), "in_scope": len(in_scope), "by_status": counts,
                  "score": round(score, 1),
                  "delivery_ready": all(r["status"] == "have" for r in in_scope)},
        "dimensions": rows,
        "hard_gaps": hard_gaps,
        "out_of_scope": na_items,
        "finding": (
            f"结构可交付度 {score:.1f}/100（{len(in_scope)} 个在范围维度）；"
            + (f"硬缺口 {len(hard_gaps)} 个：" + "、".join(hard_gaps) + "。" if hard_gaps else "在范围内无结构缺口。")
            + f"不承接 {len(na_items)} 项：" + "、".join(na_items)
            + "；缺的是客户实例，不是模块。"
        ),
        "boundary": (
            "`have` 只表示有对应证据，不表示已通过客户验收；"
            "`partial` 表示有方法/样例但缺客户闭环；`gap` 表示范围内没有真实记录；"
            "`na` 表示明确不承接（现场、认证），不计入分母。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>工业交付 readiness · 12 个维度</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:880px}
.stats{display:flex;gap:22px;margin:20px 0 8px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px;position:sticky;top:0}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.have{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.gap{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.na{background:#1e293b;color:#94a3b8;border:1px solid #334155}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / INDUSTRIAL DELIVERY / V55</div>
<h1>工业交付 readiness：12 个维度</h1>
<div class="lead">{finding}</div>
<div class="stats">{stats}</div>
<table><tr><th>维度</th><th>状态</th><th>现有证据</th><th>关闭条件</th><th>责任</th></tr>{rows}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    stats = "".join(
        f'<div class="stat"><div class="n">{v}</div><div class="l">{STATUS_LABEL.get(k, k)}</div></div>'
        for k, v in doc["stats"]["by_status"].items())
    stats += f'<div class="stat"><div class="n">{doc["stats"]["score"]}</div><div class="l">readiness / 100</div></div>'
    rows = "".join(
        f'<tr><td class="name">{html.escape(r["name"])}</td>'
        f'<td><span class="badge {r["status"]}">{STATUS_LABEL[r["status"]]}</span></td>'
        f'<td>{html.escape(r["evidence"])}</td>'
        f'<td>{html.escape(r["exit"])}</td><td>{html.escape(r["owner"])}</td></tr>'
        for r in doc["dimensions"])
    return (TEMPLATE.replace("{stats}", stats).replace("{rows}", rows)
            .replace("{finding}", html.escape(doc["finding"]))
            .replace("{boundary}", html.escape(doc["boundary"])))


def write_readiness(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "readiness.json"
    hp = out / "readiness.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="工业交付 readiness")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_readiness()
    paths = write_readiness(doc, args.out)
    print(f"[readiness] score={doc['stats']['score']} gaps={len(doc['hard_gaps'])}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
