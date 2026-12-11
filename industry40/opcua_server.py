"""可启动的 OPC UA server：把 AAS 资产壳暴露成可浏览/可读的节点。

这是 starter server，不是通过 OPC UA 认证的地址空间：
- 节点按 Asset / Submodel / Property 三层组织；
- 数据类型做基础映射（Double/Float/Int32/Int64/Boolean/String）；
- 只读，不开放写方法；
- 命名空间索引由 asyncua 运行时分配，`integration.json` 里的 `ns=1` 是契约示例，
  真实连接以 server 启动时打印的 `namespace_index` / `node_map` 为准。

依赖：`pip install asyncua`（可选）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .aas import AssetAdministrationShell, Property
from .gateway import GatewayArtifacts
from .run import run_scenario

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE_URI = "urn:plc-scara:industry40"

_VARIANT = {
    "xs:double": "Double",
    "xs:float": "Float",
    "xs:int": "Int32",
    "xs:integer": "Int64",
    "xs:boolean": "Boolean",
    "xs:string": "String",
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return json.dumps(value, ensure_ascii=False)


def _coerce(value: Any, value_type: str | None) -> Any:
    """把回放值转成 OPC UA 变量声明的类型，避免 Int64/Int32 之类的不匹配。"""
    if value_type in {"xs:int", "xs:integer"}:
        return int(value)
    if value_type in {"xs:double", "xs:float"}:
        return float(value)
    if value_type == "xs:boolean":
        return bool(value)
    if value_type == "xs:string":
        return "" if value is None else str(value)
    return _jsonable(value)


async def create_server(artifacts: GatewayArtifacts, host: str = "127.0.0.1",
                        port: int = 4840, endpoint: str | None = None):
    """创建并填充 OPC UA server；调用方负责 start/stop。"""
    try:
        from asyncua import Server, ua
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("需要安装 asyncua：pip install asyncua") from exc

    server = Server()
    await server.init()
    url = endpoint or f"opc.tcp://{host}:{port}/freeopcua/server/"
    server.set_endpoint(url)
    server.set_server_name("PLC-SCARA Industry 4.0 Starter Server")
    idx = await server.register_namespace(NAMESPACE_URI)
    server.scara_ns_index = idx
    server.scara_node_map = {}
    server.scara_variables = {}
    server.scara_variable_types = {}
    server.scara_variant_types = {}

    objects = server.nodes.objects
    for shell in artifacts.aas:
        asset_node = await objects.add_object(ua.NodeId(shell.id_short, idx), shell.id_short)
        server.scara_node_map[shell.id_short] = f"ns={idx};s={shell.id_short}"
        for sm in shell.submodels:
            sm_id = f"{shell.id_short}.{sm.id_short}"
            sm_node = await asset_node.add_object(ua.NodeId(sm_id, idx), sm.id_short)
            server.scara_node_map[sm_id] = f"ns={idx};s={sm_id}"
            for prop in sm.properties:
                node_id = f"{shell.id_short}.{sm.id_short}.{prop.id_short}"
                value = _jsonable(prop.value)
                variant = getattr(ua.VariantType, _VARIANT.get(prop.value_type, "String"))
                var = await sm_node.add_variable(
                    ua.NodeId(node_id, idx), prop.id_short, value, varianttype=variant
                )
                await var.set_writable(False)
                server.scara_node_map[node_id] = f"ns={idx};s={node_id}"
                server.scara_variables[node_id] = var
                server.scara_variable_types[node_id] = prop.value_type
                server.scara_variant_types[node_id] = variant

    return server


async def apply_live_frame(server, frame) -> int:
    """把一帧遥测写入 OPC UA 变量节点，返回写入节点数。

    `frame` 只需有 `.values` 字典，键为 (asset, submodel, property)。
    这是 server 内部写值，不改变节点的只读属性（客户端仍不能写）。
    """
    written = 0
    types = getattr(server, "scara_variable_types", {})
    variants = getattr(server, "scara_variant_types", {})
    for key, value in getattr(frame, "values", {}).items():
        node_id = ".".join(key)
        var = getattr(server, "scara_variables", {}).get(node_id)
        if var is None:
            continue
        await var.write_value(
            _coerce(value, types.get(node_id)),
            varianttype=variants.get(node_id),
        )
        written += 1
    return written


async def serve(artifacts: GatewayArtifacts, host: str = "127.0.0.1", port: int = 4840,
                endpoint: str | None = None) -> None:
    server = await create_server(artifacts, host=host, port=port, endpoint=endpoint)
    await server.start()
    print(f"[opcua] endpoint opc.tcp://{host}:{port}/freeopcua/server/")
    print(f"[opcua] namespace_index={server.scara_ns_index}  nodes={len(server.scara_node_map)}")
    print(f"[opcua] example {server.scara_node_map.get('Line-01.OperationalData.OEE', '-')}")
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await server.stop()


def main() -> None:
    ap = argparse.ArgumentParser(description="PLC × SCARA 工业 4.0 OPC UA starter server")
    ap.add_argument("--scenario", default="baseline", choices=["baseline", "starved", "chatter", "fault_storm", "estop"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4840)
    ap.add_argument("--sample-dt", type=float, default=5.0)
    args = ap.parse_args()
    artifacts = run_scenario(args.scenario, args.out, sample_dt=args.sample_dt)
    try:
        asyncio.run(serve(artifacts, host=args.host, port=args.port))
    finally:
        if artifacts.historian:
            artifacts.historian.close()


if __name__ == "__main__":
    main()
