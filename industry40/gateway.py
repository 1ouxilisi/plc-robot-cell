"""只读工业 4.0 API 网关（REST + 静态看板）。

端点：
  GET /healthz
  GET /api/v1/summary
  GET /api/v1/assets
  GET /api/v1/assets/{id}
  GET /api/v1/twin
  GET /api/v1/oee
  GET /api/v1/energy
  GET /api/v1/maintenance
  GET /api/v1/aoi
  GET /api/v1/aoi/gate
  GET /api/v1/aoi/actions?decision=REVIEW&limit=100
  GET /api/v1/mes
  GET /api/v1/orders
  GET /api/v1/materials
  GET /api/v1/quality
  GET /api/v1/shift
  GET /api/v1/schedule
  GET /api/v1/order-run
  GET /api/v1/order-run-rolling
  GET /api/v1/order-run-parallel
  GET /api/v1/staffing
  GET /api/v1/rush-order
  GET /api/v1/rush-disruption
  GET /api/v1/common-cause
  GET /api/v1/common-scope
  GET /api/v1/recovery-matrix
  GET /api/v1/reschedule
  GET /api/v1/losses
  GET /api/v1/inventory
  GET /api/v1/traceability?limit=50
  GET /api/v1/integration
  GET /api/v1/uns
  GET /api/v1/events?limit=50
  GET /api/v1/telemetry?asset_id=Robot-01&limit=50

只读设计：没有 POST/PUT/DELETE，仿真写操作不暴露到网络。
"""
from __future__ import annotations

import json
import mimetypes
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .aoi_loop import build_aoi_gate, find_aoi_base
from .diagnostic_api import DiagnosticParamError, build_diagnostic_response
from .historian import Historian


@dataclass
class GatewayArtifacts:
    out_dir: Path
    twin: dict
    aas: list
    trace_summary: dict
    trace_records: list[dict]
    integration: list
    historian: Historian | None = None


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def _load_aoi_summary(out_dir: Path) -> dict:
    """读取 AOI 5 折结果；缺文件时返回可诊断的不可用状态。"""
    base = find_aoi_base(out_dir)
    if base is None:
        return {"available": False, "reason": "aoi_metrics_not_found",
                "source": "ai/aoi_cv/metrics.json"}
    metrics_path = base / "metrics.json"
    policy_path = base / "threshold_policy.json"
    try:
        m = json.loads(metrics_path.read_text(encoding="utf-8"))
        t = json.loads(policy_path.read_text(encoding="utf-8")) if policy_path.exists() else {}
    except (OSError, json.JSONDecodeError) as exc:
        return {"available": False, "reason": "aoi_metrics_unreadable",
                "detail": str(exc), "source": "ai/aoi_cv/metrics.json"}

    ds = m.get("dataset", {})
    cfg = m.get("config", {})
    oof = m.get("oof", {})
    labels = ds.get("by_label", {})
    cal = t.get("calibration_raw", {})
    return {
        "available": True,
        "model": {
            "arch": cfg.get("arch", "resnet18"),
            "device": cfg.get("device", "cpu"),
            "image_size": cfg.get("image_size"),
            "folds": cfg.get("folds"),
        },
        "dataset": {
            "unique_images": ds.get("total_unique"),
            "ok": labels.get("OK"),
            "ng": labels.get("NG"),
            "duplicates_removed": ds.get("duplicates_removed"),
        },
        "oof": oof,
        "bootstrap_95ci": m.get("oof_bootstrap_95ci", {}),
        "threshold_policy": {
            "per_fold_thresholds": t.get("per_fold_thresholds", {}),
            "median_threshold": t.get("median_threshold"),
            "cross_fitted": t.get("cross_fitted", {}),
            "fixed_at_median": t.get("fixed_at_median", {}),
            "default_0_5": t.get("raw_at_0.5", {}),
            "calibration": {"brier": cal.get("brier"), "ece_10bin": cal.get("ece_10bin")},
        },
        "source": {
            "metrics": "ai/aoi_cv/metrics.json",
            "threshold_policy": "ai/aoi_cv/threshold_policy.json",
        },
        "boundaries": [
            "5 折 OOF，每张唯一图只测一次；不是产线精度承诺。",
            "数据集仅 57 张 NG，Bootstrap CI 较宽；Brier/ECE 未做温度校准。",
            "逐折阈值、交叉拟合阈值、默认 0.5 三套矩阵口径不同，不能混用。",
        ],
    }


def _mes_payload(a: "GatewayArtifacts") -> dict:
    mes = dict(a.twin.get("mes", {}))
    mes["aoi"] = _load_aoi_summary(a.out_dir)
    mes["aoi_gate"] = build_aoi_gate(a.out_dir)
    return mes


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "PLC-SCARA-Industry40/1.0"

    def __init__(self, *args, artifacts: GatewayArtifacts, **kwargs):
        self.artifacts = artifacts
        super().__init__(*args, **kwargs)

    # ---------- helpers ----------
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: Any, status: int = 200) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def _file(self, path: Path, content_type: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            self._json({"error": "not_found", "path": str(path)}, 404)
            return
        self._send(200, path.read_bytes(),
                   content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream")

    def _limit(self, query: dict, default: int = 50) -> int:
        try:
            return max(1, min(int(query.get("limit", [default])[0]), 1000))
        except (TypeError, ValueError):
            return default

    # ---------- routes ----------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        a = self.artifacts

        if path in ("/", "/index.html", "/dashboard"):
            self._file(a.out_dir / "index.html", "text/html; charset=utf-8")
            return
        if path == "/healthz":
            stats = a.historian.stats() if a.historian else {}
            self._json({
                "status": "ok",
                "scenario": a.twin.get("scenario"),
                "assets": len(a.aas),
                "trace_records": a.trace_summary.get("total", 0),
                "chain_valid": bool(a.trace_summary.get("chain_valid")),
                "historian": stats,
            })
            return
        if path == "/api/v1/summary":
            self._json({
                "twin": a.twin,
                "assets": [{"idShort": s.id_short, "id": s.global_asset_id,
                            "submodels": [sm.id_short for sm in s.submodels]} for s in a.aas],
                "traceability": a.trace_summary,
                "interoperability": a.twin.get("interoperability", {}),
                "mes": _mes_payload(a),
            })
            return
        if path == "/api/v1/assets":
            self._json([{
                "idShort": s.id_short,
                "id": s.global_asset_id,
                "assetKind": s.asset_kind,
                "submodels": [sm.id_short for sm in s.submodels],
            } for s in a.aas])
            return
        if path.startswith("/api/v1/assets/"):
            asset_id = path[len("/api/v1/assets/"):]
            for s in a.aas:
                if s.id_short == asset_id:
                    self._json(s.to_dict())
                    return
            self._json({"error": "asset_not_found", "asset_id": asset_id}, 404)
            return
        if path == "/api/v1/twin":
            self._json(a.twin)
            return
        if path == "/api/v1/oee":
            self._json({"kpi": a.twin.get("kpi", {}), "waterfall": a.twin.get("oee_waterfall", {})})
            return
        if path == "/api/v1/energy":
            self._json(a.twin.get("energy", {}))
            return
        if path == "/api/v1/maintenance":
            self._json(a.twin.get("maintenance", {}))
            return
        if path == "/api/v1/aoi":
            self._json(_load_aoi_summary(a.out_dir))
            return
        if path == "/api/v1/aoi/gate":
            self._json(build_aoi_gate(a.out_dir))
            return
        if path == "/api/v1/aoi/actions":
            gate = build_aoi_gate(a.out_dir)
            actions = gate.get("actions", [])
            decision = query.get("decision", [None])[0]
            if decision:
                actions = [x for x in actions if x.get("decision") == decision.upper()]
            limit = self._limit(query, 100)
            self._json({
                "schema": "plc-scara/aoi-actions/1.0",
                "available": gate.get("available", False),
                "count": len(actions),
                "summary": gate.get("action_summary", {}),
                "actions": actions[:limit],
            })
            return
        if path == "/api/v1/mes":
            self._json(_mes_payload(a))
            return
        if path == "/api/v1/orders":
            self._json(a.twin.get("mes", {}).get("order", {}))
            return
        if path == "/api/v1/materials":
            self._json(a.twin.get("mes", {}).get("material_calls", []))
            return
        if path == "/api/v1/quality":
            quality = dict(a.twin.get("mes", {}).get("quality", {}))
            quality["aoi_gate"] = build_aoi_gate(a.out_dir)
            self._json(quality)
            return
        if path == "/api/v1/shift":
            self._json(a.twin.get("mes", {}).get("shift", {}))
            return
        if path == "/api/v1/schedule":
            self._json(a.twin.get("mes", {}).get("schedule", {}))
            return
        if path == "/api/v1/order-run":
            self._json(a.twin.get("mes", {}).get("order_run", {}))
            return
        if path == "/api/v1/order-run-rolling":
            mes = a.twin.get("mes", {})
            self._json({
                "schema": "plc-scara/order-run-rolling/1.0",
                "current": mes.get("order_run_rolling", {}),
                "split_receipt": mes.get("order_run_rolling_fast", {}),
            })
            return
        if path == "/api/v1/order-run-parallel":
            self._json(a.twin.get("mes", {}).get("order_run_parallel", {}))
            return
        if path == "/api/v1/staffing":
            self._json(a.twin.get("mes", {}).get("staffing", {}))
            return
        if path == "/api/v1/rush-order":
            self._json(a.twin.get("mes", {}).get("rush_order", {}))
            return
        if path == "/api/v1/rush-disruption":
            self._json(a.twin.get("mes", {}).get("rush_disruption", {}))
            return
        if path == "/api/v1/common-cause":
            self._json(a.twin.get("mes", {}).get("common_cause", {}))
            return
        if path == "/api/v1/common-scope":
            self._json(a.twin.get("mes", {}).get("common_scope", {}))
            return
        if path == "/api/v1/recovery-matrix":
            self._json(a.twin.get("mes", {}).get("recovery_matrix", {}))
            return
        if path == "/api/v1/split-recovery":
            self._json(a.twin.get("mes", {}).get("split_recovery", {}))
            return
        if path == "/api/v1/split-overhead":
            self._json(a.twin.get("mes", {}).get("split_overhead", {}))
            return
        if path == "/api/v1/config-scan":
            self._json(a.twin.get("mes", {}).get("config_scan", {}))
            return
        if path == "/api/v1/yield-capacity":
            self._json(a.twin.get("mes", {}).get("yield_capacity", {}))
            return
        if path == "/api/v1/schedule-risk":
            self._json(a.twin.get("mes", {}).get("schedule_risk", {}))
            return
        if path == "/api/v1/promise-buffer":
            self._json(a.twin.get("mes", {}).get("promise_buffer", {}))
            return
        if path == "/api/v1/ctp-quote":
            self._json(a.twin.get("mes", {}).get("ctp_quote", {}))
            return
        if path == "/api/v1/insertion-cost":
            self._json(a.twin.get("mes", {}).get("insertion_cost", {}))
            return
        if path == "/api/v1/material-promise":
            self._json(a.twin.get("mes", {}).get("material_promise", {}))
            return
        if path == "/api/v1/rework-promise":
            self._json(a.twin.get("mes", {}).get("rework_promise", {}))
            return
        if path == "/api/v1/maintenance-window":
            self._json(a.twin.get("mes", {}).get("maintenance_window", {}))
            return
        if path == "/api/v1/material-quantity":
            self._json(a.twin.get("mes", {}).get("material_quantity", {}))
            return
        if path == "/api/v1/quality-gate-staffing":
            self._json(a.twin.get("mes", {}).get("quality_gate_staffing", {}))
            return
        if path == "/api/v1/teep-capacity":
            self._json(a.twin.get("mes", {}).get("teep_capacity", {}))
            return
        if path == "/api/v1/mix-capacity":
            self._json(a.twin.get("mes", {}).get("mix_capacity", {}))
            return
        if path == "/api/v1/evidence-length":
            self._json(a.twin.get("mes", {}).get("evidence_length", {}))
            return
        if path == "/api/v1/release-policy":
            self._json(a.twin.get("mes", {}).get("release_policy", {}))
            return
        if path == "/api/v1/capacity-roi":
            self._json(a.twin.get("mes", {}).get("capacity_roi", {}))
            return
        if path == "/api/v1/min-lot":
            self._json(a.twin.get("mes", {}).get("min_lot", {}))
            return
        if path == "/api/v1/loss-portfolio":
            self._json(a.twin.get("mes", {}).get("loss_portfolio", {}))
            return
        if path == "/api/v1/data-freshness":
            self._json(a.twin.get("mes", {}).get("data_freshness", {}))
            return
        if path == "/api/v1/wip-exposure":
            self._json(a.twin.get("mes", {}).get("wip_exposure", {}))
            return
        if path == "/api/v1/decision-cockpit":
            self._json(a.twin.get("mes", {}).get("decision_cockpit", {}))
            return
        if path == "/api/v1/cockpit-lab":
            self._json(a.twin.get("mes", {}).get("cockpit_lab", {}))
            return
        if path == "/api/v1/diagnostic-entry":
            self._json(a.twin.get("mes", {}).get("diagnostic_entry", {}))
            return
        if path == "/api/v1/diagnose":
            try:
                self._json(build_diagnostic_response(query))
            except DiagnosticParamError as e:
                self._json({"error": "invalid_parameter", "field": e.field, "message": e.message}, 400)
            return
        if path == "/api/v1/parameters":
            pp = Path(__file__).resolve().parents[1] / "out/industry40/parameters.json"
            self._json(json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {})
            return
        if path == "/api/v1/openapi.json":
            op = Path(__file__).resolve().parents[1] / "docs/openapi.json"
            self._json(json.loads(op.read_text(encoding="utf-8")) if op.exists() else {})
            return
        if path == "/api/v1/overview":
            self._json(a.twin.get("mes", {}).get("overview", {}))
            return
        if path == "/api/v1/pm-policy":
            self._json(a.twin.get("mes", {}).get("pm_policy", {}))
            return
        if path == "/api/v1/shift-pattern":
            self._json(a.twin.get("mes", {}).get("shift_pattern", {}))
            return
        if path == "/api/v1/incoming-sampling":
            self._json(a.twin.get("mes", {}).get("incoming_sampling", {}))
            return
        if path == "/api/v1/setup-learning":
            self._json(a.twin.get("mes", {}).get("setup_learning", {}))
            return
        if path == "/api/v1/skills-matrix":
            self._json(a.twin.get("mes", {}).get("skills_matrix", {}))
            return
        if path == "/api/v1/mainline":
            self._json(a.twin.get("mes", {}).get("mainline", {}))
            return
        if path == "/api/v1/recompute":
            self._json(a.twin.get("mes", {}).get("recompute", {}))
            return
        if path == "/api/v1/audit":
            ap = Path(__file__).resolve().parents[1] / "out/industry40/audit.json"
            self._json(json.loads(ap.read_text(encoding="utf-8")) if ap.exists() else {})
            return
        if path == "/api/v1/reschedule":
            self._json(a.twin.get("mes", {}).get("reschedule", {}))
            return
        if path == "/api/v1/losses":
            self._json(a.twin.get("mes", {}).get("losses", {}))
            return
        if path == "/api/v1/inventory":
            self._json(a.twin.get("mes", {}).get("inventory", {}))
            return
        if path == "/api/v1/traceability":
            limit = self._limit(query, 50)
            records = a.trace_records
            if not records and a.historian:
                records = a.historian.query_traceability(limit)
            self._json({"summary": a.trace_summary, "records": records[:limit]})
            return
        if path == "/api/v1/integration":
            self._json([p.to_dict() for p in a.integration])
            return
        if path == "/api/v1/uns":
            self._json({"topics": [p.topic for p in a.integration],
                        "summary": a.twin.get("interoperability", {})})
            return
        if path == "/api/v1/events":
            limit = self._limit(query, 50)
            self._json(a.historian.query_events(limit) if a.historian else [])
            return
        if path == "/api/v1/telemetry":
            limit = self._limit(query, 50)
            asset_id = query.get("asset_id", [None])[0]
            self._json(a.historian.query_telemetry(asset_id=asset_id, limit=limit)
                       if a.historian else [])
            return
        if path in ("/aas.json", "/opcua_nodeset.xml", "/integration.json",
                    "/traceability.json", "/traceability.csv", "/twin.json"):
            self._file(a.out_dir / path.lstrip("/"))
            return
        self._json({"error": "not_found", "path": path}, 404)

    def do_POST(self):
        self._json({"error": "read_only_gateway"}, 405)

    do_PUT = do_POST
    do_DELETE = do_POST

    def log_message(self, fmt, *args):
        # 静默：避免每个静态资源请求刷屏；需要审计时写 historian event。
        return


def make_server(artifacts: GatewayArtifacts, host: str = "127.0.0.1",
                port: int = 8770) -> ThreadingHTTPServer:
    def factory(*args, **kwargs):
        return GatewayHandler(*args, artifacts=artifacts, **kwargs)
    ThreadingHTTPServer.allow_reuse_address = True
    return ThreadingHTTPServer((host, port), factory)


def serve(artifacts: GatewayArtifacts, host: str = "127.0.0.1", port: int = 8770) -> None:
    httpd = make_server(artifacts, host, port)
    print(f"[industry40] dashboard http://{host}:{httpd.server_port}/")
    print(f"[industry40] api       http://{host}:{httpd.server_port}/api/v1/summary")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
