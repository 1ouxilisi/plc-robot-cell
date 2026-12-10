# SolDef_AI 外部验证（671 个元件 ROI）

这是公开焊点模型的**独立外部测试**，数据集从未参与训练、分组或选阈。

## 数据

- 数据集：SolDef_AI，MDPI JMMP 2024，DOI `10.3390/jmmp8030117`。
- 下载：`https://www.kaggle.com/datasets/mauriziocalabrese/soldef-ai-pcb-dataset-for-defect-detection`。
- 许可：**GPL-3.0**，仅用于研究复现；模型权重若对外分发，需单独评估许可影响。
- 原始图：428 张带 polygon 标注的 2560×1440 图，共 671 个元件 ROI。
- 折叠规则：`good` → OK（186 个）；`no_good` / `exc_solder` / `poor_solder` / `spike` → NG（485 个）。
- 裁切：polygon 外接框 + 18% 边距；脚本 `ai/aoi_soldef_roi.py`。
- 注意：这是 ROI 级标签，不是整板级标签，也不是产线节拍下的采集图。

## 复现

```bash
python -m ai.aoi_soldef_roi \
  --dataset-root /path/to/SolDef_AI \
  --out /tmp/public_eval/soldef_crops

python -m ai.aoi_field_eval \
  --images /tmp/public_eval/soldef_crops/images \
  --labels /tmp/public_eval/soldef_crops/labels.csv \
  --out out/ai/public_model/soldef_roi_eval \
  --dataset-name "SolDef_AI 671 component ROI (external)" \
  --model out/ai/public_model/public_solder_joint.onnx \
  --policy out/ai/public_model/public_policy.json
```

## 结果

阈值 0.89：

| 模型 | Acc | Precision(NG) | Recall(NG) | Specificity(OK) | F1(NG) | AUC | TP/TN/FP/FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 公开焊点模型 | 66.77% | 71.34% | 90.31% | 5.38% | 0.7971 | 0.5263 | 438/10/176/47 |
| 原炉前模型（对照，阈值 0.18） | 69.75% | 72.24% | 94.43% | 5.38% | 0.8186 | 0.6543 | 458/10/176/27 |

公开模型的 good 类 score 中位数是 **1.0**，186 个 OK 里 176 个被判 REJECT；AUC 0.5263 接近随机。F1 看起来不低，只是因为 NG 占 72.3%，模型几乎全判 NG。这个 F1 不能当准确率读。

## 结论

- 公开焊点模型只在 **Solder Joint Dataset 同数据集**内有效；换到 SolDef_AI 的另一套相机、光照、板子和标注体系后失效。
- 原炉前模型同样失效；两套模型都不是“通用 AOI”。
- 外部验证阴性，不支持“公开数据模型可跨产线复用”的说法。对外只能写“公开数据研究复现”。
- 下一步若要做可迁移模型，需要目标域图像做端到端微调或域适应，并补板级/批次级分组；仅换阈值不够。

## 文件

- `field_eval.csv` / `.json` / `.html` / `.png`：671 个 ROI 的逐图分数、混淆矩阵、报告。
- `labels.csv`：ROI 路径与 OK/NG、缺陷类型、源图、bbox。
- `meta.json`：数据来源、许可、计数、裁切规则。
- `examples.png`：8 个典型判对/判错样本。
