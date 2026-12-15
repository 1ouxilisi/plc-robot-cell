from industry40.mainline import build_mainline, render_html


def test_three_acts_in_order():
    doc = build_mainline()
    assert doc["schema"] == "plc-scara/mainline/1.0"
    assert [a["question"] for a in doc["acts"]] == ["能不能做到？", "划不划算？", "稳不稳？"]
    assert [a["no"] for a in doc["acts"]] == ["01", "02", "03"]


def test_metrics_match_twin():
    doc = build_mainline()
    m = doc["metrics"]
    assert m["uph"] == 858
    assert m["oee"] == 94.6
    assert m["gap_pcs"] == 181
    assert m["placed"] == 5218
    assert doc["acts"][1]["claim"].find("49.7") > 0
    assert doc["acts"][2]["claim"].find("95.3") > 0


def test_html_has_three_acts_and_pdf_links():
    html = render_html(build_mainline())
    assert "一条柔性分拣线" in html
    assert "12 页主线版 PDF" in html
    assert "54 页证据附录" in html
    assert html.count('class="act"') == 3
    assert "mainline.html" not in html


def test_stats_and_thirty_days():
    doc = build_mainline()
    s = doc["stats"]
    from industry40.counts import CORE_TESTS, INCREMENTS
    assert s == {"increments": INCREMENTS, "tests": CORE_TESTS,
                 "mainline_pages": 12, "appendix_pages": 54}
    assert len(doc["thirty_days"]) == 4
    assert "设计期仿真" in doc["boundary"]
