// ---- teams tab (issue #8: league selector above the list; the NHL view is unchanged)
let TEAM=null,TAB='P',LEAGUE='nhl',LEAGUES=[],TEAMDATA=[],TEAM_SEQ=0,INFO_SEQ=0,leagueWired=false,teamNote=null,SHOWEMPTY=false,emptyBar=null;
try{const _savedLeague=sessionStorage.getItem('nhl24.league');if(_savedLeague)LEAGUE=_savedLeague}catch(e){}
function showTab(t){if(t!==TAB)xfTipHide();   // a pinned X-Factor tooltip must not survive a tab switch
TAB=t;$('#tabP').classList.toggle('on',t==='P');$('#tabT').classList.toggle('on',t==='T');$('#tabX').classList.toggle('on',t==='X');
  document.querySelector('main:not(#teamsMain):not(#toolsMain)').style.display=t==='P'?'':'none';$('#teamsMain').style.display=t==='T'?'grid':'none';$('#toolsMain').style.display=t==='X'?'grid':'none';
  if(t==='T')loadTeams()}
$('#tabP').onclick=()=>showTab('P');$('#tabT').onclick=()=>showTab('T');$('#tabX').onclick=()=>showTab('X');
async function initLeagueBar(){
  const sel=$('#league');if(!sel)return;
  if(LEAGUES.length===0){try{LEAGUES=(await api('/api/leagues')).leagues||[]}catch(e){LEAGUES=[]}}
  if(!LEAGUES.some(l=>l.key===LEAGUE))LEAGUE='nhl';   // a stale stored choice must not break the tab
  sel.innerHTML=LEAGUES.map(l=>`<option value="${esc(l.key)}"${l.key===LEAGUE?' selected':''}>${esc(l.name)}${l.playable?'':' (not playable)'}</option>`).join('');
  sel.disabled=LEAGUES.length===0;
  if(!leagueWired){leagueWired=true;sel.addEventListener('change',onLeagueChange)}
}
function onLeagueChange(){
  LEAGUE=$('#league').value;
  try{sessionStorage.setItem('nhl24.league',LEAGUE)}catch(e){}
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
      // teams with no players are hidden by default (toggle below); the full list stays in TEAMDATA so every team is still reachable (issue #8)
      const empty=r.teams.filter(t=>t.players===0),bar=getEmptyBar();let shown=r.teams;
      if(empty.length&&empty.length<r.teams.length){
        if(!SHOWEMPTY)shown=r.teams.filter(t=>t.players>0);
        bar.innerHTML=(SHOWEMPTY?'Showing '+empty.length+' empty team'+(empty.length===1?'':'s')+' (no players). ':empty.length+' empty team'+(empty.length===1?'':'s')+' hidden (no players). ')+'<button style="font-size:12px">'+(SHOWEMPTY?'Hide them':'Show them')+'</button>';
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
    let h=`<h2 style="margin:12px 10px 0">${esc(r.name||t.name||('Team '+r.number))} <span class="sub">#${r.number} · ${esc(r.league_name)}</span>${r.line_editable?' <button id="linesBtn" style="font-size:12px;margin-left:10px" title="Open the line editor for this team (forward, defence, goalie lines, power play and penalty kill)">Edit lines</button>':''} <button id="tcmpBtn" style="font-size:12px;margin-left:10px" title="Add this team to the compare tray (pick 2 to 4 teams of this league, then press Compare)">Compare</button></h2>`;   // issue #10: line-editable leagues get the lines editor
    // the roster health issues (issue #12): same ⚠ list as the NHL page; the
    // page has no Fix-lines button, but the line-editable leagues (issue #10)
    // get an Edit lines button in the header
    if(r.issues.length)h+='<div class="issues" style="margin:8px 10px">'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+'</div>';
    if(r.players.length===0&&r.not_dressable.length===0){
      h+='<div class="hint" style="margin:8px 10px">No players on this team.</div>';
    }else{
      const G={F:'Forwards',D:'Defence',G:'Goalies'};
      h+=r.players.length
        ?`<div class="sub" style="margin:0 10px">${r.players.length} player${r.players.length===1?'':'s'} on the roster · dressed ${r.dressed_skaters} skater${r.dressed_skaters===1?'':'s'} + ${r.dressed_goalies} goalie${r.dressed_goalies===1?'':'s'}</div>`
        :`<div class="sub" style="margin:0 10px">${r.not_dressable.length} player${r.not_dressable.length===1?'':'s'} on the team, but ${r.not_dressable.length===1?'he has no roster row, so he cannot':'none has a roster row, so none of them can'} be dressed</div>`;
      if(!r.line_editable){   // issue #10: read-only leagues explain why their lines cannot be edited here
        const lg=LEAGUES.find(l=>l.key===r.league);
        h+='<div class="hint" style="margin:8px 10px">Lines for this league are read-only here: '+(lg&&!lg.playable?"the game cannot use this league, so it has no usable lines.":"its roster rows are shared with other teams' players, so the tool cannot re-deal them (issue #51).")+'</div>';
      }
      for(const g of ['F','D','G']){const L=r.players.filter(p=>p.group===g);const d=L.filter(p=>p.dressed).length;
        h+=`<div class="grp"><span>${G[g]}</span><span>${d} dressed of ${L.length}</span></div>`+L.map(p=>`<div class="prow${p.dressed?'':' off'}" data-id="${p.id}"><span class="dr" title="${p.dressed?'dressed':'not dressed (scratched)'}">${p.dressed?'●':'○'}</span><div>${esc(p.first)} ${esc(p.last)}${p.edited?' <span class="dot">●</span>':''}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('')}
      if(r.not_dressable.length)h+='<div class="grp"><span>On the team but without a roster row (cannot be dressed)</span></div>'+r.not_dressable.map(p=>`<div class="prow off" data-id="${p.id}"><span>–</span><div>${esc(p.first)} ${esc(p.last)}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('');
    }
    $('#teamDetail').innerHTML=h;
    if($('#linesBtn'))$('#linesBtn').onclick=()=>openLines(r.number,r.name||t.name);   // issue #10: the lines editor takes a team number
    document.querySelectorAll('.prow').forEach(el=>el.onclick=()=>{showTab('P');select(+el.dataset.id)})
  }catch(e){if(seq===INFO_SEQ)$('#teamDetail').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
async function openTeam(t){
  TEAM=t;document.querySelectorAll('.trow:not(.hd)').forEach(el=>el.classList.toggle('sel',el.dataset.t===t));
  try{const r=await api('/api/team/'+t);const G={F:'Forwards',D:'Defence',G:'Goalies'};let h=`<h2 style="margin:12px 10px 0">${t} <button id="linesBtn" style="font-size:12px;margin-left:10px" title="Open the line editor for this team (forward, defence, goalie lines, power play and penalty kill)">Edit lines</button><button id="tcmpBtn" style="font-size:12px;margin-left:10px" title="Add this team to the compare tray (pick 2 to 4 teams of this league, then press Compare)">Compare</button></h2><div class="sub" style="margin:0 10px">${r.players.length} players on the NHL roster · dressed ${r.dressed_skaters} skaters + ${r.dressed_goalies} goalies</div>`;
    if(r.lines_readable===false)h+='<div class="issues"><div>⚠ This team\'s line spots are mixed up in the roster, so its lines can\'t be set.</div>'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+'<div style="margin-top:6px"><button id="spotsBtn" style="font-size:12px" title="Put this team\'s line spots back in order (a preview first)">Repair line spots</button> <small>shows what it would change before doing anything</small></div></div>';
    else if(r.issues.length){   // Fix lines re-deals who dresses: offered only when the dressed counts are wrong
      const redeal=r.dressed_skaters!==18||r.dressed_goalies!==2;
      h+='<div class="issues">'+r.issues.map(x=>'<div>⚠ '+esc(x)+'</div>').join('')+(redeal
        ?'<div style="margin-top:6px"><button id="fixBtn" style="font-size:12px" title="Rebuild the lines of this team automatically">Fix lines</button> <small>re-deals the default 18 skaters + 2 goalies from the players who have roster rows</small></div>'
        :'<div style="margin-top:6px"><small>The lines themselves are fine (18 skaters + 2 goalies dressed), so there is nothing to re-deal. An empty roster row is a free spot that does no harm; a player without a roster row needs another player moved off the team before he can be dressed.</small></div>')+'</div>'}
    for(const g of ['F','D','G']){const L=r.players.filter(p=>p.group===g);const d=L.filter(p=>p.dressed).length;
      h+=`<div class="grp"><span>${G[g]}</span><span>${d} dressed of ${L.length}</span></div>`+L.map(p=>`<div class="prow${p.dressed?'':' off'}" data-id="${p.id}"><span class="dr" title="${p.dressed?'dressed':'not dressed (scratched)'}">${p.dressed?'●':'○'}</span><div>${esc(p.first)} ${esc(p.last)}${p.edited?' <span class="dot">●</span>':''}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('')}
    if(r.not_dressable.length)h+='<div class="grp"><span>On the team but without a roster row (cannot be dressed)</span></div>'+r.not_dressable.map(p=>`<div class="prow off" data-id="${p.id}"><span>–</span><div>${esc(p.first)} ${esc(p.last)}${XF.chips(p)}</div><div>${p.pos}</div><div>${esc(roleName(p))}</div><div class="tag ${p.pot}">${p.pot}</div><div class="num">${p.age}</div><div class="num"><b>${p.ovr}</b></div></div>`).join('');
    $('#teamDetail').innerHTML=h;$('#linesBtn').onclick=()=>openLines(t);if($('#spotsBtn'))$('#spotsBtn').onclick=()=>repairSpots(t,()=>openTeam(t));if($('#fixBtn'))$('#fixBtn').onclick=async()=>{try{const a=await api('/api/autofix',{team:t});if(a.failed&&a.failed.length){setStatus(a);say(a.message,'warn')}else if(a.unchanged){setStatus(a);say(a.message,'ok')}else opDone(a);openTeam(t)}catch(e){say(e.message,'err')}};
    document.querySelectorAll('.prow').forEach(el=>el.onclick=()=>{showTab('P');select(+el.dataset.id)})
  }catch(e){$('#teamDetail').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
