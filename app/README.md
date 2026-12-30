# Dyad Companion App（Flutter 跨平台二期架构基线）

> **负责部门**：App 组（`app-bot`）  
> **目标平台**：iOS 15+ / Android 10+（Flutter 3.x / Dart 3.x）  
> **核心铁律**：**隐私优先、纯本地 SQLite 存储、零云端强绑定、零订阅付费墙**；严格以 [`docs/CPL-05_ble_gatt_protocol.md`](../docs/CPL-05_ble_gatt_protocol.md) 与底座为唯一事实源（Single Source of Truth）。  
> **当前状态**：Stage 2 架构与协议基线已冻结就绪；严格遵守项目冲刺纪律，不干扰 Stage 1 底座硬件/结构/固件闭环。

---

## 一、一期（Stage 1）与二期（Stage 2）边界

| 阶段 | 职责边界 | 验收/联调方式 | 是否创建 Flutter 工程源码 |
| :--- | :--- | :--- | :---: |
| **Stage 1（当前）** | 仅维护 `app/` 架构基线、[`PROTOCOL_ALIGNMENT.md`](PROTOCOL_ALIGNMENT.md) 协议逐项核对清单与二期数据模型草案；底座真机 bring-up 阶段使用 `nRF Connect` + SEGGER RTT 零门槛验证，App 不阻塞一阶段闭环 | `fw-bot` 与 `app-bot` 围绕 `PROTOCOL_ALIGNMENT.md` 完成协议签字 | **否**（避免向主仓灌入半成品脚手架） |
| **Stage 2（二期编码）** | 按 [`PROJECT_CHARTER.md`](../PROJECT_CHARTER.md) `APP-01` ~ `APP-06` 启动完整 Flutter 工程：BLE 双链路/双设备管理、1Hz 实时看板、14 天+ Flash 离线同步与本地健康报告、工程 PPG 调试与 CSV 导出、设备阈值/防丢设置、双端 BLE OTA（`CPL-07`） | 先用内置 **Mock 虚拟手环模拟器** 完成 100% 协议与 UI 闭环，再无缝切真机（兼容 EVT-1 与 v2.0 轻薄底座） | **是**（M1 协议签字后初始化 `pubspec.yaml` 与 `lib/`） |

**Stage 2 编码启动门禁（Entry Gate）**：
1. `fw-bot` 确认 [`PROTOCOL_ALIGNMENT.md`](PROTOCOL_ALIGNMENT.md) 中全部 `P0` 协议问题（双端电量转发、历史同步 `record_id` 对齐、双连防丢触发判定、iOS 获取底座 MAC 方式）；
2. `CPL-07`（底座 MCUBoot SMP + 屏幕 SiFli BLE OTA）规格签字落地。

---

## 二、技术栈选型（克制、零云端、易维护）

| 层次 | 选型 | 工程选型理由 |
| :--- | :--- | :--- |
| **跨平台框架** | `Flutter 3.24+`（Dart 3.x） | 单套代码覆盖 iOS / Android；二进制 `ByteData` 编解码与自定义 Canvas 波形渲染性能稳定 |
| **BLE 通信层** | `flutter_blue_plus` | iOS CoreBluetooth / Android GATT 生态最成熟；支持 MTU 247 协商、Indicate/Notify 并发、Android 连接优先级切换与状态监听 |
| **状态管理** | `flutter_riverpod`（`Notifier` / `StreamProvider`） | 显式依赖注入，便于在 DI 层一键切换 **Real BLE** 与 **Mock 虚拟手环**；无 `BuildContext` 强耦合，单元测试友好 |
| **本地数据库** | `drift`（SQLite + WAL 模式） | 编译期类型安全 SQL、支持大批量事务写入（14 天 20,160 条分钟记录单事务落盘 < 300 ms）、内置 `MigrationStrategy` 平滑适配 v1 → v2 传感器扩展 |
| **数据可视化** | `fl_chart`（统计趋势）+ 自绘 `CustomPainter`（实时波形） | 日/周心率与 HRV 统计图用 `fl_chart`；25 Hz 工程 PPG 调试波形直接走 `CustomPainter` 固定环形缓冲，确保 60 FPS 零 GC 抖动 |
| **底座 BLE OTA** | `mcumgr_flutter` | 封装 Nordic 官方 iOS/Android Device Manager，原生支持 Zephyr MCUBoot SMP (`8D53DC1D-...`) 的 Test / Confirm / 自动回滚状态机 |
| **屏幕 BLE OTA** | 待 `CPL-07` 冻结（纯 GATT 协议或原生 MethodChannel 桥接 SiFli SDK） | 屏幕走链路 3 独立广播直连 App，不经过底座中转 |
| **数据导出** | `csv` + `share_plus` | 纯离线导出分钟历史、运动记录与 25 Hz 原始 PPG/IMU 波形 CSV，用于桌面端对比心电胸带精度 |

**隐私与零云端硬约束**：
- **零账号系统 / 零遥测 / 零订阅**：App 无强制登录页、不请求与蓝牙/导出无关的隐私权限，默认不申请网络访问（仅可选本地文件导入或用户主动检查开源 GitHub Release 固件包）。
- **数据主权完全归用户**：全部健康数据仅存本机 SQLite；支持一键导出标准 CSV / SQLite 备份与彻底清空本地数据。

---

## 三、Flutter 二期工程目录规划（Clean Feature-First）

```text
app/
├── README.md                              # 本文件（架构基线、边界与 Mock 方案）
├── PROTOCOL_ALIGNMENT.md                  # CPL-05 逐项核对与待 fw-bot 确认清单
└── dyad_app/                              # [Stage 2 初始化] Flutter 工程根目录
    ├── pubspec.yaml
    ├── lib/
    │   ├── main.dart                      # 入口与 Riverpod ProviderScope（支持 Mock/Real 模式切换）
    │   ├── app.dart                       # 路由（go_router）与暗色/亮色极简主题
    │   ├── core/
    │   │   ├── ble/
    │   │   │   ├── dyad_uuids.dart        # CPL-05 全部标准 + 7A42xxxx UUID 常量
    │   │   │   ├── ble_transport.dart     # 传输层抽象接口（屏蔽 Real / Mock 差异）
    │   │   │   ├── cpl05_codec.dart       # 0x0001..0x0005 + 0x0006(二期扩展) + 0x2A37 Little-Endian 编解码
    │   │   │   ├── crc16_ccitt.dart       # poly=0x1021, init=0xFFFF（与固件逐字节一致）
    │   │   │   └── conn_state_machine.dart# 扫描、MTU=247 协商、自动校时、指数退避重连
    │   │   ├── db/
    │   │   │   ├── app_database.dart      # drift SQLite 定义与 Schema Migration
    │   │   │   ├── tables/                # bonded_devices / minute_records / workouts / configs
    │   │   │   └── daos/                  # 增量批量 upsert、日/周聚合查询、CSV 导出查询
    │   │   └── utils/
    │   │       ├── hr_zones.dart          # 心率区间与 HRV RMSSD 计算工具
    │   │       └── csv_exporter.dart      # 离线分钟记录 & 25Hz PPG 调试数据导出
    │   ├── data/
    │   │   ├── ble/
    │   │   │   ├── fbp_ble_transport.dart # flutter_blue_plus 真实蓝牙实现
    │   │   │   └── mock_band_transport.dart # 内置 Mock 虚拟手环协议引擎（字节级仿真）
    │   │   ├── ota/
    │   │   │   ├── base_mcuboot_ota.dart  # 底座 MCUBoot SMP 升级器
    │   │   │   └── screen_sifli_ota.dart  # 屏幕 SiFli BLE OTA 升级器（待 CPL-07）
    │   │   └── repositories/
    │   │       ├── device_repository.dart # 底座/屏幕配对、状态、阈值与双端电量聚合
    │   │       ├── telemetry_repository.dart # 1Hz 实时流、HRS RR 流、告警事件流
    │   │       └── history_sync_repository.dart # 0x05 -> 0x0003 -> CRC -> 入库 -> 0x06 ACK
    │   └── features/
    │       ├── onboarding_pair/           # 无屏 WHOOP 独立激活（仅绑底座即用）+ 可选链路 3 辅助配对屏幕白名单
    │       ├── dashboard/                 # 实时心率/皮温/步数/爬升 + 合体/底座底充双端独立电量胶囊（提示“合体落左槽仅充底座，屏幕单拆置右槽充”）+ 45° 桌面时钟/AI 语音座免防丢态
    │       ├── workout/                   # 实时运动看板、心率区间条、健身组间心率回落提示
    │       ├── history_report/            # 日/周静息心率、HRV、皮温趋势、步数与 CSV 导出
    │       ├── device_settings/           # 震动测试、最大心率/组间回落/离体防丢配置（含 45° 桌面座免防丢协同）、屏幕 180° 翻转与双键说明
    │       ├── ota_upgrade/               # 双端固件版本检测、本地包选择、升级进度与回滚提示
    │       └── engineering_debug/         # Stage 1/2 工程模式：0x0005 POST 体检表 + 0x0004 25Hz PPG 波形 + Mock 控制台
    └── test/
        ├── core/ble/
        │   ├── cpl05_codec_golden_test.dart # 直接对齐 firmware/base/tests/test_proto_and_hrs.c 测试向量
        │   └── history_sync_sm_test.dart    # 丢包、CRC 错误、断点续传、跨日与未校时记录测试
        ├── data/mock/
        │   └── mock_band_transport_test.dart
        └── db/
            └── drift_migration_test.dart
```

### 核心前端模块架构说明（对齐架构 1 v2.2）

- **`onboarding_pair/`（无屏 WHOOP 独立激活优先）**：支持仅绑定底座即完成开箱激活与 24/7 无屏生命体征记录（不将“配对屏幕”设为前置阻塞步骤）；用户纯戴底座（可扣装磁吸平底盖）即可直接使用全部监测、历史同步与本地健康报告功能，后续随时在设备页按需经链路 3 写入底座静态 MAC 与 16B 白名单秘钥增配屏幕（或使用近场魔法配对兜底）。
- **`dashboard/`（合体 / 底座底充双端独立电量胶囊 + 45° 桌面时钟/AI 语音座免防丢态）**：
  - **双端独立电量胶囊**：顶部状态栏始终将「底座」与「屏幕」拆分为两颗独立电量胶囊（分别展示放电 / 充电中 / 已充满 `PWR_CHG_FULL` 与估算剩余续航），无屏模式下自动收敛为单底座胶囊；当底座以合体态经底面 A-4.0 触点落入充电座左槽时，仅底座胶囊切入充电/满电态，屏幕胶囊维持独立电量显示，并在状态条明确提示**“合体落左槽仅充底座，屏幕单拆置右槽充”**（严格遵守合体互不抽电物理铁律）。
  - **45° 桌面时钟 / AI 语音座免防丢模式**：当 `0x0006` 扩展状态上报 `screen_mode_flags` 置位 `Bit3=desk_stand_mode` 与 `Bit4=anti_loss_suppressed` 时，看板自动展示「45° 桌面时钟/AI 语音座待命 · 离体防丢已暂停」徽标并切入无屏 WHOOP 纯戴视图，确保用户纯戴底座离开桌面时不触发误报防丢震动或弹窗，摘离斜座后自动恢复防丢监控。

---

## 四、本地 SQLite（`drift`）核心数据模型草案

为保证 **Stage 1 EVT-1 → v2.0 轻薄架构**（如电池容量迭代、`SPA06` 可选空贴、`EVT-2` 光学子板升级 `MAX86141` 等）平滑兼容，数据库从 Schema v1 即预留硬件代次与版本字段：

| 数据表 | 主键 / 唯一约束 | 核心字段 | 说明 |
| :--- | :--- | :--- | :--- |
| `bonded_devices` | `device_id` (`TEXT`, PK) | `role` (`base`/`screen`), `remote_id` (iOS UUID / Android MAC), `ble_static_mac` (6B hex), `model_name`, `hw_rev`, `fw_rev`, `battery_capacity_mah`, `pair_secret_hex`, `paired_at_ts` | 区分底座与屏幕；`hw_rev` 决定前端能力开关与容量续航估算 |
| `minute_records` | `(device_id, unix_ts)` (`UNIQUE`) | `record_id` (`INT`, nullable), `avg_hr`, `min_hr`, `max_hr`, `valid_pct`, `steps_in_min`, `rmssd_x10`, `skin_temp_x100` (`NULL` 表示 `INT16_MIN`/未贴装), `elev_delta_dm`, `time_synced` (`BOOL`) | 严格映射 `0x0003` 16B 记录；单日 1,440 行，1 年仅 ~52.5 万行（SQLite 占用 < 30 MB） |
| `workout_sessions` | `session_id` (`TEXT`, PK) | `device_id`, `started_at_ts`, `ended_at_ts`, `duration_sec`, `avg_hr`, `max_hr`, `steps_delta`, `elev_gain_dm`, `recovery_hits`, `zone_secs_json` | 由实时运动控制或历史片段汇总生成，支持本地标注运动类型 |
| `device_configs` | `device_id` (`TEXT`, PK) | `max_hr_bpm`, `recovery_hr_bpm`, `lost_alert_sec`, `screen_rotation_180`, `dirty_pending_sync` (`BOOL`), `updated_at_ts` | 本地持久化配置；若固件重启恢复 RAM 默认值，App 重连时可对比并按需自动下发 |
| `sync_watermarks` | `device_id` (`TEXT`, PK) | `last_acked_record_id`, `last_synced_unix_ts`, `last_sync_at_ts`, `total_synced_records` | 驱动 `Opcode 0x05` 断点续传与 `Opcode 0x06` 落盘后 ACK |

---

## 五、内置「Mock 虚拟手环模拟器」联调方案

为满足 `PROJECT_CHARTER.md`（`APP-02`）中「硬件未回板前即可并行开发 UI 与联调全流程」的目标，App 采用 **字节流层仿真（Transport-Level Mocking）**，而非在 UI 层硬编码假模型。

### 1. 分层架构设计

```text
  [Flutter UI / Riverpod Providers]
                 │
    [Repositories & Sync State Machine]
                 │
   [CPL-05 Binary Codec & CRC16 Verifier]  ◄── 100% 走真实编解码与数据库入库路径
                 │
       ┌─────────┴─────────┐
       ▼                   ▼
[FbpBleTransport]   [MockBandTransport]
 (真机 BLE 硬件)     (内存字节帧引擎 + 场景脚本)
```

- `DyadBleTransport` 统一暴露 `scan()`、`connect()`、`requestMtu()`、`readChar(uuid)`、`writeChar(uuid, bytes)`、`subscribeChar(uuid) -> Stream<Uint8List>`；
- `MockBandTransport` 在内存中严格按照 `CPL-05` 字节序生成 `0x2A37`、`0x2A19`、`0x0001`（24B）、`0x0002`（7B Indicate 响应）、`0x0003`（含 `CRC16-CCITT` 与 `has_more`/`last` 的分包流）、`0x0004`（46B 25Hz PPG+IMU 帧）、`0x0005`（28B POST 体检帧）以及二期预留的 `0x0006`（双端扩展状态、`base_chg_state` 与 `screen_mode_flags` 帧）；
- 启动或调试面板（`engineering_debug`）可一键切换 `Real BLE` / `Mock Mode`，Release 正式包可通过 `--dart-define=ENABLE_MOCK_BAND=false` 编译期裁剪。

### 2. 内置联调预设场景（Scenario Presets）

| 场景编号 | 场景名称 | 模拟行为与覆盖验证点 |
| :---: | :--- | :--- |
| **M-01** | **日常静息与合体态** | `worn=1, hall_docked=1`, HR 62–68 BPM（带真实 RR-Interval 抖动）, 皮温 33.4°C, 底座电量 86% / 屏幕电量 74%, 1 Hz 持续推送 |
| **M-02** | **力量训练 + 组间心率回落** | 开启运动计时后模拟组内冲刺（HR 155–165 BPM 上膛 `recovery_armed`）→ 组间休息回落至 `≤ recovery_hr_bpm`（如 115 BPM）→ 推送 `alert_code = 4`（持续 5s）验证 App/UI 达标反馈 |
| **M-03** | **离体忘拿防丢提醒** | 切换 `hall_docked = 0` → 模拟屏幕链路断连超过 `lost_alert_sec`（默认 5s）→ 推送 `alert_code = 5` 与防丢告警历史记录 |
| **M-04** | **14 天海量离线历史同步压测** | 内存预置 **20,160 条（14 天 × 1,440 分钟）** 记录（1,440 个 230B BLE 包），支持注入：① 随机 CRC 损坏包；② 同步至 45% 时模拟 BLE 断链重连；③ `MTU = 23` 降级单条传输，验证断点续传与 SQLite 落盘耗时 |
| **M-05** | **25 Hz 工程 PPG + 3 轴加速度流** | 收到 `Opcode 0x07 (enable=1)` 后以 5 Hz 推送 46B `0x0004` 帧（合成绿光脉搏波 + 可调运动伪影幅值），验证 60 FPS 波形绘制与 CSV 导出 |
| **M-06** | **硬件降级 / 异常边界 / OTA 演练** | 可单独开关：脱腕（`worn=0, hr=0`）、低电（`base_batt=12%, alert_code=2`）、充电中（`charging=1`）、`TMP117` 空贴（`INT16_MIN`）、`SPA06` 空贴（`0`）、`0x0005` POST 含 WARN/FAIL、以及双端 OTA 进度条与中途断链回滚提示 |
| **M-07** | **合体态底座底充 + 满电态** | 模拟架构 1 v2.2 合体态经底面 A-4.0 触点落充电座左槽：`hall_docked=1`, `worn=0`, 底座 `charging=1`（`0x0006.base_chg_state=1`）→ 渐升至 `base_batt=100%` 进入满电态（`PWR_CHG_FULL`：`0x0001.charging=0`、`0x0006.base_chg_state=2`、`base_vbat_mv≈4200 mV`），同时屏幕保持非充电独立电量（`screen_mode_flags.Bit1=0`, 如 `screen_batt=68%`）；验证双端独立电量胶囊准确区分充电/充满/独立放电，并展示「合体落左槽仅充底座，屏幕单拆置右槽充」提示 |
| **M-08** | **屏幕置 45° 桌面斜座免防丢 + 无屏 WHOOP 纯戴** | 模拟屏幕离体（`hall_docked=0`）落入 45° 桌面小斜座（靠 `ME-HC-1` 对角双磁 + `BMI270` 45° 倾角判定触发），经 `Opcode 0x10` 上报并由底座透传 `0x0006.screen_mode_flags`（`Bit3=desk_stand_mode=1`、`Bit4=anti_loss_suppressed=1`），随后屏幕链路 1 休眠断连超过 `lost_alert_sec` 仍**零 `alert_code=5` 误报**，底座维持 `worn=1` 1 Hz 无屏 WHOOP 纯戴监测；验证看板切入桌面时钟/AI 语音座免防丢态，且屏幕离座或重新合体后 `Bit3/Bit4` 清零并恢复正常防丢监控 |

---

## 六、演进兼容性与协作纪律

1. **v1.0 EVT-1 → v2.0 轻薄架构平滑兼容**：
   - `Cpl05Codec` 严格检查 `0x0001` 首字节 `ver_flags[7:4]`（`proto_ver`），对高版本预留向后兼容分发入口；
   - 通过 `DIS`（`0x180A`）的 `HW_REV` / `MODEL` 动态感知硬件代次（兼容底座首选 `501420 + 1S PCM` `95–135 mAh` / 直插兼容 `401420 + 1S PCM` `75–110 mAh` 电池规格、屏幕 Screen v2 方案 B `502030` `250 mAh` 及历史 v2.0 `201022` 电池规格与未来 EVT-2 光学子板）；
   - `skin_temp_x100 == INT16_MIN (-32768)` 或 `SPA06` 缺失时自动降级隐藏对应卡片，绝不显示异常数值。
2. **架构 1 v2.2（底面 A-4.0 充 + 2.81mm 极浅肩轨 + 磁吸平底盖 / 45° 桌面小斜座）与 5 条新 UI 文案口径**：
   - **协议与形态兼容**：App 通过 `DIS.HW_REV` 与 `0x0006` 扩展状态（`base_chg_state`、`screen_mode_flags`）无缝识别架构 1 v2.2 全部生态形态——包括底座底面 A-4.0 合体直充、2.81mm 极浅肩轨快拆、磁吸平底盖无屏 WHOOP 纯戴，以及 45° 桌面小斜座时钟/AI 语音待命免防丢协同；
   - **5 条新 UI 文案口径（上线及 Mock 界面强制统一）**：
     1. **合体底充双端分槽提示**：*「合体落左槽仅充底座，屏幕单拆置右槽充」*——合体底座经底面 A-4.0 触点落充电座左槽时仅对底座充电，界面严禁暗示双端同充，双端电量胶囊须独立区分底座充/满态与屏幕独立电量。
     2. **无屏 WHOOP 独立激活与磁吸平底盖提示**：*「无需屏幕即可完成绑定并开启 24/7 心率、HRV、皮温与步数监测；纯腕带佩戴时可扣上磁吸平底盖，后续随时增配或合体屏幕」*。
     3. **45° 桌面时钟 / AI 语音座免防丢提示**：*「屏幕已置入 45° 桌面小斜座，进入桌面时钟 / AI 语音待命模式，离体防丢提醒已自动暂停；取离斜座后防丢保护自动恢复」*。
     4. **2.81 mm 极浅肩轨快拆与磁吸归位提示**：*「沿表带方向轻推即可滑出屏幕（2.81 mm 极浅肩轨，无需按压解锁）；合体归位时底座短震确认磁吸锁紧，卸屏后可扣装磁吸平底盖保持极简无屏形态」*。
     5. **双实体键职责严格区分提示（严禁混称“侧键”）**：所有新手引导、配对、AI 语音与故障排查文案均须清晰区分——**「2 点钟机械表冠按压键（`EC06`）：旋转翻页/调参、短按返回表盘、长按启动 AI 语音 PTT 对讲（绝不触发 10 秒硬件复位）」**与**「4 点钟独立侧键（`SW1`）：亮屏/运动快捷键、长按 3 秒进入近场配对或电源菜单、长按 10 秒强制硬件复位」**。
3. **文件权限与提交规范**：
   - App 组仅操作 `app/` 目录，严禁修改 `mechanical/`、`hardware/`、`firmware/`、`docs/`；
   - 协议变更须经 `fw-bot` 在 [`docs/CPL-05_ble_gatt_protocol.md`](../docs/CPL-05_ble_gatt_protocol.md) 中统一合入冻结；
   - Git Commit 严格遵循 [`docs/CONVENTIONS.md`](../docs/CONVENTIONS.md)（`<大写英文前缀>:【App】<中文简述>（DYA-<单号>）`）。
