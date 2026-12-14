"""真实数据接入适配器：把客户 CSV/JSON 变成可复算的标准化遥测。

不是新仿真：只做 schema、单位、时间戳、重复、缺失、异常值六道质量门。
边界：样例数据只用于演示接入流程；通过质量门不等于数据能直接用于安全/验收。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "plc-scara/data-intake/1.0"
OUT = Path("out/delivery/intake")
REQUIRED = ("ts", "asset_id", "signal", "value")
OPTIONAL = ("unit",)

# 动态信号的最小已知集合；未知信号只告警，不拒绝，方便客户先接再补映射。
KNOWN_SIGNALS = {
    ("Line-01", "OperationalData/State"),
    ("Line-01", "OperationalData/Count"),
    ("Line-01", "OperationalData/Rework"),
    ("Cell-01", "OperationalData/PartsOnBelt"),
    ("PLC-01", "Program/ScanCount"),
    ("Robot-01", "Kinematics/Q1"),
    ("Robot-01", "Kinematics/Q2"),
    ("Robot-01", "Kinematics/X"),
    ("Robot-01", "Kinematics/Y"),
    ("Robot-01", "Kinematics/Z"),
    ("Robot-01", "OperationalData/State"),
}

EXPECTED_UNITS = {
    ("Line-01", "OperationalData/State"): "state",
    ("Line-01", "OperationalData/Count"): "count",
    ("Line-01", "OperationalData/Rework"): "count",
    ("Cell-01", "OperationalData/PartsOnBelt"): "count",
    ("PLC-01", "Program/ScanCount"): "count",
    ("Robot-01", "Kinematics/Q1"): "deg",
    ("Robot-01", "Kinematics/Q2"): "deg",
    ("Robot-01", "Kinematics/X"): "mm",
    ("Robot-01", "Kinematics/Y"): "mm",
    ("Robot-01", "Kinematics/Z"): "mm",
    ("Robot-01", "OperationalData/State"): "state",
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def read_csv(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def read_xlsx(path: str | Path) -> list[dict[str, Any]]:
    """读第一个工作表：首行表头，其余为数据行。"""
    from openpyxl import load_workbook

    wb = load_workbook(Path(path), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows_iter = ws.iter_rows(values_only=True)
    header = next(rows_iter, None)
    if not header:
        return []
    keys = [str(h).strip() if h is not None else "" for h in header]
    out = []
    for values in rows_iter:
        if values is None or all(v is None for v in values):
            continue
        row = {}
        for key, value in zip(keys, values):
            if not key:
                continue
            row[key] = "" if value is None else value
        out.append(row)
    wb.close()
    return out


def read_table(path: str | Path) -> list[dict[str, Any]]:
    """按后缀派发：.xlsx/.xlsm 走 Excel，其余按 CSV。"""
    suffix = Path(path).suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    return read_csv(path)


def read_json(path: str | Path) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return [dict(row) for row in data["rows"]]
    if isinstance(data, list):
        return [dict(row) for row in data]
    raise ValueError("JSON 必须是数组，或 {'rows': [...]}")


def sample_rows() -> list[dict[str, Any]]:
    """干净样例：3 个信号 × 12 个采样点；只用于演示接入流程。"""
    rows = []
    for i in range(12):
        rows.extend([
            {"ts": i, "asset_id": "Line-01", "signal": "OperationalData/Count",
             "value": 12 * i, "unit": "count"},
            {"ts": i, "asset_id": "Robot-01", "signal": "Kinematics/Q1",
             "value": 10 + i * 0.5, "unit": "deg"},
            {"ts": i, "asset_id": "Robot-01", "signal": "Kinematics/X",
             "value": 420 - i * 0.2, "unit": "mm"},
        ])
    return rows


def validate_rows(rows: list[dict[str, Any]], expected_interval_s: float = 1.0,
                  outlier_z: float = 4.0) -> dict:
    rows = [dict(r) for r in rows]
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    normalized: list[dict[str, Any]] = []

    if rows:
        columns = set(rows[0].keys())
        missing = [c for c in REQUIRED if c not in columns]
        if missing:
            errors.append({"code": "missing_column", "row": 0,
                           "message": "缺列：" + "、".join(missing)})
            return _report(rows, normalized, errors, warnings, expected_interval_s)

    seen: dict[tuple[float, str, str], int] = {}
    unknown: set[tuple[str, str]] = set()
    bad_units: set[tuple[str, str, str]] = set()
    out_of_order = 0
    last_ts: float | None = None

    for idx, row in enumerate(rows, start=1):
        ts = _as_float(row.get("ts"))
        asset = str(row.get("asset_id", "")).strip()
        signal = str(row.get("signal", "")).strip()
        value = row.get("value")
        unit = str(row.get("unit", "")).strip()

        if ts is None:
            errors.append({"code": "bad_ts", "row": idx, "message": "ts 不是数字"})
            continue
        if not asset or not signal:
            errors.append({"code": "empty_key", "row": idx, "message": "asset_id/signal 为空"})
            continue
        if value is None or str(value).strip() == "":
            errors.append({"code": "bad_value", "row": idx, "message": "value 为空"})
            continue
        try:
            numeric = float(str(value).strip().replace(",", ""))
        except ValueError:
            errors.append({"code": "bad_value", "row": idx, "message": f"value 不是数字：{value}"})
            continue
        if not math.isfinite(numeric):
            errors.append({"code": "bad_value", "row": idx,
                           "message": f"value 不是有限数：{value}"})
            continue

        key = (ts, asset, signal)
        if key in seen:
            warnings.append({"code": "duplicate_key", "row": idx,
                             "message": f"重复键，保留第 {seen[key]} 行"})
            continue
        seen[key] = idx

        pair = (asset, signal)
        if pair not in KNOWN_SIGNALS:
            unknown.add(pair)
        expected_unit = EXPECTED_UNITS.get(pair)
        if expected_unit and unit and unit != expected_unit:
            bad_units.add((asset, signal, unit))

        if last_ts is not None and ts < last_ts:
            out_of_order += 1
        last_ts = ts

        normalized.append({"ts": ts, "asset_id": asset, "signal": signal,
                           "value": value, "unit": unit})

    for pair in sorted(unknown):
        warnings.append({"code": "unknown_signal", "row": 0,
                         "message": f"未知信号：{pair[0]} / {pair[1]}"})
    for asset, signal, unit in sorted(bad_units):
        warnings.append({"code": "unit_mismatch", "row": 0,
                         "message": f"单位不一致：{asset} / {signal} = {unit}，"
                                    f"期望 {EXPECTED_UNITS[(asset, signal)]}"})
    if out_of_order:
        warnings.append({"code": "out_of_order", "row": 0,
                         "message": f"{out_of_order} 行时间戳倒退；已按 ts 排序"})

    normalized.sort(key=lambda r: (r["ts"], r["asset_id"], r["signal"]))

    # 缺失率：每个 (asset, signal) 在时间跨度内应有的采样点数 vs 实际唯一点数。
    groups: dict[tuple[str, str], list[float]] = {}
    for r in normalized:
        groups.setdefault((r["asset_id"], r["signal"]), []).append(r["ts"])
    total_expected = 0
    total_missing = 0
    interval = max(float(expected_interval_s), 1e-9)
    for pair, ts_list in groups.items():
        if pair not in KNOWN_SIGNALS:
            continue  # 未知信号不参与缺失率，避免稀疏组把整体拉偏
        if not ts_list:
            continue
        unique = sorted(set(ts_list))
        span = unique[-1] - unique[0]
        expected = int(math.floor(span / interval)) + 1
        total_expected += expected
        total_missing += max(0, expected - len(unique))
    missing_rate = (total_missing / total_expected) if total_expected else 0.0

    # 异常值：只对数值型信号做 z-score；样本不足 3 个时跳过。
    outliers = 0
    for (asset, signal), ts_list in groups.items():
        values = []
        for r in normalized:
            if r["asset_id"] == asset and r["signal"] == signal:
                v = _as_float(r["value"])
                if v is not None:
                    values.append(v)
        if len(values) < 3:
            continue
        mean = statistics.fmean(values)
        stdev = statistics.pstdev(values)
        if stdev <= 1e-12:
            continue
        outliers += sum(1 for v in values if abs((v - mean) / stdev) > outlier_z)
    if outliers:
        warnings.append({"code": "outlier", "row": 0,
                         "message": f"{outliers} 个数值点 |z|>{outlier_z}；先确认量程/单位，不要直接删"})

    return _report(rows, normalized, errors, warnings, expected_interval_s,
                   missing_rate=missing_rate, outliers=outliers)


def _report(rows: list[dict[str, Any]], normalized: list[dict[str, Any]],
            errors: list[dict[str, Any]], warnings: list[dict[str, Any]],
            expected_interval_s: float, missing_rate: float = 0.0,
            outliers: int = 0) -> dict:
    assets = sorted({r["asset_id"] for r in normalized})
    signals = sorted({f'{r["asset_id"]}/{r["signal"]}' for r in normalized})
    ts_values = [r["ts"] for r in normalized]
    span = (max(ts_values) - min(ts_values)) if ts_values else 0.0
    gates = [
        {"id": "schema", "label": "必需列", "status": "fail" if any(e["code"] == "missing_column" for e in errors) else "pass",
         "detail": "ts / asset_id / signal / value"},
        {"id": "timestamps", "label": "时间戳", "status": "fail" if any(e["code"] == "bad_ts" for e in errors) else "pass",
         "detail": f"期望间隔 {expected_interval_s:g}s"},
        {"id": "duplicates", "label": "重复键", "status": "warn" if any(w["code"] == "duplicate_key" for w in warnings) else "pass",
         "detail": "重复键已去重，保留首行"},
        {"id": "units", "label": "单位", "status": "warn" if any(w["code"] == "unit_mismatch" for w in warnings) else "pass",
         "detail": "未知单位只告警，不拒绝"},
        {"id": "missing", "label": "缺失率", "status": "warn" if missing_rate > 0.05 else "pass",
         "detail": f"{missing_rate * 100:.1f}%"},
        {"id": "outliers", "label": "异常值", "status": "warn" if outliers else "pass",
         "detail": f"{outliers} 个 |z|>4"},
    ]
    accepted = not errors
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "accepted": accepted,
        "stats": {
            "rows_total": len(rows), "rows_valid": len(normalized),
            "rows_rejected": len(rows) - len(normalized),
            "assets": len(assets), "signals": len(signals),
            "time_span_s": round(span, 3),
            "expected_interval_s": expected_interval_s,
            "missing_rate": round(missing_rate, 6),
            "outliers": outliers,
        },
        "assets": assets,
        "signals": signals,
        "quality_gates": gates,
        "errors": errors,
        "warnings": warnings,
        "rows": normalized,
        "finding": (
            "通过质量门，可进入复算" if accepted
            else "未通过：先修数据，不要拿坏数据跑结论"
        ),
        "boundary": (
            "样例数据只用于演示接入；通过质量门不等于数据可用于安全/验收。"
            "缺失率、异常值和单位映射必须由客户确认。"
        ),
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>真实数据接入 · 六道质量门</title>
<style>
*{box-sizing:border-box}body{background:#08101d;color:#e6f0fb;font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1100px;margin:0 auto;padding:42px 22px 44px}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:34px;line-height:1.22;margin:10px 0 8px;letter-spacing:-.4px}
.lead{color:#a9bfd6;max-width:860px}
.stats{display:flex;gap:22px;margin:20px 0 8px;flex-wrap:wrap}
.stat .n{font-size:26px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:11px}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:12.5px}
th{background:#0b6bcb;color:#fff;text-align:left;padding:8px}
td{padding:8px;border-bottom:1px solid #1d314a;color:#cfe3fa;vertical-align:top}
td.name{color:#fff;font-weight:600}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:11px;font-weight:700}
.pass{background:#0f3d33;color:#6ee7b7;border:1px solid #1f6f5c}
.warn{background:#3d2f0f;color:#fcd34d;border:1px solid #7a5b16}
.fail{background:#4a1d1d;color:#fca5a5;border:1px solid #7f1d1d}
.note{color:#8ea5bf;font-size:12.5px;border-left:3px solid #27476b;padding-left:12px;margin-top:18px}
</style></head><body><div class="wrap">
<div class="eyebrow">PLC × SCARA / DATA INTAKE / V54</div>
<h1>真实数据接入：六道质量门</h1>
<div class="lead">{finding}</div>
<div class="stats">{stats}</div>
<table><tr><th>质量门</th><th>状态</th><th>说明</th></tr>{gates}</table>
<table><tr><th>错误 / 告警</th><th>行</th><th>信息</th></tr>{issues}</table>
<p class="note">{boundary}</p>
</div></body></html>"""


def render_html(doc: dict) -> str:
    stats = "".join(
        f'<div class="stat"><div class="n">{doc["stats"][k]}</div><div class="l">{label}</div></div>'
        for k, label in [("rows_total", "总行数"), ("rows_valid", "有效行"),
                         ("rows_rejected", "拒绝行"), ("missing_rate", "缺失率"),
                         ("outliers", "异常值")])
    gates = "".join(
        f'<tr><td class="name">{html.escape(g["label"])}</td>'
        f'<td><span class="badge {g["status"]}">{g["status"].upper()}</span></td>'
        f'<td>{html.escape(g["detail"])}</td></tr>' for g in doc["quality_gates"])
    issues = "".join(
        f'<tr><td>{html.escape(i["code"])}</td><td>{i["row"]}</td>'
        f'<td>{html.escape(i["message"])}</td></tr>'
        for i in (doc["errors"] + doc["warnings"]))
    if not issues:
        issues = '<tr><td colspan="3">无错误 / 告警</td></tr>'
    return (TEMPLATE.replace("{stats}", stats).replace("{gates}", gates)
            .replace("{issues}", issues).replace("{finding}", html.escape(doc["finding"]))
            .replace("{boundary}", html.escape(doc["boundary"])))


def write_intake(doc: dict, out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jp = out / "intake.json"
    cp = out / "intake.csv"
    hp = out / "intake.html"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    hp.write_text(render_html(doc), encoding="utf-8")
    fields = ["ts", "asset_id", "signal", "value", "unit"]
    with cp.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(doc["rows"])
    return {"json": str(jp), "csv": str(cp), "html": str(hp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="真实数据接入")
    ap.add_argument("--csv", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--outlier-z", type=float, default=4.0)
    args = ap.parse_args(list(argv) if argv is not None else None)
    if args.csv:
        rows = read_csv(args.csv)
    elif args.json:
        rows = read_json(args.json)
    else:
        rows = sample_rows()
    doc = validate_rows(rows, expected_interval_s=args.interval, outlier_z=args.outlier_z)
    paths = write_intake(doc, args.out)
    print(f"[intake] accepted={doc['accepted']} valid={doc['stats']['rows_valid']} "
          f"rejected={doc['stats']['rows_rejected']} missing={doc['stats']['missing_rate']:.1%}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
