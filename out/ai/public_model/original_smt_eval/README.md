# 反向探针：公开模型 → 原炉前 626 张

- 模型：`../public_solder_joint.onnx`，version `318b4b534ecbbf0f`
- 策略：`../public_policy.json`，阈值 0.89
- 数据：原炉前唯一图清单 `out/ai/aoi_train/manifest.csv`，626 张（569 OK / 57 NG）
- 图片目录：`data/modelscope/aoi/炉前AOI_OK/炉前`
- 注意：目录里有 662 个文件（36 张重复图），`field_eval.csv` 会保留未打标签的重复图；`field_eval.json` 的指标只统计有标签的 626 张。

结果（阈值 0.89）：TP40 / TN200 / FP369 / FN17，Acc 38.34%、Recall(NG) 70.18%、Specificity(OK) 35.15%、F1(NG) 0.1717、AUC 0.6042。best-F1 阈值 0.95 时 F1 0.1806。

结论：公开模型反向跑原炉前数据同样失败，域差是双向的；这不是公开模型的目标域，不能拿它替代原炉前模型。
