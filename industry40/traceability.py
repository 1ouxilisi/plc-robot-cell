"""工件级数字线程：从来料到分箱/报废的可追溯谱系。

每条记录带 prev_hash + hash，形成防篡改的轻量哈希链。它不是区块链，
但足以在演示中证明“记录被改过会被发现”，并为后续 MES/质量追溯留接口。
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable


def _canonical(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(prev_hash: str, payload: dict) -> str:
    return hashlib.sha256((prev_hash + "|" + _canonical(payload)).encode("utf-8")).hexdigest()


@dataclass
class TraceRecord:
    part_id: int
    spawn_t: float
    arrive_t: float | None
    pick_t: float | None
    place_t: float | None
    scrap_t: float | None
    cycle_s: float | None
    bin: str | None
    defect: bool
    result: str
    placed: bool = False
    retried: bool = False
    reason: str | None = None
    prev_hash: str = ""
    hash: str = ""

    def payload(self) -> dict:
        data = asdict(self)
        data.pop("prev_hash", None)
        data.pop("hash", None)
        return data

    def to_dict(self) -> dict:
        return asdict(self)


def build_traceability(sim) -> list[TraceRecord]:
    """从仿真对象构建全量工件谱系（含 WIP/报废）。"""
    cycles = {c.part_id: c for c in getattr(sim.robot, "cycles", [])}
    scraps = {s.get("pid"): s for s in getattr(sim.cell.state, "scraps", [])}
    placements = {p.get("pid"): p for p in getattr(sim.cell.state, "placements", [])}
    records: list[TraceRecord] = []
    prev = ""
    for part in getattr(sim.cell, "spawned", []):
        cycle = cycles.get(part.pid)
        scrap = scraps.get(part.pid)
        placement = placements.get(part.pid)
        if cycle is not None:
            result = "REWORK" if cycle.defect else "GOOD"
            rec = TraceRecord(
                part_id=part.pid,
                spawn_t=round(part.spawn_t, 3),
                arrive_t=None if part.arrive_t is None else round(part.arrive_t, 3),
                pick_t=round(cycle.t_start, 3),
                place_t=round(cycle.t_done, 3),
                scrap_t=None,
                cycle_s=round(cycle.duration, 3),
                bin=cycle.bin_name,
                defect=bool(cycle.defect),
                result=result,
                placed=True,
                retried=bool(cycle.retried),
            )
        elif placement is not None:
            # 放料后机器人故障：工件已进箱，同时留下报废事件；保留双重事实。
            result = "SCRAP" if scrap is not None else ("REWORK" if placement.get("defect") else "GOOD")
            rec = TraceRecord(
                part_id=part.pid,
                spawn_t=round(part.spawn_t, 3),
                arrive_t=None if part.arrive_t is None else round(part.arrive_t, 3),
                pick_t=None,
                place_t=None,
                scrap_t=round(float(scrap.get("t", 0.0)), 3) if scrap else None,
                cycle_s=None,
                bin=placement.get("bin"),
                defect=bool(placement.get("defect", part.defect)),
                result=result,
                placed=True,
                retried=False,
                reason=str(scrap.get("reason")) if scrap else "placed_without_cycle_record",
            )
        elif scrap is not None:
            rec = TraceRecord(
                part_id=part.pid,
                spawn_t=round(part.spawn_t, 3),
                arrive_t=None if part.arrive_t is None else round(part.arrive_t, 3),
                pick_t=None,
                place_t=None,
                scrap_t=round(float(scrap.get("t", 0.0)), 3),
                cycle_s=None,
                bin=None,
                defect=bool(part.defect),
                result="SCRAP",
                placed=False,
                retried=False,
                reason=str(scrap.get("reason", "unknown")),
            )
        else:
            rec = TraceRecord(
                part_id=part.pid,
                spawn_t=round(part.spawn_t, 3),
                arrive_t=None if part.arrive_t is None else round(part.arrive_t, 3),
                pick_t=None,
                place_t=None,
                scrap_t=None,
                cycle_s=None,
                bin=part.bin,
                defect=bool(part.defect),
                result="WIP",
                placed=False,
                retried=False,
                reason="not_processed_in_shift",
            )
        rec.prev_hash = prev
        rec.hash = _hash(prev, rec.payload())
        prev = rec.hash
        records.append(rec)
    return records


def verify_chain(records: Iterable[TraceRecord | dict]) -> dict:
    prev = ""
    count = 0
    for idx, raw in enumerate(records):
        rec = raw.to_dict() if isinstance(raw, TraceRecord) else dict(raw)
        if rec.get("prev_hash") != prev:
            return {"valid": False, "records": count, "first_bad": idx, "last_hash": prev}
        payload = {k: v for k, v in rec.items() if k not in ("prev_hash", "hash")}
        expected = _hash(prev, payload)
        if rec.get("hash") != expected:
            return {"valid": False, "records": count, "first_bad": idx, "last_hash": prev}
        prev = expected
        count += 1
    return {"valid": True, "records": count, "first_bad": None, "last_hash": prev}


def summarize(records: list[TraceRecord]) -> dict:
    good = sum(1 for r in records if r.placed and not r.defect)
    rework = sum(1 for r in records if r.placed and r.defect)
    scrap = sum(1 for r in records if r.result == "SCRAP")
    wip = sum(1 for r in records if r.result == "WIP")
    chain = verify_chain(records)
    return {
        "total": len(records),
        "good": good,
        "rework": rework,
        "scrap": scrap,
        "wip": wip,
        "placed": good + rework,
        # 放料后故障会同时形成“已放料 + 报废事件”，这里显式暴露重叠，避免账不平。
        "overlap": max(0, good + rework + scrap + wip - len(records)),
        "chain_valid": chain["valid"],
        "chain_records": chain["records"],
        "first_bad": chain["first_bad"],
        "last_hash": chain["last_hash"],
    }


def export_csv(records: list[TraceRecord], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["part_id", "spawn_t", "arrive_t", "pick_t", "place_t", "scrap_t",
                    "cycle_s", "bin", "defect", "result", "placed", "retried", "reason",
                    "prev_hash", "hash"])
        for r in records:
            d = r.to_dict()
            w.writerow([d[k] for k in ["part_id", "spawn_t", "arrive_t", "pick_t", "place_t",
                                       "scrap_t", "cycle_s", "bin", "defect", "result",
                                       "placed", "retried", "reason", "prev_hash", "hash"]])


def export_json(records: list[TraceRecord], path: str | Path, summary: dict | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "schema": "plc-scara/traceability/1.0",
        "summary": summary or summarize(records),
        "records": [r.to_dict() for r in records],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
