"""验收证据长度：600 s / 143 件能把 OEE 94.6% 说到多准。

OEE 的可用率、性能来自时间账；质量项只有 143 件样本。用 Wilson 区间
估 FPY 的 95% 区间，再乘回 OEE，回答“600 s 验收够不够”。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT

N = 143
GOOD = 140
FPY = GOOD / N
RUN_S = 600.0
UPH = 858.0
OEE = 0.9457446808510505
AVAILABILITY = 0.9892907801418437
PERFORMANCE = 0.9764678471574887
Z = 1.96
TARGETS = (0.02, 0.01, 0.005, 0.0025)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _wilson(k: int, n: int, z: float = Z) -> tuple[float, float]:
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _n_for_margin(p: float, margin: float, z: float = Z) -> int:
    return int(math.ceil(z * z * p * (1.0 - p) / (margin * margin)))


def build_evidence_length() -> dict:
    low, high = _wilson(GOOD, N)
    oee_low = AVAILABILITY * PERFORMANCE * low
    oee_high = AVAILABILITY * PERFORMANCE * high
    rate = N / RUN_S
    scan = []
    for margin in TARGETS:
        n = _n_for_margin(FPY, margin)
        minutes = n / rate / 60.0  # n / (件/s) / 60 = min
        scan.append({
            "margin_pp": _r(margin * 100.0, 2),
            "sample_pcs": n,
            "minutes": _r(minutes),
            "shifts": _r(minutes / 384.0, 2),
        })
    finding = (
        f"600 s 只做了 {N} 件、{GOOD} 件良品，FPY {FPY*100:.1f}% 的 95% 区间是 "
        f"{low*100:.1f}–{high*100:.1f}%；把质量项乘回 OEE，区间是 "
        f"{oee_low*100:.1f}–{oee_high*100:.1f}%。600 s 验收只能证明“大约 91–96%”，"
        f"不能证明 94.6% 这个点值。要把 FPY 误差压到 ±1 个百分点，至少 "
        f"{scan[1]['sample_pcs']} 件 / {scan[1]['minutes']:.0f} min；±0.5 个百分点要 "
        f"{scan[2]['sample_pcs']:,} 件 / {scan[2]['minutes']:.0f} min。"
    )
    return {
        "schema": "plc-scara/evidence-length/1.0",
        "generated_at": _now(),
        "positioning": (
            "验收证据长度：只对质量项做 Wilson 区间，回答 600 s 样本能支持多精确的 OEE；"
            "不是设备能力研究，也不是把仿真当现场验收。"
        ),
        "source": {
            "run_s": RUN_S, "n": N, "good": GOOD, "fpy_pct": _r(FPY * 100.0),
            "uph": UPH, "oee_pct": _r(OEE * 100.0),
            "availability_pct": _r(AVAILABILITY * 100.0),
            "performance_pct": _r(PERFORMANCE * 100.0),
        },
        "interval": {
            "confidence_pct": 95.0,
            "fpy_low_pct": _r(low * 100.0), "fpy_high_pct": _r(high * 100.0),
            "fpy_half_width_pp": _r((high - low) / 2.0 * 100.0, 2),
            "oee_low_pct": _r(oee_low * 100.0), "oee_high_pct": _r(oee_high * 100.0),
            "oee_half_width_pp": _r((oee_high - oee_low) / 2.0 * 100.0, 2),
        },
        "sample_scan": scan,
        "finding": finding,
        "boundaries": [
            "只对质量项（140/143）做区间；可用率、性能来自时间账，未计入抽样误差。",
            "Wilson 区间假设过程稳定、无趋势、无批次相关性；真实产线要按班次/批次分层。",
            "样本件数是按当前 FPY 与节拍外推，不是承诺；换型首件、返修与停机会改变有效样本。",
            "600 s 验收仍是筛选测试，不是能力验收；不替代 FAT/SAT 与统计过程控制。",
        ],
    }


def write_evidence_length(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                          stem: str = "evidence_length") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["margin_pp", "sample_pcs", "minutes", "shifts"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["sample_scan"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>±{x['margin_pp']:.2f} pp</td><td>{x['sample_pcs']:,}</td>"
        f"<td>{x['minutes']:.0f}</td><td>{x['shifts']:.2f}</td></tr>"
        for x in doc["sample_scan"])
    it = doc["interval"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>验收证据长度 · PLC × SCARA</title>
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
<h1>600 s 验收，能把 OEE 94.6% 说到多准</h1>
<div class="sub">143 件 / 140 良品 · FPY {doc['source']['fpy_pct']:.1f}% · 95% Wilson 区间 · 时间账 OEE {doc['source']['oee_pct']:.1f}%</div>
<div class="cards">
<div class="card"><div class="k">FPY 95% 区间</div><div class="v">{it['fpy_low_pct']:.1f}–{it['fpy_high_pct']:.1f}%</div><div class="s">±{it['fpy_half_width_pp']:.2f} pp</div></div>
<div class="card"><div class="k">OEE 95% 区间</div><div class="v">{it['oee_low_pct']:.1f}–{it['oee_high_pct']:.1f}%</div><div class="s">±{it['oee_half_width_pp']:.2f} pp</div></div>
<div class="card"><div class="k">当前样本</div><div class="v">{N} 件</div><div class="s">600 s / 143 件</div></div>
</div>
<div class="verdict">{html.escape(doc['finding'])}</div>
<h2>要跑多久</h2>
<table><tr><th>FPY 误差目标</th><th>样本件数</th><th>分钟</th><th>等效班次</th></tr>{rows}</table>
<p class="note">只对质量项做区间；可用率、性能来自时间账，未计入抽样误差。Wilson 区间假设过程稳定、无趋势、无批次相关性。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="验收证据长度")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_evidence_length()
    paths = write_evidence_length(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[evidence] n={N}  fpy={doc['source']['fpy_pct']}%  "
          f"oee-ci={doc['interval']['oee_low_pct']}-{doc['interval']['oee_high_pct']}%")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
