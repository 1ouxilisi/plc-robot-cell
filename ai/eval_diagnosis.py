"""模型诊断评测：对比 Qwen 瓶颈判断与场景真值/规则引擎。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import LIVE_MODES, OUT

SCENARIOS = ["baseline", "starved", "chatter", "fault_storm", "estop"]


def load(scenario: str) -> dict:
    path = OUT / f"diagnosis_{scenario}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate() -> dict:
    rows = []
    for s in SCENARIOS:
        obj = load(s)
        snap, diag = obj["snapshot"], obj["diagnosis"]
        model_b = diag.get("bottleneck")
        truth_b = snap.get("bottleneck")
        usage = diag.get("usage") or {}
        rows.append({
            "scenario": s,
            "mode": diag.get("mode"),
            "model": diag.get("model"),
            "model_bottleneck": model_b,
            "rule_bottleneck": truth_b,
            "label": snap.get("bottleneck_label"),
            "match": (model_b == truth_b) if diag.get("mode") in LIVE_MODES else None,
            "latency_s": diag.get("latency_s"),
            "total_tokens": usage.get("total_tokens"),
            "fallback_reason": diag.get("fallback_reason"),
        })
    live = [r for r in rows if r["mode"] in LIVE_MODES]
    matched = [r for r in live if r["match"]]
    return {
        "rows": rows,
        "live_calls": len(live),
        "fallbacks": len(rows) - len(live),
        "agreement": len(matched),
        "agreement_rate": round(len(matched) / len(live), 3) if live else None,
        "total_tokens": sum(r["total_tokens"] or 0 for r in rows),
        "avg_latency_s": round(sum(r["latency_s"] or 0 for r in live) / len(live), 1) if live else None,
    }


def to_markdown(ev: dict) -> str:
    lines = [
        "# AI 诊断评测",
        "",
        f"- 真实模型调用：{ev['live_calls']}/{len(ev['rows'])} 个场景",
        f"- 规则回退：{ev['fallbacks']} 个",
        f"- 瓶颈判断一致：{ev['agreement']}/{ev['live_calls']}",
        f"- 平均延迟：{ev['avg_latency_s']} s",
        f"- 总 token：{ev['total_tokens']}",
        "",
        "| 场景 | 模式 | 模型瓶颈 | 规则瓶颈 | 一致 | 延迟(s) | tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in ev["rows"]:
        lines.append(
            f"| {r['scenario']} | {r['mode']} | {r['model_bottleneck'] or '-'} | "
            f"{r['rule_bottleneck']} | {'回退' if r['mode'] not in LIVE_MODES else ('是' if r['match'] else '否')} | "
            f"{r['latency_s'] if r['latency_s'] is not None else '-'} | {r['total_tokens'] or '-'} |"
        )
    lines += [
        "",
        "说明：一致率只统计真实模型返回的场景；回退场景由规则引擎兜底，不计入模型准确率。",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    ev = evaluate()
    print(to_markdown(ev))
    if args.write:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "diagnosis_eval.json").write_text(
            json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / "diagnosis_eval.md").write_text(to_markdown(ev), encoding="utf-8")
        print("->", OUT / "diagnosis_eval.json")


if __name__ == "__main__":
    main()
