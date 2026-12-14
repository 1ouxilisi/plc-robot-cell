# PLC × SCARA 柔性分拣单元（仿真案例 · 工业 4.0 升级版 · 实时数据平面 + 有限产能订单换型 + 跨班滚动 + 部分 WIP 事件重排 + 双资源并行 + 人员班次交接 + 班中急单 + 急单故障恢复 + 共因故障 + 共因范围 + 恢复矩阵 + 拆批恢复 + 拆批开销 + 配置拐点）

一个可以完整跑起来的工业自动化案例：**软 PLC 控制程序 + SCARA 机器人运动控制 + 输送/挡停/料箱单元仿真 + 节拍与 OEE 验收 + 工业 4.0 数据/信息层**。核心逻辑只用 Python 标准库，10 ms 扫描周期，51 个增量、283 项自动化测试，5 个验收场景，附 36 秒演示视频、AI 运维层（魔搭 / 硅基流动）与只读数字孪生看板/API。

> **第一次看，先读 `docs/主线版.pdf`（12 页）**：三个问题——节拍能不能做到、产能划不划算、质量稳不稳；要证据再翻 54 页附录 `docs/案例说明.pdf`；换厂看 2 页 `docs/换厂复算.pdf`；发出去前看 1 页 `docs/交付自检.pdf`；对外看 6 页 `docs/Executive-Brief-EN.pdf`；**要投岗位，先看 4 页 `docs/项目升级-v52-投递版.pdf`**：三条岗位线、各自缺什么、怎么补；**要做工业交付，先看 10 页 `docs/工业交付升级-v56.pdf`**：readiness、数据门、FAT/SAT、安全 gap、RACI、SLA/SOW、仿真演练。
>
> 定位：个人自研的仿真案例，用于展示 PLC 程序设计与机器人集成能力。不是企业交付项目，不声称任何雇主或产线经历；所有指标由本仓库代码在普通笔记本上复现。
>
> AOI 线采用 **C 方案**：公开数据复现 + 域差分析 + 现场采集协议；不声称产线 AOI 落地。作品集口径见 `docs/AOI线-C方案收口.md`。

## 评审入口（约 7 分钟）

| 顺序 | 文件 | 时间 | 看什么 |
| --- | --- | --- | --- |
| 1 | `docs/边界与验证.pdf` | 1 分钟 | 先看边界：证明什么、不证明什么、商业状态 |
| 2 | `docs/主线版.pdf` | 3 分钟 | 三个问题、三个动作：节拍、产能、质量 |
| 3 | `out/industry40/decision_map.html` | 1 分钟 | 需求×毛利 156 格，结论在哪一格翻 |
| 4 | `docs/换厂复算.pdf` | 1 分钟 | 四个行业，结论会翻、规则不变 |
| 5 | `out/industry40/api.html` | 1 分钟 | 用你的三个数跑一遍 |

> 54 页附录是证据库，不是入口；要抠数再翻 `docs/案例说明.pdf`。

## 投递入口（v52 · 2026-12-13）

> v52 不改仿真逻辑，只补三张岗位证据卡：A Emulate3D 迁移、B Agent 评测、C Connector 权限。

| 岗位线 | 代表岗位 | 先看 | 用途 |
| --- | --- | --- | --- |
| 工业仿真 / 数字孪生 | BairesDev — Controls Automation Engineer (Emulate3D) | `docs/项目升级-v52-投递版.pdf` 第 2 页 | 第一附件；技术面讲 10 分钟 |
| 工业 AI / Agent | Bjak — Applied AI Engineer；Mapping Intelligence | 第 3–4 页 | B 线简历；技术面 demo |
| Python 后端 / AI 平台 | 云体科技；BairesDev — Senior GenAI | 第 1、3 页 | 简历 bullet；作品集附件 |

> 三条线不要同时全速；选一条主投，另外两条每周各花 1 小时跟进。

## 工业交付升级（v56 · 2026-12-13）

> v56 把“等客户给数”也删掉：用 7 天仿真遥测 + 9 类缺陷注入，把接入→质量门→诊断→复算整条链路先跑一遍。现场仍不承接。

| 模块 | 解决什么问题 | 入口 |
| --- | --- | --- |
| readiness | 13 维：5 有证据、6 部分、0 缺口、2 不承接；结构分 72.7/100 | `out/delivery/readiness/readiness.json` |
| data_intake | 客户 CSV/JSON 先过 schema、时间戳、重复、单位、缺失、异常六道门 | `python -m industrial_delivery.data_intake --csv plant.csv` |
| fat_sat | 6 个 FAT 用例、判据、证据、punch list；实际值直接读场景产物 | `out/delivery/fat_sat/fat_sat.json` |
| safety_gap | 安全生命周期 8 阶段；明确不能声称 PL/SIL | `out/delivery/safety_gap/safety_gap.json` |
| traceability | 22 条：20 在范围（11 有证据 / 9 部分 / 0 无证据），2 不承接(SAT/认证)；覆盖 55% | `out/delivery/traceability/traceability.json` |
| om_support | SLA 三档（全远程）、P1–P4、8 类备件、远程只读边界、PM 与移交 | `out/delivery/om/om_support.json` |
| commercial | SOW 12 条、4 种计价、3 个付款节点（40/30/30）、变更单、责任上限 | `out/delivery/commercial/commercial.json` |
| drill | 仿真 7 天 5.3 万行、注入 9 类缺陷；门禁 9/9 检出、685 行拦截 | `python -m diagnostic_sprint.plant_sim` |
| 零数据 | `--simulate` 按三数生成匹配节拍的数据：4,800 产能有余 / 5,200 压停机 / 5,600 第二台 | `python -m diagnostic_sprint --case ... --simulate` |
| RACI | 远程交付边界：现场安装/点检/SAT 归客户或第三方，我方不派人到场 | `docs/工业交付升级-v56.pdf` 第 7 页 |
| pack | 一条命令跑完以上模块，输出 `pack.json` / `pack.html` | `python -m industrial_delivery.pack` |

> 交付包测试：`python -m pytest tests_delivery -q`，32 项；不计入原 283 项核心测试。  
> 边界：**远程交付、不含现场**；SAT 与 PL/SIL 认证不承接；验收为邮件确认或付款；SLA/SOW 是模板，不是已签合同。

## 诊断 sprint 交付包（v55.1 · 2026-12-13）

> 把 8k–15k 的诊断 sprint 做成成品：客户给三数 + 一周数据，当天能出一页结论、一页数据报告、可复算脚本。

| 文件 | 内容 |
| --- | --- |
| `诊断结论-<代号>.pdf` | 1 页：三数、结论、四条杠杆、敏感性、30 天动作、边界 |
| `数据质量报告-<代号>.pdf` | 1 页：六道门、拒绝行、需客户确认的三件事 |
| `计算轨迹-<代号>.json` | 全量中间值，任何一项可对 |
| `recompute-<代号>.py` | 独立脚本，不依赖本仓库，对方自己跑；不一致退出码 1 |
| `交付说明-<代号>.md` | 五个文件怎么用、怎么验、边界 |

```bash
python -m diagnostic_sprint --init-demo --out out/sprint/DEMO-01   # 演示包
python -m diagnostic_sprint --template my-case.json                # 客户 case 模板
python -m diagnostic_sprint --case my-case.json --csv data.csv --out out/my
```

> 客户代号用匿名编号（DEMO-01 形态），不写公司真名；结论只基于客户提供的数据，不替代现场核实。

## 增量编号

对外只引用稳定编号 `INC-xx`；`6.x` 只是所在文档的章节号，不是两个版本。

| 稳定 ID | 工业 4.0 说明 | 案例说明 | 主题 |
| --- | --- | --- | --- |
| INC-46 | 6.46 | 6.51 | 英文简报 |
| INC-47 | 6.47 | 6.52 | 诊断 API |
| INC-48 | 6.48 | 6.53 | 多交接窗 |
| INC-49 | 6.49 | 6.54 | 参数台账 |
| INC-50 | 6.50 | 6.55 | 决策边界图 |

## 快速开始

```bash
cd plc-robot-cell
python -m pytest tests -q                 # 283 项测试（85 + 实时数据平面 3 + 订单换型 8 + 事件重排 5 + 双资源并行 4 + 人员班次 3 + 急单插入 3 + 急单故障 4 + 共因故障 4 + 共因范围 4 + 恢复矩阵 4 + 拆批恢复 4 + 拆批开销 4 + 配置拐点 4 + 良品口径 4 + 排产鲁棒性 4 + 交期缓冲 4 + 交期承诺卡 4 + 插单代价卡 4 + 来料承诺 4 + 返修清尾 4 + 维护窗口 4 + 物料数量 4 + 质量门人工产能 4 + TEEP/计划停机 4 + 产品组合产能 4 + 验收证据长度 4 + 释放策略 4 + 产能投资回收 4 + 最小批量 4 + 损失回收顺序 4 + 数据新鲜度 4 + 在制暴露 4 + 经营决策总控台 4 + 交互版总控台 4 + 远程诊断入口 4 + 3 分钟总览页 4 + PM 周期优化 4 + 班次模式 4 + 来料抽检 4 + 换型学习曲线 4 + 多能工矩阵 4 + 主线版 4 + 换厂复算 4 + 交付自检 4 + 英文简报 4 + 诊断 API 4 + 多交接窗 4 + 参数台账 4 + 决策边界图 4）
python -m pytest tests_delivery -q         # 16 项工业交付包测试（不计入 283）
python -m industrial_delivery.pack        # 一条命令：7 个模块 + pack.json/html
python -m industrial_delivery.readiness   # 13 维交付 readiness
python -m industrial_delivery.data_intake # 六道数据质量门（默认样例）
python -m industrial_delivery.fat_sat     # 6 个 FAT/SAT 用例
python -m industrial_delivery.safety_gap  # 8 阶段安全 gap
python -m industrial_delivery.traceability # 22 条需求追溯
python -m industrial_delivery.om_support   # SLA / 备件 / 移交
python -m industrial_delivery.commercial   # SOW / 付款 / 变更
python -m diagnostic_sprint --init-demo --out out/sprint/DEMO-01  # 诊断 sprint 成品包
python analysis/run_scenarios.py          # 跑 5 个验收场景，约 15 s
python -m industry40.run --scenario baseline --serve   # 工业 4.0 看板/API：http://127.0.0.1:8770/
python -m industry40.live_replay --scenario baseline --speed 10 --hold 30  # 实时数据平面：600 s 回放约 60 s
python -m industry40.order_run --scenario baseline   # 订单驱动换型：4 单/5,100 件，14 min 换型/0 延期/384 min 产能
python -m industry40.order_run --scenario baseline --shifts 2   # 两班滚动：当前到料 1 单延 139.7 min
python -m industry40.order_run_parallel --operators 1           # 双资源并行：当前物料 0 改善，预齐套省 184 min
python -m industry40.staffing --handover-at 240 --handover-min 10   # 班中交接：单资源 1 单延 4.0 min，双资源 0
python -m industry40.staffing --handover-at 120,240,360             # 三交接窗：单资源末单 409.7、延 14.0；双资源 205.6
python -m industry40.rush_order                               # 班中急单：单资源 1 单延 25.5 min，双资源 0
python -m industry40.rush_disruption                          # 急单 + CELL-01 停 25 min：固定派工延 15.6 min，改派 0
python -m industry40.common_cause                             # 共因两台同停 25 min：固定延 15.6，改派更差 22.1，预留 0
python -m industry40.common_scope                             # 同一停机窗：网络/电源打两台，夹具只打 PLATE-01
python -m industry40.recovery_matrix                          # 范围×动作矩阵：资源范围预留保交期/固定保节拍，夹具固定最优
python -m industry40.split_recovery                           # 第四动作拆批：资源范围末单 233.2/238.2 min，保交期仍要预留
python -m industry40.split_overhead                           # 拆批开销：默认4min/批后网络勉强、电源不划算、夹具不要拆
python -m industry40.ctp_quote --qty 450 --due 540             # 交期承诺：540只有57.6%，90%要报610
python -m industry40.insertion_cost                            # 插单代价：due480保新单或保既有，二选一
python -m industry40.material_promise                          # 来料承诺：提前到220min准时仅68.4%，仍<90%
python -m industry40.rework_promise                            # 返修清尾：4min/件110件需440min，超单班56min
python -m industry40.maintenance_window                        # 维护窗口：30min插0-240延24min，插294后0延但班后25.7min
python -m industry40.material_quantity                         # 数量门：BOM1200安全库存降到82，保200需1318
python -m industry40.config_scan                              # 配置拐点：当前5,100件单台396.6min，换型压到5min即单台可行
python -m industry40.reschedule --freeze-after WO-DEMO-002 --event-at 100 --downtime 30 --overtime 70  # 部分 WIP 故障后重排
python -m industry40.opcua_server --scenario baseline --port 4840   # 静态 OPC UA 快照
python -m industry40.mqtt_publisher --scenario baseline --dry-run    # 104 条 MQTT 消息
python viz/diagrams.py                    # 生成架构图/梯形图/时序图/曲线
python viz/animate.py                     # 渲染 36 s 演示视频（约 1 min）
python docs/build_pdf.py                  # 生成 54 页案例说明 PDF
python docs/build_one_pager.py            # 生成英文一页案例卡
python -m industry40.diagnostic_api       # 诊断 API 卡 + OpenAPI：GET /api/v1/diagnose?demand=5500&margin=2&setup=8
python -m industry40.staffing_windows     # 1/2/3 次交接对比卡
python -m industry40.parameter_ledger     # 20 个参数的来源、用途与敏感边界
python -m industry40.decision_map         # 需求×毛利 156 格：哪格压停机、哪格买第二台
python safety/assessment.py               # 安全功能评估（PL/响应时间）

# AI 运维层（可选）：魔搭 ms- Key 或硅基流动 Key，无 Key 自动规则回退
export MODELSCOPE_API_KEY=ms-xxxxxxxx
python -m ai.launch --scenario baseline --aoi 24 --serve   # http://127.0.0.1:8765/
python -m ai.launch --scenario baseline --no-llm           # 强制规则模式
python -m ai.aoi_train --arch resnet18 --epochs 12 --patience 4  # 本地 AOI 二分类，CPU 约 3 min
python -m ai.aoi_cv --folds 5 --arch resnet18 --epochs 12 --patience 4 --bootstrap 1000  # 5 折 CV，约 10 min
python -m ai.aoi_threshold                                          # 阈值/可靠性诊断，秒级
python -m ai.aoi_quality_policy                                     # 质量成本阈值，秒级
python -m ai.aoi_actions                                            # 处置清单 CSV/JSON，秒级
```

只依赖 Python 3.12；核心仿真与 Modbus/HMI 只用标准库，绘图需要 `matplotlib`，PDF 需要 `reportlab`；协议层可选 `asyncua`（OPC UA server）与 `paho-mqtt`（MQTT 发布器）。

## 单元与工艺

- 输送带 300 mm/s，挡停销定位，光电 PE1 检测到位；A 箱合格品、B 箱返修品，每箱 36 件。
- SCARA：L1=350 mm、L2=250 mm，J1 ±140°、J2 ±145°，Z 0–250 mm；取料位 (420, 0)，料箱 (120, 240) / (-60, 240)，基座 (150, -320)。
- 单次取放 3.55 s（含 0.2 s 抓取 + 0.2 s 放料），上料节拍 3.81 s，理论产能约 945 件/小时。

## 验收结果（10 分钟连续运行，seed=7）

| 指标 | 数值 |
| --- | ---: |
| 产出 / 合格 / 返修 / 报废 | 143 / 140 / 3 / 2 件 |
| 产出节拍 | 858 件/小时 |
| 单次取放 P50 / P95 | 3.55 s / 3.55 s |
| 可用率 / 性能 / 质量 | 98.9% / 97.6% / 97.9% |
| OEE | **94.6%** |
| 非计划停机 | 2 次，MTTR 3.02 s |
| 计划换箱 | 3 次 × 12 s |
| 最大关节速度 / 力矩 | 271 °/s / 22.2 N·m（71% 限值，J1） |

场景对比（详见 `out/scenarios/summary.md`）：

- 来料不足（4.8–5.8 s/件）时降至 666 件/小时、OEE 74.3%，说明瓶颈从机器人切换到上游供料。
- 注入 127 次传感器抖动，产出 145 件、OEE 95.2%，与基线基本一致，验证 120 ms 去抖有效。
- 故障率提高到 3%，5 次故障全部自动恢复，可用率仍有 97.3%。
- 180 s 急停 5 s：安全回路切断、故障锁存、复位后重新启动，恢复生产。

## 工业 4.0 数据/信息层

在原控制仿真外面加一层**只读**的工业 4.0 数据/信息层，不改变 PLC 逻辑与 600 s 验收数字：

- **AAS 风格资产壳**：7 个资产（Line/Cell/Robot/PLC/Conveyor/Vision/Safety），含 Identification、OperationalData、ProductionPlan、Energy、Maintenance、Traceability、Safety、Kinematics、Program、Process、Inspection 子模型；Line/Cell/Robot 已补实时遥测属性（State/Count/Rework/PartsOnBelt/Q1/Q2/X/Y/Z）。
- **UNS + 互操作映射**：`enterprise/site/area/line/cell/asset/submodel/property`，同时生成 MQTT topic 与 OPC UA NodeId；baseline 104 个映射点。
- **实时数据平面（本次升级）**：`industry40/live.py` 把 historian 的 11 个动态信号按仿真时间轴回放成 `TelemetryFrame`；`industry40/live_replay.py` 同步驱动 OPC UA 变量写值与 MQTT 增量消息（默认 10×，600 s 仿真约 60 s 回放）。这是**回放**，不是硬实时控制总线。
- **SQLite historian**：telemetry、events、kpi、traceability 四张表；事件与工件谱系带 SHA-256 哈希链。
- **工件数字线程**：161 条全量谱系，143 已放料 / 140 良品 / 3 返修 / 2 报废 / 17 WIP，账与 `result.json` 对齐。
- **预测性维护**：健康分、风险、RUL、驱动项、维护动作；baseline 87.5 低风险，fault_storm 65.5 高风险。
- **能源**：1.749 kWh/1000 良品、0.1423 kg CO2e、示例电费 0.16 元（估算，不是电表）。
- **数字孪生 + 看板 + 只读 API**：`index.html` 与 `/api/v1/*`，无 POST/PUT/DELETE。
- **可启动协议层**：`industry40/opcua_server.py` 把资产壳暴露成只读 OPC UA 地址空间（需 `asyncua`）；`industry40/mqtt_publisher.py` 按 UNS 映射发布 104 条 MQTT 消息（需 `paho-mqtt`，不内置 broker）；`industry40/live_replay.py` 额外提供实时回放。
- **MES-lite / ISA-95 L3**：工单 `WO-DEMO-001`（计划 160 / 产出 143 / WIP 17 / 完成 89.4%）、物料呼叫、质量放行 `LOT-DEMO-001`（FPY 97.9%）、班次 KPI；暴露 `/api/v1/mes`、`/orders`、`/materials`、`/quality`、`/shift`、`/api/v1/aoi` 与 `/api/v1/aoi/gate`。
- **库存与齐套**：PLATE-01 期初 52 + A 箱交付 108 = 已发 160，期末 0（低于安全库存 36，`REORDER`）；返修料可用 3、MC-004 申请 36、缺口 33（`SHORTAGE`）；`/api/v1/inventory`。
- **APS-lite 排产**：下一班 4 单 / 5,100 件，EDD + 顺序相关换型，负荷 79.9%、0 延期；`/api/v1/schedule` 与看板甘特图。
- **订单驱动换型**：`industry40/order_run.py` 把客户订单映射为 PLATE-01/02/03 变体（节拍/缺陷率/能耗代理），再叠加单班 384 min 可用产能、通用料齐套与参数化换型矩阵，枚举 24 种顺序，比较 EDD、换型优先、交期+换型平衡；推荐 002→005→003→004，换型 14 min、负荷 379.7/384 min、0 延期、物料等待 20 min、OEE 92.2%。EDD 虽 0 延期但超产能 0.7 min，不再被当成可行；产物 `order_run.json/csv/html`，看板新增区块，`/api/v1/order-run` 只读返回。
- **跨班滚动**：两个 384 min 可用窗口下，当前到料推荐方案滑到第二班、1 单延期 139.7 min；首批 1,200 套提前到 304 min 后回到单班、0 延期、物料等待 4 min；`/api/v1/order-run-rolling`。
- **部分 WIP 事件重排**：`WO-DEMO-002` 执行到 100 min 时 30 min 停机，完成 1,325 件、WIP 475 件；续做 WIP 时原顺序 1 单延 24.0 min，重排 `002→003→004→005` 后 0 延期，代价是多 5 min 换型、末单晚 40.2 min；另给清线报废/离线返修两套策略对比；`/api/v1/reschedule`。
- **OEE 损失树**：600 s 拆成计划停机 36 s、可用率 6.04 s、性能 13.13 s、质量 11.43 s、有效 533.4 s；`/api/v1/losses`，时间账闭合。
- **产能与交期决策层**：配置拐点（5,100 件单台 396.6 min、超 12.6）、良品口径（需投 5,218 件、404.9 min）、排产鲁棒性（5% 波动下 EDD 80.8% vs 平衡 57.2%）、交期缓冲（90% 全单准时 EDD 10.4 / 平衡 18.7 min）；对应 `/api/v1/config-scan`、`/yield-capacity`、`/schedule-risk`、`/promise-buffer`。
- **交期承诺卡（CTP）**：新询单 PLATE-01 / 450 件 / due 540；确定性 511.5 min 完工、看似余量 28.5 min，但 5% 波动下仅 57.6% 全单准时；90% / 95% 服务需 605.3 / 608.6 min，按 5 min 档建议报 610 min（+70 min，实测 97.0%）；`/api/v1/ctp-quote`。
- **插单代价卡**：同一张 450 件急单提前到 due 480；不插队最早 511.5 min、新单晚 31.5 min，但既有 4 单 0 延；同族插 003 后新单 99.8% 准时、省 6.0 min 换型，代价是 WO-004 延 139.7 min、既有准时 6.0%；Pareto 只有“保新单/保既有”两选；`/api/v1/insertion-cost`。
- **来料承诺窗口**：标称320min到料确定性0延、物料等待20min，扰动下全单准时57.2%；提前到220min最多68.4%（+11.2pp）仍<90%；确定性0延最晚到料340min，只比标称多20min；来料提前是必要条件不是充分条件；`/api/v1/material-promise`。
- **返修清尾**：5,100良品需投5,218、按2.1%折110件返修；单工位4min/件需440min、超384共56min；压进班内须≤3.49min/件或返修率≤1.84%，否则2个工位；返修不占主线投放但占第二块产能；`/api/v1/rework-promise`。
- **计划维护窗口**：30min维护插0–240min拖晚WO-003 24min；最早不伤交期起点294min，但末单409.7/班后25.7min；45min放尾仍延4.7min；双资源同停30min仍0延/225.6min；`/api/v1/maintenance-window`。
- **物料数量门**：BOM1,200套订单能交满但安全库存200→82；保200需≥1,318套；只保订单最低1,118套；1,000套少交116件/满足率97.7%；`/api/v1/material-quantity`。
- **AOI 质量门人工产能**：626件OOF回放→外推5,100件：REVIEW343次、REJECT416次、ESCAPE49次；只复判（2min/件）686min/2人，含拒收确认1,102min/3人，再加逃逸追溯1,347min/4人；AI质量门不是无人门；`/api/v1/quality-gate-staffing`。
- **TEEP 与计划停机**：OEE94.6%按384min可用口径，整班480min的TEEP只有75.7%；单台5,100件396.6min、差12.6min，384min只能做4,938件；计划停机96→83.4min即可单台5,100件，压到80min有44件余量；`/api/v1/teep-capacity`。
- **产品组合产能**：同样5,100件，纯运行338.6–384.8min、摆幅46.2min；当前组合376.6min余7.4，全PLATE-02即使不换型也384.8min超0.8，全PLATE-03只要338.6min；接单先看组合不只看总件数；`/api/v1/mix-capacity`。
- **验收证据长度**：600s/143件、140良品，FPY95%区间94.0–99.3%，OEE95%区间90.8–95.9%；600s只能证明约91–96%，不能证明94.6%点值；±1pp需790件/55min，±0.5pp需3,157件/221min；`/api/v1/evidence-length`。
- **释放策略与在制**：同一序列/节拍/makespan399.7/0延期，push平均WIP2,530、峰值5,100；CONWIP=2只降41.6%；逐单开工投放平均656、降74.1%；单机串行释放策略不改节拍只改在制；`/api/v1/release-policy`。
- **产能投资回收**：单台4,919件/班（10 min 换型口径）、需求5,100差181；第二台45万/毛利3元回收49.7个月，先花2万压12.6min停机回收1.8个月；单班24个月门槛5,255件/班；`/api/v1/capacity-roi`。
- **最小批量**：换型10min的机会成本=PLATE-01 143件/429元、PLATE-02 133件/399元、PLATE-03 151件/453元；100件P01换8min净-45元、100件P02换5min净+99元；换型5min门槛降到67–76件；`/api/v1/min-lot`。
- **OEE损失回收顺序**：整班480min四块损失折件：计划停机12.6min/180件、性能8.9min/128件、质量7.8min/111件、可用率4.1min/59件；合计478件/班；12个月报价上限13.5/9.6/8.3/4.4万；先停机、再性能，可用率不是主战场；`/api/v1/loss-portfolio`。
- **数据新鲜度**：PLC10ms=1件、OPC UA100ms=2件、MQTT1s=15件、看板5s=72件、historian60s=858件、班报480min=整班5,100件；控制层与信息层差3个数量级；看板只做监督/追溯，不能做急停/质量门；`/api/v1/data-freshness`。
- **多能工矩阵**：4人5技能，现状换型/首件/异常各1人会，缺技能概率7.99%/年损失10.6万；补4对交叉培训0.8万、0.9个月回本；三深再花1.0万只多省0.4万、回本30.6个月；`/api/v1/skills-matrix`。
- **换型学习曲线**：4次/日稳定3.1min、门槛44件、年省138.3h；1次/周稳定7.4min、门槛106件、年省2.1h；τ从168h缩到72h周换型退到9.3min；`/api/v1/setup-learning`。
- **来料抽检**：1,200套/80/Ac2，AQL1.0；1%不良时接收概率95.3%、AOQ0.89%、每批漏10.7件，LTPD约6.5%；全检10个班、抽检0.67个班；0.5%免检、1%抽检、2%全检；`/api/v1/incoming-sampling`。
- **班次模式**：三班净产能13,702件/日，是单班2.79倍不是3倍；单位成本单班0.317、双班0.291、三班0.312元/件，双班最低；第三班边际0.362元/件；需求5,100却开三班成本0.84元/件、是单班2.74倍；`/api/v1/shift-pattern`。
- **PM 周期优化**：按 Weibull 更新过程算单位运行小时总成本；现行72h一保年成本5.6万/可用率99.23%，最优135h年成本4.4万/可用率99.43%，一年省1.2万、少停14.9次；8h一保42.4万、事后维修10.0万，两头都不是答案；`/api/v1/pm-policy`。
- **3 分钟总览页**：三站路径（诊断 30 秒 → 总控台 3 分钟 → 案例 20 分钟）、六项能力证据、边界置顶；`overview.html`；看板顶部返回入口；`/api/v1/overview`。
- **远程诊断入口**：4 个行业预设（3C/汽车/食品/医药，演示值）；填需求/毛利/换型→诊断卡（结论+缺口+年损失+回收）、三级风险、30 天动作；参数进 URL 可分享，打印只留诊断卡；`diagnostic_entry.html`、`/api/v1/diagnostic-entry`。
- **交互版总控台**：需求4,500–7,000×毛利1–6元=42格决策网格；第二台24个月线5.57元/件、压停机12个月线0.44元/件、3元/件下需求拐点5,255件/班；5,100压停机1.8个月、5,500第二台13.2个月、6,000 6.9个月；`cockpit_lab.html` 三滑块实时重排；`/api/v1/cockpit-lab`。
- **经营决策总控台**：主约束=产能缺口181件/班（4,919对5,100，年损失13.6万）；8个杠杆按回收期分档：压停机1.8个月/2万、第二台49.7个月/45万；478件不能相加、收益封顶于缺口；需求5,500时第二台13.2个月、6,000时6.9个月；`/api/v1/decision-cockpit`。
- **在制暴露**：push/cap2/pull平均WIP2,530/1,477/656，pull降74.1%；质量隔离半径2,530→656件、追溯177→46min；只释放2.2万资金、年省0.4万利息；释放策略价值在质量围堵，不在资金；`/api/v1/wip-exposure`。
- **Excel 导出**：`out/industry40/MES运营分析.xlsx`，11 个工作表（总览/工单/物料/库存齐套/质量/班次/APS/OEE损失/ISA95/校验/AOI模型），派生列用公式，可继续改源值复核。

```bash
python -m industry40.run --scenario baseline --serve --port 8770
# 看板 http://127.0.0.1:8770/
# API   http://127.0.0.1:8770/api/v1/summary、/api/v1/mes、/api/v1/aoi 与 /api/v1/aoi/gate

python -m industry40.opcua_server --scenario baseline --port 4840
python -m industry40.mqtt_publisher --scenario baseline --dry-run
python -m industry40.live_replay --scenario baseline --speed 10 --mqtt-dry-run --max-frames 20
python -m pytest tests/test_industry40.py tests/test_industry40_interop.py tests/test_industry40_mes.py tests/test_industry40_live.py -q   # 30 项
```

详细架构、映射、API、指标与边界见 `docs/工业4.0升级说明.md`。所有数据来自纯软件仿真；AAS/OPC UA 是工程化子集，不声称 IDTA/OPC UA 认证，historian 不是生产级时序库，维护 RUL 未做寿命试验标定。

## AI 运维层（魔搭 / 硅基流动）

- **数据**：`mobiwirefan/SMT-Assembly-Line-AOI-Visual-Inspection-Dataset`（Apache-2.0），本地混合 662 张炉前元件图。`炉前AOI_OK` / `炉前AOI_NG` 两个目录是同一批图（662 对逐张同哈希），不能直接按目录名训练；已用 `炉前NG图片` 的真实 NG 清单按哈希重建标签并去重，得到 **626 张唯一图（569 OK / 57 NG，移除 36 张重复图）**。
- **模型**：文本诊断 `Qwen/Qwen3.5-27B`；视觉主模型 `OpenGVLab/InternVL3_5-241B-A28B`（实测 401），自动回退 `Qwen/Qwen3.5-122B-A10B`。
- **鉴权**：只接受 `ms-` 开头的 API-Inference Key；`~/.modelscope/credentials` 里的 git_token/session 是 SDK 登录态，不能当推理 Key。
- **回退**：无 Key、401、超时或 JSON 不合法时，自动切规则引擎，报告标注 `RULE FALLBACK`，不伪造模型输出。
- **实测**：4/5 场景由 Qwen 真实诊断，急停场景网络中断自动回退；模型瓶颈判断与规则引擎 4/4 一致，不一致会在看板标红要求复核。
- **评测**：`python -m ai.eval_diagnosis` 生成 `out/ai/diagnosis_eval.*`，统计真实调用数、回退数、瓶颈一致率、延迟与 token。
- **本地 CPU 训练**：ResNet18 + ImageNet 预训练，128×224，平衡采样，5 折分层交叉验证。OOF 626 张唯一图：Acc 94.6%、F1(NG) 0.712、AUC 0.966、TP 42 / FN 15；单次留出 94 张仅作链路示例（Acc 96.8%、F1 0.769）。交叉拟合固定阈值 0.29 时 OOF Recall(NG) 80.7%、F1 0.724，代价是精确率 65.7%；不是产线精度，已接入 `out/ai/index.html` 的“本地 AOI 二分类 · 5 折交叉验证”区，详见 `docs/AOI-CPU训练.md`。
- **AOI 边缘推理服务**：`python -m ai.aoi_edge --self-test` 验证 ONNX + HTTP 链路；`--host 0.0.0.0 --port 8088` 提供 `/healthz`、`/readyz`、`/metrics` 与 `/v1/infer`。默认阈值从 `quality_policy.json` 读取，可用 `--review-low` 启用 REVIEW 带；它只是 PoC 骨架，不含相机/PLC 驱动、鉴权、TLS 和安全回路，详见 `docs/AOI边缘服务.md`。
- **AOI 在主案例里的位置**：AOI 是分拣单元的可选质量门工位——PLC 触发相机 → ROI 评分 → 质量策略 → PLC 分流 → MES 记录；公开数据线只验证评分层，整板质量门要按 `docs/AOI现场数据采集与验收清单.md` 采现场数据后再验。案例叙事见 `docs/案例说明.md` 6.9 节。
- **AOI 现场采集模板**：`out/ai/field_aoi/AOI现场采集与标注模板-2026-12-11.xlsx`，9 个 sheet（采集记录、ROI标注、数据字典、进度看板、验收录入、班次点检、采集配置、数据质检、使用说明）；配套 `templates/labels_template.csv` 与 `capture_template.csv`，生成脚本 `ai/build_field_aoi_template.py`。
- **AOI 20 板代理试点执行包**：`out/ai/field_aoi/AOI-20板代理试点执行包-2026-12-11.xlsx`，8 个 sheet（使用说明、板级清单、ROI标注、拍摄位与命名、结果回填、通过判定、问题记录、干跑样例）；预置 20 板 / 100 ROI，带数据验证、条件格式、板级一致性检查与阻断项；生成脚本 `ai/build_aoi_proxy20_workbook.py`。
- **域外评估工具（公开数据/现场图通用）**：`python -m ai.aoi_field_eval --images ./data/... --labels ./data/.../labels.csv --out out/ai/field_eval/...` 输出 CSV/JSON/HTML，不训练、不改模型；现场图路线已停止，当前用公开 SMT 焊点数据替代，详见 `docs/公开数据集域外评估.md`。
- **现场板级评估工具**：`python -m ai.aoi_field_board_eval --roi-scores out/ai/field_eval/field_eval.csv --roi-labels data/field/labels.csv --boards data/field/capture.csv --threshold 0.5 --aggregate max --out out/ai/field_board_eval`，把 ROI 分数按板聚合为板级指标，输出 `board_eval.json/csv/html`；板级标签优先读 `capture.csv` 的 `board_label_final`，缺省按任一 ROI NG 推断。公开数据干跑见 `out/ai/field_board_eval/`。
- **跨域边界**：独立公开 SMT 焊点数据集 3,389 张，固定阈值 0.18 时特异度 0.04%、F1(NG) 0.3207；另做 SolDef_AI 671 个混合 ROI 外部验证，公开模型 AUC 0.5263、Specificity 5.38%；拆开纯焊点 433 ROI 后零样本 AUC 0.4998、Specificity 0%，同样阴性。模型不能直接迁移到近距离焊点，公开数据不能替代现场验收。详见 `docs/公开数据集域外评估.md` 与 `docs/公开焊点专用模型.md`。
- **AOI 线 C 方案收口页**：`docs/AOI线-C方案收口.md`（`out/ai/public_model/report/AOI线-C方案收口.pdf`，1 页）；把公开数据复现、域差分析、现场采集协议和“不声称产线落地”的作品集口径收在一页，含 30 秒话术与追问应答。
- **AOI 与主案例主线串联页**：`docs/AOI与主案例主线串联.md`（`out/ai/public_model/report/AOI与主案例主线串联.pdf`，1 页）；把 AOI 接回 PLC × SCARA，用五工位信号流、四层边界、握手约定和评审三问说明“评分层证据”与“整板质量门”的分界，末尾给 20 板代理试点入口。
- **AOI 公开数据线结论页（支撑材料）**：`docs/AOI公开数据线-结论与边界.md`（`out/ai/public_model/report/AOI公开数据线-结论与边界.pdf`，1 页）；保留关键结果、不能写的边界和现场数据门槛。
- **公开焊点专用模型（SJD 同数据集，不是通用模型）**：ImageNet ResNet18 冻结特征 + 线性头，按精确哈希 + dHash 近重复簇分组做 5 折 OOF。Solder Joint 3,389 张：Acc 99.20%、Recall(NG) 98.32%、Specificity(OK) 99.41%、F1(NG) 0.9794、AUC 0.9998；尺寸匹配 999 张：F1 0.9870、AUC 0.9993。反向跑原炉前 626 张：F1 0.1717、AUC 0.6042。补做 **SolDef_AI 671 个混合 ROI** 独立外部验证：F1 0.7971、AUC 0.5263、Specificity 5.38%，接近随机；纯焊点 433 ROI 零样本 AUC 0.4998、Specificity 0%。说明它只在 SJD 同数据集内有效，不是“通用公开焊点模型”。ONNX `out/ai/public_model/public_solder_joint.onnx`（version `318b4b534ecbbf0f`，阈值 0.89）；不是现场精度，定版边界见 `docs/模型卡-SJD公开焊点复现.md`，完整口径见 `docs/公开焊点专用模型.md`。
- **SolDef 目标域适应试点（方法验证，不是新交付模型）**：SolDef 实际混合两个任务——顶视元件位置（238 ROI，good/no_good）和 45° 焊点质量（433 ROI，good/exc/poor/spike）。按源图分组 5 折，从 SJD 模型初始化，只微调 layer4 + 头；混合 671 OOF AUC 0.8650、F1 0.8581、Specificity 81.72%。拆开后：焊点任务零样本 AUC 0.4998、Specificity 0%（仍是阴性），适应后 128×224 AUC 0.8388/F1 0.9035、**160×288 AUC 0.9052/Specificity 73.44%**、192×336 AUC 0.8233；160 相对 128 的配对 bootstrap ΔAUC +0.070（95% CI 0.018–0.126），但 0.5 阈值下 McNemar p=0.371。元件位置任务 160×288 的 AUC 点估计最高（0.8220、F1 0.7542），但相对 128×224 的 +0.022 不显著（95% CI -0.033–0.077），192×336 回落到 0.7625。焊点 160 的 Brier 0.1121、ECE 0.1148，差于 128×224 的 0.0985/0.0985；72.5% 的分数在 0 或 1，概率未校准，只能当排序分数。板级聚合：焊点 195 张源图全部至少含一个 NG ROI，没有纯 OK 板，板级特异度不可估；元件位置板级 AUC 0.8073、F1 0.7542，但中位 1 ROI/板，板级≈ROI 级。嵌套温度校准（10%/20% 训练源图）把 ECE 降到 0.0963/0.1037，但 AUC 掉到 0.8617/0.8455、Specificity 50.00%/48.44%，数据成本大于收益，不纳入试点模型。`no_good` 是元件偏移，不是焊点缺陷。详见 `docs/SolDef目标域适应试点.md`，脚本 `ai/aoi_soldef_adapt.py`、`ai/aoi_soldef_tasks.py`、`ai/aoi_soldef_calibration.py`、`ai/aoi_soldef_board_level.py`，产物 `out/ai/public_model/soldef_adapt/`、`soldef_subtasks/` 与分辨率消融目录。
- **AOI 质量门回放**：626 条 OOF 预测 → PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6；质量成本阈值 0.18（成本比 10:1，Recall 89.47%；全局扫描样本内成本 102 vs 122，但交叉拟合成本 142，不支持普适降本）；`/api/v1/aoi/gate`、`/api/v1/mes` 与工作簿 `MES总览!A18:D18` 可查。它是离线回放，不并入原工单 143 件，详见 `docs/AOI质量闭环说明.md`。
- **AOI 处置清单**：99 条 OPEN 动作（REVIEW 42 / REJECT 51 / ESCAPE 6），`/api/v1/aoi/actions?decision=REVIEW` 可筛，`out/ai/aoi_cv/quality_actions.csv` 可下载；工作簿 `MES总览!A19:D19` 有摘要。它仍是离线回放台账，不是真实 MES 工单。
- **AOI 闭环演示**：`out/fig/AOI闭环演示-52s.mp4`（1440×900 无配音快剪：标题 → 质量门 → 99 条动作 → 工作簿 → 收口）与 `out/fig/AOI质量闭环-3分钟演示.mp4`（3:00，中文旁白，8 页幻灯片：仿真 → MES → AOI 5 折 → 质量门 → 动作 → 工作簿 → 边界）；口播脚本 `docs/演示脚本-AOI闭环.md`。
- **AOI 远程零样本**：修正标签后重跑 24 张，20 张成功（4 张限流 429）；准确率 60%、NG 召回 100%、精确率 55.6%，仅作复核辅助。旧的 70.8% / 66.7% 因标签目录重复已作废，不再引用。
- **产物**：`out/ai/index.html` 自包含运维看板、`out/ai/diagnosis_*.json` 诊断记录、`out/ai/aoi_eval.json` 视觉评估、`out/ai/aoi_train/` 单次模型/ONNX/指标、`out/ai/aoi_cv/` 5 折结果、CV 报告图、阈值策略与可靠性图。

## 可选：切换硅基流动

默认走魔搭 ModelScope；也可以把 AI 层切到硅基流动的 OpenAI 兼容端点。文本诊断用 `Qwen/Qwen3.5-27B`，AOI 用专用视觉模型 `Qwen/Qwen3-VL-32B-Instruct`。

2026-12-10 曾用真实 SiliconFlow Key 跑通 baseline + 24 张 AOI：诊断 28.1 s，瓶颈 `robot_cycle`，与规则引擎一致。但当时 AOI 抽样目录存在同图异标，66.7% / 70.8% 等精度指标已作废，只保留“双 provider 真实调用”这一条记录；修正标签后的远程零样本已用 ModelScope 重跑，见上。

```bash
mkdir -p ~/.siliconflow && chmod 700 ~/.siliconflow
printf '%s' '你的 SiliconFlow Key' > ~/.siliconflow/api_key
chmod 600 ~/.siliconflow/api_key

python -m ai.launch --provider siliconflow --scenario baseline --aoi 24 --serve
```

也可以不用文件，改用环境变量 `SILICONFLOW_API_KEY`。Key 不写入仓库、日志或报告；没有 Key 时启动器仍能跑，但会明确显示 `RULE MODE`，不会伪装成模型调用。端点默认 `https://api.siliconflow.cn/v1`，可用 `SILICONFLOW_BASE_URL` / `SILICONFLOW_TEXT_MODEL` / `SILICONFLOW_VLM_MODEL` 覆盖。

## 可选：CoppeliaSim 3D 回放

把已经跑完的 `timeline.csv` 回放到 CoppeliaSim 里看 3D 动作，**不替换**现有 PLC/运动学/OEE 仿真，也不改变验收指标。

```bash
pip install coppeliasim-zmqremoteapi-client   # 仅 3D 回放需要
python -m coppeliasim.build_scene             # 在空的 CoppeliaSim 场景里建对象
python -m sim.coppeliasim --scenario baseline --speed 10
```

对象只有输送线、A/B 料箱、SCARA 两段连杆、末端工具和三色灯；碰撞/动力学不反作用于控制逻辑。详细步骤与边界见 `docs/CoppeliaSim.md`。

## 可选：Modbus TCP HIL-lite

把 PLC 逻辑从单元仿真进程里拆出去：PLC 线程作为 Modbus 主站，单元通过 11 个离散输入、13 个线圈和 6 个保持寄存器与它交换 I/O。它不替代实机 HIL，但能验证“PLC 程序 ↔ 网络 I/O ↔ 单元模型”的接口分层，后续可把 `LocalPLCDriver` 换成 OpenPLC。

```bash
python -m plc.hil --scenario baseline --port 15021 --out out/hil
python -m pytest tests/test_hil.py -q   # 4 项 HIL 测试
```

600 s HIL 与本地基线逐项一致：143 件、858 UPH、OEE 94.6%、2 次故障；PLC 扫描 59,999 次对应单元 60,000 步（末步截断）。协议映射、启动顺序与边界见 `docs/HIL.md`。

## 目录

```
plc/       软 PLC 运行时（指令表解释器）· program.il · Modbus TCP 只读从站
robot/     SCARA 正逆解、关节限位、梯形速度规划、刚体动力学与力矩校核
cell/      输送线/挡停/料箱模型、机器人控制器、10 ms 仿真主循环
safety/    ISO 13849-1 简化安全评估（PL、响应时间、安全距离）
hmi/       只读 HMI：Modbus 轮询、终端状态行、实时演示服务
ai/        魔搭客户端、遥测/规则诊断、AOI 评估、HTML 看板、一键启动
industry40/ AAS 风格资产壳、UNS/OPC UA/MQTT 映射、实时数据平面（historian 回放 → OPC UA/MQTT）、订单驱动换型（订单→变体→换型→产能/物料/跨班→KPI）、事件驱动重排、可启动 OPC UA server/MQTT 发布器、SQLite historian、数字孪生、预测性维护、追溯、能源、MES-lite（工单/物料/库存齐套/质量/班次/APS 排产/OEE 损失）、Excel 导出、只读 API/看板
config/    示例参数：可覆盖的换型矩阵 JSON
sim/       CoppeliaSim 可选回放：时间线解析、姿态矩阵、场景构建
coppeliasim/ 场景清单与建场景脚本（可选后端）
analysis/  场景批量运行与指标汇总
viz/       架构图、梯形图、时序图、力矩/安全图、演示视频
tests/     283 项单元/集成测试（含工业 4.0 225 项、AOI 板级 3 项）
tests_delivery/  16 项工业交付包测试（readiness / intake / FAT / safety / 追溯 / 运维 / 商务 / 打包）
docs/      I/O 清单、边界与验证（1 页 PDF）、案例说明（54 页 PDF）、换厂复算（2 页 PDF）、交付自检（1 页 PDF）、英文简报（6 页 PDF）、项目升级-v52-投递版（4 页 PDF）、工业交付升级-v56（10 页 PDF）、工业 4.0 升级说明、英文一页卡、安全评估、CoppeliaSim 说明、HIL 说明、验收报告、MES-AOI 工作簿验收、AOI 质量闭环说明、AOI 现场采集与验收清单、AOI 闭环演示脚本
industrial_delivery/ 交付结构：readiness、data_intake、fat_sat、safety_gap、traceability、om_support、commercial、pack（一条命令）
diagnostic_sprint/ 诊断 sprint：case 校验、结论页/数据页 PDF、独立复算脚本、交付说明
out/       结果 JSON/CSV、图表、HMI 截图、demo.mp4、poster.png、industry40/ 数字孪生看板、API 产物与 MES 运营工作簿、delivery/ 交付包产物、sprint/ 诊断 sprint 成品
```

## 工程边界

- 输送线为简化运动学模型：工件按皮带速度前进，挡停处视为刚性阻挡，不建模打滑与工件惯量。
- 机器人动力学为二连杆刚体模型，未含关节柔性、减速器背隙与摩擦辨识；故障为概率注入，不代表具体品牌机器人。
- 安全评估为 ISO 13849-1 简化计算（MTTFd 取典型值、PFHd 估算），不替代第三方认证；未做 EN ISO 10218 机器人专用要求与 SIL 评估。
- 抓取假设工件位置固定；实机需要视觉纠偏与真空压力反馈，程序已预留重试分支。
- HIL-lite 是软件层回环：Modbus TCP 走本机回环，不含真实 PLC、电气回路与硬实时；当前 PLC 侧是 `LocalPLCDriver` 包装的软 PLC，不是 OpenPLC runtime。它验证接口分层与结果一致性，不替代实机 FAT/SAT。
- AI 诊断只读仿真遥测，不接入真实设备；AOI 为远程零样本 + 本地 CPU 二分类冒烟，均不能外推为产线检测准确率。本地训练只有 57 张唯一 NG，5 折每折测试 11–12 张 NG；单次留出测试只有 8 张 NG，波动更大，主口径用 5 折 OOF。
- 实机落地时：PLC 程序可移植到符合 IEC 61131-3 的平台，机器人接口替换为硬接线或 Modbus TCP，HMI 可直接读取 `plc/modbus_server.py` 的寄存器表。
