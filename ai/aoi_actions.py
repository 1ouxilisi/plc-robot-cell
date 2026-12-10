"""导出 AOI 质量门处置清单（离线 OOF 回放）。

输入：out/ai/aoi_cv/oof_predictions.csv + quality_policy.json
输出：out/ai/aoi_cv/quality_actions.json + quality_actions.csv

清单只包含 REVIEW / REJECT / ESCAPE；PASS 不生成动作。它是演示用处置台账，
不是真实 MES 的返修工单，也没有回写 PLC。
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from industry40.aoi_loop import build_aoi_gate

FIELDS = ["action_id", "replay_lot", "decision", "image_id", "source_path",
          "label", "prob_ng", "fold", "status", "priority", "mes_object"]


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 AOI 质量门处置清单")
    parser.add_argument("--out", default="out", help="out 目录（默认 out）")
    args = parser.parse_args()
    gate = build_aoi_gate(Path(args.out))
    if not gate.get("available"):
        print(json.dumps(gate, ensure_ascii=False, indent=2))
        return 1
    actions = gate.get("actions", [])
    summary = gate.get("action_summary", {})
    base = Path(args.out) / "ai" / "aoi_cv"
    base.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "plc-scara/aoi-actions/1.0",
        "scope": "626 条 OOF 预测的离线回放；动作台账，不是真实 MES 工单。",
        "replay_lot": "AOI-REPLAY-001",
        "summary": summary,
        "actions": actions,
    }
    (base / "quality_actions.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (base / "quality_actions.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(actions)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {base / 'quality_actions.json'}")
    print(f"wrote {base / 'quality_actions.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
