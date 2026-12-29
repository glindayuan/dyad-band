# Dyad Base EVT-1 — 第一阶段（Stage 1）底座固件编译、烧录与 `nRF Connect` 验收指南

> **目标硬件**：亿佰特 `E73-2G4M08S1C`（Nordic `nRF52840`，外接 32.768 kHz `FC-135` 晶振，`VCC=VDH=3.3V` Normal Voltage Mode）  
> **框架基线**：nRF Connect SDK (`v2.7`–`v2.9+`) / Zephyr RTOS（HWMv2 自定义板 `dyad_base_evt1`）  
> **验收目标**：上电自动执行 10 项全自检（POST），RTT 与手机 `nRF Connect` 零门槛直出全部传感器数据、双链路 BLE 并发与 `<50 µA` 静态低功耗验证。

---

## 1. 关键硬件适配说明（必读）

1. **nRF52840 `I2C1` / `SPI1` 外设 ID 冲突避坑（零改板）**：
   - `CPL-03` 物理引脚中，光学子板 `I2C1` 占用 `TWIM1`（外设 ID 4，基址 `0x40004000`），而 nRF52840 上 `SPIM1` 与 `TWIM1` 共享同一硬件块，不能同时使能。
   - 本固件利用 nRF52840 全交叉开关特性，将 **完全相同的 `CPL-03` Flash 物理引脚**（`P0.13` SCK / `P0.15` MOSI / `P0.20` MISO / `P0.24` CS#）映射至独立外设 **`&spi2`（`SPIM2`，ID 35，8 MHz）**，并显式禁用 `&spi1`，避免编译期静态断言失败及 `SPIM3` 勘误问题，**无需任何 PCB 改动**。
2. **气压计兼容与空贴降级**：
   - 自动识别 `SPA06-003`（`PROD_ID = 0x11`，21 字节 / 11 系数 4 阶多项式补偿，含 `c31`/`c40`）与 `SPL06-001`（`PROD_ID = 0x10`，18 字节 / 9 系数）。
   - 若 EVT-1 首板空贴（DNP），POST 输出 `WARN/DNP` 且 `elev_gain_dm` 恒填 `0`，**绝不卡死或阻塞其他传感器**。
3. **SPI Flash 双料号自动识别**：
   - 运行时自动兼容 Winbond `W25Q64JV`（JEDEC `0xEF4017`）与 Puya `P25Q64SH`（JEDEC `0x856017`），空闲自动进 `0xB9` Deep Power-Down（`~1 µA`）。
   - POST 读写擦自检严格限定在末尾专用 4 KB 扇区 `0x7FF000`，不破坏 `0x400000..0x7FEFFF` 历史环形缓存区。
4. **0827 马达耐压硬保护**：
   - 额定 3.3V 马达直连 4.2V `VBAT`，`haptics_guard.c` 在底层强制硬限幅 **PWM 占空比 ≤ 75%**。
5. **标准 SIG HRS（`0x180D`）增强实现**：
   - 为严格满足 `CPL-05` 的动态 **Sensor Contact 佩戴检测位** 与 **RR-Interval（1/1024s）HRV 推送**，固件在 `src/ble/dyad_ble.c` 自实现 SIG 标准 `0x180D`（`0x2A37` + `0x2A38=Wrist`）并关闭 Zephyr 内置阉割版 `CONFIG_BT_HRS=n`。

---

## 2. 编译与烧录（nRF Connect SDK 环境）

```bash
# 在已配置好的 NCS / Zephyr 终端环境中执行：
cd /data/linda/hardware/split-band-v1/firmware/base

# 1) 标准 Stage 1 固件编译（HWMv2 板名）
west build -p always -b dyad_base_evt1/nrf52840 .

# （若使用旧版 NCS v2.6 / HWMv1，板名可省略 /nrf52840；推荐 NCS v2.7–v2.9+）

# 2) 通过内部 1.27mm 6-Pin 夹具 J5（3V3/GND/SWDIO/SWDCLK/nRESET）烧录
west flash                     # 默认 J-Link
# 或 DAPLink：
west flash --runner pyocd

# 3) 可选：静态电流 <50 uA 专项测试构建（POST 完成后关闭 BLE 与所有传感器进入 System ON Idle）
west build -p always -b dyad_base_evt1/nrf52840 . -- -DCONFIG_DYAD_LOW_POWER_BENCH_MODE=y
```

### 查看 SEGGER RTT 实时日志与 POST 汇总

连接 J-Link 后打开 `JLinkRTTViewer`（目标 `NRF52840_XXAA`，SWD 4000 kHz）或命令行：
```bash
JLinkRTTLogger -Device NRF52840_XXAA -If SWD -Speed 4000 -RTTChannel 0 post.log
```

上电后 1 秒内将打印 10 项 POST 汇总表：
- `[1/10] 32.768kHz LFXO`：`PASS (XTAL RUNNING)`
- `[2/10] Hardware WDT`：`PASS (armed 8000 ms)`
- `[3/10] BMI270 (0x68)`：`PASS (ID=0x24, |A|≈1000 mg + 6 轴读数)`
- `[4/10] Baro (0x77)`：`PASS (SPA06-003 ID=0x11, P≈101325 Pa)` 或空贴时 `WARN/DNP`
- `[5/10] EM7028 (0x24)`：`PASS (PID=0x36, PPG_RAW=...)`
- `[6/10] TMP117 (0x48)`：`PASS (ID=0x0117, T=...)`
- `[7/10] SPI Flash`：`PASS (W25Q64JV / P25Q64SH, scratch R/W/E OK)`
- `[8/10] DRV5032 Hall`：`PASS (DOCKED / UNDOCKED)`
- `[9/10] VBAT & Charger`：`PASS (VBAT mV / %, VBUS, CHRG)`
- `[10/10] Motor & LED`：`PASS (0827 chirp <=75% duty)`

---

## 3. 手机 `nRF Connect` 零门槛验证清单

打开手机 **nRF Connect for Mobile**，扫描并连接 **`Dyad-Base`**（连接后建议在菜单执行 **Request MTU = 247**）：

| 服务 / 特征 | UUID | 验证操作与预期 |
| :--- | :--- | :--- |
| **Heart Rate Service** | `0x180D` / `0x2A37` | 开启 Notify：戴腕约 5–8s 出心率 + `Sensor Contact: Detected` + RR-Interval；离腕 **< 3 秒**变为 `Not Detected` 且 HR 归 `0` |
| **Battery Service** | `0x180F` / `0x2A19` | Read / Notify：读取 `VBAT` 电量百分比 `0–100%` |
| **Device Information** | `0x180A` | Read：制造商 `Dyad`、型号 `Dyad-Base-EVT1`、固件 `0.1.0-stage1`、硬件 `EVT1` |
| **Dyad Live Telemetry** | `7A420001-8F1C-4B6E-9D2A-31E509C8B401` | 开启 Notify（或直接 Read）：每秒收到 **24 字节** 小端融合帧（见 `CPL-05`） |
| **Dyad Control Point** | `7A420002-8F1C-4B6E-9D2A-31E509C8B401` | 先开启 **Indicate**，再 Write 下表十六进制指令 |
| **Dyad History Stream** | `7A420003-8F1C-4B6E-9D2A-31E509C8B401` | 先开启 Notify，再向 `0x0002` 写入 `05 01 01 00 00 00` 拉取 16B 分钟记录 + CRC16 |
| **Dyad Raw PPG Stream** | `7A420004-8F1C-4B6E-9D2A-31E509C8B401` | 先开启 Notify，再向 `0x0002` 写入 `07 01 01` 开启 25Hz PPG + 3 轴加速度原始流 |
| **Dyad POST Summary** | `7A420005-8F1C-4B6E-9D2A-31E509C8B401` | Read **28 字节**：零 RTT 线缆即可在手机直接核验 `pass_mask`/`warn_mask`/全部芯片 ID 与上电读数 |

### `0x0002` Control Point 常用复制测试指令（Hex）

- **触发短震确认**：`03 01 01`（双震提醒：`03 02 02`，长震告警：`03 03 03`）
- **开启运动计时**：`02 01 01`（暂停/继续：`02 02 02`，结束：`02 03 00`）
- **配置最大心率 185 + 健身组间恢复阈值 115 BPM + 离体防丢 5 秒**：`04 01 B9 73 05`
- **开启 25 Hz 原始 PPG + IMU 调试流**：`07 01 01`（关闭：`07 02 00`）
- **拉取离线历史（从 record_id=1 起）**：`05 01 01 00 00 00`
- **触发 30 秒 `<50 µA` 静态电流台架测试模式**：`F0 01 02 1E 00`（30s 后自动恢复 BLE 广播）
- **重新执行上电全自检（POST）并刷新 `0x0005`**：`F0 02 01`
- **双链路并发测试**：第 1 部手机连接 `Dyad-Base` 后，底座自动重启广播，此时用第 2 部手机同时搜索并连接 `Dyad-Base`，两部手机可同时接收 `0x0001` 与 `0x2A37` 通知不断链。

---

## 4. 宿主机自动化单元与集成测试（无需硬件回板）

```bash
cd /data/linda/hardware/split-band-v1/firmware/base
cmake -S tests -B tests/build
cmake --build tests/build -j4
ctest --test-dir tests/build --output-on-failure
```
