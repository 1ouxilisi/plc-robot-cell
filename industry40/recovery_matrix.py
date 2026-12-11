"""恢复策略矩阵：把“共因范围 × 恢复动作”压成一张可决策的表。

口径：
- 范围沿用 `common_scope`：网络 25 min、电源 25+5 min、夹具 25 min（仅 PLATE-01）；
- 每个范围比较固定派工、改派 CELL-02、90 min 预告预留 CELL-02 三种动作；
- 用“延期优先”和“节拍优先”两把尺子各选一次，给出 Pareto 集；
- 结果不回写 PLC，不是实际故障恢复承诺。
"""
from __future__ import annotations

import argparse
import copy
import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .common_cause import _reserve_rows
from .common_scope import SCOPES, START, _reroute_rows, _scope_rows
from .order_run import DEFAULT_CHANGEOVER_MATRIX
from .order_run_parallel import DEFAULT_OUT
from .rush_order import RUSH_ORDER
from .rush_disruption import _base_rush_rows, _plan, _retime


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _reserve_scoped(base_rows: list[dict], scope: dict) -> list[dict]:
    """90 min 预告：CELL-02 在 004 后预留窗口，先做急单，再做 003。

    故障只按 scope 影响 cell1 的既有行；cell2 的 004 在 150 min 前已完成。
    """
    faulted = _scope_rows(base_rows, scope)
    cell1 = [r for r in faulted if r["resource_id"] == "CELL-01"
             and r["order_id"] != RUSH_ORDER["order_id"]]
    cell2 = sorted((r for r in base_rows if r["resource_id"] == "CELL-02"),
                   key=lambda r: r["start_min"])
    order4, order3 = cell2[0], cell2[1]
    rush_row = next(r for r in base_rows if r["order_id"] == RUSH_ORDER["order_id"])
    f0 = START
    f1 = f0 + float(scope["duration_min"])
    setup_rush = DEFAULT_CHANGEOVER_MATRIX.minutes(order4["product"], RUSH_ORDER["product"])
    rush_start = 120.0 + setup_rush
    rush_end = rush_start + float(rush_row["run_min"])
    affected = scope.get("products") is None or RUSH_ORDER["product"] in scope["products"]
    if affected and rush_start < f1 and rush_end > f0:
        rush_end += min(float(scope["duration_min"]), f1 - max(rush_start, f0))
    rush = _retime(rush_row, rush_start, rush_end, setup=setup_rush, product_from=order4["product"])
    rush["resource_id"] = "CELL-02"
    rush["resource_label"] = "SCARA 单元 2"
    rush["sequence"] = 2
    setup3 = DEFAULT_CHANGEOVER_MATRIX.minutes(RUSH_ORDER["product"], order3["product"])
    start3 = rush_end + setup3
    end3 = start3 + float(order3["run_min"])
    order3_new = _retime(order3, start3, end3, setup=setup3, product_from=RUSH_ORDER["product"])
    order3_new["sequence"] = 3
    rows = cell1 + [copy.deepcopy(order4), rush, order3_new]
    return sorted(rows, key=lambda r: (r["resource_id"], r["start_min"]))


def _entry(scope: dict, action: str, row: dict) -> dict:
    return {
        "scope": scope["name"],
        "scope_label": scope["label"],
        "duration_min": scope["duration_min"],
        "scope_type": "product" if scope.get("products") else "resource",
        "action": action,
        "action_label": {"fixed": "固定派工", "reroute": "改派 CELL-02",
                         "reserve": "预告预留 CELL-02",
                         "split": "拆批（10 件粒度）"}[action],
        "makespan_min": row["totals"]["wall_clock_min"],
        "late_orders": row["totals"]["late_orders"],
        "late_min": row["totals"]["late_min"],
        "oee_pct": row["totals"]["oee_pct"],
    }


def build_recovery_matrix(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    baseline = _plan("matrix_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    plans = [baseline]
    matrix = []
    for sc in SCOPES:
        fixed_rows = _scope_rows(base_rows, sc)
        reroute_rows = _reroute_rows(fixed_rows)
        reserve_rows = _reserve_scoped(base_rows, sc)
        fixed = _plan(f"{sc['name']}_fixed", f"{sc['label']} · 固定派工", fixed_rows, 2,
                      "故障后急单继续排原资源。")
        reroute = _plan(f"{sc['name']}_reroute", f"{sc['label']} · 改派 CELL-02", reroute_rows, 2,
                        "故障后急单改派到另一台。")
        reserve = _plan(f"{sc['name']}_reserve", f"{sc['label']} · 预告预留 CELL-02", reserve_rows, 2,
                        "90 min 预告，CELL-02 预留窗口先做急单。")
        plans += [fixed, reroute, reserve]
        matrix += [_entry(sc, "fixed", fixed), _entry(sc, "reroute", reroute),
                   _entry(sc, "reserve", reserve)]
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
    c = {
        "no_fault_end": baseline["totals"]["wall_clock_min"],
        "matrix": matrix,
        "recommendations": rec,
        "finding": (
            "资源范围（网络/电源）：固定派工保节拍但延期，预留 CELL-02 保交期但多 66.8/71.8 min；"
            "两者都在 Pareto 集上，选哪个取决于交期罚金与节拍损失。"
            "产品范围（夹具）：固定派工 220.6 min/0 延期，严格优于改派与预留。"
            "恢复策略不是固定的，先判范围，再选目标。"
        ),
    }
    return {
        "schema": "plc-scara/recovery-matrix/1.0",
        "generated_at": _now(),
        "positioning": (
            "恢复策略矩阵：网络/电源/夹具三种共因范围 × 固定/改派/预告预留三种动作；"
            "同时给延期优先与节拍优先的选择；不是实际故障恢复承诺。"
        ),
        "plans": plans,
        "comparison": c,
        "recommended_reading": "scope_then_objective",
    }


def write_recovery_matrix(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                          stem: str = "recovery_matrix") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["scope", "scope_type", "duration_min", "action", "makespan_min", "late_orders",
              "late_min", "oee_pct", "pareto", "due_first_rank", "flow_first_rank"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for item in doc["comparison"]["matrix"]:
            writer.writerow({k: item.get(k) for k in fields})
    c = doc["comparison"]
    cell = {}
    for item in c["matrix"]:
        cell[(item["scope"], item["action"])] = item
    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(r["scope"].upper())} · {r["scope_type"]}</div>'
        f'<div class="v">{r["due_first"]} / {r["flow_first"]}</div>'
        f'<div class="s">保交期 {r["due_first"]}（{r["due_first_late"]:.1f} 延） · '
        f'保节拍 {r["flow_first"]}（{r["flow_first_end"]:.1f} min）</div></div>'
        for r in c["recommendations"])
    rows = "".join(
        f'<tr><td>{html.escape(x["scope_label"])}</td><td>{html.escape(x["action_label"])}</td>'
        f'<td>{x["makespan_min"]:.1f}</td><td>{x["late_orders"]} / {x["late_min"]:.1f}</td>'
        f'<td>{x["oee_pct"]:.1f}%</td><td>{"✓" if x["pareto"] else ""}</td></tr>'
        for x in c["matrix"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>恢复策略矩阵 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>恢复策略矩阵 · 先判范围，再选目标</h1>
<div class="sub">网络 25 / 电源 25+5 / 夹具 25（仅 PLATE-01） × 固定 / 改派 / 预告预留 · 急单 450 件 PLATE-01 · due 230 min</div>
<div class="cards">{cards}</div>
<table><tr><th>范围</th><th>动作</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th><th>Pareto</th></tr>{rows}</table>
<p class="note">{html.escape(c['finding'])} 结果不回写 PLC，不代表实际故障恢复承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="恢复策略矩阵：范围 × 动作")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_recovery_matrix()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_recovery_matrix(doc, out)
    for r in doc["comparison"]["recommendations"]:
        print(f"[matrix] {r['scope']}: due_first={r['due_first']} ({r['due_first_late']} late)  "
              f"flow_first={r['flow_first']} ({r['flow_first_end']} min)")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
