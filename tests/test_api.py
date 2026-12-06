"""Автотесты API (требуют fastapi, httpx, pytest)."""
from datetime import date, timedelta

from conftest import register_and_login

W = {"workout_date": "2026-11-20", "title": "Грудь и трицепс", "workout_type": "strength", "notes": "Первая"}


def make_workout(client, auth, **over):
    r = client.post("/workouts", json={**W, **over}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_exercise(client, auth, wid, name="Жим лёжа"):
    r = client.post(f"/workouts/{wid}/exercises", json={"name": name}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- служебное и аутентификация ----------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "db": "ok"}


def test_register_ok(client):
    r = client.post("/auth/register", json={"username": "ivan", "password": "Passw0rd!123"})
    assert r.status_code == 201 and r.json()["username"] == "ivan"
    assert "password" not in r.text


def test_register_duplicate_login(client):
    body = {"username": "ivan", "password": "Passw0rd!123"}
    client.post("/auth/register", json=body)
    assert client.post("/auth/register", json=body).status_code == 409


def test_register_short_password(client):
    r = client.post("/auth/register", json={"username": "ivan", "password": "123"})
    assert r.status_code == 422
    assert "123" not in r.text.replace('"loc"', "")  # введённый пароль в ответ не возвращается


def test_login_wrong_password_and_unknown_login_same_answer(client):
    client.post("/auth/register", json={"username": "ivan", "password": "Passw0rd!123"})
    a = client.post("/auth/login", json={"username": "ivan", "password": "WrongPass123"})
    b = client.post("/auth/login", json={"username": "nobody", "password": "WrongPass123"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_returns_token(client):
    client.post("/auth/register", json={"username": "ivan", "password": "Passw0rd!123"})
    r = client.post("/auth/login", json={"username": "ivan", "password": "Passw0rd!123"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer" and r.json()["access_token"]


def test_no_token_and_bad_token(client):
    assert client.get("/workouts").status_code == 401
    assert client.get("/workouts", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


# ---------- тренировки ----------

def test_create_and_get_workout(client, auth):
    wid = make_workout(client, auth)
    r = client.get(f"/workouts/{wid}", headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert data["title"] == "Грудь и трицепс" and data["workout_date"] == "2026-11-20" and data["exercises"] == []


def test_workout_validation(client, auth):
    assert client.post("/workouts", json={**W, "title": "   "}, headers=auth).status_code == 422
    assert client.post("/workouts", json={**W, "title": "x" * 101}, headers=auth).status_code == 422
    assert client.post("/workouts", json={**W, "workout_type": "yoga"}, headers=auth).status_code == 422
    assert client.post("/workouts", json={"title": "Без даты"}, headers=auth).status_code == 422


def test_workout_in_future_rejected(client, auth):
    future = (date.today() + timedelta(days=1)).isoformat()
    assert client.post("/workouts", json={**W, "workout_date": future}, headers=auth).status_code == 422


def test_update_workout(client, auth):
    wid = make_workout(client, auth)
    r = client.patch(f"/workouts/{wid}", json={"title": "Грудь"}, headers=auth)
    assert r.status_code == 200 and r.json()["title"] == "Грудь" and r.json()["workout_date"] == "2026-11-20"
    assert client.patch(f"/workouts/{wid}", json={}, headers=auth).status_code == 422
    assert client.patch(f"/workouts/{wid}", json={"title": None}, headers=auth).status_code == 422


def test_foreign_workout_is_404(client, auth):
    wid = make_workout(client, auth)
    other = register_and_login(client, "olga")
    assert client.get(f"/workouts/{wid}", headers=other).status_code == 404
    assert client.patch(f"/workouts/{wid}", json={"title": "x"}, headers=other).status_code == 404
    assert client.delete(f"/workouts/{wid}", headers=other).status_code == 404
    assert client.get(f"/workouts/{wid}", headers=auth).status_code == 200


def test_list_filters_and_order(client, auth):
    make_workout(client, auth, workout_date="2026-11-20", title="A")
    make_workout(client, auth, workout_date="2026-11-27", title="B")
    make_workout(client, auth, workout_date="2026-11-25", title="C", workout_type="cardio")
    make_workout(client, auth, workout_date="2026-10-01", title="D")
    all_titles = [w["title"] for w in client.get("/workouts", headers=auth).json()["workouts"]]
    assert all_titles == ["B", "C", "A", "D"]  # от новых к старым
    r = client.get("/workouts", params={"from": "2026-11-01", "to": "2026-11-30", "type": "strength"}, headers=auth)
    assert [w["title"] for w in r.json()["workouts"]] == ["B", "A"]
    r = client.get("/workouts", params={"from": "2026-11-20", "to": "2026-11-20"}, headers=auth)
    assert [w["title"] for w in r.json()["workouts"]] == ["A"]  # границы включительно


def test_list_bad_period(client, auth):
    r = client.get("/workouts", params={"from": "2026-12-01", "to": "2026-11-01"}, headers=auth)
    assert r.status_code == 422
    assert client.get("/workouts", params={"type": "yoga"}, headers=auth).status_code == 422


def test_list_shows_only_own(client, auth):
    make_workout(client, auth)
    other = register_and_login(client, "olga")
    assert client.get("/workouts", headers=other).json()["workouts"] == []


# ---------- упражнения и подходы ----------

def test_exercise_positions_and_order(client, auth):
    wid = make_workout(client, auth)
    make_exercise(client, auth, wid, "Жим")
    make_exercise(client, auth, wid, "Разводка")
    ex = client.get(f"/workouts/{wid}", headers=auth).json()["exercises"]
    assert [(e["name"], e["position"]) for e in ex] == [("Жим", 1), ("Разводка", 2)]


def test_exercise_validation_and_update(client, auth):
    wid = make_workout(client, auth)
    assert client.post(f"/workouts/{wid}/exercises", json={"name": " "}, headers=auth).status_code == 422
    eid = make_exercise(client, auth, wid)
    r = client.patch(f"/exercises/{eid}", json={"name": "Жим стоя"}, headers=auth)
    assert r.status_code == 200 and r.json()["name"] == "Жим стоя"


def test_foreign_exercise_is_404(client, auth):
    eid = make_exercise(client, auth, make_workout(client, auth))
    other = register_and_login(client, "olga")
    assert client.post(f"/exercises/{eid}/sets", json={"reps": 5}, headers=other).status_code == 404
    assert client.patch(f"/exercises/{eid}", json={"name": "x"}, headers=other).status_code == 404
    assert client.delete(f"/exercises/{eid}", headers=other).status_code == 404


def test_sets_numbering_and_detail(client, auth):
    wid = make_workout(client, auth)
    eid = make_exercise(client, auth, wid)
    for w, r_ in [(60, 10), (70, 8), (80, 5)]:
        r = client.post(f"/exercises/{eid}/sets", json={"weight_kg": w, "reps": r_}, headers=auth)
        assert r.status_code == 201
    sets = client.get(f"/workouts/{wid}", headers=auth).json()["exercises"][0]["sets"]
    assert [s["set_number"] for s in sets] == [1, 2, 3]
    assert [s["reps"] for s in sets] == [10, 8, 5]


def test_set_validation(client, auth):
    eid = make_exercise(client, auth, make_workout(client, auth))
    url = f"/exercises/{eid}/sets"
    assert client.post(url, json={"weight_kg": -5, "reps": 3}, headers=auth).status_code == 422
    assert client.post(url, json={"reps": 0}, headers=auth).status_code == 422
    assert client.post(url, json={"weight_kg": 50}, headers=auth).status_code == 422  # нет повторений, времени, дистанции
    assert client.post(url, json={}, headers=auth).status_code == 422
    assert client.post(url, json={"duration_sec": 1500, "distance_m": 5000}, headers=auth).status_code == 201


def test_update_set(client, auth):
    eid = make_exercise(client, auth, make_workout(client, auth))
    sid = client.post(f"/exercises/{eid}/sets", json={"weight_kg": 60, "reps": 10}, headers=auth).json()["id"]
    r = client.patch(f"/sets/{sid}", json={"reps": 12}, headers=auth)
    assert r.status_code == 200 and r.json()["reps"] == 12 and r.json()["weight_kg"] == 60
    assert client.patch(f"/sets/{sid}", json={"reps": None}, headers=auth).status_code == 422  # подход стал бы пустым
    assert client.patch(f"/sets/{sid}", json={"weight_kg": -1}, headers=auth).status_code == 422
    assert client.patch(f"/sets/{sid}", json={}, headers=auth).status_code == 422


def test_foreign_set_is_404(client, auth):
    eid = make_exercise(client, auth, make_workout(client, auth))
    sid = client.post(f"/exercises/{eid}/sets", json={"reps": 5}, headers=auth).json()["id"]
    other = register_and_login(client, "olga")
    assert client.patch(f"/sets/{sid}", json={"reps": 6}, headers=other).status_code == 404
    assert client.delete(f"/sets/{sid}", headers=other).status_code == 404


def test_delete_set_and_next_number(client, auth):
    wid = make_workout(client, auth)
    eid = make_exercise(client, auth, wid)
    ids = [client.post(f"/exercises/{eid}/sets", json={"reps": n}, headers=auth).json()["id"] for n in (5, 6)]
    assert client.delete(f"/sets/{ids[0]}", headers=auth).status_code == 204
    new = client.post(f"/exercises/{eid}/sets", json={"reps": 7}, headers=auth).json()
    assert new["set_number"] == 3  # номера не пересекаются после удаления


def test_delete_workout_cascades(client, auth):
    wid = make_workout(client, auth)
    eid = make_exercise(client, auth, wid)
    sid = client.post(f"/exercises/{eid}/sets", json={"reps": 5}, headers=auth).json()["id"]
    assert client.delete(f"/workouts/{wid}", headers=auth).status_code == 204
    assert client.get(f"/workouts/{wid}", headers=auth).status_code == 404
    assert client.patch(f"/exercises/{eid}", json={"name": "x"}, headers=auth).status_code == 404
    assert client.patch(f"/sets/{sid}", json={"reps": 6}, headers=auth).status_code == 404


def test_delete_exercise_removes_sets(client, auth):
    wid = make_workout(client, auth)
    eid = make_exercise(client, auth, wid)
    sid = client.post(f"/exercises/{eid}/sets", json={"reps": 5}, headers=auth).json()["id"]
    assert client.delete(f"/exercises/{eid}", headers=auth).status_code == 204
    assert client.patch(f"/sets/{sid}", json={"reps": 6}, headers=auth).status_code == 404
    assert client.get(f"/workouts/{wid}", headers=auth).json()["exercises"] == []


# ---------- сводка ----------

def test_stats_example(client, auth):
    w1 = make_workout(client, auth, workout_date="2026-11-20")
    e1 = make_exercise(client, auth, w1)
    for w, r_ in [(60, 10), (70, 8), (80, 5)]:
        client.post(f"/exercises/{e1}/sets", json={"weight_kg": w, "reps": r_}, headers=auth)
    e2 = make_exercise(client, auth, w1, "Отжимания")
    client.post(f"/exercises/{e2}/sets", json={"reps": 12}, headers=auth)
    make_workout(client, auth, workout_date="2026-11-23")
    w3 = make_workout(client, auth, workout_date="2026-11-25", workout_type="cardio")
    e3 = make_exercise(client, auth, w3, "Бег")
    client.post(f"/exercises/{e3}/sets", json={"duration_sec": 1500, "distance_m": 5000}, headers=auth)
    make_workout(client, auth, workout_date="2026-11-27")
    r = client.get("/stats", params={"from": "2026-11-01", "to": "2026-11-30"}, headers=auth)
    assert r.status_code == 200
    d = r.json()
    assert (d["workouts"], d["sets"], d["volume_kg"], d["duration_sec"], d["distance_m"]) == (4, 5, 1560.0, 1500, 5000)


def test_stats_empty_period(client, auth):
    make_workout(client, auth)
    r = client.get("/stats", params={"from": "2025-01-01", "to": "2025-01-31"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["workouts"] == 0 and r.json()["volume_kg"] == 0


def test_stats_only_own_and_bad_period(client, auth):
    make_workout(client, auth)
    other = register_and_login(client, "olga")
    assert client.get("/stats", headers=other).json()["workouts"] == 0
    assert client.get("/stats", params={"from": "2026-12-01", "to": "2026-11-01"}, headers=auth).status_code == 422
    assert client.get("/stats").status_code == 401


def test_progress_endpoint_returns_best_weight(client, auth):
    wid = make_workout(client, auth, workout_date="2026-11-20")
    eid = make_exercise(client, auth, wid, "Жим")
    client.post(f"/exercises/{eid}/sets", json={"weight_kg": 50, "reps": 10}, headers=auth)
    client.post(f"/exercises/{eid}/sets", json={"weight_kg": 70, "reps": 5}, headers=auth)
    data = client.get(f"/progress/{eid}", headers=auth).json()
    assert data["exercise"] == "Жим"
    assert data["points"] == [{"date": "2026-11-20", "best_weight": 70.0, "volume_kg": 850.0}]


def test_templates_save_apply_and_are_private(client, auth):
    wid = make_workout(client, auth)
    eid = make_exercise(client, auth, wid, "Присед")
    client.post(f"/exercises/{eid}/sets", json={"weight_kg": 40, "reps": 8}, headers=auth)
    saved = client.post(f"/templates/from-workout/{wid}", headers=auth)
    assert saved.status_code == 201
    tid = saved.json()["id"]
    applied = client.post(f"/templates/{tid}/apply", headers=auth)
    assert applied.status_code == 201
    assert applied.json()["exercises"][0]["sets"][0]["weight_kg"] == 40
    other = register_and_login(client, "template_other")
    assert client.post(f"/templates/{tid}/apply", headers=other).status_code == 404


def test_reminders_create_ack_and_delete(client, auth):
    body = {"remind_at": "2026-12-10T18:00:00+03:00", "message": "Тренировка"}
    created = client.post("/reminders", json=body, headers=auth)
    assert created.status_code == 201
    rid = created.json()["id"]
    assert client.get("/reminders", headers=auth).json()["reminders"][0]["notified"] == 0
    assert client.post(f"/reminders/{rid}/ack", headers=auth).status_code == 200
    assert client.get("/reminders", headers=auth).json()["reminders"][0]["notified"] == 1
    assert client.delete(f"/reminders/{rid}", headers=auth).status_code == 204
