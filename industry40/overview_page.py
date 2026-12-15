"""3 分钟总览页：把诊断入口、总控台、案例 PDF 串成一条阅读路径。

37 个增量之后，外部读者缺一个入口：先看什么、再看什么、每站花多久。
本模块生成一个 landing page，不改任何计算口径，只做导航与证据摘要。
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .order_run_parallel import DEFAULT_OUT
from .counts import CORE_TESTS

SCHEMA = "plc-scara/overview/1.0"
TESTS = CORE_TESTS
INDUSTRIAL40_TESTS = 225
PAGES = 54
SCENARIOS = 5
INCREMENTS = 51

STOPS = [
    {
        "no": "01", "time": "30 秒", "title": "远程诊断",
        "href": "diagnostic_entry.html",
        "desc": "填需求、毛利、换型，得到“先改哪件事、多久回本、30 天做什么”。四个行业预设只是起点，换成你自己的数。",
        "short": "填三个数出结论",
        "cta": "打开诊断入口",
    },
    {
        "no": "02", "time": "3 分钟", "title": "经营总控台",
        "href": "cockpit_lab.html",
        "desc": "8 个杠杆按回收期排序，拖三个滑块实时重排；三条去重规则写在同一页，避免把同一笔收益算两遍。",
        "short": "8 个杠杆排序",
        "cta": "打开交互总控台",
    },
    {
        "no": "03", "time": "20 分钟", "title": "完整案例",
        "href": "../../docs/案例说明.pdf",
        "desc": "从 PLC 10 ms 扫描、SCARA 轨迹、OEE 验收，到故障恢复、质量门、投资回收与在制暴露，54 页一条链。",
        "short": "54 页全链路",
        "cta": "打开案例 PDF",
    },
]

CAPABILITIES = [
    {"k": "实时数据平面", "v": "600 帧 / 6,600 条遥测", "d": "PLC 10 ms 到看板 5 s，滞后差 500 倍；实时是分层指标，不是一个大屏。"},
    {"k": "订单换型", "v": "4 单 / 5,100 件", "d": "OEE 92.2%、0 延期；换型 10 min 时最小批量 143 件。"},
    {"k": "故障恢复", "v": "共因 25 min", "d": "固定派工 245.6/延 15.6；预留 CELL-02 287.4/0；决定恢复的是故障范围。"},
    {"k": "质量门", "v": "626 条 OOF", "d": "343 REVIEW / 416 REJECT / 49 ESCAPE；AI 质量门不是无人门。"},
    {"k": "经营账", "v": "1.8 个月 vs 49.7 个月", "d": "先花 2 万压停机，再谈 45 万第二台；顺序错了，ROI 差 27 倍。"},
    {"k": "在制暴露", "v": "隔离半径 -1,874 件", "d": "WIP 2,530→656；释放策略的价值在质量围堵，不在利息。"},
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_overview() -> dict:
    return {
        "schema": SCHEMA,
        "generated_at": _now(),
        "positioning": (
            "3 分钟总览：三站阅读路径（诊断→总控台→案例）、六项能力证据、边界声明；"
            "不改计算口径，只做导航与摘要。"
        ),
        "stats": {"tests": TESTS, "industrial40_tests": INDUSTRIAL40_TESTS,
                  "pages": PAGES, "scenarios": SCENARIOS, "increments": INCREMENTS},
        "headline": {
            "title": "一条柔性分拣线，从 PLC 扫描到经营决策",
            "sub": (f"软 PLC + SCARA + 输送/挡停/料箱单元 + 数字孪生看板；"
                    f"12 页主线 + {PAGES} 页证据附录；{TESTS} 项测试、{SCENARIOS} 个验收场景，"
                    "全部数据由仓库代码复现。"),
            "claim": ("这条线只差 181 件/班，却每年少赚 13.6 万；先花 2 万压 12.6 min 停机，"
                      "1.8 个月回本。买第二台要 49.7 个月——先算账，再动设备。"),
        },
        "stops": STOPS,
        "capabilities": CAPABILITIES,
        "boundary": (
            "这是设计期仿真，不是现场验收：没有真实 PLC、机器人或产线数据；需求、毛利、capex、"
            "持有成本率都是公开/标准假设或演示值，敏感性与复现脚本都在仓库里。"
            "它证明的是“怎么算、怎么验证、怎么把假设说清楚”，不是“某家厂一定怎样”。"
        ),
        "files": [
            {"name": "README.md", "desc": "运行方式、指标与边界"},
            {"name": "docs/边界与验证.pdf", "desc": "1 页边界卡：证明什么、不证明什么"},
            {"name": "docs/主线版.pdf", "desc": "12 页主线：三个问题、三个动作"},
            {"name": "docs/换厂复算.pdf", "desc": "2 页复算卡：四个行业、同一套规则"},
            {"name": "docs/交付自检.pdf", "desc": "1 页交付自检：7 项机器检查"},
            {"name": "docs/Executive-Brief-EN.pdf", "desc": "6 页英文简报：one cell, three questions"},
            {"name": "docs/案例说明.pdf", "desc": f"{PAGES} 页证据附录"},
            {"name": "out/industry40/index.html", "desc": "数字孪生看板"},
            {"name": "out/industry40/diagnostic_entry.html", "desc": "30 秒诊断入口"},
            {"name": "out/industry40/api.html", "desc": "三数诊断 API：一个 URL 返回 JSON"},
            {"name": "out/industry40/staffing_windows.html", "desc": "交接 1/2/3 次的累积代价"},
            {"name": "out/industry40/parameters.html", "desc": "20 个参数的来源与敏感边界"},
            {"name": "out/industry40/decision_map.html", "desc": "需求×毛利 156 格决策边界"},
            {"name": "out/industry40/cockpit_lab.html", "desc": "交互版总控台"},
        ],
    }


TEMPLATE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PLC × SCARA 柔性分拣线 · 3 分钟总览</title>
<style>
*{box-sizing:border-box}
body{background:#08101d;color:#e6f0fb;font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;margin:0}
.wrap{max-width:1040px;margin:0 auto;padding:0 22px}
.hero{padding:64px 0 42px;background:radial-gradient(900px 420px at 18% -10%,#15365c 0%,transparent 62%),radial-gradient(700px 380px at 92% 8%,#123a2e 0%,transparent 58%)}
.eyebrow{color:#7fb2e6;font-size:12px;letter-spacing:.18em;text-transform:uppercase}
h1{font-size:40px;line-height:1.22;margin:10px 0 14px;letter-spacing:-.5px}
.lead{color:#a9bfd6;font-size:16px;max-width:760px}
.stats{display:flex;gap:34px;margin:28px 0 24px;flex-wrap:wrap}
.stat .n{font-size:30px;font-weight:800;color:#ffd166}.stat .l{color:#8ea5bf;font-size:12px}
.claim{border-left:4px solid #ffb020;background:#101d30;padding:16px 18px;border-radius:0 10px 10px 0;font-size:17px;max-width:860px}
.cta{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}
.btn{display:inline-block;background:#1d4ed8;color:#fff;text-decoration:none;border-radius:9px;padding:11px 16px;font-size:14px}
.btn.ghost{background:#101d30;border:1px solid #27476b;color:#cfe3fa}
section{padding:34px 0;border-top:1px solid #16263a}
h2{font-size:22px;margin:0 0 6px}
.sub{color:#8ea5bf;font-size:13px;margin-bottom:18px}
.stops{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.stop{background:#0e1b2c;border:1px solid #20344f;border-radius:12px;padding:18px 18px 16px;display:flex;flex-direction:column}
.stop .no{color:#5f8fbe;font-size:12px;letter-spacing:.2em}.stop .t{font-size:18px;font-weight:700;margin:6px 0 2px}
.stop .time{color:#ffd166;font-size:12px;margin-bottom:10px}
.stop p{color:#a9bfd6;font-size:13.5px;margin:0 0 14px;flex:1}
.stop a{color:#8fc4ff;text-decoration:none;font-size:13px}
.caps{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.cap{background:#0e1b2c;border:1px solid #20344f;border-radius:12px;padding:16px}
.cap .k{color:#8ea5bf;font-size:11px;letter-spacing:.12em}.cap .v{font-size:17px;font-weight:700;margin:5px 0 8px;color:#ffd166}
.cap p{color:#a9bfd6;font-size:13px;margin:0}
.boundary{background:#1a1420;border:1px solid #4a2a3a;border-left:4px solid #ff6b8a;border-radius:0 10px 10px 0;padding:16px 18px;color:#e8c4d0;font-size:13.5px}
.files{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:10px}
.file{background:#0e1b2c;border:1px solid #20344f;border-radius:8px;padding:10px 13px;font-size:13px}
.file b{color:#cfe3fa}.file span{color:#8ea5bf;display:block;font-size:12px}
footer{color:#6f88a3;font-size:12px;padding:26px 0 50px;border-top:1px solid #16263a}
@media(max-width:820px){.stops,.caps{grid-template-columns:1fr}h1{font-size:30px}.files{grid-template-columns:1fr}}
</style></head><body>
<div class="hero"><div class="wrap">
<div class="eyebrow">个人自研 · 工业 4.0 仿真案例</div>
<h1>__TITLE__</h1>
<div class="lead">__SUB__</div>
<div class="stats">
<div class="stat"><div class="n">__TESTS__</div><div class="l">项自动化测试</div></div>
<div class="stat"><div class="n">__SCENARIOS__</div><div class="l">个验收场景</div></div>
<div class="stat"><div class="n">12</div><div class="l">页主线版</div></div>
<div class="stat"><div class="n">__PAGES__</div><div class="l">页证据附录</div></div>
<div class="stat"><div class="n">__INCREMENTS__</div><div class="l">个可执行增量</div></div>
</div>
<div class="claim">__CLAIM__</div>
<div class="cta">
<a class="btn" href="mainline.html">先读 12 页主线</a>
<a class="btn ghost" href="recompute.html">看换厂复算</a>
<a class="btn ghost" href="audit.html">交付自检</a>
<a class="btn ghost" href="../../docs/Executive-Brief-EN.pdf">English brief</a>
<a class="btn ghost" href="diagnostic_entry.html">30 秒诊断</a>
<a class="btn ghost" href="api.html">三数 API</a>
<a class="btn ghost" href="cockpit_lab.html">拖参数看结论</a>
<a class="btn ghost" href="../../docs/案例说明.pdf">下载 54 页案例</a>
</div>
</div></div>

<section><div class="wrap">
<h2>三站阅读路径</h2><div class="sub">从 30 秒到 20 分钟，按你手上的时间选一站。</div>
<div class="stops">__STOPS__</div>
</div></section>

<section><div class="wrap">
<h2>六项能力证据</h2><div class="sub">每个数字都能在仓库里找到对应脚本与 JSON。</div>
<div class="caps">__CAPS__</div>
</div></section>

<section><div class="wrap">
<h2>边界先说清楚</h2><div class="sub">不冒充现场验收，不用演示值当承诺。</div>
<div class="boundary">__BOUNDARY__</div>
</div></section>

<section><div class="wrap">
<h2>文件入口</h2><div class="sub">整包解压后，相对链接可直接打开；在线预览请从交付清单进入对应文件。</div>
<div class="files">__FILES__</div>
</div></section>

<footer><div class="wrap">PLC × SCARA 柔性分拣单元 · 个人自研仿真案例 · 数据由仓库代码复现 · 生成于 __NOW__</div></footer>
</body></html>"""


def render_html(doc: dict) -> str:
    s = doc["stats"]
    stops = "".join(
        f'<div class="stop"><div class="no">{x["no"]}</div><div class="t">{html.escape(x["title"])}</div>'
        f'<div class="time">约 {x["time"]}</div><p>{html.escape(x["desc"])}</p>'
        f'<a href="{x["href"]}">{html.escape(x["cta"])} →</a></div>'
        for x in doc["stops"])
    caps = "".join(
        f'<div class="cap"><div class="k">{html.escape(x["k"])}</div>'
        f'<div class="v">{html.escape(x["v"])}</div><p>{html.escape(x["d"])}</p></div>'
        for x in doc["capabilities"])
    files = "".join(
        f'<div class="file"><b>{html.escape(x["name"])}</b><span>{html.escape(x["desc"])}</span></div>'
        for x in doc["files"])
    subs = {
        "__TITLE__": html.escape(doc["headline"]["title"]),
        "__SUB__": html.escape(doc["headline"]["sub"]),
        "__CLAIM__": html.escape(doc["headline"]["claim"]),
        "__TESTS__": str(s["tests"]),
        "__SCENARIOS__": str(s["scenarios"]),
        "__PAGES__": str(s["pages"]),
        "__INCREMENTS__": str(s["increments"]),
        "__STOPS__": stops,
        "__CAPS__": caps,
        "__BOUNDARY__": html.escape(doc["boundary"]),
        "__FILES__": files,
        "__NOW__": doc["generated_at"],
    }
    out = TEMPLATE
    for k, v in subs.items():
        out = out.replace(k, v)
    return out


def write_overview(doc: dict, out_dir: str | Path = DEFAULT_OUT,
                   stem: str = "overview") -> dict[str, str]:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{stem}.json"; html_path = out / f"{stem}.html"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(render_html(doc), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def main(argv: Iterable[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="3 分钟总览页")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(list(argv) if argv is not None else None)
    doc = build_overview()
    paths = write_overview(doc, Path(args.out) if args.out else DEFAULT_OUT)
    print(f"[overview] tests={doc['stats']['tests']}  pages={doc['stats']['pages']}  "
          f"stops={len(doc['stops'])}  caps={len(doc['capabilities'])}")
    for k, v in paths.items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
