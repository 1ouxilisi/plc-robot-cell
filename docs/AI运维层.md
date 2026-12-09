# AI 运维层：魔搭数据集 × 模型 × API

> 口径：个人自研仿真案例的附加层，不接入真实产线，不声称雇主项目。数据与模型均来自魔搭社区公开资源。

## 1. 解决什么问题

控制层解决“怎么动、怎么停、怎么安全”，AI 层解决“班次数据怎么读、异常根因怎么判、报告怎么自动出”。它只读遥测，不写 PLC，不改变控制逻辑。

数据流：

1. `cell/simulate.py` 导出 `out/scenarios/<scenario>/result.json`（OEE、节拍、故障、力矩）。
2. `ai/telemetry.py` 转成精简快照与告警。
3. `ai/diagnose.py` 优先调用魔搭 Qwen 输出根因/行动 JSON；失败回退 `ai/rules.py`。
4. `ai/report.py` 生成自包含 HTML（图片 base64 内嵌，可离线打开）。
5. `ai/launch.py` 串起场景、诊断、AOI 与本地 HTTP 看板。

## 2. 数据集与模型

| 项 | 值 |
| --- | --- |
| AOI 数据集 | `mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset` |
| 许可 | Apache-2.0 |
| 本地规模 | 1,324 张炉前元件图：OK 662 / NG 662 |
| 文本模型 | `Qwen/Qwen3.5-27B` |
| 视觉模型 | `OpenGVLab/InternVL3_5-241B-A28B` |
| 端点 | `https://api-inference.modelscope.cn/v1/chat/completions` |

数据缓存在 `data/modelscope/aoi/`，不提交仓库；重新下载：

```bash
python -m ai.aoi --download --limit 0
```

## 3. API Key 与鉴权

只接受 `ms-` 开头的 API-Inference Key。解析顺序：

1. 环境变量 `MODELSCOPE_API_KEY`
2. `~/.modelscope/api_key`
3. 项目根 `.modelscope_key`（已 gitignore）

`~/.modelscope/credentials/git_token`、`session` 是 SDK 登录态，调用推理端点会返回 401。仓库不会把登录态当 API Key 使用。

```bash
export MODELSCOPE_API_KEY=ms-xxxxxxxx
python -m ai.launch --scenario fault_storm --aoi 12 --serve
```

没有 Key 时同样能启动，只是模式为 `RULE FALLBACK`：

```bash
python -m ai.launch --scenario starved --no-llm --serve
```

## 4. 诊断输出与规则

模型输出严格 JSON：`summary`、`root_cause`、`evidence[]`、`actions[{priority,action,owner}]`、`severity`、`confidence`。`ai/diagnose.py::validate` 会校验字段、归一化动作、限制置信度到 0–1。

规则回退覆盖五类场景：

- **baseline**：机器人节拍是主约束，保持参数、做场景回归。
- **starved**：来料 4.8–5.8 s > 3.81 s 上料节拍，瓶颈在上游，不要下调机器人速度。
- **chatter**：120 ms 去抖滤除 30 ms 假信号，零误启动。
- **fault_storm**：3% 故障率下可用率被拖累，先做故障码 Top 统计与工件回收。
- **estop**：安全回路正常动作，损失来自 5 s 停机与重启。

## 5. AOI 视觉复核

`ai/aoi.py` 从 OK/NG 各分层抽样，将图像转 base64 调 InternVL，输出 `label/confidence/defect/reason`，计算准确率、NG 精确率/召回率、混淆矩阵。

注意：

- 图像是 105×59 左右的元件裁切图，不是整板图。
- 零样本、小样本，只验证“数据 → 模型 → 指标”链路，不代表工业精度。
- 评估结果写 `out/ai/aoi_eval.json`，不覆盖任何生产结论。

## 6. 启动与验证

```bash
# 规则模式（无 Key）
python -m ai.launch --scenario baseline --refresh

# 真实模型 + AOI + 看板
export MODELSCOPE_API_KEY=ms-xxxxxxxx
python -m ai.launch --scenario fault_storm --aoi 12 --serve --port 8765

# 健康检查
curl -s http://127.0.0.1:8765/healthz
```

测试：

```bash
python -m pytest tests -q       # 38 passed
```

AI 层 8 项测试不触网：用假 transport 验证 Bearer 头、JSON 提取、401 回退、动作归一化、AOI 指标与报告渲染。

## 7. 边界

- 诊断依据是仿真遥测，不是真实传感器数据；规则结论不能替代现场排查。
- 模型调用失败会显式记录 `fallback_reason`，报告不会把规则输出伪装成模型输出。
- Key 不写入仓库、日志和报告；只记录模式、模型名与延迟。
- 量产化需要：真实数据接入、提示词版本管理、人工复核闭环、模型输出审计与成本控制。
