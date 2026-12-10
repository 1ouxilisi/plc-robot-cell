# AOI 质量闭环说明

更新时间：2026-12-10

## 1. 这条闭环到底闭了什么

原来 AOI 只停在“训练指标 + 看板 + 工作簿”，质量结果没有进入 MES 处置。本轮补的是：

```text
OOF 预测（626 条）
  → 质量成本阈值（0.18）
  → PASS / REVIEW / REJECT / ESCAPE
  → MES 质量门对象 AOI-REPLAY-001
  → API /api/v1/aoi/gate、/api/v1/mes、/api/v1/quality
  → 工作簿 MES总览第 18 行、AOI模型第 66 行
```

**没有补的部分**：没有把模型接到真实相机、PLC 或分拣执行器；没有改变 600 s 仿真工单 `WO-DEMO-001` 的 143 件计数。它是一个可审计的离线回放，不是产线闭环。

## 2. 质量成本阈值

脚本：`python -m ai.aoi_quality_policy`，读取 `out/ai/aoi_cv/oof_predictions.csv`，输出 `out/ai/aoi_cv/quality_policy.json`。

假设：

- 成本 = FP + 10 × FN，漏检按 10 倍误报成本计；
- 先满足 Recall(NG) ≥ 85%，再在可行阈值里选成本最低；
- selected 在整份 OOF 概率上全局扫描；cross_fitted 逐折在其余折选阈值、留出折只评一次。

结果：

| 阈值 | TP | TN | FP | FN | Recall(NG) | Precision(NG) | 相对成本 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 固定 0.29 | 47 | 547 | 22 | 10 | 82.46% | 68.12% | 122 |
| 全局扫描 0.18（selected） | 51 | 527 | 42 | 6 | 89.47% | 54.84% | 102 |
| 逐折选阈值（cross_fitted） | 50 | 497 | 72 | 7 | 87.72% | 40.98% | 142 |

全局扫描 0.18 相对 0.29 多拦 4 张 NG、少漏 4 张，代价是多 20 张误报复检；按 10:1 假设，样本内相对成本从 122 降到 102（-16.4%）。

但这个 16.4% 不能当作真实降本：阈值是在同一份 OOF 上选出来的，偏乐观。逐折在其余折选阈值、留出折只评一次，阈值在 0.07–0.19 间跳动，交叉拟合成本 142，比固定 0.29 的 122 高 16.4%（TP50/TN497/FP72/FN7）。所以 0.18 只作为“召回优先”工作点，不声称普适降本。

## 3. 质量门处置

| 决策 | 数量 | 含义 |
| --- | ---: | --- |
| PASS | 527 | TN，放行 |
| REVIEW | 42 | FP，转人工复检 |
| REJECT | 51 | TP，转返修/报废待判 |
| ESCAPE | 6 | FN，漏放 |

派生指标：漏放率 6/57 = 10.53%，误报复检率 42/569 = 7.38%，复检负荷 42/626 = 6.71%。

`/api/v1/aoi/gate` 的 `disposition_plan` 把四类决策映射成 MES 对象：PASS → `quality_lot` 放行入库；REVIEW → `quality_review` 人工复检；REJECT → `quality_action` 返修/报废待判；ESCAPE → `quality_event` 漏放记录并追溯。它是处置计划，不是已经开出的 51 张返修工单。

## 3.1 处置动作台账

`python -m ai.aoi_actions` 把每条非 PASS 的 OOF 预测展开成一条动作：

- 99 条 OPEN：`REVIEW` 42 / `REJECT` 51 / `ESCAPE` 6；
- 字段：`action_id`、`image_id`、`source_path`、`label`、`prob_ng`、`fold`、`decision`、`status`、`priority`、`mes_object`；
- 输出：`out/ai/aoi_cv/quality_actions.json` 与 `quality_actions.csv`；
- API：`GET /api/v1/aoi/actions?decision=REVIEW&limit=100`，可按决策筛选；
- 工作簿：`MES总览!A19:D19` 显示 `99 条 / 42 复检 / 51 返修报废 / 6 漏放`；
- 看板：`out/ai/index.html` 质量门区块下方按 REVIEW / REJECT / ESCAPE 各列 3 条，截图 `out/fig/ai_local_aoi.png`。

动作是**回放台账**：`OPEN` 只是“待人工处理”，没有回写真实 MES、没有触发 PLC 分拣。

## 4. API

```bash
curl -s http://127.0.0.1:8770/api/v1/aoi/gate | python -m json.tool
curl -s http://127.0.0.1:8770/api/v1/mes | python -m json.tool
curl -s http://127.0.0.1:8770/api/v1/quality | python -m json.tool
```

- `/api/v1/aoi/gate`：质量门回放对象，含 `policy`、`decisions`、`quality_lot`、`disposition_plan`、`action_summary`、`actions`、`rates`、`cost`、`boundaries`。
- `/api/v1/aoi/actions?decision=REVIEW`：99 条动作的筛选视图。
- `/api/v1/mes` 与 `/api/v1/summary` 的 `mes` 对象中带 `aoi` 与 `aoi_gate`。
- `/api/v1/quality` 在原质量放行对象上追加 `aoi_gate`。
- 缺 `quality_policy.json` 时返回 `available:false`，不影响其他端点。

`AOI-REPLAY-001` 是独立回放批次，不是 `LOT-DEMO-001`，也不并入 `WO-DEMO-001` 的 143 件。

## 5. 工作簿

- `MES总览!A18:D18`：`AOI 质量门回放`，摘要 `626 检验 / 527 放行 / 42 复检 / 51 拦截 / 6 漏放`。
- `AOI模型!A66`：备注 0.18 阈值、TP51/FP42/FN6/TN527、样本内成本 102 vs 122、交叉拟合成本 142（+16.4%）、离线回放边界。
- `AOI模型` 主体仍是三套主矩阵；质量门是第四个策略视图，不能替代主口径。

## 6. 边界

- 626 条 OOF、57 张 NG；阈值和成本结论不确定性大。
- 成本比 10:1 是演示假设，不是客户质量成本；真实项目要按返修、报废、停线、客诉成本重算。
- TP 的返修/报废比例没有标定，REJECT 只表示“被质量门拦下”。
- 没有真实相机、光照、批次漂移、夹具差异；不能声称产线精度。
- 上产线前至少需要：独立校准集、固定工作点、误报/漏报成本标定、与 PLC 的安全互锁。

## 7. 复现

```bash
python -m ai.aoi_quality_policy
python -m ai.aoi_actions
python -m industry40.run --scenario baseline --serve --port 8770
# 演示视频
out/fig/AOI闭环演示-52s.mp4          # 52 秒无配音快剪
out/fig/AOI质量闭环-3分钟演示.mp4    # 3:00 中文旁白版
python -m pytest tests -q
```

测试中 `test_mes_gateway_endpoints` 覆盖 `/api/v1/aoi`、`/api/v1/aoi/gate`、`/api/v1/mes`、`/api/v1/summary` 与 `/api/v1/quality`。
