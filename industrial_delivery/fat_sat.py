"""FAT/SAT 计划：把 5 个仿真验收场景变成可执行的工厂/现场验收用例。

不是新仿真：只把已有场景写成 FAT/SAT 用例、判据、证据和 punch list。
边界：FAT 可以在仿真/测试台执行；SAT 必须有真实产线与客户签字，当前没有。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "plc-scara/fat-sat/1.0"
OUT = Path("out/delivery/fat_sat")

FAT_CASES = [
    {
        "id": "FAT-01", "scenario": "baseline", "type": "FAT",
        "objective": "600 s baseline：节拍、OEE、质量口径可复现",
        "preconditions": "仿真/测试台、seed=7、演示参数、10 ms 扫描",
        "steps": ["清空计数", "运行 600 s", "导出 counts/oee JSON", "核对 UPH 与 OEE"],
        "expected": {"placed": 143, "uph": 858, "oee": 0.946},
        "tolerance": {"placed": 0, "uph": 1, "oee": 0.001},
        "evidence": "out/scenarios/baseline/result.json",
    },
    {
        "id": "FAT-02", "scenario": "starved", "type": "FAT",
        "objective": "来料不足时，瓶颈从机器人切到上游供料",
        "preconditions": "supply_interval 4.8–5.8 s/件，其余同 baseline",
        "steps": ["设置来料间隔", "运行 600 s", "核对 UPH/OEE 下降方向"],
        "expected": {"uph": 666, "oee": 0.743},
        "tolerance": {"uph": 2, "oee": 0.002},
        "evidence": "out/scenarios/starved/result.json",
    },
    {
        "id": "FAT-03", "scenario": "chatter", "type": "FAT",
        "objective": "传感器抖动注入后，120 ms 去抖仍保持产出",
        "preconditions": "chatter_per_s=0.2，其余同 baseline",
        "steps": ["注入 127 次抖动", "运行 600 s", "核对产出与 OEE"],
        "expected": {"placed": 145, "oee": 0.952},
        "tolerance": {"placed": 2, "oee": 0.003},
        "evidence": "out/scenarios/chatter/result.json",
    },
    {
        "id": "FAT-04", "scenario": "fault_storm", "type": "FAT",
        "objective": "故障率 3% 时，故障可恢复、可用率不崩",
        "preconditions": "fault_rate=0.03，seed=17",
        "steps": ["设置故障率", "运行 600 s", "核对故障次数/恢复/可用率"],
        "expected": {"faults": 5, "availability": 0.973},
        "tolerance": {"faults": 1, "availability": 0.003},
        "evidence": "out/scenarios/fault_storm/result.json",
    },
    {
        "id": "FAT-05", "scenario": "estop", "type": "FAT",
        "objective": "180 s 急停 5 s：安全回路切断、故障锁存、复位后恢复",
        "preconditions": "estop_at=180.0，estop_hold=5.0",
        "steps": ["运行到 180 s", "触发急停", "确认输出切断/锁存", "复位", "确认恢复"],
        "expected": {"estop_tripped": True, "reset_ok": True},
        "tolerance": {},
        "evidence": "out/scenarios/estop/result.json",
    },
    {
        "id": "FAT-06", "scenario": "data_intake", "type": "FAT",
        "objective": "客户数据先过六道质量门，再进入复算",
        "preconditions": "1 周 CSV/JSON，字段 ts/asset_id/signal/value",
        "steps": ["跑 data_intake", "核对 schema/时间戳/单位/缺失/异常", "签字确认数据口径"],
        "expected": {"accepted": True},
        "tolerance": {},
        "evidence": "out/delivery/intake/intake.json",
    },
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_fat_plan() -> dict:
    cases = [dict(c) for c in FAT_CASES]
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "stats": {"total": len(cases), "fat": sum(c["type"] == "FAT" for c in cases),
                  "sat": sum(c["type"] == "SAT" for c in cases)},
        "cases": cases,
        "signoff": {
            "required_fields": ["用例 ID", "实际值", "判定", "证据路径", "执行人", "客户签字"],
            "punch_list": ["未通过用例", "偏差描述", "责任方", "关闭日期", "复测结果"],
            "boundary": "FAT 可在仿真/测试台执行；SAT 必须有真实产线与客户签字。",
        },
        "finding": (
            "FAT 可以在仿真/测试台先跑；SAT 没有现场，不能签字。"
            "这张表把“能验什么、不能验什么”先写死，避免拿 FAT 冒充 SAT。"
        ),
    }


def evaluate_fat(actual_by_id: dict[str, dict], plan: dict | None = None) -> dict:
    plan = plan or build_fat_plan()
    results = []
    for case in plan["cases"]:
        actual = actual_by_id.get(case["id"])
        if actual is None:
            results.append({"id": case["id"], "scenario": case["scenario"],
                            "status": "not_run", "failures": []})
            continue
        failures = []
        for key, expected in case["expected"].items():
            got = actual.get(key)
            if isinstance(expected, bool):
                ok = bool(got) is expected
            elif isinstance(expected, str):
                ok = str(got) == expected
            elif isinstance(expected, (int, float)) and isinstance(got, (int, float)):
                tol = float(case.get("tolerance", {}).get(key, 0))
                ok = abs(float(got) - float(expected)) <= tol
            else:
                ok = got == expected
            if not ok:
                failures.append({"key": key, "expected": expected, "actual": got})
        results.append({"id": case["id"], "scenario": case["scenario"],
                        "status": "pass" if not failures else "fail",
                        "failures": failures})
    counts = {"pass": 0, "fail": 0, "not_run": 0}
    for r in results:
        counts[r["status"]] += 1
    return {
        "schema": "plc-scara/fat-sat-result/1.0",
        "generated_at": _now(),
        "stats": counts,
        "results": results,
        "punches": [r for r in results if r["status"] == "fail"],
        "finding": (
            "全部通过" if counts["fail"] == 0 and counts["not_run"] == 0
            else f"{counts['fail']} 个失败、{counts['not_run']} 个未执行；失败项进入 punch list"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>FAT/SAT 计划 · 6 个用例</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1180px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:880px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / FAT-SAT / V54</div>
<h1>FAT/SAT：6 个用例，先写死判据</h1>
<div class="lead">{finding}</div>
<table><tr><th>ID</th><th>场景</th><th>目标</th><th>期望</th><th>证据</th></tr>{rows}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(plan: dict) -> str:
    rows = "".join(
        f'<tr><td class="name">{html.escape(c["id"])}</td>'
        f'<td>{html.escape(c["scenario"])}</td><td>{html.escape(c["objective"])}</td>'
        f'<td>{html.escape(json.dumps(c["expected"], ensure_ascii=False))}</td>'
        f'<td>{html.escape(c["evidence"])}</td></tr>' for c in plan["cases"])
    return (TEMPLATE.replace("{rows}", rows).replace("{finding}", html.escape(plan["finding"]))
            .replace("{boundary}", html.escape(plan["signoff"]["boundary"])))


def write_fat(plan: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "fat_sat.json"
    cp = out / "fat_sat.csv"
    hp = out / "fat_sat.html"
    jp.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(plan), encoding="utf-8")
    fields = ["id", "scenario", "type", "objective", "preconditions",
              "steps", "expected", "tolerance", "evidence"]
    with cp.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for c in plan["cases"]:
            row = dict(c)
            row["steps"] = " | ".join(c["steps"])
            row["expected"] = json.dumps(c["expected"], ensure_ascii=False)
            row["tolerance"] = json.dumps(c.get("tolerance", {}), ensure_ascii=False)
            writer.writerow(row)
    return {"json": str(jp), "csv": str(cp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="FAT/SAT 计划")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    plan = build_fat_plan()
    paths = write_fat(plan, args.out)
    print(f"[fat_sat] cases={plan['stats']['total']} fat={plan['stats']['fat']} sat={plan['stats']['sat']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
