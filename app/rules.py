"""Бизнес-правила и расчёты ТЗ №38.

Функции здесь не обращаются к БД и к текущей дате сами: всё нужное передаётся
аргументами. Так правила проверяются сервером одинаково при любом вводе и
легко покрываются тестами.
"""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

# Риск: срок в ближайшие RISK_DAYS дней и готовность ниже RISK_PROGRESS.
RISK_DAYS = 3
RISK_PROGRESS = 80


def parse_date(value):
    """Строка ISO YYYY-MM-DD -> date; пустая строка -> None; иначе ValueError."""
    value = (value or "").strip()
    if not value:
        return None
    message = "Введите дату в формате ГГГГ-ММ-ДД"
    # fromisoformat принимает и «20260301», поэтому длину проверяем отдельно.
    if len(value) != 10:
        raise ValueError(message)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(message) from None


def _read_date(form, field, errors, required):
    try:
        value = parse_date(form.get(field))
    except ValueError as exc:
        errors[field] = str(exc)
        return None
    if value is None and required:
        errors[field] = "Обязательное поле"
    return value


def _read_name(form, errors):
    name = (form.get("name") or "").strip()
    if not name:
        errors["name"] = "Обязательное поле"
    elif len(name) > 200:
        errors["name"] = "Не длиннее 200 символов"
    return name


def validate_project(form, statuses, stage_ranges=()):
    """Проверить форму проекта.

    stage_ranges — пары (plan_start, plan_end) уже существующих этапов:
    новые даты проекта должны их охватывать.
    Возвращает (данные, ошибки по полям).
    """
    errors = {}
    name = _read_name(form, errors)
    start = _read_date(form, "plan_start", errors, required=True)
    end = _read_date(form, "plan_end", errors, required=True)
    status = form.get("status") or ""
    if status not in statuses:
        errors["status"] = "Выберите статус из списка"

    if start and end and end < start:
        errors["plan_end"] = "Окончание не может быть раньше начала"
    if start and end and "plan_end" not in errors:
        outside = [r for r in stage_ranges if r[0] < start or r[1] > end]
        if outside:
            first = min(r[0] for r in stage_ranges)
            last = max(r[1] for r in stage_ranges)
            errors["plan_start"] = (
                f"Этапы проекта занимают период {first.isoformat()} — {last.isoformat()}; "
                "даты проекта должны его охватывать"
            )

    data = {"name": name, "plan_start": start, "plan_end": end, "status": status}
    return data, errors


def validate_stage(form, project_start, project_end, today):
    """Проверить форму этапа по правилам ТЗ. Возвращает (данные, ошибки по полям)."""
    errors = {}
    name = _read_name(form, errors)
    plan_start = _read_date(form, "plan_start", errors, required=True)
    plan_end = _read_date(form, "plan_end", errors, required=True)
    fact_start = _read_date(form, "fact_start", errors, required=False)
    fact_end = _read_date(form, "fact_end", errors, required=False)

    progress = None
    raw = (form.get("progress") or "").strip()
    if not raw:
        errors["progress"] = "Обязательное поле"
    else:
        try:
            progress = int(raw)
        except ValueError:
            errors["progress"] = "Введите целое число от 0 до 100"
        else:
            if not 0 <= progress <= 100:
                errors["progress"] = "Готовность должна быть от 0 до 100%"

    if plan_start and plan_end:
        if plan_end < plan_start:
            errors["plan_end"] = "Окончание не может быть раньше начала"
        elif plan_start < project_start or plan_end > project_end:
            errors["plan_start"] = (
                f"Этап должен быть в пределах дат проекта "
                f"{project_start.isoformat()} — {project_end.isoformat()}"
            )

    if fact_start and fact_start > today:
        errors["fact_start"] = "Фактическая дата не может быть в будущем"
    if fact_end:
        if fact_end > today:
            errors["fact_end"] = "Фактическая дата не может быть в будущем"
        elif fact_start is None and "fact_start" not in errors:
            errors["fact_end"] = "Сначала укажите фактическое начало"
        elif fact_start and fact_end < fact_start:
            errors["fact_end"] = "Фактическое окончание не может быть раньше фактического начала"
        elif progress is not None and progress != 100:
            errors["fact_end"] = "Фактическое окончание можно указать только при готовности 100%"

    data = {
        "name": name,
        "plan_start": plan_start,
        "plan_end": plan_end,
        "fact_start": fact_start,
        "fact_end": fact_end,
        "progress": progress,
    }
    return data, errors


def is_completed(stage):
    """Этап завершён, если указано фактическое окончание."""
    return stage["fact_end"] is not None


def deviation_days(fact_end, base_end):
    """Отклонение завершённого этапа: факт. окончание − базовое окончание, дней.

    None, если этап не завершён или у него нет базовых дат.
    """
    if fact_end is None or base_end is None:
        return None
    return (fact_end - base_end).days


def overdue_days(plan_end, analysis_date):
    """Просрочка незавершённого этапа: max(0, дата анализа − текущий плановый срок)."""
    return max(0, (analysis_date - plan_end).days)


def is_at_risk(stage, analysis_date):
    """Незавершённый этап со сроком в ближайшие 3 дня и готовностью < 80%.

    «Ближайшие 3 дня» — плановое окончание от даты анализа до даты анализа + 3
    включительно. Уже просроченный этап относится к просрочкам, а не к риску.
    """
    if is_completed(stage):
        return False
    horizon = analysis_date + timedelta(days=RISK_DAYS)
    return analysis_date <= stage["plan_end"] <= horizon and stage["progress"] < RISK_PROGRESS


def needs_completion(stage):
    """Готовность 100%, но фактическое окончание не указано."""
    return stage["progress"] == 100 and stage["fact_end"] is None


def project_progress(progresses):
    """Среднее процентов этапов с равными весами, до двух знаков; без этапов 0."""
    progresses = list(progresses)
    if not progresses:
        return Decimal("0.00")
    avg = Decimal(sum(progresses)) / Decimal(len(progresses))
    return avg.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ---------- фильтры и сортировка ----------

# Ключи сортировки подобраны так, чтобы обычный sorted() давал нужный порядок.
PROJECT_SORTS = {
    "plan_start": ("плановому началу", lambda p: (p["plan_start"], p["id"])),
    "plan_end": ("плановому окончанию", lambda p: (p["plan_end"], p["id"])),
    "name": ("названию", lambda p: p["name"].lower()),
    "progress": ("прогрессу, по возрастанию", lambda p: p["progress"]),
    "overdue": ("числу просрочек, сначала больше", lambda p: -p["overdue_count"]),
}

PROBLEMS = {
    "overdue": ("есть просроченные этапы", lambda p: p["overdue_count"] > 0),
    "risk": ("есть этапы под риском", lambda p: p["risk_count"] > 0),
}


def filter_projects(projects, status="", problem="", date_from=None, date_to=None, sort="plan_start"):
    """Отбор проектов реестра. Период — пересечение текущего плана с [date_from; date_to]."""
    result = [
        p for p in projects
        if (not status or p["status"] == status)
        and (problem not in PROBLEMS or PROBLEMS[problem][1](p))
        and (date_from is None or p["plan_end"] >= date_from)
        and (date_to is None or p["plan_start"] <= date_to)
    ]
    return sorted(result, key=PROJECT_SORTS.get(sort, PROJECT_SORTS["plan_start"])[1])


STAGE_STATES = {
    "active": ("незавершённые", lambda s: not s["completed"]),
    "completed": ("завершённые", lambda s: s["completed"]),
    "overdue": ("просроченные", lambda s: bool(s["overdue"])),
    "risk": ("под риском", lambda s: s["risk"]),
    "needs": ("требуют завершения", lambda s: s["needs_completion"]),
}

STAGE_SORTS = {
    "plan_start": ("плановому началу", lambda s: (s["plan_start"], s["id"])),
    "plan_end": ("плановому окончанию", lambda s: (s["plan_end"], s["id"])),
    "progress": ("готовности, по возрастанию", lambda s: s["progress"]),
    "overdue": ("просрочке, сначала больше", lambda s: -(s["overdue"] or 0)),
    # Этапы без отклонения — в конце.
    "deviation": ("отклонению, сначала больше", lambda s: (s["deviation"] is None, -(s["deviation"] or 0))),
}


def filter_stages(stages, state="", sort="plan_start"):
    """Отбор этапов по состоянию и сортировка."""
    result = [s for s in stages if state not in STAGE_STATES or STAGE_STATES[state][1](s)]
    return sorted(result, key=STAGE_SORTS.get(sort, STAGE_SORTS["plan_start"])[1])


# ---------- CSV ----------

def csv_safe(value):
    """Защита текстовой ячейки от выполнения как формулы в табличном редакторе."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value
