# Linear 看板对接配置与六段式闭环规则（Dyad Lab · `DYA`）

- **Linear 工作区**：`Dyad Lab`（`https://linear.app/dyad-lab/team/DYA/all`）
- **Workspace ID**：`63133f4e-1cd9-4eee-b61a-fc782e48182d`
- **Team Key / ID**：`DYA` / `9c0f67d9-4536-48d8-9a70-a877fa870803`
- **Orca CLI 接入状态**：已通过 `orca linear connect` 安全绑定个人 API Key（`Orca-Dyad`）

## 六段式工单闭环链路（铁律）
1. **PM 建单** → 状态：`待办`
2. **部门子 Agent 接单完成工作** → 状态：`开发中`（完成后在单子下留痕产物路径与自检证据）
3. **单子打给测试（`qa-bot`）** → 状态：`待测试`（独立复跑并贴客观证据；失败打回`开发中`）
4. **单子打给无状态审核（`review-bot`）** → 状态：`待审核`（全新冷启动纯只读零上下文全局把关；`REJECT` 销毁并打回`开发中`）
5. **审批通过（`VERDICT: APPROVE`）** → 销毁审核实例、原样归档至 `review/`
6. **PM 关闭单子** → 状态：`已完成`，按 **Git 方案 1** 单部门分笔逐步推送至 GitHub（`<TYPE>:【<部门>】<中文简述>（DYA-<单号>）`）
