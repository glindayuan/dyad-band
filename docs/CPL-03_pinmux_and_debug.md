# CPL-03 双板引脚分配（Pinmux）、电源树与内部调试规范（v1.1-Frozen）

> **耦合双方**：硬件组（HW）↔ 嵌入式软件组（FW-Base / FW-Screen）↔ 结构组（ME）  
> **状态**：**FROZEN（所有底座引脚已 100% 对照嘉立创 EDA 系统库官方 `E73-2G4M08S1C` (`C356849`) 43-Pin 物理焊盘与 `LC-OPEN-SF32LB52-MOD-N16R8` (`C42924267`) 50-Pin 符号逐脚核验完毕，且底座主板与光学子板原理图已通过客户端 0 Error 规则检查！）**

---

## 一、v1.0-Draft → v1.1-Frozen 逐脚核验关键纠错记录（避免投板变砖！）

对照 `lceda-pro` 官方系统库 `E73-2G4M08S1C` (`C356849`) 物理焊盘与亿佰特官方手册，我们发现并修正了原草案 3 处关键硬件隐患：
1. **原草案 `P0.11 / P0.14 / P0.16` 在 `E73-2G4M08S1C` 43 脚邮票孔模组上并未引出！** 现已全部改接模组真实引出且远离射频区的 `P1.xx` 脚：`OPT_PWR_EN → P1.09 (Pad 17)`、`OPT_RST → P1.00 (Pad 36)`、`OPT_INT → P1.06 (Pad 42)`；同时将光学专用 `I2C1` 锁定至远离 RF 区的 **`P1.02 (Pad 38)` / `P1.04 (Pad 40)`**！
2. **补齐外部 32.768 kHz 低速晶振**：核实 `E73-2G4M08S1C` 内部未集成 32.768 kHz 晶振，已在底座主板 `XL1 (Pad 11)` / `XL2 (Pad 13)` 补齐爱普生 `FC-135` 32.768 kHz 晶振（`C32346`）+ 2×12 pF 负载电容，确保 7 天+ BLE 低功耗待机与 ±20 ppm RTC 精度。
3. **锁定 nRF52840 Normal Voltage Mode**：`VCC (Pad 19)` 与 `VDH (Pad 23)` 必须短接至 `VDD_3V3`，`DCH (Pad 25)` 严格悬空（`NC`）。

---

## 二、整机电源树（双端独立单向 5V 磁吸充，零反向抽电）

### 1. 腕带底座电源树（统一 3.3V 域，低静态漏电设计）

```text
[桌面磁吸充电座 5V] ──▶ 对称 3-Pin [GND]-[5V_IN]-[GND] (J1) ──▶ SMF5.0A TVS (D1, C2980403)
                                                                      │
                                      ┌───────────────────────────────┴──────────────────────────────┐
                                      ▼                                                              ▼
                        TP4057 (U2, C725791, Rprog=10k → 100mA)                        100k / 100k 分压 (R3/R4)
                         ├─ CHRG# ──▶ P0.26 (Pad 12, 充电中低有效)                       ──▶ P0.07 (Pad 22, VBUS_DET)
                         └─ VBAT  ──▶ 130-140mAh 301224 软包锂电 (J2, 自带保护板)
                                        ├─ 1MΩ / 1MΩ + 100nF (R5/R6/C8, <2µA) ──▶ P0.04 (Pad 18, AIN2 VBAT_ADC)
                                        ├─ 0827 震动马达 (J4) + B5819W 续流 (D2) + AO3400A NMOS (Q1)
                                        ├─ Dyad-OPT-8P Pin 2 (预留给 EVT-2 升级子板直供 VBAT)
                                        └─ RT9080-33GJ5 (U3, C841192, Iq=2µA → VDD_3V3)
                                              ├─ E73-2G4M08S1C (U1, VCC+VDH=3.3V Normal Mode)
                                              ├─ BMI270 (U4, I2C0 0x68) + SPL06-001 (U5, I2C0 0x77)
                                              ├─ W25Q64JVZPIQ (U6, WSON-8 8MB SPI1 Flash)
                                              ├─ DRV5032FBDBZR (U7, 全极性霍尔 1.6µA)
                                              └─ Dyad-OPT-8P Pin 3 ──▶ EVT-1 子板 EM7028 (0x24) + TMP117 (0x48)
```

### 2. 可拆屏幕模块电源树（复用 `LC-OPEN-SF32LB52-MOD-N16R8` `C42924267` 内置 PMU）

```text
[桌面磁吸充电座 5V] ──▶ 对称 3-Pin [GND]-[5V_IN]-[GND] ──▶ SMF5.0A TVS
                                                               │
                                                    TP4057 (Rprog=20k → 50mA)
                                                     └─ VBAT ──▶ 281022 65-90mAh 软包锂电
                                                                   ├─ SF32LB52-MOD Pin 27 (VSYS, 3.2~4.7V 直供)
                                                                   │    └─ 软件可控 Pin 17 (VDD33_VOUT2) → AMOLED & 触控
                                                                   └─ DRV5032 霍尔 (1.65~5.5V 常供 VBAT, 1.6µA)
```

---

## 三、腕带底座（`E73-2G4M08S1C` / `C356849`）冻结引脚分配表（100% 实盘核验）

| 模块/外设 | 信号名 | nRF52840 GPIO | E73 官方物理焊盘 | 电气说明与地址 |
| :--- | :--- | :---: | :---: | :--- |
| **电源与复位** | `VDD_3V3` | `VDD` + `VDDH` | **Pad 19 (`VCC`), Pad 23 (`VDH`)** | Normal Voltage Mode 短接 3.3V；**Pad 25 (`DCH`) = `NC`** |
| | `GND` | `VSS` | **Pad 5, Pad 21, Pad 24** | 全部实接 L15 完整地平面 |
| | `nRESET` | `P0.18` | **Pad 26 (`RST`)** | 10kΩ 上拉 (`R1`) + 100nF 滤波 (`C5`)，引至内部 `J5` |
| | `5V_IN` | `VBUS` | **Pad 27 (`VBS`)** | 接 `5V_IN`，便于内部 USB 调试时启动 USB 外设 |
| **32.768kHz 低速晶振** | `XTAL_32K_1/2` | `P0.00` / `P0.01` | **Pad 11 (`XL1`) / Pad 13 (`XL2`)** | 外接 `FC-135` 32.768 kHz (`C32346`) + 2×12 pF (`C1/C2`) |
| **I2C0 运动/气压总线** | `I2C0_SDA` | `P0.06` | **Pad 14 (`P0.06`)** | 400kHz，4.7kΩ 上拉 (`R7`)；`BMI270` (`0x68`) + `SPL06` (`0x77`) |
| | `I2C0_SCL` | `P0.08` | **Pad 16 (`P0.08`)** | 400kHz，4.7kΩ 上拉 (`R8`) |
| **`BMI270` 唤醒中断** | `IMU_INT1` | `P0.12` | **Pad 20 (`P12`)** | 计步/抬腕/运动中断唤醒 |
| **独立光学/皮温子板接口**<br>(`Dyad-OPT-8P`, `J3`) | `I2C1_SDA` | **`P1.02`** | **Pad 38 (`P1.02`)** | 独立 `TWIM1`（远离 RF），4.7kΩ 上拉 (`R10`)；`EM7028` (`0x24`) + `TMP117` (`0x48`) |
| | `I2C1_SCL` | **`P1.04`** | **Pad 40 (`P1.04`)** | 同上，4.7kΩ 上拉 (`R11`) |
| | `OPT_INT` | **`P1.06`** | **Pad 42 (`P1.06`)** | 子板中断输入（EVT-1 接 `EM7028 INT`；EVT-2 接 `MAX32664C MFIO`） |
| | `OPT_RST` | **`P1.00`** | **Pad 36 (`P1.00`)** | 子板复位输出（EVT-2 接 `MAX32664C RSTN`） |
| | `OPT_PWR_EN` | **`P1.09`** | **Pad 17 (`P1.09`)** | 子板电源使能输出（EVT-2 硬控子板 1.8V/5V LDO） |
| **SPI1 8MB Flash**<br>(`W25Q64JVZPIQ`, `C2940197`) | `FLASH_SCK` | `P0.13` | **Pad 33 (`P0.13`)** | 8 MHz SPI 时钟 |
| | `FLASH_MOSI` | `P0.15` | **Pad 28 (`P15`)** | 接 Flash `DI (Pin 5)` |
| | `FLASH_MISO` | `P0.20` | **Pad 32 (`P0.20`)** | 接 Flash `DO (Pin 2)` |
| | `FLASH_CS#` | `P0.24` | **Pad 35 (`P0.24`)** | 100kΩ 上拉 (`R9`) 防上电误写 |
| **0827 震动马达** | `MOTOR_PWM` | `P0.22` | **Pad 34 (`P0.22`)** | 经 100Ω (`R12`) 驱动 `AO3400A` 栅极 + 100kΩ 下拉 (`R13`) + `B5819W` 续流 (`D2`) |
| **端面微光状态灯** | `STATUS_LED` | `P0.17` | **Pad 30 (`P17`)** | 经 1kΩ (`R14`) 驱动 `+X` 端面 0603 微光 LED (`LED1`) |
| **霍尔在位检测** | `HALL_DET#` | `P0.02` | **Pad 7 (`AI0`)** | `DRV5032FBDBZR` 全极性输出，低电平=屏幕合体在位 |
| **电池与充电检测** | `VBAT_ADC` | `P0.04` | **Pad 18 (`AI2`)** | 1MΩ/1MΩ 分压 + 100nF，每 60s 采样 |
| | `VBUS_DET` | `P0.07` | **Pad 22 (`P0.07`)** | `5V_IN` 经 100kΩ/100kΩ 分压（2.5V=在充电座上） |
| | `CHRG_STAT#` | `P0.26` | **Pad 12 (`P0.26`)** | `TP4057 CHRG#`（内部上拉，低电平=充电中） |
| **内部烧录/调试口**<br>*(仅底面测试点，严禁外露)* | `SWDIO` / `SWDCLK` | `SWDIO` / `SWDCLK` | **Pad 37 (`SWD`) / Pad 39 (`SWC`)** | 接底面 1.27 mm 6-Pin 夹具测试点 `J5`（Pin 1..6: `3V3, GND, SWDIO, SWDCLK, nRESET, 5V_IN`） |
| | `USB_DP` / `USB_DM` | `D+` / `D-` | **Pad 31 (`D+`) / Pad 29 (`D-`)** | 接底面 1.27 mm 2-Pin 内部测试点 `J6` |

### 底座 ↔ 光学子板标准 8-Pin 0.5mm FPC 接口（`Dyad-OPT-8P`, `AFC07-S08FCC-00` `C262202`）

| Pin | 信号名 | EVT-1 (`EM7028` + `TMP117` 子板) | EVT-2 (`MAX86141 + SFH7072 + MAX32664C`) |
| :-: | :--- | :--- | :--- |
| 1 | `GND` | 公共地（与安装脚 Pin 9/10 共地） | 公共地 |
| 2 | `VBAT` | `NC`（预留） | 子板 `TPS61099` 5V LED 升压 + 1.8V LDO 输入 |
| 3 | `VDD_3V3` | `EM7028 (VDD/LEDA)` + `TMP117 (V+)` 供电 | 子板电平转换参考 + `TMP117` 供电 |
| 4 | `OPT_PWR_EN` | `NC`（预留） | 硬控子板 1.8V/5V 电源 EN（休眠 < 1 µA） |
| 5 | `I2C1_SDA` | `EM7028 (0x24)` + `TMP117 (0x48)` SDA | `MAX32664C` + `TMP117` SDA |
| 6 | `I2C1_SCL` | `EM7028 (0x24)` + `TMP117 (0x48)` SCL | `MAX32664C` + `TMP117` SCL |
| 7 | `OPT_INT` | `EM7028 INT`（Pin 2） | `MAX32664C MFIO` |
| 8 | `OPT_RST` | `NC`（预留） | `MAX32664C RSTN` |

---

## 四、可拆屏幕模块（`LC-OPEN-SF32LB52-MOD-N16R8` / `C42924267`）核验参考脚位

已对照 JLCEDA 官方库 `C42924267`（50 脚 `COMM-SMD_L27.9-W18.0-P1.10_SF32LB52-MOD-1-N16R8`）核验关键物理脚位：
- **供电**：`Pin 27 (VSYS)` 接锂电 `VBAT`；`Pin 17 (VDD33_VOUT2)` 软件控屏与触控 3.3V；`Pin 1 / 26 / 35 / 48` 接 `GND`；
- **1.47" QSPI AMOLED**：`Pin 47 (PA00=LCD_RST)`、`Pin 46 (PA01=LCD_BL_EN)`、`Pin 45 (PA02=LCD_TE)`、`Pin 44 (PA03=CS)`、`Pin 43 (PA04=CLK)`、`Pin 42..39 (PA05..PA08=D0..D3)`；
- **电容触控 I2C**：`Pin 24 (PA30)` / `Pin 25 (PA31)` + 通用唤醒脚；
- **内部调试口**：`Pin 30 (PA18=DBG_RX/SWDIO)`、`Pin 29 (PA19=DBG_TX/SWCLK)`，与底座共用同一把 1.27 mm 6-Pin 烧录夹！
