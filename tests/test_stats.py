"""Тесты расчётов и схемы БД на чистом sqlite3 (FastAPI не нужен)."""
import sqlite3
import unittest
from pathlib import Path

import stats

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")


def make_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO users(username, salt, password_hash) VALUES ('ivan','s','h')")
    conn.execute("INSERT INTO users(username, salt, password_hash) VALUES ('olga','s','h')")
    return conn


def add_workout(conn, user, day, title="Т", kind="strength"):
    return conn.execute("INSERT INTO workouts(user_id, workout_date, title, workout_type) VALUES (?,?,?,?)",
                        (user, day, title, kind)).lastrowid


def add_exercise(conn, workout, name="Жим"):
    return conn.execute("INSERT INTO exercises(workout_id, name) VALUES (?,?)", (workout, name)).lastrowid


def add_set(conn, ex, n, **kw):
    cols = ["exercise_id", "set_number", *kw]
    conn.execute(f"INSERT INTO sets({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", (ex, n, *kw.values()))


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.c = make_db()
        w1 = add_workout(self.c, 1, "2026-11-20")
        ex = add_exercise(self.c, w1)
        add_set(self.c, ex, 1, weight_kg=60, reps=10)
        add_set(self.c, ex, 2, weight_kg=70, reps=8)
        add_set(self.c, ex, 3, weight_kg=80, reps=5)
        add_set(self.c, add_exercise(self.c, w1, "Отжимания"), 1, reps=12)
        add_workout(self.c, 1, "2026-11-23")
        w3 = add_workout(self.c, 1, "2026-11-25", "Бег", "cardio")
        add_set(self.c, add_exercise(self.c, w3, "Бег"), 1, duration_sec=1500, distance_m=5000)
        add_workout(self.c, 1, "2026-11-27")
        add_workout(self.c, 2, "2026-11-26", "Чужая")

    def test_month_summary(self):
        self.assertEqual(stats.summary(self.c, 1, "2026-11-01", "2026-11-30"),
                         {"workouts": 4, "sets": 5, "volume_kg": 1560.0, "duration_sec": 1500, "distance_m": 5000})

    def test_period_inclusive_bounds(self):
        r = stats.summary(self.c, 1, "2026-11-23", "2026-11-27")
        self.assertEqual((r["workouts"], r["sets"]), (3, 1))
        self.assertEqual(stats.summary(self.c, 1, "2026-11-20", "2026-11-20")["workouts"], 1)

    def test_empty_period_is_zero(self):
        self.assertEqual(stats.summary(self.c, 1, "2025-01-01", "2025-01-31"),
                         {"workouts": 0, "sets": 0, "volume_kg": 0, "duration_sec": 0, "distance_m": 0})

    def test_set_without_weight_not_in_volume(self):
        self.assertEqual(stats.summary(self.c, 1, "2026-11-20", "2026-11-20")["volume_kg"], 1560.0)

    def test_other_user_not_counted(self):
        self.assertEqual(stats.summary(self.c, 2, None, None)["workouts"], 1)

    def test_open_period(self):
        self.assertEqual(stats.summary(self.c, 1, None, None)["workouts"], 4)


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.c = make_db()
        w = add_workout(self.c, 1, "2026-11-20")
        self.ex = add_exercise(self.c, w)
        add_set(self.c, self.ex, 1, reps=5)

    def rejects(self, sql, args=()):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute(sql, args)

    def test_negative_weight(self):
        self.rejects("INSERT INTO sets(exercise_id,set_number,weight_kg,reps) VALUES (?,2,-5,3)", (self.ex,))

    def test_zero_reps(self):
        self.rejects("INSERT INTO sets(exercise_id,set_number,reps) VALUES (?,2,0)", (self.ex,))

    def test_duplicate_set_number(self):
        self.rejects("INSERT INTO sets(exercise_id,set_number,reps) VALUES (?,1,5)", (self.ex,))

    def test_set_without_values(self):
        self.rejects("INSERT INTO sets(exercise_id,set_number,weight_kg) VALUES (?,2,50)", (self.ex,))

    def test_blank_title(self):
        self.rejects("INSERT INTO workouts(user_id,workout_date,title) VALUES (1,'2026-11-28','   ')")

    def test_unknown_type(self):
        self.rejects("INSERT INTO workouts(user_id,workout_date,title,workout_type) VALUES (1,'2026-11-28','Йога','yoga')")

    def test_duplicate_username(self):
        self.rejects("INSERT INTO users(username,salt,password_hash) VALUES ('ivan','s','h')")

    def test_orphan_exercise(self):
        self.rejects("INSERT INTO exercises(workout_id,name) VALUES (999,'Присед')")

    def test_cascade_delete(self):
        self.c.execute("DELETE FROM workouts")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM exercises").fetchone()[0], 0)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM sets").fetchone()[0], 0)

    def test_schema_is_idempotent(self):
        self.c.executescript(SCHEMA)  # повторный запуск не должен падать


class HasValueTests(unittest.TestCase):
    def test_has_value(self):
        self.assertFalse(stats.has_value(None, None, None))
        self.assertTrue(stats.has_value(1, None, None))
        self.assertTrue(stats.has_value(None, 0, None))
        self.assertTrue(stats.has_value(None, None, 100))


if __name__ == "__main__":
    unittest.main()
