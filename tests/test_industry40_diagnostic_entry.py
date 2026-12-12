from industry40.diagnostic_entry import build_diagnostic_entry, diagnose, render_html


def test_default_diagnosis():
    d = diagnose()
    assert d["gap_pcs"] == 181
    assert "先压停机" in d["headline"]
    assert d["top_action"]["key"] == "plan_stop"
    assert d["share_query"] == "d=5100&m=3&s=10"
    assert any("仍差 1 件" in x["text"] for x in d["risks"])


def test_capacity_sufficient():
    d = diagnose(4900, 3, 10)
    assert d["gap_pcs"] == -19
    assert "产能够" in d["headline"]
    assert d["risks"][0]["level"] == "info"


def test_thin_margin_warning():
    d = diagnose(5100, 0.3, 10)
    assert "毛利太薄" in d["headline"]
    assert any(x["level"] == "high" and "0.44" in x["text"] for x in d["risks"])


def test_second_machine_case_and_html():
    d = diagnose(5500, 3, 10)
    assert d["top_action"]["key"] == "second_machine"
    assert d["top_action"]["payback_months"] == 13.2
    assert any("45 万" in x["text"] for x in d["risks"])
    doc = build_diagnostic_entry()
    assert len(doc["presets"]) == 4
    html = render_html(doc)
    assert "3C 装配" in html and "汽车零部件" in html
    assert 'id="headline"' in html and "?d=${d}&m=${m}&s=${s}" in html
