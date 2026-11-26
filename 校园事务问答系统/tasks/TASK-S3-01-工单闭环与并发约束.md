# TASK-S3-01 工单闭环与并发约束

| 字段 | 内容 |
| --- | --- |
| 负责人 / 审查人 | 模块负责人（工单）/ 交叉审查人 |
| 关联阶段、需求、ADR、接口、测试 | S3；FR-08、FR-09、BR-07~09；ADR-005、ADR-006；API-16~24；TC-13~18 |
| 目标 | 学生提交工单后能跟踪到"谁受理、答复了什么、何时关闭"；两位管理员同时答复只允许一条生效 |
| 输入基线 | 需求说明书 ST-11~16、接口说明书 API-20、Q-04/Q-05 |
| 允许修改 | `src/workflow.py`（工单段）、`src/api.py`（tickets 路由）、`src/schema.sql`（`tickets`/`ticket_events`）、前端工单面板 |
| 禁止修改 | 知识条目审核规则；检索实现；工单编号格式（WX-YYYYMMDD-#### 已被文档与测试引用） |
| 前置依赖 | S2 完成（"沉淀知识"需要草稿创建能力） |
| 事务与权限约束 | 状态转换必须条件更新；答复与事件同事务；学生只能操作本人工单；答复需带 `expected_status` |
| 必执行测试 | `test_ticket_full_chain_and_rating`、`test_ticket_permissions`、`test_ticket_cancel_rules`、`test_student_cannot_answer_or_accept`、`test_ticket_to_kb_creates_draft`、`test_concurrent_answer_only_one_succeeds` |
| 完成标准 | 6 条转换可演示；并发用例稳定通过（重复 3 次）；事件序列与状态一致；越权 403 |
| 停止条件 | 需要新增通知、SLA 自动升级或改编号规则时先反馈（属范围外） |
| 状态 | 已完成（2026-11-26） |
