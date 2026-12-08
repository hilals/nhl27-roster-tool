// ---- compare (issue #25: side-by-side comparison, 2 to 4 players or teams)
// Tray state is in-memory only (session-scoped): player ids picked with the
// Compare button on a player page, team ids picked with the Compare button on
// a team page (teams stay inside the selected league). A new roster load or a
// discard empties both trays. The tables are drawn into #detail / #teamDetail
// in place of the single-player / single-team page; Close returns to the last
// selected one. All controls are reached by one delegated click handler so
// they keep working after the detail panes are re-rendered.
let CMP={players:[],seen:null,view:null,teams:[],tview:null};

function cmpReset(){
  CMP.players=[];CMP.view=null;
  CMP.teams=[];CMP.tview=null;
  renderCmpTray();renderTcmpTray();
}
function renderCmpTray(){
  const t=$('#cmpTray');
  if(!t)return;
  if(!CMP.players.length){t.style.display='none';return}
  t.style.display='flex';
  $('#cmpChips').innerHTML=CMP.players.map(p=>
    `<span class="chip cmpchip" title="${esc(p.name)}"><b>${esc(p.name)}</b><button class="cmpx" data-id="${p.id}" title="Remove ${esc(p.name)} from the compare">×</button></span>`).join('');
  const go=$('#cmpGo');
  go.disabled=CMP.players.length<2;
  go.textContent='Compare ('+CMP.players.length+')';
  go.title=go.disabled?'Pick at least one more player to compare (2 to 4).':'Open a side-by-side table of the picked players.';
}
function cmpAdd(id){
  if(id==null||!CUR)return;
  if(CMP.players.some(p=>p.id===id))return say('Already in the compare tray.','warn');
  if(CMP.players.length>=4)return say('The compare tray holds at most 4 players. Remove one to add another.','warn');
  const was=CMP.players.length;
  CMP.players.push({id,name:CUR.first+' '+CUR.last});
  renderCmpTray();
  if(was<2&&CMP.players.length===2)say('Two players picked. Press Compare above the list to open the table.');
}
function cmpRemove(id){
  CMP.players=CMP.players.filter(p=>p.id!==id);
  renderCmpTray();
  if(document.querySelector('#detail .cmptbl'))CMP.players.length>=2?openCompare():closeCompare();
}
function clearCmpTray(){
  CMP.players=[];renderCmpTray();
  if(document.querySelector('#detail .cmptbl'))closeCompare();
}
function closeCompare(){
  CMP.view=null;
  if(SEL!=null)select(SEL);
  else $('#detail').innerHTML='<div class="hint">Select a player.</div>';
}
// ---- teams: same pattern, one league at a time (LEAGUE/TEAMDATA come from teams.js)
function tcmpName(id){
  if(LEAGUE==='nhl')return id;
  const e=TEAMDATA.find(x=>x.team===id);
  return e?(e.name||('Team '+(e.number||id))):id;
}
function tcmpReset(){
  CMP.teams=[];CMP.tview=null;
  renderTcmpTray();
}
function renderTcmpTray(){
  const t=$('#tcmpTray');
  if(!t)return;
  if(!CMP.teams.length){t.style.display='none';return}
  t.style.display='flex';
  $('#tcmpChips').innerHTML=CMP.teams.map(id=>
    `<span class="chip cmpchip" title="${esc(tcmpName(id))}"><b>${esc(tcmpName(id))}</b><button class="cmpx" data-t="${esc(id)}" title="Remove ${esc(tcmpName(id))} from the compare">×</button></span>`).join('');
  const go=$('#tcmpGo');
  go.disabled=CMP.teams.length<2;
  go.textContent='Compare ('+CMP.teams.length+')';
  go.title=go.disabled?'Pick at least one more team to compare (2 to 4).':'Open a side-by-side table of the picked teams.';
}
function tcmpAdd(id){
  if(!id)return;
  if(CMP.teams.includes(id))return say('Already in the compare tray.','warn');
  if(CMP.teams.length>=4)return say('The compare tray holds at most 4 teams. Remove one to add another.','warn');
  const was=CMP.teams.length;
  CMP.teams.push(id);
  renderTcmpTray();
  if(was<2&&CMP.teams.length===2)say('Two teams picked. Press Compare in the league panel to open the table.');
}
function tcmpRemove(id){
  CMP.teams=CMP.teams.filter(x=>x!==id);
  renderTcmpTray();
  if(document.querySelector('#teamDetail .cmptbl'))CMP.teams.length>=2?openTcmp():closeTcmp();
}
function clearTcmpTray(){
  CMP.teams=[];renderTcmpTray();
  if(document.querySelector('#teamDetail .cmptbl'))closeTcmp();
}
function closeTcmp(){
  CMP.tview=null;
  if(TEAM!=null)(LEAGUE==='nhl'?openTeam(TEAM):openInfoTeam(TEAM));
  else $('#teamDetail').innerHTML='<div class="hint">Select a team.</div>';
}
async function openTcmp(){
  if(CMP.teams.length<2)return;
  let d;
  try{d=await api('/api/compare/teams',{league:LEAGUE==='world_juniors'?'national':LEAGUE,teams:CMP.teams})}
  catch(e){say(e.message,'err');return}
  CMP.tview='t';
  const ts=d.teams,hot=new Set(d.diff_rows),G={F:'Forwards',D:'Defence',G:'Goalies'};
  const cols=ts.map(t=>
    `<th><b>${esc(t.name||t.team)}</b><br><small>${LEAGUE==='nhl'?esc(d.league_name):'#'+t.number+' · '+esc(d.league_name)}</small><br><button class="cmpx" data-t="${esc(t.team)}" title="Remove ${esc(t.name||t.team)} from the compare">×</button></th>`).join('');
  const num=v=>v==null?'<span class="na">—</span>':v;
  const row=(keys,label,cell)=>{const h=(Array.isArray(keys)?keys:[keys]).some(k=>hot.has(k));
    return `<tr${h?' class="cmpdiff"':''}><td>${label}</td>${ts.map(t=>'<td>'+cell(t)+'</td>').join('')}</tr>`};
  const cells=[
    row('name','Team',t=>`<b>${esc(t.name||t.team)}</b><br><small>${LEAGUE==='nhl'?esc(d.league_name):'#'+t.number+' · '+esc(d.league_name)}</small>`),
    row(['dsk','dg'],'Dressed (skaters / goalies)',t=>t.dressed_skaters+' / '+t.dressed_goalies),
  ];
  for(const g of ['F','D','G'])cells.push(
    row(g+'_count',G[g]+' · Players',t=>t.groups[g].count),
    row(g+'_dressed',G[g]+' · Dressed',t=>t.groups[g].dressed),
    row(g+'_ovr_sum',G[g]+' · OVR sum (dressed)',t=>t.groups[g].ovr_sum),
    row(g+'_ovr_avg',G[g]+' · OVR avg (dressed)',t=>num(t.groups[g].ovr_avg)),
    row(g+'_age_avg',G[g]+' · Age avg (dressed)',t=>num(t.groups[g].age_avg)),
  );
  cells.push(
    row('norow_n','Without a roster row',t=>t.norow_n),
    row('issues_n','Depth issues',t=>t.issues&&t.issues.length?t.issues.map(esc).join('<br>'):'<span class="na">none</span>'),
  );
  $('#teamDetail').innerHTML=`<h2 style="margin-top:0">Compare ${ts.length} teams — ${esc(d.league_name)}</h2>
  <div class="sub">Team compare stays inside the selected league. OVR and age figures count the dressed players of each group (the lineup on the ice); <span class="na">—</span> means nobody in that group is dressed. Highlighted rows are the ones that differ.</div>
  <table class="cmptbl"><thead><tr><th></th>${cols}</tr></thead><tbody>${cells.join('')}</tbody></table>
  <div class="bar"><button id="tcmpPrint" title="Print this comparison (the print view shows only the table)">Print</button><button id="tcmpClose" title="Close the comparison and go back to the last team page">Close</button></div>`;
}
function xfChip(p,a){
  // the shared X-Factor tooltip from xfinfo.js (issue #15): hover, keyboard
  // focus and tap all show the name, level and description panel
  return XF.chipHtml(a.code,p.kind==='G'?'G':'S',a.level);
}
const CMP_ROWS=[
  ['ovr','Ovr',p=>'<b>'+p.ovr+'</b>'],
  ['pos','Pos',p=>esc(p.pos)],
  ['hand','Hand',p=>p.hand?esc(p.hand):'<span class="na">—</span>'],
  ['age','Age',p=>p.age],
  ['club','Club',p=>esc(p.club||p.team||'Free agent')],
  ['league','League',p=>esc(p.league_name||p.league||'—')],
  ['role','Role',p=>esc(p.role_name||('role '+p.role))],
  ['pot','Pot',p=>`<span class="tag ${p.pot}">${p.pot}</span>`],
  ['number','Number',p=>(p.number!=null?p.number:p.bio.number)>0?'#'+(p.number!=null?p.number:p.bio.number):'<span class="na">—</span>'],
  ['birth_year','Birth year',p=>p.bio.birth_year],
  ['draft_year','Draft year',p=>p.bio.draft_year],
  ['xf','X-Factors',p=>p.xf&&p.xf.length?p.xf.map(a=>xfChip(p,a)).join(''):'<span class="na">—</span>'],
];
// Attribute rows shown: the union of the keys present in the pick, in the
// game's own order (skater set first). A key missing from a player renders —.
function cmpAttrKeys(pl){
  const have=new Set();pl.forEach(p=>Object.keys(p.attrs||{}).forEach(k=>have.add(k)));
  return [...META.skater_attrs,...META.goalie_attrs].filter(k=>have.has(k));
}
async function openCompare(){
  if(CMP.players.length<2)return;
  let d;
  try{d=await api('/api/compare/players',{ids:CMP.players.map(p=>p.id)})}
  catch(e){say(e.message,'err');return}
  CMP.view='p';
  const pl=d.players,hot=new Set(d.diff_fields);
  const cols=pl.map(p=>
    `<th><b>${esc(p.first)} ${esc(p.last)}</b><br><small>${esc(p.club||p.team||'Free agent')}${p.league_name?' · '+esc(p.league_name):''}</small><br><small>${esc(p.pos)} · ovr ${p.ovr}</small><br><button class="cmpx" data-id="${p.id}" title="Remove ${esc(p.first+' '+p.last)} from the compare">×</button></th>`).join('');
  const rows=CMP_ROWS.map(([k,label,cell])=>
    `<tr${hot.has(k)?' class="cmpdiff"':''}><td>${label}</td>${pl.map(p=>'<td>'+cell(p)+'</td>').join('')}</tr>`).join('');
  const arows=cmpAttrKeys(pl).map(k=>
    `<tr${hot.has('attr:'+k)?' class="cmpdiff"':''}><td>${PRETTY(k)}</td>${pl.map(p=>p.attrs&&p.attrs[k]!=null?'<td class="num">'+p.attrs[k]+'</td>':'<td><span class="na">—</span></td>').join('')}</tr>`).join('');
  $('#detail').innerHTML=`<h2 style="margin-top:0">Compare ${pl.length} players</h2>
  <div class="sub">Highlighted rows are the ones that differ. <span class="na">—</span> means the field does not apply to that player (a goalie has no skater attributes).</div>
  <table class="cmptbl"><thead><tr><th></th>${cols}</tr></thead><tbody>${rows}${arows}</tbody></table>
  <div class="bar"><button id="cmpPrint" title="Print this comparison (the print view shows only the table)">Print</button><button id="cmpClose" title="Close the comparison and go back to the last player page">Close</button></div>`;
}
document.addEventListener('click',e=>{
  const t=e.target;
  if(t.closest('#cmpBtn')){cmpAdd(SEL);return}
  if(t.closest('#tcmpBtn')){tcmpAdd(TEAM);return}
  const rm=t.closest('.cmpx[data-id]');
  if(rm){cmpRemove(+rm.dataset.id);return}
  const trm=t.closest('.cmpx[data-t]');
  if(trm){tcmpRemove(trm.dataset.t);return}
  if(t.closest('#cmpGo')){if(!$('#cmpGo').disabled)openCompare();return}
  if(t.closest('#cmpClear')){clearCmpTray();return}
  if(t.closest('#tcmpGo')){if(!$('#tcmpGo').disabled)openTcmp();return}
  if(t.closest('#tcmpClear')){clearTcmpTray();return}
  if(t.closest('#cmpPrint')||t.closest('#tcmpPrint')){window.print();return}
  if(t.closest('#cmpClose')){closeCompare();return}
  if(t.closest('#tcmpClose')){closeTcmp();return}
});
// A new roster load empties the tray (the ids would point at a different
// roster); the wrapped status handler sees every load/save/discard.
const _cmpStatus=setStatus;
setStatus=function(s){
  if(s.loaded!==CMP.seen){cmpReset();CMP.seen=s.loaded}
  _cmpStatus(s);
};
// Discard reloads the model from disk; clear the tray here too (the load
// path above already covers it when the slot changes).
(()=>{
  const el=$('#discardBtn');
  if(typeof el.onclick==='function'){
    const h=el.onclick;
    el.onclick=async(...a)=>{cmpReset();return h(...a)};
  }
})();
