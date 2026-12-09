"""实时演示：软 PLC + 单元仿真按墙钟推进，并通过 Modbus TCP 暴露状态。

    python -m hmi.live_demo --port 15020 --duration 60
    python -m hmi.watch --port 15020 --seconds 20
"""
from __future__ import annotations

import argparse
import time

from cell.simulate import SimConfig, Simulation
from plc.modbus_server import ModbusServer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=15020)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--speed", type=float, default=1.0, help="仿真倍速，1.0 为实时")
    args = ap.parse_args()

    sim = Simulation(SimConfig(duration=args.duration, record_timeline=False))
    server = ModbusServer(sim.plc, port=args.port)
    server.start()
    print(f"Modbus TCP 127.0.0.1:{args.port} 已启动，仿真 {args.duration:.0f} s @ {args.speed:g}x")
    dt = sim.cfg.dt
    steps = int(args.duration / dt)
    t0 = time.perf_counter()
    try:
        for i in range(steps):
            sim.t = i * dt
            sim._tick()
            target = t0 + (i + 1) * dt / args.speed
            delay = target - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        print(f"结束：产出 {len(sim.cell.state.placements)} 件，扫描 {sim.plc.scan_count} 次")


if __name__ == "__main__":
    main()
