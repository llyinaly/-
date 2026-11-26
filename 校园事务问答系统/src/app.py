"""应用入口：页面路由 + 蓝图注册。"""
import os

from flask import Flask, g, redirect, render_template, session

from api import api as api_bp
from db import get_conn, init_db


def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = os.environ.get("CAMPUS_QA_SECRET", "campus-qa-dev-secret-2026")
    app.json.ensure_ascii = False
    init_db()
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.teardown_request
    def _close_db(exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.get("/")
    def index():
        if not session.get("uid"):
            return redirect("/login")
        return render_template("index.html")

    @app.get("/login")
    def login_page():
        return render_template("login.html")

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
