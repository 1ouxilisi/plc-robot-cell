import json
from pathlib import Path

import pytest

from industry40.diagnostic_api import (DiagnosticParamError, build_diagnostic_response,
                                       build_openapi, render_api_html)


def test_default_diagnosis():
    r = build_diagnostic_response({})
    assert r["schema"] == "plc-scara/diagnose/1.0"
    assert r["gap_pcs"] == 181
    assert r["top_action"]["key"] == "plan_stop"
    assert r["top_action"]["payback_months"] == 1.8
    assert r["share_url"].startswith("diagnostic_entry.html?")


def test_food_preset_flips_to_second_machine():
    r = build_diagnostic_response({"demand": ["5500"], "margin": ["2"], "setup": ["8"]})
    assert r["gap_pcs"] == 560          # 换型 8 min → 产能 4,940 件/班
    assert r["top_action"]["key"] == "second_machine"
    assert r["top_action"]["payback_months"] == 21.3


def test_invalid_parameters():
    with pytest.raises(DiagnosticParamError) as e:
        build_diagnostic_response({"margin": ["0"]})
    assert e.value.field == "margin"
    with pytest.raises(DiagnosticParamError) as e2:
        build_diagnostic_response({"setup": ["abc"]})
    assert e2.value.field == "setup"


def test_openapi_and_html():
    api = build_openapi()
    assert api["openapi"] == "3.1.0"
    assert "/api/v1/diagnose" in api["paths"]
    sample = build_diagnostic_response({})
    html = render_api_html(sample, api)
    assert "GET, 只读" in html or "GET" in html
    assert "/api/v1/diagnose" in html
    assert "openapi.json" in html
