"""Modbus TCP HIL-lite：PLC 逻辑与单元仿真分离，通过线圈/寄存器交换 I/O。

拓扑：
    单元仿真（RemotePLC 代理） ⇄ Modbus TCP 从站 ⇄ PLC 线程（SoftPLC）
                                      │
                                      └─ 可替换为 OpenPLC / CODESYS 的 Modbus 主站

这不是实机 HIL，但把“同一个进程里直接调 PLC 对象”拆成了网络 I/O，
以后换成 OpenPLC 只需替换 PLC 侧程序，单元侧不用改。
"""
from __future__ import annotations

import argparse
import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .runtime import SoftPLC

ROOT = Path(__file__).resolve().parents[1]
INPUT_ADDRS = [f"%I0.{i}" for i in range(8)] + ["%I1.0", "%I1.1", "%I1.4"]
OUTPUT_ADDRS = [f"%Q0.{i}" for i in range(8)]
STATUS_ADDRS = {"%M0.0": 8, "%M0.1": 9, "%M0.3": 10, "%M1.1": 11, "%M2.0": 12}
COIL_COUNT = 16
REG_COUNT = 16


def _pack_bits(bits: list[bool]) -> bytes:
    out = bytearray((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        if b:
            out[i // 8] |= 1 << (i % 8)
    return bytes(out)


def _unpack_bits(data: bytes, qty: int) -> list[bool]:
    return [bool(data[i // 8] & (1 << (i % 8))) for i in range(qty)]


@dataclass
class HilDataStore:
    """单元与 PLC 之间的过程映像。inputs=单元→PLC，outputs=PLC→单元。"""
    inputs: list[bool] = field(default_factory=lambda: [False] * COIL_COUNT)
    outputs: list[bool] = field(default_factory=lambda: [False] * COIL_COUNT)
    registers: list[int] = field(default_factory=lambda: [0] * REG_COUNT)
    lock: threading.RLock = field(default_factory=threading.RLock)
    cond: threading.Condition = field(init=False)
    generation: int = 0
    input_generation: int = 0

    def __post_init__(self) -> None:
        self.cond = threading.Condition(self.lock)

    def set_inputs(self, values: dict[str, bool]) -> None:
        with self.cond:
            for i, addr in enumerate(INPUT_ADDRS):
                if addr in values:
                    self.inputs[i] = bool(values[addr])
            self.input_generation += 1
            self.cond.notify_all()

    def write_coils(self, start: int, values: list[bool]) -> None:
        with self.cond:
            for i, value in enumerate(values):
                if 0 <= start + i < COIL_COUNT:
                    self.outputs[start + i] = bool(value)
            # 线圈写入不单独提交；寄存器写入作为一帧的 commit，避免单元在
            # 线圈已更新、寄存器未更新时提前进入下一扫描。

    def write_registers(self, start: int, values: list[int]) -> None:
        with self.cond:
            for i, value in enumerate(values):
                if 0 <= start + i < REG_COUNT:
                    self.registers[start + i] = int(value) & 0xFFFF
            self.generation += 1
            self.cond.notify_all()

    def wait_for_output(self, last_generation: int, timeout: float = 5.0) -> int:
        with self.cond:
            deadline = time.monotonic() + timeout
            while self.generation <= last_generation:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("等待 PLC 输出超时；检查 Modbus 主站是否在运行")
                self.cond.wait(remaining)
            return self.generation

    def wait_for_input(self, last_generation: int, timeout: float = 5.0) -> int:
        """本地 PLC 线程用：每个单元扫描只执行一次 PLC 扫描，避免脉冲被跳过。"""
        with self.cond:
            deadline = time.monotonic() + timeout
            while self.input_generation <= last_generation:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("等待单元输入超时")
                self.cond.wait(remaining)
            return self.input_generation


class RemotePLC:
    """单元侧 PLC 代理：接口与 SoftPLC 兼容，但不执行本地程序。"""

    def __init__(self, store: HilDataStore):
        self.store = store
        self.scan_count = 0
        self._last_gen = -1

    def write_inputs(self, values: dict[str, bool]) -> None:
        self.store.set_inputs(values)

    def scan(self) -> None:
        self._last_gen = self.store.wait_for_output(self._last_gen)
        self.scan_count += 1

    def get(self, addr: str) -> bool:
        addr = addr.strip()
        if addr in OUTPUT_ADDRS:
            return self.store.outputs[OUTPUT_ADDRS.index(addr)]
        if addr in STATUS_ADDRS:
            return self.store.outputs[STATUS_ADDRS[addr]]
        if addr in INPUT_ADDRS:
            return self.store.inputs[INPUT_ADDRS.index(addr)]
        return False

    def counter_value(self, name: str) -> int:
        idx = {"C1": 0, "C2": 1, "C3": 2, "C4": 3}.get(name)
        return self.store.registers[idx] if idx is not None else 0

    def timer_value(self, name: str) -> int:
        return 0


class HilModbusServer:
    """可读写的 Modbus TCP 从站；PLC 主站写线圈/寄存器，单元读输出。"""

    def __init__(self, store: HilDataStore, host: str = "127.0.0.1",
                 port: int = 15021, unit_id: int = 1):
        self.store = store
        self.host = host
        self.port = port
        self.unit_id = unit_id
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    def _handle_pdu(self, pdu: bytes) -> bytes:
        if not pdu:
            return b"\x80\x01"
        func = pdu[0]
        try:
            if func in (0x01, 0x02, 0x03, 0x04):
                start, qty = struct.unpack(">HH", pdu[1:5])
                if qty < 1 or qty > 125:
                    return bytes([func | 0x80, 0x03])
                if func == 0x01:
                    data = _pack_bits(self.store.outputs[start:start + qty])
                elif func == 0x02:
                    data = _pack_bits(self.store.inputs[start:start + qty])
                else:
                    regs = self.store.registers[start:start + qty]
                    data = b"".join(struct.pack(">H", r & 0xFFFF) for r in regs)
                return bytes([func, len(data)]) + data
            if func == 0x05:
                addr, value = struct.unpack(">HH", pdu[1:5])
                self.store.write_coils(addr, [value == 0xFF00])
                return pdu[:5]
            if func == 0x0F:
                start, qty, byte_count = struct.unpack(">HHB", pdu[1:6])
                data = pdu[6:6 + byte_count]
                self.store.write_coils(start, _unpack_bits(data, qty))
                return pdu[:5]
            if func == 0x06:
                addr, value = struct.unpack(">HH", pdu[1:5])
                self.store.write_registers(addr, [value])
                return pdu[:5]
            if func == 0x10:
                start, qty, byte_count = struct.unpack(">HHB", pdu[1:6])
                data = pdu[6:6 + byte_count]
                regs = [struct.unpack(">H", data[i:i + 2])[0] for i in range(0, len(data), 2)]
                self.store.write_registers(start, regs)
                return pdu[:5]
        except (struct.error, IndexError):
            return bytes([func | 0x80, 0x03])
        return bytes([func | 0x80, 0x01])

    def _serve_client(self, conn: socket.socket) -> None:
        with conn:
            while self._running:
                try:
                    header = conn.recv(7)
                except OSError:
                    return
                if len(header) < 7:
                    return
                tid, pid, length, unit = struct.unpack(">HHHB", header)
                if length < 2:
                    return
                body = b""
                while len(body) < length - 1:
                    chunk = conn.recv(length - 1 - len(body))
                    if not chunk:
                        return
                    body += chunk
                reply_pdu = self._handle_pdu(body)
                conn.sendall(struct.pack(">HHHB", tid, 0, len(reply_pdu) + 1, unit) + reply_pdu)

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(4)
        self._sock.settimeout(0.2)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                break
            threading.Thread(target=self._serve_client, args=(conn,), daemon=True).start()

    def stop(self) -> None:
        self._running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)


class ModbusTcpClient:
    """最小持久连接客户端，够 HIL 主站用。"""

    def __init__(self, host: str, port: int, unit_id: int = 1, timeout: float = 1.0):
        self.host, self.port, self.unit_id, self.timeout = host, port, unit_id, timeout
        self._sock: socket.socket | None = None
        self._tid = 0
        self._lock = threading.Lock()

    def _connect(self) -> None:
        if self._sock is None:
            self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)

    def _request(self, pdu: bytes) -> bytes:
        with self._lock:
            self._connect()
            assert self._sock is not None
            self._tid = (self._tid + 1) & 0xFFFF
            self._sock.sendall(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit_id) + pdu)
            header = self._recv_exact(7)
            _tid, _pid, length, _unit = struct.unpack(">HHHB", header)
            body = self._recv_exact(length - 1)
            if body[0] & 0x80:
                raise OSError(f"Modbus 异常码 {body[1]}")
            return body

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Modbus 连接被关闭")
            buf += chunk
        return buf

    def read_discrete_inputs(self, start: int, qty: int) -> list[bool]:
        body = self._request(struct.pack(">BHH", 0x02, start, qty))
        return _unpack_bits(body[2:2 + body[1]], qty)

    def read_coils(self, start: int, qty: int) -> list[bool]:
        body = self._request(struct.pack(">BHH", 0x01, start, qty))
        return _unpack_bits(body[2:2 + body[1]], qty)

    def write_coils(self, start: int, values: list[bool]) -> None:
        data = _pack_bits(values)
        pdu = struct.pack(">BHHB", 0x0F, start, len(values), len(data)) + data
        self._request(pdu)

    def write_registers(self, start: int, values: list[int]) -> None:
        data = b"".join(struct.pack(">H", int(v) & 0xFFFF) for v in values)
        pdu = struct.pack(">BHHB", 0x10, start, len(values), len(data)) + data
        self._request(pdu)

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


class LocalPLCDriver(threading.Thread):
    """把 SoftPLC 包成 Modbus 主站线程；后续可替换为 OpenPLC。"""

    def __init__(self, port: int, program_path: str | Path | None = None,
                 host: str = "127.0.0.1", scan_ms: int = 10,
                 store: HilDataStore | None = None):
        super().__init__(daemon=True)
        self.plc = SoftPLC(program_path or ROOT / "plc" / "program.il", scan_ms=scan_ms)
        self.client = ModbusTcpClient(host, port)
        self.store = store
        self._last_input_gen = -1
        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self.store is not None:
                    try:
                        self._last_input_gen = self.store.wait_for_input(self._last_input_gen, timeout=0.5)
                    except TimeoutError:
                        continue
                bits = self.client.read_discrete_inputs(0, len(INPUT_ADDRS))
                self.plc.write_inputs({addr: bits[i] for i, addr in enumerate(INPUT_ADDRS)})
                self.plc.scan()
                coils = [self.plc.get(a) for a in OUTPUT_ADDRS]
                coils += [self.plc.get(a) for a in STATUS_ADDRS]
                self.client.write_coils(0, coils)
                regs = [self.plc.counter_value(f"C{i}") for i in range(1, 5)]
                state = 3 if self.plc.get("%M0.3") else (
                    4 if self.plc.get("%M1.1") else (2 if self.plc.get("%M0.1") else (
                        1 if self.plc.get("%M0.0") else 0)))
                regs += [self.plc.scan_count & 0xFFFF, state]
                self.client.write_registers(0, regs)
            except (OSError, ConnectionError):
                time.sleep(0.01)
            time.sleep(0.0005)

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=1.0)
        self.client.close()


def run_hil(scenario: str = "baseline", port: int = 15021, duration: float | None = None,
            program_path: str | Path | None = None, out_dir: str | Path | None = None) -> dict:
    from analysis.run_scenarios import SCENARIOS
    from cell.simulate import SimConfig, Simulation

    raw = dict(SCENARIOS[scenario])
    if duration is not None:
        raw["duration"] = duration
    cfg = SimConfig(**raw)
    store = HilDataStore()
    server = HilModbusServer(store, port=port)
    server.start()
    driver = LocalPLCDriver(server.port, program_path, store=store)
    driver.start()
    try:
        sim = Simulation(cfg, program_path=program_path, plc=RemotePLC(store))
        result = sim.run()
        result["hil"] = {
            "protocol": "modbus_tcp",
            "port": server.port,
            "plc_scans": driver.plc.scan_count,
            "cell_steps": int(cfg.duration / cfg.dt),
            "input_generation": store.input_generation,
        }
        if out_dir:
            sim.export(out_dir, result)
        return result
    finally:
        driver.stop()
        server.stop()


def main() -> None:
    ap = argparse.ArgumentParser(description="Modbus TCP HIL-lite：PLC 线程与单元仿真分离")
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--duration", type=float, default=0, help="覆盖场景时长（秒）")
    ap.add_argument("--port", type=int, default=15021)
    ap.add_argument("--program", default="")
    ap.add_argument("--out", default="out/hil")
    args = ap.parse_args()
    out = Path(args.out) / args.scenario
    result = run_hil(args.scenario, port=args.port,
                     duration=args.duration or None,
                     program_path=args.program or None, out_dir=out)
    c, o = result["counts"], result["oee"]
    print(f"HIL {args.scenario}: placed={c['placed']} UPH={o['uph']:.0f} "
          f"OEE={o['oee']*100:.1f}% faults={c['faults']}")
    print(f"-> {out}/result.json")


if __name__ == "__main__":
    main()
