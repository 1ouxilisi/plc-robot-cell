import json

import pytest

from industry40.decision_map import build_map, render_html, write_map


def test_map_shape_and_stats():
    doc = build_map()
    assert doc["schema"] == "plc-scara/decision-map/1.0"
    assert len(doc["demands"]) == 13
    assert len(doc["margins"]) == 12
    assert sum(doc["stats"].values()) == 156
    assert doc["stats"] == {"idle": 48, "plan": 24, "second": 72, "negotiate": 12}


def test_boundary_and_second_line():
    doc = build_map()
    assert doc["boundary"]["capacity_line_pcs"] == 4919
    assert doc["boundary"]["second_line_at_margin3_pcs"] == 5397
    assert doc["boundary"]["grid_first_second_at_margin3_pcs"] == 5400
    row = next(r for r in doc["cells"] if r[0]["demand"] == 5400)
    cell = next(c for c in row if c["margin"] == 3.0)
    assert cell["action"] == "second"
    assert cell["payback_months"] == pytest.approx(16.2, abs=0.1)


def test_low_margin_stays_negotiate_even_at_high_demand():
    doc = build_map()
    row = next(r for r in doc["cells"] if r[0]["demand"] == 6600)
    low = next(c for c in row if c["margin"] == 0.5)
    high = next(c for c in row if c["margin"] == 3.0)
    assert low["action"] == "negotiate"
    assert low["payback_months"] == pytest.approx(29.5, abs=0.1)
    assert high["action"] == "second"


def test_writer_and_html(tmp_path):
    doc = build_map()
    paths = write_map(doc, tmp_path)
    loaded = json.loads((tmp_path / "decision_map.json").read_text(encoding="utf-8"))
    assert loaded["stats"]["second"] == 72
    html = (tmp_path / "decision_map.html").read_text(encoding="utf-8")
    assert "需求 × 毛利" in html
    assert "先谈毛利" in html
    assert 'class="second"' in html
    assert paths["csv"].endswith("decision_map.csv")
