import sqlite3

import pytest


def add_project(db):
    cur = db.execute(
        "INSERT INTO projects (name, plan_start, plan_end) VALUES (?, ?, ?)",
        ("Учебный проект", "2026-03-01", "2026-03-31"),
    )
    return cur.lastrowid


def test_tables_created(db):
    names = {r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"projects", "stages", "baseline_projects", "baseline_stages"} <= names


def test_stage_requires_existing_project(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO stages (project_id, name, plan_start, plan_end) VALUES (?, ?, ?, ?)",
            (999, "Этап", "2026-03-01", "2026-03-05"),
        )


def test_end_before_start_rejected(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO projects (name, plan_start, plan_end) VALUES (?, ?, ?)",
            ("Проект", "2026-03-10", "2026-03-01"),
        )


def test_fact_end_requires_100_percent(db):
    pid = add_project(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO stages (project_id, name, plan_start, plan_end, fact_start, fact_end, progress)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pid, "Этап", "2026-03-01", "2026-03-05", "2026-03-01", "2026-03-04", 90),
        )


def test_baseline_is_immutable(db):
    pid = add_project(db)
    db.execute(
        "INSERT INTO baseline_projects (project_id, base_start, base_end, fixed_at) VALUES (?, ?, ?, ?)",
        (pid, "2026-03-01", "2026-03-31", "2026-03-01T09:00:00+00:00"),
    )
    with pytest.raises(sqlite3.IntegrityError, match="зафиксирован"):
        db.execute("UPDATE baseline_projects SET base_end = ? WHERE project_id = ?", ("2026-04-15", pid))
    # Повторная фиксация для того же проекта запрещена (UNIQUE).
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO baseline_projects (project_id, base_start, base_end, fixed_at) VALUES (?, ?, ?, ?)",
            (pid, "2026-03-01", "2026-03-31", "2026-03-02T09:00:00+00:00"),
        )


def test_registry_empty_state(app):
    resp = app.test_client().get("/projects")
    assert resp.status_code == 200
    assert "Проектов пока нет" in resp.get_data(as_text=True)
