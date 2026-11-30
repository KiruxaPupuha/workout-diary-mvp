#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

# Используем тот же Python, в который пользователь устанавливал requirements.txt.
if command -v python >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python)"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "Python не найден. Установите Python 3 и повторите запуск."
  read -r -p "Нажмите Enter для закрытия..."
  exit 1
fi

if ! "$PYTHON_BIN" -c "import fastapi, uvicorn, jwt" >/dev/null 2>&1; then
  echo "Устанавливаю зависимости проекта..."
  "$PYTHON_BIN" -m pip install -r requirements.txt
fi

port_is_busy() {
  "$PYTHON_BIN" - "$1" <<'PY'
import socket, sys
s = socket.socket()
s.settimeout(0.25)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
except OSError:
    raise SystemExit(1)
else:
    raise SystemExit(0)
finally:
    s.close()
PY
}

if port_is_busy 8001; then
  echo "Порт 8001 уже занят. Остановите старый сервер: в его окне Terminal нажмите Ctrl+C."
  read -r -p "Нажмите Enter для закрытия..."
  exit 1
fi

echo "Запускаю сайт и Python API на http://127.0.0.1:8001 ..."
echo "Визитка:    http://localhost:8001/"
echo "Приложение: http://localhost:8001/app/"
echo "API docs:   http://127.0.0.1:8001/docs"
echo "Health:     http://127.0.0.1:8001/health"
echo "Не закрывайте это окно Terminal. Для остановки нажмите Ctrl+C."
# Открываем браузер до запуска foreground-сервера.
open "http://localhost:8001/" 2>/dev/null || true
exec "$PYTHON_BIN" -m uvicorn app:app --host 127.0.0.1 --port 8001
