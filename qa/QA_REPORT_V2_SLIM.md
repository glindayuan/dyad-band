# Dyad 跨部门独立 QA 验收报告

- **最终判定 (`QA_VERDICT`)**：**`PASS`**
- **生成时间 (UTC)**：`2026-12-31T09:25:06Z`
- **被测工作区**：`workspace/`
- **执行门禁**：`[1, 2, 3, 4, 5]`（`no_exec=False`，底座厚度红线 `<= 9.5 mm`）
- **汇总统计**：`PASS=44` · `FAIL=0` · `WARN=0` · `SKIP=0`

---

## 门禁 1（结构 / ME） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G1-1` | 复跑 verify_mechanical.py | **PASS** | exit=0, 耗时 120.2s, verification_report.json 已新鲜更新 (2026-12-31 09:27:06Z) |
| `G1-1B` | verification_report.json 汇总与版本一致 | **PASS** | passed=True, total_checks=243(req>=243), failures=0, report_ver='CPL-01-v2.2.1-Arch1-WHOOP-RedTeamFix' vs params_ver='CPL-01-v2.2.1-Arch1-WHOOP-RedTeamFix' |
| `G1-2` | 100% STL 水密单壳体流形（comp=1）与全覆盖 | **PASS** | 已验证 15/15 个 STL (watertight=True, comp=1: 15/15, 直读核验=15/15, ChargeDock_v22=56.65cm3<70cm3(ext=[94.0, 52.8, 16.0])), 异常=[], 未覆盖=[] |
| `G1-3` | 全组合 OpenCASCADE 3D 布尔零干涉 | **PASS** | 共检 167 对装配组合(req>=167), max_clash=0.0000 mm^3, 干涉项=[] |
| `G1-4` | 底座总厚度 <= 9.5 mm 轻薄红线（Arch 1 v2.2.1 锁死 8.70 mm） | **PASS** | params.base.body_h_z=8.70 mm (红线 <= 9.50 mm), P0_base_dummy.stl Z=8.7 mm, Arch1 v2.2.1(H_base=8.70, docked=18.30mm, H_drop=2.93mm, E73_roof=0.82mm>=0.80) |
| `G1-5` | 电池/马达/磁铁/光学窗尺寸与 params.json 自洽 | **PASS** | 电池(code=401420 -> nominal (20x14x4.0mm) vs params (14.00x22.50x4.00mm)); 电池(code=501420 -> nominal (20x14x5.0mm) vs params (14.00x22.50x5.00mm)); 马达(D8.0x2.7mm); 磁铁(底座顶4x5x3x1.0棋盘+底2xM1/M2 / Screen v2.2 4x5x3x1.5+2x霍尔 / ChargeDock v2.2 2xL+4xR 5x3x3.0); Arch1 v2.2.1(A-4.0底充/M1-M2 4.01N/E73顶壁0.82mm/H_drop 2.93mm/4x波珠BLE+6.4mm/ME-HC-1..4全闭环); 光学窗(lens D7.2/ap D6.2, TMP117@[0.0, -5.2]); 一体挡墙(OD7.50/内腔4.80x3.20/芯片隙0.40/最薄壁0.98/Z0.40-1.86/PCB隙0.15mm) |
| `G1-6` | PCB DXF 外框包围盒与关键预览图完整性 | **PASS** | base_main_pcb_outline.dxf=25.0x21.0mm(期望25.0x21.0); base_optical_subboard_outline.dxf=10.2x14.0mm(期望10.2x14.0); screen_pcb_outline.dxf=45.3x35.8mm(期望45.3x35.8); charge_dock_pcb_outline.dxf=80.0x26.0mm(期望80.0x26.0); previews_png=13(含 cross_sections/3d_views/2x blueprints/base_baffle_review/arch1_v22_hero+cross+3d_html/v221_redteam_cutaways) |
| `G1-7-Arch1V22` | Arch 1 v2.2.1 15 件冻结导出/一体挡墙/ME-HC-1..4/4 PCB DXF 零改动校验 | **PASS** | 4/4冻结PCB_DXF字节级SHA256零改动; 34/34件v2.2.1导出(4DXF+15STL+15STEP)字节级SHA256锁死; 底壳一体挡墙直读(wt=True,comp=1,vol=2183.41mm³,ext=[41.5, 26.0, 3.95]); ChargeDock_v22=56.65cm³<70cm³; 11项退役旧件0残留且活跃引用0命中; key_metrics=24/24全绿; 核心探针=41/41实跑PASS |
| `G1-8-V221-RedTeam` | v2.2.1 红队专项物理门禁（弹簧针半行程/0错位假锁穷举/磁铁防掉顶架/表带包络/4DXF冻结） | **PASS** | G1_pogo(Base=0.50mm,Screen=0.49mm∈[0.40,0.70]); G2_plunger(slide=0.230,preload=+0.075,0°/180°=4/4,max_off=2/4,false=0); G3_mag_retainer(max_drop=0.08mm<=0.10,above_PCB=7.35mm); G4_strap+P0-2_blind_lug+P0-5_MJF(+0.30mm/D>=1.50); EVT_charging_dock_bottom_cover.stl(wt=True,cc=1,5.99cm³); EVT_charging_dock_magnet_retainer.stl(wt=True,cc=1,0.95cm³); 4/4_DXF_SHA256=IDENTICAL |

## 门禁 2（硬件 / HW & EDA） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G2-1-Base_Main` | Base_Main 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-31 09:17:44Z), .esch2=1 |
| `G2-2-Base_Main` | Base_Main 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v3_final_verified.json (2026-12-31 09:17:44Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-Base_Main` | Base_Main 原理图审查 0 Findings | **PASS** | findings=0, comps=46, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=0, mtime=2026-12-31 09:17:45Z |
| `G2-4-Base_Main` | Base_Main 100% 顶面单面贴片（底面 0 焊接器件） | **PASS** | 直读 PCB1.epcb2 + design.json: 总位号=46, Top(L1)=42, Bottom 0.00mm裸铜线盘/测试点=4 ['J1(GND-5V-GND,fp=PAD_3P_1.5MM,L2)', 'J4(0827_HAPTIC,fp=PAD_2P_MOT,L2)', 'J5(SWD_CLAMP_1.27mm,fp=TP_STRIP_6P_127,L2)', 'J6(USB_DBG_TP,fp=TP_STRIP_2P_127,L2)'], Bottom SMT焊接器件=0 [] |
| `G2-5-Base_Main` | Base_Main .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_Base_Main_v3.epro2, size=185479 B, valid_zip=True, mtime=2026-12-31 09:17:45Z |
| `G2-6-Base_Main` | Base_Main P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(4096x2891, 2689949 B); pcb.png=(737x608, 211217 B) |
| `G2-1-Base_OptSub` | Base_OptSub 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-31 09:17:45Z), .esch2=1 |
| `G2-2-Base_OptSub` | Base_OptSub 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v3_final_verified.json (2026-12-31 09:17:45Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-Base_OptSub` | Base_OptSub 原理图审查 0 Findings | **PASS** | findings=0, comps=8, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=0, mtime=2026-12-31 09:17:45Z |
| `G2-5-Base_OptSub` | Base_OptSub .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_Base_OptSub_v3.epro2, size=51897 B, valid_zip=True, mtime=2026-12-31 09:17:45Z |
| `G2-6-Base_OptSub` | Base_OptSub P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(3400x2387, 1072904 B); pcb.png=(737x402, 51854 B) |
| `G2-1-ChargeDock` | ChargeDock 工程源文件完整性 | **PASS** | .eprj3=1, .epcb2=PCB1.epcb2(2026-12-31 09:17:44Z), .esch2=1 |
| `G2-2-ChargeDock` | ChargeDock 最新原生严格 PCB DRC = 0 | **PASS** | file=drc_v2_strict.json (2026-12-31 09:17:44Z), passed=True, errors=0, bools={'drcPassedStrict': True}, counts={'drcTotalErrors': 0, 'drcErrorGroups': 0} |
| `G2-3-ChargeDock` | ChargeDock 原理图审查 0 Findings | **PASS** | findings=0, comps=12, partial=False, suppressed=0, omitted=0, sch_drc_err=0, sch_drc_warn=1, mtime=2026-12-31 09:17:44Z |
| `G2-5-ChargeDock` | ChargeDock .epro2 导出包存在且有效 | **PASS** | file=Dyad_V1_ChargeDock_v2.epro2, size=58018 B, valid_zip=True, mtime=2026-12-31 09:17:45Z |
| `G2-6-ChargeDock` | ChargeDock P1.png / pcb.png 截图存在且新鲜 | **PASS** | P1.png=(3400x2387, 1018375 B); pcb.png=(737x402, 35769 B) |
| `G2-7-Scripts` | 硬件脚本核验（upload_to_online_account.sh / run_qa_exports.sh） | **PASS** | upload_to_online_account.sh 指向 v3/v2 .epro2，run_qa_exports.sh 指向真实 .eprj3 且无硬编码本机路径 |
| `G2-8-Screen_v2` | Screen v2（4 层 0.80mm L 型板）原生严格 0-DRC、过孔/VIP、-Y 天线净空与导出包核验 | **PASS** | 4L_DRC=0err, stackup=31.501mil(0.800mm), vias=185(12/18mil,VIP=0), Top=70/Bot=['ENC1', 'SW1', 'U1']; SCH_DRC=0err; sch_review(P0=0, total_tool_notes=8); -Y净空4L清零(tracks={2: 275.4, 1: 286.0, 16: 288.15, 15: 1299.0}, pours={15: 272.0, 1: 272.0, 2: 272.0}, viaY=276.95 > 267.72mil); epro2=394225B; shots=6/6 |
| `G2-9-FrozenHardware` | 4 块冻结硬件板工程/PCB/导出包字节级 SHA256 零改动保护 | **PASS** | 12/12 份冻结硬件核心文件（Base_Main v3 / Base_OptSub v3 / ChargeDock v2 / Screen v2 的 .eprj3+.epcb2+.epro2）SHA256 100% 字节一致 |

## 门禁 3（固件 / FW） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G3-2` | CMakeLists.txt -Werror 与 ASan/UBSan 门禁审计 | **PASS** | -Werror=True, ASan+UBSan=True |
| `G3-4-Arch1V22` | Arch 1 v2.2 固件安全不变量（P0.07 NOPULL / 霍尔消抖>=250ms / 满电LED / 6项新单测） | **PASS** | HALL_DEBOUNCE=300ms(>=250), MOTOR_CLAMP=75%, TMP117_MASK=1000ms/60s; VBUS_DET(P0.07)=NOPULL防腐蚀; DYAD_LED_CHARGED_FULL+vbus_present+motor_heat_mask就绪; Arch1新增单测=6/6已注册 |
| `G3-1` | 执行 verify_board_and_config.py | **PASS** | exit=0, [PASS] 项数=6 |
| `G3-3` | 隔离编译并执行主机侧 CTest 全套单元测试 | **PASS** | 7/7 套件 PASS (100%, 0 failed, 0 ASan/UBSan error; 全部 6 项 Arch1 新增单测实跑 PASS) |

## 门禁 4（采购 & 跨契约一致性 / PROC & Contract） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G4-1` | 跨部门核心契约文档齐备性 | **PASS** | PROCUREMENT文档=['PROCUREMENT_BOM_BASE_EVT1.md', 'PROCUREMENT_V2_SLIM_AUDIT.md', 'procurement/PROCUREMENT_BOM_V2_FINAL.md'], 缺失=[] |
| `G4-2` | 电池型号跨部门口径一致（含旧型号残留扫描） | **PASS** | 真源(params.json)=401420, 兼容型号=['401420', '501420'] \| 全部文档与固件100%对齐 |
| `G4-3` | TP4057 充电电流与 Rprog 软硬文档一致性 | **PASS** | fw(Rprog=10000Ω, I=100mA, Cap=115mAh), design.json(R2=10k), PCB1.epcb2(R2=10k) |
| `G4-4` | 引脚映射（CPL-03 / DTS / E73 design.json）与 3-Pin 充电触点一致 | **PASS** | 核验 17 路关键 GPIO/总线引脚 + 4 路 I2C 地址 + 3-Pin 对称触点(contacts_a40, 4.00mm) + P0.07 NOPULL \| 100% 一致 |
| `G4-5` | 三板板框尺寸 & 底座厚度四源对齐（params / DXF / epcb2 / Docs） | **PASS** | Base_v2.2.1=42.40x26.00x8.70mm(CPL-01已同步8.70mm, V2_2_1_REDTEAM_FIX.md已对齐18.30mm+4DXF_SHA256(ARCH1_V22/CPL-01/README待合入后同步18.30mm/2.93mm/15STL)); Base_Main:params=25.0x21.0,dxf=(25.0, 21.0),epcb2=(25.0, 21.0); Base_OptSub:params=10.2x14.0,dxf=(10.2, 14.0),epcb2=(10.2, 14.0); ChargeDock:params=80.0x26.0,dxf=(80.0, 26.0),epcb2=(80.01, 26.01) |
| `G4-6` | BLE GATT 协议三端对齐（CPL-05 / 固件 / app/PROTOCOL_ALIGNMENT.md） | **PASS** | 核验 Base UUID 7A42xxxx、0x0001..0x0004、24B 实时帧、16B 历史记录、0x180D/180F/180A、MTU 247 \| 三端完全一致 |
| `G4-7` | v2.0 冻结态全量细项一致性（SOP / 封装 / 器件ID / 冻结状态） | **PASS** | 0 项过期或跨文档矛盾 |
| `G4-8` | README.md 版本一致性、参赛标签与全量相对链接/图片校验 | **PASS** | 含 #嘉立创EDA AI生态热身赛、0 旧版残留、全部 43 条相对链接与图片真实存在 |
| `G4-9-ScreenV2-Coords` | Screen v2 硬件↔结构跨部门精确坐标对账（门禁 C） | **PASS** | L型外轮廓45.30x35.80mm对齐; 3xM1.4=[(-13.2, 11.8), (-5.2, 16.5), (21.0, 16.5)](0.000mm误差); U3=(-10.5, 8.5); U5=(-21.4, -0.0)⊂漏斗X[-22.95, -20.45](导光柱(-22.2, 0.0)); J7=(17.84, 16.4)∈过线槽X[17.75,19.25]; -Y净空minCu=272.0mil>267.72mil; 已知待C6实物卡尺统一项(非合入阻塞): EC06 硬件Bottom L4平贴(无沉板口,has_cutout=False,轴心Z'≈3.45mm) vs 结构DXF预留ec06_cutout(has_cutout=True,轴心Z'=3.80mm,差0.35mm) |
| `G4-10-Arch1V22-CrossDept` | Arch 1 v2.2（ECR-002）结构↔固件↔App 三分支跨部门协议与行为一致 | **PASS** | ME(2x霍尔磁)↔FW(HALL_DEBOUNCE=300ms); ME(0827@+9.75,-4.80)↔FW(1000ms/60s热掩蔽); App(A-4.0/PWR_CHG_FULL/M-07/M-08); ME-HC-1/45°桌面座免防丢/WHOOP无屏/EC06≠SW1/Q-13全对齐 |

## 门禁 5（仓库卫生与隐私安全 / Hygiene & Privacy） — `PASS`

| 检查项 | 标题 | 结果 | 客观证据 |
| :---: | :--- | :-: | :--- |
| `G5-1` | 待发布路径个人隐私/Token/账号元数据与硬编码本机路径零泄漏 | **PASS** | 共扫描 305 个待发布文件, 敏感隐私/密钥命中=0, 工作区硬编码本机路径命中=0 |
| `G5-2` | 仓库卫生与 video/ 本地隔离（无禁用垃圾误入同步） | **PASS** | 非 video/ 研发子目录 0 嵌套 .git |

---

## 视觉抽查必检清单（正式 QA 放行前必填，共 12 张核心图）

- [ ] `hardware/base-main/screenshots/P1.png` & `pcb.png`（确认无飞线、单面布局、+X 天线四层净空）
- [ ] `hardware/base-optsub/screenshots/P1.png` & `pcb.png`（确认 EM7028/TMP117 横置隔热槽清晰、FPC 走线完整）
- [ ] `hardware/charge-dock/screenshots/P1.png` & `pcb.png`（确认双工位对称 3-Pin、Type-C 6P + PPTC 保护清晰）
- [ ] `mechanical/previews/mechanical_cross_sections.png`（确认 Z 轴并排三区剖面、9.40 mm 堆叠与平面标注零旧版残留）
- [ ] `mechanical/previews/dyad_exploded_blueprint.png` & `dyad_mechanism_dock_blueprint.png`（确认 1:1 消隐 CAD 蓝图与 params.json 对齐）
- [ ] `mechanical/previews/dyad_render_{hero_split,exploded_studio,desk_dock}.jpg`（确认 3 张 v2.0 影棚渲染图严格锚定 CAD 无幻觉）
