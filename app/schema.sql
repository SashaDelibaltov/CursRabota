-- Схема БД системы контроля сроков проектов (ТЗ №38).
-- Даты хранятся как TEXT в формате ISO YYYY-MM-DD, границы включительно.
-- Бизнес-правила проверяет сервер; ограничения ниже — страховка на уровне БД.

DROP TRIGGER IF EXISTS baseline_projects_no_update;
DROP TRIGGER IF EXISTS baseline_stages_no_update;
DROP TABLE IF EXISTS plan_changes;
DROP TABLE IF EXISTS baseline_stages;
DROP TABLE IF EXISTS baseline_projects;
DROP TABLE IF EXISTS stages;
DROP TABLE IF EXISTS projects;

-- Проект: текущие плановые даты (их можно редактировать) и статус.
CREATE TABLE projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    plan_start  TEXT    NOT NULL,
    plan_end    TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'planned'
                CHECK (status IN ('planned', 'active', 'done', 'paused')),
    CHECK (plan_end >= plan_start)
);

-- Этап проекта: текущий план, факт и процент готовности.
CREATE TABLE stages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name        TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    plan_start  TEXT    NOT NULL,
    plan_end    TEXT    NOT NULL,
    fact_start  TEXT,
    fact_end    TEXT,
    progress    INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    CHECK (plan_end >= plan_start),
    CHECK (fact_end IS NULL OR (fact_start IS NOT NULL AND fact_end >= fact_start)),
    CHECK (fact_end IS NULL OR progress = 100)
);
CREATE INDEX idx_stages_project ON stages(project_id);

-- Базовый план проекта: исходные даты, зафиксированные один раз.
-- project_id UNIQUE — у проекта не больше одного базового плана.
CREATE TABLE baseline_projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    base_start  TEXT    NOT NULL,
    base_end    TEXT    NOT NULL,
    fixed_at    TEXT    NOT NULL  -- момент фиксации, ISO 8601 с часовым поясом (UTC)
);

-- Базовые даты этапов, снятые в момент фиксации.
CREATE TABLE baseline_stages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    baseline_id  INTEGER NOT NULL REFERENCES baseline_projects(id) ON DELETE CASCADE,
    stage_id     INTEGER NOT NULL UNIQUE REFERENCES stages(id) ON DELETE CASCADE,
    base_start   TEXT    NOT NULL,
    base_end     TEXT    NOT NULL
);

-- Журнал переносов текущих плановых дат проекта (stage_id IS NULL) или этапа.
-- Сдвиг в днях считается при выводе: new_date − old_date.
CREATE TABLE plan_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    stage_id    INTEGER REFERENCES stages(id) ON DELETE CASCADE,
    field       TEXT    NOT NULL CHECK (field IN ('plan_start', 'plan_end')),
    old_date    TEXT    NOT NULL,
    new_date    TEXT    NOT NULL,
    changed_at  TEXT    NOT NULL  -- момент изменения, ISO 8601 с часовым поясом (UTC)
);
CREATE INDEX idx_plan_changes_project ON plan_changes(project_id);

-- Базовый план после фиксации неизменен: запрещаем UPDATE на уровне БД.
CREATE TRIGGER baseline_projects_no_update
BEFORE UPDATE ON baseline_projects
BEGIN
    SELECT RAISE(ABORT, 'Базовый план зафиксирован и не может изменяться');
END;

CREATE TRIGGER baseline_stages_no_update
BEFORE UPDATE ON baseline_stages
BEGIN
    SELECT RAISE(ABORT, 'Базовый план зафиксирован и не может изменяться');
END;
