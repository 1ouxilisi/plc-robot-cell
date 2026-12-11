# SolDef_AI 目标域适应试点：先拆任务，再看适应

> 2026-12-11 · 独立方法验证，不改动已收口的 SJD 基线
>
> 结论：SolDef_AI 不是单一“焊点好/坏”数据集，它混合了**元件位置**（顶视 `good`/`no_good`）和**焊点质量**（45° `good`/`exc_solder`/`poor_solder`/`spike`）两个标注任务。把 671 个 ROI 混成一个二分类，会把 `no_good` 误当成焊点缺陷。拆开后，纯焊点 433 个 ROI 的零样本 AUC 只有 **0.4998**、Specificity **0%**，外部验证仍是阴性；目标域微调后焊点任务在 128×224 下 AUC **0.8388**、F1 **0.9035**，把输入提到 **160×288** 后 AUC **0.9052**、Specificity **73.44%**，但 OK 只有 64 个，仍不是产线模型。

## 1. 为什么要拆任务

SolDef_AI 的原始标注来自两个不同任务：

- **dataset_1（顶视）**：判断元件在 PCB 焊盘上的位置是否正确，两类 `good` / `no_good`。`no_good` 是元件偏移/位置不对，不是焊点缺陷。
- **dataset_2（45° 侧视）**：判断焊点质量，四类 `good` / `exc_solder` / `poor_solder` / `spike`。

之前的 671 ROI 外部验证把这两个任务合并成“OK / NG”，于是 116 个 `no_good` 被算进焊点 NG。模型在 `no_good` 上召回低，并不等于“焊点模型差”，而是**任务口径不对**。同样，零样本的 186 个 OK 里既有顶视元件，也有 45° 焊点，Specificity 5.38% 也不能直接解释成“焊点正常图全错”。

按 `source` 整图的标注类型拆分后：

| 子任务 | 源图数 | ROI | OK | NG | 标签 |
| --- | ---: | ---: | ---: | ---: | --- |
| 元件位置（顶视） | 233 | 238 | 122 | 116 | good / no_good |
| 焊点质量（45°） | 195 | 433 | 64 | 369 | good / exc_solder / poor_solder / spike |
| 合计 | 428 | 671 | 186 | 485 | — |

> 这里的“OK”是各子任务内部的 good；两个子任务的 good 不能简单相加成一个焊点 OK 集。

## 2. 协议

- **零样本对照**：SJD 公开模型 `out/ai/public_model/public_solder_joint.pt`，version `318b4b534ecbbf0f`，阈值 0.89。
- **目标域适应**：从同一个 SJD 模型初始化，冻结 `conv1`–`layer3`，只微调 `layer4` + 512→2 分类头；输入 128×224；4 epoch；AdamW，layer4 `3e-4`、头 `1e-3`；类别加权交叉熵；阈值固定 0.5，不按测试折调参。
- **分组**：按 `source` 整图分组 5 折。折分配先按每折总 ROI 数轮转，再兼顾 NG 数，避免某个折只含单一类别。
- **口径**：每张 ROI 只被测试一次，OOF 汇总；AUC 95% 区间用 1,000 次 bootstrap。
- **子任务过滤**：`source` 的标注里出现 `exc_solder`/`poor_solder`/`spike` → 焊点任务；出现 `no_good` 或只有 `good` → 元件位置任务。`no_good` 不进入焊点任务。

> 上一版试点（AUC 0.8645、F1 0.8389）是在未拆任务、且折分配不均衡的条件下得到的，已作废。当前数字以本报告和 `metrics.json` 为准。

## 3. 结果

### 3.1 零样本：两个任务都失效，但失效方式不同

| 子任务 | n | OK/NG | Acc | Precision(NG) | Recall(NG) | Specificity(OK) | F1(NG) | AUC | TP/TN/FP/FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 元件位置 | 238 | 122/116 | 36.97% | 41.05% | 67.24% | 8.20% | 0.5098 | 0.3051 | 78/10/112/38 |
| 焊点质量 | 433 | 64/369 | 83.14% | 84.91% | 97.56% | 0.00% | 0.9079 | 0.4998 | 360/0/64/9 |

焊点任务的 F1 0.9079 是假象：433 个 ROI 里 369 个是 NG，模型把 64 个 OK 全判成 NG，Specificity 0%。AUC 0.4998 说明排序接近随机，和之前“SJD 模型不能直接迁移到 SolDef 焊点”的结论一致。

元件位置任务的 AUC 0.3051 低于随机，说明模型分数方向与这个任务相反；这是另一个任务，不应拿焊点模型来硬判。

### 3.2 目标域适应：混合训练，再按子任务评

| 子任务 | n | OK/NG | Acc | Precision(NG) | Recall(NG) | Specificity(OK) | F1(NG) | AUC | TP/TN/FP/FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 混合 671 ROI | 671 | 186/485 | 80.77% | 91.98% | 80.41% | 81.72% | 0.8581 | 0.8650 | 390/152/34/95 |
| 元件位置子集 | 238 | 122/116 | 74.79% | 85.90% | 57.76% | 90.98% | 0.6907 | 0.8218 | 67/111/11/49 |
| 焊点质量子集 | 433 | 64/369 | 84.06% | 93.35% | 87.53% | 64.06% | 0.9035 | 0.8388 | 323/41/23/46 |

混合 671 的 AUC 95% bootstrap CI：0.8332–0.8929；逐折 AUC 0.8461–0.8777、F1 0.8409–0.8821，比上一版稳定。

焊点子集的 F1 0.9035 仍然受 85.2% NG 的比例影响；Specificity 64.06% 说明 64 个 OK 里仍有 23 个被误拒。元件位置子集的 Specificity 90.98%，但 `no_good` 召回只有 57.76%——这是位置任务的难点，不是焊点缺陷的召回。

### 3.3 任务专用头：换操作点，不是全面变好

在各自子任务上单独跑同一套 layer4 微调，结果如下：

| 子任务 | Acc | Precision(NG) | Recall(NG) | Specificity(OK) | F1(NG) | AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 元件位置专用 | 73.53% | 71.54% | 75.86% | 71.31% | 0.7364 | 0.7937 |
| 焊点质量专用 | 89.38% | 92.84% | 94.85% | 57.81% | 0.9383 | 0.8386 |

任务专用头把 F1 拉高，但 Specificity 明显下降：元件位置从 90.98% 降到 71.31%，焊点从 64.06% 降到 57.81%。这不是“专用模型更好”，而是操作点从高特异度移向高召回。以当前数据量，混合训练 + 按任务评估更稳；任务专用头只作为后续有更多目标域 OK 样本时的候选。

### 3.4 输入分辨率消融：160×288 更好，192×336 反而回落

纯焊点子任务 433 个 ROI，同一套 layer4 微调，只改输入尺寸：

| 输入 | Acc | Precision(NG) | Recall(NG) | Specificity(OK) | F1(NG) | AUC | TP/TN/FP/FN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 128×224 | 89.38% | 92.84% | 94.85% | 57.81% | 0.9383 | 0.8386 | 350/37/27/19 |
| **160×288** | 87.76% | 95.14% | 90.24% | **73.44%** | 0.9263 | **0.9052** | 333/47/17/36 |
| 192×336 | 83.60% | 91.85% | 88.62% | 54.69% | 0.9021 | 0.8233 | 327/35/29/42 |

160×288 把 AUC 从 0.8386 拉到 **0.9052**（95% CI 0.8633–0.9431），Specificity 从 57.81% 到 **73.44%**，balanced accuracy 从 0.7633 到 0.8184；代价是 Recall 从 94.85% 降到 90.24%、F1 从 0.9383 降到 0.9263。192×336 的 AUC 回落到 0.8233、Specificity 54.69%，更像小样本下分辨率过大导致的过拟合，不是“越大越好”。

160×288 的分标签召回：spike 99.23%（1/130 漏）、exc_solder 85.71%（26/182 漏）、poor_solder 84.21%（9/57 漏）。`no_good` 属元件位置任务，不参与这个纯焊点模型。

> 这个消融只说明 128×224 的下采样确实压低了焊点排序能力；160×288 是当前试点里更合理的输入，不是产线结论。只有 64 个 OK，Specificity 仍有 26.56% 的误拒。

### 3.5 分标签召回（混合模型 @128×224）

| 子任务 | 标签 | n | Recall@0.5 | 漏检 |
| --- | --- | ---: | ---: | ---: |
| 焊点质量 | spike | 130 | 96.92% | 4 |
| 焊点质量 | exc_solder | 182 | 85.71% | 26 |
| 焊点质量 | poor_solder | 57 | 71.93% | 16 |
| 元件位置 | no_good | 116 | 57.76% | 49 |

这张表是混合模型 @128×224 的错误结构，用于看 `no_good` 与焊点类的差异；纯焊点 160×288 的分标签召回见 3.4。

![SolDef 子任务拆分后的 ROC 与分标签召回](../out/ai/public_model/soldef_subtasks/subtask_roc.png)

图：左、中分别为元件位置和焊点质量的零样本/适应 ROC；右为适应模型的分标签召回。零样本在焊点任务上接近对角线，在元件位置任务上低于对角线；适应后两个任务都恢复排序能力，但元件位置 `no_good` 召回仍偏低。

## 4. 解释与边界

**能下的结论：**

1. `no_good` 不是焊点缺陷，而是元件位置任务。之前把它算进焊点 NG，导致“焊点模型对 no_good 召回低”的误读。
2. 纯焊点外部验证仍是阴性：433 个 ROI 零样本 AUC 0.4998、Specificity 0%，SJD 模型不能直接迁移到 SolDef 焊点。
3. 目标域微调能把纯焊点任务在 128×224 下拉到 AUC 0.8388、F1 0.9035；把输入提到 160×288 后 AUC 0.9052、Specificity 73.44%，但只有 64 个 OK，仍不能当产线模型。
4. 元件位置和焊点质量应分开建模/分开口径评估；混成一个二分类会让指标和错误分析都失真。

**不能下的结论：**

- 不能说“0.8650 是纯焊点外部验证”。它是 671 个混合 ROI 的指标；纯焊点 128×224 是 0.8388，160×288 是 0.9052。
- 不能说“焊点模型已经适配现场”。SolDef 是公开采集域，没有板级/批次级元数据，按源图分组只是当前能做到的最严分组。
- 不能说 160×288 已经是产线输入；它只有 64 个 OK，Specificity 73.44%，仍有 26.56% 的误拒。
- 不能把任务专用头的 F1 0.9383 当改进；它的 Specificity 只有 57.81%，是操作点偏移。
- 不能把 `no_good` 57.76% 的召回藏起来；它说明元件位置任务本身还难，需要单独补数据/单独模型。

**下一步若拿到现场图：**

1. 先分任务标注：元件位置（顶视）和焊点质量（45° 侧视）不要混成一张标签表。
2. 按板/批次分组，留独立板/批次做测试；不要按单图随机切。
3. 焊点模型用 SJD 初始化，冻结浅层只调 `layer4` + 头；输入先从 160×288 起步，不要直接上 192×336；元件位置任务另起模型或另起头。
4. 先看 `poor_solder`、`no_good` 这类难类的召回，再看总体 F1；否则会被 `spike` 这种易类拉高。

## 5. 复现

```bash
python -m ai.aoi_soldef_roi \
  --dataset-root /path/to/SolDef_AI \
  --out /tmp/public_eval/soldef_crops

python -m ai.aoi_soldef_adapt \
  --images /tmp/public_eval/soldef_crops/images \
  --labels out/ai/public_model/soldef_roi_eval/labels.csv \
  --model out/ai/public_model/public_solder_joint.pt \
  --out out/ai/public_model/soldef_adapt

# 纯焊点 160×288 分辨率消融
python -m ai.aoi_soldef_adapt \
  --images /tmp/public_eval/soldef_crops/images \
  --labels out/ai/public_model/soldef_roi_eval/labels.csv \
  --model out/ai/public_model/public_solder_joint.pt \
  --task solder_joint --size 160 288 \
  --out out/ai/public_model/soldef_adapt_solder_160

python -m ai.aoi_soldef_tasks \
  --dataset-root /path/to/SolDef_AI \
  --labels out/ai/public_model/soldef_roi_eval/labels.csv \
  --zero out/ai/public_model/soldef_roi_eval/field_eval.csv \
  --adapt out/ai/public_model/soldef_adapt/oof.csv \
  --out out/ai/public_model/soldef_subtasks
```

产物：`metrics.json`、`oof.csv`、`fold_metrics.csv`、`adapt_report.png`；子任务：`subtask_metrics.json/csv`、`subtask_roc.png`。脚本不导出 ONNX，不生成部署策略；这是试点，不是模型交付。
