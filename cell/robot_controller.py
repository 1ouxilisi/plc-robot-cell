"""机器人控制器：接收 PLC 启动脉冲，完成取放循环并回传状态位。

实机对应关系：Start/Ready/Busy/Done/Fault 为硬接线 I/O；
仿真中由本类直接驱动 PLC 输入映像，行为与实机一致。
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from robot.dynamics import Dynamics
from robot.scara import Scara
from robot.trajectory import MotionPlan, plan_linear

from . import layout as L


@dataclass
class CycleRecord:
    part_id: int
    t_start: float
    t_done: float
    duration: float
    bin_name: str
    defect: bool
    retried: bool
    result: str = "OK"


@dataclass
class Segment:
    plan: MotionPlan
    kind: str          # move / dwell
    dwell: float = 0.0


class RobotController:
    def __init__(self, cell, scara: Scara, rng: random.Random,
                 fault_rate: float = L.ROBOT_FAULT_RATE,
                 retry_rate: float = L.GRIP_RETRY_RATE):
        self.cell = cell
        self.scara = scara
        if getattr(scara, "dynamics", None) is None:
            scara.dynamics = Dynamics()
        self.rng = rng
        self.fault_rate = fault_rate
        self.retry_rate = retry_rate

        self.state = "IDLE"
        self.ready = True
        self.busy = False
        self.done = False
        self.fault = False
        self.placed_bin_b = False

        self.segments: list[Segment] = []
        self.seg_idx = 0
        self.seg_t = 0.0
        self.elapsed = 0.0
        self.cycle_start = 0.0
        self.done_timer = 0.0
        self.fault_timer = 0.0
        self.fault_at: float | None = None
        self.retry_pending = False
        self.retried = False
        self.grip_decision = False

        self.part = None
        self.current = None  # PathSample
        self.q1, self.q2 = scara.inverse(L.HOME[0], L.HOME[1])
        self.x, self.y, self.z = L.HOME

        self.cycles: list[CycleRecord] = []
        self.cycle_count = 0
        self.pending_record: CycleRecord | None = None

        self.max_torque_ratio = 0.0
        self.max_torque_nm = 0.0
        self.torque_joint = 1
        self.max_joint_speed = 0.0
        self.planned_segments = 0

    # ---------- 对外接口 ----------
    def status_bits(self) -> dict[str, bool]:
        return {
            "%I0.5": self.ready,
            "%I0.6": self.busy,
            "%I0.7": self.done,
            "%I1.0": self.fault,
            "%I1.1": self.placed_bin_b,
        }

    def command_start(self, now: float) -> None:
        if self.state != "IDLE" or self.fault:
            return
        part = self.cell.part_at_pick()
        if part is None:
            return
        self.part = part
        self.placed_bin_b = bool(part.defect)
        bin_xy = L.BIN_B if part.defect else L.BIN_A
        self.segments = self._build_segments(bin_xy)
        self.seg_idx = 0
        self.seg_t = 0.0
        self.elapsed = 0.0
        self.cycle_start = now
        self.state = "MOVING"
        self.ready = False
        self.busy = True
        self.done = False
        self.retried = False
        self.retry_pending = False
        self.grip_decision = False
        self.fault_at = None
        if self.rng.random() < self.fault_rate:
            total = sum(s.plan.duration if s.kind == "move" else s.dwell for s in self.segments)
            self.fault_at = self.rng.uniform(0.35, max(0.5, total - 0.4))
        self.pending_record = CycleRecord(
            part_id=part.pid, t_start=now, t_done=0.0, duration=0.0,
            bin_name="B" if part.defect else "A", defect=part.defect, retried=False,
        )

    def step(self, dt: float, now: float) -> None:
        if self.done:
            self.done_timer -= dt
            if self.done_timer <= 0:
                self.done = False

        if self.fault:
            self.fault_timer -= dt
            if self.fault_timer <= 0:
                self.fault = False
                self.ready = True
                self.state = "IDLE"
            return

        if self.state != "MOVING":
            return

        self.elapsed += dt
        if self.fault_at is not None and self.elapsed >= self.fault_at:
            self._trigger_fault(now)
            return

        seg = self.segments[self.seg_idx]
        if seg.kind in ("grip", "release"):
            self.seg_t += dt
            if seg.kind == "grip" and not self.grip_decision:
                self.grip_decision = True
                # 真空建立失败：延长 0.25 s 重试一次
                if self.part is not None and self.rng.random() < self.retry_rate:
                    seg.dwell += 0.25
                    self.retried = True
            if self.seg_t >= seg.dwell:
                if seg.kind == "grip" and self.part is not None:
                    self.cell.take_part(self.part)
                if seg.kind == "release" and self.part is not None:
                    self.cell.place_part(self.part, "B" if self.part.defect else "A")
                self.seg_idx += 1
                self.seg_t = 0.0
                if self.seg_idx >= len(self.segments):
                    self._finish(now)
            return

        self.seg_t += dt
        sample = seg.plan.sample_at(self.seg_t)
        self.current = sample
        self.x, self.y, self.z = sample.x, sample.y, sample.z
        self.q1, self.q2 = sample.q1, sample.q2
        if self.seg_t >= seg.plan.duration:
            self.seg_idx += 1
            self.seg_t = 0.0
            if self.seg_idx >= len(self.segments):
                self._finish(now)

    # ---------- 内部 ----------
    def _build_segments(self, bin_xy: tuple[float, float]) -> list[Segment]:
        segs = build_cycle_segments(self.scara, bin_xy)
        for seg in segs:
            plan = seg.plan
            self.planned_segments += 1
            if plan.max_torque_ratio > self.max_torque_ratio:
                self.max_torque_ratio = plan.max_torque_ratio
                self.max_torque_nm = plan.max_torque_nm
                self.torque_joint = plan.torque_joint
            self.max_joint_speed = max(self.max_joint_speed, plan.max_joint_speed)
        return segs

    def _finish(self, now: float) -> None:
        self.state = "IDLE"
        self.busy = False
        self.ready = True
        self.done = True
        self.done_timer = 0.15
        self.cycle_count += 1
        if self.pending_record is not None:
            rec = self.pending_record
            rec.t_done = now
            rec.duration = now - rec.t_start
            rec.retried = self.retried
            self.cycles.append(rec)
            self.pending_record = None
        self.part = None

    def _trigger_fault(self, now: float = 0.0) -> None:
        if self.part is not None:
            self.cell.discard_part(self.part, reason="robot_fault", now=now)
        self.part = None
        self.pending_record = None
        self.state = "FAULT"
        self.busy = False
        self.ready = False
        self.fault = True
        self.fault_timer = 3.0
        self.fault_at = None
        self._go_home()

    def emergency_stop(self, now: float = 0.0) -> None:
        """安全回路断开：立即停止并保持故障，等待人工复位。"""
        if self.part is not None:
            self.cell.discard_part(self.part, reason="estop", now=now)
        self.part = None
        self.pending_record = None
        self.state = "ESTOP"
        self.busy = False
        self.ready = False
        self.fault = True
        self.fault_timer = 1e9
        self._go_home()

    def release_estop(self) -> None:
        self.fault = False
        self.ready = True
        self.state = "IDLE"
        self._go_home()

    def _go_home(self) -> None:
        self.x, self.y, self.z = L.HOME
        self.q1, self.q2 = self.scara.inverse(L.HOME[0], L.HOME[1])
        self.current = None


def build_cycle_segments(scara: Scara, bin_xy: tuple[float, float]) -> list[Segment]:
    """构造一个完整取放循环的 9 段动作（供控制器与图表复用）。"""
    home = L.HOME
    above_pick = (L.PICK_X, L.PICK_Y, L.SAFE_Z)
    pick = (L.PICK_X, L.PICK_Y, L.PICK_Z)
    above_bin = (bin_xy[0], bin_xy[1], L.SAFE_Z)
    place = (bin_xy[0], bin_xy[1], L.BIN_Z)
    points = [
        (home, above_pick, "move"),
        (above_pick, pick, "move"),
        (pick, pick, "grip"),
        (pick, above_pick, "move"),
        (above_pick, above_bin, "move"),
        (above_bin, place, "move"),
        (place, place, "release"),
        (place, above_bin, "move"),
        (above_bin, home, "move"),
    ]
    segs: list[Segment] = []
    for a, b, kind in points:
        if kind in ("grip", "release"):
            segs.append(Segment(plan=plan_linear(scara, a, b), kind=kind, dwell=0.20))
        else:
            segs.append(Segment(plan=plan_linear(scara, a, b, vmax=900, amax=3500), kind="move"))
    return segs
