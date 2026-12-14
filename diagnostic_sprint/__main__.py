"""诊断 sprint CLI：一条命令出五个交付文件。

用法：
    python -m diagnostic_sprint --init-demo out/sprint/DEMO-01
    python -m diagnostic_sprint --case case.json --csv telemetry.csv --out out/sprint/DEMO-01
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import build_sprint, load_case, write_case_template, write_demo_csv
from .plant_sim import build as build_sim
from .package import build_zip
from .pdf import build_pdfs
from .readme import write_readme
from .recompute import write_recompute


def run(case_path: str, csv_path: str | None, out_dir: str,
        truth_path: str | None = None, make_zip: bool = False) -> dict:
    case = load_case(case_path)
    sprint = build_sprint(case, csv_path, out_dir, truth_path)
    paths = build_pdfs(sprint, out_dir)
    paths["trail_json"] = str(Path(out_dir) / sprint["deliverables"]["trail_json"])
    paths["recompute_py"] = write_recompute(
        case["client_code"], str(Path(out_dir) / sprint["deliverables"]["recompute_py"]))
    paths["readme_md"] = write_readme(sprint, out_dir)
    if make_zip:
        paths["zip"] = build_zip(case["client_code"], paths, out_dir)
    sprint["paths"] = paths
    (Path(out_dir) / "sprint.json").write_text(
        json.dumps(sprint, ensure_ascii=False, indent=2), encoding="utf-8")
    return sprint


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="诊断 sprint 交付包")
    ap.add_argument("--case", help="客户 case JSON")
    ap.add_argument("--csv", default=None, help="客户遥测 CSV 或 XLSX（长表：ts/asset_id/signal/value/unit）")
    ap.add_argument("--truth", default=None, help="缺陷注入清单（演练用）")
    ap.add_argument("--out", default="out/sprint/DEMO-01")
    ap.add_argument("--init-demo", action="store_true", help="生成演示 case 与演示数据")
    ap.add_argument("--template", default=None, help="只生成 case 模板到指定路径")
    ap.add_argument("--simulate", action="store_true",
                    help="零数据：按 case 三数生成 7 天遥测并注入 9 类缺陷")
    ap.add_argument("--zip", action="store_true", help="把五个交付文件打成一个客户 zip")
    args = ap.parse_args(argv)

    if args.template:
        print(write_case_template(args.template))
        return

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    case_path = args.case
    csv_path = args.csv
    if args.init_demo or not case_path:
        case_path = write_case_template(out / "case.json")
        csv_path = write_demo_csv(out / "demo-telemetry.csv")
    truth_path = args.truth
    if args.simulate and case_path:
        case = load_case(case_path)
        sim_dir = out / "sim-data"
        sim = build_sim(sim_dir, days=7, interval_s=case["sample_interval_s"],
                        rate_pcs_per_s=case["demand_pcs_per_shift"] / 28800.0)
        csv_path = sim["files"]["raw"]
        truth_path = str(sim_dir / "sim-truth.json")
    sprint = run(case_path, csv_path, str(out), truth_path, make_zip=args.zip)
    print(f"[sprint] {sprint['case']['client_code']} · {sprint['diagnosis']['headline']}")
    for k, v in sprint["paths"].items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
