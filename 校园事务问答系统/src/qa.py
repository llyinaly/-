"""问答服务：风险兜底 -> 检索 -> 记录日志 -> 组织答案。"""
import matching
import safety
from db import now

HIT_THRESHOLD = 0.42   # BR-05：相似度低于该阈值视为未命中，引导转人工
MIN_QUESTION_LEN = 2


class AskError(ValueError):
    pass


def _answer_payload(item):
    return {
        "item_id": item["id"],
        "title": item["title"],
        "category": item["category_name"],
        "category_id": item["category_id"],
        "answer": item["answer"],
        "steps": item["steps"],
        "department": item["department"],
        "contact": item["contact"],
        "updated_at": item["updated_at"],
        "published_at": item["published_at"],
        "version": item["version"],
    }


def _suggestions(conn, limit=6):
    rows = conn.execute(
        """SELECT k.id, k.title FROM kb_items k
           WHERE k.status = 'published'
           ORDER BY k.asked_count DESC, k.view_count DESC, k.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def ask(conn, user_id, question, category_id=None):
    question = (question or "").strip()
    if len(question) < MIN_QUESTION_LEN:
        raise AskError("请把问题描述得再具体一些（至少 2 个字）")
    if len(question) > 500:
        raise AskError("问题过长，请精简到 500 字以内")

    safe = safety.check(question)
    ranked = [] if safe["triggered"] else matching.retrieve(
        conn, question, limit=4, category_id=category_id)
    best = ranked[0] if ranked and ranked[0][0] >= HIT_THRESHOLD else None
    score = ranked[0][0] if ranked else 0.0

    conn.execute(
        """INSERT INTO ask_logs (user_id, question, normalized, matched_item_id, score, hit, safety_label, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            user_id, question, matching.normalize(question),
            best[1]["id"] if best else None, score, 1 if best else 0,
            safe.get("label", ""), now(),
        ),
    )
    log_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    if best:
        conn.execute(
            "UPDATE kb_items SET asked_count = asked_count + 1, view_count = view_count + 1 WHERE id = ?",
            (best[1]["id"],),
        )

    payload = {
        "ok": True,
        "log_id": log_id,
        "hit": bool(best),
        "confidence": round(score, 2),
        "safety": safe,
        "answer": _answer_payload(best[1]) if best else None,
        "related": [{"id": it["id"], "title": it["title"], "category": it["category_name"]}
                    for s, it in ranked[1:4]],
        "need_ticket": (best is None) or safe["triggered"],
        "suggestions": [] if best else _suggestions(conn),
        "tips": "以上答复来自学校已发布的事务知识条目，最终以责任部门最新通知为准。"
                if best else "没有匹配到已发布的知识条目，可提交工单由事务老师人工答复。",
    }
    if safe["triggered"]:
        payload["tips"] = "该问题涉及安全风险，系统不作事务性答复，已引导你联系人工渠道。"
    return payload


def feedback(conn, user_id, log_id, helpful):
    row = conn.execute("SELECT * FROM ask_logs WHERE id = ?", (log_id,)).fetchone()
    if not row or row["user_id"] != user_id:
        raise AskError("问答记录不存在")
    conn.execute("UPDATE ask_logs SET feedback = ? WHERE id = ?", (1 if helpful else 0, log_id))
    return {"ok": True}


def hot_questions(conn, limit=8):
    """热门问题优先取真实提问的命中问题，无记录时回退到高频知识条目标题。"""
    rows = conn.execute(
        """SELECT question, COUNT(*) AS cnt FROM ask_logs
           WHERE created_at >= datetime('now', '-30 day')
           GROUP BY question ORDER BY cnt DESC, MAX(id) DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    if rows:
        return [{"question": r["question"], "count": r["cnt"]} for r in rows]
    rows = conn.execute(
        """SELECT title AS question, asked_count AS cnt FROM kb_items
           WHERE status = 'published' ORDER BY asked_count DESC, id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [{"question": r["question"], "count": r["cnt"]} for r in rows]
