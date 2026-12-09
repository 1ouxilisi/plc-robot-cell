"""单元几何与工艺参数（单位：mm、s）。"""

# 输送线
BELT_START_X = -1500.0
BELT_END_X = 520.0
BELT_Y = 0.0
BELT_WIDTH = 160.0
BELT_SPEED = 300.0          # mm/s

# 工件
PART_LEN = 60.0
PART_W = 60.0
PART_H = 40.0
PART_GAP = 120.0            # 排队最小中心距

# 取放点
PICK_X = 420.0
PICK_Y = 0.0
PICK_Z = PART_H + 5.0       # 抓取面高度
SAFE_Z = 140.0

# 机器人
ROBOT_BASE = (150.0, -320.0)
HOME = (280.0, -120.0, 180.0)

# 料箱（A 合格品 / B 返修品）
BIN_A = (120.0, 240.0)
BIN_B = (-60.0, 240.0)
BIN_CAPACITY = 36
BIN_Z = 55.0

# 节拍与供给
SUPPLY_INTERVAL = (2.9, 4.1)   # 上游来料间隔，均匀分布
DEFECT_RATE = 0.018            # 来料不良率
ROBOT_FAULT_RATE = 0.0025      # 每个取放循环机器人故障概率
GRIP_RETRY_RATE = 0.012        # 首次抓取失败（真空未建立）概率
