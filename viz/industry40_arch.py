"""生成工业 4.0 升级层的五层架构图（用于案例 PDF）。"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "fig"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1f2933"
MUTED = "#6b7785"
ACCENT = "#0b6bcb"
GREEN = "#1f9d55"
AMBER = "#c77700"
LIGHT = "#f2f7fd"
LINE = "#c9d6e5"


def box(ax, x, y, w, h, title, sub, color=ACCENT, fc=LIGHT):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.006,rounding_size=0.016",
                                linewidth=1.3, edgecolor=color, facecolor=fc))
    ax.text(x + 0.016, y + h - 0.018, title, ha="left", va="top", fontsize=10.4,
            color=INK, fontweight="bold")
    ax.text(x + 0.016, y + h - 0.055, sub, ha="left", va="top", fontsize=7.5,
            color=MUTED, linespacing=1.35)


def arrow(ax, p1, p2, color=MUTED, lw=1.2):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=11,
                                 linewidth=lw, color=color))


def main():
    fig, ax = plt.subplots(figsize=(11.2, 6.4), dpi=200)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.02, 0.985, "工业 4.0 数据/信息与订单层：五层架构", fontsize=15.5,
            fontweight="bold", color=INK, va="top")
    ax.text(0.02, 0.925, "只读采集 · 不改控制逻辑 · 不改变 600 s 验收数字", fontsize=8.6,
            color=MUTED, va="top")

    # 左侧五层
    x, w = 0.055, 0.49
    layers = [
        ("业务层", "KPI 看板 · 订单换型 · 维护建议 · 追溯 · 只读 API", 0.720, GREEN),
        ("功能层", "数字孪生 · OEE · 能耗 · 预测维护 · 订单排产", 0.570, ACCENT),
        ("信息层", "SQLite historian · 事件哈希链 · 工件谱系哈希链", 0.420, ACCENT),
        ("连接层", "UNS topic · MQTT 映射 · OPC UA 子集 · LiveReplay · REST", 0.270, AMBER),
        ("资产层", "Line / Cell / Robot / PLC / Conveyor / Vision / Safety", 0.120, ACCENT),
    ]
    for name, sub, y, color in layers:
        box(ax, x, y, w, 0.112, name, sub, color=color)

    for y in [0.232, 0.382, 0.532, 0.682]:
        arrow(ax, (x + w / 2, y - 0.002), (x + w / 2, y + 0.050), color=ACCENT, lw=1.1)

    # 右侧数据产品
    rx, rw = 0.625, 0.345
    box(ax, rx, 0.715, rw, 0.125, "AAS 风格资产壳",
        "7 个资产 · 11 类子模型\nIdentification / OperationalData", GREEN, "#eefaf2")
    box(ax, rx, 0.565, rw, 0.125, "数字孪生快照",
        "KPI · OEE 瀑布 · 能耗 · 维护\n订单换型 · 600 帧实时回放", ACCENT)
    box(ax, rx, 0.415, rw, 0.125, "互操作契约",
        "104 个映射点（含 11 个动态属性）\nMQTT + OPC UA + LiveReplay", AMBER, "#fff8ec")
    box(ax, rx, 0.265, rw, 0.125, "Historian / 追溯",
        "telemetry 6,600 · events 317\ntrace 161 · 链校验通过", ACCENT)
    box(ax, rx, 0.115, rw, 0.125, "外部消费者（未来）",
        "MES / SCADA / 数据平台\n当前不声称已接通", MUTED, "#f7f8fa")

    arrow(ax, (rx + rw / 2, 0.240), (rx + rw / 2, 0.265), color=MUTED)

    # 右列标注
    ax.text(rx, 0.858, "数据产品 / 对外视图", fontsize=8.2, color=MUTED, va="bottom")

    # 底部说明
    ax.text(0.02, 0.050,
            "数据源：10 ms 控制仿真 → Industry40Observer（只读）→ historian → twin → order_run → dashboard/API → LiveReplay。\n"
            "边界：纯软件仿真；AAS/OPC UA 为工程化子集，未做 IDTA/OPC UA 认证；SQLite 非生产时序库；RUL 未做寿命标定。",
            fontsize=7.2, color=MUTED, va="top", linespacing=1.65)

    fig.savefig(OUT / "industry40_arch.png", bbox_inches="tight", facecolor="white")
    print(OUT / "industry40_arch.png")


if __name__ == "__main__":
    main()
