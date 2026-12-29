# 独立审核与放行审批部（REVIEW · `review-bot`）归档目录

本目录用于归档每次 **无状态冷启动审核官（`review-bot`）** 出具的独立盲审审批单（`REV-YYYYMMDD-NNN.md`）。

## 无状态铁律
1. `review-bot` 本身严格**只读（无文件写入权限）**，每次门禁由项目负责人全新冷启动，**严禁向新审核实例传入历史对话上下文或过往 `review/` 审批记录**，确保 100% 独立客观盲审。
2. 每次 `review-bot` 输出 `VERDICT: APPROVE` 或 `VERDICT: REJECT` 后，由项目负责人立即销毁该审核实例，并将原始裁决原样归档至本目录备查。
3. 仅当最新审批单为 **`VERDICT: APPROVE`** 时，项目负责人方可放行交付、立创云端入库或推送 GitHub。
