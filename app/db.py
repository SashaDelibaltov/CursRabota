"""Подключение к SQLite и инициализация схемы."""
import sqlite3

import click
from flask import current_app, g


def get_db():
    """Одно соединение на запрос; строки доступны по имени столбца."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))


@click.command("init-db")
@click.option("--yes", is_flag=True, help="Подтвердить удаление существующих данных.")
def init_db_command(yes):
    """Создать таблицы заново (все данные будут удалены)."""
    if not yes:
        click.confirm("Все данные в БД будут удалены. Продолжить?", abort=True)
    init_db()
    click.echo("База данных инициализирована.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    from .demo import seed_demo_command  # demo импортирует views, а те — db
    app.cli.add_command(seed_demo_command)
