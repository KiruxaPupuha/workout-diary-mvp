/* Единственная точка взаимодействия браузера с FastAPI. */
(() => {
  const base=(window.APP_CONFIG.API_BASE_URL||'').replace(/\/$/,''), KEY='workoutDiary.token';
  const session={get token(){try{return localStorage.getItem(KEY)}catch{return null}},set(token){try{localStorage.setItem(KEY,token)}catch{}},clear(){try{localStorage.removeItem(KEY)}catch{}}};
  async function request(path,options={}){
    const headers={Accept:'application/json'};if(options.body!==undefined)headers['Content-Type']='application/json';if(options.auth!==false&&session.token)headers.Authorization='Bearer '+session.token;
    let response;try{response=await fetch(base+path,{method:options.method||'GET',headers,body:options.body===undefined?undefined:JSON.stringify(options.body)})}catch{throw new Error('Не удалось связаться с API. Проверьте подключение к серверу.')}
    if(response.status===204)return null;const raw=await response.text();let data={};try{data=raw?JSON.parse(raw):{}}catch{data={detail:raw}}
    if(!response.ok){if(response.status===401&&options.auth!==false)session.clear();const d=data.detail;throw new Error(response.status+': '+(Array.isArray(d)?d.map(x=>x.msg).join('; '):(typeof d==='string'?d:'Ошибка запроса')))}return data;
  }
  const qs=(obj)=>{const p=new URLSearchParams();Object.entries(obj).forEach(([k,v])=>{if(v)p.set(k,v)});const s=p.toString();return s?'?'+s:''};
  window.api={session,health:()=>request('/health',{auth:false}),register:(username,password)=>request('/auth/register',{method:'POST',auth:false,body:{username,password}}),login:(username,password)=>request('/auth/login',{method:'POST',auth:false,body:{username,password}}),
    workouts:(filters={})=>request('/workouts'+qs(filters)),workout:id=>request('/workouts/'+id),createWorkout:b=>request('/workouts',{method:'POST',body:b}),updateWorkout:(id,b)=>request('/workouts/'+id,{method:'PATCH',body:b}),deleteWorkout:id=>request('/workouts/'+id,{method:'DELETE'}),
    addExercise:(id,b)=>request('/workouts/'+id+'/exercises',{method:'POST',body:b}),updateExercise:(id,b)=>request('/exercises/'+id,{method:'PATCH',body:b}),deleteExercise:id=>request('/exercises/'+id,{method:'DELETE'}),addSet:(id,b)=>request('/exercises/'+id+'/sets',{method:'POST',body:b}),updateSet:(id,b)=>request('/sets/'+id,{method:'PATCH',body:b}),deleteSet:id=>request('/sets/'+id,{method:'DELETE'}),
    stats:f=>request('/stats'+qs(f||{})),progress:id=>request('/progress/'+id),templates:()=>request('/templates'),saveTemplate:id=>request('/templates/from-workout/'+id,{method:'POST'}),applyTemplate:id=>request('/templates/'+id+'/apply',{method:'POST'}),deleteTemplate:id=>request('/templates/'+id,{method:'DELETE'}),reminders:()=>request('/reminders'),createReminder:b=>request('/reminders',{method:'POST',body:b}),ackReminder:id=>request('/reminders/'+id+'/ack',{method:'POST'}),deleteReminder:id=>request('/reminders/'+id,{method:'DELETE'})};
})();
