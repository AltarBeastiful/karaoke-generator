"""The two small HTML pages: an upload form and an instant browser preview."""
from __future__ import annotations

import json

INDEX_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Karaoke generator</title>
<style>
 body{font:16px/1.5 system-ui,sans-serif;background:#120c1c;color:#eee;max-width:640px;margin:40px auto;padding:0 16px}
 h1{font-weight:700} label{display:block;margin:14px 0 4px} input,textarea,select{width:100%;box-sizing:border-box;
 background:#1d1530;color:#eee;border:1px solid #3a2d55;border-radius:6px;padding:8px;font:inherit}
 textarea{height:220px} .row{display:flex;gap:12px}.row>div{flex:1} .check{display:flex;gap:8px;align-items:center}
 .check input{width:auto} button{margin-top:18px;background:#ffc840;color:#120c1c;border:0;border-radius:6px;
 padding:10px 18px;font-weight:700;cursor:pointer} #status{margin-top:18px;white-space:pre-wrap} a{color:#ffc840}
</style></head><body>
<h1>Karaoke generator</h1>
<p>Upload a song you have the rights to, paste its lyrics, get a karaoke video.</p>
<form id="f">
 <label>Audio file</label><input type="file" name="audio" accept="audio/*" required>
 <label>Lyrics (one sung line per line)</label><textarea name="lyrics" required></textarea>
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


def player_html(job_id: str, key: str = "", bars: list | None = None) -> str:
    q = ("?key=" + key) if key else ""
    cfg = json.dumps({"timing": f"../{job_id}/timing{q}", "audio": f"../{job_id}/files/instrumental.wav{q}",
                      "bars": bars or []})
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Karaoke preview</title>
<style>
 body{margin:0;height:100vh;background:radial-gradient(ellipse at center,#2a1030,#0c0a1e);color:#fff;
 font:700 5vw/1.3 system-ui,sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center}
 .l{min-height:1.4em;text-align:center;text-shadow:0 3px 8px #000} .w{transition:color .08s}
 .s{color:#ffc840} .f{outline:2px dashed #ff6a5a;outline-offset:2px} audio{position:fixed;bottom:16px;width:80%}
 #info{position:fixed;top:12px;font:14px system-ui;opacity:.7}
 #bar{position:fixed;left:29.2%;width:41.6%;top:calc(50% - .36vw);height:.73vw;border-radius:1vw;overflow:hidden;
 background:#ffffff40;opacity:0} #fill{height:100%;width:0;background:#ffc840}
</style></head><body>
<div id="info">Instrumental + live lyrics from timing.json. Dashed words were flagged for a check.</div>
<div class="l" id="a"></div><div class="l" id="b"></div><div id="bar"><div id="fill"></div></div>
<audio id="au" controls></audio>
<script>
const C=""" + cfg + """;let lines=[];
fetch(C.timing).then(r=>r.json()).then(d=>{lines=d.lines;document.getElementById('au').src=C.audio;
 const flagged=new Set((d.review||[]).map(r=>r.line+':'+r.word));
 lines.forEach((l,i)=>{l.el=l.words.map((w,j)=>{const s=document.createElement('span');s.className='w'+
  (flagged.has(i+':'+j)?' f':'');s.textContent=w.text+' ';s.title=w.start.toFixed(2)+'s';return s})});
 requestAnimationFrame(tick)});
function tick(){const t=document.getElementById('au').currentTime;
 let i=lines.findIndex(l=>l.words[l.words.length-1].end+0.3>t);if(i<0)i=lines.length;
 const slots=[document.getElementById('a'),document.getElementById('b')];
 [i,i+1].forEach((k,n)=>{const s=slots[(k%2+2)%2];s.replaceChildren(...(lines[k]?lines[k].el:[]));});
 lines.forEach(l=>l.words.forEach((w,j)=>l.el[j].classList.toggle('s',t>=w.start)));
 const bar=C.bars.find(([t0,t1])=>t>=t0&&t<t1),box=document.getElementById('bar');
 slots.forEach(s=>s.style.visibility=bar?'hidden':'visible');
 box.style.opacity=bar?Math.min(1,(t-bar[0])/0.5,(bar[1]-t)/0.5):0;
 if(bar)document.getElementById('fill').style.width=100*(t-bar[0])/(bar[1]-bar[0])+'%';
 requestAnimationFrame(tick)}
</script></body></html>"""
