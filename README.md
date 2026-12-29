# Dyad Band · Dyad-Forge（嘉立创 EDA 板壳电软协同 AI 硬件开发工作流）

> `#嘉立创EDA AI生态热身赛` · **AI Agent 赛道** · 开源超薄分体无屏健康手环 **Dyad Band** + 多 AI 协同硬件工作流 **Dyad-Forge**（结构 / 硬件 / 固件 / 采购 / 测试 / 盲审全链路闭环）

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![EDA: JLCEDA Pro CLI](https://img.shields.io/badge/EDA-JLCEDA%20Pro%20CLI%20V4.1.140-2F6BFF)](https://lceda.cn/)
[![DRC: 0 Errors](https://img.shields.io/badge/Native%20Strict%20DRC-0%20Errors%20(3%2F3%20PCBs)-16A34A)](hardware/HW_EVT1_BOM_AND_BRINGUP.md)
[![Schematic Review: 0 Findings](https://img.shields.io/badge/Schematic%20Review-0%20Findings%20(3%2F3%20PCBs)-16A34A)](hardware/base-main/schematic_review/findings.final.json)
[![CAD Checks: 103/103](https://img.shields.io/badge/CAD%20Verification-103%2F103%20Pass-16A34A)](mechanical/verification_report.json)
[![Firmware Tests: 7/7](https://img.shields.io/badge/Firmware%20CTest%20ASan%2FUBSan-7%2F7%20Pass-16A34A)](firmware/base/STAGE1_BRINGUP_GUIDE.md)

<p align="center">
  <img src="mechanical/previews/dyad_render_hero_split.jpg" alt="Dyad Band v2.0 9.40 mm 收腰超薄无屏腕带底座与 6.15 mm 磁吸燕尾可拆无线屏幕主视觉渲染图" width="100%">
  <br><sub>Dyad Band v2.0 · 9.40 mm 亲肤收腰腕带底座 + 6.15 mm 磁吸可拆无线 AMOLED 屏幕（合体仅 15.70 mm，支持 WHOOP 22 mm 表带）</sub>
</p>

---

## 一、项目简介

**Dyad Band** 是一款开源的**超薄分体式健康穿戴硬件**：日常以仅 **`9.40 mm`** 厚（30° 亲肤收腰可视直壁 `6.9 mm`）的**无屏健康腕带底座（主机）**全天候采集心率、医疗级皮温、运动与气压数据；需要实时查看指标（骑行、跑步机、力量训练组间心率回落、桌面时钟）时，将 **`6.15 mm` 磁吸隐藏燕尾可拆无线 1.47" AMOLED 屏幕（子机）** 滑入腕带、车把座或双位桌搭充电座，通过 BLE 5.3 实时同步显示，并支持离体忘拿震动提醒。

**Dyad-Forge** 是围绕本项目沉淀的**九角色多 AI 板壳电软协同硬件开发工作流**（`PM / 结构 / 硬件 / 嵌入式 / App / 采购 / 测试 / 独立无状态冷启动盲审`），深度接入 **嘉立创 EDA 专业版 CLI（`lceda-pro V4.1.140`）** 与 `.eprj3` / `.epro2` 生态，跑通四大工程闭环：

1. **三区并排轻薄板壳协同（v1.2 `12.0 mm` → v2.0 `9.40 mm`）**：彻底打破传统“电池压在主控屏蔽罩上”的叠罗汉架构，改为 **-X 全深大电池仓（`501420+PCM` 95–135 mAh，远离热源 >8 mm 与天线 >19 mm）| 居中旋转光学/皮温子板 | +X 单面四层主板 + 下置刚性 `0827` 振动马达**；通过唯一参数真源 [`mechanical/params.json`](mechanical/params.json) 与 OpenCASCADE B-Rep 自动验证达成 **103/103 全项零干涉**。
2. **立创现货核验与经济型单面 DFM**：经 `lceda-pro` 查库与采购供应链审计，锁定 `W25Q64JVXGIQ (C2940195)` `XSON-8 4×4mm` Flash、`TP4057` `R2=10kΩ (C25744)` 100 mA 散热铺铜、双边 `>10 mm` 常规 `0.80 mm` 光学沉金子板（守住嘉立创免费沉金券且防铣槽断板）与非对称 `3.0 mm` N52 充电座强磁（`0.69 kgf` 稳压弹簧针），**4 层主板 100% 顶面单面贴片 HASL**。
3. **四层高密布线与双零硬校验**：基于真实焊盘坐标实现四层正交布线（`L1` 顶面单面器件 / `L15` 完整地平面 / `L16` 横向 / `L2` 纵向 + 仅 4 组 `0.00 mm` 裸铜焊盘，底面 0 颗 SMT 器件），三块工程均实跑嘉立创 EDA 原生严格 DRC **0 Error** 且 `easyeda-schematic-review` **0 Findings**。
4. **软硬对齐与可验证固件**：根据耦合引脚契约生成 Zephyr HWMv2 板级包与设备树（避让 nRF52840 `TWIM1/SPIM1` 同址冲突、锁定 `W25Q64JVXGIQ` `jedec-id = [ ef 40 17 ]`），31 路引脚 100% 对齐，内置 `-Werror` + ASan/UBSan 主机侧单元测试（**7/7 CTest 全绿**）。

---

## 二、v2.0 轻薄三区全链路验证总览

| 模块 | 交付物 | 关键指标 / 工艺 | 自动化验证结果 |
| :--- | :--- | :--- | :--- |
| **腕带主板（v3）** | [`Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_Main_v3.epro2) | `25.0 × 21.0 × 0.80 mm` 规整 4 层 HASL（方案 1B，无 U 缺口）；**顶面 100% 单面贴片**（Top 41 SMT + J2；Bottom 仅 J1/J4/J5/J6 裸铜盘）；`E73(nRF52840)` + `W25Q64JVXGIQ(C2940195)` + `BMI270` + `SPA06-003` + `R2=10kΩ(100mA)`；666 段走线 / 175 颗免费 `0.20/0.45mm` 过孔；`+X` 天线四层净空 | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **光学/皮温子板（v3）** | [`SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_Base_OptSub_v3.epro2) | `10.2 × 14.0 × 0.80 mm` 旋转 90° 2 层沉金（保免费券）；`EM7028(0,0)` + `Y=-3.0mm` `6.40×0.90 mm` 横置隔热铣槽 + `TMP117(0,-5.2)` 独立无铺铜热岛 + 8P 双触点 FPC | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **双位磁吸充电座（v2）** | [`SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3) · [`.epro2`](hardware/exports/Dyad_V1_ChargeDock_v2.epro2) | `80.0 × 26.0 × 1.60 mm` 2 层 HASL **100% 零改动复用**；6P Type-C + 500mA PPTC + SMF5.0A + 双 3-Pin `YTC1P-8530-01`（工作高 `10.50 mm`），搭配 8× `5×3×3.0 mm` 非对称强磁（`0.69 kgf`） | 原生严格 DRC **0 Error**<br>原理图审查 **0 Findings** |
| **结构 CAD / 3D 打印件** | [`mechanical/exports/stl/`](mechanical/exports/stl) · [`step/`](mechanical/exports/step) · [`dxf/`](mechanical/exports/dxf) | 底座 `42.4×26.0×9.40 mm`（30° 收腰 + 腰线 WHOOP 表耳）+ 方案 C 屏幕 `49.8×29.6×6.15 mm` 全遮表耳（合体 `15.70 mm`）+ `92.0×52.8×16.0 mm` 充电座；`-X` 全深仓兼容 `501420+PCM (22.5mm, 95–135mAh)` / `401420+PCM (75–110mAh)`；10 个水密 STL + 4 份 DXF | OpenCASCADE 自动验收 **103 / 103 通过**<br>（10/10 水密 · 61/61 `0.0000 mm³` 干涉） |
| **底座固件（Stage 1）** | [`firmware/base/`](firmware/base) | Zephyr HWMv2 `dyad_base_evt1` 板级包；全传感器驱动 + `W25Q64JVXGIQ [ef 40 17]` + BLE HRS/自定义 GATT + 离体忘拿震动与心率回落状态机 | CTest `-Werror` + ASan/UBSan<br>**7 / 7 全绿** |

---

## 三、工程拆解图、渲染图与 PCB 实出预览

### 1. 1:1 真实 OpenCASCADE 矢量拆解蓝图 & 影棚 PBR 爆炸拆解

| 1:1 真实 CAD 消隐拆解蓝图（14 层） | 并排三区影棚 PBR 爆炸渲染 |
| :---: | :---: |
| ![1:1 CAD 拆解蓝图](mechanical/previews/dyad_exploded_blueprint.png) | ![影棚 PBR 爆炸拆解](mechanical/previews/dyad_render_exploded_studio.jpg) |

### 2. 隐藏燕尾滑轨、双位磁吸充电座 & Z 轴剖面验证

| 隐藏燕尾滑轨 & 52.8 mm 充电座蓝图 | 双位磁吸桌搭充电座实景渲染 |
| :---: | :---: |
| ![滑轨与充电座蓝图](mechanical/previews/dyad_mechanism_dock_blueprint.png) | ![桌搭充电座渲染](mechanical/previews/dyad_render_desk_dock.jpg) |

| Z 轴并排三区剖面与平面布局 | P0 / EVT 3D 装配实体预览 |
| :---: | :---: |
| ![Z 轴剖面图](mechanical/previews/mechanical_cross_sections.png) | ![3D 装配视图](mechanical/previews/mechanical_3d_views.png) |

### 3. 三块 EVT-1 v3/v2 PCB 与原理图（嘉立创 EDA Pro 实出截图）

| 工程 | PCB 布局布线（原生严格 0 DRC） | 原理图（审查 0 Findings） |
| :--- | :---: | :---: |
| **腕带 4 层单面主板 v3**<br>`Dyad_V1_Base_Main` (`25.0×21.0 mm`) | ![Base Main v3 PCB](hardware/base-main/screenshots/pcb.png) | ![Base Main v3 SCH](hardware/base-main/screenshots/P1.png) |
| **旋转光学 & 皮温子板 v3**<br>`SplitBand_V1_Base_OptSub` (`10.2×14.0 mm`) | ![OptSub v3 PCB](hardware/base-optsub/screenshots/pcb.png) | ![OptSub v3 SCH](hardware/base-optsub/screenshots/P1.png) |
| **双位磁吸充电座 v2**<br>`SplitBand_V1_ChargeDock` (`80.0×26.0 mm`) | ![ChargeDock v2 PCB](hardware/charge-dock/screenshots/pcb.png) | ![ChargeDock v2 SCH](hardware/charge-dock/screenshots/P1.png) |

---

## 四、嘉立创 EDA Pro CLI 接入与全链路复现指南

### 1. 硬件工程校验与 `.epro2` 一键导入立创云端账号

```bash
# 1）检查三块板原生严格 DRC（0 Error 实测报告）
# - hardware/base-main/drc_v3_final_verified.json
# - hardware/base-optsub/drc_v3_final_verified.json
# - hardware/charge-dock/drc_v2_strict.json

# 2）运行全套工程原理图审查与 6 张高清截图导出流水线
bash hardware/run_qa_exports.sh

# 3）将 3 份已校验的 v3/v2 .epro2 工程自动导入已登录的嘉立创 EDA 在线账号
bash hardware/upload_to_online_account.sh
```

> 本地立创工程文件位于：
> - [`hardware/base-main/project/Dyad_V1_Base_Main.eprj3`](hardware/base-main/project/Dyad_V1_Base_Main.eprj3)
> - [`hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3`](hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3)
> - [`hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3`](hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3)

### 2. 结构参数化再生与 103 项自动化验收

```bash
# 需准备 Python + CadQuery + trimesh + ezdxf 环境
python3 mechanical/scripts/generate_splitband_cad.py
python3 mechanical/scripts/verify_mechanical.py
```

### 3. 底座固件主机侧单元测试（7/7 ASan/UBSan）与板级一致性校验

```bash
# 1）校验 Zephyr DTS 引脚映射、W25Q64JVXGIQ [ef 40 17] 与 CPL-03 硬件契约一致性
python3 firmware/base/tests/verify_board_and_config.py

# 2）编译并运行全部 7 组 CTest 单元测试（含 -Werror / AddressSanitizer / UBSan）
cmake -S firmware/base/tests -B firmware/base/tests/build
cmake --build firmware/base/tests/build -j
ctest --test-dir firmware/base/tests/build --output-on-failure
```

### 4. 一键运行跨部门五大门禁 QA 巡检

```bash
python3 qa/run_full_qa.py
```

---

## 五、仓库结构与部门专属目录索引

本项目实行**多 AI 部门专属目录隔离 + Linear 工单六段式闭环 + 独立测试与无状态冷启动盲审放行**（详见 [`AGENTS.md`](AGENTS.md)）：

```text
dyad-band/
├── AGENTS.md                       # 多角色分工、Linear 六段式闭环与无状态审核放行规范
├── PROJECT_CHARTER.md              # 项目立项书与耦合任务拆分
├── pm/                             # 项目管理部：变更单（ECR-001）、Linear 看板同步与 PM Bot 配置
├── docs/                           # 跨部门冻结耦合契约（CPL-01..05）与提交规范（CONVENTIONS.md）
├── mechanical/                     # 结构组：params.json、CadQuery 脚本、10 水密 STL / STEP / 4 DXF、1:1 拆解蓝图与渲染
├── hardware/                       # 硬件组：3 块 0-DRC .eprj3 / .epro2、4L 路由器、原理图审查与带板指南
├── firmware/base/                  # 嵌入式组：Zephyr HWMv2 底座固件、全传感器驱动与 7/7 CTest 套件
├── app/                            # App 组：二期跨平台 Flutter 本地隐私架构基线与 CPL-05 协议核对单
├── procurement/                    # 采购组：v2.0 供应链审计与逐行总 BOM 成本精算（单套电子 BOM ¥114.41）
├── qa/                             # 测试组：五大门禁自动化验收脚本（run_full_qa.py）与客观测试报告
└── review/                         # 审核部：无状态冷启动盲审裁决归档（仅 APPROVE 后放行）
```

---

## 六、计划横向评测的全球大模型厂商

为验证 **Dyad-Forge** 工作流在不同大模型底座下的立创 EDA CLI 工具调用稳定性、异形板约束遵守能力与 DRC 收敛效率，计划在统一基准任务上横向评测以下 7 家全球模型厂商：

- `Google` · `OpenAI` · `Anthropic` · `DeepSeek` · `阿里云通义千问（Qwen）` · `智谱 AI（GLM）` · `月之暗面（Kimi）`

---

## 七、项目里程碑

- [x] **Stage 1 / v2.0（已完成）**：CPL-01~05 v2.0 轻薄三区冻结（`9.40 mm` 底座 + `6.15 mm` 方案 C 屏幕 = `15.70 mm`）、10 件水密 CAD（103/103 零干涉）、3 块 EVT-1 v3/v2 硬件（原生严格 0-DRC / 原理图审查 0-Findings）、Zephyr 底座固件（7/7 CTest）、供应链精算与全量 QA/无状态盲审闭环
- [ ] **Stage 1.5（打样验证）**：P0 滑轨 PA12 三档公差手感件实测、`501420+PCM` 实样卡尺分容复核、EVT-1 三板打样与顶面单面 SMT、实板传感器读数与 BLE 链路联调
- [ ] **Stage 2（屏幕子机 & 生态拓展）**：基于 `SF32LB52`（兼容立创黄山派 `1.85"` `CO5300` 先期联调与 `1.47"` 细长屏）的无线屏幕子机、骑行车把燕尾座、Flutter 纯本地 App 及多模型基准评测报告

---

## 八、协作规范与开源协议

- 提交规范请遵循 [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md)（单主仓按部门分笔逐步推送，统一 `<大写前缀>:【<部门>】<中文简述>（DYA-<单号>）`）。
- 本项目采用 **[MIT License](LICENSE)** 开源协议，欢迎爱好者复刻、二次开发与提交 PR。
