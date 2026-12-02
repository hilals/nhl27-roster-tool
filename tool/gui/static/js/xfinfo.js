// ---- X-Factor descriptions (issue #15): one shared tooltip for every X-Factor
// chip and picker on the page. NHL 27 chips carry the player's level for that
// ability (data-xf-level; tool/xfactors27.py). Names and descriptions come from META.xf_info
// (tool/xfdata.py reading data/xfactors.json, issue #14); a code missing from
// the table falls back to "Unknown ability (code N)" exactly like the Python
// side, so the GUI never errors on a code it cannot name.
// Chips are rendered by XF.chips() and carry data-xf-code / data-xf-kind;
// picker selects carry class .xfsel. The tooltip follows mouse hover and
// keyboard focus, can be pinned by tapping a chip (a second tap, Escape, or
// scrolling closes it), and is always clamped inside the viewport.
const XF={
  info(code){
    const t=META.xf_info&&META.xf_info[String(code)];
    if(t)return t;
    return{name:'Unknown ability (code '+code+')',applies_to:'unknown',
      description:"This code is not in the tool's X-Factor table (data/xfactors.json). It may be an ability the game can hold that is not catalogued yet - run scripts/dump_xfactors.py on a save that holds it and add the code to the table."};
  },
  name(code){return this.info(code).name},
  // NHL 27: every ability a player holds has its own level (1 Specialist, 2 All-Star, 3 Elite)
  levelName(lv){return (META.xf_levels&&META.xf_levels[String(lv)])||('level '+lv)},
  a11y(code,lv){const e=this.info(code);
    return e.name+(lv?' ('+this.levelName(lv)+')':'')+(e.applies_to&&e.applies_to!=='unknown'?', '+e.applies_to+' ability':'')+(e.description?' — '+e.description:'')},
  chipHtml(code,kind,lv){
    return'<span class="xfchip lvl'+(lv||0)+'" data-xf-code="'+code+'" data-xf-kind="'+kind+'" data-xf-level="'+(lv||0)+'" tabindex="0" aria-label="'+esc(this.a11y(code,lv))+'">'+esc(this.name(code))+'</span>';
  },
  // p.xf = [{code, level}] on detail / summary dicts and on search rows alike
  chips(p){
    const xs=(p&&p.xf)||[];if(!xs.length)return'';
    const k=p.kind==='G'?'G':'S';
    return'<span class="xflist">'+xs.map(a=>this.chipHtml(a.code,k,a.level)).join('')+'</span>';
  }
};
let xfTipEl=null,xfTipSrc=null,xfTipPinned=false;
function xfTip(){
  if(!xfTipEl){
    xfTipEl=document.createElement('div');
    xfTipEl.id='xfTip';xfTipEl.setAttribute('role','tooltip');
    document.body.appendChild(xfTipEl);
  }
  return xfTipEl;
}
function xfTipTarget(el){
  if(!el||!el.classList)return null;
  if(el.classList.contains('xfsel'))return{code:+el.value,kind:el.dataset.xfkind,level:0};
  if(el.classList.contains('xfchip'))return{code:+el.dataset.xfCode,kind:el.dataset.xfKind,level:+el.dataset.xfLevel||0};
  return null;
}
function xfTipShow(el){
  const t=xfTipTarget(el);if(!t||!t.code)return;
  const info=XF.info(t.code);
  const tip=xfTip();
  const meta=[t.level?XF.levelName(t.level):'',info.applies_to&&info.applies_to!=='unknown'?info.applies_to+' ability':''].filter(Boolean).join(' · ');
  tip.innerHTML='<b>'+esc(info.name)+'</b>'+(meta?'<div class="xftipmeta">'+esc(meta)+'</div>':'')+
    (info.description?'<div class="xftipdesc">'+esc(info.description)+'</div>':'');
  tip.style.display='block';
  const r=el.getBoundingClientRect(),pad=8,w=tip.offsetWidth,h=tip.offsetHeight;
  let x=Math.max(pad,Math.min(r.left+r.width/2-w/2,window.innerWidth-w-pad));
  let y=r.bottom+6;
  if(y+h>window.innerHeight-pad)y=Math.max(pad,r.top-h-6);   // no room below: flip above
  y=Math.max(pad,Math.min(y,window.innerHeight-h-pad));
  tip.style.left=x+'px';tip.style.top=y+'px';
  if(xfTipSrc!==el)xfTipPinned=false;  // hover moved to a different chip
  xfTipSrc=el;
}
function xfTipHide(){if(xfTipEl)xfTipEl.style.display='none';xfTipSrc=null;xfTipPinned=false}
// One delegated set of listeners survives the innerHTML re-renders of the
// list, the editor and the compare table (the same pattern compare.js uses).
document.addEventListener('mouseover',e=>{
  const el=e.target.closest?e.target.closest('.xfchip,select.xfsel'):null;
  if(el&&(!xfTipPinned||xfTipSrc===el))xfTipShow(el);
});
document.addEventListener('mouseout',e=>{
  if(xfTipPinned)return;
  const el=e.target.closest?e.target.closest('.xfchip,select.xfsel'):null;
  if(el&&(!e.relatedTarget||!el.contains(e.relatedTarget)))xfTipHide();
});
document.addEventListener('focusin',e=>{
  const el=e.target.closest?e.target.closest('.xfchip,select.xfsel'):null;
  if(el)xfTipShow(el);
});
document.addEventListener('focusout',e=>{
  if(xfTipPinned)return;
  const el=e.target.closest?e.target.closest('.xfchip,select.xfsel'):null;
  if(el)xfTipHide();
});
document.addEventListener('click',e=>{
  const c=e.target.closest?e.target.closest('.xfchip'):null;
  if(!c)return;
  e.stopPropagation();   // a tap on a chip must not also select the row behind it
  if(xfTipPinned&&xfTipSrc===c)xfTipHide();
  else{xfTipShow(c);xfTipPinned=true}
},{capture:true});
document.addEventListener('keydown',e=>{if(e.key==='Escape')xfTipHide()});
// a pinned tooltip would drift away from its chip; a live one is stale too
window.addEventListener('scroll',()=>{if(!xfTipPinned)xfTipHide()},{capture:true});
window.addEventListener('resize',()=>{if(!xfTipPinned)xfTipHide()});
// a tab switch (showTab) hides it explicitly; this catches the in-place
// re-renders: when the chip or picker the tooltip points at is removed
// (another player/team page, closing a compare, a roster load), close it.
new MutationObserver(()=>{if(xfTipSrc&&!xfTipSrc.isConnected)xfTipHide()})
  .observe(document.body,{subtree:true,childList:true});
