"""MQTT 发布器：把 AAS/UNS 映射发到 MQTT broker。

只做发布，不内置 broker。默认 QoS=1，Identification/Kinematics/Process
等静态属性 retain=True；消息体带 asset/submodel/property、值、单位与时间戳。

用法：
    python -m industry40.mqtt_publisher --scenario baseline --dry-run
    python -m industry40.mqtt_publisher --scenario baseline --host 127.0.0.1 --port 1883

依赖：`pip install paho-mqtt`（可选）。
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from .gateway import GatewayArtifacts
from .run import run_scenario


@dataclass(frozen=True)
class MqttMessage:
    topic: str
    payload: str
    qos: int = 1
    retain: bool = False

    def to_dict(self) -> dict:
        return {"topic": self.topic, "payload": self.payload,
                "qos": self.qos, "retain": self.retain}


def _value_map(artifacts: GatewayArtifacts) -> dict[tuple[str, str, str], Any]:
    values = {}
    for shell in artifacts.aas:
        for sm in shell.submodels:
            for prop in sm.properties:
                values[(shell.id_short, sm.id_short, prop.id_short)] = prop
    return values


def build_messages(artifacts: GatewayArtifacts, now: str | None = None,
                   values: dict[tuple[str, str, str], Any] | None = None,
                   only: set[tuple[str, str, str]] | None = None,
                   sim_ts: float | None = None) -> list[MqttMessage]:
    """按 integration 映射生成 MQTT 消息，不依赖 broker。

    `values` 可覆盖 AAS 快照中的值，供实时回放使用；`only` 限定属性键集合，
    用于只发布变化量；`sim_ts` 是仿真时间戳（秒），与真实发布时间 `ts` 区分。
    """
    ts = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    props = _value_map(artifacts)
    messages: list[MqttMessage] = []
    for point in artifacts.integration:
        key = (point.asset_id, point.submodel, point.property)
        if only is not None and key not in only:
            continue
        prop = props.get(key)
        if values is not None and key in values:
            value = values[key]
        else:
            value = getattr(prop, "value", None)
        payload = {
            "asset": point.asset_id,
            "submodel": point.submodel,
            "property": point.property,
            "value": value,
            "unit": point.unit,
            "type": point.value_type,
            "ts": ts,
            "schema": "plc-scara/uns/1.0",
        }
        if sim_ts is not None:
            payload["sim_ts"] = round(float(sim_ts), 3)
        messages.append(MqttMessage(
            topic=point.topic,
            payload=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            qos=point.mqtt_qos,
            retain=point.mqtt_retain,
        ))
    return messages


def publish(artifacts: GatewayArtifacts, host: str = "127.0.0.1", port: int = 1883,
            client: Any | None = None, timeout: float = 5.0,
            messages: Iterable[MqttMessage] | None = None) -> int:
    """发布消息；传入 client 时不建连接，便于测试/复用。"""
    msgs = list(messages if messages is not None else build_messages(artifacts))
    own = client is None
    if own:
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError("需要安装 paho-mqtt：pip install paho-mqtt") from exc
        client = mqtt.Client()
        client.connect(host, port, keepalive=30)
        client.loop_start()
    try:
        for m in msgs:
            info = client.publish(m.topic, m.payload, qos=m.qos, retain=m.retain)
            rc = getattr(info, "rc", 0)
            if rc not in (0, None):
                raise RuntimeError(f"MQTT publish failed rc={rc} topic={m.topic}")
            wait = getattr(info, "wait_for_publish", None)
            if callable(wait):
                wait(timeout=timeout)
    finally:
        if own:
            client.loop_stop()
            client.disconnect()
    return len(msgs)


def main() -> None:
    ap = argparse.ArgumentParser(description="PLC × SCARA 工业 4.0 MQTT 发布器")
    ap.add_argument("--scenario", default="baseline", choices=["baseline", "starved", "chatter", "fault_storm", "estop"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--sample-dt", type=float, default=5.0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    artifacts = run_scenario(args.scenario, args.out, sample_dt=args.sample_dt)
    try:
        msgs = build_messages(artifacts)
        if args.limit:
            msgs = msgs[: args.limit]
        if args.dry_run:
            for m in msgs:
                print(json.dumps(m.to_dict(), ensure_ascii=False))
            print(f"[mqtt] dry-run messages={len(msgs)}")
            return
        n = publish(artifacts, args.host, args.port, messages=msgs)
        print(f"[mqtt] published={n} broker={args.host}:{args.port}")
    finally:
        if artifacts.historian:
            artifacts.historian.close()


if __name__ == "__main__":
    main()
