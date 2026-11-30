"""Расчёты, не зависящие от веб-фреймворка: сводка за период и проверка значений подхода."""

import sqlite3
from typing import Optional

SUMMARY_SQL = """
SELECT COUNT(DISTINCT w.id)                          AS workouts,
       COUNT(s.id)                                   AS sets,
       COALESCE(SUM(s.weight_kg * s.reps), 0)        AS volume_kg,
       COALESCE(SUM(s.duration_sec), 0)              AS duration_sec,
       COALESCE(SUM(s.distance_m), 0)                AS distance_m
FROM workouts w
LEFT JOIN exercises e ON e.workout_id = w.id
LEFT JOIN sets s ON s.exercise_id = e.id
WHERE w.user_id = ? AND w.workout_date BETWEEN ? AND ?
"""


def summary(conn: sqlite3.Connection, user_id: int, date_from: Optional[str], date_to: Optional[str]) -> dict:
    """Сводка по тренировкам пользователя за период (границы включительно, даты ГГГГ-ММ-ДД).

    Объём — сумма вес × повторения по подходам, где заданы оба значения.
    Для пустого периода возвращаются нули.
    """
    row = conn.execute(SUMMARY_SQL, (user_id, date_from or "0000-01-01", date_to or "9999-12-31")).fetchone()
    return {
        "workouts": row[0],
        "sets": row[1],
        "volume_kg": round(row[2], 2),
        "duration_sec": row[3],
        "distance_m": row[4],
    }


def has_value(reps, duration_sec, distance_m) -> bool:
    """Подход должен содержать хотя бы одно из значений: повторения, время или дистанцию."""
    return reps is not None or duration_sec is not None or distance_m is not None
