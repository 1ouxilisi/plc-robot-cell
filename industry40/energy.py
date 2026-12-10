"""能源与可持续性估算（仿真口径，不是电表计量）。

用于把“节拍/OEE”扩展到工业 4.0 常看的 energy per good part、CO2e 与
示例电费。所有系数都可配置，报告里必须标注为估算值。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class EnergyConfig:
    robot_power_kw: float = 1.20
    conveyor_power_kw: float = 0.35
    controls_power_kw: float = 0.12
    idle_power_kw: float = 0.08
    grid_co2_kg_per_kwh: float = 0.5810
    electricity_cny_per_kwh: float = 0.65


@dataclass
class EnergyEstimate:
    total_kwh: float
    robot_kwh: float
    conveyor_kwh: float
    controls_kwh: float
    idle_kwh: float
    kwh_per_1000_good: float
    co2_kg: float
    cost_cny: float
    robot_active_s: float
    conveyor_run_s: float
    idle_s: float
    note: str = "仿真估算，不是电表计量；系数可配置"

    def to_dict(self) -> dict:
        return asdict(self)


def estimate_energy(result: dict, config: EnergyConfig | None = None) -> EnergyEstimate:
    cfg = config or EnergyConfig()
    total_s = float(result.get("time", {}).get("total_s", 0.0))
    run_s = float(result.get("time", {}).get("run_s", 0.0))
    count = int(result.get("counts", {}).get("placed", 0))
    good = int(result.get("counts", {}).get("good", 0))
    cycle = result.get("cycle", {})
    mean_s = float(cycle.get("mean_s", 0.0) or 0.0)

    robot_active_s = min(total_s, max(0.0, count * mean_s))
    conveyor_run_s = min(total_s, max(0.0, run_s))
    idle_s = max(0.0, total_s - run_s)

    robot_kwh = robot_active_s / 3600.0 * cfg.robot_power_kw
    conveyor_kwh = conveyor_run_s / 3600.0 * cfg.conveyor_power_kw
    controls_kwh = total_s / 3600.0 * cfg.controls_power_kw
    idle_kwh = idle_s / 3600.0 * cfg.idle_power_kw
    total_kwh = robot_kwh + conveyor_kwh + controls_kwh + idle_kwh
    intensity = total_kwh / good * 1000.0 if good else 0.0

    return EnergyEstimate(
        total_kwh=round(total_kwh, 4),
        robot_kwh=round(robot_kwh, 4),
        conveyor_kwh=round(conveyor_kwh, 4),
        controls_kwh=round(controls_kwh, 4),
        idle_kwh=round(idle_kwh, 4),
        kwh_per_1000_good=round(intensity, 3),
        co2_kg=round(total_kwh * cfg.grid_co2_kg_per_kwh, 4),
        cost_cny=round(total_kwh * cfg.electricity_cny_per_kwh, 2),
        robot_active_s=round(robot_active_s, 1),
        conveyor_run_s=round(conveyor_run_s, 1),
        idle_s=round(idle_s, 1),
    )
