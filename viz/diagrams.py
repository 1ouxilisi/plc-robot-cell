"""生成案例所需的工程图：架构图、时序图、梯形图、运行曲线与场景对比。"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle, Circle

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "fig"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#ffffff"
INK = "#1f2933"
MUTED = "#6b7785"
ACCENT = "#0b6bcb"
GREEN = "#1f9d55"
AMBER = "#c77700"
RED = "#c0392b"


def _box(ax, x, y, w, h, title, sub="", color=ACCENT, fc="#f2f7fd"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                                linewidth=1.4, edgecolor=color, facecolor=fc))
    ax.text(x + w / 2, y + h - 0.035, title, ha="center", va="top", fontsize=11.5,
            color=INK, fontweight="bold")
    if sub:
        ax.text(x + w / 2, y + h - 0.085, sub, ha="center", va="top", fontsize=9, color=MUTED,
                linespacing=1.45)


def _arrow(ax, p1, p2, text="", color=MUTED, style="-|>", rad=0.0, fs=8.6, offset=(0, 0)):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=12,
                                 linewidth=1.2, color=color,
                                 connectionstyle=f"arc3,rad={rad}"))
    if text:
        mx, my = (p1[0] + p2[0]) / 2 + offset[0], (p1[1] + p2[1]) / 2 + offset[1]
        ax.text(mx, my, text, ha="center", va="center", fontsize=fs, color=color,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.9))


def architecture():
    fig, ax = plt.subplots(figsize=(12.4, 6.6), dpi=150)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("系统架构：软 PLC + SCARA 控制器 + 单元仿真", fontsize=15, color=INK, pad=14)

    _box(ax, 0.04, 0.70, 0.30, 0.20, "上位 HMI / 数据采集",
         "产量·节拍·报警·状态\nModbus TCP（保持寄存器/线圈）", color="#7b61ff", fc="#f5f2ff")
    _box(ax, 0.04, 0.36, 0.30, 0.24, "软 PLC 运行时",
         "IEC 61131-3 指令表解释器\n10 ms 扫描 · 输入映像→程序→输出映像\nTON / CTU / R_TRIG / 自锁与互锁", color=ACCENT)
    _box(ax, 0.40, 0.36, 0.22, 0.24, "I/O 映像区",
         "%I0.0–%I1.7 输入\n%Q0.0–%Q0.7 输出\n%M / T / C 中间变量", color="#0f766e", fc="#effaf7")
    _box(ax, 0.70, 0.58, 0.26, 0.26, "机器人控制器",
         "SCARA 逆解 + 关节限位\n笛卡尔直线插补\n梯形速度规划 / 降速重规划\nStart·Ready·Busy·Done·Fault", color="#b45309", fc="#fff8ec")
    _box(ax, 0.70, 0.10, 0.26, 0.30, "现场设备模型",
         "输送带 300 mm/s · 挡停气缸\n光电 PE1 · 三色灯 · 蜂鸣器\n工件队列 / A·B 料箱\n故障与急停注入", color=GREEN, fc="#f1faf4")

    _arrow(ax, (0.34, 0.80), (0.40, 0.56), "状态/计数", color="#7b61ff", rad=-0.1)
    _arrow(ax, (0.62, 0.48), (0.70, 0.66), "启动脉冲 / 状态位", color=AMBER, rad=-0.08, offset=(0, 0.03))
    _arrow(ax, (0.70, 0.42), (0.62, 0.42), "I/O 状态", color=GREEN, rad=0.0, offset=(0, 0.035))
    _arrow(ax, (0.40, 0.40), (0.34, 0.44), "输出映像", color=ACCENT, rad=0.0, offset=(0, 0.03))
    _arrow(ax, (0.83, 0.58), (0.83, 0.40), "取放动作", color=AMBER, rad=0.0, offset=(0.09, 0))

    ax.text(0.5, 0.03,
            "同一份控制逻辑可在仿真与实机间切换：仿真走进程内 I/O，实机映射为 Modbus TCP / 硬接线。",
            ha="center", fontsize=9.5, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def ladder():
    fig, ax = plt.subplots(figsize=(12.6, 6.4), dpi=150)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    ax.set_title("梯形图节选（与 program.il 对应）：启动自锁 / 允许启动 / 启动脉冲",
                 fontsize=14, color=INK, pad=10)

    L, R = 8.0, 96.0
    rungs = [
        dict(y=82, tag="NW1", contacts=[("%I0.0", "启动", False), ("%I0.1", "停止", True),
                                        ("%I0.2", "急停", True), ("%I0.3", "安全门", True),
                                        ("%M0.3", "故障", True)], coil=("%M0.0", "运行"),
             parallel=("%M0.0", "自锁", False)),
        dict(y=52, tag="NW5", contacts=[("%M0.0", "运行", False), ("T1.Q", "到位去抖", False),
                                        ("%I0.5", "Ready", False), ("%I0.6", "Busy", True),
                                        ("%M0.1", "周期中", True), ("%M0.3", "故障", True),
                                        ("%M1.1", "换箱", True), ("%M1.2", "放行", True)],
             coil=("%M1.0", "允许启动"), parallel=None),
        dict(y=22, tag="NW6", contacts=[("%M1.0", "允许启动", False), ("P", "上升沿", False)],
             coil=("%M0.1", "周期置位"), parallel=None),
    ]

    for r in rungs:
        y = r["y"]
        n = len(r["contacts"])
        span = R - 14 - L
        step = span / n
        xs = [L + step * (i + 1) for i in range(n)]
        ax.plot([L, L], [y - 7, y + 7], color=INK, lw=2.2)
        ax.plot([R, R], [y - 7, y + 7], color=INK, lw=2.2)
        ax.text(L - 1.2, y + 6.2, r["tag"], ha="right", va="top", fontsize=9, color=MUTED)

        # 主干导线
        ax.plot([L, xs[0] - 1.9], [y, y], color=INK, lw=1.6)
        for i in range(n - 1):
            ax.plot([xs[i] + 1.9, xs[i + 1] - 1.9], [y, y], color=INK, lw=1.6)

        for x, (addr, name, nc) in zip(xs, r["contacts"]):
            ax.text(x, y + 5.4, addr, ha="center", fontsize=8.0, color=INK)
            ax.text(x, y - 6.4, name, ha="center", fontsize=7.6, color=MUTED)
            if addr == "P":
                ax.plot([x, x], [y - 2.0, y + 2.0], color=INK, lw=1.8)
                ax.text(x, y + 3.4, "P", ha="center", fontsize=8, color=INK)
            else:
                ax.plot([x - 1.15, x - 1.15], [y - 1.7, y + 1.7], color=INK, lw=1.7)
                ax.plot([x + 1.15, x + 1.15], [y - 1.7, y + 1.7], color=INK, lw=1.7)
                if nc:
                    ax.plot([x - 1.7, x + 1.7], [y - 2.3, y + 2.3], color=INK, lw=1.2)

        # 线圈
        cx = 89.0
        ax.plot([xs[-1] + 1.9, cx - 3.0], [y, y], color=INK, lw=1.6)
        ax.add_patch(Circle((cx, y), 3.0, fill=False, edgecolor=INK, lw=1.8))
        ax.text(cx, y + 5.6, r["coil"][0], ha="center", fontsize=8.0, color=INK)
        ax.text(cx, y - 6.8, r["coil"][1], ha="center", fontsize=7.6, color=MUTED)
        ax.plot([cx + 3.0, R], [y, y], color=INK, lw=1.6)

        # 并联自锁支路
        if r["parallel"]:
            addr, name, _ = r["parallel"]
            x0, x1 = L, xs[0] + 1.9
            yb = y - 10.5
            xm = (x0 + x1) / 2
            ax.plot([x0, x0], [y, yb], color=INK, lw=1.5)
            ax.plot([x1, x1], [y, yb], color=INK, lw=1.5)
            ax.plot([x0, xm - 1.9], [yb, yb], color=INK, lw=1.5)
            ax.plot([xm + 1.9, x1], [yb, yb], color=INK, lw=1.5)
            ax.plot([xm - 1.15, xm - 1.15], [yb - 1.7, yb + 1.7], color=INK, lw=1.7)
            ax.plot([xm + 1.15, xm + 1.15], [yb - 1.7, yb + 1.7], color=INK, lw=1.7)
            ax.text(xm, yb + 3.6, addr, ha="center", fontsize=7.8, color=INK)
            ax.text(xm, yb - 5.6, name, ha="center", fontsize=7.4, color=MUTED)
            ax.plot([x1, x1], [yb, y], color=INK, lw=1.5)

    ax.text(50, 6,
            "注：触点符号为常开，带斜线为常闭；“P”为上升沿检测。程序以 IEC 61131-3 指令表编写，由运行时逐条解释执行。",
            ha="center", fontsize=9, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "ladder.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def sequence():
    from cell.simulate import SimConfig, Simulation

    sim = Simulation(SimConfig(duration=22, seed=42, fault_rate=0.0, defect_rate=0.0, record_timeline=False))
    events = []
    prev = {}
    for i in range(2200):
        sim.t = i * 0.01
        sim._tick()
        bits = {
            "PE1": sim.plc.get("%I0.4"),
            "Start": sim.plc.get("%Q0.2"),
            "Busy": sim.plc.get("%I0.6"),
            "Done": sim.plc.get("%I0.7"),
            "Stop": sim.plc.get("%Q0.1"),
            "Count": sim.plc.get("%M0.7"),
        }
        for k, v in bits.items():
            if prev.get(k) != v:
                events.append((sim.t, k, v))
                prev[k] = v
        if sim.t > 16:
            break

    fig, ax = plt.subplots(figsize=(12.6, 5.2), dpi=150)
    ax.set_xlim(9.0, 15.0)
    ax.set_ylim(-0.4, 3.6)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_yticks([])
    ax.set_title("单次取放时序：PLC 与机器人握手信号（10 ms 扫描）", fontsize=14, color=INK, pad=10)
    lanes = ["PLC → 机器人：Start", "机器人 → PLC：Busy / Done", "PLC → 挡停：YV1", "输送线：PE1 工件到位"]
    ys = [3, 2.2, 1.4, 0.6]
    for lane, y in zip(lanes, ys):
        ax.text(8.92, y, lane, ha="right", va="center", fontsize=9, color=MUTED)
        ax.plot([9, 15], [y, y], color="#e3e8ee", lw=9, solid_capstyle="butt")

    labeled = set()

    def draw(y, t0, t1, label, color, dy=0.24, key=None):
        ax.plot([t0, t1], [y, y], color=color, lw=9, solid_capstyle="butt")
        if label and (key is None or key not in labeled):
            ax.text(t0 + 0.02, y + dy, label, fontsize=8.4, color=color, va="bottom")
            if key:
                labeled.add(key)

    for t, k, v in events:
        if t < 9.0:
            continue
        if k == "Start" and v:
            t_end = min(next((tt for tt, kk, vv in events if kk == "Start" and not vv and tt > t), t + 0.1), 15.0)
            draw(3, t, t_end, "Start 脉冲 100 ms", AMBER, key="start")
        if k == "Busy" and v:
            t_end = min(next((tt for tt, kk, vv in events if kk == "Busy" and not vv and tt > t), t + 3.6), 15.0)
            draw(2.2, t, t_end, "Busy 运动中（3.6 s）", ACCENT, key="busy")
        if k == "Done" and v:
            t_end = min(next((tt for tt, kk, vv in events if kk == "Done" and not vv and tt > t), t + 0.15), 15.0)
            draw(2.2, t, t_end, "Done 150 ms", GREEN, dy=0.24, key="done")
        if k == "Stop" and not v:
            t_end = min(next((tt for tt, kk, vv in events if kk == "Stop" and vv and tt > t), t + 0.25), 15.0)
            draw(1.4, t, t_end, "挡停缩回 250 ms", RED, key="stop")
        if k == "PE1" and v:
            t_end = min(next((tt for tt, kk, vv in events if kk == "PE1" and not vv and tt > t), t + 1), 15.0)
            draw(0.6, t, t_end, "工件到位", GREEN, key="pe1")
        if k == "Count" and v:
            ax.annotate("完成计数 +1", xy=(t, 2.1), xytext=(t - 0.9, 3.35),
                        fontsize=8.2, color=GREEN,
                        arrowprops=dict(arrowstyle="->", color=GREEN, lw=1))
    ax.set_xticks([9, 10, 11, 12, 13, 14, 15])
    ax.set_xlabel("时间 / s", fontsize=9, color=MUTED)
    ax.tick_params(axis="x", labelsize=8.5, colors=MUTED)
    fig.subplots_adjust(left=0.27, right=0.975, top=0.86, bottom=0.12)
    fig.savefig(OUT / "sequence.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def timeline():
    rows = list(csv.DictReader((ROOT / "out/scenarios/baseline/timeline.csv").open(encoding="utf-8")))
    t = [float(r["t"]) for r in rows]
    count = [int(r["count"]) for r in rows]
    states = [r["state"] for r in rows]

    def spans(target):
        out, begin = [], None
        for i, st in enumerate(states):
            if st == target and begin is None:
                begin = t[i]
            elif st != target and begin is not None:
                out.append((begin, t[i]))
                begin = None
        if begin is not None:
            out.append((begin, t[-1]))
        return out

    fig, ax = plt.subplots(figsize=(12.6, 4.4), dpi=150)
    ax.axvspan(0, 600, color="#dff0e6", lw=0)
    ax.axvspan(0, 1.2, color="#eceff2", lw=0)
    for a, b in spans("binfull"):
        ax.axvspan(a, b, color="#f6d58a", lw=0)
    for a, b in spans("fault"):
        ax.axvspan(a, b, color="#ef9a9a", lw=0)
    ax2 = ax.twinx()
    ax2.plot(t, count, color=ACCENT, lw=2.0)
    ax2.set_ylabel("累计产量 / 件", fontsize=9, color=ACCENT)
    ax2.tick_params(labelsize=8, colors=ACCENT)
    ax.set_xlabel("时间 / s", fontsize=9, color=MUTED)
    ax.set_yticks([])
    ax.set_ylim(0, 1)
    ax.tick_params(axis="x", labelsize=8, colors=MUTED)
    ax.set_title("10 分钟连续运行：停机事件与累计产量", fontsize=14, color=INK, pad=10)
    from matplotlib.patches import Patch
    handles = [Patch(color="#dff0e6", label="运行"),
               Patch(color="#f6d58a", label="换箱（计划停机，12 s/次）"),
               Patch(color="#ef9a9a", label="故障（非计划停机）")]
    ax.legend(handles=handles, loc="upper left", fontsize=8.2, frameon=False, ncol=3)
    fig.tight_layout()
    fig.savefig(OUT / "timeline.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def cycle_hist():
    rows = list(csv.DictReader((ROOT / "out/scenarios/baseline/cycles.csv").open(encoding="utf-8")))
    d = [float(r["duration_s"]) for r in rows]
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=150)
    ax.hist(d, bins=[3.5, 3.6, 3.7, 3.8, 3.9, 4.0], color="#9fc5e8", edgecolor="white")
    ax.set_xlabel("单次取放周期 / s", fontsize=9, color=MUTED)
    ax.set_ylabel("次数", fontsize=9, color=MUTED)
    ax.set_title(f"节拍分布（n={len(d)}，P50={sorted(d)[len(d)//2]:.2f} s，P95={sorted(d)[int(len(d)*0.95)]:.2f} s）",
                 fontsize=11.5, color=INK)
    ax.grid(axis="y", alpha=0.25)
    ax.tick_params(labelsize=8, colors=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "cycle_hist.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def scenarios():
    data = json.loads((ROOT / "out/scenarios/summary.json").read_text(encoding="utf-8"))
    names = [d["scenario"] for d in data]
    uph = [d["oee"]["uph"] for d in data]
    oee = [d["oee"]["oee"] * 100 for d in data]
    fig, ax = plt.subplots(figsize=(9.2, 4.4), dpi=150)
    bars = ax.barh(names, uph, color="#9fc5e8", height=0.55)
    for b, o, u in zip(bars, oee, uph):
        ax.text(u + 8, b.get_y() + b.get_height() / 2, f"{u:.0f} UPH · OEE {o:.1f}%",
                va="center", fontsize=8.5, color=INK)
    ax.set_xlabel("产出节拍 / UPH", fontsize=9, color=MUTED)
    ax.set_xlim(0, 1150)
    ax.set_title("场景对比：产能与 OEE", fontsize=13, color=INK)
    ax.grid(axis="x", alpha=0.2)
    ax.tick_params(labelsize=8.5, colors=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "scenarios.png", bbox_inches="tight", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    ladder()
    sequence()
    timeline()
    cycle_hist()
    scenarios()
    print("figures ->", OUT)
