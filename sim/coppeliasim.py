"""CoppeliaSim 可选可视化后端：回放仿真时间线，不替代控制与验收。

用法：
    python -m sim.coppeliasim --scenario baseline --dry-run
    python -m coppeliasim.build_scene
    python -m sim.coppeliasim --scenario baseline --speed 10

依赖 CoppeliaSim 4.5+ 的 ZMQ Remote API：
    pip install coppeliasim-zmqremoteapi-client
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "out" / "scenarios"
MANIFEST = ROOT / "coppeliasim" / "scene_manifest.json"
MM = 0.001


@dataclass(frozen=True)
class Frame:
    t: float
    state: str
    robot: str
    q1: float
    q2: float
    robot_x: float
    robot_y: float
    robot_z: float
    belt: bool
    stopper: bool
    parts_on_belt: int


def _sub(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(a: Sequence[float]) -> float:
    return math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)


def _unit(a: Sequence[float]) -> tuple[float, float, float]:
    n = _norm(a)
    if n < 1e-9:
        return (0.0, 0.0, 1.0)
    return (a[0] / n, a[1] / n, a[2] / n)


def segment_matrix(p0: Sequence[float], p1: Sequence[float]) -> list[float]:
    """返回 CoppeliaSim 的 3x4 行主序矩阵，使本地 Z 轴对齐 p0→p1。"""
    z = _unit(_sub(p1, p0))
    up = (0.0, 0.0, 1.0)
    x = _cross(up, z)
    if _norm(x) < 1e-9:
        x = (1.0, 0.0, 0.0)
    x = _unit(x)
    y = _unit(_cross(z, x))
    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, (p0[2] + p1[2]) / 2)
    return [x[0], y[0], z[0], mid[0],
            x[1], y[1], z[1], mid[1],
            x[2], y[2], z[2], mid[2]]


def link_points(q1_deg: float, q2_deg: float, base: tuple[float, float] = (0.15, -0.32),
                l1: float = 0.35, l2: float = 0.25, link_z: float = 0.18):
    """由关节角计算肩、肘、腕三点，单位 m；与 robot/scara.py 的 2R 正解一致。"""
    q1, q2 = math.radians(q1_deg), math.radians(q2_deg)
    p0 = (base[0], base[1], link_z)
    p1 = (p0[0] + l1 * math.cos(q1), p0[1] + l1 * math.sin(q1), link_z)
    p2 = (p1[0] + l2 * math.cos(q1 + q2), p1[1] + l2 * math.sin(q1 + q2), link_z)
    return p0, p1, p2


def load_timeline(path: str | Path) -> list[Frame]:
    frames: list[Frame] = []
    with Path(path).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            frames.append(Frame(
                t=float(row["t"]), state=row["state"], robot=row["robot"],
                q1=float(row["q1"]), q2=float(row["q2"]),
                robot_x=float(row["robot_x"]), robot_y=float(row["robot_y"]),
                robot_z=float(row["robot_z"]),
                belt=bool(int(row["belt"])), stopper=bool(int(row["stopper"])),
                parts_on_belt=int(row["parts_on_belt"]),
            ))
    return frames


def load_manifest(path: str | Path = MANIFEST) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _set_color(sim, handle: int, rgb: Sequence[float]) -> None:
    sim.setShapeColor(handle, None, sim.colorcomponent_ambient_diffuse, list(rgb))


def _create_cuboid(sim, alias: str, size, pos, color) -> int:
    h = sim.createPrimitiveShape(sim.primitiveshape_cuboid, list(size), 0)
    sim.setObjectAlias(h, alias)
    sim.setObjectPosition(h, -1, list(pos))
    _set_color(sim, h, color)
    return h


def _create_sphere(sim, alias: str, diameter: float, pos, color) -> int:
    h = sim.createPrimitiveShape(sim.primitiveshape_spheroid,
                                 [diameter, diameter, diameter], 0)
    sim.setObjectAlias(h, alias)
    sim.setObjectPosition(h, -1, list(pos))
    _set_color(sim, h, color)
    return h


def build_scene(sim, manifest: dict | None = None) -> dict[str, int]:
    """在空场景中创建可视化对象；返回 alias -> handle。"""
    m = manifest or load_manifest()
    aliases = m["aliases"]
    robot = m["robot"]
    base = (robot["base"][0], robot["base"][1])
    p0, p1, p2 = link_points(*_home_joints(robot), base=base,
                             l1=robot["l1"], l2=robot["l2"], link_z=robot["link_z"])

    handles: dict[str, int] = {}
    handles["base"] = _create_cuboid(
        sim, aliases["base"], robot["base_size"],
        [base[0], base[1], robot["base_size"][2] / 2], robot["base_color"])

    for key, length, a, b in (("link1", robot["l1"], p0, p1),
                              ("link2", robot["l2"], p1, p2)):
        h = sim.createPrimitiveShape(sim.primitiveshape_cylinder,
                                     [robot["link_diameter"], robot["link_diameter"], length], 0)
        sim.setObjectAlias(h, aliases[key])
        sim.setObjectMatrix(h, -1, segment_matrix(a, b))
        _set_color(sim, h, robot["link_color"])
        handles[key] = h

    handles["tool"] = _create_sphere(
        sim, aliases["tool"], robot["tool_diameter"],
        [*_tool_home(robot), 0.18], robot["tool_color"])

    handles["conveyor"] = _create_cuboid(
        sim, aliases["conveyor"], m["conveyor"]["size"],
        m["conveyor"]["position"], m["conveyor"]["color"])
    for key in ("bin_a", "bin_b"):
        b = m[key]
        handles[key] = _create_cuboid(sim, aliases[key], b["size"], b["position"], b["color"])

    for key in ("light_red", "light_amber", "light_green"):
        light = m["lights"][key]
        handles[key] = _create_sphere(
            sim, aliases[key], light["diameter"], light["position"], light["off"])
    return handles


def _home_joints(robot: dict) -> tuple[float, float]:
    # 由 HOME 世界坐标反解；避免 scene 文件里硬编码关节角。
    from robot.scara import Scara
    q1, q2 = Scara(base=tuple(robot["base"])).inverse(*robot["home"][:2])
    return q1, q2


def _tool_home(robot: dict) -> tuple[float, float]:
    return (robot["home"][0] * MM, robot["home"][1] * MM)


def connect(host: str = "127.0.0.1", port: int = 23000):
    """连接运行中的 CoppeliaSim；未安装客户端时给出可操作提示。"""
    try:
        from coppeliasim_zmqremoteapi_client import RemoteAPIClient
    except ImportError as exc:
        raise SystemExit(
            "缺少 coppeliasim-zmqremoteapi-client。先执行：\n"
            "  pip install coppeliasim-zmqremoteapi-client"
        ) from exc
    client = RemoteAPIClient(host=host, port=port)
    return client.require("sim")


def resolve_handles(sim, manifest: dict | None = None) -> dict[str, int]:
    m = manifest or load_manifest()
    handles = {}
    for key, alias in m["aliases"].items():
        try:
            h = sim.getObject("/" + alias)
        except Exception as exc:
            raise SystemExit(f"场景里找不到 /{alias}；先运行 python -m coppeliasim.build_scene") from exc
        if h == -1:
            raise SystemExit(f"场景里找不到 /{alias}；先运行 python -m coppeliasim.build_scene")
        handles[key] = h
    return handles


def apply_frame(sim, handles: dict[str, int], frame: Frame, manifest: dict | None = None) -> None:
    m = manifest or load_manifest()
    robot = m["robot"]
    p0, p1, p2 = link_points(frame.q1, frame.q2, base=tuple(robot["base"]),
                             l1=robot["l1"], l2=robot["l2"], link_z=robot["link_z"])
    sim.setObjectMatrix(handles["link1"], -1, segment_matrix(p0, p1))
    sim.setObjectMatrix(handles["link2"], -1, segment_matrix(p1, p2))
    sim.setObjectPosition(handles["tool"], -1,
                          [frame.robot_x * MM, frame.robot_y * MM, frame.robot_z * MM])

    lights = m["lights"]
    off = "off"
    fault = frame.state == "fault" or frame.robot == "FAULT"
    amber = frame.state == "binfull"
    green = frame.state in ("run", "cycle") and not fault
    for key, on in (("light_red", fault), ("light_amber", amber), ("light_green", green)):
        color = lights[key]["on"] if on else lights[key][off]
        _set_color(sim, handles[key], color)


def replay(sim, frames: Iterable[Frame], handles: dict[str, int], manifest: dict | None = None,
           speed: float = 10.0, loop: bool = False, max_frames: int = 0) -> int:
    m = manifest or load_manifest()
    frame_list = list(frames)
    if max_frames > 0:
        frame_list = frame_list[:max_frames]
    if not frame_list:
        raise SystemExit("时间线为空")
    sim.setStepping(True)
    sim.startSimulation()
    count = 0
    try:
        while True:
            for frame in frame_list:
                apply_frame(sim, handles, frame, m)
                sim.step()
                count += 1
                if speed > 0:
                    time.sleep(0.1 / speed)
            if not loop:
                break
    finally:
        sim.stopSimulation()
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description="CoppeliaSim 可视化回放（可选后端）")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--timeline", default="", help="默认 out/scenarios/<scenario>/timeline.csv")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=23000)
    ap.add_argument("--speed", type=float, default=10.0, help="回放倍速，0 表示不等待")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true", help="只解析时间线并打印姿态，不连接 CoppeliaSim")
    ap.add_argument("--build-scene", action="store_true", help="先在当前空场景创建可视化对象")
    args = ap.parse_args()

    path = Path(args.timeline) if args.timeline else SCENARIO_DIR / args.scenario / "timeline.csv"
    frames = load_timeline(path)
    m = load_manifest()
    if args.dry_run:
        f = frames[0]
        p0, p1, p2 = link_points(f.q1, f.q2, base=tuple(m["robot"]["base"]),
                                 l1=m["robot"]["l1"], l2=m["robot"]["l2"],
                                 link_z=m["robot"]["link_z"])
        print(f"timeline={path} frames={len(frames)}")
        print(f"t={f.t} state={f.state} q1={f.q1} q2={f.q2}")
        print(f"shoulder={p0} elbow={p1} wrist={p2} tool=({f.robot_x*MM:.3f},{f.robot_y*MM:.3f},{f.robot_z*MM:.3f})")
        return

    sim = connect(args.host, args.port)
    if args.build_scene:
        build_scene(sim, m)
        print("场景对象已创建；现在可运行回放。")
        return
    handles = resolve_handles(sim, m)
    n = replay(sim, frames, handles, m, speed=args.speed, loop=args.loop,
               max_frames=args.max_frames)
    print(f"回放完成：{n} 帧")


if __name__ == "__main__":
    main()
