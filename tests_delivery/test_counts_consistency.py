"""测试计数不再靠手写：这里把代码里的常量跟真实收集数对上。

有任何一处（README / PDF 生成器 / 审计）悄悄漂移，这条测试会先红。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from industry40.counts import CORE_TESTS, DELIVERY_TESTS  # noqa: E402


def _collect(path: str) -> int:
    out = subprocess.run([sys.executable, "-m", "pytest", path, "--collect-only", "-q"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    hits = re.findall(r"(\d+) tests? collected", out)
    assert hits, out[-800:]
    return int(hits[-1])


def test_counts_module_matches_reality():
    assert _collect("tests") == CORE_TESTS
    assert _collect("tests_delivery") == DELIVERY_TESTS


def test_live_docs_use_current_count():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"{CORE_TESTS} 项" in readme
    assert "283 项" not in readme
    portfolio = (ROOT / "build_portfolio.py").read_text(encoding="utf-8")
    assert "283 项测试" not in portfolio
    assert f"{CORE_TESTS} 项测试" in portfolio


def test_audit_uses_single_source():
    src = (ROOT / "industry40" / "delivery_audit.py").read_text(encoding="utf-8")
    assert "TESTS = CORE_TESTS" in src
    assert "TESTS = 2" not in src