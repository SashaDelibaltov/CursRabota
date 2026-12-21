"""Система контроля сроков и выполнения проектов (ТЗ №38)."""
import os

from flask import Flask, render_template
from flask_wtf.csrf import CSRFProtect

from . import db

csrf = CSRFProtect()

# Подписи статусов проекта для интерфейса (в БД хранятся коды).
STATUS_LABELS = {
    "planned": "Планируется",
    "active": "В работе",
    "paused": "Приостановлен",
    "done": "Завершён",
}


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.path.join(app.instance_path, "projects.sqlite"),
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)
    csrf.init_app(app)
    app.jinja_env.globals["STATUS_LABELS"] = STATUS_LABELS

    @app.route("/")
    def index():
        projects = db.get_db().execute(
            "SELECT id, name, plan_start, plan_end, status FROM projects ORDER BY plan_start"
        ).fetchall()
        return render_template("index.html", projects=projects)

    return app
