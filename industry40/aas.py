"""工业 4.0 资产模型：AAS 风格资产壳 + OPC UA NodeSet 子集。

这不是通过 AAS 3.0 / OPC UA 认证的实现，而是把仿真单元的关键资产、
子模型和属性显式建模，形成可被 MES/SCADA/数据平台消费的互操作契约。
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .uns import topic_for


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(obj: Any, name: str, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


@dataclass
class Property:
    id_short: str
    value: Any
    value_type: str = "xs:string"
    unit: str | None = None
    semantic_id: str | None = None
    description: str = ""

    def to_dict(self) -> dict:
        data = {
            "modelType": "Property",
            "idShort": self.id_short,
            "valueType": self.value_type,
            "value": self.value,
        }
        if self.unit:
            data["unit"] = self.unit
        if self.semantic_id:
            data["semanticId"] = self.semantic_id
        if self.description:
            data["description"] = self.description
        return data


@dataclass
class Submodel:
    id_short: str
    semantic_id: str
    properties: list[Property] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "modelType": "Submodel",
            "idShort": self.id_short,
            "semanticId": self.semantic_id,
            "submodelElements": [p.to_dict() for p in self.properties],
        }


@dataclass
class AssetAdministrationShell:
    id_short: str
    global_asset_id: str
    asset_kind: str
    submodels: list[Submodel] = field(default_factory=list)
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "modelType": "AssetAdministrationShell",
            "idShort": self.id_short,
            "id": self.global_asset_id,
            "assetInformation": {
                "assetKind": self.asset_kind,
                "globalAssetId": self.global_asset_id,
            },
            "submodels": [s.to_dict() for s in self.submodels],
            "description": self.description,
        }


def _p(id_short: str, value: Any, value_type: str = "xs:string",
       unit: str | None = None, description: str = "") -> Property:
    return Property(id_short=id_short, value=value, value_type=value_type, unit=unit,
                    description=description,
                    semantic_id=f"urn:plc-scara:semantic:{id_short}")


def _sm(id_short: str, *props: Property) -> Submodel:
    return Submodel(id_short=id_short,
                    semantic_id=f"urn:plc-scara:semantic:Submodel:{id_short}",
                    properties=list(props))


def _num(value: Any, digits: int = 3, default: float = 0.0) -> float:
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return default


def build_asset_shells(result: dict, scenario: str, maintenance, energy,
                       trace_summary: dict, aoi: dict | None = None) -> list[AssetAdministrationShell]:
    """从一次仿真结果构建 7 个资产壳。"""
    counts = result.get("counts", {})
    oee = result.get("oee", {})
    cycle = result.get("cycle", {})
    robot = result.get("robot", {})
    config = result.get("config", {})
    total_s = float(result.get("time", {}).get("total_s", 0.0) or 0.0)
    scan_count_fallback = int(round(total_s / max(float(config.get("dt", 0.01) or 0.01), 0.001)))
    rows = [
        AssetAdministrationShell(
            id_short="Line-01",
            global_asset_id="urn:plc-scara:asset:line-01",
            asset_kind="Instance",
            description="柔性分拣线（仿真实例，非真实产线）",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "PLC-SCARA-FlexSort"),
                    _p("SerialNumber", "SIM-LINE-01"),
                    _p("SimulationOnly", True, "xs:boolean"),
                    _p("Scenario", scenario)),
                _sm("OperationalData",
                    _p("OEE", _num(oee.get("oee")), "xs:double", "%"),
                    _p("UPH", _num(oee.get("uph"), 1), "xs:double", "pcs/h"),
                    _p("Availability", _num(oee.get("availability")), "xs:double", "ratio"),
                    _p("Performance", _num(oee.get("performance")), "xs:double", "ratio"),
                    _p("Quality", _num(oee.get("quality")), "xs:double", "ratio"),
                    _p("CycleP50", _num(cycle.get("p50_s")), "xs:double", "s"),
                    _p("CycleP95", _num(cycle.get("p95_s")), "xs:double", "s"),
                    _p("Faults", int(counts.get("faults", 0)), "xs:int"),
                    _p("WIP", int(counts.get("spawned", 0)) - int(counts.get("placed", 0)) - int(counts.get("scrap", 0)), "xs:int"),
                    _p("State", "stop"),
                    _p("Count", int(counts.get("placed", 0)), "xs:int", "pcs"),
                    _p("Rework", int(counts.get("rework", 0)), "xs:int", "pcs")),
                _sm("ProductionPlan",
                    _p("ShiftDuration", _num(result.get("time", {}).get("total_s"), 1), "xs:double", "s"),
                    _p("Produced", int(counts.get("placed", 0)), "xs:int", "pcs"),
                    _p("Good", int(counts.get("good", 0)), "xs:int", "pcs"),
                    _p("Rework", int(counts.get("rework", 0)), "xs:int", "pcs"),
                    _p("Scrap", int(counts.get("scrap", 0)), "xs:int", "pcs")),
                _sm("Energy",
                    _p("TotalKWh", _num(_get(energy, "total_kwh")), "xs:double", "kWh"),
                    _p("KWhPer1000Good", _num(_get(energy, "kwh_per_1000_good")), "xs:double", "kWh/1000 pcs"),
                    _p("CO2Kg", _num(_get(energy, "co2_kg")), "xs:double", "kgCO2e"),
                    _p("EnergyCostCNY", _num(_get(energy, "cost_cny"), 2), "xs:double", "CNY")),
                _sm("Maintenance",
                    _p("HealthScore", _num(_get(maintenance, "health_score"), 1), "xs:double", "0-100"),
                    _p("Risk", str(_get(maintenance, "risk", "unknown"))),
                    _p("RULCycles", int(_get(maintenance, "rul_cycles", 0)), "xs:int", "cycles"),
                    _p("TopDriver", str(_get(maintenance, "top_driver", ""))),
                    _p("Actions", " | ".join(_get(maintenance, "actions", []) or []))),
                _sm("Traceability",
                    _p("Records", int(trace_summary.get("total", 0)), "xs:int"),
                    _p("ChainValid", bool(trace_summary.get("chain_valid", False)), "xs:boolean"),
                    _p("LastHash", str(trace_summary.get("last_hash", "")))),
                _sm("Safety",
                    _p("Validation", "simulation-only"),
                    _p("EmergencyStopTested", bool(config.get("estop_at") is not None), "xs:boolean")),
            ],
        ),
        AssetAdministrationShell(
            id_short="Cell-01",
            global_asset_id="urn:plc-scara:asset:cell-01",
            asset_kind="Instance",
            description="输送/挡停/料箱/机器人组成的单工位单元",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "FlexibleSortingCell"),
                    _p("SerialNumber", "SIM-CELL-01")),
                _sm("OperationalData",
                    _p("WIP", int(counts.get("spawned", 0)) - int(counts.get("placed", 0)) - int(counts.get("scrap", 0)), "xs:int"),
                    _p("Faults", int(counts.get("faults", 0)), "xs:int"),
                    _p("BinChanges", int(counts.get("bin_changes", 0)), "xs:int"),
                    _p("ChatterEvents", int(counts.get("chatter_events", 0)), "xs:int"),
                    _p("PartsOnBelt", int(counts.get("spawned", 0)) - int(counts.get("placed", 0)) - int(counts.get("scrap", 0)), "xs:int", "pcs")),
                _sm("Process",
                    _p("BeltSpeed", 300.0, "xs:double", "mm/s"),
                    _p("PartGap", 120.0, "xs:double", "mm"),
                    _p("BinCapacity", 36, "xs:int", "pcs"),
                    _p("DefectRate", _num(config.get("defect_rate")), "xs:double", "ratio")),
                _sm("Maintenance",
                    _p("HealthScore", _num(_get(maintenance, "health_score"), 1), "xs:double", "0-100"),
                    _p("Risk", str(_get(maintenance, "risk", "unknown")))),
            ],
        ),
        AssetAdministrationShell(
            id_short="Robot-01",
            global_asset_id="urn:plc-scara:asset:robot-01",
            asset_kind="Instance",
            description="SCARA 2R 机器人（运动学/动力学仿真）",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "SCARA-2R-600"),
                    _p("SerialNumber", "SIM-ROBOT-01"),
                    _p("Payload", 1.2, "xs:double", "kg")),
                _sm("Kinematics",
                    _p("ReachMax", 600.0, "xs:double", "mm"),
                    _p("Joint1Limit", 140.0, "xs:double", "deg"),
                    _p("Joint2Limit", 145.0, "xs:double", "deg"),
                    _p("MaxJointSpeed", _num(robot.get("max_joint_speed_deg_s"), 1), "xs:double", "deg/s"),
                    _p("MaxTorqueRatio", _num(robot.get("max_torque_ratio")), "xs:double", "ratio"),
                    _p("MaxTorqueNm", _num(robot.get("max_torque_nm")), "xs:double", "N·m"),
                    _p("TorqueLimitNm", _num(robot.get("torque_limit_nm")), "xs:double", "N·m"),
                    _p("TorqueJoint", int(robot.get("torque_joint", 1)), "xs:int"),
                    _p("Q1", 0.0, "xs:double", "deg"),
                    _p("Q2", 0.0, "xs:double", "deg"),
                    _p("X", 0.0, "xs:double", "mm"),
                    _p("Y", 0.0, "xs:double", "mm"),
                    _p("Z", 0.0, "xs:double", "mm")),
                _sm("OperationalData",
                    _p("State", "IDLE")),
                _sm("Maintenance",
                    _p("HealthScore", _num(_get(maintenance, "health_score"), 1), "xs:double", "0-100"),
                    _p("Risk", str(_get(maintenance, "risk", "unknown"))),
                    _p("RULCycles", int(_get(maintenance, "rul_cycles", 0)), "xs:int"),
                    _p("Actions", " | ".join(_get(maintenance, "actions", []) or []))),
            ],
        ),
        AssetAdministrationShell(
            id_short="PLC-01",
            global_asset_id="urn:plc-scara:asset:plc-01",
            asset_kind="Instance",
            description="IEC 61131-3 IL 子集软 PLC",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "SoftPLC-IL"),
                    _p("SerialNumber", "SIM-PLC-01")),
                _sm("Program",
                    _p("Language", "IEC 61131-3 IL subset"),
                    _p("ScanMs", int(_get(result.get("plc"), "scan_ms", 10)), "xs:int", "ms"),
                    _p("Networks", 17, "xs:int"),
                    _p("ScanCount", int(_get(result.get("plc"), "scan_count", scan_count_fallback)), "xs:int")),
                _sm("Safety",
                    _p("EmergencyStopConfigured", True, "xs:boolean"),
                    _p("GuardDoorConfigured", True, "xs:boolean"),
                    _p("Validation", "simulation-only")),
            ],
        ),
        AssetAdministrationShell(
            id_short="Conveyor-01",
            global_asset_id="urn:plc-scara:asset:conveyor-01",
            asset_kind="Instance",
            description="输送线 + 挡停 + 料箱",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "Belt-Stopper-Bin"),
                    _p("SerialNumber", "SIM-CONV-01")),
                _sm("Process",
                    _p("BeltSpeed", 300.0, "xs:double", "mm/s"),
                    _p("BeltLength", 2020.0, "xs:double", "mm"),
                    _p("BinCapacity", 36, "xs:int", "pcs"),
                    _p("BinChanges", int(counts.get("bin_changes", 0)), "xs:int")),
            ],
        ),
        AssetAdministrationShell(
            id_short="Vision-01",
            global_asset_id="urn:plc-scara:asset:vision-01",
            asset_kind="Instance",
            description="AI 辅助质检（零样本评估，不构成工业精度承诺）",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "AOI-AI-Assist"),
                    _p("SerialNumber", "SIM-VISION-01")),
                _sm("Inspection",
                    _p("Mode", "AI-assisted, human review"),
                    _p("Dataset", "SMT-AOI public dataset (Apache-2.0)"),
                    _p("ProductionAccuracyClaim", "none"),
                    _p("LastEvalAccuracy", _num((aoi or {}).get("metrics", {}).get("accuracy")), "xs:double", "ratio") if aoi else _p("LastEvalAccuracy", 0.0, "xs:double", "ratio")),
            ],
        ),
        AssetAdministrationShell(
            id_short="Safety-01",
            global_asset_id="urn:plc-scara:asset:safety-01",
            asset_kind="Instance",
            description="安全功能简化评估（非认证）",
            submodels=[
                _sm("Identification",
                    _p("Manufacturer", "Self-developed simulation"),
                    _p("Model", "Safety-Function-Simplified"),
                    _p("SerialNumber", "SIM-SAFETY-01")),
                _sm("Safety",
                    _p("PLTarget", "d (simplified)"),
                    _p("ResponseTimeMs", 120.0, "xs:double", "ms"),
                    _p("SafetyDistanceMm", 342.0, "xs:double", "mm"),
                    _p("Validation", "simulation-only"),
                    _p("Certified", False, "xs:boolean")),
            ],
        ),
    ]
    return rows


def aas_document(shells: list[AssetAdministrationShell], scenario: str) -> dict:
    return {
        "schema": "aas-inspired/1.0",
        "generated_at": _now(),
        "scenario": scenario,
        "disclaimer": "AAS-inspired subset for a simulation case; not an IDTA-certified AAS package.",
        "assetAdministrationShells": [s.to_dict() for s in shells],
    }


def nodeset_xml(shells: list[AssetAdministrationShell]) -> str:
    """生成 OPC UA NodeSet2 的 starter 子集（非认证，导入前需按目标服务器校验）。"""
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<UANodeSet xmlns="http://opcfoundation.org/UA/2011/03/UANodeSet.xsd"',
        '  xmlns:uax="http://opcfoundation.org/UA/2008/02/Types.xsd"',
        '  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">',
        '  <NamespaceUris><Uri>urn:plc-scara:industry40</Uri></NamespaceUris>',
        '  <Models><Model ModelUri="urn:plc-scara:industry40" Version="1.0.0"',
        '    PublicationDate="2026-12-10T00:00:00Z" /></Models>',
        '  <Aliases>',
        '    <Alias Alias="Boolean">i=1</Alias><Alias Alias="Int32">i=6</Alias>',
        '    <Alias Alias="Double">i=11</Alias><Alias Alias="String">i=12</Alias>',
        '    <Alias Alias="HasComponent">i=47</Alias><Alias Alias="Organizes">i=35</Alias>',
        '  </Aliases>',
    ]
    for shell in shells:
        obj_id = f"ns=1;s={shell.id_short}"
        lines.append(f'  <UAObject NodeId="{html.escape(obj_id)}" BrowseName="1:{html.escape(shell.id_short)}" ParentNodeId="i=85">')
        lines.append(f'    <DisplayName>{html.escape(shell.id_short)}</DisplayName>')
        lines.append('    <References><Reference ReferenceType="Organizes" IsForward="false">i=85</Reference></References>')
        lines.append('  </UAObject>')
        for sm in shell.submodels:
            for prop in sm.properties:
                node_id = f"ns=1;s={shell.id_short}.{sm.id_short}.{prop.id_short}"
                data_type = _opcua_type(prop.value_type)
                lines.append(f'  <UAVariable NodeId="{html.escape(node_id)}" BrowseName="1:{html.escape(shell.id_short)}.{html.escape(sm.id_short)}.{html.escape(prop.id_short)}" ParentNodeId="{html.escape(obj_id)}" DataType="{data_type}" ValueRank="-2">')
                lines.append(f'    <DisplayName>{html.escape(prop.id_short)}</DisplayName>')
                lines.append(f'    <References><Reference ReferenceType="HasComponent" IsForward="false">{html.escape(obj_id)}</Reference></References>')
                lines.append(f'    <Value>{_opcua_value(prop)}</Value>')
                lines.append('  </UAVariable>')
    lines.append('</UANodeSet>')
    return "\n".join(lines) + "\n"


def _opcua_type(value_type: str) -> str:
    return {
        "xs:double": "Double", "xs:float": "Float", "xs:int": "Int32",
        "xs:integer": "Int64", "xs:boolean": "Boolean", "xs:string": "String",
    }.get(value_type, "String")


def _opcua_value(prop: Property) -> str:
    if prop.value_type == "xs:boolean":
        return f"<uax:Boolean>{str(bool(prop.value)).lower()}</uax:Boolean>"
    if prop.value_type in ("xs:int", "xs:integer"):
        return f"<uax:Int32>{int(prop.value)}</uax:Int32>"
    if prop.value_type in ("xs:double", "xs:float"):
        return f"<uax:Double>{float(prop.value)}</uax:Double>"
    return f"<uax:String>{html.escape(str(prop.value))}</uax:String>"


def write_aas(shells: list[AssetAdministrationShell], path, scenario: str) -> None:
    path.write_text(json.dumps(aas_document(shells, scenario), ensure_ascii=False, indent=2),
                    encoding="utf-8")


def _topic_for(shell: AssetAdministrationShell, sm: Submodel, prop: Property) -> str:
    return topic_for(shell.id_short, f"{sm.id_short}/{prop.id_short}")
