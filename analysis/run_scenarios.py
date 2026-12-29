"""批量运行验收场景，输出 JSON / CSV 与汇总表。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cell.simulate import SimConfig, Simulation

SCENARIOS = {
    "baseline": dict(duration=600, seed=7, fault_rate=0.004, defect_rate=0.018),
    "starved": dict(duration=600, seed=7, fault_rate=0.004, defect_rate=0.018,
                    supply_interval=(4.8, 5.8)),
    "chatter": dict(duration=600, seed=7, fault_rate=0.004, defect_rate=0.018,
                    chatter_per_s=0.2),
    "fault_storm": dict(duration=600, seed=17, fault_rate=0.03, defect_rate=0.018),
    "estop": dict(duration=300, seed=7, fault_rate=0.004, defect_rate=0.018,
                  estop_at=180.0, estop_hold=5.0),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="out/scenarios")
    parser.add_argument("--only", default=None)
    args = parser.parse_args()

    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    summary = []

    for name, cfg in SCENARIOS.items():
        if args.only and name != args.only:
            continue
        sim = Simulation(SimConfig(record_timeline=(name == "baseline"), **cfg))
        result = sim.run()
        target = out_root / name
        sim.export(target, result)
        summary.append({"scenario": name, **result})
        o = result["oee"]
        c = result["counts"]
        print(
            f"{name:12s} placed={c['placed']:4d} good={c['good']:4d} scrap={c['scrap']:2d} "
            f"UPH={o['uph']:6.0f} OEE={o['oee']*100:5.1f}% "
            f"A={o['availability']*100:5.1f}% P={o['performance']*100:5.1f}% "
            f"Q={o['quality']*100:5.1f}% faults={c['faults']} bin_chg={c['bin_changes']}"
        )

    (out_root / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "| 场景 | 产出件数 | 良品 | 报废 | UPH | OEE | 可用率 | 性能 | 质量 | 故障次数 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in summary:
        c, o = item["counts"], item["oee"]
        lines.append(
            f"| {item['scenario']} | {c['placed']} | {c['good']} | {c['scrap']} | "
            f"{o['uph']:.0f} | {o['oee']*100:.1f}% | {o['availability']*100:.1f}% | "
            f"{o['performance']*100:.1f}% | {o['quality']*100:.1f}% | {c['faults']} |"
        )
    (out_root / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
