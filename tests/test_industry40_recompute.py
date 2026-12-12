from industry40.recompute import build_recompute, render_html


def test_four_profiles_and_schema():
    doc = build_recompute()
    assert doc["schema"] == "plc-scara/recompute/1.0"
    assert [x["key"] for x in doc["profiles"]] == ["3c", "auto", "food", "pharma"]
    assert len(doc["profiles"]) == 4


def test_answers_flip_by_industry():
    rows = {x["key"]: x for x in build_recompute()["profiles"]}
    assert rows["3c"]["top_key"] == "plan_stop"
    assert rows["3c"]["top_payback_months"] == 1.8
    assert rows["auto"]["top_key"] == "second_machine"
    assert rows["auto"]["top_payback_months"] == 4.5
    assert rows["food"]["top_key"] == "second_machine"
    assert rows["food"]["second_payback_months"] == 20.5
    assert rows["pharma"]["top_key"] == "plan_stop"
    assert rows["pharma"]["second_payback_months"] == 12.4


def test_food_margin_and_demand_curves():
    doc = build_recompute()
    food = doc["food_margin_curve"]
    assert food[0]["second_payback_months"] > food[-1]["second_payback_months"]
    assert food[0]["margin"] == 1.73
    demand = doc["demand_curve_margin3"]
    assert [x["second_payback_months"] for x in demand] == [49.7, 24.0, 13.2, 6.9]


def test_html_cards_and_boundary():
    html = render_html(build_recompute())
    assert html.count('class="card"') == 4
    assert "四个行业四个答案" in html
    assert "设计期" not in html or "演示参数" in html
    assert "recompute" not in html.split("<body>")[0]
