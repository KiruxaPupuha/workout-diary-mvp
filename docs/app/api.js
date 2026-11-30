/* Единственная точка взаимодействия браузера с FastAPI. */
(() => {
  const base = (window.APP_CONFIG.API_BASE_URL || '').replace(/\/$/, '');
  const KEY = 'workoutDiary.token';
  const session = {
    get token(){ try{return localStorage.getItem(KEY)}catch{return null} },
    set(token){ try{localStorage.setItem(KEY,token)}catch{} },
    clear(){ try{localStorage.removeItem(KEY)}catch{} }
  };
  async function request(path, options={}) {
    const headers = {'Accept':'application/json'};
    if(options.body !== undefined) headers['Content-Type']='application/json';
    if(options.auth !== false && session.token) headers.Authorization='Bearer '+session.token;
    let response;
    try {
      response = await fetch(base + path, {method:options.method || 'GET', headers, body:options.body === undefined ? undefined : JSON.stringify(options.body)});
    } catch (e) {
      throw new Error('Не удалось связаться с API. Проверьте, запущен ли FastAPI и совпадает ли API_BASE_URL в config.js.');
    }
    if(response.status === 204) return null;
    const raw = await response.text();
    let data = {};
    try { data = raw ? JSON.parse(raw) : {}; } catch { data = {detail:raw}; }
    if(!response.ok) {
      if(response.status===401 && options.auth!==false) session.clear();
      const detail = data.detail;
      const message = Array.isArray(detail) ? detail.map(x=>x.msg).join('; ') : (typeof detail==='string' ? detail : (data.message || 'Ошибка запроса'));
      throw new Error(response.status + ': ' + message);
    }
    return data;
  }
  window.api = {
    session,
    health:()=>request('/health',{auth:false}),
    register:(username,password)=>request('/auth/register',{method:'POST',auth:false,body:{username,password}}),
    login:(username,password)=>request('/auth/login',{method:'POST',auth:false,body:{username,password}}),
    workouts:(type='')=>request('/workouts'+(type?'?type='+encodeURIComponent(type):'')),
    workout:(id)=>request('/workouts/'+id),
    createWorkout:(body)=>request('/workouts',{method:'POST',body}),
    deleteWorkout:(id)=>request('/workouts/'+id,{method:'DELETE'}),
    addExercise:(id,body)=>request('/workouts/'+id+'/exercises',{method:'POST',body}),
    deleteExercise:(id)=>request('/exercises/'+id,{method:'DELETE'}),
    addSet:(id,body)=>request('/exercises/'+id+'/sets',{method:'POST',body}),
    stats:()=>request('/stats')
  };
})();
