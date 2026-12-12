"""产品组合产能：同样 5,100 件，换一个组合就装不进一个班。

节拍按 PLATE-01/02/03 的 cycle_time_s 折算；换型按 6 min 基数 + 产品对
附加分钟，枚举最优顺序。只算单班、齐套、无延期的容量账，不接报价。
"""
from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run import DEFAULT_CHANGEOVER_MATRIX, PRODUCTS
from .order_run_parallel import DEFAULT_OUT

TOTAL_PCS = 5100
SHIFT_MIN = 384.0
BASE_UPH = 858.0
BASE_CYCLE_S = 3.55
INITIAL_PRODUCT = "PLATE-02"

SCENARIOS = [
    ("current", "当前组合（P02 1,800 + P01 1,500 + P03 1,200 + P02 600）",
     [("WO-002", "PLATE-02", 1800), ("WO-005", "PLATE-02", 600),
      ("WO-003", "PLATE-01", 1500), ("WO-004", "PLATE-03", 1200)]),
    ("all_p01", "全 PLATE-01 标准板", [("ALL-01", "PLATE-01", 5100)]),
    ("all_p02", "全 PLATE-02 加厚板", [("ALL-02", "PLATE-02", 5100)]),
    ("all_p03", "全 PLATE-03 薄板", [("ALL-03", "PLATE-03", 5100)]),
    ("equal_mix", "三等分（P01/P02/P03 各 1,700）",
     [("EQ-01", "PLATE-01", 1700), ("EQ-02", "PLATE-02", 1700), ("EQ-03", "PLATE-03", 1700)]),
    ("p02_heavy", "P02 偏重（3,000 / 1,050 / 1,050）",
     [("HV-02", "PLATE-02", 3000), ("HV-01", "PLATE-01", 1050), ("HV-03", "PLATE-03", 1050)]),
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _uph(product_id: str) -> float:
    return BASE_UPH * BASE_CYCLE_S / max(PRODUCTS[product_id].cycle_time_s, 0.001)


def _best_sequence(orders: list[tuple[str, str, int]]) -> tuple[list[tuple[str, str, int]], float]:
    best = None
    for perm in itertools.permutations(orders):
        setup = 0.0
        prev = INITIAL_PRODUCT
        for _, product, _ in perm:
            setup += DEFAULT_CHANGEOVER_MATRIX.minutes(prev, product)
            prev = product
        key = (setup, tuple(x[1] for x in perm))
        if best is None or key < best[0]:
            best = (key, list(perm), setup)
    assert best is not None
    return best[1], best[2]


def _scenario(name: str, label: str, orders: list[tuple[str, str, int]]) -> dict:
    seq, setup = _best_sequence(orders)
    run = sum(qty / _uph(product) * 60.0 for _, product, qty in seq)
    load = run + setup
    return {
        "name": name, "label": label,
        "sequence": [{"order_id": oid, "product": p, "qty": q} for oid, p, q in seq],
        "run_min": _r(run), "setup_min": _r(setup), "load_min": _r(load),
        "slack_min": _r(SHIFT_MIN - load),
        "over_min": _r(max(0.0, load - SHIFT_MIN)),
        "fits": load <= SHIFT_MIN,
    }


def build_mix_capacity() -> dict:
    rows = [_scenario(n, l, o) for n, l, o in SCENARIOS]
    by = {x["name"]: x for x in rows}
    current = by["current"]
    all_p02 = by["all_p02"]
    runs = [x["run_min"] for x in rows]
    finding = (
        f"同样 {TOTAL_PCS:,} 件、同样单班 {SHIFT_MIN:.0f} min，只换产品组合，纯运行时间就从 "
        f"{min(runs):.1f} min 摆到 {max(runs):.1f} min，差 {max(runs)-min(runs):.1f} min。"
        f"当前组合 {current['load_min']:.1f} min、只余 {current['slack_min']:.1f} min；"
        f"全 PLATE-02 加厚板即使不换型也要 {all_p02['load_min']:.1f} min、超 "
        f"{all_p02['over_min']:.1f} min。接单不能只看总件数，要先看产品组合。"
    )
    return {
        "schema": "plc-scara/mix-capacity/1.0",
        "generated_at": _now(),
        "positioning": (
            "产品组合产能：固定 5,100 件/单班，比较当前组合、全单产品、均分与 P02 偏重；"
            "只算节拍+换型的时间账，不含报价、物料与交期。"
        ),
        "source": {
            "total_pcs": TOTAL_PCS, "shift_min": SHIFT_MIN,
            "base_uph": BASE_UPH, "base_cycle_s": BASE_CYCLE_S,
            "initial_product": INITIAL_PRODUCT,
            "products": {k: {"cycle_time_s": v.cycle_time_s, "uph": _r(_uph(k))}
                         for k, v in PRODUCTS.items()},
        },
        "scenarios": rows,
        "range": {
            "run_min_min": _r(min(runs)), "run_min_max": _r(max(runs)),
            "run_swing_min": _r(max(runs) - min(runs)),
            "all_p02_over_min": all_p02["over_min"],
            "current_slack_min": current["slack_min"],
        },
        "finding": finding,
        "boundaries": [
            "只算单班 384 min、物料齐套、无延期；不建模多班、加班、插单与 due。",
            "换型按 6 min 基数 + 产品对附加分钟，顺序取枚举最优；实际换型受人员与程序验证影响。",
            "5,100 件按订单件计，未叠加 FPY 与返修二次占用；产品 cycle_time 是演示变体，不是实测。",
            "不接报价、毛利率与设备价格；组合变化对质量与能耗的影响另算。",
        ],
    }


def write_mix_capacity(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                       stem: str = "mix_capacity") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["name", "label", "run_min", "setup_min", "load_min", "slack_min",
              "over_min", "fits"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["scenarios"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{x['run_min']:.1f}</td>"
        f"<td>{x['setup_min']:.1f}</td><td>{x['load_min']:.1f}</td>"
        f"<td>{x['slack_min']:.1f}</td><td>{x['over_min']:.1f}</td>"
        f"<td>{'是' if x['fits'] else '否'}</td></tr>"
        for x in doc["scenarios"])
    r = doc["range"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>产品组合产能 · PLC × SCARA</title>
<style>
body{{background:#0b1220;color:#dbe7f5;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 42px}}
h1{{font-size:26px;margin:0 0 6px}} h2{{font-size:17px;margin:26px 0 10px;color:#9fd0ff}}
.sub,.note{{color:#8ea5bf;font-size:12px}} .cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}
.card{{background:#111d31;border:1px solid #20344f;border-radius:10px;padding:14px 16px}}
.k{{color:#8ea5bf;font-size:11px;letter-spacing:.12em}} .v{{font-size:22px;font-weight:700;margin:4px 0}} .s{{color:#8ea5bf;font-size:12px}}
table{{width:100%;border-collapse:collapse;background:#0f1a2b;border:1px solid #20344f;margin:12px 0}}
th,td{{padding:8px 9px;border-bottom:1px solid #1b2b42;text-align:left;font-size:13px}}
th{{background:#132139;color:#9fd0ff}} tr:last-child td{{border-bottom:0}}
.verdict{{background:#132139;border-left:4px solid #ffb020;padding:12px 14px;margin:16px 0;font-size:14px}}
</style></head><body><div class="wrap">
<h1>产品组合产能：同样 5,100 件，差 46.2 min</h1>
<div class="sub">单班 {SHIFT_MIN:.0f} min · 5,100 件 · 当前组合 vs 全单产品 vs 均分</div>
<div class="cards">
<div class="card"><div class="k">纯运行最短</div><div class="v">{r['run_min_min']:.1f} min</div><div class="s">全 PLATE-03 薄板</div></div>
<div class="card"><div class="k">纯运行最长</div><div class="v">{r['run_min_max']:.1f} min</div><div class="s">全 PLATE-02 加厚板</div></div>
<div class="card"><div class="k">组合摆幅</div><div class="v">{r['run_swing_min']:.1f} min</div><div class="s">同一批量、同一台设备</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>组合产能账</h2>
<table><tr><th>组合</th><th>运行 min</th><th>换型 min</th><th>负荷 min</th><th>余量 min</th><th>超时 min</th><th>单班可行</th></tr>{rows}</table>
<p class="note">换型按 6 min 基数 + 产品对附加分钟，顺序取枚举最优；只算单班、齐套、无延期。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="产品组合产能")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_mix_capacity()
    paths = write_mix_capacity(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[mix] run={doc['range']['run_min_min']}-{doc['range']['run_min_max']}min  "
          f"swing={doc['range']['run_swing_min']}min  all-p02-over={doc['range']['all_p02_over_min']}min")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
