# CursRabota

Курсовая работа по программированию: «Разработка системы контроля сроков и выполнения проектов» (ТЗ №38).

Структура проекта и схема БД: [docs/structure-and-db.md](docs/structure-and-db.md).

## Установка и запуск

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # задайте SECRET_KEY
flask --app run init-db          # создать БД (удаляет существующие данные, спросит подтверждение)
python run.py                    # http://127.0.0.1:5000
```

## Тесты

```bash
pytest
```
