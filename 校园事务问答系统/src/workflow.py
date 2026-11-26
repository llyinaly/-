"""知识条目与工单的状态机 / 权限 / 事务约束。

所有状态转换都用「带条件的 UPDATE」实现：UPDATE ... WHERE id=? AND status=?，
以 rowcount 判定是否真的发生转换，从而在并发下保证「同一工单只被答复一次」等不变量。
"""
from contextlib import contextmanager
from datetime import datetime

from db import now


class ApiError(Exception):
    def __init__(self, message, code="bad_request", http_status=400, extra=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.http_status = http_status
        self.extra = extra or {}


def conflict(message, current_status):
    return ApiError(message, code="conflict", http_status=409,
                    extra={"current_status": current_status})


@contextmanager
def tx(conn):
    """显式事务：BEGIN IMMEDIATE，异常回滚。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def _log_event(conn, table, key_field, key_value, actor_id, action, from_status, to_status, note=""):
    conn.execute(
        f"""INSERT INTO {table} ({key_field}, actor_id, action, from_status, to_status, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key_value, actor_id, action, from_status, to_status, note, now()),
    )


# ---------------------------------------------------------------- 知识条目

KB_EDITABLE = {"draft"}
KB_STATUS_LABEL = {"draft": "草稿", "pending_review": "待审核",
                   "published": "已发布", "archived": "已下线"}


def _kb_row(conn, item_id):
    row = conn.execute(
        """SELECT k.*, c.name AS category_name, u.display_name AS creator_name,
                  r.display_name AS reviewer_name
           FROM kb_items k JOIN categories c ON c.id = k.category_id
           JOIN users u ON u.id = k.created_by
           LEFT JOIN users r ON r.id = k.reviewed_by
           WHERE k.id = ?""",
        (item_id,),
    ).fetchone()
    if not row:
        raise ApiError("知识条目不存在", code="not_found", http_status=404)
    return dict(row)


def list_kb_items(conn, status=None, keyword=None, category_id=None):
    sql = """SELECT k.*, c.name AS category_name, u.display_name AS creator_name
             FROM kb_items k JOIN categories c ON c.id = k.category_id
             JOIN users u ON u.id = k.created_by WHERE 1 = 1"""
    args = []
    if status:
        sql += " AND k.status = ?"
        args.append(status)
    if category_id:
        sql += " AND k.category_id = ?"
        args.append(category_id)
    if keyword:
        sql += " AND (k.title LIKE ? OR k.answer LIKE ? OR k.keywords LIKE ?)"
        like = f"%{keyword}%"
        args += [like, like, like]
    sql += " ORDER BY CASE k.status WHEN 'draft' THEN 0 WHEN 'pending_review' THEN 1" \
           " WHEN 'published' THEN 2 ELSE 3 END, k.updated_at DESC, k.id DESC"
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _validate_item(payload, partial=False):
    title = (payload.get("title") or "").strip()
    answer = (payload.get("answer") or "").strip()
    if not partial or "title" in payload:
        if not title:
            raise ApiError("标题不能为空")
        if len(title) > 80:
            raise ApiError("标题过长（不超过 80 字）")
    if not partial or "answer" in payload:
        if len(answer) < 20:
            raise ApiError("解答内容至少 20 字，且需写清办事口径")


def create_kb_item(conn, actor, payload):
    if actor["role"] not in ("staff", "expert"):
        raise ApiError("只有事务管理员或业务审核员可以创建知识条目", code="forbidden", http_status=403)
    _validate_item(payload)
    cat = conn.execute("SELECT id FROM categories WHERE id = ?", (payload.get("category_id"),)).fetchone()
    if not cat:
        raise ApiError("事务分类不存在")
    with tx(conn):
        conn.execute(
            """INSERT INTO kb_items (title, category_id, question_patterns, keywords, answer, steps,
                                     department, contact, source_note, status, version,
                                     created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', 1, ?, ?, ?)""",
            (payload["title"].strip(), cat["id"],
             (payload.get("question_patterns") or "").strip(),
             (payload.get("keywords") or "").strip(),
             payload["answer"].strip(), (payload.get("steps") or "").strip(),
             (payload.get("department") or "").strip(), (payload.get("contact") or "").strip(),
             (payload.get("source_note") or "").strip(),
             actor["id"], now(), now()),
        )
        item_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "create", "", "draft",
                   "创建草稿")
    return _kb_row(conn, item_id)


def update_kb_item(conn, actor, item_id, payload):
    item = _kb_row(conn, item_id)
    if actor["role"] not in ("staff", "expert"):
        raise ApiError("只有事务管理员或业务审核员可以编辑知识条目", code="forbidden", http_status=403)
    if item["status"] not in KB_EDITABLE:
        raise conflict("只有草稿状态可以编辑，当前状态为「%s」" % KB_STATUS_LABEL[item["status"]],
                       item["status"])
    _validate_item(payload, partial=True)
    fields, args = [], []
    for key in ("title", "question_patterns", "keywords", "answer", "steps", "department",
                "contact", "source_note", "category_id"):
        if key in payload and payload[key] is not None:
            fields.append(f"{key} = ?")
            args.append(payload[key].strip() if isinstance(payload[key], str) else payload[key])
    if payload.get("category_id"):
        ok = conn.execute("SELECT id FROM categories WHERE id = ?", (payload["category_id"],)).fetchone()
        if not ok:
            raise ApiError("事务分类不存在")
    fields.append("updated_at = ?")
    args.append(now())
    with tx(conn):
        cur = conn.execute(
            f"UPDATE kb_items SET {', '.join(fields)} WHERE id = ? AND status = 'draft'",
            args + [item_id],
        )
        if cur.rowcount != 1:
            raise conflict("条目状态已变化，请刷新后重试", "unknown")
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "update", "draft", "draft",
                   "编辑草稿")
    return _kb_row(conn, item_id)


def submit_kb_item(conn, actor, item_id):
    item = _kb_row(conn, item_id)
    if actor["role"] not in ("staff", "expert"):
        raise ApiError("只有事务管理员或业务审核员可以提交审核", code="forbidden", http_status=403)
    if item["status"] != "draft":
        raise conflict("只有草稿可以提交审核，当前状态为「%s」" % KB_STATUS_LABEL[item["status"]],
                       item["status"])
    if len(item["answer"]) < 20 or not item["keywords"]:
        raise ApiError("提交审核前请填写至少 20 字解答，并补充检索关键词", code="validation")
    with tx(conn):
        cur = conn.execute(
            "UPDATE kb_items SET status = 'pending_review', updated_at = ? WHERE id = ? AND status = 'draft'",
            (now(), item_id),
        )
        if cur.rowcount != 1:
            raise conflict("条目状态已变化，请刷新后重试", "unknown")
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "submit", "draft",
                   "pending_review", "")
    return _kb_row(conn, item_id)


def review_kb_item(conn, actor, item_id, decision, note=""):
    item = _kb_row(conn, item_id)
    if actor["role"] != "expert":
        raise ApiError("只有业务审核员可以审核知识条目", code="forbidden", http_status=403)
    if item["status"] != "pending_review":
        raise conflict("只有待审核条目可以审核，当前状态为「%s」" % KB_STATUS_LABEL[item["status"]],
                       item["status"])
    if item["created_by"] == actor["id"]:
        raise ApiError("不能审核自己提交的条目，请由另一位成员交叉审核", code="cross_review_required",
                       http_status=403)
    if decision not in ("approve", "reject"):
        raise ApiError("decision 只能是 approve 或 reject")
    if decision == "reject" and not (note or "").strip():
        raise ApiError("驳回必须填写理由，便于提交人修改")
    with tx(conn):
        if decision == "approve":
            cur = conn.execute(
                """UPDATE kb_items SET status = 'published', reviewed_by = ?, review_note = ?,
                          published_at = ?, updated_at = ?, version = version + 1
                   WHERE id = ? AND status = 'pending_review'""",
                (actor["id"], (note or "").strip(), now(), now(), item_id),
            )
            to_status, action = "published", "approve"
        else:
            cur = conn.execute(
                """UPDATE kb_items SET status = 'draft', reviewed_by = ?, review_note = ?, updated_at = ?
                   WHERE id = ? AND status = 'pending_review'""",
                (actor["id"], note.strip(), now(), item_id),
            )
            to_status, action = "draft", "reject"
        if cur.rowcount != 1:
            raise conflict("条目状态已变化，请刷新后重试", "unknown")
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], action,
                   "pending_review", to_status, (note or "").strip())
    return _kb_row(conn, item_id)


def archive_kb_item(conn, actor, item_id, note=""):
    item = _kb_row(conn, item_id)
    if actor["role"] not in ("staff", "expert"):
        raise ApiError("无权执行下线操作", code="forbidden", http_status=403)
    if item["status"] != "published":
        raise conflict("只有已发布条目可以下线，当前状态为「%s」" % KB_STATUS_LABEL[item["status"]],
                       item["status"])
    with tx(conn):
        cur = conn.execute(
            "UPDATE kb_items SET status = 'archived', updated_at = ? WHERE id = ? AND status = 'published'",
            (now(), item_id),
        )
        if cur.rowcount != 1:
            raise conflict("条目状态已变化，请刷新后重试", "unknown")
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "archive", "published",
                   "archived", (note or "").strip())
    return _kb_row(conn, item_id)


def restore_kb_item(conn, actor, item_id, note=""):
    """下线条目重新回到草稿，须重新走审核，防止绕过审核直接上架。"""
    item = _kb_row(conn, item_id)
    if actor["role"] not in ("staff", "expert"):
        raise ApiError("无权执行恢复操作", code="forbidden", http_status=403)
    if item["status"] != "archived":
        raise conflict("只有已下线条目可以恢复为草稿", item["status"])
    with tx(conn):
        cur = conn.execute(
            "UPDATE kb_items SET status = 'draft', updated_at = ? WHERE id = ? AND status = 'archived'",
            (now(), item_id),
        )
        if cur.rowcount != 1:
            raise conflict("条目状态已变化，请刷新后重试", "unknown")
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "restore", "archived",
                   "draft", (note or "").strip())
    return _kb_row(conn, item_id)


def kb_events(conn, item_id):
    return [dict(r) for r in conn.execute(
        """SELECT e.*, u.display_name AS actor_name FROM kb_events e JOIN users u ON u.id = e.actor_id
           WHERE e.kb_item_id = ? ORDER BY e.id""", (item_id,)).fetchall()]


# ---------------------------------------------------------------- 工单

TICKET_STATUS_LABEL = {"pending": "待受理", "processing": "处理中",
                       "answered": "已答复", "closed": "已关闭", "cancelled": "已撤销"}


def _next_ticket_no(conn):
    prefix = "WX-" + datetime.now().strftime("%Y%m%d") + "-"
    row = conn.execute(
        "SELECT ticket_no FROM tickets WHERE ticket_no LIKE ? ORDER BY ticket_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    seq = int(row["ticket_no"].split("-")[-1]) + 1 if row else 1
    return f"{prefix}{seq:04d}"


def _ticket_row(conn, ticket_id):
    row = conn.execute(
        """SELECT t.*, c.name AS category_name, s.display_name AS student_name,
                  a.display_name AS staff_name
           FROM tickets t
           LEFT JOIN categories c ON c.id = t.category_id
           JOIN users s ON s.id = t.student_id
           LEFT JOIN users a ON a.id = t.assigned_staff_id
           WHERE t.id = ?""",
        (ticket_id,),
    ).fetchone()
    if not row:
        raise ApiError("工单不存在", code="not_found", http_status=404)
    return dict(row)


def _ensure_owner(ticket, actor):
    if ticket["student_id"] != actor["id"]:
        raise ApiError("只能操作本人提交的工单", code="forbidden", http_status=403)


def create_ticket(conn, actor, question, category_id=None, priority="normal", source_ask_id=None):
    if actor["role"] != "student":
        raise ApiError("只有学生可以提交工单", code="forbidden", http_status=403)
    question = (question or "").strip()
    if len(question) < 5:
        raise ApiError("请填写具体问题（至少 5 个字）")
    if len(question) > 1000:
        raise ApiError("问题描述过长，请控制在 1000 字以内")
    if priority not in ("normal", "urgent"):
        raise ApiError("priority 只能是 normal 或 urgent")
    with tx(conn):
        ticket_no = _next_ticket_no(conn)
        cur = conn.execute(
            """INSERT INTO tickets (ticket_no, student_id, question, category_id, priority, status,
                                    source_ask_id, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, ?)""",
            (ticket_no, actor["id"], question, category_id, priority, source_ask_id, now(), now()),
        )
        ticket_id = cur.lastrowid
        _log_event(conn, "ticket_events", "ticket_id", ticket_id, actor["id"], "create", "",
                   "pending", "学生提交工单")
    return _ticket_row(conn, ticket_id)


def list_tickets(conn, actor, status=None, scope="auto"):
    sql = """SELECT t.*, c.name AS category_name, s.display_name AS student_name,
                    a.display_name AS staff_name
             FROM tickets t
             LEFT JOIN categories c ON c.id = t.category_id
             JOIN users s ON s.id = t.student_id
             LEFT JOIN users a ON a.id = t.assigned_staff_id
             WHERE 1 = 1"""
    args = []
    if actor["role"] == "student" or scope == "mine":
        sql += " AND t.student_id = ?"
        args.append(actor["id"])
    if status:
        sql += " AND t.status = ?"
        args.append(status)
    sql += " ORDER BY CASE t.status WHEN 'pending' THEN 0 WHEN 'processing' THEN 1 WHEN 'answered' THEN 2 ELSE 3 END, t.id DESC"
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def ticket_detail(conn, actor, ticket_id):
    ticket = _ticket_row(conn, ticket_id)
    if actor["role"] == "student" and ticket["student_id"] != actor["id"]:
        raise ApiError("无权查看他人工单", code="forbidden", http_status=403)
    ticket["events"] = [dict(r) for r in conn.execute(
        """SELECT e.*, u.display_name AS actor_name FROM ticket_events e JOIN users u ON u.id = e.actor_id
           WHERE e.ticket_id = ? ORDER BY e.id""", (ticket_id,)).fetchall()]
    return ticket


def _transition(conn, actor, ticket_id, action, from_status, to_status, note, extra_sql="", extra_args=()):
    ticket = _ticket_row(conn, ticket_id)
    if ticket["status"] != from_status:
        raise conflict(
            "当前状态为「%s」，无法执行该操作（要求「%s」）"
            % (TICKET_STATUS_LABEL.get(ticket["status"], ticket["status"]),
               TICKET_STATUS_LABEL[from_status]),
            ticket["status"],
        )
    with tx(conn):
        cur = conn.execute(
            f"""UPDATE tickets SET status = ?, updated_at = ?{extra_sql}
                WHERE id = ? AND status = ?""",
            (to_status, now(), *extra_args, ticket_id, from_status),
        )
        if cur.rowcount != 1:
            raise conflict("工单状态已被其他操作改变，请刷新后重试", "unknown")
        _log_event(conn, "ticket_events", "ticket_id", ticket_id, actor["id"], action,
                   from_status, to_status, note)
    return _ticket_row(conn, ticket_id)


def accept_ticket(conn, actor, ticket_id):
    if actor["role"] != "staff":
        raise ApiError("只有事务管理员可以受理工单", code="forbidden", http_status=403)
    return _transition(conn, actor, ticket_id, "accept", "pending", "processing",
                       "管理员受理", ", assigned_staff_id = ?", (actor["id"],))


def answer_ticket(conn, actor, ticket_id, answer, expected_status="processing"):
    if actor["role"] != "staff":
        raise ApiError("只有事务管理员可以答复工单", code="forbidden", http_status=403)
    ticket = _ticket_row(conn, ticket_id)
    if expected_status and ticket["status"] != expected_status:
        raise conflict(
            "工单当前状态为「%s」，与提交时的「%s」不一致，请刷新后再答复"
            % (TICKET_STATUS_LABEL[ticket["status"]], TICKET_STATUS_LABEL.get(expected_status, expected_status)),
            ticket["status"],
        )
    answer = (answer or "").strip()
    if len(answer) < 5:
        raise ApiError("答复内容至少 5 个字")
    return _transition(conn, actor, ticket_id, "answer", "processing", "answered",
                       answer[:200], ", answer = ?, answered_at = ?", (answer, now()))


def follow_up(conn, actor, ticket_id, question):
    """学生对答复不满意可追问，工单退回处理中，追问次数 +1。"""
    ticket = _ticket_row(conn, ticket_id)
    _ensure_owner(ticket, actor)
    question = (question or "").strip()
    if len(question) < 2:
        raise ApiError("请说明还需要补充什么")
    ticket = _transition(conn, actor, ticket_id, "follow_up", "answered", "processing",
                         question[:200], ", follow_up_count = follow_up_count + 1, answered_at = NULL")
    return ticket


def close_ticket(conn, actor, ticket_id, rating, comment="", expected_status=None):
    ticket = _ticket_row(conn, ticket_id)
    _ensure_owner(ticket, actor)
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise ApiError("请给出 1-5 分的满意度评分")
    if not 1 <= rating <= 5:
        raise ApiError("满意度评分必须在 1-5 之间")
    if expected_status and ticket["status"] != expected_status:
        raise conflict("工单状态已变化，请刷新后重试", ticket["status"])
    return _transition(conn, actor, ticket_id, "close", "answered", "closed",
                       f"学生确认解决，评分 {rating}",
                       ", closed_at = ?, rating = ?, rating_comment = ?",
                       (now(), rating, (comment or "").strip()[:200]))


def cancel_ticket(conn, actor, ticket_id, reason=""):
    ticket = _ticket_row(conn, ticket_id)
    _ensure_owner(ticket, actor)
    if ticket["status"] not in ("pending", "processing"):
        raise conflict(
            "只能撤销待受理或处理中的工单，当前状态为「%s」"
            % TICKET_STATUS_LABEL[ticket["status"]], ticket["status"],
        )
    return _transition(conn, actor, ticket_id, "cancel", ticket["status"], "cancelled",
                       (reason or "学生主动撤销")[:200])


def ticket_to_kb(conn, actor, ticket_id):
    """把已答复工单沉淀为知识条目草稿（仍需走审核才能发布）。"""
    if actor["role"] != "staff":
        raise ApiError("只有事务管理员可以沉淀知识条目", code="forbidden", http_status=403)
    ticket = _ticket_row(conn, ticket_id)
    if ticket["status"] not in ("answered", "closed") or not ticket["answer"]:
        raise conflict("只有已答复的工单可以沉淀为知识条目", ticket["status"])
    existing = conn.execute(
        "SELECT id FROM kb_items WHERE question_patterns LIKE ?", (f"%{ticket['question'][:20]}%",)
    ).fetchone()
    if existing:
        raise ApiError("已存在相似知识条目，请直接编辑条目 %s" % existing["id"], code="duplicate")
    category_id = ticket["category_id"] or conn.execute(
        "SELECT id FROM categories ORDER BY sort LIMIT 1").fetchone()["id"]
    with tx(conn):
        conn.execute(
            """INSERT INTO kb_items (title, category_id, question_patterns, keywords, answer, steps,
                                     department, contact, source_note, status, version,
                                     created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, '', ?, '', ?, 'draft', 1, ?, ?, ?)""",
            (ticket["question"][:40], category_id, ticket["question"], ticket["question"][:20],
             ticket["answer"], ticket["staff_name"] or "", f"来源工单 {ticket['ticket_no']}",
             actor["id"], now(), now()),
        )
        item_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        _log_event(conn, "kb_events", "kb_item_id", item_id, actor["id"], "create", "", "draft",
                   f"由工单 {ticket['ticket_no']} 沉淀")
    return _kb_row(conn, item_id)
