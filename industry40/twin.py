"""数字孪生快照：把仿真、资产模型、能源、维护与追溯合成一个可查询状态。"""
from __future__ import annotations

from datetime import datetime, timezone

from ai.telemetry import snapshot as ai_snapshot
from .aas import AssetAdministrationShell
from .energy import EnergyEstimate
from .maintenance import MaintenanceAssessment
from .uns import IntegrationPoint, integration_summary


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_twin(result: dict, scenario: str,
               maintenance: MaintenanceAssessment,
               energy: EnergyEstimate,
               trace_summary: dict,
               shells: list[AssetAdministrationShell],
               integration: list[IntegrationPoint],
               historian_stats: dict | None = None,
               mes: dict | None = None) -> dict:
    snap = ai_snapshot(result, scenario)
    k = dict(snap["kpi"])
    k["good"] = result.get("counts", {}).get("good", 0)
    k["spawned"] = result.get("counts", {}).get("spawned", 0)
    k["wip"] = trace_summary.get("wip", max(0, k["spawned"] - k["placed"] - k["scrap"]))

    alarms = list(snap.get("alarms", []))
    if maintenance.risk == "high":
        alarms.append({"level": "high", "code": "MAINT_HIGH",
                       "text": f"预测性维护健康分 {maintenance.health_score:.0f}，风险高，RUL≈{maintenance.rul_cycles} 循环"})
    elif maintenance.risk == "medium":
        alarms.append({"level": "medium", "code": "MAINT_MEDIUM",
                       "text": f"预测性维护健康分 {maintenance.health_score:.0f}，建议排程点检"})
    if energy.kwh_per_1000_good > 0:
        alarms.append({"level": "info", "code": "ENERGY",
                       "text": f"能耗 {energy.kwh_per_1000_good:.1f} kWh/1000 良品，CO2e {energy.co2_kg:.2f} kg"})

    layers = [
        {"layer": "资产层", "standard": "AAS-inspired asset shells",
         "implementation": f"{len(shells)} 个资产壳，覆盖 Line/Cell/Robot/PLC/Conveyor/Vision/Safety",
         "status": "implemented"},
        {"layer": "连接层", "standard": "UNS + OPC UA NodeSet subset + REST",
         "implementation": f"{len(integration)} 个映射点，MQTT topic 与 OPC UA NodeId 双映射",
         "status": "implemented"},
        {"layer": "信息层", "standard": "SQLite historian + hash chain",
         "implementation": "遥测、事件、KPI、工件谱系；事件与谱系带 SHA-256 链",
         "status": "implemented"},
        {"layer": "功能层", "standard": "Digital twin / OEE / energy / predictive maintenance",
         "implementation": "实时 KPI、能耗强度、健康分、RUL、维护动作建议",
         "status": "implemented"},
        {"layer": "业务层", "standard": "KPI dashboard + maintenance work order",
         "implementation": "看板、告警、追溯查询、只读 API",
         "status": "implemented"},
    ]
    principles = [
        {"principle": "互操作性 Interoperability", "implementation": "AAS 风格模型 + UNS + OPC UA/MQTT 映射"},
        {"principle": "虚拟化 Virtualization", "implementation": "数字孪生快照 + historian 回放"},
        {"principle": "去中心化 Decentralization", "implementation": "资产壳按资产拆分，观察者不写控制逻辑"},
        {"principle": "实时性 Real-time", "implementation": "10 ms 控制循环、1 s 遥测采样、只读 API"},
        {"principle": "服务化 Service orientation", "implementation": "REST /api/v1/*，可被 MES/SCADA 调用"},
        {"principle": "模块化 Modularity", "implementation": "观察者/资产模型/维护/能源/追溯可独立替换"},
    ]
    return {
        "schema": "plc-scara/digital-twin/1.0",
        "generated_at": _now(),
        "scenario": scenario,
        "positioning": "纯软件仿真案例，不是真实产线，不含真实 PLC/机器人/电表。",
        "kpi": k,
        "oee_waterfall": {
            "availability": k["availability_pct"],
            "performance": k["performance_pct"],
            "quality": k["quality_pct"],
            "oee": k["oee_pct"],
        },
        "energy": energy.to_dict(),
        "maintenance": maintenance.to_dict(),
        "traceability": trace_summary,
        "mes": mes or {},
        "alarms": alarms,
        "layers": layers,
        "design_principles": principles,
        "interoperability": integration_summary(integration),
        "assets": [
            {"id_short": s.id_short, "global_asset_id": s.global_asset_id,
             "submodels": [sm.id_short for sm in s.submodels]}
            for s in shells
        ],
        "historian": historian_stats or {},
    }
