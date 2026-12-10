# AOI 边缘推理服务（PoC）

代码：`ai/aoi_edge.py`  
定位：把 `out/ai/aoi_train/model.onnx` 包成一个可被相机/PLC 调用的 HTTP 服务，用于影子模式和产线 PoC。它不是生产级服务，也不进入安全回路。

## 1. 启动

```bash
# 依赖
pip install onnxruntime pillow numpy

# 自检：加载模型、起服务、跑一张图、验证坏图返回 400
python -m ai.aoi_edge --self-test

# 启动
python -m ai.aoi_edge --host 0.0.0.0 --port 8088

# 可选：启用 REVIEW 带（低于 threshold 但高于 review_low 的分数）
python -m ai.aoi_edge --host 0.0.0.0 --port 8088 --review-low 0.15
```

默认阈值从 `out/ai/aoi_cv/quality_policy.json` 的 `selected.threshold` 读取（当前 0.18），可用 `--threshold` 覆盖。模型版本是 ONNX 文件的 SHA-256 前 16 位。

## 2. 端点

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/healthz` | 存活、模型版本、阈值、计数 |
| GET | `/readyz` | 模型是否可服务 |
| GET | `/metrics` | 总数、错误数、决策分布、P50/P95 |
| POST | `/v1/infer` | 图片推理 |

### 原始图片

```bash
curl --data-binary @sample.jpg \
  -H "Content-Type: image/jpeg" \
  -H "X-Image-Id: demo-001" \
  -H "X-Product: A" \
  -H "X-Lot: LOT-001" \
  http://127.0.0.1:8088/v1/infer
```

### JSON base64

```bash
curl -X POST http://127.0.0.1:8088/v1/infer \
  -H "Content-Type: application/json" \
  -d '{"image_id":"demo-002","image_base64":"..."}'
```

### 返回

```json
{
  "schema": "plc-scara/aoi-edge/1.0",
  "image_id": "demo-001",
  "score_ng": 0.008963,
  "decision": "PASS",
  "binary": "OK",
  "threshold": 0.18,
  "review_low": null,
  "model_version": "2e89b6239c060f7c",
  "model": "out/ai/aoi_train/model.onnx",
  "image_width": 107,
  "image_height": 57,
  "latency_ms": 47.39,
  "metadata": {"X-Product": "A", "X-Lot": "LOT-001"},
  "received_at": "2026-12-10T23:13:39+0800"
}
```

`decision` 语义：

- `PASS`：score < review_low 或未启用 REVIEW 且 score < threshold
- `REVIEW`：启用 `--review-low` 后，`review_low <= score < threshold`
- `REJECT`：score >= threshold

`ESCAPE` 不是运行时能知道的，它是漏放后的审计结果，仍由质量门回放/人工复核判定。

## 3. 接 PLC 的方式

服务本身不直接驱动 PLC。推荐由 PLC 或边缘网关做握手：

```text
PLC Trigger ↑
  -> 相机取图
  -> POST /v1/infer
  -> 校验 HTTP 200 且 decision 有效
  -> 写 ResultValid / ResultOK / ResultNG / ResultReview
  -> PLC 执行剔除或进复核
```

规则：

- HTTP 超时、非 200、`decision` 为空 → PLC 进 `REVIEW` 或停线，不能默认 OK。
- 结果要带 `image_id`/`trigger_id`，PLC 用同一个 ID 做幂等，避免重复剔除。
- `review_low` 是业务策略，不是模型精度；没有现场数据不要随手设。
- 服务不进入安全回路；安全门、急停、光栅仍由安全 PLC/继电器负责。

## 4. 部署建议

- 边缘机放产线电柜旁，UPS 供电，独立 VLAN；不要直接暴露公网。
- 用 systemd 或容器托管，配 `Restart=always`；模型文件只读。
- 日志至少保留：时间、image_id、score、decision、latency、model_version、HTTP 状态。
- 模型更新走“停机窗口 + 版本号 + 回滚包”，不要热替换正在用的 ONNX。
- 先跑影子模式：只记录，不把结果写 PLC；确认取图率、延迟、分数分布后再进人工建议。

## 5. 现状与边界

已验证：

- `python -m ai.aoi_edge --self-test` 通过：加载 ONNX、HTTP 200、坏图 400
- 单张 107×57 图片在 CPU 上约 47 ms（本机单次，不代表产线 P95）
- 与 OOF 同一张图的分数接近（0.008963 vs 0.008997），说明预处理链路一致

未做：

- 相机 SDK、硬触发、多相机、批处理
- 鉴权、TLS、限流、审计签名
- PLC 驱动、剔除机构、安全互锁
- 模型热更新、漂移监控、自动回滚
- 现场域验证与产线验收

这些是阶段 1 影子模式要补的，不是当前服务已经具备的能力。
