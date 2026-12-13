"""仿真产线数据：生成一周遥测，并注入 9 类数据缺陷，用来演练质量门。

边界：全部为生成数据，不对应任何真实产线；用于验证接入与门禁，不做真实结论。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import datetime
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/plant-sim/1.0"
OUT = Path("out/sim/SIM-01")

START = datetime(2026, 12, 7, 0, 0, 0)


def _signals():
    return [
        ("Line-01", "OperationalData/State", "state"),
        ("Line-01", "OperationalData/Count", "count"),
        ("Line-01", "OperationalData/Rework", "count"),
        ("Cell-01", "OperationalData/PartsOnBelt", "count"),
        ("PLC-01", "Program/ScanCount", "count"),
        ("Robot-01", "Kinematics/Q1", "deg"),
        ("Robot-01", "Kinematics/Q2", "deg"),
        ("Robot-01", "Kinematics/X", "mm"),
        ("Robot-01", "Kinematics/Y", "mm"),
        ("Robot-01", "Kinematics/Z", "mm"),
        ("Robot-01", "OperationalData/State", "state"),
    ]


def generate_clean(days: float = 7.0, interval_s: float = 120.0, seed: int = 11,
                   rate_pcs_per_s: float | None = None):
    """生成干净遥测：状态机 16 min 运行 / 2 min 待机，计数连续累加。"""
    rnd = random.Random(seed)
    steps = int(days * 24 * 3600 / interval_s)
    rows: list[dict] = []
    count = 0.0
    rework = 0.0
    scans = 0.0
    start = START.timestamp()
    cycle_steps = int(18 * 60 / interval_s)
    run_steps = int(16 * 60 / interval_s)
    for i in range(steps):
        t = start + i * interval_s
        phase = i % cycle_steps
        running = phase < run_steps
        nominal = 143 / 600.0 if rate_pcs_per_s is None else float(rate_pcs_per_s)
        rate = nominal if running else 0.0     # 件/秒
        count += rate * interval_s + rnd.uniform(-0.1, 0.1)
        if rnd.random() < 0.004 and running:
            rework += 1
        scans += interval_s * 100.0                # 10 ms 扫描
        wip = 12 + (count % 8) if running else 3
        q1 = 35 + 18 * (0 if not running else (1 if phase % 2 else -1)) + rnd.uniform(-0.3, 0.3)
        q2 = -20 + 12 * (0 if not running else (1 if phase % 3 == 0 else -1)) + rnd.uniform(-0.3, 0.3)
        x = 420 + (count % 40) * 6
        y = 180 + rnd.uniform(-2, 2)
        z = 60 + (0 if running else 25)
        vals = {
            ("Line-01", "OperationalData/State"): 1.0 if running else 0.0,
            ("Line-01", "OperationalData/Count"): round(count, 1),
            ("Line-01", "OperationalData/Rework"): rework,
            ("Cell-01", "OperationalData/PartsOnBelt"): wip,
            ("PLC-01", "Program/ScanCount"): round(scans, 1),
            ("Robot-01", "Kinematics/Q1"): round(q1, 1),
            ("Robot-01", "Kinematics/Q2"): round(q2, 1),
            ("Robot-01", "Kinematics/X"): round(x, 1),
            ("Robot-01", "Kinematics/Y"): round(y, 1),
            ("Robot-01", "Kinematics/Z"): round(z, 1),
            ("Robot-01", "OperationalData/State"): 1.0 if running else 0.0,
        }
        for asset, signal, unit in _signals():
            rows.append({"ts": f"{t:.1f}", "asset_id": asset, "signal": signal,
                         "value": str(vals[(asset, signal)]), "unit": unit})
    return rows


INJECTION = [
    ("duplicate_key", 300, "整行重复（同 ts+asset+signal）"),
    ("bad_ts", 200, "时间戳写成日期字符串"),
    ("empty_key", 50, "asset_id 为空"),
    ("bad_value", 100, "value 写成 n/a"),
    ("unknown_signal", 80, "信号不在对照表"),
    ("unit_mismatch", 500, "单位写成 ms"),
    ("out_of_order", 100, "时间戳回退 1 小时"),
    ("outlier", 40, "数值 99999"),
    ("missing", 2800, "Line-01 Count 断档约 4 天"),
]


def inject(rows: list[dict], seed: int = 23):
    """按固定清单注入缺陷；返回 (dirty_rows, truth)。"""
    rnd = random.Random(seed)
    dirty = [dict(r) for r in rows]
    truth = []
    used: set[int] = set()
    for code, count, note in INJECTION:
        affected = 0
        if code == "missing":
            target = [i for i, r in enumerate(dirty)
                      if r["asset_id"] == "Line-01" and r["signal"] == "OperationalData/Count"]
            step = len(target) / count
            for k in range(count):
                dirty[target[int(k * step)]]["_drop"] = True
                affected += 1
        elif code == "duplicate_key":
            for _ in range(count):
                dirty.append(dict(rnd.choice(dirty)))
            affected = count
        else:
            candidates = [i for i in range(len(dirty)) if i not in used]
            idx = rnd.sample(candidates, count)
            used.update(idx)
            for i in idx:
                if code == "bad_ts":
                    dirty[i]["ts"] = "07/12/2026 08:00"
                elif code == "empty_key":
                    dirty[i]["asset_id"] = ""
                elif code == "bad_value":
                    dirty[i]["value"] = "n/a"
                elif code == "unknown_signal":
                    dirty[i]["signal"] = "Misc/Unknown"
                elif code == "unit_mismatch":
                    dirty[i]["unit"] = "ms"
                elif code == "out_of_order":
                    dirty[i]["ts"] = f"{float(dirty[i]['ts']) - 3600:.1f}"
                elif code == "outlier":
                    dirty[i]["value"] = "99999"
                affected += 1
        truth.append({"code": code, "injected": affected, "note": note})
    out = [r for r in dirty if not r.get("_drop")]
    return out, truth


def write_csv(rows: list[dict], path: str | Path) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["ts", "asset_id", "signal", "value", "unit"])
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in ("ts", "asset_id", "signal", "value", "unit")})
    return str(p)


def build(out_dir: str | Path = OUT, days: float = 7.0, interval_s: float = 120.0,
          seed: int = 11, rate_pcs_per_s: float | None = None) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    clean = generate_clean(days, interval_s, seed, rate_pcs_per_s)
    dirty, truth = inject(clean)
    raw = write_csv(dirty, out / "plant-raw.csv")
    cleaned = write_csv(clean, out / "plant-clean.csv")
    doc = {
        "schema": SCHEMA,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "days": days, "interval_s": interval_s,
        "rate_pcs_per_s": round(rate_pcs_per_s, 4) if rate_pcs_per_s else None,
        "stats": {"clean_rows": len(clean), "raw_rows": len(dirty),
                  "injected_types": len(truth),
                  "injected_rows": sum(t["injected"] for t in truth)},
        "truth": truth,
        "files": {"raw": raw, "clean": cleaned},
        "boundary": "全部为生成数据，不对应任何真实产线；只用于演练接入与门禁。",
    }
    (out / "sim-truth.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    return doc


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="仿真产线一周遥测 + 缺陷注入")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--interval", type=float, default=120.0)
    ap.add_argument("--case", default=None, help="按 case 的需求折算节拍生成")
    args = ap.parse_args(list(argv) if argv is not None else None)
    rate = None
    if args.case:
        case = json.loads(Path(args.case).read_text(encoding="utf-8"))
        rate = float(case["demand_pcs_per_shift"]) / 28800.0
    doc = build(args.out, args.days, args.interval, rate_pcs_per_s=rate)
    print(f"[plant-sim] clean={doc['stats']['clean_rows']} raw={doc['stats']['raw_rows']} "
          f"injected={doc['stats']['injected_rows']}")


if __name__ == "__main__":
    main()
