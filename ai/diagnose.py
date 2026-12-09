"""故障诊断：优先调用魔搭 Qwen，失败则规则回退。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .client import MissingAPIKey, ModelScopeClient, ModelScopeError
from .config import OUT, TEXT_MODEL, api_key
from .rules import rule_diagnosis
from .telemetry import load_result, snapshot, to_prompt_json

SYSTEM = """你是工业自动化产线的值班工程师。只根据给定遥测数据判断根因，不虚构未提供的传感器或工单。
输出严格 JSON，字段：
summary(string), root_cause(string), evidence(string[] 每条引用一个指标),
actions(object[] 每项 {priority:int, action:string, owner:string}),
severity("low"|"medium"|"high"), confidence(0-1)。
要求：根因必须能解释 OEE 分解（可用率/性能/质量），行动按优先级排序。"""

CONTEXT = """单元背景：
- 输送带 300 mm/s，挡停销定位，光电 PE1 去抖 120 ms；A/B 箱各 36 件，满箱计划停机 12 s。
- 软 PLC 10 ms 扫描，启动脉冲 100 ms，Done 150 ms；机器人 Fault + PLC 8 s 超时双保护。
- SCARA L1=350/L2=250 mm，J1/J2 限速 360/540 °/s，关节力矩限值 31.2 N·m。
- 安全：急停/安全门双通道 Cat 3 PL d，响应链 120 ms。
- 指标口径：OEE = 可用率 × 性能 × 质量；计划换箱不计入可用率损失。"""


def validate(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("诊断结果不是对象")
    for key in ("summary", "root_cause", "evidence", "actions", "severity", "confidence"):
        if key not in d:
            raise ValueError(f"缺少字段 {key}")
    if d["severity"] not in ("low", "medium", "high"):
        raise ValueError("severity 非法")
    if not isinstance(d["evidence"], list) or not d["evidence"]:
        raise ValueError("evidence 为空")
    if not isinstance(d["actions"], list) or not d["actions"]:
        raise ValueError("actions 为空")
    cleaned = []
    for i, a in enumerate(d["actions"][:6], 1):
        if isinstance(a, str):
            cleaned.append({"priority": i, "action": a, "owner": "值班"})
        elif isinstance(a, dict) and a.get("action"):
            cleaned.append({"priority": int(a.get("priority", i)),
                            "action": str(a["action"]), "owner": str(a.get("owner", "值班"))})
    if not cleaned:
        raise ValueError("actions 无法解析")
    d["actions"] = cleaned
    d["confidence"] = max(0.0, min(1.0, float(d["confidence"])))
    d["evidence"] = [str(x) for x in d["evidence"][:6]]
    return d


def build_messages(snap: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"{CONTEXT}\n\n遥测快照：\n{to_prompt_json(snap)}"},
    ]


def diagnose(snap: dict, client: ModelScopeClient | None = None,
             force_rules: bool = False) -> dict:
    has_key = bool(client.key) if client is not None else bool(api_key())
    if force_rules or not has_key:
        result = rule_diagnosis(snap)
        result.update({"source": "rule", "mode": "rule", "model": None, "latency_s": None,
                       "key_present": has_key})
        return result

    client = client or ModelScopeClient()
    try:
        parsed, chat = client.chat_json(build_messages(snap))
        result = validate(parsed)
        result.update({"source": "modelscope", "mode": "modelscope", "model": chat.model,
                       "latency_s": round(chat.latency_s, 2), "usage": chat.usage,
                       "key_present": True})
        return result
    except (ModelScopeError, MissingAPIKey, ValueError) as exc:
        result = rule_diagnosis(snap)
        result.update({"source": "rule", "mode": "rule_fallback", "model": TEXT_MODEL,
                       "latency_s": None, "fallback_reason": str(exc)[:300],
                       "key_present": True})
        return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--force-rules", action="store_true")
    args = ap.parse_args()
    snap = snapshot(load_result(args.scenario), args.scenario)
    diag = diagnose(snap, force_rules=args.force_rules)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"diagnosis_{args.scenario}.json"
    path.write_text(json.dumps({"snapshot": snap, "diagnosis": diag}, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    print(f"[{diag['mode']}] {diag['summary']}")
    print("root_cause:", diag["root_cause"])
    for a in diag["actions"]:
        print(f"  P{a['priority']} {a['owner']}: {a['action']}")
    print("->", path)


if __name__ == "__main__":
    main()
