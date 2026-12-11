# SolDef_AI 目标域适应试点

这不是交付模型，只是回答“目标域有标注时，冻结浅层、微调最后一层能不能把零样本失效拉回来”。

- 初始化：`../public_solder_joint.pt`（SJD 公开模型，version `318b4b534ecbbf0f`）
- 数据：SolDef_AI 671 个 ROI（186 OK / 485 NG），按源图 `source` 分组 5 折
- 微调：`conv1`–`layer3` 冻结，只训练 `layer4` + 分类头；4 epoch；阈值固定 0.5
- OOF：Acc 78.24%、Precision(NG) 90.26%、Recall(NG) 78.35%、Specificity(OK) 77.96%、F1(NG) 0.8389、AUC 0.8645
- AUC 95% bootstrap CI：0.8347–0.8922
- 零样本对照：AUC 0.5263、Specificity 5.38%
- 分类型召回：spike 97.69%、exc_solder 78.57%、poor_solder 77.19%、no_good 56.90%
- 逐折 F1：0.7308–0.8913；折间阈值 0.5 不稳定

文件：

- `metrics.json`：主指标、逐折、分类型召回、bootstrap 区间
- `oof.csv`：每张 ROI 的 OOF 分数
- `fold_metrics.csv`：逐折指标
- `adapt_report.png`：分数分布 / ROC / 混淆矩阵 / 分类型召回

复现：

```bash
python -m ai.aoi_soldef_roi \
  --dataset-root /path/to/SolDef_AI \
  --out /tmp/public_eval/soldef_crops

python -m ai.aoi_soldef_adapt \
  --images /tmp/public_eval/soldef_crops/images \
  --labels ../soldef_roi_eval/labels.csv \
  --model ../public_solder_joint.pt \
  --out .
```

边界：SolDef_AI 为 GPL-3.0，仅研究复现；不导出 ONNX，不生成部署策略，不用于产线。SJD 基线仍按 `docs/模型卡-SJD公开焊点复现.md` 收口，这个试点不改变模型卡。
