"""诊断 sprint：3–5 天、8k–15k 的成品交付包（结论页 + 数据报告 + 可复算脚本）。

边界：结论只基于客户提供的三数与数据；不替代现场核实与正式报价。
"""
from .engine import (CaseError, build_sprint, load_case, sensitivity, validate_case,
                     write_case_template, write_demo_csv)
from .pdf import build_pdfs
from .readme import render_readme, write_readme
from .recompute import render_recompute, write_recompute

__all__ = [
    "CaseError", "build_sprint", "load_case", "sensitivity", "validate_case",
    "write_case_template", "write_demo_csv", "build_pdfs", "render_readme",
    "write_readme", "render_recompute", "write_recompute",
]
