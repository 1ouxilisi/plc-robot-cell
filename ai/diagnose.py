"""故障诊断：优先调用魔搭 Qwen，失败则规则回退。"""
from __future__ import annotations

import argparse
import json

from .client import MissingAPIKey, ModelScopeClient, ModelScopeError
from .config import OUT, api_key, provider_name, provider_spec
from .rules import rule_diagnosis
from .telemetry import load_result, snapshot, to_prompt_json

BOTTLENECKS = {"upstream", "robot_cycle", "robot_reliability", "quality", "safety_stop", "balanced"}
BOTTLENECK_ALIASES = {
    "上游": "upstream", "来料": "upstream", "供料": "upstream",
    "机器人节拍": "robot_cycle", "节拍": "robot_cycle", "机器人": "robot_cycle",
    "机器人可靠性": "robot_reliability", "可靠性": "robot_reliability", "故障": "robot_reliability",
    "质量": "quality", "工艺": "quality", "不良": "quality",
    "安全停机": "safety_stop", "急停": "safety_stop", "安全": "safety_stop",
    "均衡": "balanced", "无": "balanced",
}

SYSTEM = """你是工业自动化产线的值班工程师。只根据给定的一次运行遥测判断，不虚构历史、配置基准、报警日志或现场数据。
输出严格 JSON，字段：
summary(string), root_cause(string), evidence(string[] 每条必须带字段名和值),
bottleneck("upstream"|"robot_cycle"|"robot_reliability"|"quality"|"safety_stop"|"balanced"),
actions(object[] 每项 {priority:int, action:string, owner:string}),
severity("low"|"medium"|"high"), confidence(0-1)。

bottleneck 定义：
- upstream：上游来料/供料不足，性能低但可用率高；
- robot_cycle：机器人在稳定运行下的节拍约束；
- robot_reliability：故障/停机拉低可用率；
- quality：返修/报废拉低质量；
- safety_stop：急停/安全回路动作导致的停机；
- balanced：没有单一主约束。

硬约束：
1. 输入只有单场景快照，没有历史趋势、没有“配置基准”、没有原始报警。禁止说“高于/低于基准”“近期趋势”“工艺波动”等无依据判断。
2. 先看 OEE 分解：可用率 = 故障/停机；性能 = 节拍/等料；质量 = 返修/报废。根因必须对应到其中一个可观测项。
3. 若 OEE≥90%、可用率≥98%、质量≥97%，结论应为“运行稳定”，主约束是机器人节拍，不得归因于工艺波动。
4. 行动必须能在本仿真中执行或明确标注“需现场数据”，不要泛泛而谈。"""

CONTEXT = """单元背景：
- 输送带 300 mm/s，挡停销定位，光电 PE1 去抖 120 ms；A/B 箱各 36 件，满箱计划停机 12 s。
- 软 PLC 10 ms 扫描，启动脉冲 100 ms，Done 150 ms；机器人 Fault + PLC 8 s 超时双保护。
- SCARA L1=350/L2=250 mm，J1/J2 限速 360/540 °/s，关节力矩限值 31.2 N·m。
- 安全：急停/安全门双通道 Cat 3 PL d，响应链 120 ms。
- 指标口径：OEE = 可用率 × 性能 × 质量；计划换箱不计入可用率损失。"""


def validate(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("诊断结果不是对象")
    for key in ("summary", "root_cause", "evidence", "bottleneck", "actions", "severity", "confidence"):
        if key not in d:
            raise ValueError(f"缺少字段 {key}")
    raw_b = str(d["bottleneck"]).strip().lower()
    d["bottleneck"] = BOTTLENECK_ALIASES.get(raw_b, raw_b)
    if d["bottleneck"] not in BOTTLENECKS:
        raise ValueError(f"bottleneck 非法: {raw_b}")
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
             force_rules: bool = False, provider: str | None = None) -> dict:
    provider = client.provider if client is not None else provider_name(provider)
    has_key = bool(client.key) if client is not None else bool(api_key(provider))
    if force_rules or not has_key:
        result = rule_diagnosis(snap)
        result.update({"source": "rule", "mode": "rule", "provider": provider, "model": None,
                       "latency_s": None, "bottleneck": snap.get("bottleneck"),
                       "guardrail": "rule", "key_present": has_key})
        return result

    client = client or ModelScopeClient(provider=provider)
    try:
        parsed, chat = client.chat_json(build_messages(snap),
                                        extra={"enable_thinking": False})
        result = validate(parsed)
        result.update({"source": provider, "mode": provider, "provider": provider,
                       "model": chat.model, "endpoint": client.endpoint,
                       "latency_s": round(chat.latency_s, 2), "usage": chat.usage,
                       "key_present": True})
        result["guardrail"] = "match" if result["bottleneck"] == snap.get("bottleneck") else "review"
        if result["guardrail"] == "review":
            result["guardrail_note"] = (f"模型判断 {result['bottleneck']}，"
                                        f"规则判断 {snap.get('bottleneck')}，建议人工复核")
        return result
    except (ModelScopeError, MissingAPIKey, ValueError) as exc:
        result = rule_diagnosis(snap)
        result.update({"source": "rule", "mode": "rule_fallback", "provider": provider,
                       "model": provider_spec(provider)["text_model"], "latency_s": None,
                       "fallback_reason": str(exc)[:300],
                       "bottleneck": snap.get("bottleneck"), "guardrail": "rule_fallback",
                       "key_present": True})
        return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="baseline")
    ap.add_argument("--force-rules", action="store_true")
    ap.add_argument("--provider", choices=("modelscope", "siliconflow"), default=None)
    args = ap.parse_args()
    snap = snapshot(load_result(args.scenario), args.scenario)
    diag = diagnose(snap, force_rules=args.force_rules, provider=args.provider)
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
