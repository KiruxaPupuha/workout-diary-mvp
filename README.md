# Дневник тренировок — MVP (серверная часть)

Python + FastAPI + SQLite + JWT. Пользователь регистрируется, создаёт тренировки, добавляет упражнения и подходы (вес, повторения, время, дистанция), смотрит историю с фильтрами и сводку за период.

## Состав репозитория

- `app.py` — серверная часть (API); `stats.py` — расчёт сводки и проверка значений подхода;
- `schema.sql` — схема БД (4 таблицы, ограничения, каскадное удаление);
- `check_schema.py` — скрипт проверки схемы на sqlite3;
- `tests/` — автотесты (`test_stats.py` — БД и расчёты, `test_api.py` — API);
- `Dockerfile`, `compose.yaml` — запуск в контейнере.

## Запуск без Docker

```
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

База создаётся автоматически в `data/workouts.db`. Документация и ручная проверка: http://127.0.0.1:8000/docs

Ключ подписи токенов задаётся переменной `SECRET_KEY` (не короче 32 символов). Если её нет, при каждом запуске генерируется случайный ключ, и токены перестают действовать после перезапуска.

## Запуск в Docker

```
cp .env.example .env        # впишите свой SECRET_KEY
docker compose up --build -d
docker compose ps           # статус должен стать healthy
```

## Тесты

```
python -m pytest -v
```

## Основные адреса

| Метод и адрес | Назначение | Доступ |
| --- | --- | --- |
| GET /health | Проверка API и БД | открытый |
| POST /auth/register, /auth/login | Регистрация и вход (JWT) | открытый |
| GET, POST /workouts | Список (from, to, type, limit, offset) и создание тренировок | JWT |
| GET, PATCH, DELETE /workouts/{id} | Тренировка с упражнениями и подходами, изменение, удаление | JWT |
| POST /workouts/{id}/exercises | Добавить упражнение | JWT |
| PATCH, DELETE /exercises/{id} | Изменить, удалить упражнение | JWT |
| POST /exercises/{id}/sets | Записать подход | JWT |
| PATCH, DELETE /sets/{id} | Изменить, удалить подход | JWT |
| GET /stats | Сводка за период (from, to) | JWT |

Пример (токен берётся из ответа `/auth/login`):

```
curl -X POST http://127.0.0.1:8000/workouts \
  -H "Authorization: Bearer <токен>" -H "content-type: application/json" \
  -d '{"workout_date": "2026-11-20", "title": "Грудь и трицепс", "workout_type": "strength"}'
```
