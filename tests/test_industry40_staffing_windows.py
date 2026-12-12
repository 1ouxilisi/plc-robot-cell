import json

import pytest

from industry40.staffing import build_staffing, write_staffing
from industry40.staffing_windows import build_windows_doc, render_windows_html


def test_single_window_contract_is_unchanged():
    doc = build_staffing()
    assert doc["staffing"]["handover_count"] == 1
    assert doc["staffing"]["handovers"] == [{"at_min": 240.0, "duration_min": 10.0}]
    assert doc["comparison"]["single_handover_end"] == pytest.approx(389.7, abs=0.1)
    assert doc["comparison"]["dual_handover_end"] == pytest.approx(195.6, abs=0.1)


def test_three_windows_compound_on_both_resources():
    doc = build_staffing(handover_at=[120, 240, 360])
    c = doc["comparison"]
    assert doc["staffing"]["handover_count"] == 3
    assert c["single_no_end"] == pytest.approx(379.6, abs=0.1)
    assert c["single_handover_end"] == pytest.approx(409.7, abs=0.1)
    assert c["single_handover_late"] == "1 / 14.0"
    assert c["dual_handover_end"] == pytest.approx(205.6, abs=0.1)
    assert c["single_affected_orders"] == 3
    assert c["dual_affected_orders"] == 2


def test_two_windows_do_not_add_late_beyond_one():
    doc = build_staffing(handover_at=[120, 360])
    c = doc["comparison"]
    assert c["single_handover_end"] == pytest.approx(399.7, abs=0.1)
    assert c["single_handover_late"] == "1 / 4.0"
    assert c["dual_handover_end"] == pytest.approx(205.6, abs=0.1)


def test_multi_window_writer_marks_count(tmp_path):
    doc = build_staffing(handover_at=[120, 240, 360])
    paths = write_staffing(doc, tmp_path)
    loaded = json.loads((tmp_path / "staffing.json").read_text(encoding="utf-8"))
    assert loaded["staffing"]["handover_count"] == 3
    html = (tmp_path / "staffing.html").read_text(encoding="utf-8")
    assert "3×10 min" in html
    assert "120 / 240 / 360 min" in html
    assert paths["html"].endswith("staffing.html")
    card = build_windows_doc()
    assert len(card["rows"]) == 3
    assert card["rows"][-1]["single_end"] == pytest.approx(409.7, abs=0.1)
    assert "三窗 120 / 240 / 360" in render_windows_html(card)
