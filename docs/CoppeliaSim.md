# 可选后端：CoppeliaSim 3D 回放

定位：**可视化影子**，不是物理仿真后端，也不替代现有验收指标。

它读取 `out/scenarios/<scenario>/timeline.csv` 里的关节角、末端坐标、运行状态和三色灯状态，在 CoppeliaSim 里驱动一个简化场景：输送线、A/B 料箱、SCARA 两段连杆、末端工具、三色灯。PLC、运动学、动力学、OEE 仍由原 Python 仿真产生。

## 1. 安装

- CoppeliaSim 4.5+，保持 ZMQ Remote API 默认端口 `23000`。
- Python 客户端：

```bash
pip install coppeliasim-zmqremoteapi-client
```

不安装也能跑全部离线测试；只有真正连 3D 场景时才需要。

## 2. 运行

先启动 CoppeliaSim，新建空场景，然后：

```bash
# 1) 在空场景里创建可视化对象（只运行一次）
python -m coppeliasim.build_scene

# 2) 回放 baseline 时间线，10 倍速
python -m sim.coppeliasim --scenario baseline --speed 10

# 只看解析结果，不连 CoppeliaSim
python -m sim.coppeliasim --scenario baseline --dry-run

# 回放 600 帧后停，适合录屏
python -m sim.coppeliasim --scenario baseline --max-frames 600 --speed 5
```

可选参数：`--loop` 循环、`--host`、`--port`、`--timeline` 指定其他 CSV。

## 3. 对象映射

| alias | 含义 |
| --- | --- |
| `/RobotBase` | SCARA 基座 |
| `/Link1`、`/Link2` | 大臂、小臂 |
| `/Tool` | 末端工具点 |
| `/Conveyor` | 输送线 |
| `/BinA`、`/BinB` | A/B 料箱 |
| `/StackRed`、`/StackAmber`、`/StackGreen` | 三色灯 |

几何与颜色在 `coppeliasim/scene_manifest.json` 里，改尺寸不用改代码。

## 4. 边界

- 回放的是**已经跑完的时间线**，不是实时闭环；CoppeliaSim 里的碰撞/动力学不会反过来影响 PLC 或 OEE。
- 场景是简化可视化，不建模皮带摩擦、工件惯量、关节柔性、传感器噪声。
- 现有 5 个场景的 OEE、节拍、安全距离仍以 Python 仿真为准；3D 结果不混入验收指标。
- 当前开发机没有安装 CoppeliaSim，离线测试覆盖了姿态矩阵、时间线解析、场景构建调用和状态灯逻辑；首次在真实 CoppeliaSim 里运行若遇到 API 版本差异，按报错调整 `sim/coppeliasim.py` 即可。

## 5. 排错

- **连接失败**：确认 CoppeliaSim 已启动，ZMQ Remote API 端口是 `23000`，没有被防火墙挡住。
- **找不到 `/Link1`**：先运行 `python -m coppeliasim.build_scene`，并确认场景没有被清空。
- **重复对象**：`build_scene` 每次都会新建一套；在空场景里只运行一次，或手动删除旧对象。
- **回放太快/太慢**：调 `--speed`；`0` 表示不等待，直接跑完。
