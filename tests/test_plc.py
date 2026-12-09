"""软 PLC 运行时单元测试。"""
from __future__ import annotations

from pathlib import Path

from plc.runtime import SoftPLC


def make_plc(tmp_path: Path, body: str, scan_ms: int = 10) -> SoftPLC:
    program = tmp_path / "test.il"
    program.write_text(body, encoding="utf-8")
    return SoftPLC(program, scan_ms=scan_ms)


def test_timer_ton(tmp_path):
    plc = make_plc(tmp_path, "LD %I0.0\nTON T1, 50\nLD T1.Q\nST %Q0.0\n")
    plc.write_inputs({"%I0.0": True})
    for i in range(4):
        plc.scan()
    assert not plc.get("%Q0.0"), "40 ms 时定时器不应动作"
    plc.scan()
    assert plc.get("%Q0.0"), "50 ms 时定时器应动作"
    plc.write_inputs({"%I0.0": False})
    plc.scan()
    assert not plc.get("%Q0.0"), "使能断开后定时器应复位"


def test_rising_edge_single_scan(tmp_path):
    plc = make_plc(tmp_path, "LD %I0.0\nR_TRIG\nST %M0.0\n")
    plc.write_inputs({"%I0.0": True})
    plc.scan()
    assert plc.get("%M0.0")
    plc.scan()
    assert not plc.get("%M0.0"), "上升沿只应保持一个扫描周期"


def test_counter_and_reset(tmp_path):
    plc = make_plc(tmp_path, "LD %I0.0\nCTU C1, 3\nLD %I0.1\nR C1\n")
    for _ in range(2):
        plc.write_inputs({"%I0.0": True})
        plc.scan()
        plc.write_inputs({"%I0.0": False})
        plc.scan()
    assert plc.counter_value("C1") == 2
    assert not plc.get("C1.Q")
    plc.write_inputs({"%I0.0": True})
    plc.scan()
    assert plc.counter_value("C1") == 3 and plc.get("C1.Q")
    plc.write_inputs({"%I0.0": False, "%I0.1": True})
    plc.scan()
    assert plc.counter_value("C1") == 0 and not plc.get("C1.Q")


def test_set_reset_coil(tmp_path):
    plc = make_plc(tmp_path, "LD %I0.0\nS %M0.0\nLD %I0.1\nR %M0.0\n")
    plc.write_inputs({"%I0.0": True})
    plc.scan()
    plc.write_inputs({"%I0.0": False})
    plc.scan()
    assert plc.get("%M0.0"), "置位应保持"
    plc.write_inputs({"%I0.1": True})
    plc.scan()
    assert not plc.get("%M0.0")


def test_start_interlock_and_estop(tmp_path):
    program = (Path(__file__).resolve().parents[1] / "plc" / "program.il")
    plc = SoftPLC(program)
    base = {
        "%I0.0": False, "%I0.1": True, "%I0.2": True, "%I0.3": True,
        "%I0.4": False, "%I0.5": True, "%I0.6": False, "%I0.7": False,
        "%I1.0": False, "%I1.1": False, "%I1.4": False,
    }
    plc.write_inputs(base)
    for _ in range(3):
        plc.scan()
    assert not plc.get("%M0.0"), "未按启动不应运行"

    plc.write_inputs({**base, "%I0.0": True})
    plc.scan()
    plc.write_inputs(base)
    plc.scan()
    assert plc.get("%M0.0"), "启动后应自锁运行"

    # 急停断开 -> 故障锁存、运行标志掉电
    plc.write_inputs({**base, "%I0.2": False})
    for _ in range(3):
        plc.scan()
    assert plc.get("%M0.3") and not plc.get("%M0.0")
    assert plc.get("%Q0.5"), "故障红灯应点亮"

    # 急停未恢复时复位无效
    plc.write_inputs({**base, "%I1.4": True})
    plc.scan()
    assert plc.get("%M0.3"), "急停未恢复时不允许复位"

    # 恢复后复位、重新启动
    plc.write_inputs(base)
    plc.scan()
    plc.write_inputs({**base, "%I1.4": True})
    plc.scan()
    plc.write_inputs(base)
    plc.scan()
    assert not plc.get("%M0.3")

    plc.write_inputs({**base, "%I0.0": True})
    plc.scan()
    plc.write_inputs(base)
    plc.scan()
    assert plc.get("%M0.0")


def test_cycle_timeout_latches_fault(tmp_path):
    program = (Path(__file__).resolve().parents[1] / "plc" / "program.il")
    plc = SoftPLC(program)
    base = {
        "%I0.0": True, "%I0.1": True, "%I0.2": True, "%I0.3": True,
        "%I1.4": False,
    }
    plc.write_inputs({**base, "%I0.4": True, "%I0.5": True, "%I0.6": False, "%I0.7": False, "%I1.0": False, "%I1.1": False})
    for _ in range(20):
        plc.scan()  # 去抖 120 ms
    assert plc.get("%M0.1"), "应进入取放周期"
    # 机器人始终不返回 Done
    for _ in range(810):
        plc.scan()
    assert plc.get("%M0.3"), "8 s 超时应锁存故障"
    assert not plc.get("%Q0.2"), "故障后启动脉冲应撤销"


def test_modbus_server_exposes_process_image(tmp_path):
    import socket
    import struct
    import time

    from plc.modbus_server import ModbusServer, read_registers

    program = (Path(__file__).resolve().parents[1] / "plc" / "program.il")
    plc = SoftPLC(program)
    srv = ModbusServer(plc, port=15021)
    srv.start()
    try:
        plc.write_inputs({"%I0.0": True, "%I0.1": True, "%I0.2": True, "%I0.3": True})
        for _ in range(3):
            plc.scan()
        regs = read_registers("127.0.0.1", 15021, 0, 6)
        assert regs[4] == 3, "扫描次数应可读"
        assert regs[5] == 1, "状态字应为运行"
        # 读离散输入：%I0.0 启动按钮 = 1
        with socket.create_connection(("127.0.0.1", 15021), timeout=2) as s:
            pdu = struct.pack(">BHH", 0x02, 0, 8)
            s.sendall(struct.pack(">HHHB", 2, 0, len(pdu) + 1, 1) + pdu)
            head = s.recv(7)
            _tid, _pid, length, _uid = struct.unpack(">HHHB", head)
            body = s.recv(length - 1)
        assert body[0] == 0x02
        assert body[2] & 0x01 == 1
    finally:
        srv.stop()
