"""动力学与力矩约束测试。"""
from __future__ import annotations

import math

import pytest

from cell import layout as L
from robot.dynamics import ArmSpec, DriveSpec, Dynamics
from robot.scara import Scara
from robot.trajectory import plan_linear


def test_zero_torque_at_rest():
    d = Dynamics()
    t1, t2 = d.torque(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert t1 == pytest.approx(0.0, abs=1e-12)
    assert t2 == pytest.approx(0.0, abs=1e-12)


def test_inertia_torque_single_joint():
    d = Dynamics()
    qdd = 1.0  # rad/s²
    t1, _t2 = d.torque(0.0, 0.0, 0.0, 0.0, qdd, 0.0)
    expected = (d.a1 + d.a2 + 2 * d.a3) * qdd
    assert t1 == pytest.approx(expected, rel=1e-9)


def test_plan_torque_below_limit():
    scara = Scara(base=L.ROBOT_BASE)
    scara.dynamics = Dynamics()
    for start, end in [
        (L.HOME, (L.PICK_X, L.PICK_Y, L.SAFE_Z)),
        ((L.PICK_X, L.PICK_Y, L.SAFE_Z), (L.BIN_A[0], L.BIN_A[1], L.SAFE_Z)),
        ((L.PICK_X, L.PICK_Y, L.SAFE_Z), (L.BIN_B[0], L.BIN_B[1], L.SAFE_Z)),
    ]:
        plan = plan_linear(scara, start, end, vmax=900, amax=3500)
        assert 0.0 < plan.max_torque_ratio <= 0.85
        assert plan.max_torque_nm <= scara.dynamics.drive.joint_limit_nm


def test_torque_limit_forces_slowdown_or_raises():
    scara = Scara(base=L.ROBOT_BASE)
    scara.dynamics = Dynamics(drive=DriveSpec(motor_rated_nm=0.02))
    with pytest.raises(ValueError):
        plan_linear(scara, L.HOME, (L.BIN_B[0], L.BIN_B[1], L.SAFE_Z), vmax=900, amax=3500)
