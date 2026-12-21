"""Демонстрационные данные: flask --app run seed-demo.

Все проекты вымышленные и помечены как учебные. Даты отсчитываются от сегодняшнего
дня, чтобы на демонстрации были видны опережение, просрочка, перенос плана и риск.
Повторный запуск не создаёт дублей: проект с тем же названием пропускается.
Существующие данные команда не удаляет и не меняет.
"""
from datetime import datetime, timedelta, timezone

import click

from .db import get_db
from .views import today

# (название, статус, начало, окончание, этапы); смещения в днях от сегодня.
# Этап: (название, план. начало, план. окончание, факт. начало, факт. окончание, готовность,
#        новое план. окончание после фиксации базового плана или None).
DEMO = [
    ("Учебный проект: сайт кафедры", "active", -40, 20, [
        ("Анализ требований", -40, -30, -40, -32, 100, None),   # опережение на 2 дня
        ("Дизайн", -29, -15, -29, -12, 100, None),              # отклонение +3 дня
        ("Вёрстка", -14, 2, -14, None, 50, None),               # риск: срок через 2 дня
        ("Тестирование", 3, 20, None, None, 0, None),
    ]),
    ("Учебный проект: мобильное приложение", "active", -30, 30, [
        ("Сбор требований", -30, -20, -30, -20, 100, None),     # точно в срок
        ("Прототип", -19, -5, -19, None, 70, 5),                # перенос плана на +10 дней
        ("Разработка API", -10, -3, -10, None, 40, None),       # просрочка 3 дня
        ("Публикация", 6, 30, None, None, 0, None),
    ]),
    ("Учебный проект: отчёт по практике", "active", -10, 25, [
        ("Сбор данных", -10, -1, -10, None, 100, None),         # 100% без факт. окончания
        ("Анализ данных", 0, 3, 0, None, 20, None),             # риск: срок через 3 дня
        ("Оформление", 4, 20, None, None, 0, None),
        ("Защита", 21, 25, None, None, 0, None),
    ]),
]


def seed(base):
    """Создать недостающие демо-проекты. Возвращает число созданных проектов."""
    db = get_db()

    def day(offset):
        return None if offset is None else (base + timedelta(days=offset)).isoformat()

    created = 0
    for name, status, start, end, stages in DEMO:
        if db.execute("SELECT 1 FROM projects WHERE name = ?", (name,)).fetchone():
            continue
        pid = db.execute(
            "INSERT INTO projects (name, plan_start, plan_end, status) VALUES (?, ?, ?, ?)",
            (name, day(start), day(end), status),
        ).lastrowid
        ids = [
            db.execute(
                "INSERT INTO stages (project_id, name, plan_start, plan_end, fact_start, fact_end, progress)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pid, s[0], day(s[1]), day(s[2]), day(s[3]), day(s[4]), s[5]),
            ).lastrowid
            for s in stages
        ]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        bid = db.execute(
            "INSERT INTO baseline_projects (project_id, base_start, base_end, fixed_at) VALUES (?, ?, ?, ?)",
            (pid, day(start), day(end), now),
        ).lastrowid
        db.execute(
            "INSERT INTO baseline_stages (baseline_id, stage_id, base_start, base_end)"
            " SELECT ?, id, plan_start, plan_end FROM stages WHERE project_id = ?",
            (bid, pid),
        )
        for sid, s in zip(ids, stages):
            if s[6] is not None:
                db.execute("UPDATE stages SET plan_end = ? WHERE id = ?", (day(s[6]), sid))
                db.execute(
                    "INSERT INTO plan_changes (project_id, stage_id, field, old_date, new_date, changed_at)"
                    " VALUES (?, ?, 'plan_end', ?, ?, ?)",
                    (pid, sid, day(s[2]), day(s[6]), now),
                )
        created += 1
    db.commit()
    return created


@click.command("seed-demo")
def seed_demo_command():
    """Загрузить учебные демо-данные (повторный запуск не создаёт дублей)."""
    created = seed(today())
    click.echo(f"Создано демо-проектов: {created} (уже были: {len(DEMO) - created}).")
