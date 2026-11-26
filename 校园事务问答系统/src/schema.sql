-- 校园事务问答系统 数据库结构（SQLite）
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('student', 'staff', 'expert')),
    department    TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    code  TEXT NOT NULL UNIQUE,
    name  TEXT NOT NULL,
    sort  INTEGER NOT NULL DEFAULT 0
);

-- 知识条目：草稿 -> 待审核 -> 已发布 -> 已下线
CREATE TABLE IF NOT EXISTS kb_items (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT NOT NULL,
    category_id       INTEGER NOT NULL REFERENCES categories(id),
    question_patterns TEXT NOT NULL DEFAULT '',
    keywords          TEXT NOT NULL DEFAULT '',
    answer            TEXT NOT NULL,
    steps             TEXT NOT NULL DEFAULT '',
    department        TEXT NOT NULL DEFAULT '',
    contact           TEXT NOT NULL DEFAULT '',
    source_note       TEXT NOT NULL DEFAULT '',
    status            TEXT NOT NULL DEFAULT 'draft'
                      CHECK (status IN ('draft', 'pending_review', 'published', 'archived')),
    version           INTEGER NOT NULL DEFAULT 1,
    created_by        INTEGER NOT NULL REFERENCES users(id),
    reviewed_by       INTEGER REFERENCES users(id),
    review_note       TEXT NOT NULL DEFAULT '',
    published_at      TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    view_count        INTEGER NOT NULL DEFAULT 0,
    asked_count       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS kb_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_item_id  INTEGER NOT NULL REFERENCES kb_items(id),
    actor_id    INTEGER NOT NULL REFERENCES users(id),
    action      TEXT NOT NULL,
    from_status TEXT NOT NULL,
    to_status   TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ask_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    question        TEXT NOT NULL,
    normalized      TEXT NOT NULL,
    matched_item_id INTEGER REFERENCES kb_items(id),
    score           REAL NOT NULL DEFAULT 0,
    hit             INTEGER NOT NULL DEFAULT 0,
    safety_label    TEXT NOT NULL DEFAULT '',
    feedback        INTEGER,
    created_at      TEXT NOT NULL
);

-- 工单：待受理 -> 处理中 -> 已答复 -> 已关闭；学生可撤销；已答复可追问退回处理中
CREATE TABLE IF NOT EXISTS tickets (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_no      TEXT NOT NULL UNIQUE,
    student_id     INTEGER NOT NULL REFERENCES users(id),
    question       TEXT NOT NULL,
    category_id    INTEGER REFERENCES categories(id),
    priority       TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal', 'urgent')),
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'processing', 'answered', 'closed', 'cancelled')),
    assigned_staff_id INTEGER REFERENCES users(id),
    answer         TEXT,
    answered_at    TEXT,
    closed_at      TEXT,
    rating         INTEGER,
    rating_comment TEXT,
    source_ask_id  INTEGER REFERENCES ask_logs(id),
    follow_up_count INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ticket_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id   INTEGER NOT NULL REFERENCES tickets(id),
    actor_id    INTEGER NOT NULL REFERENCES users(id),
    action      TEXT NOT NULL,
    from_status TEXT NOT NULL,
    to_status   TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_kb_status ON kb_items(status);
CREATE INDEX IF NOT EXISTS idx_kb_category ON kb_items(category_id);
CREATE INDEX IF NOT EXISTS idx_ticket_student ON tickets(student_id);
CREATE INDEX IF NOT EXISTS idx_ticket_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_ask_user ON ask_logs(user_id);
