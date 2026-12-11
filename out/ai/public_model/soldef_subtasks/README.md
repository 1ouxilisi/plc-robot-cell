# SolDef_AI 子任务拆分评估

SolDef_AI 的 671 个 ROI 不是单一焊点任务：

- `component_position`：顶视元件位置，233 张源图 / 238 个 ROI（122 OK / 116 NG），`no_good` 是元件偏移，不是焊点缺陷。
- `solder_joint`：45° 焊点质量，195 张源图 / 433 个 ROI（64 OK / 369 NG），标签 `good` / `exc_solder` / `poor_solder` / `spike`。

文件：

- `subtask_metrics.json`：按子任务拆分的零样本 / 适应指标
- `subtask_metrics.csv`：扁平表
- `subtask_roc.png`：两个子任务的 ROC + 分标签召回

关键数字：

| 子任务 | 模型 | n | AUC | F1(NG) | Specificity(OK) |
| --- | --- | ---: | ---: | ---: | ---: |
| 焊点质量 | SJD 零样本 @0.89 | 433 | 0.4998 | 0.9079 | 0.00% |
| 焊点质量 | 目标域适应 @0.5 | 433 | 0.8388 | 0.9035 | 64.06% |
| 元件位置 | SJD 零样本 @0.89 | 238 | 0.3051 | 0.5098 | 8.20% |
| 元件位置 | 目标域适应 @0.5 | 238 | 0.8218 | 0.6907 | 90.98% |

复现：

```bash
python -m ai.aoi_soldef_tasks \
  --dataset-root /path/to/SolDef_AI \
  --labels ../soldef_roi_eval/labels.csv \
  --zero ../soldef_roi_eval/field_eval.csv \
  --adapt ../soldef_adapt/oof.csv \
  --out .
```

边界：SolDef_AI 为 GPL-3.0，仅研究复现；`no_good` 不能算作焊点缺陷；不要把 671 混合指标当作纯焊点外部验证。
