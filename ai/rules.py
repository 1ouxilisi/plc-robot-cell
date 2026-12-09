"""规则回退：没有 API Key 或模型失败时，仍能给出可解释诊断。"""
from __future__ import annotations


def _diag(summary: str, root: str, evidence: list[str], actions: list[tuple[int, str, str]],
          severity: str, confidence: float) -> dict:
    return {
        "summary": summary,
        "root_cause": root,
        "evidence": evidence,
        "actions": [{"priority": p, "action": a, "owner": o} for p, a, o in actions],
        "severity": severity,
        "confidence": confidence,
    }


def rule_diagnosis(snap: dict) -> dict:
    k = snap["kpi"]
    alarms = {a["code"] for a in snap["alarms"]}
    supply = snap.get("supply_interval_s") or [0, 0]
    slow_supply = supply[0] >= 4.5
    scenario = snap.get("scenario", "")

    if scenario == "estop":
        return _diag(
            "急停注入后安全回路切断、故障锁存，复位后恢复生产。",
            "安全功能正常动作，产量损失来自 5 s 急停及其后的复位与重启。",
            [f"非计划停机 {k['unplanned_stop_s']} s，MTTR {k['mttr_s']} s",
             f"可用率 {k['availability_pct']}%，性能 {k['performance_pct']}%",
             f"产出 {k['placed']} 件，OEE {k['oee_pct']}%"],
            [(1, "复核急停响应链与复位条件，确认无旁路；按计划做安全功能测试", "EHS"),
             (2, "统计急停造成的重启损失，评估是否需要分段复位", "控制")],
            "medium", 0.86)

    if scenario == "starved" or slow_supply:
        return _diag(
            "机器人能力有富余，瓶颈在上游来料，不在 PLC 或机器人。",
            f"来料间隔约 {supply[0]:.1f}–{supply[1]:.1f} s，大于单元 3.81 s 的上料节拍，机器人频繁等料。",
            [f"UPH {k['uph']}，OEE {k['oee_pct']}%，性能仅 {k['performance_pct']}%",
             f"可用率 {k['availability_pct']}%，几乎无故障停机",
             f"产出 {k['placed']} 件，低于基线 143 件"],
            [(1, "核对上游缓存/供料节拍，把来料间隔压到 4.1 s 以内", "工艺"),
             (2, "若上游短期无法提速，增加缓存工位或双 lane 供料", "产线"),
             (3, "不要下调机器人速度，当前不是机器人瓶颈", "控制")],
            "medium", 0.92)

    if scenario == "fault_storm" or "FAULT_FREQ" in alarms:
        return _diag(
            "单元在 3% 故障率下仍维持 93% 左右 OEE，但可用率被非计划停机拖累。",
            "机器人故障频率升高，单次 MTTR 约 3 s，且每次故障丢弃手中工件。",
            [f"{k['faults']} 次故障，非计划停机 {k['unplanned_stop_s']} s，MTTR {k['mttr_s']} s",
             f"可用率 {k['availability_pct']}%，质量 {k['quality_pct']}%",
             f"报废 {k['scrap']} 件，产出 {k['placed']} 件"],
            [(1, "按故障码统计 Top 原因，先处理重复率最高的伺服/真空故障", "维修"),
             (2, "评估故障后自动重试与工件回收，减少每次故障的报废", "控制"),
             (3, "把 MTTR 纳入班组指标，备件与复位流程标准化", "生产")],
            "high", 0.9)

    if "CHATTER" in alarms and k["faults"] == 0:
        return _diag(
            "注入的光电抖动没有造成误启动，去抖逻辑有效。",
            "TON 120 ms 去抖把 30 ms 假信号滤除，启动条件未被误触发。",
            [f"注入 {k['chatter_events']} 次抖动，故障 {k['faults']} 次",
             f"产出 {k['placed']} 件，OEE {k['oee_pct']}%（与基线 143 件基本一致）",
             f"质量 {k['quality_pct']}%"],
            [(1, "保持 120 ms 去抖参数，并在换型/换传感器后复测", "控制"),
             (2, "增加 PE1 断线检测，区分“无件”和“传感器故障”", "维修")],
            "low", 0.88)

    if k["torque_ratio_pct"] >= 85:
        return _diag(
            "节拍正常但关节力矩余量偏小，存在过载风险。",
            f"最大力矩 {k['torque_nm']} N·m，占限值 {k['torque_ratio_pct']}%。",
            [f"最大关节速度 {k['max_joint_speed']} °/s",
             f"OEE {k['oee_pct']}%，UPH {k['uph']}"],
            [(1, "降低长距离搬运段的加速度，或调整料箱布局缩短力臂", "控制"),
             (2, "复核负载与夹具质量，确认 1.2 kg 假设", "机械")],
            "medium", 0.84)

    return _diag(
        "单元运行稳定，节拍与质量均在验收范围内。",
        "机器人单件节拍是主约束，来料与换箱未形成瓶颈。",
        [f"OEE {k['oee_pct']}%，UPH {k['uph']}，P50 {k['cycle_p50_s']} s",
         f"可用率 {k['availability_pct']}%，故障 {k['faults']} 次",
         f"质量 {k['quality_pct']}%，力矩占比 {k['torque_ratio_pct']}%"],
        [(1, "保持当前参数，继续用场景回归防止改版退化", "控制"),
         (2, "下一步优化取放重叠动作，压缩 3.55 s 单件节拍", "工艺")],
        "low", 0.8)
