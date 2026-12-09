"""笛卡尔直线插补 + 梯形速度规划，带关节速度约束降速。"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field

from .scara import Scara


@dataclass(frozen=True)
class TrapezoidProfile:
    distance: float
    vmax: float
    amax: float

    @property
    def v_peak(self) -> float:
        if self.distance <= 0:
            return 0.0
        if self.vmax**2 / self.amax >= self.distance:
            return math.sqrt(self.distance * self.amax)
        return self.vmax

    @property
    def t_acc(self) -> float:
        return self.v_peak / self.amax if self.amax > 0 else 0.0

    @property
    def d_acc(self) -> float:
        return 0.5 * self.v_peak * self.t_acc

    @property
    def t_cruise(self) -> float:
        v = self.v_peak
        return max(0.0, (self.distance - 2 * self.d_acc) / v) if v > 0 else 0.0

    @property
    def duration(self) -> float:
        return 2 * self.t_acc + self.t_cruise

    def at(self, t: float) -> tuple[float, float]:
        """返回 (位移, 速度)。"""
        t = max(0.0, min(t, self.duration))
        if self.duration == 0:
            return self.distance, 0.0
        if t < self.t_acc:
            return 0.5 * self.amax * t * t, self.amax * t
        if t < self.t_acc + self.t_cruise:
            return self.d_acc + self.v_peak * (t - self.t_acc), self.v_peak
        remain = self.duration - t
        return self.distance - 0.5 * self.amax * remain * remain, self.amax * remain


@dataclass
class PathSample:
    t: float
    x: float
    y: float
    z: float
    q1: float
    q2: float


@dataclass
class MotionPlan:
    samples: list[PathSample] = field(default_factory=list)
    duration: float = 0.0
    vmax_used: float = 0.0
    max_joint_speed: float = 0.0
    max_q1_speed: float = 0.0
    max_q2_speed: float = 0.0
    distance: float = 0.0
    max_torque_ratio: float = 0.0
    max_torque_nm: float = 0.0
    torque_joint: int = 1

    def sample_at(self, t: float) -> PathSample:
        if not self.samples:
            raise ValueError("空轨迹")
        if len(self.samples) == 1 or t <= self.samples[0].t:
            return self.samples[0]
        if t >= self.samples[-1].t:
            return self.samples[-1]
        idx = bisect.bisect_right([s.t for s in self.samples], t) - 1
        a, b = self.samples[idx], self.samples[idx + 1]
        span = b.t - a.t
        k = 0.0 if span <= 0 else (t - a.t) / span
        return PathSample(
            t=t,
            x=a.x + (b.x - a.x) * k,
            y=a.y + (b.y - a.y) * k,
            z=a.z + (b.z - a.z) * k,
            q1=a.q1 + (b.q1 - a.q1) * k,
            q2=a.q2 + (b.q2 - a.q2) * k,
        )


def plan_linear(
    scara: Scara,
    start: tuple[float, float, float],
    end: tuple[float, float, float],
    vmax: float = 800.0,
    amax: float = 3000.0,
    dt: float = 0.01,
    dynamics=None,
) -> MotionPlan:
    """直线插补一段；关节速度或力矩超限则按 0.85 逐次降速重规划。"""
    if dynamics is None:
        dynamics = getattr(scara, "dynamics", None)
    dx, dy, dz = end[0] - start[0], end[1] - start[1], end[2] - start[2]
    distance = math.sqrt(dx * dx + dy * dy + dz * dz)
    if distance < 1e-9:
        q1, q2 = scara.inverse(start[0], start[1])
        return MotionPlan(
            samples=[PathSample(0, *start, q1, q2)],
            duration=0.0, vmax_used=0.0, max_joint_speed=0.0, distance=0.0,
        )

    trial_v = vmax
    trial_a = amax
    plan: MotionPlan | None = None
    for _ in range(12):
        profile = TrapezoidProfile(distance, trial_v, trial_a)
        n = max(2, math.ceil(profile.duration / dt) + 1)
        samples: list[PathSample] = []
        for i in range(n):
            t = min(profile.duration, i * dt)
            s, _v = profile.at(t)
            k = s / distance
            x, y, z = start[0] + dx * k, start[1] + dy * k, start[2] + dz * k
            q1, q2 = scara.inverse(x, y)
            scara.check_z(z)
            samples.append(PathSample(t, x, y, z, q1, q2))
        # 末端精确落点
        q1e, q2e = scara.inverse(*end[:2])
        samples[-1] = PathSample(profile.duration, *end, q1e, q2e)

        max_q1 = max_q2 = 0.0
        for a, b in zip(samples, samples[1:]):
            span = b.t - a.t
            if span <= 0:
                continue
            max_q1 = max(max_q1, abs(b.q1 - a.q1) / span)
            max_q2 = max(max_q2, abs(b.q2 - a.q2) / span)
        plan = MotionPlan(
            samples=samples,
            duration=profile.duration,
            vmax_used=trial_v,
            max_joint_speed=max(max_q1, max_q2),
            max_q1_speed=max_q1,
            max_q2_speed=max_q2,
            distance=distance,
        )
        speed_ok = (max_q1 <= scara.g.q1_speed_limit and max_q2 <= scara.g.q2_speed_limit)
        torque_ok = True
        if dynamics is not None:
            rep = dynamics.evaluate(samples)
            plan.max_torque_ratio = rep.max_ratio
            plan.max_torque_nm = rep.max_nm
            plan.torque_joint = rep.joint
            torque_ok = rep.max_ratio <= 0.85
        if speed_ok and torque_ok:
            return plan
        trial_v *= 0.85
        trial_a *= 0.85
    assert plan is not None
    raise ValueError(
        f"无法满足速度/力矩约束：速度 {plan.max_joint_speed:.0f} °/s，"
        f"力矩占比 {plan.max_torque_ratio*100:.0f}%"
    )
