"""打包作品集投递包：只放展示物，不带源码与仿真产物。

用法：python3 build_portfolio.py
输出：../PLC-SCARA-Portfolio-2026-12-12.zip
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORTFOLIO = ROOT / "portfolio"
NAME = "PLC-SCARA-Portfolio-2026-12-12"
ZIP_PATH = ROOT.parent / f"{NAME}.zip"

FILES = [
    "README.md",
    "docs/主线版.pdf",
    "docs/边界与验证.pdf",
    "docs/案例说明.pdf",
    "docs/换厂复算.pdf",
    "docs/交付自检.pdf",
    "docs/Executive-Brief-EN.pdf",
    "docs/上架包/一页案例-中文.pdf",
    "docs/上架包/One-Pager-EN.pdf",
    "out/industry40/mainline.html",
    "out/industry40/recompute.html",
    "out/industry40/audit.html",
    "out/industry40/api.html",
    "out/industry40/staffing_windows.html",
    "out/industry40/parameters.html",
    "out/industry40/parameters.csv",
    "out/industry40/parameters.json",
    "out/industry40/decision_map.html",
    "out/industry40/decision_map.csv",
    "out/industry40/decision_map.json",
    "out/industry40/diagnose_sample.json",
    "docs/openapi.json",
    "out/industry40/overview.html",
    "out/industry40/index.html",
    "out/industry40/diagnostic_entry.html",
    "out/industry40/cockpit_lab.html",
    "out/industry40/decision_cockpit.html",
    "out/fig/mainline_page.png",
    "out/fig/boundary_page.png",
    "out/fig/recompute_page.png",
    "out/fig/overview.png",
    "out/fig/diagnostic_entry.png",
    "out/fig/cockpit_lab.png",
    "out/fig/decision_cockpit_section.png",
    "out/fig/executive_brief_preview.png",
    "out/fig/api_page.png",
    "out/fig/staffing_windows.png",
    "out/fig/parameters.png",
    "out/fig/decision_map.png",
]

README_TEXT = """# PLC × SCARA 柔性分拣线 · 作品集

**一句话**：一条能跑通的柔性分拣线仿真——从 PLC 10 ms 扫描，到 OEE 验收，再到“先改哪件事”的经营决策。

## 200 字简介

个人自研的 PLC × SCARA 柔性分拣线仿真：软 PLC 10 ms 周期跑取放、挡停、料箱与安全互锁；SCARA 覆盖运动学、轨迹与动力学；600 秒 baseline 验收 OEE。往上做到实时数据、订单换型、故障恢复、质量门、PM 周期与经营决策——先压 12.6 分钟停机（1.8 个月回本），再谈 45 万第二台（49.7 个月），顺序错了 ROI 差 27 倍。共 51 个增量、283 项测试、12 页主线 + 2 页复算 + 54 页附录 + 1 页自检 + 6 页英文简报，数据由代码复现。不冒充现场验收：参数为公开假设或演示值，重点是“怎么算、怎么验证、怎么把假设说清楚”。

## 建议阅读顺序

| 顺序 | 文件 | 时间 | 看什么 |
| --- | --- | --- | --- |
| 0 | `docs/边界与验证.pdf` | 1 分钟 | 先看边界：证明什么、不证明什么、商业状态 |
| 1 | `docs/主线版.pdf` | 12 分钟 | 三个问题、三个动作：节拍、产能、质量；先读这一份 |
| 2 | `out/industry40/mainline.html` | 3 分钟 | 主线版网页：三幕卡片、30 天动作、诊断入口 |
| 3 | `docs/换厂复算.pdf` | 3 分钟 | 四个行业四个答案：结论会翻，规则不变 |
| 4 | `docs/交付自检.pdf` | 1 分钟 | 7 项机器检查：文件、页数、链接、计数 |
| 5 | `docs/Executive-Brief-EN.pdf` | 6 分钟 | 英文简报：one cell, three questions |
| 6 | `out/industry40/diagnostic_entry.html` | 30 秒 | 填需求/毛利/换型，得到先改哪件事、风险与 30 天动作 |
| 7 | `out/industry40/api.html` | 1 分钟 | 三个数变成一个 URL：GET /api/v1/diagnose 的请求、字段与四个预设 |
| 8 | `out/industry40/staffing_windows.html` | 2 分钟 | 交接 1/2/3 次：单资源 389.7→409.7 min，双资源 195.6→205.6 min |
| 9 | `out/industry40/parameters.html` | 3 分钟 | 20 个参数：哪些是演示值、哪些是标准、各自敏感边界 |
| 10 | `out/industry40/decision_map.html` | 3 分钟 | 需求×毛利 156 格：产能有余 / 压停机 / 第二台 / 先谈毛利 |
| 11 | `docs/案例说明.pdf` | 20 分钟 | 54 页证据附录：PLC → SCARA → OEE → 故障恢复 → 质量门 → 投资回收 |
| 12 | `out/industry40/index.html` | 5 分钟 | 数字孪生看板，全部区块可追溯 |

> 在整包解压后，HTML 里的相对链接可直接打开；单独把某个 HTML 拖进浏览器时，跨目录链接会失效，请从本说明进入。

## 包内文件

- `README.md`：技术版说明（运行方式、指标、边界）。
- `docs/边界与验证.pdf`：1 页边界卡，证明什么、不证明什么、INC 编号对照、商业状态。
- `docs/主线版.pdf`：12 页主线，三个问题、三个动作。
- `docs/案例说明.pdf`：54 页证据附录，含图表、参数、复现步骤。
- `docs/换厂复算.pdf`：2 页复算卡，四个行业预设与食品毛利/需求拐点。
- `docs/交付自检.pdf`：1 页交付自检，7 项机器检查。
- `docs/Executive-Brief-EN.pdf`：6 页英文 Executive Brief。
- `docs/上架包/一页案例-中文.pdf`、`One-Pager-EN.pdf`：中英文各一页。
- `out/industry40/mainline.html`：12 页主线网页。
- `out/industry40/recompute.html`：换厂复算一屏页。
- `out/industry40/audit.html`：交付自检一屏页。
- `out/industry40/overview.html`：3 分钟总览。
- `out/industry40/diagnostic_entry.html`：远程诊断入口，参数可进 URL、可打印。
- `out/industry40/api.html`：诊断 API 一屏卡；`diagnose_sample.json` 是示例响应，`docs/openapi.json` 是 OpenAPI 3.1 契约。
- `out/industry40/staffing_windows.html`：1/2/3 次交接窗的累积代价对比卡。
- `out/industry40/parameters.html`：20 个参数的来源、用途与敏感边界；`parameters.csv/json` 可核对。
- `out/industry40/decision_map.html`：需求×毛利 156 格的决策边界图；`decision_map.csv/json` 可核对。
- `out/industry40/cockpit_lab.html`：交互版总控台。
- `out/industry40/decision_cockpit.html`：固定版总控台。
- `out/industry40/index.html`：数字孪生看板。
- `out/fig/*.png`：总览、诊断、总控台、看板区块截图，含边界卡与英文简报六页预览。

## 边界（先说清楚）

这是设计期仿真，不是现场验收：没有真实 PLC、机器人或产线数据；需求、毛利、capex、持有成本率都是公开/标准假设或演示值。它证明的是“怎么算、怎么验证、怎么把假设说清楚”，不是“某家厂一定怎样”。

## 技术栈

Python（标准库为主）、pytest、asyncua、paho-mqtt、Playwright/Chromium、WeasyPrint；软 PLC、SCARA 运动学/轨迹/动力学、OEE/TEEP、工业 4.0 数据层（AAS/OPC UA/MQTT/historian）、只读 REST 网关。

## 源码

完整源码与 283 项测试在 Git 仓库；本包只放展示物，不含 50MB+ 的仿真产物与训练数据。
"""


def _check_links() -> None:
    links = {
        "out/industry40/mainline.html": [
            "diagnostic_entry.html", "recompute.html", "audit.html", "../../docs/主线版.pdf",
            "../../docs/换厂复算.pdf", "../../docs/交付自检.pdf",
            "../../docs/Executive-Brief-EN.pdf", "../../docs/案例说明.pdf",
            "../../docs/边界与验证.pdf"],
        "out/industry40/overview.html": [
            "mainline.html", "recompute.html", "audit.html", "diagnostic_entry.html", "cockpit_lab.html",
            "../../docs/换厂复算.pdf", "../../docs/交付自检.pdf",
            "../../docs/Executive-Brief-EN.pdf", "../../docs/案例说明.pdf",
            "../../docs/边界与验证.pdf"],
        "out/industry40/recompute.html": [
            "mainline.html", "diagnostic_entry.html", "../../docs/换厂复算.pdf"],
        "out/industry40/api.html": [
            "diagnostic_entry.html", "mainline.html", "../../docs/openapi.json"],
        "out/industry40/audit.html": [
            "mainline.html", "recompute.html", "../../docs/交付自检.pdf"],
        "out/industry40/index.html": [
            "overview.html", "mainline.html", "diagnostic_entry.html", "cockpit_lab.html"],
    }
    for rel, hrefs in links.items():
        base = PORTFOLIO / rel
        for href in hrefs:
            target = (base.parent / href).resolve()
            assert target.exists(), f"broken link: {rel} -> {href}"


def build() -> Path:
    if PORTFOLIO.exists():
        shutil.rmtree(PORTFOLIO)
    PORTFOLIO.mkdir(parents=True)
    for rel in FILES:
        src = ROOT / rel
        assert src.exists(), f"missing: {rel}"
        dst = PORTFOLIO / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    (PORTFOLIO / "提交说明.md").write_text(README_TEXT, encoding="utf-8")
    _check_links()
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(PORTFOLIO.rglob("*")):
            if p.is_file():
                z.write(p, f"{NAME}/{p.relative_to(PORTFOLIO)}")
    return ZIP_PATH


if __name__ == "__main__":
    path = build()
    size = path.stat().st_size / 1024 / 1024
    print(f"portfolio -> {path}  ({size:.1f} MB)")
    print(f"files={sum(1 for _ in PORTFOLIO.rglob('*') if _.is_file())}")
