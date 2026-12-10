"""一键启动：场景 → 遥测 → 魔搭诊断 → AOI 复核 → HTML 看板。"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from analysis.run_scenarios import SCENARIOS
from cell.simulate import SimConfig, Simulation

from .aoi import collect, evaluate
from .config import AOI_DIR, OUT, ROOT, base_url, has_key, provider_name, provider_spec
from .diagnose import diagnose
from .report import write
from .telemetry import load_result, snapshot


def ensure_result(scenario: str, refresh: bool = False) -> dict:
    path = ROOT / "out" / "scenarios" / scenario / "result.json"
    if refresh or not path.exists():
        if scenario not in SCENARIOS:
            raise SystemExit(f"未知场景 {scenario}，可选：{', '.join(SCENARIOS)}")
        print(f"[1/4] 运行场景 {scenario} ...")
        sim = Simulation(SimConfig(record_timeline=(scenario == "baseline"),
                                   **SCENARIOS[scenario]))
        result = sim.run()
        sim.export(ROOT / "out" / "scenarios" / scenario, result)
        return result
    print(f"[1/4] 复用 {path}")
    return load_result(scenario)


def load_saved(scenario: str) -> tuple[dict, dict | None]:
    dpath = OUT / f"diagnosis_{scenario}.json"
    if not dpath.exists():
        raise SystemExit(f"没有已保存的诊断：{dpath}，先跑一次不带 --reuse 的启动")
    diag = json.loads(dpath.read_text(encoding="utf-8"))["diagnosis"]
    apath = OUT / "aoi_eval.json"
    aoi = json.loads(apath.read_text(encoding="utf-8")) if apath.exists() else None
    return diag, aoi


def build(scenario: str, use_llm: bool = True, aoi_limit: int = 0,
          refresh: bool = False, reuse: bool = False, provider: str | None = None) -> dict:
    provider = provider_name(provider)
    spec = provider_spec(provider)
    result = ensure_result(scenario, refresh)
    snap = snapshot(result, scenario)
    if reuse:
        diag, aoi = load_saved(scenario)
        if diag.get("mode") in ("modelscope", "siliconflow") and diag["mode"] != provider:
            print(f"[2/4] 已保存诊断来自 {diag['mode']}，与当前 provider={provider} 不一致；"
                  "按 --reuse 仍复用保存结果，不重新调用模型")
            provider = diag["mode"]
            spec = provider_spec(provider)
        print(f"[2/4] 复用已有诊断：mode={diag['mode']} bottleneck={diag.get('bottleneck')}")
        print(f"[3/4] 复用 AOI：{aoi['metrics'] if aoi else '无'}")
    else:
        print(f"[2/4] AI 诊断（{'模型' if use_llm and has_key(provider) else '规则'}；{spec['label']}）...")
        diag = diagnose(snap, force_rules=not use_llm, provider=provider)
        print(f"      mode={diag['mode']} model={diag.get('model')} latency={diag.get('latency_s')}")
        aoi = None

    if not reuse and aoi_limit > 0:
        if not has_key(provider):
            print(f"[3/4] 跳过 AOI：缺少 {spec['key_env']}")
        else:
            print(f"[3/4] AOI 视觉复核 {aoi_limit} 张（{spec['vlm_model']}）...")
            try:
                aoi = evaluate(aoi_limit, provider=provider)
                print(f"      {json.dumps(aoi['metrics'], ensure_ascii=False)}")
            except Exception as exc:
                print(f"      AOI 失败：{exc}")
    elif not reuse:
        print("[3/4] 跳过 AOI（--aoi 开启）")

    path = write(scenario, snap, diag, aoi)
    status = {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "scenario": scenario,
        "mode": diag["mode"],
        "provider": provider,
        "model": diag.get("model"),
        "api_key_present": has_key(provider),
        "endpoint": f"{base_url(provider)}/chat/completions",
        "report": str(path),
        "aoi_evaluated": bool(aoi),
        "aoi_model": aoi.get("model") if aoi else None,
        "aoi_accuracy": aoi["metrics"]["accuracy"] if aoi else None,
        "aoi_fallback_reason": aoi.get("fallback_reason") if aoi else None,
        "aoi_dataset": str(AOI_DIR),
        "aoi_images": len(collect(AOI_DIR)),
    }
    local_metrics = OUT / "aoi_train" / "metrics.json"
    if local_metrics.exists():
        lm = json.loads(local_metrics.read_text(encoding="utf-8"))
        status["aoi_local_model"] = lm["train_config"]["arch"]
        status["aoi_local_device"] = lm["train_config"]["device"]
        status["aoi_local_test_accuracy"] = lm["test"]["accuracy"]
        status["aoi_local_test_f1_ng"] = lm["test"]["f1_ng"]
        status["aoi_local_test_auc"] = lm["test"]["roc_auc"]
    cv_metrics = OUT / "aoi_cv" / "metrics.json"
    if cv_metrics.exists():
        cv = json.loads(cv_metrics.read_text(encoding="utf-8"))
        status["aoi_cv_folds"] = cv["config"]["folds"]
        status["aoi_cv_model"] = cv["config"]["arch"]
        status["aoi_cv_device"] = cv["config"]["device"]
        status["aoi_cv_oof_accuracy"] = cv["oof"]["accuracy"]
        status["aoi_cv_oof_f1_ng"] = cv["oof"]["f1_ng"]
        status["aoi_cv_oof_recall_ng"] = cv["oof"]["recall_ng"]
        status["aoi_cv_oof_auc"] = cv["oof"]["roc_auc"]
        status["aoi_cv_elapsed_s"] = cv["elapsed_s"]
        status["aoi_primary_metric"] = "5-fold OOF"
    thr_metrics = OUT / "aoi_cv" / "threshold_policy.json"
    if thr_metrics.exists():
        thr = json.loads(thr_metrics.read_text(encoding="utf-8"))
        cf = thr["cross_fitted"]
        status["aoi_cv_fixed_threshold"] = thr["median_threshold"]
        status["aoi_cv_fixed_accuracy"] = cf["accuracy"]
        status["aoi_cv_fixed_recall_ng"] = cf["recall_ng"]
        status["aoi_cv_fixed_f1_ng"] = cf["f1_ng"]
        status["aoi_cv_brier"] = thr["calibration_raw"]["brier"]
        status["aoi_cv_ece_10bin"] = thr["calibration_raw"]["ece_10bin"]
    (OUT / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    print(f"[4/4] 看板 -> {path}")
    return status


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/healthz":
            body = (OUT / "status.json").read_bytes() if (OUT / "status.json").exists() else b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        print(f"      http {self.address_string()} {fmt % args}")


def serve(port: int, host: str = "127.0.0.1") -> None:
    handler = partial(Handler, directory=str(OUT))
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"[serve] http://{host}:{port}/  (Ctrl+C 停止)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main() -> None:
    ap = argparse.ArgumentParser(description="PLC × SCARA AI 运维层启动器")
    ap.add_argument("--scenario", default="baseline", choices=list(SCENARIOS))
    ap.add_argument("--no-llm", action="store_true", help="强制规则模式")
    ap.add_argument("--aoi", type=int, default=0, metavar="N", help="AOI 抽样张数")
    ap.add_argument("--refresh", action="store_true", help="重跑仿真")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--serve-only", action="store_true", help="只启动看板，不重新诊断")
    ap.add_argument("--reuse", action="store_true", help="复用已有诊断与 AOI，不调用模型")
    ap.add_argument("--port", type=int, default=int(os.environ.get("AI_PORT", 8765)))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--provider", choices=("modelscope", "siliconflow"), default=None)
    args = ap.parse_args()
    if args.serve_only:
        serve(args.port, args.host)
        return
    build(args.scenario, use_llm=not args.no_llm, aoi_limit=args.aoi,
          refresh=args.refresh, reuse=args.reuse, provider=args.provider)
    if args.serve:
        serve(args.port, args.host)


if __name__ == "__main__":
    main()
