# TASK-S1-01 问答检索与风险兜底

| 字段 | 内容 |
| --- | --- |
| 负责人 / 审查人 | 模块负责人（检索）/ 交叉审查人 |
| 关联阶段、需求、ADR、接口、测试 | S1；FR-02~05、FR-11、BR-01、BR-05、BR-06；ADR-002、ADR-003；API-04~06；TC-02~06、TC-21 |
| 目标 | 学生输入自然语言问题，能拿到带责任部门与更新时间的答案；不确定或高风险问题不猜答案 |
| 输入基线 | `需求规格说明书.md` v1.0、`接口与关键设计说明书.md` API-04、`架构确认与决策记录.md` Q-01/Q-03 |
| 允许修改 | `src/matching.py`、`src/safety.py`、`src/qa.py`、`src/api.py`（仅 ask/feedback/hot 路由）、`src/tools/retrieval_report.py` |
| 禁止修改 | 知识条目状态机、工单状态机、验收阈值（0.42 需先改 Q-03）、前端交互结构 |
| 前置依赖 | 数据库建表完成；12 个分类与演示条目已就绪 |
| 事务与权限约束 | 只读已发布条目；问答日志写入不阻塞业务；不返回他人数据 |
| 必执行测试 | `test_ask_hit_returns_answer_with_source`、`test_ask_miss_suggests_ticket`、`test_ask_too_short_rejected`、`test_safety_question_never_answered_by_kb`、`test_feedback_only_on_own_log`、`retrieval_report.py` |
| 完成标准 | 代码 + 24 条抽样报告 + 测试通过 + 接口文档同步 + 审查人核对分数可解释性 |
| 停止条件 | 需要改动阈值、风险规则类别或新增依赖时先反馈 |
| 状态 | 已完成（2026-11-26） |
