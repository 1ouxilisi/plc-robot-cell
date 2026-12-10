# 公开焊点专用模型（产物目录）

独立于原 SMT 炉前模型的公开数据模型。ImageNet ResNet18 冻结特征 + 线性头，输入 128×224，CPU。

- 数据：Solder Joint Dataset，3,389 张（2,735 OK / 654 NG）
- 协议：精确 SHA-256 + dHash 近重复簇分组，5 折 OOF；每折内再留 15% 组选阈值
- 主口径：交叉拟合 OOF，Acc 99.20%、Recall(NG) 98.32%、Specificity(OK) 99.41%、F1(NG) 0.9794、AUC 0.9998
- 尺寸匹配 999 张 OOF：Acc 98.30%、F1(NG) 0.9870、AUC 0.9993
- 反向探针：原炉前 626 张，阈值 0.89，F1 0.1717、AUC 0.6042（双向域差）
- 模型：`public_solder_joint.onnx`，version `318b4b534ecbbf0f`
- 策略：`public_policy.json`，阈值 0.89（折内验证中位数）
- 报告：`report/公开焊点专用模型.pdf`（7 页）、`report/公开焊点专用模型.html`
- 图表：`report.png`、`examples.png`
- 明细：`metrics.json`、`oof.csv`、`groups.csv`、`size_matched_oof_metrics.json`、`calibration.json`、`edge_self_test.json`
- 反向探针：`original_smt_eval/field_eval.*`；域差图：`domain_gap.png`

复现：

```bash
python -m ai.aoi_public_model \
  --images /path/to/solder-joint-dataset \
  --labels /path/to/labels.csv \
  --out out/ai/public_model
```

边界：这是公开数据同分布交叉验证，不是现场精度；数据是近距离焊点局部图，不是整板炉前图；仓库无显式 LICENSE，商用需作者确认。不要把这个模型和 `out/ai/aoi_train/model.onnx` 混用。
