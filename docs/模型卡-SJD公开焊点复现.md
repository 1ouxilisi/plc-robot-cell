# 模型卡：SJD 公开焊点复现基线

> 对外名称：**SJD-SolderJoint-Baseline v1**
>
> 内部文件：`out/ai/public_model/public_solder_joint.onnx` · version `318b4b534ecbbf0f`
>
> 定版日期：2026-12-11 · 定位：公开数据研究复现，不是 AOI 产品

## 1. 一句话定位

这是一个只在 **Solder Joint Dataset（SJD）同数据集**内验证过的二分类基线。它能复现 SJD 上的高分，但换到另一份公开数据 SolDef_AI 后混合任务 AUC 0.5263；拆开后的纯焊点 433 个 ROI 零样本 AUC 0.4998、Specificity 0%，同样接近随机。因此不能称为“通用公开焊点模型”，更不能用于产线放行。

## 2. 模型与训练

| 项目 | 内容 |
| --- | --- |
| 任务 | 近距离 SMT 焊点/元件 ROI 的 OK / NG 二分类 |
| 骨干 | ImageNet 预训练 ResNet18，冻结，512 维特征 |
| 分类头 | 线性二分类头；不做端到端微调，不做 TTA |
| 输入 | 128×224 RGB，ImageNet 归一化 |
| 训练数据 | Solder Joint Dataset，3,389 张（2,735 OK / 654 NG） |
| 验证协议 | 精确 SHA-256 + dHash 近重复簇分组，5 折 OOF；折内 15% 组选阈值 |
| 部署阈值 | 0.89（SJD 折内验证中位数） |
| 运行环境 | CPU，ONNX Runtime；单张约 41 ms（链路自检，不代表产线节拍） |

SJD 来源：`https://github.com/furkanulger/solder-joint-dataset`；论文 F. Ulger et al., IEEE TIM 2023, DOI `10.1109/TIM.2023.3277935`。仓库没有显式 LICENSE，商用需作者确认。

## 3. 评估结果

### 3.1 SJD 同数据集（主口径，分组 5 折 OOF）

| 指标 | 数值 |
| --- | ---: |
| Accuracy | 99.20% |
| Precision(NG) | 97.57% |
| Recall(NG) | 98.32% |
| Specificity(OK) | 99.41% |
| F1(NG) | 0.9794 |
| AUC | 0.9998 |
| TP/TN/FP/FN | 643/2719/16/11 |

这是同数据集交叉验证，不是现场精度；高分只说明 SJD 这份数据内部可分。

### 3.2 独立外部验证：SolDef_AI 671 个混合 ROI

| 指标 | 公开模型 | 原炉前模型（对照） |
| --- | ---: | ---: |
| 阈值 | 0.89 | 0.18 |
| Accuracy | 66.77% | 69.75% |
| Precision(NG) | 71.34% | 72.24% |
| Recall(NG) | 90.31% | 94.43% |
| Specificity(OK) | 5.38% | 5.38% |
| F1(NG) | 0.7971 | 0.8186 |
| AUC | **0.5263** | 0.6543 |
| TP/TN/FP/FN | 438/10/176/47 | 458/10/176/27 |

SolDef_AI：428 张 2560×1440 标注图，671 个 polygon ROI（186 OK / 485 NG），按外接框 +18% 边距裁切；未参与训练、分组或选阈。许可 GPL-3.0。论文 DOI `10.3390/jmmp8030117`。这 671 个 ROI 是**混合任务**：顶视元件位置 238 个（122 OK / 116 `no_good`）和 45° 焊点质量 433 个（64 OK / 369 NG）；纯焊点零样本 AUC 0.4998、Specificity 0%，仍是阴性。`no_good` 是元件偏移，不是焊点缺陷。

公开模型的 good 类 score 中位数是 **1.0**，混合 186 个 OK 里 176 个被判 REJECT；F1 0.80 是 72.3% NG、模型几乎全判 NG 的假象。原炉前模型同样只有 5.38% Specificity。两套模型都不能跨到 SolDef_AI 的焊点任务。

### 3.3 域差结论

| 模型 | SJD | SolDef_AI（混合 671） | 原炉前 626 |
| --- | ---: | ---: | ---: |
| 公开焊点模型 | AUC 0.9998 | AUC 0.5263 | AUC 0.6042 |
| 原炉前模型 | AUC 0.6396 | AUC 0.6543 | AUC 0.9663 |

只有同域/同数据集格子高；离开自己的数据域后 AUC 掉到 0.53–0.65。域差是双向的，并且对第三份公开数据同样成立。SolDef 的纯焊点子集 433 ROI 零样本 AUC 0.4998，结论同样是阴性；子任务拆分见第 9 节。

![三域域差矩阵](../out/ai/public_model/domain_gap_3domain.png)

## 4. 预期用途

- 复现 SJD 论文/数据集的二分类基线，核对训练、分组和阈值流程。
- 作为“AOI 模型换域失效”的教学/作品集案例。
- 作为后续域适应研究的**起点**；但域适应必须在目标域数据上另立模型、另做验证。

## 5. 明确不适用

- 产线 OK/NG 放行、报废、返修或质量成本决策。
- 换相机、镜头、光源、工作距离、板子、元件或标注体系后的直接推理。
- 替代原炉前模型 `out/ai/aoi_train/model.onnx`。
- 对外宣称“通用 AOI”“公开焊点通用模型”“产线精度”。
- 商业分发：SJD 许可未确认，SolDef_AI 为 GPL-3.0；模型权重和衍生报告的商用分发需先处理许可。

## 6. 收口决定

1. **冻结**当前模型和阈值 0.89，不再在这份 SJD 模型上调参、调阈值或加 TTA。
2. **改名对外口径**：SJD 公开数据复现基线；不再使用“通用公开焊点模型”。
3. **不做无目标域数据的域适应**：没有现场图/目标域图时，任何“适配”都只是换一份公开数据过拟合。
4. 若继续做可迁移模型，另立项目，最低要求：目标域图像、端到端微调或域适应、按板级/批次级分组重验、误报/漏检成本矩阵、现场验收。

## 7. 复现与产物

```bash
# SJD 训练与分组 5 折
python -m ai.aoi_public_model \
  --images /path/to/solder-joint-dataset \
  --labels /path/to/labels.csv \
  --out out/ai/public_model

# SolDef_AI ROI 外部验证
python -m ai.aoi_soldef_roi \
  --dataset-root /path/to/SolDef_AI \
  --out /tmp/public_eval/soldef_crops
python -m ai.aoi_field_eval \
  --images /tmp/public_eval/soldef_crops/images \
  --labels /tmp/public_eval/soldef_crops/labels.csv \
  --out out/ai/public_model/soldef_roi_eval \
  --dataset-name "SolDef_AI 671 mixed ROI (external)" \
  --model out/ai/public_model/public_solder_joint.onnx \
  --policy out/ai/public_model/public_policy.json

# 三域域差矩阵
python -m ai.aoi_domain_gap
```

产物：`out/ai/public_model/`（ONNX、策略、指标、OOF、外部验证、三域矩阵）；完整报告 `out/ai/public_model/report/公开焊点专用模型.pdf`；外部验证明细 `out/ai/public_model/soldef_roi_eval/`。

## 8. 已知限制

- 没有现场相机图，没有产线节拍、相机 SDK、PLC 驱动或安全回路验证。
- SJD 分组只有精确哈希 + dHash，没有板级/批次级元数据；近重复仍可能漏网。
- SolDef_AI 只有 428 张标注图、671 个 ROI，ROI 级标签，不是整板级；外部结论只覆盖这套采集域和标注。
- 没有温度校准、成本矩阵、误报/漏检业务权重；阈值 0.89 不能跨域复用。
- 模型分数高度饱和，SJD 上的 Brier/ECE 不能外推到其他域。

## 9. 附：SolDef 子任务口径更正（2026-12-11）

后续复核发现 SolDef_AI 同时包含两个标注任务：dataset_1 是顶视元件位置（`good`/`no_good`，238 个 ROI），dataset_2 是 45° 焊点质量（`good`/`exc_solder`/`poor_solder`/`spike`，433 个 ROI）。

- 此前 671 ROI 的 AUC 0.5263、Specificity 5.38% 是**混合任务**口径，不应作为“纯焊点外部验证”的主数字。
- 纯焊点 433 ROI 零样本 @0.89：AUC **0.4998**、Specificity **0%**、F1 0.9079（369/433 为 NG，F1 是假象）。结论仍是阴性：SJD 模型不能直接迁移到 SolDef 焊点。
- `no_good` 116 个 ROI 属元件位置任务，不是焊点缺陷；此前把它算进焊点 NG 是口径错误。
- 混合 671 的数字保留为历史混合口径，不与纯焊点数字混用。
- 目标域适应试点见 `docs/SolDef目标域适应试点.md`；它不改变本模型卡冻结的模型、阈值 0.89 和“不用于产线”的边界。
