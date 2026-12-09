"""SCARA 机器人运动学（2R 平面臂 + Z 轴 + 末端旋转）。

几何约定：基座为原点，X 向前、Y 向左、Z 向上，单位 mm / deg。
末端姿态固定（q4 = 0），抓取与放置均采用笛卡尔直线插补。
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ScaraGeometry:
    l1: float = 350.0          # 大臂
    l2: float = 250.0          # 小臂
    z_min: float = 0.0
    z_max: float = 250.0
    q1_limit_deg: float = 140.0
    q2_limit_deg: float = 145.0
    q1_speed_limit: float = 360.0   # deg/s
    q2_speed_limit: float = 540.0   # deg/s

    @property
    def reach_min(self) -> float:
        return abs(self.l1 - self.l2)

    @property
    def reach_max(self) -> float:
        return self.l1 + self.l2


class UnreachableError(ValueError):
    pass


class JointLimitError(ValueError):
    pass


class Scara:
    def __init__(self, geometry: ScaraGeometry | None = None, base=(0.0, 0.0)):
        self.g = geometry or ScaraGeometry()
        self.base_x, self.base_y = base

    # ---------- 正解 ----------
    def forward(self, q1_deg: float, q2_deg: float, z: float = 0.0):
        q1 = math.radians(q1_deg)
        q2 = math.radians(q2_deg)
        x = self.g.l1 * math.cos(q1) + self.g.l2 * math.cos(q1 + q2)
        y = self.g.l1 * math.sin(q1) + self.g.l2 * math.sin(q1 + q2)
        return self.base_x + x, self.base_y + y, z

    # ---------- 逆解 ----------
    def inverse(self, x: float, y: float, elbow: int = -1) -> tuple[float, float]:
        lx, ly = x - self.base_x, y - self.base_y
        r2 = lx * lx + ly * ly
        r = math.sqrt(r2)
        if r > self.g.reach_max + 1e-9 or r < self.g.reach_min - 1e-9:
            raise UnreachableError(f"目标 ({x:.1f}, {y:.1f}) 超出工作空间 r={r:.1f}")
        c2 = (r2 - self.g.l1**2 - self.g.l2**2) / (2 * self.g.l1 * self.g.l2)
        c2 = max(-1.0, min(1.0, c2))
        q2 = elbow * math.acos(c2)
        q1 = math.atan2(ly, lx) - math.atan2(
            self.g.l2 * math.sin(q2), self.g.l1 + self.g.l2 * math.cos(q2)
        )
        q1_deg, q2_deg = math.degrees(q1), math.degrees(q2)
        self.check_limits(q1_deg, q2_deg)
        return q1_deg, q2_deg

    def check_limits(self, q1_deg: float, q2_deg: float) -> None:
        if abs(q1_deg) > self.g.q1_limit_deg + 1e-6:
            raise JointLimitError(f"J1 {q1_deg:.1f}° 超限 ±{self.g.q1_limit_deg}°")
        if abs(q2_deg) > self.g.q2_limit_deg + 1e-6:
            raise JointLimitError(f"J2 {q2_deg:.1f}° 超限 ±{self.g.q2_limit_deg}°")

    def check_z(self, z: float) -> None:
        if z < self.g.z_min - 1e-9 or z > self.g.z_max + 1e-9:
            raise JointLimitError(f"Z {z:.1f} 超出 {self.g.z_min}~{self.g.z_max} mm")
