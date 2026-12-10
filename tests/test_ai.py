"""AI 层测试：不触网，用假 transport 验证协议、回退与报告。"""
from __future__ import annotations

import json

import pytest

import ai.diagnose as diag_mod
from ai.aoi import _metrics, balanced_sample
from ai.aoi_cv import assign_folds, bootstrap_ci
from ai.aoi_train import Sample
import http.client
import urllib.request

from ai.client import (InvalidJSON, MissingAPIKey, ModelScopeClient, ModelScopeError,
                       _default_transport, extract_json)
from ai.diagnose import diagnose, validate
from ai.report import render
from ai.rules import rule_diagnosis
from ai.telemetry import load_result, snapshot


def test_extract_json_accepts_fence_and_prose():
    assert extract_json('说明\n```json\n{"label":"NG","confidence":0.8}\n```')["label"] == "NG"
    with pytest.raises(InvalidJSON):
        extract_json("没有 JSON")


def test_chat_json_sends_bearer_and_model():
    seen = {}

    def transport(url, headers, payload):
        seen.update(url=url, headers=headers, payload=payload)
        return {"choices": [{"message": {"content": '{"ok":true}'}}],
                "usage": {"total_tokens": 12}}

    client = ModelScopeClient(key="ms-test", transport=transport)
    data, chat = client.chat_json([{"role": "user", "content": "hi"}], model="Qwen/test")
    assert data == {"ok": True}
    assert seen["headers"]["Authorization"] == "Bearer ms-test"
    assert seen["payload"]["model"] == "Qwen/test"
    assert chat.usage["total_tokens"] == 12


def test_transport_wraps_remote_disconnect(monkeypatch):
    def broken(*args, **kwargs):
        raise http.client.RemoteDisconnected("remote closed")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    with pytest.raises(ModelScopeError):
        _default_transport("https://example.invalid", {}, {})


def test_missing_key_is_explicit():
    client = ModelScopeClient(key="")
    with pytest.raises(MissingAPIKey):
        client.chat_json([{"role": "user", "content": "hi"}])


def test_diagnose_falls_back_when_model_fails(monkeypatch):
    monkeypatch.setattr(diag_mod, "api_key", lambda *a, **k: "ms-test")

    class Broken(ModelScopeClient):
        def chat_json(self, *a, **k):
            raise ModelScopeError("HTTP 401: unauthorized")

    snap = snapshot(load_result("baseline"), "baseline")
    out = diagnose(snap, client=Broken(key="ms-test"))
    assert out["mode"] == "rule_fallback"
    assert out["source"] == "rule"
    assert "401" in out["fallback_reason"]


def test_siliconflow_client_uses_its_endpoint_and_default_model():
    seen = {}

    def transport(url, headers, payload):
        seen.update(url=url, headers=headers, payload=payload)
        return {"choices": [{"message": {"content": '{"ok":true}'}}],
                "usage": {"total_tokens": 3}}

    client = ModelScopeClient(key="sk-test", provider="siliconflow", transport=transport)
    client.chat_json([{"role": "user", "content": "hi"}])
    assert seen["url"] == "https://api.siliconflow.cn/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer sk-test"
    assert seen["payload"]["model"] == "Qwen/Qwen3.5-27B"


def test_siliconflow_key_resolution_from_env(monkeypatch):
    from ai.config import api_key

    monkeypatch.setenv("SILICONFLOW_API_KEY", "sk-env-test")
    assert api_key("siliconflow") == "sk-env-test"


def test_validate_normalizes_actions():
    d = validate({"summary": "s", "root_cause": "r", "evidence": ["e"], "bottleneck": "robot_cycle",
                  "actions": ["先检查光电"], "severity": "low", "confidence": 1.7})
    assert d["actions"][0]["priority"] == 1
    assert d["confidence"] == 1.0


def test_validate_rejects_unknown_bottleneck():
    with pytest.raises(ValueError):
        validate({"summary": "s", "root_cause": "r", "evidence": ["e"], "bottleneck": "vibes",
                  "actions": ["a"], "severity": "low", "confidence": 0.5})


def test_guardrail_flags_model_rule_mismatch():
    payload = {"summary": "s", "root_cause": "r", "evidence": ["e"], "bottleneck": "upstream",
               "actions": ["a"], "severity": "low", "confidence": 0.9}

    def transport(url, headers, body):
        return {"choices": [{"message": {"content": json.dumps(payload)}}],
                "usage": {"total_tokens": 1}}

    snap = snapshot(load_result("baseline"), "baseline")
    out = diagnose(snap, client=ModelScopeClient(key="ms-test", transport=transport))
    assert out["mode"] == "modelscope"
    assert out["guardrail"] == "review"
    assert "建议人工复核" in out["guardrail_note"]


def test_rule_diagnosis_starved_and_baseline():
    starved = snapshot(load_result("starved"), "starved")
    out = rule_diagnosis(starved)
    assert "上游" in out["root_cause"] or "来料" in out["root_cause"]
    assert out["severity"] == "medium"
    base = rule_diagnosis(snapshot(load_result("baseline"), "baseline"))
    assert base["severity"] == "low"


def test_balanced_sample_and_metrics():
    items = [{"label": "OK", "path": f"ok{i}.jpg"} for i in range(5)]
    items += [{"label": "NG", "path": f"ng{i}.jpg"} for i in range(5)]
    s = balanced_sample(items, 4, seed=1)
    assert [x["label"] for x in s].count("OK") == 2
    m = _metrics([{"label": "OK", "pred": "OK"}, {"label": "NG", "pred": "OK"},
                  {"label": "NG", "pred": "NG"}, {"label": "OK", "pred": "NG"}])
    assert m["accuracy"] == 0.5 and m["confusion"] == {"tp": 1, "tn": 1, "fp": 1, "fn": 1}


def test_report_siliconflow_badge():
    snap = snapshot(load_result("baseline"), "baseline")
    out = rule_diagnosis(snap)
    out.update({"source": "siliconflow", "mode": "siliconflow", "provider": "siliconflow",
                "model": "Qwen/Qwen3.5-27B", "latency_s": 1.2, "guardrail": "match"})
    html = render("baseline", snap, out, None)
    assert "SILICONFLOW LIVE" in html


def test_report_has_diagnosis_and_aoi_gate():
    snap = snapshot(load_result("baseline"), "baseline")
    out = rule_diagnosis(snap)
    out.update({"source": "rule", "mode": "rule", "model": None, "latency_s": None})
    html = render("baseline", snap, out, None)
    assert "AI 运维简报" in html and "RULE MODE" in html
    assert "数据集已就位" in html and "视觉评估未运行" in html


def test_aoi_cv_folds_are_stratified_and_disjoint():
    samples = ([Sample(path=f"ok{i}.jpg", label="OK") for i in range(23)]
               + [Sample(path=f"ng{i}.jpg", label="NG") for i in range(9)])
    folds = assign_folds(samples, 5, seed=7)
    assert set(folds) == {s.path for s in samples}
    for label in ("OK", "NG"):
        counts = [sum(1 for s in samples if s.label == label and folds[s.path] == k)
                  for k in range(5)]
        assert max(counts) - min(counts) <= 1
    for k in range(5):
        test = {s.path for s in samples if folds[s.path] == k}
        val = {s.path for s in samples if folds[s.path] == (k + 1) % 5}
        assert test.isdisjoint(val)


def test_aoi_cv_bootstrap_intervals_are_ordered():
    rows = [{"label": "NG", "pred": "NG"}, {"label": "NG", "pred": "OK"},
            {"label": "OK", "pred": "OK"}, {"label": "OK", "pred": "NG"},
            {"label": "OK", "pred": "OK"}, {"label": "NG", "pred": "NG"}]
    ci = bootstrap_ci(rows, n=80, seed=3)
    assert set(ci) == {"accuracy", "recall_ng", "precision_ng", "f1_ng"}
    for lo, hi in ci.values():
        assert 0.0 <= lo <= hi <= 1.0
