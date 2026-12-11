# AI 运维层：ModelScope / SiliconFlow × 模型 × API

> 口径：个人自研仿真案例的附加层，不接入真实产线，不声称雇主项目。AOI 数据集来自魔搭社区公开资源；推理端点可在 ModelScope 与 SiliconFlow 之间切换。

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
| 本地规模 | 626 张唯一炉前图（569 OK / 57 NG）；旧 `炉前AOI_OK` / `炉前AOI_NG` 目录同图异标，已按真实 NG 哈希修复并去重 |
| 文本模型 | `Qwen/Qwen3.5-27B` |
| 视觉主模型 | `OpenGVLab/InternVL3_5-241B-A28B`（实测 401） |
| 视觉回退 | `Qwen/Qwen3.5-122B-A10B` |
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
python -m ai.launch --scenario fault_storm --aoi 24 --serve
```

没有 Key 时同样能启动，只是模式为 `RULE MODE`：

```bash
python -m ai.launch --scenario starved --no-llm --serve
```

## 3.1 硅基流动（可选）

硅基流动提供 OpenAI 兼容端点，默认 `https://api.siliconflow.cn/v1`。本项目文本诊断用 `Qwen/Qwen3.5-27B`，AOI 用专用视觉模型 `Qwen/Qwen3-VL-32B-Instruct`；两个模型的测速与结果分开记录。

Key 解析顺序：

1. 环境变量 `SILICONFLOW_API_KEY`
2. `~/.siliconflow/api_key`
3. 项目根 `.siliconflow_key`（已 gitignore）

不要把 Key 贴在聊天、命令行参数或报告里。推荐：

```bash
mkdir -p ~/.siliconflow && chmod 700 ~/.siliconflow
printf '%s' '你的 SiliconFlow Key' > ~/.siliconflow/api_key
chmod 600 ~/.siliconflow/api_key

python -m ai.launch --provider siliconflow --scenario baseline --aoi 24 --serve
```

也可以设置 `AI_PROVIDER=siliconflow` 作为默认；`--provider modelscope` 可随时切回魔搭。看板在真实返回时显示 `SILICONFLOW LIVE`，调用失败则显示 `MODEL FALLBACK` 并记录原因。没有 Key 时是 `RULE MODE`，不会把规则输出标成模型输出。

当前状态（2026-12-10）：曾用真实 SiliconFlow Key 跑通 baseline + 24 张 AOI，文本诊断 28.1 s、瓶颈 `robot_cycle` 与规则一致。但 AOI 抽样目录当时存在同图异标，66.7% / 70.8% 等精度数字已作废，只保留“双 provider 真实调用”记录；修正标签后的远程零样本见第 5 节。

补充对照：同一套旧抽样下 `Qwen/Qwen3.5-27B` 的 58.3% 同样受标签重复影响，不再作为模型选型依据。AOI 仍默认专用视觉模型，但精度需用修正标签重跑后再比较。

## 4. 诊断输出与规则

模型输出严格 JSON：`summary`、`root_cause`、`evidence[]`、`bottleneck`、`actions[{priority,action,owner}]`、`severity`、`confidence`。`bottleneck` 取 `upstream / robot_cycle / robot_reliability / quality / safety_stop / balanced`，由 `ai/diagnose.py::validate` 校验；中文别名会归一化，非法值触发规则回退。

规则回退覆盖五类场景：

- **baseline**：机器人节拍是主约束，保持参数、做场景回归。
- **starved**：来料 4.8–5.8 s > 3.81 s 上料节拍，瓶颈在上游，不要下调机器人速度。
- **chatter**：120 ms 去抖滤除 30 ms 假信号，零误启动。
- **fault_storm**：3% 故障率下可用率被拖累，先做故障码 Top 统计与工件回收。
- **estop**：安全回路正常动作，损失来自 5 s 停机与重启。

## 5. AOI 视觉复核

`ai/aoi.py` 先按真实 NG 图哈希重建标签并去重，再从 OK/NG 分层抽样；把 105×59 元件图放大到 420×236 并轻提对比度，转 base64 调视觉模型，输出 `label/confidence/defect/reason`，计算准确率、NG 精确率/召回率、混淆矩阵。

修正标签后的实测（2026-12-10，24 张抽样，OK/NG 各 12）：

- `InternVL3_5-241B-A28B` 返回 `HTTP 401 user token expired`，自动回退 `Qwen/Qwen3.5-122B-A10B`。
- 20 张成功、4 张因 429 限流失败；准确率 60.0%，NG 召回 100%，NG 精确率 55.6%；混淆矩阵 TP 10 / TN 2 / FP 8 / FN 0。
- 结论：高召回、低精确，适合“先筛后人工复判”，不能替代 AOI 设备或作为验收指标。
- 旧的 24 张 70.8% / 66.7% 指标因两个标签目录是同一批图而作废，不应再引用。
- 图像小、缺陷细微，零样本结果波动大；要上产线需更高分辨率图和监督微调/缺陷标注。

评估结果写 `out/ai/aoi_eval.json`；旧口径存档为 `out/ai/aoi_eval_invalid_duplicated_labels.json`，不覆盖任何生产结论。

本地 CPU 二分类（ResNet18，626 张唯一图）已接入看板：`out/ai/index.html` 在远程 VLM 区之后显示“本地 AOI 二分类 · CPU 训练 · 5 折交叉验证”，主指标为 5 折 OOF Acc 94.6%、F1(NG) 0.712、AUC 0.966（TP 42 / FN 15），并展示 CV 四联图；单次留出 94 张（8 NG）Acc 96.8%、F1(NG) 0.769 收在折叠区，仅作链路示例；交叉拟合固定阈值 0.29 时 OOF Recall(NG) 80.7%、F1 0.724、Precision 65.7%，适合先筛后人工复判；质量门下方按 REVIEW / REJECT / ESCAPE 各列 3 条动作，完整 99 条在 `quality_actions.csv` 与 `/api/v1/aoi/actions`。口径仍是链路验证，不是产线精度。截图见 `out/fig/ai_local_aoi.png`。

## 5.1 诊断评测与一致性守卫

只看模型“说得像不像”不够，还要能验证方向对不对。`ai/diagnose.py` 让模型显式输出 `bottleneck`，再与遥测快照里的规则瓶颈比较：

- **一致**：看板显示绿色“模型瓶颈 · 与规则引擎一致”。
- **不一致**：显示红色“模型/规则不一致，建议人工复核”，并在 JSON 写入 `guardrail=review` 与 `guardrail_note`；不直接采信模型结论。
- **规则回退**：显示灰色“规则模式”，不把回退包装成模型判断。

`python -m ai.eval_diagnosis --write` 统计 5 个场景的真实调用、回退、瓶颈一致率、延迟与 token，输出 `out/ai/diagnosis_eval.json` 和 `.md`。当前结果：4/5 真实调用，4/4 瓶颈一致，1 次网络中断回退，平均 48.7 s、21,443 tokens。

## 6. 启动与验证

```bash
# 规则模式（无 Key）
python -m ai.launch --scenario baseline --refresh

# 真实模型 + AOI + 看板
export MODELSCOPE_API_KEY=ms-xxxxxxxx
python -m ai.launch --scenario fault_storm --aoi 24 --serve --port 8765

# 健康检查
curl -s http://127.0.0.1:8765/healthz
```

测试：

```bash
python -m pytest tests -q       # 159 passed（原 53 + 工业 4.0 101 + AOI 板级 3 + AOI CV 2）
```

AI 层 14 项测试不触网：用假 transport 验证 Bearer 头、ModelScope/SiliconFlow 端点与模型字段、JSON 提取、401 回退、网络中断包装、动作归一化、瓶颈校验与一致性守卫、AOI 指标与报告渲染。

## 6.1 实测记录

- 文本诊断：baseline / starved / chatter / fault_storm 四个场景由 `Qwen/Qwen3.5-27B` 成功返回，延迟 42–55 s；estop 场景遇到 `RemoteDisconnected`，自动回退规则引擎，报告标注 `MODEL FALLBACK`。
- 视觉：主模型 401 后回退 `Qwen/Qwen3.5-122B-A10B`；修正标签后 24 张抽样 20 张成功，准确率 60.0%、NG 召回 100%；旧 70.8% / 66.7% 因标签重复作废。
- Key 存放在 `~/.modelscope/api_key`（权限 600），不进入仓库、日志或报告。

## 7. 边界

- 诊断依据是仿真遥测，不是真实传感器数据；规则结论不能替代现场排查。
- 模型调用失败会显式记录 `fallback_reason`，报告不会把规则输出伪装成模型输出。
- Key 不写入仓库、日志和报告；只记录模式、模型名与延迟。
- 量产化需要：真实数据接入、提示词版本管理、人工复核闭环、模型输出审计与成本控制。
