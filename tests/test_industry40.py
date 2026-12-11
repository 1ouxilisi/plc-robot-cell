"""工业 4.0 升级层测试：AAS、UNS、能源、维护、追溯、historian、网关。"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cell.simulate import SimConfig, Simulation
from industry40.aas import aas_document, build_asset_shells, nodeset_xml
from industry40.energy import estimate_energy
from industry40.gateway import make_server
from industry40.historian import Historian
from industry40.maintenance import assess_maintenance
from industry40.observer import Industry40Observer
from industry40.run import run_scenario
from industry40.traceability import build_traceability, summarize, verify_chain
from industry40.twin import build_twin
from industry40.uns import build_integration_points, parse_topic, topic_for

ROOT = Path(__file__).resolve().parents[1]


def load(name: str) -> dict:
    return json.loads((ROOT / "out" / "scenarios" / name / "result.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    out = tmp_path_factory.mktemp("industry40")
    a = run_scenario("baseline", out, sample_dt=5.0)
    yield a
    if a.historian:
        a.historian.close()


@pytest.fixture(scope="module")
def baseline():
    return load("baseline")


def test_aas_has_required_assets_and_submodels(artifacts):
    shells = artifacts.aas
    ids = {s.id_short for s in shells}
    assert {"Line-01", "Cell-01", "Robot-01", "PLC-01", "Conveyor-01", "Vision-01", "Safety-01"} <= ids
    line = next(s for s in shells if s.id_short == "Line-01")
    names = {sm.id_short for sm in line.submodels}
    assert {"Identification", "OperationalData", "ProductionPlan", "Energy", "Maintenance", "Traceability"} <= names
    doc = aas_document(shells, "baseline")
    json.dumps(doc, ensure_ascii=False)
    assert doc["schema"] == "aas-inspired/1.0"


def test_uns_topic_roundtrip_and_integration_uniqueness(artifacts):
    topic = topic_for("Robot-01", "Kinematics/MaxTorqueRatio")
    assert topic.startswith("enterprise/demo/site/line-01/cell-01/Robot-01/")
    parsed = parse_topic(topic)
    assert parsed["asset"] == "Robot-01"
    assert parsed["submodel"] == "Kinematics"
    assert parsed["property"] == "MaxTorqueRatio"

    points = build_integration_points(artifacts.aas)
    assert len(points) >= 50
    assert len({p.topic for p in points}) == len(points)
    assert all(p.opcua_node_id.startswith("ns=1;s=") for p in points)
    assert all(p.mqtt_qos == 1 for p in points)


def test_energy_estimate_is_positive(baseline):
    e = estimate_energy(baseline)
    assert e.total_kwh > 0
    assert e.kwh_per_1000_good > 0
    assert e.co2_kg > 0
    assert abs(e.total_kwh - (e.robot_kwh + e.conveyor_kwh + e.controls_kwh + e.idle_kwh)) < 0.01


def test_maintenance_baseline_low_and_fault_storm_high(baseline):
    base = assess_maintenance(baseline, baseline=baseline, scenario="baseline")
    storm = assess_maintenance(load("fault_storm"), baseline=baseline, scenario="fault_storm")
    assert base.risk == "low"
    assert base.health_score >= 85
    assert storm.health_score < base.health_score
    assert storm.risk == "high"
    assert storm.top_driver == "fault_rate"
    assert storm.actions


def test_traceability_covers_spawned_and_detects_tamper():
    sim = Simulation(SimConfig(duration=30, seed=3, fault_rate=0.0, defect_rate=0.0,
                               record_timeline=False))
    sim.run()
    records = build_traceability(sim)
    assert len(records) == len(sim.cell.spawned)
    summary = summarize(records)
    assert summary["total"] == len(sim.cell.spawned)
    assert summary["chain_valid"] is True
    assert summary["placed"] <= summary["total"]

    tampered = [r.to_dict() for r in records]
    if tampered:
        tampered[0]["bin"] = "TAMPERED"
    assert verify_chain(tampered)["valid"] is False


def test_historian_roundtrip_and_event_chain(tmp_path):
    h = Historian(tmp_path / "h.sqlite")
    h.write_telemetry(1.0, "Robot-01", "Kinematics/Q1", 12.3, "deg")
    h.write_event(1.0, "SIM_START", "Line-01", {"seed": 1})
    h.write_event(2.0, "CYCLE_COMPLETED", "Robot-01", {"part_id": 1})
    h.write_kpi(3.0, {"oee": 0.95})
    assert h.stats()["telemetry"] == 1
    assert h.stats()["events"] == 2
    events = h.query_events(10)
    assert events[0]["prev_hash"] == ""
    assert events[1]["prev_hash"] == events[0]["hash"]
    assert h.query_telemetry("Robot-01")[0]["value"] == 12.3
    assert h.query_kpi()[0]["oee"] == 0.95
    h.close()


def test_twin_snapshot_matches_result(artifacts, baseline):
    twin = artifacts.twin
    assert twin["scenario"] == "baseline"
    assert twin["kpi"]["placed"] == baseline["counts"]["placed"]
    assert twin["kpi"]["oee_pct"] == round(baseline["oee"]["oee"] * 100, 1)
    assert twin["kpi"]["wip"] == artifacts.trace_summary["wip"]
    assert twin["traceability"]["chain_valid"] is True
    assert twin["interoperability"]["points"] == 104
    assert len(twin["layers"]) == 5
    assert len(twin["design_principles"]) == 6


def test_nodeset_xml_contains_assets_and_properties(artifacts):
    xml = nodeset_xml(artifacts.aas)
    assert "<UANodeSet" in xml
    assert "Line-01" in xml
    assert "OperationalData.OEE" in xml
    assert "ns=1;s=Robot-01.Kinematics.MaxTorqueRatio" in xml
    ET.fromstring(xml)


def test_dashboard_contains_industry40_sections(artifacts):
    html = (artifacts.out_dir / "index.html").read_text(encoding="utf-8")
    for token in ["工业 4.0", "AAS 风格", "UNS", "预测性维护", "工件数字线程",
                  "MES-lite", "WO-DEMO-001", "ISA-95", "APS-lite",
                  "WO-DEMO-002", "OEE 损失树", "可用率损失", "SIMULATION ONLY"]:
        assert token in html
    assert '<td class="num">' in html


def test_observer_records_events_and_telemetry(tmp_path):
    h = Historian(tmp_path / "obs.sqlite")
    obs = Industry40Observer(h, sample_dt=2.0)
    sim = Simulation(SimConfig(duration=15, seed=5, fault_rate=0.0, defect_rate=0.0,
                               record_timeline=False), observer=obs)
    sim.run()
    stats = h.stats()
    assert stats["events"] > 0
    assert stats["telemetry"] > 0
    events = h.query_events(200)
    types = {e["event_type"] for e in events}
    assert {"SIM_START", "SIM_FINISH"} <= types
    h.close()


def test_read_only_gateway(artifacts):
    httpd = make_server(artifacts, port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        for path in ["/healthz", "/api/v1/assets", "/api/v1/twin",
                     "/api/v1/traceability?limit=5", "/api/v1/maintenance",
                     "/api/v1/integration"]:
            with urllib.request.urlopen(base + path, timeout=5) as resp:
                assert resp.status == 200
                payload = json.loads(resp.read().decode("utf-8"))
                assert payload is not None
        with urllib.request.urlopen(base + "/api/v1/traceability?limit=5", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert len(data["records"]) <= 5
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_run_scenario_replaces_historian(tmp_path):
    first = run_scenario("baseline", tmp_path, sample_dt=10.0)
    n_telemetry = first.twin["historian"]["telemetry"]
    n_events = first.twin["historian"]["events"]
    first.historian.close()

    second = run_scenario("baseline", tmp_path, sample_dt=10.0)
    assert second.twin["historian"]["telemetry"] == n_telemetry
    assert second.twin["historian"]["events"] == n_events
    second.historian.close()


def test_gateway_rejects_write(artifacts):
    httpd = make_server(artifacts, port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        req = urllib.request.Request(base + "/api/v1/twin", data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=5)
        assert exc.value.code == 405
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
