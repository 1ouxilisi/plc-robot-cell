# 炉前 AOI 本地训练（CPU 可跑）

这是本项目 AI 层新增的**本地二分类训练链路**，用真实 NG 清单修复标签后，在 CPU 上训练 MobileNetV3-Small，输出可复现的模型、ONNX 与指标。它不替代原有远程 VLM 零样本评估，也不代表产线精度。

## 1. 为什么先修标签

本地 `data/modelscope/aoi` 下有两个目录：

- `炉前AOI_OK/炉前/*.jpg`：662 张
- `炉前AOI_NG/炉前/*.jpg`：662 张

审计发现两者是**同一批图**：662 个文件名全部重叠，662 对文件 SHA-256 完全相同，另有 36 张同哈希重复图。直接按目录名训练，等于把同一张图同时标成 OK 和 NG，准确率没有意义。

数据集原始仓库里另有 `炉前NG图片/炉前NG/*.jpg` 的**真实 NG 清单**（64 个文件）。本链路以它的 SHA-256 为准重建标签：

- 与 NG 图同哈希的混合图 → `NG`
- 其余混合图 → `OK`
- 按 SHA-256 去重，保留一张；避免同一张图跨 train/val/test

结果：**626 张唯一图 = 569 OK + 57 NG**，移除 36 张重复图。

## 2. 数据划分

| 集合 | OK | NG | 合计 |
| --- | ---: | ---: | ---: |
| train | 398 | 40 | 438 |
| val | 85 | 9 | 94 |
| test | 86 | 8 | 94 |

分层抽样，seed=7；划分按 SHA-256 去重后的唯一图进行。验证集和测试集不参与训练，测试集只在最后评估一次。

## 3. 训练配置

| 项 | 值 |
| --- | --- |
| 设备 | CPU（`torch 2.15.0+cpu`） |
| 模型 | MobileNetV3-Small，ImageNet 预训练 |
| 输入 | 128×224（贴近原图 105×59 的宽高比） |
| 损失 | CrossEntropy，类别权重 balanced（NG 约 5.48×） |
| 优化器 | AdamW，lr=3e-4，weight_decay=1e-4 |
| 调度 | CosineAnnealingLR |
| 轮数 | 最多 20，验证集 F1(NG) 连续 8 轮不升则早停 |
| 最佳轮 | 第 10 轮 |
| 阈值 | 验证集 F1 平台内取最低阈值，偏向召回；本次 0.37 |
| 实际耗时 | 约 99 s（438 张训练集，4 线程） |

## 4. 结果

验证集（9 张 NG）：

| 指标 | @0.50 | @0.37（选用） |
| --- | ---: | ---: |
| Accuracy | 96.8% | 96.8% |
| Precision(NG) | 100% | 100% |
| Recall(NG) | 66.7% | 66.7% |
| F1(NG) | 0.800 | 0.800 |
| Balanced Acc | 83.3% | 83.3% |
| AUC | 0.960 | 0.960 |

测试集（8 张 NG，只评估一次）：

| 指标 | @0.50 | @0.37（选用） |
| --- | ---: | ---: |
| Accuracy | 93.6% | **95.7%** |
| Precision(NG) | 66.7% | **75.0%** |
| Recall(NG) | 50.0% | **75.0%** |
| F1(NG) | 0.571 | **0.750** |
| Balanced Acc | 73.8% | **86.3%** |
| AUC | 0.939 | 0.939 |

选用阈值下的混淆矩阵：TP=6、TN=84、FP=2、FN=2。

> 注意：测试集只有 8 张 NG，单个样本就能让召回率跳 12.5 个百分点。上面的 95.7% / F1 0.75 只说明“标签修复 + CPU 训练 + ONNX 导出”这条链路能跑通，不能当成产线精度，也不能外推到完整 52 万张炉前 AOI。

## 5. 复现命令

依赖：CPU 版 `torch`、`torchvision`、`onnx`、`onnxruntime`；当前云主机已装 `torch 2.15.0+cpu` / `torchvision 0.29.2+cpu`，无需 CUDA。

先取真实 NG 清单（只下载 65 个条目，约几 MB，不会拉 32 TB 全量数据）：

```bash
python -c "from modelscope.hub.snapshot_download import dataset_snapshot_download as d; \
d('mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset', \
  allow_patterns=['炉前NG图片/**'], local_dir='data/modelscope/aoi_ng')"
```

只生成清单、不训练：

```bash
python -m ai.aoi_train --manifest-only
```

CPU 完整训练：

```bash
python -m ai.aoi_train --epochs 20 --patience 8
```

有 CUDA 的机器把设备换掉即可，其余参数不变：

```bash
python -m ai.aoi_train --device cuda --epochs 20 --patience 8
```

生成训练报告图：

```bash
python viz/aoi_training.py
```

## 6. 产物

| 文件 | 说明 |
| --- | --- |
| `out/ai/aoi_train/manifest.csv` | 626 张唯一图的路径、标签、划分、SHA-256 前缀、尺寸、重复数 |
| `out/ai/aoi_train/data_audit.json` | 旧 OK/NG 目录同图异标的审计证据（662 对同名同哈希） |
| `out/ai/aoi_train/model.pt` | PyTorch checkpoint（state_dict、类别、输入尺寸、验证指标） |
| `out/ai/aoi_train/model.onnx` | ONNX，输入 `input` [N,3,128,224]，输出 `logits` [N,2] |
| `out/ai/aoi_train/metrics.json` | 数据统计、训练配置、验证/测试指标、阈值、备注 |
| `out/ai/aoi_train/training_history.json` | 每轮 loss、验证指标、耗时 |
| `out/ai/aoi_train/threshold_sweep_val.json` | 验证集 0.05–0.95 阈值扫描 |
| `out/ai/aoi_train/predictions_test.json` | 测试集逐图概率与选用阈值下的预测 |
| `out/ai/aoi_train/training_report.png` | 损失、验证曲线、阈值扫描、混淆矩阵四联图 |

## 7. ONNX 推理示例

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
print("NG" if prob_ng >= 0.37 else "OK", round(prob_ng, 3))
```

## 8. 边界与下一步

- 当前只做 **OK/NG 二分类**，不做缺件、偏移、立碑等缺陷细分；多缺陷分类需要额外标签。
- 本地只有 57 张唯一 NG，且验证/测试各不到 10 张 NG；单次指标方差很大。
- 没有做 5 折交叉验证、阈值置信区间、温度校准或产线复测。
- 下一步优先级：补更多真实 NG（或使用完整数据集）> 5 折交叉验证 > 缺陷多分类 > 与 `ai/aoi.py` 的远程 VLM 做一致性对比。

## 9. 看板集成

`ai/report.py` 会读取 `out/ai/aoi_train/metrics.json`，在 `out/ai/index.html` 的远程 VLM 区之后追加“本地 AOI 二分类 · CPU 训练”区块，展示 Acc、F1(NG)、AUC、测试样本数、训练报告四联图与口径说明。`ai/launch.py --reuse` 可只重建看板、不重新调用远程模型。

截图：`out/fig/ai_local_aoi.png`。
