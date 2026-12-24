// tools tab
const ROLES={F:{1:'Franchise',2:'Elite',3:'Top 6 F',4:'Top 9 F',5:'Bottom 6 F',6:'AHL Top 6 F',7:'AHL Bottom 6 F'},D:{1:'Franchise',2:'Elite',3:'Top 4 D',4:'Top 6 D',5:'7th D',6:'AHL Top 2 D'},G:{1:'Franchise',2:'Elite',3:'Starter',4:'Fringe Starter',5:'Backup'}};
function fillRoles(){const g=GRP[$('#cPos').value];$('#cRole').innerHTML=Object.entries(ROLES[g]).map(([k,v])=>`<option value="${k}"${(g=='G'?5:6)==k?' selected':''}>${k} — ${v}</option>`).join('')}
$('#cPos').onchange=()=>{fillRoles();CREPL=null;$('#cWho').textContent='nobody chosen'};fillRoles();
$('#cDT').innerHTML='<option value="">—</option>'+['ANA','BOS','BUF','CGY','CAR','CHI','COL','CBJ','DAL','DET','EDM','FLA','LAK','MIN','MTL','NSH','NJD','NYI','NYR','OTT','PHI','PIT','SJS','SEA','STL','TBL','TOR','UTA','VAN','VGK','WSH','WPG'].map(t=>`<option>${t}</option>`).join('')+
  // moved franchises: the game files their picks under the club that plays there now (nhlapi.DRAFT_TEAM_ALIAS)
  '<option value="ARI">ARI (shown as Utah)</option><option value="ATL">ATL (shown as Winnipeg)</option>';
let CREPL=null;
$('#cPick').onclick=()=>pickPlayer('Which player does the new player replace?','He becomes a free agent; the new player gets his roster row. Use a spare, a scratch or an AHL / junior filler.',GRP[$('#cPos').value],'ahl',id=>{CREPL=id;api('/api/player/'+id).then(p=>$('#cWho').textContent=p.first+' '+p.last+' ('+(p.team||p.club)+')')});
const placeTeam=()=>$('input[name=cPlace]:checked').value==='team';
document.querySelectorAll('input[name=cPlace]').forEach(r=>r.onchange=()=>{$('#cReplRow').style.display=placeTeam()?'flex':'none'});
$('#cGo').onclick=async()=>{if(placeTeam()&&CREPL===null)return say('Choose the player to replace first, or pick Free agent.','warn');
  try{const r=await api('/api/create',{first:$('#cFirst').value,last:$('#cLast').value,pos:$('#cPos').value,dob:$('#cDob').value,number:$('#cNum').value,ovr:$('#cOvr').value,role:$('#cRole').value,pot:$('#cPot').value,country:$('#cCountry').value,
      draft_year:$('#cDY').value,draft_pick:$('#cDP').value,draft_round:$('#cDR').value,draft_team:$('#cDT').value,replace_id:placeTeam()?CREPL:null});CREPL=null;$('#cWho').textContent='nobody chosen';setStatus(r);say(r.message+' (not saved yet)','ok');refresh()}catch(e){say(e.message,'err')}};
document.querySelectorAll('#toolsNav button').forEach(b=>b.onclick=()=>{document.querySelectorAll('#toolsNav button').forEach(x=>x.classList.toggle('on',x===b));document.querySelectorAll('.tsec').forEach(s=>s.classList.toggle('on',s.dataset.sec===b.dataset.sec));if(b.dataset.sec==='backups')bkLoad();if(b.dataset.sec==='ahlsync')ahlLoadInfo();if(b.dataset.sec==='myr')myrLoad()});
let CSVTEXT='';
$('#shareBtn').onclick=async()=>{const o=$('#shareOut');o.textContent='Building the zip...';
  try{const r=await fetch('/api/exportpkg?title='+encodeURIComponent($('#shareTitle').value));
    if(!r.ok){const j=await r.json();throw new Error(j.error||r.statusText)}
    const cd=r.headers.get('Content-Disposition')||'',fn=(cd.match(/filename="([^"]+)"/)||[])[1]||'roster.zip';
    const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download=fn;document.body.appendChild(a);a.click();a.remove();
    o.textContent='Downloaded '+fn+'. Send that file; the installer is inside.'}
  catch(e){o.textContent='';say(e.message,'warn')}};
$('#diagBtn').onclick=async()=>{const o=$('#diagOut');o.textContent='Building the bundle...';
  try{const r=await fetch('/api/diagnostics');
    if(!r.ok){const j=await r.json();throw new Error(j.error||r.statusText)}
    const cd=r.headers.get('Content-Disposition')||'',fn=(cd.match(/filename="([^"]+)"/)||[])[1]||'diagnostics.zip';
    const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download=fn;document.body.appendChild(a);a.click();a.remove();
    o.textContent='Downloaded '+fn+'. Attach it when you ask for support.'}
  catch(e){o.textContent='';say(e.message,'warn')}};
$('#csvPrev').onclick=async()=>{const f=$('#csvFile').files[0];if(!f)return say('Choose a CSV file first.','warn');CSVTEXT=await f.text();
  try{const r=await api('/api/import',{csv:CSVTEXT,apply:false});
    $('#csvOut').innerHTML=`<div class="sub" style="margin-top:8px">${r.players} player(s) would change${r.errors.length?', '+r.errors.length+' line(s) skipped':''}.</div>`+(r.errors.length?'<div class="issues">'+r.errors.map(x=>'<div>'+esc(x)+'</div>').join('')+'</div>':'')+
      '<table class="tbl">'+r.changes.map(c=>`<tr><td>${esc(c.name)}</td><td>${esc(JSON.stringify(c.changes))}</td></tr>`).join('')+'</table>'+(r.players?'<div class="bar"><button class="primary" id="csvApply" title="Apply the previewed CSV changes to the open roster">Apply these changes</button></div>':'');
    if(r.players)$('#csvApply').onclick=async()=>{try{const a=await api('/api/import',{csv:CSVTEXT,apply:true});setStatus(a);say(a.players+' player(s) changed (not saved yet).'+(a.errors.length?' Problems: '+a.errors.join('; '):''),a.errors.length?'warn':'ok');$('#csvOut').innerHTML='';refresh()}catch(e){say(e.message,'err')}}}catch(e){say(e.message,'err')}};
// Roster patch (issue #26, plan item 26): export the open roster's card
// changes as a .nhlpatch.json, or import one - preview what it changes, then
// apply. This is new code, so the handlers use addEventListener (not .onclick).
let PATCHDOC=null;
$('#patchExp').addEventListener('click',async()=>{
  try{const r=await api('/api/patch/export');
    const d=new Date(),p=n=>String(n).padStart(2,'0');
    const fn='roster_patch_'+d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+'_'+p(d.getHours())+'_'+p(d.getMinutes())+'.nhlpatch.json';
    dfoDownload(fn,JSON.stringify(r,null,2),'application/json');
    say('Downloaded '+fn+' ('+r.players.length+' change(s)). Send that file to apply the changes elsewhere.','ok')}
  catch(e){say(e.message,'err')}});
$('#patchPrev').addEventListener('click',async()=>{const f=$('#patchFile').files[0];if(!f)return say('Choose a .nhlpatch.json file first.','warn');
  try{PATCHDOC=JSON.parse(await f.text());
    const r=await api('/api/patch/preview',{patch:PATCHDOC});
    const rows=r.records.map(x=>{
      const rec=x.record;const teamHint=rec.team?' <span class="hint">'+esc(rec.team)+'</span>':'';
      let body;
      if(x.status==='conflict'){
          body='<div style="color:#e66">'+esc(x.reason)+'</div>';
          (x.matches||[]).forEach(m=>{body+='<div class="hint"> - '+esc(m.name)+' ('+esc(m.team)+' '+esc(m.pos)+' '+m.ovr+')</div>'});
      }else{
          body='<div>'+esc(x.reason||'will apply')+'</div>';
        if(x.match&&x.match.team&&x.match.team!=='FA')body+='<div class="hint">matches '+esc(x.match.name)+' on '+esc(x.match.team)+'</div>';
        (x.warnings||[]).forEach(w=>{body+='<div class="hint">'+esc(w)+'</div>'});
      }
      return '<tr><td>'+esc(rec.op)+' '+esc(x.name)+teamHint+'</td><td class="'+(x.status==='conflict'?'miss':'')+'">'+body+'</td></tr>'}).join('');
    $('#patchOut').innerHTML='<div class="sub" style="margin-top:8px">'+r.ok+' of '+r.records.length+' change(s) can be applied'+(r.conflicts?', '+r.conflicts+' conflict(s)':'')+'.</div>'+
      (r.records.length?('<table class="tbl">'+rows+'</table>'):('<div class="hint">This patch has no records.</div>'))+
      (r.ok?'<div class="bar"><button class="primary" id="patchApply" title="Apply the patch to the open roster (not saved until you press Save)">Apply these changes</button></div>':'');
    if(r.ok)$('#patchApply').addEventListener('click',async()=>{
      try{const a=await api('/api/patch/apply',{patch:PATCHDOC});setStatus(a);PATCHDOC=null;
          say(a.message+(a.applied.length?' (not saved yet)':''),a.skipped.length?'warn':'ok');$('#patchOut').innerHTML='';$('#patchFile').value='';refresh()}
      catch(e){say(e.message,'err')}});
  }catch(e){say(e.message,'err')}});
const afBtn=$('#afBtn');if(afBtn)afBtn.onclick=async()=>{try{const r=await api('/api/autofix',{});setStatus(r);say(r.message,r.failed.length?'warn':'ok');refresh();$('#fixOut').innerHTML=''}catch(e){say(e.message,'err')}};
$('#dfPrev').addEventListener('click',async()=>{const country=$('#dfCountry').checked;$('#fixOut').innerHTML='<div class="hint">Working… (downloads each player\'s NHL page)</div>';
  try{const r=await api('/api/draftfix',{apply:false,country});const n=r.drafts+r.countries;
    $('#fixOut').innerHTML=`<div class="sub">${r.drafts} player(s) would get their draft, ${r.countries} their country.</div><div class="issues">${r.lines.map(x=>'<div>'+esc(x)+'</div>').join('')}</div>`+(n?'<div class="bar"><button class="primary" id="dfGo" title="Fill in the listed draft and country values">Apply</button></div>':'');
    if($('#dfGo'))$('#dfGo').addEventListener('click',async()=>{$('#fixOut').innerHTML='<div class="hint">Working…</div>';try{const a=await api('/api/draftfix',{apply:true,country});setStatus(a);say(a.message+' (not saved yet).','ok');$('#fixOut').innerHTML='';refresh()}catch(e){say(e.message,'err')}})}
  catch(e){$('#fixOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}});
$('#parkPrev').onclick=async()=>{$('#fixOut').innerHTML='<div class="hint">Working… (about a minute)</div>';
  try{const r=await api('/api/park',{apply:false});$('#fixOut').innerHTML=`<div class="sub">${r.moved} player(s) would be sent to their farm team, ${r.parent_fixes} farm-team player(s) would get the right owning NHL club.</div><div class="issues">${r.lines.map(x=>'<div>'+esc(x)+'</div>').join('')}</div>`+(r.moved||r.parent_fixes?'<div class="bar"><button class="primary" id="parkGo" title="Move the listed players to their farm teams">Apply</button></div>':'');
    if($('#parkGo'))$('#parkGo').onclick=async()=>{$('#fixOut').innerHTML='<div class="hint">Working…</div>';try{const a=await api('/api/park',{apply:true});setStatus(a);say(a.moved+' player(s) sent to their farm team (not saved yet).','ok');$('#fixOut').innerHTML='';refresh()}catch(e){say(e.message,'err')}}}catch(e){$('#fixOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}};
const rc={rows:[],sel:new Set(),sort:'team',dir:1,q:'',kind:'move',info:null,busy:false};
const rcKey=x=>x.id!=null?'p'+x.id:'a'+x.api_id;
function rcVisible(){
  const L=rc.rows.filter(x=>(rc.kind==='all'||rc.kind===x.kind)&&(!rc.q||(x.name+' '+x.team+' '+x.where+' '+(x.pos||'')).toLowerCase().includes(rc.q)));
  if(rc.sort==='team'&&(rc.kind==='release'||rc.kind==='freeagent')){L.sort((a,b)=>(b.ovr||0)-(a.ovr||0)||a.name.localeCompare(b.name));return L}   // best first: the real free agents are at the top
  const k=rc.sort;L.sort((a,b)=>(String(a[k]||'').localeCompare(String(b[k]||''),undefined,{sensitivity:'base'})*rc.dir)||a.name.localeCompare(b.name));return L}
function rcCounts(){let mv=0,cr=0,rl=0;rc.rows.forEach(x=>{if(rc.sel.has(rcKey(x)))x.kind==='missing'?cr++:rcOpt(x)?rl++:mv++});return{mv,cr,rl}}
// issue #122: a release row is only ticked on purpose - the "all shown" boxes skip it unless the Release filter is on
const rcOpt=x=>x.kind==='release'||x.kind==='freeagent';
const rcTick=x=>x.kind!=='parked'||x.spot;   // a farm-team player is tickable when he can come up on a new roster spot
const rcPick=x=>rcTick(x)&&((!rcOpt(x)&&x.kind!=='stuck'&&x.kind!=='parked')||rc.kind===x.kind);   // release, cannot-place and new-spot rows are only ticked on purpose
function rcTable(){
  const V=rcVisible(),H=[['name','Player'],['pos','Pos'],['team','Should be on'],['where','Currently on']];
  const SV=V.filter(rcPick);const allOn=SV.length&&SV.every(x=>rc.sel.has(rcKey(x)));
  $('#rcTbl').innerHTML='<table><thead><tr><th style="width:30px;cursor:default"><input type="checkbox" id="rcHead"'+(allOn?' checked':'')+'></th>'+H.map(h=>`<th data-k="${h[0]}" class="${rc.sort===h[0]?'on':''}">${h[1]}${rc.sort===h[0]?(rc.dir>0?' ▲':' ▼'):''}</th>`).join('')+'</tr></thead><tbody>'
   +V.map(x=>{const k=rcKey(x);return `<tr class="rcrow${rc.sel.has(k)?' on':''}${rcTick(x)?'':' parked'}" data-key="${k}"><td>${!rcTick(x)?'':'<input type="checkbox"'+(rc.sel.has(k)?' checked':'')+'>'}</td><td>${esc(x.name)}</td><td>${esc(x.pos||'')}</td><td>${esc(x.team)}</td><td class="${x.id==null?'miss':''}">${x.id==null?'not in the game':esc(x.where)}${x.kind==='parked'?' <span class="hint">- nobody on the NHL roster to swap with'+(x.spot?`: tick to call him up on a new roster spot (${esc(x.team)} ${x.spots} → ${x.spots+1})`:', and no new roster spot: '+esc(x.spot_why||''))+'</span>':''}${rcOpt(x)?` <span class="hint">- age ${esc(x.age)}${x.ovr?', overall '+x.ovr:''}: ${x.kind==='release'?'retired?':'free agent?'} on no real NHL list</span>`:''}${x.kind==='stuck'?` <span class="hint">- cannot be placed: ${esc(x.why||'')}</span>`:''}${x.kind==='callup'?(x.carry?` <span class="hint">- comes up and takes his roster spot with him; nobody goes down</span>`:` <span class="hint">- takes ${esc(x.swap_name)}'s NHL spot (${esc(x.swap_pos||'')}${x.swap_ovr?' '+x.swap_ovr:''}); he goes down</span>`):''}</td></tr>`}).join('')+'</tbody></table>';
  const c=rcCounts();$('#rcRel').textContent='Release selected ('+c.rl+')';$('#rcRel').disabled=rc.busy||!c.rl;$('#rcRet').textContent='Retire selected ('+c.rl+')';$('#rcRet').disabled=rc.busy||!c.rl;$('#rcMove').textContent='Apply selected ('+c.mv+')';$('#rcMove').disabled=rc.busy||!c.mv;
  $('#rcMake').textContent='Create missing ('+c.cr+')';$('#rcMake').disabled=rc.busy||!c.cr;
  $('#rcCnt').textContent=V.length+' shown, '+(c.mv+c.cr+c.rl)+' selected';
  $('#rcHead').onchange=e=>{SV.forEach(x=>e.target.checked?rc.sel.add(rcKey(x)):rc.sel.delete(rcKey(x)));rcTable()};
  $('#rcTbl').querySelectorAll('th[data-k]').forEach(th=>th.onclick=()=>{const k=th.dataset.k;if(rc.sort===k)rc.dir=-rc.dir;else{rc.sort=k;rc.dir=1}rcTable()});
  $('#rcTbl').querySelectorAll('tr.rcrow:not(.parked)').forEach(tr=>tr.onclick=()=>{const k=tr.dataset.key;rc.sel.has(k)?rc.sel.delete(k):rc.sel.add(k);rcTable()});
}
function rcDraw(r,log){
  rc.rows=r.not_on_team;rc.info=r;const keep=new Set(rc.rows.map(rcKey));rc.sel=new Set([...rc.sel].filter(k=>keep.has(k)));
  const nm=rc.rows.filter(x=>x.kind==='missing').length,np=rc.rows.filter(x=>x.kind==='parked').length,nc=rc.rows.filter(x=>x.kind==='callup').length,nn=rc.rows.filter(x=>x.kind==='number').length,nr=rc.rows.filter(x=>x.kind==='release').length,nf=rc.rows.filter(x=>x.kind==='freeagent').length,ns=rc.rows.filter(x=>x.kind==='stuck').length,nw=rc.rows.length-nm-np-nn-nc-nr-nf-ns;
  if(rc.kind==='move'&&!nw)rc.kind=nn?'number':(nc?'callup':'all');if(rc.kind==='number'&&!nn)rc.kind='all';if(rc.kind==='callup'&&!nc)rc.kind='all';if(rc.kind==='release'&&!nr)rc.kind='all';if(rc.kind==='freeagent'&&!nf)rc.kind='all';if(rc.kind==='stuck'&&!ns)rc.kind='all';
  const info=(r.source==='live'?'<div class="rcsum">Compared with the NHL rosters downloaded just now ('+esc(r.as_of)+').</div>':'<div class="issues">'+esc(r.warning)+' Saved copy from '+esc(r.as_of)+'.</div>')
    +(r.changes&&r.changes.length?'<div class="rcsum">Changes since the previous saved copy: '+r.changes.map(c=>esc(c.name)+' '+esc(c.from)+' → '+esc(c.to)).join(', ')+'.</div>':'');
  $('#rcOut').innerHTML=(log||'')+info+`<div class="rcsum">${r.checked} real NHL players checked: <b>${nw}</b> need a move, <b>${nn}</b> wear another number in real life, <b>${nc}</b> can be called up from their farm team, <b>${np}</b> are on their NHL club's farm team with nobody to swap with, <b>${ns}</b> could not be placed (the game has no roster row for them), <b>${nm}</b> are missing from the game, <b>${nr}</b> retired and <b>${nf}</b> free agents are on no real NHL list (can be released).</div>`
   +(ns?'<div class="rcsum">"Can\'t be placed": the last Apply tried these and the game has no roster row for them: the real NHL list holds more players of that position than the club has roster rows, or the farm club has no free row in that group to take a leftover. They stay as they are. Tick one to try again after you make room (for example by releasing a leftover).</div>':'')
   +(nc?'<div class="rcsum">"Can be called up": the team has a player on an NHL roster spot who is on no real NHL list (a leftover). The farm-team player takes his spot and line spot, and the leftover goes down in his place. Nobody on a real NHL roster is sent down.</div>':'')
   +(nr?'<div class="rcsum">"Release": the game has no retirement, so a retired or gone player becomes a free agent. These players are on a game NHL roster (or an NHL-owned farm player the AHL file does not list) and on no real NHL list, nor on a Daily Faceoff page. Players aged 34 and over are listed as Release (probably retired). For the ticked ones, <b>Release</b> keeps their rating and <b>Retire</b> also sets their overall to the lowest, so no team signs them in season; age never decides it, you do. Nothing is ticked for you: check the age and overall, tick who goes. A spare free agent takes each vacated spot.</div>':'')
   +(nf?'<div class="rcsum">"Free agents on a team": players under 34 on no real NHL list, many of them real free agents (or players now in another league) who are still on a game team. A move would swap them onto the team the incoming player left, so <b>release them first</b>, then apply the moves. They keep their rating. A few are spare free agents that already fill a vacated spot, so tick only the ones you know.</div>':'')
   +(r.release_note?'<div class="rcsum">'+esc(r.release_note)+'</div>':'')
   +(np?'<div class="rcsum">"On farm team" is normal: the real NHL lists hold more players than the game\'s NHL teams have roster spots, so the extras are kept on the club\'s farm team (AHL). There is no leftover to swap these with. Tick one to call him up on a <b>new roster spot</b>: the spot moves from the farm team to the NHL team, nobody is sent down, and he is a scratch until you put him in the lines. Nothing is ticked for you.</div>':'')
   +(rc.rows.length?`<div class="rcbar"><input type="text" id="rcQ" placeholder="Filter by name or team…" value="${esc(rc.q)}">
     <button class="chip" data-kind="move" title="Players who play for another team in real life than in the game">Needs a move (${nw})</button><button class="chip" data-kind="number" title="Players on the right team who wear another number in real life">Wrong number (${nn})</button><button class="chip" data-kind="missing" title="Real players who do not exist in the game yet">Missing (${nm})</button><button class="chip" data-kind="callup" title="Players on their farm team who can take the spot of a leftover on the NHL roster">Can be called up (${nc})</button><button class="chip" data-kind="stuck" title="Players the last Apply could not place: the game has no roster row for them">Can't be placed (${ns})</button><button class="chip" data-kind="parked" title="Players on their farm team with nobody to swap with. Tick one to call him up on a new roster spot">On farm team (${np})</button><button class="chip" data-kind="release" title="Players on no real NHL list who can be released to the free agents (retired or gone)">Release (${nr})</button><button class="chip" data-kind="freeagent" title="Players under 34 on no real NHL list who are probably free agents still on a team; released with their rating kept">Free agents on a team (${nf})</button><button class="chip" data-kind="all" title="Show every row">All (${rc.rows.length})</button></div>
     <div class="rcbar act"><button id="rcAll" title="Tick every row currently shown">Select all shown</button><button id="rcNone" title="Untick every row">Select none</button><span class="rcsum" id="rcCnt" style="margin:0 0 0 6px"></span>
     <span style="flex:1"></span><button class="primary" id="rcMove" disabled title="Move the ticked players to the teams shown and give them their real number. A teammate who wears that number gets a free one.">Apply selected (0)</button><button class="primary" id="rcRel" disabled title="Release the ticked players to the free agents and keep their rating. A spare free agent takes each spot. Undo reverts it.">Release selected (0)</button><button class="primary" id="rcRet" disabled title="Retire the ticked players: release them and set their overall to the lowest (40), so no team signs them during the season. Only for players who really retired. Undo reverts it.">Retire selected (0)</button><button class="primary" id="rcMake" disabled title="Create the ticked players that are missing from the game">Create missing (0)</button></div><div class="rcwrap" id="rcTbl"></div>`:'<div class="rcsum">Everything matches.</div>');
  if(!rc.rows.length)return;
  const chips=()=>document.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c.dataset.kind===rc.kind));chips();
  document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{rc.kind=c.dataset.kind;chips();rcTable()});
  $('#rcQ').oninput=e=>{rc.q=e.target.value.trim().toLowerCase();rcTable()};
  $('#rcAll').onclick=()=>{rcVisible().filter(rcPick).forEach(x=>rc.sel.add(rcKey(x)));rcTable()};
  $('#rcNone').onclick=()=>{rc.sel.clear();rcTable()};
  const run=async(url,body,label)=>{rc.busy=true;rcTable();$('#rcCnt').textContent=label;
    try{const a=await api(url,body);setStatus(a);const n=a.moved??a.created;say(n+' player(s) '+(a.moved!==undefined?'moved':'created')+(a.renumbered?', '+a.renumbered+' given their real number':'')+' (not saved yet).'+(a.failed.length?' '+a.failed.length+' could not be done.':''),a.failed.length?'warn':'ok');refresh();
      rc.sel.clear();rc.busy=false;const rr=await api('/api/realcheck?refresh=0');
      rcDraw(rr,(a.lines.length?'<div class="rcok">'+a.lines.map(l=>'<div>'+esc(l)+'</div>').join('')+'</div>':'')+(a.failed.length?'<div class="issues"><div><b>'+a.failed.length+' could not be done</b> (usually because neither that NHL team nor its AHL team has a spare player at the position):</div><details><summary>Show the list</summary>'+a.failed.map(f=>'<div>'+esc(f)+'</div>').join('')+'</details></div>':''))}
    catch(e){rc.busy=false;say(e.message,'err');rcTable()}};
  $('#rcMove').onclick=()=>run('/api/realmoves',{spot_ids:rc.rows.filter(x=>x.kind==='parked'&&rc.sel.has(rcKey(x))).map(x=>x.id),ids:rc.rows.filter(x=>x.id!=null&&!rcOpt(x)&&rc.sel.has(rcKey(x))).map(x=>x.id)},'Moving…');
  const relIds=()=>rc.rows.filter(x=>rcOpt(x)&&rc.sel.has(rcKey(x))).map(x=>x.id);
  $('#rcRel').onclick=()=>run('/api/realrelease',{ids:relIds()},'Releasing…');
  $('#rcRet').onclick=()=>{if(confirm('Retire '+relIds().length+' player(s)? They become free agents and get the lowest overall (40). Use this only for players who really retired. Undo reverts it.'))run('/api/realrelease',{ids:relIds(),retire:true},'Retiring…')};
  $('#rcMake').onclick=()=>run('/api/realcreate',{api_ids:rc.rows.filter(x=>x.id==null&&x.kind==='missing'&&rc.sel.has(rcKey(x))).map(x=>x.api_id)},'Creating players… (this can take a minute)');
  rcTable();
}
const dfo={rows:[],sel:new Set(),info:{}};
const DFO_SLOTS={'Power play 1':['C','LD','LW','RW','RD'],'Power play 2':['C','LD','LW','RW','RD'],'Penalty kill 1':['C','LW','LD','RD'],'Penalty kill 2':['C','LW','LD','RD']};
const DFO_NOTES=[['injured','Scratched (injured)'],['dropped','Scratched (not in the Daily Faceoff lines)'],['kept_injured','Kept although injured'],['missing','Not found on this team in your roster'],['filled','Slot filled']];
const dfoClean=x=>String(x).replace(/ \(not on this team in your roster\)$/,'').replace(/ \(injured, but your roster has nobody else for this slot\)$/,'');
function dfoSlotRows(t){ // [section, slot, "Name (pos ovr)"] for every lineup slot of a team
  const out=[];
  (t.lines['Forwards']||[]).forEach((row,k)=>row.forEach((x,j)=>out.push(['Forwards','Line '+(k+1)+' '+['LW','C','RW'][j],x])));
  (t.lines['Defence']||[]).forEach((row,k)=>row.forEach((x,j)=>out.push(['Defence','Pair '+(k+1)+' '+['LD','RD'][j],x])));
  (t.lines['Goalies']||[]).forEach(row=>row.forEach((x,j)=>out.push(['Goalies',['Starter','Backup'][j],x])));
  Object.keys(DFO_SLOTS).forEach(k=>(t.lines[k]||[]).forEach(row=>row.forEach((x,j)=>out.push([k,DFO_SLOTS[k][j],x]))));
  return out}
function dfoReportText(rows,sel,info){
  const L=['Daily Faceoff sync report','=========================','Source: '+(info.source==='live'?'downloaded ':'saved copy from ')+(info.as_of||''),'Teams: '+rows.filter(t=>sel.has(t.tri)&&t.status==='ok').length,''];
  rows.filter(t=>sel.has(t.tri)&&t.status==='ok').forEach(t=>{
    L.push(t.tri+'  '+t.name+(t.updated?'   (site updated '+t.updated.replace('T',' ').slice(0,16)+')':''),'-'.repeat(60));
    DFO_NOTES.forEach(([k,lab])=>{const v=(t.notes[k]||[]);if(v.length){L.push(lab+':');v.forEach(x=>L.push('  - '+dfoClean(x)))}});
    L.push('Lines:');let sec='';
    dfoSlotRows(t).forEach(([a,b,c])=>{if(a!==sec){sec=a;L.push('  '+a)}L.push('    '+b.padEnd(10)+c)});
    L.push('')});
  return L.join('\r\n')}
function dfoReportCsv(rows,sel,info){
  const q=v=>'"'+String(v).replace(/"/g,'""')+'"',out=[['Team','Team name','Section','Slot','Player','Position','Overall'].map(q).join(',')];
  rows.filter(t=>sel.has(t.tri)&&t.status==='ok').forEach(t=>{
    DFO_NOTES.forEach(([k,lab])=>(t.notes[k]||[]).forEach(x=>out.push([t.tri,t.name,lab,'',dfoClean(x),'',''].map(q).join(','))));
    dfoSlotRows(t).forEach(([a,b,c])=>{const m=c.match(/^(.*) \((\S+) (\d+)\)$/);out.push([t.tri,t.name,a,b,m?m[1]:c,m?m[2]:'',m?m[3]:''].map(q).join(','))})});
  return '\ufeff'+out.join('\r\n')}
function dfoDownload(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}

function dfoDraw(r,extra){
  dfo.rows=r.teams;dfo.info=r.info;const ok=r.teams.filter(t=>t.status==='ok');dfo.sel=new Set(ok.filter(t=>t.changed>0).map(t=>t.tri));
  const info=r.info.source==='live'?'Downloaded just now ('+esc(r.info.as_of)+').':(r.info.warning?'<span style="color:#e66">'+esc(r.info.warning)+'</span> ':'')+'Using the saved copy from '+esc(r.info.as_of)+'.';
  const ninj=ok.reduce((a,t)=>a+t.notes.injured.length,0);
  const rows=r.teams.map(t=>{
    if(t.status!=='ok')return `<tr><td></td><td><b>${esc(t.tri)}</b> ${esc(t.name)}</td><td colspan="2" class="hint">Skipped: ${esc(t.reason)}</td></tr>`;
    const n=t.notes;const bits=[];
    if(n.injured.length)bits.push('<span style="color:#e8a23a">scratched (injured): '+n.injured.map(esc).join(', ')+'</span>');
    if(n.kept_injured.length)bits.push('<span style="color:#e66">'+n.kept_injured.map(esc).join('; ')+'</span>');
    if(n.dropped&&n.dropped.length)bits.push('<span style="color:#e8a23a">scratched (not in the Daily Faceoff lines): '+n.dropped.map(esc).join(', ')+'</span>');
    if(n.missing.length)bits.push('not found: '+n.missing.map(esc).join(', '));
    if(n.filled.length)bits.push('filled: '+n.filled.map(esc).join('; '));
    const lines=Object.entries(t.lines).map(([k,v])=>`<div><b>${esc(k)}</b>: ${v.map(row=>row.map(x=>esc(x)).join(' · ')).join('<br>&nbsp;&nbsp;&nbsp;')}</div>`).join('');
    return `<tr data-tri="${t.tri}"><td><input type="checkbox" class="dfoc" data-tri="${t.tri}"${dfo.sel.has(t.tri)?' checked':''}></td><td><b>${esc(t.tri)}</b> ${esc(t.name)}</td><td>${t.changed} slot(s) change</td><td>${bits.join('<br>')||'<span class="hint">no notes</span>'}<details><summary>Show the lines</summary>${lines}</details></td></tr>`}).join('');
  $('#dfoOut').innerHTML=(extra||'')+`<div class="rcsum">${info} ${ok.length} of ${r.teams.length} teams can be synced; <b>${ninj}</b> injured player(s) would be scratched.</div>
    <div class="rcbar act"><button id="dfoAll" title="Tick every change">Select all</button><button id="dfoNone" title="Untick every change">Select none</button><span class="rcsum" id="dfoCnt" style="margin:0 0 0 6px"></span><span style="flex:1"></span><button id="dfoTxt" title="Readable report of the ticked teams">Export list (text)</button><button id="dfoCsv" title="One row per slot and note, opens in a spreadsheet">Export list (CSV)</button><button class="primary" id="dfoApply" title="Apply the ticked changes to the open roster (not saved to the file until you press Save)">Apply to open roster</button></div>
    <div class="rcwrap"><table>${rows}</table></div>`;
  const upd=()=>{document.querySelectorAll('.dfoc').forEach(c=>dfo.sel.has(c.dataset.tri)?c.checked=true:c.checked=false);$('#dfoCnt').textContent=dfo.sel.size+' team(s) selected';$('#dfoApply').textContent='Apply to open roster ('+dfo.sel.size+')';$('#dfoApply').disabled=!dfo.sel.size};
  document.querySelectorAll('.dfoc').forEach(c=>c.onchange=()=>{c.checked?dfo.sel.add(c.dataset.tri):dfo.sel.delete(c.dataset.tri);upd()});
  const stamp=()=>new Date().toISOString().slice(0,16).replace(/[-:T]/g,'').replace(/^(\d{8})(\d{4})$/,'$1_$2');
  $('#dfoTxt').onclick=()=>{if(!dfo.sel.size)return say('Tick at least one team to export.','warn');dfoDownload('daily_faceoff_sync_'+stamp()+'.txt',dfoReportText(dfo.rows,dfo.sel,dfo.info),'text/plain;charset=utf-8')};
  $('#dfoCsv').onclick=()=>{if(!dfo.sel.size)return say('Tick at least one team to export.','warn');dfoDownload('daily_faceoff_sync_'+stamp()+'.csv',dfoReportCsv(dfo.rows,dfo.sel,dfo.info),'text/csv;charset=utf-8')};
  $('#dfoAll').onclick=()=>{ok.forEach(t=>dfo.sel.add(t.tri));upd()};$('#dfoNone').onclick=()=>{dfo.sel.clear();upd()};upd();
  $('#dfoApply').onclick=async()=>{
    if(!confirm('Apply Daily Faceoff lines to '+dfo.sel.size+' team(s) in the open roster?\n\nInjured players will be scratched. Nothing is written to disk until you save.'))return;
    $('#dfoApply').disabled=true;$('#dfoCnt').textContent='Applying…';
    try{const a=await api('/api/dfoapply',{teams:[...dfo.sel]});setStatus(a);say(a.applied+' team(s) synced (not saved yet).'+(a.failed.length?' '+a.failed.length+' could not be done.':''),a.failed.length?'warn':'ok');refresh();
      dfoDraw(await api(dfoUrl(false)),(a.failed.length?'<div class="issues">'+a.failed.map(esc).join('<br>')+'</div>':'')+'<div class="rcok">'+a.applied+' team(s) applied to the open roster. Review them in the Teams tab, then save.</div>')}
    catch(e){say(e.message,'err');$('#dfoApply').disabled=false}}}
// Team pick: only these teams are downloaded, previewed and applied (remembered in this browser).
const dfoPick=new Set();
function dfoUrl(refresh){const all=META.teams.every(t=>dfoPick.has(t));
  return '/api/dfo?refresh='+(refresh?1:0)+(all?'':'&teams='+encodeURIComponent([...dfoPick].join(',')))}
function dfoPickDraw(){
  $('#dfoPick').innerHTML=META.teams.map(t=>`<label class="${dfoPick.has(t)?'on':''}"><input type="checkbox" class="dfop" data-tri="${esc(t)}"${dfoPick.has(t)?' checked':''}>${esc(t)}</label>`).join('');
  document.querySelectorAll('.dfop').forEach(c=>c.onchange=()=>{c.checked?dfoPick.add(c.dataset.tri):dfoPick.delete(c.dataset.tri);c.parentNode.classList.toggle('on',c.checked);dfoPickSave()});
  dfoPickSave()}
function dfoPickSave(){lsSet('dfoTeams',[...dfoPick].join(','));const n=dfoPick.size;
  $('#dfoPickCnt').textContent=n===META.teams.length?'all 32 teams':n+' team'+(n===1?'':'s')+' picked';
  $('#dfoBtn').disabled=!n;$('#dfoBtn').textContent=n===META.teams.length?'Download lines and preview':'Download lines of '+n+' team'+(n===1?'':'s')+' and preview'}
function dfoPickInit(){if(!META||!META.teams)return;dfoPick.clear();const s=lsGet('dfoTeams');
  (s===null?META.teams:s.split(',').filter(t=>META.teams.includes(t))).forEach(t=>dfoPick.add(t));dfoPickDraw()}
$('#dfoPickAll').onclick=()=>{META.teams.forEach(t=>dfoPick.add(t));dfoPickDraw()};
$('#dfoPickNone').onclick=()=>{dfoPick.clear();dfoPickDraw()};
$('#dfoBtn').onclick=async()=>{if(!dfoPick.size)return say('Pick at least one team.','warn');
  $('#dfoOut').innerHTML='<div class="hint">Downloading the lines of '+(dfoPick.size===META.teams.length?'all 32 teams':dfoPick.size+' team(s)')+' from Daily Faceoff…</div>';
  try{dfoDraw(await api(dfoUrl(true)))}catch(e){$('#dfoOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}};
// AHL roster sync (issue #19, plan item 19): the preview shows the change set
// from data/ahl_rosters.txt (moves, releases, created players); Apply runs it
// as one undoable operation. This is new code, so the handlers use
// addEventListener (not .onclick).
function ahlDraw(r,extra){
  if(!r.ok){$('#ahlOut').innerHTML=(extra||'')+'<div class="issues">'+esc(r.error||'No data')+'</div>';return}
  const K={move:'Move',add:'Create',note:'Note'};
  const rows=r.changes.map(c=>`<tr><td>${K[c.kind]||esc(c.kind)}</td><td><b>${esc(c.player||'')}</b></td><td>${esc(c.detail||'')}</td></tr>`).join('')
    ||'<tr><td colspan="3" class="hint">The open roster already matches the file — nothing to do.</td></tr>';
  const un=r.unmatched.length?`<details style="margin-top:12px"><summary style="cursor:pointer"><b>${r.unmatched.length} player(s) need your eye (click to expand)</b></summary>
    <div class="rcwrap" style="max-height:220px;margin-top:6px">
      <table class="tbl"><thead><tr><th>Team</th><th>Player</th><th>Why</th></tr></thead>
      <tbody>`+r.unmatched.map(u=>`<tr><td>${esc(u.team)}</td><td>${esc(u.name)} ${esc(u.pos||'')}</td><td class="hint">${esc(u.detail||'')}</td></tr>`).join('')+`</tbody></table></div></details>`:'';
  const nAct=r.changes.filter(c=>c.kind!=='note').length,nNote=r.changes.length-nAct;   // notes are only to be read: they never enable Apply
  const changeTable=`<div class="rcsum" style="margin-top:10px"><b>${nAct} change(s)</b>${nNote?' and '+nNote+' note(s)':''} from the file of ${esc(r.as_of||'?')}</div>
    <div class="rcwrap" style="max-height:320px"><table class="tbl"><thead><tr><th>Change</th><th>Player</th><th>Detail</th></tr></thead><tbody>${rows}</tbody></table></div>${un}
    <div class="bar" style="margin-top:12px"><button class="primary" id="ahlApply" title="Apply the changes to the open roster (one undoable operation; not saved to the file until you press Save)" ${nAct?'':'disabled'}>Apply to open roster</button></div>`;
  $('#ahlOut').innerHTML=(extra||'')+changeTable;
  $('#ahlApply').addEventListener('click',async()=>{
    if(!confirm('Apply the AHL roster changes to the open roster?\n\nPlayers the file lists on another club are moved (each brings his roster spot; only on a full club does a player the file does not list make way), and players it lists that are missing are created with policy ratings. Players the file does not list are never released on their own. Existing players\' ratings are never touched. One Undo takes it all back; nothing is written to disk until you save.'))return;
    const btn=$('#ahlApply');
    btn.disabled=true;
    btn.textContent='Applying changes…';
    const bar=btn.parentElement;
    let prog=document.createElement('div');
    prog.id='ahlApplyProg';
    prog.className='issues';
    prog.style.margin='10px 0 0 0';
    prog.style.width='100%';
    prog.innerHTML='<b>Applying changes to the open roster…</b> creating missing players and updating lines. This takes a few seconds.';
    bar.appendChild(prog);
    say('Applying AHL roster changes…','warn');
    try{
      const a=await api('/api/ahlsync/apply',{});
      setStatus(a);
      say(a.applied+' change(s) applied (not saved yet).'+(a.failed.length?' '+a.failed.length+' could not be done.':''),a.failed.length?'warn':'ok');
      refresh();
      const okHtml=`<div class="rcok"><b>${a.applied} change(s) applied</b> to the open roster. Review them in the Teams / Players tabs, then press Save.</div>`;
      const failedHtml=a.failed.length?`<details style="margin:10px 0"><summary style="cursor:pointer;color:var(--warn)"><b>⚠️ ${a.failed.length} move(s) were skipped (click to view details)</b></summary>
        <div class="issues" style="max-height:200px;overflow-y:auto;margin:6px 0;line-height:1.6">
          <div style="margin-bottom:6px;font-size:12px"><b>Why:</b> The reason is on each line. The preview already lists what cannot fit or cannot be moved as notes, so anything still here means the roster changed while applying.</div>
          ${a.failed.map(esc).join('<br>')}
        </div></details>`:'';
      ahlDraw(await api('/api/ahlsync'),okHtml+failedHtml);
    }catch(e){
      if(prog)prog.remove();
      btn.textContent='Apply to open roster';
      btn.disabled=false;
      say(e.message,'err');
    }
  });
}
async function ahlLoadInfo(){
  const el=$('#ahlFileInfo');if(!el)return;
  try{
    const info=await api('/api/ahlsync/info');
    if(!info.present){
      el.innerHTML='<span style="color:#f90">⚠️ No roster file fetched yet. Press "Fetch latest from web" to download current AHL rosters.</span>';
    }else{
      el.innerHTML=`<b>Latest file fetched:</b> ${esc(info.mtime||info.date)} <span class="hint">(${info.players} players across ${info.teams} teams)</span>`;
    }
  }catch(e){
    el.innerHTML='<span class="hint">Could not read file status</span>';
  }
}
$('#ahlBtn').addEventListener('click',async()=>{
  $('#ahlOut').innerHTML='<div class="hint">Reading data/ahl_rosters.txt…</div>';
  try{ahlLoadInfo();ahlDraw(await api('/api/ahlsync'))}catch(e){$('#ahlOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}});
$('#ahlFetchBtn').addEventListener('click',async()=>{
  $('#ahlOut').innerHTML='<div class="hint">Downloading current AHL rosters from the official web feed… (about 30 seconds)</div>';
  try{
    const r=await api('/api/ahlsync/fetch',{});
    say(r.message,'ok');
    await ahlLoadInfo();
    ahlDraw(await api('/api/ahlsync'));
  }catch(e){$('#ahlOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>';say(e.message,'err')}
});
ahlLoadInfo();
// Offseason wizard (issue #28, plan item 28): six optional end-of-season
// steps, each a pure preview (changes nothing) plus an apply that lands as
// ONE undoable operation, so one Undo takes exactly one step back. This is
// new code, so the handlers use addEventListener (not .onclick).
const OS_STEPS=['age','retire','draft','assign','unsigned','fill'];
function osParams(step){ // per-step inputs, validated here and again by the server
  if(step==='age'){const n=parseInt($('#osAgeN').value,10);if(!(n>=1&&n<=50))throw new Error('the years to add must be a whole number 1-50');return{body:{n:n},q:'n='+n}}
  if(step==='retire'){const a=parseInt($('#osRetAge').value,10);if(!(a>=16&&a<=60))throw new Error('the retirement age must be a whole number 16-60');return{body:{age:a},q:'age='+a}}
  return{body:{},q:''}
}
const OS_PREV={}; // step -> {p, prm}: the last preview, reused by its Apply button
OS_STEPS.forEach(step=>$('#osPrev_'+step).addEventListener('click',async()=>{
  const el=$('#osOut_'+step);el.innerHTML='<div class="hint">Working…</div>';
  try{
    const prm=osParams(step);
    const p=await api('/api/offseason/preview?step='+step+(prm.q?'&'+prm.q:''));
    OS_PREV[step]={p:p,prm:prm};osRender(p,el,step);
  }catch(e){el.innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}));
function osCell(cls,txt){return '<td'+(cls?' class="'+cls+'"':'')+'>'+txt+'</td>'}
function osBad(msg){return osCell('','<span style="color:#e66">'+esc(msg)+'</span>')}
function osRender(p,el,step){
  let body='',apply=false;
  if(step==='age'){
    apply=p.aged>0;
    if(p.edge.length||p.edge_more){
      const total=p.edge.length+(p.edge_more||0);
      body='<div class="sub">'+total+' record(s) need a look (first '+p.edge.length+' shown):</div><table class="tbl"><tr><th>Player</th><th>Age</th><th>Why</th></tr>'+
        p.edge.map(x=>'<tr>'+osCell('',esc(x.name))+osCell('',String(x.age))+osCell('hint',esc(x.note))+'</tr>').join('')+'</table>';
    }else body='<div class="hint">Every record aged cleanly - nothing to review.</div>';
  }else if(step==='retire'){
    apply=p.retriable>0;
    body=p.players.length
      ?'<table class="tbl"><tr><th>Player</th><th>Age</th><th>Team</th><th>What happens</th></tr>'+
       p.players.map(x=>'<tr>'+osCell('',esc(x.name))+osCell('',String(x.age))+osCell('',esc(x.team_name))+(x.ok===false?osBad(x.message):osCell('hint',esc(x.message)))+'</tr>').join('')+'</table>'
      :'<div class="hint">Nobody on a roster-rule team is aged '+p.age_min+' or over.</div>';
  }else if(step==='draft'){
    if(!p.ok){apply=false;body='<div class="issues">'+esc(p.error)+'</div>'}
    else{
      apply=p.create>0;
      body='<table class="tbl"><tr><th>Player</th><th>Year</th><th>Pick</th><th>Team</th><th>Pos</th><th>Status</th></tr>'+
        p.players.map(x=>{
          const st=x.status==='exists'
            ?'already in the save'+(x.player_team>0?' (on team '+x.player_team+')':' (free agent)')
            :'created with ovr '+x.ovr+', '+x.pot+' potential ('+x.from+')';
          return '<tr>'+osCell('',esc(x.name))+osCell('',String(x.year))+osCell('',x.pick?String(x.pick):'—')+osCell('',esc(x.team))+osCell('',esc(x.pos))+osCell('hint',st)+'</tr>'}).join('')+'</table>';
    }
  }else if(step==='assign'){
    apply=p.movable>0;
    body=p.players.length
      ?'<table class="tbl"><tr><th>Player</th><th>Year</th><th>Pick</th><th>Team</th><th>What happens</th></tr>'+
       p.players.map(x=>'<tr>'+osCell('',esc(x.name))+osCell('',String(x.draft_year))+osCell('',x.pick?String(x.pick):'—')+osCell('',esc(x.team_name))+(x.ok===false?osBad(x.message):osCell('hint',esc(x.message)))+'</tr>').join('')+'</table>'
      :'<div class="hint">No drafted free agent in the recent draft window needs a team.</div>';
  }else if(step==='unsigned'){
    apply=p.to_fa.some(x=>x.ok)||p.rows_backfilled>0;
    let b='';
    if(p.to_fa.length)b+='<table class="tbl"><tr><th>Player</th><th>Team</th><th>What happens</th></tr>'+
      p.to_fa.map(x=>'<tr>'+osCell('',esc(x.name))+osCell('',esc(x.team_name))+(x.ok===false?osBad(x.message):osCell('hint',esc(x.message)))+'</tr>').join('')+'</table>';
    p.backfill.forEach(x=>{
      b+='<div class="sub" style="margin-top:8px">'+esc(x.name)+' is a free agent but still holds a row on '+esc(x.team_name)+':</div><table class="tbl"><tr><th>Row</th><th>What happens</th></tr>'+
        x.rows.map(r=>'<tr>'+osCell('','row '+(r.row+1))+(r.ok===false?osBad(r.message):osCell('hint',esc(r.message)))+'</tr>').join('')+'</table>';
    });
    if(p.odd.length)b+='<div class="issues">'+p.odd.map(o=>'<div><b>'+esc(o.name)+'</b>: '+esc(o.problem)+'</div>').join('')+'</div>';
    if(!b)b='<div class="hint">Everyone on a roster-rule team has a row, and no free agent holds one.</div>';
    body=b;
  }else{ // fill
    apply=p.fixable>0;
    body=p.teams.length
      ?'<table class="tbl"><tr><th>Team</th><th>League</th><th>Problems</th><th>What the repair would do</th></tr>'+
       p.teams.map(t=>'<tr>'+osCell('','<b>'+esc(t.name)+'</b> #'+t.number)+osCell('',esc(t.league_name))+osCell('hint',t.issues.map(esc).join('; '))+(t.can_apply?osCell('hint','re-deal to the league rules'):osBad(t.apply_error))+'</tr>').join('')+'</table>'
      :'<div class="hint">Every checked team already meets its league rules.</div>';
  }
  el.innerHTML='<div class="rcsum">'+esc(p.message)+'</div>'+body+
    (apply?'<div class="bar"><button class="primary" id="osGo_'+step+'" title="Apply this step to the open roster (one undoable operation; not saved to the file until you press Save)">Apply step</button></div>':'');
  if(apply)$('#osGo_'+step).addEventListener('click',()=>osApply(step,el));
}
async function osApply(step,el){
  const st=OS_PREV[step];if(!st)return;
  const p=st.p,prm=st.prm;
  if(!confirm('Apply the offseason step "'+step+'"?\n\n'+p.message+'\n\nOne Undo takes this step back. Nothing is written to disk until you press Save.'))return;
  try{
    const a=await api('/api/offseason/apply',Object.assign({step:step},prm.body));
    setStatus(a);say(a.message+' (not saved yet)','ok');refresh();
    el.innerHTML='';
  }catch(e){say(e.message,'err')}
}
// ---- generic sync (issue #20, plan item 20): ONE section for every source
// registered in tool/sources. The source picker, the grouped preview and the
// apply are all driven by the server (the registry and the ChangeSet), so a
// new source needs no UI change here. This is new code, so its handlers are
// attached from this module (no inline HTML handlers).
const syncS={list:[],rows:[],sel:new Set(),unmatched:[]};
const SYNC_KINDS={add:'Create',move:'Move',remove:'Release',line:'Line change',injury:'Scratched (injury)',note:'Note'};
const syncSelSource=()=>syncS.list.find(x=>x.key===$('#syncSrc').value)||null;
function syncRfVis(){const s=syncSelSource();$('#syncRfWrap').style.display=(s&&s.needs_network)?'inline':'none';$('#syncRf').checked=false}
async function syncLoadSources(){
  try{
    const r=await api('/api/sync/sources');
    const sel=$('#syncSrc');const keep=sel.value;
    sel.innerHTML=r.sources.map(x=>`<option value="${esc(x.key)}">${esc(x.name)} (${esc(x.league)})</option>`).join('');
    if([...sel.options].some(o=>o.value===keep))sel.value=keep;
    syncS.list=r.sources;syncRfVis();
  }catch(e){say(e.message,'err')}
}
async function syncPrev(){
  const src=syncSelSource();if(!src)return say('Pick a source first.','warn');
  $('#syncOut').innerHTML='<div class="hint">Fetching '+esc(src.name)+'…'+(src.needs_network?' (the download can take a minute)':'')+'</div>';
  try{
    const p=await api('/api/sync/preview?source='+encodeURIComponent(src.key)+($('#syncRf').checked?'&refresh=1':''));
    syncS.rows=p.changes||[];syncS.unmatched=p.unmatched||[];
    syncS.sel=new Set(syncS.rows.filter(c=>c.actionable).map(c=>c.id));
    syncDraw(p);return p;
  }catch(e){$('#syncOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
function syncDraw(p,extra){
  const o=$('#syncOut');
  if(!p.ok){o.innerHTML=(extra||'')+'<div class="issues"><b>'+esc(p.name||'This source')+' has no data:</b><br>'+esc(p.error||'nothing to sync')+'</div>';return}
  const info=p.info||{};
  const asof=info.source==='live'?'downloaded just now ('+esc(info.as_of||'?')+')':(info.as_of?'saved copy from '+esc(info.as_of):'');
  const kinds={};
  syncS.rows.forEach(c=>{(kinds[c.kind]=kinds[c.kind]||[]).push(c)});
  const order=['add','move','remove','line','injury','note'];
  const keys=Object.keys(kinds).sort((a,b)=>(order.includes(a)?order.indexOf(a):90)-(order.includes(b)?order.indexOf(b):90));
  const groups=keys.map(k=>{
    const rows=kinds[k];const act=rows.filter(c=>c.actionable);
    const trs=rows.map(c=>`<tr><td>${c.actionable?`<input type="checkbox" class="syncc" data-id="${c.id}"${syncS.sel.has(c.id)?' checked':''}>`:''}</td><td>${esc(c.player||'')}</td><td>${esc(c.team||'')}</td><td class="hint">${esc(c.detail||'')}</td></tr>`).join('');
    const label=SYNC_KINDS[k]||k;
    return `<div style="margin:8px 0"><div class="rcbar" style="margin:0 0 4px"><input type="checkbox" class="syncg" data-kind="${k}"${act.length&&act.every(c=>syncS.sel.has(c.id))?' checked':''} title="Tick or untick every ${label} change"><b>${esc(label)}</b> <span class="hint">(${rows.length})</span></div>
      <table class="tbl">${trs}</table></div>`;
  }).join('')||'<div class="hint">Nothing to do - the open roster already matches this source.</div>';
  const cnt=Object.entries(kinds).map(([k,v])=>(SYNC_KINDS[k]||k)+' '+v.length).join(' · ');
  const un=(syncS.unmatched||[]).length?`<details open style="margin-top:8px"><summary><b>${syncS.unmatched.length} player(s) the tool could not match</b> - search the open roster and link the right one (remembered locally in data/links.json, for this source only)</summary>
    ${syncS.unmatched.map((u,i)=>`<div class="syncun" data-idx="${i}" style="margin:6px 0"><b>${esc(u.name)}</b> ${esc(u.pos||'')} <span class="hint">- ${esc(u.team||'')}</span>${u.detail?` <span class="hint">${esc(u.detail)}</span>`:''}
      <div class="bar" style="margin-top:4px"><input type="text" class="syncq" placeholder="Search the open roster by name…" style="width:240px" title="Normalised search: accents and punctuation are ignored"><button class="syncgo" title="Search the open roster for this player">Search</button></div>
      <div class="syncres"></div></div>`).join('')}
  </details>`:'';
  const backup=(META&&META.paths&&META.paths.ok&&META.paths.backups)?' A backup is made first: '+esc(META.paths.backups)+'.':'';
  o.innerHTML=(extra||'')+`<div class="rcsum"><b>${esc(p.name)}</b> (${esc(p.league)})${asof?' - '+asof:''}: ${esc(cnt)}.</div>
    <div class="hint" style="margin:0 0 8px">Nothing changes on the roster until you press <b>Apply ticked</b>, and nothing is written to disk until you save as usual.${backup} Rows that are not tickable are informational (the source reports them, but applying them would change nothing by itself).</div>
    ${groups}${un}
    <div class="bar"><span class="rcsum" id="syncCnt" style="margin:0"></span><span style="flex:1"></span><button class="primary" id="syncApply" title="Apply the ticked changes to the open roster (one undoable batch; not saved to the file until you press Save)">Apply ticked (0)</button></div>`;
  const upd=()=>{
    document.querySelectorAll('.syncc').forEach(c=>{c.checked=syncS.sel.has(c.dataset.id)});
    document.querySelectorAll('.syncg').forEach(g=>{const act=syncS.rows.filter(c=>c.kind===g.dataset.kind&&c.actionable);g.checked=act.length&&act.every(c=>syncS.sel.has(c.id))});
    const n=syncS.sel.size;$('#syncCnt').textContent=n+' change(s) ticked';
    $('#syncApply').textContent='Apply ticked ('+n+')';$('#syncApply').disabled=!n;
  };
  document.querySelectorAll('.syncc').forEach(c=>c.onchange=()=>{c.checked?syncS.sel.add(c.dataset.id):syncS.sel.delete(c.dataset.id);upd()});
  document.querySelectorAll('.syncg').forEach(g=>g.onchange=()=>{syncS.rows.filter(c=>c.kind===g.dataset.kind&&c.actionable).forEach(c=>g.checked?syncS.sel.add(c.id):syncS.sel.delete(c.id));upd()});
  // search-and-link (issue #20): each unmatched entry gets a search box over
  // the open roster; a picked candidate is linked via the local-only
  // data/links.json, and the next preview matches the linked player first
  document.querySelectorAll('.syncun').forEach(div=>{
    const u=syncS.unmatched[+div.dataset.idx];
    const res=div.querySelector('.syncres');
    const src=$('#syncSrc').value;
    const doSearch=async q=>{
      if(!q)return say('Type a name to search for.','warn');
      res.innerHTML='<div class="hint">Searching…</div>';
      try{
        const r=await api('/api/links/search?source='+encodeURIComponent(src)+'&q='+encodeURIComponent(q));
        if(!r.players.length){res.innerHTML='<div class="hint">Nobody on the open roster matches "'+esc(q)+'".</div>';return}
        res.innerHTML='<table class="tbl"><tr><th>Player</th><th>Team</th><th>Pos</th><th>Ovr</th><th></th></tr>'+
          r.players.map(pl=>`<tr class="synccand"><td>${esc(pl.name)}</td><td>${esc(pl.team)}</td><td>${esc(pl.pos||'')}</td><td>${pl.ovr??''}</td><td></td></tr>`).join('')+'</table>';
        res.querySelectorAll('.synccand').forEach(tr=>{
          const cand=tr.children[0].textContent;
          const btn=document.createElement('button');
          btn.textContent='Link';
          btn.title='Remember: "'+u.name+'" from the source is "'+cand+'" in your roster. Stored locally in data/links.json only.';
          btn.onclick=async()=>{
            if(!confirm('Remember that "'+u.name+'" (from the source) is "'+cand+'" in your roster?\n\nThe link is stored locally in data/links.json (never shared or committed). The next preview will match them.'))return;
            try{
              await api('/api/links/link',{source:src,name:u.name,link:cand});
              say('Linked. Run the preview again - the player is now matched and no longer "unmatched".','ok');
              const ub=document.createElement('button');
              ub.textContent='Unlink';ub.title='Forget this link (data/links.json)';
              ub.onclick=async()=>{
                try{await api('/api/links/unlink',{source:src,name:u.name});say('Link removed.','ok');div.classList.remove('synclinked');
                  div.querySelector('.syncq').disabled=false;div.querySelector('.syncgo').disabled=false;ub.remove()}
                catch(e){say(e.message,'err')}};
              div.querySelector('.syncq').disabled=true;div.querySelector('.syncgo').disabled=true;
              btn.replaceWith(ub);
            }catch(e){say(e.message,'err')}
          };
          tr.children[4].appendChild(btn);
        });
      }catch(e){res.innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
    };
    div.querySelector('.syncgo').addEventListener('click',()=>doSearch(div.querySelector('.syncq').value.trim()));
    div.querySelector('.syncq').addEventListener('keydown',e=>{if(e.key==='Enter')doSearch(e.target.value.trim())});
  });
  $('#syncApply').addEventListener('click',async()=>{
    if(!syncS.sel.size)return;
    if(!confirm('Apply '+syncS.sel.size+' change(s) from this source to the open roster?\n\nOne undoable batch. Nothing is written to disk until you save.'))return;
    const key=$('#syncSrc').value;
    $('#syncApply').disabled=true;
    try{
      const a=await api('/api/sync/apply',{source:key,selected:[...syncS.sel]});
      setStatus(a);
      say(a.applied+' change(s) applied (not saved yet).'+(a.failed.length?' '+a.failed.length+' could not be done.':''),a.failed.length?'warn':'ok');
      refresh();
      const extra=(a.failed.length?'<div class="issues"><b>'+a.failed.length+' could not be done</b> (usually a precondition that no longer holds - run the preview again to see the current state):<details><summary>Show the list</summary>'+a.failed.map(f=>'<div>'+esc(f)+'</div>').join('')+'</details></div>':'')
        +'<div class="rcok">'+a.applied+' change(s) applied to the open roster - review them, then save (a backup is made first when you save). One Undo takes the whole batch back.</div>';
      try{
        const p=await api('/api/sync/preview?source='+encodeURIComponent(key));
        syncS.rows=p.changes||[];syncS.unmatched=p.unmatched||[];
        syncS.sel=new Set(syncS.rows.filter(c=>c.actionable).map(c=>c.id));
        syncDraw(p,extra);
      }catch(e){o.innerHTML=extra}
    }catch(e){say(e.message,'err');$('#syncApply').disabled=false}
  });
  upd();
}
$('#syncSrc').addEventListener('change',()=>{syncS.rows=[];syncS.sel.clear();syncS.unmatched=[];$('#syncOut').innerHTML='';syncRfVis()});
$('#syncPrev').addEventListener('click',()=>syncPrev());
syncLoadSources();
$('#rcBtn').onclick=async()=>{$('#rcOut').innerHTML='<div class="hint">Downloading the NHL rosters and checking… (about a minute)</div>';
  try{rc.sel.clear();rcDraw(await api('/api/realcheck'))}catch(e){$('#rcOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}};

(function(){const sp=document.getElementById('splitter'),mn=document.querySelector('main');let w=0;
 try{w=parseInt(localStorage.getItem('lw'))||0}catch(e){}
 const set=x=>{x=Math.max(320,Math.min(x,innerWidth-380));mn.style.setProperty('--lw',x+'px');return x};
 if(w)set(w);
 sp.addEventListener('pointerdown',e=>{e.preventDefault();sp.setPointerCapture(e.pointerId);sp.classList.add('drag');const l=document.getElementById('lsec').getBoundingClientRect().left;
  const mv=ev=>{w=set(ev.clientX-l)};const up=()=>{sp.classList.remove('drag');sp.removeEventListener('pointermove',mv);sp.removeEventListener('pointerup',up);try{localStorage.setItem('lw',w)}catch(e){}};
  sp.addEventListener('pointermove',mv);sp.addEventListener('pointerup',up)});
 sp.addEventListener('dblclick',()=>{mn.style.removeProperty('--lw');try{localStorage.removeItem('lw')}catch(e){}});
})();
// ---- backups section (issue #30)
// bkLoad() (re)builds the backups table. Per row: a two-click Trash (moves the
// folder to the OS Recycle Bin - the tool has no permanent-delete path) and
// Restore…, which prefills the top-bar Copy panel with that backup as source.
async function bkLoad(){
  const t=$('#bkList');
  if(!META||!META.paths||!META.paths.ok){t.innerHTML='<tr><td class="hint">Set your game folder first (Game folder section).</td></tr>';return}
  try{
    const b=(await api('/api/backups')).backups;
    $('#bkKeep').value=META.backup_keep;
    if(!b.length){t.innerHTML='<tr><td class="hint">No backups yet — they appear here after your first save, copy or restore.</td></tr>';return}
    t.innerHTML='<tr><th>Backup</th><th>From slot</th><th>Made</th><th>Size</th><th>Made by</th><th></th></tr>'+
      b.map(x=>`<tr class="${x.old?'bkOld':''}" data-name="${esc(x.name)}" data-slot="${esc(x.slot)}"><td title="${esc(x.name)}">${esc(x.name)}${x.old?' <b>(old)</b>':''}</td><td>${esc(x.from||'unknown')}</td><td>${x.when}</td><td>${(x.size/1048576).toFixed(1)} MB</td><td>${x.kind==='before_gui'?'Save':x.kind==='before_copy'?'Copy / restore':'other'}</td><td><button class="bkRestore" title="Copy this backup into a slot (that slot's current content is backed up first)">Restore…</button> <button class="bkTrash" title="Move this backup into the Recycle Bin (nothing is deleted permanently)">Trash</button></td></tr>`).join('');
    t.querySelectorAll('.bkTrash').forEach(btn=>{
      let armed=false;
      btn.onclick=()=>{
        if(!armed){armed=true;btn.textContent='Click again to trash';return}
        btn.disabled=true;
        const name=btn.closest('tr').dataset.name;
        api('/api/backups/trash',{names:[name]}).then(r=>{say('Moved '+r.trashed.join(', ')+' to the Recycle Bin.','ok');return bkLoad()})
          .catch(e=>{say(e.message,'err');btn.disabled=false;armed=false;btn.textContent='Trash'});
      }});
    t.querySelectorAll('.bkRestore').forEach(btn=>{
      btn.onclick=async()=>{
        const tr=btn.closest('tr');
        await fillCopy();$('#copyPanel').style.display='block';
        $('#copySrc').value='backup:'+tr.dataset.name;
        const want=tr.dataset.slot||META.main_slot||'';
        if([...$('#copyDst').options].some(o=>o.value===want))$('#copyDst').value=want;
        resetCopy();
        say('Pick the slot this backup should go into, then press Copy in the panel above. The slot\'s current content is backed up first.');
      };
    });
  }catch(e){say(e.message,'err')}
}
$('#bkKeepSave').onclick=async()=>{
  try{
    const r=await api('/api/backup-keep',{n:+$('#bkKeep').value});
    META.backup_keep=r.backup_keep;await bkLoad();
    say('Saved: backups beyond '+r.backup_keep+' per slot are marked old. Nothing is deleted.','ok');
  }catch(e){say(e.message,'err')}
};
let bkOldArmed=false;
function bkOldReset(){bkOldArmed=false;$('#bkTrashOld').textContent='Trash all backups marked old'}
$('#bkTrashOld').onclick=async()=>{
  if(!bkOldArmed){bkOldArmed=true;$('#bkTrashOld').textContent='Click again to move them to the Recycle Bin';return}
  bkOldReset();
  const names=[...$('#bkList').querySelectorAll('tr.bkOld')].map(tr=>tr.dataset.name);
  if(!names.length)return say('Nothing is marked old right now. Save a few more times, or lower the limit.','warn');
  try{const r=await api('/api/backups/trash',{names});await bkLoad();say('Moved '+r.trashed.length+' old backup(s) to the Recycle Bin.','ok')}catch(e){say(e.message,'err')}
};
/* Page-boot call - the only non-verbatim change in this split (issue #4, plan item 04):
   in the original single inline script it sat after the teams tab (old line 426);
   it now runs last, once every classic script above it has executed. */
init().catch(e=>say(e.message,'err'));
// My ratings (issue 14): the cards the user keeps in data/my_ratings.json, compared with the open roster; Apply puts the
// ticked ones back (one undoable change), Forget removes an entry from the list (the roster is not touched)
const myr={rows:[],sel:new Set()};
async function myrLoad(){
  if(!$('#myrOut'))return;
  try{const r=await api('/api/myratings');myr.rows=r.rows;myr.sel=new Set(r.rows.filter(x=>x.state==='differs').map(x=>x.key));myrDraw(r.counts)}
  catch(e){$('#myrOut').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}}
function myrDraw(c,log){
  if(!myr.rows.length){$('#myrOut').innerHTML=(log||'')+'<div class="rcsum">Your ratings list is empty. Open a player, make his card the way you want it, press <b>Apply to this player</b> and then <b>Remember in my ratings</b>.</div>';return}
  const S={differs:'Differs',same:'Matches',missing:'Not found'};
  const body=myr.rows.map(x=>`<tr data-key="${esc(x.key)}"><td>${x.state==='differs'?'<input type="checkbox" class="myrTick"'+(myr.sel.has(x.key)?' checked':'')+'>':''}</td><td><b>${esc(x.name)}</b> <span class="hint">born ${x.born}</span></td><td>${esc(x.team||'')}</td><td>${S[x.state]}${x.state==='differs'?': '+esc(x.diff.join(', ')):x.state==='missing'?': '+esc(x.reason):''}</td><td class="hint">${esc(x.saved||'')}</td><td><button class="myrDel" title="Remove him from your ratings list; the roster does not change">Forget</button></td></tr>`).join('');
  $('#myrOut').innerHTML=(log||'')+`<div class="rcsum">Saved cards: <b>${myr.rows.length}</b>. Different from the open roster: <b>${c.differs}</b> · already the same: <b>${c.same}</b> · not found in it: <b>${c.missing}</b>.</div>`
    +`<div class="rcbar act"><span style="flex:1"></span><button class="primary" id="myrApply"${myr.sel.size?'':' disabled'} title="Put the ticked cards back on the open roster (one change you can undo; nothing is saved until you press Save)">Apply ticked (${myr.sel.size})</button></div>`
    +`<div class="rcwrap"><table><thead><tr><th style="width:30px"></th><th>Player</th><th>Now on</th><th>Compared with the open roster</th><th>Saved</th><th></th></tr></thead><tbody>${body}</tbody></table></div>`;
  document.querySelectorAll('.myrTick').forEach(t=>t.onchange=()=>{const k=t.closest('tr').dataset.key;t.checked?myr.sel.add(k):myr.sel.delete(k);myrDraw(c,log)});
  document.querySelectorAll('.myrDel').forEach(b=>b.onclick=async()=>{const k=b.closest('tr').dataset.key;try{await api('/api/myratings/forget',{key:k});say('Removed from your ratings list.','ok');myrLoad()}catch(e){say(e.message,'err')}});
  $('#myrApply').onclick=async()=>{try{const a=await api('/api/myratings/apply',{keys:[...myr.sel]});setStatus(a);refresh();
    say(a.applied+' card(s) put back (not saved yet).'+(a.failed.length?' '+a.failed.length+' could not be done.':''),a.failed.length?'warn':'ok');
    const lg=(a.lines.length?'<div class="rcok">'+a.lines.map(l=>'<div>'+esc(l)+'</div>').join('')+'</div>':'')+(a.failed.length?'<div class="issues">'+a.failed.map(f=>'<div>'+esc(f)+'</div>').join('')+'</div>':'');
    const r=await api('/api/myratings');myr.rows=r.rows;myr.sel=new Set(r.rows.filter(x=>x.state==='differs').map(x=>x.key));myrDraw(r.counts,lg)}catch(e){say(e.message,'err')}};
}
$('#myrLoad').onclick=myrLoad;
