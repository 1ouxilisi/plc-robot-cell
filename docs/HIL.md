# Modbus TCP HIL-lite

## 1. 定位

HIL-lite 把 **PLC 程序** 和 **单元仿真** 拆成两个执行体，通过真实的 Modbus TCP 请求交换 I/O：

```
单元仿真（RemotePLC 代理）
        ⇅  Modbus TCP（本机回环）
HilModbusServer（从站，过程映像）
        ⇅
LocalPLCDriver（主站线程，运行 SoftPLC）
```

它不是实机 HIL：没有真实 PLC、电气回路、硬实时和真实传感器；Modbus 走 `127.0.0.1`。它的价值是把“同一个进程里直接调用 `SoftPLC` 对象”改成“PLC 只能看到过程映像”，从而验证：

- PLC 程序的输入/输出地址映射是否完整；
- 单元侧的启动脉冲、Done 握手、故障锁存和换箱时序是否依赖了进程内共享状态；
- 换成 OpenPLC/CODESYS 时，单元侧代码是否还能不改。

## 2. 运行

```bash
cd plc-robot-cell
python -m pytest tests/test_hil.py -q          # 4 项 HIL 测试
python -m plc.hil --scenario baseline --port 15021 --out out/hil
```

默认 600 s，端口 15021。只读 HMI 用 15020，两者不要混用。输出：

- `out/hil/<scenario>/result.json`
- `out/hil/<scenario>/cycles.csv`
- `out/hil/<scenario>/timeline.csv`

## 3. 过程映像映射

### 3.1 离散输入（单元 → PLC，FC 02，起始 0）

| 偏移 | 地址 | 含义 |
| ---: | --- | --- |
| 0–7 | `%I0.0–%I0.7` | PE1、挡停位、机器人状态等 8 个离散输入 |
| 8 | `%I1.0` | `ROB_ERR` 机器人故障 |
| 9 | `%I1.1` | `ROB_BINB` 机器人请求 B 箱 |
| 10 | `%I1.4` | 安全回路就绪 |

共 11 位。`INPUT_ADDRS` 的顺序就是 Modbus 位序，新增输入时必须同时改 `plc/hil.py` 和 `plc/program.il` 的地址注释。

### 3.2 线圈（PLC → 单元，FC 01/05/0F，起始 0）

| 偏移 | 地址 | 含义 |
| ---: | --- | --- |
| 0–7 | `%Q0.0–%Q0.7` | 启动、挡停、输送线、三色灯等 8 个输出 |
| 8 | `%M0.0` | RUN |
| 9 | `%M0.1` | 循环中 CYC |
| 10 | `%M0.3` | FAULT |
| 11 | `%M1.1` | B 箱满 |
| 12 | `%M2.0` | 换箱中 |

共 13 个有效线圈，数据区按 16 位分配。

### 3.3 保持寄存器（PLC → 单元，FC 03/06/10，起始 0）

| 偏移 | 含义 |
| ---: | --- |
| 0–3 | C1–C4 计数器 |
| 4 | PLC 扫描计数（16 位截断） |
| 5 | 状态：0 stop / 1 run / 2 cycle / 3 fault / 4 binfull |

共 6 个有效寄存器，数据区按 16 位分配。

## 4. 一帧提交与扫描同步

初版把线圈写入和寄存器写入各算一次“输出更新”，单元读到线圈后立即进入下一拍，而 PLC 线程还在写寄存器。结果：

- 单元在 60,000 步里推进了 60,000 次输入代次；
- PLC 只完成 3,269 次扫描；
- PLC 定时器相对仿真时间变慢，600 s 只产出 126 件，OEE 91.4%。

修复方式：**寄存器写入作为一帧的 commit**。`LocalPLCDriver` 每扫描一次，先写线圈，再写寄存器；`RemotePLC.scan()` 只等寄存器代次。这样单元不会在输出只更新一半时提前走下一拍。

修复后：

| 指标 | 本地基线 | HIL-lite |
| --- | ---: | ---: |
| 600 s 产出 | 143 | 143 |
| 合格 / 返修 / 报废 | 140 / 3 / 2 | 140 / 3 / 2 |
| UPH | 858 | 858 |
| OEE | 94.6% | 94.6% |
| 故障 / 换箱 | 2 / 3 | 2 / 3 |
| PLC 扫描 / 单元步数 | — | 59,999 / 60,000 |

末步截断导致扫描数差 1，属于仿真边界。

## 5. 接 OpenPLC / CODESYS

当前 `LocalPLCDriver` 只是把现有 `SoftPLC` 包成 Modbus 主站线程，**不是 OpenPLC runtime**。要换成 OpenPLC：

1. 在 OpenPLC 中按上面的地址表建立 `%I`、`%Q`、`%M` 与保持寄存器映射；C1–C4 用 `%MW` 或 Modbus 寄存器地址。
2. 把 `plc/program.il` 的 17 个网络移植为 OpenPLC 支持的 IEC 61131-3 语言（LD/ST/IL），保持扫描周期 10 ms。
3. 让 OpenPLC 作为 Modbus TCP 主站，周期性写线圈与寄存器；必须保证“先写线圈、后写寄存器”，寄存器写入是帧提交。
4. 单元侧命令改为 `python -m cell.simulate --plc modbus --host <openplc-ip> --port 15021`（当前通过 `run_hil` 的 `RemotePLC` 注入；命令行入口可按需补）。
5. 用同一组 5 个场景对比产出、OEE、故障与换箱，差异应能由扫描周期和网络抖动解释。

## 6. 边界

- 本机回环，不含网络抖动、丢包、时钟漂移与硬实时调度。
- 不模拟真实 PLC 的输入滤波、模块诊断、看门狗与背板总线。
- 不是安全回路验证；安全功能仍按 `docs/安全评估.md` 的简化评估，不能替代认证。
- HIL 结果与本地基线一致，说明接口分层没有改变控制逻辑；不能外推为实机节拍。
- 当前 4 项测试覆盖协议回环、地址映射、6 s 短跑，以及 30 s HIL 与本地基线逐项一致；600 s 一致性由 `out/hil/baseline/result.json` 留档，未纳入常规 pytest（耗时约 60 s）。
