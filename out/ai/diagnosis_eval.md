# AI 诊断评测

- 真实模型调用：4/5 个场景
- 规则回退：1 个
- 瓶颈判断一致：4/4
- 平均延迟：48.7 s
- 总 token：21443

| 场景 | 模式 | 模型瓶颈 | 规则瓶颈 | 一致 | 延迟(s) | tokens |
|---|---|---|---|---|---|---|
| baseline | modelscope | robot_cycle | robot_cycle | 是 | 55.09 | 5722 |
| starved | modelscope | upstream | upstream | 是 | 44.16 | 5284 |
| chatter | modelscope | robot_cycle | robot_cycle | 是 | 42.2 | 4830 |
| fault_storm | modelscope | robot_reliability | robot_reliability | 是 | 53.37 | 5607 |
| estop | rule_fallback | safety_stop | safety_stop | 回退 | - | - |

说明：一致率只统计真实模型返回的场景；回退场景由规则引擎兜底，不计入模型准确率。
