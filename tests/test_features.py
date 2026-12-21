"""Дополнительные функции: фильтры, CSV-экспорт, журнал переносов, дашборд, диаграмма Ганта."""
import csv
import io
from datetime import date

from app import rules
from app.demo import seed

from test_app import add_stage, create_project

TODAY = date(2026, 3, 12)


def read_csv(resp):
    text = resp.data.decode("utf-8")
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=";"))


def test_csv_safe():
    assert rules.csv_safe("=1+1") == "'=1+1"
    assert rules.csv_safe("@SUM(A1)") == "'@SUM(A1)"
    assert rules.csv_safe("-2") == "'-2"
    assert rules.csv_safe("Проект") == "Проект"
    assert rules.csv_safe(-2) == -2  # числа не трогаем


def test_filter_and_sort_projects():
    projects = [
        {"id": 1, "name": "Б", "status": "active", "plan_start": date(2026, 1, 1), "plan_end": date(2026, 1, 31),
         "progress": 50, "overdue_count": 0, "risk_count": 1},
        {"id": 2, "name": "а", "status": "done", "plan_start": date(2026, 3, 1), "plan_end": date(2026, 3, 31),
         "progress": 10, "overdue_count": 2, "risk_count": 0},
    ]
    ids = lambda ps: [p["id"] for p in ps]  # noqa: E731
    assert ids(rules.filter_projects(projects, status="done")) == [2]
    assert ids(rules.filter_projects(projects, problem="risk")) == [1]
    assert ids(rules.filter_projects(projects, problem="overdue")) == [2]
    # Период включительно: проект 1 заканчивается 31.01.
    assert ids(rules.filter_projects(projects, date_from=date(2026, 1, 31))) == [1, 2]
    assert ids(rules.filter_projects(projects, date_from=date(2026, 2, 1), date_to=date(2026, 2, 28))) == []
    assert ids(rules.filter_projects(projects, sort="name")) == [2, 1]
    assert ids(rules.filter_projects(projects, sort="progress")) == [2, 1]
    assert ids(rules.filter_projects(projects, sort="overdue")) == [2, 1]
    assert ids(rules.filter_projects(projects, sort="нет такого")) == [1, 2]


def test_filter_and_sort_stages(app, client):
    with app.test_request_context():
        seed(TODAY)
    page = client.get("/projects/2?state=overdue").get_data(as_text=True)
    assert "Разработка API" in page and "Публикация" not in page
    page = client.get("/projects/1?sort=deviation").get_data(as_text=True)
    assert page.index("Дизайн") < page.index("Анализ требований")  # +3 раньше −2
    assert "Нет этапов, подходящих под фильтр" in client.get("/projects/1?state=needs").get_data(as_text=True)


def test_registry_filters_and_csv(app, client):
    with app.test_request_context():
        seed(TODAY)
    page = client.get("/projects?problem=overdue").get_data(as_text=True)
    assert "мобильное приложение" in page and "сайт кафедры" not in page
    rows = read_csv(client.get("/export/projects.csv?problem=overdue&on=2026-03-12"))
    assert rows[0][0] == "Название"
    # «Сбор данных» в отчёте по практике: 100%, но без факт. окончания — тоже просрочка.
    assert [r[0] for r in rows[1:]] == ["Учебный проект: мобильное приложение", "Учебный проект: отчёт по практике"]
    assert rows[1][-1] == "2026-03-12"
    assert len(read_csv(client.get("/export/projects.csv"))) == 4
    resp = client.get("/projects?from=31.01.2026", follow_redirects=True)
    assert "фильтр не применён" in resp.get_data(as_text=True)


def test_csv_formula_protection(client):
    create_project(client, name="=HYPERLINK(\"x\")")
    rows = read_csv(client.get("/export/projects.csv"))
    assert rows[1][0] == "'=HYPERLINK(\"x\")"


def test_overdue_and_risk_csv(app, client):
    with app.test_request_context():
        seed(TODAY)
    overdue = read_csv(client.get("/export/overdue.csv?on=2026-03-12"))
    assert overdue[1][1] == "Разработка API" and overdue[1][3] == "3"
    risks = read_csv(client.get("/export/risks.csv?on=2026-03-12"))
    assert {r[1] for r in risks[1:]} == {"Вёрстка", "Анализ данных"}
    # Дата анализа меняет выборку.
    assert len(read_csv(client.get("/export/overdue.csv?on=2026-03-01"))) == 1


def test_plan_change_log(client, db):
    create_project(client)
    add_stage(client, name="Анализ")
    client.post("/stages/1/edit", data={"name": "Анализ", "plan_start": "2026-03-01", "plan_end": "2026-03-15",
                                        "fact_start": "", "fact_end": "", "progress": "0"})
    client.post("/projects/1/edit", data={"name": "Учебный проект", "plan_start": "2026-03-01",
                                          "plan_end": "2026-04-05", "status": "active"})
    # Сохранение без изменения дат в журнал не попадает.
    client.post("/stages/1/edit", data={"name": "Анализ 2", "plan_start": "2026-03-01", "plan_end": "2026-03-15",
                                        "fact_start": "", "fact_end": "", "progress": "10"})
    rows = db.execute("SELECT stage_id, field, old_date, new_date, changed_at FROM plan_changes ORDER BY id").fetchall()
    assert [tuple(r)[:4] for r in rows] == [
        (1, "plan_end", "2026-03-10", "2026-03-15"),
        (None, "plan_end", "2026-03-31", "2026-04-05"),
    ]
    assert rows[0]["changed_at"].endswith("+00:00")
    page = client.get("/projects/1").get_data(as_text=True)
    assert "Журнал переносов" in page and "+5 дн." in page and "(МСК)" in page


def test_rejected_edit_not_logged(client, db):
    create_project(client)
    add_stage(client)
    client.post("/stages/1/edit", data={"name": "Этап", "plan_start": "2026-03-01", "plan_end": "2026-05-01",
                                        "fact_start": "", "fact_end": "", "progress": "0"})
    assert db.execute("SELECT COUNT(*) FROM plan_changes").fetchone()[0] == 0


def test_dashboard(app, client):
    with app.test_request_context():
        seed(TODAY)
    page = client.get("/dashboard?on=2026-03-12").get_data(as_text=True)
    assert "просрочено этапов" in page
    # «Мобильное приложение»: по базовому плану к 12.03 должно быть 3 этапа, по текущему 2, завершён 1.
    assert "по базовому плану: 3 из 4" in page
    assert "по текущему плану: 2 из 4" in page
    assert "завершено фактически: 1 из 4" in page


def test_dashboard_empty(client):
    assert "Проектов пока нет" in client.get("/dashboard").get_data(as_text=True)


def test_gantt(app, client):
    with app.test_request_context():
        seed(TODAY)
    page = client.get("/calendar?on=2026-03-12").get_data(as_text=True)
    assert "Диаграмма Ганта" in page
    assert "перенос +10 дн." in page            # прототип перенесён
    assert 'class="done" style="width: 70%"' in page
    assert "gantt.js" in page and 'class="week"' in page


def test_seed_logs_plan_shift(app, db):
    with app.test_request_context():
        seed(TODAY)
    row = db.execute("SELECT old_date, new_date FROM plan_changes").fetchall()
    assert [tuple(r) for r in row] == [("2026-03-07", "2026-03-17")]


def test_home_page_links_sections(client):
    page = client.get("/").get_data(as_text=True)
    assert "Сроки под контролем" in page
    for url in ("/projects", "/dashboard", "/calendar", "/risks"):
        assert f'href="{url}"' in page
