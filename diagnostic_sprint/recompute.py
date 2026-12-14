"""生成独立复算脚本：不依赖本项目，对方可自行验证关键数。"""
from __future__ import annotations

TEMPLATE = '''#!/usr/bin/env python3
"""独立复算脚本（{code}）。只依赖标准库，不依赖本交付方的仓库。

用法：
    python recompute-{code}.py                 # 读同目录 计算轨迹-{code}.json
    python recompute-{code}.py --trail xxx.json

它会用与结论页相同的公式重算缺口、年损失、压停机回收期、第二台回收期，
并与交付方记录的值逐项比对；不一致会退出码 1。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 与交付方一致的模型常量（来自 600 s baseline 与投资口径）
CAPACITY_AT_10MIN = 4919.0   # 换型 10 min 时的单班净产能（件/班）
SHIFT_MIN = 480.0            # 单班可用时间
SETUP_REF_MIN = 10.0         # 基准换型时间
PLAN_GAIN_PCS = 180.0        # 压计划停机可回收（件/班）
PLAN_CAPEX_CNY = 20000.0     # 压停机投入（元）
SECOND_CAPEX_CNY = 450000.0  # 第二台设备（元）
SECOND_MAINT_CNY = 27000.0   # 第二台年维护（元/年）


def recompute(case: dict) -> dict:
    demand = float(case["demand_pcs_per_shift"])
    margin = float(case["margin_cny_per_piece"])
    days = float(case["days_per_year"])
    setup = float(case["changeover_min"])
    capacity = max(CAPACITY_AT_10MIN * (SHIFT_MIN - setup) / (SHIFT_MIN - SETUP_REF_MIN),
                   CAPACITY_AT_10MIN * 0.3)
    gap = max(0.0, demand - capacity)
    annual_lost = gap * margin * days
    plan_gain = min(gap, PLAN_GAIN_PCS)
    plan_pay = (PLAN_CAPEX_CNY / (plan_gain * margin * days) * 12.0) if plan_gain > 0 else None
    second_net = gap * margin * days - SECOND_MAINT_CNY
    second_pay = (SECOND_CAPEX_CNY / second_net * 12.0) if second_net > 0 else None
    return {
        "capacity_pcs": round(capacity, 1),
        "gap_pcs": round(gap, 1),
        "annual_lost_cny": round(annual_lost, 0),
        "plan_payback_months": round(plan_pay, 1) if plan_pay else None,
        "second_payback_months": round(second_pay, 1) if second_pay else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trail", default=str(Path(__file__).with_name("计算轨迹-{code}.json")))
    args = ap.parse_args()
    trail = json.loads(Path(args.trail).read_text(encoding="utf-8"))
    got = recompute(trail["case"])
    rec = {
        "capacity_pcs": trail["diagnosis"].get("capacity_pcs_per_shift"),
        "gap_pcs": trail["diagnosis"]["gap_pcs"],
        "annual_lost_cny": trail["diagnosis"]["annual_lost_contribution_cny"],
        "plan_payback_months": next(
            (x.get("payback_months") for x in trail["levers"] if x["key"] == "plan_stop"),
            None),
        "second_payback_months": next(
            (x.get("payback_months") for x in trail["levers"] if x["key"] == "second_machine"),
            None),
    }
    print(f"首选动作：{trail['diagnosis']['top_action']['label']}")
    print(f"{'项':<24}{'复算':>12}{'记录':>12}")
    ok = True
    for key, value in got.items():
        ref = rec[key]
        if value is None or ref is None:
            match = value == ref
        elif key.endswith("cny"):
            match = abs(value - ref) <= 1.0
        else:
            match = abs(value - ref) <= 0.05
        ok = ok and match
        print(f"{key:<24}{str(value):>12}{str(ref):>12}  {'OK' if match else 'MISMATCH'}")
    print("结论：可复算，数字一致。" if ok else "结论：有差异，先核对 case 与口径，不要直接引用。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''


def render_recompute(code: str) -> str:
    return TEMPLATE.replace("{code}", code)


def write_recompute(code: str, path: str) -> str:
    text = render_recompute(code)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path
