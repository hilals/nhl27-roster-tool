// columns of the list header; the club column exists only in club mode (non-NHL views), like the rows
const listCols=clubMode=>[['name','Player',''],['club','Club',''],['pos','Pos',''],['age','Age','num'],['role','Role',''],['pot','Pot',''],['ovr','Ovr','num']].filter(h=>clubMode||h[0]!=='club');
// ---- bulk edit (issue #24): tick rows of the search list and apply one change to all of them
const BULK=new Set();      // ids selected for a bulk edit (independent of the selected player SEL)
const ROWNAMES={};         // id -> "First Last" from the last /api/players fetch (for the preview line)
let bulkArm=false;         // two-stage apply: the first click arms, the second applies (same as Save)
let bulkParamsFor=null;    // which op the #bulkParams box is currently filled for

['q','team','pos','lvl'].forEach(id=>$('#'+id).addEventListener(id=='q'?'input':'change',()=>{clearTimeout(timer);timer=setTimeout(refresh,id=='q'?200:0)}));
$('#pleague').addEventListener('change',()=>{   // a league means "everyone in that league", which spans several levels
  if($('#pleague').value)$('#lvl').value='all';
  clearTimeout(timer);timer=setTimeout(refresh,0)});
['hand','xf','xflvl','fa'].forEach(id=>$('#'+id).addEventListener('change',()=>{clearTimeout(timer);timer=setTimeout(refresh,0)}));
['agemin','agemax','ovmin','ovmax'].forEach(id=>$('#'+id).addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(refresh,300)}));
async function refresh(){
  const clubMode=$('#lvl').value!='nhl'||!!$('#pleague').value;
  const p=new URLSearchParams({q:$('#q').value,team:$('#team').value,pos:$('#pos').value,lvl:$('#pleague').value?'all':$('#lvl').value,limit:1000,sort:SORT.k,dir:SORT.desc?'desc':'asc'});
  if($('#pleague').value)p.set('league',$('#pleague').value);
  ['agemin','agemax','ovmin','ovmax','hand','xf'].forEach(id=>{const v=$('#'+id).value.trim();if(v)p.set(id,v)});
  if(+$('#xf').value&&$('#xflvl').value)p.set('xflvl',$('#xflvl').value);
  if($('#fa').checked)p.set('fa','1');
  try{const r=await api('/api/players?'+p);
    if(r.players.length&&r.players[0].role_name===undefined)say('The editor server is out of date. Close its window and start run_gui.bat again, then reload this page.','err');
    $('#list').innerHTML=(r.players.length?'<div class="row hd'+(clubMode?' club':'')+'">'+'<div class="sellopt"><input type="checkbox" id="bulkAll" title="Select every player shown for bulk edit"></div>'+listCols(clubMode).map(([k,t,c])=>`<div data-k="${k}" class="${c}${SORT.k===k?' on':''}">${t}${SORT.k===k?(SORT.desc?' \u25bc':' \u25b2'):''}</div>`).join('')+'</div>':'')+r.players.map(s=>`<div class="row${clubMode?' club':''}${s.id===SEL?' sel':''}" data-id="${s.id}"><div class="sellopt"><input type="checkbox" data-sel="${s.id}"${BULK.has(s.id)?' checked':''} title="Select for bulk edit"></div><div class="n">${esc(s.first)} <b>${esc(s.last)}</b> <small>${s.team||(s.parent?s.parent+({pros:' prospect',ahl:' AHL',other:' rights (not a prospect)'}[s.lvl]||'')+' \u00b7 ':'')+(s.club||'')}</small>${s.edited?' <span class="dot">\u25cf</span>':''}${XF.chips(s)}</div>${clubMode?`<div class="c">${esc(s.club||'')}</div>`:''}<div>${s.pos}<span class="hmark" title="${s.hand=='R'?'Right-handed':'Left-handed'}">${s.hand}</span></div><div class="num">${s.age}</div><div>${roleName(s)}</div><div class="tag ${s.pot}">${s.pot}</div><div class="num"><b>${s.ovr}</b></div></div>`).join('')||'<div class="hint">No players match.</div>';
    r.players.forEach(s=>ROWNAMES[s.id]=s.first+' '+s.last);
    $('#total').textContent=r.total>r.players.length?`Showing top ${r.players.length} of ${r.total}. Narrow the search.`:r.total+' players';
    document.querySelectorAll('.row:not(.hd)').forEach(el=>el.onclick=()=>select(+el.dataset.id));
    document.querySelectorAll('.row.hd [data-k]').forEach(el=>el.onclick=()=>{const k=el.dataset.k;if(SORT.k===k)SORT.desc=!SORT.desc;else{SORT.k=k;SORT.desc=['ovr','role','pot'].includes(k)}refresh()});    document.querySelectorAll('.sellopt input[data-sel]').forEach(cb=>cb.addEventListener('click',e=>{
      e.stopPropagation();
      const id=+cb.dataset.sel;
      if(cb.checked)BULK.add(id);else BULK.delete(id);
      bulkBar()}));
    const ba=$('#bulkAll');
    if(ba){
      const vis=[...document.querySelectorAll('.sellopt input[data-sel]')];
      ba.checked=vis.length>0&&vis.every(c=>c.checked);
      ba.indeterminate=vis.some(c=>c.checked)&&!ba.checked;
      ba.addEventListener('click',e=>{
        e.stopPropagation();
        const on=ba.checked;   // the click already flipped the box, so it now shows the state the rows should take (same pattern as the row checkboxes; issue #24)
        vis.forEach(c=>{c.checked=on;if(on)BULK.add(+c.dataset.sel);else BULK.delete(+c.dataset.sel)});
        bulkBar()});
    }

  }catch(e){$('#list').innerHTML='<div class="hint">'+esc(e.message)+'</div>'}
}
async function select(id){SEL=id;try{CUR=await api('/api/player/'+id);render();document.querySelectorAll('.row:not(.hd)').forEach(el=>el.classList.toggle('sel',+el.dataset.id===id))}catch(e){say(e.message,'err')}}
function roleName(s){return s.role_name||('role '+s.role)}
const PRETTY=k=>k.replace(/([A-Z])/g,' $1').replace(/^./,c=>c.toUpperCase());
function abilOpts(kind,val){const cat=META.xf[kind=='G'?'goalie':'skater'];const items=Object.entries(cat).map(([c,n])=>[+c,n]).sort((a,b)=>a[1].localeCompare(b[1]));
  return '<option value="0">— none —</option>'+items.map(([c,n])=>`<option value="${c}"${c==val?' selected':''}>${esc(n)}</option>`).join('')}
function lvlOpts(val){return '<option value="0">—</option>'+Object.entries(META.xf_levels||{}).map(([k,n])=>`<option value="${k}"${+k===val?' selected':''}>${esc(n)}</option>`).join('')}
// NHL 27 X-Factors (tool/xfactors27.py): up to 3 abilities for skaters, 1 for goalies, each with its own level
function xfSlotsHtml(p,g){
  if(!p.xf_supported)return '<div class="sub">This save has no NHL 27 X-Factor fields, so X-Factors cannot be shown or edited.</div>';
  const rows=Array.from({length:p.xf_slots},(_,i)=>{const a=p.xf[i]||{code:0,level:0};
    return `<div class="xfslot"><label class="f">X-Factor ${i+1}<select class="xfcode xfsel" data-xfkind="${g?'G':'S'}">${abilOpts(p.kind,a.code)}</select></label><label class="f">Level<select class="xflv">${lvlOpts(a.level)}</select></label></div>`}).join('');
  return `<div class="xfslots">${rows}</div><div class="sub" style="margin-top:6px">${g?'A goalie holds one X-Factor':'A skater holds up to 3 X-Factors'}, each at a level: Specialist, All-Star or Elite. The game keeps them sorted, so their order can change after Apply.</div>`;
}
function render(){
  const p=CUR,g=p.kind==='G';
  const inTeam=p.number>0&&p.league&&p.league!='unknown';   // free agents and unknown-bucket players have no team page in the Teams tab
  const attrs=(g?META.goalie_attrs:META.skater_attrs).map(k=>`<div class="attr" data-k="${k}"><span>${PRETTY(k)}</span><input type="number" min="1" max="99" value="${p.attrs[k]}" data-orig="${p.attrs[k]}"></div>`).join('');
  const roles=Object.entries(p.role_labels).map(([k,v])=>`<option value="${k}"${+k===p.role?' selected':''}>${k} — ${esc(v)}</option>`).join('');
  $('#detail').innerHTML=`<div class="phead"><div class="pthumb" id="pThumb" title="Click to upload a photo"><span>Upload<br>photo</span></div><div style="flex:1;min-width:0"><h2 style="margin-top:0">${esc(p.first)} ${esc(p.last)}</h2>
  <div class="sub">${p.team||((p.parent?p.parent+({pros:' prospect',ahl:' AHL',other:' rights'}[p.lvl]||'')+' · ':'')+(p.club||'no NHL team'))} · ${p.pos} (${p.hand}-handed) · age ${p.age} · #${p.bio.number} · born ${p.bio.birth_year} · drafted ${p.bio.draft_year} (round ${p.bio.draft_round}, pick ${p.bio.draft_pick})</div>
  <div style="margin-top:6px"><label class="btnlike" for="pPick" title="Choose an image file from your computer to use as this player's portrait">Upload photo</label><input type="file" id="pPick" accept="image/*" style="display:none"> <span class="sub">or drop an image anywhere on this panel, or paste one with Ctrl+V</span></div></div></div>
  <div class="grid2">
    <label class="f">Overall<input id="ovr" type="number" min="40" max="99" value="${p.ovr}"><span class="ovrnote" id="ovrNote">follows the attributes you edit</span></label>
    <label class="f">Role (word under POTENTIAL)<select id="role">${roles}</select></label>
    <label class="f">Potential tag<select id="pot">${['HIGH','MED','LOW'].map(t=>`<option${t===p.pot?' selected':''}>${t}</option>`).join('')}</select></label>
    ${g?'':`<label class="f" title="Low leans to shooting, high to passing">Shot bias (low = shoot, high = pass)<input id="bias" type="number" min="0" max="14" value="${p.shotBias}"></label>`}
    <label class="f" title="Only numbers no teammate wears are offered: two players on one team cannot share a number">Number<select id="num">${(p.bio.free_numbers.includes(p.bio.number)?[]:[p.bio.number]).concat(p.bio.free_numbers).map(n=>`<option value="${n}"${n===p.bio.number?' selected':''}>#${n}</option>`).join('')}</select></label>
  </div>
  <div class="ovrwarn" id="ovrWarn" style="display:none"></div>
  <h3>X-Factors</h3>
  ${xfSlotsHtml(p,g)}
  <h3>${g?'Goalie':'Skater'} attributes</h3><div class="attrs">${attrs}</div>
  <div class="sub" style="margin-top:8px">The game does not recalculate overall, so this tool does it for you: editing an attribute moves the overall by the change our own estimate of the formula predicts. You can still type an overall; a warning shows when it does not fit the attributes.</div>
  <div class="myr" id="myr">${myrHtml(p)}</div>
  <div class="bar"><button class="primary" id="apply" title="Write the edits on this screen to the player in memory. Use Save in the top bar to write them to the game file.">Apply to this player</button><button id="rev" title="Discard the edits you made on this screen and reload the player's current values.">Undo changes to this player</button>${inTeam?'<button id="teamBtn" title="Open this player\'s team page in the Teams tab">Show in team</button>':''}<button id="tradeBtn" title="Move this player to another team (opens a team picker). Dressed status and lines are fixed up for you.">Trade</button><button id="mvBtn" title="Move this player to any team of any league, or to the free agents (league + team pickers, with a preview of what the move does to everyone else).">Move to&hellip;</button><button id="replBtn" title="Put a different player in this player's place on the roster, so the new one inherits the roster spot and lines.">Swap in another player</button><button id="relBtn" title="Release this player to free agency (opens a confirmation first).">Release</button><button id="retBtn" title="Retire this player: release him and set his overall to the lowest so no team signs him in season (opens a confirmation first).">Retire</button><button id="portBtn" title="Add, replace or remove this player's portrait image.">Portrait</button><button id="cmpBtn" title="Add this player to the compare tray above the list (pick 2 to 4 players, then press Compare)">Compare</button></div>`;
  myrWire();
  $('#pPick').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)doPortrait(f)};$('#pThumb').onclick=()=>$('#pPick').click();fillThumb();$('#relBtn').onclick=()=>doRelease();$('#retBtn').onclick=()=>doRetire();$('#portBtn').onclick=()=>doPortrait();$('#tradeBtn').onclick=()=>doTrade();$('#mvBtn').onclick=()=>doMoveTo();$('#replBtn').onclick=()=>doReplace();
  if($('#teamBtn'))$('#teamBtn').onclick=()=>{   // hand off to the Teams tab globals and let loadTeams() open the right page
    LEAGUE=p.league=='nhl'?'nhl':p.league;
    TEAM=p.league=='nhl'?p.team:String(p.number);
    try{sessionStorage.setItem('nhl27.league',LEAGUE)}catch(e){}
    const lsel=$('#league');if(lsel)lsel.value=LEAGUE;
    showTab('T');
  };
  document.querySelectorAll('.attr input').forEach(i=>i.oninput=()=>{i.parentElement.classList.toggle('chg',i.value!==i.dataset.orig);ovrPreview(false)});
  $('#ovr').oninput=()=>ovrPreview(true);showOvrWarn(p.ovr_check&&p.ovr_check.warning);
  $('#apply').onclick=apply;$('#rev').onclick=async()=>{try{const r=await api('/api/player/'+SEL,{revert:true});CUR=r.player;render();setStatus(r);refresh();say('Reverted')}catch(e){say(e.message,'err')}};
  // X-Factor pickers: clearing an ability clears its level too (an empty slot is 0/0 in the save);
  // the shared tooltip covers hover/focus of the ability selects via the .xfsel wiring in xfinfo.js
  document.querySelectorAll('.xfslot').forEach(el=>{const c=el.querySelector('.xfcode'),l=el.querySelector('.xflv');
    c.addEventListener('change',()=>{if(!+c.value)l.value='0'})});
}
// My ratings (issue 14): keep this player's whole card in data/my_ratings.json on this computer, to put back on any
// roster later (Tools > My ratings). Remember saves the card as applied, so Apply your edits first.
function myrHtml(p){
  const r=p.my_rating,REM='Save this player\'s card as it is now (overall, role, potential, X-Factors and every attribute) in your ratings list on this computer. Apply your edits first: unapplied changes on this screen are not saved.';
  if(!r)return `<span class="sub">Not in your ratings list.</span> <button id="myrRem" title="${REM}">Remember in my ratings</button>`;
  const st=r.same?'matches this card':'differs from this card: '+esc(r.diff.join(', '));
  return `<span class="sub"><b>In your ratings list</b> (saved ${esc(r.saved)}), ${st}.</span> <button id="myrRem" title="${REM}">${r.same?'Remember again':'Replace with this card'}</button><button id="myrForget" title="Remove this player from your ratings list. His card in the roster does not change.">Forget</button>`;
}
function myrWire(){
  const go=async(url,msg)=>{try{const r=await api(url,{id:SEL});CUR=r.player;render();say(msg,'ok')}catch(e){say(e.message,'err')}};
  if($('#myrRem'))$('#myrRem').onclick=()=>go('/api/myratings/remember',CUR.first+' '+CUR.last+'\'s card is saved in your ratings list. Tools > My ratings puts it back on any roster.');
  if($('#myrForget'))$('#myrForget').onclick=()=>go('/api/myratings/forget',CUR.first+' '+CUR.last+' is no longer in your ratings list.');
}
function showOvrWarn(w){const el=$('#ovrWarn');if(!el)return;el.style.display=w?'':'none';el.className='ovrwarn '+(w?w.level:'');el.textContent=w?(w.level==='loud'?'Warning: ':'Note: ')+w.message:''}
let ovrTimer=null;
// live overall: the server applies the same delta rule as the save (tool/ovr_calc.py), so there is one formula.
function ovrPreview(typed){clearTimeout(ovrTimer);ovrTimer=setTimeout(async()=>{
  const at={};document.querySelectorAll('.attr').forEach(el=>{at[el.dataset.k]=+el.querySelector('input').value});
  try{const r=await api('/api/ovrpreview/'+SEL,typed?{attrs:at,ovr:+$('#ovr').value}:{attrs:at});
    if(!typed){$('#ovr').value=r.ovr;$('#ovrNote').textContent='follows the attributes you edit'}else $('#ovrNote').textContent='typed by hand';
    showOvrWarn(r.warning)}catch(e){}},150)}
async function apply(){
  const p=CUR,ch={};
  const ovr=+$('#ovr').value;if(ovr!==p.ovr)ch.ovr=ovr;
  const role=+$('#role').value;if(role!==p.role)ch.role=role;
  const pot=$('#pot').value;if(pot!==p.pot)ch.pot=pot;
  const bias=$('#bias');if(bias&&bias.value!==''&&+bias.value!==p.shotBias)ch.shotBias=+bias.value;
  const num=+$('#num').value;if(num!==p.bio.number)ch.number=num;
  const at={};document.querySelectorAll('.attr').forEach(el=>{const v=+el.querySelector('input').value;if(v!==p.attrs[el.dataset.k])at[el.dataset.k]=v});if(Object.keys(at).length)ch.attrs=at;
  if(p.xf_supported){
    const xf=[...document.querySelectorAll('.xfslot')].map(el=>({code:+el.querySelector('.xfcode').value,level:+el.querySelector('.xflv').value})).filter(a=>a.code||a.level);
    const key=l=>JSON.stringify(l.map(a=>[a.code,a.level]).sort((x,y)=>x[0]-y[0]));
    if(key(xf)!==key(p.xf))ch.xf=xf;
  }
  if(!Object.keys(ch).length)return say('Nothing changed for this player.','warn');
  try{const r=await api('/api/player/'+SEL,ch);CUR=r.player;render();setStatus(r);refresh();say('Applied (not saved yet): '+r.changes.join('; '))}catch(e){say(e.message,'err')}
}
$('#saveBtn').onclick=async()=>{
  const t=$('#target').value;
  if(!confirmSave){confirmSave=true;$('#saveBtn').textContent='Click again to back up and save to '+$('#target').selectedOptions[0].textContent;return}
  confirmSave=false;$('#saveBtn').textContent='Save';
  await saveTo(t);
};
// one save (Save button, Fix now): the MAIN roster asks first (issue #30)
async function saveTo(t){
  const main=t===META.main_slot;
  if(main&&!confirm('That is your MAIN roster. It will be overwritten (its current content is backed up first). Continue?'))return;   // issue #30
  const body={target:t};if(main)body.confirm_main=true;
  try{const r=await api('/api/save',body);setStatus(r);refresh();if(SEL!==null)select(SEL);
    say(`Saved to ${r.saved_label}. Backup of the old slot: ${r.backup||'none (new slot)'}. CRC check: ${r.crc_bad.length?'FAILED '+r.crc_bad.join(','):'ok'}.${r.faces?' '+r.faces+' created player'+(r.faces===1?'':'s')+' given a face (they had none in game).':''}${r.spot_copies&&r.spot_copies.length?' The second copy of line spots that crashed games was taken off for '+r.spot_copies.join(' and ')+'.':''}`,r.crc_bad.length?'err':'ok')}catch(e){say(e.message,'err')}
}
// Fix now (the faceless-players and copied-line-spots notices): saves the open roster back to its own slot in one click.
// Unsaved edits would be written too, so the user is asked first when there are any.
async function fixNow(s){
  if(!s||!s.loaded)return;
  if(s.edited&&!confirm(`Fix now saves the roster, so your ${s.edited} unsaved edit${s.edited===1?'':'s'} will be saved too (a backup is made first). Continue?`))return;
  confirmSave=false;$('#saveBtn').textContent='Save';
  document.querySelectorAll('.fixNow').forEach(b=>b.disabled=true);
  try{await saveTo(s.loaded)}finally{document.querySelectorAll('.fixNow').forEach(b=>b.disabled=false)}
}
$('#discardBtn').onclick=async()=>{try{const s=await api('/api/discard',{});setStatus(s);refresh();if(SEL!==null)select(SEL);say('All unsaved edits discarded')}catch(e){say(e.message,'err')}};
$('#target').onchange=()=>{confirmSave=false;$('#saveBtn').textContent='Save'};



// ---- bulk edit logic (issue #24)
function bulkParams(){
  const op=$('#bulkOp').value,el=$('#bulkParams');
  if(op=='attr_set'||op=='attr_add'){
    const opt=k=>`<option value="${esc(k)}">${esc(k)}</option>`;
    el.innerHTML=`<label class="hl" title="The card attribute to change. Skater and goalie attributes differ; a player of the other type is reported, not changed.">Attribute <select id="bulkAttr"><optgroup label="Skater attributes">${META.skater_attrs.map(opt).join('')}</optgroup><optgroup label="Goalie attributes">${META.goalie_attrs.map(opt).join('')}</optgroup></select></label>`+
      `<label class="hl">${op=='attr_set'?'Value':'Change'} <input id="bulkVal" type="number" ${op=='attr_set'?'min="1" max="99"':''} placeholder="${op=='attr_set'?'1-99':'+5 or -5'}" title="${op=='attr_set'?'Set the attribute to this value (1-99)':'Add this to the attribute (negative allowed); values are clamped to 1-99'}"></label>`;
  }else if(op=='hand'){
    el.innerHTML=`<label class="hl">Hand <select id="bulkHand" title="Which hand the player shoots with"><option value="R">Right</option><option value="L">Left</option></select></label>`;
  }else if(op=='move_team'){
    el.innerHTML=`<label class="hl" title="NHL teams only (farm-team moves need the parent-club mapping and are not offered). The player takes the roster spot of a same-position player on that team — the other one is released or goes to the moving player's old team.">Team <select id="bulkTeam"><option value="" selected disabled>Pick a team</option>${META.teams.map(t=>`<option>${t}</option>`).join('')}</select></label>`;
  }else{
    el.innerHTML=`<span class="sub">Their custom portrait is removed (backed up) and the game's grey placeholder comes back.</span>`;
  }
  bulkParamsFor=op;
}
function bulkBar(){
  const bar=$('#bulkBar');
  if(!bar)return;
  if(!BULK.size){bar.style.display='none';bulkArm=false;return}
  const wasHidden=bar.style.display==='none';
  bar.style.display='';
  if(wasHidden||bulkParamsFor!==$('#bulkOp').value)bulkParams();
  const names=[...BULK].filter(id=>ROWNAMES[id]).slice(0,10).map(id=>ROWNAMES[id]);
  $('#bulkCnt').textContent=BULK.size+' selected'+(names.length?` — ${names.join(', ')}${BULK.size>10?' and '+(BULK.size-10)+' more':''}`:'');
  bulkArm=false;$('#bulkGo').textContent='Apply…';
}
$('#bulkOp').addEventListener('change',()=>{bulkParamsFor=null;bulkParams()});
$('#bulkGo').addEventListener('click',async()=>{
  if(!BULK.size){bulkArm=false;return}
  const op=$('#bulkOp').value;
  if(!bulkArm){
    if(op=='attr_set'||op=='attr_add'){
      const v=($('#bulkVal')?.value||'').trim();
      if(v==='')return say(op=='attr_set'?'Type a value (1-99) to set the attribute to.':'Type the change, e.g. 5 or -10.','warn');
      if(op=='attr_set'){
        if(!/^\d+$/.test(v)||+v>99)return say('The value must be a whole number 1-99.','warn');
      }else if(!/^-?\d+$/.test(v))return say('Type a whole number change, e.g. 5 or -10.','warn');
    }
    if(op=='move_team'&&!($('#bulkTeam')?.value))return say('Pick which team to move them to.','warn');
    bulkArm=true;$('#bulkGo').textContent='Click again to apply to '+BULK.size+' player(s)';return
  }
  bulkArm=false;$('#bulkGo').textContent='Apply…';
  const p={};
  if(op=='attr_set'||op=='attr_add'){p.attr=$('#bulkAttr').value;p.value=+$('#bulkVal').value}
  else if(op=='hand')p.hand=$('#bulkHand').value;
  else if(op=='move_team')p.team=$('#bulkTeam').value;
  try{
    const r=await api('/api/bulk',{ids:[...BULK],op,params:p});
    BULK.clear();bulkBar();setStatus(r);refresh();
    const tail=r.failed.length?`. ${r.failed.length} not done: ${r.failed.slice(0,3).map(esc).join('; ')}${r.failed.length>3?' …':''}`:'';
    say(r.message+tail,r.failed.length?'warn':'ok');
  }catch(e){say(e.message,'err')}
});
