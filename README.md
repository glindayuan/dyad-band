# Dyad · Dyad-Forge（嘉立创 EDA 板壳电软协同 AI 硬件开发工作流）

> `#嘉立创EDA AI生态热身赛` · **AI Agent 赛道** · 开源分体无屏健康手环 + 可拆无线屏幕（硬件 / 结构 / 固件全链路闭环）

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![EDA: JLCEDA Pro CLI](https://img.shields.io/badge/EDA-JLCEDA%20Pro%20CLI%20V4.1.140-2F6BFF)](https://lceda.cn/)
[![DRC: 0 Errors](https://img.shields.io/badge/Native%20Strict%20DRC-0%20Errors%20(3%2F3%20PCBs)-16A34A)](hardware/HW_EVT1_BOM_AND_BRINGUP.md)
[![Schematic Review: 0 Findings](https://img.shields.io/badge/Schematic%20Review-0%20Findings%20(3%2F3%20PCBs)-16A34A)](hardware/base-main/schematic_review/findings.final.json)
[![CAD Checks: 80/80](https://img.shields.io/badge/CAD%20Verification-80%2F80%20Pass-16A34A)](mechanical/verification_report.json)
[![Firmware Tests: 7/7](https://img.shields.io/badge/Firmware%20CTest%20ASan%2FUBSan-7%2F7%20Pass-16A34A)](firmware/base/STAGE1_BRINGUP_GUIDE.md)

---

## 一、项目简介

**Dyad** 是一款开源的**分体式健康穿戴硬件系统**：日常以轻量化**无屏健康腕带底座（主机）**全天候采集心率、皮温、运动与气压数据；需要实时查看指标（骑行、跑步机、力量训练组间心率回落、桌面时钟）时，将 **1.47" 磁吸燕尾可拆无线 AMOLED 屏幕（子机）** 滑入腕带、车把座或 55° 桌搭充电座，通过 BLE 5.3 实时同步显示，并支持离体忘拿震动提醒。

**Dyad-Forge** 是围绕本项目沉淀的**板壳电软协同 AI 硬件开发工作流**，深度接入 **嘉立创 EDA 专业版 CLI（`lceda-pro`）** 与 `.eprj3` / `.epro2` 生态，打通以下四段工程闭环：

1. **板壳协同**：通过唯一共享参数文件 [`mechanical/params.json`](mechanical/params.json) 冻结 Z 轴叠层、异形板框（马达 U 型缺口、四角 M1.4 螺丝避让、BLE 天线四层净空）与磁吸触点坐标，硬件与 CadQuery 零偏差对齐。
2. **立创现货与经济型单面 DFM**：经 `lceda-pro` 查库与立创商城核验，自动替换停产/高 MOQ 器件（如 `SPL06 → SPA06-003`、`WSON-8 → 窄体 SOP-8`、全 `0402` 基础库、`6P Type-C`），将 4 层主板重构为 **100% 顶面单面贴片 HASL**，显著降低首版 SMT 成本并方便爱好者加热台复刻。
3. **四层异形板布线与双零校验**：基于真实焊盘坐标实现 Per-Edge MST 四层正交布线（`L1` 顶面单面器件 / `L15` 完整地平面 / `L16` 横向 / `L2` 纵向 + 裸铜测试点），结合嘉立创 EDA 原生严格 DRC 与 `easyeda-schematic-review` 迭代清零至 **0 Error / 0 Findings**。
4. **软硬对齐与可验证固件**：根据耦合引脚契约生成 Zephyr HWMv2 板级包与设备树（避让 nRF52840 `TWIM1/SPIM1` 同址冲突），31 路引脚 100% 映射一致，并提供主机侧 ASan/UBSan 单元测试闭环。

---

## 二、Stage 1 全链路验证总览

| 模块 | 交付物 | 关键指标 / 工艺 | 自动化验证结果 |
| :--- | :--- | :--- | :--- |
| **腕带主板（v2）** | [`Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_Main_v2.epro2) | `31×20mm` 异形 U 型 4 层 0.8mm HASL；**顶面 100% 单面贴片**（44 颗 SMD + 底面仅 SWD/USB 裸铜测试点）；760 段走线 / 174 颗免费 `0.20/0.45mm` 过孔；`L15` 完整地平面；`+X` 天线四层净空 | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **光学/皮温子板（v2）** | [`SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_OptSub_v2.epro2) | `14×12mm` 2 层 0.8mm 沉金；`EM7028` PPG + `TMP117` 医疗级皮温 + `0.91×7.21mm` 隔热铣槽 + 0.5mm 8P 双触点 FPC | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **55° 双位充电座（v2）** | [`SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_ChargeDock_v2.epro2) | `80×26mm` 2 层 1.6mm HASL；6P Type-C + 500mA PPTC + SMF5.0A + 双 3-Pin 弹簧针，与 55° 桌搭外壳精准对孔 | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **结构 CAD / 3D 打印件** | [`mechanical/exports/stl/`](mechanical/exports/stl) · [`step/`](mechanical/exports/step) · [`dxf/`](mechanical/exports/dxf) | PA12 SLS/MJF 隐藏式燕尾滑轨 + 磁吸定位；10 个水密 STL（含 P0 滑轨公差验证件 `0.18/0.20/0.22mm`）+ 总装 STEP + 4 份板框 DXF | CadQuery 自动验收 **80 / 80 通过**（0 干涉、全部水密） |
| **底座固件（Stage 1）** | [`firmware/base/`](firmware/base) | Zephyr HWMv2 `dyad_base_evt1` 板级包；BMI270 / EM7028 / TMP117 / SPA06-003 / P25Q64SH / DRV5032FA 驱动；BLE HRS + 自定义 GATT；离体忘拿防丢震动状态机 | CTest ASan/UBSan + `-Werror`<br>**7 / 7 全绿** |

---

## 三、工程可视化预览

### 1. 机械结构总装与 Z 轴剖面（方案一：隐藏燕尾滑轨 + 磁吸）

| 3D 总装与分件视图 | Z 轴叠层与间隙剖面验证 |
| :---: | :---: |
| ![3D 机械视图](mechanical/previews/mechanical_3d_views.png) | ![机械剖面视图](mechanical/previews/mechanical_cross_sections.png) |

### 2. 三块 EVT-1 v2 PCB 与原理图（嘉立创 EDA Pro 实出截图）

| 工程 | PCB 布局布线（0 严格 DRC） | 原理图（0 审查问题） |
| :--- | :---: | :---: |
| **腕带 4 层单面主板**<br>`Dyad_V1_Base_Main` | ![Base Main PCB](hardware/base-main/screenshots/pcb.png) | ![Base Main SCH](hardware/base-main/screenshots/P1.png) |
| **光学 & 皮温子板**<br>`SplitBand_V1_Base_OptSub` | ![OptSub PCB](hardware/base-optsub/screenshots/pcb.png) | ![OptSub SCH](hardware/base-optsub/screenshots/P1.png) |
| **55° 双位充电座**<br>`SplitBand_V1_ChargeDock` | ![ChargeDock PCB](hardware/charge-dock/screenshots/pcb.png) | ![ChargeDock SCH](hardware/charge-dock/screenshots/P1.png) |

---

## 四、嘉立创 EDA Pro CLI 接入与复现指南

### 1. 硬件工程校验与 `.epro2` 一键导入立创云端账号

本项目使用 **嘉立创 EDA 专业版 CLI（`lceda-pro V4.1.140`）** 驱动原理图属性写入、四层叠层与免费规则设置、确定性布线脚本执行、原生严格 DRC、截图导出及云端入库：

```bash
# 1）检查四层主板原生严格 DRC（0 Error 复核）
# 详见 hardware/base-main/verify_drc_strict.js 与 hardware/base-main/drc_v2_final_verified.json

# 2）运行全套工程 QA 与截图/导出流水线
bash hardware/run_qa_exports.sh

# 3）将 3 份已校验的 .epro2 工程自动导入已登录的嘉立创 EDA 在线账号
bash hardware/upload_to_online_account.sh
```

> 本地立创工程文件位于：
> - [`hardware/base-main/project/Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3)
> - [`hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3)
> - [`hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3)

### 2. 结构参数化再生与 80 项自动化验收

```bash
# 需准备 Python + CadQuery 环境（详见 mechanical/scripts/）
python3 mechanical/scripts/generate_splitband_cad.py
python3 mechanical/scripts/verify_mechanical.py
```

### 3. 底座固件主机侧单元测试（7/7 ASan/UBSan）与板级一致性校验

```bash
# 1）校验 Zephyr DTS 引脚映射与 CPL-03 硬件契约一致性
python3 firmware/base/tests/verify_board_and_config.py

# 2）编译并运行全部 7 组 CTest 单元测试（含 AddressSanitizer / UBSan / -Werror）
cmake -S firmware/base/tests -B firmware/base/tests/build
cmake --build firmware/base/tests/build -j
ctest --test-dir firmware/base/tests/build --output-on-failure
```

---

## 五、仓库结构与核心文档索引

```text
dyad/
├── PROJECT_CHARTER.md              # 项目立项书与四组耦合任务拆分
├── docs/
│   ├── CONVENTIONS.md              # 协作规范与 Git Commit 前缀规范
│   ├── CPL-01_mechanical_stackup.md        # 板壳尺寸、Z 轴叠层与天线净空契约
│   ├── CPL-02_magnetic_charging_interface.md # 磁吸触点、充电座与供电契约
│   ├── CPL-03_pinmux_and_debug.md          # nRF52840 31 路引脚与调试测试点契约
│   ├── CPL-05_ble_gatt_protocol.md         # 底座/屏幕/App 三端 BLE GATT 协议
│   └── PROCUREMENT_BOM_BASE_EVT1.md        # 立创商城现货采购 BOM 与首版打样/SMT 预算
├── hardware/
│   ├── HW_EVT1_BOM_AND_BRINGUP.md  # 三板 EVT-1 v2 硬件汇总、BOM 与上电调试指南
│   ├── base-main/                  # 腕带 4 层单面主板 .eprj3、4L 路由器、DRC 与审查报告
│   ├── base-optsub/                # 光学/皮温子板 .eprj3、脚本、DRC 与审查报告
│   ├── charge-dock/                # 55° 双位磁吸充电座 .eprj3、DRC 与审查报告
│   ├── exports/                    # 3 份立创云端兼容 .epro2 归档包
│   ├── run_qa_exports.sh           # 硬件 QA 与导出脚本
│   └── upload_to_online_account.sh # 嘉立创 EDA Pro 在线账号自动导入脚本
├── mechanical/
│   ├── params.json                 # 硬件/结构唯一共享几何参数源
│   ├── ME_P0_DUMMY_TEST_PLAN.md    # P0 滑轨手感与公差实测方案
│   ├── scripts/                    # CadQuery 参数化建模与 80 项自动验收脚本
│   ├── exports/{stl,step,dxf}/     # 10 个水密 STL、总装 STEP 与 4 份 PCB 板框 DXF
│   └── previews/                   # 3D 渲染视图与 Z 轴剖面图
└── firmware/
    └── base/                       # 第一阶段 Zephyr HWMv2 底座固件、驱动与 7/7 CTest 套件
```

---

## 六、计划横向评测的全球大模型厂商

为验证 **Dyad-Forge** 工作流在不同大模型底座下的立创 EDA CLI 工具调用稳定性、异形板约束遵守能力与 DRC 收敛效率，计划在统一基准任务上横向评测以下 7 家全球模型厂商：

- `Google` · `OpenAI` · `Anthropic` · `DeepSeek` · `阿里云通义千问（Qwen）` · `智谱 AI（GLM）` · `月之暗面（Kimi）`

---

## 七、项目里程碑

- [x] **Stage 1（已完成）**：项目立项、CPL-01~05 机电软耦合冻结、P0/EVT 10 件水密 CAD（80/80 验收）、3 块 EVT-1 v2 硬件（0 原生严格 DRC / 0 原理图审查问题，已导入立创云端）、Zephyr 底座固件与 7/7 单元测试
- [ ] **Stage 1.5（打样验证）**：P0 滑轨 PA12 手感件实测、EVT-1 三板打样与顶面单面 SMT、实板传感器读数与 BLE 链路联调
- [ ] **Stage 2（屏幕子机 & 生态拓展）**：1.47" 无线 AMOLED 屏幕子机软硬件、骑行车把燕尾座、Companion App 及多模型基准评测报告

---

## 八、协作规范与开源协议

- 提交规范请遵循 [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md)（统一采用 `NEW:` / `FIX:` / `DOCS:` / `REFACTOR:` / `PERF:` / `TEST:` / `CHORE:` + 中文简述）。
- 本项目采用 **[MIT License](LICENSE)** 开源协议，欢迎爱好者复刻、二次开发与提交 PR。
