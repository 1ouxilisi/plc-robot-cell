"""工业 4.0 实时数据平面测试：遥测帧、变化量消息、OPC UA 写值。"""
from __future__ import annotations

import json
import socket

import pytest

from industry40.live import LiveTagBus, build_live_frames, node_id_for
from industry40.run import run_scenario


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    out = tmp_path_factory.mktemp("i40-live")
    a = run_scenario("baseline", out, sample_dt=30.0)
    yield a
    if a.historian:
        a.historian.close()


def test_live_frames_cover_all_dynamic_signals(artifacts):
    frames = build_live_frames(artifacts.historian)
    assert len(frames) == 20
    assert frames[0].ts == 0.0
    assert len(frames[0].values) == 11
    assert ("Line-01", "OperationalData", "Count") in frames[0].values
    assert ("Robot-01", "Kinematics", "Q1") in frames[0].values
    assert ("Robot-01", "OperationalData", "State") in frames[0].values
    assert node_id_for(("Robot-01", "Kinematics", "Q1")) == "Robot-01.Kinematics.Q1"


def test_live_bus_emits_only_changed_points(artifacts):
    frames = build_live_frames(artifacts.historian)
    bus = LiveTagBus(artifacts)
    changed = bus.apply(frames[0])
    assert len(changed) >= 9
    messages = bus.changed_messages(sim_ts=frames[0].ts)
    assert len(messages) == len(changed)
    payload = json.loads(messages[0].payload)
    assert payload["sim_ts"] == 0.0
    assert payload["schema"] == "plc-scara/uns/1.0"
    assert bus.changed_messages(sim_ts=0.0) == []

    bus.apply(frames[1])
    second = bus.changed_messages(sim_ts=frames[1].ts)
    assert second
    assert all(json.loads(m.payload)["sim_ts"] == 30.0 for m in second)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_opcua_live_frame_writes_dynamic_variables(artifacts):
    pytest.importorskip("asyncua")
    import asyncio

    async def scenario():
        from asyncua import Client

        from industry40.opcua_server import apply_live_frame, create_server

        frames = build_live_frames(artifacts.historian)
        port = _free_port()
        server = await create_server(artifacts, host="127.0.0.1", port=port)
        await server.start()
        assert "Line-01.OperationalData.Count" in server.scara_variables
        written = await apply_live_frame(server, frames[1])
        assert written == 11

        client = Client(f"opc.tcp://127.0.0.1:{port}/freeopcua/server/")
        try:
            await client.connect()
            count_node = client.get_node(server.scara_node_map["Line-01.OperationalData.Count"])
            assert int(await count_node.read_value()) == int(
                frames[1].values[("Line-01", "OperationalData", "Count")]
            )
            state_node = client.get_node(server.scara_node_map["Robot-01.OperationalData.State"])
            assert str(await state_node.read_value()) == str(
                frames[1].values[("Robot-01", "OperationalData", "State")]
            )
        finally:
            await client.disconnect()
            await server.stop()

    asyncio.run(scenario())
