"""Сквозной сценарий и сценарии приёмки ТЗ через веб-интерфейс."""
from app import create_app


def create_project(client, **kw):
    data = {"name": "Учебный проект", "plan_start": "2026-03-01", "plan_end": "2026-03-31", "status": "active"}
    data.update(kw)
    return client.post("/projects/new", data=data)


def add_stage(client, project_id=1, **kw):
    data = {"name": "Этап", "plan_start": "2026-03-01", "plan_end": "2026-03-10",
            "fact_start": "", "fact_end": "", "progress": "0"}
    data.update(kw)
    return client.post(f"/projects/{project_id}/stages/new", data=data)


def test_end_to_end_baseline_and_deviation(client, db):
    assert create_project(client).status_code == 302
    add_stage(client, name="Анализ")
    client.post("/projects/1/baseline")
    # Перенос текущего плана на 15 число не меняет базовое окончание 10 числа.
    resp = client.post("/stages/1/edit", data={"name": "Анализ", "plan_start": "2026-03-01", "plan_end": "2026-03-15",
                                               "fact_start": "", "fact_end": "", "progress": "50"})
    assert resp.status_code == 302
    assert db.execute("SELECT base_end FROM baseline_stages WHERE stage_id = 1").fetchone()[0] == "2026-03-10"
    assert db.execute("SELECT plan_end FROM stages WHERE id = 1").fetchone()[0] == "2026-03-15"
    # Ввод факта: окончание 12-го при базовом 10-м даёт +2 дня.
    client.post("/stages/1/edit", data={"name": "Анализ", "plan_start": "2026-03-01", "plan_end": "2026-03-15",
                                        "fact_start": "2026-03-01", "fact_end": "2026-03-12", "progress": "100"})
    page = client.get("/projects/1").get_data(as_text=True)
    assert "+2 дн." in page


def test_deviation_plus_3_in_ui(app, client):
    app.config["TODAY"] = "2026-03-20"
    create_project(client)
    add_stage(client)
    client.post("/projects/1/baseline")
    client.post("/stages/1/edit", data={"name": "Этап", "plan_start": "2026-03-01", "plan_end": "2026-03-10",
                                        "fact_start": "2026-03-01", "fact_end": "2026-03-13", "progress": "100"})
    assert "+3 дн." in client.get("/projects/1").get_data(as_text=True)


def test_baseline_fixed_once(client, db):
    create_project(client)
    client.post("/projects/1/baseline")
    resp = client.post("/projects/1/baseline", follow_redirects=True)
    assert "уже зафиксирован" in resp.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) FROM baseline_projects").fetchone()[0] == 1


def test_progress_and_needs_completion(client):
    create_project(client)
    add_stage(client, name="А", progress="100")
    add_stage(client, name="Б", progress="40")
    page = client.get("/projects/1").get_data(as_text=True)
    assert "70.00%" in page
    assert "укажите фактическое окончание" in page
    assert "70.00" in client.get("/projects").get_data(as_text=True)


def test_bad_input_shows_error_and_keeps_data(client, db):
    create_project(client)
    add_stage(client, name="Верный", progress="30")
    resp = client.post("/stages/1/edit", data={"name": "Испорчен", "plan_start": "2026-03-01", "plan_end": "2026-03-10",
                                               "fact_start": "2026-03-01", "fact_end": "2026-03-05", "progress": "60"})
    assert resp.status_code == 200
    assert "только при готовности 100%" in resp.get_data(as_text=True)
    row = db.execute("SELECT name, progress, fact_end FROM stages WHERE id = 1").fetchone()
    assert tuple(row) == ("Верный", 30, None)
    # Даты проекта не могут «отрезать» существующий этап.
    resp = client.post("/projects/1/edit", data={"name": "П", "plan_start": "2026-03-05", "plan_end": "2026-03-31",
                                                 "status": "active"})
    assert "должны его охватывать" in resp.get_data(as_text=True)
    assert db.execute("SELECT plan_start FROM projects").fetchone()[0] == "2026-03-01"


def test_future_fact_date_rejected(client):
    create_project(client)
    resp = add_stage(client, fact_start="2026-03-13")
    assert "не может быть в будущем" in resp.get_data(as_text=True)


def test_risks_and_overdue(client):
    create_project(client)
    add_stage(client, name="Скоро срок", plan_end="2026-03-14", progress="50")
    add_stage(client, name="Опоздал", plan_end="2026-03-10", progress="50")
    page = client.get("/risks").get_data(as_text=True)
    risk_part, overdue_part = page.split("Просроченные этапы")
    assert "Скоро срок" in risk_part and "Опоздал" not in risk_part
    assert "Опоздал" in overdue_part
    # Дата анализа меняет результат.
    assert "Скоро срок" not in client.get("/risks?on=2026-03-01").get_data(as_text=True).split("Просроченные")[0]


def test_calendar_renders(client):
    assert "Проектов пока нет" in client.get("/calendar").get_data(as_text=True)
    create_project(client)
    add_stage(client, fact_start="2026-03-02")
    page = client.get("/calendar?project=1").get_data(as_text=True)
    assert 'class="bar plan"' in page and 'class="bar fact"' in page


def test_delete_requires_confirmation(client, db):
    create_project(client)
    assert "Подтвердите удаление" in client.get("/projects/1/delete").get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 1
    client.post("/projects/1/delete")
    assert db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0


def test_baseline_stage_cannot_be_deleted(client, db):
    create_project(client)
    add_stage(client)
    client.post("/projects/1/baseline")
    client.post("/stages/1/delete")
    assert db.execute("SELECT COUNT(*) FROM stages").fetchone()[0] == 1


def test_data_survives_restart(app, client):
    create_project(client)
    add_stage(client, progress="100")
    add_stage(client, progress="40")
    again = create_app({"TESTING": True, "DATABASE": app.config["DATABASE"], "TODAY": "2026-03-12"})
    assert "70.00" in again.test_client().get("/projects").get_data(as_text=True)


def test_csrf_enforced(tmp_path):
    from app.db import init_db
    app = create_app({"DATABASE": str(tmp_path / "c.sqlite")})
    with app.app_context():
        init_db()
    assert create_project(app.test_client()).status_code == 400
