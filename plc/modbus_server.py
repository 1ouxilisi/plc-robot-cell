"""最小 Modbus TCP 从站：把 PLC 过程映像暴露给 HMI / SCADA（只读）。

支持功能码：
  0x01 读线圈        -> %Q0.0–%Q1.7（PLC 输出）
  0x02 读离散输入    -> %I0.0–%I1.7（现场输入）
  0x03/0x04 读保持/输入寄存器 -> 计数器、扫描次数、状态字
"""
from __future__ import annotations

import socket
import struct
import threading
from dataclasses import dataclass

from .runtime import SoftPLC


def _pack_bits(bits: list[bool]) -> bytes:
    out = bytearray((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        if b:
            out[i // 8] |= 1 << (i % 8)
    return bytes(out)


@dataclass
class ModbusServer:
    plc: SoftPLC
    host: str = "127.0.0.1"
    port: int = 15020
    unit_id: int = 1
    _sock: socket.socket | None = None
    _thread: threading.Thread | None = None
    _running: bool = False

    # ---------- 数据表 ----------
    def _coils(self, start: int, qty: int) -> list[bool]:
        bits = []
        for i in range(start, start + qty):
            byte, bit = divmod(i, 8)
            bits.append(self.plc.get(f"%Q{byte}.{bit}"))
        return bits

    def _inputs(self, start: int, qty: int) -> list[bool]:
        bits = []
        for i in range(start, start + qty):
            byte, bit = divmod(i, 8)
            bits.append(self.plc.get(f"%I{byte}.{bit}"))
        return bits

    def _registers(self, start: int, qty: int) -> list[int]:
        table = {
            0: self.plc.counter_value("C1"),
            1: self.plc.counter_value("C2"),
            2: self.plc.counter_value("C3"),
            3: self.plc.counter_value("C4"),
            4: self.plc.scan_count & 0xFFFF,
            5: 3 if self.plc.get("%M0.3") else (4 if self.plc.get("%M1.1") else (
                2 if self.plc.get("%M0.1") else (1 if self.plc.get("%M0.0") else 0))),
        }
        return [table.get(i, 0) for i in range(start, start + qty)]

    # ---------- 协议 ----------
    def _handle_pdu(self, pdu: bytes) -> bytes:
        func = pdu[0]
        if func in (0x01, 0x02, 0x03, 0x04):
            start, qty = struct.unpack(">HH", pdu[1:5])
            if qty < 1 or qty > 125:
                return bytes([func | 0x80, 0x03])
            if func == 0x01:
                data = _pack_bits(self._coils(start, qty))
            elif func == 0x02:
                data = _pack_bits(self._inputs(start, qty))
            else:
                regs = self._registers(start, qty)
                data = b"".join(struct.pack(">H", r & 0xFFFF) for r in regs)
            return bytes([func, len(data)]) + data
        return bytes([func | 0x80, 0x01])

    def _serve_client(self, conn: socket.socket) -> None:
        with conn:
            while self._running:
                header = conn.recv(7)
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
                reply = struct.pack(">HHHB", tid, 0, len(reply_pdu) + 1, unit) + reply_pdu
                conn.sendall(reply)

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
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


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("连接被关闭")
        buf += chunk
    return buf


# ---------- 极简客户端（测试/示例用） ----------
def _read_bits(host: str, port: int, func: int, start: int, qty: int, unit: int = 1) -> list[bool]:
    with socket.create_connection((host, port), timeout=2) as s:
        pdu = struct.pack(">BHH", func, start, qty)
        s.sendall(struct.pack(">HHHB", 1, 0, len(pdu) + 1, unit) + pdu)
        head = _recv_exact(s, 7)
        _tid, _pid, length, _uid = struct.unpack(">HHHB", head)
        body = _recv_exact(s, length - 1)
        if body[0] & 0x80:
            raise OSError(f"Modbus 异常码 {body[1]}")
        byte_count = body[1]
        data = body[2:2 + byte_count]
        return [bool(data[i // 8] & (1 << (i % 8))) for i in range(byte_count * 8)]


def read_coils(host: str, port: int, start: int, qty: int, unit: int = 1) -> list[bool]:
    return _read_bits(host, port, 0x01, start, qty, unit)


def read_discrete_inputs(host: str, port: int, start: int, qty: int, unit: int = 1) -> list[bool]:
    return _read_bits(host, port, 0x02, start, qty, unit)


def read_registers(host: str, port: int, start: int, qty: int, unit: int = 1) -> list[int]:
    with socket.create_connection((host, port), timeout=2) as s:
        pdu = struct.pack(">BHH", 0x03, start, qty)
        s.sendall(struct.pack(">HHHB", 1, 0, len(pdu) + 1, unit) + pdu)
        head = _recv_exact(s, 7)
        tid, pid, length, uid = struct.unpack(">HHHB", head)
        body = _recv_exact(s, length - 1)
        if body[0] & 0x80:
            raise OSError(f"Modbus 异常码 {body[1]}")
        count = body[1]
        return [struct.unpack(">H", body[2 + i * 2:4 + i * 2])[0] for i in range(count // 2)]
