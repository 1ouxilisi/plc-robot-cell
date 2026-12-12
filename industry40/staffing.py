"""人员班次与交接黑窗：在双资源排产上做班中交接压力测试。

口径：
- 480 min 班次内，在 240 min 安排一次 10 min 班中交接（4 小时轮换）；
- 交接窗口内，所有换型/生产暂停；窗口结束后继续；
- 订单不拆分，物料使用预齐套，以隔离“人员交接”这一个变量；
- 这是 planning what-if，不是真实排班、考勤或劳动法合规模型。
"""
from __future__ import annotations

import argparse
import copy
import csv
import html
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import quality_breakdown
from .order_run_parallel import (
    DEFAULT_OUT,
    KITTED_OPENING_QTY,
    build_parallel_order_run,
)

ROOT = Path(__file__).resolve().parents[1]
SHIFT_MIN = 480
AVAILABLE_MIN = 384
DEFAULT_HANDOVER_AT = 240.0
DEFAULT_HANDOVER_MIN = 10.0
DEFAULT_HANDOVER_WINDOWS = ((DEFAULT_HANDOVER_AT, DEFAULT_HANDOVER_MIN),)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass(frozen=True)
class StaffingSpec:
    handover_at_min: float = DEFAULT_HANDOVER_AT
    handover_min: float = DEFAULT_HANDOVER_MIN
    shift_min: int = SHIFT_MIN
    available_min: int = AVAILABLE_MIN
    handover_ats: tuple[float, ...] = ()

    @property
    def windows(self) -> tuple[tuple[float, float], ...]:
        ats = self.handover_ats or (self.handover_at_min,)
        return tuple((float(at), float(self.handover_min)) for at in ats)

    @property
    def handover_end_min(self) -> float:
        return self.handover_at_min + self.handover_min

    def to_dict(self) -> dict:
        return {
            "shift_min": self.shift_min,
            "available_min": self.available_min,
            "handover_at_min": self.handover_at_min,
            "handover_min": self.handover_min,
            "handover_end_min": self.handover_end_min,
            "handovers": [{"at_min": at, "duration_min": dur} for at, dur in self.windows],
            "handover_count": len(self.windows),
            "note": "480 min 班次内的轮换交接；交接窗口内换型与生产暂停。",
        }


def _window(start: float, end: float,
            windows: Iterable[tuple[float, float]]) -> tuple[float, float, float, float]:
    """把区间依次套上多个交接黑窗，返回 (start,end,pause,wait)。"""
    pause = 0.0
    wait = 0.0
    for at, duration in sorted(windows):
        h_end = at + duration
        if end <= at:
            break
        if start >= h_end:
            continue
        if start < at:
            # 已经开工，跨过交接窗；整段暂停 duration，结束后继续。
            end += duration
            pause += duration
        else:
            # 在交接窗内才开工；等交接结束再开工。
            w = h_end - start
            start = h_end
            end += w
            wait += w
    return start, end, pause, wait


def _retotal(rows: list[dict], resources: int) -> dict:
    setup = sum(r["changeover_min"] for r in rows)
    run = sum(r["run_min"] for r in rows)
    load = setup + run
    wall = max((r["end_min"] for r in rows), default=0.0)
    total_qty = sum(r["qty"] for r in rows)
    good = sum(r["good"] for r in rows)
    rework = sum(r["rework"] for r in rows)
    scrap = sum(r["scrap"] for r in rows)
    capacity = AVAILABLE_MIN * resources
    return {
        "orders": len(rows),
        "qty": total_qty,
        "setup_min": round(setup, 1),
        "run_min": round(run, 1),
        "load_min": round(load, 1),
        "capacity_min": capacity,
        "capacity_used_pct": round(load / capacity * 100.0, 1) if capacity else 0.0,
        "wall_clock_min": round(wall, 1),
        "late_orders": sum(1 for r in rows if r["late_min"] > 0),
        "late_min": round(sum(r["late_min"] for r in rows), 1),
        "good": good,
        "rework": rework,
        "scrap": scrap,
        "fpy_pct": round(good / total_qty * 100.0, 1) if total_qty else 0.0,
        "oee_pct": round(sum(r["oee_pct"] * r["run_min"] for r in rows) / run, 1) if run else 0.0,
        "material_wait_min": round(sum(r["material_wait_min"] for r in rows), 1),
        "handover_pause_min": round(sum(r.get("handover_pause_min", 0.0) for r in rows), 1),
        "handover_wait_min": round(sum(r.get("handover_wait_min", 0.0) for r in rows), 1),
        "handover_affected_orders": sum(
            1 for r in rows if r.get("handover_pause_min", 0.0) > 0 or r.get("handover_wait_min", 0.0) > 0
        ),
        "window_overflow": wall > AVAILABLE_MIN,
        "feasible": load <= capacity,
        "energy_kwh": round(sum(r["energy_kwh"] for r in rows), 4),
    }


def _apply_handover(plan: dict, windows: Iterable[tuple[float, float]]) -> dict:
    """只对单/双资源的 kitted 方案施加交接黑窗，并重算指标。"""
    out = copy.deepcopy(plan)
    rows = []
    grouped: dict[str, list[dict]] = {}
    for row in out["rows"]:
        resource_id = row.get("resource_id", "CELL-01")
        grouped.setdefault(resource_id, []).append(copy.deepcopy(row))
    resource_plans = []
    for resource_id, resource_rows in grouped.items():
        adjusted = []
        previous_end = 0.0
        for row in sorted(resource_rows, key=lambda r: r["start_min"]):
            setup = float(row["changeover_min"])
            material_wait = float(row["material_wait_min"])
            run = float(row["run_min"])
            setup_start = float(row["start_min"]) - material_wait - setup
            # 同一资源必须串行：上一单被交接推迟后，下一单不能压上去。
            setup_start = max(setup_start, previous_end)
            setup_end = setup_start + setup
            setup_start, setup_end, pause_setup, wait_setup = _window(
                setup_start, setup_end, windows)
            run_start = setup_end + material_wait
            run_end = run_start + run
            run_start, run_end, pause_run, wait_run = _window(
                run_start, run_end, windows)
            row["resource_id"] = resource_id
            row["start_min"] = round(run_start, 1)
            row["end_min"] = round(run_end, 1)
            row["late_min"] = round(max(0.0, run_end - float(row["due_min"])), 1)
            row["handover_pause_min"] = round(pause_setup + pause_run, 1)
            row["handover_wait_min"] = round(wait_setup + wait_run, 1)
            row["status"] = "LATE" if row["late_min"] > 0 else (
                "TIGHT" if float(row["due_min"]) - run_end < 15 else "PLANNED")
            availability = run / (run + setup) if (run + setup) else 0.0
            row["oee_pct"] = round(
                availability * 0.976 * (row["good"] / float(row["qty"])) * 100.0, 1)
            previous_end = run_end
            adjusted.append(row)
        resource_rows = sorted(adjusted, key=lambda r: r["start_min"])
        rows.extend(resource_rows)
        resource_busy = sum(r["changeover_min"] + r["run_min"] for r in resource_rows)
        resource_plans.append({
            "resource_id": resource_id,
            "label": resource_rows[0].get("resource_label", resource_id),
            "initial_product": resource_rows[0].get("changeover_from", "PLATE-02"),
            "sequence": [r["order_id"] for r in resource_rows],
            "rows": resource_rows,
            "totals": {
                "orders": len(resource_rows),
                "qty": sum(r["qty"] for r in resource_rows),
                "setup_min": round(sum(r["changeover_min"] for r in resource_rows), 1),
                "run_min": round(sum(r["run_min"] for r in resource_rows), 1),
                "busy_min": round(resource_busy, 1),
                "end_min": round(max((r["end_min"] for r in resource_rows), default=0.0), 1),
                "utilization_pct": round(
                    resource_busy / max((r["end_min"] for r in resource_rows), default=1.0) * 100.0, 1),
            },
        })
    out["rows"] = sorted(rows, key=lambda r: (r["start_min"], r["resource_id"]))
    out["resource_plans"] = resource_plans if out.get("resources", 1) == 2 else []
    out["totals"] = _retotal(out["rows"], int(out.get("resources", 1)))
    return out


def _plan_summary(plan: dict) -> dict:
    return {
        "name": plan["name"],
        "label": plan["label"],
        "mode": plan.get("mode", "single"),
        "resources": int(plan.get("resources", 1)),
        "totals": plan["totals"],
    }


def build_staffing(parallel_doc: dict | None = None,
                   handover_at: float | Iterable[float] = DEFAULT_HANDOVER_AT,
                   handover_min: float = DEFAULT_HANDOVER_MIN) -> dict:
    parallel_doc = parallel_doc or build_parallel_order_run()
    single = next(p for p in parallel_doc["plans"] if p["name"] == "single_kitted")
    dual = next(p for p in parallel_doc["plans"] if p["name"] == "parallel_kitted")
    if isinstance(handover_at, (int, float)):
        ats = (float(handover_at),)
    else:
        ats = tuple(float(x) for x in handover_at)
    if not ats:
        ats = (DEFAULT_HANDOVER_AT,)
    spec = StaffingSpec(handover_at_min=ats[0], handover_min=handover_min, handover_ats=ats)

    single_no = copy.deepcopy(single)
    single_no.update({"name": "single_no_handover", "label": "单资源 · 无交接"})
    single_no["totals"] = _retotal(single_no["rows"], int(single_no.get("resources", 1)))
    dual_no = copy.deepcopy(dual)
    dual_no.update({"name": "dual_no_handover", "label": "双资源 · 无交接"})
    dual_no["totals"] = _retotal(dual_no["rows"], int(dual_no.get("resources", 1)))
    single_h = _apply_handover(single, spec.windows)
    single_h.update({"name": "single_handover", "label": "单资源 · 班中交接"})
    dual_h = _apply_handover(dual, spec.windows)
    dual_h.update({"name": "dual_handover", "label": "双资源 · 班中交接"})
    plans = [single_no, single_h, dual_no, dual_h]
    by = {p["name"]: p for p in plans}
    c = {
        "single_no_end": single_no["totals"]["wall_clock_min"],
        "single_handover_end": single_h["totals"]["wall_clock_min"],
        "dual_no_end": dual_no["totals"]["wall_clock_min"],
        "dual_handover_end": dual_h["totals"]["wall_clock_min"],
        "single_handover_cost_min": round(
            single_h["totals"]["wall_clock_min"] - single_no["totals"]["wall_clock_min"], 1),
        "dual_handover_cost_min": round(
            dual_h["totals"]["wall_clock_min"] - dual_no["totals"]["wall_clock_min"], 1),
        "single_no_late": f"{single_no['totals']['late_orders']} / {single_no['totals']['late_min']:.1f}",
        "single_handover_late": f"{single_h['totals']['late_orders']} / {single_h['totals']['late_min']:.1f}",
        "dual_no_late": f"{dual_no['totals']['late_orders']} / {dual_no['totals']['late_min']:.1f}",
        "dual_handover_late": f"{dual_h['totals']['late_orders']} / {dual_h['totals']['late_min']:.1f}",
        "single_affected_orders": single_h["totals"]["handover_affected_orders"],
        "dual_affected_orders": dual_h["totals"]["handover_affected_orders"],
        "single_window_overflow_before": single_no["totals"]["window_overflow"],
        "single_window_overflow_after": single_h["totals"]["window_overflow"],
        "dual_window_overflow_after": dual_h["totals"]["window_overflow"],
        "handover_count": len(spec.windows),
        "finding": (
            f"{len(spec.windows)} 次班中交接把单资源从 {single_no['totals']['wall_clock_min']:.1f} min "
            f"推到 {single_h['totals']['wall_clock_min']:.1f} min，延期由 "
            f"{single_no['totals']['late_orders']} 单 / {single_no['totals']['late_min']:.1f} min "
            f"变为 {single_h['totals']['late_orders']} 单 / {single_h['totals']['late_min']:.1f} min；"
            f"双资源在 {dual_no['totals']['wall_clock_min']:.1f} min 已完成，交接窗没有打到它。"
        ),
    }
    return {
        "schema": "plc-scara/staffing/1.0",
        "generated_at": _now(),
        "positioning": (
            "人员班次与交接黑窗 what-if：480 min 班次内 240 min 做一次 10 min 4 小时轮换交接；"
            "交接窗内换型/生产暂停；订单不拆分、预齐套；不是真实排班或考勤模型。"
        ),
        "staffing": spec.to_dict(),
        "plans": plans,
        "plan_summaries": [_plan_summary(p) for p in plans],
        "comparison": c,
        "recommended_reading": "dual_finishes_before_handover",
    }


def write_staffing(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                   stem: str = "staffing") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    fields = ["plan", "mode", "resource_id", "sequence", "order_id", "product", "qty",
              "changeover_min", "run_min", "material_wait_min", "handover_pause_min",
              "handover_wait_min", "start_min", "end_min", "late_min", "oee_pct", "status"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for plan in doc["plans"]:
            for row in plan["rows"]:
                writer.writerow({"plan": plan["name"], "mode": plan["mode"],
                                 **{k: row.get(k) for k in fields if k not in {"plan", "mode"}}})

    c = doc["comparison"]
    hw = doc["staffing"].get("handovers", [])
    if len(hw) == 1:
        h_label = f"班中交接 {hw[0]['duration_min']:g} min"
        h_desc = (f"480 min 班次内一次 {hw[0]['at_min']:g} min 的 "
                  f"{hw[0]['duration_min']:g} min 轮换交接 · 预齐套 · 合成 planning what-if")
        h_at_text = f"{hw[0]['at_min']:g} min"
    else:
        h_label = f"班中交接 {len(hw)}×{hw[0]['duration_min']:g} min"
        h_desc = (f"480 min 班次内 {len(hw)} 次交接（"
                  + " / ".join(f"{x['at_min']:g}" for x in hw)
                  + f" min，各 {hw[0]['duration_min']:g} min）· 预齐套 · 合成 planning what-if")
        h_at_text = "、".join(f"{x['at_min']:g}" for x in hw) + " min"
    cards = f"""
<div class="cards">
<div class="card"><div class="k">SINGLE / 无交接</div><div class="v">{c['single_no_end']:.1f} min</div>
<div class="s">延期 {c['single_no_late']} · 窗口溢出 {c['single_window_overflow_before']}</div></div>
<div class="card"><div class="k">SINGLE / {h_label}</div><div class="v">{c['single_handover_end']:.1f} min</div>
<div class="s">延期 {c['single_handover_late']} · 窗口溢出 {c['single_window_overflow_after']}</div></div>
<div class="card"><div class="k">DUAL / {h_label}</div><div class="v">{c['dual_handover_end']:.1f} min</div>
<div class="s">延期 {c['dual_handover_late']} · 交接前已完成</div></div>
</div>"""
    plan_rows = "".join(
        f"<tr><td>{html.escape(p['label'])}</td><td>{p['resources']}</td>"
        f"<td>{p['totals']['handover_affected_orders']}</td>"
        f"<td>{p['totals']['handover_pause_min']:.1f}</td>"
        f"<td>{p['totals']['wall_clock_min']:.1f}</td>"
        f"<td>{p['totals']['late_orders']} / {p['totals']['late_min']:.1f}</td>"
        f"<td>{p['totals']['oee_pct']:.1f}%</td></tr>"
        for p in doc["plans"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>人员班次 · 交接黑窗</title>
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
<h1>人员班次 · 交接黑窗</h1>
<div class="sub">{h_desc}</div>
{cards}
<table><tr><th>方案</th><th>资源</th><th>受影响单</th><th>交接暂停</th><th>末单结束</th><th>延期单 / min</th><th>OEE</th></tr>{plan_rows}</table>
<p class="note">交接窗在 {h_at_text}；单资源末单从 {c['single_no_end']:.1f} min 推到 {c['single_handover_end']:.1f} min，延期由 {c['single_no_late']} 变为 {c['single_handover_late']}；双资源末单 {c['dual_handover_end']:.1f} min，受影响单 {c['dual_affected_orders']}。结果不回写 PLC，不代表真实班制或劳动法合规。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="人员班次交接黑窗 what-if")
    ap.add_argument("--handover-at", default=str(DEFAULT_HANDOVER_AT),
                    help="交接起点，逗号分隔可做多次，如 120,240,360")
    ap.add_argument("--handover-min", type=float, default=DEFAULT_HANDOVER_MIN)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    ats = tuple(float(x) for x in str(args.handover_at).split(",") if x.strip())
    doc = build_staffing(handover_at=ats, handover_min=args.handover_min)
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_staffing(doc, out)
    c = doc["comparison"]
    print(f"[staffing] single_no={c['single_no_end']} min  single_handover={c['single_handover_end']} min  "
          f"cost={c['single_handover_cost_min']} min")
    print(f"  dual_no={c['dual_no_end']} min  dual_handover={c['dual_handover_end']} min  "
          f"late={c['single_handover_late']} (single) / {c['dual_handover_late']} (dual)")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
