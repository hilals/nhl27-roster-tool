const $=s=>document.querySelector(s);
let META=null,CUR=null,SEL=null,confirmSave=false,timer=null,SORT={k:'ovr',desc:true};
// X-NHL27-Editor marks a request as coming from the editor page (issue #15); the server refuses /api POSTs without it.
const api=async(p,body)=>{const r=await fetch(p,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-NHL27-Editor':'1'},body:JSON.stringify(body)});const j=await r.json();if(!r.ok){const e=new Error(j.error||r.statusText);e.code=j.code||'';throw e}return j};
function say(t,k='ok'){const m=$('#msg');m.className='msg show '+k;m.textContent=t;clearTimeout(say.t);if(k!=='err')say.t=setTimeout(()=>m.className='msg',k==='ok'?5000:9000)}
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
