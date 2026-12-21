"""Система контроля сроков и выполнения проектов (ТЗ №38)."""
import os

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from . import db, rules, views

csrf = CSRFProtect()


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
    app.jinja_env.globals.update(
        STATUS_LABELS=views.STATUS_LABELS, PROBLEMS=rules.PROBLEMS, PROJECT_SORTS=rules.PROJECT_SORTS,
        STAGE_STATES=rules.STAGE_STATES, STAGE_SORTS=rules.STAGE_SORTS,
    )
    app.register_blueprint(views.bp)
    return app
