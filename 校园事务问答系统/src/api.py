"""HTTP 接口层：只做鉴权、参数校验和响应包装，业务规则在 qa/workflow 中。"""
from datetime import datetime, timedelta

from flask import Blueprint, g, jsonify, request, session
from werkzeug.security import check_password_hash

import qa
import workflow
from db import get_conn, now
from workflow import ApiError

api = Blueprint("api", __name__)

STATUS_LABEL = workflow.TICKET_STATUS_LABEL


# ------------------------------------------------------------------ 基础

def get_db():
    if "db" not in g:
        g.db = get_conn()
    return g.db


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return dict(row) if row else None


def _public_user(user):
    return None if not user else {
        "id": user["id"], "username": user["username"],
        "display_name": user["display_name"], "role": user["role"],
        "department": user["department"],
        "role_label": {"student": "学生", "staff": "事务管理员", "expert": "业务审核员"}[user["role"]],
    }


def login_required(fn):
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            raise ApiError("请先登录", code="unauthorized", http_status=401)
        g.user = user
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


def role_required(*roles):
    def deco(fn):
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                raise ApiError("请先登录", code="unauthorized", http_status=401)
            if user["role"] not in roles:
                raise ApiError("当前账号无权执行该操作", code="forbidden", http_status=403)
            g.user = user
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def body():
    payload = request.get_json(silent=True)
    if payload is None:
        raise ApiError("请求体必须是 JSON")
    if not isinstance(payload, dict):
        raise ApiError("请求体必须是 JSON 对象")
    return payload


@api.errorhandler(ApiError)
def _api_error(err):
    return jsonify({"ok": False, "code": err.code, "message": err.message, **err.extra}), err.http_status


@api.app_errorhandler(404)
def _not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "code": "not_found", "message": "接口不存在"}), 404
    return err


# ------------------------------------------------------------------ 认证

@api.post("/login")
def login():
    data = body()
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    if not username or not password:
        raise ApiError("请输入账号和密码")
    user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        raise ApiError("账号或密码不正确", code="unauthorized", http_status=401)
    session.clear()
    session["uid"] = user["id"]
    return jsonify({"ok": True, "user": _public_user(dict(user))})


@api.post("/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@api.get("/me")
def me():
    return jsonify({"ok": True, "user": _public_user(current_user())})


# ------------------------------------------------------------------ 问答

@api.post("/ask")
@login_required
def ask():
    data = body()
    try:
        payload = qa.ask(get_db(), g.user["id"], data.get("question"),
                         category_id=data.get("category_id"))
    except qa.AskError as err:
        raise ApiError(str(err), code="validation")
    return jsonify(payload)


@api.post("/ask/feedback")
@login_required
def ask_feedback():
    data = body()
    if "helpful" not in data or "log_id" not in data:
        raise ApiError("缺少 log_id 或 helpful")
    try:
        return jsonify(qa.feedback(get_db(), g.user["id"], data["log_id"], bool(data["helpful"])))
    except qa.AskError as err:
        raise ApiError(str(err), code="not_found", http_status=404)


@api.get("/faq/hot")
def hot():
    return jsonify({"ok": True, "items": qa.hot_questions(get_db(), int(request.args.get("limit", 8)))})


# ------------------------------------------------------------------ 知识条目

@api.get("/kb/categories")
def categories():
    rows = get_db().execute("SELECT * FROM categories ORDER BY sort, id").fetchall()
    return jsonify({"ok": True, "items": [dict(r) for r in rows]})


@api.get("/kb/items")
@login_required
def kb_list():
    status = request.args.get("status") or None
    if g.user["role"] == "student":
        status = "published"
    rows = workflow.list_kb_items(
        get_db(), status=status, keyword=request.args.get("q"),
        category_id=request.args.get("category_id", type=int),
    )
    if g.user["role"] == "student":
        rows = [{k: v for k, v in r.items() if k != "created_by"} for r in rows]
    return jsonify({"ok": True, "items": rows})


@api.get("/kb/items/<int:item_id>")
@login_required
def kb_detail(item_id):
    item = workflow._kb_row(get_db(), item_id)
    if item["status"] != "published" and g.user["role"] == "student":
        raise ApiError("该条目未发布", code="forbidden", http_status=403)
    item["events"] = workflow.kb_events(get_db(), item_id) if g.user["role"] != "student" else []
    return jsonify({"ok": True, "item": item})


@api.post("/kb/items")
@role_required("staff", "expert")
def kb_create():
    return jsonify({"ok": True, "item": workflow.create_kb_item(get_db(), g.user, body())}), 201


@api.put("/kb/items/<int:item_id>")
@role_required("staff", "expert")
def kb_update(item_id):
    return jsonify({"ok": True, "item": workflow.update_kb_item(get_db(), g.user, item_id, body())})


@api.post("/kb/items/<int:item_id>/submit")
@role_required("staff", "expert")
def kb_submit(item_id):
    return jsonify({"ok": True, "item": workflow.submit_kb_item(get_db(), g.user, item_id)})


@api.post("/kb/items/<int:item_id>/review")
@role_required("expert")
def kb_review(item_id):
    data = body()
    return jsonify({"ok": True, "item": workflow.review_kb_item(
        get_db(), g.user, item_id, data.get("decision"), data.get("note", ""))})


@api.post("/kb/items/<int:item_id>/archive")
@role_required("staff", "expert")
def kb_archive(item_id):
    data = body()
    return jsonify({"ok": True, "item": workflow.archive_kb_item(
        get_db(), g.user, item_id, data.get("note", ""))})


@api.post("/kb/items/<int:item_id>/restore")
@role_required("staff", "expert")
def kb_restore(item_id):
    data = body()
    return jsonify({"ok": True, "item": workflow.restore_kb_item(
        get_db(), g.user, item_id, data.get("note", ""))})


# ------------------------------------------------------------------ 工单

@api.post("/tickets")
@role_required("student")
def ticket_create():
    data = body()
    return jsonify({"ok": True, "ticket": workflow.create_ticket(
        get_db(), g.user, data.get("question"),
        category_id=data.get("category_id"),
        priority=data.get("priority", "normal"),
        source_ask_id=data.get("source_ask_id"))}), 201


@api.get("/tickets")
@login_required
def ticket_list():
    return jsonify({"ok": True, "items": workflow.list_tickets(
        get_db(), g.user, status=request.args.get("status") or None,
        scope=request.args.get("scope", "auto"))})


@api.get("/tickets/<int:ticket_id>")
@login_required
def ticket_get(ticket_id):
    return jsonify({"ok": True, "ticket": workflow.ticket_detail(get_db(), g.user, ticket_id)})


@api.post("/tickets/<int:ticket_id>/accept")
@role_required("staff")
def ticket_accept(ticket_id):
    return jsonify({"ok": True, "ticket": workflow.accept_ticket(get_db(), g.user, ticket_id)})


@api.post("/tickets/<int:ticket_id>/answer")
@role_required("staff")
def ticket_answer(ticket_id):
    data = body()
    return jsonify({"ok": True, "ticket": workflow.answer_ticket(
        get_db(), g.user, ticket_id, data.get("answer"),
        expected_status=data.get("expected_status", "processing"))})


@api.post("/tickets/<int:ticket_id>/follow-up")
@role_required("student")
def ticket_follow_up(ticket_id):
    data = body()
    return jsonify({"ok": True, "ticket": workflow.follow_up(
        get_db(), g.user, ticket_id, data.get("question"))})


@api.post("/tickets/<int:ticket_id>/close")
@role_required("student")
def ticket_close(ticket_id):
    data = body()
    return jsonify({"ok": True, "ticket": workflow.close_ticket(
        get_db(), g.user, ticket_id, data.get("rating"),
        data.get("comment", ""), expected_status=data.get("expected_status"))})


@api.post("/tickets/<int:ticket_id>/cancel")
@role_required("student")
def ticket_cancel(ticket_id):
    data = body()
    return jsonify({"ok": True, "ticket": workflow.cancel_ticket(
        get_db(), g.user, ticket_id, data.get("reason", ""))})


@api.post("/tickets/<int:ticket_id>/to-kb")
@role_required("staff")
def ticket_to_kb(ticket_id):
    return jsonify({"ok": True, "item": workflow.ticket_to_kb(get_db(), g.user, ticket_id)})


# ------------------------------------------------------------------ 统计

@api.get("/stats/overview")
@role_required("staff", "expert")
def stats():
    conn = get_db()
    asks = conn.execute("SELECT COUNT(*) AS n FROM ask_logs").fetchone()["n"]
    hits = conn.execute("SELECT COUNT(*) AS n FROM ask_logs WHERE hit = 1").fetchone()["n"]
    helped = conn.execute("SELECT COUNT(*) AS n FROM ask_logs WHERE feedback = 1").fetchone()["n"]
    rated = conn.execute("SELECT COUNT(*) AS n FROM ask_logs WHERE feedback IS NOT NULL").fetchone()["n"]
    by_status = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM tickets GROUP BY status").fetchall()}
    avg_hours = conn.execute(
        """SELECT AVG((julianday(answered_at) - julianday(created_at)) * 24) AS h
           FROM tickets WHERE answered_at IS NOT NULL""").fetchone()["h"]
    avg_rating = conn.execute(
        "SELECT AVG(rating) AS r FROM tickets WHERE rating IS NOT NULL").fetchone()["r"]
    kb_by_status = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM kb_items GROUP BY status").fetchall()}
    top_cat = [dict(r) for r in conn.execute(
        """SELECT c.name, COUNT(*) AS n FROM ask_logs a
           JOIN kb_items k ON k.id = a.matched_item_id JOIN categories c ON c.id = k.category_id
           WHERE a.hit = 1 GROUP BY c.name ORDER BY n DESC LIMIT 6""").fetchall()]
    unmatched = [dict(r) for r in conn.execute(
        """SELECT question, COUNT(*) AS n FROM ask_logs WHERE hit = 0
           GROUP BY question ORDER BY n DESC, MAX(id) DESC LIMIT 8""").fetchall()]
    top_items = [dict(r) for r in conn.execute(
        """SELECT k.id, k.title, k.asked_count, c.name AS category_name FROM kb_items k
           JOIN categories c ON c.id = k.category_id
           WHERE k.status = 'published' ORDER BY k.asked_count DESC, k.view_count DESC LIMIT 8"""
    ).fetchall()]

    # 近 7 天提问与命中（按日期切分，缺失日期补 0）
    today = datetime.now().date()
    start = (today - timedelta(days=6)).isoformat()
    daily = {r["d"]: (r["n"], r["h"] or 0) for r in conn.execute(
        """SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS n, SUM(hit) AS h
           FROM ask_logs WHERE substr(created_at, 1, 10) >= ? GROUP BY d""", (start,)).fetchall()}
    trend = []
    for i in range(6, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        n, h = daily.get(d, (0, 0))
        trend.append({"date": d, "asks": n, "hits": h})

    return jsonify({"ok": True, "stats": {
        "asks": asks, "hits": hits,
        "hit_rate": round(hits / asks, 3) if asks else 0,
        "feedback_positive": helped, "feedback_total": rated,
        "feedback_rate": round(helped / rated, 3) if rated else 0,
        "tickets": {"total": sum(by_status.values()), "by_status": by_status},
        "avg_answer_hours": round(avg_hours, 1) if avg_hours is not None else None,
        "avg_rating": round(avg_rating, 2) if avg_rating is not None else None,
        "kb_by_status": kb_by_status,
        "top_categories": top_cat, "unmatched": unmatched, "top_items": top_items,
        "trend": trend,
    }})


@api.get("/health")
def health():
    return jsonify({"ok": True, "time": now()})
