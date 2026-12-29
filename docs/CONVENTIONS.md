# Dyad 项目协作、Linear 闭环与 Git 提交规范（CONVENTIONS）

## 一、Git Commit 规范（锁定方案 1：单主仓 + 按部门分笔逐步推送）

1. **正式命名**：开源硬件整机定名为 **`Dyad Band`**，AI 硬件开发工作流定名为 **`Dyad-Forge`**。
2. **研发主仓 Monorepo，严禁在研发子目录下建嵌套 `.git`**：除 `video/` 外，其余部门统一托管在公开主仓，各占独立文件夹（`pm/`、`mechanical/`、`hardware/`、`firmware/`、`app/`、`procurement/`、`qa/`、`review/`）。
3. **短视频组（`video/`）仅本地 Git 留痕，严禁推送 GitHub**：`video/` 不进入公开 GitHub 仓库，由项目本地 `video/` 目录下的纯本地 Git 仓库（无 remote）记录版本留痕。
4. **研发按部门分笔逐步推送（绝不一口气混推）**：每个部门工单经过 `qa-bot` 独立测试与无状态 `review-bot` 审批 `APPROVE` 并关闭 Linear 工单后，按部门单独提交并逐步推送至 GitHub。
5. **统一 Commit 格式**：`<大写英文前缀>:【<部门>】<中文简述>（DYA-<单号>）`
   - 前缀清单：
     - `NEW:` — 新功能、新模块、新工程、新驱动或新文档
     - `FIX:` — 缺陷修复、DRC 修正、电路/结构/固件 Bug 修复
     - `DOCS:` — 规格文档、BOM、说明与规范更新
     - `REFACTOR:` — 代码、布线、原理图或结构重构
     - `PERF:` — 功耗、性能、时序或算法优化
     - `TEST:` — 单元测试、硬件自检与 QA 自动化验收脚本
     - `CHORE:` — 构建配置、目录整理、忽略规则与工具脚本维护
   - 示例：
     - `NEW:【结构】冻结 Dyad v2.0 9.4mm 三区并排 CAD 与 103 项零干涉校验（DYA-3）`
     - `NEW:【硬件】完成 Base_Main v3 单面四层主板与三板原生严格 0-DRC（DYA-4）`
     - `FIX:【固件】同步 USON-8 Flash JEDEC ID 与 95–135mAh 电池常量（DYA-5）`
6. **仓库卫生与隐私红线**：
   - 严禁提交 `.venv/`、`build/`、`tests/build/`、`hardware/tmp/`、`.tmp/`、`__pycache__/` 以及任何个人隐私信息（真实姓名、手机号、个人邮箱、API Key、Token/Cookie）。

---

## 二、Linear 工单六段式强制闭环链路（所有子 Agent 必须遵守）

```text
PM 建单（待办）
  → 部门子 Agent 接单完工留痕（开发中）
  → 打给测试 qa-bot 复跑实测（待测试）
  → 冷启动全新无上下文只读 review-bot 全局把关（待审核）
  → 审批 APPROVE 后销毁审核实例并归档 review/
  → PM 关闭单子（已完成）并按方案 1 单独提交推送 GitHub
```

> 任何阶段测试 FAIL 或审核 `REJECT` 均立即打回「开发中」返修重走闭环；绝不允许未过测试与无状态审核直接关单或对外放行。
