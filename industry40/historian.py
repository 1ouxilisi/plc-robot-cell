"""轻量工业时序库：SQLite 版 historian + 事件哈希链。

生产环境通常接 TimescaleDB/InfluxDB/MQTT broker；这里用标准库 SQLite
把数据模型、查询接口和审计链跑通，保证案例可离线复现。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


def _canonical(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(prev_hash: str, payload_json: str) -> str:
    return hashlib.sha256((prev_hash + "|" + payload_json).encode("utf-8")).hexdigest()


class Historian:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                asset_id TEXT NOT NULL,
                signal TEXT NOT NULL,
                value_json TEXT NOT NULL,
                unit TEXT,
                quality TEXT NOT NULL DEFAULT 'good'
            );
            CREATE INDEX IF NOT EXISTS idx_telemetry_asset_ts
                ON telemetry(asset_id, ts);
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                event_type TEXT NOT NULL,
                asset_id TEXT,
                payload_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
            CREATE TABLE IF NOT EXISTS traceability (
                part_id INTEGER PRIMARY KEY,
                payload_json TEXT NOT NULL,
                hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS kpi (
                ts REAL PRIMARY KEY,
                payload_json TEXT NOT NULL
            );
            """)

    def write_telemetry(self, ts: float, asset_id: str, signal: str, value: Any,
                        unit: str | None = None, quality: str = "good") -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO telemetry(ts, asset_id, signal, value_json, unit, quality) "
                "VALUES (?,?,?,?,?,?)",
                (float(ts), asset_id, signal, json.dumps(value, ensure_ascii=False),
                 unit, quality),
            )

    def write_event(self, ts: float, event_type: str, asset_id: str | None,
                    payload: dict) -> str:
        payload_json = _canonical(payload)
        with self._lock, self.conn:
            row = self.conn.execute("SELECT hash FROM events ORDER BY id DESC LIMIT 1").fetchone()
            prev = row["hash"] if row else ""
            h = _hash(prev, payload_json)
            self.conn.execute(
                "INSERT INTO events(ts, event_type, asset_id, payload_json, prev_hash, hash) "
                "VALUES (?,?,?,?,?,?)",
                (float(ts), event_type, asset_id, payload_json, prev, h),
            )
            return h

    def write_traceability(self, records) -> None:
        with self._lock, self.conn:
            for rec in records:
                data = rec.to_dict() if hasattr(rec, "to_dict") else dict(rec)
                self.conn.execute(
                    "INSERT OR REPLACE INTO traceability(part_id, payload_json, hash) VALUES (?,?,?)",
                    (int(data["part_id"]), json.dumps(data, ensure_ascii=False), str(data.get("hash", ""))),
                )

    def write_kpi(self, ts: float, payload: dict) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO kpi(ts, payload_json) VALUES (?,?)",
                (float(ts), json.dumps(payload, ensure_ascii=False)),
            )

    def query_telemetry(self, asset_id: str | None = None, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 5000))
        sql = "SELECT ts, asset_id, signal, value_json, unit, quality FROM telemetry"
        args: list[Any] = []
        if asset_id:
            sql += " WHERE asset_id=?"
            args.append(asset_id)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [{
            "ts": r["ts"], "asset_id": r["asset_id"], "signal": r["signal"],
            "value": json.loads(r["value_json"]), "unit": r["unit"], "quality": r["quality"],
        } for r in reversed(rows)]

    def query_events(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self.conn.execute(
                "SELECT ts, event_type, asset_id, payload_json, prev_hash, hash "
                "FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{
            "ts": r["ts"], "event_type": r["event_type"], "asset_id": r["asset_id"],
            "payload": json.loads(r["payload_json"]), "prev_hash": r["prev_hash"],
            "hash": r["hash"],
        } for r in reversed(rows)]

    def query_traceability(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            rows = self.conn.execute(
                "SELECT payload_json FROM traceability ORDER BY part_id ASC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows]

    def query_kpi(self, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        with self._lock:
            rows = self.conn.execute(
                "SELECT ts, payload_json FROM kpi ORDER BY ts DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"ts": r["ts"], **json.loads(r["payload_json"])} for r in reversed(rows)]

    def stats(self) -> dict:
        with self._lock:
            return {
                "telemetry": self.conn.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0],
                "events": self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
                "traceability": self.conn.execute("SELECT COUNT(*) FROM traceability").fetchone()[0],
                "kpi": self.conn.execute("SELECT COUNT(*) FROM kpi").fetchone()[0],
            }

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
