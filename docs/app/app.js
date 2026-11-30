(() => {
'use strict';
const root=document.querySelector('#app'), apiStatus=document.querySelector('#api-status'), logout=document.querySelector('#logout');
let selectedId=null, filter='', busy=false;
const $=(s,el=document)=>el.querySelector(s);
const esc=(v)=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dateToday=()=>new Date().toISOString().slice(0,10);
function notice(message,kind='error'){const old=$('.notice',root);if(old)old.remove();const el=document.createElement('div');el.className='notice '+kind;el.setAttribute('role','status');el.textContent=message;root.prepend(el)}
function busyButton(button,on){if(!button)return;button.disabled=on;button.dataset.old=button.dataset.old||button.textContent;button.textContent=on?'Подождите…':button.dataset.old}
function typeName(t){return ({strength:'Силовая',cardio:'Кардио',home:'Домашняя',other:'Другая'})[t]||t}
function formatDate(s){if(!s)return '';const [y,m,d]=s.split('-');return `${d}.${m}.${y}`}
function authScreen(mode='login'){
  root.innerHTML=`<section class="auth-wrap panel"><p class="kicker">WORKOUT / DIARY</p><h1 class="title">${mode==='login'?'С возвращением.':'Создать аккаунт.'}</h1><p class="muted small">Личные тренировки и статистика в одном месте.</p>
  <div class="tabs"><button class="tab" data-mode="login" aria-selected="${mode==='login'}">Войти</button><button class="tab" data-mode="register" aria-selected="${mode==='register'}">Регистрация</button></div>
  <form id="auth-form"><label for="username">Логин</label><input id="username" name="username" autocomplete="username" minlength="3" maxlength="32" required>
  <label for="password">Пароль</label><input id="password" name="password" type="password" autocomplete="${mode==='login'?'current-password':'new-password'}" minlength="8" maxlength="128" required>
  <button class="btn full" type="submit">${mode==='login'?'Войти':'Зарегистрироваться'}</button></form>
  <p class="muted small">Для нового аккаунта придумайте логин от 3 символов и пароль от 8 символов.</p></section>`;
  root.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>authScreen(b.dataset.mode)));
  $('#auth-form').addEventListener('submit',async e=>{e.preventDefault();const b=$('button[type=submit]',e.currentTarget);busyButton(b,true);try{const fd=new FormData(e.currentTarget),u=fd.get('username'),p=fd.get('password');if(mode==='register')await api.register(u,p);const result=await api.login(u,p);api.session.set(result.access_token);selectedId=null;await dashboard()}catch(err){notice(err.message)}finally{busyButton(b,false)}});
}
async function dashboard(){
 logout.hidden=false;
 root.innerHTML=`<div class="toolbar"><div><p class="kicker">ЛИЧНЫЙ КАБИНЕТ</p><h1>Твои тренировки</h1></div><button class="btn" id="new-workout">+ Новая тренировка</button></div>
 <div class="row" style="margin-bottom:16px"><button class="filter" data-filter="" aria-pressed="${filter===''}">Все</button><button class="filter" data-filter="strength" aria-pressed="${filter==='strength'}">Силовые</button><button class="filter" data-filter="cardio" aria-pressed="${filter==='cardio'}">Кардио</button><button class="filter" data-filter="home" aria-pressed="${filter==='home'}">Домашние</button><button class="filter" data-filter="other" aria-pressed="${filter==='other'}">Другие</button></div>
 <div class="grid"><section class="stack"><div id="history" class="loading-panel" role="status">Загружаем тренировки…</div></section><aside class="stack"><section class="panel"><p class="kicker">ТВОЯ АКТИВНОСТЬ</p><h2 class="section-title">Сводка за всё время</h2><div id="stats" class="stats"><div class="stat"><b>—</b><span>Тренировок</span></div><div class="stat"><b>—</b><span>Подходов</span></div><div class="stat"><b>—</b><span>Объём, кг</span></div></div></section><section id="detail" class="panel"><div class="empty">Выберите тренировку из списка, чтобы посмотреть упражнения и подходы</div></section></aside></div>`;
 root.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{filter=b.dataset.filter;dashboard()}));
 $('#new-workout').addEventListener('click',workoutForm);
 await Promise.all([loadHistory(),loadStats()]);
}
async function loadHistory(){
 const box=$('#history');box.textContent='Загружаем тренировки…';
 try{const data=await api.workouts(filter);const items=data.workouts||[];
 if(!items.length){box.innerHTML='<div class="empty">Пока нет тренировок. Создайте первую запись.</div>';return}
 box.innerHTML=items.map(w=>`<button class="workout" data-id="${w.id}" aria-current="${String(w.id)===String(selectedId)}"><span class="between"><span class="pill">${esc(typeName(w.workout_type))}</span><small>${esc(formatDate(w.workout_date))}</small></span><strong>${esc(w.title)}</strong><small>${esc(w.notes||'Без заметки')}</small></button>`).join('');
 box.querySelectorAll('[data-id]').forEach(b=>b.addEventListener('click',()=>openWorkout(Number(b.dataset.id))));
 if(selectedId && items.some(w=>w.id===selectedId))await openWorkout(selectedId);
 }catch(e){box.innerHTML=`<div class="notice error">${esc(e.message)}<div class="actions"><button class="btn ghost" id="retry">Повторить</button></div></div>`;$('#retry').addEventListener('click',loadHistory)}
}
async function loadStats(){try{const s=await api.stats();$('#stats').innerHTML=`<div class="stat"><b>${s.workouts}</b><span>Тренировок</span></div><div class="stat"><b>${s.sets}</b><span>Подходов</span></div><div class="stat"><b>${Number(s.volume_kg).toLocaleString('ru-RU')}</b><span>Объём, кг</span></div>`}catch(e){$('#stats').innerHTML=`<p class="small muted">${esc(e.message)}</p>`}}
async function openWorkout(id){
 selectedId=id;root.querySelectorAll('.workout').forEach(b=>b.setAttribute('aria-current',String(b.dataset.id)===String(id)));
 const box=$('#detail');box.innerHTML='<p class="muted">Загружаем запись…</p>';
 try{const w=await api.workout(id);box.innerHTML=`<div class="between"><span class="pill">${esc(typeName(w.workout_type))}</span><button class="btn danger" id="delete-workout">Удалить</button></div><p class="kicker" style="margin-top:16px">${esc(formatDate(w.workout_date))}</p><h2 class="section-title">${esc(w.title)}</h2><p class="muted small">${esc(w.notes||'')}</p><div class="hr"></div><div class="between"><h3 class="section-title">Упражнения</h3><button class="btn ghost" id="add-exercise">+ Добавить</button></div><div id="exercise-list">${w.exercises.length?w.exercises.map(ex=>`<article class="exercise"><div class="between"><strong>${esc(ex.name)}</strong><button class="btn danger small" data-del-ex="${ex.id}">Удалить</button></div><div class="set-row">${ex.sets.map(s=>`<span>Подход ${s.set_number}: ${s.weight_kg!==null?s.weight_kg+' кг × ':''}${s.reps!==null?s.reps+' повт.':''}${s.duration_sec!==null?s.duration_sec+' сек.':''}${s.distance_m!==null?s.distance_m+' м':''}</span>`).join('')||'<span>Подходов пока нет</span>'}</div><button class="btn ghost small" data-add-set="${ex.id}" style="margin-top:10px">+ Записать подход</button></article>`).join(''):'<div class="empty">Добавьте первое упражнение</div>'}</div>`;
 $('#delete-workout').addEventListener('click',async()=>{if(!confirm('Удалить тренировку целиком?'))return;try{await api.deleteWorkout(id);selectedId=null;await dashboard()}catch(e){notice(e.message)}});
 $('#add-exercise').addEventListener('click',()=>exerciseForm(id));
 box.querySelectorAll('[data-add-set]').forEach(b=>b.addEventListener('click',()=>setForm(Number(b.dataset.addSet),id)));
 box.querySelectorAll('[data-del-ex]').forEach(b=>b.addEventListener('click',async()=>{if(!confirm('Удалить упражнение?'))return;try{await api.deleteExercise(Number(b.dataset.delEx));await openWorkout(id);await loadStats()}catch(e){notice(e.message)}}));
 }catch(e){box.innerHTML=`<div class="notice error">${esc(e.message)}</div>`}
}
function workoutForm(){const box=$('#detail');box.innerHTML=`<h2 class="section-title">Новая тренировка</h2><form id="workout-form"><label for="w-title">Название</label><input id="w-title" name="title" maxlength="100" required placeholder="Например, Грудь и трицепс"><div class="form-grid"><div><label for="w-date">Дата</label><input id="w-date" name="workout_date" type="date" max="${dateToday()}" value="${dateToday()}" required></div><div><label for="w-type">Тип</label><select id="w-type" name="workout_type"><option value="strength">Силовая</option><option value="cardio">Кардио</option><option value="home">Домашняя</option><option value="other">Другая</option></select></div><div class="wide"><label for="w-notes">Заметка</label><textarea id="w-notes" name="notes" maxlength="500"></textarea></div></div><div class="actions"><button class="btn" type="submit">Сохранить</button><button class="btn ghost" type="button" id="cancel">Отмена</button></div></form>`;
 $('#cancel').addEventListener('click',()=>{box.innerHTML='<div class="empty">Выберите тренировку из списка</div>'});
 $('#workout-form').addEventListener('submit',async e=>{e.preventDefault();const b=$('button[type=submit]',e.currentTarget);busyButton(b,true);try{const f=new FormData(e.currentTarget);const w=await api.createWorkout(Object.fromEntries(f));selectedId=w.id;filter='';await dashboard();await openWorkout(w.id)}catch(err){notice(err.message)}finally{busyButton(b,false)}});
}
function exerciseForm(workoutId){const box=document.createElement('div');box.className='notice';box.innerHTML=`<form id="exercise-form"><label for="ex-name">Название упражнения</label><input id="ex-name" name="name" maxlength="100" required placeholder="Жим лёжа"><label for="ex-notes">Заметка (необязательно)</label><input id="ex-notes" name="notes" maxlength="500"><div class="actions"><button class="btn" type="submit">Добавить упражнение</button><button class="btn ghost" type="button" id="cancel-ex">Отмена</button></div></form>`;$('#detail').prepend(box);$('#cancel-ex').addEventListener('click',()=>box.remove());$('#exercise-form').addEventListener('submit',async e=>{e.preventDefault();try{await api.addExercise(workoutId,Object.fromEntries(new FormData(e.currentTarget)));await openWorkout(workoutId);await loadStats()}catch(err){notice(err.message)}})}
function setForm(exerciseId,workoutId){const box=document.createElement('div');box.className='notice';box.innerHTML=`<form id="set-form"><strong>Новый подход</strong><div class="form-grid"><div><label for="s-weight">Вес, кг</label><input id="s-weight" name="weight_kg" type="number" min="0" max="2000" step="0.1"></div><div><label for="s-reps">Повторения</label><input id="s-reps" name="reps" type="number" min="1" max="10000"></div><div><label for="s-duration">Время, сек.</label><input id="s-duration" name="duration_sec" type="number" min="0" max="86400"></div><div><label for="s-distance">Дистанция, м</label><input id="s-distance" name="distance_m" type="number" min="0" max="1000000"></div></div><div class="actions"><button class="btn" type="submit">Сохранить подход</button><button class="btn ghost" type="button" id="cancel-set">Отмена</button></div></form>`;$('#detail').prepend(box);$('#cancel-set').addEventListener('click',()=>box.remove());$('#set-form').addEventListener('submit',async e=>{e.preventDefault();const fd=new FormData(e.currentTarget),body={};for(const k of ['weight_kg','reps','duration_sec','distance_m']){const v=fd.get(k);if(v!=='')body[k]=Number(v)}if(!('reps'in body)&&!('duration_sec'in body)&&!('distance_m'in body)){notice('Укажите повторения, время или дистанцию.');return}try{await api.addSet(exerciseId,body);await openWorkout(workoutId);await loadStats()}catch(err){notice(err.message)}})}
logout.addEventListener('click',()=>{api.session.clear();selectedId=null;filter='';logout.hidden=true;authScreen()});
function showTestError(){
  logout.hidden=true;
  apiStatus.textContent='API: тест ошибки';
  apiStatus.style.color='#fca5a5';
  root.innerHTML=`<section class="panel" style="max-width:760px;margin:48px auto">
    <p class="kicker">СОСТОЯНИЕ: ОШИБКА</p>
    <div class="notice error" role="status" aria-live="polite">
      <strong>Не удалось загрузить тренировки.</strong>
      <p>Тестовая ошибка: сервер вернул ошибку или данные временно недоступны.</p>
      <div class="actions"><button class="btn ghost" id="retry-test-error" type="button">Повторить загрузку</button></div>
    </div>
  </section>`;
  $('#retry-test-error').addEventListener('click',()=>{
    const url=new URL(window.location.href);
    url.searchParams.delete('error');
    url.searchParams.delete('delay');
    window.location.assign(url.pathname+url.search+url.hash);
  });
}
async function start(){
  const params=new URLSearchParams(window.location.search);
  if(params.get('error')==='1'){showTestError();return}
  const delayValue=Number(params.get('delay')||0);
  const delayMs=Number.isFinite(delayValue)?Math.min(Math.max(delayValue,0),30000):0;
  if(delayMs>0){
    root.innerHTML='<div class="loading-panel" role="status" aria-live="polite">Загрузка тренировок…</div>';
    apiStatus.textContent='API: загрузка…';
    await new Promise(resolve=>window.setTimeout(resolve,delayMs));
  }
  try{const health=await api.health();apiStatus.textContent=health.status==='ok'?'API: подключён':'API: недоступен';apiStatus.style.color=health.status==='ok'?'#86efac':'#fca5a5'}catch(e){apiStatus.textContent='API: нет соединения';apiStatus.title=e.message;apiStatus.style.color='#fca5a5'}
  if(api.session.token)await dashboard();else authScreen();
}
start();
})();
