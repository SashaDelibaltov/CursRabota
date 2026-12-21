"""Маршруты: реестр проектов, этапы и базовый план, календарная шкала, риски."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import (
    Blueprint, abort, current_app, flash, redirect, render_template, request, url_for,
)

from . import rules
from .db import get_db

bp = Blueprint("main", __name__)

MOSCOW = ZoneInfo("Europe/Moscow")

# Подписи статусов проекта для интерфейса (в БД хранятся коды).
STATUS_LABELS = {
    "planned": "Планируется",
    "active": "В работе",
    "paused": "Приостановлен",
    "done": "Завершён",
}


# ---------- вспомогательные функции ----------

def today():
    """Сегодняшняя дата по Москве; в тестах подменяется настройкой TODAY."""
    fixed = current_app.config.get("TODAY")
    if fixed:
        return date.fromisoformat(fixed)
    return datetime.now(MOSCOW).date()


def analysis_date():
    """Дата анализа из параметра ?on=ГГГГ-ММ-ДД, по умолчанию сегодня."""
    try:
        return rules.parse_date(request.args.get("on")) or today()
    except ValueError:
        flash("Дата анализа указана неверно, использована сегодняшняя.", "error")
        return today()


def moscow_time(iso_value):
    """Момент с часовым поясом -> строка по Москве."""
    return datetime.fromisoformat(iso_value).astimezone(MOSCOW).strftime("%Y-%m-%d %H:%M (МСК)")


def iso(value):
    return value.isoformat() if value else None


def d(value):
    return date.fromisoformat(value) if value else None


def get_project(project_id):
    row = get_db().execute(
        "SELECT p.id, p.name, p.plan_start, p.plan_end, p.status,"
        " b.id AS baseline_id, b.base_start, b.base_end, b.fixed_at"
        " FROM projects p LEFT JOIN baseline_projects b ON b.project_id = p.id"
        " WHERE p.id = ?",
        (project_id,),
    ).fetchone()
    if row is None:
        abort(404)
    project = dict(row)
    for key in ("plan_start", "plan_end", "base_start", "base_end"):
        project[key] = d(project[key])
    return project


def load_stages(analysis, project_id=None):
    """Этапы с базовыми датами и рассчитанными показателями."""
    sql = (
        "SELECT s.id, s.project_id, p.name AS project_name, s.name, s.plan_start, s.plan_end,"
        " s.fact_start, s.fact_end, s.progress, bs.base_start, bs.base_end"
        " FROM stages s JOIN projects p ON p.id = s.project_id"
        " LEFT JOIN baseline_stages bs ON bs.stage_id = s.id"
    )
    params = ()
    if project_id is not None:
        sql += " WHERE s.project_id = ?"
        params = (project_id,)
    sql += " ORDER BY p.plan_start, p.id, s.plan_start, s.id"
    stages = []
    for row in get_db().execute(sql, params):
        s = dict(row)
        for key in ("plan_start", "plan_end", "fact_start", "fact_end", "base_start", "base_end"):
            s[key] = d(s[key])
        s["completed"] = rules.is_completed(s)
        s["deviation"] = rules.deviation_days(s["fact_end"], s["base_end"])
        s["overdue"] = None if s["completed"] else rules.overdue_days(s["plan_end"], analysis)
        s["risk"] = rules.is_at_risk(s, analysis)
        s["needs_completion"] = rules.needs_completion(s)
        stages.append(s)
    return stages


def stage_form_values(stage):
    """Значения полей формы этапа из записи БД."""
    return {
        "name": stage["name"],
        "plan_start": iso(stage["plan_start"]) or "",
        "plan_end": iso(stage["plan_end"]) or "",
        "fact_start": iso(stage["fact_start"]) or "",
        "fact_end": iso(stage["fact_end"]) or "",
        "progress": str(stage["progress"]),
    }


# ---------- реестр проектов ----------

@bp.route("/")
def index():
    analysis = analysis_date()
    projects = [dict(r) for r in get_db().execute(
        "SELECT p.id, p.name, p.plan_start, p.plan_end, p.status, b.base_end"
        " FROM projects p LEFT JOIN baseline_projects b ON b.project_id = p.id"
        " ORDER BY p.plan_start, p.id"
    )]
    by_project = {}
    for s in load_stages(analysis):
        by_project.setdefault(s["project_id"], []).append(s)
    for p in projects:
        stages = by_project.get(p["id"], [])
        p["stage_count"] = len(stages)
        p["progress"] = rules.project_progress(s["progress"] for s in stages)
        p["overdue_count"] = sum(1 for s in stages if s["overdue"])
        p["risk_count"] = sum(1 for s in stages if s["risk"])
    return render_template("index.html", projects=projects, analysis=analysis)


# ---------- проекты ----------

@bp.route("/projects/new", methods=["GET", "POST"])
def project_new():
    form, errors = {"status": "planned"}, {}
    if request.method == "POST":
        form = request.form
        data, errors = rules.validate_project(form, STATUS_LABELS)
        if not errors:
            db = get_db()
            cur = db.execute(
                "INSERT INTO projects (name, plan_start, plan_end, status) VALUES (?, ?, ?, ?)",
                (data["name"], iso(data["plan_start"]), iso(data["plan_end"]), data["status"]),
            )
            db.commit()
            flash("Проект создан.", "ok")
            return redirect(url_for("main.project_detail", project_id=cur.lastrowid))
    return render_template("project_form.html", form=form, errors=errors, project=None)


@bp.route("/projects/<int:project_id>")
def project_detail(project_id):
    analysis = analysis_date()
    project = get_project(project_id)
    stages = load_stages(analysis, project_id)
    progress = rules.project_progress(s["progress"] for s in stages)
    fixed_at = moscow_time(project["fixed_at"]) if project["fixed_at"] else None
    return render_template(
        "project.html", project=project, stages=stages, progress=progress,
        analysis=analysis, fixed_at=fixed_at,
    )


@bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
def project_edit(project_id):
    project = get_project(project_id)
    form = {
        "name": project["name"], "status": project["status"],
        "plan_start": iso(project["plan_start"]), "plan_end": iso(project["plan_end"]),
    }
    errors = {}
    if request.method == "POST":
        form = request.form
        db = get_db()
        ranges = [
            (d(r["plan_start"]), d(r["plan_end"]))
            for r in db.execute("SELECT plan_start, plan_end FROM stages WHERE project_id = ?", (project_id,))
        ]
        data, errors = rules.validate_project(form, STATUS_LABELS, ranges)
        if not errors:
            db.execute(
                "UPDATE projects SET name = ?, plan_start = ?, plan_end = ?, status = ? WHERE id = ?",
                (data["name"], iso(data["plan_start"]), iso(data["plan_end"]), data["status"], project_id),
            )
            db.commit()
            flash("Проект сохранён. Базовый план не изменился.", "ok")
            return redirect(url_for("main.project_detail", project_id=project_id))
    return render_template("project_form.html", form=form, errors=errors, project=project)


@bp.route("/projects/<int:project_id>/delete", methods=["GET", "POST"])
def project_delete(project_id):
    project = get_project(project_id)
    if request.method == "POST":
        db = get_db()
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        db.commit()
        flash(f"Проект «{project['name']}» удалён.", "ok")
        return redirect(url_for("main.index"))
    return render_template(
        "confirm_delete.html",
        what=f"проект «{project['name']}» вместе со всеми этапами и базовым планом",
        cancel_url=url_for("main.project_detail", project_id=project_id),
    )


@bp.route("/projects/<int:project_id>/baseline", methods=["POST"])
def baseline_fix(project_id):
    project = get_project(project_id)
    if project["baseline_id"] is not None:
        flash("Базовый план уже зафиксирован, повторная фиксация невозможна.", "error")
        return redirect(url_for("main.project_detail", project_id=project_id))
    db = get_db()
    fixed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = db.execute(
        "INSERT INTO baseline_projects (project_id, base_start, base_end, fixed_at) VALUES (?, ?, ?, ?)",
        (project_id, iso(project["plan_start"]), iso(project["plan_end"]), fixed_at),
    )
    db.execute(
        "INSERT INTO baseline_stages (baseline_id, stage_id, base_start, base_end)"
        " SELECT ?, id, plan_start, plan_end FROM stages WHERE project_id = ?",
        (cur.lastrowid, project_id),
    )
    db.commit()
    flash("Базовый план зафиксирован.", "ok")
    return redirect(url_for("main.project_detail", project_id=project_id))


# ---------- этапы ----------

def get_stage(stage_id):
    stages = [s for s in load_stages(today()) if s["id"] == stage_id]
    if not stages:
        abort(404)
    return stages[0]


def save_stage(project, form, stage_id=None):
    """Проверить и сохранить этап. Возвращает ошибки (пусто — сохранено)."""
    data, errors = rules.validate_stage(form, project["plan_start"], project["plan_end"], today())
    if errors:
        return errors
    values = (
        data["name"], iso(data["plan_start"]), iso(data["plan_end"]),
        iso(data["fact_start"]), iso(data["fact_end"]), data["progress"],
    )
    db = get_db()
    if stage_id is None:
        db.execute(
            "INSERT INTO stages (name, plan_start, plan_end, fact_start, fact_end, progress, project_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            values + (project["id"],),
        )
    else:
        db.execute(
            "UPDATE stages SET name = ?, plan_start = ?, plan_end = ?, fact_start = ?, fact_end = ?,"
            " progress = ? WHERE id = ?",
            values + (stage_id,),
        )
    db.commit()
    return {}


@bp.route("/projects/<int:project_id>/stages/new", methods=["GET", "POST"])
def stage_new(project_id):
    project = get_project(project_id)
    form = {
        "plan_start": iso(project["plan_start"]), "plan_end": iso(project["plan_end"]), "progress": "0",
    }
    errors = {}
    if request.method == "POST":
        form = request.form
        errors = save_stage(project, form)
        if not errors:
            flash("Этап добавлен.", "ok")
            return redirect(url_for("main.project_detail", project_id=project_id))
    return render_template("stage_form.html", form=form, errors=errors, project=project, stage=None)


@bp.route("/stages/<int:stage_id>/edit", methods=["GET", "POST"])
def stage_edit(stage_id):
    stage = get_stage(stage_id)
    project = get_project(stage["project_id"])
    form, errors = stage_form_values(stage), {}
    if request.method == "POST":
        form = request.form
        errors = save_stage(project, form, stage_id)
        if not errors:
            flash("Этап сохранён.", "ok")
            return redirect(url_for("main.project_detail", project_id=project["id"]))
    return render_template("stage_form.html", form=form, errors=errors, project=project, stage=stage)


@bp.route("/stages/<int:stage_id>/delete", methods=["GET", "POST"])
def stage_delete(stage_id):
    stage = get_stage(stage_id)
    back = url_for("main.project_detail", project_id=stage["project_id"])
    if stage["base_end"] is not None:
        flash("Этап входит в зафиксированный базовый план, его нельзя удалить.", "error")
        return redirect(back)
    if request.method == "POST":
        db = get_db()
        db.execute("DELETE FROM stages WHERE id = ?", (stage_id,))
        db.commit()
        flash(f"Этап «{stage['name']}» удалён.", "ok")
        return redirect(back)
    return render_template("confirm_delete.html", what=f"этап «{stage['name']}»", cancel_url=back)


# ---------- календарная шкала ----------

def bar(start, end, range_start, total_days):
    """Положение полосы на шкале в процентах (границы включительно)."""
    return {
        "left": round((start - range_start).days / total_days * 100, 3),
        "width": round(((end - start).days + 1) / total_days * 100, 3),
        "title": f"{start.isoformat()} — {end.isoformat()}",
    }


@bp.route("/calendar")
def calendar():
    analysis = analysis_date()
    project_id = request.args.get("project", type=int)
    all_projects = get_db().execute("SELECT id, name FROM projects ORDER BY plan_start, id").fetchall()
    projects = [get_project(p["id"]) for p in all_projects if project_id in (None, p["id"])]
    stages = load_stages(analysis, project_id)

    dates = [analysis]
    for p in projects:
        dates += [p["plan_start"], p["plan_end"]] + [x for x in (p["base_start"], p["base_end"]) if x]
    for s in stages:
        dates += [x for x in (s["plan_start"], s["plan_end"], s["base_start"], s["base_end"],
                              s["fact_start"], s["fact_end"]) if x]
    range_start, range_end = min(dates), max(dates)
    total = (range_end - range_start).days + 1

    rows = []
    for p in projects:
        rows.append({
            "kind": "project", "name": p["name"], "id": p["id"],
            "plan": bar(p["plan_start"], p["plan_end"], range_start, total),
            "base": bar(p["base_start"], p["base_end"], range_start, total) if p["base_end"] else None,
            "fact": None,
        })
        for s in (s for s in stages if s["project_id"] == p["id"]):
            fact = None
            if s["fact_start"]:
                # Незавершённый этап: факт от начала до даты анализа.
                fact_end = s["fact_end"] or max(s["fact_start"], analysis)
                fact = bar(s["fact_start"], fact_end, range_start, total)
            rows.append({
                "kind": "stage", "name": s["name"], "stage": s,
                "plan": bar(s["plan_start"], s["plan_end"], range_start, total),
                "base": bar(s["base_start"], s["base_end"], range_start, total) if s["base_end"] else None,
                "fact": fact,
            })

    months, m = [], range_start.replace(day=1)
    while m <= range_end:
        if m >= range_start:
            months.append({"label": m.strftime("%m.%Y"), "left": round((m - range_start).days / total * 100, 3)})
        m = (m + timedelta(days=32)).replace(day=1)

    today_left = round((analysis - range_start).days / total * 100, 3)
    return render_template(
        "calendar.html", rows=rows, months=months, today_left=today_left, analysis=analysis,
        all_projects=all_projects, project_id=project_id,
        range_start=range_start, range_end=range_end,
    )


# ---------- риски и просрочки ----------

@bp.route("/risks")
def risks():
    analysis = analysis_date()
    stages = load_stages(analysis)
    return render_template(
        "risks.html", analysis=analysis,
        risk=[s for s in stages if s["risk"]],
        overdue=sorted((s for s in stages if s["overdue"]), key=lambda s: -s["overdue"]),
        needs_completion=[s for s in stages if s["needs_completion"]],
        risk_days=rules.RISK_DAYS, risk_progress=rules.RISK_PROGRESS,
    )
