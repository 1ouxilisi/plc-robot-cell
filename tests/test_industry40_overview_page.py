from pathlib import Path

from industry40.decision_cockpit import build_decision_cockpit
from industry40.overview_page import (INCREMENTS, PAGES, SCENARIOS, TESTS,
                                      build_overview, render_html)


def test_stats_match_readme():
    readme = Path(__file__).resolve().parents[1] / "README.md"
    text = readme.read_text(encoding="utf-8")
    assert str(TESTS) in text
    assert f"{PAGES} 页" in text
    assert f"{SCENARIOS} 个验收场景" in text
    assert INCREMENTS == 46


def test_claim_matches_cockpit_numbers():
    doc = build_overview()
    dc = build_decision_cockpit()
    claim = doc["headline"]["claim"]
    assert "181" in claim and "13.6" in claim and "1.8" in claim and "49.7" in claim
    assert str(dc["constraint"]["gap_pcs"]) in claim
    assert f"{dc['top_action']['payback_months']}" in claim
    second = next(x for x in dc["levers"] if x["key"] == "second_machine")
    assert f"{second['payback_months']}" in claim


def test_three_stops_and_six_capabilities():
    doc = build_overview()
    assert [x["href"] for x in doc["stops"]] == [
        "diagnostic_entry.html", "cockpit_lab.html", "../../docs/案例说明.pdf"]
    assert len(doc["capabilities"]) == 6
    assert "设计期仿真" in doc["boundary"] and "不是现场验收" in doc["boundary"]


def test_html_renders_all_placeholders():
    doc = build_overview()
    html = render_html(doc)
    assert "__" not in html
    assert "三站阅读路径" in html and "六项能力证据" in html
    assert str(TESTS) in html and str(PAGES) in html
    assert html.count('class="cap"') == 6
