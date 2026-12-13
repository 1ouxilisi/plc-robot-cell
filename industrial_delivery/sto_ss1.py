"""STO / SS1 停机时序仿真：补上 REQ-11 的时序证据。

边界：这是时序模型，不是安全回路接线、不是 PL/SIL 认证、不是 SAT。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Iterable

SCHEMA = "plc-scara/safety-stop/1.0"
OUT = Path("out/delivery/sto")

T_DEBOUNCE_MS = 10.0      # 双通道输入滤波
T_RELAY_MS = 15.0         # 安全继电器释放
T_STO_MS = 5.0            # 驱动器 STO 响应
T_DECEL_MS = 90.0         # 机器人减速到零
T_TOTAL_MS = T_DEBOUNCE_MS + T_RELAY_MS + T_STO_MS + T_DECEL_MS   # 120 ms
CHANNEL_SKEW_MS = 20.0    # 单通道滞后超过它就判差动


def build_stop(mode: str = "ss1", channel_skew_ms: float = 0.0,
               decel_ms: float | None = None) -> dict:
    if mode not in ("sto", "ss1"):
        raise ValueError("mode 必须是 sto 或 ss1")
    decel = T_DECEL_MS if decel_ms is None else float(decel_ms)
    relay_at = T_DEBOUNCE_MS + T_RELAY_MS

    events = [
        ("t0", 0.0, "双通道输入断开（安全门/急停）"),
        ("debounce", T_DEBOUNCE_MS, "输入滤波确认"),
        ("relay", relay_at, "安全继电器释放，切驱动使能"),
    ]
    if mode == "sto":
        sto_at = relay_at + T_STO_MS
        events.append(("sto", sto_at, "驱动器 STO：转矩切除"))
        events.append(("standstill", sto_at + decel, "机器人减速到零（自由停车）"))
    else:
        decel_end = relay_at + decel
        sto_at = decel_end + T_STO_MS
        events.append(("ss1_decel", relay_at, "SS1：受控减速开始"))
        events.append(("ss1_decel_end", decel_end, "减速到零"))
        events.append(("sto", sto_at, "驱动器 STO：转矩切除"))

    sto_at = next(e[1] for e in events if e[0] == "sto")
    stop_at = events[-1][1]
    skew = max(0.0, float(channel_skew_ms))
    discrepancy = skew > 0
    detected = discrepancy and skew >= CHANNEL_SKEW_MS
    # 差动被检出时，按较慢通道走完整链路；未检出则按单通道动作（模型里视为危险失效）。
    effective_stop = stop_at + (skew if detected else 0.0)
    safe = detected or not discrepancy

    return {
        "schema": SCHEMA,
        "mode": mode,
        "params": {"debounce_ms": T_DEBOUNCE_MS, "relay_ms": T_RELAY_MS,
                   "sto_ms": T_STO_MS, "decel_ms": decel,
                   "channel_skew_ms": skew, "skew_limit_ms": CHANNEL_SKEW_MS},
        "events": [{"id": e[0], "t_ms": round(e[1], 1), "label": e[2]} for e in events],
        "result": {
            "torque_off_ms": round(sto_at, 1),
            "stop_ms": round(effective_stop, 1),
            "within_120ms": effective_stop <= T_TOTAL_MS,
            "channel_discrepancy": discrepancy,
            "discrepancy_detected": detected,
            "safe_state": safe,
        },
        "boundary": "时序仿真，不含接线、冗余验证、PL/SIL 定级；不能替代认证或现场 SAT。",
    }


def build_report() -> dict:
    cases = [
        ("STO 自由停车", build_stop("sto")),
        ("SS1 受控减速", build_stop("ss1")),
        ("双通道差动 20 ms", build_stop("ss1", channel_skew_ms=20.0)),
        ("减速超时 130 ms", build_stop("ss1", decel_ms=130.0)),
    ]
    rows = []
    for name, doc in cases:
        r = doc["result"]
        rows.append({"case": name, "mode": doc["mode"], "torque_off_ms": r["torque_off_ms"],
                     "stop_ms": r["stop_ms"], "within_120ms": r["within_120ms"],
                     "discrepancy_detected": r["discrepancy_detected"],
                     "safe_state": r["safe_state"]})
    return {
        "schema": SCHEMA,
        "cases": rows,
        "summary": {"total": len(rows),
                    "within_120ms": sum(1 for x in rows if x["within_120ms"]),
                    "discrepancy_detected": sum(1 for x in rows if x["discrepancy_detected"]),
                    "all_stopped": all(x["safe_state"] for x in rows)},
        "boundary": "全部为时序仿真；没有接线、没有安全继电器、没有认证。",
    }


def write_report(out_dir: str | Path = OUT) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    doc = build_report()
    jp = out / "sto_ss1.json"
    jp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"json": str(jp)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="STO/SS1 时序仿真")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_report()
    paths = write_report(args.out)
    print(f"[sto] {doc['summary']}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
