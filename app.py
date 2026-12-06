"""Дневник тренировок: MVP серверной части (FastAPI + SQLite + JWT)."""

import hashlib
import json
import hmac
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal, Optional

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, StringConstraints, model_validator

import stats

DB_PATH = os.getenv("DB_PATH", "data/workouts.db")
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)  # без SECRET_KEY токены живут до перезапуска
TOKEN_TTL_MIN = 30
SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")

WorkoutType = Literal["strength", "cardio", "home", "other"]


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@asynccontextmanager
async def lifespan(_: FastAPI):
    conn = connect()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
    yield


app = FastAPI(title="Workout Diary MVP", version="0.1.0", lifespan=lifespan)

# CORS нужен браузерному клиенту из docs/app и GitHub Pages.
# В .env задайте CORS_ORIGINS через запятую, без завершающего слеша.
_default_origins = "http://127.0.0.1:8001,http://localhost:8001,http://127.0.0.1:5500,http://localhost:5500"
cors_origins = [origin.strip().rstrip("/") for origin in os.getenv("CORS_ORIGINS", _default_origins).split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
bearer = HTTPBearer(auto_error=False)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    """Оставляем только поле, текст и тип ошибки: введённое значение (например, пароль) не возвращаем."""
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


def get_db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


# ---------- схемы запросов ----------

class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


def _require_fields(model: BaseModel) -> BaseModel:
    if not model.model_fields_set:
        raise ValueError("Нужно передать хотя бы одно поле")
    return model


class WorkoutIn(BaseModel):
    workout_date: date
    title: Title
    workout_type: WorkoutType = "strength"
    notes: Notes = ""


class WorkoutPatch(BaseModel):
    workout_date: Optional[date] = None
    title: Optional[Title] = None
    workout_type: Optional[WorkoutType] = None
    notes: Optional[Notes] = None

    @model_validator(mode="after")
    def check_fields(self):
        _require_fields(self)
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"Поле {field} не может быть null")
        return self


class ExerciseIn(BaseModel):
    name: Title
    notes: Notes = ""


class ExercisePatch(BaseModel):
    name: Optional[Title] = None
    notes: Optional[Notes] = None

    @model_validator(mode="after")
    def check_fields(self):
        _require_fields(self)
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"Поле {field} не может быть null")
        return self


class SetIn(BaseModel):
    weight_kg: Optional[float] = Field(default=None, ge=0, le=2000)
    reps: Optional[int] = Field(default=None, ge=1, le=10000)
    duration_sec: Optional[int] = Field(default=None, ge=0, le=86400)
    distance_m: Optional[int] = Field(default=None, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def check_values(self):
        if not stats.has_value(self.reps, self.duration_sec, self.distance_m):
            raise ValueError("Укажите повторения, время или дистанцию")
        return self


class ReminderIn(BaseModel):
    remind_at: datetime
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

    @model_validator(mode="after")
    def normalize_time(self):
        if self.remind_at.tzinfo is None:
            raise ValueError("Укажите дату и время с часовым поясом")
        return self


class SetPatch(BaseModel):
    weight_kg: Optional[float] = Field(default=None, ge=0, le=2000)
    reps: Optional[int] = Field(default=None, ge=1, le=10000)
    duration_sec: Optional[int] = Field(default=None, ge=0, le=86400)
    distance_m: Optional[int] = Field(default=None, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def check_fields(self):
        return _require_fields(self)


# ---------- пароли и токены ----------

def hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


DUMMY_SALT = secrets.token_bytes(16)


def make_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_TTL_MIN)
    return jwt.encode({"sub": str(user_id), "exp": exp}, SECRET_KEY, algorithm="HS256")


def current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    conn: sqlite3.Connection = Depends(get_db),
) -> sqlite3.Row:
    unauthorized = HTTPException(401, "Нужен действующий токен", headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise unauthorized
    return user


# ---------- доступ к своим записям (чужая запись = 404) ----------

def own_workout(conn: sqlite3.Connection, user_id: int, workout_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM workouts WHERE id = ? AND user_id = ?", (workout_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Тренировка не найдена")
    return row


def own_exercise(conn: sqlite3.Connection, user_id: int, exercise_id: int) -> sqlite3.Row:
    row = conn.execute(
        """SELECT e.* FROM exercises e JOIN workouts w ON w.id = e.workout_id
           WHERE e.id = ? AND w.user_id = ?""",
        (exercise_id, user_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Упражнение не найдено")
    return row


def own_set(conn: sqlite3.Connection, user_id: int, set_id: int) -> sqlite3.Row:
    row = conn.execute(
        """SELECT s.* FROM sets s
           JOIN exercises e ON e.id = s.exercise_id
           JOIN workouts w ON w.id = e.workout_id
           WHERE s.id = ? AND w.user_id = ?""",
        (set_id, user_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Подход не найден")
    return row


def check_not_future(day: date) -> None:
    if day > date.today():
        raise HTTPException(422, "Дата тренировки не может быть в будущем")


def workout_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "workout_date": row["workout_date"],
        "title": row["title"],
        "workout_type": row["workout_type"],
        "notes": row["notes"] or "",
    }


def exercise_dict(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "workout_id": row["workout_id"], "name": row["name"],
            "position": row["position"], "notes": row["notes"] or ""}


def set_dict(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "exercise_id": row["exercise_id"], "set_number": row["set_number"],
            "weight_kg": row["weight_kg"], "reps": row["reps"],
            "duration_sec": row["duration_sec"], "distance_m": row["distance_m"]}


def workout_full(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    data = workout_dict(row)
    exercises = conn.execute(
        "SELECT * FROM exercises WHERE workout_id = ? ORDER BY position, id", (row["id"],)
    ).fetchall()
    data["exercises"] = []
    for ex in exercises:
        item = exercise_dict(ex)
        sets = conn.execute("SELECT * FROM sets WHERE exercise_id = ? ORDER BY set_number", (ex["id"],)).fetchall()
        item["sets"] = [set_dict(s) for s in sets]
        data["exercises"].append(item)
    return data


def check_period(date_from: Optional[date], date_to: Optional[date]) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Дата начала не может быть позже даты конца")


# ---------- служебное ----------

@app.get("/health")
def health(conn: sqlite3.Connection = Depends(get_db)):
    conn.execute("SELECT 1")
    return {"status": "ok", "db": "ok"}


# ---------- аутентификация ----------

@app.post("/auth/register", status_code=201)
def register(body: Credentials, conn: sqlite3.Connection = Depends(get_db)):
    salt = secrets.token_bytes(16)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, salt, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (body.username, salt.hex(), hash_password(body.password, salt), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Такой логин уже занят")
    return {"id": cur.lastrowid, "username": body.username}


@app.post("/auth/login")
def login(body: Credentials, conn: sqlite3.Connection = Depends(get_db)):
    user = conn.execute("SELECT * FROM users WHERE username = ?", (body.username,)).fetchone()
    if user is None:
        hash_password(body.password, DUMMY_SALT)  # то же время ответа, что и при неверном пароле
        raise HTTPException(401, "Неверный логин или пароль")
    candidate = hash_password(body.password, bytes.fromhex(user["salt"]))
    if not hmac.compare_digest(candidate, user["password_hash"]):
        raise HTTPException(401, "Неверный логин или пароль")
    return {"access_token": make_token(user["id"]), "token_type": "bearer", "expires_in": TOKEN_TTL_MIN * 60}


# ---------- тренировки ----------

@app.post("/workouts", status_code=201)
def create_workout(body: WorkoutIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    check_not_future(body.workout_date)
    cur = conn.execute(
        "INSERT INTO workouts (user_id, workout_date, title, workout_type, notes) VALUES (?, ?, ?, ?, ?)",
        (user["id"], body.workout_date.isoformat(), body.title, body.workout_type, body.notes),
    )
    conn.commit()
    return workout_dict(own_workout(conn, user["id"], cur.lastrowid))


@app.get("/workouts")
def list_workouts(
    date_from: Optional[date] = Query(None, alias="from"),
    date_to: Optional[date] = Query(None, alias="to"),
    workout_type: Optional[WorkoutType] = Query(None, alias="type"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    check_period(date_from, date_to)
    sql, args = "SELECT * FROM workouts WHERE user_id = ?", [user["id"]]
    if date_from:
        sql += " AND workout_date >= ?"
        args.append(date_from.isoformat())
    if date_to:
        sql += " AND workout_date <= ?"
        args.append(date_to.isoformat())
    if workout_type:
        sql += " AND workout_type = ?"
        args.append(workout_type)
    rows = conn.execute(sql + " ORDER BY workout_date DESC, id DESC LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
    return {"workouts": [workout_dict(r) for r in rows]}


@app.get("/workouts/{workout_id}")
def get_workout(workout_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    return workout_full(conn, own_workout(conn, user["id"], workout_id))


@app.patch("/workouts/{workout_id}")
def update_workout(workout_id: int, body: WorkoutPatch, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    row = own_workout(conn, user["id"], workout_id)
    data = body.model_dump(exclude_unset=True)
    if "workout_date" in data:
        check_not_future(data["workout_date"])
        data["workout_date"] = data["workout_date"].isoformat()
    merged = {**workout_dict(row), **data}
    conn.execute(
        "UPDATE workouts SET workout_date = ?, title = ?, workout_type = ?, notes = ? WHERE id = ?",
        (merged["workout_date"], merged["title"], merged["workout_type"], merged["notes"], workout_id),
    )
    conn.commit()
    return workout_dict(own_workout(conn, user["id"], workout_id))


@app.delete("/workouts/{workout_id}", status_code=204)
def delete_workout(workout_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    own_workout(conn, user["id"], workout_id)
    conn.execute("DELETE FROM workouts WHERE id = ?", (workout_id,))
    conn.commit()
    return Response(status_code=204)


# ---------- упражнения ----------

@app.post("/workouts/{workout_id}/exercises", status_code=201)
def add_exercise(workout_id: int, body: ExerciseIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    own_workout(conn, user["id"], workout_id)
    position = conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM exercises WHERE workout_id = ?", (workout_id,)
    ).fetchone()[0]
    cur = conn.execute(
        "INSERT INTO exercises (workout_id, name, position, notes) VALUES (?, ?, ?, ?)",
        (workout_id, body.name, position, body.notes),
    )
    conn.commit()
    return exercise_dict(own_exercise(conn, user["id"], cur.lastrowid))


@app.patch("/exercises/{exercise_id}")
def update_exercise(exercise_id: int, body: ExercisePatch, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    row = own_exercise(conn, user["id"], exercise_id)
    merged = {**exercise_dict(row), **body.model_dump(exclude_unset=True)}
    conn.execute("UPDATE exercises SET name = ?, notes = ? WHERE id = ?", (merged["name"], merged["notes"], exercise_id))
    conn.commit()
    return exercise_dict(own_exercise(conn, user["id"], exercise_id))


@app.delete("/exercises/{exercise_id}", status_code=204)
def delete_exercise(exercise_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    own_exercise(conn, user["id"], exercise_id)
    conn.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))
    conn.commit()
    return Response(status_code=204)


# ---------- подходы ----------

@app.post("/exercises/{exercise_id}/sets", status_code=201)
def add_set(exercise_id: int, body: SetIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    own_exercise(conn, user["id"], exercise_id)
    number = conn.execute(
        "SELECT COALESCE(MAX(set_number), 0) + 1 FROM sets WHERE exercise_id = ?", (exercise_id,)
    ).fetchone()[0]
    cur = conn.execute(
        "INSERT INTO sets (exercise_id, set_number, weight_kg, reps, duration_sec, distance_m) VALUES (?, ?, ?, ?, ?, ?)",
        (exercise_id, number, body.weight_kg, body.reps, body.duration_sec, body.distance_m),
    )
    conn.commit()
    return set_dict(own_set(conn, user["id"], cur.lastrowid))


@app.patch("/sets/{set_id}")
def update_set(set_id: int, body: SetPatch, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    row = own_set(conn, user["id"], set_id)
    merged = {**set_dict(row), **body.model_dump(exclude_unset=True)}
    if not stats.has_value(merged["reps"], merged["duration_sec"], merged["distance_m"]):
        raise HTTPException(422, "В подходе должно остаться повторение, время или дистанция")
    conn.execute(
        "UPDATE sets SET weight_kg = ?, reps = ?, duration_sec = ?, distance_m = ? WHERE id = ?",
        (merged["weight_kg"], merged["reps"], merged["duration_sec"], merged["distance_m"], set_id),
    )
    conn.commit()
    return set_dict(own_set(conn, user["id"], set_id))


@app.delete("/sets/{set_id}", status_code=204)
def delete_set(set_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    own_set(conn, user["id"], set_id)
    conn.execute("DELETE FROM sets WHERE id = ?", (set_id,))
    conn.commit()
    return Response(status_code=204)


# ---------- прогресс по упражнению (US-9) ----------

@app.get("/progress/{exercise_id}")
def exercise_progress(exercise_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    exercise = own_exercise(conn, user["id"], exercise_id)
    rows = conn.execute(
        """SELECT w.workout_date, MAX(s.weight_kg) AS best_weight,
                  SUM(CASE WHEN s.weight_kg IS NOT NULL AND s.reps IS NOT NULL THEN s.weight_kg*s.reps ELSE 0 END) AS volume
           FROM sets s JOIN exercises e ON e.id=s.exercise_id JOIN workouts w ON w.id=e.workout_id
           WHERE e.name = ? AND w.user_id = ?
           GROUP BY w.workout_date ORDER BY w.workout_date""",
        (exercise["name"], user["id"]),
    ).fetchall()
    return {"exercise": exercise["name"], "points": [
        {"date": r["workout_date"], "best_weight": r["best_weight"], "volume_kg": round(r["volume"] or 0, 2)}
        for r in rows
    ]}


# ---------- шаблоны тренировок (US-10) ----------

@app.get("/templates")
def list_templates(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute("SELECT * FROM templates WHERE user_id=? ORDER BY created_at DESC, id DESC", (user["id"],)).fetchall()
    return {"templates": [{"id": r["id"], "title": r["title"], "workout_type": r["workout_type"],
                           "notes": r["notes"], "exercises": json.loads(r["exercises_json"])} for r in rows]}


@app.post("/templates/from-workout/{workout_id}", status_code=201)
def save_template(workout_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    workout = workout_full(conn, own_workout(conn, user["id"], workout_id))
    exercises = [{"name": e["name"], "notes": e["notes"], "sets": [
        {k: st[k] for k in ("weight_kg", "reps", "duration_sec", "distance_m")}
        for st in e["sets"]
    ]} for e in workout["exercises"]]
    cur = conn.execute("INSERT INTO templates(user_id,title,workout_type,notes,exercises_json) VALUES(?,?,?,?,?)",
                        (user["id"], workout["title"], workout["workout_type"], workout["notes"], json.dumps(exercises, ensure_ascii=False)))
    conn.commit()
    return {"id": cur.lastrowid, "title": workout["title"], "exercises": exercises}


@app.post("/templates/{template_id}/apply", status_code=201)
def apply_template(template_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    template = conn.execute("SELECT * FROM templates WHERE id=? AND user_id=?", (template_id, user["id"])).fetchone()
    if template is None:
        raise HTTPException(404, "Шаблон не найден")
    cur = conn.execute("INSERT INTO workouts(user_id,workout_date,title,workout_type,notes) VALUES(?,?,?,?,?)",
                       (user["id"], date.today().isoformat(), template["title"], template["workout_type"], template["notes"]))
    wid = cur.lastrowid
    for pos, ex in enumerate(json.loads(template["exercises_json"]), 1):
        ec = conn.execute("INSERT INTO exercises(workout_id,name,position,notes) VALUES(?,?,?,?)", (wid, ex["name"], pos, ex.get("notes", "")))
        eid = ec.lastrowid
        for number, st in enumerate(ex.get("sets", []), 1):
            conn.execute("INSERT INTO sets(exercise_id,set_number,weight_kg,reps,duration_sec,distance_m) VALUES(?,?,?,?,?,?)",
                         (eid, number, st.get("weight_kg"), st.get("reps"), st.get("duration_sec"), st.get("distance_m")))
    conn.commit()
    return workout_full(conn, own_workout(conn, user["id"], wid))


@app.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.execute("DELETE FROM templates WHERE id=? AND user_id=?", (template_id, user["id"]))
    if not cur.rowcount:
        raise HTTPException(404, "Шаблон не найден")
    conn.commit()
    return Response(status_code=204)


# ---------- напоминания (US-11; уведомление в открытом браузере) ----------

@app.get("/reminders")
def list_reminders(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute("SELECT id,remind_at,message,notified FROM reminders WHERE user_id=? ORDER BY remind_at", (user["id"],)).fetchall()
    return {"reminders": [dict(r) for r in rows]}


@app.post("/reminders", status_code=201)
def create_reminder(body: ReminderIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    when = body.remind_at.astimezone(timezone.utc).isoformat()
    cur = conn.execute("INSERT INTO reminders(user_id,remind_at,message) VALUES(?,?,?)", (user["id"], when, body.message))
    conn.commit()
    return {"id": cur.lastrowid, "remind_at": when, "message": body.message, "notified": 0}


@app.post("/reminders/{reminder_id}/ack")
def acknowledge_reminder(reminder_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.execute("UPDATE reminders SET notified=1 WHERE id=? AND user_id=?", (reminder_id, user["id"]))
    if not cur.rowcount:
        raise HTTPException(404, "Напоминание не найдено")
    conn.commit()
    return {"ok": True}


@app.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: int, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    cur = conn.execute("DELETE FROM reminders WHERE id=? AND user_id=?", (reminder_id, user["id"]))
    if not cur.rowcount:
        raise HTTPException(404, "Напоминание не найдено")
    conn.commit()
    return Response(status_code=204)


# ---------- сводка ----------

@app.get("/stats")
def period_stats(
    date_from: Optional[date] = Query(None, alias="from"),
    date_to: Optional[date] = Query(None, alias="to"),
    user=Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    check_period(date_from, date_to)
    result = stats.summary(
        conn, user["id"],
        date_from.isoformat() if date_from else None,
        date_to.isoformat() if date_to else None,
    )
    return {"from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None, **result}

# Раздаём визитку и приложение тем же сервером, что и API (порт 8001).
STATIC_DIR = Path(__file__).with_name("docs")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="site")
