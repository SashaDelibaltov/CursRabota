from datetime import date

from app import rules
from app.demo import seed
from app.views import load_stages

TODAY = date(2026, 3, 12)


def test_seed_is_idempotent_and_valid(app, db):
    with app.test_request_context():
        assert seed(TODAY) == 3
        assert seed(TODAY) == 0
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 3
        assert db.execute("SELECT COUNT(*) FROM stages").fetchone()[0] == 12
        assert db.execute("SELECT COUNT(*) FROM baseline_stages").fetchone()[0] == 12

        for p in db.execute("SELECT * FROM projects"):
            for s in db.execute("SELECT * FROM stages WHERE project_id = ?", (p["id"],)):
                form = {k: s[k] or "" for k in ("name", "plan_start", "plan_end", "fact_start", "fact_end")}
                _, errors = rules.validate_stage({**form, "progress": str(s["progress"])},
                                                 date.fromisoformat(p["plan_start"]),
                                                 date.fromisoformat(p["plan_end"]), TODAY)
                assert errors == {}, (s["name"], errors)

        stages = {s["name"]: s for s in load_stages(TODAY)}
    assert stages["Анализ требований"]["deviation"] == -2      # опережение
    assert stages["Дизайн"]["deviation"] == 3
    assert stages["Разработка API"]["overdue"] == 3            # просрочка
    assert stages["Прототип"]["plan_end"] > stages["Прототип"]["base_end"]  # перенос плана
    assert stages["Вёрстка"]["risk"] and stages["Анализ данных"]["risk"]
    assert stages["Сбор данных"]["needs_completion"]


def test_seed_keeps_existing_data(app, db):
    db.execute("INSERT INTO projects (name, plan_start, plan_end) VALUES ('Мой', '2026-01-01', '2026-01-02')")
    db.commit()
    with app.test_request_context():
        seed(TODAY)
    assert db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 4
