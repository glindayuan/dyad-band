# Dyad 项目九角色组织架构、专属目录、Linear 闭环链路与强制无状态审核规范（AGENTS.md）

本项目实行**九角色专属目录隔离 + Linear 工单全链路闭环 + 独立测试 + 无状态冷启动审核强制放行 + 单主仓按部门分笔逐步推送**。
所有新旧子 Agent、Orca Bot 与项目负责人在启动任务前必须阅读并严格遵守本规范。

---

## 一、九角色专属目录与权限边界

| 角色 | 标识 | 专属文件夹 | 实例策略 | 核心职责与硬门禁 |
| :--- | :---: | :---: | :---: | :--- |
| **1. 项目负责人（PM）** | 协调者（主 Agent / `Dyad-PM`） | `pm/` *(及统筹 `docs/`)* | 常驻统筹 | Linear 建单/流转/关单、跨部门排期与退回返修、归档 `review/` 审批单、**仅审核 `APPROVE` 后关单放行与分批推送** |
| **2. 结构（ME / ID）** | `mech-bot` | `mechanical/` | 部门专属持久化 | 外形 ID、`params.json`、CadQuery STL/STEP/DXF、零干涉、1:1 CAD 蓝图与 3D 交互页 |
| **3. 硬件（HW / EDA）** | `hw-bot` | `hardware/` | 部门专属持久化 | 原理图/PCB、`lceda-pro` CLI 布线、100% 顶面单面贴片、原生严格 0-DRC、原理图审查 0 Findings、`.epro2` |
| **4. 嵌入式软件（FW）** | `fw-bot` | `firmware/` | 部门专属持久化 | 底座 Zephyr/NCS 固件、驱动、BLE GATT、二期屏幕 SiFli/LVGL 固件、7/7 CTest |
| **5. App（APP）** | `app-bot` | `app/` | 部门专属持久化 | 二期跨平台 Flutter（iOS/Android）客户端、本地 SQLite、Mock 手环模拟器、双端 BLE OTA |
| **6. 采购（PROC）** | `proc-bot` | `procurement/` | 部门专属持久化 | 立创商城/淘宝现货核验、MOQ/替代料评审、电池/磁铁/板厚/SMT/3D 打印成本精算 |
| **7. 短视频（VIDEO）** | `video-bot` / `Guiji-Video` | `video/` | 部门专属持久化 / 独立 Orca Bot | 面向「硅基现场」收集真实研发素材、FredTalk 风格真人口播脚本与制作（**须过 `audience-screening-room` 绿灯 + `review-bot` 审批 + 主理人确认方可发布**） |
| **8. 测试（QA）** | `qa-bot` | `qa/` | 部门专属持久化（仅写 `qa/`） | 独立复跑 CAD/DRC/原理图审查/固件单测与跨契约一致核查，产出客观测试证据并更新 Linear 工单 |
| **9. 审核（REVIEW）** | `review-bot` | `review/` *(只读归档)* | **每次全新冷启动（严禁带历史上下文！）** | **纯只读全局盲审**（无写入权限），基于磁盘真实文件/报告/截图独立裁决 `APPROVE`/`REJECT`，**裁决后立即销毁** |

*(注：`docs/` 为跨部门共享冻结耦合契约区 `CPL-01..05` 与 `CONVENTIONS.md`；工业影棚渲染由内置 `image-generator` 辅助，须严格以 `mechanical/` 冻结蓝图为锚点并同样走测试与无状态审核放行。)*

---

## 二、铁律：Linear 工单六段式强制闭环链路（所有子 Agent 必须牢记并遵守）

**每一项部门工作都必须在 Linear（工作区 `Dyad Lab` / 团队 `DYA`）全程留痕，严禁跳过任意环节或未审先关单：**

```text
① PM 建单（状态：待办）
     │  明确目标、所属部门专属目录、关联耦合契约与验收门禁
     ▼
② 子 Agent 接单执行（状态：开发中）
     │  仅在自己专属文件夹完成工作与自检；完工后回报明确产物路径、实测数据与自检证据（由 PM 或 Bot 写入工单评论留痕）
     ▼
③ 打给测试（状态：待测试）
     │  移交 qa-bot 独立复跑自动化校验（短视频同步跑 audience-screening-room 盲测），在工单下贴客观实测结果
     │  └─ 若测试 FAIL：打回「开发中」，退回责任部门子 Agent 返修，重走 ②→③
     ▼
④ 审核全局把关（状态：待审核）
     │  冷启动全新、纯只读、零历史上下文的 review-bot 进行全局独立盲审（只传验收目标、产物路径与 qa/ 报告，严禁传历史对话或过往 review/ 记录）
     │  └─ 若 VERDICT: REJECT：立即销毁本次 review-bot、归档裁决至 review/、工单打回「开发中」退回返修，重走 ②→③→④
     ▼
⑤ 审核通过（VERDICT: APPROVE）
     │  立即销毁本次 review-bot，将审批单原样归档至 review/
     ▼
⑥ PM 正式关闭单子（状态：已完成）并按方案 1 逐步推送 GitHub！
```

### 无状态审核铁律（`review-bot`）
1. **每次审批必须全新冷启动**（`invoke_subagent(TypeName='review-bot', ...)`），严禁 `send_message` 复用旧审核实例。
2. **严禁携带历史研发上下文**：只给本次验收清单、待审文件路径与 `qa/` 报告。
3. **裁决即销毁**：收到 `APPROVE`/`REJECT` 后立即 `manage_subagents kill`，并由 PM 归档至 `review/`。

---

## 三、品牌命名、Git 留痕与逐步推送规范（锁定方案 1）

1. **正式命名体系**：
   - **开源硬件整机名称**：**`Dyad Band`**（GitHub 公开仓库逐步对齐为 `glindayuan/dyad-band`）
   - **多 AI 硬件开发工作流 / 参赛项目名**：**`Dyad-Forge`**（工具叫 `Dyad-Forge`，造出的硬件叫 `Dyad Band`）
2. **研发主仓 Monorepo，严禁在研发子目录下建嵌套 `.git`**：结构/硬件/固件/App/采购/测试/审核/PM 统一托管在唯一公开主仓（推送至 GitHub），绝不在研发子目录下建嵌套 `.git`。
3. **短视频组（`video/`）严格本地留痕、严禁推上 GitHub**：
   - `video/` 内容**绝不推送到 GitHub**（公开主仓 `.gitignore` 显式忽略 `video/`）；
   - 在项目本地 `video/` 目录下维护**纯本地独立 Git 仓库（无任何远程 remote）**，按规范前缀记录全部脚本、素材台账与放映厅质检留痕。
4. **研发部门按方案 1 分笔逐步推送，绝不一口气混推**：
   - 每个部门工单通过 `qa-bot` 复测 + `review-bot` `APPROVE` 并关闭 Linear 单子后，**单独按该部门打一笔独立规范 Commit 并逐步推送至 GitHub**，让开源仓库的提交历史清晰还原各部门真实研发留痕。
   - **Commit 统一格式**：`<大写英文前缀>:【<部门>】<中文简述>（DYA-<单号>）`
     - 前缀清单：`NEW:` / `FIX:` / `DOCS:` / `REFACTOR:` / `PERF:` / `TEST:` / `CHORE:`
     - 示例：`NEW:【结构】冻结 Dyad Band v2.0 9.4mm 三区并排 CAD 与 103 项零干涉校验（DYA-3）`
5. **仓库卫生与隐私红线**：严禁提交 `.venv/`、`tests/build/`、`hardware/tmp/`、`.tmp/`、大体积渲染缓存及任何个人真实姓名/手机号/邮箱/API Key/Cookie。
