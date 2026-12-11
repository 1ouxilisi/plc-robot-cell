"""双资源并行排产：同一订单池放到两个同构 SCARA 单元上。

这是规划层 what-if，不是现场设备改造：
- 单资源沿用订单换型的推荐方案；
- 双资源把订单整单分配到两个同构单元，枚举分配与各自顺序；
- 两台共享同一批物料，当前到料 1,500 套在 320 min 到；另做“预齐套”对照；
- 换型/首件由换型技师执行，默认 1 名，可切 2 名；
- 结果不回写 PLC，也不代表现场增加第二台机器人。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import (
    DEFAULT_CAPACITY,
    DEFAULT_CHANGEOVER_MATRIX,
    DEFAULT_MATERIAL,
    DEFAULT_ORDERS,
    PRODUCTS,
    MaterialReceipt,
    MaterialSpec,
    build_order_run,
    quality_breakdown,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "industry40"
BASE_UPH = 858.0
BASE_CYCLE_S = 3.55
PERFORMANCE = 0.976
KITTED_OPENING_QTY = 6000


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass(frozen=True)
class ResourceSpec:
    resource_id: str
    label: str
    initial_product: str = "PLATE-02"


RESOURCES = (
    ResourceSpec("CELL-01", "SCARA 单元 1", "PLATE-02"),
    ResourceSpec("CELL-02", "SCARA 单元 2", "PLATE-02"),
)


class _SharedMaterial:
    """两台设备共用同一批通用料，按生产开始时刻扣账。"""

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


def _pick_plan(doc: dict) -> dict:
    return next((p for p in doc["plans"] if p["name"] == doc["recommended"]), doc["plans"][0])


def _run_order(order: dict) -> tuple[float, float]:
    product = PRODUCTS[order["product"]]
    uph = product.uph(BASE_UPH, BASE_CYCLE_S)
    return float(order["qty"]) / uph * 60.0, uph


def _simulate(sequences: list[list[dict]], material_spec: MaterialSpec,
              operators: int = 1) -> dict | None:
    """按资源顺序表模拟：换型技师共享，生产可并行，物料共享。"""
    states = []
    for i, sequence in enumerate(sequences):
        spec = RESOURCES[i]
        states.append({
            "resource_id": spec.resource_id,
            "label": spec.label,
            "initial_product": spec.initial_product,
            "sequence": [o["order_id"] for o in sequence],
            "orders": sequence,
            "idx": 0,
            "free_at": 0.0,
            "product": spec.initial_product,
            "rows": [],
        })
    tech_free = [0.0] * max(1, int(operators))
    material = _SharedMaterial(material_spec)
    max_rounds = sum(len(s["orders"]) for s in states) + 1
    rounds = 0
    while any(s["idx"] < len(s["orders"]) for s in states):
        rounds += 1
        if rounds > max_rounds:
            raise RuntimeError("并行排产没有收敛")
        candidates = [s for s in states if s["idx"] < len(s["orders"])]
        state = min(candidates, key=lambda s: (s["free_at"], states.index(s)))
        order = state["orders"][state["idx"]]
        product = PRODUCTS[order["product"]]
        setup = DEFAULT_CHANGEOVER_MATRIX.minutes(state["product"], product.product_id)
        tech_index = min(range(len(tech_free)), key=lambda i: tech_free[i])
        setup_start = max(state["free_at"], tech_free[tech_index])
        tech_wait = max(0.0, setup_start - state["free_at"])
        setup_end = setup_start + setup
        tech_free[tech_index] = setup_end
        run_min, uph = _run_order(order)
        required = int(round(float(order["qty"]) * material.spec.usage_per_piece))
        ready, wait, shortage, lots = material.ready_time(required, setup_end)
        if shortage > 0:
            return None
        start = max(setup_end, ready)
        end = start + run_min
        material.consume(required)
        quality = quality_breakdown(int(order["qty"]), product, setup)
        late = max(0.0, end - float(order["due_min"]))
        availability = run_min / (run_min + setup) if (run_min + setup) else 0.0
        oee = availability * PERFORMANCE * (quality["good"] / float(order["qty"]))
        state["rows"].append({
            "resource_id": state["resource_id"],
            "resource_label": state["label"],
            "sequence": state["idx"] + 1,
            "order_id": order["order_id"],
            "product": product.product_id,
            "product_name": product.name,
            "qty": int(order["qty"]),
            "due_min": int(order["due_min"]),
            "priority": order.get("priority", "NORMAL"),
            "changeover_from": state["product"],
            "changeover_min": setup,
            "run_min": round(run_min, 1),
            "material_required": required,
            "material_ready_min": round(ready, 1),
            "material_wait_min": round(wait, 1),
            "material_shortage_qty": shortage,
            "material_status": "WAIT" if wait > 0 else "READY",
            "material_receipts": ",".join(lots),
            "material_on_hand_after": material.on_hand,
            "setup_wait_for_technician_min": round(tech_wait, 1),
            "start_min": round(start, 1),
            "end_min": round(end, 1),
            "late_min": round(late, 1),
            "uph": round(uph, 0),
            "good": quality["good"],
            "rework": quality["rework"],
            "scrap": quality["scrap"],
            "fpy_pct": round(quality["good"] / float(order["qty"]) * 100.0, 1),
            "oee_pct": round(oee * 100.0, 1),
            "energy_kwh": round(float(order["qty"]) * product.energy_kwh_per_piece
                                + (0.02 if setup else 0.0), 4),
            "status": "LATE" if late > 0 else ("TIGHT" if float(order["due_min"]) - end < 15 else "PLANNED"),
        })
        state["free_at"] = end
        state["product"] = product.product_id
        state["idx"] += 1

    rows = [row for state in states for row in state["rows"]]
    wall_clock = max((r["end_min"] for r in rows), default=0.0)
    setup_min = sum(r["changeover_min"] for r in rows)
    run_min = sum(r["run_min"] for r in rows)
    load_min = setup_min + run_min
    available_min = DEFAULT_CAPACITY.available_min * len(states)
    late_orders = sum(1 for r in rows if r["late_min"] > 0)
    late_min = sum(r["late_min"] for r in rows)
    total_qty = sum(r["qty"] for r in rows)
    total_good = sum(r["good"] for r in rows)
    total_rework = sum(r["rework"] for r in rows)
    total_scrap = sum(r["scrap"] for r in rows)
    weighted_oee = (sum(r["oee_pct"] * r["run_min"] for r in rows) / run_min
                    if run_min else 0.0)
    resource_plans = []
    for state in states:
        busy = sum(r["changeover_min"] + r["run_min"] for r in state["rows"])
        resource_plans.append({
            "resource_id": state["resource_id"],
            "label": state["label"],
            "initial_product": state["initial_product"],
            "sequence": state["sequence"],
            "rows": state["rows"],
            "totals": {
                "orders": len(state["rows"]),
                "qty": sum(r["qty"] for r in state["rows"]),
                "setup_min": round(sum(r["changeover_min"] for r in state["rows"]), 1),
                "run_min": round(sum(r["run_min"] for r in state["rows"]), 1),
                "busy_min": round(busy, 1),
                "end_min": round(max((r["end_min"] for r in state["rows"]), default=0.0), 1),
                "utilization_pct": round(busy / wall_clock * 100.0, 1) if wall_clock else 0.0,
            },
        })
    return {
        "rows": rows,
        "resources": resource_plans,
        "totals": {
            "orders": len(rows),
            "qty": total_qty,
            "setup_min": round(setup_min, 1),
            "run_min": round(run_min, 1),
            "load_min": round(load_min, 1),
            "capacity_min": available_min,
            "capacity_used_pct": round(load_min / available_min * 100.0, 1) if available_min else 0.0,
            "wall_clock_min": round(wall_clock, 1),
            "late_orders": late_orders,
            "late_min": round(late_min, 1),
            "good": total_good,
            "rework": total_rework,
            "scrap": total_scrap,
            "fpy_pct": round(total_good / total_qty * 100.0, 1) if total_qty else 0.0,
            "oee_pct": round(weighted_oee, 1),
            "material_wait_min": round(sum(r["material_wait_min"] for r in rows), 1),
            "material_wait_orders": sum(1 for r in rows if r["material_wait_min"] > 0),
            "technician_wait_min": round(sum(r["setup_wait_for_technician_min"] for r in rows), 1),
            "calendar_overflow": wall_clock > DEFAULT_CAPACITY.available_min,
            "feasible": load_min <= available_min,
            "energy_kwh": round(sum(r["energy_kwh"] for r in rows), 4),
        },
    }


def _sequences_for_assignment(orders: list[dict], subset: int) -> tuple[list[dict], list[dict]]:
    left = [orders[i] for i in range(len(orders)) if subset & (1 << i)]
    right = [orders[i] for i in range(len(orders)) if not (subset & (1 << i))]
    return left, right


def _best_parallel(orders: list[dict], material: MaterialSpec, operators: int) -> dict | None:
    best = None
    for subset in range(1 << len(orders)):
        left, right = _sequences_for_assignment(orders, subset)
        for left_seq in itertools.permutations(left):
            for right_seq in itertools.permutations(right):
                sim = _simulate([list(left_seq), list(right_seq)], material, operators)
                if sim is None:
                    continue
                key = (
                    0 if not sim["totals"]["calendar_overflow"] else 1,
                    sim["totals"]["late_orders"],
                    sim["totals"]["late_min"],
                    sim["totals"]["wall_clock_min"],
                    sim["totals"]["setup_min"],
                    sim["totals"]["material_wait_min"],
                    sim["totals"]["technician_wait_min"],
                )
                if best is None or key < best[0]:
                    best = (key, sim)
    return best[1] if best else None


def _plan(name: str, label: str, mode: str, sim: dict) -> dict:
    return {
        "name": name,
        "label": label,
        "mode": mode,
        "resources": len(sim["resources"]) if mode == "parallel" else 1,
        "resource_plans": sim["resources"] if mode == "parallel" else [],
        "rows": sim["rows"],
        "totals": sim["totals"],
    }


def _single_plan(doc: dict, name: str, label: str) -> dict:
    plan = _pick_plan(doc)
    return {
        "name": name,
        "label": label,
        "mode": "single",
        "resources": 1,
        "resource_plans": [],
        "rows": plan["rows"],
        "totals": plan["totals"],
    }


def build_parallel_order_run(base_uph: float = BASE_UPH,
                             base_cycle_s: float = BASE_CYCLE_S,
                             operators: int = 1) -> dict:
    global BASE_UPH, BASE_CYCLE_S
    BASE_UPH, BASE_CYCLE_S = float(base_uph), float(base_cycle_s)
    orders = [dict(x) for x in DEFAULT_ORDERS]
    single_current_doc = build_order_run(base_uph=BASE_UPH, base_cycle_s=BASE_CYCLE_S,
                                         material=DEFAULT_MATERIAL)
    kitted_material = replace(DEFAULT_MATERIAL, opening_qty=KITTED_OPENING_QTY,
                              receipts=())
    single_kitted_doc = build_order_run(base_uph=BASE_UPH, base_cycle_s=BASE_CYCLE_S,
                                        material=kitted_material)
    parallel_current = _best_parallel(orders, DEFAULT_MATERIAL, operators)
    parallel_kitted = _best_parallel(orders, kitted_material, operators)
    if parallel_current is None or parallel_kitted is None:
        raise RuntimeError("双资源排产不可行")
    two_op = _best_parallel(orders, kitted_material, 2)
    single_current = _single_plan(single_current_doc, "single_current", "单资源 · 当前物料")
    single_kitted = _single_plan(single_kitted_doc, "single_kitted", "单资源 · 预齐套")
    plans = [
        single_current,
        _plan("parallel_current", "双资源 · 当前物料", "parallel", parallel_current),
        single_kitted,
        _plan("parallel_kitted", "双资源 · 预齐套", "parallel", parallel_kitted),
    ]
    by_name = {p["name"]: p for p in plans}
    compare = {
        "single_current_end": single_current["totals"]["wall_clock_min"],
        "parallel_current_end": by_name["parallel_current"]["totals"]["wall_clock_min"],
        "single_kitted_end": single_kitted["totals"]["wall_clock_min"],
        "parallel_kitted_end": by_name["parallel_kitted"]["totals"]["wall_clock_min"],
        "current_gain_min": round(single_current["totals"]["wall_clock_min"]
                                  - by_name["parallel_current"]["totals"]["wall_clock_min"], 1),
        "kitted_gain_min": round(single_kitted["totals"]["wall_clock_min"]
                                 - by_name["parallel_kitted"]["totals"]["wall_clock_min"], 1),
        "single_current_material_wait": single_current["totals"]["material_wait_min"],
        "parallel_current_material_wait": by_name["parallel_current"]["totals"]["material_wait_min"],
        "single_kitted_material_wait": single_kitted["totals"]["material_wait_min"],
        "parallel_kitted_material_wait": by_name["parallel_kitted"]["totals"]["material_wait_min"],
        "parallel_current_setup": by_name["parallel_current"]["totals"]["setup_min"],
        "parallel_kitted_setup": by_name["parallel_kitted"]["totals"]["setup_min"],
        "parallel_kitted_technician_wait": by_name["parallel_kitted"]["totals"]["technician_wait_min"],
        "two_technician_kitted_end": two_op["totals"]["wall_clock_min"] if two_op else None,
        "one_technician_kitted_end": by_name["parallel_kitted"]["totals"]["wall_clock_min"],
        "finding": (
            "当前物料下，双资源被 320 min 到料门挡住，末单与单资源同为 400 min 左右；"
            "预齐套后双资源才把末单压到 196 min 左右。"
        ),
    }
    return {
        "schema": "plc-scara/order-run-parallel/1.0",
        "generated_at": _now(),
        "positioning": (
            "双资源并行排产 what-if：同一订单池整单分配到两个同构 SCARA 单元；"
            "共享物料与换型技师；不是现场设备改造，不回写 PLC。"
        ),
        "resources": [r.__dict__ for r in RESOURCES],
        "staffing": {
            "changeover_technicians": int(operators),
            "two_technician_kitted_end": compare["two_technician_kitted_end"],
            "one_technician_kitted_end": compare["one_technician_kitted_end"],
            "note": "换型/首件由技师执行；第二名技师不改变当前订单集的 makespan，瓶颈不在换型人力。",
        },
        "material": {
            "current": DEFAULT_MATERIAL.to_dict(),
            "kitted": kitted_material.to_dict(),
        },
        "plans": plans,
        "comparison": compare,
        "recommended_reading": "material_before_capacity",
    }


def write_parallel_order_run(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                             stem: str = "order_run_parallel") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    fields = ["plan", "mode", "resource_id", "sequence", "order_id", "product", "qty",
              "due_min", "changeover_from", "changeover_min", "run_min",
              "material_wait_min", "setup_wait_for_technician_min",
              "start_min", "end_min", "late_min", "fpy_pct", "oee_pct", "energy_kwh", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            if plan["mode"] != "parallel":
                continue
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"], "mode": plan["mode"],
                                 **{k: row.get(k) for k in fields if k not in {"plan", "mode"}}})

    c = doc["comparison"]
    cards = f"""
<div class="cards">
<div class="card"><div class="k">SINGLE / 单资源当前物料</div><div class="v">{c['single_current_end']:.1f} min</div>
<div class="s">物料等待 {c['single_current_material_wait']:.1f} min · 0 延期 · 1 台</div></div>
<div class="card"><div class="k">DUAL / 双资源当前物料</div><div class="v">{c['parallel_current_end']:.1f} min</div>
<div class="s">物料等待 {c['parallel_current_material_wait']:.1f} min · 改善 {c['current_gain_min']:.1f} min · 2 台</div></div>
<div class="card"><div class="k">DUAL / 双资源预齐套</div><div class="v">{c['parallel_kitted_end']:.1f} min</div>
<div class="s">改善 {c['kitted_gain_min']:.1f} min · 换型 {c['parallel_kitted_setup']:.0f} min</div></div>
</div>"""
    plan_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['resources']}</td>"
        f"<td>{p['totals']['setup_min']:.0f}</td><td>{p['totals']['material_wait_min']:.1f}</td>"
        f"<td>{p['totals']['wall_clock_min']:.1f}</td>"
        f"<td>{p['totals']['late_orders']} / {p['totals']['late_min']:.1f}</td>"
        f"<td>{p['totals']['oee_pct']:.1f}%</td></tr>"
        for p in doc["plans"])
    resource_rows = []
    for p in doc["plans"]:
        if p["mode"] != "parallel":
            continue
        for r in p["resource_plans"]:
            resource_rows.append(
                f"<tr><td>{html.escape(p['label'])}</td><td>{html.escape(r['label'] + ' · ' + r['resource_id'])}</td>"
                f"<td>{' → '.join(x.replace('WO-DEMO-', '') for x in r['sequence'])}</td>"
                f"<td>{r['totals']['end_min']:.1f}</td>"
                f"<td>{r['totals']['utilization_pct']:.1f}%</td></tr>")
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>双资源并行 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>双资源并行 · 设备并行不等于交付提前</h1>
<div class="sub">两个同构 SCARA 单元 · 订单整单分配 · 共享物料与换型技师 · 合成 planning what-if</div>
{cards}
<table><tr><th>方案</th><th>资源数</th><th>换型 min</th><th>物料等待</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<h2>双资源内部分配</h2>
<table><tr><th>方案</th><th>资源</th><th>订单顺序</th><th>资源结束</th><th>忙碌占比</th></tr>{''.join(resource_rows)}</table>
<p class="note">读数：当前物料下，双资源被 320 min 到料门挡住，末单仍约 {c['parallel_current_end']:.1f} min；预齐套后双资源末单约 {c['parallel_kitted_end']:.1f} min，较单资源预齐套节省 {c['kitted_gain_min']:.1f} min。换型技师从 1 名加到 2 名，预齐套末单仍为 {c['two_technician_kitted_end']:.1f} min，当前瓶颈不是换型人力。结果不回写 PLC，也不代表现场增加第二台机器人。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="双资源并行排产 what-if")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--operators", type=int, default=1, choices=[1, 2])
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_parallel_order_run(operators=args.operators)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_parallel_order_run(doc, out)
    c = doc["comparison"]
    print(f"[parallel] single_current={c['single_current_end']} min  "
          f"parallel_current={c['parallel_current_end']} min  gain={c['current_gain_min']} min")
    print(f"  single_kitted={c['single_kitted_end']} min  parallel_kitted={c['parallel_kitted_end']} min  "
          f"gain={c['kitted_gain_min']} min")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
