"""工业 4.0 实时数据平面：把 historian 遥测回放成 AAS/UNS 增量帧。

这一步把原来的「仿真结束后生成静态快照」升级为「可按时间轴回放、可订阅」：
- `TelemetryFrame` 是一个采样时刻的 AAS 属性值集合；
- `LiveReplay` 按仿真时间轴（可加速）产出帧；
- `LiveTagBus` 维护当前值，并只生成发生变化的 MQTT 消息。

边界：这是 historian 回放，不是硬实时控制总线；不替代真实 PLC 的 10 ms 扫描，
也不声称 OPC UA/MQTT 认证。默认速度 10×，即 600 s 仿真约 60 s 回放完。
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from .mqtt_publisher import MqttMessage, build_messages

# historian 的 (asset_id, signal) → AAS 的 (asset, submodel, property)
# 只映射会随时间变化的信号；静态属性仍由 AAS/UNS 全量映射覆盖。
LIVE_SIGNAL_MAP: dict[tuple[str, str], tuple[str, str, str]] = {
    ("Line-01", "OperationalData/State"): ("Line-01", "OperationalData", "State"),
    ("Line-01", "OperationalData/Count"): ("Line-01", "OperationalData", "Count"),
    ("Line-01", "OperationalData/Rework"): ("Line-01", "OperationalData", "Rework"),
    ("Cell-01", "OperationalData/PartsOnBelt"): ("Cell-01", "OperationalData", "PartsOnBelt"),
    ("PLC-01", "Program/ScanCount"): ("PLC-01", "Program", "ScanCount"),
    ("Robot-01", "Kinematics/Q1"): ("Robot-01", "Kinematics", "Q1"),
    ("Robot-01", "Kinematics/Q2"): ("Robot-01", "Kinematics", "Q2"),
    ("Robot-01", "Kinematics/X"): ("Robot-01", "Kinematics", "X"),
    ("Robot-01", "Kinematics/Y"): ("Robot-01", "Kinematics", "Y"),
    ("Robot-01", "Kinematics/Z"): ("Robot-01", "Kinematics", "Z"),
    ("Robot-01", "OperationalData/State"): ("Robot-01", "OperationalData", "State"),
}

AasKey = tuple[str, str, str]


def node_id_for(key: AasKey) -> str:
    """AAS 属性键转 OPC UA NodeId 的字符串部分。"""
    return ".".join(key)


@dataclass(frozen=True)
class TelemetryFrame:
    """一个采样时刻的增量遥测帧。"""

    ts: float
    values: dict[AasKey, Any]
    rows: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "ts": self.ts,
            "values": {node_id_for(k): v for k, v in sorted(self.values.items())},
            "rows": len(self.rows),
        }


def build_live_frames(historian, sample_limit: int = 5000) -> list[TelemetryFrame]:
    """从 historian 读取遥测，按时间戳聚合成帧。

    `query_telemetry` 单资产最多返回 5000 条；本项目的 600 s / 1 s 采样下，
    单资产遥测最多 3600 条，因此按资产分别读取不会截断。
    """
    if historian is None:
        return []
    assets = sorted({asset for asset, _ in LIVE_SIGNAL_MAP})
    rows: list[dict[str, Any]] = []
    for asset in assets:
        rows.extend(historian.query_telemetry(asset, limit=sample_limit))
    rows.sort(key=lambda r: (float(r["ts"]), str(r["asset_id"]), str(r["signal"])))

    by_ts: dict[float, dict[AasKey, Any]] = {}
    rows_by_ts: dict[float, list[dict[str, Any]]] = {}
    for row in rows:
        source = (str(row["asset_id"]), str(row["signal"]))
        target = LIVE_SIGNAL_MAP.get(source)
        if target is None:
            continue
        ts = float(row["ts"])
        by_ts.setdefault(ts, {})[target] = row.get("value")
        rows_by_ts.setdefault(ts, []).append(row)
    return [
        TelemetryFrame(ts=ts, values=values, rows=tuple(rows_by_ts.get(ts, ())))
        for ts, values in sorted(by_ts.items())
    ]


@dataclass
class LiveReplay:
    """按仿真时间轴回放遥测帧。"""

    frames: list[TelemetryFrame]

    @classmethod
    def from_historian(cls, historian, sample_limit: int = 5000) -> "LiveReplay":
        return cls(build_live_frames(historian, sample_limit=sample_limit))

    def __bool__(self) -> bool:
        return bool(self.frames)

    @property
    def duration_s(self) -> float:
        if not self.frames:
            return 0.0
        return max(0.0, self.frames[-1].ts - self.frames[0].ts)

    async def iter_frames(self, speed: float = 10.0, loop: bool = False,
                          max_frames: int | None = None):
        """异步产出帧；`speed=10` 表示 10 倍速。"""
        speed = max(float(speed), 0.001)
        sent = 0
        while True:
            prev_ts: float | None = None
            for frame in self.frames:
                if prev_ts is not None:
                    delay = max(0.0, (frame.ts - prev_ts) / speed)
                    if delay:
                        await asyncio.sleep(delay)
                yield frame
                sent += 1
                if max_frames is not None and sent >= max_frames:
                    return
                prev_ts = frame.ts
            if not loop:
                return


class LiveTagBus:
    """维护 AAS 当前值，并生成变化量消息。"""

    def __init__(self, artifacts):
        self.artifacts = artifacts
        self.values: dict[AasKey, Any] = {}
        for shell in artifacts.aas:
            for sm in shell.submodels:
                for prop in sm.properties:
                    self.values[(shell.id_short, sm.id_short, prop.id_short)] = prop.value
        self._changed: set[AasKey] = set()
        self.last_ts: float | None = None

    def snapshot(self) -> dict[AasKey, Any]:
        return dict(self.values)

    def apply(self, frame: TelemetryFrame) -> list[AasKey]:
        """应用一帧，返回自上次调用以来发生变化的属性键。"""
        self.last_ts = frame.ts
        for key, value in frame.values.items():
            if key not in self.values or self.values[key] != value:
                self.values[key] = value
                self._changed.add(key)
        return sorted(self._changed)

    def changed_messages(self, sim_ts: float | None = None,
                         now: str | None = None) -> list[MqttMessage]:
        """只把变化过的属性转成 MQTT 消息；无变化时返回空列表。"""
        if not self._changed:
            return []
        changed = set(self._changed)
        messages = build_messages(
            self.artifacts,
            now=now,
            values=self.values,
            only=changed,
            sim_ts=sim_ts,
        )
        self._changed.difference_update(changed)
        return messages
