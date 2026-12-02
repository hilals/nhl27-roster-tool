// Portrait library (Tools tab, issue #27): the file grid over user/portrait_override,
// replace / remove / re-link, placeholder creation and bulk import by file name.
// All events use addEventListener (no inline handlers).
let PLDATA=null;
async function plLoad(){
  const out=$('#plOut');out.innerHTML='<div class="hint">Scanning the portrait folder…</div>';
  try{PLDATA=await api('/api/portraits');plGrid(PLDATA)}catch(e){out.innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
function plCard(f){
  const p=f.player;
  const img=f.preview
    ?`<img src="/api/portraits/${f.id}.png?t=${Date.now()}" alt="">`
    :(f.real?'<span class="sub">no preview</span>':'<span class="sub">no portrait yet</span>');
  const name=p?p.name:'Unknown (id '+f.id+')';
  const sub=p?esc(p.team):'file is not in the open roster';
  return `<div class="plcard" data-fid="${f.id}" data-orphan="${p?0:1}" data-pid="${p?p.id:-1}" tabindex="0" title="Press Enter to replace this picture">
    <div class="plimg">${img}</div>
    <div class="plname" title="${esc(name)}">${esc(name)}</div>
    <div class="plsub">${sub}</div>
    <div class="plact">
      <button class="plSet" title="Replace the picture of this player with an image file (converted automatically)">Replace</button>
      <button class="plRm" title="${p?'Remove the portrait of this player (back to the silhouette)':'Delete this portrait file'}">Remove</button>
      ${p?`<button class="plRel" title="Move this portrait to another player"${f.real?'':' disabled'}>Re-link</button>`:''}
    </div></div>`;
}
function plGrid(r){
  $('#plOut').innerHTML=`<div class="rcsum" style="margin-top:4px">${r.files.length} file(s) in <code>${esc(r.dir)}</code>${r.dir_ok?'':' <b>- the portrait_override folder was not found; it will be created when a picture is saved</b>'}.</div>`
    +(r.files.length?`<div class="plgrid">${r.files.map(plCard).join('')}</div>`:'<div class="hint">No portrait files yet. Use Import portraits from files, or the Portrait button on a player page.</div>')
    +(r.missing.length?`<h3>Created players without a portrait (${r.missing.length})</h3><div class="sub">These show as a grey silhouette in the game until they get a picture.</div><div class="plmissrow">${r.missing.map(x=>`<div class="plmiss"><span><b>${esc(x.name)}</b> <small>${x.pos} · ${esc(x.team)}</small></span><button class="plPh" data-mid="${x.id}" title="Create the placeholder file so the game tracks this player">Create placeholder</button></div>`).join('')}</div>`:'');
}
// encode an image file to a 512x340 DXT5 .dds (+ png preview) with the existing portrait.js encoder
async function plEncode(file){
  await loadPortraitJs();
  return new Promise(ok=>{
    const u=URL.createObjectURL(file),im=new Image();
    im.onload=()=>{
      const cv=document.createElement('canvas');cv.width=512;cv.height=340;
      const cx=cv.getContext('2d',{willReadFrequently:true});cx.imageSmoothingQuality='high';
      const sc=Math.max(512/im.width,340/im.height);
      cx.drawImage(im,0,0,im.width*sc,im.height*sc);
      const d=cx.getImageData(0,0,512,340);
      const dds=Portrait.toDDS(d.data);
      const png=cv.toDataURL('image/png').split(',')[1];
      URL.revokeObjectURL(u);
      ok({dds:b64(dds),png});
    };
    im.onerror=()=>{URL.revokeObjectURL(u);ok(null)};
    im.src=u;
  });
}
async function plSetFile(file,target){
  const enc=await plEncode(file);
  if(!enc)throw new Error('that file is not an image the browser can read');
  return api('/api/portraits',{op:'set',id:target.orphan?target.fid:target.pid,orphan:target.orphan,dds:enc.dds,png:enc.png});
}
function plAfter(r){say(r.message,'ok');const out=$('#plOut');out.innerHTML='';PLDATA=r;plGrid(r)}
function plRelink(tgt){
  modal(`<h3 style="margin-top:0">Re-link a portrait</h3>
    <div class="sub">Choose the player who should keep this picture. If that player already has a portrait, it is moved to the backup folder first.</div>
    <div class="filters" style="padding:0 0 8px;border:0"><input id="plrq" placeholder="Search name…" autocomplete="off"></div>
    <div id="plrres" class="pres"></div><div class="bar"><button id="mc">Cancel</button></div>`);
  document.getElementById('mc').addEventListener('click',closeModal);
  const q=document.getElementById('plrq');let tm;
  const go=async()=>{const p=new URLSearchParams({q:q.value,team:'',pos:'',lvl:'all',limit:40,sort:'ovr',dir:'desc'});
    try{const r=await api('/api/players?'+p);
      document.getElementById('plrres').innerHTML=r.players.map(s=>`<div data-id="${s.id}"><span>${esc(s.first)} <b>${esc(s.last)}</b> <small>${s.team||((s.parent||'')+' · '+(s.club||''))}</small></span><span>${s.pos} · ${s.age} · <b>${s.ovr}</b></span></div>`).join('')||'<div>No players match.</div>';
      document.querySelectorAll('#plrres div[data-id]').forEach(el=>el.addEventListener('click',()=>{
        const id=+el.dataset.id;
        if(id===tgt.pid){say('That is the same player.', 'warn');return}
        closeModal();
        api('/api/portraits',{op:'relink',id:tgt.orphan?tgt.fid:tgt.pid,to:id,orphan:tgt.orphan}).then(r=>plAfter(r)).catch(e=>say(e.message,'err'));
      }))}
    catch(e){document.getElementById('plrres').innerHTML='<div>'+esc(e.message)+'</div>'}};
  q.addEventListener('input',()=>{clearTimeout(tm);tm=setTimeout(go,200)});
  go();q.focus();
}
// one listener for every card / placeholder button (cards are re-created on each refresh)
document.getElementById('plOut').addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.classList.contains('plPh')){
    try{const a=await api('/api/portraits',{op:'placeholder',id:+b.dataset.mid});say(a.message,'ok');const r=await api('/api/portraits');PLDATA=r;plGrid(r)}catch(err){say(err.message,'err')}
    return;
  }
  const card=b.closest('.plcard');if(!card)return;
  const ds=card.dataset,tgt={orphan:ds.orphan==='1',fid:+ds.fid,pid:+ds.pid};
  if(b.classList.contains('plSet')){
    const inp=document.getElementById('plImport');
    inp.value='';
    inp.addEventListener('change',async()=>{const f=inp.files[0];if(!f)return;say('Converting…');
      try{const a=await plSetFile(f,tgt);plAfter(a)}catch(err){say(err.message,'err')}},{once:true});
    inp.click();
  }else if(b.classList.contains('plRm')){
    const q=tgt.orphan
      ?'Delete this portrait file? The current file is kept in the backup folder.'
      :'Remove the portrait of this player? He goes back to the silhouette; the current file is kept in the backup folder.';
    if(!confirm(q))return;
    try{const a=await api('/api/portraits',{op:'remove',id:tgt.orphan?tgt.fid:tgt.pid,orphan:tgt.orphan});plAfter(a)}catch(err){say(err.message,'err')}
  }else if(b.classList.contains('plRel')){
    plRelink(tgt);
  }
});
// keyboard: a focused card responds to Enter / Space with its primary action (Replace)
document.getElementById('plOut').addEventListener('keydown',e=>{
  if(e.key!=='Enter'&&e.key!==' ')return;
  const card=e.target.closest?e.target.closest('.plcard'):null;
  if(!card)return;
  e.preventDefault();
  card.querySelector('.plSet').click();
});
document.getElementById('plImportBtn').addEventListener('click',()=>{
  const inp=document.getElementById('plImport');
  inp.value='';
  inp.addEventListener('change',async()=>{
    const files=[...inp.files];if(!files.length)return;
    inp.value='';
    say('Matching '+files.length+' file(s) by name…');
    let matches;
    try{matches=(await api('/api/portraits',{op:'match',names:files.map(f=>f.name)})).matches}
    catch(err){return say(err.message,'err')}
    let okN=0;const fail=[];
    for(const f of files){
      const hit=matches[f.name];
      if(!hit){fail.push(f.name);continue}
      try{await plSetFile(f,{orphan:false,fid:hit.id,pid:hit.id});okN++}
      catch(err){fail.push(f.name+' ('+err.message+')')}
    }
    let r;try{r=await api('/api/portraits')}catch(err){return say(err.message,'err')}
    PLDATA=r;plGrid(r);
    say(okN+' picture(s) imported.'+(fail.length?' Not imported: '+fail.join(', '):''),fail.length?'warn':'ok');
    if(fail.length){
      const d=document.createElement('div');d.className='issues';
      d.innerHTML='<b>'+esc(fail.length)+' file(s) were not imported</b> - name them like the player, e.g. "Connor McDavid.png" or "McDavid, Connor.png": '+fail.map(x=>'<div>'+esc(x)+'</div>').join('');
      document.getElementById('plOut').prepend(d);
    }
  },{once:true});
  inp.click();
});
document.getElementById('plRefresh').addEventListener('click',()=>plLoad());
