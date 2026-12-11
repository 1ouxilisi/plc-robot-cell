"""订单驱动的换型排产：从客户订单到可执行换型序列。

这是工业 4.0 升级的第二个纵向切片，定位在 ISA-95 L3 的“订单 → 工艺路线 →
换型 → 班次 KPI”之间，不修改 PLC 控制逻辑，也不声称真实产线的几何/工艺仿真。

模型边界：
- 单机、无限产能、单班 480 min；
- 产品变体差异体现在节拍、缺陷率、返修/报废比例与单位能耗；
- 换型时间来自顺序相关矩阵，换型首件按固定 scrap 计入质量损失；
- 结果用于比较 EDD、换型优先、交期+换型平衡三种序列，不替代 APS/ERP。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from analysis.run_scenarios import SCENARIOS

from .scheduler import CHANGEOVER_MIN, DEFAULT_ORDERS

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


def _changeover_min(prev_product: str | None, product: str) -> int:
    if not prev_product or prev_product == product:
        return 0
    return CHANGEOVER_MIN.get(tuple(sorted((prev_product, product))), 10)


def _sequence_plan(name: str, label: str, sequence: list[dict],
                   base_uph: float, base_cycle_s: float,
                   performance: float, initial_product: str) -> dict:
    """按给定订单顺序计算换型、运行、质量、能耗与订单段 OEE。"""
    rows: list[dict] = []
    cursor = 0.0
    prev = initial_product
    for idx, order in enumerate(sequence, 1):
        product = PRODUCTS[order["product"]]
        setup = _changeover_min(prev, product.product_id)
        uph = product.uph(base_uph, base_cycle_s)
        run = float(order["qty"]) / uph * 60.0
        start = cursor + setup
        end = start + run
        due = float(order["due_min"])
        late = max(0.0, end - due)

        ng = float(order["qty"]) * product.defect_rate
        base_good = float(order["qty"]) - ng
        rework = int(round(ng * product.rework_share))
        scrap = int(round(ng - rework)) + (product.setup_scrap_pcs if setup else 0)
        good = max(0, int(round(base_good)) - (product.setup_scrap_pcs if setup else 0))
        if good + rework + scrap != int(order["qty"]):
            # 只做整数舍入校正，保持“产出 = 良品 + 返修 + 报废”。
            good = int(order["qty"]) - rework - scrap
        quality = good / float(order["qty"]) if order["qty"] else 0.0
        availability = run / (run + setup) if (run + setup) else 0.0
        oee = availability * performance * quality
        energy = (float(order["qty"]) * product.energy_kwh_per_piece
                  + (0.02 if setup else 0.0))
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
    late_orders = sum(1 for x in rows if x["late_min"] > 0)
    late_min = sum(x["late_min"] for x in rows)
    energy = sum(x["energy_kwh"] for x in rows)
    weighted_oee = (sum(x["oee_pct"] * x["run_min"] for x in rows) / run_min
                    if run_min else 0.0)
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
            "load_min": round(setup_min + run_min, 1),
            "setup_ratio_pct": round(setup_min / (setup_min + run_min) * 100.0, 1)
            if (setup_min + run_min) else 0.0,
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


def _score(plan: dict) -> float:
    """平衡分：先保交期，再看换型时间，最后看 OEE。"""
    t = plan["totals"]
    return (t["late_orders"] * 10000.0 + t["late_min"] * 100.0
            + t["setup_min"] * 2.0 + (100.0 - t["oee_pct"]) * 10.0)


def build_order_run(base_uph: float = 858.0, base_cycle_s: float = 3.55,
                    performance: float = 0.976,
                    initial_product: str = "PLATE-02",
                    orders: list[dict] | None = None) -> dict:
    """枚举订单序列，输出 EDD、换型优先、交期+换型平衡三种方案。"""
    pool = [dict(x) for x in (orders or DEFAULT_ORDERS)]
    edd_sequence = sorted(
        pool,
        key=lambda x: (x["due_min"], {"HIGH": 0, "NORMAL": 1, "LOW": 2}.get(
            x.get("priority", "NORMAL"), 9), x["order_id"]),
    )

    plans: list[dict] = [
        _sequence_plan("edd", "EDD（交期优先）", edd_sequence,
                       base_uph, base_cycle_s, performance, initial_product)
    ]
    candidates = []
    for perm in itertools.permutations(pool):
        plan = _sequence_plan("candidate", "候选", list(perm),
                              base_uph, base_cycle_s, performance, initial_product)
        candidates.append(plan)

    setup_best = min(candidates, key=lambda p: (
        p["totals"]["setup_min"], p["totals"]["late_orders"],
        p["totals"]["late_min"], p["totals"]["load_min"]))
    balanced_best = min(candidates, key=_score)
    for name, label, src in [
        ("setup_min", "换型优先", setup_best),
        ("balanced", "交期 + 换型平衡", balanced_best),
    ]:
        plans.append(_sequence_plan(name, label, [
            next(o for o in pool if o["order_id"] == oid) for oid in src["sequence"]
        ], base_uph, base_cycle_s, performance, initial_product))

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

    best_setup = min(unique, key=lambda p: p["totals"]["setup_min"])
    best_oee = max(unique, key=lambda p: p["totals"]["oee_pct"])
    edd = next(p for p in unique if p["name"] == "edd")
    recommended_plan = next(p for p in unique if p["name"] == recommended)
    balanced_plan = next((p for p in unique if p["name"] == "balanced"), None)
    setup_only_plan = next((p for p in unique if p["name"] == "setup_min"), None)
    return {
        "schema": "plc-scara/order-run/1.0",
        "generated_at": _now(),
        "positioning": "订单驱动的换型排产演示；单机、无限产能、合成订单，不是 APS/ERP 交付。",
        "baseline": {
            "uph": round(base_uph, 0),
            "cycle_p50_s": base_cycle_s,
            "performance": performance,
            "initial_product": initial_product,
            "initial_product_note": "假设上一班末件为 PLATE-02（与 WO-DEMO-005 同族），用于演示同族连排；不是 baseline 仿真的末件。",
        },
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
            "setup_saving_vs_edd": round(
                edd["totals"]["setup_min"] - recommended_plan["totals"]["setup_min"], 1),
            "setup_only_saving_vs_edd": round(
                edd["totals"]["setup_min"] - setup_only_plan["totals"]["setup_min"], 1)
            if setup_only_plan else 0.0,
        },
        "boundaries": [
            "单机、无限产能、单班 480 min；不建模设备并行、物料约束与人员班次。",
            "产品变体差异是节拍/质量/能耗代理，不是几何、夹具或焊点的物理仿真。",
            "换型时间是示例矩阵；首件 scrap 按固定件数计，不替代试模/首件检验。",
            "排产结果不回写 PLC，也不自动下达工单；用于比较序列和展示数字线程。",
        ],
    }


def _selected_plan(doc: dict) -> dict:
    return next(p for p in doc["plans"] if p["name"] == doc["recommended"])


def write_order_run(doc: dict, out_dir: str | Path = DEFAULT_OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "order_run.json"
    csv_path = out / "order_run.csv"
    html_path = out / "order_run.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    selected = _selected_plan(doc)
    fields = ["sequence", "order_id", "product", "product_name", "qty", "due_min",
              "priority", "changeover_from", "changeover_min", "run_min", "start_min",
              "end_min", "late_min", "uph", "good", "rework", "scrap", "fpy_pct",
              "oee_pct", "energy_kwh", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected["rows"])

    cards = []
    for plan in doc["plans"]:
        t = plan["totals"]
        active = " active" if plan["name"] == doc["recommended"] else ""
        cards.append(
            f"<div class='card{active}'><div class='k'>{html.escape(plan['label'])}</div>"
            f"<div class='v'>{t['setup_min']:.0f} min</div>"
            f"<div class='m'>换型 · 延期 {t['late_orders']} 单 · OEE {t['oee_pct']:.1f}%</div></div>"
        )
    rows = []
    for r in selected["rows"]:
        rows.append(
            "<tr>"
            f"<td>{r['sequence']}</td><td>{html.escape(r['order_id'])}</td>"
            f"<td>{html.escape(r['product'])}</td><td>{r['qty']}</td>"
            f"<td>{r['changeover_min']}</td><td>{r['run_min']:.1f}</td>"
            f"<td>{r['end_min']:.1f}</td><td>{r['late_min']:.1f}</td>"
            f"<td>{r['fpy_pct']:.1f}%</td><td>{r['oee_pct']:.1f}%</td>"
            f"<td>{r['energy_kwh']:.3f}</td><td>{html.escape(r['status'])}</td>"
            "</tr>"
        )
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
<p class="sub">从客户订单到产品变体、换型矩阵、班次 KPI 的可执行数字线程 · SIMULATION ONLY<br>
初始产品 {html.escape(doc['baseline']['initial_product'])}（假设上一班末件同族）</p>
<div class="cards">{''.join(cards)}</div>
<p class="sub">推荐方案：<b>{html.escape(selected['label'])}</b> · 总换型 {t['setup_min']:.1f} min · 负荷 {t['load_min']:.1f} min · 延期 {t['late_orders']} 单 · 加权 OEE {t['oee_pct']:.1f}%</p>
<table><thead><tr><th>#</th><th>订单</th><th>产品</th><th>数量</th><th>换型 min</th>
<th>运行 min</th><th>结束 min</th><th>延期 min</th><th>FPY</th><th>OEE</th><th>kWh</th><th>状态</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p class="note">边界：单机、无限产能、合成订单；变体差异为节拍/质量/能耗代理，不是几何或工艺仿真；
换型首件按固定 scrap 计；结果不回写 PLC，也不替代 APS/ERP。</p>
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
    doc = build_order_run(base_uph=base_uph, base_cycle_s=base_cycle,
                          initial_product=args.initial_product)
    paths = write_order_run(doc, out_dir)
    selected = _selected_plan(doc)
    t = selected["totals"]
    print(f"[order-run] recommended={doc['recommended']} label={selected['label']}")
    print(f"  orders={t['orders']} qty={t['qty']} setup={t['setup_min']} min "
          f"load={t['load_min']} min late={t['late_orders']} "
          f"oee={t['oee_pct']}% fpy={t['fpy_pct']}% energy={t['energy_kwh']} kWh")
    print(f"  json={paths['json']}")
    print(f"  html={paths['html']}")


if __name__ == "__main__":
    main()
