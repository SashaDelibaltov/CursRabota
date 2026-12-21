from datetime import date
from decimal import Decimal

from app import rules

D = date.fromisoformat
TODAY = D("2026-03-12")


def stage_form(**kw):
    form = {"name": "Этап", "plan_start": "2026-03-01", "plan_end": "2026-03-10",
            "fact_start": "", "fact_end": "", "progress": "0"}
    form.update(kw)
    return form


def check(**kw):
    return rules.validate_stage(stage_form(**kw), D("2026-03-01"), D("2026-03-31"), TODAY)[1]


def test_deviation_plus_3_days():
    assert rules.deviation_days(D("2026-03-13"), D("2026-03-10")) == 3
    assert rules.deviation_days(D("2026-03-08"), D("2026-03-10")) == -2
    assert rules.deviation_days(None, D("2026-03-10")) is None


def test_overdue():
    assert rules.overdue_days(D("2026-03-10"), TODAY) == 2
    assert rules.overdue_days(D("2026-03-20"), TODAY) == 0


def test_progress():
    assert rules.project_progress([100, 40]) == Decimal("70.00")
    assert rules.project_progress([]) == Decimal("0.00")
    assert rules.project_progress([100, 0, 0]) == Decimal("33.33")


def test_risk_window():
    s = {"fact_end": None, "progress": 79, "plan_end": D("2026-03-15")}
    assert rules.is_at_risk(s, TODAY)  # через 3 дня — включительно
    assert not rules.is_at_risk({**s, "plan_end": D("2026-03-16")}, TODAY)
    assert not rules.is_at_risk({**s, "plan_end": D("2026-03-11")}, TODAY)  # уже просрочен
    assert not rules.is_at_risk({**s, "progress": 80}, TODAY)
    assert not rules.is_at_risk({**s, "fact_end": TODAY, "progress": 100}, TODAY)


def test_needs_completion():
    assert rules.needs_completion({"progress": 100, "fact_end": None})
    assert not rules.needs_completion({"progress": 100, "fact_end": TODAY})


def test_valid_stage_has_no_errors():
    assert check(fact_start="2026-03-01", fact_end="2026-03-12", progress="100") == {}


def test_stage_rules():
    assert "plan_end" in check(plan_end="2026-02-28")
    assert "plan_start" in check(plan_end="2026-04-02")  # за пределами проекта
    assert "progress" in check(progress="101")
    assert "progress" in check(progress="abc")
    assert "fact_start" in check(fact_start="2026-03-13")  # будущее
    assert "fact_end" in check(fact_start="2026-03-01", fact_end="2026-03-05", progress="90")
    assert "fact_end" in check(fact_end="2026-03-05", progress="100")  # без факт. начала
    assert "fact_end" in check(fact_start="2026-03-05", fact_end="2026-03-04", progress="100")
    assert "name" in check(name="  ")
    assert "plan_start" in check(plan_start="01.03.2026")


def test_project_must_cover_stages():
    form = {"name": "П", "plan_start": "2026-03-05", "plan_end": "2026-03-31", "status": "active"}
    _, errors = rules.validate_project(form, {"active": ""}, [(D("2026-03-01"), D("2026-03-10"))])
    assert "plan_start" in errors
    _, errors = rules.validate_project({**form, "status": "x"}, {"active": ""})
    assert "status" in errors
