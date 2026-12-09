"""SCARA 二连杆刚体动力学与关节力矩校核。

平面臂（重力沿 -Z，SCARA 在水平面运动，重力项为 0）：
    M(q) qdd + C(q, qd) qd + F(qd) = tau
其中 M 为 2x2 惯性矩阵，C 为科氏/离心项，F 为粘滞 + 库仑摩擦。
负载按末端点质量计入。力矩上限 = 减速比 × 电机额定转矩 × 峰值系数。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .trajectory import PathSample


@dataclass(frozen=True)
class ArmSpec:
    l1: float = 0.350          # m
    l2: float = 0.250
    m1: float = 6.0            # kg，大臂
    m2: float = 3.5            # kg，小臂
    payload: float = 1.2       # kg，含夹具与工件
    lc1: float = 0.175         # 质心位置
    lc2: float = 0.125


@dataclass(frozen=True)
class DriveSpec:
    gear_ratio: float = 26.0
    motor_rated_nm: float = 0.60
    peak_factor: float = 2.0   # 峰值 / 额定
    viscous_nm_s: float = 0.08
    coulomb_nm: float = 0.25

    @property
    def joint_limit_nm(self) -> float:
        return self.gear_ratio * self.motor_rated_nm * self.peak_factor


@dataclass
class TorqueReport:
    max_ratio: float
    max_nm: float
    joint: int
    max_tau1: float
    max_tau2: float


class Dynamics:
    def __init__(self, arm: ArmSpec | None = None, drive: DriveSpec | None = None):
        self.arm = arm or ArmSpec()
        self.drive = drive or DriveSpec()
        a = self.arm
        i1 = a.m1 * a.l1**2 / 12.0
        i2 = a.m2 * a.l2**2 / 12.0
        self.a1 = i1 + a.m1 * a.lc1**2 + (a.m2 + a.payload) * a.l1**2
        self.a2 = i2 + a.m2 * a.lc2**2 + a.payload * a.l2**2
        self.a3 = (a.m2 * a.lc2 + a.payload * a.l2) * a.l1

    def torque(self, q1: float, q2: float, qd1: float, qd2: float,
               qdd1: float, qdd2: float) -> tuple[float, float]:
        """输入 rad / rad·s⁻¹ / rad·s⁻²，输出关节力矩 N·m。"""
        c2, s2 = math.cos(q2), math.sin(q2)
        m11 = self.a1 + self.a2 + 2 * self.a3 * c2
        m12 = self.a2 + self.a3 * c2
        m22 = self.a2
        tau1 = (m11 * qdd1 + m12 * qdd2
                - self.a3 * s2 * (2 * qd1 * qd2 + qd2**2))
        tau2 = (m12 * qdd1 + m22 * qdd2
                + self.a3 * s2 * qd1**2)
        tau1 += self._friction(qd1)
        tau2 += self._friction(qd2)
        return tau1, tau2

    def _friction(self, qd: float) -> float:
        d = self.drive
        return d.viscous_nm_s * qd + d.coulomb_nm * math.tanh(qd / 0.05)

    def series(self, samples: list[PathSample]) -> list[tuple[float, float, float]]:
        """逐采样点返回 (t, tau1, tau2)，用于绘图与统计。"""
        rows = []
        for i in range(1, len(samples) - 1):
            a, b, c = samples[i - 1], samples[i], samples[i + 1]
            dt1, dt2 = b.t - a.t, c.t - b.t
            if dt1 <= 0 or dt2 <= 0:
                continue
            qd1 = math.radians((b.q1 - a.q1) / dt1)
            qd2 = math.radians((b.q2 - a.q2) / dt1)
            qdd1 = math.radians((c.q1 - 2 * b.q1 + a.q1) / (0.5 * (dt1 + dt2)) ** 2)
            qdd2 = math.radians((c.q2 - 2 * b.q2 + a.q2) / (0.5 * (dt1 + dt2)) ** 2)
            t1, t2 = self.torque(math.radians(b.q1), math.radians(b.q2), qd1, qd2, qdd1, qdd2)
            rows.append((b.t, t1, t2))
        return rows

    def evaluate(self, samples: list[PathSample]) -> TorqueReport:
        rows = self.series(samples)
        if not rows:
            return TorqueReport(0.0, 0.0, 1, 0.0, 0.0)
        limit = self.drive.joint_limit_nm
        max_ratio = max_nm = max_t1 = max_t2 = 0.0
        joint = 1
        for _t, t1, t2 in rows:
            r1, r2 = abs(t1) / limit, abs(t2) / limit
            if max(r1, r2) > max_ratio:
                max_ratio = max(r1, r2)
                joint = 1 if r1 >= r2 else 2
            max_nm = max(max_nm, abs(t1), abs(t2))
            max_t1, max_t2 = max(max_t1, abs(t1)), max(max_t2, abs(t2))
        return TorqueReport(max_ratio, max_nm, joint, max_t1, max_t2)
