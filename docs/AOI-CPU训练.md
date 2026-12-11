# 炉前 AOI 本地训练（CPU 可跑）

这是本项目 AI 层的**本地二分类训练链路**：用真实 NG 清单修复标签，在 CPU 上训练 ResNet18，先做 5 折分层交叉验证，再用单次留出跑通 ONNX 与看板集成。它不替代远程 VLM 零样本评估，也不代表产线精度。

**主口径是 5 折交叉验证的 OOF 结果**：626 张唯一图，Acc 94.6%、F1(NG) 0.712、AUC 0.966。单次留出只作为链路示例，不再拿 94 张测试集的高分做对外口径。

## 1. 为什么先修标签

本地 `data/modelscope/aoi` 下有两个目录：

- `炉前AOI_OK/炉前/*.jpg`：662 张
- `炉前AOI_NG/炉前/*.jpg`：662 张

审计发现两者是**同一批图**：662 个文件名全部重叠，662 对文件 SHA-256 完全相同，另有 36 张同哈希重复图。直接按目录名训练，等于把同一张图同时标成 OK 和 NG，准确率没有意义。

数据集原始仓库里另有 `炉前NG图片/炉前NG/*.jpg` 的**真实 NG 清单**（README 写 65，实际下载到 64 个 jpg）。本链路以它的 SHA-256 为准重建标签：

- 与 NG 图同哈希的混合图 → `NG`
- 其余混合图 → `OK`
- 按 SHA-256 去重，保留一张；避免同一张图跨 train/val/test

结果：**626 张唯一图 = 569 OK + 57 NG**，移除 36 张重复图。审计证据在 `out/ai/aoi_train/data_audit.json`。

## 2. 5 折交叉验证（主结果）

### 2.1 协议

- 5 折按标签分层；每折的测试折互不重叠，626 张图每张**只做一次测试**。
- 每折从剩余折中取一折做验证，另 3 折做训练；阈值只在验证折上选，再用于该折测试。
- 每折独立训练、独立早停；最后把 5 折测试预测拼成 OOF（out-of-fold）汇总。
- 折大小：126 / 126 / 125 / 125 / 124 张，对应 NG 12 / 12 / 11 / 11 / 11 张。

### 2.2 训练配置

| 项 | 值 |
| --- | --- |
| 设备 | CPU（`torch 2.15.0+cpu`，4 线程） |
| 模型 | ResNet18，ImageNet 预训练 |
| 输入 | 128×224 |
| 采样 | `WeightedRandomSampler` 平衡采样（每批都会见到 NG） |
| 损失 | CrossEntropy，label smoothing 0.05，不叠加类别权重 |
| 优化器 | AdamW，lr=1e-4，weight_decay=1e-3 |
| 轮数 | 每折最多 12 轮，验证 F1(NG) 连续 4 轮不升则早停 |
| 阈值 | 每折在验证折上取 F1 最优阈值（0.28–0.46） |
| 总耗时 | 603.85 s |

### 2.3 逐折结果

| 折 | 测试张数 | NG | 阈值 | Acc | Precision(NG) | Recall(NG) | F1(NG) | AUC | 最佳轮 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| F0 | 126 | 12 | 0.28 | 92.1% | 57.1% | 66.7% | 0.615 | 0.939 | 6 |
| F1 | 126 | 12 | 0.39 | 96.0% | 88.9% | 66.7% | 0.762 | 0.947 | 6 |
| F2 | 125 | 11 | 0.46 | 94.4% | 66.7% | 72.7% | 0.696 | 0.972 | 3 |
| F3 | 125 | 11 | 0.29 | 94.4% | 64.3% | 81.8% | 0.720 | 0.985 | 4 |
| F4 | 124 | 11 | 0.35 | 96.0% | 75.0% | 81.8% | 0.783 | 0.993 | 4 |

### 2.4 OOF 汇总

| 指标 | 值 |
| --- | ---: |
| 样本 | 626 张（57 NG / 569 OK） |
| Accuracy | **94.57%** |
| Precision(NG) | **68.85%** |
| Recall(NG) | **73.68%** |
| Specificity(OK) | 96.66% |
| F1(NG) | **0.7119** |
| Balanced Acc | 85.17% |
| AUC | **0.9663** |
| 混淆矩阵 | TP 42 / TN 550 / FP 19 / FN 15 |

Bootstrap 95% 置信区间（1000 次重采样）：

| 指标 | 95% CI |
| --- | --- |
| Accuracy | 0.9265 – 0.9633 |
| Precision(NG) | 0.5600 – 0.8000 |
| Recall(NG) | 0.6226 – 0.8571 |
| F1(NG) | 0.6042 – 0.7965 |

### 2.5 阈值策略与可靠性（不重新训练）

逐折阈值在 0.28–0.46 之间波动，直接拿某一折的阈值上产线不够稳。为此增加一层**交叉拟合阈值**分析：对第 k 折，只用其余 4 折的 OOF 预测选 F1 最优阈值，再应用到第 k 折；测试折标签不参与选阈值。

| 项 | 值 |
| --- | ---: |
| 逐折阈值 | 0.29 / 0.29 / 0.28 / 0.29 / 0.31 |
| 中位数固定阈值 | **0.29** |
| 交叉拟合 OOF Accuracy | **94.41%** |
| 交叉拟合 OOF Precision(NG) | 65.71% |
| 交叉拟合 OOF Recall(NG) | **80.70%** |
| 交叉拟合 OOF F1(NG) | **0.7244** |
| 交叉拟合 OOF Balanced Acc | 88.24% |
| 混淆矩阵 | TP 46 / TN 545 / FP 24 / FN 11 |

如果把 0.29 直接套到全部 OOF 上（描述性，不作为独立测试），Acc 94.89%、Recall 82.46%、F1 0.746、TP 47 / FN 10。这个数字偏乐观，因为它间接使用了全部折的阈值选择信息；对外仍以交叉拟合的 **94.41% / F1 0.724** 为准。作为对照，默认 0.5 的 OOF 矩阵为 TP 35 / TN 555 / FP 14 / FN 22，也不与逐折阈值矩阵混用。

概率可靠性：Brier 0.0378、10 分箱 ECE 0.0309。分布集中在低概率区（493/626 张落在 0–0.1 箱），高概率分箱样本很少，ECE 只作参考；**没有做温度校准**，不能声称概率已经校准。

产物：`out/ai/aoi_cv/threshold_policy.json`、`out/ai/aoi_cv/threshold_report.png`；复现命令见第 4 节。

> 结论：5 折 OOF 的 94.6% / F1 0.712 比单次留出的 96.8% / F1 0.769 更可信，因为每张图都被测试过一次，且没有同一张图跨折泄漏。57 张 NG 仍然偏少，置信区间较宽；交叉拟合固定阈值 0.29 把召回提到 80.7%，代价是精确率降到 65.7%，适合“先筛后人工复判”的定位。

### 2.6 公开数据跨域探针（补充，不是主结果）

2026-12-10 用独立公开的 SMT 焊点数据集（3,389 张：2,735 OK / 654 NG）做**不训练、不微调**的跨域评估，固定阈值 0.18：

| 指标 | 值 |
| --- | ---: |
| Accuracy | 19.12% |
| Recall(NG) | 98.93% |
| Specificity(OK) | 0.04% |
| F1(NG) | 0.3207 |
| AUC | 0.6396 |
| 决策 | REJECT 3,381 / PASS 8 |

best-F1 阈值 0.90 时 F1 仍只有 0.4151；把 normal 筛到与缺陷相近尺寸后 AUC 0.4843；DeepPCB 200 张探针 AUC 0.4602。结论：**当前模型是原 SMT 炉前数据集专用的，不能直接迁移到近距离焊点，也不是通用 AOI 模型**。公开数据只能做跨域压力测试，不能替代现场验收。完整报告见 `docs/公开数据集域外评估.md`。

### 2.7 公开焊点专用模型（独立补充，不是主模型）

2026-12-10 另起了一个**独立**的公开焊点二分类模型，不碰原炉前模型：ImageNet ResNet18 冻结特征（512 维）+ 线性头，按精确 SHA-256 + dHash 近重复簇分组做 5 折 OOF。全量 3,389 张（2,735 OK / 654 NG，3,164 个簇）：

| 指标 | 交叉拟合（主口径） | 固定 0.5 |
| --- | ---: | ---: |
| Accuracy | 99.20% | 98.67% |
| Recall(NG) | 98.32% | 100.00% |
| Specificity(OK) | 99.41% | 98.35% |
| F1(NG) | 0.9794 | 0.9667 |
| AUC | 0.9998 | 0.9998 |
| TP/TN/FP/FN | 643/2719/16/11 | 654/2690/45/0 |

尺寸匹配的 999 张（345 OK / 654 NG）OOF：Acc 98.30%、F1(NG) 0.9870、AUC 0.9993，说明不是单纯靠“正常图更小”分开。反向跑原炉前 626 张唯一图（阈值 0.89）：F1 0.1717、AUC 0.6042，TP40/TN200/FP369/FN17，双向域差明显。补做 SolDef_AI 671 个混合 ROI 外部验证（阈值 0.89）：Acc 66.77%、Recall(NG) 90.31%、Specificity(OK) 5.38%、F1(NG) 0.7971、AUC 0.5263，接近随机；good 类 score 中位数 1.0，186 个 OK 里 176 个被判 REJECT。SolDef 实际混合两个任务；拆开纯焊点 433 ROI 后零样本 AUC 0.4998、Specificity 0%，仍是阴性；`no_good` 116 个属元件位置，不是焊点缺陷。产物：`out/ai/public_model/public_solder_joint.onnx`（version `318b4b534ecbbf0f`，阈值 0.89）、`public_policy.json`、`metrics.json`、`oof.csv`、`report.png`；脚本 `ai/aoi_public_model.py`、`ai/aoi_soldef_roi.py`、`ai/aoi_domain_gap.py`、`ai/aoi_soldef_tasks.py`。它只是 SJD 同数据集模型，不是通用公开焊点模型，也不是现场精度；完整口径、逐折表和边界见 `docs/公开焊点专用模型.md`。

### 2.8 SolDef 目标域适应试点（方法验证）

收口后另做了一次独立试点，不改 SJD 基线：用 SolDef_AI 671 个 ROI，按源图分组 5 折，从 SJD 模型初始化，冻结 `conv1`–`layer3`，只微调 `layer4` + 分类头。固定 4 epoch、阈值 0.5，不按测试折选阈值。复核发现 SolDef 混合了两个任务：顶视元件位置（`good`/`no_good`，238 ROI）和 45° 焊点质量（`good`/`exc_solder`/`poor_solder`/`spike`，433 ROI）。混合 671 OOF：Acc 80.77%、Precision(NG) 91.98%、Recall(NG) 80.41%、Specificity(OK) 81.72%、F1(NG) 0.8581、AUC 0.8650（95% bootstrap CI 0.8332–0.8929）。拆开后：纯焊点零样本 AUC 0.4998、Specificity 0%（仍是阴性），适应后 128×224 AUC 0.8388/F1 0.9035、160×288 AUC 0.9052/Specificity 73.44%、192×336 AUC 0.8233；160 相对 128 的配对 bootstrap ΔAUC +0.070（95% CI 0.018–0.126），但 0.5 阈值下 McNemar p=0.371。元件位置任务在混合模型下 AUC 0.8218、F1 0.6907；任务专用头 160×288 的 AUC 点估计 0.8220、F1 0.7542，但相对 128×224 的 +0.022 不显著（95% CI -0.033–0.077）。焊点 160×288 的 Brier 0.1121、ECE 0.1148，概率未校准，只能当排序分数。板级聚合：焊点 195 张源图全部至少含一个 NG ROI，没有纯 OK 板，板级特异度不可估；元件位置板级 AUC 0.8073、F1 0.7542，但中位 1 ROI/板，板级≈ROI 级。嵌套温度校准（10%/20% 训练源图）把 ECE 降到 0.0963/0.1037，但 AUC 掉到 0.8617/0.8455、Specificity 50.00%/48.44%，数据成本大于收益，不纳入试点模型。`no_good` 是元件偏移，不是焊点缺陷；之前把它算进焊点 NG 是口径错误。详见 `docs/SolDef目标域适应试点.md`，脚本 `ai/aoi_soldef_adapt.py`、`ai/aoi_soldef_tasks.py`、`ai/aoi_soldef_calibration.py`、`ai/aoi_soldef_board_level.py`，产物 `out/ai/public_model/soldef_adapt/`、`soldef_subtasks/` 与分辨率消融目录。


## 3. 单次留出（链路示例，非主口径）

按 70/15/15 分层划分，seed=7：

| 集合 | OK | NG | 合计 |
| --- | ---: | ---: | ---: |
| train | 398 | 40 | 438 |
| val | 85 | 9 | 94 |
| test | 86 | 8 | 94 |

ResNet18 单次训练第 7 轮为最佳，CPU 耗时 173.58 s；验证集选阈值 0.47。

| 指标 | 验证集 @0.47（9 NG） | 测试集 @0.47（8 NG） |
| --- | ---: | ---: |
| Accuracy | 96.8% | 96.8% |
| Precision(NG) | 100% | 100% |
| Recall(NG) | 66.7% | 62.5% |
| F1(NG) | 0.800 | 0.769 |
| Balanced Acc | 83.3% | 81.3% |
| AUC | 0.937 | 0.978 |
| 混淆矩阵 | TP 6 / TN 85 / FP 0 / FN 3 | TP 5 / TN 86 / FP 0 / FN 3 |

> 测试集只有 8 张 NG，一张图就能让召回率跳 12.5 个百分点。上表只用于确认“训练 → 阈值 → ONNX → 看板”链路可跑通；对外引用以第 2 节的 5 折 OOF 为准。

旧 MobileNetV3-Small 单次结果（95.7% / F1 0.750）已存档到 `out/ai/aoi_train_mobilenet/`，不再作为主结果。它在 5 折下 OOF 只有 Acc 82.9% / F1 0.344 / AUC 0.781，说明小模型容量不足，换 ResNet18 后才稳定。

## 4. 复现命令

依赖：CPU 版 `torch`、`torchvision`、`onnx`、`onnxruntime`；当前云主机已装 `torch 2.15.0+cpu` / `torchvision 0.29.2+cpu`，无需 CUDA。

先取真实 NG 清单（只下载 `炉前NG图片/**`，约几 MB，不会拉 32 TB 全量数据）：

```bash
python -c "from modelscope.hub.snapshot_download import dataset_snapshot_download as d; \
d('mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset', \
  allow_patterns=['炉前NG图片/**'], local_dir='data/modelscope/aoi_ng')"
```

只生成清单、不训练：

```bash
python -m ai.aoi_train --manifest-only
```

5 折交叉验证（主结果，CPU 约 10 分钟）：

```bash
python -m ai.aoi_cv --folds 5 --arch resnet18 --epochs 12 --patience 4 --bootstrap 1000
```

生成 CV 报告图：

```bash
python viz/aoi_cv.py
```

阈值策略与可靠性（读取 OOF 预测，不重新训练）：

```bash
python -m ai.aoi_threshold
python viz/aoi_threshold.py
```

单次留出 + ONNX 导出：

```bash
python -m ai.aoi_train --arch resnet18 --epochs 12 --patience 4 --onnx
```

有 CUDA 的机器把 `--device cuda` 加上即可，其余参数不变：

```bash
python -m ai.aoi_cv --folds 5 --arch resnet18 --device cuda
```

## 5. 产物

| 文件 | 说明 |
| --- | --- |
| `out/ai/aoi_cv/metrics.json` | 5 折配置、逐折指标、OOF 汇总、Bootstrap CI |
| `out/ai/aoi_cv/folds.csv` | 626 张图的折号、标签、路径 |
| `out/ai/aoi_cv/oof_predictions.csv` | 每张图的 OOF 概率、预测、所属折、该折阈值 |
| `out/ai/aoi_cv/fold_0.json` … `fold_4.json` | 每折完整训练历史、验证/测试指标、逐图预测 |
| `out/ai/aoi_cv/cv_report.png` | 逐折指标、OOF ROC、PR、混淆矩阵四联图 |
| `out/ai/aoi_cv/threshold_policy.json` | 逐折阈值、交叉拟合阈值、OOF 指标、Brier/ECE、可靠性分箱 |
| `out/ai/aoi_cv/quality_policy.json` | 质量成本策略：0.18 阈值、TP51/FP42/FN6/TN527、成本敏感性与边界 |
| `out/ai/aoi_cv/threshold_report.png` | 阈值扫描、逐折阈值、可靠性图 |
| `out/ai/aoi_train/manifest.csv` | 626 张唯一图的路径、标签、划分、SHA-256 前缀、尺寸、重复数 |
| `out/ai/aoi_train/data_audit.json` | 旧 OK/NG 目录同图异标的审计证据（662 对同名同哈希） |
| `out/ai/aoi_train/model.pt` | ResNet18 checkpoint（state_dict、类别、输入尺寸、验证指标） |
| `out/ai/aoi_train/model.onnx` | ONNX，输入 `input` [N,3,128,224]，输出 `logits` [N,2] |
| `out/ai/aoi_train/metrics.json` | 单次数据统计、训练配置、验证/测试指标、阈值、备注 |
| `out/ai/aoi_train/training_history.json` | 每轮 loss、验证指标、耗时 |
| `out/ai/aoi_train/threshold_sweep_val.json` | 验证集 0.05–0.95 阈值扫描 |
| `out/ai/aoi_train/predictions_test.json` | 测试集逐图概率与选用阈值下的预测 |
| `out/ai/aoi_train/training_report.png` | 单次训练损失、验证曲线、阈值扫描、混淆矩阵四联图 |

## 5.1 质量成本策略

`python -m ai.aoi_quality_policy` 读取 `oof_predictions.csv`，在 OOF 概率上全局扫描阈值，按 `FP + 10 × FN` 选成本最低点，并约束 `Recall(NG) ≥ 85%`。

- 选中阈值 0.18：TP51 / FP42 / FN6 / TN527，Recall 89.47%、Precision 54.84%、F1 0.680；
- 固定 0.29：TP47 / FP22 / FN10 / TN547，Recall 82.46%、Precision 68.12%、F1 0.746；
- 全局扫描样本内成本 102 vs 122，表面下降 16.4%；
- 逐折在其余折选阈值、留出折只评一次，阈值 0.07–0.19，成本 142 vs 122，反而高 16.4%（TP50/TN497/FP72/FN7）；
- 成本比 2:1 / 5:1 / 10:1 / 20:1 的敏感性见 `quality_policy.json`。

这是**策略视图**：`selected` 阈值在整份 OOF 概率上全局扫描，样本内数字偏乐观；`cross_fitted` 才是对“选阈值流程”的样本外估计。它不替代 `metrics.json` 的 5 折 OOF 主指标，也不支持“普适降本”的结论。0.18 只作为召回优先工作点；它回答的是“如果漏检比误报贵 10 倍，工作点该放哪”，不是“模型精度提高了”。

质量门回放见 `docs/AOI质量闭环说明.md`：626 条 OOF → PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6；不并入原工单 143 件。

## 6. ONNX 推理示例

单次模型的阈值是 0.47；换成全量重训模型时需重新在验证集校准。

```python
import numpy as np
import onnxruntime as ort
from PIL import Image

session = ort.InferenceSession("out/ai/aoi_train/model.onnx",
                               providers=["CPUExecutionProvider"])
image = Image.open("path/to/component.jpg").convert("RGB").resize((224, 128))
x = np.asarray(image, dtype=np.float32) / 255.0
x = (x - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / \
    np.array([0.229, 0.224, 0.225], dtype=np.float32)
x = x.transpose(2, 0, 1)[None].astype(np.float32)
logits = session.run(None, {"input": x})[0][0]
prob_ng = float(np.exp(logits[1]) / np.exp(logits).sum())
print("NG" if prob_ng >= 0.47 else "OK", round(prob_ng, 3))
```

已用 `onnx.checker` 与 `onnxruntime` 校验：输入 `input` [N,3,128,224]，输出 `logits` [N,2]；同一批随机输入下 PyTorch 与 ONNX 最大绝对差 `4.9e-7`，argmax 一致。

## 7. 边界与下一步

- 当前只做 **OK/NG 二分类**，不做缺件、偏移、立碑等缺陷细分；多缺陷分类需要额外标签。
- 本地只有 57 张唯一 NG；5 折每折测试 11–12 张 NG，单折指标仍有波动，OOF 和 CI 才是主口径。
- 每折阈值 0.28–0.46 不统一；交叉拟合固定阈值 0.29 把召回提到 80.7%，但仍是 OOF 描述，不是独立测试。
- 概率可靠性 Brier 0.0378 / ECE 0.0309，但没有做温度校准；上产线前需要独立校准集和固定工作点。
- 没有做跨批次复测、与远程 VLM 的逐图一致性对比。
- 下一步优先级：补更多真实 NG（或使用完整数据集）> 阈值/温度校准 > 缺陷多分类 > 与 `ai/aoi.py` 的远程 VLM 做一致性对比。

## 8. 看板集成

`ai/report.py` 优先读取 `out/ai/aoi_cv/metrics.json` 与 `out/ai/aoi_cv/threshold_policy.json`，在 `out/ai/index.html` 的远程 VLM 区之后追加“本地 AOI 二分类 · CPU 训练 · 5 折交叉验证”区块，展示 OOF Acc / F1 / AUC、TP/FN、CV 四联图、固定阈值 0.29 的召回/F1，并把阈值/可靠性图和单次留出四联图收进折叠区作为链路示例；质量门之后按 REVIEW / REJECT / ESCAPE 各列 3 条动作，完整 99 条见 `quality_actions.csv`。`ai/launch.py --reuse` 可只重建看板、不重新调用远程模型；保存诊断的 provider 与当前 provider 不一致时只提示并沿用保存结果。

看板截图：`out/fig/ai_local_aoi.png`。
