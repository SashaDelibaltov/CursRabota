"""Быстрый запуск одной командой: python start.py (Windows: py start.py).

Создаёт .venv и ставит зависимости, создаёт .env со случайным SECRET_KEY,
при первом запуске создаёт БД и загружает демо-данные, затем запускает сервер
и открывает браузер. Существующие .env и БД не трогает.
"""
import secrets
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
ENV_FILE = ROOT / ".env"
DB_FILE = ROOT / "instance" / "projects.sqlite"
URL = "http://127.0.0.1:5000"


def run(*args):
    print("→", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], cwd=ROOT, check=True)


def main():
    if sys.version_info < (3, 11):
        sys.exit("Нужен Python 3.11 или новее.")
    if not PYTHON.exists():
        print("Создаю виртуальное окружение .venv")
        venv.create(VENV, with_pip=True)
    run(PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt")

    if not ENV_FILE.exists():
        ENV_FILE.write_text(f"SECRET_KEY={secrets.token_hex(32)}\n", encoding="utf-8")
        print("Создан .env со случайным SECRET_KEY")

    # БД создаётся только если её нет: init-db удаляет данные, поэтому существующую не трогаем.
    if not DB_FILE.exists():
        run(PYTHON, "-m", "flask", "--app", "run", "init-db", "--yes")
        run(PYTHON, "-m", "flask", "--app", "run", "seed-demo")

    print(f"\nПриложение: {URL}  (остановить: Ctrl+C)\n", flush=True)
    # Браузер открывает дочерний процесс через секунду, когда сервер уже слушает порт.
    subprocess.Popen([str(PYTHON), "-c", f"import time, webbrowser; time.sleep(1.5); webbrowser.open({URL!r})"])
    try:
        run(PYTHON, "run.py")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Ошибка на шаге: {' '.join(exc.cmd)}")
