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
from .pdf import build_pdfs
from .readme import write_readme
from .recompute import write_recompute


def run(case_path: str, csv_path: str | None, out_dir: str,
        truth_path: str | None = None) -> dict:
    case = load_case(case_path)
    sprint = build_sprint(case, csv_path, out_dir, truth_path)
    paths = build_pdfs(sprint, out_dir)
    paths["trail_json"] = str(Path(out_dir) / sprint["deliverables"]["trail_json"])
    paths["recompute_py"] = write_recompute(
        case["client_code"], str(Path(out_dir) / sprint["deliverables"]["recompute_py"]))
    paths["readme_md"] = write_readme(sprint, out_dir)
    sprint["paths"] = paths
    (Path(out_dir) / "sprint.json").write_text(
        json.dumps(sprint, ensure_ascii=False, indent=2), encoding="utf-8")
    return sprint


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="诊断 sprint 交付包")
    ap.add_argument("--case", help="客户 case JSON")
    ap.add_argument("--csv", default=None, help="客户遥测 CSV")
    ap.add_argument("--truth", default=None, help="缺陷注入清单（演练用）")
    ap.add_argument("--out", default="out/sprint/DEMO-01")
    ap.add_argument("--init-demo", action="store_true", help="生成演示 case 与演示数据")
    ap.add_argument("--template", default=None, help="只生成 case 模板到指定路径")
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
    sprint = run(case_path, csv_path, str(out), args.truth)
    print(f"[sprint] {sprint['case']['client_code']} · {sprint['diagnosis']['headline']}")
    for k, v in sprint["paths"].items():
        print(f"  {k}={v}")


if __name__ == "__main__":
    main()
