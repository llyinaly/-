"""数据库连接与初始化。"""
import os
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "data" / "campus_qa.db"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def db_path() -> Path:
    return Path(os.environ.get("CAMPUS_QA_DB", str(DEFAULT_DB)))


def get_conn() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db():
    schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
    conn = get_conn()
    try:
        conn.executescript(schema)
    finally:
        conn.close()


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def get_user(conn, user_id):
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
