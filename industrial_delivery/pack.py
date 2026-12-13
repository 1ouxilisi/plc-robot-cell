"""交付包入口：一条命令跑完全部交付模块，输出 pack.json / pack.html。

跑什么：readiness、data_intake、FAT/SAT、safety_gap、traceability、om_support、commercial。
FAT 的实际值直接读 out/scenarios/*/result.json，不用手抄。
边界：跑通不等于交付；SAT、认证、客户签字仍然只能由真实项目产生。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from industrial_delivery.commercial import build_commercial, write_commercial
from industrial_delivery.data_intake import sample_rows, validate_rows, write_intake
from industrial_delivery.fat_sat import build_fat_plan, evaluate_fat, write_fat
from industrial_delivery.om_support import build_om_support, write_om_support
from industrial_delivery.readiness import build_readiness, write_readiness
from industrial_delivery.safety_gap import build_safety_gap, write_safety_gap
from industrial_delivery.traceability import build_traceability, write_traceability

SCHEMA = "plc-scara/delivery-pack/1.0"
OUT = Path("out/delivery")
ROOT = Path(__file__).resolve().parents[1]

MODULE_FILES = {
    "readiness": ("readiness/readiness.json", "readiness/readiness.html"),
    "intake": ("intake/intake.json", "intake/intake.html"),
    "fat_sat": ("fat_sat/fat_sat.json", "fat_sat/fat_sat.html"),
    "safety_gap": ("safety_gap/safety_gap.json", "safety_gap/safety_gap.html"),
    "traceability": ("traceability/traceability.json", "traceability/traceability.html"),
    "om": ("om/om_support.json", "om/om_support.html"),
    "commercial": ("commercial/commercial.json", "commercial/commercial.html"),
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def fat_actuals(root: Path | None = None) -> dict[str, dict]:
    """从 out/scenarios 读实际值；缺文件就跳过（记 not_run，不编数）。"""
    base = (root or ROOT) / "out" / "scenarios"
    actuals: dict[str, dict] = {}

    def load(name: str) -> dict | None:
        p = base / name / "result.json"
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    d = load("baseline")
    if d:
        actuals["FAT-01"] = {"placed": d["counts"]["placed"], "uph": d["oee"]["uph"],
                             "oee": d["oee"]["oee"]}
    d = load("starved")
    if d:
        actuals["FAT-02"] = {"uph": d["oee"]["uph"], "oee": d["oee"]["oee"]}
    d = load("chatter")
    if d:
        actuals["FAT-03"] = {"placed": d["counts"]["placed"], "oee": d["oee"]["oee"]}
    d = load("fault_storm")
    if d:
        actuals["FAT-04"] = {"faults": d["counts"]["faults"],
                             "availability": d["oee"]["availability"]}
    d = load("estop")
    if d:
        actuals["FAT-05"] = {"estop_tripped": bool(d["faults"]["intervals"]),
                             "reset_ok": d["counts"]["placed"] > 0}
    return actuals


def build_pack(out_dir: str | Path = OUT) -> dict:
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)
    out = base / "pack"
    out.mkdir(parents=True, exist_ok=True)

    readiness = build_readiness()
    write_readiness(readiness, base / "readiness")

    intake = validate_rows(sample_rows())
    write_intake(intake, base / "intake")

    plan = build_fat_plan()
    actuals = fat_actuals()
    if intake.get("accepted"):
        actuals["FAT-06"] = {"accepted": True}
    fat = evaluate_fat(actuals, plan)
    fat["plan"] = plan
    write_fat(plan, base / "fat_sat")

    safety = build_safety_gap()
    write_safety_gap(safety, base / "safety_gap")

    trace = build_traceability()
    write_traceability(trace, base / "traceability")

    om = build_om_support()
    write_om_support(om, base / "om")

    com = build_commercial()
    write_commercial(com, base / "commercial")

    modules = [
        {"id": "readiness", "name": "交付 readiness", "status": "partial",
         "key": f"{readiness['stats']['score']}/100 · 在范围 {readiness['stats']['in_scope']}",
         "detail": readiness["finding"], "files": MODULE_FILES["readiness"]},
        {"id": "intake", "name": "真实数据接入", "status": "partial" if intake["accepted"] else "gap",
         "key": f"{intake['stats']['rows_valid']}/{intake['stats']['rows_total']} 行通过",
         "detail": intake["finding"], "files": MODULE_FILES["intake"]},
        {"id": "fat_sat", "name": "FAT / SAT", "status": "partial",
         "key": f"FAT {fat['stats']['pass']}/{sum(fat['stats'].values())} PASS · SAT 0",
         "detail": "FAT 可在仿真/测试台执行；SAT 没有现场，不能签字。",
         "files": MODULE_FILES["fat_sat"]},
        {"id": "safety_gap", "name": "安全生命周期", "status": "partial",
         "key": f"本方验证 {safety['stats']['by_status']['pass']}/8 · 客户侧缺口 "
                f"{safety['stats']['by_status']['gap']}",
         "detail": safety["finding"], "files": MODULE_FILES["safety_gap"]},
        {"id": "traceability", "name": "需求追溯", "status": "partial",
         "key": f"{trace['stats']['verified_coverage']}% 有证据（"
                f"{trace['stats']['by_status']['verified']}/{trace['stats']['total']}）",
         "detail": trace["finding"], "files": MODULE_FILES["traceability"]},
        {"id": "om", "name": "运维与支持", "status": "partial",
         "key": f"SLA 3 档 · 备件 {om['stats']['spares']} 类 · 移交 {om['stats']['handover']} 项",
         "detail": om["finding"], "files": MODULE_FILES["om"]},
        {"id": "commercial", "name": "商务与合同", "status": "partial",
         "key": f"SOW {com['stats']['sow']} 条 · 付款 {com['stats']['payment_share']}%",
         "detail": com["finding"], "files": MODULE_FILES["commercial"]},
    ]

    blockers = [
        {"blocker": "首个付费客户", "why": "无客户、无合同、无首付款",
         "owner": "你", "can_be_faked": False},
        {"blocker": "客户真实数据", "why": "已用 7 天仿真演练跑通并 9/9 检出缺陷；仍缺客户口径，签约后替换",
         "owner": "客户（不阻塞演示）", "can_be_faked": False},
    ]

    pack = {
        "schema": SCHEMA,
        "generated_at": _now(),
        "command": "python -m industrial_delivery.pack",
        "modules": modules,
        "stats": {
            "modules": len(modules),
            "fat_pass": fat["stats"]["pass"],
            "fat_total": sum(fat["stats"].values()),
            "sat": 0,
            "trace_coverage": trace["stats"]["verified_coverage"],
            "readiness_score": readiness["stats"]["score"],
            "gap_dimensions": len(readiness["hard_gaps"]),
            "out_of_scope": len(readiness["out_of_scope"]),
            "blockers": len(blockers),
        },
        "blockers": blockers,
        "finding": (
            f"一条命令出 {len(modules)} 个模块：readiness "
            f"{readiness['stats']['score']}/100、FAT {fat['stats']['pass']}/{sum(fat['stats'].values())}、"
            f"追溯覆盖 {trace['stats']['verified_coverage']}%、"
            f"在范围硬缺口 {len(readiness['hard_gaps'])} 个；"
            f"不承接 {len(readiness['out_of_scope'])} 项（SAT 现场、PL/SIL 认证）。"
            "结构能补的都补了；剩下只缺一个真实客户和客户数据，不缺模块。"
        ),
        "boundary": (
            "本包证明“交付结构完整”，不证明“已交付产线”。"
            "所有状态值来自仓库内代码与数据；现场与认证已划出服务范围。"
        ),
    }
    (out / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    (out / "pack.html").write_text(render_html(pack), encoding="utf-8")
    return pack


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>交付包入口 · 7 个模块</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:900px}
.stats{display:flex;gap:22px;margin:20px 0 8px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
table{width:100%;border-collapse:collapse;margin-top:16px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}
.mono{font-family:ui-monospace,monospace;color:#7fb2e6;font-size:12px}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.partial{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.gap{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / DELIVERY PACK / V54</div>
<h1>交付包入口：一条命令，七个模块</h1>
<div class="lead">{finding}</div>
<div class="stats">{stats}</div>
<table><tr><th>模块</th><th>状态</th><th>关键数</th><th>结论</th><th>文件</th></tr>{rows}</table>
<table><tr><th>阻塞项</th><th>为什么</th><th>只能由谁产生</th></tr>{blockers}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(pack: dict) -> str:
    stats = "".join(
        f'<div class="stat"><div class="n">{v}</div><div class="l">{label}</div></div>'
        for v, label in [(pack["stats"]["modules"], "模块"),
                         (pack["stats"]["fat_pass"], "FAT PASS"),
                         (pack["stats"]["sat"], "SAT"),
                         (f'{pack["stats"]["trace_coverage"]}%', "追溯覆盖"),
                         (pack["stats"]["readiness_score"], "readiness")]
    )
    rows = "".join(
        f'<tr><td class="name">{html.escape(m["name"])}</td>'
        f'<td><span class="badge {m["status"]}">{m["status"]}</span></td>'
        f'<td>{html.escape(m["key"])}</td><td>{html.escape(m["detail"])}</td>'
        f'<td class="mono">{html.escape(m["files"][0])}<br/>{html.escape(m["files"][1])}</td></tr>'
        for m in pack["modules"])
    blockers = "".join(
        f'<tr><td>{html.escape(b["blocker"])}</td><td>{html.escape(b["why"])}</td>'
        f'<td>{html.escape(b["owner"])}</td></tr>' for b in pack["blockers"])
    return (TEMPLATE.replace("{finding}", html.escape(pack["finding"]))
            .replace("{stats}", stats).replace("{rows}", rows)
            .replace("{blockers}", blockers).replace("{boundary}", html.escape(pack["boundary"])))


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="交付包入口")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    pack = build_pack(args.out)
    print(f"[pack] modules={pack['stats']['modules']} fat={pack['stats']['fat_pass']}"
          f"/{pack['stats']['fat_total']} coverage={pack['stats']['trace_coverage']}%")
    print(f"  json={Path(args.out) / 'pack' / 'pack.json'}")


if __name__ == "__main__":
    main()
