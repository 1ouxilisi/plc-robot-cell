# 产线 AOI · PLC 接口与验收模板

> 用途：把“AI 结果 → PLC 动作”写成可测试的接口，不靠口头约定。  
> 版本：2026-12-10 · v1

## 1. 接口控制文档（ICD）头

| 项目 | 填写 |
|---|---|
| 项目/产线/工位 |  |
| PLC 品牌/型号 |  |
| 协议（OPC UA / Modbus TCP / EtherNet/IP / 离散 I/O） |  |
| PLC IP/端口/节点 |  |
| 边缘机 IP |  |
| 节拍预算 |  |
| 结果超时 |  |
| ICD 版本 |  |

## 2. 最小信号集

| 方向 | Tag | 类型 | 地址/节点 | 脉宽/保持 | 说明 |
|---|---|---|---|---|---|
| PLC → Edge | `Trigger` | BOOL |  | 20–50 ms | 工件到位，上升沿触发 |
| PLC → Edge | `ProductCode` | INT/STRING |  | 保持 | 产品/配方 |
| PLC → Edge | `Ack` | BOOL |  | 上升沿 | 已接收结果 |
| PLC → Edge | `Reset` | BOOL |  | 上升沿 | 清故障 |
| Edge → PLC | `ResultValid` | BOOL |  | 保持到 Ack | 结果有效 |
| Edge → PLC | `ResultOK` | BOOL |  | 保持到 Ack | 合格 |
| Edge → PLC | `ResultNG` | BOOL |  | 保持到 Ack | 不合格/剔除 |
| Edge → PLC | `ResultReview` | BOOL |  | 保持到 Ack | 需人工复核 |
| Edge → PLC | `Busy` | BOOL |  | 推理期间 | 忙 |
| Edge → PLC | `Fault` | BOOL |  | 故障期间 | 相机/模型/通信故障 |
| 双向 | `Heartbeat` | BOOL |  | 1 Hz 翻转 | 看门狗 |

## 3. 状态机

```text
IDLE
  └─ Trigger ↑ → CAPTURE
CAPTURE
  └─ 图像有效 → INFER
  └─ 图像无效 → FAULT/REVIEW
INFER
  └─ 结果有效 → RESULT
  └─ 超时/异常 → FAULT/REVIEW
RESULT
  └─ ResultValid=1，等待 Ack ↑
  └─ Ack ↑ → IDLE
FAULT
  └─ Reset ↑ 且自检通过 → IDLE
```

规则：

- `ResultOK` / `ResultNG` / `ResultReview` 三态互斥，同一时刻只能一个为 1。
- `ResultValid=0` 时 PLC 不得使用结果。
- `Ack` 丢失不得重复剔除；用 `TriggerId` 或计数防重。
- 心跳超时、相机掉线、模型异常 → `Fault=1`，PLC 进入 `REVIEW` 或停线。
- 任何重启后先自检，不能直接进入自动模式。

## 4. 时序预算

| 环节 | 目标 | 实测 |
|---|---|---|
| 触发到曝光 | ≤ 20 ms |  |
| 曝光+传输 | ≤ 50 ms |  |
| 预处理 | ≤ 20 ms |  |
| 推理 P95 | ≤ 节拍预算的 50% |  |
| 结果写 PLC | ≤ 20 ms |  |
| 总链路 P95 | < 节拍 |  |

## 5. 验收测试用例

| 编号 | 场景 | 操作 | 通过标准 |
|---|---|---|---|
| T01 | 上电自检 | 重启边缘机/PLC | 心跳恢复，Fault 清零，不自动运行 |
| T02 | 正常触发 | 放 OK 件 | ResultValid=1，ResultOK=1，Ack 后复位 |
| T03 | NG 剔除 | 放 NG 件 | ResultNG=1，剔除动作执行，MES 有记录 |
| T04 | 低置信度 | 放边界样 | ResultReview=1，不剔除，进复核队列 |
| T05 | 结果超时 | 模拟推理卡死 | PLC 进 REVIEW/停线，不默认 OK |
| T06 | 相机掉线 | 拔网线/断电 | Fault=1，产线安全降级 |
| T07 | PLC 重启 | 重启 PLC | 握手重建，无重复剔除 |
| T08 | 重复 Ack | 连发 Ack | 不重复动作 |
| T09 | 断网 | 断 MES | 本地缓存，恢复后补传，不丢记录 |
| T10 | 模型版本 | 切换模型 | 版本号写入结果，可追溯 |

## 6. 验收签字

| 项目 | 客户 | 交付侧 | 日期 |
|---|---|---|---|
| 影子模式 |  |  |  |
| 人工建议 |  |  |  |
| 自动剔除 |  |  |  |
| 安全/降级 |  |  |  |
