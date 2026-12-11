# AOI 质量门 × PLC × SCARA

**把 AOI 从独立模型接回柔性分拣单元**  
主线串联页 · 2026-12-11 · 仿真已实现 / 公开数据已验证 / 现场待验证

<div class="lead">
模型 AUC 只回答“评分层”；质量门是否可上线，要看板级漏放、误报、复核率和节拍。
</div>

## 一条信号流，五个工位

<table class="flow">
<tr>
<td><span class="num">01</span><strong>触发 / 采集</strong><br>PLC TRIG → 相机<br>板号 + 图像</td>
<td class="arrow">→</td>
<td><span class="num">02</span><strong>ROI 评分</strong><br>ROI 裁切 → 模型<br>板级 max / mean</td>
<td class="arrow">→</td>
<td><span class="num">03</span><strong>质量策略</strong><br>PASS / REVIEW / REJECT<br>阈值 + 复核带</td>
<td class="arrow">→</td>
<td><span class="num">04</span><strong>分流 / 取放</strong><br>A 箱 / 复核位 / 返修箱<br>SCARA 取放</td>
<td class="arrow">→</td>
<td><span class="num">05</span><strong>追溯 / 反馈</strong><br>MES 板号/版本<br>分数/处置<br>OEE / APS</td>
</tr>
<tr class="status">
<td>仿真已实现</td><td></td>
<td>公开数据已验证</td><td></td>
<td>策略已跑通</td><td></td>
<td>仿真已实现</td><td></td>
<td>仿真已实现</td>
</tr>
</table>

<div class="note">
“公开数据已验证”只指 ROI 排序与域差；板级阈值、整板误报/漏放仍是现场待验证项。
</div>

## 四层对应：哪些在主案例里，哪些还没有

<table class="layers">
<thead>
<tr><th>层</th><th>主案例里怎么落</th><th>当前证据</th><th>现场缺口</th></tr>
</thead>
<tbody>
<tr>
<td><strong>评分层</strong></td>
<td>ROI 裁切、ONNX 推理、分数输出；板级按 max / mean / top2mean 聚合</td>
<td>SJD 同域 F1=0.9794、AUC=0.9998；SolDef 焊点 160×288 AUC=0.9052、Spec=73.44%</td>
<td>换相机、光源、板面后是否仍成立；概率未校准</td>
</tr>
<tr>
<td><strong>策略层</strong></td>
<td>阈值、REVIEW 带、漏放/误报代价；输出 PASS / REVIEW / REJECT</td>
<td>质量成本扫描、99 条动作、PASS 527 / REVIEW 42 / REJECT 51 / ESCAPE 6（炉前 626 张）</td>
<td>板级漏放 ≤2%、误报 ≤8%、复核率 ≤15% 未验</td>
</tr>
<tr>
<td><strong>执行层</strong></td>
<td>PLC 握手、分流机构、SCARA 取放、异常恢复</td>
<td>600 s baseline：placed 143、OEE 94.6%、UPH 858、P50 3.55 s</td>
<td>真机 I/O、节拍、卡料/复位、安全联锁</td>
</tr>
<tr>
<td><strong>追溯层</strong></td>
<td>MES 记录板号、模型版本、分数、处置、复核人</td>
<td>MES-lite、Historian、质量放行记录、99 条动作可追溯</td>
<td>批次/班次/审计字段、质量签字</td>
</tr>
</tbody>
</table>


## 握手约定：仿真里已按这个顺序跑通

<table class="handshake">
<thead>
<tr><th>信号角色</th><th>方向</th><th>携带内容</th><th>异常 / 边界</th></tr>
</thead>
<tbody>
<tr><td>触发</td><td>PLC → 相机</td><td>板号、工位、时间戳</td><td>相机超时→报警，板不进入分拣</td></tr>
<tr><td>评分</td><td>AI → PLC</td><td>板级分数、PASS/REVIEW/REJECT、模型版本</td><td>分数缺失/NaN→REVIEW，不自动放行</td></tr>
<tr><td>分流</td><td>PLC → SCARA</td><td>目标箱位、取放坐标、动作号</td><td>夹取失败→重试/复位，记录动作号</td></tr>
<tr><td>追溯</td><td>PLC/MES → Historian</td><td>板号、模型版本、分数、处置、复核人</td><td>追溯字段缺失→阻断放行</td></tr>
</tbody>
</table>

## 评审三问

<table class="qa">
<tbody>
<tr><td>这是产线落地吗？</td><td>不是。是 PLC × SCARA 仿真主案例 + 公开数据验证 + 现场采集协议；现场图未采集。</td></tr>
<tr><td>AUC=0.9998 说明什么？</td><td>只说明同域 SJD 复现的排序能力，不说明换相机/光源后的现场精度。</td></tr>
<tr><td>下一步怎么验证？</td><td>20 块代理板（10 OK/10 NG）→ 300 板试点；看板级漏放、误报、复核率与节拍。</td></tr>
</tbody>
</table>

## 30 秒讲法

> 我把 AOI 当成主案例里的可选质量门，而不是单独一个模型：PLC 触发相机，ROI 模型打分，按板聚合后走 PASS/REVIEW/REJECT，PLC 分流、SCARA 取放、MES 记录板号与模型版本。公开数据证明了 ROI 排序可学、域差真实存在；现场数据才能证明整板质量门可上线。

## 下一步只做一件事

**20 块代理板试拍**：10 OK / 10 NG，每板 ≥5 ROI，先验证光路、标签、板级聚合，不扩样本、不调公开阈值。

1. 按 `out/ai/field_aoi/` 模板录入 `capture.csv` 与 `labels.csv`。
2. 跑 `ai/aoi_field_eval.py` → `ai/aoi_field_board_eval.py` → 工作簿 `05 验收录入`。
3. 通过后再按 300 板清单扩；不通过就停在 C 方案，不进入产线叙事。

<div class="accept">现场验收口径：300 板 / ≥80 NG / ≥220 OK · 每板 ≥5 ROI · 板级漏放 ≤2% · 误报 ≤8% · 复核率 ≤15% · 分类型召回 ≥90%</div>

<div class="footerline">配套：C 方案收口页 · 现场数据采集与验收清单 · 9-sheet 采集模板 · 板级评估脚本</div>

<div class="boundary">
边界：当前没有现场图，也没有板级/批次级元数据；本页是主线叙事与试点入口，不是产线验收，不替代客户 MSA、安全验证与商务签字。
</div>
