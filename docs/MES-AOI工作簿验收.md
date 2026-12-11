# MES × AOI 工作簿验收说明

更新时间：2026-12-10

## 1. 工作簿结构

`out/industry40/MES运营分析.xlsx` 共 **11 个工作表**：

`MES总览`、`工单`、`物料呼叫`、`库存齐套`、`质量放行`、`班次KPI`、`APS排产`、`OEE损失`、`ISA95`、`口径与校验`、`AOI模型`。

`MES总览!A17:D17` 是 AOI 模型摘要行，`B17` 用公式引用 `AOI模型!B6` 与 `B9`，当前显示 `94.6% / 0.712`。

`MES总览!A18:D18` 是 AOI 质量门摘要行：`626 检验 / 527 放行 / 42 复检 / 51 拦截 / 6 漏放`。

`MES总览!A19:D19` 是处置清单摘要：`99 条 / 42 复检 / 51 返修报废 / 6 漏放`，状态 `OPEN`。

## 2. AOI 模型页的三套混淆矩阵

这三个矩阵使用不同阈值，不能互相替代：

| 口径 | 阈值 | TP | TN | FP | FN | 页面位置 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 核心指标 / 矩阵 | 每折验证阈值（0.28–0.46） | 42 | 550 | 19 | 15 | `AOI模型!B6:B13`、`B38:C42` |
| 交叉拟合 | 每折只用其余折选阈值（0.29 等） | 46 | 545 | 24 | 11 | `AOI模型!B18:B25` |
| 默认 0.5 对照 | 全局 0.5 | 35 | 555 | 14 | 22 | 第 65 行口径说明 |

对外主口径是逐折阈值下的 5 折 OOF；交叉拟合用于检验“固定阈值是否可行”；默认 0.5 只作对照，不作为交付指标。

## 2.1 质量门回放（策略视图）

`AOI模型!A66` 记录质量门策略：阈值 0.18，TP51 / FP42 / FN6 / TN527；全局扫描样本内成本 102 vs 固定 0.29 的 122（-16.4%），但交叉拟合成本 142（+16.4%），不声称普适降本。

`out/ai/aoi_cv/quality_actions.csv` 是 99 条 OPEN 动作台账；API `/api/v1/aoi/actions?decision=REVIEW` 可筛。

它是**第四个策略视图**，不是第四套主矩阵：口径为 626 条 OOF 概率的全局回放，成本比 10:1；不并入 `WO-DEMO-001` 的 143 件。处置为 PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6，对应 `AOI-REPLAY-001` 独立回放批次。

## 3. 在线版与打印版

- 飞书在线表用于查看、编辑和协作，单元格回读检查的是内容与显示，不是打印分页。
- 飞书导出的 xlsx 不保留本地工作簿的打印区域和 fit-to-page 设置；直接转 PDF 会按宽表分页，不能当作打印验收版。
- 打印、归档使用 `docs/案例说明.pdf`（28 页，含订单换型、部分 WIP、双资源、拆批、开销、配置、良品口径与排产鲁棒性与交期缓冲页截图）或本地 `out/industry40/MES运营分析.xlsx`（已设置打印区域与缩放）。

## 4. 快速验收

1. 本地工作簿 sheet 数为 11，最后一张为 `AOI模型`。
2. `AOI模型!B6` 为 `0.9457`，`B9` 为 `0.7119`，`B13` 为 `TP 42 / TN 550 / FP 19 / FN 15`。
3. `AOI模型!E38:E42` 公式计算结果为 Precision 0.6885、Recall 0.7368、Specificity 0.9666、Accuracy 0.9457、F1 0.7119。
4. `MES总览!B17` 显示 `94.6% / 0.712`，`A18:D18` 显示质量门 626 / 527 / 42 / 51 / 6，`A19:D19` 显示 99 条 OPEN。
5. `AOI模型!A66` 有质量门策略说明，`A66:J66` 已合并。
6. `python -m ai.aoi_actions` 生成 `quality_actions.csv/json`；当前 99 条，`matches_gate=true`。
7. `python -m pytest tests -q` 为 **151 passed**；其中 `test_mes_workbook_export` 覆盖 11 表分支，`test_mes_gateway_endpoints` 覆盖 AOI API、质量门与动作清单。

## 5. API

- `GET /api/v1/aoi`：返回 AOI 模型卡，含 `dataset`、`oof`、`bootstrap_95ci`、`threshold_policy` 与 `boundaries`。
- `GET /api/v1/aoi/gate`：返回质量门回放，含 `policy`、`decisions`、`quality_lot`、`rates`、`cost` 与 `boundaries`。
- `GET /api/v1/mes` 与 `GET /api/v1/summary` 的 `mes` 对象内含 `aoi` 和 `aoi_gate`；`GET /api/v1/quality` 也追加 `aoi_gate`。
- 缺指标文件或质量策略文件时返回 `available:false`，不阻塞 MES 其他端点。
- 模型卡不返回原始图像或逐图预测，避免把测试集路径暴露到网络。

## 6. 边界

AOI 只有 626 张唯一图、57 张 NG，5 折每折测试 11–12 张 NG；Bootstrap CI 较宽，Brier/ECE 未做温度校准。所有指标是 CPU 仿真/公开数据集结果，不是产线精度承诺。
