"""工业 4.0 协议层测试：MQTT 消息与可启动的 OPC UA server。"""
from __future__ import annotations

import json
import socket

import pytest

from industry40.mqtt_publisher import build_messages, publish
from industry40.run import run_scenario


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    out = tmp_path_factory.mktemp("i40-interop")
    a = run_scenario("baseline", out, sample_dt=30.0)
    yield a
    if a.historian:
        a.historian.close()


def test_mqtt_messages_match_integration(artifacts):
    msgs = build_messages(artifacts, now="2026-12-10T00:00:00+00:00")
    assert len(msgs) == len(artifacts.integration) == 104
    topics = [m.topic for m in msgs]
    assert len(set(topics)) == len(topics)
    assert any(m.retain for m in msgs)
    assert all(m.qos == 1 for m in msgs)

    sample = next(m for m in msgs if m.topic.endswith("/Line-01/OperationalData/OEE"))
    payload = json.loads(sample.payload)
    assert payload["asset"] == "Line-01"
    assert payload["property"] == "OEE"
    assert payload["schema"] == "plc-scara/uns/1.0"
    assert payload["value"] == pytest.approx(0.946, abs=0.001)


def test_mqtt_publish_with_fake_client(artifacts):
    class FakeInfo:
        rc = 0

    class FakeClient:
        def __init__(self):
            self.sent = []

        def publish(self, topic, payload, qos=0, retain=False):
            self.sent.append((topic, payload, qos, retain))
            return FakeInfo()

    client = FakeClient()
    n = publish(artifacts, client=client)
    assert n == 104
    assert len(client.sent) == 104
    assert client.sent[0][2] == 1


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_opcua_server_exposes_aas_nodes(artifacts):
    pytest.importorskip("asyncua")
    import asyncio

    async def scenario():
        from asyncua import Client

        from industry40.opcua_server import create_server

        port = _free_port()
        server = await create_server(artifacts, host="127.0.0.1", port=port)
        await server.start()
        assert len(server.scara_node_map) == 135
        client = Client(f"opc.tcp://127.0.0.1:{port}/freeopcua/server/")
        try:
            await client.connect()
            node_id = server.scara_node_map["Line-01.OperationalData.OEE"]
            node = client.get_node(node_id)
            value = await node.read_value()
            assert value == pytest.approx(0.946, abs=0.001)
            robot = client.get_node(server.scara_node_map["Robot-01.Kinematics.MaxTorqueRatio"])
            assert 0.0 < float(await robot.read_value()) <= 1.0
        finally:
            await client.disconnect()
            await server.stop()

    asyncio.run(scenario())
