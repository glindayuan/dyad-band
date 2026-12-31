# Dyad Band v2.2.1（架构 1 · 红队 P0/P1 修复）跨部门独立质量验收门禁清单（QA Gate Checklist · Hardened v5）

> **责任角色**：测试专属 Bot（`qa-bot`）  
> **适用版本**：Dyad Band v2.2.1 架构 1 红队修复（`CPL-01-v2.2.1-Arch1-WHOOP-RedTeamFix`：WHOOP 纯平顶 `8.70 mm` 底座 + 表耳 `Ø0.98×1.00 mm` 弹簧耳杆盲孔 + 底面 A-4.0 直充与 `P1` 走线槽 + `Screen v2.2.1` `2.93 mm` 浅唇 / `18.30 mm` 合体厚 / `0.16 mm` 防晃支脚 / 波珠 `Ø2.03` 台阶盲孔与 Golomb 0 错位假锁 + 双 `ME-HC-1` 配件 + `ChargeDock v2.2.1` `56.65 cm³ < 70 cm³` / 4 螺丝刚性底盖 / 6 柱防掉磁铁顶架 / `0.50 & 0.49 mm` 黄金半行程弹簧针 / 删 `front_stop` 避让 `t=2.0/2.4 mm` 折回表带 + 4 块冻结 PCB 零改动；同时完整保留 v2.0/v2.1/v2.2 及历史审查全量回归门禁）  
> **独立性铁律**：
> 1. `qa-bot` **严禁修改** `mechanical/`、`hardware/`、`firmware/`、`app/`、`docs/`、`procurement/`、`video/` 等任何研发部门源文件；一切 QA 清单、巡检脚本与报告仅写入 `qa/`。
> 2. **绝不轻信任何部门的口头自述或过时报告**；所有关键门禁必须由自动化脚本直接复跑或直读底层工程真源（`.epcb2`、`.dxf`、`.stl`、`.epro2`、`.dts`、`.h`、`.sh`），并对时间戳进行防过期校验。
> 3. **放行红线**：五大门禁 **100% PASS（0 FAIL、0 SKIP）** 且完成 **12 张核心工程图与渲染图**（6 张硬件截图 + `mechanical_cross_sections.png` + 2 张 1:1 CAD 蓝图 + 3 张 v2.0 影棚渲染图）独立高分辨率视觉抽查后，方可输出 `QA_VERDICT: PASS` 提交无状态审核官（`review-bot`）；任一门禁出现 `FAIL` 即如实判 `FAIL` 并附精确复现证据。

---

## 一、一键复跑巡检脚本

脚本路径：[`qa/run_full_qa.py`](run_full_qa.py)

```bash
# 1. 正式全量 QA（在项目根目录执行，依次复跑五大门禁并输出全脱敏正式报告）
python3 -B qa/run_full_qa.py --write-report

# 2. 只跑指定门禁（如仅复测硬件与卫生安全）
python3 -B qa/run_full_qa.py --gates 2,5

# 3. 纯静态干跑模式（不执行外部构建/CAD 脚本，适用于研发并行期快速自查；输出 verdict=INCOMPLETE，不可用于放行）
python3 -B qa/run_full_qa.py --no-exec

# 4. 脚本解析器与规则内置自检（纯内存自测，不触碰任何研发目录）
python3 -B qa/run_full_qa.py --self-test
```

正式全量运行产物（均位于 `qa/`）：
- 人类与 `review-bot` 可读客观报告：`qa/QA_REPORT_V2_SLIM.md`（或时间戳报告 `qa/QA_REPORT_<YYYYMMDD_HHMMSS>.md`）
- 机器可读结构化结果：`qa/qa_report_latest.json`

---

## 二、五大独立验证门禁明细

### 门禁 1（结构 / ME）：STL 水密、3D 零干涉、轻薄堆叠与关键预览图核验

| 检查项 ID | 核验内容 | 验证方式与真源 | 放行标准（PASS 条件） |
| :---: | :--- | :--- | :--- |
| **G1-1** | 独立复跑结构验收脚本 | 执行 `mechanical/.venv/bin/python -B mechanical/scripts/verify_mechanical.py` | 退出码 `0`；`mechanical/verification_report.json` 时间戳新鲜，`passed == true`、`total_checks >= 243`（v2.2.1；v2.2 为 `>= 215`）、`failure_count == 0`、`version == params.json["version"]`（`CPL-01-v2.2.1-Arch1-WHOOP-RedTeamFix`） |
| **G1-2** | 100% STL 水密单壳体流形（`comp=1`）与免费券红线 | 解析 `verification_report.json["stl_checks"]` 并直读 `mechanical/exports/stl/*.stl` 二进制网格 | 目录下全部 **15/15** 个 v2.2.1 STL（含新增 `EVT_charging_dock_bottom_cover.stl`、`EVT_charging_dock_magnet_retainer.stl` 与升级 `P0_screen_v2_dummy_gap015/025/035.stl`）均被核验覆盖；100% `watertight == true`、`connected_components == 1`、`ok == true`、`volume_mm3 > 0`；`EVT_charging_dock_dual_v22.stl` 实测 `56.65 cm³ < 70 cm³` 且三轴 `≤ 100 mm`；11 项退役旧件（独立挡墙、v2.1 充电座、旧 `gap016/018/020` 哑模）0 残留 |
| **G1-3** | 全组合 OpenCASCADE 3D 零干涉 | 解析 `verification_report.json["interference_checks"]` | 不少于 **167** 对装配组合（含 `±X` 滑轨行程、一体挡墙、双 `ME-HC-1` 配件、`ChargeDock v2.2.1` 底盖/磁铁顶架/6× 弹簧针导向孔与 `t=2.0/2.4 mm` 折回表带包络）；全部 `ok == true` 且 `clash_mm3 == 0.0000 mm³` |
| **G1-4** | Dyad v2.2.1 底座轻薄与浅唇红线 | 直读 `mechanical/params.json` 与 `P0_base_dummy.stl` Z 外廓 | `body_h_z == 8.70 mm`（`≤ 9.5 mm` 红线）、`P0_base_dummy.stl Z ≈ 8.70 mm`（`±0.10 mm`）、合体总厚 `18.30 mm`、`H_drop == 2.93 mm`、`E73` 顶壁 `≥ 0.80 mm`（`0.82 mm`）、防晃支脚 `≥ 0.16 mm` |
| **G1-5** | 电池 / 马达 / 磁铁 / 光学窗 / 架构 1 参数自洽 | 直读 `mechanical/params.json` 内部几何字段 | 电池 `401420`（EVT1 主推）/`501420`（来料 `≤ 4.90 mm` QC）编码与 `battery_bay` 自洽；7 组磁铁槽 XY 间隙全达 `+0.30 mm`；`contacts_a40` `4.00 mm` 间距、`P1 ≤ 1.50 mm` 含内走线槽；4× 波珠 `P+=[0,+7.2]` / `P-=[+2.0,+5.6]` 距 `-Y BLE +6.40 mm`；一体挡墙顶降 `-0.10 mm`（`Z=1.86 mm`、`+0.15 mm` PORON 隙、`0.20×45°` 导角）；`ME-HC-1..4` 全部自洽 |
| **G1-6** | PCB DXF 外框与关键预览图完整 | `ezdxf`（含零依赖纯 Python ASCII DXF 兜底）实测 4 份 DXF `OUTLINE` 包围盒 + 核验关键 PNG/HTML | 4 份 DXF 与 `params.json` 偏差 `≤ 0.25 mm`；`mechanical_cross_sections.png`、`mechanical_3d_views.png`、`dyad_exploded_blueprint.png`、`dyad_mechanism_dock_blueprint.png`、`base_bottom_integrated_baffle_review.png`、`arch1_v22_cross_sections.png`、`arch1_v22_hero_renders.png`、`v221_redteam_fix_cutaways.png` 及 `dyad_3d_interactive.html` 全部存在且合法 |
| **G1-7** | **Arch 1 v2.2.1 全量冻结件、一体挡墙、ME-HC-1..4 与 4 PCB DXF 零改动校验** | `trimesh`/二进制 STL 直读 + 全量 SHA256 比对 + 41 项核心 B-Rep 探针、27 对关键零干涉与 24 项 `key_metrics` 实跑核验 + 退役件残留扫描 | **4/4 冻结 PCB DXF 100% 与 `main` (`15b60d2`) 字节级 SHA256 零改动**；**34/34** 份 v2.2.1 冻结导出（4 DXF + 15 STL + 15 STEP）字节级 SHA256 锁死；`EVT_base_bottom_shell.stl` 单壳水密（`watertight=True, comp=1`, `2183.41 mm³`, `41.5×26.0×3.95 mm`）；`EVT_charging_dock_dual_v22.stl` 直读 `56.65 cm³ < 70 cm³`；11 项退役旧件 0 残留且活跃文件 0 误引用；41 项核心探针、27 对零干涉与 24 项 `key_metrics` 100% PASS |
| **G1-8** | **v2.2.1 红队专项物理门禁（独立复算，不轻信结构报告）** | `qa/run_full_qa.py` 直读 `params.json` 独立复算 + 242 姿态穷举 + 新增件二进制 STL 直读 + 4/4 DXF 逐字节哈希 | ① 弹簧针压缩量左槽 `0.50 mm` & 右槽 `0.49 mm ∈ [0.40, 0.70] mm` + 刚性底盖 `EVT_charging_dock_bottom_cover.stl`（`wt=True, comp=1`）；② 波珠台阶盲孔 `Ø2.03` / 滑动压缩 `0.230 mm ∈ [0.12, 0.30]` / 锁定真预紧 `+0.075 mm` / `Z=8.15` 全落平直唇面 `[7.88, 8.50]` / `dx ∈ [-15, +15]`（步长 `0.25 mm`，0°/180° 共 242 姿态）独立穷举 `0` 错位假锁；③ `EVT_charging_dock_magnet_retainer.stl`（`wt=True, comp=1`）6 柱防掉最大移位 `0.08 mm ≤ 0.10 mm`；④ `front_stop` 已删、`t=2.0/2.4 mm` 折回表带 0 干涉、表耳 `Ø0.98` 外封盲孔 + 7 组磁铁槽 `+0.30 mm`；⑤ 4/4 PCB DXF SHA256 零改动 |

---

### 门禁 2（硬件 / HW & EDA）：三板严格 0-DRC、原理图 0-Findings、单面贴片与脚本核验

覆盖三块目标板：`Base_Main` (`hardware/base-main`)、`Base_OptSub` (`hardware/base-optsub`)、`ChargeDock` (`hardware/charge-dock`)

| 检查项 ID | 核验内容 | 验证方式与真源 | 放行标准（PASS 条件） |
| :---: | :--- | :--- | :--- |
| **G2-1** | 工程文件完整 | 检查各板 `project/*.eprj3`、`project/pcb/*.epcb2`、`project/sch/*/*.esch2` | 三板工程主文件、PCB、原理图均存在且非空 |
| **G2-2** | 三板原生严格 PCB DRC = `0 error` | 自动定位各板最新原生严格 `*drc*.json` | `drcPassedStrict/drcPassed == true`、`0 error`、时间戳不早于 `PCB1.epcb2` 超过 120s |
| **G2-3** | 三板原理图审查 `0 findings` | 解析各板 `schematic_review/findings.final.json` 与 `drc.json` | `findings == []`、`coverage.partial == false`、`suppressed/omitted == 0`、`sch_drc_err == 0`、不早于 `.esch2` |
| **G2-4** | `Base_Main` 100% 顶面单面贴片 | **直读解析** `PCB1.epcb2` + `design.json` 全部位号 `layerId` 与封装 | 顶面（`L1`）承接全部 SMT 焊接器件；底面（`L2`）**SMT 焊接器件 == 0**（仅放行无 LCSC/IC 且封装为 `PAD_*`/`TP_STRIP_*` 的 `0.00 mm` 纯裸铜线盘/测试点，全清单列出） |
| **G2-5** | 三份 `.epro2` 导出归档有效且新鲜 | 检查 `hardware/exports/` 下匹配三板的最新 `.epro2` | 三份文件均存在、`> 10 KB`、合法 ZIP、不早于对应 `PCB1.epcb2` |
| **G2-6** | 全部 `P1.png` / `pcb.png` 存在且新鲜 | 检查三板 `screenshots/{P1,pcb}.png`（共 6 张） | 6 张均为合法 PNG（`> 5 KB`、`> 200×200`）且不早于对应源文件 |
| **G2-7** | 硬件自动化脚本真实性与可移植性 | 静态校验 `hardware/upload_to_online_account.sh` 与 `hardware/run_qa_exports.sh` | `upload_to_online_account.sh` 指向真实存在的 `Base_Main_v3.epro2`、`Base_OptSub_v3.epro2`、`ChargeDock_v2.epro2` 且无旧版 `v2`/`P25Q64SH`/`55度` 残留、含「水平双位磁吸充电座」；`run_qa_exports.sh` 指向真实存在的 `Dyad_V1_Base_Main.eprj3` 及全部 `.eprj3`；**两脚本 0 硬编码本机绝对路径** |
| **G2-8** | **`Screen v2`（4 层 0.80 mm L 型板）全量核验** | 直读 `hardware/screen/project/pcb/PCB1.epcb2`、`drc_v2_strict.json`、`sch_drc_v2.json`、`findings.final.json`、`Dyad_V1_Screen_v2.epro2` 与 6 张截图 | 原生严格 4L PCB DRC `0 error`、叠层 `0.800 mm`（`31.5 mil`）、`12/18 mil` 免费过孔、`0` 盘中孔、Bottom 仅 `ENC1/SW1/U1`、原生 SCH DRC `0 error`、原理图审查 `0 P0`、`-Y` 4 层天线净空 `Y > 267.72 mil`、`.epro2` 有效 ZIP 且 6 张图完整新鲜 |
| **G2-9** | **4 块冻结硬件板零改动字节级保护** | 逐字节计算 `Base_Main v3`、`Base_OptSub v3`、`ChargeDock v2`、`Screen v2` 的 `.eprj3` / `PCB1.epcb2` / `.epro2`（共 12 份核心文件）SHA256 | 12/12 份硬件核心工程与导出包 SHA256 与冻结 `main` 基线 100% 字节一致（Arch 1 v2.2 硬件 0 改动红线） |

---

### 门禁 3（固件 / FW）：板级静态核查与主机侧 CTest 全绿

| 检查项 ID | 核验内容 | 验证方式与真源 | 放行标准（PASS 条件） |
| :---: | :--- | :--- | :--- |
| **G3-1** | DTS / Pinmux / Kconfig 静态一致性校验 | 执行 `python3 firmware/base/tests/verify_board_and_config.py` | 退出码 `0`，含 `W25Q64JVXGIQ [ef 40 17]` 校验通过 |
| **G3-2** | 严格编译告警与 Sanitizer 防降级审计 | 源码检查 `firmware/base/tests/CMakeLists.txt` | 明确包含未注释的 `-Werror` 与 `-fsanitize=address,undefined` |
| **G3-3** | 主机侧独立隔离 CMake + CTest 全套执行 | 在独立目录 `qa/.tmp_ctest_build` 编译执行 `ctest --output-on-failure -V`（跑完自动清理） | 配置、编译、测试三步退出码均为 `0`；`100% tests passed, 0 tests failed`（`7/7` 套件，含 6 项 Arch 1 新增单测全部实跑 `[PASS]`）；0 ASan/UBSan 报错 |
| **G3-4** | **Arch 1 v2.2 固件安全不变量审计** | 直读 `dyad_config.h`、`dyad_base_evt1.dts`、`dyad_sensors.h`、`dyad_state.h`、`test_haptics_and_state.c` | `DYAD_HALL_DEBOUNCE_MS >= 250`（`300 ms`）、`DYAD_MOTOR_MAX_DUTY_PCT <= 75`、`DYAD_MOTOR_TMP_MASK_THRESH_MS=1000` / `HOLD_SEC=60`、`VBUS_DET (P0.07)` 严格高阻 `NOPULL`（0 上/下拉防汗液腐蚀）、`DYAD_LED_CHARGED_FULL` + `vbus_present` + `dyad_state_on_motor_run` 及 6 项新增 Arch 1 单测全部就位 |

---

### 门禁 4（采购 & 跨契约一致性 / PROC & Cross-Contract）

| 检查项 ID | 核验内容 | 交叉比对对象 | 放行标准（PASS 条件） |
| :---: | :--- | :--- | :--- |
| **G4-1** | 跨部门契约文档齐备 | `params.json`、`CPL-01..03,05`、`PROCUREMENT_*.md`、`procurement/PROCUREMENT_BOM_V2_FINAL.md`、`HW_EVT1_BOM_AND_BRINGUP.md`、`app/PROTOCOL_ALIGNMENT.md`、固件头文件/DTS | 全部关键契约文件存在且非空 |
| **G4-2** | 电池型号口径一致 | `params.json` ↔ `dyad_config.h` ↔ `CPL-01/02/03` ↔ `PROCUREMENT_*.md` ↔ `HW_EVT1_BOM_AND_BRINGUP.md` | 全部对齐真源电池型号（`501420` / 兼容 `401420`），0 未清理旧型号残留 |
| **G4-3** | 充电电流 & `TP4057 Rprog` 一致 | `dyad_config.h` ↔ `base-main/design.json` & `PCB1.epcb2` ↔ `CPL-02/03` ↔ `PROCUREMENT_*.md` ↔ `HW_EVT1_BOM` | `R2=10kΩ` / `100mA` 软硬文档一致，满足物理公式与 `≤ 1.0C` 安全倍率 |
| **G4-4** | 引脚映射、Flash JEDEC ID 与 3-Pin 充电触点 | `CPL-03` ↔ `base-main/design.json` ↔ DTS/pinctrl ↔ `HW_EVT1_BOM`；`params.json` (`contacts_a40` & `screen.contacts_3pin`) ↔ `CPL-02` | 17 路关键引脚、4 路 I2C 地址、`W25Q64JVXGIQ (0xEF4017)`、底面 A-4.0 与屏幕 3-Pin 均严格 `4.00 mm` `GND/5V_IN/GND` 间距且 `P0.07` 严格高阻 `NOPULL` |
| **G4-5** | 三板板框尺寸 & 底座厚度四源一致 | `params.json` ↔ 4 份 DXF ↔ 3 份 `PCB1.epcb2` Layer 11 ↔ `V2_2_1_REDTEAM_FIX.md` / `ARCH1_V22_MECHANICAL_RELEASE.md` / `CPL-01` & `HW_EVT1_BOM` | 三板实测尺寸偏差均 `≤ 0.25 mm` 且与文档完全一致；v2.2.1 底座 `42.40×26.00×8.70 mm`、合体 `18.30 mm` 与 4 份冻结 DXF SHA256 与 `V2_2_1_REDTEAM_FIX.md` 完全一致（同步记录 `ARCH1_V22`/`CPL-01`/`README` 待合入后同步增量尺寸） |
| **G4-6** | BLE GATT 协议三端一致 | `CPL-05` ↔ `dyad_proto.h` & `dyad_ble.c` ↔ `app/PROTOCOL_ALIGNMENT.md` | Base UUID `7A42xxxx`、`0x0001..0x0004`、24B 实时帧、16B 历史记录、标准服务与 MTU 247 三端一致 |
| **G4-7** | v2.0 冻结态全量细项一致性 | `ME_P0_DUMMY_TEST_PLAN.md`、`CPL-02`、`CPL-03`、`HW_EVT1_BOM_AND_BRINGUP.md`、三板 `design.json`、4 份采购文档、`app/PROTOCOL_ALIGNMENT.md`、`pm/ECR-001_v2_slim_side_by_side.md` | 0 过期 SOP/未冻结声明、0 机械五金错标、0 阻容封装错标、0 芯片 ID 错标、0 双份 BOM 漂移；4 份采购文档 `¥111.56`/`¥114.41` 无 `¥112.41` 且无容量倒置；`app/PROTOCOL_ALIGNMENT.md` 对齐 `CPL-05 v1.1-Synced` 与 `201022`；`pm/ECR-001` 回写终版实测值（`30°/6.90/49.30/49.80/52.80/5.07`） |
| **G4-8** | **`README.md` 版本一致性、参赛标签与零断链** | `README.md` 全文与工作区磁盘真实路径 | 包含 `#嘉立创EDA AI生态热身赛`；0 旧版 v1.2/v2 残留（`80/80`、`31×20`、`14×12`、`P25Q64SH`、`drc_v2_final_verified`、`SplitBand_V1_Base_Main.eprj3`、非 ChargeDock 的 `_v2.epro2`）；**全部相对链接与图片 100% 真实存在** |
| **G4-9** | **`Screen v2` 硬件↔结构精确坐标对账（门禁 C）** | `hardware/screen/design.json` + `PCB1.epcb2` ↔ `mechanical/params.json` + `screen_pcb_outline.dxf` | L 型外轮廓 `45.30×35.80 mm`、3× M1.4 安装孔 `(+21.0,+16.5)/(-5.2,+16.5)/(-13.2,+11.8)`、`TMAG5273A1 (-10.50,+8.50)`、`LTR-329ALS-01 (-21.40,0.00)` 落于前框下集光漏斗 `X∈[-22.95,-20.45]`、`J7 SPK±` 落于过线槽 `X∈[17.75,19.25]`、`J1/J2`、`-Y` BLE 净空 100% 对齐；显式记录 `EC06` 平贴 vs 沉板缺口（`ΔZ=0.35 mm`）待 `C6` 实物卡尺统一项 |
| **G4-10** | **Arch 1 v2.2 结构↔固件↔App 三分支跨部门协议一致** | `mechanical/params.json` ↔ `firmware/base/` ↔ `app/README.md` + `app/PROTOCOL_ALIGNMENT.md` | 底面 A-4.0 直充 + `PWR_CHG_FULL` +「合体落左槽仅充底座，屏幕单拆置右槽充」、2× 霍尔触发磁 ↔ `DYAD_HALL_DEBOUNCE_MS >= 250`、`0827 (+9.75,-4.80)` ↔ TMP117 60s 热掩蔽、`ME-HC-1` 45° 桌面座免防丢（`desk_stand_mode`/`anti_loss_suppressed`）、`M-07`/`M-08` Mock、无屏 WHOOP、`2.81 mm` 浅肩轨、`EC06`≠`SW1` 双键与 `Q-13` 100% 对齐 |

---

### 门禁 5（仓库卫生与隐私安全 / Hygiene & Privacy）

| 检查项 ID | 核验内容 | 扫描范围与检测项 | 放行标准（PASS 条件） |
| :---: | :--- | :--- | :--- |
| **G5-1** | 隐私/密钥与硬编码本机路径零泄漏 | 全量待发布文件 + `.eprj3`/`.epcb2`/`.esch2` 账号元数据 + **全仓全部 `.md` 文档（含 `mechanical/*.md`、`hardware/**/*.md`）及 `docs/`、`firmware/`、`app/`、`procurement/`、`pm/`、`review/`、`mechanical/scripts/*.py`、`hardware/*.sh`、`scripts/*.sh`、`qa/qa_report_latest.json`** | 0 手机号/身份证/真实姓名/个人邮箱/Token/私钥/个人 EDA 元数据；**0 硬编码本机绝对路径与本地文件 URI（`/data/<user>`、`/home/<user>`、`/Users/<user>`、`file:<double-slash>`）**；导出 QA 报告与 JSON 100% 脱敏为相对路径或 `workspace/`、`mirror:<repo>/` 占位符 |
| **G5-2** | 仓库卫生与 `video/` 本地隔离 | 工作区待发布目录、`video/.git` 远程配置、非 `video/` 嵌套 `.git`、发布镜像仓（如 `../dyad`）Git 跟踪树与 `.gitignore` | `video/.git` 存在且 `0 remote`、未进入公开镜像仓；非 `video/` 目录 `0` 嵌套 `.git`；工作区 `hardware/` 与 `qa/` 0 `.tmp`/缓存垃圾；镜像仓 `0` 禁止跟踪垃圾且 `.gitignore` 覆盖 `.venv/`、`__pycache__/`、`tests/build/`、`hardware/tmp/`、`.tmp/`、`video/` |

---

## 三、正式验收必检视觉清单（共 12 张核心图，须逐张 `read_file` 高分辨率目检）

1. **硬件原理图与 PCB 截图（6 张）**：
   - `hardware/base-main/screenshots/P1.png` & `pcb.png`
   - `hardware/base-optsub/screenshots/P1.png` & `pcb.png`
   - `hardware/charge-dock/screenshots/P1.png` & `pcb.png`
2. **结构工程剖面与 1:1 CAD 蓝图（3 张）**：
   - **`mechanical/previews/mechanical_cross_sections.png`**（**必检**：确认 Z 轴并排三区剖面、9.40 mm 堆叠与平面标注零旧版残留）
   - `mechanical/previews/dyad_exploded_blueprint.png`
   - `mechanical/previews/dyad_mechanism_dock_blueprint.png`
3. **v2.0 工业影棚渲染图（3 张）**：
   - `mechanical/previews/dyad_render_hero_split.jpg`
   - `mechanical/previews/dyad_render_exploded_studio.jpg`
   - `mechanical/previews/dyad_render_desk_dock.jpg`
