function doRetire(){const p=CUR,onTeam=p.team||p.lvl==='ahl'||p.lvl==='pros';
  modal(`<h3 style="margin-top:0">Retire ${esc(p.first)} ${esc(p.last)}?</h3><div class="sub">The game has no retirement. ${onTeam?'He becomes a free agent (a spare free agent of the same position takes his roster row, jersey and line spot) and':'He is a free agent already, so only his rating changes:'} his overall is set to the lowest (40) so no team signs him during the season. Only for a player who really retired. Undo reverts it.</div><div class="bar"><button class="primary" id="rtgo" title="Retire the player">Retire</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;$('#rtgo').onclick=async()=>{closeModal();try{opDone(await api('/api/retire',{id:p.id}))}catch(e){say(e.message,'err')}}}
function doRelease(){const p=CUR;if(!p.team&&p.lvl!=='ahl'&&p.lvl!=='pros')return say('Only players with a roster row can be released.','warn');
  modal(`<h3 style="margin-top:0">Release ${esc(p.first)} ${esc(p.last)}?</h3><div class="sub">He becomes a free agent (there is no way to delete a player from the game). A spare free agent of the same position takes his roster row, jersey and line spot so nothing is left empty. Use Discard before saving, or restore a backup, to undo.</div><div class="bar"><button class="primary" id="rgo" title="Release the player to free agency">Release</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;$('#rgo').onclick=async()=>{closeModal();try{opDone(await api('/api/release',{id:p.id}))}catch(e){say(e.message,'err')}}}
function doTrade(){const p=CUR;if(!p.team&&p.lvl!=='ahl'&&p.lvl!=='pros')return say('Trades work between players that have a roster row (NHL / AHL / prospects).','warn');
  pickPlayer('Trade '+p.first+' '+p.last+' for…','Same position group. The two players swap teams, owning NHL clubs, jersey numbers and line spots.',GRP[p.pos],'nhl',async id=>{try{opDone(await api('/api/trade',{a:p.id,b:id}))}catch(e){say(e.message,'err')}})}
function doReplace(){const p=CUR;
  pickPlayer('Swap in a player for '+p.first+' '+p.last,'He takes '+p.first+"'s roster row (team, jersey, line spot). "+p.first+' goes to the new player\'s old team, or becomes a free agent if he had none.',GRP[p.pos],'other',async id=>{try{opDone(await api('/api/replace',{out:p.id,in:id}))}catch(e){say(e.message,'err')}})}
async function doMoveTo(){const p=CUR;   // issue #13: move to any team of any playable league, or to the free agents
  let leagues;try{leagues=(await api('/api/leagues')).leagues.filter(l=>l.playable)}catch(e){return say(e.message,'err')}
  if(!leagues.length)return say('No leagues known, so there is nowhere to move him.','err');
  const lg0=p.league&&p.league!=='unknown'&&leagues.some(l=>l.key===p.league)?p.league:'nhl';
  modal(`<h3 style="margin-top:0">Move ${esc(p.first)} ${esc(p.last)} to…</h3>
  <div class="sub">Pick a league and a team (or the free agents). Between NHL and farm clubs the player takes his roster spot with him and nobody else changes team; a player only makes way when a roster limit forbids that. The line under the lists says what will happen. The move is one Undo away.</div>
  <div class="grid2"><label class="f">League<select id="mvLg">${leagues.map(l=>`<option value="${esc(l.key)}"${l.key===lg0?' selected':''}>${esc(l.name)}</option>`).join('')}</select></label>
  <label class="f">Team<select id="mvTm" disabled></select></label></div>
  <div class="bar"><span class="sub" id="mvPrev"></span></div>
  <div class="bar"><button class="primary" id="mvGo" disabled title="Apply the move chosen above">Apply move</button><button id="mc">Cancel</button></div>`);
  const lg=$('#mvLg'),tm=$('#mvTm'),go=$('#mvGo'),prev=$('#mvPrev');let token=0;
  const preview=async()=>{const id=++token;const target=+tm.value;prev.textContent='Working…';
    try{const r=await api('/api/move/preview',{id:p.id,target});if(id!==token)return;
      prev.innerHTML=`<span style="color:${r.ok?'#7c5':'#e66'}">${esc(r.message)}</span>`;
      go.disabled=!(r.ok&&target!==p.number);   // same team is a no-op: nothing to apply
    }catch(e){if(id===token)prev.innerHTML=`<span style="color:#e66">${esc(e.message)}</span>`}};
  const fill=async()=>{const key=lg.value;tm.disabled=true;go.disabled=true;prev.textContent='Loading teams…';
    try{
      const teams=key==='nhl'?await api('/api/teams'):await api('/api/teams?league='+encodeURIComponent(key));
      const ts=teams.teams.filter(t=>key==='nhl'||t.roster_rows>0);
      if(!ts.length){tm.innerHTML='';prev.textContent='This league has no team with a roster row, so there is nowhere to move him there.';return}
      tm.innerHTML=ts.map(t=>{const n=t.number!==undefined?t.number:t.index+1;
        const lb=t.number!==undefined?(t.name||('Team '+t.number)):t.team;
        return `<option value="${n}"${n===p.number?' selected':''}>${esc(lb)}</option>`}).join('')+`<option value="0"${p.number===0?' selected':''}>Free agents</option>`;
      tm.disabled=false;preview();
    }catch(e){prev.innerHTML=`<span style="color:#e66">${esc(e.message)}</span>`}};
  $('#mc').onclick=closeModal;
  lg.onchange=()=>fill();tm.onchange=()=>preview();
  $('#mvGo').onclick=async()=>{const target=+tm.value;closeModal();
    try{opDone(await api('/api/move',{id:p.id,target}))}catch(e){say(e.message,'err')}};
  fill();
}
async function openLines(teamId,name=''){   // issue #10: teamId = an NHL tri code or a team number of any line-editable league
  try{const r=await api('/api/lines/'+teamId);const by=g=>r.players.filter(p=>p.group===g).sort((a,b)=>b.ovr-a.ovr);
    const PL={};r.players.forEach(p=>PL[p.id]=p);
    const sel=(g,i,lab,def)=>`<label>${lab}<select class="ls" data-g="${g}">${by(g).map(p=>`<option value="${p.id}"${p.id===def?' selected':''}>${esc(p.name)} (${p.pos} ${p.hand} ${p.ovr})</option>`).join('')}</select></label>`;
    let F='';for(let k=0;k<4;k++)['LW','C','RW'].forEach((pp,j)=>F+=sel('F',k,`Line ${k+1} · ${pp}`,r.default.F[3*k+j]));
    let D='';for(let k=0;k<3;k++)['LD','RD'].forEach((pp,j)=>D+=sel('D',k,`Pair ${k+1} · ${pp==='LD'?'left D':'right D'}`,r.default.D[2*k+j]));
    const Gg=sel('G',0,'Starter',r.default.G[0])+sel('G',1,'Backup',r.default.G[1]);
    const SP=(r.modes||[]).map(md=>`<details class="spd" style="margin:.4em 0"><summary style="cursor:pointer">${esc(md.label)}</summary><div class="lg">${md.slots.map((sl,j)=>`<label>${esc(sl)}<select class="sp" data-m="${md.key}" data-j="${j}" data-cur="${md.values[j]==null?'':md.values[j]}"></select></label>`).join('')}</div></details>`).join('');
    const note=r.real_lines?'Everything below is read from the roster, in the same order the game shows. Each pick goes into exactly that slot. A player keeps his power-play, penalty-kill and extra roles when he changes line; a player who stops dressing hands his roles to whoever takes his even-strength spot. Everyone not picked becomes a scratch.':'<b style="color:#e66">Warning: this team\'s line spots are mixed up in the roster, so the lines below are only a guess and Set lines will most likely be refused (nothing is changed then).</b>'+(r.lines_problem?'<details><summary>Details</summary><div class="sub">'+esc(r.lines_problem)+'</div></details>':'');
    modal(`<h3 style="margin-top:0">${esc(name||teamId)} lines</h3><div class="sub">${note}</div><div id="ldfo"></div>
      <h3>Forwards</h3><div class="lg">${F}</div><h3>Defence (3 pairs)</h3><div class="lg lg2">${D}</div><h3>Goalies</h3><div class="lg">${Gg}</div>
      ${r.modes?`<h3>Power play, penalty kill and extra lines</h3><div class="sub">Open a section to change it. Only the 20 players picked above can be used. A slot left on "(replacement takes over)" goes to whoever takes over the even-strength spot of the player who held it.</div>${SP}`:''}
      <div class="bar"><button class="primary" id="lgo" title="Apply the lines chosen above">Set lines</button><button id="mc">Cancel</button></div>`);
    const fillSp=()=>{const ids=[...document.querySelectorAll('.ls')].map(s=>+s.value);
      document.querySelectorAll('select.sp').forEach(s=>{const want=s.dataset.cur;
        s.innerHTML='<option value="">(replacement takes over)</option>'+ids.map(id=>`<option value="${id}">${esc(PL[id].name)} (${PL[id].pos} ${PL[id].hand} ${PL[id].ovr})</option>`).join('');
        s.value=(want!==''&&ids.includes(+want))?want:''})};
    document.querySelectorAll('select.sp').forEach(s=>s.onchange=()=>{s.dataset.cur=s.value});
    document.querySelectorAll('.ls').forEach(s=>s.onchange=fillSp);fillSp();
    $('#mc').onclick=closeModal;
    if(r.league&&r.league!=='nhl'){   // issue #10: the Auto-fill button is for the non-NHL leagues; the NHL modal keeps its pre-issue-10 layout
      const b=document.createElement('button');b.id='lauto';b.textContent='Auto-fill by overall';
      b.title='Set every slot to the best available player by overall and position, ignoring the team\'s current lines';
      $('#lgo').insertAdjacentElement('beforebegin',b);
      b.onclick=()=>{for(const gk of['F','D','G'])[...document.querySelectorAll('.ls[data-g="'+gk+'"]')].forEach((s,j)=>{
        const v=r.auto[gk][j];if(v==null)return;const opt=[...s.options].find(o=>+o.value===+v);if(opt)s.value=String(v)});fillSp()};
    }
    if((!r.league||r.league==='nhl')&&META&&META.teams&&META.teams.includes(String(teamId))){   // NHL teams: fill the picks from Daily Faceoff
      const b=document.createElement('button');b.id='ldfoBtn';b.textContent='Fill from Daily Faceoff';
      b.title='Download this team\'s current lines from Daily Faceoff and put them in the pickers below. Injured players are left out. Nothing changes until you press Set lines.';
      $('#lgo').insertAdjacentElement('beforebegin',b);
      b.onclick=async()=>{b.disabled=true;b.textContent='Downloading…';const box=$('#ldfo');
        try{const p=await api('/api/dfo/team/'+encodeURIComponent(teamId));
          if(p.status!=='ok'){box.innerHTML='<div class="issues">Daily Faceoff lines cannot be used for this team: '+esc(p.reason||'no data')+'</div>';return}
          let miss=0;
          for(const gk of['F','D','G'])[...document.querySelectorAll('.ls[data-g="'+gk+'"]')].forEach((s,j)=>{
            const v=(p[gk]||[])[j];if(v==null)return;if([...s.options].some(o=>+o.value===+v))s.value=String(v);else miss++});
          if(r.modes)Object.entries(p.special||{}).forEach(([k,ids])=>(ids||[]).forEach((v,j)=>{
            const s=document.querySelector('select.sp[data-m="'+k+'"][data-j="'+j+'"]');if(s)s.dataset.cur=v==null?'':String(v)}));
          fillSp();
          const n=p.notes||{},bits=[];
          if((n.injured||[]).length)bits.push('<span style="color:var(--warn)">Scratched (injured): '+n.injured.map(esc).join(', ')+'</span>');
          if((n.kept_injured||[]).length)bits.push('<span style="color:var(--bad)">'+n.kept_injured.map(esc).join('; ')+'</span>');
          if((n.dropped||[]).length)bits.push('Scratched (not in the Daily Faceoff lines): '+n.dropped.map(esc).join(', '));
          if((n.missing||[]).length)bits.push('Not found on this team in your roster: '+n.missing.map(esc).join(', '));
          if((n.filled||[]).length)bits.push('Slot filled: '+n.filled.map(esc).join('; '));
          if(miss)bits.push('<span style="color:var(--bad)">'+miss+' pick(s) could not be set (player not available here).</span>');
          const src=p.info&&p.info.source==='live'?'downloaded just now':'saved copy from '+esc((p.info&&p.info.as_of)||'?');
          box.innerHTML='<div class="rcok"><b>Filled from Daily Faceoff</b> ('+src+(p.updated?', site updated '+esc(p.updated.replace('T',' ').slice(0,16)):'')+'): '+p.changed+' slot(s) differ from your roster.'+(p.info&&p.info.warning?' <span style="color:var(--bad)">'+esc(p.info.warning)+'</span>':'')+' Check the picks, then press <b>Set lines</b>.</div>'+(bits.length?'<div class="sub">'+bits.join('<br>')+'</div>':'')+(r.modes?'':'<div class="sub">Power play and penalty kill are not filled: this team\'s line slots could not be read.</div>');
        }catch(e){box.innerHTML='<div class="issues">'+esc(e.message)+'</div>'}
        finally{box.scrollIntoView({behavior:'smooth',block:'start'});b.disabled=false;b.textContent='Fill from Daily Faceoff'}};
    }
    $('#lgo').onclick=async()=>{const g=k=>[...document.querySelectorAll('.ls[data-g="'+k+'"]')].map(s=>+s.value);
      const special={};document.querySelectorAll('select.sp').forEach(s=>{(special[s.dataset.m]=special[s.dataset.m]||[])[+s.dataset.j]=s.value===''?null:+s.value});
      try{closeModal();opDone(await api('/api/lines/'+teamId,{F:g('F'),D:g('D'),G:g('G'),special:r.modes?special:undefined}))}catch(e){say(e.message,'err')}}
  }catch(e){say(e.message,'err')}}
// ---- Check and repair lines (issue #11, plan item 11): league-wide check,
// per-team and batch repair preview/apply, and plain-text export.
let LC=null;   // the last /api/lines/check report
async function lcInitLeagues(){
  const sel=$('#lcLeague');if(!sel||sel.children.length)return;
  let lgs=(META&&META.leagues)||window.LEAGUES||[];
  if(!lgs.length){try{lgs=(await api('/api/leagues')).leagues||[]}catch(e){lgs=[]}}
  for(const l of lgs){
    const o=document.createElement('option');
    o.value=l.key;
    o.textContent=l.name+(l.line_editable?'':' (read-only)');
    sel.appendChild(o);
  }
  sel.value='nhl';
}
function lcReset(){LC=null;const o=$('#lcOut');if(o){o.style.display='none';o.innerHTML=''};const b=$('#lcRepairAllBtn');if(b)b.style.display='none'}
function lcText(){   // the plain-text report, built once and reused by Copy and Download
  if(!LC)return '';
  let s=LC.league_name+' lines check ('+new Date().toISOString().slice(0,10)+')\n'
    +'teams checked: '+LC.teams_checked+', with issues: '+LC.with_issues
    +(LC.line_editable?'':' - info only (this league has no roster rules, so no auto-repair)')+'\n';
  if(LC.with_issues===0)return s+'All teams are clean.\n';
  for(const t of LC.teams)if(t.issues.length){
    s+='\n#'+t.number+(t.name?' '+t.name:'')+' - '+t.issues.length+' problem'+(t.issues.length===1?'':'s')+'\n';
    for(const i of t.issues){s+='  - '+i.message+'\n';if(i.slots)s+='      Spots: '+i.slots.join(', ')+'\n'}
    if(t.advice)s+='  What to do: '+t.advice+'\n';
  }
  return s;
}
function lcIssueHtml(i){   // one problem: the sentence, and the line spots it is about folded away
  return '<div class="lcIss">'+esc(i.message)+(i.slots?'<details><summary>Show the '+i.slots.length+' spot'+(i.slots.length===1?'':'s')+'</summary><div class="sub">'+i.slots.map(esc).join(' · ')+'</div></details>':'')+'</div>'}
function lcRender(){
  const out=$('#lcOut'),L=LC;if(!out||!L)return;
  out.style.display='';
  const repBtn=$('#lcRepairAllBtn');
  const repairableCount=L.teams.filter(t=>t.issues.length&&t.repair_offered).length;
  if(repBtn){
    if(L.line_editable&&repairableCount>0){
      repBtn.style.display='';
      repBtn.textContent='Repair all flagged teams ('+repairableCount+')';
      repBtn.onclick=()=>lcRepairAll();
    } else {
      repBtn.style.display='none';
    }
  }
  let h='<div class="lcTop"><b>'+esc(L.league_name)+': </b>'+L.teams_checked+' teams checked, '+L.with_issues+' with issue'+(L.with_issues===1?'':'s')+(L.line_editable?'':' — info only (no roster rules, so no auto-repair)')+'<span style="flex:1"></span><button id="lcCopy" title="Copy the report as plain text">Copy report</button><button id="lcSave" title="Download the report as a .txt file">Download report</button></div>';
  if(L.with_issues===0)h+='<div class="hint" style="padding:10px 0">All teams are clean: no missing goalie on the lines, the dressed counts match the league rules, and every line slot is held by a dressed player of the team.</div>';
  for(const t of L.teams)if(t.issues.length){
    h+='<div class="lcTeam"><div><b>#'+t.number+(t.name?' '+esc(t.name):'')+'</b> <span class="sub">'+t.issues.length+' problem'+(t.issues.length===1?'':'s')+'</span></div>'
      +t.issues.map(lcIssueHtml).join('')
      +(t.advice?'<div class="lcAdv"><b>What to do:</b> '+esc(t.advice)+'</div>':'');
    if(L.line_editable&&t.repair_offered)h+='<div class="bar" style="margin-top:6px"><button class="primary lcFix" data-n="'+t.number+'" title="Re-deal this team\'s lines with the best available players (a preview first)">Repair lines</button></div>';
    if(L.line_editable&&t.spots_repair)h+='<div class="bar" style="margin-top:6px"><button class="primary lcSpots" data-n="'+t.number+'" title="Put this team\'s line spots back in order (a preview first)">Repair line spots</button></div>';
    h+='</div>';
  }
  out.innerHTML=h;
  $('#lcCopy').addEventListener('click',async()=>{
    const t=lcText(),ok=()=>say('Report copied to the clipboard.');
    if(navigator.clipboard&&navigator.clipboard.writeText){
      try{await navigator.clipboard.writeText(t);ok();return}catch(e){/* fall back to the hidden textarea */}
    }
    const ta=document.createElement('textarea');ta.value=t;ta.style.display='none';document.body.appendChild(ta);ta.select();
    try{document.execCommand('copy');ok()}catch(e){say('Could not copy the report: '+e.message,'err')}
    document.body.removeChild(ta);
  });
  $('#lcSave').addEventListener('click',()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([lcText()],{type:'text/plain'}));
    a.download=((META&&META.loaded)||'roster')+'_'+LC.league+'_lines-check.txt';
    document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  });
  out.querySelectorAll('.lcFix').forEach(b=>b.addEventListener('click',()=>lcRepair(+b.dataset.n)));
  out.querySelectorAll('.lcSpots').forEach(b=>b.addEventListener('click',()=>repairSpots(+b.dataset.n,lcCheck)));
}
// Repair line spots (a team whose spot columns are mixed up): preview, then apply as one undoable change.
async function repairSpots(team,after){
  let pv;
  try{pv=await api('/api/lines/spots',{team})}catch(e){return say(e.message,'err')}
  if(!pv.can_apply)return say("Can't repair the line spots of "+(pv.name||team)+': '+pv.reason,'warn');
  modal(`<h3 style="margin-top:0">Repair the line spots of ${esc(pv.name||('team #'+pv.team))}?</h3>
    <div class="sub">This team's line spots are mixed up in the roster, so its lines can't be read or set. The repair:</div>
    <ul>${pv.steps.map(s=>'<li>'+esc(s)+'</li>').join('')}</ul>
    <div class="sub">Only line-spot and dressed markers of these roster rows change (${pv.changes} values); no player changes team. Afterwards you can set the lines as usual. Nothing is written to disk until you press Save. ${pv.undoable?'Undo takes it back.':'Undo can\'t take this one back (the extra row lies outside the roster table\'s counted rows); Discard does, as long as you haven\'t saved.'}</div>
    <div class="bar"><button class="primary" id="spGo">Repair</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;
  $('#spGo').onclick=async()=>{closeModal();
    try{const r=await api('/api/lines/spots',{team,apply:true});opDone(r);if(after)after()}catch(e){say(e.message,'err')}};
}
async function lcCheck(){
  await lcInitLeagues();
  if(!META||!META.loaded){
    try{
      const st=await api('/api/status');
      if(st&&st.loaded){if(META)META.loaded=st.loaded;setStatus(st)}
    }catch(e){}
  }
  if(!META||!META.loaded){
    const slot=$('#src')&&$('#src').value;
    if(slot){
      try{
        say('Loading '+($('#src').selectedOptions[0]?$('#src').selectedOptions[0].textContent.split(' — ')[0]:slot)+'…');
        const st=await api('/api/load',{slot});
        if(META)META.loaded=st.loaded;
        setStatus(st);
        refresh();
      }catch(e){
        return say('Load a roster first, then check its lines: '+e.message,'warn');
      }
    } else {
      return say('Load a roster first, then check its lines.','warn');
    }
  }
  const sel=$('#lcLeague')||$('#league');
  const key=(sel&&sel.value)||'nhl';
  const out=$('#lcOut');out.style.display='';out.innerHTML='<div class="hint">Checking the '+esc(key)+' lines…</div>';
  try{
    LC=await api('/api/lines/check?league='+encodeURIComponent(key));lcRender();
    say(LC.league_name+': '+LC.teams_checked+' teams checked, '+LC.with_issues+' with issue'+(LC.with_issues===1?'':'s')+'.',LC.with_issues?'warn':'ok');
  }catch(e){lcReset();say(e.message,'err')}
}
async function lcRepair(n){
  let pv;
  try{pv=await api('/api/lines/repair',{team:n})}
  catch(e){return say(e.message,'err')}
  if(!pv.can_apply){
    if(pv.apply_error)return say('Cannot repair '+pv.name+': '+pv.apply_error,'warn');
    return say('Nothing to repair on '+pv.name+' - the check found no issue the lines re-deal fixes.','warn');
  }
  const nm=id=>id==null?'—':(pv.names[id]||'player #'+id);
  const show=(g,L)=>{
    if(g==='F'){let s='';for(let k=0;k<4;k++)s+='Line '+(k+1)+': '+[0,1,2].map(j=>nm(L[3*k+j])).join(' · ')+'<br>';return s}
    if(g==='D'){let s='';for(let k=0;k<3;k++)s+='Pair '+(k+1)+': '+nm(L[2*k])+' · '+nm(L[2*k+1])+'<br>';return s}
    return 'Starter: '+nm(L[0])+'<br>Backup: '+nm(L[1]);
  };
  const blocks=L=>'<b>Forwards</b><div>'+show('F',L.F)+'</div><b>Defence (3 pairs)</b><div>'+show('D',L.D)+'</div><b>Goalies</b><div>'+show('G',L.G)+'</div>';
  modal(`<h3 style="margin-top:0">Repair ${esc(pv.name||('team #'+pv.team))} lines?</h3>
    <div class="sub">This re-deals the team with the best available players by overall and position (12 forwards, 6 defencemen, 2 goalies). It fixes: ${pv.fixes.map(x=>esc(x.replace(/\.$/,''))).join('; ')}. Nothing is written to disk until you press Save, and the change is one Undo away.</div>
    <div class="grid2"><div><b>Current lines</b>${blocks(pv.before)}</div><div><b>Lines after the repair</b>${blocks(pv.after)}</div></div>
    <div class="bar"><button class="primary" id="lcGo" title="Apply the repair">Apply</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;
  $('#lcGo').onclick=async()=>{
    closeModal();
    try{const r=await api('/api/lines/repair',{team:n,apply:true});opDone(r);lcCheck()}
    catch(e){say(e.message,'err')}
  };
}
async function lcRepairAll(){
  if(!LC)return;
  const repairable=LC.teams.filter(t=>t.issues.length&&t.repair_offered);
  if(!repairable.length)return say('No teams with auto-repair offered.','warn');
  modal(`<h3 style="margin-top:0">Repair all ${repairable.length} flagged teams in ${esc(LC.league_name)}?</h3>
    <div class="sub">This will re-deal default lines on all ${repairable.length} flagged teams with their best available players (12 forwards, 6 defencemen, 2 goalies). Nothing is written to disk until you press Save, and this batch is undoable via the Review changes drawer.</div>
    <div class="bar"><button class="primary" id="lcAllGo">Repair all ${repairable.length} teams</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;
  $('#lcAllGo').onclick=async()=>{
    closeModal();
    try{
      const r=await api('/api/lines/repair-all',{league:LC.league});
      opDone(r);
      lcCheck();
    }catch(e){say(e.message,'err')}
  };
}
(function(){
  const b=$('#lcBtn');if(b)b.addEventListener('click',lcCheck);
  lcInitLeagues();
})();
