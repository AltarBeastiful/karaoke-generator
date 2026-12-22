"""The two small HTML pages: an upload form, and an instant browser preview that can also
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
 #status{margin-top:18px;white-space:pre-wrap} a{color:#ffc840}
</style></head><body>
<h1>Karaoke generator</h1>
<p>Upload a song you have the rights to, paste its lyrics, get a karaoke video.</p>
<form id="f">
 <label>Audio file</label><input type="file" name="audio" accept="audio/*" required>
 <label>Lyrics (one sung line per line)</label><textarea name="lyrics" required></textarea>
 <div class="find"><button type="button" id="find">Find lyrics</button><select id="matches" hidden></select></div>
 <div id="found" role="status"></div>
 <div class="row"><div><label>Title</label><input name="title"></div><div><label>Artist</label><input name="artist"></div></div>
 <div class="row"><div><label>Guide vocal</label><select name="guide_vocal"><option value="0">off</option>
 <option value="0.12">quiet</option><option value="0.3">louder</option></select></div>
 <div><label>Resolution</label><select name="resolution"><option>1080p</option><option>720p</option></select></div></div>
 <label>Background image (optional)</label><input type="file" name="background" accept="image/*">
 <input type="hidden" name="break_bar" value="false">
 <label class="check"><input type="checkbox" name="break_bar" value="true" checked> Show a break bar during a long intro or break</label>
 <label class="check"><input type="checkbox" name="llm_review" value="true"> Let the configured LLM tidy the lyrics split and check flagged timings</label>
 <label class="check"><input type="checkbox" name="rights_confirmed" value="true" required> I own or have the rights to this music and lyrics</label>
 <label>API key (if the server needs one)</label><input name="key" type="password">
 <button>Make karaoke</button>
</form>
<div id="status"></div>
<script>
const f=document.getElementById('f'),st=document.getElementById('status');
// The lyric finder. It only replaces what it filled in itself: typing makes a field yours.
const el=n=>f.elements[n],sel=document.getElementById('matches'),msg=document.getElementById('found');
const FOUND=['title','artist','lyrics'];let matches=[],asked=0,own='';
FOUND.forEach(n=>el(n).addEventListener('input',()=>delete el(n).dataset.auto));
const fill=(n,v)=>{const i=el(n);if(v&&(!i.value||i.dataset.auto)){i.value=v;i.dataset.auto=1}};
const use=m=>{el('lyrics').value=m.lyrics;el('lyrics').dataset.auto=1};
const time=s=>s?Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0'):'?';
async function find(){
 const n=++asked,fd=new FormData(),file=el('audio').files[0],key=el('key').value;
 for(const k of ['title','artist'])if(!el(k).dataset.auto)fd.append(k,el(k).value);
 if(file)fd.append('audio',file);
 sel.hidden=true;msg.textContent='Looking for lyrics...';
 let r,j;
 try{r=await fetch('lyrics/search',{method:'POST',body:fd,headers:key?{'X-API-Key':key}:{}});j=await r.json()}
 catch(e){if(n===asked)msg.textContent='Lyric search failed: '+e.message;return}
 if(n!==asked)return;
 if(!r.ok){msg.textContent='Lyric search failed: '+(j.detail||r.status);return}
 fill('title',j.title);fill('artist',j.artist);matches=j.matches;
 if(!matches.length){msg.textContent=j.title?'No lyrics found. Check the title and artist, or paste the lyrics.':
  'Type a title, or choose an audio file.';return}
 const keep=el('lyrics').value&&!el('lyrics').dataset.auto;own=keep?el('lyrics').value:'';
 sel.replaceChildren(...matches.map((m,i)=>new Option(m.artist+' - '+m.title+' ('+time(m.duration)+
  (m.album?', '+m.album:'')+')',i)));
 if(keep){sel.prepend(new Option('Your lyrics (kept)',-1));sel.value=-1}else use(matches[0]);
 sel.hidden=false;msg.textContent='Read the lyrics through and fix anything that differs from your recording.'}
sel.onchange=()=>{if(matches[sel.value])use(matches[sel.value]);else{el('lyrics').value=own;delete el('lyrics').dataset.auto}};
document.getElementById('find').onclick=find;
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


def _bar_css() -> str:
    """The video's bar geometry, as fractions of the page width."""
    W = subtitles.W
    left, width = 100 * (W - subtitles.BAR_W) / 2 / W, 100 * subtitles.BAR_W / W
    height = 100 * subtitles.BAR_H / W  # in vw, so the bar keeps its shape
    return (f" #bar{{left:{left:.3f}%;width:{width:.3f}%;top:calc(50% - {height / 2:.3f}vw);"
            f"height:{height:.3f}vw;border-radius:{height / 2:.3f}vw}}")


def player_html(job_id: str, key: str = "", bars: list | None = None, highlight: str = "#FFC840") -> str:
    hi = "#" + highlight.strip().lstrip("#")  # ASS colours may omit the "#", CSS may not
    q = ("?key=" + quote(key, safe="")) if key else ""
    cfg = json.dumps({"timing": f"../{job_id}/timing{q}", "audio": f"../{job_id}/files/instrumental.wav{q}",
                      "vocals": f"../{job_id}/files/vocals.wav{q}", "job": f"../{job_id}{q}", "video": f"../{job_id}/files/karaoke.mp4{q}",
                      "bars": [b._asdict() for b in bars or []],
                      "fade": subtitles.BAR_FADE / 1000, "gap": timing.MIN_GAP})
    html, css, js = (PLAYER.joinpath(f"player.{ext}").read_text(encoding="utf-8") for ext in ("html", "css", "js"))
    for mark, value in (("__HI__", hi), ("__BAR_CSS__", _bar_css()), ("__CSS__", css), ("__JS__", js),
                        ("__CONFIG__", cfg)):
        html = html.replace(mark, value)
    return html
