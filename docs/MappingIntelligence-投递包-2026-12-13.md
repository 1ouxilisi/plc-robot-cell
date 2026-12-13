# Mapping Intelligence 投递包（2026-12-13）

> 目标：把“PLC × SCARA 设计期仿真”翻译成 **工业软件 AI 中间层 / AI Agent 工程师** 的证据，不是硬塞成 PLC 岗位。
> 主投：**Mapping Intelligence**（罗宇超第二家公司，`hr@mappingintell.ai`）。
> 备选：**云体科技**（MappingSpace ALM，正式岗写“可远程”，但岗位页较旧）。

## 0. 先看结论

Mapping Intelligence 做的事，和你做的项目是同一条链路：

- 他们：把 ALM / PLM / MES / ERP / CRM / WMS 这些老旧工业软件接通，加一层 MCP/Connector，再做 domain-specific agents 和 orchestrator。
- 你：把 PLC / 输送 / 挡停 / 料箱 / 安全互锁 / OEE 这些工业约束接通，做成一个可执行模型、诊断 API、参数台账和决策边界图。

**你能卖的不是“我会 PLC”，而是“我能把工业约束变成可调用的工具，并且用测试证明它不胡说”。**
**你缺的不是 domain，而是企业级 Connector、MCP 生产经验、多租户权限。** 不要装。

## 1. 一分钟岗位匹配卡

| 他们要的 | 你有什么 | 缺口 | 怎么补 |
| --- | --- | --- | --- |
| MCP / Connector：接 API、数据库、UI，做 schema、错误处理、权限 | Python / FastAPI / JSON、诊断 API、参数台账、283 项测试 | 没做过 PLM/MES/ERP 的企业级 Connector；没上过 MCP 生产 | 提出“2 周付费试点：一个只读 Connector + 3 个评测用例” |
| Domain Agent：ALM / PLM / MES 的领域 agent | OEE、节拍、换型、维护、capex 回本的决策模型；四行业复算 | 没在 ALM/PLM 产品里做过 BOM/ECO/需求追溯 | 用“BOM 变更 → 影响分析 → ECO 草稿”做一张 Connector 样例 |
| Orchestrator：多 agent、工具调用、审计 | Agent Skill、工具调用、JSON 证据链、7/7 交付自检 | 没做过多租户/权限/审计 | 先做只读 + 人工确认 + 审计日志的最小闭环 |
| 英语协作 | 6 页英文简报、英文一页、能写技术文档 | 口语需要练 | 面试前练 90 秒英文 pitch |
| 远程 | 你只接受远程 | 他们官网没写死远程 | 第一封邮件就问清“全远程 / 远程+偶尔线下” |

## 2. 中文邮件（主投）

**收件人**：`hr@mappingintell.ai`  
**主题**：`AI Agent 工程师 / 工业软件 AI 中间层 — 6 年 Python/LLM，附 PLC×SCARA 案例`

> 您好，
>
> 我是张鸿鑫，6 年 AI 应用工程经验，方向是把工业约束变成可运行的工具。看到 Mapping Intelligence 在做 ALM/PLM/MES/ERP 的 AI 中间层，这和我过去一年做的项目是同一条链路。
>
> 我做了一个设计期 PLC × SCARA 分拣单元：10 ms 软 PLC 扫描、输送/挡停/料箱/安全互锁、节拍/产能/OEE 一套模型。600 秒 baseline 是 **143 件 / UPH 858 / OEE 94.6%**，**283 项测试、7/7 交付自检**。更重要的是，我把模型输出做成了**诊断 API、参数台账和 156 格决策边界图**：输入三个数，输出“先改哪件事、要不要买第二台”。这跟你们把老旧工业软件接上 Agent、让数据变成决策，是同一种工作。
>
> 我有的：Python、LLM/RAG/QLoRA、Agent Skill、FastAPI/JSON、测试与交付自检；工业 domain 不是包装，是能跑的数字。
> 我缺的：企业级 Connector（PLM/MES/ERP）、MCP 生产经验、多租户权限。这些我没做过，不冒充。给我一个只读接口和两个场景，我可以在两周内做一版 **Connector + 3 个评测用例的付费试点**。
>
> 附件：12 页主线、1 页边界卡、1 页 Connector 样例（假设接口，仅示意）。
> 如果方便，20 分钟我可以把“PLC 到 OEE”的链路讲一遍，也听听你们 1.0 最缺哪块。
>
> 张鸿鑫  
> 电话/微信：[填]  
> 邮箱：[填]  
> GitHub/作品集：[填]

## 3. 英文邮件（同一封，给新加坡/海外团队）

**Subject**：`AI Agent Engineer — industrial middleware | 6 yrs Python/LLM, PLC×SCARA case`

> Hi Mapping Intelligence team,
>
> I’m an AI application engineer focused on turning industrial constraints into tools. Your work on an AI middleware layer for ALM/PLM/MES/ERP is the same chain I’ve been building.
>
> I built a design-stage PLC × SCARA cell: 10 ms soft-PLC scan, conveyor/stop/box/safety interlock, and one `evaluate()` for cycle, capacity, quality and payback. The 600 s baseline is **143 units / UPH 858 / OEE 94.6%**, with **283 tests** and a **7/7 release audit**. I also turned the model into a diagnostic API, a parameter ledger and a **156-cell decision map**: three inputs, then “what to fix first / whether a second cell pays back”.
>
> What I bring: Python, LLM/RAG/QLoRA, Agent Skills, FastAPI/JSON, evaluation-first delivery, and real industrial domain. What I don’t bring: production connectors for PLM/MES/ERP, MCP at enterprise scale, multi-tenant permissions. I won’t pretend otherwise. With one read-only API and two scenarios, I can deliver a connector plus three eval cases in a **two-week paid pilot**.
>
> Attached: 12-page brief, one-page boundary card, one-page connector sample (illustrative, not your API).
> Would a 20-minute walkthrough be useful?
>
> Best,  
> Zhang Hongxin  
> [Phone / WeChat]  
> [Email]  
> [GitHub / portfolio]

## 4. 简历首屏

**中文 headline**

> **工业软件 AI 应用工程师**  
> Python / LLM / RAG / Agent Skill / 诊断 API · 把工业约束变成可调用、可测试的工具

**English headline**

> **Industrial AI Application Engineer**  
> Python · LLM/RAG · Agent Skills · Diagnostic APIs · Evaluation-first delivery

**五条 bullet**

- 设计并实现设计期 **PLC × SCARA** 分拣单元：10 ms 软 PLC 扫描、输送/挡停/料箱/安全互锁；600 秒 baseline **143 件 / UPH 858 / OEE 94.6%**。
- 用同一个 `evaluate()` 统一节拍、产能、质量、投资四笔账；**283 项自动化测试**、**7/7 交付自检**，所有对外数字由 JSON 产物读取。
- 把模型输出做成 **诊断 API + 20 参数台账 + 156 格需求×毛利决策图**：三个输入，输出“先压停机 / 先谈毛利 / 买第二台”的先后顺序。
- 完成 **3C / 汽车 / 食品 / 医药** 四行业复算，识别产能缺口 **181 / 1,081 / 581 / 336**，证明模型可迁移、不是单厂硬编码。
- 具备 LLM / RAG / QLoRA / Agent Skill 实践；用 **225 项工业 4.0 检查**把 AI 层、数据层、看板层纳入同一套验收。

> 不要写“51 个增量”。写“一个单元、三个问题、五个证据”。

## 5. 30 秒自我介绍

**中文**

> 我是张鸿鑫，做 AI 应用工程，重点是把工业约束变成工具。这个案例里，我把一条 PLC × SCARA 分拣单元拆成三个问题：节拍能不能做到、产能划不划算、质量稳不稳。用同一套 `evaluate()` 做参数敏感性、四个行业复算和 156 格决策边界；283 项测试、7/7 自检，所有数字可复现。我能帮团队把“先改哪件事、要不要买第二台”算清楚，而不是只交一份报告。

**English**

> I’m Zhang Hongxin, an AI application engineer focused on turning industrial constraints into tools. In this case, I broke a PLC × SCARA cell into three questions: can we hit the cycle, does capacity pay back, and is quality stable? One `evaluate()` drives sensitivity, cross-industry recompute, and a 156-cell decision map — with 283 tests and a 7/7 release audit. I help teams decide what to fix first and whether a second line pays back, with assumptions made explicit.

## 6. 六个必问问题的答法

**Q1：你没有 PLM/MES/ERP Connector 经验，为什么投？**

> 对，我没做过企业级 Connector。我做过的是工业数据链路：PLC 扫描、传感器/挡停/料箱状态、JSON 产物、诊断 API、参数台账和测试。Connector 的难点不是“会调 API”，是 schema、权限、空结果、超时、重试、审计。我用一个只读接口 + 两个场景，两周做一版 Connector + 3 个评测用例；做不出来你们不用付第二期。

**Q2：你怎么保证 Agent 不胡说？**

> 三条：数字只从工具返回，不让 LLM 生成；每个结论带 `source_id` 和证据链；评测先行，283 项测试和 7/7 自检就是同一套思路。Agent 可以解释，但不能发明数字。

**Q3：你和普通后端有什么区别？**

> 普通后端把 CRUD 做稳；我多做一层“这个数意味着什么”。比如 OEE 94.6% 不是终点，我会继续算：停机压到多少、第二台什么时候回本、哪个行业先崩。我的代码是为决策服务的。

**Q4：你做过多租户/权限吗？**

> 没做过完整的多租户 SaaS。我做过只读 API、参数台账和交付自检，知道权限、审计、错误码该在哪一层。这块我需要你们的代码规范带一下，不会装会。

**Q5：期望薪资？**

> 25–35k 是锚点，按职责、远程方式和合同类型可谈。我更看重能不能把 1.0 做出来；如果前期是付费试点，也可以按项目走。

**Q6：能接受远程/时区吗？**

> 我在中国，只做远程。4–6 小时重叠、异步文档协作没问题；需要固定坐班或频繁线下的岗位我不投。

## 7. 七天动作

- **Day 1**：发中文邮件到 `hr@mappingintell.ai`，附件只发 12 页主线 + 边界卡 + Connector 样例。
- **Day 2**：在脉脉/LinkedIn 找罗宇超或王鹏飞，发一句“已发邮件，附 PLC×SCARA → Connector 样例”，不贴长文。
- **Day 3**：如果没回，发第二封只加一张图：`BOM 变更 → 影响分析 → ECO 草稿` 的工具链。
- **Day 4**：投云体科技（MappingSpace ALM）作为备选；先在招聘页问“是否还在招、是否全远程”。
- **Day 5–7**：如果 Mapping Intelligence 回信，约 20 分钟；只讲“三个数 → 结论 → 边界”，不讲 51 个增量。

## 8. 不要做

- 不要声称“做过 MCP / PLM / MES / ERP 企业级集成”。你没有，装了就死在技术面。
- 不要第一封发 54 页案例、40 文件整包或代码仓库。
- 不要说“我愿意学习”却没有交付物；用“两周付费试点”代替表忠心。
- 不要接受免费试点；只做付费或明确范围的 POC。
- 不要投需要苏州/上海坐班的岗位；第一封就问清远程政策。

## 9. 相关链接

- Mapping Intelligence 官网：https://mappingintell.ai/
- 创始人罗宇超的招聘文章：https://www.eet-china.com/mp/a462360.html
- 云体科技官网：https://www.ytdevops.com/
- 云体科技正式岗（可远程，页面较旧）：https://m.jobui.com/company/17281615/salary/j/pythonhouduankaifa/suzhou/
- 云体科技脉脉招聘帖：https://maimai.cn/article/detail?efid=TSsv-sQjjnNE4hHu8OZlAA&fid=1895406477
