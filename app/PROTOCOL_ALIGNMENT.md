# Dyad App ↔ 固件 BLE GATT 协议逐项核对与确认清单

> **核对对象**：
> - 契约文档：[`docs/CPL-05_ble_gatt_protocol.md`](../docs/CPL-05_ble_gatt_protocol.md)（`v1.1-Synced`）与 [`PROJECT_CHARTER.md`](../PROJECT_CHARTER.md)（`APP-01`~`APP-06`、`CPL-05`/`07`）
> - 底座 Stage 1 实装基线（只读核验）：`firmware/base/include/dyad_proto.h`、`dyad_hrs_codec.h`、`dyad_state.h`、`flash_ring.h`、`dyad_config.h`、`dyad_post.h`、`src/ble/dyad_ble.c`、`src/core/dyad_proto.c`、`src/core/dyad_state.c`、`src/core/flash_ring.c`、`src/main.c`、`prj.conf`
>
> **维护部门**：App 组（`app-bot`）  
> **核对目标**：在进入 Stage 2 Flutter 编码前，逐条确认 UUID、字节序、帧结构、双端电量、防丢/恢复阈值与双端 OTA 细节，并将所有未闭合项一次性对齐 `fw-bot`。

---

## 总览：协议项对齐状态矩阵

| 类别 | 协议项 / UUID | `CPL-05` 规范 | Stage 1 底座固件实装 | 对齐状态 | 关联待确认号 |
| :--- | :--- | :---: | :---: | :--- | :---: |
| **标准服务** | HRS `0x180D`（`0x2A37` + `0x2A38`） | 已定义 | 已实装（含动态接触位 + RR） | **已对齐** | — |
| **标准服务** | BAS `0x180F`（`0x2A19`） | 已定义（底座电量） | 已实装（Zephyr BAS） | **已对齐（仅底座）** | `Q-01` |
| **标准服务** | DIS `0x180A` | 已定义（型号/FW/HW） | 已实装（缺序列号/MAC） | **部分缺口** | `Q-05`, `Q-08` |
| **标准服务** | MCUBoot SMP `8D53DC1D-...` | 已列 Service UUID | Stage 1 未启用（二期） | **待 `CPL-07` 冻结** | `Q-10` |
| **自定义服务** | Service UUID `7A420000-...` | 仅写 Base `7A42xxxx` | 已实装 `0x0000` | **建议随 v1.2 补注** | `Q-12`（已闭合） |
| **实时融合帧** | `0x0001` Live Telemetry (24B) | Notify, 24B（`v1.1-Synced` 已统一 24B） | Read + Notify, 24B | **基本对齐，有语义细节** | `Q-01`, `Q-06`, `Q-07` |
| **控制指令** | `0x0002` Control Point | Write / Indicate（已登记 `0xF0`） | Write + Indicate（7B 响应 + `0xF0`） | **指令已对齐，配置缺回读/持久化，`0x10` 待扩展** | `Q-01`, `Q-03`, `Q-04` |
| **离线历史** | `0x0003` History Stream | 16B 记录 / 14 条分包 / CRC16（~90.9 天） | 已实装（`CRC16-CCITT`, 90.9 天） | **存在 `record_id` 断层（P0）** | `Q-02`, `Q-07` |
| **工程调试流** | `0x0004` Raw PPG Debug | 25Hz PPG + 3 轴（未定子帧布局） | 已实装（6B 头 + 1..5×8B, ≤46B） | **固件已定型，可随 v1.2 补注** | `Q-12`（已闭合） |
| **自检诊断** | `0x0005` POST Summary | 已登记（28B Read，`v1.1-Synced`） | 已实装（28B Read） | **已对齐（App 工程模式可复用）** | `Q-12`（已闭合） |
| **屏幕链路 3** | 屏幕直连 GATT / 白名单 / 翻转 / 语音 / OTA | 仅描述架构，无 UUID/帧定义 | Stage 2 待开发 | **二期未冻结（P0/P1）** | `Q-05`, `Q-09`, `Q-11`, `Q-13` |

---

## 一、连接拓扑、广播识别与链路参数核对

| 项目 | `CPL-05` 规范 | Stage 1 固件实装（`dyad_ble.c` / `prj.conf`） | App 侧对齐与注意事项 |
| :--- | :--- | :--- | :--- |
| **并发连接数** | `CONFIG_BT_MAX_CONN=2`（链路 1 屏幕 + 链路 2 App）；连入 1 台后须立刻重启广播 | 已完整实现（`ble_connected` 100ms 后重开广播直至满 2 连接） | App 重连逻辑需容忍短暂广播重启窗口（100–300 ms） |
| **广播载荷** | 未显式规定 Adv/ScanRsp 字段 | **Adv Data (20B)**：`Flags` + `UUID16(0x180D, 0x180F)` + `Complete Name("Dyad-Base")`<br>**ScanRsp (18B)**：`UUID128(7A420000-...)` | iOS 后台扫描不能稳定依赖 ScanRsp 与 Name，重连必须持久化 `remoteId`；前台扫描以 `7A420000-...` + Name 双重识别。多台设备并存时缺唯一后缀（见 `Q-08`） |
| **MTU & PHY** | 实时帧需 MTU ≥ 27；同步/OTA 切 `2M PHY + MTU 247B` | 已配置 `L2CAP_TX_MTU=247`、`DLE=251`、`2M PHY`；连接后底座主动发起 `bt_gatt_exchange_mtu` | Android 端仍由 App 显式调用 `requestMtu(247)` 兜底；iOS 自动协商（通常 185B–247B），App 端解析 `0x0003`/`0x0004` 必须按动态实际包长而非假设固定 230B/46B |
| **连接间隔** | 链路 2 日常：`100–200ms, Latency=4`；同步/OTA：`15–30ms` | `prj.conf` 当前静态配置：`MIN_INT=24 (30ms)`、`MAX_INT=40 (50ms)`、`LATENCY=0`、`TIMEOUT=400 (4s)` | iOS 无法由 App 主动下发连接间隔，必须由底座按业务态（日常 vs 同步/OTA）发 L2CAP Conn Param Update（见 `Q-08`） |

---

## 二、标准蓝牙服务逐项核对

### 1. Heart Rate Service（`0x180D`）

- **`0x2A37` Heart Rate Measurement（Notify）**：
  - 固件在 `src/core/dyad_hrs_codec.c` 自实现完整 Bluetooth SIG 规范（主动关闭阉割版 `CONFIG_BT_HRS`），与 `CPL-05` 100% 对齐：
    - `Flags` Byte (`Offset 0`)：
      - `Bit 0`：HR 格式（`0` = `uint8` 当 `hr <= 255`，`1` = `uint16 LE` 当 `hr > 255`）
      - `Bit 1..2`：Sensor Contact Status（`0b11` / `0x06` = 支持且检测到佩戴；`0b10` / `0x04` = 支持但未佩戴）
      - `Bit 4`：RR-Interval Present（`1` = 附带 `1..6` 个 `uint16 LE` RR 间隔，单位 **`1/1024 s`**，App 换算 `ms = rr1024 * 1000.0 / 1024.0`）
  - **App 侧消费策略**：`0x0001` 负责驱动主看板全部指标；`0x2A37` 用于高分辨率逐拍 RR-Interval 采集（精细 HRV 频域/散点分析）及验证第三方码表兼容性。
- **`0x2A38` Body Sensor Location（Read）**：固件返回 `0x02`（Wrist），已对齐。

### 2. Battery Service（`0x180F`）

- **`0x2A19` Battery Level（Read / Notify）**：
  - 固件通过 Zephyr BAS 推送底座电量 `0–100%`（由 `pwr_vbat_mv_to_soc()` 按 3.30–4.20 V 单节锂电分段 OCV 曲线换算，每 60s 或充电插拔边沿刷新）。
  - 仅覆盖底座单端，双端电量核对见第四节与 `Q-01`。

### 3. Device Information Service（`0x180A`）

- 当前固件 `prj.conf` 输出：
  - `Manufacturer Name (0x2A29)` = `"Dyad"`
  - `Model Number (0x2A24)` = `"Dyad-Base-EVT1"`
  - `Firmware Revision (0x2A26)` = `"0.1.0-stage1"`
  - `Hardware Revision (0x2A27)` = `"EVT1"`
- **核对缺口**：未启用 `Serial Number String (0x2A25)`。App 需要稳定硬件唯一标识（兼顾 iOS 无法读取 BLE MAC 地址的限制，详见 `Q-05` 与 `Q-08`）。

---

## 三、自定义核心服务逐特征核对（Base UUID：`7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401`）

> 主服务 UUID 在固件中定为 `7A420000-8F1C-4B6E-9D2A-31E509C8B401`；所有多字节整数统一 **Little-Endian**。

### 1. `0x0001` Live Telemetry（1 Hz 实时融合帧，固定 **24 Bytes**，属性：`Read | Notify`）

| Offset | Size | 字段 | 类型 | 单位 / 取值 / 哨兵值 | 核对结论与 App 处理规则 |
| :---: | :---: | :--- | :---: | :--- | :--- |
| `0` | 1 | `ver_flags` | `uint8` | Bit0:`worn`；Bit1:`hall_docked`；Bit2:`charging`；Bit3:`workout_active`；Bit4..7:`proto_ver`(`1`) | **注意**：固件中 `workout_active = workout_running && !workout_paused`。暂停态表现为 `workout_active=0 && workout_sec>0`（见 `Q-06`） |
| `1` | 1 | `hr_bpm` | `uint8` | BPM（脱腕或计算中为 `0`） | 已对齐 |
| `2` | 1 | `hr_conf` | `uint8` | `0–100`（%） | 固件已 clamp ≤100；`<50%` 时 UI 弱化/虚线显示 |
| `3` | 1 | `base_batt` | `uint8` | `0–100`（%） | 仅底座电量，不含屏幕电量（见 `Q-01`） |
| `4` | 2 | `hrv_rmssd` | `uint16` | `0.1 ms`（如 `425` = `42.5 ms`） | 已对齐 |
| `6` | 4 | `steps_today` | `uint32` | 步 | 需确认跨自然日清零策略（见 `Q-07`） |
| `10` | 4 | `workout_sec` | `uint32` | 秒（未开启为 `0`） | 与 `ver_flags.Bit3` 组合区分运行/暂停/停止 |
| `14` | 4 | `unix_ts` | `uint32` | UTC 秒 | 底座未校时重启后从 `0` 递增；App 连上后若检测到 `|phone_ts - dev_ts| > 5s` 立即发 `Opcode 0x01` 校时 |
| `18` | 1 | `hr_zone` | `uint8` | `0` 静息 / `1` 热身 / `2` 燃脂 / `3` 有氧 / `4` 无氧 / `5` 极限 | 固件默认参考 `HRmax=190`，需确认是否支持用户自定义最大心率同步区间划分 |
| `19` | 1 | `alert_code` | `uint8` | `0` 无 / `1` 心率超限 / `2` 低电(<15%) / `3` 皮温异常 / `4` 组间回落达标 / `5` 离体防丢 | 固件仲裁优先级：`1` > 锁存瞬态(`4`/`5`, 持续 5s) > `2` > `3`；已对齐 |
| `20` | 2 | `skin_temp_x100` | `int16` | `0.01 °C`；`INT16_MIN` (`-32768`/`0x8000`) 表示未贴装/不可用 | 已对齐；App 收到 `-32768` 存 `NULL` 并隐藏皮温显示 |
| `22` | 2 | `elev_gain_dm` | `uint16` | `0.1 m`；`SPA06-003` 未贴装填 `0` | `CPL-05` 写“今日/本次运动累计爬升”，语义有歧义（见 `Q-07`） |

> **文档对齐记录**：原草案检查项中的“20B 实时帧”笔误已在 `CPL-05 v1.1-Synced` 统一修正为 **24 Bytes**（`Q-12` 已闭合）。

---

### 2. `0x0002` Control Point（属性：`Write | Indicate`）

- **请求帧**：`[Opcode: 1B] [Seq: 1B] [Payload: 0..18B]`
- **响应帧（固件 `dyad_proto.c` 已实装，固定 7 Bytes，待补写入 `CPL-05`）**：
  - `[Opcode | 0x80 : 1B] [Seq : 1B] [Status : 1B] [Detail : uint32 LE]`
  - `Status`：`0`=`OK`，`1`=`ERR_LEN`，`2`=`ERR_ARG`，`3`=`ERR_UNKNOWN_OP`，`4`=`ERR_BUSY`
  - **并发注意**：固件每个连接槽仅支持 1 个 `ind_in_flight`，App 端必须严格串行队列发送指令（等待前一条 Indicate 或超时后再发下一条），否则会被固件静默跳过 ACK。

| Opcode | 名称 | 载荷格式（不含 2B 头） | 总长 | 固件参数校验与行为核对 | App 核对结论 |
| :---: | :--- | :--- | :---: | :--- | :--- |
| `0x01` | **同步时间** | `unix_ts(u32)` + `tz_offset_min(i16)` | 8B | `tz_offset_min ∈ [-720, +840]` | 已对齐；App 建链后自动下发 |
| `0x02` | **运动模式控制** | `action(u8)`: `0` 结束 / `1` 开始 / `2` 暂停或继续 | 3B | 非运动态发 `2` 返回 `ERR_ARG`；`1` 附带短震确认 | 建议核实暂停态回显约定（`Q-06`） |
| `0x03` | **触发底座震动** | `pattern(u8)`: `1` 短震 / `2` 双震 / `3` 长震 | 3B | 固件底层 PWM 硬限幅 `≤ 75%` 保护 0827 马达 | 已对齐 |
| `0x04` | **写入告警/防丢/恢复阈值** | `max_hr_bpm(u8)` + `recovery_hr_bpm(u8)` + `lost_alert_sec(u8)` | 5B | `max_hr`: `0`(关) 或 `80..230`（默认 `185`）；<br>`recovery_hr`: `0`(关) 或 `40..200`（默认 `0`）；<br>`lost_alert_sec`: `0`(关) 或 `1..255`（默认 `5`） | **重要核对点见下方专项说明 & `Q-03`/`Q-04`** |
| `0x05` | **请求离线历史同步** | `from_record_id(u32)` | 6B | Indicate `detail` 返回 `unread_count`；`start_id` 自动钳位至 `max(from, oldest, 1)` | **存在 `record_id` 断层（`Q-02`）** |
| `0x06` | **历史同步 ACK** | `acked_record_id(u32)` | 6B | 要求 `acked_record_id < next_record_id`；当前仅更新 RAM 水位未落 Flash | **需与 `Q-02` 一并确认** |
| `0x07` | **开关 PPG 原始调试流** | `enable(u8)`: `0` 关 / `1` 开 | 3B | 开启后自动拉起 `BMI270` 陀螺仪并推 `0x0004` | 已对齐；App 退出调试页须主动发 `0` 省电 |
| `0x10` | **上报屏幕状态**（屏幕发） | `screen_batt(u8: 0..100)` + `hall_state(u8: 0/1)` + *(v2.2 可选扩展 1B)* `screen_mode_flags(u8)` | 4B *(v2.2 扩展 5B 兼容)* | Stage 1 底座收 4B 写 `last_screen_batt` / `last_screen_hall`，**未向 App 透传**；架构 1 v2.2 拟扩展第 3 载荷字节 `screen_mode_flags` 统一上报右槽充电（`Bit1`）、45° 桌面时钟/AI 语音座（`Bit3`）与免防丢抑制（`Bit4`） | **见 `Q-01` / `Q-03`** |
| `0xF0` | **台架诊断**（`v1.1-Synced` 已登记） | `action(u8: 1..3)` + 可选 `param(u16)` | 3B/5B | `1`=重跑 POST；`2`=进 `<50µA` 台架休眠 N 秒；`3`=清零日步数/爬升 | 已对齐；仅限工程模式二级确认下发，普通 UI 严禁暴露 |

#### 专项核对 A：离体忘拿防丢震动开关
- **当前映射**：复用 `Opcode 0x04` 第 3 个载荷字节 `lost_alert_sec`——**`0` = 关闭防丢，`1..255` = 开启并设定断连延时秒数（默认 `5s`）**。
- **发现的 4 个关键问题**：
  1. **双链路并发漏报（高风险）**：Stage 1 `dyad_state.c` 判定条件为 `(!hall_docked) && ble_was_connected_undocked && (ble_conn_count == 0)`。在二期双链路并发下（屏幕 = 连接 1、手机 App = 连接 2），若用户将屏幕忘在器械上走远导致屏幕断连，但手机仍在身上保持连接，此时 `ble_conn_count` 从 `2` 降为 `1`（**不为 0**），**底座完全不会触发离体防丢震动**！（见 `Q-03`）
  2. **配置无持久化**：`Opcode 0x04` 仅写 RAM，底座复位/低电关机后回落默认值（`5s`），App 无法感知配置已重置。
  3. **配置无回读接口**：屏幕与 App 均可写 `0x04`，但没有任何只读特征或查询指令让 App 读取底座当前生效的 `(max_hr_bpm, recovery_hr_bpm, lost_alert_sec)`（见 `Q-04`）。
  4. **45° 桌面座免防丢协同（架构 1 v2.2 新增）**：屏幕置于 45° 桌面小斜座充当桌面时钟/AI 语音座、用户纯戴底座（无屏 WHOOP 模式）离开桌面时，若底座无免防丢状态豁免仍会误触发防丢震动；同步 `fw-bot` 评审结论，45° 桌面座**绝不放反极磁铁防互斥**，改由 **`ME-HC-1` 对角双磁防误触发 + 屏幕端 `BMI270` 45° 倾角判定**双重确认后经 `Opcode 0x10` 上报 `screen_mode_flags`（`Bit3=desk_stand_mode`、`Bit4=anti_loss_suppressed`），并由底座透传至 `0x0006` 主动抑制离体防丢告警（见 `Q-01` / `Q-03`）。

#### 专项核对 B：健身组间心率回落阈值配置
- **当前映射**：`Opcode 0x04` 第 2 个载荷字节 `recovery_hr_bpm`（`0` = 关闭，有效区间 `40..200 BPM`）。
- **固件实装触发机理解析**（App 需在 UI 说明并保持 Mock 行为一致）：
  - 仅在 `worn == true && hr_conf >= 50` 时评估；
  - 上膛迟滞：心率需先达到 **`recovery_hr_bpm + 5 BPM`** 才会置位 `recovery_armed`；
  - 触发回落：随后心率回落至 **`≤ recovery_hr_bpm`** 时触发短震确认 + `alert_code = 4`（锁存 5s）并自动撤膛，直到下一组心率再次超过 `+5 BPM` 重新上膛。
- **注意边界**：每次写 `Opcode 0x04` 时必须同时打包 3 个字段（`max_hr_bpm`、`recovery_hr_bpm`、`lost_alert_sec`），且会重置 `recovery_armed = false`。因此 App 修改任一单项设置时，必须基于本地最新配置快照（更佳方案是先支持固件配置回读 `Q-04`）组装完整 3 字节，避免误覆盖另外两项。

---

### 3. `0x0003` History Data Stream（14 天+ 离线 Flash 同步帧，属性：`Notify`）

- **存储容量核对**：
  - 已与 `CPL-05 v1.1-Synced` 对齐：净负载 16B/条理论 >170 天；固件 `flash_ring.h` 实际按 **32B/slot** 冗余存盘（含 `0x4459` 魔数、版本、`record_id`、16B 记录、`CRC16`），在 4,092 KB 历史区（1,023 扇区 × 128 slot）可存 **130,944 分钟 ≈ 90.9 天**——抗掉电能力更强，且远超 **14 天** 基线要求。
- **单条记录布局（16 Bytes，Little-Endian，与 `CPL-05` 100% 一致）**：
  - `[0..3] unix_ts (u32)` | `[4] avg_hr (u8)` | `[5] min_hr (u8)` | `[6] max_hr (u8)` | `[7] valid_pct (u8)` | `[8..9] steps_in_min (u16)` | `[10..11] rmssd_x10 (u16)` | `[12..13] skin_temp_x100 (i16, INT16_MIN=缺省)` | `[14..15] elev_delta_dm (i16)`
- **分包帧结构（固件 `dyad_proto.c` 实装）**：
  - Header（4B）：`[0..1] batch_seq (u16 LE, 从 0 自增)` | `[2] count (u8, 0..14)` | `[3] flags (u8: bit0=has_more(0x01), bit1=last(0x02))`
  - Payload：`count × 16B`（MTU ≥ 233 时满载 14 条 = 224B；低 MTU 时底座自动缩小 `count` 适配）
  - Trailer（2B）：`CRC16-CCITT`（**`poly = 0x1021, init = 0xFFFF`**，校验范围 `pkt[0 .. len-3]`，Little-Endian）
- **暴露的 P0 协议断层（必须进入二期前解决，见 `Q-02`）**：
  1. **App 无法获知真实 `record_id`**：`0x0003` 包头仅含 `batch_seq`，16B 记录仅含 `unix_ts`，不含 `record_id`。当底座环形覆盖旧扇区（`from_record_id < oldest_record_id` 被静默抬升）或 Flash 存在异常掉电 torn-write 跳号时，App 无法准确推算本批最后一条记录的真实 `record_id`，导致下一次断点续传 `0x05(from_record_id)` 与清理确认 `0x06(acked_record_id)` 可能漏数或报错（`acked_record_id >= next_record_id` 返回 `-EINVAL`）。
  2. **无单包重传与流控**：底座以 20 ms 固定周期连续 Notify 推包；若某包在 BLE 空中丢包或 CRC 校验失败，App 只能中止/超时后重新发 `0x05`，同样强依赖每批包携带准确的 `first_record_id` / `last_record_id`。
  3. **ACK 水位未持久化**：`flash_ring_ack()` 仅写 RAM，重启后 `acked_record_id` 归零，App 重连收到的 `unread_count` 会回退为全量记录数。

---

### 4. `0x0004` Raw PPG Debug Stream（工程调试流，属性：`Notify`）

- `CPL-05` 未定义字节格式；固件 `dyad_proto.c` 已定型如下（建议回写 `CPL-05`）：
  - Header（6B）：`[0..1] seq (u16 LE)` | `[2..5] base_uptime_ms (u32 LE)`
  - Samples（1..5 组 × 8B，满 5 组 = **46 Bytes** @ 5 Hz；MTU < 49 时降级 1 组 = 14B @ 25 Hz）：
    - `[+0..1] ppg_raw (u16 LE)` | `[+2..3] acc_x_mg (i16 LE)` | `[+4..5] acc_y_mg (i16 LE)` | `[+6..7] acc_z_mg (i16 LE)`
- App 工程模式将按此结构直接解码绘制波形并导出带时间戳的 CSV。

---

### 5. `0x0005` POST Diagnostic Summary（`CPL-05 v1.1-Synced` 已登记，固定 **28 Bytes**，属性：`Read`）

- 固件 `dyad_proto.c` + `dyad_post.c` 已实装 28B 硬件体检快照：
  - `[0..1] pass_mask (u16)`、`[2..3] warn_mask (u16)`（bit0..9 依次为 LFXO/BMI270/SPA06/EM7028/TMP117/FLASH/HALL/VBAT_ADC/MOTOR_LED/WDT）
  - `[4] bmi270_chip_id`、`[5] baro_chip_id`、`[6] em7028_pid`、`[7] lfxo_src`、`[8..9] tmp117_dev_id`、`[10..13] flash_jedec_id`
  - `[14..15] vbat_mv`、`[16..17] skin_temp_x100`、`[18..21] pressure_pa`、`[22..23] ppg_raw`、`[24..25] imu_norm_mg`
  - `[26] io_flags`（bit0=docked, bit1=vbus_present, bit2=charging）、`[27] post_overall`（`0=FAIL, 1=PASS, 2=PASS_WITH_WARN`）
- App 端将其纳入「工程诊断页」，无需 RTT 线缆即可一键验收整板硬件健康度。

---

## 四、双端电量上报专项核对（底座 `501420`/`401420` + 屏幕 v2 `502030` / 历史兼容 `201022`）

| 端侧 | 冻结电池规格（对齐 `CPL-01 v2.0-Frozen` & `Screen v2 方案 B`） | 当前协议通道 | App 侧缺口与对齐建议 |
| :--- | :--- | :--- | :--- |
| **底座端（Base）** | **首选 `501420 + 1S PCM`（`5.0×14.0×22.5 mm`, 实容 `95–135 mAh`） / 直插兼容 `401420 + 1S PCM`（`4.0×14.0×22.5 mm`, 实容 `75–110 mAh`）**（目标续航 ≥ 6–7 天；架构 1 v2.2 支持底面 A-4.0 触点合体直充落左槽，**合体落左槽仅充底座**、互不抽电） | `0x2A19` (BAS 0–100%) + `0x0001[3]` (`base_batt` 0–100%) + `0x0001[0].Bit2` (`charging`) + `0x0005[14..15]` (`vbat_mv`) | 协议按百分比传输，对电池容量选型无破坏；但**满电态（`PWR_CHG_FULL`）在 `0x0001` 中未与放电态区分**（`charging=0`），建议经 `0x0006` 的 `base_chg_state`（`0=放电/1=充电/2=充满`）显式透传；单节锂电 OCV 曲线由固件保证准确度，App 按 `DIS.HW_REV` 与本地配置电池容量估算剩余续航天数 |
| **屏幕端（Screen）** | **Screen v2 方案 B 主线冻结：`502030 + 1S PCM`（`5.2×21.0×32.5 mm`, `250 mAh` / 实容 `230–250 mAh`, PCM OCP `≥ 1.2 A`，右槽独立单向 5V 充电 `TP4057 ~147 mA` / 可选 `~196 mA`）**<br>*历史 v2.0 薄屏兼容标注：`201022`（`2.0×10×22 mm` 薄型软包锂电，独立单向 5V 充电，合体互不抽电）* | 屏幕经链路 1 发 `Opcode 0x10 [screen_batt, hall_state, (v2.2 扩展) screen_mode_flags]` 给底座；屏幕须单拆置右槽独立充电（合体互不抽电） | **关键缺口（`Q-01`）**：日常模式下屏幕不连 App（链路 3 默认关闭），而**底座收到 `0x10` 后未通过任何 GATT 特征转发给 App**！同时 `0x10` 须扩展 `screen_mode_flags` 携带右槽充电态（`Bit1`）、45° 桌面时钟/AI 语音座态（`Bit3`）与免防丢态（`Bit4`），并由 `0x0006` 附带 `last_seen_age_sec`（防止 App 展示过期旧电量）；App 按 `DIS.HW_REV` 区分 `502030`（`250 mAh`）与历史 `201022` 续航估算 |

---

## 五、双端 BLE OTA 流程核对（`CPL-07` 预对齐）

### 1. 底座端 OTA（nRF52840 / Zephyr MCUBoot SMP，走链路 2）

- **协议栈**：MCUBoot + MCUmgr SMP over BLE（Service `8D53DC1D-1DB7-4CD3-868B-8A527460AA84`，标准 Characteristic `DA2E7828-FBCE-4E01-AE9E-261174997C48`，CBOR 编解码）。
- **App 侧规划状态机**：
  1. **前置检查**：读取 `DIS.FW_REV` / `HW_REV` 校验固件包与硬件代次匹配（防止 EVT-1 与 v2.0 错刷）；检查底座电量 ≥ 20% 或处于充电中；提示用户暂停运动计时。
  2. **链路加速**：先停止 `0x0004` PPG 流与 `0x0003` 历史同步；切入 `15–30ms` 间隔 + `2M PHY` + `MTU 247B`（必要时固件侧临时断开链路 1 屏幕）。
  3. **分片上传**：经 `mcumgr_flutter` 写入外部 8MB Flash 前 4MB (`0x000000..0x3FFFFF`) Secondary Slot，实时展示百分比/速率/断点续传。
  4. **Test → Reboot → Confirm 安全闭环**：发 `Image Test` 标记 → 发 `Reset` → 底座重启由 MCUBoot 校验签名并试运行 → App 自动重连并验证新版本号 + `0x0005` POST 自检通过 → 下发 `Image Confirm` 锁定；若新固件启动异常，MCUBoot 下次复位自动回滚至旧槽不变砖。

### 2. 屏幕端 OTA（SF32LB52 / SiFli BLE OTA，走链路 3）

- **架构铁律**：屏幕固件与表盘资源**必须由 App 经链路 3 直连屏幕升级，严禁经底座 BLE 中转**。
- **当前状态**：`CPL-05` 尚未冻结链路 3 协议与 `CPL-07` 屏幕 OTA 细节（见 `Q-11`）。App 侧已抽象 `ScreenOtaService` 接口，待 `fw-bot` 屏幕子线确定采用 **SiFli 官方 BLE OTA SDK（原生桥接）** 还是 **自定义/公开 GATT 协议（纯 Dart 实现）** 后接入。

---

## 六、进入二期编码前须向 `fw-bot` 确认的协议清单

> 按阻塞级别排序，建议 `fw-bot` 逐项回复确认并同步回写 `docs/CPL-05_ble_gatt_protocol.md`（或新立 `CPL-07`）。

| 编号 | 级别 | 协议主题 | 现状与问题 | App 组建议方案 | 确认方 |
| :---: | :---: | :--- | :--- | :--- | :---: |
| **Q-01** | **P0** | **双端电量、右槽充电与 45° 桌面座状态向 App 转发** | 底座已收 `Opcode 0x10`，但 `0x0001` 与 `0x180F` 均不输出 `screen_batt`、屏幕在线态、合体校验与满电态（`PWR_CHG_FULL`）；`0x10` 亦缺屏幕右槽充电态、45° 桌面时钟/AI 语音座态与免防丢抑制位 | 建议底座新增只读/Notify 特征 **`0x0006`（Device Extended Status & Config）**，返回：`screen_batt(u8, 0xFF=未知)`、**`screen_mode_flags(u8)`**（`Bit0=online`、`Bit1=charging` 右槽充电中、`Bit2=hall_docked`、`Bit3=desk_stand_mode` 45° 桌面时钟/AI 语音座、`Bit4=anti_loss_suppressed` 免防丢抑制生效、`Bit5..7` 保留）、`screen_age_sec(u16)`、`base_vbat_mv(u16)`、`base_chg_state(u8: 0=放电/1=充电/2=充满)` + 当前生效阈值；同时 **`Opcode 0x10`** 扩展可选第 3 载荷字节 `screen_mode_flags(u8)`（4B→5B 向后兼容，覆盖桌面时钟/右槽充电上报；**同步 `fw-bot` 评审结论**：45° 桌面座靠 **`ME-HC-1` 对角双磁防误触发 + `BMI270` 45° 倾角判定**置位 `Bit3`/`Bit4`，**绝不放反极磁铁防互斥**） | `fw-bot` (Base + Screen) |
| **Q-02** | **P0** | **离线历史 `0x0003` 的 `record_id` 闭环与 ACK 持久化** | `0x0003` 仅传 `batch_seq` 与 `unix_ts`，不含 `record_id`，环绕/跳号时 App 无法精确发起 `0x05` 断点续传与 `0x06` ACK；且 `flash_ring_ack` 未落 Flash | ① `0x0003` 包头由 4B 扩展为 **8B**（新增 `uint32 first_record_id` 或在末尾附 `last_record_id`），**或**在 `0x05` Indicate 响应 `detail` 返回 `actual_start_record_id` 并在同步结束包回传 `last_record_id`；② 确认 `0x06` ACK 水位是否需要独立 Flash sector 持久化（或明确由 App 侧 SQLite 主导游标、底座无需持久化 ACK） | `fw-bot` (Base) |
| **Q-03** | **P0** | **双链路并发防丢与 45° 桌面座免防丢判定** | ① `dyad_state.c` 仅在 `ble_conn_count == 0` 时启动防丢计时，若 App 仍在线（`ble_conn_count == 1`）而屏幕离体断连，防丢震动会漏报；② 架构 1 v2.2 屏幕置于 45° 桌面小斜座充当桌面时钟/AI 语音座、用户纯戴底座（无屏 WHOOP 模式）离开时，若无豁免位会误报离体防丢 | ① 底座按对端角色区分「屏幕连接 (`screen_conn`)」与「App 连接」，离体防丢仅监听 **`screen_conn` 意外断连**，不受手机 App 在线状态影响；② **对齐 `0x0006` / `Opcode 0x10` `screen_mode_flags` 与 `fw-bot` 评审结论**：45° 桌面座**绝不放反极磁铁防互斥**，由 **`ME-HC-1` 对角双磁防误触发 + `BMI270` 45° 倾角判定**双重确认后，屏幕经 `Opcode 0x10` 上报 `Bit3=desk_stand_mode` 与 `Bit4=anti_loss_suppressed`；底座锁存并同步至 `0x0006`，在 `Bit4=1`（或底座处于未配屏无屏 WHOOP 纯戴态）时**主动抑制 `alert_code=5` 离体防丢震动与告警**，直至屏幕离座重连清除标志或重新合体归位 | `fw-bot` (Base + Screen) |
| **Q-04** | **P0** | **阈值配置（`0x04`）持久化与回读** | `max_hr_bpm`、`recovery_hr_bpm`、`lost_alert_sec` 仅存 RAM 且无回读接口；底座重启或屏幕修改后 App 界面将不同步 | ① 借助 Zephyr Settings / NVS（或独立 Flash 配置页）持久化 `0x04` 参数；② 通过 `Q-01` 的 `0x0006` 特征或 `0x0002` 查询指令支持 App 回读当前生效阈值 | `fw-bot` (Base) |
| **Q-05** | **P0** | **iOS 无法读取 BLE MAC 导致的屏幕配对阻塞** | `CPL-05` 第 4 节要求 App 将底座 MAC 地址 + 16B 秘钥写入屏幕白名单，但 iOS CoreBluetooth 严禁暴露外设真实 MAC | 底座须在 GATT 中暴露自身 6 字节静态蓝牙地址 + 地址类型（如写入 `DIS 0x2A25` 格式化串或 `0x0006` 固定字段），确保 iOS/Android App 均能一致读取并下发给屏幕 | `fw-bot` (Base + Screen) |
| **Q-06** | **P1** | **运动暂停态显式标识** | `0x0001` 的 `ver_flags.Bit3` 在暂停时为 `0`（需靠 `workout_sec > 0` 隐式反推） | 确认是否正式冻结「`workout_active=0 && workout_sec>0` 即为 Paused」约定，或后续在 `0x0006` 中给出显式枚举（`0=Idle, 1=Running, 2=Paused`） | `fw-bot` (Base + Screen) |
| **Q-07** | **P1** | **跨自然日清零、`elev_gain_dm` 语义与未校时记录** | ① `steps_today` / `elev_gain_dm` 目前未按 `unix_ts + tz_offset_min` 自动跨日归零；② `elev_gain_dm` 未明确是“今日累计”还是“本次运动累计”；③ 底座上电未校时时写入 Flash 的历史记录 `unix_ts` 从 `0` 起算 | ① 明确 Stage 2 跨日自动清零逻辑与 `elev_gain_dm` 统计口径；② 明确底座重启未校时前记录的 `unix_ts` 处理原则（建议固件在首次收到 `0x01` 前用 `unix_ts < 1700000000` 标记相对秒，或直接不写/由 App 按 `synced_ts - uptime` 兜底修正） | `fw-bot` (Base) |
| **Q-08** | **P1** | **动态连接参数与多机广播识别** | ① `prj.conf` 固定 30–50ms / Latency=0，未按 `CPL-05` 区分日常省电与同步高速；② 设备名固定 `"Dyad-Base"`，多机测试难区分 | ① 确认 Stage 2 底座是否按角色/同步态自动发起连接参数更新（日常 `100–200ms, Latency=4`；同步/OTA `15–30ms`）；② 建议广播名追加 4 位 MAC 尾号（如 `Dyad-Base-A1B2`）或填充 `DIS 0x2A25` | `fw-bot` (Base) |
| **Q-09** | **P1** | **链路 3 屏幕直连 GATT 规范（非 OTA 部分）** | `PROJECT_CHARTER` 要求 App 支持屏幕白名单配对、180° 翻转设置、表盘参数配置，但 `CPL-05` 尚未定义屏幕端 Service/Char UUID 与帧格式 | 需屏幕固件线在二期前补全链路 3 GATT 定义：广播名、触发方式、白名单写入帧（底座 MAC + 16B 秘钥）、屏幕 180° 翻转开关与回读 | `fw-bot` (Screen) |
| **Q-10** | **P1** | **底座 MCUBoot OTA 细则（`CPL-07`）** | 仅列 SMP Service UUID，未明确打包格式、电量门禁、分区布局与双连退让策略 | 确认：① 标准 SMP Char `DA2E7828-...`；② 包格式（`.bin` 还是 `dfu_application.zip`）；③ 最低电量门禁（建议 `≥20%` 或充电中）；④ 升级启动时底座是否主动断开链路 1 屏幕并停 PPG | `fw-bot` (Base) |
| **Q-11** | **P1** | **屏幕 SiFli BLE OTA 细则（`CPL-07`）** | `CPL-05` 未定义屏幕端 OTA UUID、打包格式与 SDK 依赖 | 明确 `SF32LB52` 采用 SiFli 官方移动 OTA SDK（需 App 原生桥接）还是公开 GATT 协议，并提供参考包结构与回滚保障方案 | `fw-bot` (Screen) |
| **Q-12** | **已闭合 (P2)** | **`CPL-05` 文档同步固件实装与笔误修正** | **`CPL-05 v1.1-Synced` 已完成核心同步**：`0x0005` POST Summary（28B Read）、`0xF0` 台架诊断扩展、`24B` 实时帧统一修正、32B/slot 约 90.9 天口径及 v2.0 电池基线均已落地登记 | **已闭合**；剩余细粒度子帧细节（`0x0000` 主服务 UUID、`0x0001` Read、`0x0002` 7B 响应帧、`0x0003` flags/CRC16、`0x0004` 46B 布局）随二期 `Q-01`~`Q-05` 冻结一并补注至 `CPL-05 v1.2-Frozen` | `fw-bot` (Base) |
| **Q-13** | **P1 / Stage 2** | **45° 桌面 AI 语音座通信路径（系统蓝牙语音链路 vs 可选 BYOK BLE 音频转发桥）** | Screen v2 方案 B（`SF32LB52-MOD` + `SPU0410HR5H-PB` 硅麦 + `NS4150B` + `1506` 喇叭）置于 45° 桌面小斜座时兼任桌面 AI 语音座（长按 2 点钟机械表冠按压键 `PA37` 触发语音 PTT，与 4 点钟独立侧键 `PA34` 严格隔离），但桌面 AI 语音通信路径尚未在「系统蓝牙音频链路」与「经 App 的 BLE 音频转发桥」之间冻结主副方案 | 严格恪守隐私优先、零强制云端与零订阅原则，建议双轨分层冻结：① **默认主路径（系统蓝牙语音链路）**：Screen v2 通过 `SF32LB52` 原生经典蓝牙 **HFP（16 kHz mSBC 双向语音）/ A2DP** 直连手机系统语音通道，2 点钟表冠 PTT 直接唤起系统语音助手或用户常用语音客户端，免 App 后台保活、iOS/Android 原生稳定且功耗/时延最优；② **可选进阶路径（BYOK BLE 音频转发桥）**：仅在二期链路 3 预留可选语音特征（低码率 OPUS/ADPCM 分包上行拾音 + 下行 TTS 播报），供用户在显式开启并自带 API Key（BYOK，密钥仅存本机安全区、App 默认仍保持零强制网络权限）时直连自选开源/自托管 AI 语音服务端；需联合评估 `SF32LB52` 经典蓝牙 HFP 与 BLE 双链路并存 RAM/射频预算及 PTT 状态机 | `fw-bot` (Screen) + `app-bot` |
