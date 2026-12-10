"""统一命名空间（UNS）与工业 4.0 集成映射。

命名规则（8 级）：
    enterprise / site / area / line / cell / asset / submodel / property

示例：
    enterprise/demo/site/assembly/line-01/cell-01/robot-01/kinematics/max_torque_ratio

说明：这是面向本仿真案例的 UNS 约定，不绑定具体 MQTT broker；`integration.py`
会把它同时映射到 MQTT topic 与 OPC UA NodeId，便于后续接真实中间件。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

_SEGMENT_RE = re.compile(r"[^a-zA-Z0-9_.-]+")


def _seg(value: str) -> str:
    value = _SEGMENT_RE.sub("-", str(value).strip()).strip("-")
    if not value:
        raise ValueError("UNS 段不能为空")
    return value


def topic_for(asset_id: str, signal_path: str,
              enterprise: str = "enterprise", site: str = "demo",
              area: str = "site", line: str = "line-01",
              cell: str = "cell-01") -> str:
    """把资产 + 子模型/属性路径编码成 UNS topic。"""
    parts = [_seg(enterprise), _seg(site), _seg(area), _seg(line), _seg(cell),
             _seg(asset_id)]
    parts.extend(_seg(p) for p in str(signal_path).strip("/").split("/") if p)
    if len(parts) < 8:
        raise ValueError("UNS topic 至少需要 8 级")
    return "/".join(parts)


def parse_topic(topic: str) -> dict[str, str]:
    parts = topic.strip("/").split("/")
    if len(parts) < 8:
        raise ValueError(f"UNS topic 级数不足: {topic}")
    keys = ["enterprise", "site", "area", "line", "cell", "asset", "submodel", "property"]
    data = dict(zip(keys, parts[:8]))
    if len(parts) > 8:
        data["property"] = "/".join(parts[7:])
    return data


@dataclass(frozen=True)
class IntegrationPoint:
    asset_id: str
    submodel: str
    property: str
    topic: str
    mqtt_qos: int
    mqtt_retain: bool
    opcua_node_id: str
    opcua_data_type: str
    unit: str | None = None
    value_type: str = "xs:string"

    def to_dict(self) -> dict:
        return asdict(self)


def build_integration_points(shells) -> list[IntegrationPoint]:
    """从 AAS 资产壳生成 MQTT/OPC UA 双映射，作为互操作契约。"""
    points: list[IntegrationPoint] = []
    for shell in shells:
        for sm in shell.submodels:
            for prop in sm.properties:
                retain = sm.id_short in {"Identification", "Kinematics", "Process"}
                points.append(IntegrationPoint(
                    asset_id=shell.id_short,
                    submodel=sm.id_short,
                    property=prop.id_short,
                    topic=topic_for(shell.id_short, f"{sm.id_short}/{prop.id_short}"),
                    mqtt_qos=1,
                    mqtt_retain=retain,
                    opcua_node_id=f"ns=1;s={shell.id_short}.{sm.id_short}.{prop.id_short}",
                    opcua_data_type=_opcua_type(prop.value_type),
                    unit=prop.unit,
                    value_type=prop.value_type,
                ))
    return points


def _opcua_type(value_type: str) -> str:
    return {
        "xs:double": "Double",
        "xs:float": "Float",
        "xs:int": "Int32",
        "xs:integer": "Int64",
        "xs:boolean": "Boolean",
        "xs:string": "String",
    }.get(value_type, "String")


def integration_summary(points: list[IntegrationPoint]) -> dict:
    return {
        "points": len(points),
        "assets": len({p.asset_id for p in points}),
        "mqtt_topics": len({p.topic for p in points}),
        "opcua_nodes": len({p.opcua_node_id for p in points}),
        "submodels": sorted({p.submodel for p in points}),
    }
