"""MES-lite：ISA-95 L3 的工单、物料呼叫、质量放行与班次报表。

这不是完整 MES，也不接 ERP；它把仿真结果整理成制造执行层可查询的对象，
用来演示“控制数据 → 工单/质量/班次”的语义层，而不是只停留在 OEE 看板。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .energy import EnergyEstimate
from .inventory import build_inventory
from .maintenance import MaintenanceAssessment
from .oee_loss import build_oee_loss
from .scheduler import build_schedule


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class ProductionOrder:
    order_id: str
    product: str
    planned_qty: int
    produced_qty: int
    good_qty: int
    rework_qty: int
    scrap_qty: int
    wip_qty: int
    status: str
    completion_pct: float
    first_pass_yield_pct: float
    due_date: str
    priority: str = "NORMAL"
    customer: str = "DEMO"

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class MaterialCall:
    call_id: str
    bin_id: str
    material: str
    requested_qty: int
    delivered_qty: int
    status: str
    reason: str
    trigger: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class QualityLot:
    lot_id: str
    order_id: str
    inspected_qty: int
    released_qty: int
    rework_qty: int
    scrap_qty: int
    first_pass_yield_pct: float
    disposition: str
    note: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class MesSnapshot:
    schema: str
    generated_at: str
    scenario: str
    order: ProductionOrder
    material_calls: list[MaterialCall] = field(default_factory=list)
    quality: QualityLot | None = None
    shift: dict = field(default_factory=dict)
    schedule: dict = field(default_factory=dict)
    losses: dict = field(default_factory=dict)
    inventory: dict = field(default_factory=dict)
    isa95: list[dict] = field(default_factory=list)
    boundaries: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema": self.schema,
            "generated_at": self.generated_at,
            "scenario": self.scenario,
            "order": self.order.to_dict(),
            "material_calls": [m.to_dict() for m in self.material_calls],
            "quality": self.quality.to_dict() if self.quality else None,
            "shift": self.shift,
            "schedule": self.schedule,
            "losses": self.losses,
            "inventory": self.inventory,
            "isa95": self.isa95,
            "boundaries": self.boundaries,
        }


def build_mes(result: dict, trace_summary: dict, energy: EnergyEstimate,
              maintenance: MaintenanceAssessment, scenario: str,
              planned_qty: int = 160, now: str | None = None) -> dict:
    """从一次 600 s 仿真生成 MES-lite 快照。"""
    counts = result.get("counts", {})
    oee = result.get("oee", {})
    placed = int(counts.get("placed", 0))
    good = int(counts.get("good", 0))
    rework = int(counts.get("rework", 0))
    scrap = int(counts.get("scrap", 0))
    wip = int(trace_summary.get("wip", 0))
    fpy = (good / placed * 100.0) if placed else 0.0
    completion = min(100.0, placed / planned_qty * 100.0) if planned_qty else 0.0
    status = "IN_PROGRESS" if wip > 0 else ("COMPLETED_WITH_DEVIATION" if scrap or rework else "COMPLETED")
    order = ProductionOrder(
        order_id="WO-DEMO-001",
        product="PLATE-01",
        planned_qty=planned_qty,
        produced_qty=placed,
        good_qty=good,
        rework_qty=rework,
        scrap_qty=scrap,
        wip_qty=wip,
        status=status,
        completion_pct=round(completion, 1),
        first_pass_yield_pct=round(fpy, 1),
        due_date=(now or _now())[:10],
        priority="NORMAL",
        customer="DEMO",
    )

    # 计划换箱 → 物料呼叫；A 箱按 36 件一箱，B 箱为返修箱。
    calls: list[MaterialCall] = []
    for i in range(1, int(counts.get("bin_changes", 0)) + 1):
        calls.append(MaterialCall(
            call_id=f"MC-{i:03d}",
            bin_id="A",
            material="PLATE-01",
            requested_qty=36,
            delivered_qty=36,
            status="DELIVERED",
            reason="BIN_FULL",
            trigger="BIN_CHANGE",
        ))
    if rework:
        calls.append(MaterialCall(
            call_id=f"MC-{len(calls) + 1:03d}",
            bin_id="B",
            material="PLATE-01-REWORK",
            requested_qty=36,
            delivered_qty=0,
            status="OPEN",
            reason="REWORK_STOCK_LOW",
            trigger="QUALITY_DEVIATION",
        ))

    quality = QualityLot(
        lot_id="LOT-DEMO-001",
        order_id=order.order_id,
        inspected_qty=placed,
        released_qty=good,
        rework_qty=rework,
        scrap_qty=scrap,
        first_pass_yield_pct=round(fpy, 1),
        disposition="CONDITIONAL_RELEASE" if (rework or scrap) else "RELEASE",
        note="仿真质量放行；不是客户验收，也不替代量具/MSA。",
    )

    shift = {
        "shift_id": "SHIFT-DEMO-01",
        "duration_s": result.get("time", {}).get("total_s", 600),
        "oee_pct": round(oee.get("oee", 0) * 100, 1),
        "uph": round(oee.get("uph", 0), 0),
        "good_qty": good,
        "scrap_qty": scrap,
        "energy_kwh": round(energy.total_kwh, 4),
        "kwh_per_1000_good": round(energy.kwh_per_1000_good, 3),
        "health_score": maintenance.health_score,
        "health_risk": maintenance.risk,
        "trace_records": int(trace_summary.get("total", 0)),
        "trace_coverage_pct": round(
            (trace_summary.get("total", 0) / max(1, int(counts.get("spawned", 0)))) * 100, 1
        ),
    }

    schedule = build_schedule(oee, initial_product="PLATE-01")
    losses = build_oee_loss(result)
    inventory = build_inventory(order.to_dict(), [c.to_dict() for c in calls], quality.to_dict())

    isa95 = [
        {"level": "L0", "name": "过程", "implementation": "输送/挡停/机器人物理仿真"},
        {"level": "L1", "name": "控制", "implementation": "SoftPLC 10 ms + Modbus/HIL-lite"},
        {"level": "L2", "name": "监控", "implementation": "HMI + observer + historian"},
        {"level": "L3", "name": "制造执行", "implementation": "MES-lite：工单/物料/质量/班次"},
        {"level": "L4", "name": "经营", "implementation": "ERP 占位，未接入"},
    ]

    snap = MesSnapshot(
        schema="plc-scara/mes-lite/1.0",
        generated_at=now or _now(),
        scenario=scenario,
        order=order,
        material_calls=calls,
        quality=quality,
        shift=shift,
        schedule=schedule,
        losses=losses,
        inventory=inventory,
        isa95=isa95,
        boundaries=[
            "MES-lite 是仿真语义层，不是 SAP/金蝶/用友等真实 MES/ERP。",
            "工单数量、物料呼叫与质量放行由一次 600 s 仿真推导，不是现场工单。",
            "质量放行不替代客户验收、量具 MSA 或第三方认证。",
            "APS-lite 排产是合成工单与交期，单机、无限产能，不回写 PLC。",
            "物料台账是演示账，期初与安全库存为示例值，不是现场盘点或 ERP 过账。",
        ],
    )
    return snap.to_dict()
