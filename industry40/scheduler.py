"""APS-lite：下一班工单排产与顺序相关换型。

单机、无限产能、演示级 EDD 排产；不替代 APS/ERP，也不做优化求解。
"""
from __future__ import annotations

from dataclasses import dataclass


DEFAULT_ORDERS = [
    {"order_id": "WO-DEMO-002", "product": "PLATE-02", "qty": 1800, "due_min": 180, "priority": "HIGH"},
    {"order_id": "WO-DEMO-003", "product": "PLATE-01", "qty": 1500, "due_min": 300, "priority": "NORMAL"},
    {"order_id": "WO-DEMO-004", "product": "PLATE-03", "qty": 1200, "due_min": 420, "priority": "NORMAL"},
    {"order_id": "WO-DEMO-005", "product": "PLATE-02", "qty": 600, "due_min": 480, "priority": "LOW"},
]

CHANGEOVER_MIN = {
    ("PLATE-01", "PLATE-02"): 8,
    ("PLATE-01", "PLATE-03"): 6,
    ("PLATE-02", "PLATE-03"): 5,
}


def _changeover(prev_product: str | None, product: str) -> int:
    if not prev_product or prev_product == product:
        return 0
    return CHANGEOVER_MIN.get(tuple(sorted((prev_product, product))), 10)


@dataclass
class ScheduledOrder:
    sequence: int
    order_id: str
    product: str
    qty: int
    due_min: int
    priority: str
    changeover_min: int
    run_min: float
    changeover_start_min: float
    start_min: float
    end_min: float
    slack_min: float
    status: str
    on_time: bool

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def build_schedule(oee: dict, orders: list[dict] | None = None,
                   horizon_min: int = 480, initial_product: str = "PLATE-01") -> dict:
    """EDD 排序，按顺序相关换型计算单机排产。"""
    uph = float(oee.get("uph", 0) or 0)
    if uph <= 0:
        raise ValueError("UPH must be positive")
    pool = [dict(x) for x in (orders or DEFAULT_ORDERS)]
    pool.sort(key=lambda x: (x["due_min"], {"HIGH": 0, "NORMAL": 1, "LOW": 2}.get(x.get("priority", "NORMAL"), 9), x["order_id"]))

    rows: list[ScheduledOrder] = []
    cursor = 0.0
    prev_product = initial_product
    for i, item in enumerate(pool, 1):
        changeover = _changeover(prev_product, item["product"])
        start = cursor + changeover
        run = item["qty"] / uph * 60.0
        end = start + run
        slack = item["due_min"] - end
        status = "LATE" if slack < 0 else ("TIGHT" if slack < 15 else "PLANNED")
        rows.append(ScheduledOrder(
            sequence=i,
            order_id=item["order_id"],
            product=item["product"],
            qty=int(item["qty"]),
            due_min=int(item["due_min"]),
            priority=item.get("priority", "NORMAL"),
            changeover_min=changeover,
            run_min=round(run, 1),
            changeover_start_min=round(cursor, 1),
            start_min=round(start, 1),
            end_min=round(end, 1),
            slack_min=round(slack, 1),
            status=status,
            on_time=slack >= 0,
        ))
        cursor = end
        prev_product = item["product"]

    total_run = sum(x["qty"] / uph * 60.0 for x in pool)
    total_changeover = sum(x.changeover_min for x in rows)
    late = sum(not x.on_time for x in rows)
    return {
        "schema": "plc-scara/aps-lite/1.0",
        "plan_id": "APS-DEMO-01",
        "horizon_min": horizon_min,
        "rule": "EDD（最早交期优先）+ 顺序相关换型；单机、无限产能，不做优化求解",
        "uph": round(uph, 0),
        "initial_product": initial_product,
        "orders": [x.to_dict() for x in rows],
        "totals": {
            "orders": len(rows),
            "qty": sum(x.qty for x in rows),
            "run_min": round(total_run, 1),
            "changeover_min": total_changeover,
            "load_min": round(cursor, 1),
            "load_pct": round(cursor / horizon_min * 100, 1),
            "late_orders": late,
            "on_time_pct": round((len(rows) - late) / len(rows) * 100, 1) if rows else 0.0,
            "avg_slack_min": round(sum(x.slack_min for x in rows) / len(rows), 1) if rows else 0.0,
        },
        "boundaries": [
            "APS-lite 是演示排产，不是 APS/ERP；单机、无限产能、无物料约束。",
            "工单与交期是合成数据，不来自真实客户订单；换型时间是示例值。",
            "排产结果不回写 PLC，也不自动下达工单。",
        ],
    }
