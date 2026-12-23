"""The small HTML pages: an upload form, the list of karaoke, and an instant browser preview that can also
edit word timing (its HTML, CSS and script are in player/; no build step)."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from . import subtitles, timing

PLAYER = Path(__file__).with_name("player")

INDEX_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Karaoke generator</title>
<style>
 body{font:16px/1.5 system-ui,sans-serif;background:#120c1c;color:#eee;max-width:640px;margin:40px auto;padding:0 16px}
 h1{font-weight:700} label{display:block;margin:14px 0 4px} input,textarea,select{width:100%;box-sizing:border-box;
 background:#1d1530;color:#eee;border:1px solid #3a2d55;border-radius:6px;padding:8px;font:inherit}
 textarea{height:220px} .row{display:flex;gap:12px}.row>div{flex:1} .check{display:flex;gap:8px;align-items:center}
 .check input{width:auto} button{margin-top:18px;background:#ffc840;color:#120c1c;border:0;border-radius:6px;
 padding:10px 18px;font-weight:700;cursor:pointer} .find{display:flex;gap:12px;margin-top:8px}.find button{margin:0;flex:none}
 #matches{max-height:11em;overflow-y:auto;margin-top:8px;border:1px solid #3a2d55;border-radius:6px}
 #matches label{display:flex;gap:8px;margin:0;padding:6px 8px;cursor:pointer}#matches input{width:auto}
 #status{margin-top:18px;white-space:pre-wrap} a{color:#ffc840}
</style></head><body>
<h1>Karaoke generator</h1>
<p>Upload a song you have the rights to, paste its lyrics, get a karaoke video.</p>
<p><a id="list" href="list">Your karaoke</a></p>
<form id="f">
 <label>Audio file</label><input type="file" name="audio" accept="audio/*" required>
 <label>Lyrics (one sung line per line)</label><textarea name="lyrics" required></textarea>
 <div class="find"><button type="button" id="find">Find lyrics</button></div>
 <div id="matches" role="radiogroup" aria-label="Lyrics found" hidden></div>
 <div id="found" role="status"></div>
 <div class="row"><div><label>Title</label><input name="title"></div><div><label>Artist</label><input name="artist"></div></div>
 <div class="row"><div><label>Guide vocal</label><select name="guide_vocal"><option value="0">off</option>
 <option value="0.12">quiet</option><option value="0.3">louder</option></select></div>
 <div><label>Resolution</label><select name="resolution"><option>1080p</option><option>720p</option></select></div></div>
 <label>Background image (optional)</label><input type="file" name="background" accept="image/*">
 <input type="hidden" name="break_bar" value="false">
 <label class="check"><input type="checkbox" name="break_bar" value="true" checked> Show a break bar during a long intro or break</label>
 <label class="check"><input type="checkbox" name="llm_review" value="true" checked> AI review: tidy the lyrics split and check flagged timings</label>
 <label class="check"><input type="checkbox" name="rights_confirmed" value="true" required> I own or have the rights to this music and lyrics</label>
 <label>API key (if the server needs one)</label><input name="key" type="password">
 <button>Make karaoke</button>
</form>
<div id="status"></div>
<script>
const f=document.getElementById('f'),st=document.getElementById('status');
// The lyric finder. It only replaces what it filled in itself: typing makes a field yours.
const el=n=>f.elements[n],list=document.getElementById('matches'),msg=document.getElementById('found');
const FOUND=['title','artist','lyrics'];let matches=[],asked=0,own='';
FOUND.forEach(n=>el(n).addEventListener('input',()=>delete el(n).dataset.auto));
const fill=(n,v)=>{const i=el(n);if(v&&(!i.value||i.dataset.auto)){i.value=v;i.dataset.auto=1}};
const use=m=>{el('lyrics').value=m.lyrics;el('lyrics').dataset.auto=1};
const time=s=>s?Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0'):'?';
async function find(){
 const n=++asked,fd=new FormData(),file=el('audio').files[0],key=el('key').value;
 for(const k of ['title','artist'])if(!el(k).dataset.auto)fd.append(k,el(k).value);
 if(file)fd.append('audio',file);
 list.hidden=true;msg.textContent='Looking for lyrics...';
 let r,j;
 try{r=await fetch('lyrics/search',{method:'POST',body:fd,headers:key?{'X-API-Key':key}:{}});j=await r.json()}
 catch(e){if(n===asked)msg.textContent='Lyric search failed: '+e.message;return}
 if(n!==asked)return;
 if(!r.ok){msg.textContent='Lyric search failed: '+(j.detail||r.status);return}
 fill('title',j.title);fill('artist',j.artist);matches=j.matches;
 if(!matches.length){msg.textContent=j.title?'No lyrics found. Check the title and artist, or paste the lyrics.':
  'Type a title, or choose an audio file.';return}
 const lyrics=el('lyrics');
 // a match that is not certainly this recording is left for the uploader to pick
 if(lyrics.dataset.auto&&!matches[0].exact){lyrics.value='';delete lyrics.dataset.auto}
 const keep=lyrics.value&&!lyrics.dataset.auto;own=keep?lyrics.value:'';
 const take=!keep&&matches[0].exact;
 list.replaceChildren(...(keep?[row(-1,'Your lyrics (kept)',true)]:[]),...matches.map((m,i)=>
  row(i,m.artist+' - '+m.title+' ('+time(m.duration)+(m.album?', '+m.album:'')+')',take&&!i)));
 if(take)use(matches[0]);
 list.hidden=take&&matches.length===1;
 msg.textContent=keep||take?'Read the lyrics through and fix anything that differs from your recording.':
  'Not certain these are your song. Pick one from the list, or paste the lyrics.'}
// no form owns the radio buttons, so they are not sent with the job
function row(i,text,checked){
 const l=document.createElement('label'),r=document.createElement('input');
 r.type='radio';r.name='match';r.value=i;r.checked=checked;r.setAttribute('form','none');
 l.append(r,text);return l}
list.onchange=e=>{const m=matches[e.target.value];if(m)use(m);else{el('lyrics').value=own;delete el('lyrics').dataset.auto}};
document.getElementById('find').onclick=find;
// The access key comes from ?key= or its field, and goes on to the list.
const link=()=>{const k=el('key').value;document.getElementById('list').href='list'+(k?'?key='+encodeURIComponent(k):'')};
el('key').value=new URLSearchParams(location.search).get('key')||'';el('key').oninput=link;link();
el('audio').onchange=()=>{
 FOUND.forEach(k=>{if(el(k).dataset.auto){el(k).value='';delete el(k).dataset.auto}});
 if(el('audio').files[0])find()};
f.onsubmit=async e=>{e.preventDefault();const fd=new FormData(f),key=fd.get('key');fd.delete('key');
 if(!fd.get('background')||!fd.get('background').name)fd.delete('background');
 const h=key?{'X-API-Key':key}:{};st.textContent='Uploading...';
 let r=await fetch('jobs',{method:'POST',body:fd,headers:h});let j=await r.json();
 if(!r.ok){st.textContent='Error: '+(j.detail||r.status);return}
 const q=key?'?key='+encodeURIComponent(key):'';
 while(['queued','running'].includes(j.status)){st.textContent='Working: '+(j.stage||j.status)+'...';
  await new Promise(s=>setTimeout(s,2000));j=await (await fetch('jobs/'+j.id,{headers:h})).json()}
 if(j.status!=='done'){st.textContent='Failed: '+j.error;return}
 const n=(j.review||[]).length;
 st.innerHTML='Done. <a href="'+j.files['karaoke.mp4']+q+'">Download video</a> · <a href="'+j.player+q+
  '" target="_blank">Preview in browser</a>'+(n?'<br>'+n+' word(s) flagged for a check: see the preview.':'')}
</script></body></html>"""


LIST_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Your karaoke</title>
<style>
 body{font:16px/1.5 system-ui,sans-serif;background:#120c1c;color:#eee;max-width:640px;margin:40px auto;padding:0 16px;
 overflow-wrap:anywhere}
 h1{font-weight:700} h2{font-size:1.1em;margin:0} a{color:#ffc840} input{width:100%;box-sizing:border-box;
 background:#1d1530;color:#eee;border:1px solid #3a2d55;border-radius:6px;padding:8px;font:inherit}
 .acts{display:flex;flex-wrap:wrap;gap:16px;align-items:center;margin-top:8px} button{margin-left:auto;background:none;
 color:#eee;border:1px solid #3a2d55;border-radius:6px;padding:6px 14px;font:inherit;cursor:pointer}
 ul{list-style:none;padding:0} li{border-top:1px solid #3a2d55;padding:14px 0} p{margin:4px 0}
 summary{cursor:pointer;margin-top:8px} .more{font-size:.9em} h3{font-size:1em;margin:0}
 .block{border-top:1px solid #3a2d55;margin-top:10px;padding-top:10px} .label{text-transform:uppercase;margin-right:4px}
 h3 .value{font-weight:400;text-transform:none}
 .steps{display:grid;grid-template-columns:max-content max-content minmax(0,1fr) max-content;column-gap:12px}
 .steps>div{display:grid;grid-column:1/-1;grid-template-columns:subgrid} .time{text-align:right;
 font-variant-numeric:tabular-nums} .ai{color:#ffc840} .fix{display:flex;flex-wrap:wrap;column-gap:12px;
 padding-left:1em}
</style></head><body>
<h1>Your karaoke</h1>
<p><a id="new" href="./">Make a karaoke</a></p>
<form id="f"><label for="key">API key (if the server needs one)</label><input id="key" type="password"></form>
<div id="msg" role="status"></div>
<ul id="list"></ul>
<script>
const list=document.getElementById('list'),msg=document.getElementById('msg');
const key=document.getElementById('key'),home=document.getElementById('new');
key.value=new URLSearchParams(location.search).get('key')||'';
const query=()=>key.value?'?key='+encodeURIComponent(key.value):'';
const headers=()=>key.value?{'X-API-Key':key.value}:{};
const add=(to,tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;to.append(e);return e};
const busy=j=>['queued','running'].includes(j.status);
// A karaoke's details: fetched when opened, and again once it has changed since.
const opened=new Set(),known=new Map();
const count=(n,one)=>n+' '+one+(n===1?'':'s');
const took=s=>s<1?'<1 s':(s=Math.round(s))<60?s+' s':Math.floor(s/60)+' min '+s%60+' s';
// minutes:seconds, to `places` decimals of a second
const clock=(s,places)=>{const u=10**places,n=Math.floor(Math.round(s*u*1000)/1000),m=Math.floor(n/(60*u));
 return m+':'+((n-m*60*u)/u).toFixed(places).padStart(places?places+3:2,'0')};
const num=n=>n.toLocaleString('en-US');
const STEPS={separate:'Separate vocals',review_lyrics:'Review lyrics',align:'Align words',
 review_timing:'Review timing',render:'Render'};
const video=o=>[o.resolution||'resolution not recorded','guide vocal '+(o.guide_vocal??'not recorded'),
 o.break_bar==null?'break bar not recorded':o.break_bar?'break bar':'no break bar'].join(' · ')
 .replace('guide vocal 0 ','guide vocal off ');
function block(to,title,value){const b=add(to,'div');b.className='block';if(!title)return b;
 const h=add(b,'h3');add(h,'span',title).className='label';
 if(value){h.append(' ');add(h,'span',value).className='value'}return b}
function madeBlock(box,o,m){
 if(!m){add(block(box,'Made in','not recorded'),'p',video(o));return}
 if(!m.steps.length){const b=block(box,'Steps finished');add(b,'p','No step has finished yet');add(b,'p',video(o));return}
 const total=took(m.steps.reduce((s,x)=>s+x.seconds,0));
 const made=m.steps.some(s=>s.name==='render');
 const b=block(box,made?'Made in':'Steps finished',total),rows=add(b,'div');rows.className='steps';
 for(const s of m.steps){const row=add(rows,'div');
  add(row,'span',STEPS[s.name]||s.name);add(row,'span',took(s.seconds)).className='time';
  add(row,'span',s.name==='render'?video(o):[s.model,s.cached&&'stems from cache',
   s.cost!=null&&'$'+s.cost.toFixed(3)].filter(Boolean).join(' · ')||' ');
  if(s.ai)add(row,'span','AI').className='ai'}
 if(!made)add(b,'p',video(o))}
function reviewBlock(box,j,d){
 const changes=d.review?d.review.changes:[],skipped=d.review&&d.review.skipped;
 if(!j.options.llm_review&&!changes.length&&!skipped){add(block(box,'AI review'),'p','Made without the AI review');return}
 const steps=(d.making?d.making.steps:[]).filter(s=>s.name.startsWith('review_'));
 const sum=k=>steps.some(s=>s[k]!=null)?steps.reduce((t,s)=>t+(s[k]||0),0):null;
 const cost=sum('cost'),tokens=sum('tokens_in'),partly=steps.some(s=>s.cost==null)?', not every step reported':'';
 const b=block(box,'AI review',d.making?[cost!=null&&'$'+cost.toFixed(3)+' (API price'+partly+')',
  tokens!=null&&num(tokens)+' tokens in, '+num(sum('tokens_out'))+' out'].filter(Boolean).join(' · '):'cost not recorded');
 if(!d.review){add(b,'p',busy(j)?'No result saved yet':'No result was saved');return}
 if(skipped)add(b,'p','Skipped: '+skipped);
 for(const c of changes)if(c.field==='lyrics')add(b,'p',c.rejected?'Lyrics split rejected: '+c.rejected:
  'Lyrics re-split: '+c.old_lines+' → '+c.new_lines+' lines');
  else if(c.field==='timing')add(b,'p','Timing review rejected: '+c.rejected);
 const fixes=changes.filter(c=>c.field==='start'),no=fixes.filter(c=>c.rejected).length;
 if(fixes.length)add(b,'p',(fixes.length-no)+' timing fix'+(fixes.length-no===1?'':'es')+(no?', '+no+' rejected':''));
 for(const c of fixes){const row=add(b,'div');row.className='fix';
  if(c.text!=null)add(row,'span','“'+c.text+'”');
  if(c.rejected)add(row,'span','rejected: '+c.rejected);
  else{add(row,'span',clock(c.old,2)+' → '+clock(c.new,2)).className='time';add(row,'span',c.why)}}
 if(!changes.length&&!skipped)add(b,'p','No changes')}
function checkBlock(box,d){
 if(!d.flagged)return;
 const b=block(box,'To check'),why=Object.entries(d.flagged.reasons).map(([r,n])=>n+' '+r.replaceAll('_',' '));
 add(b,'p',d.flagged.words?d.flagged.words+' flagged: '+why.join(', '):'Nothing flagged');
 const w=d.lowest;
 if(w)add(b,'p','Lowest aligner confidence: “'+w.text+'” at '+clock(w.start,0)+' ('+w.confidence.toFixed(2)+')');
 add(b,'p','Retimed by you: '+(d.retimed==null?'not recorded':count(d.retimed,'word')))}
function draw(box,j,d){
 box.replaceChildren();const s=d.song;
 if(s)add(box,'p',[clock(s.seconds,0)+' song',count(s.words,'word'),count(s.lines,'line'),
  count(s.sections,'section')].join(' · '));
 madeBlock(box,d.options,d.making);reviewBlock(box,j,d);checkBlock(box,d);
 add(block(box),'p','Version '+(d.making?d.making.version:'not recorded'))}
async function fill(box,j){
 const stamp=JSON.stringify([query(),j.updated]),had=known.get(j.id);
 if(had){draw(box,j,had.d);if(had.stamp===stamp)return}
 try{const r=await fetch('jobs/'+j.id+'/details',{headers:headers()}),d=await r.json();
  if(!r.ok)throw new Error(d.detail||r.status);
  known.set(j.id,{stamp,d});draw(box,j,d)}
 catch(e){box.replaceChildren();add(box,'p','Could not load the details: '+e.message)}}
function details(li,j){
 const all=add(li,'details');add(all,'summary','Details');
 const box=add(all,'div');box.className='more';
 all.open=opened.has(j.id);
 if(all.open&&known.has(j.id))draw(box,j,known.get(j.id).d); // at once, so the page does not jump
 all.ontoggle=()=>{if(all.open){opened.add(j.id);fill(box,j)}else opened.delete(j.id)}}
function entry(j){
 const li=add(list,'li'),o=j.options,n=(j.review||[]).length,name=o.title||j.filename||'untitled';
 li.dataset.id=j.id;add(li,'h2',name);
 add(li,'p',[o.artist,new Date(j.created*1000).toLocaleDateString()].filter(Boolean).join(' · '));
 const status=j.status==='running'&&j.stage?'running: '+j.stage:j.status==='failed'?'failed: '+j.error:j.status;
 add(li,'p',status+(n?' · '+n+' flagged word'+(n>1?'s':''):''));
 if(j.review_skipped)add(li,'p','AI review skipped: '+j.review_skipped);
 const acts=add(li,'div');acts.className='acts';
 if(j.files['karaoke.mp4'])add(acts,'a','Download video').href=j.files['karaoke.mp4']+query();
 if(j.player){const a=add(acts,'a','Preview');a.href=j.player+query();a.target='_blank'}
 const del=add(acts,'button','Delete');
 del.disabled=busy(j);
 del.onclick=async()=>{if(!confirm('Delete "'+name+'"? Its video and timing are removed for good.'))return;
  const r=await fetch('jobs/'+j.id,{method:'DELETE',headers:headers()});
  await load();
  if(!r.ok&&r.status!==404)msg.textContent='Could not delete: '+(await r.json()).detail};
 details(li,j);
}
// Only the latest load counts, and only it plans the next one.
let asked=0,timer,shown='';
async function load(){
 const n=++asked;clearTimeout(timer);home.href='./'+query();
 let r,jobs;
 try{r=await fetch('jobs',{headers:headers()});jobs=await r.json()}
 catch(e){if(n===asked){msg.textContent='Could not reach the server, trying again...';timer=setTimeout(load,5000)}return}
 if(n!==asked)return;
 if(!r.ok){list.replaceChildren();shown='';msg.textContent='Error: '+(jobs.detail||r.status);
  timer=setTimeout(load,30000);return}
 // rebuilt only on a change, so a link is not swapped out from under a finger
 const now=JSON.stringify([query(),jobs]);
 if(now!==shown){shown=now;
  const at=document.activeElement.tagName==='SUMMARY'&&document.activeElement.closest('li').dataset.id;
  list.replaceChildren();jobs.forEach(entry);
  if(at)list.querySelector('li[data-id="'+at+'"] summary')?.focus({preventScroll:true})}
 msg.textContent=jobs.length?'':'No karaoke yet.';
 // slowly when nothing is going on: a rebuild or an upload may be started elsewhere
 timer=setTimeout(load,jobs.some(busy)?2000:30000)}
document.getElementById('f').onsubmit=e=>{e.preventDefault();load()};
key.onchange=load;
onfocus=load;document.onvisibilitychange=()=>{if(!document.hidden)load()};
load();
</script></body></html>"""


def _screen_css() -> str:
    """The video's line positions and bar size, as fractions of the page's 16:9 picture."""
    W, H = subtitles.W, subtitles.H
    lines = "".join(f" .l:nth-child({n}){{top:{100 * y / H:.3f}%}}" for n, y in enumerate(subtitles.SLOT_Y, 1))
    width, height = 100 * subtitles.BAR_W / W, 100 * subtitles.BAR_H / H
    return f"{lines} #bar{{width:{width:.3f}%;height:{height:.3f}%}}"


def player_html(job_id: str, key: str = "", screen: dict | None = None, highlight: str = "#FFC840") -> str:
    hi = "#" + highlight.strip().lstrip("#")  # ASS colours may omit the "#", CSS may not
    q = ("?key=" + quote(key, safe="")) if key else ""
    cfg = json.dumps({"timing": f"../{job_id}/timing{q}", "audio": f"../{job_id}/files/instrumental.wav{q}",
                      "mix": f"../{job_id}/files/mix.wav{q}", "job": f"../{job_id}{q}", "video": f"../{job_id}/files/karaoke.mp4{q}",
                      "font": "Inter", "lines": [], "bars": [], **(screen or {}),
                      "width": subtitles.W, "height": subtitles.H,
                      "runUp": {"time": subtitles.RUNUP_TIME, "travel": subtitles.RUNUP_TRAVEL,
                                "tail": subtitles.RUNUP_TAIL, "shrink": subtitles.RUNUP_SHRINK,
                                "fadeIn": subtitles.RUNUP_FADE_IN, "edge": subtitles.RUNUP_EDGE},
                      "barFade": subtitles.BAR_FADE / 1000, "fade": subtitles.FADE, "gap": timing.MIN_GAP})
    # "</" would end the script element the settings are in
    cfg = cfg.replace("</", "<\\/")
    html, css, js = (PLAYER.joinpath(f"player.{ext}").read_text(encoding="utf-8") for ext in ("html", "css", "js"))
    for mark, value in (("__HI__", hi), ("__SCREEN_CSS__", _screen_css()), ("__CSS__", css), ("__JS__", js),
                        ("__CONFIG__", cfg)):
        html = html.replace(mark, value)
    return html
