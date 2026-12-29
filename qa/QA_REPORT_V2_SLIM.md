# Dyad 跨部门独立 QA 验收报告

- **最终判定 (`QA_VERDICT`)**：**`PASS`**
- **生成时间 (UTC)**：`2026-12-29T10:25:30Z`
- **被测工作区**：`workspace/`
- **执行门禁**：`[1, 2, 3, 4, 5]`（`no_exec=False`，底座厚度红线 `<= 9.5 mm`）
- **汇总统计**：`PASS=37` · `FAIL=0` · `WARN=0` · `SKIP=0`

---

## 门禁 1（结构 / ME） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G1-1` | 复跑 verify_mechanical.py | **PASS** | exit=0, 耗时 28.8s, verification_report.json 已新鲜更新 (2026-12-29 10:25:58Z) |
| `G1-1B` | verification_report.json 汇总与版本一致 | **PASS** | passed=True, total_checks=103, failures=0, report_ver='CPL-01-v2.0-Frozen' vs params_ver='CPL-01-v2.0-Frozen' |
| `G1-2` | 100% STL 水密流形与全覆盖 | **PASS** | 已验证 10/10 个 STL, 异常=[], 未覆盖=[] |
| `G1-3` | 全组合 OpenCASCADE 3D 布尔零干涉 | **PASS** | 共检 61 对装配组合, max_clash=0.0000 mm^3, 干涉项=[] |
| `G1-4` | 底座总厚度 <= 9.5 mm 轻薄红线 | **PASS** | params.base.body_h_z=9.40 mm (红线 <= 9.50 mm), P0_base_dummy.stl Z=9.4 mm |
| `G1-5` | 电池/马达/磁铁/光学窗尺寸与 params.json 自洽 | **PASS** | 电池(code=501420 -> nominal (20x14x5.0mm) vs params (14.00x22.50x5.00mm)); 电池(code=401420 -> nominal (20x14x4.0mm) vs params (14.00x22.50x4.00mm)); 马达(D8.0x2.7mm); 磁铁(4x5.0x3.0x1.0mm); 光学窗(lens D7.2/ap D6.2, TMP117@[0.0, -5.2]) |
| `G1-6` | PCB DXF 外框包围盒与关键预览图完整性 | **PASS** | base_main_pcb_outline.dxf=25.0x21.0mm(期望25.0x21.0); base_optical_subboard_outline.dxf=10.2x14.0mm(期望10.2x14.0); screen_pcb_outline.dxf=39.0x23.0mm(期望39.0x23.0); charge_dock_pcb_outline.dxf=80.0x26.0mm(期望80.0x26.0); previews_png=5(含 cross_sections/3d_views/2x blueprints) |

## 门禁 2（硬件 / HW & EDA） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G2-1-Base_Main` | Base_Main 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-29 09:16:41Z), .esch2=1 |
| `G2-2-Base_Main` | Base_Main 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v3_final_verified.json (2026-12-29 09:21:45Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-Base_Main` | Base_Main 原理图审查 0 Findings | **PASS** | findings=0, comps=46, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=0, mtime=2026-12-29 09:17:48Z |
| `G2-4-Base_Main` | Base_Main 100% 顶面单面贴片（底面 0 焊接器件） | **PASS** | 直读 PCB1.epcb2 + design.json: 总位号=46, Top(L1)=42, Bottom 0.00mm裸铜线盘/测试点=4 ['J1(GND-5V-GND,fp=PAD_3P_1.5MM,L2)', 'J4(0827_HAPTIC,fp=PAD_2P_MOT,L2)', 'J5(SWD_CLAMP_1.27mm,fp=TP_STRIP_6P_127,L2)', 'J6(USB_DBG_TP,fp=TP_STRIP_2P_127,L2)'], Bottom SMT焊接器件=0 [] |
| `G2-5-Base_Main` | Base_Main .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_Base_Main_v3.epro2, size=176831 B, valid_zip=True, mtime=2026-12-29 09:16:44Z |
| `G2-6-Base_Main` | Base_Main P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(2001x1191, 295373 B); pcb.png=(737x608, 211217 B) |
| `G2-1-Base_OptSub` | Base_OptSub 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-29 08:38:41Z), .esch2=1 |
| `G2-2-Base_OptSub` | Base_OptSub 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v3_final_verified.json (2026-12-29 08:38:46Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-Base_OptSub` | Base_OptSub 原理图审查 0 Findings | **PASS** | findings=0, comps=8, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=0, mtime=2026-12-29 08:41:33Z |
| `G2-5-Base_OptSub` | Base_OptSub .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_Base_OptSub_v3.epro2, size=48872 B, valid_zip=True, mtime=2026-12-29 08:38:46Z |
| `G2-6-Base_OptSub` | Base_OptSub P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(1191x846, 95058 B); pcb.png=(737x608, 79792 B) |
| `G2-1-ChargeDock` | ChargeDock 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-29 08:34:03Z), .esch2=1 |
| `G2-2-ChargeDock` | ChargeDock 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v2_strict.json (2026-12-29 08:34:06Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-ChargeDock` | ChargeDock 原理图审查 0 Findings | **PASS** | findings=0, comps=12, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=1, mtime=2026-12-28 10:16:11Z |
| `G2-5-ChargeDock` | ChargeDock .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_ChargeDock_v2.epro2, size=55363 B, valid_zip=True, mtime=2026-12-29 08:34:06Z |
| `G2-6-ChargeDock` | ChargeDock P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(1191x846, 89053 B); pcb.png=(737x608, 41266 B) |
| `G2-7-Scripts` | 硬件脚本核验（upload_to_online_account.sh / run_qa_exports.sh） | **PASS** | upload_to_online_account.sh 指向 v3/v2 .epro2，run_qa_exports.sh 指向真实 .eprj3 且无硬编码本机路径 |

## 门禁 3（固件 / FW） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G3-2` | CMakeLists.txt -Werror 与 ASan/UBSan 门禁审计 | **PASS** | -Werror=True, ASan+UBSan=True |
| `G3-1` | 执行 verify_board_and_config.py | **PASS** | exit=0, [PASS] 项数=5 |
| `G3-3` | 隔离编译并执行主机侧 CTest 全套单元测试 | **PASS** | 7/7 PASS (100%, 0 failed, 0 ASan/UBSan error) |

## 门禁 4（采购 & 跨契约一致性 / PROC & Contract） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G4-1` | 跨部门核心契约文档齐备性 | **PASS** | PROCUREMENT文档=['PROCUREMENT_BOM_BASE_EVT1.md', 'PROCUREMENT_V2_SLIM_AUDIT.md', 'procurement/PROCUREMENT_BOM_V2_FINAL.md'], 缺失=[] |
| `G4-2` | 电池型号跨部门口径一致（含旧型号残留扫描） | **PASS** | 真源(params.json)=501420, 兼容型号=['401420', '501420'] \| 全部文档与固件100%对齐 |
| `G4-3` | TP4057 充电电流与 Rprog 软硬文档一致性 | **PASS** | fw(Rprog=10000Ω, I=100mA, Cap=115mAh), design.json(R2=10k), PCB1.epcb2(R2=10k) |
| `G4-4` | 引脚映射（CPL-03 / DTS / E73 design.json）与 3-Pin 充电触点一致 | **PASS** | 核验 17 路关键 GPIO/总线引脚 + 4 路 I2C 地址 + 3-Pin 对称触点 \| 100% 一致 |
| `G4-5` | 三板板框尺寸 & 底座厚度四源对齐（params / DXF / epcb2 / Docs） | **PASS** | Base_Main:params=25.0x21.0,dxf=(25.0, 21.0),epcb2=(25.0, 21.0); Base_OptSub:params=10.2x14.0,dxf=(10.2, 14.0),epcb2=(10.2, 14.0); ChargeDock:params=80.0x26.0,dxf=(80.0, 26.0),epcb2=(80.01, 26.01) |
| `G4-6` | BLE GATT 协议三端对齐（CPL-05 / 固件 / app/PROTOCOL_ALIGNMENT.md） | **PASS** | 核验 Base UUID 7A42xxxx、0x0001..0x0004、24B 实时帧、16B 历史记录、0x180D/180F/180A、MTU 247 \| 三端完全一致 |
| `G4-7` | v2.0 冻结态全量细项一致性（SOP / 封装 / 器件ID / 冻结状态） | **PASS** | 0 项过期或跨文档矛盾 |
| `G4-8` | README.md 版本一致性、参赛标签与全量相对链接/图片校验 | **PASS** | 含 #嘉立创EDA AI生态热身赛、0 旧版残留、全部 30 条相对链接与图片真实存在 |

## 门禁 5（仓库卫生与隐私安全 / Hygiene & Privacy） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G5-1` | 待发布路径个人隐私/Token/账号元数据与硬编码本机路径零泄漏 | **PASS** | 共扫描 411 个待发布文件, 敏感隐私/密钥命中=0, 工作区硬编码本机路径命中=0 \| 镜像仓待同步旧文件(3个,工作区均已清零): ['[dyad]/AGENTS.md(1处,工作区已清零待Step6覆盖)', '[dyad]/hardware/run_qa_exports.sh(3处,工作区已清零待Step6覆盖)', '[dyad]/firmware/base/STAGE1_BRINGUP_GUIDE.md(2处,工作区已清零待Step6覆盖)'] |
| `G5-2` | 仓库卫生与 video/ 本地隔离（无禁用垃圾误入同步） | **PASS** | video/ 独立本地 Git 仓就绪（0 remote，纯本地留痕） \| 非 video/ 研发子目录 0 嵌套 .git \| 工作区本地构建/环境目录(.gitignore 已忽略): ['firmware/base/tests/build', 'hardware/tmp', 'mechanical/.venv'] \| 镜像仓(dyad) 240 个跟踪文件 0 垃圾 \| 镜像仓 .gitignore 规则完备(.venv/__pycache__/tests/build/hardware/tmp/.tmp/video) |

---

## 视觉抽查复核记录（Round 4 逐张目检确认，13/13 PASS）

- [x] `hardware/base-main/screenshots/P1.png` & `pcb.png`（4 分区连通完整、`U6=W25Q64JVXGIQ` EP 接地、0 飞线、`25.0×21.0 mm` 四层单面贴片、`+X` 陶瓷天线四层 100% 净空、4× M1.4 边缘弧槽清晰）
- [x] `hardware/base-optsub/screenshots/P1.png` & `pcb.png`（`10.2×14.0×0.8 mm` 旋转 90°、`EM7028` / `TMP117` 横置 `6.40×0.90 mm` 隔热槽清晰、皮温岛无铺铜隔离、FPC 走线完整、0 飞线）
- [x] `hardware/charge-dock/screenshots/P1.png` & `pcb.png`（`80.0×26.0 mm` 双工位对称 3-Pin、Type-C 6P + `500mA PPTC` + `SMF5.0A` 保护清晰、0 飞线）
- [x] `mechanical/previews/mechanical_cross_sections.png` & `mechanical_3d_views.png`（Round 4 复跑新鲜重出：`9.40 mm` 底座 + `6.15 mm` 方案 C 屏合体 `15.70 mm`、并排三区剖面、子图 D 标题完整无截断、零旧版残留）
- [x] `mechanical/previews/dyad_exploded_blueprint.png` & `dyad_mechanism_dock_blueprint.png`（1:1 OpenCASCADE HLR 消隐蓝图 14 层与 `params.json`、双位 `92.0×52.8×16.0 mm` 强磁充电座完全对齐）
- [x] `mechanical/previews/dyad_render_{hero_split,exploded_studio,desk_dock}.jpg`（3 张 v2.0 影棚渲染图严格锚定 CAD 无幻觉）

---

## 盲审 `REV-20261229-002`（`R-01 ~ R-04`）Round 4 闭环核验总表

| 盲审编号 | 责任方 | Round 4 独立自动化 + 人工复核结论 | 判定 |
| :---: | :---: | :--- | :---: |
| **`R-01`** | `proc-bot` | `G4-7` **PASS**：4 份采购文档（`docs/` & `procurement/`）单套电子 BOM 下界统一为 `¥111.56`（典型 `¥114.41`，0 处 `¥112.41`），两份 `PROCUREMENT_V2_SLIM_AUDIT.md` 均已清零 `401420(115mAh)`/`501420(140mAh)` 容量倒置标注 | **PASS** |
| **`R-02`** | `app-bot` | `G4-6` & `G4-7` **PASS**：`app/PROTOCOL_ALIGNMENT.md` 已同步至 `CPL-05 v1.1-Synced`（含 `0x0005`/`0xF0`/`24B` 闭合记录），屏幕电池对齐冻结 `201022`（0 处 `v1.0-Draft` 或 `60–90 mAh` 残留） | **PASS** |
| **`R-03`** | PM & `qa-bot` | `G4-7` & `G5-1` **PASS**：`pm/DYAD_PM_BOT_SOUL.md` 与 `review/REV-20261229-001_REJECT.md` 均 0 本机路径残留；`pm/ECR-001_v2_slim_side_by_side.md` 已回写终版冻结实测值（`30°/6.90/49.30/49.80/52.80/5.07`）；`qa/run_full_qa.py` 已纳入 `pm/`、`review/`、`qa/` 报告硬拦截且导出报告/JSON 全脱敏（0 本机路径） | **PASS** |
| **`R-04`** | `hw-bot` | `G2-7-Scripts` **PASS**：`hardware/upload_to_online_account.sh` 已更新为「水平双位磁吸充电座」（0 处 `55度`/`55°` 旧版残留） | **PASS** |

---

**`qa-bot` Round 4 最终裁决**：**`QA_VERDICT: PASS`**（**`PASS=37 · FAIL=0 · WARN=0 · SKIP=0`** + **13/13 核心工程图与渲染图视觉抽查全绿** + 公开报告与 JSON **0 本机路径残留**），可立即冷启动全新无上下文只读 **`review-bot #REV-003`** 终审放行！
