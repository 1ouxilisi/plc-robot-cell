"""在运行中的 CoppeliaSim 空场景里创建可视化对象。

先打开 CoppeliaSim（ZMQ Remote API 默认端口 23000），再执行：
    python -m coppeliasim.build_scene
"""
from __future__ import annotations

import argparse

from sim.coppeliasim import build_scene, connect, load_manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=23000)
    args = ap.parse_args()
    m = load_manifest()
    sim = connect(args.host, args.port)
    handles = build_scene(sim, m)
    print(f"已创建 {len(handles)} 个对象：{', '.join('/' + a for a in m['aliases'].values())}")
    print("提示：如果重复执行，会生成重名对象；建议在空场景里只运行一次。")


if __name__ == "__main__":
    main()
