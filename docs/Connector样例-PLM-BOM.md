# Connector 样例：PLM BOM 变更 → Agent 影响分析（假设接口，仅示意）

> 这不是 Mapping Intelligence 的真实 API，也不是我做过他们系统的证明。它是一张“我会怎么拆”的样例：用公开的 PLM 概念，演示 Connector、工具 schema、Agent 流程、评测和边界。

## 1. 场景

工程师在 PLM 里改一个零件版本。Agent 需要回答：

1. 哪些上层 BOM 受影响？
2. 哪些工单/测试用例要重跑？
3. 是否要开 ECO？草稿怎么写？
4. 哪些结论必须人工确认？

**不做**：不自动改 BOM、不自动释放 ECO、不写回生产系统。

## 2. 输入

```json
{
  "part_no": "PN-10001",
  "plant": "SZ",
  "change_reason": "供应商变更",
  "effective_date": "2026-12-20"
}
```

## 3. 工具（只读 + 一个草稿写）

| 工具 | 作用 | 返回 |
| --- | --- | --- |
| `get_part(part_no)` | 零件主数据 | 版本、状态、材质、供应商 |
| `get_bom(part_no, depth=2)` | 向上/向下 BOM | 父子件、用量、版本 |
| `get_where_used(part_no)` | 反查上层 | 受影响总成/工单 |
| `get_open_orders(part_no, plant)` | 在制/在途 | 工单号、数量、交期 |
| `get_test_cases(part_no)` | 关联测试 | 用例 ID、覆盖要求 |
| `create_eco_draft(...)` | 只写草稿 | 草稿 ID，需人工确认 |

## 4. Agent 流程

1. 校验 `part_no` / `plant`；空值、权限不足、零件不存在，直接返回错误码。
2. 并行拉 `get_bom`、`get_where_used`、`get_open_orders`、`get_test_cases`。
3. 标记 `affected_items`，按“安全 > 交付 > 成本”排序。
4. 生成 ECO 草稿，状态 `draft`，不释放。
5. 返回 JSON + 证据链 + `requires_human_approval`。

## 5. 返回 JSON

```json
{
  "status": "ok",
  "part_no": "PN-10001",
  "affected_items": [
    {"item": "ASM-2001", "type": "assembly", "impact": "high", "reason": "where_used"},
    {"item": "WO-8831", "type": "work_order", "impact": "medium", "reason": "open_order"}
  ],
  "risk": {
    "safety": "review_required",
    "delivery": "2 open orders may slip",
    "cost": "not calculated"
  },
  "draft_eco_id": "ECO-DRAFT-001",
  "requires_human_approval": true,
  "evidence": [
    {"source": "get_bom", "id": "BOM-10001-v3"},
    {"source": "get_where_used", "id": "WU-2001"},
    {"source": "get_open_orders", "id": "WO-8831"}
  ]
}
```

## 6. 验收（这就是我面试要讲的“评测先行”）

- **3 个固定用例**：单层 BOM、双层 BOM、无 where-used。
- **数字只来自工具**：LLM 不生成数量、交期、成本；只做归纳和排序。
- **只读优先**：唯一写操作是 `create_eco_draft`，状态 `draft`，必须人工确认。
- **错误码**：`PART_NOT_FOUND`、`PERMISSION_DENIED`、`TIMEOUT`、`EMPTY_RESULT`。
- **审计日志**：谁、何时、调了什么工具、返回什么、哪个人确认了草稿。

## 7. 映射到 Mapping Intelligence 的三层

| 他们的层 | 这个样例对应 |
| --- | --- |
| MCP / Connector | `get_bom` / `get_where_used` / `get_open_orders` / `get_test_cases` |
| Domain Agent | 影响分析 + 风险排序 + ECO 草稿 |
| Orchestrator | 工具编排、人工确认、审计 |

## 8. 我缺什么

- 真实 PLM 的字段、版本规则、权限模型。
- MES/ERP 的写回约束和事务边界。
- 多租户隔离、配额、审计的产品化。
- 这些我没做过；给我接口和两个场景，我按上面的结构先做只读版。

## 9. 为什么这张纸能证明我

- 我习惯把工业问题拆成 **schema + tool + eval + boundary**，不是 prompt 堆砌。
- 我知道 Agent 不能当数据库；数字必须由工具返回。
- 我知道“能跑”不等于“能交付”；所以有错误码、审计、人工确认。
- 这跟我在 PLC × SCARA 项目里做的 `evaluate()`、诊断 API、参数台账、7/7 自检，是同一种工程习惯。
