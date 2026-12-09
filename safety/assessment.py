"""安全功能评估（简化版，非认证）：Category / MTTFd / DCavg / PL 与停止时间预算。

依据 ISO 13849-1 的架构与简化查表思路，器件数据取典型值；
结论用于设计评审与作品集说明，不替代第三方安全认证。
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def series_mttfd(values: list[float]) -> float:
    """串联部件（同一通道）的等效 MTTFd，单位年。"""
    return 1.0 / sum(1.0 / v for v in values)


def pl_from_cat3(mttfd_years: float, dcavg: float) -> str:
    """Category 3 的简化 PL 判定（ISO 13849-1 表 7 的常用区间）。"""
    if mttfd_years >= 30 and dcavg >= 0.99:
        return "e"
    if mttfd_years >= 30 and dcavg >= 0.90:
        return "d"
    if mttfd_years >= 10 and dcavg >= 0.90:
        return "c"
    return "b"


@dataclass(frozen=True)
class SafetyFunction:
    sf_id: str
    name: str
    plr: str
    category: int
    channel_parts: list[tuple[str, float]]   # (部件, MTTFd/年)
    dcavg: float
    ccf_points: int
    note: str = ""

    @property
    def mttfd_years(self) -> float:
        return series_mttfd([m for _, m in self.channel_parts])

    @property
    def pfhd(self) -> float:
        """简化估算：PFHd ≈ (1-DCavg) / (MTTFd × 8760)，单位 1/h。"""
        return (1 - self.dcavg) / (self.mttfd_years * 8760.0)

    @property
    def pl(self) -> str:
        return pl_from_cat3(self.mttfd_years, self.dcavg)


@dataclass(frozen=True)
class ResponseChain:
    input_filter_ms: float
    logic_ms: float
    output_ms: float
    robot_decel_ms: float
    requirement_ms: float = 250.0
    max_joint_speed_deg_s: float = 271.0
    drive_decel_deg_s2: float = 3000.0
    tip_radius_mm: float = 600.0
    fence_distance_mm: float = 600.0
    reach_over_mm: float = 150.0
    approach_speed_mm_s: float = 1600.0

    @property
    def total_ms(self) -> float:
        return self.input_filter_ms + self.logic_ms + self.output_ms + self.robot_decel_ms

    @property
    def margin_ms(self) -> float:
        return self.requirement_ms - self.total_ms

    @property
    def braking_angle_deg(self) -> float:
        t = self.max_joint_speed_deg_s / self.drive_decel_deg_s2
        return 0.5 * self.drive_decel_deg_s2 * t * t

    @property
    def braking_arc_mm(self) -> float:
        return self.tip_radius_mm * self.braking_angle_deg * 3.141592653589793 / 180.0

    @property
    def safety_distance_mm(self) -> float:
        return self.approach_speed_mm_s * self.total_ms / 1000.0 + self.reach_over_mm

    @property
    def distance_margin_mm(self) -> float:
        return self.fence_distance_mm - self.safety_distance_mm


# ---------- 本项目的数据 ----------
FUNCTIONS = [
    SafetyFunction(
        sf_id="SF1", name="急停（双通道）", plr="d", category=3,
        channel_parts=[("急停按钮 2NC", 200.0), ("安全继电器", 150.0),
                       ("接触器 K1", 150.0), ("接触器 K2", 150.0)],
        dcavg=0.90, ccf_points=70,
        note="双通道 + 反馈回路（EDM），任一触点断开即切断驱动使能。",
    ),
    SafetyFunction(
        sf_id="SF2", name="安全门（双通道）", plr="d", category=3,
        channel_parts=[("门开关 2NC", 200.0), ("安全继电器", 150.0),
                       ("接触器 K1", 150.0), ("接触器 K2", 150.0)],
        dcavg=0.90, ccf_points=70,
        note="门打开时禁止启动；复位需门关闭且急停释放。",
    ),
    SafetyFunction(
        sf_id="SF3", name="机器人故障超时（过程保护）", plr="b", category=1,
        channel_parts=[("PLC 软件监视", 100.0)], dcavg=0.0, ccf_points=65,
        note="8 s 未收到 Done 即锁存故障，属于过程保护，不计入安全功能。",
    ),
]

CHAIN = ResponseChain(
    input_filter_ms=10.0,
    logic_ms=15.0,
    output_ms=5.0,
    robot_decel_ms=90.0,
)


def assess() -> dict:
    functions = []
    for f in FUNCTIONS:
        functions.append({
            **{k: v for k, v in asdict(f).items() if k != "channel_parts"},
            "channel_parts": [{"name": n, "mttfd_years": m} for n, m in f.channel_parts],
            "mttfd_years": round(f.mttfd_years, 2),
            "pfhd_per_h": f.pfhd if f.category == 3 else None,
            "pl": f.pl if f.category == 3 else "—",
            "pl_ok": f.pl == f.plr if f.sf_id != "SF3" else None,
        })
    return {
        "standard": "ISO 13849-1（简化评估，非认证）",
        "functions": functions,
        "response": {
            "total_ms": CHAIN.total_ms,
            "requirement_ms": CHAIN.requirement_ms,
            "margin_ms": CHAIN.margin_ms,
            "braking_angle_deg": round(CHAIN.braking_angle_deg, 1),
            "braking_arc_mm": round(CHAIN.braking_arc_mm, 1),
            "safety_distance_mm": round(CHAIN.safety_distance_mm, 1),
            "fence_distance_mm": CHAIN.fence_distance_mm,
            "distance_margin_mm": round(CHAIN.distance_margin_mm, 1),
        },
        "ccf_requirement_points": 65,
        "disclaimer": "器件 MTTFd 为典型值，PFHd 为简化估算；量产前需按实际器件手册与第三方评估复核。",
    }


def to_markdown(data: dict) -> str:
    lines = ["# 安全功能评估（简化，非认证）", "",
             f"依据：{data['standard']}。", "",
             "## 安全功能", "",
             "| 功能 | 名称 | PLr | Cat | MTTFd / 年 | DCavg | PFHd / h | PL | 结论 |",
             "| --- | --- | :---: | :---: | ---: | ---: | ---: | :---: | --- |"]
    for f in data["functions"]:
        ok = "—" if f["pl_ok"] is None else ("满足" if f["pl_ok"] else "不满足")
        lines.append(
            f"| {f['sf_id']} | {f['name']} | {f['plr']} | {f['category']} | "
            f"{f['mttfd_years']} | {f['dcavg']*100:.0f}% | "
            f"{(f'{f['pfhd_per_h']:.2e}' if f['pfhd_per_h'] is not None else '—')} | {f['pl']} | {ok} |"
        )
    r = data["response"]
    lines += ["", "## 停止时间与安全距离", "",
              f"- 响应链：输入滤波 10 ms + 安全继电器 15 ms + 驱动 STO 5 ms + 机器人减速 90 ms = **{r['total_ms']:.0f} ms**，要求 ≤ {r['requirement_ms']:.0f} ms，余量 {r['margin_ms']:.0f} ms。",
              f"- 271 °/s、3000 °/s² 下制动角 {r['braking_angle_deg']}°，末端弧长 {r['braking_arc_mm']} mm。",
              f"- ISO 13855：S = 1600 mm/s × {r['total_ms']/1000:.2f} s + 150 mm = {r['safety_distance_mm']} mm；围栏 600 mm，余量 {r['distance_margin_mm']} mm。",
              "", "## 说明", "",
              f"- CCF 要求 ≥ {data['ccf_requirement_points']} 分，本设计按 70 分取值（分离、多样性、过压保护、环境、经验）。",
              f"- {data['disclaimer']}",
              ""]
    return "\n".join(lines)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out = root / "out" / "safety"
    out.mkdir(parents=True, exist_ok=True)
    data = assess()
    (out / "assessment.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "docs" / "安全评估.md").write_text(to_markdown(data), encoding="utf-8")
    print(json.dumps(data["response"], ensure_ascii=False))
    for f in data["functions"]:
        pfhd = f"{f['pfhd_per_h']:.2e}" if f["pfhd_per_h"] is not None else "—"
        print(f["sf_id"], f["name"], f["pl"], f["mttfd_years"], pfhd)


if __name__ == "__main__":
    main()
