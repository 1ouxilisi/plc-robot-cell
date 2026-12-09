"""Modbus TCP HIL-lite 测试：真实 socket 回环，不依赖 OpenPLC。"""
from __future__ import annotations

from plc.hil import (HilDataStore, HilModbusServer, ModbusTcpClient, RemotePLC,
                     run_hil)


def test_modbus_roundtrip_coils_inputs_registers():
    store = HilDataStore()
    server = HilModbusServer(store, port=0)
    server.start()
    client = ModbusTcpClient("127.0.0.1", server.port)
    try:
        client.write_coils(0, [True, False, True])
        assert client.read_coils(0, 3) == [True, False, True]
        store.set_inputs({"%I0.0": True, "%I0.4": True})
        assert client.read_discrete_inputs(0, 9)[0] is True
        assert client.read_discrete_inputs(0, 9)[4] is True
        client.write_registers(0, [7, 8, 9, 10])
        assert store.registers[:4] == [7, 8, 9, 10]
    finally:
        client.close()
        server.stop()


def test_remote_plc_maps_outputs_status_and_counters():
    store = HilDataStore()
    store.outputs[0] = True
    store.outputs[10] = True
    store.registers[0] = 42
    plc = RemotePLC(store)
    assert plc.get("%Q0.0") is True
    assert plc.get("%M0.3") is True
    assert plc.counter_value("C1") == 42


def test_hil_short_run_starts_and_places():
    result = run_hil("baseline", port=0, duration=6)
    assert result["counts"]["spawned"] >= 1
    assert "oee" in result and "counts" in result


def test_hil_matches_local_baseline():
    """30 s HIL 与本地 SoftPLC 必须逐项一致，防止帧提交/扫描同步回退。"""
    from analysis.run_scenarios import SCENARIOS
    from cell.simulate import SimConfig, Simulation

    cfg = SimConfig(**{**SCENARIOS["baseline"], "duration": 30})
    local = Simulation(cfg).run()
    hil = run_hil("baseline", port=0, duration=30)
    assert hil["counts"] == local["counts"]
    assert hil["oee"] == local["oee"]
    assert hil["hil"]["plc_scans"] >= hil["hil"]["cell_steps"] - 2
