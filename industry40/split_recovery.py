"""拆批恢复：把 450 件急单摊到两条资源上，逼近“无故障”的交期。

口径：
- 沿用 `common_scope` 的三种范围：网络 25 min、电源 25+5 min、夹具 25 min（仅 PLATE-01）；
- 在固定/改派/预告预留之外，增加第四种动作“拆批”：按 10 件批次粒度，把急单分到 CELL-01/CELL-02；
- 拆批比例在 10%–90% 之间寻优，目标是延期最少、其次末单最早；
- 每台设备只承担自己在范围影响后的剩余序列；同一产品接续不重复换型；
- 结果不回写 PLC，不是实际拆批承诺。
"""
from __future__ import annotations

import argparse
import copy
import csv
import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .common_cause import _reserve_rows
from .common_scope import SCOPES, _reroute_rows, _scope_rows
from .order_run import DEFAULT_CHANGEOVER_MATRIX
from .order_run_parallel import DEFAULT_OUT
from .recovery_matrix import _base_rush_rows, _entry, _reserve_scoped
from .rush_order import RUSH_ORDER
from .rush_disruption import _plan, _retime

LOT_STEP = 10
MIN_SHARE = 0.10
MAX_SHARE = 0.90
SWEEP_SHARES = tuple(round(0.1 * i, 1) for i in range(1, 10))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _cell_state(rows: list[dict], rid: str) -> tuple[float, str, int]:
    own = sorted((copy.deepcopy(r) for r in rows if r["resource_id"] == rid),
                 key=lambda r: r["start_min"])
    if not own:
        return 0.0, "PLATE-02", 0
    last = own[-1]
    return float(last["end_min"]), last["product"], len(own)


def _split_row(row: dict, rid: str, qty: int, start: float, setup: float,
               product_from: str, part: str, share: float) -> dict:
    out = copy.deepcopy(row)
    total_qty = int(row["qty"])
    ratio = qty / total_qty
    out.update({
        "resource_id": rid,
        "resource_label": "SCARA 单元 1" if rid == "CELL-01" else "SCARA 单元 2",
        "qty": qty,
        "material_required": qty,
        "run_min": round(float(row["run_min"]) * ratio, 1),
        "changeover_from": product_from,
        "changeover_min": round(setup, 1),
        "start_min": round(start, 1),
        "end_min": round(start + float(row["run_min"]) * ratio, 1),
        "good": round(int(row["good"]) * ratio),
        "rework": round(int(row["rework"]) * ratio),
        "scrap": round(int(row["scrap"]) * ratio),
        "energy_kwh": round(float(row["energy_kwh"]) * ratio, 4),
        "split_group": str(row["order_id"]),
        "split_part": part,
        "split_share": round(share, 3),
        "rush_inserted": True,
    })
    out["late_min"] = round(max(0.0, out["end_min"] - float(out["due_min"])), 1)
    out["status"] = "LATE" if out["late_min"] > 0 else (
        "TIGHT" if float(out["due_min"]) - out["end_min"] < 15 else "PLANNED")
    out["fpy_pct"] = round(out["good"] / qty * 100.0, 1) if qty else 0.0
    return out


def _split_rows(base_rows: list[dict], scope: dict, share: float | None = None,
                overhead_min: float = 0.0) -> tuple[list[dict], dict]:
    """按比例拆急单；share 为 CELL-01 承担的件数比例。"""
    faulted = _scope_rows(base_rows, scope)
    rush_row = next(r for r in faulted if r["order_id"] == RUSH_ORDER["order_id"])
    without = [r for r in faulted if r["order_id"] != RUSH_ORDER["order_id"]]
    end1, from1, n1 = _cell_state(without, "CELL-01")
    end2, from2, n2 = _cell_state(without, "CELL-02")
    setup1 = DEFAULT_CHANGEOVER_MATRIX.minutes(from1, RUSH_ORDER["product"])
    setup2 = DEFAULT_CHANGEOVER_MATRIX.minutes(from2, RUSH_ORDER["product"])
    total = int(RUSH_ORDER["qty"])
    lo = int(math.ceil(total * MIN_SHARE / LOT_STEP)) * LOT_STEP
    hi = int(total * MAX_SHARE / LOT_STEP) * LOT_STEP

    def evaluate(q1: int) -> tuple[float, float, float]:
        q1 = max(LOT_STEP, min(total - LOT_STEP, int(round(q1 / LOT_STEP)) * LOT_STEP))
        r1 = float(rush_row["run_min"]) * q1 / total
        r2 = float(rush_row["run_min"]) - r1
        e1 = end1 + setup1 + r1
        e2 = end2 + setup2 + r2
        late = max(0.0, e1 - float(rush_row["due_min"])) + max(0.0, e2 - float(rush_row["due_min"]))
        return max(e1, e2), late, q1

    if share is None:
        best = None
        for q1 in range(lo, hi + 1, LOT_STEP):
            makespan, late, q = evaluate(q1)
            key = (round(late, 1), round(makespan, 1), abs(q - total / 2))
            if best is None or key < best[0]:
                best = (key, q, makespan, late)
        _, q1, _, _ = best
    else:
        q1 = int(round(total * share / LOT_STEP)) * LOT_STEP
        q1 = max(lo, min(hi, q1))
    q2 = total - q1
    actual = q1 / total
    r1 = round(float(rush_row["run_min"]) * q1 / total, 1)
    r2 = round(float(rush_row["run_min"]) - r1, 1)
    start1 = end1 + setup1 + float(overhead_min)
    start2 = end2 + setup2 + float(overhead_min)
    row1 = _split_row(rush_row, "CELL-01", q1, start1, setup1, from1, "A", actual)
    row2 = _split_row(rush_row, "CELL-02", q2, start2, setup2, from2, "B", 1 - actual)
    row1["sequence"] = n1 + 1
    row2["sequence"] = n2 + 1
    row1["run_min"], row2["run_min"] = r1, r2
    row1["end_min"] = round(start1 + r1, 1)
    row2["end_min"] = round(start2 + r2, 1)
    for row in (row1, row2):
        row["late_min"] = round(max(0.0, row["end_min"] - float(row["due_min"])), 1)
        row["status"] = "LATE" if row["late_min"] > 0 else (
            "TIGHT" if float(row["due_min"]) - row["end_min"] < 15 else "PLANNED")
    detail = {
        "share_cell1": round(actual, 3),
        "qty_cell1": q1,
        "qty_cell2": q2,
        "cell1_start": round(start1, 1),
        "cell1_end": round(row1["end_min"], 1),
        "cell2_start": round(start2, 1),
        "cell2_end": round(row2["end_min"], 1),
        "setup_cell1": round(setup1, 1),
        "setup_cell2": round(setup2, 1),
        "overhead_min": round(float(overhead_min), 1),
        "makespan_min": round(max(row1["end_min"], row2["end_min"]), 1),
        "late_min": round(row1["late_min"] + row2["late_min"], 1),
    }
    rows = sorted(without + [row1, row2], key=lambda r: (r["resource_id"], r["start_min"]))
    return rows, detail


def build_split_recovery(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    baseline = _plan("split_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    plans = [baseline]
    matrix = []
    split_details = []
    sweep = []
    for sc in SCOPES:
        fixed = _plan(f"{sc['name']}_fixed", f"{sc['label']} · 固定派工",
                      _scope_rows(base_rows, sc), 2, "故障后急单继续排原资源。")
        reroute = _plan(f"{sc['name']}_reroute", f"{sc['label']} · 改派 CELL-02",
                        _reroute_rows(_scope_rows(base_rows, sc)), 2, "故障后急单改派到另一台。")
        reserve = _plan(f"{sc['name']}_reserve", f"{sc['label']} · 预告预留 CELL-02",
                        _reserve_scoped(base_rows, sc), 2, "90 min 预告，CELL-02 预留窗口先做急单。")
        split_rows, detail = _split_rows(base_rows, sc)
        split = _plan(f"{sc['name']}_split", f"{sc['label']} · 拆批",
                      split_rows, 2, "按 10 件粒度拆到两台，按交期优先寻优。")
        # 拆批把一个订单分成两行，订单数与延期单数仍按 order_id 去重。
        split["totals"]["orders"] = len({r["order_id"] for r in split_rows})
        split["totals"]["late_orders"] = len({r["order_id"] for r in split_rows if r["late_min"] > 0})
        plans += [fixed, reroute, reserve, split]
        matrix += [_entry(sc, "fixed", fixed), _entry(sc, "reroute", reroute),
                   _entry(sc, "reserve", reserve), _entry(sc, "split", split)]
        for item in matrix[-4:]:
            if item["action"] == "split":
                item["action_label"] = "拆批（10 件粒度）"
        detail["scope"] = sc["name"]
        detail["scope_label"] = sc["label"]
        detail["makespan_min"] = split["totals"]["wall_clock_min"]
        detail["late_orders"] = split["totals"]["late_orders"]
        split_details.append(detail)
        for share in SWEEP_SHARES:
            rows, d = _split_rows(base_rows, sc, share)
            p = _plan(f"{sc['name']}_split_{int(share*100)}", f"{sc['label']} · 拆批 {int(share*100)}%",
                      rows, 2, "拆批比例扫描。")
            sweep.append({
                "scope": sc["name"],
                "share_cell1": share,
                "qty_cell1": d["qty_cell1"],
                "qty_cell2": d["qty_cell2"],
                "makespan_min": p["totals"]["wall_clock_min"],
                "late_orders": p["totals"]["late_orders"],
                "late_min": p["totals"]["late_min"],
                "cell1_end": d["cell1_end"],
                "cell2_end": d["cell2_end"],
            })
    by_scope: dict[str, list[dict]] = {}
    for item in matrix:
        by_scope.setdefault(item["scope"], []).append(item)
    for items in by_scope.values():
        for item in items:
            item["pareto"] = not any(
                other["late_min"] <= item["late_min"] and other["makespan_min"] <= item["makespan_min"]
                and (other["late_min"] < item["late_min"] or other["makespan_min"] < item["makespan_min"])
                for other in items if other is not item)
        items.sort(key=lambda x: (x["late_min"], x["makespan_min"]))
        for item in items:
            item["due_first_rank"] = next(i for i, x in enumerate(
                sorted(items, key=lambda x: (x["late_min"], x["makespan_min"])), 1)
                if x["action"] == item["action"])
            item["flow_first_rank"] = next(i for i, x in enumerate(
                sorted(items, key=lambda x: (x["makespan_min"], x["late_min"])), 1)
                if x["action"] == item["action"])
    rec = []
    for sc in SCOPES:
        items = by_scope[sc["name"]]
        due = min(items, key=lambda x: (x["late_min"], x["makespan_min"]))
        flow = min(items, key=lambda x: (x["makespan_min"], x["late_min"]))
        rec.append({
            "scope": sc["name"],
            "scope_type": "product" if sc.get("products") else "resource",
            "due_first": due["action"],
            "due_first_late": due["late_min"],
            "due_first_end": due["makespan_min"],
            "flow_first": flow["action"],
            "flow_first_end": flow["makespan_min"],
            "flow_first_late": flow["late_min"],
            "pareto": [x["action"] for x in items if x["pareto"]],
        })
    split_by = {x["scope"]: x for x in split_details}
    c = {
        "no_fault_end": baseline["totals"]["wall_clock_min"],
        "matrix": matrix,
        "recommendations": rec,
        "split": split_details,
        "sweep": sweep,
        "finding": (
            f"拆批把资源范围的最短末单压到网络 {split_by['network']['makespan_min']:.1f} / "
            f"电源 {split_by['power']['makespan_min']:.1f} min，但仍有 "
            f"{split_by['network']['late_min']:.1f} / {split_by['power']['late_min']:.1f} min 延期；"
            f"保交期仍要预告预留（287.4 / 292.4 min，0 延），保节拍才选拆批。"
            f"产品范围仍是固定派工最优：拆批 {split_by['fixture']['makespan_min']:.1f} min、0 延，"
            f"但慢于固定 220.6 min。拆批缩小差距，不能消灭资源范围的交期缺口。"
        ),
    }
    return {
        "schema": "plc-scara/split-recovery/1.0",
        "generated_at": _now(),
        "positioning": (
            "拆批恢复：三种共因范围 × 固定/改派/预告预留/拆批四种动作；"
            "拆批按 10 件粒度、10%–90% 比例寻优，目标延期最少、其次末单最早；"
            "不是实际拆批或故障恢复承诺。"
        ),
        "plans": plans,
        "comparison": c,
        "recommended_reading": "split_then_scope",
    }


def write_split_recovery(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "split_recovery") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    sweep_path = out / f"{stem}_sweep.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["scope", "scope_type", "duration_min", "action", "makespan_min", "late_orders",
              "late_min", "oee_pct", "pareto", "due_first_rank", "flow_first_rank"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for item in doc["comparison"]["matrix"]:
            writer.writerow({k: item.get(k) for k in fields})
    sfields = ["scope", "share_cell1", "qty_cell1", "qty_cell2", "cell1_end", "cell2_end",
               "makespan_min", "late_orders", "late_min"]
    with sweep_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=sfields)
        writer.writeheader()
        for item in doc["comparison"]["sweep"]:
            writer.writerow({k: item.get(k) for k in sfields})
    c = doc["comparison"]
    split_by = {x["scope"]: x for x in c["split"]}
    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(x["scope"].upper())}</div>'
        f'<div class="v">{x["makespan_min"]:.1f} min / {x["late_orders"]} 单·{x["late_min"]:.1f} min</div>'
        f'<div class="s">{x["qty_cell1"]} + {x["qty_cell2"]} 件 · '
        f'CELL-01 {x["cell1_end"]:.1f} · CELL-02 {x["cell2_end"]:.1f}</div></div>'
        for x in c["split"])
    rows = "".join(
        f'<tr><td>{html.escape(x["scope_label"])}</td><td>{html.escape(x["action_label"])}</td>'
        f'<td>{x["makespan_min"]:.1f}</td><td>{x["late_orders"]} / {x["late_min"]:.1f}</td>'
        f'<td>{x["oee_pct"]:.1f}%</td><td>{"✓" if x["pareto"] else ""}</td></tr>'
        for x in c["matrix"])
    sweep_rows = "".join(
        f'<tr><td>{html.escape(x["scope"])}</td><td>{x["share_cell1"]*100:.0f}%</td>'
        f'<td>{x["qty_cell1"]}+{x["qty_cell2"]}</td><td>{x["cell1_end"]:.1f}</td>'
        f'<td>{x["cell2_end"]:.1f}</td><td>{x["makespan_min"]:.1f}</td>'
        f'<td>{x["late_orders"]} / {x["late_min"]:.1f}</td></tr>'
        for x in c["sweep"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>拆批恢复 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:21px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>拆批恢复 · 把急单摊到两条资源上</h1>
<div class="sub">网络 25 / 电源 25+5 / 夹具 25（仅 PLATE-01） × 固定 / 改派 / 预留 / 拆批 · 450 件 PLATE-01 · due 230 min</div>
<div class="cards">{cards}</div>
<h2>四动作矩阵</h2>
<table><tr><th>范围</th><th>动作</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th><th>Pareto</th></tr>{rows}</table>
<h2>拆批比例扫描（CELL-01 份额）</h2>
<table><tr><th>范围</th><th>CELL-01 份额</th><th>件数</th><th>CELL-01 结束</th><th>CELL-02 结束</th><th>末单</th><th>延期</th></tr>{sweep_rows}</table>
<p class="note">{html.escape(c['finding'])} 拆批按 10 件粒度、10%–90% 比例寻优；结果不回写 PLC，不代表实际拆批承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path),
            "sweep_csv": str(sweep_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="拆批恢复：范围 × 四动作")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_split_recovery()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_split_recovery(doc, out)
    for r in doc["comparison"]["recommendations"]:
        print(f"[split] {r['scope']}: due={r['due_first']} ({r['due_first_late']} late)  "
              f"flow={r['flow_first']} ({r['flow_first_end']} min)")
    for x in doc["comparison"]["split"]:
        print(f"  {x['scope']}: {x['qty_cell1']}+{x['qty_cell2']} -> "
              f"{x['cell1_end']}/{x['cell2_end']} = {x['makespan_min']} min, late {x['late_min']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
