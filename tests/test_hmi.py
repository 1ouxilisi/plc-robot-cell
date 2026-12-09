"""Modbus 只读 HMI 集成测试。"""
from __future__ import annotations

from cell.simulate import SimConfig, Simulation
from hmi.watch import snapshot
from plc.modbus_server import (ModbusServer, read_coils, read_discrete_inputs,
                               read_registers)


def test_modbus_read_registers_and_bits():
    sim = Simulation(SimConfig(duration=3.0, seed=1, record_timeline=False))
    sim.run()
    port = 15027
    server = ModbusServer(sim.plc, port=port)
    server.start()
    try:
        regs = read_registers("127.0.0.1", port, 0, 6)
        assert len(regs) == 6
        assert regs[4] == (sim.plc.scan_count & 0xFFFF)
        coils = read_coils("127.0.0.1", port, 0, 7)
        inputs = read_discrete_inputs("127.0.0.1", port, 0, 15)
        assert len(coils) >= 7 and len(inputs) >= 15
        assert all(isinstance(b, bool) for b in coils + inputs)
    finally:
        server.stop()


def test_snapshot_keys():
    sim = Simulation(SimConfig(duration=2.0, seed=2, record_timeline=False))
    sim.run()
    port = 15028
    server = ModbusServer(sim.plc, port=port)
    server.start()
    try:
        snap = snapshot("127.0.0.1", port)
        assert set(snap["outputs"]) == {"BELT", "STOPPER", "START", "GREEN", "YELLOW", "RED", "BUZZER"}
        assert "PE1" in snap["inputs"] and "READY" in snap["inputs"]
        assert 0 <= snap["status"] <= 4
    finally:
        server.stop()
