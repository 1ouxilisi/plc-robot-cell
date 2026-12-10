"""预测性维护：健康分、风险等级、RUL 与行动建议。

这是可解释的规则/指标模型，不是经过寿命试验标定的 RUL 算法。它把
力矩余量、故障率、抓取重试、可用率、节拍漂移、传感器抖动和急停
事件合成一个 health score，用于演示“从报警到预测”的工业 4.0 逻辑。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field


@dataclass
class MaintenanceDriver:
    key: str
    label: str
    value: float
    penalty: float
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MaintenanceAssessment:
    health_score: float
    risk: str
    rul_cycles: int
    top_driver: str
    top_driver_label: str
    drivers: list[MaintenanceDriver] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    anomaly_score: float = 0.0
    baseline_used: bool = False
    note: str = "规则/指标模型；RUL 未经过寿命试验标定，仅用于演示与排程参考"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["drivers"] = [d.to_dict() for d in self.drivers]
        return data


_ACTIONS = {
    "fault_rate": "复核机器人重复定位、真空/伺服报警与 PLC 8 s 超时记录；把故障间隔纳入班次点检。",
    "torque": "复核 J1/J2 减速器、负载与轨迹速度；力矩占比接近 85% 时降低加速度或减载。",
    "retry_rate": "检查真空压力、吸盘磨损与工件定位；抓取重试连续上升时先换吸盘。",
    "availability": "分析非计划停机区间与 MTTR；把高频故障做成首件/班次检查项。",
    "cycle_drift": "对比基线节拍，复核轨迹速度、挡停放行与上游来料；先排除上游再看机器人。",
    "chatter": "检查 PE1 安装、屏蔽与 120 ms 去抖；抖动事件升高时先做传感器点检。",
    "estop": "复核安全回路、急停复位与安全门联锁；急停后必须确认工件与机器人状态再重启。",
}


def assess_maintenance(result: dict, baseline: dict | None = None,
                       scenario: str = "") -> MaintenanceAssessment:
    counts = result.get("counts", {})
    oee = result.get("oee", {})
    cycle = result.get("cycle", {})
    robot = result.get("robot", {})
    config = result.get("config", {})

    placed = max(1, int(counts.get("placed", 0)))
    faults = int(counts.get("faults", 0))
    retries = int(counts.get("retries", 0))
    chatter = int(counts.get("chatter_events", 0))
    torque = float(robot.get("max_torque_ratio", 0.0) or 0.0)
    availability = float(oee.get("availability", 0.0) or 0.0)
    fault_rate = faults / placed * 100.0
    retry_rate = retries / placed * 100.0

    base_p50 = float((baseline or {}).get("cycle", {}).get("p50_s", cycle.get("p50_s", 0.0)) or 0.0)
    p95 = float(cycle.get("p95_s", 0.0) or 0.0)
    drift = max(0.0, (p95 - base_p50 * 1.05) / max(base_p50, 1e-9))
    estop = bool(config.get("estop_at") is not None) or scenario == "estop"

    drivers = [
        MaintenanceDriver(
            "torque", "力矩余量", torque,
            max(0.0, (torque - 0.65) / 0.35 * 20.0),
            f"最大力矩占比 {torque*100:.1f}%（阈值 85%）",
        ),
        MaintenanceDriver(
            "fault_rate", "非计划停机", fault_rate,
            min(25.0, fault_rate * 6.0) + (5.0 if faults >= 4 else 0.0),
            f"{faults} 次 / {placed} 件 = {fault_rate:.1f} 次/百件",
        ),
        MaintenanceDriver(
            "retry_rate", "抓取重试", retry_rate,
            min(10.0, retry_rate * 0.8),
            f"{retries} 次重试 / {placed} 件",
        ),
        MaintenanceDriver(
            "availability", "可用率", availability,
            max(0.0, (0.98 - availability) / 0.03 * 15.0),
            f"可用率 {availability*100:.1f}%（目标 ≥98%）",
        ),
        MaintenanceDriver(
            "cycle_drift", "节拍漂移", drift,
            min(10.0, drift * 100.0 * 0.8),
            f"P95 {p95:.2f} s vs 基线 P50 {base_p50:.2f} s",
        ),
        MaintenanceDriver(
            "chatter", "传感器抖动", float(chatter),
            min(10.0, chatter / 20.0),
            f"{chatter} 次光电抖动",
        ),
        MaintenanceDriver(
            "estop", "急停事件", 1.0 if estop else 0.0,
            15.0 if estop else 0.0,
            "班次内出现急停" if estop else "无急停",
        ),
    ]
    drivers.sort(key=lambda d: d.penalty, reverse=True)
    penalties = sum(d.penalty for d in drivers)
    health = max(0.0, min(100.0, 100.0 - penalties))
    if health >= 85:
        risk = "low"
    elif health >= 70:
        risk = "medium"
    else:
        risk = "high"

    top = drivers[0] if drivers else None
    actions: list[str] = []
    for d in drivers:
        if d.penalty >= 2.0 and d.key in _ACTIONS:
            actions.append(_ACTIONS[d.key])
    if not actions:
        actions.append("保持班次点检；当前指标未见明显劣化。")

    return MaintenanceAssessment(
        health_score=round(health, 1),
        risk=risk,
        rul_cycles=max(0, int((health - 50.0) / 0.25)),
        top_driver=top.key if top else "none",
        top_driver_label=top.label if top else "无",
        drivers=drivers,
        actions=actions[:4],
        anomaly_score=round(min(1.0, penalties / 50.0), 2),
        baseline_used=baseline is not None,
    )
