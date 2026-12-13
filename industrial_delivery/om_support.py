"""运维与支持结构：SLA 三档、故障分级、备件清单、远程诊断边界、PM 计划、移交清单。

不是新仿真：把“交付之后怎么养”写成可报价、可签字的结构。
边界：全部为远程支持；现场动作由客户现场团队执行。没有已签合同，报价只是锚点。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/om-support/1.0"
OUT = Path("out/delivery/om")

SLA_TIERS = [
    {"id": "remote", "name": "远程诊断（轻量）", "window": "工作日 8×5",
     "response": "4 工作小时", "p1_mitigation": "4 工作小时给临时规避",
     "p1_recovery": "1 个工作日内给恢复方案",
     "includes": ["只读远程诊断", "月度健康报告", "参数/版本核对"],
     "excludes": ["现场", "备件实物", "7×24"], "price_anchor": "1,500–3,000 元/月"},
    {"id": "standard", "name": "标准支持", "window": "8×5 + 约定维护窗口",
     "response": "2 工作小时", "p1_mitigation": "2 工作小时",
     "p1_recovery": "8 工作小时（远程可控范围内）",
     "includes": ["远程诊断", "变更协助", "季度复盘", "备件寄售可选"],
     "excludes": ["现场", "7×24"], "price_anchor": "4,000–8,000 元/月"},
    {"id": "critical", "name": "关键产线", "window": "7×24 远程值守",
     "response": "1 小时", "p1_mitigation": "1 小时",
     "p1_recovery": "4 小时（远程可控范围内）",
     "includes": ["7×24 值守", "事件复盘", "备件清单共管", "月度评审"],
     "excludes": ["现场", "安全认证责任"],
     "price_anchor": "12,000–20,000 元/月（不含备件）"},
]

SEVERITY = [
    {"level": "P1", "name": "全线停机 / 安全事件", "response": "1 小时内响应",
     "update": "每 2 小时同步", "recovery": "4–8 小时恢复目标（远程可控）",
     "escalate": "值班 → 控制/机器人 → 架构；同步客户生产负责人"},
    {"level": "P2", "name": "单站降级 / 节拍损失 > 20%", "response": "2 工作小时",
     "update": "每班次同步", "recovery": "1 个工作日内方案",
     "escalate": "值班 → 控制/机器人"},
    {"level": "P3", "name": "局部功能异常 / 不影响产出", "response": "1 工作日",
     "update": "每周同步", "recovery": "3 个工作日内修复计划",
     "escalate": "值班 → 责任人"},
    {"level": "P4", "name": "咨询 / 变更请求", "response": "3 工作日",
     "update": "按变更单", "recovery": "进入变更流程，不承诺日期",
     "escalate": "服务经理"},
]

SPARES = [
    {"name": "安全继电器", "criticality": "A", "lead_time": "2–4 周", "min_stock": "1",
     "note": "停机即全线不可用；与安全回路型号绑定"},
    {"name": "急停按钮 / 触点", "criticality": "A", "lead_time": "1–2 周", "min_stock": "2",
     "note": "现场易损；更换后必须做回路验证"},
    {"name": "伺服驱动器", "criticality": "A", "lead_time": "4–8 周", "min_stock": "0（寄售）",
     "note": "金额高；建议客户寄售或原厂次日达协议"},
    {"name": "SCARA 减速机润滑包", "criticality": "B", "lead_time": "2–3 周", "min_stock": "1",
     "note": "按 PM 周期更换，不按故障更换"},
    {"name": "光电传感器", "criticality": "B", "lead_time": "1 周", "min_stock": "4",
     "note": "抖动/污染是常见误停源；备件要同型号同光斑"},
    {"name": "挡停气缸 / 缓冲", "criticality": "B", "lead_time": "1–2 周", "min_stock": "2",
     "note": "高频动作件，按动作次数换"},
    {"name": "工业交换机", "criticality": "B", "lead_time": "2–4 周", "min_stock": "0（寄售）",
     "note": "网络分区后单点故障会影响 MES 采集"},
    {"name": "线缆 / 接头 / 端子", "criticality": "C", "lead_time": "3 天", "min_stock": "1 套",
     "note": "现场耗材，按柜内标准配一套"},
]

REMOTE_POLICY = {
    "allowed": [
        "只读日志、报警与诊断快照",
        "参数版本核对与差异比对",
        "远程指导客户人员操作与复位",
        "离线数据包分析（客户导出后上传）",
    ],
}
REMOTE_POLICY["forbidden"] = [
    "直接写入 PLC 逻辑或强制 I/O",
    "修改安全参数、旁路互锁或屏蔽急停",
    "采集工艺配方、人员信息或其他非诊断数据",
    "未经书面授权的时段接入",
]
REMOTE_POLICY["controls"] = [
    "书面授权时段 + 单次工单号",
    "VPN / 跳板机接入，账号最小权限",
    "会话录屏与操作日志留存 90 天",
    "高风险动作双人复核（客户 + 我方）",
    "客户可随时一键撤销接入",
]

PM_PLAN = [
    {"period": "周检", "effort": "10 min/单元", "items": ["报警与故障计数", "传感器污染检查",
                                                    "气压/真空值", "备份是否最新"]},
    {"period": "月检", "effort": "30 min/单元", "items": ["节拍与 OEE 趋势", "关节异响/温升",
                                                      "线缆与接头", "安全回路点检（不旁路）"]},
    {"period": "季检", "effort": "2 h/单元", "items": ["润滑与皮带张紧", "备份恢复演练",
                                                    "备件库存盘点", "参数台账与现场一致性"]},
    {"period": "年检", "effort": "1 班", "items": ["减速机润滑更换", "安全功能复核",
                                               "接地与绝缘", "整线连续运行考核"]},
]

HANDOVER = [
    {"item": "电气图纸与 I/O 点表", "status": "have", "note": "仓库内版本，需按现场改动更新"},
    {"item": "参数台账（20 项）", "status": "have", "note": "含敏感边界"},
    {"item": "PLC / 机器人程序与备份", "status": "have", "note": "需客户介质与版本签收"},
    {"item": "HMI 操作说明", "status": "partial", "note": "有界面说明，无客户语言版本"},
    {"item": "报警代码与处理手册", "status": "partial", "note": "覆盖主要报警，未按客户报警表映射"},
    {"item": "备件清单与最小库存", "status": "have", "note": "v54 om_support 输出"},
    {"item": "PM 计划与点检表", "status": "have", "note": "v54 om_support 输出"},
    {"item": "应急预案（断电/急停/网络中断）", "status": "partial", "note": "有步骤，未做演练"},
    {"item": "培训记录与考核", "status": "none", "note": "无客户人员培训"},
    {"item": "远程接入授权与账号清单", "status": "partial", "note": "有边界策略，无客户账号"},
    {"item": "验收记录与偏差关闭表", "status": "partial", "note": "远程验收模板已有；无客户确认实例"},
    {"item": "联系人矩阵与升级路径", "status": "partial", "note": "有角色定义，无客户名单"},
]

STATUS_LABEL = {"have": "已有", "partial": "部分", "none": "缺口"}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_om_support() -> dict:
    counts = {k: sum(h["status"] == k for h in HANDOVER) for k in STATUS_LABEL}
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "sla_tiers": [dict(t) for t in SLA_TIERS],
        "severity": [dict(s) for s in SEVERITY],
        "spares": [dict(s) for s in SPARES],
        "remote_policy": {k: list(v) for k, v in REMOTE_POLICY.items()},
        "pm_plan": [dict(p) for p in PM_PLAN],
        "handover": [dict(h) for h in HANDOVER],
        "stats": {"sla": len(SLA_TIERS), "severity": len(SEVERITY), "spares": len(SPARES),
                  "spares_critical_a": sum(s["criticality"] == "A" for s in SPARES),
                  "pm": len(PM_PLAN), "handover": len(HANDOVER),
                  "handover_by_status": counts},
        "finding": (
            f"SLA 3 档、P1–P4 四级、{len(SPARES)} 类备件（A 类 "
            f"{sum(s['criticality'] == 'A' for s in SPARES)} 项）、{len(PM_PLAN)} 级 PM、"
            f"{len(HANDOVER)} 项移交清单。结构齐了，缺的是合同和客户现场；"
            "所有档位都只做远程，现场动作由客户现场团队执行。"
        ),
        "boundary": (
            "报价为未成交锚点，不构成承诺；SLA 时限按远程可控范围定义，"
            "不承诺产线产出或停线损失；不承担安全认证责任。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>运维与支持结构 · SLA / 备件 / 远程边界</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
h2{font-size:18px;margin:26px 0 8px;color:#ffd166;letter-spacing:.02em}
.lead{color:#a9bfd6;max-width:900px}
table{width:100%;border-collapse:collapse;margin-top:12px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:7px 8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.have{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.none{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.card{background:#0d1826;border:1px solid #1d314a;border-radius:10px;padding:14px 16px}
.card h3{margin:0 0 6px;font-size:14px;color:#7fb2e6}
.card ul{margin:0;padding-left:18px;color:#cfe3fa;font-size:12.5px}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / O&amp;M SUPPORT / V55</div>
<h1>运维与支持：把“交付之后”写成可报价的结构</h1>
<div class="lead">{finding}</div>
<h2>SLA 三档（全部远程）</h2>
<table><tr><th>档位</th><th>服务窗口</th><th>响应</th><th>P1 恢复目标</th><th>包含</th><th>不含</th><th>报价锚点</th></tr>{sla}</table>
<h2>故障分级</h2>
<table><tr><th>级别</th><th>定义</th><th>响应</th><th>同步</th><th>恢复目标</th><th>升级路径</th></tr>{sev}</table>
<h2>备件清单</h2>
<table><tr><th>备件</th><th>关键度</th><th>采购周期</th><th>最小库存</th><th>说明</th></tr>{spares}</table>
<h2>远程诊断边界</h2>
<div class="two">{policy}</div>
<h2>PM 计划</h2>
<table><tr><th>周期</th><th>工时</th><th>项目</th></tr>{pm}</table>
<h2>移交清单</h2>
<table><tr><th>项目</th><th>状态</th><th>说明</th></tr>{handover}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    sla = "".join(
        f'<tr><td>{html.escape(t["name"])}</td><td>{html.escape(t["window"])}</td>'
        f'<td>{html.escape(t["response"])}</td><td>{html.escape(t["p1_recovery"])}</td>'
        f'<td>{html.escape("、".join(t["includes"]))}</td>'
        f'<td>{html.escape("、".join(t["excludes"]))}</td>'
        f'<td>{html.escape(t["price_anchor"])}</td></tr>' for t in doc["sla_tiers"])
    sev = "".join(
        f'<tr><td>{s["level"]}</td><td>{html.escape(s["name"])}</td>'
        f'<td>{html.escape(s["response"])}</td><td>{html.escape(s["update"])}</td>'
        f'<td>{html.escape(s["recovery"])}</td><td>{html.escape(s["escalate"])}</td></tr>'
        for s in doc["severity"])
    spares = "".join(
        f'<tr><td>{html.escape(s["name"])}</td><td>{s["criticality"]}</td>'
        f'<td>{html.escape(s["lead_time"])}</td><td>{html.escape(s["min_stock"])}</td>'
        f'<td>{html.escape(s["note"])}</td></tr>' for s in doc["spares"])
    cards = []
    for key, title in (("allowed", "可以"), ("forbidden", "不可以")):
        items = "".join(f"<li>{html.escape(x)}</li>" for x in doc["remote_policy"][key])
        cards.append(f'<div class="card"><h3>{title}</h3><ul>{items}</ul></div>')
    items = "".join(f"<li>{html.escape(x)}</li>" for x in doc["remote_policy"]["controls"])
    cards.append(f'<div class="card"><h3>控制措施</h3><ul>{items}</ul></div>')
    policy = "".join(cards)
    pm = "".join(
        f'<tr><td>{html.escape(p["period"])}</td><td>{html.escape(p["effort"])}</td>'
        f'<td>{html.escape("、".join(p["items"]))}</td></tr>' for p in doc["pm_plan"])
    handover = "".join(
        f'<tr><td>{html.escape(h["item"])}</td>'
        f'<td><span class="badge {h["status"]}">{STATUS_LABEL[h["status"]]}</span></td>'
        f'<td>{html.escape(h["note"])}</td></tr>' for h in doc["handover"])
    return (TEMPLATE.replace("{finding}", html.escape(doc["finding"]))
            .replace("{sla}", sla).replace("{sev}", sev).replace("{spares}", spares)
            .replace("{policy}", policy).replace("{pm}", pm).replace("{handover}", handover)
            .replace("{boundary}", html.escape(doc["boundary"])))


def write_om_support(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "om_support.json"
    hp = out / "om_support.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(jp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="运维与支持结构")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_om_support()
    paths = write_om_support(doc, args.out)
    print(f"[om] sla={doc['stats']['sla']} spares={doc['stats']['spares']} handover={doc['stats']['handover']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
