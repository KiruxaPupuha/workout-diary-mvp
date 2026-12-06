-- Дневник тренировок: схема БД (SQLite). Даты хранятся как текст ГГГГ-ММ-ДД.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  username      TEXT NOT NULL UNIQUE,
  salt          TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS workouts (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  workout_date TEXT NOT NULL,
  title        TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 100),
  workout_type TEXT NOT NULL DEFAULT 'strength'
               CHECK (workout_type IN ('strength','cardio','home','other')),
  notes        TEXT,
  created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_workouts_user_date ON workouts(user_id, workout_date DESC);

CREATE TABLE IF NOT EXISTS exercises (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
  name       TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
  position   INTEGER NOT NULL DEFAULT 1 CHECK (position >= 1),
  notes      TEXT
);

CREATE TABLE IF NOT EXISTS sets (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  exercise_id  INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE,
  set_number   INTEGER NOT NULL CHECK (set_number >= 1),
  weight_kg    REAL    CHECK (weight_kg IS NULL OR weight_kg >= 0),
  reps         INTEGER CHECK (reps IS NULL OR reps >= 1),
  duration_sec INTEGER CHECK (duration_sec IS NULL OR duration_sec >= 0),
  distance_m   INTEGER CHECK (distance_m IS NULL OR distance_m >= 0),
  UNIQUE (exercise_id, set_number),
  CHECK (reps IS NOT NULL OR duration_sec IS NOT NULL OR distance_m IS NOT NULL)
);

-- Дополнительные истории этапа 1: шаблоны и напоминания.
CREATE TABLE IF NOT EXISTS templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 100),
  workout_type TEXT NOT NULL DEFAULT 'strength' CHECK (workout_type IN ('strength','cardio','home','other')),
  notes TEXT NOT NULL DEFAULT '',
  exercises_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_templates_user ON templates(user_id);

CREATE TABLE IF NOT EXISTS reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  remind_at TEXT NOT NULL,
  message TEXT NOT NULL CHECK (length(trim(message)) BETWEEN 1 AND 200),
  notified INTEGER NOT NULL DEFAULT 0 CHECK (notified IN (0,1)),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_reminders_user_time ON reminders(user_id, remind_at);
