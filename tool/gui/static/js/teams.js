// ---- teams tab (issue #8: league selector above the list; the NHL view is unchanged)
let TEAM=null,TAB='P',LEAGUE='nhl',LEAGUES=[],TEAMDATA=[],TEAM_SEQ=0,INFO_SEQ=0,leagueWired=false,teamNote=null,SHOWEMPTY=false,emptyBar=null;
try{const _savedLeague=sessionStorage.getItem('nhl27.league');if(_savedLeague)LEAGUE=_savedLeague}catch(e){}
function showTab(t){if(t!==TAB)xfTipHide();   // a pinned X-Factor tooltip must not survive a tab switch
TAB=t;$('#tabP').classList.toggle('on',t==='P');$('#tabT').classList.toggle('on',t==='T');$('#tabX').classList.toggle('on',t==='X');
  document.querySelector('main:not(#teamsMain):not(#toolsMain)').style.display=t==='P'?'':'none';$('#teamsMain').style.display=t==='T'?'grid':'none';$('#toolsMain').style.display=t==='X'?'grid':'none';
  if(t==='T')loadTeams()}
$('#tabP').onclick=()=>showTab('P');$('#tabT').onclick=()=>showTab('T');$('#tabX').onclick=()=>showTab('X');
async function initLeagueBar(){
  const sel=$('#league');if(!sel)return;
  if(LEAGUES.length===0){try{LEAGUES=(await api('/api/leagues')).leagues||[]}catch(e){LEAGUES=[]}
    // issue 23: World Juniors is a view of the national teams (the junior ones, found from birth years), listed after them
    const ni=LEAGUES.findIndex(l=>l.key==='national');
    if(ni>=0)LEAGUES.splice(ni+1,0,{key:'world_juniors',name:'World Juniors',tier:LEAGUES[ni].tier,playable:true,notes:[],line_editable:false,view_of:'national'})}
  if(!LEAGUES.some(l=>l.key===LEAGUE))LEAGUE='nhl';   // a stale stored choice must not break the tab
  sel.innerHTML=LEAGUES.map(l=>`<option value="${esc(l.key)}"${l.key===LEAGUE?' selected':''}>${esc(l.name)}${l.playable?'':' (not playable)'}</option>`).join('');
  sel.disabled=LEAGUES.length===0;
  if(!leagueWired){leagueWired=true;sel.addEventListener('change',onLeagueChange)}
}
function onLeagueChange(){
  LEAGUE=$('#league').value;
  try{sessionStorage.setItem('nhl27.league',LEAGUE)}catch(e){}
  TEAM=null;TEAMDATA=[];INFO_SEQ++;   // a league switch invalidates any in-flight team page (issue #9)
  tcmpReset();   // a team pick is only valid inside its league (issue #25)
  if(typeof lcReset==='function')lcReset();   // a check report belongs to its league (issue #11)
  $('#teamDetail').innerHTML='<div class="hint">Select a team.</div>';   // never show a stale team page under another league
  hideLeagueNote();
  loadTeams()
}
function getLeagueNote(){
  if(!teamNote){teamNote=document.createElement('div');teamNote.className='hint';teamNote.style.display='none';
    $('#teamList').parentElement.insertBefore(teamNote,$('#teamList'))}
  return teamNote
}
function hideLeagueNote(){if(teamNote)teamNote.style.display='none'}
function getEmptyBar(){
  if(!emptyBar){emptyBar=document.createElement('div');emptyBar.className='hint';emptyBar.style.display='none';
    $('#teamList').parentElement.insertBefore(emptyBar,$('#teamList'))}
  return emptyBar
}
async function loadTeams(){
  const seq=++TEAM_SEQ;
  try{
    await initLeagueBar();
    const r=LEAGUE==='nhl'?await api('/api/teams'):await api('/api/teams?league='+encodeURIComponent(LEAGUE));
    if(seq!==TEAM_SEQ)return;   // a newer load (league switch) started - drop this stale result (issue #8)
    TEAMDATA=r.teams;
    const dhint=$('#teamList').nextElementSibling;   // the "Dressed = skaters / goalies (18 / 2)" line, NHL only
    if(LEAGUE==='nhl'){
      if(dhint)dhint.style.display='';if(emptyBar)emptyBar.style.display='none';
      $('#teamList').innerHTML='<div class="trow hd"><div>Team</div><div>Status</div><div class="num">Skaters</div><div class="num">Goalies</div></div>'+r.teams.map(t=>`<div class="trow${TEAM===t.team?' sel':''}" data-t="${t.team}" title="${esc(t.issues.join('\n'))}"><b>${t.team}</b><div class="${t.ok?'ok':'bad'}">${t.ok?'OK':t.issues.length+' issue'+(t.issues.length>1?'s':'')}</div><div class="num ${t.dressed_skaters==18?'ok':'bad'}">${t.dressed_skaters}/18</div><div class="num ${t.dressed_goalies==2?'ok':'bad'}">${t.dressed_goalies}/2</div></div>`).join('');
    }else{
      if(dhint)dhint.style.display='none';   // that legend does not describe the non-NHL "Dressed" column
      const lg=LEAGUES.find(l=>l.key===LEAGUE);
      const note=getLeagueNote();
      if((lg&&!lg.playable)||r.teams.every(t=>t.roster_rows===0)){
        note.textContent=(lg?lg.name:'This league')+' is not usable in the game: '+(lg&&lg.notes?lg.notes:'no team in it has a roster row.');
        note.style.display='';
      }else hideLeagueNote();
      // teams with neither players nor roster rows are hidden by default (toggle below); the full list stays in TEAMDATA so every team is still reachable (issue #8). A team with rows but no own players (the national teams: issue 19 follow-up) is not hidden.
      const empty=r.teams.filter(t=>t.players===0&&t.roster_rows===0),bar=getEmptyBar();let shown=r.teams;
      if(empty.length&&empty.length<r.teams.length){
        if(!SHOWEMPTY)shown=r.teams.filter(t=>t.players>0||t.roster_rows>0);
        bar.innerHTML=(SHOWEMPTY?'Showing '+empty.length+' empty team'+(empty.length===1?'':'s')+' (no players, no roster rows). ':empty.length+' empty team'+(empty.length===1?'':'s')+' hidden (no players, no roster rows). ')+'<button style="font-size:12px">'+(SHOWEMPTY?'Hide them':'Show them')+'</button>';
        bar.style.display='';bar.querySelector('button').addEventListener('click',()=>{SHOWEMPTY=!SHOWEMPTY;loadTeams()});
      }else bar.style.display='none';
      $('#teamList').innerHTML='<div class="trow hd info"><div>#</div><div>Team</div><div class="num">Players</div><div class="num">Roster rows</div><div class="num" title="Roster rows with the dressed flag">Dressed</div></div>'+shown.map((t,k)=>`<div class="trow info${TEAM===t.team?' sel':''}" data-t="${esc(t.team)}" title="${esc(t.name)} (save team number ${t.number})"><b>${k+1}</b><div>${esc(t.name||('Team '+t.number))}</div><div class="num">${t.players===0?'no players':t.players}</div><div class="num">${t.roster_rows===0?'no roster rows':t.roster_rows}</div><div class="num">${t.dressed}</div></div>`).join('');
    }
    document.querySelectorAll('.trow:not(.hd)').forEach(el=>el.onclick=()=>(LEAGUE==='nhl'?openTeam(el.dataset.t):openInfoTeam(el.dataset.t)));
    if(TEAM)(LEAGUE==='nhl'?openTeam(TEAM):openInfoTeam(TEAM))
  }catch(e){if(seq===TEAM_SEQ)$('#teamList').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
async function openInfoTeam(id){
  const seq=++INFO_SEQ;   // stale guard: a slower response for team A must not overwrite the page of team B (issue #9)
  TEAM=id;document.querySelectorAll('.trow:not(.hd)').forEach(el=>el.classList.toggle('sel',el.dataset.t===id));
  const t=TEAMDATA.find(x=>x.team===id)||{number:+id||0,name:'',players:0,roster_rows:0};
  try{
    const r=await api('/api/team?n='+encodeURIComponent(id));   // ?n= is only used for non-NHL teams; the NHL page keeps /api/team/<tri>
    if(seq!==INFO_SEQ)return;
    let h=`<h2 style="margin:12px 10px 0">${esc(r.name||t.name||('Team '+r.number))} <span class="sub">#${r.number} · ${esc(r.league_name)}</span>${r.line_editable?' <button id="linesBtn" style="font-size:12px;margin-left:10px" title="Open the line editor for this team (forward, defence, goalie lines, power play and penalty kill)">Edit lines</button>':''}${r.can_replace?' <button id="replBtn" style="font-size:12px;margin-left:6px" title="Take players off this team and put others on, without changing anyone&#39;s club">Replace players</button>':''} <button id="tcmpBtn" style="font-size:12px;margin-left:10px" title="Add this team to the compare tray (pick 2 to 4 teams of this league, then press Compare)">Compare</button></h2>`;   // issue #10: line-editable leagues get the lines editor
    // the roster health issues (issue #12): same ⚠ list as the NHL page; the
    // page has no Fix-lines button, but the line-editable leagues (issue #10)
    // get an Edit lines button in the header
    if(r.issues.length)h+='<div class="issues" style="margin:8px 10px">'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+'</div>';
    if(r.notes&&r.notes.length)h+='<div class="tnote" style="margin:8px 10px">'+r.notes.map(x=>'<div>'+esc(x)+'</div>').join('')+'</div>';   // issue 19 follow-up: shared-row pages say where the roster comes from
    if(r.junior){const old=r.players.filter(p=>p.too_old).length;h+='<div class="tnote" style="margin:8px 10px">World Juniors team: '+(old?old+' player'+(old===1?' is':'s are')+' born before '+r.junior.born_from+', so too old for '+r.junior.year+'. Use <b>Replace players</b> to bring in younger ones.':'everyone can play in '+r.junior.year+'.')+'</div>'}   // issue 23
    if(r.players.length===0&&r.not_dressable.length===0){
      h+='<div class="hint" style="margin:8px 10px">No players on this team.</div>';
    }else{
      const G={F:'Forwards',D:'Defence',G:'Goalies'};
      h+=r.players.length
        ?`<div class="sub" style="margin:0 10px">${r.players.length} player${r.players.length===1?'':'s'} on the roster · dressed ${r.dressed_skaters} skater${r.dressed_skaters===1?'':'s'} + ${r.dressed_goalies} goalie${r.dressed_goalies===1?'':'s'}</div>`
        :`<div class="sub" style="margin:0 10px">${r.not_dressable.length} player${r.not_dressable.length===1?'':'s'} on the team, but ${r.not_dressable.length===1?'he has no roster row, so he cannot':'none has a roster row, so none of them can'} be dressed</div>`;
      if(!r.line_editable){   // issue #10: read-only leagues explain why their lines cannot be edited here
        const lg=LEAGUES.find(l=>l.key===r.league);
        h+='<div class="hint" style="margin:8px 10px">Lines for this league are read-only here: '+(lg&&!lg.playable?"the game cannot use this league, so it has no usable lines.":"the tool can't edit this league's lines.")+'</div>';
      }
      for(const g of ['F','D','G']){const L=r.players.filter(p=>p.group===g);const d=L.filter(p=>p.dressed).length;
        h+=`<div class="grp"><span>${G[g]}</span><span>${d} dressed of ${L.length}</span></div>`+L.map(p=>`<div class="prow${p.dressed?'':' off'}" data-id="${p.id}"><span class="dr" title="${p.dressed?'dressed':'not dressed (scratched)'}">${p.dressed?'●':'○'}</span><div>${esc(p.first)} ${esc(p.last)}${r.from_rows&&p.club?' ('+esc(p.club)+')':''}${p.too_old?' <span class="tag LOW" title="born '+p.born+': too old for the '+r.junior.year+' World Juniors">too old for '+r.junior.year+'</span>':''}${p.edited?' <span class="dot">●</span>':''}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('')}
      if(r.not_dressable.length)h+='<div class="grp"><span>On the team but without a roster row (cannot be dressed)</span></div>'+r.not_dressable.map(p=>`<div class="prow off" data-id="${p.id}"><span>–</span><div>${esc(p.first)} ${esc(p.last)}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('');
    }
    $('#teamDetail').innerHTML=h;
    if($('#linesBtn'))$('#linesBtn').onclick=()=>openLines(r.number,r.name||t.name);   // issue #10: the lines editor takes a team number
    if($('#replBtn'))$('#replBtn').onclick=()=>{try{openReplace(r,id)}catch(e){say('Replace players could not open: '+e.message,'err')}};   // issue 23: never fail silently
    document.querySelectorAll('.prow').forEach(el=>el.onclick=()=>{showTab('P');select(+el.dataset.id)})
  }catch(e){if(seq===INFO_SEQ)$('#teamDetail').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
async function openTeam(t){
  TEAM=t;document.querySelectorAll('.trow:not(.hd)').forEach(el=>el.classList.toggle('sel',el.dataset.t===t));
  try{const r=await api('/api/team/'+t);const G={F:'Forwards',D:'Defence',G:'Goalies'};let h=`<h2 style="margin:12px 10px 0">${t} <button id="linesBtn" style="font-size:12px;margin-left:10px" title="Open the line editor for this team (forward, defence, goalie lines, power play and penalty kill)">Edit lines</button><button id="tcmpBtn" style="font-size:12px;margin-left:10px" title="Add this team to the compare tray (pick 2 to 4 teams of this league, then press Compare)">Compare</button></h2><div class="sub" style="margin:0 10px">${r.players.length} players on the NHL roster · dressed ${r.dressed_skaters} skaters + ${r.dressed_goalies} goalies</div>`;
    if(r.lines_readable===false)h+='<div class="issues">'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+(r.spots_open?'':'<div style="margin-top:6px"><button id="spotsBtn" style="font-size:12px" title="Put this team\'s line spots back in order (a preview first)">Repair line spots</button> <small>shows what it would change before doing anything</small></div>')+'</div>';
    else if(r.issues.length){   // Fix lines re-deals who dresses: offered only when the dressed counts are wrong
      const redeal=r.dressed_skaters!==18||r.dressed_goalies!==2;
      h+='<div class="issues">'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+(redeal
        ?'<div style="margin-top:6px"><button id="fixBtn" style="font-size:12px" title="Rebuild the lines of this team automatically">Fix lines</button> <small>re-deals the default 18 skaters + 2 goalies from the players who have roster rows</small></div>'
        :'<div style="margin-top:6px"><small>The lines themselves are fine (18 skaters + 2 goalies dressed), so there is nothing to re-deal.'
          +(r.issues.some(x=>/empty roster row/.test(x))?' An empty roster spot is a free spot that does no harm.':'')
          +(r.not_dressable.length?' A player without a roster spot can be given one with the button below.':'')+'</small></div>')+'</div>'}
    if(r.notes&&r.notes.length)h+='<div class="tnote">'+r.notes.map(x=>'<div>'+esc(x)+'</div>').join('')+'</div>';
    if(r.not_dressable.length)h+='<div class="bar" style="margin:6px 10px">'+r.not_dressable.map(p=>`<button class="nrBtn" data-id="${p.id}" title="Pick a player of this team to send down to the farm team; ${esc(p.first+' '+p.last)} takes his roster spot">Give ${esc(p.first+' '+p.last)} a roster spot…</button>`).join(' ')+'</div>';
    for(const g of ['F','D','G']){const L=r.players.filter(p=>p.group===g);const d=L.filter(p=>p.dressed).length;
      h+=`<div class="grp"><span>${G[g]}</span><span>${d} dressed of ${L.length}</span></div>`+L.map(p=>`<div class="prow${p.dressed?'':' off'}" data-id="${p.id}"><span class="dr" title="${p.dressed?'dressed':'not dressed (scratched)'}">${p.dressed?'●':'○'}</span><div>${esc(p.first)} ${esc(p.last)}${p.edited?' <span class="dot">●</span>':''}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('')}
    if(r.not_dressable.length)h+='<div class="grp"><span>On the team but without a roster row (cannot be dressed)</span></div>'+r.not_dressable.map(p=>`<div class="prow off" data-id="${p.id}"><span>–</span><div>${esc(p.first)} ${esc(p.last)}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('');
    $('#teamDetail').innerHTML=h;$('#linesBtn').onclick=()=>openLines(t);document.querySelectorAll('.nrBtn').forEach(b=>b.onclick=()=>giveSpot(+b.dataset.id,t));if($('#spotsBtn'))$('#spotsBtn').onclick=()=>repairSpots(t,()=>openTeam(t));if($('#fixBtn'))$('#fixBtn').onclick=async()=>{try{const a=await api('/api/autofix',{team:t});if(a.failed&&a.failed.length){setStatus(a);say(a.message,'warn')}else if(a.unchanged){setStatus(a);say(a.message,'ok')}else opDone(a);openTeam(t)}catch(e){say(e.message,'err')}};
    document.querySelectorAll('.prow').forEach(el=>el.onclick=()=>{showTab('P');select(+el.dataset.id)})
  }catch(e){$('#teamDetail').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
// Give a roster spot: a player on the team without a roster row takes the row (and line spots) of a player the user
// picks, who goes down to the farm team. Pick, preview, then apply as one undoable change.
async function giveSpot(pid,t){
  let c;try{c=await api('/api/rosterspot',{id:pid})}catch(e){return say(e.message,'err')}
  if(!c.farm)return say(c.team+' has no farm team in this roster, so nobody can be sent down.','warn');
  if(!c.candidates.length)return say('Nobody on '+c.team+' at '+c.name+'\'s position has a roster spot to give up.','warn');
  const opt=x=>`<label class="nrPick"><input type="radio" name="nrDown" value="${x.id}"> <b>${esc(x.name)}</b> <span class="sub">${esc(x.pos)} ${x.ovr} · ${x.dressed?'dresses':'does not dress'}${x.line_spots?'':' · no line spot'}</span></label>`;
  modal(`<h3 style="margin-top:0">Give ${esc(c.name)} (${esc(c.pos)} ${c.ovr}) a roster spot on ${esc(c.team)}</h3>
    <div class="sub">Pick who goes down to ${esc(c.farm_name)} (${esc(c.team)}'s farm team). ${esc(c.name)} takes his roster spot, and his line spots if he has any. Weakest first.</div>
    <div class="nrList">${c.candidates.map(opt).join('')}</div>
    <div id="nrPv" class="sub" style="min-height:2.6em;margin:8px 0">Pick a player to see what happens.</div>
    <div class="bar"><button class="primary" id="nrGo" disabled>Apply</button><button id="mc">Cancel</button></div>`);
  $('#mc').onclick=closeModal;let down=null;
  document.querySelectorAll('input[name=nrDown]').forEach(i=>i.onchange=async()=>{down=+i.value;$('#nrGo').disabled=true;$('#nrPv').textContent='Working out what happens…';
    try{const p=await api('/api/rosterspot',{id:pid,down});if(down!==+i.value)return;$('#nrPv').innerHTML=(p.ok?'':'<span style="color:var(--bad)">')+esc(p.message)+(p.ok?'':'</span>');$('#nrGo').disabled=!p.ok}
    catch(e){$('#nrPv').innerHTML='<span style="color:var(--bad)">'+esc(e.message)+'</span>'}});
  $('#nrGo').onclick=async()=>{closeModal();try{opDone(await api('/api/rosterspot',{id:pid,down,apply:true}));openTeam(t)}catch(e){say(e.message,'err')}};
}

// Replace players on a national / classic / PWHL team (issue 23): each change re-points one of the team's roster
// spots at another player, who takes over its line spots, dressed state and number; both players keep their clubs.
function openReplace(r,teamKey){
  const year=r.junior?r.junior.year:null;
  const opts=r.players.slice().sort((a,b)=>(b.too_old?1:0)-(a.too_old?1:0)).map(p=>`<option value="${p.id}" data-g="${p.group}">${esc(p.first+' '+p.last)} (${esc(p.pos)}${p.club?', '+esc(p.club):''}${p.too_old?', born '+p.born+', too old for '+year:''})</option>`).join('');
  // "Put on" is an open list (size=6), so the search results are visible and one click picks a player.
  const pairHtml=()=>`<div class="rpair" style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0"><label>Take off<br><select class="rout" style="width:100%"><option value="">— pick a player —</option>${opts}</select></label><label>Put on<br><input class="rq" placeholder="Type a name to search" autocomplete="off" style="width:100%"><select class="rin" size="6" style="width:100%;margin-top:4px"><option value="" disabled>Type at least 2 letters above</option></select></label></div>`;
  modal(`<h3 style="margin-top:0">Replace players on ${esc(r.name)}</h3><div class="sub">The new player takes the old one's spot on this team: his lines, whether he dresses, and his number. Both players stay on their own clubs.${r.junior?' Players born before '+r.junior.born_from+' are too old for the '+year+' World Juniors; they are listed first.':''}</div><div id="rpairs">${pairHtml()}</div><button id="radd" style="font-size:12px">Add another change</button><div id="rprev" style="margin-top:10px"><div class="hint">Pick a player to take off, then search for one to put on.</div></div><div class="bar"><button class="primary" id="rgo" title="Make the changes (checked first)">Apply</button><button id="mc">Cancel</button></div>`);
  const show=pv=>{$('#rprev').innerHTML=(pv.swaps.map(s=>`<div>✔ <b>${esc(s.in.name)}</b> (${esc(s.in.club)}, born ${s.in.born}) in for <b>${esc(s.out.name)}</b> (${esc(s.out.club)}, born ${s.out.born}) · #${s.number}${s.dressed?' · dressed':''}</div>`).join('')+pv.errors.map(e=>`<div style="color:var(--bad)">⚠ ${esc(e)}</div>`).join('')+(pv.warnings||[]).map(e=>`<div style="color:var(--warn)">⚠ ${esc(e)}</div>`).join(''))||'<div class="hint">Pick a player to take off and one to put on.</div>'};
  const fail=e=>{$('#rprev').innerHTML='<div style="color:var(--bad)">⚠ '+esc(e.message)+'</div>'};
  const pairs=()=>[...document.querySelectorAll('.rpair')].map(el=>[el.querySelector('.rout').value,el.querySelector('.rin').value]).filter(p=>p[0]&&p[1]).map(p=>[+p[0],+p[1]]);
  let last=null,seq=0;   // the newest preview, keyed by the picks it checked
  const preview=async()=>{const P=pairs(),s=++seq;if(!P.length){last=null;return}
    $('#rprev').innerHTML='<div class="hint">Checking…</div>';
    try{const pv=await api('/api/national/replace',{team:r.number,pairs:P});if(s!==seq)return;last={key:JSON.stringify(P),pv};show(pv)}
    catch(e){if(s===seq)fail(e)}};
  const wire=el=>{const q=el.querySelector('.rq'),sel=el.querySelector('.rin');let tm=null;
    q.oninput=()=>{clearTimeout(tm);tm=setTimeout(async()=>{const v=q.value.trim();if(v.length<2)return;
      try{const res=await api('/api/players?'+new URLSearchParams({q:v,lvl:'all',limit:50,sort:'ovr',dir:'desc'}));
        const o=el.querySelector('.rout'),g=o.selectedOptions[0]&&o.selectedOptions[0].dataset.g;   // only players of the same kind as the one coming off
        const grp=x=>x==='G'?'G':(x==='LD'||x==='RD'?'D':'F');
        const rows=(res.players||[]).filter(p=>!g||grp(p.pos)===g);
        // national teams: each player's country; players of another country are listed last and can't be picked
        let fit={players:{}};if(rows.length&&r.league==='national')try{fit=await api('/api/national/fit',{team:r.number,ids:rows.map(p=>p.id)})}catch(e){}
        const F=p=>fit.players[p.id]||{};
        rows.sort((a,b)=>(F(a).fits===false?1:0)-(F(b).fits===false?1:0));
        const note=p=>{const f=F(p);return f.fits===false?' · '+esc(f.country)+', not '+esc(fit.team_country):f.country?' · '+esc(f.country):(fit.team_country?' · country unclear':'')};
        sel.innerHTML=rows.length?rows.map(p=>`<option value="${p.id}"${F(p).fits===false?' disabled':''}>${esc(p.first+' '+p.last)} (${esc(p.pos)}, ${esc(p.club||p.team||'free agent')}, age ${p.age})${note(p)}</option>`).join(''):'<option value="" disabled>No player found'+(g?' of that kind':'')+'</option>';
        preview()}
      catch(e){fail(e)}},250)}};
  document.querySelectorAll('.rpair').forEach(wire);
  $('#rpairs').addEventListener('change',preview);   // each complete pick is checked straight away
  $('#radd').onclick=()=>{const w=document.createElement('div');w.innerHTML=pairHtml();const el=w.firstElementChild;$('#rpairs').appendChild(el);wire(el)};
  $('#rgo').onclick=async()=>{try{const res=await replaceGo(r.number,pairs(),last,show);if(!res)return;setStatus(res);closeModal();say(res.message+' (not saved yet)');openInfoTeam(teamKey)}catch(e){fail(e)}};
  $('#mc').onclick=closeModal;
}
// Apply in the Replace players dialog. It is never greyed out, so a click always does something: with nothing
// picked it says so; when the picks changed since the last check it checks them first (and shows the result);
// it writes only when that check allows it. Returns the apply result, or null when nothing was written.
async function replaceGo(team,P,last,show){
  if(!P.length){show({swaps:[],errors:['Pick a player to take off and one to put on.']});return null}
  let pv=last&&last.key===JSON.stringify(P)?last.pv:null;
  if(!pv){pv=await api('/api/national/replace',{team,pairs:P});show(pv)}
  if(!pv.can_apply)return null;
  return api('/api/national/replace',{team,pairs:P,apply:true});
}
