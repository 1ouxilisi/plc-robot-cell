"""拆批固定开销：首件确认、追溯与 WIP 搬运，什么时候把拆批优势吃光。

口径：
- 在 `split_recovery` 的拆批动作上，每个拆分批增加固定开销；
- 默认开销 4 min/批：首件确认 2 + 追溯 1 + WIP 搬运 1；
- 对 0–12 min/批做敏感性，比较固定派工、预告预留与拆批；
- 开销加到每个拆分批的开工前，不改变加工时间与 due；
- 结果不回写 PLC，不是实际拆批成本承诺。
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

from .common_scope import SCOPES, _scope_rows
from .order_run_parallel import DEFAULT_OUT
from .recovery_matrix import _base_rush_rows, _reserve_scoped
from .rush_disruption import _plan
from .split_recovery import _split_rows

DEFAULT_OVERHEAD = 4.0
COMPONENTS = {"first_article": 2.0, "traceability": 1.0, "wip_handling": 1.0}
LEVELS = (0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_split_overhead(base_rows: list[dict] | None = None) -> dict:
    base_rows = base_rows or _base_rush_rows()
    baseline = _plan("overhead_no_fault", "双资源 · 无故障", copy.deepcopy(base_rows), 2,
                     "baseline：急单由 CELL-01 在 189.1–220.6 min 吸收，0 延期。")
    plans = [baseline]
    fixed = {}
    reserve = {}
    sweep = []
    for sc in SCOPES:
        fixed[sc["name"]] = _plan(f"{sc['name']}_fixed", f"{sc['label']} · 固定派工",
                                  _scope_rows(base_rows, sc), 2, "故障后急单继续排原资源。")
        reserve[sc["name"]] = _plan(f"{sc['name']}_reserve", f"{sc['label']} · 预告预留 CELL-02",
                                    _reserve_scoped(base_rows, sc), 2, "90 min 预告，CELL-02 预留窗口先做急单。")
        plans += [fixed[sc["name"]], reserve[sc["name"]]]
        for h in LEVELS:
            rows, detail = _split_rows(base_rows, sc, overhead_min=h)
            p = _plan(f"{sc['name']}_split_h{int(h)}", f"{sc['label']} · 拆批 +{h:.0f} min/批",
                      rows, 2, "拆批固定开销敏感性。")
            p["totals"]["orders"] = len({r["order_id"] for r in rows})
            p["totals"]["late_orders"] = len({r["order_id"] for r in rows if r["late_min"] > 0})
            plans.append(p)
            sweep.append({
                "scope": sc["name"],
                "scope_label": sc["label"],
                "overhead_min": h,
                "qty_cell1": detail["qty_cell1"],
                "qty_cell2": detail["qty_cell2"],
                "cell1_end": detail["cell1_end"],
                "cell2_end": detail["cell2_end"],
                "makespan_min": p["totals"]["wall_clock_min"],
                "late_orders": p["totals"]["late_orders"],
                "late_min": p["totals"]["late_min"],
                "fixed_end": fixed[sc["name"]]["totals"]["wall_clock_min"],
                "fixed_late": fixed[sc["name"]]["totals"]["late_min"],
            })
    headroom = []
    at_default = []
    for sc in SCOPES:
        items = [x for x in sweep if x["scope"] == sc["name"]]
        zero = next(x for x in items if x["overhead_min"] == 0.0)
        four = next(x for x in items if x["overhead_min"] == DEFAULT_OVERHEAD)
        f = fixed[sc["name"]]["totals"]
        r = reserve[sc["name"]]["totals"]
        hd = {
            "scope": sc["name"],
            "scope_label": sc["label"],
            "scope_type": "product" if sc.get("products") else "resource",
            "fixed_makespan": f["wall_clock_min"],
            "fixed_late": f["late_min"],
            "reserve_makespan": r["wall_clock_min"],
            "reserve_late": r["late_min"],
            "split_makespan": zero["makespan_min"],
            "split_late": zero["late_min"],
            "makespan_headroom": round(f["wall_clock_min"] - zero["makespan_min"], 1),
            "late_headroom": round(f["late_min"] - zero["late_min"], 1),
            "default_makespan": four["makespan_min"],
            "default_late": four["late_min"],
            "default_delta_end": round(four["makespan_min"] - f["wall_clock_min"], 1),
            "default_delta_late": round(four["late_min"] - f["late_min"], 1),
            "verdict": ("split" if four["makespan_min"] < f["wall_clock_min"]
                        and four["late_min"] <= f["late_min"] else "fixed"),
        }
        headroom.append(hd)
        at_default.append({**four, "default_delta_end": hd["default_delta_end"],
                           "default_delta_late": hd["default_delta_late"],
                           "verdict": hd["verdict"]})
    by = {x["scope"]: x for x in headroom}
    c = {
        "default_overhead_min": DEFAULT_OVERHEAD,
        "components": COMPONENTS,
        "fixed": [{"scope": k, "makespan_min": v["totals"]["wall_clock_min"],
                   "late_min": v["totals"]["late_min"]} for k, v in fixed.items()],
        "reserve": [{"scope": k, "makespan_min": v["totals"]["wall_clock_min"],
                     "late_min": v["totals"]["late_min"]} for k, v in reserve.items()],
        "sweep": sweep,
        "headroom": headroom,
        "at_default": at_default,
        "finding": (
            f"按 {DEFAULT_OVERHEAD:.0f} min/批（首件 2 + 追溯 1 + 搬运 1）计，网络拆批仍快 "
            f"{abs(by['network']['default_delta_end']):.1f} min、延期少 "
            f"{abs(by['network']['default_delta_late']):.1f} min，勉强值得；电源虽快 "
            f"{abs(by['power']['default_delta_end']):.1f} min，但延期多 "
            f"{abs(by['power']['default_delta_late']):.1f} min，综合不划算；夹具慢 "
            f"{abs(by['fixture']['default_delta_end']):.1f} min，不要拆。"
            f"拆批对固定派工的延期优势阈值：网络 {by['network']['late_headroom']:.1f} min/批，"
            f"电源只有 {by['power']['late_headroom']:.1f} min/批；默认 4 min/批已超过电源阈值。"
        ),
    }
    return {
        "schema": "plc-scara/split-overhead/1.0",
        "generated_at": _now(),
        "positioning": (
            "拆批固定开销敏感性：每个拆分批增加首件确认、追溯与 WIP 搬运；"
            "默认 4 min/批，0–12 min/批扫描；不是实际拆批成本承诺。"
        ),
        "plans": plans,
        "comparison": c,
        "recommended_reading": "overhead_before_split",
    }


def write_split_overhead(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "split_overhead") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"
    csv_path = out / f"{stem}.csv"
    html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["scope", "overhead_min", "qty_cell1", "qty_cell2", "cell1_end", "cell2_end",
              "makespan_min", "late_orders", "late_min", "fixed_end", "fixed_late"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for x in doc["comparison"]["sweep"]:
            writer.writerow({k: x.get(k) for k in fields})
    c = doc["comparison"]
    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(x["scope"].upper())} · +4 min/批</div>'
        f'<div class="v">{x["makespan_min"]:.1f} min / {x["late_orders"]} 单·{x["late_min"]:.1f} min</div>'
        f'<div class="s">{x["qty_cell1"]}+{x["qty_cell2"]} 件 · '
        f'对固定 {x["default_delta_end"]:+.1f} min / {x["default_delta_late"]:+.1f} min</div></div>'
        for x in c["at_default"])
    rows = "".join(
        f'<tr><td>{html.escape(x["scope_label"])}</td>'
        f'<td>{x["fixed_makespan"]:.1f} / {x["fixed_late"]:.1f}</td>'
        f'<td>{x["reserve_makespan"]:.1f} / {x["reserve_late"]:.1f}</td>'
        f'<td>{x["split_makespan"]:.1f} / {x["split_late"]:.1f}</td>'
        f'<td>{x["default_makespan"]:.1f} / {x["default_late"]:.1f}</td>'
        f'<td>{x["makespan_headroom"]:.1f} / {x["late_headroom"]:.1f}</td>'
        f'<td>{x["verdict"]}</td></tr>'
        for x in c["headroom"])
    sweep_rows = "".join(
        f'<tr><td>{html.escape(x["scope"])}</td><td>{x["overhead_min"]:.0f}</td>'
        f'<td>{x["qty_cell1"]}+{x["qty_cell2"]}</td><td>{x["cell1_end"]:.1f}</td>'
        f'<td>{x["cell2_end"]:.1f}</td><td>{x["makespan_min"]:.1f}</td>'
        f'<td>{x["late_orders"]} / {x["late_min"]:.1f}</td></tr>'
        for x in c["sweep"])
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>拆批固定开销 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 22px 40px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub{{color:#8ea5bf;font-size:13px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:20px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin-bottom:14px}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.note{{color:#8ea5bf;font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>拆批固定开销 · 首件、追溯与搬运</h1>
<div class="sub">默认 4 min/批（首件 2 + 追溯 1 + 搬运 1） · 0–12 min/批扫描 · 450 件 PLATE-01 · due 230 min</div>
<div class="cards">{cards}</div>
<h2>对固定/预留/拆批的影响</h2>
<table><tr><th>范围</th><th>固定 末单/延期</th><th>预留 末单/延期</th><th>拆批 h=0</th><th>拆批 h=4</th><th>阈值 末单/延期</th><th>默认结论</th></tr>{rows}</table>
<h2>开销扫描</h2>
<table><tr><th>范围</th><th>开销/批</th><th>件数</th><th>CELL-01 结束</th><th>CELL-02 结束</th><th>末单</th><th>延期</th></tr>{sweep_rows}</table>
<p class="note">{html.escape(c['finding'])} 结果不回写 PLC，不代表实际拆批成本承诺。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="拆批固定开销：首件/追溯/搬运")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_split_overhead()
    out = Path(args.out) if args.out else DEFAULT_OUT
    paths = write_split_overhead(doc, out)
    for x in doc["comparison"]["headroom"]:
        print(f"[overhead] {x['scope']}: default={x['default_makespan']} / late {x['default_late']} "
              f"headroom={x['makespan_headroom']}/{x['late_headroom']} verdict={x['verdict']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
