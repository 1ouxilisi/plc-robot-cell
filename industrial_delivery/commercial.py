"""商务与合同结构：SOW 12 条、三种计价、付款节点、变更流程、关键条款边界。

不是新仿真：把“怎么报价、怎么签、怎么变更、责任到哪”写成可评审的模板。
边界：模板不是已签合同，也不构成法律意见；条款需按客户法务与当地法律调整。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/commercial/1.0"
OUT = Path("out/delivery/commercial")

SOW = [
    {"no": 1, "clause": "范围（工作范围）", "status": "have",
     "content": "写明 in-scope：仿真建模、控制逻辑、FAT 用例、数据分析、报告；"
                "out-of-scope 单列：现场安装、土建、电气施工、安全认证、备件采购、产线停产责任。"},
    {"no": 2, "clause": "交付物清单", "status": "have",
     "content": "每个交付物给格式、页数/条目、语言、交付时点；不接受“以最终解释为准”。"},
    {"no": 3, "clause": "验收标准与流程", "status": "have",
     "content": "远程书面验收：交付物邮件送达 → 5 工作日评审 → 偏差表 → 一次整改 → "
                "邮件确认或付款视为验收。FAT 在仿真/测试台执行并签字；SAT 与现场签字不在服务范围。"},
    {"no": 4, "clause": "里程碑与付款", "status": "have",
     "content": "4 个节点：启动 30% / FAT 通过 30% / SAT 通过 30% / 移交后 30 天 10%；"
                "保留金 5–10% 于质保期满释放（可选）。"},
    {"no": 5, "clause": "变更控制", "status": "have",
     "content": "任何范围变化走变更单：影响评估（工期/费用/风险）→ 双方书面确认 → 执行；"
                "口头变更不生效。"},
    {"no": 6, "clause": "客户责任", "status": "partial",
     "content": "客户提供场地、电源、网络、气源与现场人员；数据可选：不索取现场数据，默认用仿真演练；"
                "未提供导致的延期不计我方违约。模板已写，未按具体客户细化。"},
    {"no": 7, "clause": "知识产权", "status": "partial",
     "content": "背景 IP 各自保留；项目交付物客户获永久使用权；通用工具/框架/模板我方保留复用权；"
                "开源组件按原许可证。需按客户法务确认。"},
    {"no": 8, "clause": "保密", "status": "partial",
     "content": "双方互保密；我方人员名单与接入方式保密；项目案例对外引用需客户书面同意（可匿名化）。"},
    {"no": 9, "clause": "责任上限", "status": "have",
     "content": "累计责任不超过合同额 1 倍（或 12 个月支持费，取低者）；"
                "排除间接损失、停产损失、利润损失；不承担安全认证与人身伤害责任。"},
    {"no": 10, "clause": "保修", "status": "have",
     "content": "交付后 12 个月修复缺陷（不含耗材、人为损坏、客户擅自改参数）；"
                "响应时限引用 SLA 档位。"},
    {"no": 11, "clause": "终止", "status": "partial",
     "content": "任一方 30 天书面通知可终止；已完成里程碑按比例结算；"
                "客户可因重大违约立即终止。需按当地法律调整。"},
    {"no": 12, "clause": "争议解决", "status": "partial",
     "content": "先 30 天协商，再按约定管辖；跨境项目需明确适用法律与币种（PayPal/Payoneer 结算）。"},
]

PRICING = [
    {"model": "人天（诊断/咨询）", "unit": "3,000–5,000 元/人天", "best_for": "范围不清、先看数据",
     "risk": "工时争议", "control": "按周报工时，超出需事前书面确认"},
    {"model": "固定价（build sprint）", "unit": "30,000–60,000 元/2–4 周",
     "best_for": "范围可冻结的建模/用例包", "risk": "范围蔓延",
     "control": "范围冻结 + 变更单 + 2 次整改上限"},
    {"model": "订阅（O&M）", "unit": "1,500–20,000 元/月（三档）",
     "best_for": "上线后持续支持", "risk": "值班成本", "control": "SLA 档位 + 工时上限 + 备件另计"},
    {"model": "试点（Connector）", "unit": "按项目面议（2 周）",
     "best_for": "只读集成验证", "risk": "接口不确定", "control": "先做 3 个评测用例，再谈扩展"},
]

PAYMENT = [
    {"milestone": "合同生效 / 启动", "share": "40%", "condition": "SOW 签字、启动会完成"},
    {"milestone": "FAT 通过", "share": "30%", "condition": "FAT 记录签字、punch list 关闭或列明"},
    {"milestone": "远程验收", "share": "30%", "condition": "交付物邮件确认或付款视为验收；不含现场签字"},
]

CHANGE_FLOW = [
    "提出：书面变更请求（谁、为什么、期望日期）",
    "评估：工期影响、费用影响、质量/安全风险",
    "报价：变更单金额与付款节点",
    "确认：双方书面签字（邮件可，口头不算）",
    "执行：更新计划基线，旧版本作废",
]

KEY_TERMS = [
    {"term": "责任上限", "value": "合同额 1 倍（或 12 个月支持费，取低）",
     "note": "排除间接损失与停产损失；不接受无限责任"},
    {"term": "验收拒收", "value": "2 次整改窗口", "note": "两次整改仍不达标，按已达里程碑部分验收或终止"},
    {"term": "FAT vs SAT", "value": "FAT ≠ SAT", "note": "FAT 在仿真/测试台；SAT 必须现场，无现场则明确不适用"},
    {"term": "安全责任", "value": "不含认证", "note": "PL/SIL 目标与认证由客户与认证机构负责"},
    {"term": "数据归属", "value": "客户数据归客户", "note": "我方仅诊断期只读使用，90 天后删除"},
    {"term": "验收方式", "value": "远程书面", "note": "邮件确认交付物或付款视为验收；不含现场 SAT 签字"},
]

STATUS_LABEL = {"have": "已写", "partial": "待细化", "gap": "缺"}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_commercial() -> dict:
    counts = {k: sum(c["status"] == k for c in SOW) for k in STATUS_LABEL}
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "sow": [dict(c) for c in SOW],
        "pricing": [dict(p) for p in PRICING],
        "payment": [dict(p) for p in PAYMENT],
        "change_flow": list(CHANGE_FLOW),
        "key_terms": [dict(k) for k in KEY_TERMS],
        "stats": {"sow": len(SOW), "sow_by_status": counts, "pricing": len(PRICING),
                  "payment": len(PAYMENT), "changes": len(CHANGE_FLOW),
                  "payment_share": sum(int(p["share"].rstrip("%")) for p in PAYMENT)},
        "finding": (
            f"SOW {len(SOW)} 条：{counts['have']} 条已写死、{counts['partial']} 条待按客户法务细化、"
            f"{counts['gap']} 条缺；付款 {len(PAYMENT)} 节点合计 "
            f"{sum(int(p['share'].rstrip('%')) for p in PAYMENT)}%；"
            "验收改为远程书面（邮件/付款），现场 SAT 与认证明确不承接。"
        ),
        "boundary": (
            "这是模板，不是已签合同，也不构成法律意见；"
            "跨境项目需确认适用法律、币种与结算通道（PayPal/Payoneer）。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>商务与合同结构 · SOW / 计价 / 付款 / 变更</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
h2{font-size:18px;margin:26px 0 8px;color:#ffd166}
.lead{color:#a9bfd6;max-width:900px}
table{width:100%;border-collapse:collapse;margin-top:12px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:7px 8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.have{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.gap{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
ol{color:#cfe3fa;font-size:13px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / COMMERCIAL / V55</div>
<h1>商务与合同：先写死责任边界，再谈价格</h1>
<div class="lead">{finding}</div>
<h2>SOW 12 条</h2>
<table><tr><th>#</th><th>条款</th><th>状态</th><th>怎么写</th></tr>{sow}</table>
<h2>四种计价</h2>
<table><tr><th>模式</th><th>报价</th><th>适合</th><th>风险</th><th>控制</th></tr>{pricing}</table>
<h2>付款节点</h2>
<table><tr><th>里程碑</th><th>比例</th><th>条件</th></tr>{payment}</table>
<h2>变更流程</h2>
<ol>{flow}</ol>
<h2>关键条款</h2>
<table><tr><th>条款</th><th>取值</th><th>说明</th></tr>{terms}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    sow = "".join(
        f'<tr><td>{c["no"]}</td><td>{html.escape(c["clause"])}</td>'
        f'<td><span class="badge {c["status"]}">{STATUS_LABEL[c["status"]]}</span></td>'
        f'<td>{html.escape(c["content"])}</td></tr>' for c in doc["sow"])
    pricing = "".join(
        f'<tr><td>{html.escape(p["model"])}</td><td>{html.escape(p["unit"])}</td>'
        f'<td>{html.escape(p["best_for"])}</td><td>{html.escape(p["risk"])}</td>'
        f'<td>{html.escape(p["control"])}</td></tr>' for p in doc["pricing"])
    payment = "".join(
        f'<tr><td>{html.escape(p["milestone"])}</td><td>{p["share"]}</td>'
        f'<td>{html.escape(p["condition"])}</td></tr>' for p in doc["payment"])
    flow = "".join(f"<li>{html.escape(s)}</li>" for s in doc["change_flow"])
    terms = "".join(
        f'<tr><td>{html.escape(t["term"])}</td><td>{html.escape(t["value"])}</td>'
        f'<td>{html.escape(t["note"])}</td></tr>' for t in doc["key_terms"])
    return (TEMPLATE.replace("{finding}", html.escape(doc["finding"]))
            .replace("{sow}", sow).replace("{pricing}", pricing)
            .replace("{payment}", payment).replace("{flow}", flow)
            .replace("{terms}", terms).replace("{boundary}", html.escape(doc["boundary"])))


def write_commercial(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "commercial.json"
    hp = out / "commercial.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="商务与合同结构")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_commercial()
    paths = write_commercial(doc, args.out)
    print(f"[commercial] sow={doc['stats']['sow']} pricing={doc['stats']['pricing']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
