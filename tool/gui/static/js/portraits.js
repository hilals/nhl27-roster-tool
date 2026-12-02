// ---- stage 2/3 additions: modal picker, trade, swap-in, lines, tools
const GRP={C:'F',LW:'F',RW:'F',LD:'D',RD:'D',G:'G'};
function modal(html){const m=$('#modal');m.innerHTML='<div class="mbox">'+html+'</div>';m.style.display='flex';m.onclick=e=>{if(e.target===m)closeModal()}}
function closeModal(){$('#modal').style.display='none';window._pasteHook=null}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#modal').style.display==='flex')closeModal()});
function pickPlayer(title,hint,group,lvl,cb){
  modal(`<h3 style="margin-top:0">${esc(title)}</h3><div class="sub">${esc(hint)}</div><div class="filters" style="padding:0 0 8px;border:0"><input id="pq" placeholder="Search name…" autocomplete="off"><select id="plv"><option value="nhl">NHL roster</option><option value="ahl">AHL</option><option value="pros">Prospects</option><option value="other">Other / free agents</option><option value="all">Everyone</option></select></div><div id="pres" class="pres"></div><div class="bar"><button id="mc">Cancel</button></div>`);
  $('#plv').value=lvl;$('#mc').onclick=closeModal;let tm;
  const go=async()=>{const p=new URLSearchParams({q:$('#pq').value,team:'',pos:group,lvl:$('#plv').value,limit:40,sort:'ovr',dir:'desc'});
    try{const r=await api('/api/players?'+p);$('#pres').innerHTML=r.players.map(s=>`<div data-id="${s.id}"><span>${esc(s.first)} <b>${esc(s.last)}</b> <small>${s.team||((s.parent||'')+' · '+(s.club||''))}</small></span><span>${s.pos} · ${s.age} · <b>${s.ovr}</b></span></div>`).join('')||'<div>No players match.</div>';
      document.querySelectorAll('#pres div[data-id]').forEach(el=>el.onclick=()=>{const id=+el.dataset.id;closeModal();cb(id)})}catch(e){$('#pres').innerHTML='<div>'+esc(e.message)+'</div>'}};
  $('#pq').oninput=()=>{clearTimeout(tm);tm=setTimeout(go,200)};$('#plv').onchange=go;go();$('#pq').focus()}
async function opDone(r){setStatus(r);say(r.message||'Done (not saved yet).','ok');refresh();if(SEL!==null)try{await select(SEL)}catch(e){}}
// ---- portraits: image -> 512x340 DXT5 .dds in <game>\user\portrait_override\<player id>.dds
let _pjs=null;function loadPortraitJs(){return _pjs||(_pjs=new Promise((ok,no)=>{if(window.Portrait)return ok();const s=document.createElement('script');s.src='/portrait.js';s.onload=ok;s.onerror=()=>no(new Error('could not load portrait.js'));document.head.appendChild(s)}))}
function b64(u8){let s='';for(let i=0;i<u8.length;i+=32768)s+=String.fromCharCode.apply(null,u8.subarray(i,i+32768));return btoa(s)}
async function fillThumb(){const p=CUR,t=$('#pThumb');if(!t)return;try{const i=await api('/api/portrait/'+p.id);if(CUR===p&&i.preview)t.innerHTML=`<img src="/api/portrait/${p.id}.png?t=${Date.now()}">`}catch(e){}}
async function doPortrait(file){const p=CUR;let info;try{info=await api('/api/portrait/'+p.id);await loadPortraitJs()}catch(e){return say(e.message,'err')}
  modal(`<h3 style="margin-top:0">Portrait · ${esc(p.first)} ${esc(p.last)}</h3>
    <div class="sub">The game shows this picture on the player screen (id ${info.pid}). Use a head-and-shoulders photo with the face in the middle and the shoulders at the bottom edge; a PNG with a transparent background looks best. It is saved straight away to <code>user/portrait_override</code> (not part of Save) and the game must be restarted to pick up a new file.${info.dir_ok?'':' <b>The portrait_override folder was not found; it will be created.</b>'}</div>
    <div style="display:flex;gap:10px;align-items:center;margin:8px 0;flex-wrap:wrap"><input type="file" id="pFile" accept="image/*"> ${info.has?'<span class="tag">has a custom portrait</span>':'<span class="sub">no custom portrait yet</span>'}${info.preview?`<span class="sub">current:</span><span style="width:110px;border:1px solid var(--line);border-radius:6px;background:repeating-conic-gradient(#8884 0 25%,#0000 0 50%) 0 0/12px 12px"><img src="/api/portrait/${p.id}.png?t=${Date.now()}" style="width:100%;display:block"></span>`:''}</div>
    <div id="pBox" style="position:relative;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:repeating-conic-gradient(#8884 0 25%,#0000 0 50%) 0 0/20px 20px;touch-action:none"><canvas id="pCv" width="512" height="340" style="width:100%;display:block;cursor:grab"></canvas></div>
    <div class="grid2" style="margin-top:8px"><label class="f"><span class="g">Zoom</span><input type="range" id="pZoom" min="20" max="400" value="100"></label>
      <label class="f"><span class="g"><input type="checkbox" id="pBg"> Remove a plain background</span><input type="range" id="pTol" min="0" max="120" value="40"></label></div>
    <div class="sub">Drag the picture to move it. For the background option the colour of the top-left corner is used.</div>
    <div class="bar"><button class="primary" id="pSave" disabled title="Convert the chosen image and save it as the portrait of this player">Save portrait</button>${info.has?'<button id="pDel" title="Remove the portrait of this player and go back to the default silhouette">Remove portrait</button>':''}<button id="mc">Close</button></div>
`);
  $('#mc').onclick=closeModal;
  const cv=$('#pCv'),cx=cv.getContext('2d',{willReadFrequently:true});let img=null,sc=1,base=1,ox=0,oy=0,bgc=[255,255,255];
  const off=document.createElement('canvas');off.width=512;off.height=340;const ox2=off.getContext('2d',{willReadFrequently:true});
  function draw(){ox2.clearRect(0,0,512,340);if(!img)return;ox2.drawImage(img,ox,oy,img.width*sc,img.height*sc);
    const d=ox2.getImageData(0,0,512,340);
    if($('#pBg').checked){const tol=+$('#pTol').value,px=d.data;for(let i=0;i<px.length;i+=4){if(!px[i+3])continue;const dd=Math.hypot(px[i]-bgc[0],px[i+1]-bgc[1],px[i+2]-bgc[2]);if(dd<=tol)px[i+3]=0;else if(dd<tol+30)px[i+3]=Math.round(px[i+3]*(dd-tol)/30)}}
    cx.clearRect(0,0,512,340);cx.putImageData(d,0,0)}
  function sample(){const t=document.createElement('canvas');t.width=t.height=1;const c=t.getContext('2d');c.drawImage(img,0,0,1,1,0,0,1,1);const q=c.getImageData(0,0,1,1).data;bgc=[q[0],q[1],q[2]]}
  const loadFile=f=>{if(!f||!f.type.startsWith('image/'))return say('Drop an image file (png, jpg, webp…).','warn');const u=URL.createObjectURL(f),im=new Image();
    im.onload=()=>{img=im;base=Math.max(512/im.width,340/im.height);sc=base;$('#pZoom').value=100;ox=(512-im.width*sc)/2;oy=0;sample();$('#pSave').disabled=false;draw()};im.onerror=()=>say('That file is not an image the browser can read.','err');im.src=u};
  $('#pFile').onchange=e=>loadFile(e.target.files[0]);
  const bx=$('#pBox');bx.ondragover=e=>{e.preventDefault()};bx.ondrop=e=>{e.preventDefault();e.stopPropagation();loadFile(e.dataTransfer.files[0])};
  window._pasteHook=loadFile;if(file)loadFile(file);
  $('#pZoom').oninput=()=>{if(!img)return;const cxm=256,old=sc;sc=base*(+$('#pZoom').value/100);ox=cxm-(cxm-ox)*sc/old;oy=170-(170-oy)*sc/old;draw()};
  $('#pBg').onchange=$('#pTol').oninput=draw;
  let drag=null;cv.onpointerdown=e=>{if(!img)return;cv.setPointerCapture(e.pointerId);cv.style.cursor='grabbing';drag={x:e.clientX,y:e.clientY,ox,oy}};
  cv.onpointermove=e=>{if(!drag)return;const k=512/cv.getBoundingClientRect().width;ox=drag.ox+(e.clientX-drag.x)*k;oy=drag.oy+(e.clientY-drag.y)*k;draw()};
  cv.onpointerup=()=>{drag=null;cv.style.cursor='grab'};
  $('#pSave').onclick=async()=>{try{const d=cx.getImageData(0,0,512,340),dds=Portrait.toDDS(d.data),png=cv.toDataURL('image/png').split(',')[1];
      const r=await api('/api/portrait/'+p.id,{dds:b64(dds),png});closeModal();say(r.message,'ok');fillThumb()}catch(e){say(e.message,'err')}};
  if($('#pDel'))$('#pDel').onclick=async()=>{try{const r=await api('/api/portrait/'+p.id,{remove:true});closeModal();say(r.message,'ok')}catch(e){say(e.message,'err')}}}
(function(){const D=document.getElementById('detail');
  D.addEventListener('dragover',e=>{if(CUR&&[...(e.dataTransfer.types||[])].includes('Files')){e.preventDefault();D.classList.add('over')}});
  D.addEventListener('dragleave',e=>{if(e.target===D)D.classList.remove('over')});
  D.addEventListener('drop',e=>{D.classList.remove('over');const f=e.dataTransfer.files[0];if(CUR&&f){e.preventDefault();doPortrait(f)}});
  document.addEventListener('paste',e=>{const f=[...(e.clipboardData&&e.clipboardData.files||[])].find(x=>x.type.startsWith('image/'));if(!f)return;
    if($('#modal').style.display==='flex'){if(window._pasteHook&&$('#pCv')){e.preventDefault();window._pasteHook(f)}}else if(CUR&&$('#detail').querySelector('#pPick')){e.preventDefault();doPortrait(f)}})})();
