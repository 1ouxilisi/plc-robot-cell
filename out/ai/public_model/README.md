# 公开焊点专用模型（SJD 同数据集，产物目录）

独立于原 SMT 炉前模型的公开数据模型。ImageNet ResNet18 冻结特征 + 线性头，输入 128×224，CPU。

- 数据：Solder Joint Dataset，3,389 张（2,735 OK / 654 NG）
- 协议：精确 SHA-256 + dHash 近重复簇分组，5 折 OOF；每折内再留 15% 组选阈值
- 主口径：交叉拟合 OOF，Acc 99.20%、Recall(NG) 98.32%、Specificity(OK) 99.41%、F1(NG) 0.9794、AUC 0.9998
- 尺寸匹配 999 张 OOF：Acc 98.30%、F1(NG) 0.9870、AUC 0.9993
- 反向探针：原炉前 626 张，阈值 0.89，F1 0.1717、AUC 0.6042（双向域差）
- **SolDef_AI 外部验证（671 个混合 ROI，未参与训练）**：阈值 0.89，Acc 66.77%、Recall(NG) 90.31%、Specificity(OK) 5.38%、F1(NG) 0.7971、AUC 0.5263，接近随机；good 类 score 中位数 1.0，186 个 OK 里 176 个被判 REJECT。原炉前模型对照 AUC 0.6543。SolDef 实际混合两个任务：顶视元件位置 238 ROI（122 OK/116 no_good）和 45° 焊点质量 433 ROI（64 OK/369 NG）；`no_good` 是元件偏移，不是焊点缺陷。纯焊点 433 ROI 零样本 AUC 0.4998、Specificity 0%，仍是阴性。结论：只在 SJD 同数据集内有效，不是通用公开焊点模型。
- 模型：`public_solder_joint.onnx`，version `318b4b534ecbbf0f`
- 策略：`public_policy.json`，阈值 0.89（折内验证中位数）
- 报告：`report/公开焊点专用模型.pdf`（8 页）、`report/公开焊点专用模型.html`
- 模型卡：`docs/模型卡-SJD公开焊点复现.md`；`report/SJD公开焊点复现-模型卡.pdf`
- 现场采集与试点门槛：`docs/AOI现场数据采集与验收清单.md`；`report/AOI现场数据采集与验收清单.pdf`（3 页）；300 板 / 80 NG / 220 OK、每板 ≥5 ROI、板级漏放 ≤2%/误报 ≤8%/复核率 ≤15%。
- 案例叙事：`docs/案例说明.md` 6.9 节“AOI 质量门：评分层与整板质量门的分界”；12 页案例 PDF `docs/案例说明.pdf`。
- 图表：`report.png`、`examples.png`、`soldef_examples.png`、`domain_gap_3domain.png`
- 明细：`metrics.json`、`oof.csv`、`groups.csv`、`size_matched_oof_metrics.json`、`calibration.json`、`edge_self_test.json`
- 反向探针：`original_smt_eval/field_eval.*`
- SolDef 外部验证：`soldef_roi_eval/field_eval.*`、`labels.csv`、`meta.json`、`README.md`、`examples.png`
- SolDef 原模型对照：`soldef_roi_eval_original/field_eval.*`
- **SolDef 目标域适应试点**：`soldef_adapt/metrics.json`、`oof.csv`、`fold_metrics.csv`、`adapt_report.png`；报告 `report/SolDef目标域适应试点.pdf`（7 页）/ `.html`；源文 `docs/SolDef目标域适应试点.md`；脚本 `../../../ai/aoi_soldef_adapt.py`。按源图分组 5 折，只微调 layer4 + 头；混合 671 OOF AUC 0.8650、F1 0.8581、Specificity 81.72%。子任务拆分：`soldef_subtasks/`；元件位置 238 ROI 混合模型适应后 AUC 0.8218/F1 0.6907、任务专用头 160×288 下 AUC 0.8220/F1 0.7542（相对 128×224 的 +0.022 不显著），焊点质量 433 ROI 零样本 AUC 0.4998/Specificity 0%、适应后 128×224 AUC 0.8388/F1 0.9035、**160×288 AUC 0.9052/Specificity 73.44%**、192×336 AUC 0.8233；160 相对 128 的 ΔAUC +0.070（95% CI 0.018–0.126），但 160 的 Brier/ECE 为 0.1121/0.1148、72.5% 分数在 0/1，只能当排序分数；板级上焊点 195 张源图全含 NG，无纯 OK 板，板级特异度不可估；嵌套温度校准（10%/20%）把 ECE 降到 0.0963/0.1037，但 AUC 掉到 0.8617/0.8455，不纳入试点模型。这是方法验证，不导出 ONNX。
- 域差图：`domain_gap.png`（历史双向）、`domain_gap_3domain.png`（三域主口径）
- 脚本：`../../../ai/aoi_public_model.py`、`../../../ai/aoi_soldef_roi.py`、`../../../ai/aoi_domain_gap.py`

复现：

```bash
python -m ai.aoi_public_model \
  --images /path/to/solder-joint-dataset \
  --labels /path/to/labels.csv \
  --out out/ai/public_model
```

SolDef_AI 外部验证的 ROI 裁切、评估和三域矩阵见 `soldef_roi_eval/README.md`，或直接运行 `ai/aoi_soldef_roi.py`、`ai/aoi_field_eval.py`、`ai/aoi_domain_gap.py`。

边界：SJD 5 折是公开数据同分布交叉验证，不是现场精度；SolDef_AI 外部验证为阴性，不能拿“有外部验证”当精度背书。数据是近距离焊点局部图，不是整板炉前图；SJD 无显式 LICENSE，SolDef_AI 为 GPL-3.0，商用都需先确认许可。不要把这个模型和 `out/ai/aoi_train/model.onnx` 混用。
