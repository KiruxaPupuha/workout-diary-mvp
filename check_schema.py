import sqlite3, json
S = open('schema.sql', encoding='utf-8').read()
def db(schema=S):
    c = sqlite3.connect(':memory:'); c.executescript(schema); return c
def attempt(c, sql, args=()):
    try:
        c.execute(sql, args); return 'OK'
    except sqlite3.Error as e:
        return str(e)
def seed(c):
    c.execute("insert into users(username,salt,password_hash) values('ivan','s','h')")
    c.execute("insert into users(username,salt,password_hash) values('olga','s','h')")
    for d in [(1,'2026-11-20','Грудь и трицепс','strength'),(1,'2026-11-23','Ноги','strength'),
              (1,'2026-11-25','Бег 5 км','cardio'),(1,'2026-11-27','Спина и бицепс','strength'),
              (2,'2026-11-26','Чужая тренировка','strength')]:
        c.execute("insert into workouts(user_id,workout_date,title,workout_type) values(?,?,?,?)", d)
    c.execute("insert into exercises(workout_id,name,position) values(1,'Жим лёжа',1)")
    c.execute("insert into exercises(workout_id,name,position) values(1,'Отжимания на брусьях',2)")
    for n,w,r in [(1,60,10),(2,70,8),(3,80,5)]:
        c.execute("insert into sets(exercise_id,set_number,weight_kg,reps) values(1,?,?,?)",(n,w,r))
    c.execute("insert into sets(exercise_id,set_number,reps) values(2,1,12)")
    c.execute("insert into exercises(workout_id,name,position) values(3,'Бег',1)")
    c.execute("insert into sets(exercise_id,set_number,duration_sec,distance_m) values(3,1,1500,5000)")
c = db(); seed(c)
checks = [
 ("Вес меньше нуля",            "insert into sets(exercise_id,set_number,weight_kg,reps) values(1,9,-5,3)"),
 ("Ноль повторений",            "insert into sets(exercise_id,set_number,reps) values(1,9,0)"),
 ("Дубль номера подхода",       "insert into sets(exercise_id,set_number,reps) values(1,1,5)"),
 ("Подход без значений",        "insert into sets(exercise_id,set_number,weight_kg) values(1,9,50)"),
 ("Название из пробелов",       "insert into workouts(user_id,workout_date,title) values(1,'2026-11-28','   ')"),
 ("Неизвестный тип занятия",    "insert into workouts(user_id,workout_date,title,workout_type) values(1,'2026-11-28','Йога','yoga')"),
 ("Повтор логина",              "insert into users(username,salt,password_hash) values('ivan','s','h')"),
 ("Упражнение без тренировки",  "insert into exercises(workout_id,name) values(999,'Присед')"),
]
res = [(n, attempt(c, q)) for n, q in checks]
# finding: old schema without 'empty set' check
old = S.replace("  CHECK (reps IS NOT NULL OR duration_sec IS NOT NULL OR distance_m IS NOT NULL)\n","").replace("  UNIQUE (exercise_id, set_number),","  UNIQUE (exercise_id, set_number)")
co = db(old); seed(co)
old_res = attempt(co, "insert into sets(exercise_id,set_number,weight_kg) values(1,9,50)")
q = """select count(distinct w.id), count(s.id), coalesce(sum(s.weight_kg*s.reps),0),
 coalesce(sum(s.duration_sec),0), coalesce(sum(s.distance_m),0)
 from workouts w left join exercises e on e.workout_id=w.id left join sets s on s.exercise_id=e.id
 where w.user_id=? and w.workout_date between ? and ?"""
st_nov = c.execute(q,(1,'2026-11-01','2026-11-30')).fetchone()
st_emp = c.execute(q,(1,'2025-01-01','2025-01-31')).fetchone()
st_week = c.execute(q,(1,'2026-11-23','2026-11-27')).fetchone()
other = c.execute("select count(*) from workouts where id=5 and user_id=1").fetchone()[0]
own = c.execute("select count(*) from workouts where id=5 and user_id=2").fetchone()[0]
before = (c.execute("select count(*) from exercises").fetchone()[0], c.execute("select count(*) from sets").fetchone()[0])
c.execute("delete from workouts where id=1")
after = (c.execute("select count(*) from exercises").fetchone()[0], c.execute("select count(*) from sets").fetchone()[0])
json.dump(dict(res=res, old_res=old_res, st_nov=st_nov, st_emp=st_emp, st_week=st_week, other=other, own=own, before=before, after=after), open('results.json','w'), ensure_ascii=False, indent=1)
print(json.dumps(dict(res=res, old_res=old_res, st_nov=st_nov, st_emp=st_emp, st_week=st_week, other=other, own=own, before=before, after=after), ensure_ascii=False, indent=1))
