"""只读 HMI：通过 Modbus TCP 轮询软 PLC，终端打印状态行。

用法：
    python -m hmi.live_demo --port 15020       # 另一个终端起演示单元
    python -m hmi.watch --port 15020 --seconds 10
"""
from __future__ import annotations

import argparse
import time

from plc.modbus_server import read_coils, read_discrete_inputs, read_registers

STATUS = {0: "STOP", 1: "RUN", 2: "CYCLE", 3: "FAULT", 4: "BINFULL"}
IN_LABELS = ["START", "STOP", "ESTOP", "DOOR", "PE1", "READY", "BUSY", "DONE",
             "FAULT", "BIN_B", "", "", "", "", "RESET"]
OUT_LABELS = ["BELT", "STOPPER", "START", "GREEN", "YELLOW", "RED", "BUZZER"]


def snapshot(host: str = "127.0.0.1", port: int = 15020) -> dict:
    regs = read_registers(host, port, 0, 6)
    coils = read_coils(host, port, 0, 7)
    inputs = read_discrete_inputs(host, port, 0, 15)
    return {
        "counter": regs[0], "bin_a": regs[1], "bin_b": regs[2], "rework": regs[3],
        "scan": regs[4], "status": regs[5],
        "outputs": dict(zip(OUT_LABELS, coils)),
        "inputs": dict(zip(IN_LABELS, inputs)),
    }


def _dot(v: bool) -> str:
    return "●" if v else "○"


def format_line(snap: dict, elapsed: float) -> str:
    return (
        f"[{elapsed:6.1f}s] {STATUS.get(snap['status'], '?'):7s} "
        f"C1={snap['counter']:4d} A={snap['bin_a']:2d} B={snap['bin_b']:2d} R={snap['rework']:2d} "
        f"| {_dot(snap['outputs']['BELT'])}belt {_dot(snap['outputs']['STOPPER'])}stop "
        f"{_dot(snap['outputs']['GREEN'])}G {_dot(snap['outputs']['YELLOW'])}Y {_dot(snap['outputs']['RED'])}R"
        f" | PE{_dot(snap['inputs']['PE1'])} Ready{_dot(snap['inputs']['READY'])} "
        f"Busy{_dot(snap['inputs']['BUSY'])} Done{_dot(snap['inputs']['DONE'])} Fault{_dot(snap['inputs']['FAULT'])}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=15020)
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--interval", type=float, default=0.5)
    args = ap.parse_args()
    t0 = time.time()
    while time.time() - t0 < args.seconds:
        try:
            snap = snapshot(args.host, args.port)
            print(format_line(snap, time.time() - t0), flush=True)
        except OSError as exc:
            print(f"连接失败：{exc}", flush=True)
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
