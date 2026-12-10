"""AOI 质量门回放：把 OOF 决策映射成 MES 可读的处置对象。

这是一个**离线回放**，不是把模型接进了真实产线：
- 输入是 626 条 OOF 预测（每张唯一图只出现一次）；
- 阈值来自 quality_policy.json 的质量成本策略；
- 输出 PASS / REVIEW / REJECT / ESCAPE 四类处置，供 MES/API 演示闭环；
- 不修改原仿真工单 WO-DEMO-001 的 143 件计数，避免把两套口径混在一起。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path


def find_aoi_base(out_dir: str | Path) -> Path | None:
    """兼容 out/ 与 out/industry40/ 两种调用方式。"""
    for candidate in (Path(out_dir) / "ai" / "aoi_cv",
                      Path(out_dir).parent / "ai" / "aoi_cv"):
        if (candidate / "metrics.json").exists():
            return candidate
    return None


DECISION_ORDER = {"REVIEW": 0, "REJECT": 1, "ESCAPE": 2}


def _load_actions(base: Path, threshold: float, confusion: dict) -> tuple[list[dict], dict]:
    """把 OOF 预测展开成可执行的 MES 处置清单；PASS 不入清单。"""
    csv_path = base / "oof_predictions.csv"
    if not csv_path.exists():
        return [], {"available": False, "reason": "oof_predictions_not_found",
                    "source": "ai/aoi_cv/oof_predictions.csv"}
    rows: list[dict] = []
    with csv_path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                prob = float(row.get("prob_ng", ""))
            except (TypeError, ValueError):
                continue
            label = (row.get("label") or "").upper()
            if prob >= threshold:
                decision = "REJECT" if label == "NG" else "REVIEW"
            elif label == "NG":
                decision = "ESCAPE"
            else:
                continue
            rows.append({
                "replay_lot": "AOI-REPLAY-001",
                "decision": decision,
                "image_id": Path(row.get("path", "")).stem,
                "source_path": row.get("path", ""),
                "label": label,
                "prob_ng": round(prob, 6),
                "fold": int(row.get("fold", 0) or 0),
                "status": "OPEN",
                "priority": "HIGH" if decision in {"REJECT", "ESCAPE"} else "NORMAL",
                "mes_object": {"REVIEW": "quality_review", "REJECT": "quality_action",
                               "ESCAPE": "quality_event"}[decision],
            })
    rows.sort(key=lambda x: (DECISION_ORDER.get(x["decision"], 9), x["source_path"]))
    for i, row in enumerate(rows, 1):
        row["action_id"] = f"AOI-ACT-{i:03d}"
    by_decision = {k: sum(1 for x in rows if x["decision"] == k)
                   for k in ("REVIEW", "REJECT", "ESCAPE")}
    expected = {"REVIEW": int(confusion.get("fp", 0)),
                "REJECT": int(confusion.get("tp", 0)),
                "ESCAPE": int(confusion.get("fn", 0))}
    summary = {
        "available": True,
        "total": len(rows),
        "by_decision": by_decision,
        "by_status": {"OPEN": len(rows)},
        "by_mes_object": {
            "quality_review": by_decision["REVIEW"],
            "quality_action": by_decision["REJECT"],
            "quality_event": by_decision["ESCAPE"],
        },
        "matches_gate": by_decision == expected,
        "source": "ai/aoi_cv/oof_predictions.csv",
    }
    return rows, summary


def build_aoi_gate(out_dir: str | Path) -> dict:
    base = find_aoi_base(out_dir)
    if base is None:
        return {"available": False, "reason": "aoi_metrics_not_found",
                "source": "ai/aoi_cv/quality_policy.json"}
    policy_path = base / "quality_policy.json"
    if not policy_path.exists():
        return {"available": False, "reason": "aoi_quality_policy_not_found",
                "source": "ai/aoi_cv/quality_policy.json"}
    try:
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"available": False, "reason": "aoi_quality_policy_unreadable",
                "detail": str(exc), "source": "ai/aoi_cv/quality_policy.json"}

    selected = policy.get("selected", {})
    c = selected.get("confusion", {})
    tp, tn, fp, fn = int(c.get("tp", 0)), int(c.get("tn", 0)), int(c.get("fp", 0)), int(c.get("fn", 0))
    n = tp + tn + fp + fn
    ng = tp + fn
    ok = tn + fp
    decisions = {"pass": tn, "review": fp, "reject": tp, "escape": fn}
    rates = {
        "escape_rate_pct": round(fn / ng * 100, 2) if ng else 0.0,
        "false_reject_rate_pct": round(fp / ok * 100, 2) if ok else 0.0,
        "review_load_pct": round(fp / n * 100, 2) if n else 0.0,
    }
    baseline = policy.get("baseline_fixed_0_29", {})
    actions, action_summary = _load_actions(
        base, float(selected.get("threshold", 0.5)), c)
    return {
        "schema": "plc-scara/aoi-gate/1.0",
        "available": True,
        "scope": "626 条 OOF 预测的离线回放；质量处置投影，不是产线实时检测。",
        "replay_lot": "AOI-REPLAY-001",
        "source": "ai/aoi_cv/quality_policy.json",
        "policy": {
            "threshold": selected.get("threshold"),
            "cost_ratio": policy.get("cost_ratio"),
            "recall_floor": policy.get("recall_floor"),
            "recall_ng": selected.get("recall_ng"),
            "precision_ng": selected.get("precision_ng"),
            "f1_ng": selected.get("f1_ng"),
        },
        "decisions": decisions,
        "quality_lot": {
            "lot_id": "AOI-REPLAY-001",
            "inspected_qty": n,
            "released_qty": tn,
            "review_qty": fp,
            "rework_or_scrap_qty": tp,
            "escape_qty": fn,
            "disposition": "CONDITIONAL_RELEASE",
            "note": "TP 进入返修/报废待判，FP 进入复检，FN 为漏放；不是原工单 WO-DEMO-001 的计数。",
        },
        "action_summary": action_summary,
        "actions": actions,
        "disposition_plan": [
            {"decision": "PASS", "target": "FG", "qty": tn,
             "action": "放行入库", "mes_object": "quality_lot"},
            {"decision": "REVIEW", "target": "REVIEW_QUEUE", "qty": fp,
             "action": "人工复检", "mes_object": "quality_review"},
            {"decision": "REJECT", "target": "REWORK_OR_SCRAP", "qty": tp,
             "action": "返修/报废待判", "mes_object": "quality_action"},
            {"decision": "ESCAPE", "target": "ESCAPE_LOG", "qty": fn,
             "action": "漏放记录并追溯", "mes_object": "quality_event"},
        ],
        "rates": rates,
        "confusion": c,
        "cost": {
            "relative": selected.get("cost"),
            "per_1000": selected.get("cost_per_1000"),
            "basis": "in_sample_global_threshold_scan",
            "baseline_0_29": baseline.get("cost"),
            "savings_vs_fixed_0_29_pct": policy.get("savings_vs_fixed_0_29_pct"),
            "cross_fitted": {
                "cost": (policy.get("cross_fitted") or {}).get("cost"),
                "per_1000": (policy.get("cross_fitted") or {}).get("cost_per_1000"),
                "confusion": (policy.get("cross_fitted") or {}).get("confusion"),
                "recall_ng": (policy.get("cross_fitted") or {}).get("recall_ng"),
                "precision_ng": (policy.get("cross_fitted") or {}).get("precision_ng"),
                "f1_ng": (policy.get("cross_fitted") or {}).get("f1_ng"),
                "thresholds": (policy.get("cross_fitted") or {}).get("thresholds"),
                "savings_vs_fixed_0_29_pct": (policy.get("cross_fitted") or {}).get("savings_vs_fixed_0_29_pct"),
            },
        },
        "boundaries": [
            "离线回放：不与 600 s 仿真工单 WO-DEMO-001 的 143 件混算。",
            "TP 的返修/报废比例未标定，只表示“被质量门拦下”。",
            "成本比 10:1 是演示假设，不是客户质量成本；上产线需用真实成本重算。",
            "selected 成本 102 是同一份 OOF 上全局选阈值的样本内结果，偏乐观；交叉拟合策略成本 142，比固定 0.29 高 16.4%，不支持普适降本声明。",
            "57 张 NG，阈值与成本结论不确定性较大。",
        ],
    }
