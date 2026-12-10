"""生成自包含的 AI 运维简报 HTML（图片内嵌 base64，可离线打开）。"""
from __future__ import annotations

import base64
import html
import json
from datetime import datetime
from pathlib import Path

from .aoi import collect, thumb
from .config import AOI_DIR, AOI_REPO, LIVE_MODES, OUT, base_url, provider_spec

CSS = """
:root{--bg:#0a1018;--panel:#111b26;--line:#223243;--txt:#dbe7f3;--dim:#8399ad;
--ok:#3ddc97;--warn:#ffb020;--bad:#ff5d5d;--accent:#37b6ff}
*{box-sizing:border-box}body{margin:0;background:linear-gradient(160deg,#081018,#0d1824 60%,#101a24);
color:var(--txt);font-family:"Noto Sans CJK SC","Microsoft YaHei",system-ui,sans-serif;line-height:1.55}
.wrap{max-width:1180px;margin:0 auto;padding:34px 30px 60px}
header{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid var(--line);padding-bottom:20px;gap:20px}
h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px}.sub{color:var(--dim);font-size:13px}
.badge{display:inline-block;padding:5px 11px;border-radius:99px;font-size:12px;font-weight:700;letter-spacing:.4px}
.live{background:rgba(61,220,151,.12);color:var(--ok);border:1px solid rgba(61,220,151,.35)}
.rule{background:rgba(255,176,32,.12);color:var(--warn);border:1px solid rgba(255,176,32,.35)}
.grid{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:24px 0}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 15px}
.kpi .v{font-size:24px;font-weight:800;letter-spacing:.5px}.kpi .k{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:1px}
.kpi .n{font-size:11px;color:var(--dim);margin-top:2px}
.good{color:var(--ok)}.warnc{color:var(--warn)}.badc{color:var(--bad)}
section{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px;margin:16px 0}
h2{font-size:15px;margin:0 0 14px;color:#a9c7e2;letter-spacing:1.2px;text-transform:uppercase}
.two{display:grid;grid-template-columns:1.35fr .8fr;gap:16px}
.summary{font-size:19px;font-weight:700;margin-bottom:10px}.root{color:#cfe2f3;margin-bottom:14px}
.ev{color:var(--dim);font-size:13px;margin:4px 0 0 0}.ev li{margin:4px 0}
.act{margin:8px 0;padding:8px 10px;background:#0e1924;border-radius:7px;font-size:13px}.act b{color:var(--accent);margin-right:6px}
.tag{font-size:11px;background:#1c2e40;color:#9fc3e2;padding:2px 7px;border-radius:5px;margin-left:8px}
.guard{display:inline-block;margin:2px 0 12px;padding:6px 10px;border-radius:7px;font-size:12px;font-weight:700}
.guard.ok{background:rgba(61,220,151,.1);color:var(--ok);border:1px solid rgba(61,220,151,.3)}
.guard.review{background:rgba(255,93,93,.1);color:var(--bad);border:1px solid rgba(255,93,93,.35)}
.guard.rule{background:rgba(131,153,173,.1);color:var(--dim);border:1px solid rgba(131,153,173,.25)}
.eval{font-size:12px;color:var(--dim);border-top:1px dashed var(--line);margin-top:12px;padding-top:9px}
.eval b{color:var(--txt)}
.alarm{padding:8px 10px;border-left:3px solid var(--warn);background:#17222e;margin:6px 0;font-size:13px;border-radius:0 6px 6px 0}
.alarm.high{border-color:var(--bad)}.alarm.info{border-color:var(--accent)}
.meta{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;color:var(--dim);background:#0c141d;border:1px dashed var(--line);padding:12px;border-radius:8px;word-break:break-all;white-space:pre-wrap}
.bar{height:7px;background:#1b2a39;border-radius:10px;overflow:hidden;margin-top:6px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2d8cf0,#3ddc97)}
.aoi{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-top:14px}
.card{background:#0d1721;border:1px solid var(--line);border-radius:9px;padding:7px;text-align:center}
.card img{width:100%;height:62px;object-fit:contain;background:#050a0f;border-radius:5px;image-rendering:auto}
.card .f{font-size:9px;color:var(--dim);margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card .p{font-size:11px;font-weight:700;margin-top:2px}
.metrics{display:flex;gap:22px;flex-wrap:wrap;margin:4px 0 10px}.metrics div{font-size:13px;color:var(--dim)}
.metrics b{font-size:20px;color:var(--txt);margin-right:5px}
.local-aoi img{width:100%;border:1px solid var(--line);border-radius:8px;background:#fff;margin-top:12px}
.local-aoi details{margin-top:12px;border-top:1px dashed var(--line);padding-top:10px}
.local-aoi summary{cursor:pointer;color:var(--dim);font-size:12px}
.atable{width:100%;border-collapse:collapse;font-size:11px;margin-top:10px}
.atable th,.atable td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
.atable th{color:var(--dim);font-weight:600}.atable td.num{font-family:ui-monospace,Menlo,Consolas,monospace}
footer{color:#5f7488;font-size:11px;margin-top:26px;line-height:1.8}
@media(max-width:900px){.grid{grid-template-columns:repeat(3,1fr)}.two{grid-template-columns:1fr}.aoi{grid-template-columns:repeat(4,1fr)}}
"""


def _cls(v: float, good: float, warn: float, reverse: bool = False) -> str:
    if reverse:
        return "good" if v <= good else ("warnc" if v <= warn else "badc")
    return "good" if v >= good else ("warnc" if v >= warn else "badc")


def _kpi(label: str, value: str, note: str, cls: str = "") -> str:
    return f'<div class="kpi"><div class="k">{label}</div><div class="v {cls}">{value}</div><div class="n">{note}</div></div>'


BOTTLENECK_LABELS = {
    "upstream": "上游来料", "robot_cycle": "机器人节拍", "robot_reliability": "机器人可靠性",
    "quality": "质量", "safety_stop": "安全停机", "balanced": "无单一瓶颈",
}


def _guardrail_html(diag: dict, snap: dict) -> str:
    truth = snap.get("bottleneck")
    model_b = diag.get("bottleneck")
    truth_label = BOTTLENECK_LABELS.get(truth, truth or "-")
    if diag.get("mode") not in LIVE_MODES:
        return (f'<div class="guard rule">规则模式 · 瓶颈：{html.escape(str(truth_label))}'
                f'（模型未给出可校验分类）</div>')
    model_label = BOTTLENECK_LABELS.get(model_b, model_b or "-")
    if model_b == truth:
        return (f'<div class="guard ok">模型瓶颈：{html.escape(str(model_label))} · '
                f'与规则引擎一致</div>')
    return (f'<div class="guard review">模型瓶颈：{html.escape(str(model_label))} / '
            f'规则：{html.escape(str(truth_label))} · 不一致，建议人工复核</div>')


def _diagnosis_html(diag: dict, snap: dict) -> str:
    actions = "".join(
        f'<div class="act"><b>P{a["priority"]}</b>{html.escape(a["action"])}<span class="tag">{html.escape(a["owner"])}</span></div>'
        for a in diag["actions"])
    evidence = "".join(f"<li>{html.escape(e)}</li>" for e in diag["evidence"])
    return f"""<div class="summary">{html.escape(diag['summary'])}</div>
{_guardrail_html(diag, snap)}
<div class="root"><b>根因判断：</b>{html.escape(diag['root_cause'])}</div>
<ul class="ev">{evidence}</ul>
<div>{actions}</div>"""


def _alarms_html(snap: dict) -> str:
    if not snap["alarms"]:
        return '<div class="alarm info">无告警，全部指标在阈值内。</div>'
    return "".join(
        f'<div class="alarm {a["level"]}"><b>{a["code"]}</b> · {html.escape(a["text"])}</div>'
        for a in snap["alarms"])


def _aoi_html(aoi: dict | None, provider: str = "modelscope") -> str:
    count = len(collect(AOI_DIR)) if (AOI_DIR / "炉前AOI_OK").exists() else 0
    spec = provider_spec(provider)
    if not aoi:
        return f"""<section><h2>AOI 视觉复核 · 数据集已就位，视觉评估未运行</h2>
<div class="metrics"><div><b>{count}</b>张炉前元件图</div><div><b>OK/NG</b>双类</div><div><b>Apache-2.0</b>许可</div></div>
<p class="ev">数据集：{html.escape(AOI_REPO)}。已下载到 <code>data/modelscope/aoi</code>；运行
<code>python -m ai.launch --scenario baseline --aoi 24</code> 且配置 <code>{html.escape(spec['key_env'])}</code> 后，调用 {html.escape(spec['vlm_model'])} 做零样本复核。</p></section>"""

    m = aoi["metrics"]
    cards = []
    for r in aoi["rows"]:
        ok = r["pred"] == r["label"]
        color = "good" if ok else "badc"
        try:
            src = thumb(r["path"])
        except OSError:
            src = ""
        cards.append(f'<div class="card"><img src="{src}" alt=""><div class="f">{html.escape(r["file"])}</div>'
                     f'<div class="p {color}">{r["pred"]} / 真值 {r["label"]}</div></div>')
    fb = ""
    if aoi.get("fallback_reason"):
        reason = str(aoi["fallback_reason"])
        if "HTTP 401" in reason:
            reason = "HTTP 401 · user token expired"
        elif len(reason) > 120:
            reason = reason[:120] + "…"
        fb = (f'<p class="ev">主模型 {html.escape(str(aoi.get("model_primary")))} 不可用：'
              f'{html.escape(reason)}；已自动回退到当前模型。</p>')
    return f"""<section><h2>AOI 视觉复核 · {html.escape(aoi['model'])}</h2>
<div class="metrics"><div><b>{m['accuracy']*100:.0f}%</b>准确率</div><div><b>{m['precision_ng']*100:.0f}%</b>NG 精确率</div>
<div><b>{m['recall_ng']*100:.0f}%</b>NG 召回率</div><div><b>{m['n']}</b>张抽样</div></div>
<div class="aoi">{''.join(cards)}</div>
{fb}
<p class="ev">{html.escape(aoi['note'])} 数据集 {count} 张，仓库 {html.escape(aoi['repo'])}。</p></section>"""


def _local_aoi_html() -> str:
    path = OUT / "aoi_train" / "metrics.json"
    cv_path = OUT / "aoi_cv" / "metrics.json"
    if not path.exists() and not cv_path.exists():
        return ""

    lm = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    cv = json.loads(cv_path.read_text(encoding="utf-8")) if cv_path.exists() else None
    thr_path = OUT / "aoi_cv" / "threshold_policy.json"
    thr = json.loads(thr_path.read_text(encoding="utf-8")) if thr_path.exists() else None
    qp_path = OUT / "aoi_cv" / "quality_policy.json"
    qp = json.loads(qp_path.read_text(encoding="utf-8")) if qp_path.exists() else None
    qa_path = OUT / "aoi_cv" / "quality_actions.json"
    qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.exists() else None
    dataset = cv["dataset"] if cv else lm["dataset"]

    def img_tag(png: Path, alt: str) -> str:
        if not png.exists():
            return ""
        data = base64.b64encode(png.read_bytes()).decode("ascii")
        return f'<img src="data:image/png;base64,{data}" alt="{alt}">'

    if cv:
        oof = cv["oof"]
        conf = oof["confusion"]
        cv_image = img_tag(OUT / "aoi_cv" / "cv_report.png", "AOI 5 折交叉验证报告")
        single_image = img_tag(OUT / "aoi_train" / "training_report.png",
                               "单次留出训练报告")
        threshold_html = ""
        if thr:
            cf = thr["cross_fitted"]
            thr_image = img_tag(OUT / "aoi_cv" / "threshold_report.png",
                                "AOI 阈值策略与可靠性")
            threshold_html = f"""<div class="metrics"><div><b>{thr['median_threshold']:.2f}</b>固定阈值候选</div>
<div><b>{cf['accuracy']*100:.1f}%</b>交叉拟合 Acc</div>
<div><b>{cf['recall_ng']*100:.1f}%</b>Recall(NG)</div>
<div><b>{cf['f1_ng']:.3f}</b>F1(NG)</div></div>
<p class="ev">阈值策略：逐折阈值 0.28–0.46 波动较大；交叉拟合固定阈值
{thr['median_threshold']:.2f} 的 OOF 为 Acc {cf['accuracy']*100:.1f}%、Recall {cf['recall_ng']*100:.1f}%、
F1 {cf['f1_ng']:.3f}（TP {cf['confusion']['tp']} / FN {cf['confusion']['fn']}）。
这是部署候选，不是独立测试精度；上产线仍需独立校准集。</p>
<details><summary>阈值扫描与可靠性（Brier {thr['calibration_raw']['brier']:.4f} · ECE {thr['calibration_raw']['ece_10bin']:.4f}）</summary>
{thr_image}
<p class="ev">可靠性按 10 个概率分箱统计；57 张 NG 下分箱波动大，ECE 只作参考，不声称已完成概率校准。</p></details>"""
        quality_html = ""
        if qp:
            qs = qp["selected"]
            qc = qs["confusion"]
            cfq = qp.get("cross_fitted") or {}
            in_sample_pct = abs(qp.get("savings_vs_fixed_0_29_pct", 0.0))
            cross_card = ""
            cross_text = ""
            if cfq:
                cross_card = (f'<div><b class="badc">{cfq["cost"]:.0f}</b>'
                              f'交叉拟合成本（+{abs(cfq["savings_vs_fixed_0_29_pct"]):.1f}%）</div>')
                cross_text = (f'逐折在其余折选阈值、留出折只评一次的交叉拟合成本 {cfq["cost"]:.0f}，'
                              f'比固定 0.29 的 {qp["baseline_fixed_0_29"]["cost"]:.0f} 高 '
                              f'{abs(cfq["savings_vs_fixed_0_29_pct"]):.1f}%'
                              f'（TP {cfq["confusion"]["tp"]} / TN {cfq["confusion"]["tn"]} / '
                              f'FP {cfq["confusion"]["fp"]} / FN {cfq["confusion"]["fn"]}），'
                              '不支持“普适降本”的说法；0.18 是召回优先工作点，不是成本最优证明。')
            quality_html = f"""<div class="metrics"><div><b>{qs['threshold']:.2f}</b>质量门阈值</div>
<div><b>{qs['recall_ng']*100:.1f}%</b>Recall(NG)</div>
<div><b>{qc['fn']}</b>漏放 / {qc['tp']} 拦截</div>
{cross_card}</div>
<p class="ev">质量门回放（策略视图）：626 条 OOF → PASS {qc['tn']} / REVIEW {qc['fp']} /
REJECT {qc['tp']} / ESCAPE {qc['fn']}；成本比 {qp['cost_ratio']:.0f}:1。全局扫描阈值 0.18 的
样本内成本 {qs['cost']:.0f} vs 固定 0.29 的 {qp['baseline_fixed_0_29']['cost']:.0f}（-{in_sample_pct:.1f}%），
但阈值是在同一份 OOF 上选的，偏乐观；{cross_text} 这是离线回放，
不与 600 s 原工单 143 件混算，也不代表已接入产线。</p>"""
        actions_html = ""
        if qa and qa.get("actions"):
            acts = qa["actions"]
            qs = qa["summary"]
            picked = []
            for decision in ("REVIEW", "REJECT", "ESCAPE"):
                picked.extend([a for a in acts if a["decision"] == decision][:3])
            rows = "".join(
                f'<tr><td>{html.escape(a["action_id"])}</td><td>{html.escape(a["decision"])}</td>'
                f'<td>{html.escape(a["image_id"])}</td><td class="num">{a["prob_ng"]:.3f}</td>'
                f'<td>{a["fold"]}</td><td>{html.escape(a["status"])}</td>'
                f'<td>{html.escape(a["mes_object"])}</td></tr>'
                for a in picked)
            actions_html = f"""<div class="metrics"><div><b>{qs['total']}</b>条 OPEN 动作</div>
<div><b>{qs['by_decision'].get('REVIEW', 0)}</b>复检</div>
<div><b>{qs['by_decision'].get('REJECT', 0)}</b>返修/报废待判</div>
<div><b>{qs['by_decision'].get('ESCAPE', 0)}</b>漏放</div></div>
<table class="atable"><thead><tr><th>动作</th><th>决策</th><th>图片</th><th>prob_ng</th><th>折</th><th>状态</th><th>MES 对象</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class="ev">按决策各显示前 3 条；完整 {qs['total']} 条见 <code>out/ai/aoi_cv/quality_actions.csv</code> 与
<code>/api/v1/aoi/actions</code>。动作是离线回放台账，不回写真实 MES。</p>"""
        single_html = ""
        if lm:
            st = lm["test"]
            ng_test = st["confusion"]["tp"] + st["confusion"]["fn"]
            single_html = f"""<details><summary>单次留出对照（仅作链路示例）</summary>
<p class="ev">{lm['train_config']['arch']} · 128×224 · {st['n']} 张测试（{ng_test} NG）·
阈值 {lm['threshold_tuned_on_val']:.2f}：准确率 {st['accuracy']*100:.1f}%、
F1(NG) {st['f1_ng']:.3f}、AUC {st['roc_auc']:.3f}。
测试集只有 {ng_test} 张 NG，单次结果波动大，主口径以 5 折 OOF 为准。</p>
{single_image}</details>"""
        return f"""<section class="local-aoi"><h2>本地 AOI 二分类 · CPU 训练 · 5 折交叉验证</h2>
<div class="metrics"><div><b>{oof['accuracy']*100:.1f}%</b>OOF 准确率</div>
<div><b>{oof['f1_ng']:.3f}</b>F1(NG)</div><div><b>{oof['roc_auc']:.3f}</b>OOF AUC</div>
<div><b>{conf['tp']} / {conf['fn']}</b>TP / FN</div><div><b>{dataset['total_unique']}</b>张唯一图</div></div>
<p class="ev">ResNet18 · 128×224 · 5 折分层 · 平衡采样 · 12 轮早停 · CPU
{cv['elapsed_s']:.0f} s。OOF：Precision(NG) {oof['precision_ng']*100:.1f}%、
Recall(NG) {oof['recall_ng']*100:.1f}%、Specificity {oof['specificity_ok']*100:.1f}%、
Balanced Acc {oof['balanced_accuracy']*100:.1f}%；混淆矩阵 TP {conf['tp']} / TN {conf['tn']} /
FP {conf['fp']} / FN {conf['fn']}。每折阈值只在验证折上选（0.28–0.46），测试折只评一次。
数据集去重后 {dataset['total_unique']} 张（{dataset['by_label'].get('OK', 0)} OK /
{dataset['by_label'].get('NG', 0)} NG），按真实 NG 哈希重建标签。结果只验证训练/ONNX 链路，
不代表产线精度。</p>
{cv_image}
{threshold_html}
{quality_html}
{actions_html}
{single_html}
<p class="ev">产物：<code>out/ai/aoi_cv/metrics.json</code>、<code>folds.csv</code>、
<code>oof_predictions.csv</code>、<code>cv_report.png</code>；单次训练与 ONNX 在
<code>out/ai/aoi_train/</code>；说明见 <code>docs/AOI-CPU训练.md</code>。</p></section>"""

    test = lm["test"]
    ng_test = test["confusion"]["tp"] + test["confusion"]["fn"]
    image = img_tag(OUT / "aoi_train" / "training_report.png", "本地 AOI 训练报告")
    return f"""<section class="local-aoi"><h2>本地 AOI 二分类 · CPU 训练</h2>
<div class="metrics"><div><b>{test['accuracy']*100:.1f}%</b>测试准确率</div>
<div><b>{test['f1_ng']:.2f}</b>F1(NG)</div><div><b>{test['roc_auc']:.3f}</b>AUC</div>
<div><b>{test['n']}</b>张测试（{ng_test} NG）</div></div>
<p class="ev">{lm['train_config']['arch']} · 128×224 · 平衡采样 · 12 轮早停。数据集去重后
{dataset['total_unique']} 张（{dataset['by_label'].get('OK', 0)} OK /
{dataset['by_label'].get('NG', 0)} NG），按真实 NG 哈希重建标签，测试集只在最后评估一次。
结果只验证训练/ONNX 链路，不代表产线精度。</p>
{image}
<p class="ev">产物：<code>out/ai/aoi_train/model.onnx</code>、<code>metrics.json</code>、
<code>training_report.png</code>；说明见 <code>docs/AOI-CPU训练.md</code>。</p></section>"""


def _eval_strip() -> str:
    path = OUT / "diagnosis_eval.json"
    if not path.exists():
        return ""
    ev = json.loads(path.read_text(encoding="utf-8"))
    return (f'<div class="eval">模型评测：<b>{ev["live_calls"]}/{len(ev["rows"])}</b> 真实调用 · '
            f'<b>{ev["agreement"]}/{ev["live_calls"]}</b> 瓶颈一致 · {ev["fallbacks"]} 次回退 · '
            f'平均 {ev["avg_latency_s"]} s · {ev["total_tokens"]:,} tokens</div>')


def render(scenario: str, snap: dict, diag: dict, aoi: dict | None = None) -> str:
    k = snap["kpi"]
    live = diag["mode"] in LIVE_MODES
    provider = diag.get("provider") or (diag["mode"] if live else "modelscope")
    if live:
        label = "SILICONFLOW" if provider == "siliconflow" else "MODELSCOPE"
        badge = f'<span class="badge live">{label} LIVE · {html.escape(str(diag.get("model")))}</span>'
    elif diag["mode"] == "rule_fallback":
        badge = '<span class="badge rule">MODEL FALLBACK · 调用失败，已回退规则</span>'
    elif diag.get("key_present"):
        badge = '<span class="badge rule">RULE MODE · 强制规则</span>'
    else:
        badge = '<span class="badge rule">RULE MODE · 未配置 API Key</span>' 
    endpoint = diag.get("endpoint") or f"{base_url(provider)}/chat/completions"
    meta = (f'endpoint={endpoint}\nprovider={provider}\nmodel={diag.get("model") or "-"}\n'
            f'mode={diag.get("mode")}\nbottleneck={diag.get("bottleneck") or "-"}\nlatency={diag.get("latency_s") or "-"} s\n'
            f'usage={json.dumps(diag.get("usage", {}), ensure_ascii=False)}')
    if diag.get("fallback_reason"):
        meta += f'\nfallback_reason={diag["fallback_reason"][:180]}'
    supply = snap.get("supply_interval_s") or [0, 0]
    a, p, q = k["availability_pct"], k["performance_pct"], k["quality_pct"]
    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 运维简报 · {html.escape(scenario)}</title><style>{CSS}</style></head><body><div class="wrap">
<header><div><h1>PLC × SCARA · AI 运维简报</h1>
<div class="sub">场景 <b>{html.escape(scenario)}</b> · 600 s 仿真班次 · 生成于 {datetime.now():%Y-%m-%d %H:%M:%S}</div></div>
<div style="text-align:right">{badge}<div class="sub" style="margin-top:8px">数据：仿真遥测 + 魔搭公开 AOI 数据集</div></div></header>

<div class="grid">
{_kpi("OEE", f"{k['oee_pct']}%", "可用×性能×质量", _cls(k['oee_pct'], 90, 80))}
{_kpi("UPH", f"{k['uph']}", "件/小时", "")}
{_kpi("可用率", f"{a}%", f"故障 {k['faults']} 次", _cls(a, 98, 95))}
{_kpi("性能", f"{p}%", f"节拍 {k['cycle_p50_s']} s", _cls(p, 95, 85))}
{_kpi("质量", f"{q}%", f"报废 {k['scrap']} 件", _cls(q, 97.5, 96))}
{_kpi("力矩占比", f"{k['torque_ratio_pct']}%", "限值 31.2 N·m", _cls(k['torque_ratio_pct'], 70, 85, reverse=True))}
</div>

<div class="two">
<section><h2>诊断与行动</h2>{_diagnosis_html(diag, snap)}
{_eval_strip()}
<div class="meta">source={html.escape(str(diag.get("source")))} · confidence={diag.get("confidence")}
{html.escape(meta)}</div></section>
<section><h2>告警与瓶颈</h2>{_alarms_html(snap)}
<div style="margin-top:18px"><div class="sub">可用率 {a}%</div><div class="bar"><i style="width:{a}%"></i></div>
<div class="sub" style="margin-top:8px">性能 {p}%</div><div class="bar"><i style="width:{p}%"></i></div>
<div class="sub" style="margin-top:8px">质量 {q}%</div><div class="bar"><i style="width:{q}%"></i></div>
<div class="sub" style="margin-top:14px">瓶颈：<b style="color:#dbe7f3">{html.escape(snap.get("bottleneck_label", "-"))}</b> · 上游来料 {supply[0]:.1f}–{supply[1]:.1f} s · 机器人节拍 {k['takt_s']} s</div></div>
</section></div>
{_aoi_html(aoi, provider)}
{_local_aoi_html()}

<footer>口径：个人自研纯软件仿真案例，非真实产线、非雇主项目。AI 诊断基于本仿真导出的遥测；AOI 为公开数据集远程零样本 + 本地 CPU 二分类链路验证，均不构成工业检测精度承诺。<br>
复现：<code>python -m ai.launch --scenario {html.escape(scenario)} --aoi</code> · 报告生成器 ai/report.py</footer>
</div></body></html>"""


def write(scenario: str, snap: dict, diag: dict, aoi: dict | None = None) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "index.html"
    path.write_text(render(scenario, snap, diag, aoi), encoding="utf-8")
    (OUT / f"diagnosis_{scenario}.json").write_text(
        json.dumps({"snapshot": snap, "diagnosis": diag}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return path
