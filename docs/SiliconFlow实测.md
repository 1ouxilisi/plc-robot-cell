# SiliconFlow 实测记录

> **2026-12-10 口径修正**：本文第 3 节的 AOI 指标来自旧的 `炉前AOI_OK` / `炉前AOI_NG` 目录，这两个目录实际是同一批图（662 对逐张同哈希）。因此 66.7% / 58.3% / 70.8% 等 AOI 精度数字全部作废，只保留“双 provider 真实调用跑通”的记录。修正标签后的远程零样本结果见 `docs/AI运维层.md` 第 5 节与 `out/ai/aoi_eval.json`。

日期：2026-12-10  
环境：Windows / Python 3.13.16 / 项目本地副本  
端点：`https://api.siliconflow.cn/v1`  
鉴权：`SILICONFLOW_API_KEY` 环境变量（不记录 Key 内容）

## 1. 运行配置

- 文本诊断：`Qwen/Qwen3.5-27B`
- AOI：`Qwen/Qwen3-VL-32B-Instruct`
- 关闭思考：`enable_thinking=false`
- 命令：

```bash
python -m ai.launch --provider siliconflow --scenario baseline --aoi 24 --refresh
```

## 2. Baseline

| 指标 | 结果 |
|---|---:|
| 产出 / 合格 / 返修 / 报废 | 143 / 140 / 3 / 2 |
| UPH | 858 |
| P50 节拍 | 3.55 s |
| OEE | 94.6% |
| 可用率 / 性能 / 质量 | 98.9% / 97.6% / 97.9% |
| 非计划停机 | 2 次，MTTR 3.02 s |
| 计划换箱 | 3 次 × 12 s |

## 3. 真实模型调用

诊断：`mode=siliconflow`，`Qwen/Qwen3.5-27B`，延迟 28.1 s，瓶颈 `robot_cycle`，与规则引擎一致（`guardrail=match`）。没有触发 `MODEL FALLBACK`。

AOI：24 张（OK/NG 各 12），0 个协议错误，0 次回退。

| 指标 | Qwen3-VL-32B | Qwen3.5-27B（对照） | ModelScope 链路 |
|---|---:|---:|---:|
| 准确率 | 66.7% | 58.3% | 70.8% |
| NG 召回 | 75.0% | 100% | 100% |
| NG 精确率 | 64.3% | 54.5% | 63.2% |
| F1（NG） | 69.2% | 70.6% | — |
| TP / TN / FP / FN | 9 / 7 / 5 / 3 | 12 / 2 / 10 / 0 | 12 / 5 / 7 / 0 |

32B 视觉模型单张平均 3.10 s，最长 13.73 s，24 张合计 74.41 s。

## 4. 结论

1. **技术链路跑通**：SiliconFlow 真实返回诊断与 24 张 AOI，看板显示 `SILICONFLOW LIVE`，无协议错误、无回退。
2. **AOI 精度不够**：32B 专用视觉模型 66.7%，低于魔搭的 70.8%；主要问题是 5 个 OK→NG 误报，NG 召回也从 100% 降到 75%。
3. **27B 通用模型不适合直接做 AOI**：58.3%，10 个 OK→NG 误报，说明“同一个多模态模型兼做诊断和 AOI”不成立，AOI 需要专用视觉模型。
4. **简历口径**：可以写“接入并真实跑通 ModelScope / SiliconFlow 双 provider，失败自动回退”；不要写“AOI 精度提升”或“已实现高精度 AOI”。如果岗位只看 AOI 效果，这次结果不应作为亮点。

## 5. 产物

- 看板：`out/ai/index.html`
- AOI 结果：`out/ai/aoi_eval.json`
- 27B 对照：`out/ai_qwen35_27b/aoi_eval.json`
- 运行状态：`out/ai/status.json`
- 运行日志：本地 Windows 副本 `siliconflow_run_vl32.log`（未入库）
