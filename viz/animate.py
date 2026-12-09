"""渲染单元俯视演示视频（MP4，20 fps）。"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

from cell import layout as L
from cell.simulate import SimConfig, Simulation

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

BG = "#0b0f14"
PANEL = "#121a24"
LINE = "#2a3644"
TEXT = "#e6edf5"
MUTED = "#8b9bb0"
CYAN = "#35c2e8"
GREEN = "#35d07f"
AMBER = "#f5b942"
RED = "#ef5b5b"
BLUE = "#4a9eff"


def capture(duration: float = 36.0, seed: int = 7):
    sim = Simulation(SimConfig(
        duration=duration, seed=seed, fault_rate=0.0, defect_rate=0.018,
        supply_interval=(2.6, 3.2), record_timeline=False,
    ))
    frames = []
    steps = int(duration / 0.01)
    for i in range(steps):
        sim.t = i * 0.01
        sim._tick()
        if i % 5 == 0:
            state = "故障" if sim.plc.get("%M0.3") else (
                "换箱" if sim.plc.get("%M1.1") else (
                    "取放中" if sim.plc.get("%M0.1") else (
                        "运行待料" if sim.plc.get("%M0.0") else "停止")))
            last = sim.robot.cycles[-1].duration if sim.robot.cycles else None
            frames.append({
                "t": sim.t,
                "belt": sim.plc.get("%Q0.0"),
                "stopper": sim.plc.get("%Q0.1"),
                "pe": sim.plc.get("%I0.4"),
                "state": state,
                "count": sim.plc.counter_value("C1"),
                "bin_a": sim.plc.counter_value("C2"),
                "bin_b": sim.plc.counter_value("C3"),
                "last_cycle": last,
                "q1": sim.robot.q1,
                "q2": sim.robot.q2,
                "x": sim.robot.x,
                "y": sim.robot.y,
                "z": sim.robot.z,
                "busy": sim.robot.busy,
                "parts": [(p.x, p.defect) for p in sim.cell.state.parts if p.state == "belt"],
                "carried": (sim.cell.state.carried.defect if sim.cell.state.carried else None),
            })
    return frames


def draw_static(ax):
    ax.set_xlim(-1545, 590)
    ax.set_ylim(-450, 520)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_facecolor(BG)
    ax.add_patch(FancyBboxPatch((-1500, -80), 2020, 160, boxstyle="round,pad=0,rounding_size=6",
                                fc="#141c26", ec=LINE, lw=1.4))
    for x in range(-1420, 420, 200):
        ax.annotate("", xy=(x + 55, 0), xytext=(x, 0),
                    arrowprops=dict(arrowstyle="-|>", color="#2f455c", lw=1.1))
    ax.plot([-1500, 520], [0, 0], ls=(0, (6, 8)), color="#22303f", lw=1)
    ax.text(-1490, 108, "输送带 300 mm/s", color=MUTED, fontsize=8.5)
    ax.add_patch(Circle((420, 0), 72, fill=False, ls="--", ec=CYAN, lw=1.1, alpha=0.7))
    ax.text(420, 112, "取料位 P1", color=CYAN, fontsize=9, ha="center")

    for (bx, by), label in [(L.BIN_A, "A 合格品"), (L.BIN_B, "B 返修品")]:
        ax.add_patch(Rectangle((bx - 65, by - 65), 130, 130, fc="#101821", ec="#3a4b60", lw=1.2))
        ax.text(bx, by + 78, label, color=MUTED, fontsize=8.5, ha="center")

    ax.add_patch(Circle((150, -320), 48, fc="#18222f", ec="#4a5d75", lw=1.5))
    ax.add_patch(Circle((150, -320), 10, fc="#4a5d75", ec="none"))
    ax.text(150, -390, "SCARA 基座", color=MUTED, fontsize=8, ha="center")

    ax.text(-1555, 490, "SCARA 四轴分拣单元 · 数字孪生", color=TEXT, fontsize=19, fontweight="bold")
    ax.text(-1555, 448, "软 PLC 10 ms 扫描 · 机器人取放 3.6 s · 单班 10 分钟验收 143 件",
            color=MUTED, fontsize=9.5)

    ax.text(-1540, -380, "输送 300 mm/s · 挡停节拍 250 ms · 换箱 36 件 / 12 s", color=MUTED, fontsize=9)
    ax.text(-1540, -420, "画面由本仓库代码实时驱动：PLC 扫描、机器人运动学与工件队列均为真实计算。",
            color="#5d6d80", fontsize=8.5)

    # 信号灯板
    ax.add_patch(FancyBboxPatch((220, 318), 390, 118, boxstyle="round,pad=0.02,rounding_size=8",
                                fc=PANEL, ec=LINE, lw=1))
    ax.text(235, 422, "I/O 信号", color=MUTED, fontsize=8.5)
    leds = [("KM1 皮带", 255, "belt"), ("YV1 挡停", 355, "stopper"),
            ("ROB 机器人", 455, "robot"), ("ERR 故障", 550, "fault")]
    for label, x, key in leds:
        ax.add_patch(Circle((x, 385), 10, fc=LINE, ec="none"))
        ax.text(x, 352, label, color=MUTED, fontsize=7.4, ha="center")


def draw_frame(ax, hud, f):
    ax.clear()
    draw_static(ax)

    # 传感器与挡停
    ax.plot([420, 420], [-88, 88], color=AMBER if f["pe"] else "#3a4b5e", lw=2)
    ax.add_patch(Rectangle((450, -86), 9, 172, fc=RED if f["stopper"] else "#3a4b5e", ec="none"))
    ax.text(455, -108, "挡停 YV1", color=MUTED, fontsize=7.6, ha="center")

    # 料箱液位
    for (bx, by), cnt in [(L.BIN_A, f["bin_a"]), (L.BIN_B, f["bin_b"])]:
        h = 130 * min(cnt, L.BIN_CAPACITY) / L.BIN_CAPACITY
        if h > 0:
            ax.add_patch(Rectangle((bx - 65, by - 65), 130, h, fc="#1f6f4a", ec="none", alpha=0.85))
        ax.add_patch(Rectangle((bx - 65, by - 65), 130, 130, fill=False, ec="#3a4b60", lw=1.2))
        ax.text(bx, by - 82, f"{cnt}/{L.BIN_CAPACITY}", color=TEXT, fontsize=8.5, ha="center")

    # 信号灯
    for (label, x, key), on in zip(
        [("KM1 皮带", 255, "belt"), ("YV1 挡停", 355, "stopper"),
         ("ROB 机器人", 455, "robot"), ("ERR 故障", 550, "fault")],
        [f["belt"], f["stopper"], f["busy"], f["state"] == "故障"],
    ):
        color = {"belt": GREEN, "stopper": RED, "robot": BLUE, "fault": RED}[key] if on else "#26313f"
        ax.add_patch(Circle((x, 385), 10, fc=color, ec="none"))

    # 工件
    for x, defect in f["parts"]:
        color = AMBER if defect else CYAN
        ax.add_patch(FancyBboxPatch((x - 30, -30), 60, 60, boxstyle="round,pad=0,rounding_size=6",
                                    fc=color, ec="none", alpha=0.95))

    # 机器人
    import math
    base = (150, -320)
    q1 = math.radians(f["q1"])
    elbow = (base[0] + 350 * math.cos(q1), base[1] + 350 * math.sin(q1))
    wrist = (f["x"], f["y"])
    ax.plot([base[0], elbow[0]], [base[1], elbow[1]], lw=15, color="#8194ab", solid_capstyle="round")
    ax.plot([elbow[0], wrist[0]], [elbow[1], wrist[1]], lw=11, color="#a9b8cb", solid_capstyle="round")
    ax.add_patch(Circle(elbow, 13, fc="#2b3a4d", ec="#93a6bd", lw=1.2, zorder=5))
    ax.add_patch(Circle(wrist, 9, fc="#2b3a4d", ec="#93a6bd", lw=1.2, zorder=6))
    ax.add_patch(Rectangle((wrist[0] - 16, wrist[1] - 16), 32, 32, fc="#c7d2e0", ec="none",
                           alpha=0.9, zorder=5))
    if f["carried"] is not None:
        color = AMBER if f["carried"] else CYAN
        ax.add_patch(FancyBboxPatch((wrist[0] - 30, wrist[1] - 30), 60, 60,
                                    boxstyle="round,pad=0,rounding_size=6", fc=color, ec="none", zorder=7))

    # 底部 KPI
    hud.clear()
    hud.set_xlim(0, 100)
    hud.set_ylim(0, 10)
    hud.axis("off")
    cards = [
        ("累计产量", f"{f['count']}", "件"),
        ("单件节拍", f"{f['last_cycle']:.2f}" if f["last_cycle"] else "—", "s"),
        ("系统状态", f["state"], ""),
        ("料箱", f"A {f['bin_a']} · B {f['bin_b']}", "/ 36"),
    ]
    for i, (label, value, unit) in enumerate(cards):
        x = 0.5 + i * 24.9
        hud.add_patch(FancyBboxPatch((x, 0.6), 23.6, 8.6, boxstyle="round,pad=0,rounding_size=0.6",
                                     fc=PANEL, ec=LINE, lw=1))
        hud.text(x + 1.2, 7.6, label, color=MUTED, fontsize=9)
        color = GREEN if (i == 2 and f["state"] == "运行待料") else (
            AMBER if (i == 2 and f["state"] in ("取放中", "换箱")) else (
                RED if (i == 2 and f["state"] == "故障") else TEXT))
        hud.text(x + 1.2, 2.6, value, color=color, fontsize=20 if i != 3 else 14, fontweight="bold")
        if unit:
            hud.text(x + 1.2 + (len(value) * 1.35 if i != 3 else 9), 3.0, unit, color=MUTED, fontsize=8)
    hud.text(99.2, 0.5, f"t = {f['t']:05.1f} s", color=MUTED, fontsize=8, ha="right")


def render(duration: float = 36.0, seed: int = 7, fps: int = 20):
    frames = capture(duration, seed)
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=BG)
    ax = fig.add_axes([0.015, 0.225, 0.97, 0.755])
    hud = fig.add_axes([0.015, 0.02, 0.97, 0.18])
    video = OUT / "demo.mp4"
    writer = FFMpegWriter(fps=fps, codec="libx264", bitrate=3200,
                          extra_args=["-pix_fmt", "yuv420p"])
    with writer.saving(fig, str(video), dpi=100):
        for i, f in enumerate(frames):
            draw_frame(ax, hud, f)
            writer.grab_frame(facecolor=BG)
            if i % 100 == 0:
                print(f"frame {i}/{len(frames)}")
    plt.close(fig)
    print("video ->", video)
    return video


if __name__ == "__main__":
    render()
