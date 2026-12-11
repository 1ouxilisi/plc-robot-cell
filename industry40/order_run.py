"""订单驱动的换型排产：从客户订单到可执行换型序列。

这是工业 4.0 升级的第三个纵向切片，定位在 ISA-95 L3 的“订单 → 工艺路线 →
换型 → 班次 KPI”之间，不修改 PLC 控制逻辑，也不声称真实产线的几何/工艺仿真。

模型边界：
- 单机、单班 480 min，计划停机 96 min，可用产能 384 min；超产能只标记不可行，
  不自动排到下一班，也不做加班优化；
- 产品变体差异体现在节拍、缺陷率、返修/报废比例与单位能耗；
- 换型时间由可参数化的换型矩阵给出（基础清场 + 夹具 + 程序 + 首件 + 对该产品对的额外时间）；
- 物料约束用通用 M3 紧固件套件演示：期初库存、安全库存、分批到料与整单齐套；
- 结果用于比较 EDD、换型优先、交期+换型平衡三种序列，不替代 APS/ERP。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from analysis.run_scenarios import SCENARIOS

from .scheduler import DEFAULT_ORDERS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "industry40"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class ProductVariant:
    product_id: str
    name: str
    cycle_time_s: float
    defect_rate: float
    rework_share: float
    energy_kwh_per_piece: float
    setup_scrap_pcs: int = 2

    def uph(self, base_uph: float, base_cycle_s: float) -> float:
        return base_uph * base_cycle_s / max(self.cycle_time_s, 0.001)

    def to_dict(self) -> dict:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "cycle_time_s": self.cycle_time_s,
            "defect_rate": self.defect_rate,
            "rework_share": self.rework_share,
            "energy_kwh_per_piece": self.energy_kwh_per_piece,
            "setup_scrap_pcs": self.setup_scrap_pcs,
        }


PRODUCTS: dict[str, ProductVariant] = {
    "PLATE-01": ProductVariant(
        "PLATE-01", "标准板", cycle_time_s=3.55, defect_rate=0.018,
        rework_share=0.60, energy_kwh_per_piece=0.00175,
    ),
    "PLATE-02": ProductVariant(
        "PLATE-02", "加厚板", cycle_time_s=3.83, defect_rate=0.024,
        rework_share=0.55, energy_kwh_per_piece=0.00210,
    ),
    "PLATE-03": ProductVariant(
        "PLATE-03", "薄板", cycle_time_s=3.37, defect_rate=0.012,
        rework_share=0.65, energy_kwh_per_piece=0.00160,
    ),
}


@dataclass(frozen=True)
class ChangeoverMatrix:
    """可参数化的顺序相关换型矩阵。

    总换型 = 基础清场 + 夹具切换 + 程序切换 + 首件确认 + 该产品对的额外时间。
    额外时间可以为负（同族/薄板更简单），但总时间至少 1 min。
    未登记的产品对使用 unknown_min，避免悄悄套用同族时间。
    """

    base_min: int = 2
    fixture_min: int = 2
    program_min: int = 1
    first_article_min: int = 1
    unknown_min: int = 10
    scale: float = 1.0
    pair_extra_min: dict[tuple[str, str], int] = field(default_factory=dict)

    def _total(self, extra_min: int) -> int:
        raw = (self.base_min + self.fixture_min + self.program_min
               + self.first_article_min + extra_min)
        return max(1, int(math.ceil(raw * max(0.0, self.scale) - 1e-9)))

    def minutes(self, prev_product: str | None, product: str) -> int:
        if not prev_product or prev_product == product:
            return 0
        key = tuple(sorted((prev_product, product)))
        if key not in self.pair_extra_min:
            return max(1, int(math.ceil(self.unknown_min * max(0.0, self.scale) - 1e-9)))
        return self._total(self.pair_extra_min[key])

    def to_dict(self) -> dict:
        pairs = []
        for (a, b), extra in sorted(self.pair_extra_min.items()):
            pairs.append({
                "from": a,
                "to": b,
                "extra_min": extra,
                "minutes": self._total(extra),
            })
        return {
            "components": {
                "base_min": self.base_min,
                "fixture_min": self.fixture_min,
                "program_min": self.program_min,
                "first_article_min": self.first_article_min,
            },
            "unknown_min": self.unknown_min,
            "scale": self.scale,
            "pairs": pairs,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChangeoverMatrix":
        """从 JSON 友好的结构加载；pairs 中的 from/to 为产品编号。"""
        pairs: dict[tuple[str, str], int] = {}
        for item in data.get("pairs", []):
            a = str(item.get("from", "")).strip()
            b = str(item.get("to", "")).strip()
            if not a or not b or a == b:
                continue
            pairs[tuple(sorted((a, b)))] = int(item.get("extra_min", 0))
        return cls(
            base_min=int(data.get("base_min", 2)),
            fixture_min=int(data.get("fixture_min", 2)),
            program_min=int(data.get("program_min", 1)),
            first_article_min=int(data.get("first_article_min", 1)),
            unknown_min=int(data.get("unknown_min", 10)),
            scale=float(data.get("scale", 1.0)),
            pair_extra_min=pairs,
        )


DEFAULT_CHANGEOVER_MATRIX = ChangeoverMatrix(pair_extra_min={
    ("PLATE-01", "PLATE-02"): 2,   # 6 + 2 = 8 min
    ("PLATE-01", "PLATE-03"): 0,   # 6 + 0 = 6 min
    ("PLATE-02", "PLATE-03"): -1,  # 6 - 1 = 5 min
})


@dataclass(frozen=True)
class MaterialReceipt:
    at_min: int
    qty: int
    lot_id: str

    def to_dict(self) -> dict:
        return {"at_min": self.at_min, "qty": self.qty, "lot_id": self.lot_id}


@dataclass(frozen=True)
class MaterialSpec:
    """单一种通用料的演示物料约束。"""

    material_id: str = "KIT-M3"
    name: str = "通用 M3 紧固件套件"
    uom: str = "套"
    opening_qty: int = 4100
    safety_stock_qty: int = 200
    usage_per_piece: float = 1.0
    receipts: tuple[MaterialReceipt, ...] = (
        MaterialReceipt(320, 1500, "RCV-M3-001"),
    )

    def to_dict(self) -> dict:
        return {
            "material_id": self.material_id,
            "name": self.name,
            "uom": self.uom,
            "opening_qty": self.opening_qty,
            "safety_stock_qty": self.safety_stock_qty,
            "usage_per_piece": self.usage_per_piece,
            "receipts": [r.to_dict() for r in self.receipts],
        }


DEFAULT_MATERIAL = MaterialSpec()


@dataclass(frozen=True)
class CapacitySpec:
    """班次可用产能：每班时长减去计划停机，可排一个或多个连续班次。

    多班时每班窗口为 [班次起点, 班次起点 + 单班可用分钟]；窗口之间是计划停机/交接。
    订单按整单放入一个窗口，不拆分到两个班次；放不下就等下一班。
    """

    shift_min: int = 480
    downtime_min: int = 96
    shifts: int = 1
    overtime_allowed_min: int = 0
    downtime_items: tuple[tuple[str, str, int], ...] = (
        ("startup", "班前点检 / 预热", 20),
        ("maintenance", "计划保养", 36),
        ("break", "班中休息", 20),
        ("handover", "班末清场 / 交接", 20),
    )

    @property
    def available_per_shift(self) -> int:
        return max(0, self.shift_min - self.downtime_min)

    @property
    def available_min(self) -> int:
        return self.available_per_shift * max(1, self.shifts)

    def windows(self) -> list[tuple[float, float]]:
        return [
            (float(i * self.shift_min), float(i * self.shift_min + self.available_per_shift))
            for i in range(max(1, self.shifts))
        ]

    def to_dict(self) -> dict:
        windows = self.windows()
        return {
            "shift_min": self.shift_min,
            "downtime_min": self.downtime_min,
            "available_per_shift": self.available_per_shift,
            "shifts": max(1, self.shifts),
            "available_min": self.available_min,
            "overtime_allowed_min": self.overtime_allowed_min,
            "windows": [{"shift": i + 1, "start_min": start, "end_min": end}
                        for i, (start, end) in enumerate(windows)],
            "downtime_items": [
                {"key": k, "label": label, "minutes": minutes}
                for k, label, minutes in self.downtime_items
            ],
        }


DEFAULT_CAPACITY = CapacitySpec()


class _MaterialState:
    """按订单顺序消费通用料；整单齐套后才允许开工。"""

    def __init__(self, spec: MaterialSpec):
        self.spec = spec
        self.on_hand = int(spec.opening_qty)
        self.receipts = sorted(spec.receipts, key=lambda x: x.at_min)
        self.next_receipt = 0
        self.received_lots: list[str] = []

    @property
    def available(self) -> int:
        return self.on_hand - int(self.spec.safety_stock_qty)

    def _receive_until(self, at_min: float) -> list[str]:
        added: list[str] = []
        while (self.next_receipt < len(self.receipts)
               and self.receipts[self.next_receipt].at_min <= at_min):
            receipt = self.receipts[self.next_receipt]
            self.on_hand += receipt.qty
            self.received_lots.append(receipt.lot_id)
            added.append(receipt.lot_id)
            self.next_receipt += 1
        return added

    def ready_time(self, qty: int, earliest: float) -> tuple[float, float, int, list[str]]:
        """返回齐套时刻、等待分钟、缺口和本次新增的到料批次。"""
        added = self._receive_until(earliest)
        if self.available >= qty:
            return earliest, 0.0, 0, added
        while self.next_receipt < len(self.receipts):
            receipt = self.receipts[self.next_receipt]
            added.extend(self._receive_until(receipt.at_min))
            if self.available >= qty:
                ready = max(earliest, float(receipt.at_min))
                return ready, max(0.0, ready - earliest), 0, added
        last_at = max((r.at_min for r in self.receipts), default=0)
        ready = max(earliest, float(last_at))
        return ready, max(0.0, ready - earliest), max(0, qty - self.available), added

    def consume(self, qty: int) -> None:
        self.on_hand -= qty


def quality_breakdown(qty: int, product: ProductVariant, setup_min: int = 0) -> dict:
    """把一批产出拆成良品/返修/报废，保持整数账闭合。

    公式与单序排产一致：不良 = 数量 × 缺陷率；返修 = 不良 × 返修占比；
    报废 = 其余不良 + 首件/换型废料。部分 WIP 冻结和完整订单共用这一函数。
    """
    qty = max(0, int(qty))
    ng = float(qty) * product.defect_rate
    base_good = float(qty) - ng
    rework = int(round(ng * product.rework_share))
    scrap = int(round(ng - rework)) + (product.setup_scrap_pcs if setup_min else 0)
    good = max(0, int(round(base_good)) - (product.setup_scrap_pcs if setup_min else 0))
    if good + rework + scrap != qty:
        good = qty - rework - scrap
    return {"good": good, "rework": rework, "scrap": scrap}


def _changeover_min(prev_product: str | None, product: str,
                    matrix: ChangeoverMatrix | None = None) -> int:
    return (matrix or DEFAULT_CHANGEOVER_MATRIX).minutes(prev_product, product)


def _place_in_calendar(earliest: float, run: float,
                       windows: list[tuple[float, float]]) -> tuple[float, int, float]:
    """把整单放进第一个能容纳的班次窗口；放不下就等下一班。"""
    for i, (win_start, win_end) in enumerate(windows):
        start = max(earliest, win_start)
        if start + run <= win_end + 1e-9:
            return start, i + 1, max(0.0, start - earliest)
    # 所有窗口都放不下：保留在最后一个窗口之后开工，并在校验里标记不可行。
    last_end = windows[-1][1] if windows else 0.0
    start = max(earliest, last_end)
    return start, len(windows) + 1, max(0.0, start - earliest)


def _sequence_plan(name: str, label: str, sequence: list[dict],
                   base_uph: float, base_cycle_s: float,
                   performance: float, initial_product: str,
                   matrix: ChangeoverMatrix,
                   capacity: CapacitySpec,
                   material: MaterialSpec,
                   start_at: float = 0.0) -> dict:
    """按给定订单顺序计算换型、物料等待、运行、质量、能耗与订单段 OEE。"""
    rows: list[dict] = []
    cursor = start_at
    prev = initial_product
    state = _MaterialState(material)
    windows = capacity.windows()
    for idx, order in enumerate(sequence, 1):
        product = PRODUCTS[order["product"]]
        setup = matrix.minutes(prev, product.product_id)
        uph = product.uph(base_uph, base_cycle_s)
        run = float(order["qty"]) / uph * 60.0
        earliest = cursor + setup
        gross_required = int(round(float(order["qty"]) * material.usage_per_piece))
        preissued_pieces = int(order.get("material_preissued_qty", 0) or 0)
        material_preissued = min(gross_required,
                                 int(round(preissued_pieces * material.usage_per_piece)))
        required = gross_required - material_preissued
        ready, wait, shortage, lots = state.ready_time(required, earliest)
        after_material = max(earliest, ready)
        if capacity.shifts > 1:
            start, shift_index, shift_wait = _place_in_calendar(after_material, run, windows)
        else:
            start, shift_index, shift_wait = after_material, 1, 0.0
        end = start + run
        state.consume(required)
        due = float(order["due_min"])
        late = max(0.0, end - due)

        quality_parts = quality_breakdown(int(order["qty"]), product, setup)
        good = quality_parts["good"]
        rework = quality_parts["rework"]
        scrap = quality_parts["scrap"]
        quality = good / float(order["qty"]) if order["qty"] else 0.0
        availability = run / (run + setup) if (run + setup) else 0.0
        oee = availability * performance * quality
        energy = (float(order["qty"]) * product.energy_kwh_per_piece
                  + (0.02 if setup else 0.0))
        material_status = "SHORT" if shortage > 0 else ("WAIT" if wait > 0 else "READY")
        rows.append({
            "sequence": idx,
            "order_id": order["order_id"],
            "product": product.product_id,
            "product_name": product.name,
            "qty": int(order["qty"]),
            "due_min": int(order["due_min"]),
            "priority": order.get("priority", "NORMAL"),
            "changeover_from": prev,
            "changeover_min": setup,
            "run_min": round(run, 1),
            "material_required": required,
            "material_preissued_pieces": preissued_pieces,
            "material_preissued_qty": material_preissued,
            "material_ready_min": round(ready, 1),
            "material_wait_min": round(wait, 1),
            "material_shortage_qty": shortage,
            "material_status": material_status,
            "material_receipts": ",".join(lots),
            "material_on_hand_after": state.on_hand,
            "shift_index": shift_index,
            "shift_wait_min": round(shift_wait, 1),
            "start_min": round(start, 1),
            "end_min": round(end, 1),
            "late_min": round(late, 1),
            "uph": round(uph, 0),
            "good": good,
            "rework": rework,
            "scrap": scrap,
            "fpy_pct": round(good / float(order["qty"]) * 100.0, 1) if order["qty"] else 0.0,
            "oee_pct": round(oee * 100.0, 1),
            "energy_kwh": round(energy, 4),
            "status": "LATE" if late > 0 else ("TIGHT" if due - end < 15 else "PLANNED"),
        })
        cursor = end
        prev = product.product_id

    total_qty = sum(int(x["qty"]) for x in rows)
    total_good = sum(x["good"] for x in rows)
    total_rework = sum(x["rework"] for x in rows)
    total_scrap = sum(x["scrap"] for x in rows)
    setup_min = sum(x["changeover_min"] for x in rows)
    run_min = sum(x["run_min"] for x in rows)
    material_wait = sum(x["material_wait_min"] for x in rows)
    shift_wait = sum(x["shift_wait_min"] for x in rows)
    shift_count = max((x["shift_index"] for x in rows), default=0)
    late_orders = sum(1 for x in rows if x["late_min"] > 0)
    late_min = sum(x["late_min"] for x in rows)
    energy = sum(x["energy_kwh"] for x in rows)
    weighted_oee = (sum(x["oee_pct"] * x["run_min"] for x in rows) / run_min
                    if run_min else 0.0)
    load_min = setup_min + run_min
    available = capacity.available_min + capacity.overtime_allowed_min
    overload = max(0.0, load_min - available)
    calendar_overflow = any(x["shift_index"] > capacity.shifts for x in rows)
    feasible = overload <= 0.0 and not calendar_overflow
    return {
        "name": name,
        "label": label,
        "sequence": [x["order_id"] for x in rows],
        "rows": rows,
        "totals": {
            "orders": len(rows),
            "qty": total_qty,
            "setup_min": round(setup_min, 1),
            "run_min": round(run_min, 1),
            "load_min": round(load_min, 1),
            "setup_ratio_pct": round(setup_min / load_min * 100.0, 1) if load_min else 0.0,
            "material_wait_min": round(material_wait, 1),
            "material_wait_orders": sum(1 for x in rows if x["material_wait_min"] > 0),
            "material_short_orders": sum(1 for x in rows if x["material_shortage_qty"] > 0),
            "shift_wait_min": round(shift_wait, 1),
            "shift_wait_orders": sum(1 for x in rows if x["shift_wait_min"] > 0),
            "shift_count": shift_count,
            "calendar_overflow": calendar_overflow,
            "wall_clock_min": round(cursor, 1),
            "capacity_min": available,
            "capacity_used_pct": round(load_min / available * 100.0, 1) if available else 0.0,
            "capacity_overload_min": round(overload, 1),
            "feasible": feasible,
            "late_orders": late_orders,
            "late_min": round(late_min, 1),
            "good": total_good,
            "rework": total_rework,
            "scrap": total_scrap,
            "fpy_pct": round(total_good / total_qty * 100.0, 1) if total_qty else 0.0,
            "oee_pct": round(weighted_oee, 1),
            "energy_kwh": round(energy, 4),
        },
    }


def evaluate_sequence(sequence: list[dict], *, name: str = "evaluation",
                      label: str = "评估", base_uph: float = 858.0,
                      base_cycle_s: float = 3.55, performance: float = 0.976,
                      initial_product: str = "PLATE-02",
                      matrix: ChangeoverMatrix | None = None,
                      capacity: CapacitySpec | None = None,
                      material: MaterialSpec | None = None,
                      start_at: float = 0.0) -> dict:
    """按指定顺序评估一次排产，供扰动/重排模块复用。"""
    return _sequence_plan(
        name, label, sequence, base_uph, base_cycle_s, performance,
        initial_product, matrix or DEFAULT_CHANGEOVER_MATRIX,
        capacity or DEFAULT_CAPACITY, material or DEFAULT_MATERIAL,
        start_at=start_at,
    )


def _score(plan: dict) -> float:
    """平衡分：先保产能可行与交期，再看物料等待、换型，最后看 OEE。"""
    t = plan["totals"]
    return ((0.0 if t["feasible"] else 100000.0)
            + t["late_orders"] * 10000.0 + t["late_min"] * 100.0
            + t["material_wait_min"] * 0.5 + t.get("shift_wait_min", 0.0) * 0.5
            + t["setup_min"] * 2.0
            + (100.0 - t["oee_pct"]) * 10.0)


def _setup_key(plan: dict) -> tuple:
    """换型优先：先保证产能可行，再压换型，再看延期。"""
    t = plan["totals"]
    return (0 if t["feasible"] else 1, t["setup_min"],
            t["late_orders"], t["late_min"], t["load_min"])


def load_changeover_matrix(path: str | Path) -> ChangeoverMatrix:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("换型矩阵 JSON 顶层必须是对象")
    return ChangeoverMatrix.from_dict(data)


def build_order_run(base_uph: float = 858.0, base_cycle_s: float = 3.55,
                    performance: float = 0.976,
                    initial_product: str = "PLATE-02",
                    orders: list[dict] | None = None,
                    changeover_matrix: ChangeoverMatrix | None = None,
                    capacity: CapacitySpec | None = None,
                    material: MaterialSpec | None = None) -> dict:
    """枚举订单序列，输出 EDD、换型优先、交期+换型平衡三种方案。"""
    pool = [dict(x) for x in (orders or DEFAULT_ORDERS)]
    matrix = changeover_matrix or DEFAULT_CHANGEOVER_MATRIX
    capacity = capacity or DEFAULT_CAPACITY
    material = material or DEFAULT_MATERIAL
    edd_sequence = sorted(
        pool,
        key=lambda x: (x["due_min"], {"HIGH": 0, "NORMAL": 1, "LOW": 2}.get(
            x.get("priority", "NORMAL"), 9), x["order_id"]),
    )

    plans: list[dict] = [
        _sequence_plan("edd", "EDD（交期优先）", edd_sequence,
                       base_uph, base_cycle_s, performance, initial_product,
                       matrix, capacity, material)
    ]
    candidates = []
    for perm in itertools.permutations(pool):
        plan = _sequence_plan("candidate", "候选", list(perm),
                              base_uph, base_cycle_s, performance, initial_product,
                              matrix, capacity, material)
        candidates.append(plan)

    setup_best = min(candidates, key=_setup_key)
    balanced_best = min(candidates, key=_score)
    for name, label, src in [
        ("setup_min", "换型优先", setup_best),
        ("balanced", "交期 + 换型平衡", balanced_best),
    ]:
        plans.append(_sequence_plan(name, label, [
            next(o for o in pool if o["order_id"] == oid) for oid in src["sequence"]
        ], base_uph, base_cycle_s, performance, initial_product,
            matrix, capacity, material))

    # 去重：保留 EDD，再按 name 补另外两个；如果 balanced 与 EDD 相同也不重复。
    unique: list[dict] = []
    seen: set[tuple[str, ...]] = set()
    for plan in plans:
        key = tuple(plan["sequence"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(plan)
    recommended = min(unique, key=_score)["name"]

    best_setup = min(unique, key=lambda p: (p["totals"]["setup_min"], p["name"]))
    best_oee = max(unique, key=lambda p: p["totals"]["oee_pct"])
    edd = next(p for p in unique if p["name"] == "edd")
    recommended_plan = next(p for p in unique if p["name"] == recommended)
    balanced_plan = next((p for p in unique if p["name"] == "balanced"), None)
    setup_only_plan = next((p for p in unique if p["name"] == "setup_min"), None)
    return {
        "schema": "plc-scara/order-run/1.1",
        "generated_at": _now(),
        "positioning": (
            f"订单驱动的换型排产演示；单机、{capacity.shifts} 班、有限产能、通用料约束、"
            "合成订单，不是 APS/ERP 交付。"
        ),
        "baseline": {
            "uph": round(base_uph, 0),
            "cycle_p50_s": base_cycle_s,
            "performance": performance,
            "initial_product": initial_product,
            "initial_product_note": (
                "假设上一班末件为 PLATE-02（与 WO-DEMO-005 同族），用于演示同族连排；"
                "不是 baseline 仿真的末件。"
            ),
        },
        "capacity": capacity.to_dict(),
        "material": material.to_dict(),
        "changeover": matrix.to_dict(),
        "products": [p.to_dict() for p in PRODUCTS.values()],
        "orders": pool,
        "plans": unique,
        "recommended": recommended,
        "comparison": {
            "recommended": recommended,
            "edd_setup_min": edd["totals"]["setup_min"],
            "recommended_setup_min": recommended_plan["totals"]["setup_min"],
            "recommended_oee_pct": recommended_plan["totals"]["oee_pct"],
            "balanced_setup_min": (balanced_plan["totals"]["setup_min"]
                                   if balanced_plan else None),
            "balanced_oee_pct": (balanced_plan["totals"]["oee_pct"]
                                 if balanced_plan else None),
            "best_setup_min": best_setup["totals"]["setup_min"],
            "best_oee_pct": best_oee["totals"]["oee_pct"],
            "setup_only_setup_min": (setup_only_plan["totals"]["setup_min"]
                                     if setup_only_plan else None),
            "setup_only_late_min": (setup_only_plan["totals"]["late_min"]
                                    if setup_only_plan else None),
            "edd_feasible": edd["totals"]["feasible"],
            "recommended_feasible": recommended_plan["totals"]["feasible"],
            "edd_capacity_overload_min": edd["totals"]["capacity_overload_min"],
            "recommended_capacity_overload_min": recommended_plan["totals"]["capacity_overload_min"],
            "edd_material_wait_min": edd["totals"]["material_wait_min"],
            "recommended_material_wait_min": recommended_plan["totals"]["material_wait_min"],
            "edd_shift_wait_min": edd["totals"]["shift_wait_min"],
            "recommended_shift_wait_min": recommended_plan["totals"]["shift_wait_min"],
            "recommended_shift_count": recommended_plan["totals"]["shift_count"],
            "edd_late_min": edd["totals"]["late_min"],
            "recommended_late_min": recommended_plan["totals"]["late_min"],
            "setup_saving_vs_edd": round(
                edd["totals"]["setup_min"] - recommended_plan["totals"]["setup_min"], 1),
            "setup_only_saving_vs_edd": round(
                edd["totals"]["setup_min"] - setup_only_plan["totals"]["setup_min"], 1)
            if setup_only_plan else 0.0,
        },
        "boundaries": [
            "单机、单班 480 min，计划停机 96 min，可用产能 384 min；超产能只标记不可行，不自动排到下一班。",
            "物料约束只用一种通用 M3 紧固件套件演示；整单齐套才开工，没有采购在途、库位、批次成本和替代料。",
            "换型矩阵是可参数化的示例值；首件 scrap 按固定件数计，不替代试模/首件检验。",
            "产品变体差异是节拍/质量/能耗代理，不是几何、夹具或焊点的物理仿真。",
            "排产结果不回写 PLC，也不自动下达工单；用于比较序列和展示数字线程。",
        ],
    }


def _selected_plan(doc: dict) -> dict:
    return next(p for p in doc["plans"] if p["name"] == doc["recommended"])


def write_order_run(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                    stem: str = "order_run") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    selected = _selected_plan(doc)
    fields = ["sequence", "order_id", "product", "product_name", "qty", "due_min",
              "priority", "changeover_from", "changeover_min", "run_min",
              "material_required", "material_preissued_pieces", "material_preissued_qty",
              "material_ready_min", "material_wait_min",
              "material_shortage_qty", "material_status", "material_receipts",
              "material_on_hand_after", "shift_index", "shift_wait_min",
              "start_min", "end_min", "late_min", "uph",
              "good", "rework", "scrap", "fpy_pct", "oee_pct", "energy_kwh", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected["rows"])

    cards = []
    for plan in doc["plans"]:
        t = plan["totals"]
        active = " active" if plan["name"] == doc["recommended"] else ""
        cap = "可行" if t["feasible"] else f"超 {t['capacity_overload_min']:.1f} min"
        cards.append(
            f"<div class='card{active}'><div class='k'>{html.escape(plan['label'])}</div>"
            f"<div class='v'>{t['setup_min']:.0f} min</div>"
            f"<div class='m'>换型 · 延期 {t['late_orders']} 单 · OEE {t['oee_pct']:.1f}%</div>"
            f"<div class='m'>{cap} · 物料等待 {t['material_wait_min']:.0f} min</div></div>"
        )
    multi_shift = int(doc.get("capacity", {}).get("shifts", 1)) > 1
    rows = []
    for r in selected["rows"]:
        shift_cells = (f"<td>{r.get('shift_index', 1)}</td>"
                       f"<td>{r.get('shift_wait_min', 0):.1f}</td>") if multi_shift else ""
        rows.append(
            "<tr>"
            f"<td>{r['sequence']}</td><td>{html.escape(r['order_id'])}</td>"
            f"<td>{html.escape(r['product'])}</td><td>{r['qty']}</td>"
            f"<td>{r['changeover_min']}</td><td>{r['material_wait_min']:.1f}</td>"
            f"{shift_cells}"
            f"<td>{r['run_min']:.1f}</td><td>{r['end_min']:.1f}</td>"
            f"<td>{r['late_min']:.1f}</td><td>{r['fpy_pct']:.1f}%</td>"
            f"<td>{r['oee_pct']:.1f}%</td><td>{r['energy_kwh']:.3f}</td>"
            f"<td>{html.escape(r['status'])}</td>"
            "</tr>"
        )
    shift_head = "<th>班次</th><th>跨班等待</th>" if multi_shift else ""
    t = selected["totals"]
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>订单驱动的换型排产</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Noto Sans CJK SC",sans-serif;
background:#f7f9fc;color:#1f2933;margin:0;padding:28px}}
.wrap{{max-width:1180px;margin:0 auto}}
h1{{font-size:26px;margin:0 0 6px}} .sub{{color:#6b7785;margin:0 0 18px}}
.cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0 22px}}
.card{{background:white;border:1px solid #d5dde7;border-radius:10px;padding:14px 16px;min-width:220px}}
.card.active{{border-color:#0b6bcb;box-shadow:0 0 0 2px #dbeafe}}
.k{{font-size:12px;color:#6b7785}} .v{{font-size:26px;font-weight:700;color:#0b6bcb;margin:4px 0}}
.m{{font-size:12px;color:#6b7785}}
table{{width:100%;border-collapse:collapse;background:white;border:1px solid #d5dde7}}
th,td{{padding:8px 9px;border-bottom:1px solid #e6ecf3;text-align:right;font-size:13px}}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2),th:nth-child(3),td:nth-child(3){{text-align:left}}
th{{background:#eef4fb;color:#334155;font-weight:600}}
.note{{margin-top:14px;color:#6b7785;font-size:12px;line-height:1.7}}
</style></head><body><div class="wrap">
<h1>订单驱动的换型排产</h1>
<p class="sub">从客户订单到产品变体、换型矩阵、物料齐套与班次 KPI 的可执行数字线程 · SIMULATION ONLY<br>
初始产品 {html.escape(doc['baseline']['initial_product'])}（假设上一班末件同族） ·
班次 {doc['capacity'].get('shifts', 1)} × {doc['capacity'].get('available_per_shift', doc['capacity']['available_min'])} min · 通用料 {html.escape(doc['material']['name'])}</p>
<div class="cards">{''.join(cards)}</div>
<p class="sub">推荐方案：<b>{html.escape(selected['label'])}</b> · 总换型 {t['setup_min']:.1f} min · 负荷 {t['load_min']:.1f} / {t['capacity_min']} min · 延期 {t['late_orders']} 单 · 加权 OEE {t['oee_pct']:.1f}%</p>
<table><thead><tr><th>#</th><th>订单</th><th>产品</th><th>数量</th><th>换型 min</th>
<th>物料等待</th>{shift_head}<th>运行 min</th><th>结束 min</th><th>延期 min</th><th>FPY</th><th>OEE</th><th>kWh</th><th>状态</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p class="note">边界：单机、单班、有限产能、合成订单；物料约束只用一种通用料演示，整单齐套才开工；
换型矩阵可参数化；结果不回写 PLC，也不替代 APS/ERP。</p>
</div></body></html>"""
    html_path.write_text(page, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main() -> None:
    ap = argparse.ArgumentParser(description="订单驱动换型排产（工业 4.0 L3 切片）")
    ap.add_argument("--scenario", default="baseline", choices=list(SCENARIOS))
    ap.add_argument("--out", default=None)
    ap.add_argument("--baseline", default=str(ROOT / "out" / "scenarios" / "baseline" / "result.json"))
    ap.add_argument("--uph", type=float, default=858.0)
    ap.add_argument("--cycle", type=float, default=3.55)
    ap.add_argument("--initial-product", default="PLATE-02",
                    choices=sorted(PRODUCTS))
    ap.add_argument("--changeover-matrix", default=None,
                    help="换型矩阵 JSON；不传则使用内置参数化矩阵")
    ap.add_argument("--available-min", type=float, default=384.0,
                    help="单班可用产能，默认 384 min（480 - 96 min 计划停机）")
    ap.add_argument("--shift-min", type=float, default=480.0)
    ap.add_argument("--shifts", type=int, default=1,
                    help="排产班次数，默认 1；2 表示跨班滚动，订单不拆分")
    ap.add_argument("--material-opening", type=int, default=4100,
                    help="通用料期初库存，默认 4100 套")
    ap.add_argument("--material-safety", type=int, default=200,
                    help="通用料安全库存，默认 200 套")
    args = ap.parse_args()
    out_dir = Path(args.out) if args.out else (
        DEFAULT_OUT if args.scenario == "baseline"
        else ROOT / "out" / "scenarios" / args.scenario / "industry40"
    )
    baseline_path = (Path(args.baseline) if args.baseline
                     else ROOT / "out" / "scenarios" / args.scenario / "result.json")
    base_uph, base_cycle = args.uph, args.cycle
    try:
        result = json.loads(baseline_path.read_text(encoding="utf-8"))
        base_uph = float(result.get("oee", {}).get("uph", base_uph))
        base_cycle = float(result.get("cycle", {}).get("p50_s", base_cycle))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        pass

    matrix = (load_changeover_matrix(args.changeover_matrix)
              if args.changeover_matrix else DEFAULT_CHANGEOVER_MATRIX)
    available = max(0.0, min(float(args.available_min), float(args.shift_min)))
    capacity = CapacitySpec(
        shift_min=int(round(args.shift_min)),
        downtime_min=int(round(float(args.shift_min) - available)),
        shifts=max(1, int(args.shifts)),
    )
    material = MaterialSpec(
        opening_qty=args.material_opening,
        safety_stock_qty=args.material_safety,
    )
    doc = build_order_run(base_uph=base_uph, base_cycle_s=base_cycle,
                          initial_product=args.initial_product,
                          changeover_matrix=matrix, capacity=capacity,
                          material=material)
    paths = write_order_run(doc, out_dir)
    selected = _selected_plan(doc)
    t = selected["totals"]
    print(f"[order-run] recommended={doc['recommended']} label={selected['label']}")
    print(f"  orders={t['orders']} qty={t['qty']} setup={t['setup_min']} min "
          f"load={t['load_min']} / {t['capacity_min']} min feasible={t['feasible']} "
          f"shifts={t.get('shift_count', 1)} shift_wait={t.get('shift_wait_min', 0)} min "
          f"late={t['late_orders']} material_wait={t['material_wait_min']} min "
          f"oee={t['oee_pct']}% fpy={t['fpy_pct']}% energy={t['energy_kwh']} kWh")
    print(f"  json={paths['json']}")
    print(f"  html={paths['html']}")


if __name__ == "__main__":
    main()
