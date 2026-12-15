"""测试与增量的唯一计数来源。

所有对外文档、PDF 生成器、交付审计都从这里取数，避免"README 说 283、实际 284"这类漂移。
改了测试数量，只改这一个文件，然后重跑 docs/build_*.py 与审计。
"""

CORE_TESTS = 284          # python -m pytest tests -q
DELIVERY_TESTS = 43        # python -m pytest tests_delivery -q
INCREMENTS = 51            # 增量编号数
INDUSTRIAL40_TESTS = 225   # 工业 4.0 用例数（含在 CORE_TESTS 内）