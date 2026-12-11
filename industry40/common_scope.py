"""共因范围：同一 25 min 停机窗，分别只打网络、只打电源、只打夹具。

口径：
- 沿用 `rush_order` 的双资源急单场景：120 min 释放 WO-RUSH-006，450 件 PLATE-01，due 230 min；
- 150 min 起停机：网络 25 min 两台同时停；电源 25 min 停机 + 5 min 重启；夹具只影响 PLATE-01；
- 每个范围比较“固定派工”和“改派 CELL-02”；
- 已开工订单不抢占；预齐套物料；结果不回写 PLC，不是实际故障恢复承诺。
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

from .order_run import DEFAULT_CHANGEOVER_MATRIX
from .order_run_parallel import DEFAULT_OUT
from .rush_order import RUSH_ORDER
from .rush_disruption import _base_rush_rows, _plan, _retime

START = 150.0
SCOPES = [
    {
        "name": "network",
        "label": "网络中断 25 min",
        "duration_min": 25.0,
        "resources": ["CELL-01", "CELL-02"],
        "products": None,
        "restart_min": 0.0,
        "cause": "同一工业网络/交换机中断，两台同时失去调度与遥测",
    },
    {
        "name": "power",
        "label": "电源中断 25 min + 重启 5 min",
        "duration_min": 30.0,
        "resources": ["CELL-01", "CELL-02"],
        "products": None,
        "restart_min": 5.0,
        "cause": "同一配电回路失电，停机 25 min 后各需 5 min 回零/重启",
    },
    {
        "name": "fixture",
        "label": "夹具故障 25 min（仅 PLATE-01）",
        "duration_min": 25.0,
        "resources": ["CELL-01", "CELL-02"],
        "products": ["PLATE-01"],
        "restart_min": 0.0,
        "cause": "PLATE-01 夹具夹紧回路故障，PLATE-02 仍可生产",
    },
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _scope_rows(base_rows: list[dict], scope: dict) -> list[dict]:
    f0 = START
    f1 = f0 + float(scope["duration_min"])
    products = scope.get("products")
    out: list[dict] = []
    for rid in scope["resources"]:
        own = sorted((copy.deepcopy(r) for r in base_rows if r["resource_id"] == rid),
                     key=lambda r: r["start_min"])
        delay = 0.0
        for row in own:
            start = row["start_min"] + delay
            end = row["end_min"] + delay
            affected = products is None or row["product"] in products
            if affected and start < f1 and end > f0:
                pause = min(float(scope["duration_min"]), f1 - max(start, f0))
                end += pause
                delay += pause
            out.append(_retime(row, start, end))
    others = [copy.deepcopy(r) for r in base_rows if r["resource_id"] not in scope["resources"]]
    return sorted(out + others, key=lambda r: (r["resource_id"], r["start_min"]))


def _reroute_rows(scope_rows: list[dict]) -> list[dict]:
    without_rush = [copy.deepcopy(r) for r in scope_rows if r["order_id"] != RUSH_ORDER["order_id"]]
    cell2 = sorted((r for r in without_rush if r["resource_id"] == "CELL-02"),
                   key=lambda r: r["start_min"])
    last = cell2[-1]
    rush_row = next(r for r in scope_rows if r["order_id"] == RUSH_ORDER["order_id"])
    setup = DEFAULT_CHANGEOVER_MATRIX.minutes(last["product"], RUSH_ORDER["product"])
    start = last["end_min"] + setup
    end = start + float(rush_row["run_min"])
    row = _retime(rush_row, start, end, setup=setup, product_from=last["product"])
    row["resource_id"] = "CELL-02"
    row["resource_label"] = "SCARA 单元 2"
    row["sequence"] = len(cell2) + 1
    return sorted([r for r in without_rush if r["resource_id"] != "CELL-02"] + cell2 + [row],
                  key=lambda r: (r["resource_id"], r["start_min"]))


def _late(rows: list[dict]) -> tuple[int, float, float]:
    late = [r for r in rows if r["late_min"] > 0]
    return len(late), round(sum(r["late_min"] for r in late), 1), round(
        max(r["end_min"] for r in rows), 1)


def build_common_scope(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    baseline = _plan("scope_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    plans = [baseline]
    scopes_out = []
    for sc in SCOPES:
        fixed_rows = _scope_rows(base_rows, sc)
        reroute_rows = _reroute_rows(fixed_rows)
        fixed = _plan(f"{sc['name']}_fixed", f"{sc['label']} · 固定派工", fixed_rows, 2,
                      "故障后急单继续排原资源。")
        reroute = _plan(f"{sc['name']}_reroute", f"{sc['label']} · 改派 CELL-02", reroute_rows, 2,
                        "故障后急单改派到另一台。")
        plans += [fixed, reroute]
        fn, fl, fe = _late(fixed_rows)
        rn, rl, re = _late(reroute_rows)
        scopes_out.append({
            **sc,
            "fixed_end": fe, "fixed_late_orders": fn, "fixed_late_min": fl,
            "reroute_end": re, "reroute_late_orders": rn, "reroute_late_min": rl,
            "best": "fixed" if (fn, fl, fe) <= (rn, rl, re) else "reroute",
        })
    c = {
        "no_fault_end": baseline["totals"]["wall_clock_min"],
        "scopes": scopes_out,
        "finding": (
            "同样 25 min 窗，网络/电源是资源范围，两台一起停，改派没有健康设备，固定派工反而更少延期；"
            "夹具是产品范围，只停 PLATE-01，CELL-01 的 PLATE-02 继续跑，急单等到 189.1 min 夹具已恢复，固定派工 0 延期。"
            "决定能不能恢复的不是停机时长，而是故障范围。"
        ),
    }
    return {
        "schema": "plc-scara/common-scope/1.0",
        "generated_at": _now(),
        "positioning": (
            "共因范围 what-if：同一 150 min 停机窗，分别建模网络、电源、夹具三种范围；"
            "比较固定派工与改派；已开工订单不抢占，预齐套物料；不是实际 FMEA 或故障恢复承诺。"
        ),
        "window": {"start_min": START},
        "scopes": scopes_out,
        "plans": plans,
        "comparison": c,
        "recommended_reading": "scope_determines_recoverability",
    }


def write_common_scope(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                       stem: str = "common_scope") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["plan", "resource_id", "sequence", "order_id", "product", "qty", "due_min",
              "changeover_from", "changeover_min", "run_min", "start_min", "end_min",
              "late_min", "rush_inserted", "oee_pct", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"],
                                 **{k: row.get(k) for k in fields if k != "plan"}})
    c = doc["comparison"]
    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(s["name"].upper())} · {s["duration_min"]:.0f} min</div>'
        f'<div class="v">{s["fixed_end"]:.1f} / {s["reroute_end"]:.1f} min</div>'
        f'<div class="s">固定 {s["fixed_late_orders"]}/{s["fixed_late_min"]:.1f} · '
        f'改派 {s["reroute_late_orders"]}/{s["reroute_late_min"]:.1f}</div></div>'
        for s in doc["scopes"])
    scope_rows = "".join(
        f'<tr><td>{html.escape(s["label"])}</td><td>{s["duration_min"]:.0f}</td>'
        f'<td>{s["fixed_end"]:.1f}</td><td>{s["fixed_late_orders"]} / {s["fixed_late_min"]:.1f}</td>'
        f'<td>{s["reroute_end"]:.1f}</td><td>{s["reroute_late_orders"]} / {s["reroute_late_min"]:.1f}</td>'
        f'<td>{s["best"]}</td></tr>'
        for s in doc["scopes"])
    plan_rows = "".join(
        f'<tr><td>{html.escape(p["label"])}</td><td>{p["totals"]["setup_min"]:.0f}</td>'
        f'<td>{p["totals"]["wall_clock_min"]:.1f}</td>'
        f'<td>{p["totals"]["late_orders"]} / {p["totals"]["late_min"]:.1f}</td>'
        f'<td>{p["totals"]["oee_pct"]:.1f}%</td></tr>'
        for p in doc["plans"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>共因范围 · PLC × SCARA</title>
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
<h1>共因范围 · 什么决定改派还能不能活</h1>
<div class="sub">150 min 起同一停机窗 · 网络 25 / 电源 25+5 / 夹具 25（仅 PLATE-01）· 急单 450 件 PLATE-01 · due 230 min</div>
<div class="cards">{cards}</div>
<table><tr><th>范围</th><th>停机 min</th><th>固定 末单</th><th>固定 延期</th><th>改派 末单</th><th>改派 延期</th><th>较优</th></tr>{scope_rows}</table>
<h2>逐方案</h2>
<table><tr><th>方案</th><th>换型 min</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<p class="note">{html.escape(c['finding'])} 结果不回写 PLC，不代表实际故障恢复承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="共因范围 what-if：网络/电源/夹具")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_common_scope()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_common_scope(doc, out)
    for s in doc["scopes"]:
        print(f"[scope] {s['name']}={s['duration_min']:.0f} min  fixed={s['fixed_end']} "
              f"late={s['fixed_late_orders']}/{s['fixed_late_min']}  "
              f"reroute={s['reroute_end']} late={s['reroute_late_orders']}/{s['reroute_late_min']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
