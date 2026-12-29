# CPL-03 双板引脚分配（Pinmux）、电源树与内部调试规范（v1.2-Frozen）

> **耦合双方**：硬件组（HW）↔ 嵌入式软件组（FW-Base / FW-Screen）↔ 结构组（ME）  
> **状态**：**FROZEN（所有底座 31 路有效引脚已与 `firmware/base/boards/dyad/dyad_base_evt1/dyad_base_evt1.dts` 及 `Dyad_V1_Base_Main` v2 原理图 100% 逐脚核验一致，且 3 块板全部通过嘉立创 EDA 专业版原生严格 PCB DRC `0 Error` 与 `easyeda-schematic-review` `0 Findings`！）**

---

## 一、v1.0 → v1.2-Frozen 逐脚核验与 Stage 1 关键更新记录

1. **修正 `E73-2G4M08S1C`（`C356849`）未引出脚**：原草案 `P0.11 / P0.14 / P0.16` 在 43 脚邮票孔模组上未引出，已锁定至远离射频区的真实脚位：`OPT_PWR_EN → P1.09 (Pad 17)`、`OPT_RST → P1.00 (Pad 36)`、`OPT_INT → P1.06 (Pad 42)`、`I2C1_SDA → P1.02 (Pad 38)`、`I2C1_SCL → P1.04 (Pad 40)`。
2. **补齐外部 32.768 kHz 低速晶振与精准负载电容**：`XL1 (Pad 11)` / `XL2 (Pad 13)` 外接 `Q13FC1350000400`（`C32346`, `CL=12.5pF`）+ 2× **`20pF`**（`C1554`，配合 ~2.5pF 杂散电容精准匹配 12.5pF）。
3. **nRF52840 外设实例避撞（`TWIM1` vs `SPIM2`）**：nRF52840 内部 `TWIM1` 与 `SPIM1` 共用基址 `0x40004000` 不可同时启用！因此固件设备树与文档统一冻结为：**`TWIM0` (`I2C0`) + `TWIM1` (`I2C1`) + `SPIM2` (`Flash`)**（硬件物理引脚完全不变）。
4. **v2 现货物料与单面贴片优化**：`SPL06-001` → `SPA06-003 (C30589048)`、`W25Q64JVZPIQ` → 窄体 SOP-8 `P25Q64SH-SSH-IR (C18185312)`、`DRV5032FB` → `DRV5032FADBZR (C140921)`、`TP4057` → `TP4057-42 (C12044)` + `R2=15kΩ (C25756)`、`AFC07` → 广濑上下双触点 `FH34SRJ-8S-0.5SH(50) (C88372)`；微光 `LED1 (KT-0603W C2290)` 置于 `-X` 端面 `(-13.8, +5.4) mm` 对准导光孔；`Dyad_V1_Base_Main` v2 实现 **100% 顶面单面贴片**（底面 L2 仅保留 0.00 mm 平面裸铜 `J5`/`J6` 调试焊盘）。

---

## 二、整机电源树（双端独立单向 5V 磁吸充，零反向抽电）

### 1. 腕带底座电源树（统一 3.3V 域，低静态漏电设计）

```text
[桌面磁吸充电座 5V] ──▶ 对称 3-Pin [GND]-[5V_IN]-[GND] (J1) ──▶ SMF5.0A TVS (D1, C193402)
                                                                      │
                                      ┌───────────────────────────────┴──────────────────────────────┐
                                      ▼                                                              ▼
                        TP4057-42 (U2, C12044, Rprog=15k → ~80-100mA)                  100k / 100k 分压 (R3/R4)
                         ├─ CHRG# ──▶ P0.26 (Pad 12, 充电中低有效)                       ──▶ P0.07 (Pad 22, VBUS_DET)
                         └─ VBAT  ──▶ 301224 软包锂电 (J2, 80-140mAh 带保护板)
                                        ├─ 1MΩ / 1MΩ + 100nF (R5/R6/C8, <2µA) ──▶ P0.04 (Pad 18, AIN2 VBAT_ADC)
                                        ├─ 0827 震动马达 (J4) + 1N5819WS 续流 (D2, C191023) + AO3400A NMOS (Q1, C20917)
                                        ├─ Dyad-OPT-8P Pin 2 (预留给 EVT-2 升级子板直供 VBAT)
                                        └─ RT9080-33GJ5 (U3, C841192, Iq=2µA → VDD_3V3)
                                              ├─ E73-2G4M08S1C (U1, VCC+VDH=3.3V Normal Mode, DCH=NC)
                                              ├─ BMI270 (U4, I2C0 0x68) + SPA06-003 (U5, I2C0 0x77)
                                              ├─ P25Q64SH-SSH-IR (U6, SOP-8 8MB SPIM2 Flash)
                                              ├─ DRV5032FADBZR (U7, 全极性霍尔 1.6µA)
                                              └─ Dyad-OPT-8P Pin 3 ──▶ EVT-1 子板 EM7028 (0x24) + TMP117 (0x48)
```

### 2. 可拆屏幕模块电源树（P2 阶段，复用 `LC-OPEN-SF32LB52-MOD-N16R8` `C42924267` 内置 PMU）

```text
[桌面磁吸充电座 5V] ──▶ 对称 3-Pin [GND]-[5V_IN]-[GND] ──▶ SMF5.0A TVS
                                                               │
                                                    TP4057-42 (Rprog=20k → 50mA)
                                                     └─ VBAT ──▶ 281022 65-90mAh 软包锂电
                                                                   ├─ SF32LB52-MOD Pin 27 (VSYS, 3.2~4.7V 直供)
                                                                   │    └─ 软件可控 Pin 17 (VDD33_VOUT2) → AMOLED & 触控
                                                                   └─ DRV5032FA 霍尔 (1.65~5.5V 常供 VBAT, 1.6µA)
```

---

## 三、腕带底座（`E73-2G4M08S1C` / `C356849`）冻结引脚分配表（100% 软硬对齐）

| 模块/外设 | 信号名 | nRF52840 GPIO / 外设 | E73 官方物理焊盘 | 电气说明与地址 |
| :--- | :--- | :---: | :---: | :--- |
| **电源与复位** | `VDD_3V3` | `VDD` + `VDDH` | **Pad 19 (`VCC`), Pad 23 (`VDH`)** | Normal Voltage Mode 短接 3.3V；**Pad 25 (`DCH`) = `NC`** |
| | `GND` | `VSS` | **Pad 5, Pad 21, Pad 24** | 全部实接 `L15` 完整地平面 |
| | `nRESET` | `P0.18` | **Pad 26 (`RST`)** | 10kΩ 上拉 (`R1`) + 100nF 滤波 (`C5`)，引至底面 `J5` |
| | `5V_IN` | `VBUS` | **Pad 27 (`VBS`)** | 接 `5V_IN`，支持内部 USB 调试 |
| **32.768kHz 低速晶振** | `XTAL_32K_1/2` | `P0.00` / `P0.01` | **Pad 11 (`XL1`) / Pad 13 (`XL2`)** | 外接 `Q13FC1350000400` (`C32346`) + 2×`20pF` (`C1/C2`, `C1554`) |
| **I2C0 运动/气压总线**<br>(`TWIM0`) | `I2C0_SDA` | `P0.06` | **Pad 14 (`P0.06`)** | 400kHz，4.7kΩ 上拉 (`R7`)；`BMI270` (`0x68`) + `SPA06-003` (`0x77`) |
| | `I2C0_SCL` | `P0.08` | **Pad 16 (`P0.08`)** | 400kHz，4.7kΩ 上拉 (`R8`) |
| **`BMI270` 唤醒中断** | `IMU_INT1` | `P0.12` | **Pad 20 (`P12`)** | 计步/抬腕/运动中断唤醒 |
| **独立光学/皮温子板接口**<br>(`Dyad-OPT-8P`, `J3`, `TWIM1`) | `I2C1_SDA` | **`P1.02`** | **Pad 38 (`P1.02`)** | 独立 `TWIM1`（远离 RF），4.7kΩ 上拉 (`R10`)；`EM7028` (`0x24`) + `TMP117` (`0x48`) |
| | `I2C1_SCL` | **`P1.04`** | **Pad 40 (`P1.04`)** | 同上，4.7kΩ 上拉 (`R11`) |
| | `OPT_INT` | **`P1.06`** | **Pad 42 (`P1.06`)** | 子板中断输入（EVT-1 接 `EM7028 INT`；EVT-2 接 `MAX32664C MFIO`） |
| | `OPT_RST` | **`P1.00`** | **Pad 36 (`P1.00`)** | 子板复位输出（EVT-2 接 `MAX32664C RSTN`） |
| | `OPT_PWR_EN` | **`P1.09`** | **Pad 17 (`P1.09`)** | 子板电源使能输出（EVT-2 硬控子板 1.8V/5V LDO） |
| **SPIM2 8MB Flash**<br>(`P25Q64SH-SSH-IR`, `C18185312`) | `FLASH_SCK` | `P0.13` (`SPIM2`) | **Pad 33 (`P0.13`)** | 8 MHz SPI 时钟（避开 `TWIM1` 同址冲突） |
| | `FLASH_MOSI` | `P0.15` (`SPIM2`) | **Pad 28 (`P15`)** | 接 Flash `SI (Pin 5)` |
| | `FLASH_MISO` | `P0.20` (`SPIM2`) | **Pad 32 (`P0.20`)** | 接 Flash `SO (Pin 2)` |
| | `FLASH_CS#` | `P0.24` (`SPIM2`) | **Pad 35 (`P0.24`)** | 100kΩ 上拉 (`R9`) 防上电误写；JEDEC ID `0x85 0x60 0x17` |
| **0827 震动马达** | `MOTOR_PWM` | `P0.22` | **Pad 34 (`P0.22`)** | 经 100Ω (`R12`) 驱动 `AO3400A` (`Q1`) + 100kΩ 下拉 (`R13`) + `1N5819WS` 续流 (`D2`)，网络名 `MOTOR_LOW` |
| **端面微光状态灯** | `STATUS_LED` | `P0.17` | **Pad 30 (`P17`)** | 经 1kΩ (`R14`) 驱动 `-X` 端面 0603 微光 LED (`LED1`, `KT-0603W`) |
| **霍尔在位检测** | `HALL_DET#` | `P0.02` | **Pad 7 (`AI0`)** | `DRV5032FADBZR` 全极性输出，低电平=屏幕合体在位 |
| **电池与充电检测** | `VBAT_ADC` | `P0.04` | **Pad 18 (`AI2`)** | 1MΩ/1MΩ 分压 + 100nF，每 60s 采样 |
| | `VBUS_DET` | `P0.07` | **Pad 22 (`P0.07`)** | `5V_IN` 经 100kΩ/100kΩ 分压（2.5V=在充电座上） |
| | `CHRG_STAT#` | `P0.26` | **Pad 12 (`P0.26`)** | `TP4057-42 CHRG#`（内部上拉，低电平=充电中） |
| **内部烧录/调试口**<br>*(仅底面 L2 0.00mm 裸铜焊盘)* | `SWDIO` / `SWDCLK` | `SWDIO` / `SWDCLK` | **Pad 37 (`SWD`) / Pad 39 (`SWC`)** | 接底面中部 `J5` (`(760, 520) mil`) 1.27 mm 6-Pin 夹具测试点（`3V3, GND, SWDIO, SWDCLK, nRESET, 5V_IN`） |
| | `USB_DP` / `USB_DM` | `D+` / `D-` | **Pad 31 (`D+`) / Pad 29 (`D-`)** | 接底面中部 `J6` (`(860, 330) mil`) 1.27 mm 2-Pin 内部测试点 |

### 底座 ↔ 光学子板标准 8-Pin 0.5mm FPC 接口（`Dyad-OPT-8P`, `FH34SRJ-8S-0.5SH(50)` `C88372`）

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

## 四、可拆屏幕模块（`LC-OPEN-SF32LB52-MOD-N16R8` / `C42924267`，P2 阶段）核验参考脚位

已对照 JLCEDA 官方库 `C42924267`（50 脚 `COMM-SMD_L27.9-W18.0-P1.10_SF32LB52-MOD-1-N16R8`）核验关键物理脚位：
- **供电**：`Pin 27 (VSYS)` 接锂电 `VBAT`；`Pin 17 (VDD33_VOUT2)` 软件控屏与触控 3.3V；`Pin 1 / 26 / 35 / 48` 接 `GND`；
- **1.47" QSPI AMOLED**：`Pin 47 (PA00=LCD_RST)`、`Pin 46 (PA01=LCD_BL_EN)`、`Pin 45 (PA02=LCD_TE)`、`Pin 44 (PA03=CS)`、`Pin 43 (PA04=CLK)`、`Pin 42..39 (PA05..PA08=D0..D3)`；
- **电容触控 I2C**：`Pin 24 (PA30)` / `Pin 25 (PA31)` + 通用唤醒脚；
- **内部调试口**：`Pin 30 (PA18=DBG_RX/SWDIO)`、`Pin 29 (PA19=DBG_TX/SWCLK)`，与底座共用同一把 1.27 mm 6-Pin 烧录夹。
