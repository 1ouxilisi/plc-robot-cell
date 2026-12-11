"""工业 4.0 实时数据平面入口：historian 回放 → OPC UA / MQTT。

用法：
    # 只跑 OPC UA，10× 回放 baseline，回放完保持 30 s
    python -m industry40.live_replay --scenario baseline --speed 10 --hold 30

    # 不启 OPC UA，只检查 MQTT 增量消息
    python -m industry40.live_replay --scenario baseline --no-opcua --mqtt-dry-run --max-frames 20

    # 连真实 MQTT broker（需 paho-mqtt）
    python -m industry40.live_replay --scenario baseline --mqtt-host 127.0.0.1 --mqtt-port 1883

这不是硬实时控制总线：数据来自 historian 回放，不写 PLC/机器人状态。
"""
from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from .live import LiveReplay, LiveTagBus
from .mqtt_publisher import build_messages, publish
from .opcua_server import apply_live_frame, create_server
from .run import run_scenario

ROOT = Path(__file__).resolve().parents[1]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _print_messages(messages, sim_ts: float, limit: int = 3) -> None:
    topics = [m.topic.split("/")[-2] + "/" + m.topic.split("/")[-1] for m in messages]
    suffix = "" if len(topics) <= limit else f" ... (+{len(topics) - limit})"
    print(f"[live] t={sim_ts:7.1f}s changed={len(messages):2d}  "
          f"{', '.join(topics[:limit])}{suffix}")


async def run_live(args: argparse.Namespace) -> None:
    out = Path(args.out) if args.out else ROOT / "out" / "industry40" / "live"
    artifacts = run_scenario(args.scenario, out, sample_dt=args.sample_dt)
    replay = LiveReplay.from_historian(artifacts.historian)
    if not replay:
        raise SystemExit("没有可回放的遥测帧；请确认 historian 已写入 telemetry。")

    bus = LiveTagBus(artifacts)
    server = None
    mqtt_client = None
    try:
        if not args.no_opcua:
            server = await create_server(artifacts, host=args.opcua_host, port=args.opcua_port)
            await server.start()
            print(f"[opcua] live endpoint opc.tcp://{args.opcua_host}:{args.opcua_port}/freeopcua/server/")
            print(f"[opcua] namespace_index={server.scara_ns_index}  nodes={len(server.scara_node_map)}")
            print(f"[opcua] dynamic_variables={len(server.scara_variables)}  "
                  f"points={len(artifacts.integration)}")

        if args.mqtt_host:
            try:
                import paho.mqtt.client as mqtt
            except ImportError as exc:  # pragma: no cover - optional dependency
                raise RuntimeError("需要安装 paho-mqtt：pip install paho-mqtt") from exc
            mqtt_client = mqtt.Client()
            mqtt_client.connect(args.mqtt_host, args.mqtt_port, keepalive=30)
            mqtt_client.loop_start()
            initial = build_messages(artifacts, values=bus.values, now=_now())
            publish(artifacts, client=mqtt_client, messages=initial)
            print(f"[mqtt] broker={args.mqtt_host}:{args.mqtt_port} initial={len(initial)}")

        total_msgs = 0
        total_frames = 0
        async for frame in replay.iter_frames(speed=args.speed, loop=args.loop,
                                              max_frames=args.max_frames):
            if args.duration and frame.ts > args.duration:
                break
            bus.apply(frame)
            if server is not None:
                await apply_live_frame(server, frame)
            messages = bus.changed_messages(sim_ts=frame.ts, now=_now())
            total_msgs += len(messages)
            total_frames += 1
            if args.mqtt_dry_run and messages:
                if args.print_messages:
                    for m in messages:
                        print(m.to_dict())
                elif not args.quiet:
                    _print_messages(messages, frame.ts)
            if mqtt_client is not None and messages:
                await asyncio.to_thread(publish, artifacts, client=mqtt_client,
                                        messages=messages)
            if not args.quiet and frame.ts > 0 and int(frame.ts) % 60 == 0:
                print(f"[live] replay t={frame.ts:.0f}s frames={total_frames} "
                      f"changed_messages={total_msgs}")

        print(f"[live] replay done scenario={args.scenario} frames={total_frames} "
              f"mqtt_changed={total_msgs} speed={args.speed}x")
        if server is not None and args.hold > 0:
            print(f"[opcua] holding final state for {args.hold}s; Ctrl-C to stop")
            await asyncio.sleep(args.hold)
    finally:
        if mqtt_client is not None:
            mqtt_client.loop_stop()
            mqtt_client.disconnect()
        if server is not None:
            await server.stop()
        if artifacts.historian:
            artifacts.historian.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="PLC × SCARA 工业 4.0 实时数据平面")
    ap.add_argument("--scenario", default="baseline",
                    choices=["baseline", "starved", "chatter", "fault_storm", "estop"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--sample-dt", type=float, default=1.0)
    ap.add_argument("--speed", type=float, default=10.0, help="回放倍速，默认 10×")
    ap.add_argument("--loop", action="store_true", help="循环回放")
    ap.add_argument("--max-frames", type=int, default=0, help="最多回放多少帧；0 为全部")
    ap.add_argument("--duration", type=float, default=0.0, help="只回放到仿真时间 t 秒")
    ap.add_argument("--hold", type=float, default=30.0, help="回放结束后保持 OPC UA 的秒数")
    ap.add_argument("--no-opcua", action="store_true")
    ap.add_argument("--opcua-host", default="127.0.0.1")
    ap.add_argument("--opcua-port", type=int, default=4840)
    ap.add_argument("--mqtt-host", default=None)
    ap.add_argument("--mqtt-port", type=int, default=1883)
    ap.add_argument("--mqtt-dry-run", action="store_true", help="不连 broker，打印增量消息")
    ap.add_argument("--print-messages", action="store_true", help="配合 --mqtt-dry-run 打印完整 JSON")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    if args.max_frames <= 0:
        args.max_frames = None
    if args.duration <= 0:
        args.duration = None
    asyncio.run(run_live(args))


if __name__ == "__main__":
    main()
