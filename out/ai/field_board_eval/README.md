# 板级评估干跑（公开数据，不是现场验收）

用途：验证 `ai/aoi_field_board_eval.py` 能把 ROI 分数聚合成板级指标，并核对与已有 SolDef 板级结果一致。

## 两个干跑

| 数据 | 板数 | 板级标签 | 板级指标（阈值 0.5，max 聚合） | 结论 |
| --- | --- | --- | --- | --- |
| SolDef 元件位置 160×288 | 233 | 116 NG / 117 OK | Acc 75.11%、Recall 76.72%、Spec 73.50%、F1 0.7542、AUC 0.8073 | 有 OK/NG 两类，可估板级特异性；但每板中位 1 ROI，板级≈ROI 级 |
| SolDef 焊点 160×288 | 195 | 195 NG / 0 OK | Recall 97.95%、Spec 不可估、F1 0.9896 | 全部源图都含 NG ROI，不能证明整板误报率/直通率 |

两个干跑都加 `--min-roi 1`，因为 SolDef 的 ROI 数由标注框决定；现场模板仍按每板 ≥5 ROI 设门槛。

## 复现

```bash
python -m ai.aoi_field_board_eval \
  --roi-scores out/ai/public_model/soldef_adapt_component_160/oof.csv \
  --board-col source --threshold 0.5 --aggregate max --min-roi 1 \
  --dataset-name SolDef-component-160 \
  --out out/ai/field_board_eval/soldef_component_160

python -m ai.aoi_field_board_eval \
  --roi-scores out/ai/public_model/soldef_adapt_solder_160/oof.csv \
  --board-col source --threshold 0.5 --aggregate max --min-roi 1 \
  --dataset-name SolDef-solder-160 \
  --out out/ai/field_board_eval/soldef_solder_160
```

现场数据到来后，把 `--roi-scores` 换成 `out/ai/field_eval/field_eval.csv`，加上 `--roi-labels data/field/labels.csv --boards data/field/capture.csv`，去掉 `--board-col` 和 `--min-roi 1` 即可。

## 边界

- 板级分数是 ROI 分数的聚合，不是整板图像端到端模型。
- 板级标签必须由质量工程师确认；脚本不会用模型分数反推标签。
- 公开数据干跑只证明管线可跑通、指标口径一致，不证明现场精度。
