# SolDef_AI 目标域适应试点

这不是交付模型，只是回答“目标域有标注时，冻结浅层、微调最后一层能不能把零样本失效拉回来”。同时更正一个口径：SolDef 混合了元件位置和焊点质量两个任务，671 个 ROI 不能当成单一焊点外部集。

- 初始化：`../public_solder_joint.pt`（SJD 公开模型，version `318b4b534ecbbf0f`）
- 数据：SolDef_AI 671 个 ROI；元件位置 238（122 OK/116 NG），焊点质量 433（64 OK/369 NG）
- 分组：按源图 `source` 分组 5 折；先按总 ROI 轮转，再兼顾 NG 数
- 微调：`conv1`–`layer3` 冻结，只训练 `layer4` + 分类头；4 epoch；阈值固定 0.5
- 混合 OOF：Acc 80.77%、Precision(NG) 91.98%、Recall(NG) 80.41%、Specificity(OK) 81.72%、F1(NG) 0.8581、AUC 0.8650
- AUC 95% bootstrap CI：0.8332–0.8929
- 纯焊点 433 ROI 零样本：AUC 0.4998、Specificity 0%（外部验证阴性）
- 纯焊点 433 ROI 适应后：AUC 0.8388、F1 0.9035、Specificity 64.06%
- 元件位置 238 ROI 适应后：AUC 0.8218、F1 0.6907、Specificity 90.98%
- 分标签召回（混合模型）：no_good 57.76%、exc_solder 85.71%、poor_solder 71.93%、spike 96.92%
- **分辨率消融（两个子任务）**：焊点 128×224 AUC 0.8386/Spec 57.81% → **160×288 AUC 0.9052/Spec 73.44%**/F1 0.9263 → 192×336 AUC 0.8233/Spec 54.69%；元件位置 128×224 AUC 0.7937 → **160×288 AUC 0.8220/F1 0.7542** → 192×336 AUC 0.7625/F1 0.6337。焊点 128→160 的配对 bootstrap ΔAUC +0.070（95% CI 0.018–0.126）显著，160→192 回落也显著；元件位置 128→160 只有 +0.022（95% CI -0.033–0.077），不显著。详见 `resolution_stats.json`。
- **校准（160×288）**：焊点 Brier 0.1121、ECE 0.1148（128×224 为 0.0985/0.0985）；元件位置 0.2293/0.2333（128×224 为 0.2504/0.2509）。焊点 72.5% 的分数恰为 0 或 1，只能当排序分数，不能当概率。详见 `calibration_by_size.json`。
- **嵌套温度校准（负结果）**：10%/20% 训练源图做校准集，ECE 降到 0.0963/0.1037，但 AUC 掉到 0.8617/0.8455、Specificity 50.00%/48.44%，低于 160×288 基线；温度全部顶到搜索上界 5.0。数据成本大于校准收益，不纳入试点模型。详见 `calibration_nested.json`。
- **板级聚合**：焊点 195 张源图全部至少含一个 NG ROI，没有纯 OK 板，板级特异度不可估；160×288 板级召回 97.95%（191/195）。元件位置 233 块板（116 NG/117 OK），160 板级 AUC 0.8073、F1 0.7542，但中位 1 ROI/板，板级≈ROI 级。详见 `board_level_metrics.json`。

文件：

- `metrics.json`：混合任务主指标、逐折、分标签召回、bootstrap 区间
- `oof.csv`：每张 ROI 的 OOF 分数
- `fold_metrics.csv`：逐折指标
- `adapt_report.png`：混合任务的分数分布 / ROC / 混淆矩阵 / 分类型召回
- `error_grid.png`：20 个漏检/误报样本拼图（含 `no_good`、`exc_solder`、FP OK）
- `resolution_stats.json`：两任务分辨率消融的配对 bootstrap ΔAUC 与 McNemar 检验
- `calibration_by_size.json`：六组模型的 Brier、ECE 与分箱校准表
- `calibration_nested.json`：嵌套温度缩放（10%/20%）的负结果
- `board_level_metrics.json`：按 source 整图聚合的板级指标
- `../soldef_subtasks/`：按元件位置/焊点质量拆分的指标与 ROC 图
- 逐任务专用头：`../soldef_adapt_component/`、`../soldef_adapt_solder/`
- 分辨率消融：`../soldef_adapt_solder_160/`、`../soldef_adapt_solder_192/`、`../soldef_adapt_component_160/`、`../soldef_adapt_component_192/`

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

python -m ai.aoi_soldef_adapt \
  --images /tmp/public_eval/soldef_crops/images \
  --labels ../soldef_roi_eval/labels.csv \
  --model ../public_solder_joint.pt \
  --task solder_joint --size 160 288 \
  --calibrate --calib-frac 0.1 \
  --out ../soldef_adapt_solder_160_cal10

python ai/aoi_soldef_calibration.py \
  --root out/ai/public_model \
  --out out/ai/public_model/soldef_adapt/calibration_by_size.json

python ai/aoi_soldef_board_level.py \
  --root out/ai/public_model \
  --out out/ai/public_model/soldef_adapt/board_level_metrics.json
```

边界：SolDef_AI 为 GPL-3.0，仅研究复现；不导出 ONNX，不生成部署策略，不用于产线。SJD 基线仍按 `docs/模型卡-SJD公开焊点复现.md` 收口，这个试点不改变模型卡。
