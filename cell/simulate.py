"""仿真主循环：软 PLC + 输送单元 + SCARA 控制器，10 ms 同步扫描。"""
from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

from plc.runtime import SoftPLC
from robot.scara import Scara
from robot.trajectory import plan_linear

from . import layout as L
from .model import Cell
from .robot_controller import RobotController


@dataclass
class SimConfig:
    duration: float = 600.0
    seed: int = 42
    dt: float = 0.01
    fault_rate: float = L.ROBOT_FAULT_RATE
    defect_rate: float = L.DEFECT_RATE
    chatter_per_s: float = 0.0     # 传感器抖动（假信号）频率
    supply_interval: tuple[float, float] = L.SUPPLY_INTERVAL
    estop_at: float | None = None  # 急停注入时刻
    estop_hold: float = 3.0
    record_timeline: bool = True


@dataclass
class Interval:
    start: float
    end: float | None = None

    @property
    def duration(self) -> float:
        return (self.end if self.end is not None else 0.0) - self.start


class Simulation:
    def __init__(self, config: SimConfig | None = None, program_path: str | Path | None = None,
                 plc=None, observer=None):
        self.cfg = config or SimConfig()
        self.rng = random.Random(self.cfg.seed)
        # 可选观察者：工业 4.0 数据采集/数字孪生挂载点；默认 None，不改变原有行为。
        self.observer = observer
        program = program_path or Path(__file__).resolve().parents[1] / "plc" / "program.il"
        # plc 可注入 RemotePLC 等兼容对象；默认仍是本地 SoftPLC。
        self.plc = plc if plc is not None else SoftPLC(program, scan_ms=int(self.cfg.dt * 1000))
        self.scara = Scara(base=L.ROBOT_BASE)
        self.cell = Cell(self.rng, supply_interval=self.cfg.supply_interval,
                         defect_rate=self.cfg.defect_rate)
        self.robot = RobotController(self.cell, self.scara, self.rng, fault_rate=self.cfg.fault_rate)

        self.t = 0.0
        self.cycles: list[dict] = []
        self.timeline: list[dict] = []
        self.fault_intervals: list[Interval] = []
        self.binfull_intervals: list[Interval] = []
        self._fault_open: Interval | None = None
        self._binfull_open: Interval | None = None
        self.reset_until = 0.0
        self.chatter_events = 0
        self._chatter_until = 0.0
        self._chatter_low_until = 0.0
        self._prev_q02 = False
        self.estop_active = False
        self._estop_released_at: float | None = None
        self.start_until = 1.4
        self._last_reset = -10.0
        self._start_after_reset_at: float | None = None

    # ------------------------------------------------------------------
    def run(self) -> dict:
        steps = int(self.cfg.duration / self.cfg.dt)
        if self.observer is not None:
            self.observer.on_start(self)
        for i in range(steps):
            self.t = i * self.cfg.dt
            self._tick()
            if self.observer is not None:
                self.observer.on_tick(self, self.t)
            if self.cfg.record_timeline and i % 10 == 0:
                self._record()
        self._close_intervals()
        result = self._result()
        if self.observer is not None:
            self.observer.on_finish(self, result)
        return result

    def _tick(self) -> None:
        cfg = self.cfg
        # ---- 外部按钮与安全信号 ----
        start = 1.0 <= self.t <= self.start_until
        stop_ok = True
        if cfg.estop_at is not None and cfg.estop_at <= self.t < cfg.estop_at + cfg.estop_hold:
            if not self.estop_active:
                self.estop_active = True
                self.robot.emergency_stop(self.t)
        elif cfg.estop_at is not None and self.t >= cfg.estop_at + cfg.estop_hold:
            if self.estop_active:
                self.estop_active = False
                self._estop_released_at = self.t
                self.robot.release_estop()
        estop = not self.estop_active
        door = True

        # ---- 故障后的复位与重启（模拟操作员）----
        fault_prev = self.plc.get("%M0.3")
        reset_pulse = self.t < self.reset_until
        if (fault_prev and not self.robot.fault and self._fault_open is not None
                and self.t - self._fault_open.start > 1.5
                and self.t - self._last_reset > 1.0):
            self.reset_until = self.t + 0.1
            self._last_reset = self.t
            self._start_after_reset_at = self.t + 0.4
            reset_pulse = True
        if self._start_after_reset_at is not None and self.t >= self._start_after_reset_at:
            self.start_until = self.t + 0.2
            start = True
            self._start_after_reset_at = None

        # ---- 传感器（含抖动注入）----
        pe1 = self.cell.pe1()
        if cfg.chatter_per_s > 0 and self.rng.random() < cfg.chatter_per_s * cfg.dt:
            self.chatter_events += 1
            if pe1:
                self._chatter_low_until = self.t + 0.03
            else:
                self._chatter_until = self.t + 0.03
        if self.t < self._chatter_until:
            pe1 = True
        if self.t < self._chatter_low_until:
            pe1 = False

        inputs = {
            "%I0.0": start,
            "%I0.1": stop_ok,
            "%I0.2": estop,
            "%I0.3": door,
            "%I0.4": pe1,
            "%I1.4": reset_pulse,
            **self.robot.status_bits(),
        }
        self.plc.write_inputs(inputs)
        self.plc.scan()

        # ---- 输出到现场 ----
        belt_on = self.plc.get("%Q0.0")
        stopper = self.plc.get("%Q0.1")
        self.cell.step(cfg.dt, self.t, belt_on, stopper)

        # ---- PLC 启动脉冲上升沿 -> 机器人 ----
        q02 = self.plc.get("%Q0.2")
        if q02 and not self._prev_q02:
            self.robot.command_start(self.t)
        self._prev_q02 = q02

        self.robot.step(cfg.dt, self.t)

        fault = self.plc.get("%M0.3")
        # ---- 记录停机区间 ----
        self._track_intervals(fault)

    def _track_intervals(self, fault: bool) -> None:
        binfull = self.plc.get("%M1.1")
        if fault and self._fault_open is None:
            self._fault_open = Interval(self.t)
        elif not fault and self._fault_open is not None:
            self._fault_open.end = self.t
            self.fault_intervals.append(self._fault_open)
            self._fault_open = None

        if binfull and self._binfull_open is None:
            self._binfull_open = Interval(self.t)
        elif not binfull and self._binfull_open is not None:
            self._binfull_open.end = self.t
            self.binfull_intervals.append(self._binfull_open)
            self._binfull_open = None

    def _close_intervals(self) -> None:
        for bucket, opener in (
            (self.fault_intervals, self._fault_open),
            (self.binfull_intervals, self._binfull_open),
        ):
            if opener is not None:
                opener.end = self.cfg.duration
                bucket.append(opener)
        self._fault_open = None
        self._binfull_open = None

    def _record(self) -> None:
        state = "fault" if self.plc.get("%M0.3") else (
            "binfull" if self.plc.get("%M1.1") else ("cycle" if self.plc.get("%M0.1") else (
                "run" if self.plc.get("%M0.0") else "stop")))
        self.timeline.append({
            "t": round(self.t, 2),
            "state": state,
            "count": self.plc.counter_value("C1"),
            "rework": self.plc.counter_value("C4"),
            "belt": int(self.plc.get("%Q0.0")),
            "stopper": int(self.plc.get("%Q0.1")),
            "robot": self.robot.state,
            "robot_x": round(self.robot.x, 1),
            "robot_y": round(self.robot.y, 1),
            "robot_z": round(self.robot.z, 1),
            "q1": round(self.robot.q1, 2),
            "q2": round(self.robot.q2, 2),
            "parts_on_belt": len(self.cell.state.parts),
        })

    # ------------------------------------------------------------------
    def _result(self) -> dict:
        cfg = self.cfg
        total = cfg.duration
        planned_stop = sum(i.duration for i in self.binfull_intervals)
        unplanned = sum(i.duration for i in self.fault_intervals)
        planned_time = total - planned_stop
        run_time = max(1e-9, planned_time - unplanned)

        cycles = [c.duration for c in self.robot.cycles]
        starts = [c.t_start for c in self.robot.cycles]
        takts = [b - a for a, b in zip(starts, starts[1:])]
        placements = self.cell.state.placements
        good = sum(1 for p in placements if not p["defect"])
        rework = len(placements) - good
        scrap = len(self.cell.state.scraps)
        ideal = min(takts) if takts else (min(cycles) if cycles else 0.0)
        count = len(placements)
        availability = run_time / planned_time if planned_time > 0 else 0.0
        performance = min(1.0, ideal * count / run_time) if run_time > 0 else 0.0
        quality = good / count if count else 0.0
        oee = availability * performance * quality

        def pct(values, q):
            if not values:
                return 0.0
            values = sorted(values)
            k = (len(values) - 1) * q
            lo, hi = math.floor(k), math.ceil(k)
            return values[lo] + (values[hi] - values[lo]) * (k - lo)

        result = {
            "config": {
                "duration_s": total, "seed": cfg.seed, "fault_rate": cfg.fault_rate,
                "defect_rate": cfg.defect_rate, "chatter_per_s": cfg.chatter_per_s,
                "supply_interval": list(cfg.supply_interval),
                "estop_at": cfg.estop_at, "estop_hold": cfg.estop_hold,
            },
            "counts": {
                "spawned": self.cell.total_spawned,
                "placed": count, "good": good, "rework": rework, "scrap": scrap,
                "retries": sum(1 for c in self.robot.cycles if c.retried),
                "faults": len(self.fault_intervals),
                "bin_changes": len(self.binfull_intervals),
                "chatter_events": self.chatter_events,
            },
            "time": {
                "total_s": total,
                "planned_stop_s": planned_stop,
                "unplanned_stop_s": unplanned,
                "run_s": run_time,
            },
            "cycle": {
                "count": len(cycles),
                "min_s": min(cycles) if cycles else 0.0,
                "p50_s": pct(cycles, 0.5),
                "p95_s": pct(cycles, 0.95),
                "max_s": max(cycles) if cycles else 0.0,
                "mean_s": sum(cycles) / len(cycles) if cycles else 0.0,
                "takt_s": ideal,
            },
            "oee": {
                "availability": availability,
                "performance": performance,
                "quality": quality,
                "oee": oee,
                "uph": count / total * 3600,
                "good_uph": good / total * 3600,
            },
            "faults": {
                "mttr_s": unplanned / len(self.fault_intervals) if self.fault_intervals else 0.0,
                "intervals": [[round(i.start, 2), round(i.end or 0, 2)] for i in self.fault_intervals],
            },
            "bin_changes": {
                "intervals": [[round(i.start, 2), round(i.end or 0, 2)] for i in self.binfull_intervals],
            },
            "robot": {
                "max_joint_speed_deg_s": self.robot.max_joint_speed,
                "max_torque_ratio": self.robot.max_torque_ratio,
                "max_torque_nm": self.robot.max_torque_nm,
                "torque_joint": self.robot.torque_joint,
                "planned_segments": self.robot.planned_segments,
                "torque_limit_nm": self.robot.scara.dynamics.drive.joint_limit_nm,
            },
            "final_counters": {
                "C1": self.plc.counter_value("C1"),
                "C2": self.plc.counter_value("C2"),
                "C3": self.plc.counter_value("C3"),
                "C4": self.plc.counter_value("C4"),
            },
            "plc": {
                "scan_count": getattr(self.plc, "scan_count", 0),
                "scan_ms": int(cfg.dt * 1000),
                "inputs": len(getattr(self.plc, "inputs", {})),
                "outputs": len(getattr(self.plc, "outputs", {})),
            },
        }
        return result

    # ------------------------------------------------------------------
    def export(self, out_dir: str | Path, result: dict | None = None) -> None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        if result is None:
            result = self._result()
        (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out / "cycles.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["part_id", "t_start", "t_done", "duration_s", "bin", "defect", "retried"])
            for c in self.robot.cycles:
                w.writerow([c.part_id, round(c.t_start, 3), round(c.t_done, 3),
                            round(c.duration, 3), c.bin_name, int(c.defect), int(c.retried)])
        if self.timeline:
            with (out / "timeline.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(self.timeline[0].keys()))
                w.writeheader()
                w.writerows(self.timeline)
