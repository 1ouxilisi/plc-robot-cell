"""把仿真结果转成 AI 可读的遥测快照与告警。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("baseline", "starved", "chatter", "fault_storm", "estop")


def load_result(scenario: str) -> dict:
    path = ROOT / "out" / "scenarios" / scenario / "result.json"
    if not path.exists():
        raise FileNotFoundError(f"缺少 {path}，先运行 python analysis/run_scenarios.py")
    return json.loads(path.read_text(encoding="utf-8"))


def snapshot(result: dict, scenario: str) -> dict:
    c, o, cyc, tm, r = (result["counts"], result["oee"], result["cycle"],
                        result["time"], result["robot"])
    alarms: list[dict] = []

    def add(level: str, code: str, text: str) -> None:
        alarms.append({"level": level, "code": code, "text": text})

    if o["oee"] < 0.85:
        add("high", "OEE_LOW", f"OEE {o['oee']*100:.1f}% 低于 85%")
    if o["availability"] < 0.95:
        add("high", "AVAIL_LOW", f"可用率 {o['availability']*100:.1f}% 低于 95%")
    if c["faults"] >= 4:
        add("high", "FAULT_FREQ", f"{c['faults']} 次非计划停机，MTTR {result['faults']['mttr_s']:.1f} s")
    if o["performance"] < 0.85:
        add("medium", "PERF_LOW", f"性能 {o['performance']*100:.1f}%，节拍利用率不足")
    if o["quality"] < 0.97:
        add("medium", "QUALITY_LOW", f"质量 {o['quality']*100:.1f}%，不良/报废偏高")
    if r["max_torque_ratio"] > 0.85:
        add("medium", "TORQUE_MARGIN", f"力矩占比 {r['max_torque_ratio']*100:.0f}%，余量不足")
    if c["chatter_events"] > 0:
        add("info", "CHATTER", f"注入 {c['chatter_events']} 次光电抖动")
    if c["bin_changes"] > 0:
        add("info", "BIN_CHANGE", f"{c['bin_changes']} 次计划换箱")

    config = result.get("config", {})
    supply = config.get("supply_interval") or [0, 0]
    bottleneck = "balanced"
    if scenario == "estop":
        bottleneck = "safety_stop"
    elif o["quality"] < 0.97:
        bottleneck = "quality"
    elif o["availability"] < 0.98:
        bottleneck = "robot_reliability"
    elif o["performance"] < 0.90:
        bottleneck = "upstream"
    elif o["oee"] >= 0.90:
        bottleneck = "robot_cycle"

    return {
        "scenario": scenario,
        "config": config,
        "kpi": {
            "placed": c["placed"], "good": c["good"], "rework": c["rework"], "scrap": c["scrap"],
            "uph": round(o["uph"]), "quality_uph": round(o["good_uph"]),
            "oee_pct": round(o["oee"] * 100, 1),
            "availability_pct": round(o["availability"] * 100, 1),
            "performance_pct": round(o["performance"] * 100, 1),
            "quality_pct": round(o["quality"] * 100, 1),
            "cycle_p50_s": round(cyc["p50_s"], 2), "cycle_p95_s": round(cyc["p95_s"], 2),
            "takt_s": round(cyc["takt_s"], 2),
            "planned_stop_s": round(tm["planned_stop_s"], 1),
            "unplanned_stop_s": round(tm["unplanned_stop_s"], 1),
            "faults": c["faults"], "mttr_s": round(result["faults"]["mttr_s"], 2),
            "bin_changes": c["bin_changes"], "chatter_events": c["chatter_events"],
            "max_joint_speed": round(r["max_joint_speed_deg_s"]),
            "torque_ratio_pct": round(r["max_torque_ratio"] * 100, 1),
            "torque_nm": round(r["max_torque_nm"], 1),
        },
        "supply_interval_s": supply,
        "bottleneck": bottleneck,
        "bottleneck_label": {"upstream": "上游来料", "robot_reliability": "机器人可靠性",
                             "quality": "质量/工艺", "robot_cycle": "机器人节拍",
                             "safety_stop": "安全停机", "balanced": "均衡"}[bottleneck],
        "alarms": alarms,
    }


def to_prompt_json(snap: dict) -> str:
    return json.dumps(snap, ensure_ascii=False, indent=2)
