"""工业交付升级包：readiness / data intake / FAT-SAT / safety gap。

边界：这些模块把“设计期仿真”升级成“可接真数据、可执行验收、可暴露安全缺口”的
交付结构；它们不产生真实产线数据，也不替代现场调试、安全认证或客户验收。
"""
from .readiness import build_readiness, render_html as render_readiness_html, write_readiness
from .data_intake import validate_rows, write_intake
from .fat_sat import build_fat_plan, evaluate_fat, write_fat
from .safety_gap import build_safety_gap, write_safety_gap

__all__ = [
    "build_readiness", "render_readiness_html", "write_readiness",
    "validate_rows", "write_intake",
    "build_fat_plan", "evaluate_fat", "write_fat",
    "build_safety_gap", "write_safety_gap",
]
