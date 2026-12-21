const EMPTY_LIST='<div class="hint">No roster is open yet.<br><button class="primary" id="openWelcome">Choose a roster to open</button></div>';
function syncSaveTo(slot){
  if(!slot)return;
  const tgt=$('#target');if(!tgt)return;
  if([...tgt.options].some(o=>o.value===slot)){
    tgt.value=slot;
    confirmSave=false;
    $('#saveBtn').textContent='Save';
  }
}
let LASTST=null;      // the numbers the top bar last showed, so resync() can tell when the page has drifted from the server
function setStatus(s){
  LASTST=[s.loaded,s.edited,s.pending,s.redo,s.undoable].join('|');
  if(META)META.loaded=s.loaded;
  if(s&&s.loaded)syncSaveTo(s.loaded);
  if(typeof TAB!=='undefined'&&TAB==='T')setTimeout(loadTeams,0);
  $('#loaded').textContent=s.loaded?('Loaded: '+s.label):'nothing loaded';
  document.body.classList.toggle('noroster',!s.loaded);
  $('#editedCount').textContent=s.edited+' player'+(s.edited==1?'':'s')+' edited';
  const fl=s.loaded?(s.faceless||0):0;   // players created by an earlier version have no face in game; saving gives them one
  const os=s.loaded?(s.spot_copies||[]):[];   // an earlier Repair line spots left a second copy of a team's line spots (crash); saving takes it off
  $('#saveBtn').disabled=!s.loaded||!(s.edited||fl||os.length);$('#discardBtn').disabled=!s.edited;
  if(!s.edited&&!fl&&!os.length){confirmSave=false;$('#saveBtn').textContent='Save'}
  const fb=$('#faceBanner');if(fb){fb.style.display=fl?'':'none';fb.innerHTML=fl?`<span><b>${fl} created player${fl===1?' has':'s have'} no face in game.</b> They were made with an earlier version of the editor. Press <b>Fix now</b> to give ${fl===1?'him':'each of them'} one of the game's faces (this saves the roster; a backup is made first).</span><button class="primary fixNow" title="Save the open roster now: fixes this and writes any other unsaved edits (a backup is made first)">Fix now</button>`:''}
  const sb=$('#spotsBanner');if(sb){sb.style.display=os.length?'':'none';sb.innerHTML=os.length?`<span><b>Games with ${esc(os.join(' and '))} can crash.</b> Repair line spots in an earlier version of the editor gave a second copy of some of the team's line spots to another roster row. Press <b>Fix now</b> to take the copy off again (this saves the roster; a backup is made first). The player on that row is scratched if he has no other line spot.</span><button class="primary fixNow" title="Save the open roster now: fixes this and writes any other unsaved edits (a backup is made first)">Fix now</button>`:''}
  document.querySelectorAll('.fixNow').forEach(b=>b.onclick=()=>fixNow(s));
  $('#reviewBtn').textContent='Review changes ('+(s.pending||0)+')';
  // Undo and Revert all only work on entries that did not add new rows (a created player cannot be taken back; Discard can)
  $('#jUndo').disabled=!(s.undoable>0);$('#jRedo').disabled=!(s.redo>0);$('#jRevertAll').disabled=!(s.undoable>0);
  $('#log').innerHTML=s.log&&s.log.length?'<b>Unsaved changes</b><br>'+s.log.map(l=>esc(l.who)+': '+esc(l.what)).reverse().join('<br>'):'';
  // a save/copy/restore made a new backup - refresh the Backups section if it is on screen (issue #30)
  if(typeof bkLoad==='function'){const nb=document.querySelector('#toolsNav button[data-sec=backups]');if(nb&&nb.classList.contains('on'))bkLoad()}
  if(JOPEN)jRefresh().catch(()=>{});
}
function fillMeta(){
  const sl=META.slots;
  $('#src').innerHTML=sl.map(s=>`<option value="${s.slot}">${esc(s.label)}${s.note?' — '+esc(s.note):''}${s.writable?'':' (read-only)'}</option>`).join('');
  const defSlot=sl.some(s=>s.slot=='RosterCustom4')?'RosterCustom4':(sl[0]?sl[0].slot:'');
  $('#src').value=defSlot;
  $('#src').onchange=()=>{syncSaveTo($('#src').value)};
  $('#target').innerHTML=sl.filter(s=>s.writable).map(s=>`<option value="${s.slot}">${esc(s.label)}</option>`).join('');
  syncSaveTo(defSlot);
  $('#team').innerHTML='<option value="">All teams</option>'+META.teams.map(t=>`<option>${t}</option>`).join('');
  if(typeof dfoPickInit==='function')dfoPickInit();   // Daily Faceoff team pick (tools.js)
  $('#pleague').innerHTML='<option value="">All leagues</option>'+(META.leagues||[]).map(l=>`<option value="${esc(l.key)}">${esc(l.name)}${l.playable?'':' (not playable)'}</option>`).join('');
  const xfopt=c=>Object.entries(META.xf[c]||{}).map(([k,n])=>[+k,n]).sort((a,b)=>a[1].localeCompare(b[1])).map(([k,n])=>`<option value="${k}">${esc(n)}</option>`).join('');
  $('#xf').innerHTML='<option value="0">— any X-Factor —</option><optgroup label="Skater abilities">'+xfopt('skater')+'</optgroup><optgroup label="Goalie abilities">'+xfopt('goalie')+'</optgroup>';
  const P=META.paths||{};
  $('#pathsInfo').innerHTML=P.ok?`<div>Roster saves</div><div><code>${esc(P.saves)}</code></div><div>Backups</div><div><code>${esc(P.backups)}</code></div><div>Portrait folder</div><div><code>${esc(P.portraits)}</code></div><div>Rosters found</div><div>${P.slots} (${P.writable.length} can be saved to)</div><div>How it was found</div><div>${P.source=='chosen'||P.source=='remembered'?'You picked this folder':'Found automatically'}</div>`:'<div>Status</div><div>No game folder set</div>';
  const hv=$('#helpVer');if(hv)hv.textContent=META.version||'unknown';
  const ua=$('#updAuto');if(ua)ua.checked=!!META.update_notice;
  if(typeof lcInitLeagues==='function')lcInitLeagues();
}
// Update check (issue #32): manual only - the tool never checks on its own.
const updBtn=$('#updBtn');
if(updBtn)updBtn.onclick=async()=>{
  const o=$('#updOut');o.innerHTML='Checking the GitHub releases page…';
  try{const r=await api('/api/update-check');
    if(!r.ok){o.innerHTML='<div class="hint">'+esc(r.error||'check failed')+'</div>';return}
    o.innerHTML=r.update
      ?`<b>A newer version is available: ${esc(r.latest)}</b> — <a href="${esc(r.url)}" target="_blank" rel="noopener">download it from the releases page</a> (nothing is downloaded or installed by this button).`
      :`You are up to date (this copy: ${esc(r.current)}; the latest release: ${esc(r.latest)}).`
  }catch(e){o.innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
};
// Update notice: once a day the page asks the server (which asks GitHub's releases page) whether a newer version is out.
// Quiet when offline, when up to date, or when switched off on the Help page. The answer is remembered in this browser only.
const UPD_DAY=864e5,UPD_RETRY=36e5;
function lsGet(k){try{return localStorage.getItem(k)}catch(e){return null}}
function lsSet(k,v){try{localStorage.setItem(k,v)}catch(e){}}
function hideUpdateBanner(){const b=$('#updBanner');if(b){b.style.display='none';b.innerHTML=''}}
function showUpdateBanner(r){
  const b=$('#updBanner');if(!b||!r||!r.update)return;
  if(lsGet('updDismissed')===r.latest)return;
  const url=String(r.url||'').startsWith('https://github.com/')?r.url:'https://github.com/hilals/nhl27-roster-tool/releases';
  b.innerHTML=`<span>A new version is available: <b>${esc(r.latest)}</b> (you have ${esc(r.current)}).</span><a href="${esc(url)}" target="_blank" rel="noopener">See what's new${r.can_update?'':' and download'}</a>${r.can_update?'<button class="primary" id="updNow" title="Download the new version, restart the editor and keep your settings">Update now</button>':''}<button id="updDismiss" title="Hide this notice until the next version comes out">Dismiss</button>`;
  b.style.display='flex';
  $('#updDismiss').onclick=()=>{lsSet('updDismissed',r.latest);hideUpdateBanner()};
  const un=$('#updNow');if(un)un.onclick=()=>updateNow(r);
}
async function updateNotice(){
  if(!META||!META.update_notice)return;
  let r=null;
  try{r=JSON.parse(lsGet('updCache')||'null')}catch(e){r=null}
  if(!r||r.current!==META.version||Date.now()-(r.at||0)>UPD_DAY){
    try{
      const x=await api('/api/update-check');
      if(x.ok)r={at:Date.now(),update:x.update,latest:x.latest,url:x.url,current:x.current,can_update:!!x.can_update};
      else r={at:Date.now()-UPD_DAY+UPD_RETRY,update:false,current:META.version};      // offline: look again in an hour
      lsSet('updCache',JSON.stringify(r));
    }catch(e){return}
  }
  showUpdateBanner(r);
}
// Update now (packaged build only): the server downloads and checks the new version, then a helper swaps the files and restarts it.
async function updateNow(r){
  if(!confirm('Update to '+r.latest+' now?\n\nThe editor downloads the new version, closes, and starts again by itself. Your settings are kept, and the current version is saved in the "update" folder.\n\nSave your edits first: unsaved edits are lost when the editor restarts.'))return;
  const b=$('#updNow'),reset=()=>{if(b){b.disabled=false;b.textContent='Update now'}};
  if(b){b.disabled=true;b.textContent='Downloading…'}
  try{
    const st=await api('/api/status');
    if(st.edited){say('You have unsaved edits. Save or discard them first, then update.','warn');reset();return}
    await api('/api/update/prepare',{});
    if(b)b.textContent='Restarting…';
    await api('/api/update/apply',{});
  }catch(e){reset();say(e.message,'err');return}
  $('#updBanner').innerHTML='<span>Updating to '+esc(r.latest)+'… the editor is restarting. This page reloads by itself; you can close the old black window.</span>';
  lsSet('updCache','');
  const t0=Date.now(),poll=async()=>{
    try{const m=await fetch('/api/meta').then(x=>x.json());if(m&&m.version&&m.version!==META.version){location.reload();return}}catch(e){}
    if(Date.now()-t0>120000){$('#updBanner').innerHTML='<span>The update is taking longer than expected. Look for the new editor window, or open the update folder next to run_gui.bat and read update.log.</span>';return}
    setTimeout(poll,1500);
  };
  setTimeout(poll,2500);
}
const updAuto=$('#updAuto');
if(updAuto)updAuto.onchange=async()=>{
  try{const r=await api('/api/update-notice',{on:updAuto.checked});META.update_notice=r.update_notice;
    if(r.update_notice)updateNotice();else hideUpdateBanner();
    say(r.update_notice?'The editor will tell you when a new version is out (it checks once a day).':'Update notices are off. You can still press Check for updates.')}
  catch(e){updAuto.checked=!updAuto.checked;say(e.message,'err')}
};
function showSetup(first,err,problem){
  const P=META.paths||{};
  const none=problem==='no_rosters';
  $('#setupStep').style.display=first?'':'none';
  $('#setupTitle').textContent=none?'No Custom Roster found yet':(first?'Where is your NHL 27 Faceoff folder?':'Change game folder');
  $('#setupSub').style.display=none?'none':'';
  $('#setupNone').style.display=none?'':'none';
  $('#setupGo').textContent=none?'Check again':'Use this folder';
  $('#setupCancel').style.display=first?'none':'';
  $('#setupPath').value=none?(P.empty_saves||''):'';$('#setupErr').textContent=err||'';
  const L=P.looked||[];$('#setupLookedBox').style.display=L.length&&!none?'':'none';
  $('#setupLooked').innerHTML=L.map(x=>`<div><code>${esc(x)}</code></div>`).join('');
  $('#setup').classList.add('show');setTimeout(()=>$(none?'#setupGo':'#setupBrowse').focus(),50);
}
$('#setupCancel').onclick=()=>$('#setup').classList.remove('show');
$('#changeFolder').onclick=()=>showSetup(false);
async function useFolder(path){
  $('#setupErr').textContent='';
  try{
    const r=await api('/api/setpaths',{path});
    META=r.meta;fillMeta();CUR=null;SEL=null;
    $('#setup').classList.remove('show');$('#list').innerHTML=EMPTY_LIST;$('#detail').innerHTML='<div class="hint">Select a player.</div>';
    setStatus(await api('/api/status'));
    say('Using '+META.paths.saves+' — '+META.paths.slots+' rosters found.');
    showWelcome();
  }catch(e){
    if(e.code==='no_rosters'){const had=!!(META.paths&&META.paths.ok);META.paths=Object.assign({},META.paths,{empty_saves:path});showSetup(!had,'','no_rosters')}
    else{showSetup(!(META.paths&&META.paths.ok),e.message);$('#setupPath').value=path}
  }
}
$('#setupGo').onclick=()=>{const v=$('#setupPath').value.trim();if(!v){$('#setupErr').textContent='Type or paste a folder path, or press Browse.';return}useFolder(v)};
$('#setupPath').addEventListener('keydown',e=>{if(e.key==='Enter')$('#setupGo').click()});
$('#setupBrowse').onclick=async()=>{
  const b=$('#setupBrowse');b.disabled=true;b.textContent='Waiting for the folder window…';$('#setupErr').textContent='';
  try{const r=await api('/api/browse',{});if(r.path){$('#setupPath').value=r.path;useFolder(r.path)}}
  catch(e){$('#setupErr').textContent=e.message}
  finally{b.disabled=false;b.textContent='Browse…'}
};
async function init(){
  META=await api('/api/meta');fillMeta();
  updateNotice();
  document.body.classList.toggle('noroster',!META.loaded);
  if(!META.paths||!META.paths.ok){showSetup(true,'',META.paths&&META.paths.problem);return}
  if(META.loaded){setStatus(await api('/api/status'));refresh()}
  else showWelcome();
}
// Step 2 of the first run: the game folder is known but no roster is open, so ask which one to open.
function showWelcome(){
  const sl=(META&&META.slots)||[];
  if(!sl.length||(META&&META.loaded))return;
  $('#welcomeSlot').innerHTML=sl.map(x=>`<option value="${esc(x.slot)}">${esc(x.label)}${x.note?' — '+esc(x.note):''}</option>`).join('');
  $('#welcomeErr').textContent='';
  $('#welcome').classList.add('show');setTimeout(()=>$('#welcomeLoad').focus(),50);
}
$('#welcomeNo').onclick=()=>$('#welcome').classList.remove('show');
$('#welcomeLoad').onclick=async()=>{
  const slot=$('#welcomeSlot').value,b=$('#welcomeLoad');
  b.disabled=true;b.textContent='Loading…';$('#welcomeErr').textContent='';
  try{await loadSlot(slot);$('#welcome').classList.remove('show')}
  catch(e){$('#welcomeErr').textContent=e.message}
  finally{b.disabled=false;b.textContent='Load roster'}
};
document.addEventListener('click',e=>{if(e.target&&e.target.id==='openWelcome')showWelcome()});
async function fillCopy(){
  const b=(await api('/api/backups')).backups;
  $('#copySrc').innerHTML='<optgroup label="Rosters">'+META.slots.map(x=>`<option value="${x.slot}">${esc(x.label)}</option>`).join('')+'</optgroup><optgroup label="Backups (newest first)">'+b.map(x=>`<option value="backup:${esc(x.name)}">${esc(x.name)} — ${x.when}${x.from?' — was '+esc(x.from):''}</option>`).join('')+'</optgroup>';
  $('#copyDst').innerHTML=META.slots.filter(x=>x.writable).map(x=>`<option value="${x.slot}">${esc(x.label)}</option>`).join('');
}
$('#copyToggle').onclick=async()=>{const p=$('#copyPanel');if(p.style.display==='none'){await fillCopy();p.style.display='block'}else p.style.display='none'};
let confirmCopy=false;
function resetCopy(){confirmCopy=false;$('#copyBtn').textContent='Copy'}
$('#copyCancel').onclick=()=>{resetCopy();$('#copyPanel').style.display='none'};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#copyPanel').style.display!=='none')$('#copyCancel').click()});
['copySrc','copyDst'].forEach(id=>$('#'+id).onchange=()=>{confirmCopy=false;$('#copyBtn').textContent='Copy'});
$('#copyBtn').onclick=async()=>{
  const src=$('#copySrc').value,dst=$('#copyDst').value;
  if(!confirmCopy){confirmCopy=true;$('#copyBtn').textContent='Click again to overwrite '+$('#copyDst').selectedOptions[0].textContent;return}
  confirmCopy=false;$('#copyBtn').textContent='Copy';
  const main=dst===META.main_slot;
  if(main&&!confirm('That is your MAIN roster. It will be overwritten (its current content is backed up first). Continue?'))return;   // issue #30
  const body={source:src,target:dst};if(main)body.confirm_main=true;
  try{const r=await api('/api/copy',body);setStatus(r);refresh();if(SEL!==null)select(SEL).catch(()=>{});
    say(`Copied into ${r.saved_label}. Backup of what was there: ${r.backup||'none'}. Check: ${r.crc_bad.length?'FAILED '+r.crc_bad.join(','):'ok'}.`,r.crc_bad.length?'err':'ok')}catch(e){say(e.message,'err')}
};
// The page can show other numbers than the server holds (an action failed half-way, another window): ask the server again.
async function resync(){
  try{const s=await api('/api/status');if([s.loaded,s.edited,s.pending,s.redo,s.undoable].join('|')!==LASTST){setStatus(s);refresh()}}catch(e){}
}
window.addEventListener('focus',resync);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)resync()});
async function loadSlot(s,force){
  const st=await api('/api/load',force?{slot:s,force:true}:{slot:s});
  $('#src').value=s;
  setStatus(st);
  syncSaveTo(st.loaded||s);
  SEL=null;
  $('#detail').innerHTML='<div class="hint">Select a player.</div>';
  refresh();
  say('Loaded '+$('#src').selectedOptions[0].textContent.split(' — ')[0]);
}
$('#loadBtn').onclick=async()=>{
  const s=$('#src').value;
  if(!s)return say('Choose a roster from the dropdown first.','warn');
  try{await loadSlot(s)}
  catch(e){
    if(e.code==='unsaved_edits'){
      // do not just refuse: the user came to load, so offer to throw the unsaved edits away (nothing is thrown away unasked)
      await resync();
      if(confirm('The open roster has unsaved edits. Discard them and load '+$('#src').selectedOptions[0].textContent.split(' — ')[0]+'?\n\nThey are not saved anywhere, so this cannot be undone.')){
        try{await loadSlot(s,true)}catch(e2){say(e2.message,'err')}
      }else say('Nothing loaded: the unsaved edits are still there. Save them, or press Discard.','warn');
      return;
    }
    say(e.message,'err');await resync();
  }
};
// Review-changes drawer (issue #23): lists the in-memory journal of everything not
// saved yet, newest first, grouped by player; per-entry Revert, plus Undo/Redo/Revert all.
let JOPEN=false;
async function jRefresh(){
  if(!JOPEN)return;
  const es=(await api('/api/pending')).entries||[],box=$('#jList');
  if(!es.length){box.innerHTML='<div class="hint">No unsaved changes yet — every edit lands here before you press Save.</div>';return}
  let html=es.some(e=>e.revertible)?'':'<div class="hint" style="margin-bottom:6px">None of these can be undone one by one: they added new players (rows), and the game tables cannot shrink again. Press <b>Discard</b> in the top bar to throw all unsaved edits away.</div>',cur='~';
  es.forEach(e=>{
    const head=e.names&&e.names.length?e.names.join(' / '):'Roster-wide';
    if(head!==cur){cur=head;html+='<div class="jgrp">'+esc(head)+'</div>'}
    html+='<div class="jrow"><span class="jkind">'+esc(e.kind)+'</span><span class="jlab">'+esc(e.label||e.kind)+'</span><span class="jwhen">'+esc(e.when||'')+'</span>'+
      (e.revertible?'<button class="jrev" data-id="'+e.id+'" title="Revert this change only">Revert</button>':'<span class="jno">added new rows - cannot be undone (Discard clears it)</span>')+'</div>';
  });
  box.innerHTML=html;
  box.querySelectorAll('.jrev').forEach(b=>{b.onclick=async()=>{
    try{const s=await api('/api/journal/revert',{id:+b.dataset.id});setStatus(s);say('Reverted: '+(s.reverted||''));await jRefresh();refresh();reloadCard()}
    catch(err){say(err.message,'err')}}});
}
function jOpen(){JOPEN=true;$('#journalDrawer').style.display='block';jRefresh().catch(()=>{})}
function jClose(){JOPEN=false;$('#journalDrawer').style.display='none'}
$('#reviewBtn').onclick=()=>{$('#journalDrawer').style.display==='none'?jOpen():jClose()};
$('#jClose').onclick=jClose;
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('#journalDrawer').style.display!=='none')jClose()});
// Reload the open player card after Undo / Redo / Revert (issue 20): without it the card kept
// showing the value just taken back, and pressing Apply would write that value again.
// A player who no longer loads closes the card quietly instead of showing an error.
async function reloadCard(){
  if(SEL===null)return;
  try{CUR=await api('/api/player/'+SEL);render()}
  catch(e){SEL=null;CUR=null;$('#detail').innerHTML='<div class="hint">Select a player.</div>'}
}
async function jAct(p,done){
  try{const s=await api(p,{});setStatus(s);say(done(s));await jRefresh();refresh();reloadCard()}
  catch(err){say(err.message,'err');await resync()}
}
$('#jUndo').onclick=()=>jAct('/api/journal/undo',s=>'Undid: '+(s.undone||''));
$('#jRedo').onclick=()=>jAct('/api/journal/redo',s=>'Redone: '+(s.redone||''));
$('#jRevertAll').onclick=()=>{
  if(!confirm('Revert every unsaved change? You can bring them back one by one with Redo.'))return;
  jAct('/api/journal/undoall',s=>'Reverted '+(s.undone||0)+' change'+(s.undone==1?'':'s'));
};
