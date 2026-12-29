# CPL-05 三端星型 BLE 并发通信与 GATT 协议规范（v1.1-Synced）

> **耦合三方**：嵌入式底座（nRF52840 / Zephyr）↔ 嵌入式屏幕（SF32LB52 / SiFli）↔ 手机 App（Flutter）  
> **状态**：**v1.1-Synced（已同步 Stage 1 底座实装与 Dyad v2.0 轻薄并排长续航电池/续航基线）**  
> **架构铁律**：**底座是唯一事实源（Single Source of Truth）**；底座与屏幕间零物理数据引脚，全程走 BLE；底座同时维持至多 2 条 BLE 连接（屏幕 + 手机并发）。

---

## 一、三端连接拓扑与角色定义

| 链路 | Central（主机） | Peripheral（从机） | 连接策略与参数 | 核心业务 |
| :---: | :--- | :--- | :--- | :--- |
| **链路 1** | **屏幕 (`SF32LB52`)** | **底座 (`nRF52840`)** | 拆离/亮屏：`Interval = 30–50ms`，`Latency = 0`；<br>息屏 >30s：主动断开进入深睡，唤醒直连白名单 MAC（**< 1s 回连**） | 1Hz 实时心率/步数/计时/双端状态 + 运动启停控制 |
| **链路 2** | **Flutter App** | **底座 (`nRF52840`)** | 日常：`Interval = 100–200ms`，`Latency = 4`；<br>历史同步/OTA：临时切 `15–30ms` + **2M PHY + MTU 247B** | 实时看板、PPG 原始流（调试）、Flash 历史同步、配置与底座 MCUBoot OTA |
| **链路 3** | **Flutter App** | **屏幕 (`SF32LB52`)** | **按需开启**：仅当屏幕进入“设置/升级模式”或 App 发起升级时开启广播 | 屏幕 SiFli BLE OTA、表盘图片/参数配置（不经过底座中转） |

> **底座 Zephyr `prj.conf` 核心开关**：
> ```ini
> CONFIG_BT=y
> CONFIG_BT_PERIPHERAL=y
> CONFIG_BT_MAX_CONN=2
> CONFIG_BT_HRS=n  # 自实现 SIG 标准 0x180D（支持动态 Sensor Contact + RR-Interval）
> CONFIG_BT_BAS=y
> CONFIG_BT_GATT_CLIENT=y
> CONFIG_BT_L2CAP_TX_MTU=247
> CONFIG_BT_BUF_ACL_RX_SIZE=251
> CONFIG_BT_BUF_ACL_TX_SIZE=251
> CONFIG_BT_USER_PHY_UPDATE=y
> ```
> **关键防坑**：当已连 1 台设备（如屏幕）时，底座**必须立刻重启不可定向/定向广播**，保证第二台设备（手机 App）随时能扫到并接入，直至满 2 连接！

---

## 二、底座 GATT 服务与 UUID 规划

### 1. 标准蓝牙服务（开箱兼容第三方码表/Keep/Strava）
* **Heart Rate Service (`0x180D`)**
  * `0x2A37` (Heart Rate Measurement, Notify)：标准心率 + RR-Interval（用于 HRV）+ 接触皮肤检测标志位（Sensor Contact Bit）
* **Battery Service (`0x180F`)**
  * `0x2A19` (Battery Level, Read / Notify)：底座电量 `0–100%`
* **Device Information Service (`0x180A`)**：型号、固件版本、硬件版本
* **MCUBoot SMP Service (`8D53DC1D-1DB7-4CD3-868B-8A527460AA84`)**：底座蓝牙 OTA 标准服务

### 2. 自定义 SplitBand 核心服务（Base UUID：`7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401`）

| Short UUID | Characteristic 名称 | 属性 | 消费者 | 用途 |
| :---: | :--- | :--- | :--- | :--- |
| `0x0001` | **Live Telemetry（1Hz 实时融合帧）** | Notify | 屏幕 & App | 单包 **24 字节**（MTU ≥ 27）推送全部实时指标（心率/HRV/步数/皮温/爬升/计时/时钟），屏幕订阅这 1 个特征即可驱动全部界面 |
| `0x0002` | **Control Point（控制指令）** | Write / Indicate | 屏幕 & App | 校时、启停运动计时、触发震动、切换工程 PPG 流、设置告警阈值、触发历史同步 |
| `0x0003` | **History Data Stream（离线历史块）** | Notify | App | 从底座 8MB Flash 批量推送历史分钟级记录（带 CRC16 与断点续传序号） |
| `0x0004` | **Raw PPG Debug Stream（可选）** | Notify | App（工程模式） | 按需开启 25Hz 原始绿光 PPG + 3 轴加速度打包帧，辅助标定精度 |
| `0x0005` | **Stage 1 POST Summary（上电自检摘要）** | Read | App / `nRF Connect` | 固定 **28 字节**，零 RTT 线缆即可核验 10 项 POST 掩码、全芯片 ID、VBAT 与传感器初值 |

---

## 三、核心二进制报文格式（Little-Endian，零 JSON 省电省带宽）

### 1. `0x0001` 实时融合帧（固定 **24 Bytes**，1Hz 推送，连接后需完成 MTU ≥ 27 协商）

| Offset | Size | 字段名 | 类型 | 说明 |
| :---: | :---: | :--- | :---: | :--- |
| `0` | 1 | `ver_flags` | `uint8` | Bit0: 已佩戴；Bit1: 霍尔合体态；Bit2: 底座充电中；Bit3: 运动计时运行中；Bit4..7: 协议版本(`1`) |
| `1` | 1 | `hr_bpm` | `uint8` | 实时心率（0 表示未佩戴/计算中） |
| `2` | 1 | `hr_conf` | `uint8` | 置信度 `0–100%`（屏幕可据此变灰或显示脉冲动画） |
| `3` | 1 | `base_batt` | `uint8` | 底座电量 `0–100%` |
| `4` | 2 | `hrv_rmssd` | `uint16` | 最近窗口 RMSSD（单位 `0.1 ms`） |
| `6` | 4 | `steps_today` | `uint32` | 今日累计步数 |
| `10` | 4 | `workout_sec` | `uint32` | 当前运动已持续秒数（未开启为 0） |
| `14` | 4 | `unix_ts` | `uint32` | 当前 UTC Unix 时间戳（秒），屏幕直接同步时钟无需独立 RTC 校时！ |
| `18` | 1 | `hr_zone` | `uint8` | `0` 静息 / `1` 热身 / `2` 燃脂 / `3` 有氧 / `4` 无氧 / `5` 极限 |
| `19` | 1 | `alert_code` | `uint8` | `0` 无 / `1` 心率超上限告警 / `2` 底座低电(<15%) / `3` 皮温异常偏移 / `4` 健身组间心率回落达标 / `5` 离体防丢提醒 |
| `20` | 2 | `skin_temp_x100` | `int16` | 实时皮肤温度（单位 `0.01 °C`，如 `3345` = `33.45 °C`；`INT16_MIN` 表示传感器未贴装） |
| `22` | 2 | `elev_gain_dm` | `uint16` | 今日/本次运动累计爬升高度（单位 `0.1 m`，由 `SPA06-003` / 兼容 `SPL06-001` 计算；未贴装填 `0`） |

### 2. `0x0002` 控制指令帧（Write）

格式：`[Opcode: 1B] [Seq: 1B] [Payload: 0..18B]`

| Opcode | 发起方 | 功能 | Payload 定义 |
| :---: | :---: | :--- | :--- |
| `0x01` | App | **同步时间** | `uint32 unix_ts` + `int16 tz_offset_min` |
| `0x02` | 屏幕 / App | **运动模式控制** | `uint8 action` (`0`: 结束, `1`: 开始, `2`: 暂停/继续) |
| `0x03` | 屏幕 / App | **触发底座震动** | `uint8 pattern` (`1`: 短震确认, `2`: 双震提醒, `3`: 长震告警) |
| `0x04` | App / 屏幕 | **写入告警、防丢与健身恢复阈值** | `uint8 max_hr_bpm` + `uint8 recovery_hr_bpm`（组间回落目标，0=关）+ `uint8 lost_alert_sec`（离体断连防丢秒数，默认 5s） |
| `0x05` | App | **请求离线历史同步** | `uint32 from_record_id`（断点续传起始序号） |
| `0x06` | App | **历史同步 ACK 确认** | `uint32 acked_record_id`（确认落盘，底座可回收空间） |
| `0x07` | App | **开关 PPG 原始调试流** | `uint8 enable` (`0`: 关, `1`: 开 25Hz 原始流) |
| `0x10` | 屏幕 | **上报屏幕自身状态** | `uint8 screen_batt` + `uint8 hall_state`（用于合体状态双端交叉校验） |
| `0xF0` | App / 台架 | **Stage 1 诊断扩展（可选）** | `uint8 action` (`0x01`: 重跑 POST, `0x02`: 进低功耗台架休眠 + `uint16 sec`, `0x03`: 清零日计步/爬升) |

### 3. `0x0003` 离线历史记录（分钟级 4 字节对齐紧凑结构，每条 **16 Bytes**）

* 单条：`[uint32 unix_ts][uint8 avg_hr][uint8 min_hr][uint8 max_hr][uint8 valid_pct][uint16 steps_in_min][uint16 rmssd_x10][int16 skin_temp_x100][int16 elev_delta_dm]`
* 1 天 1440 分钟净数据仅占 **23.0 KB**；8MB Flash 预留 4MB 给 OTA + 4092 KB 给数据（按每条 32B 含槽位魔数/序号/CRC16 冗余落盘约可循环保存 **~90.9 天**，净负载口径 > 170 天）！
* 传输打包：MTU=247B 下每包 Notify 打包 **14 条记录（224B）+ 4B 包头（`batch_seq` + `count`）+ 2B `CRC16`**；同步 1 天完整数据仅需 **103 个 BLE 包（< 2.5 秒）**。

---

## 四、无物理引脚下的「绑定与自动配对」方案

1. **常规绑定（经 App）**：App 扫描绑定底座后，在“配对屏幕”步骤将底座 MAC 地址与 16 字节共享配对秘钥写入屏幕端 Flash 白名单；之后屏幕永久只认这块底座。
2. **无 App 近场魔法配对（兜底）**：
   * 屏幕滑入底座合体（双方霍尔均检测到在位）→ 长按屏幕侧键 3 秒进入配对模式；
   * 底座在检测到霍尔在位且短按/收到绑定请求窗口内，临时将广播功率降至 **`-20 dBm`（仅 ~2–3 cm 可接收）** 并置位广播包 `PAIRING_FLAG`；
   * 屏幕只扫描 `RSSI > -45 dBm` 且带 `PAIRING_FLAG` 的底座，自动完成唯一绑定并震动确认。

---

## 五、Dyad v2.0 底座电池规格、电量上报与续航基线

为配合 **Dyad v2.0 轻薄并排长续航架构**（`Base_Main v3` + `Base_OptSub v3`，全部 31 路 `CPL-03` 引脚不变；与 `mechanical/params.json`、`procurement/PROCUREMENT_BOM_V2_FINAL.md` 100% 冻结对齐），底座端电池与充电规格更新如下，且对 GATT 协议（`0x180F` BAS、`0x0001` `base_batt` / `ver_flags` / `alert_code`）**零破坏性兼容**：

| 项目 | 旧规格（v1.x `301224`） | **首选满配（v2.0 `501420 + 1S PCM`）** | **直插兼容（v2.0 `401420 + 1S PCM`）** | 协议与软件说明 |
| :--- | :---: | :---: | :---: | :--- |
| **外形尺寸（含 1S PCM）** | `3.0×12.0×24 mm` | **`5.0×14.0×22.5 mm`** | **`4.0×14.0×22.5 mm`** | 底座 `-X` 全深电池仓（`14.3×22.7/23.4×5.07 mm`）直插兼容 |
| **电芯实测容量** | 75–85 mAh | **95–135 mAh**<br>*(典型 `115 mAh`)* | **75–110 mAh**<br>*(典型 `~92.5 mAh`)* | 同为 3.7V/4.2V 单节常规软包 LiPo（非 4.35V 高压电芯），`VBAT_ADC` 3300–4200 mV OCV 查表通用 |
| **充电电流 (`TP4057-42`)** | ~67 mA (`Rprog=15 kΩ`) | **~100 mA** (`Rprog=10 kΩ`, **`0.74C–1.05C`**) | **~100 mA** (`Rprog=10 kΩ`, `0.91C–1.33C`) | `VBUS_DET (P0.07)` + `CHRG_STAT# (P0.26)` 直接映射至 `ver_flags` Bit2；若选 `<95 mAh` `401420` 需严格 `≤1C` 可手换 `R2=12 kΩ`（~83 mA） |
| **0→100% 充满估算** | ~1.4–1.6 h | **~1.2–1.7 h**<br>*(典型 115 mAh 约 `1.4–1.5 h`)* | **~1.0–1.4 h**<br>*(换 `12 kΩ` 约 `1.2–1.7 h`)* | CC + CV 全程，截止电流 ~10 mA 时 `CHRG_STAT#` 释放报满 |
| **低电告警 (`alert_code=2`)** | `<15%` (~11.3–12.8 mAh) | **`<15%` (~14.3–20.3 mAh)**<br>*(典型 ~17.3 mAh)* | **`<15%` (~11.3–16.5 mAh)**<br>*(典型 ~13.9 mAh)* | 首选 `501420` 告警后典型仍留有 ≥1 天缓冲续航（~20–50 小时，视功耗工况而定） |
| **24/7 连续 25 Hz PPG 续航**<br>*(日均 ~0.60–0.70 mA，90% 有效容量)* | ~4.0–5.3 天<br>*(80 mAh 约 4.3–5.0 天)* | **~5.1–8.4 天**<br>*(典型 115 mAh 约 `6.2–7.2 天`)* | **~4.0–6.9 天**<br>*(典型 92.5 mAh 约 `5.0–5.8 天`)* | 底座常规 BLE 连接（App 100–200ms Latency=4 + 屏幕按需回连）+ BMI270 25Hz Accel + EM7028 25Hz + TMP117 5s One-Shot + SPA06 1Hz |
| **日常混合 / 静息节电续航**<br>*(日均 ~0.40–0.45 mA，含离腕休眠)* | ~6.3–8.0 天<br>*(80 mAh 约 6.7–7.5 天)* | **~7.9–12.7 天**<br>*(典型 115 mAh 约 `9.6–10.8 天`)* | **~6.3–10.3 天**<br>*(典型 92.5 mAh 约 `7.7–8.7 天`)* | 静态休眠 `<30–50 µA`（`RT9080` + LFXO + PORT SENSE + Flash DPD） |

---

## 六、合体 / 拆离协同状态机（`CPL-06` 依据）

```text
[合体休眠态] ──(霍尔上升沿：屏幕滑出)──▶ 屏幕立刻唤醒(50ms) → 切入「离体大字实时心率页」
                                          → 直连白名单底座(<1s) → 订阅 0x0001 1Hz 刷新
     ▲                                                  │
     │                                       (无操作 > 5min 且心率静止)
(霍尔下降沿：屏幕滑入)                                    ▼
     │                                    屏幕自动息屏 + 断开 BLE 进入深睡
     └────── 底座短震 80ms 确认锁紧 ◀──── (按侧键随时 <1s 秒连唤醒)
```

---

## 七、冻结签字检查项（CPL-05 Gate）

- [x] 底座端 GATT 协议编解码、24B 实时帧结构、16B 历史批帧 CRC16 与小端字节序已在 `firmware/base` 主机侧 7/7 单元测试通过（含 `-Werror` + ASan/UBSan）
- [ ] 屏幕/App 组与底座三方完成 UUID 与 24B 实时帧联调确认，App 组基于本文档编写虚拟手环 Mock 数据生成器
- [ ] 底座与屏幕在开发板飞线阶段（W4）完成双链路并发压力测试（屏幕 1Hz 实时 + App 同步历史同时运行 30 分钟零断链）
