"""产线 AOI 边缘推理服务骨架（单模型、单图、HTTP）。

定位：把 `out/ai/aoi_train/model.onnx` 接到一个可被相机/PLC 调用的 HTTP 接口，
用于影子模式和产线 PoC；不是生产级服务，也不进入安全回路。

用法：
    python -m ai.aoi_edge --self-test
    python -m ai.aoi_edge --host 0.0.0.0 --port 8088
    curl --data-binary @sample.jpg -H "Content-Type: image/jpeg" \
         -H "X-Image-Id: demo-001" http://127.0.0.1:8088/v1/infer

端点：
    GET  /healthz   存活与模型信息
    GET  /readyz    模型是否可服务
    GET  /metrics   计数、时延分位、决策分布
    POST /v1/infer  原始 JPEG/PNG 字节，或 JSON {"image_base64": "..."}

边界：
- 不做相机 SDK、PLC 驱动、鉴权、TLS、批处理、模型热更新。
- 超时/异常应返回非 2xx；PLC 侧必须按“无有效结果”降级，不能默认放行。
- `REVIEW` 需要显式传 `--review-low` 才启用；默认只有 PASS/REJECT。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import logging
import statistics
import threading
import time
import uuid
from collections import Counter, deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError

try:
    import onnxruntime as ort
except ImportError:  # pragma: no cover - 依赖缺失时给出安装提示
    ort = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "out" / "ai" / "aoi_train" / "model.onnx"
DEFAULT_POLICY = ROOT / "out" / "ai" / "aoi_cv" / "quality_policy.json"
SCHEMA = "plc-scara/aoi-edge/1.0"
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

logger = logging.getLogger("aoi_edge")


def _sha256(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_policy(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class AOIModel:
    """ONNX 二分类模型与阈值策略。"""

    def __init__(self, model_path: Path = DEFAULT_MODEL, policy_path: Path = DEFAULT_POLICY,
                 threshold: float | None = None, review_low: float | None = None):
        if ort is None:
            raise RuntimeError("缺少 onnxruntime；先执行 pip install onnxruntime")
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(f"缺少模型：{self.model_path}")
        self.policy = _load_policy(Path(policy_path))
        selected = self.policy.get("selected") or {}
        self.threshold = float(threshold if threshold is not None else selected.get("threshold", 0.18))
        self.review_low = float(review_low) if review_low is not None else None
        if not 0.0 <= self.threshold <= 1.0:
            raise ValueError("threshold 必须在 0..1")
        if self.review_low is not None and not 0.0 <= self.review_low < self.threshold:
            raise ValueError("review_low 必须 >=0 且小于 threshold")
        self.version = _sha256(self.model_path)[:16]
        self.session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.output_name = self.session.get_outputs()[0].name
        shape = inp.shape
        self.height = int(shape[2]) if isinstance(shape[2], int) else 128
        self.width = int(shape[3]) if isinstance(shape[3], int) else 224

    def predict(self, image_bytes: bytes, image_id: str | None = None,
                metadata: dict[str, str] | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with Image.open(io.BytesIO(image_bytes)) as im:
                im = im.convert("RGB")
                original = im.size
                im = im.resize((self.width, self.height), Image.Resampling.BILINEAR)
                arr = np.asarray(im, dtype=np.float32) / 255.0
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError("无法解析图片；需要 JPEG/PNG") from exc

        arr = (arr - MEAN) / STD
        arr = np.transpose(arr, (2, 0, 1))[None, ...].astype(np.float32)
        logits = np.asarray(self.session.run([self.output_name], {self.input_name: arr})[0],
                            dtype=np.float64)
        logits = logits - logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs = probs / probs.sum(axis=1, keepdims=True)
        score_ng = float(probs[0, 1])

        if score_ng >= self.threshold:
            decision, binary = "REJECT", "NG"
        elif self.review_low is not None and score_ng >= self.review_low:
            decision, binary = "REVIEW", "REVIEW"
        else:
            decision, binary = "PASS", "OK"

        return {
            "schema": SCHEMA,
            "image_id": image_id or str(uuid.uuid4()),
            "score_ng": round(score_ng, 6),
            "decision": decision,
            "binary": binary,
            "threshold": self.threshold,
            "review_low": self.review_low,
            "model_version": self.version,
            "model": str(self.model_path),
            "image_width": original[0],
            "image_height": original[1],
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "metadata": metadata or {},
            "received_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }


class EdgeMetrics:
    def __init__(self) -> None:
        self.started = time.time()
        self._lock = threading.Lock()
        self.total = 0
        self.errors = 0
        self.decisions: Counter[str] = Counter()
        self.latencies: deque[float] = deque(maxlen=2000)

    def record(self, decision: str, latency_ms: float, error: bool = False) -> None:
        with self._lock:
            self.total += 1
            self.errors += int(error)
            self.decisions[decision] += 1
            self.latencies.append(float(latency_ms))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            vals = sorted(self.latencies)
            total = self.total
            errors = self.errors
            decisions = dict(self.decisions)
        if vals:
            p50 = statistics.median(vals)
            idx = min(len(vals) - 1, max(0, int(round(0.95 * (len(vals) - 1)))))
            p95 = vals[idx]
        else:
            p50 = p95 = None
        return {
            "uptime_s": round(time.time() - self.started, 1),
            "total": total,
            "errors": errors,
            "decisions": decisions,
            "latency_ms": {"p50": round(p50, 2) if p50 is not None else None,
                           "p95": round(p95, 2) if p95 is not None else None},
        }


class EdgeService:
    def __init__(self, model: AOIModel, max_body_bytes: int = 10 * 1024 * 1024):
        self.model = model
        self.max_body_bytes = max_body_bytes
        self.metrics = EdgeMetrics()

    def infer(self, body: bytes, image_id: str | None = None,
              metadata: dict[str, str] | None = None) -> dict[str, Any]:
        if not body:
            raise ValueError("空请求体")
        result = self.model.predict(body, image_id=image_id, metadata=metadata)
        self.metrics.record(result["decision"], result["latency_ms"])
        return result

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "schema": SCHEMA,
            "model_version": self.model.version,
            "threshold": self.model.threshold,
            "review_low": self.model.review_low,
            "model": str(self.model.model_path),
            "metrics": self.metrics.snapshot(),
        }


class EdgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "AOIEdge/1.0"

    @property
    def service(self) -> EdgeService:
        return self.server.service  # type: ignore[attr-defined]

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/healthz":
            self._json(HTTPStatus.OK, self.service.health())
        elif path == "/readyz":
            self._json(HTTPStatus.OK, {"ready": True, "model_version": self.service.model.version})
        elif path == "/metrics":
            self._json(HTTPStatus.OK, self.service.metrics.snapshot())
        elif path == "/":
            self._json(HTTPStatus.OK, {
                "schema": SCHEMA,
                "endpoints": ["GET /healthz", "GET /readyz", "GET /metrics", "POST /v1/infer"],
            })
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path != "/v1/infer":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        length = self.headers.get("Content-Length")
        if length is None:
            self._json(HTTPStatus.LENGTH_REQUIRED, {"error": "Content-Length required"})
            return
        try:
            n = int(length)
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid Content-Length"})
            return
        if n <= 0:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "empty body"})
            return
        if n > self.service.max_body_bytes:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "body too large"})
            return
        body = self.rfile.read(n)
        image_id = self.headers.get("X-Image-Id")
        metadata = {k: self.headers.get(k, "") for k in ("X-Product", "X-Lot", "X-Trigger-Id")}
        metadata = {k: v for k, v in metadata.items() if v}

        ctype = (self.headers.get("Content-Type") or "").lower()
        if "application/json" in ctype:
            try:
                payload = json.loads(body)
                raw = payload["image_base64"]
                body = base64.b64decode(raw, validate=True)
                image_id = image_id or payload.get("image_id")
                for key in ("product", "lot", "trigger_id"):
                    if payload.get(key):
                        metadata[key] = str(payload[key])
            except (KeyError, ValueError, TypeError, json.JSONDecodeError):
                self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON image_base64"})
                return

        try:
            result = self.service.infer(body, image_id=image_id, metadata=metadata)
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        except Exception:  # pragma: no cover - 运行时故障
            logger.exception("inference failed")
            self.service.metrics.record("ERROR", 0.0, error=True)
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "inference failed"})
            return
        self._json(HTTPStatus.OK, result)

    def log_message(self, fmt: str, *args: Any) -> None:
        logger.info("%s - %s", self.address_string(), fmt % args)


def make_server(service: EdgeService, host: str = "127.0.0.1", port: int = 8088) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), EdgeHandler)
    server.daemon_threads = True
    server.service = service  # type: ignore[attr-defined]
    return server


def _sample_image() -> Path:
    oof = ROOT / "out" / "ai" / "aoi_cv" / "oof_predictions.csv"
    if oof.exists():
        import csv
        with oof.open(newline="", encoding="utf-8") as fh:
            row = next(csv.DictReader(fh), None)
        if row:
            p = ROOT / row["path"]
            if p.exists():
                return p
    for p in (ROOT / "data" / "modelscope" / "aoi").rglob("*.jpg"):
        return p
    raise FileNotFoundError("找不到用于自检的图片")


def self_test(args: argparse.Namespace) -> int:
    import urllib.error
    import urllib.request

    model = AOIModel(args.model, args.policy, args.threshold, args.review_low)
    service = EdgeService(model, args.max_body_mb * 1024 * 1024)
    server = make_server(service, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    sample = _sample_image()
    try:
        with urllib.request.urlopen(base + "/healthz", timeout=5) as resp:
            health = json.loads(resp.read().decode("utf-8"))
        req = urllib.request.Request(
            base + "/v1/infer",
            data=sample.read_bytes(),
            method="POST",
            headers={"Content-Type": "image/jpeg", "X-Image-Id": "self-test"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        try:
            urllib.request.urlopen(urllib.request.Request(
                base + "/v1/infer", data=b"not-an-image", method="POST",
                headers={"Content-Type": "image/jpeg"}), timeout=5)
            raise AssertionError("invalid image should fail")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        print(json.dumps({
            "sample": str(sample),
            "health": health,
            "infer": result,
            "invalid_image_status": 400,
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def main(argv: list[str] | None = None, **kwargs: Any) -> int:
    parser = argparse.ArgumentParser(description="产线 AOI 边缘推理服务（PoC）")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--review-low", type=float, default=None,
                        help="启用 REVIEW 带：score >= review_low 且 < threshold")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--max-body-mb", type=int, default=10)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv, **kwargs)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    if args.self_test:
        return self_test(args)

    model = AOIModel(args.model, args.policy, args.threshold, args.review_low)
    service = EdgeService(model, args.max_body_mb * 1024 * 1024)
    server = make_server(service, args.host, args.port)
    print(json.dumps({
        "event": "listening",
        "url": f"http://{args.host}:{server.server_port}",
        "model_version": model.version,
        "threshold": model.threshold,
        "review_low": model.review_low,
    }, ensure_ascii=False), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
