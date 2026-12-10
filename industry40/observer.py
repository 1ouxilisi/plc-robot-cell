"""仿真观察者：把 10 ms 控制循环抽成工业 4.0 遥测与事件。

设计原则：观察者只读仿真对象，不写 PLC/机器人状态，不改变控制结果；
关闭观察者时，原有 53 项测试与验收数字保持不变。
"""
from __future__ import annotations

import math
from typing import Any

from .historian import Historian


class Industry40Observer:
    def __init__(self, historian: Historian | None = None, sample_dt: float = 1.0):
        self.historian = historian
        self.sample_dt = max(0.05, float(sample_dt))
        self.last_sample_t = -1e9
        self._last_spawned = 0
        self._last_cycles = 0
        self._last_scraps = 0
        self._last_fault = False
        self._last_binfull = False
        self._last_estop = False
        self.started_at = 0.0

    # ---------- lifecycle ----------
    def on_start(self, sim) -> None:
        self.started_at = 0.0
        self.last_sample_t = -1e9
        self._last_spawned = 0
        self._last_cycles = 0
        self._last_scraps = 0
        self._last_fault = False
        self._last_binfull = False
        self._last_estop = False
        self._event(0.0, "SIM_START", "Line-01", {
            "duration_s": sim.cfg.duration,
            "seed": sim.cfg.seed,
            "dt_s": sim.cfg.dt,
        })

    def on_tick(self, sim, t: float) -> None:
        self._detect_events(sim, t)
        if t - self.last_sample_t >= self.sample_dt:
            self._sample(sim, t)
            self.last_sample_t = t

    def on_finish(self, sim, result: dict) -> None:
        counts = result.get("counts", {})
        oee = result.get("oee", {})
        self._event(sim.cfg.duration, "SIM_FINISH", "Line-01", {
            "placed": counts.get("placed", 0),
            "good": counts.get("good", 0),
            "rework": counts.get("rework", 0),
            "scrap": counts.get("scrap", 0),
            "oee": round(float(oee.get("oee", 0.0)), 4),
            "uph": round(float(oee.get("uph", 0.0)), 1),
        })
        if self.historian:
            self.historian.write_kpi(sim.cfg.duration, {
                "oee": round(float(oee.get("oee", 0.0)), 4),
                "uph": round(float(oee.get("uph", 0.0)), 1),
                "placed": counts.get("placed", 0),
                "good": counts.get("good", 0),
                "scrap": counts.get("scrap", 0),
                "faults": counts.get("faults", 0),
            })

    # ---------- internals ----------
    def _event(self, t: float, event_type: str, asset_id: str | None, payload: dict) -> None:
        if self.historian:
            self.historian.write_event(t, event_type, asset_id, payload)

    def _detect_events(self, sim, t: float) -> None:
        spawned = int(getattr(sim.cell, "total_spawned", 0))
        if spawned > self._last_spawned:
            for part in getattr(sim.cell, "spawned", [])[self._last_spawned:spawned]:
                self._event(part.spawn_t, "PART_SPAWNED", "Cell-01", {
                    "part_id": part.pid, "defect": bool(part.defect),
                    "spawn_t": round(part.spawn_t, 3),
                })
            self._last_spawned = spawned

        cycles = getattr(sim.robot, "cycles", [])
        if len(cycles) > self._last_cycles:
            for c in cycles[self._last_cycles:]:
                self._event(c.t_done, "CYCLE_COMPLETED", "Robot-01", {
                    "part_id": c.part_id, "bin": c.bin_name, "defect": bool(c.defect),
                    "cycle_s": round(c.duration, 3), "retried": bool(c.retried),
                })
            self._last_cycles = len(cycles)

        scraps = getattr(sim.cell.state, "scraps", [])
        if len(scraps) > self._last_scraps:
            for s in scraps[self._last_scraps:]:
                self._event(float(s.get("t", t)), "PART_SCRAPPED", "Cell-01", {
                    "part_id": s.get("pid"), "reason": s.get("reason"),
                })
            self._last_scraps = len(scraps)

        fault = bool(sim.plc.get("%M0.3"))
        if fault != self._last_fault:
            self._event(t, "FAULT_RAISED" if fault else "FAULT_CLEARED", "PLC-01", {
                "fault": fault, "robot_state": getattr(sim.robot, "state", None),
            })
            self._last_fault = fault

        binfull = bool(sim.plc.get("%M1.1"))
        if binfull != self._last_binfull:
            self._event(t, "BIN_FULL" if binfull else "BIN_CHANGED", "Conveyor-01", {
                "bin_full": binfull,
                "c2": sim.plc.counter_value("C2"),
                "c3": sim.plc.counter_value("C3"),
            })
            self._last_binfull = binfull

        estop = bool(getattr(sim, "estop_active", False))
        if estop != self._last_estop:
            self._event(t, "ESTOP_ACTIVE" if estop else "ESTOP_RELEASED", "Safety-01", {
                "estop": estop,
            })
            self._last_estop = estop

    def _sample(self, sim, t: float) -> None:
        if not self.historian:
            return
        state = "fault" if sim.plc.get("%M0.3") else (
            "binfull" if sim.plc.get("%M1.1") else (
                "cycle" if sim.plc.get("%M0.1") else (
                    "run" if sim.plc.get("%M0.0") else "stop")))
        values: list[tuple[str, str, Any, str | None]] = [
            ("Line-01", "OperationalData/State", state, None),
            ("Line-01", "OperationalData/Count", sim.plc.counter_value("C1"), "pcs"),
            ("Line-01", "OperationalData/Rework", sim.plc.counter_value("C4"), "pcs"),
            ("Cell-01", "OperationalData/PartsOnBelt", len(sim.cell.state.parts), "pcs"),
            ("PLC-01", "Program/ScanCount", sim.plc.scan_count, "scans"),
            ("Robot-01", "Kinematics/Q1", round(float(sim.robot.q1), 3), "deg"),
            ("Robot-01", "Kinematics/Q2", round(float(sim.robot.q2), 3), "deg"),
            ("Robot-01", "Kinematics/X", round(float(sim.robot.x), 2), "mm"),
            ("Robot-01", "Kinematics/Y", round(float(sim.robot.y), 2), "mm"),
            ("Robot-01", "Kinematics/Z", round(float(sim.robot.z), 2), "mm"),
            ("Robot-01", "OperationalData/State", getattr(sim.robot, "state", "UNKNOWN"), None),
        ]
        for asset_id, signal, value, unit in values:
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                continue
            self.historian.write_telemetry(t, asset_id, signal, value, unit=unit)
