"""运动学与轨迹规划单元测试。"""
from __future__ import annotations

import math
import random

import pytest

from cell import layout as L
from robot.scara import JointLimitError, Scara, ScaraGeometry, UnreachableError
from robot.trajectory import TrapezoidProfile, plan_linear


def test_fk_ik_roundtrip():
    scara = Scara()
    rng = random.Random(2026)
    checked = 0
    for _ in range(800):
        q1 = rng.uniform(-120, 120)
        q2 = rng.uniform(-140, 0)
        x, y, _ = scara.forward(q1, q2)
        try:
            q1b, q2b = scara.inverse(x, y)
        except (UnreachableError, JointLimitError):
            continue
        assert abs(q1 - q1b) < 1e-6
        assert abs(q2 - q2b) < 1e-6
        checked += 1
    assert checked > 500


def test_unreachable_raises():
    scara = Scara()
    with pytest.raises(UnreachableError):
        scara.inverse(900, 0)
    with pytest.raises(UnreachableError):
        scara.inverse(20, 0)  # 小于最小半径 100 mm


def test_joint_limit_raises():
    scara = Scara()
    with pytest.raises(JointLimitError):
        scara.inverse(-600, 0)  # 完全折叠到基座后方


def test_trapezoid_profile_short_move_is_triangular():
    profile = TrapezoidProfile(distance=50, vmax=800, amax=3000)
    assert profile.v_peak < 800
    assert abs(profile.at(profile.duration)[0] - 50) < 1e-9
    assert profile.at(profile.duration)[1] == pytest.approx(0, abs=1e-9)


def test_plan_limits_and_endpoint():
    scara = Scara(base=L.ROBOT_BASE)
    for start, end in [
        (L.HOME, (L.PICK_X, L.PICK_Y, L.SAFE_Z)),
        ((L.PICK_X, L.PICK_Y, L.SAFE_Z), (L.BIN_A[0], L.BIN_A[1], L.SAFE_Z)),
        ((L.BIN_B[0], L.BIN_B[1], L.SAFE_Z), L.HOME),
    ]:
        plan = plan_linear(scara, start, end)
        assert plan.max_q1_speed <= scara.g.q1_speed_limit + 1e-6
        assert plan.max_q2_speed <= scara.g.q2_speed_limit + 1e-6
        last = plan.samples[-1]
        assert (last.x, last.y, last.z) == pytest.approx(end, abs=1e-6)


def test_joint_speed_limit_triggers_slowdown():
    # 人为收紧 J1 速度上限，验证规划器的降速重规划确实生效
    scara = Scara(ScaraGeometry(q1_speed_limit=40.0), base=L.ROBOT_BASE)
    plan = plan_linear(scara, (L.PICK_X, L.PICK_Y, L.SAFE_Z), (L.BIN_A[0], L.BIN_A[1], L.SAFE_Z),
                       vmax=900, amax=3500)
    assert plan.vmax_used < 900
    assert plan.max_q1_speed <= 40.0 + 1e-6


def test_trapezoid_respects_acceleration_limit():
    profile = TrapezoidProfile(distance=1000, vmax=800, amax=3000)
    dt = 0.001
    prev_v = profile.at(0)[1]
    max_acc = 0.0
    for i in range(1, int(profile.duration / dt)):
        v = profile.at(i * dt)[1]
        max_acc = max(max_acc, abs(v - prev_v) / dt)
        prev_v = v
    assert profile.v_peak <= 800 + 1e-9
    assert max_acc <= 3000 * 1.02
