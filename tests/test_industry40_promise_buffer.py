from industry40.promise_buffer import build_promise_buffer


def test_promise_buffer_shape_and_zero_buffer():
    doc = build_promise_buffer()
    assert doc["schema"] == "plc-scara/promise-buffer/1.0"
    assert len(doc["curve"]) == 9
    zero = doc["curve"][0]
    assert zero["edd_on_time_pct"] == 80.8
    assert zero["balanced_on_time_pct"] == 57.2
    assert doc["comparison"]["delta_zero_pct"] == 23.6


def test_90pct_service_needs_10_4_and_18_7_minutes():
    t = build_promise_buffer()["thresholds"]["target_90"]
    assert t["edd_buffer_min"] == 10.4
    assert t["balanced_buffer_min"] == 18.7
    assert t["saving_vs_balanced_min"] == 8.3


def test_95pct_service_needs_19_6_and_24_7_minutes():
    t = build_promise_buffer()["thresholds"]["target_95"]
    assert t["edd_buffer_min"] == 19.6
    assert t["balanced_buffer_min"] == 24.7
    assert t["saving_vs_balanced_min"] == 5.1


def test_buffer_curve_is_monotonic_and_edd_dominates():
    curve = build_promise_buffer()["curve"]
    edd = [x["edd_on_time_pct"] for x in curve]
    bal = [x["balanced_on_time_pct"] for x in curve]
    assert edd == sorted(edd)
    assert bal == sorted(bal)
    assert all(a >= b for a, b in zip(edd, bal))
    assert edd[0] == 80.8 and bal[0] == 57.2
