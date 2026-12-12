"""数据新鲜度：同一事件在不同层的最长可见延迟。

PLC 扫描 10 ms、OPC UA 100 ms、MQTT 1 s、看板 5 s、historian 60 s、
班报 480 min。把延迟乘线速折成“可能已经流过的件数”，说明控制层与
信息层的时间尺度差几个数量级：看板能做监督与追溯，不能做急停或质量门。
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

UPH = 858.0
SHIFT_OUTPUT = 5100
SHIFT_MIN = 480.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _r(x: float, n: int = 1) -> float:
    return round(float(x), n)


def _layer(key: str, label: str, period_s: float, decision: str,
           can_stop: bool, note: str) -> dict:
    raw = period_s * UPH / 60.0
    pieces = min(SHIFT_OUTPUT, int(math.ceil(raw - 1e-9)))
    return {
        "key": key, "label": label,
        "period_s": period_s,
        "period_label": (f"{period_s*1000:.0f} ms" if period_s < 1 else
                         f"{period_s:.0f} s" if period_s < 60 else
                         f"{period_s/60:.0f} min"),
        "max_stale_pieces": pieces,
        "share_of_shift_pct": _r(pieces / SHIFT_OUTPUT * 100.0, 2),
        "decision": decision,
        "can_stop_line": can_stop,
        "note": note,
    }


def build_data_freshness() -> dict:
    layers = [
        _layer("plc_scan", "PLC 扫描/联锁", 0.01, "控制/联锁", True,
               "10 ms 扫描；安全与停机动作在这一层"),
        _layer("opcua", "OPC UA 订阅", 0.1, "监督控制", False,
               "100 ms 发布；MES/SCADA 读状态"),
        _layer("mqtt", "MQTT/UNS 遥测", 1.0, "信息层遥测", False,
               "1 Hz 遥测；600 s/600 帧"),
        _layer("dashboard", "看板轮询", 5.0, "监督/追溯", False,
               "5 s 刷新；给人看，不参与联锁"),
        _layer("historian", "historian 批次", 60.0, "批次分析", False,
               "60 s 落盘/查询；用于趋势与复盘"),
        _layer("shift_report", "班报", 480.0 * 60.0, "事后复盘", False,
               "整班 480 min；只能回答“昨天发生了什么”"),
    ]
    plc = layers[0]
    dash = next(x for x in layers if x["key"] == "dashboard")
    hist = next(x for x in layers if x["key"] == "historian")
    shift = layers[-1]
    finding = (
        f"PLC 10 ms 最多 {plc['max_stale_pieces']} 件；MQTT 1 s {layers[2]['max_stale_pieces']} 件；"
        f"看板 5 s {dash['max_stale_pieces']} 件；historian 60 s {hist['max_stale_pieces']} 件；"
        f"班报 480 min 已经是整班 {shift['max_stale_pieces']:,} 件。"
        f"控制层与信息层差 3 个数量级：看板能做监督与追溯，不能做急停或质量门；"
        f"要求“实时”的系统，先问它在哪一层、允许延迟多少。"
    )
    return {
        "schema": "plc-scara/data-freshness/1.0",
        "generated_at": _now(),
        "positioning": (
            "数据新鲜度：把各层刷新/轮询周期折成线速下可能流过的件数；"
            "不是网络时延测量，也不是安全认证或控制性能指标。"
        ),
        "source": {
            "uph": UPH, "shift_output": SHIFT_OUTPUT, "shift_min": SHIFT_MIN,
            "scan_ms": 10, "mqtt_hz": 1, "dashboard_s": 5,
            "historian_s": 60, "opcua_s": 0.1,
        },
        "layers": layers,
        "comparison": {
            "plc_to_dashboard_ratio": _r(dash["period_s"] / plc["period_s"], 0),
            "plc_to_historian_ratio": _r(hist["period_s"] / plc["period_s"], 0),
            "dashboard_pieces": dash["max_stale_pieces"],
            "historian_pieces": hist["max_stale_pieces"],
            "control_layer_max_pieces": plc["max_stale_pieces"],
        },
        "finding": finding,
        "boundaries": [
            "10 ms 是配置扫描周期，不是实测端到端时延；网络抖动、 broker 排队、浏览器渲染都未计入。",
            "件数按 858 UPH 线速折算，并封顶单班 5,100 件；实际停机/降速时会少。",
            "5 s 看板刷新、60 s historian 是演示配置，不是现场承诺；不同系统可调。",
            "不是安全认证：安全功能必须由安全回路/安全 PLC 完成，不能依赖看板或 MQTT。",
            "不建模时钟同步、数据丢包、重传与乱序；不回写 PLC/MES。",
        ],
    }


def write_data_freshness(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                         stem: str = "data_freshness") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; csv_path = out / f"{stem}.csv"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["key", "label", "period_s", "period_label", "max_stale_pieces",
              "share_of_shift_pct", "decision", "can_stop_line"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader()
        for x in doc["layers"]:
            w.writerow({k: x.get(k) for k in fields})
    rows = "".join(
        f"<tr><td>{html.escape(x['label'])}</td><td>{html.escape(x['period_label'])}</td>"
        f"<td>{x['max_stale_pieces']:,}</td><td>{x['share_of_shift_pct']:.2f}%</td>"
        f"<td>{html.escape(x['decision'])}</td>"
        f"<td>{'是' if x['can_stop_line'] else '否'}</td></tr>"
        for x in doc["layers"])
    s, f = doc["source"], doc["finding"]
    html_text = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>数据新鲜度 · PLC × SCARA</title>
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
<h1>数据新鲜度：看板 5 s = 72 件</h1>
<div class="sub">线速 {s['uph']:.0f} UPH · 单班 {s['shift_output']:,} 件 · 配置周期，不是实测时延</div>
<div class="cards">
<div class="card"><div class="k">PLC 10 ms</div><div class="v">{doc['layers'][0]['max_stale_pieces']} 件</div><div class="s">控制/联锁</div></div>
<div class="card"><div class="k">MQTT 1 s</div><div class="v">{doc['layers'][2]['max_stale_pieces']} 件</div><div class="s">信息层遥测</div></div>
<div class="card"><div class="k">看板 5 s</div><div class="v">{doc['layers'][3]['max_stale_pieces']} 件</div><div class="s">监督/追溯</div></div>
</div>
<div class="verdict">{html.escape(f)}</div>
<h2>各层最长可见延迟</h2>
<table><tr><th>层</th><th>周期</th><th>可能流过件数</th><th>占整班</th><th>用途</th><th>能停机</th></tr>{rows}</table>
<p class="note">10 ms 是扫描周期，不是端到端实测；件数按 858 UPH 封顶单班 5,100 件；安全功能必须由安全回路/安全 PLC 完成。</p>
</div></body></html>"""
    html_path.write_text(html_text, encoding="utf-8")
    return {"json": str(json_path), "csv": str(csv_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="数据新鲜度")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_data_freshness()
    paths = write_data_freshness(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[freshness] plc={doc['layers'][0]['max_stale_pieces']}  "
          f"mqtt={doc['layers'][2]['max_stale_pieces']}  "
          f"dash={doc['layers'][3]['max_stale_pieces']}  "
          f"hist={doc['layers'][4]['max_stale_pieces']}")
    print(f"  {doc['finding']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
