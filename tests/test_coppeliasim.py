"""CoppeliaSim 适配层的离线测试：不要求安装/启动 CoppeliaSim。"""
from __future__ import annotations


import pytest

from sim.coppeliasim import (Frame, apply_frame, build_scene, link_points,
                             load_manifest, load_timeline, segment_matrix)


def test_segment_matrix_aligns_local_z():
    m = segment_matrix((0, 0, 0), (1, 0, 0))
    # 行主序 3x4：第三列是局部 Z 轴，第四列是线段中点
    assert m[2] == pytest.approx(1.0)
    assert m[3] == pytest.approx(0.5)
    assert m[6] == pytest.approx(0.0)
    assert m[10] == pytest.approx(0.0)


def test_link_points_match_home_position():
    p0, p1, p2 = link_points(102.54107120871862, -137.05432419205533)
    assert p0 == pytest.approx((0.15, -0.32, 0.18))
    assert p1[0] == pytest.approx(0.0740, abs=1e-3)
    assert p2[0] == pytest.approx(0.2800, abs=1e-3)
    assert p2[1] == pytest.approx(-0.1200, abs=1e-3)


def test_load_timeline(tmp_path):
    p = tmp_path / "timeline.csv"
    p.write_text(
        "t,state,count,rework,belt,stopper,robot,robot_x,robot_y,robot_z,q1,q2,parts_on_belt\n"
        "0.0,stop,0,0,0,0,IDLE,280,-120,180,102.54,-137.05,0\n"
        "0.1,run,1,0,1,0,MOVING,300,-100,120,90,-120,1\n",
        encoding="utf-8")
    frames = load_timeline(p)
    assert len(frames) == 2
    assert frames[1].state == "run" and frames[1].belt is True
    assert frames[1].robot_x == pytest.approx(300.0)


def test_manifest_and_fake_scene_build():
    m = load_manifest()
    assert len(set(m["aliases"].values())) == len(m["aliases"])

    class FakeSim:
        primitiveshape_cuboid = 0
        primitiveshape_spheroid = 1
        primitiveshape_cylinder = 2
        colorcomponent_ambient_diffuse = 0

        def __init__(self):
            self.objects = []

        def createPrimitiveShape(self, shape, size, options):
            self.objects.append({"shape": shape, "size": size, "alias": None, "matrix": None})
            return len(self.objects) - 1

        def setObjectAlias(self, h, alias):
            self.objects[h]["alias"] = alias

        def setObjectPosition(self, h, rel, pos):
            self.objects[h]["position"] = pos

        def setShapeColor(self, h, component, color_component, color):
            self.objects[h]["color"] = color

        def setObjectMatrix(self, h, rel, matrix):
            self.objects[h]["matrix"] = matrix

    fake = FakeSim()
    handles = build_scene(fake, m)
    assert len(handles) == 10
    aliases = {o["alias"] for o in fake.objects}
    assert {"RobotBase", "Link1", "Link2", "Tool", "Conveyor", "StackRed"} <= aliases
    assert all(o["alias"] for o in fake.objects)


def test_apply_frame_updates_links_and_lights():
    m = load_manifest()
    calls = {"matrix": 0, "position": 0, "color": []}

    class FakeSim:
        colorcomponent_ambient_diffuse = 0

        def setObjectMatrix(self, h, rel, matrix):
            calls["matrix"] += 1

        def setObjectPosition(self, h, rel, pos):
            calls["position"] += 1

        def setShapeColor(self, h, component, color_component, color):
            calls["color"].append(tuple(color))

    handles = {k: i for i, k in enumerate(m["aliases"])}
    f = Frame(0, "fault", "FAULT", 90, -120, 300, -100, 120, True, False, 1)
    apply_frame(FakeSim(), handles, f, m)
    assert calls["matrix"] == 2
    assert calls["position"] == 1
    assert calls["color"][0][0] > 0.5  # 红灯亮
