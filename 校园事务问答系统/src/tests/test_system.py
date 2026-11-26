"""接口 / 业务规则 / 状态机 / 权限 / 并发 测试。

运行：python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import threading
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

TMP = tempfile.mkdtemp(prefix="campus_qa_test_")
os.environ["CAMPUS_QA_DB"] = os.path.join(TMP, "test.db")
os.environ["CAMPUS_QA_SECRET"] = "test-secret"

import seed                      # noqa: E402
import app as app_module         # noqa: E402
import workflow                  # noqa: E402
from db import get_conn          # noqa: E402

PWD = "123456"


def make_client(username):
    client = app_module.app.test_client()
    resp = client.post("/api/login", json={"username": username, "password": PWD})
    assert resp.status_code == 200, resp.get_json()
    return client


class CampusQATest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed.seed(reset=True)
        cls.app = app_module.app

    def setUp(self):
        self.student = make_client("20230001")
        self.student2 = make_client("20230002")
        self.staff = make_client("jwc01")
        self.expert = make_client("review01")
        self.expert2 = make_client("review02")

    # ------------------------------------------------------------ 认证
    def test_login_failure_and_anonymous(self):
        anon = self.app.test_client()
        self.assertEqual(anon.get("/api/me").get_json()["user"], None)
        self.assertEqual(anon.post("/api/ask", json={"question": "转专业"}).status_code, 401)
        self.assertEqual(anon.post("/api/login", json={"username": "20230001", "password": "bad"}).status_code, 401)

    def test_me_returns_role(self):
        data = self.student.get("/api/me").get_json()
        self.assertEqual(data["user"]["role"], "student")
        self.assertEqual(data["user"]["display_name"], "张小满")

    # ------------------------------------------------------------ 问答
    def test_ask_hit_returns_answer_with_source(self):
        resp = self.student.post("/api/ask", json={"question": "转专业什么时候能申请"})
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data["hit"])
        self.assertEqual(data["answer"]["title"], "转专业申请的流程与时间窗口")
        self.assertTrue(data["answer"]["department"])
        self.assertTrue(data["answer"]["updated_at"])
        self.assertGreaterEqual(data["confidence"], 0.42)
        self.assertFalse(data["need_ticket"])

    def test_ask_category_filter_narrows_scope(self):
        # 分类 6 = 图书馆与学习空间；分类 2 = 教务与选课
        hit = self.student.post("/api/ask", json={"question": "书能借多久", "category_id": 6}).get_json()
        self.assertTrue(hit["hit"])
        self.assertEqual(hit["answer"]["category_id"], 6)
        miss = self.student.post("/api/ask", json={"question": "书能借多久", "category_id": 2}).get_json()
        self.assertFalse(miss["hit"], "限定教务分类后不应命中图书馆条目")
        self.assertTrue(miss["need_ticket"])

    def test_ask_miss_suggests_ticket(self):
        data = self.student.post("/api/ask", json={"question": "食堂三楼几点关门"}).get_json()
        self.assertFalse(data["hit"])
        self.assertIsNone(data["answer"])
        self.assertTrue(data["need_ticket"])
        self.assertTrue(data["tips"])

    def test_ask_too_short_rejected(self):
        self.assertEqual(self.student.post("/api/ask", json={"question": "啥"}).status_code, 400)

    def test_safety_question_never_answered_by_kb(self):
        data = self.student.post("/api/ask", json={"question": "我最近压力很大，不想活了"}).get_json()
        self.assertTrue(data["safety"]["triggered"])
        self.assertEqual(data["safety"]["label"], "心理危机")
        self.assertIsNone(data["answer"])
        self.assertTrue(data["need_ticket"])
        log = get_conn().execute(
            "SELECT safety_label FROM ask_logs ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(log["safety_label"], "心理危机")

    def test_feedback_only_on_own_log(self):
        data = self.student.post("/api/ask", json={"question": "校园卡丢了怎么办"}).get_json()
        self.assertEqual(self.student.post("/api/ask/feedback",
                                           json={"log_id": data["log_id"], "helpful": True}).status_code, 200)
        self.assertEqual(self.student2.post("/api/ask/feedback",
                                            json={"log_id": data["log_id"], "helpful": True}).status_code, 404)

    # ------------------------------------------------------------ 知识条目
    def _create_and_submit(self, keyword="二维码失效"):
        payload = {
            "title": "演示条目 " + keyword,
            "category_id": 7,
            "keywords": keyword,
            "question_patterns": keyword + "\n" + keyword + "怎么处理",
            "answer": "这是测试用条目，说明" + keyword + "的办理方式与受理窗口，内容长度满足提交要求。",
            "steps": "1. 提交申请\n2. 等待审核",
            "department": "教务处",
            "contact": "教务系统",
            "source_note": "单元测试数据",
        }
        created = self.staff.post("/api/kb/items", json=payload).get_json()["item"]
        submitted = self.staff.post(f"/api/kb/items/{created['id']}/submit").get_json()["item"]
        self.assertEqual(submitted["status"], "pending_review")
        return created["id"]

    def test_kb_publish_controls_retrieval(self):
        item_id = self._create_and_submit()
        # 草稿/待审核阶段不能被学生检索到（该关键词只存在于未发布条目）
        data = self.student.post("/api/ask", json={"question": "二维码失效"}).get_json()
        self.assertFalse(data["hit"])
        # 事务管理员不具备审核权限（角色分离）
        resp = self.staff.post(f"/api/kb/items/{item_id}/review", json={"decision": "approve"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.get_json()["code"], "forbidden")
        # 审核通过后立即可检索
        approved = self.expert.post(f"/api/kb/items/{item_id}/review",
                                    json={"decision": "approve", "note": "口径清楚"}).get_json()["item"]
        self.assertEqual(approved["status"], "published")
        self.assertEqual(approved["version"], 2)
        self.assertIsNotNone(approved["published_at"])
        data = self.student.post("/api/ask", json={"question": "二维码失效"}).get_json()
        self.assertTrue(data["hit"])
        self.assertEqual(data["answer"]["item_id"], item_id)
        # 已发布条目不能再被编辑
        self.assertEqual(self.staff.put(f"/api/kb/items/{item_id}", json={"answer": "改一下"}).status_code, 409)
        # 下线后不再参与检索
        archived = self.expert.post(f"/api/kb/items/{item_id}/archive", json={"note": "口径变更"}).get_json()["item"]
        self.assertEqual(archived["status"], "archived")
        data = self.student.post("/api/ask", json={"question": "二维码失效"}).get_json()
        self.assertFalse(data["hit"])

    def test_review_reject_needs_reason_and_returns_draft(self):
        item_id = self._create_and_submit("演示驳回")
        resp = self.expert.post(f"/api/kb/items/{item_id}/review", json={"decision": "reject", "note": ""})
        self.assertEqual(resp.status_code, 400)
        rejected = self.expert.post(f"/api/kb/items/{item_id}/review",
                                    json={"decision": "reject", "note": "缺少办理地点"}).get_json()["item"]
        self.assertEqual(rejected["status"], "draft")
        self.assertEqual(rejected["review_note"], "缺少办理地点")
        events = workflow.kb_events(get_conn(), item_id)
        self.assertEqual([e["action"] for e in events], ["create", "submit", "reject"])

    def test_cross_review_required(self):
        payload = {
            "title": "交叉审核演示条目",
            "category_id": 1,
            "keywords": "交叉审核演示",
            "question_patterns": "交叉审核演示",
            "answer": "该条目由业务审核员本人撰写，必须由另一位审核员核对后才能发布，用于验证交叉审核约束。",
            "department": "教务处",
            "contact": "教务系统",
            "source_note": "单元测试数据",
        }
        item = self.expert.post("/api/kb/items", json=payload).get_json()["item"]
        self.expert.post(f"/api/kb/items/{item['id']}/submit")
        own = self.expert.post(f"/api/kb/items/{item['id']}/review", json={"decision": "approve"})
        self.assertEqual(own.status_code, 403)
        self.assertEqual(own.get_json()["code"], "cross_review_required")
        other = self.expert2.post(f"/api/kb/items/{item['id']}/review",
                                  json={"decision": "approve", "note": "交叉复核通过"}).get_json()["item"]
        self.assertEqual(other["status"], "published")
        self.assertEqual(other["reviewer_name"], "赵老师")

    def test_archive_requires_published(self):
        item_id = self._create_and_submit("演示下线")
        resp = self.staff.post(f"/api/kb/items/{item_id}/archive", json={"note": "x"})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.get_json()["current_status"], "pending_review")

    def test_student_cannot_write_kb_and_sees_only_published(self):
        self.assertEqual(self.student.post("/api/kb/items", json={
            "title": "越权", "category_id": 2, "answer": "学生不应能创建条目，这行是测试数据。"}).status_code, 403)
        items = self.student.get("/api/kb/items").get_json()["items"]
        self.assertTrue(all(i["status"] == "published" for i in items))
        self.assertGreater(len(items), 10)

    # ------------------------------------------------------------ 工单
    def test_ticket_full_chain_and_rating(self):
        created = self.student.post("/api/tickets", json={
            "question": "校园卡补办后门禁还是刷不开，已经跑了两趟服务中心", "category_id": 7}).get_json()["ticket"]
        self.assertRegex(created["ticket_no"], r"^WX-\d{8}-\d{4}$")
        self.assertEqual(created["status"], "pending")

        accepted = self.staff.post(f"/api/tickets/{created['id']}/accept").get_json()["ticket"]
        self.assertEqual(accepted["status"], "processing")
        self.assertEqual(accepted["staff_name"], "王老师")

        answered = self.staff.post(f"/api/tickets/{created['id']}/answer", json={
            "answer": "已帮你重新同步门禁权限，请 30 分钟后重试；仍不行请到一卡通窗口现场处理。",
            "expected_status": "processing"}).get_json()["ticket"]
        self.assertEqual(answered["status"], "answered")
        self.assertIsNotNone(answered["answered_at"])

        # 重复答复：状态已变化，乐观校验必须拒绝
        repeat = self.staff.post(f"/api/tickets/{created['id']}/answer", json={
            "answer": "再来一次", "expected_status": "processing"})
        self.assertEqual(repeat.status_code, 409)
        self.assertEqual(repeat.get_json()["current_status"], "answered")

        # 学生追问 -> 退回处理中
        followed = self.student.post(f"/api/tickets/{created['id']}/follow-up",
                                     json={"question": "还是刷不开，是不是要换卡"}).get_json()["ticket"]
        self.assertEqual(followed["status"], "processing")
        self.assertEqual(followed["follow_up_count"], 1)
        self.assertIsNone(followed["answered_at"])

        self.staff.post(f"/api/tickets/{created['id']}/answer",
                        json={"answer": "需要换卡，已通知窗口为你预留新卡，明天带身份证来取。",
                              "expected_status": "processing"})
        # 评分越界
        self.assertEqual(self.student.post(f"/api/tickets/{created['id']}/close",
                                           json={"rating": 6}).status_code, 400)
        closed = self.student.post(f"/api/tickets/{created['id']}/close",
                                   json={"rating": 5, "comment": "处理很快"}).get_json()["ticket"]
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["rating"], 5)
        self.assertIsNotNone(closed["closed_at"])

        detail = self.student.get(f"/api/tickets/{created['id']}").get_json()["ticket"]
        actions = [e["action"] for e in detail["events"]]
        self.assertEqual(actions, ["create", "accept", "answer", "follow_up", "answer", "close"])

    def test_ticket_permissions(self):
        self.assertEqual(self.staff.post("/api/tickets", json={
            "question": "管理员不应能提交学生工单"}).status_code, 403)
        t = self.student.post("/api/tickets", json={
            "question": "想咨询一下辅修报名的具体时间安排"}).get_json()["ticket"]
        self.assertEqual(self.student2.get(f"/api/tickets/{t['id']}").status_code, 403)
        self.assertNotIn(t["id"], [x["id"] for x in self.student2.get("/api/tickets").get_json()["items"]])

    def test_ticket_cancel_rules(self):
        t = self.student.post("/api/tickets", json={
            "question": "宿舍空调遥控器丢了去哪里补办"}).get_json()["ticket"]
        cancelled = self.student.post(f"/api/tickets/{t['id']}/cancel", json={"reason": "自己解决了"}).get_json()["ticket"]
        self.assertEqual(cancelled["status"], "cancelled")
        again = self.student.post(f"/api/tickets/{t['id']}/cancel", json={"reason": "再撤一次"})
        self.assertEqual(again.status_code, 409)

    def test_student_cannot_answer_or_accept(self):
        t = self.student.post("/api/tickets", json={
            "question": "请问奖学金证书什么时候发放"}).get_json()["ticket"]
        self.assertEqual(self.student.post(f"/api/tickets/{t['id']}/accept").status_code, 403)
        self.assertEqual(self.student.post(f"/api/tickets/{t['id']}/answer",
                                           json={"answer": "自己答", "expected_status": "processing"}).status_code, 403)

    def test_ticket_to_kb_creates_draft(self):
        t = self.student.post("/api/tickets", json={
            "question": "实验室门禁卡申请需要导师签字吗"}).get_json()["ticket"]
        self.staff.post(f"/api/tickets/{t['id']}/accept")
        self.staff.post(f"/api/tickets/{t['id']}/answer",
                        json={"answer": "需要导师在申请表上签字后交学院办公室备案。",
                              "expected_status": "processing"})
        item = self.staff.post(f"/api/tickets/{t['id']}/to-kb", json={}).get_json()["item"]
        self.assertEqual(item["status"], "draft")   # 沉淀后仍需审核
        self.assertIn(t["ticket_no"], item["source_note"])

    # ------------------------------------------------------------ 并发
    def test_concurrent_answer_only_one_succeeds(self):
        t = self.student.post("/api/tickets", json={
            "question": "同一张工单被两位老师同时答复会怎样"}).get_json()["ticket"]
        self.staff.post(f"/api/tickets/{t['id']}/accept")

        results = []
        barrier = threading.Barrier(2)

        def worker(text):
            client = make_client("jwc01")
            barrier.wait()
            resp = client.post(f"/api/tickets/{t['id']}/answer", json={
                "answer": text, "expected_status": "processing"})
            results.append(resp.status_code)

        threads = [threading.Thread(target=worker, args=(f"并发答复内容 {i} 号",)) for i in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

        self.assertEqual(sorted(results), [200, 409], f"实际结果 {results}")
        row = get_conn().execute("SELECT COUNT(*) FROM ticket_events "
                                 "WHERE ticket_id = ? AND action = 'answer'", (t["id"],)).fetchone()
        self.assertEqual(row[0], 1, "只允许写入一条答复事件")

    # ------------------------------------------------------------ 统计与公共接口
    def test_stats_permission(self):
        self.assertEqual(self.student.get("/api/stats/overview").status_code, 403)
        stats = self.staff.get("/api/stats/overview").get_json()["stats"]
        for key in ("asks", "hits", "hit_rate", "tickets", "kb_by_status", "avg_rating", "trend"):
            self.assertIn(key, stats)
        self.assertEqual(len(stats["trend"]), 7)
        self.assertGreaterEqual(stats["asks"], 5)

    def test_public_endpoints(self):
        self.assertEqual(self.app.test_client().get("/api/health").status_code, 200)
        self.assertEqual(self.app.test_client().get("/api/kb/categories").status_code, 200)
        self.assertEqual(self.app.test_client().get("/api/faq/hot").status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
