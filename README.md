# Dyad Band · Dyad-Forge（嘉立创 EDA 板壳电软协同 AI 硬件开发工作流）

> `#嘉立创EDA AI生态热身赛` · **AI Agent 赛道** · 开源「一机三态」超薄分体穿戴硬件 **Dyad Band v2.2（架构 1 · ECR-002）** + 多 AI 协同硬件开发工作流 **Dyad-Forge**（结构 / 硬件 / 固件 / App / 采购 / 测试 / 盲审全链路闭环）

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![EDA: JLCEDA Pro CLI](https://img.shields.io/badge/EDA-JLCEDA%20Pro%20CLI%20V4.1.140-2F6BFF)](https://lceda.cn/)
[![Native Strict DRC: 0 Errors (4/4 PCBs)](https://img.shields.io/badge/Native%20Strict%20DRC-0%20Errors%20(4%2F4%20PCBs)-16A34A)](hardware/HW_EVT1_BOM_AND_BRINGUP.md)
[![CAD Verification: 215/215 Pass](https://img.shields.io/badge/CAD%20Verification-215%2F215%20Pass-16A34A)](mechanical/verification_report.json)
[![Full QA Gate: 43/43 Pass](https://img.shields.io/badge/Full%20QA%20Gate-43%2F43%20Pass-16A34A)](qa/QA_GATE_CHECKLIST.md)
[![Firmware Tests: 7/7 CTest (29 C Tests)](https://img.shields.io/badge/Firmware%20Tests-7%2F7%20CTest%20(29%20C%20Tests)-16A34A)](firmware/base/STAGE1_BRINGUP_GUIDE.md)

<p align="center">
  <img src="mechanical/previews/dyad_render_hero_split.jpg" alt="Dyad Band v2.2（架构 1 · ECR-002）：8.70 mm 纯平无孔 WHOOP 腕带底座（底面 A-4.0 磁吸充电 + 一体融合 EM7028 遮光挡墙）+ 1.85&quot; 可拆 AMOLED 智能手表（2.81 mm 去拱桥上肩浅轨 + 4× Ø2.0×3.0 不锈钢波珠，合体 18.18 mm；4 块 PCB 100% 字节级零改动）" width="100%">
  <br><sub>Dyad Band v2.2（架构 1 · ECR-002）：8.70 mm 纯平无孔 WHOOP 腕带底座（底面 A-4.0 磁吸充电 + 一体融合 EM7028 遮光挡墙）+ 1.85" 可拆 AMOLED 智能手表（2.81 mm 去拱桥上肩浅轨 + 4× Ø2.0×3.0 不锈钢波珠，合体 18.18 mm；4 块 PCB 100% 字节级零改动）</sub>
</p>

---

## 一、项目简介：v2.2（架构 1 · 一机三态）

**Dyad Band v2.2（架构 1 · ECR-002）** 是一款开源的**「一机三态」分体式健康穿戴与语音智能手表系统**，以**四块冻结 PCB 100% 字节级零改动**为工程基石，在一套腕带底座与可拆屏幕之间丝滑切换三种原生形态：

1. **形态一 · 24/7 无屏 WHOOP 极简腕带（`Base v2.2-WHOOP`，`42.4 × 26.0 × 8.70 mm`）**：
   - 取消顶面外露充电针与燕尾破口，将底座压薄至 **`8.70 mm`**（较 v2.0 `9.40 mm` 再薄 `-0.70 mm`），呈现 100% 封闭光滑纯平顶面与一体式 22 mm WHOOP 表耳（零分型缝）；
   - 创新采用**底面 `A-4.0` 贴肤磁吸充**（`4.00 mm` 间距零改充电座 PCB、`0.15 mm` 微沉台、≥30µ" 镀金、`P0.07` 高阻 `NOPULL` 防汗液电解）+ **一体融合 `EM7028` 遮光挡墙**（单壳水密 `comp=1`），内置 `-X` 全深 `501420+PCM`（95–135 mAh）/ `401420+PCM`（75–110 mAh）大电池与 `BMI270 / SPA06-003 / EM7028 / TMP117` 全天候采集；
2. **形态二 · 1.85" 全功能语音智能手表（合体总厚 `18.18 mm`）**：
   - 运动、骑行或交互时，将 `49.8 × 40.0 × 9.40 mm` 的 **`Screen v2.2`（`SF32LB52-MOD` + `1.85" 390×450 AMOLED` + `502030` 250 mAh + `EC06` 2 点机械表冠 + `SW1` 4 点侧键 + `1506` 喇叭 / 顶进声硅麦 + `TMAG5273A1` 3D 霍尔 + `LTR-329` 环境光）** 沿表带方向轻推滑入；
   - 取消旧版 `7.18 mm` 深拱桥，改用 **`2.81 mm` 去拱桥上肩浅轨**（`-61%` 极浅唇边，合体仍直视底座 `+Y` 侧壁 `LED1`）+ **`4× Ø2.0 × 3.0 mm` 不锈钢压入波珠**（全数落于 `X = 0 / +5.5 mm` 彻底避让 `-Y` BLE 天线净空、`10G SF = 5.99×`）+ 顶面 180° 棋盘四磁盲装；
   - **合体不拆屏直充**：合体整表可直接**正面朝上**落入 **`ChargeDock v2.2`**（`55.82 cm³ < 70 cm³` 享免费打印券）左槽给底座直充（单向受电互不抽电：*合体落左槽仅充底座，屏幕单拆置右槽充*），左右双槽并充仍保 `5.91 mm` 3D 净空；
3. **形态三 · 单拿屏幕 + 磁吸平底盖 / 45° 桌面时钟与 AI 语音斜座**：
   - 卸下屏幕后，可一吸扣上 **`ME-HC-1` 磁吸平底盖**（`2.70 cm³`）抹平 `2.81 mm` 背腔变身极简手持/口袋屏，或磁吸上 **`45°` 桌面时钟小斜座**（`23.54 cm³`）变身桌面时钟与 AI 语音待命座（`ME-HC-1` 对角双磁防误触 + 底座免防丢抑制）。

**Dyad-Forge** 是围绕本项目沉淀的**九角色多 AI 板壳电软协同硬件开发工作流**（`PM / 结构 / 硬件 / 嵌入式 / App / 采购 / 测试 / 独立无状态冷启动盲审`），深度接入 **嘉立创 EDA 专业版 CLI（`lceda-pro V4.1.140`）** 与 `.eprj3` / `.epro2` 生态，形成从唯一参数真源 [`mechanical/params.json`](mechanical/params.json) 到 4 块 0-DRC PCB、215 项 CAD 几何校验、29 项 ASan/UBSan 固件单测与 43 项跨部门 QA 门禁的全链路自动化闭环。

---

## 二、v2.2（架构 1）全链路验证总览

| 模块 | 交付物 | 关键指标 / 工艺 | 自动化验证结果 |
| :--- | :--- | :--- | :--- |
| **腕带主板（`Base_Main v3`）** | [`Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_Main_v3.epro2) | `25.0 × 21.0 × 0.80 mm` 规整 4 层 HASL（**100% 顶面单面贴片**，底面仅 4 组裸铜盘）；`E73(nRF52840)` + `W25Q64JVXGIQ(C2940195)` + `BMI270` + `SPA06-003` + `R2=10kΩ(100mA)`；v2.2 **100% 字节级零改动** | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **光学/皮温子板（`Base_OptSub v3`）** | [`SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_OptSub_v3.epro2) | `10.2 × 14.0 × 0.80 mm` 旋转 90° 2 层沉金（守住免费沉金券）；`EM7028(0,0)` + `Y=-3.0mm` `6.40×0.90 mm` 横置隔热铣槽 + `TMP117(0,-5.2)` 热岛 + 8P FPC；v2.2 **100% 字节级零改动** | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **双位磁吸充电座（`ChargeDock v2` PCB + `v2.2` 外壳）** | [`SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_ChargeDock_v2.epro2) | `80.0 × 26.0 × 1.60 mm` 2 层 HASL **100% 零改动复用**（6P Type-C + 500mA PPTC + SMF5.0A + 双 3-Pin `YTC1P-8530-01`）；搭配 **`ChargeDock v2.2` 外壳（`55.82 cm³ < 70 cm³` 享免费打印券** + `ME-HC-2` 镜片沉窝 + `ME-HC-4` LED 可视 + 合体双充净空 `5.91 mm`） | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **可拆屏幕主板（`Screen v2` 方案 B）** | [`Dyad_V1_Screen.eprj3`](hardware/screen/project/Dyad_V1_Screen.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Screen_v2.epro2) · [`BOM & Bring-up`](hardware/screen/SCREEN_V2_BOM_AND_BRINGUP.md) | **L 型 4 层 `0.80 mm` HASL**（外包络 `45.30 × 35.80 mm`、`185` 颗 `12/18 mil` 免费过孔、**0 盘中孔**、`-Y` 四层 BLE 天线净空、全 `0603` 基础库阻容）；`SF32LB52-MOD` + `1.85" AMOLED` + 双 `RT9080` + 双 I2C + `BMI270` + `TMAG5273A1` + `LTR-329` + `SPU0410` + `NS4150B` + `EC06` 表冠 + `SW1` 侧键；v2.2 **100% 字节级零改动** | 原生严格 4L DRC **0 Error**<br>SCH DRC **0 Error** / 审查 **0 P0** |
| **结构 CAD / 3D 打印件（v2.2）** | [`ARCH1_V22_MECHANICAL_RELEASE.md`](mechanical/ARCH1_V22_MECHANICAL_RELEASE.md) · [`stl/`](mechanical/exports/stl) · [`step/`](mechanical/exports/step) · [`dxf/`](mechanical/exports/dxf) | `Base v2.2-WHOOP` `42.4×26.0×8.70 mm`（纯平顶 + 一体融合 `EM7028` 遮光挡墙 + 上肩 `1.00 mm` 槽）+ `Screen v2.2` `49.8×40.0×9.40 mm`（`H_drop=2.81 mm` 浅唇 + 4× Ø2.0×3.0 波珠，合体 `18.18 mm`）+ **`ChargeDock v2.2`（`55.82 cm³ < 70 cm³`）** + **磁吸平底盖（`2.70 cm³`）** + **45° 桌面时钟小斜座（`23.54 cm³`）**；**13/13 单壳水密 STL（`comp=1`）** + 4/4 冻结 DXF | OpenCASCADE 自动验收 **215 / 215 PASS**<br>（13/13 单壳水密 · 152/152 `0.0000 mm³` 零干涉） |
| **底座固件（Stage 1 + Arch 1 v2.2）** | [`firmware/base/`](firmware/base) · [`STAGE1_BRINGUP_GUIDE.md`](firmware/base/STAGE1_BRINGUP_GUIDE.md) | Zephyr HWMv2 `dyad_base_evt1` + `W25Q64JVXGIQ [ef 40 17]` + **合体直充状态机**（`ver_flags=0x16`、满电 `DYAD_LED_CHARGED_FULL`、在座自动挂起光学与抑制防丢）+ **`300 ms` 霍尔消抖** + `P0.07` 高阻 `NOPULL` 防电解 + 长震 60 s `TMP117` 热掩蔽 + **6 项新增 CTest** | CTest `-Werror` + ASan/UBSan<br>**7 / 7 CTest（29 项 C 单测）全绿** |
| **跨部门 QA & 盲审放行** | [`qa/run_full_qa.py`](qa/run_full_qa.py) · [`REV-20261230-004_APPROVE.md`](review/REV-20261230-004_APPROVE.md) | 五大门禁自动化巡检（结构 / 硬件 / 固件 / 采购与跨契约 / 隐私卫生）+ 全新冷启动只读 `review-bot` 独立盲审 + App 协议/Mock 场景 `M-07`/`M-08` 对齐 | **Full QA Gate 43 / 43 PASS**<br>无状态盲审 **`APPROVE`** |

---

## 三、v2.2（架构 1 · 一机三态）主视觉渲染、合体图解与工程蓝图

### 1. 半滑入合体瞬间写实棚拍 & 上肩浅轨 3D 实景 4 步合体图解

<p align="center">
  <img src="mechanical/previews/dyad_render_hero_midslide.jpg" alt="Dyad Band v2.2 半滑入合体瞬间写实棚拍" width="100%">
  <br><sub>半滑入合体瞬间写实棚拍：8.70 mm 纯平无孔 WHOOP 底座上肩 1.00 mm 隐形槽与 Screen v2.2 2.81 mm 去拱桥浅唇丝滑咬合</sub>
</p>

<p align="center">
  <img src="mechanical/previews/arch1_v22_docking_sequence.png" alt="Dyad Band v2.2 上肩浅轨 3D 实景 4 步合体图解" width="100%">
  <br><sub>上肩浅轨 3D 实景 4 步合体图解：对准肩槽 → 沿表带方向轻推滑入 → 4× Ø2.0×3.0 波珠落坑 + 棋盘四磁锁紧 → 合体 18.18 mm（底座 LED1 仍直视可见）</sub>
</p>

### 2. 一机三态 + 单套双充全景 & 全形态 6 宫格工业棚拍渲染

<p align="center">
  <img src="mechanical/previews/dyad_v22_panorama_4mode.jpg" alt="Dyad Band v2.2 一机三态 + 单套双充全景" width="100%">
  <br><sub>一机三态 + 单套双充全景：24/7 无屏 WHOOP 腕带、合体 1.85" 语音智能手表、磁吸平底盖 / 45° 桌面时钟斜座与 ChargeDock v2.2 单套双充</sub>
</p>

<p align="center">
  <img src="mechanical/previews/arch1_v22_hero_renders.png" alt="Dyad Band v2.2 全形态 6 宫格工业棚拍渲染" width="100%">
  <br><sub>全形态 6 宫格工业棚拍渲染（2× 超采样 VTK 实模）：无屏纯平态、底面 A-4.0 与内构实装、2.81 mm 浅背+平底盖、45° 桌面小斜座、合体 18.18 mm X=0 剖切、ChargeDock v2.2 双充</sub>
</p>

### 3. 全层级 1:1 爆炸分解蓝图、关键工程剖面与 3D 交互预览

| 全层级 1:1 OpenCASCADE 爆炸分解工程蓝图（13 层 + 双配件） | 关键工程纵横剖面尺寸标注图（上肩槽 / A-4.0 / 波珠 / 双充） |
| :---: | :---: |
| ![全层级 1:1 爆炸分解工程蓝图](mechanical/previews/dyad_exploded_blueprint.png) | ![关键工程纵横剖面尺寸标注图](mechanical/previews/arch1_v22_cross_sections.png) |

| 上肩浅轨拆装 & ChargeDock v2.2 正面直充蓝图 | 一体融合 EM7028 遮光挡墙底壳 3D 剖切复核 |
| :---: | :---: |
| ![上肩浅轨与 ChargeDock v2.2 蓝图](mechanical/previews/dyad_mechanism_dock_blueprint.png) | ![一体融合挡墙底壳复核](mechanical/previews/base_bottom_integrated_baffle_review.png) |

> 交互式 3D 实模预览：在浏览器直接打开 [`mechanical/previews/dyad_3d_interactive.html`](mechanical/previews/dyad_3d_interactive.html)（内置全部真实 v2.2 STEP 网格，支持 6 种形态一键切换与缩放旋转）。

### 4. 四块冻结 0-DRC PCB 与原理图（嘉立创 EDA Pro 实出截图）

| 工程 | PCB 布局布线（原生严格 0 DRC） | 原理图（Base/Dock 0 Findings · Screen 0 P0） |
| :--- | :---: | :---: |
| **腕带 4 层单面主板 v3**<br>`Dyad_V1_Base_Main` (`25.0×21.0 mm`) | ![Base Main v3 PCB](hardware/base-main/screenshots/pcb.png) | ![Base Main v3 SCH](hardware/base-main/screenshots/P1.png) |
| **旋转光学 & 皮温子板 v3**<br>`SplitBand_V1_Base_OptSub` (`10.2×14.0 mm`) | ![OptSub v3 PCB](hardware/base-optsub/screenshots/pcb.png) | ![OptSub v3 SCH](hardware/base-optsub/screenshots/P1.png) |
| **双位磁吸充电座 v2**<br>`SplitBand_V1_ChargeDock` (`80.0×26.0 mm`) | ![ChargeDock v2 PCB](hardware/charge-dock/screenshots/pcb.png) | ![ChargeDock v2 SCH](hardware/charge-dock/screenshots/P1.png) |
| **可拆屏幕 L 型 4 层主板 v2**<br>`Dyad_V1_Screen` (`45.3×35.8 mm`, `0.80 mm`) | ![Screen v2 PCB](hardware/screen/screenshots/pcb.png) | ![Screen v2 SCH](hardware/screen/screenshots/P1.png) |

---

## 四、嘉立创 EDA Pro CLI 接入与全链路复现指南

### 1. 四块硬件工程校验与 `.epro2` 一键导入立创云端账号

```bash
# 1）检查四块板原生严格 DRC（0 Error 实测报告）
# - hardware/base-main/drc_v3_final_verified.json
# - hardware/base-optsub/drc_v3_final_verified.json
# - hardware/charge-dock/drc_v2_strict.json
# - hardware/screen/drc_v2_strict.json

# 2）运行底座/充电座原理图审查与高清截图导出流水线
bash hardware/run_qa_exports.sh

# 3）将已校验的 .epro2 工程自动导入已登录的嘉立创 EDA 在线账号
bash hardware/upload_to_online_account.sh
```

> 本地立创工程文件位于：
> - [`hardware/base-main/project/Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3)
> - [`hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3)
> - [`hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3)
> - [`hardware/screen/project/Dyad_V1_Screen.eprj3`](hardware/screen/project/Dyad_V1_Screen.eprj3)

### 2. 结构参数化再生与 215 项自动化验收

```bash
# 需准备 Python + CadQuery + trimesh + ezdxf 环境
python3 mechanical/scripts/generate_splitband_cad.py
python3 mechanical/scripts/verify_mechanical.py
```

### 3. 底座固件主机侧单元测试（7/7 CTest · 29 C 单测）与板级一致性校验

```bash
# 1）校验 Zephyr DTS 引脚映射、P0.07 NOPULL、W25Q64JVXGIQ [ef 40 17] 与 CPL-03 硬件契约一致性
python3 firmware/base/tests/verify_board_and_config.py

# 2）编译并运行全部 7 组 CTest 单元测试（29 项 C 单测，含 -Werror / AddressSanitizer / UBSan）
cmake -S firmware/base/tests -B firmware/base/tests/build
cmake --build firmware/base/tests/build -j
ctest --test-dir firmware/base/tests/build --output-on-failure -V
```

### 4. 一键运行跨部门五大门禁 QA 巡检（43/43 PASS）

```bash
python3 -B qa/run_full_qa.py
```

---

## 五、仓库结构与部门专属目录索引

本项目实行**多 AI 部门专属目录隔离 + Linear 工单六段式闭环 + 独立测试与无状态冷启动盲审放行**（详见 [`AGENTS.md`](AGENTS.md)）：

```text
dyad-band/
├── AGENTS.md                       # 多角色分工、Linear 六段式闭环与无状态审核放行规范
├── PROJECT_CHARTER.md              # 项目立项书与耦合任务拆分
├── pm/                             # 项目管理部：工程变更单、Linear 看板同步与 PM Bot 配置
├── docs/                           # 跨部门冻结耦合契约（CPL-01..05 v2.2）与提交规范（CONVENTIONS.md）
├── mechanical/                     # 结构组：params.json、CadQuery 脚本、13 水密 STL / STEP / 4 DXF、蓝图与 3D 交互页
├── hardware/                       # 硬件组：4 块 0-DRC .eprj3 / .epro2（Base_Main/OptSub/ChargeDock/Screen v2）与带板指南
├── firmware/base/                  # 嵌入式组：Zephyr HWMv2 底座固件、合体直充安全状态机与 7/7 CTest（29 C 单测）
├── app/                            # App 组：二期跨平台 Flutter 本地隐私架构基线、Mock 场景（M-01..M-08）与协议核对单
├── procurement/                    # 采购组：供应链审计与逐行总 BOM 成本精算（单套底座电子 BOM ¥114.41）
├── qa/                             # 测试组：五大门禁自动化验收脚本（run_full_qa.py，43/43 PASS）与客观测试报告
└── review/                         # 审核部：无状态冷启动盲审裁决归档（仅 APPROVE 后放行）
```

---

## 六、计划横向评测的全球大模型厂商

为验证 **Dyad-Forge** 工作流在不同大模型底座下的立创 EDA CLI 工具调用稳定性、异形板约束遵守能力与 DRC 收敛效率，计划在统一基准任务上横向评测以下 7 家全球模型厂商：

- `Google` · `OpenAI` · `Anthropic` · `DeepSeek` · `阿里云通义千问（Qwen）` · `智谱 AI（GLM）` · `月之暗面（Kimi）`

---

## 七、项目里程碑

- [x] **Stage 1 / v2.0（已完成）**：CPL-01~05 v2.0 轻薄三区冻结、底座三块 EVT-1 v3/v2 硬件原生严格 0-DRC / 原理图审查 0-Findings、Zephyr 底座固件与供应链成本精算闭环
- [x] **Stage 1.2 / v2.1–v2.2（已完成 · 架构 1 ECR-002）**：完成 `Screen v2` L 型 4 层 `0.80 mm` 0-DRC 主板、`Base v2.2-WHOOP` `8.70 mm` 纯平无孔底充（`A-4.0` + 一体融合 `EM7028` 遮光挡墙）、`Screen v2.2` `2.81 mm` 去拱桥浅轨（合体 `18.18 mm`）、`ME-HC-1` 平底盖 / 45° 桌面时钟小斜座、`ChargeDock v2.2`（`55.82 cm³ < 70 cm³`）、固件合体直充与 300 ms 霍尔消抖升级；**4 块 PCB 100% 字节级零改动**，通过 **215/215 CAD + 7/7 CTest (29 C 单测) + 43/43 Full QA Gate + 无状态盲审 `REV-20261230-004 APPROVE`**
- [ ] **Stage 1.5（打样验证）**：P0 肩轨三档（`0.16 / 0.18 / 0.20 mm`）MJF PA12 手感件与 `ChargeDock v2.2` 实测、`ZC-A1D85W-010` / `EC06` / `501420+PCM` 实物卡尺复核、四板打样与实板传感器/BLE/底充联调
- [ ] **Stage 2（屏幕固件 & App 生态）**：`SF32LB52` + LVGL 60FPS 屏幕固件与 AI 语音交互、Flutter 纯本地隐私 App（含 `M-01..M-08` Mock 模拟器与双端 BLE OTA）及多模型基准评测报告

---

## 八、协作规范与开源协议

- 提交规范请遵循 [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md)（单主仓按部门分笔逐步推送，统一 `<大写前缀>:【<部门>】<中文简述>（DYA-<单号>）`）。
- 本项目采用 **[MIT License](LICENSE)** 开源协议，欢迎爱好者复刻、二次开发与提交 PR。
