"""OEE 损失树：把 600 s 日历时间拆成计划停机、可用率、性能、质量和有效时间。

这是时间账，不是财务成本；计划换箱单列，不计入 OEE 可用率损失。
"""
from __future__ import annotations


def build_oee_loss(result: dict) -> dict:
    """从一次仿真结果生成 OEE 时间损失树。"""
    time = result.get("time", {})
    oee = result.get("oee", {})
    counts = result.get("counts", {})

    calendar = float(time.get("total_s", 600.0))
    planned_stop = float(time.get("planned_stop_s", 0.0))
    planned_prod = calendar - planned_stop
    availability = float(oee.get("availability", 1.0))
    performance = float(oee.get("performance", 1.0))
    quality = float(oee.get("quality", 1.0))
    oee_ratio = float(oee.get("oee", availability * performance * quality))

    availability_loss = planned_prod * (1.0 - availability)
    performance_loss = planned_prod * availability * (1.0 - performance)
    quality_loss = planned_prod * availability * performance * (1.0 - quality)
    productive = planned_prod * oee_ratio

    items = [
        {
            "key": "planned_stop",
            "label": "计划停机",
            "category": "planned",
            "seconds": round(planned_stop, 2),
            "pct_calendar": round(planned_stop / calendar * 100, 1) if calendar else 0.0,
            "note": f"{counts.get('bin_changes', 0)} 次换箱 × 12 s；不计入 OEE 损失",
        },
        {
            "key": "availability",
            "label": "可用率损失",
            "category": "loss",
            "seconds": round(availability_loss, 2),
            "pct_calendar": round(availability_loss / calendar * 100, 1) if calendar else 0.0,
            "note": f"{counts.get('faults', 0)} 次故障，MTTR {result.get('faults', {}).get('mttr_s', 0):.2f} s",
        },
        {
            "key": "performance",
            "label": "性能损失",
            "category": "loss",
            "seconds": round(performance_loss, 2),
            "pct_calendar": round(performance_loss / calendar * 100, 1) if calendar else 0.0,
            "note": "节拍/微停损失，按理想节拍折算",
        },
        {
            "key": "quality",
            "label": "质量损失",
            "category": "loss",
            "seconds": round(quality_loss, 2),
            "pct_calendar": round(quality_loss / calendar * 100, 1) if calendar else 0.0,
            "note": f"{counts.get('rework', 0)} 返修 + {counts.get('scrap', 0)} 报废，按理想节拍折算",
        },
    ]
    productive = round(productive, 2)
    total = round(sum(x["seconds"] for x in items) + productive, 2)
    return {
        "schema": "plc-scara/oee-loss/1.0",
        "calendar_s": round(calendar, 2),
        "planned_stop_s": round(planned_stop, 2),
        "planned_production_s": round(planned_prod, 2),
        "items": items,
        "productive_s": productive,
        "productive_pct": round(productive / calendar * 100, 1) if calendar else 0.0,
        "oee_loss_s": round(availability_loss + performance_loss + quality_loss, 2),
        "total_accounted_s": total,
        "oee_pct": round(oee_ratio * 100, 1),
        "check_sum_s": round(planned_stop + availability_loss + performance_loss + quality_loss + productive, 2),
        "boundaries": [
            "损失时间按理想节拍折算，不是财务成本或工时系统。",
            "计划停机单列，不计入 OEE 可用率损失；OEE 由时间模型反算，和 result.json 对齐。",
            "这是仿真时间账，不是现场电表/工时/MES 的实际损失。",
        ],
    }
