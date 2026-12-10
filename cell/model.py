"""分拣单元物理模型：输送线、挡停、排队、工件与料箱。"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import layout as L


@dataclass
class Part:
    pid: int
    defect: bool
    x: float
    spawn_t: float
    arrive_t: float | None = None
    state: str = "belt"      # belt / carried / placed / scrap
    bin: str | None = None


@dataclass
class CellState:
    parts: list[Part] = field(default_factory=list)
    carried: Part | None = None
    placements: list[dict] = field(default_factory=list)
    scraps: list[dict] = field(default_factory=list)
    next_pid: int = 1
    next_spawn_t: float = 0.0


class Cell:
    def __init__(self, rng: random.Random, supply_interval=L.SUPPLY_INTERVAL,
                 defect_rate: float = L.DEFECT_RATE, belt_speed: float = L.BELT_SPEED):
        self.rng = rng
        self.supply_interval = supply_interval
        self.defect_rate = defect_rate
        self.belt_speed = belt_speed
        self.state = CellState()
        self.state.next_spawn_t = rng.uniform(*supply_interval)
        self.total_spawned = 0
        # 全量工件谱系：即使已放行/报废也保留，供追溯与数字孪生使用。
        self.spawned: list[Part] = []

    # ---------- 传感器 ----------
    def part_at_pick(self) -> Part | None:
        for p in self.state.parts:
            if p.state == "belt" and abs(p.x - L.PICK_X) <= 1.5:
                return p
        return None

    def pe1(self) -> bool:
        return self.part_at_pick() is not None

    # ---------- 动作 ----------
    def take_part(self, part: Part) -> None:
        if part in self.state.parts:
            self.state.parts.remove(part)
        part.state = "carried"
        self.state.carried = part

    def place_part(self, part: Part, bin_name: str) -> None:
        part.state = "placed"
        part.bin = bin_name
        self.state.carried = None
        self.state.placements.append(
            {"pid": part.pid, "bin": bin_name, "defect": part.defect}
        )

    def discard_part(self, part: Part, reason: str, now: float | None = None) -> None:
        if part in self.state.parts:
            self.state.parts.remove(part)
        part.state = "scrap"
        self.state.carried = None
        self.state.scraps.append({
            "pid": part.pid,
            "reason": reason,
            "t": 0.0 if now is None else now,
        })

    # ---------- 物理步进 ----------
    def step(self, dt: float, now: float, belt_on: bool, stopper_extended: bool) -> None:
        if now >= self.state.next_spawn_t:
            self._try_spawn(now)

        parts = sorted(self.state.parts, key=lambda p: p.x, reverse=True)
        ahead_limit = 1e9
        # 挡停销始终限制工件中心不超过取料位；缩回只释放 120 mm 的进给间隙
        limit = L.PICK_X
        for i, part in enumerate(parts):
            if part.state != "belt":
                continue
            # 前车限制（含挡停）
            move_limit = min(limit, ahead_limit - L.PART_GAP)
            v = self.belt_speed if belt_on else 0.0
            new_x = min(part.x + v * dt, move_limit)
            part.x = max(part.x, min(new_x, move_limit))
            if part.arrive_t is None and abs(part.x - L.PICK_X) <= 1.0:
                part.arrive_t = now
            ahead_limit = part.x

    def _try_spawn(self, now: float) -> None:
        # 入口处 120 mm 内无件才放行新件
        if any(p.x < L.BELT_START_X + L.PART_GAP for p in self.state.parts):
            self.state.next_spawn_t = now + 0.5
            return
        part = Part(
            pid=self.state.next_pid,
            defect=self.rng.random() < self.defect_rate,
            x=L.BELT_START_X,
            spawn_t=now,
        )
        self.state.parts.append(part)
        self.spawned.append(part)
        self.state.next_pid += 1
        self.total_spawned += 1
        self.state.next_spawn_t = now + self.rng.uniform(*self.supply_interval)
