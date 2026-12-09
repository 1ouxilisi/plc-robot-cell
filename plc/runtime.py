"""软 PLC 运行时（IEC 61131-3 指令表 / 梯形图子集）。

支持元件：
  LD/LDN/AND/ANDN/OR/ORN  触点串并联
  ST/STN                  线圈
  S/R                     置位/复位（位、定时器、计数器）
  TON                     接通延时定时器（ms）
  CTU                     加计数器（上升沿）
  R_TRIG                  上升沿检测（状态保存在指定 M 位）

扫描模型与真实小型 PLC 一致：
  读输入映像 -> 逐条执行程序 -> 更新输出映像 -> 定时器/计数器按扫描周期推进。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


BIT_AREAS = {"I": "input", "Q": "output", "M": "memory"}


@dataclass
class Timer:
    preset_ms: int
    elapsed_ms: int = 0
    q: bool = False
    name: str = ""

    def update(self, enabled: bool, dt_ms: int) -> None:
        if enabled:
            self.elapsed_ms = min(self.elapsed_ms + dt_ms, self.preset_ms)
            self.q = self.elapsed_ms >= self.preset_ms
        else:
            self.elapsed_ms = 0
            self.q = False

    def reset(self) -> None:
        self.elapsed_ms = 0
        self.q = False


@dataclass
class Counter:
    preset: int
    cv: int = 0
    q: bool = False
    last_power: bool = False
    name: str = ""

    def update(self, power: bool) -> None:
        if power and not self.last_power:
            self.cv += 1
        self.last_power = power
        self.q = self.cv >= self.preset

    def reset(self) -> None:
        self.cv = 0
        self.q = False
        self.last_power = False


@dataclass
class Instruction:
    op: str
    args: list[str]
    line_no: int
    source: str = ""
    # R_TRIG 需要按指令实例保存边沿状态，不能共用 M 位以外的存储
    edge_state: bool = False


@dataclass
class SoftPLC:
    program_path: str | Path
    scan_ms: int = 10
    inputs: dict[str, bool] = field(default_factory=dict)
    outputs: dict[str, bool] = field(default_factory=dict)
    memory: dict[str, bool] = field(default_factory=dict)
    timers: dict[str, Timer] = field(default_factory=dict)
    counters: dict[str, Counter] = field(default_factory=dict)
    instructions: list[Instruction] = field(default_factory=list)
    scan_count: int = 0

    def __post_init__(self) -> None:
        self.instructions = parse_program(self.program_path)

    # ---------- 位地址 ----------
    def _get_bit(self, addr: str) -> bool:
        addr = addr.strip()
        if "." in addr and addr[0] in "TC":
            tag, member = addr.split(".", 1)
            if tag.startswith("T"):
                if tag not in self.timers:
                    self.timers[tag] = Timer(0, name=tag)
                return {"Q": self.timers[tag].q}.get(member, False)
            if tag not in self.counters:
                self.counters[tag] = Counter(0, name=tag)
            return {"Q": self.counters[tag].q}.get(member, False)
        if not addr.startswith("%"):
            raise ValueError(f"非法位地址: {addr}")
        area = addr[1]
        kind = BIT_AREAS.get(area)
        if kind is None:
            raise ValueError(f"非法位地址: {addr}")
        table = {"input": self.inputs, "output": self.outputs, "memory": self.memory}[kind]
        return table.get(addr, False)

    def _set_bit(self, addr: str, value: bool) -> None:
        addr = addr.strip()
        if not addr.startswith("%"):
            raise ValueError(f"非法位地址: {addr}")
        area = addr[1]
        kind = BIT_AREAS.get(area)
        if kind is None:
            raise ValueError(f"非法位地址: {addr}")
        table = {"input": self.inputs, "output": self.outputs, "memory": self.memory}[kind]
        table[addr] = bool(value)

    # ---------- 对外接口 ----------
    def write_inputs(self, values: dict[str, bool]) -> None:
        for addr, value in values.items():
            self.inputs[addr] = bool(value)

    def get(self, addr: str) -> bool:
        return self._get_bit(addr)

    def counter_value(self, name: str) -> int:
        return self.counters[name].cv if name in self.counters else 0

    def timer_value(self, name: str) -> int:
        return self.timers[name].elapsed_ms if name in self.timers else 0

    def scan(self) -> None:
        power = False
        for ins in self.instructions:
            op = ins.op
            if op == "LD":
                power = self._get_bit(ins.args[0])
            elif op == "LDN":
                power = not self._get_bit(ins.args[0])
            elif op == "AND":
                power = power and self._get_bit(ins.args[0])
            elif op == "ANDN":
                power = power and not self._get_bit(ins.args[0])
            elif op == "OR":
                power = power or self._get_bit(ins.args[0])
            elif op == "ORN":
                power = power or not self._get_bit(ins.args[0])
            elif op == "ST":
                self._set_bit(ins.args[0], power)
            elif op == "STN":
                self._set_bit(ins.args[0], not power)
            elif op == "S":
                if power:
                    self._set_bit(ins.args[0], True)
            elif op == "R":
                if power:
                    self._reset(ins.args[0])
            elif op == "TON":
                tag = ins.args[0]
                preset = int(ins.args[1])
                timer = self.timers.setdefault(tag, Timer(preset, name=tag))
                timer.preset_ms = preset
                timer.update(power, self.scan_ms)
            elif op == "CTU":
                tag = ins.args[0]
                preset = int(ins.args[1])
                counter = self.counters.setdefault(tag, Counter(preset, name=tag))
                counter.preset = preset
                counter.update(power)
            elif op == "R_TRIG":
                rising = power and not ins.edge_state
                ins.edge_state = power
                power = rising
            elif op in ("NOP", "END"):
                continue
            else:
                raise ValueError(f"第 {ins.line_no} 行不支持的指令 {op}: {ins.source}")
        self.scan_count += 1

    def _reset(self, target: str) -> None:
        if target.startswith("T"):
            self.timers.setdefault(target, Timer(0, name=target)).reset()
        elif target.startswith("C"):
            self.counters.setdefault(target, Counter(0, name=target)).reset()
        else:
            self._set_bit(target, False)

    # ---------- 诊断 ----------
    def used_addresses(self) -> list[str]:
        addrs = set()
        for ins in self.instructions:
            for arg in ins.args:
                if arg.startswith("%"):
                    addrs.add(arg)
                elif arg[:1] in "TC" and len(arg) > 1 and arg[1].isdigit():
                    addrs.add(arg.split(".")[0])
        return sorted(addrs)


def parse_program(path: str | Path) -> list[Instruction]:
    instructions: list[Instruction] = []
    for line_no, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        parts = line.split(None, 1)
        op = parts[0].upper()
        args: list[str] = []
        if len(parts) > 1:
            args = [a.strip() for a in parts[1].split(",")]
        instructions.append(Instruction(op=op, args=args, line_no=line_no, source=raw.strip()))
    return instructions


if __name__ == "__main__":
    import sys

    plc = SoftPLC(sys.argv[1] if len(sys.argv) > 1 else "plc/program.il")
    for _ in range(10):
        plc.scan()
    print(f"扫描 {plc.scan_count} 次，使用地址 {len(plc.used_addresses())} 个")
