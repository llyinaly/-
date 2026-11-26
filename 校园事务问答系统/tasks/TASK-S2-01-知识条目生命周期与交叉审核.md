# TASK-S2-01 知识条目生命周期与交叉审核

| 字段 | 内容 |
| --- | --- |
| 负责人 / 审查人 | 模块负责人（知识库）/ 交叉审查人 |
| 关联阶段、需求、ADR、接口、测试 | S2；FR-06、FR-07、BR-02~04、BR-01；ADR-004、ADR-006；API-08~15；TC-07~12 |
| 目标 | 管理员能新建/编辑草稿并提交审核，审核员交叉审核后条目才对外生效；下线条目不能绕过审核重新上线 |
| 输入基线 | 需求说明书 ST-01~06、接口说明书 API-10~15、Q-02/Q-06 |
| 允许修改 | `src/workflow.py`（知识条目段）、`src/api.py`（kb 路由）、`src/schema.sql`（`kb_items`/`kb_events`）、前端知识库面板 |
| 禁止修改 | 工单相关转换；检索阈值；学生可见范围（必须只读已发布） |
| 前置依赖 | TASK-S1-01 检索入口已可用（用于验证"发布后立刻可检索"） |
| 事务与权限约束 | 状态变更 + 事件写入同事务；审核人≠提交人；只有草稿可编辑；下线条目只能恢复为草稿 |
| 必执行测试 | `test_kb_publish_controls_retrieval`、`test_cross_review_required`、`test_review_reject_needs_reason_and_returns_draft`、`test_archive_requires_published`、`test_student_cannot_write_kb_and_sees_only_published` |
| 完成标准 | 6 条状态转换可演示；越权与冲突返回 403/409 且状态不变；事件轨迹可在详情页看到 |
| 停止条件 | 需要改状态机环节（如新增"已失效"状态）或调整审核层级时先反馈 |
| 状态 | 已完成（2026-11-26） |
