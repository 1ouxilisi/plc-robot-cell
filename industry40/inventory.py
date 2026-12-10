"""MES-lite 物料台账：把物料呼叫、产出与返修整理成可核对的库存/缺口。

这是演示物料账，不是 ERP 库存模块。期初库存和安全库存是示例值；PLATE-01
的期初数按“已发料 = 已放料 + WIP”反推，使 A 箱收发货与工单能够对上。
"""
from __future__ import annotations


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def build_inventory(order: dict, material_calls: list[dict], quality: dict) -> dict:
    """构建两项演示物料台账：PLATE-01 与 PLATE-01-REWORK。"""
    planned = int(_num(order.get("planned_qty")))
    produced = int(_num(order.get("produced_qty")))
    wip = int(_num(order.get("wip_qty")))
    issued_raw = produced + wip

    raw_delivered = sum(
        int(_num(c.get("delivered_qty"))) for c in material_calls
        if c.get("material") == "PLATE-01"
    )
    raw_opening = max(0, issued_raw - raw_delivered)
    raw_on_hand = raw_opening + raw_delivered - issued_raw
    raw_safety = 36

    rework_receipts = int(_num(quality.get("rework_qty")))
    rework_demand = sum(
        int(_num(c.get("requested_qty"))) for c in material_calls
        if c.get("material") == "PLATE-01-REWORK" and c.get("status") == "OPEN"
    )
    rework_on_hand = rework_receipts
    rework_shortage = max(0, rework_demand - rework_on_hand)
    rework_safety = 5

    def status(on_hand: float, safety: float, shortage: float) -> str:
        if shortage > 0:
            return "SHORTAGE"
        if on_hand < safety:
            return "REORDER"
        return "OK"

    items = [
        {
            "material": "PLATE-01",
            "uom": "件",
            "opening_qty": raw_opening,
            "receipt_qty": raw_delivered,
            "issued_qty": issued_raw,
            "on_hand_qty": raw_on_hand,
            "safety_stock_qty": raw_safety,
            "open_demand_qty": 0,
            "shortage_qty": 0,
            "status": status(raw_on_hand, raw_safety, 0),
            "note": f"{issued_raw} = {produced} 已放料 + {wip} WIP；期初 {raw_opening} 为反推值",
        },
        {
            "material": "PLATE-01-REWORK",
            "uom": "件",
            "opening_qty": 0,
            "receipt_qty": rework_receipts,
            "issued_qty": 0,
            "on_hand_qty": rework_on_hand,
            "safety_stock_qty": rework_safety,
            "open_demand_qty": rework_demand,
            "shortage_qty": rework_shortage,
            "status": status(rework_on_hand, rework_safety, rework_shortage),
            "note": f"质量返修 {rework_receipts}，MC-004 申请 {rework_demand}，缺口 {rework_shortage}",
        },
    ]

    transactions = [
        {"material": "PLATE-01", "type": "OPENING", "ref": "DEMO-OPENING",
         "qty": raw_opening, "balance": raw_opening, "note": "演示期初，按物料平衡反推"},
        {"material": "PLATE-01", "type": "RECEIPT", "ref": "MC-001..003",
         "qty": raw_delivered, "balance": raw_opening + raw_delivered, "note": "3 次 A 箱交付"},
        {"material": "PLATE-01", "type": "ISSUE", "ref": f"{order.get('order_id', 'WO')}",
         "qty": -issued_raw, "balance": raw_on_hand, "note": "已放料 + WIP 领料"},
        {"material": "PLATE-01-REWORK", "type": "RECEIPT", "ref": "LOT-DEMO-001",
         "qty": rework_receipts, "balance": rework_on_hand, "note": "质量返修入库"},
    ]

    return {
        "schema": "plc-scara/mes-inventory/1.0",
        "items": items,
        "transactions": transactions,
        "kit": {
            "order_id": order.get("order_id", ""),
            "material": "PLATE-01",
            "required_qty": planned,
            "issued_qty": issued_raw,
            "wip_qty": wip,
            "status": "MATERIAL_ISSUED" if issued_raw >= planned else "SHORT",
            "note": f"{issued_raw} = {produced} 已放料 + {wip} WIP",
        },
        "totals": {
            "items": len(items),
            "reorder_items": sum(1 for x in items if x["status"] == "REORDER"),
            "shortage_items": sum(1 for x in items if x["status"] == "SHORTAGE"),
            "shortage_qty": sum(int(x["shortage_qty"]) for x in items),
        },
        "boundaries": [
            "演示物料账，不是 ERP 库存模块；没有采购在途、库位、批次成本和库存过账。",
            "PLATE-01 期初数与安全库存 36 为演示值，不是现场盘点或主数据；期初由物料平衡反推。",
            "返修料缺口 33 来自 MC-004 申请 36 与质量返修 3 的真实不平衡，不自动补账。",
        ],
    }
