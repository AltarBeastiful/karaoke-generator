// The preview page: two lines of lyrics as in the video, and an edit mode that lists every
// line and moves word starts. The page defines C (URLs and break bar times) before this.
const STEP = 0.05;  // one nudge
const GAP = 0.12;   // nudged words stay this far apart
const DRIFT = 0.08; // the vocals are put back in step when further off than this
const LEAD = 1;     // a replay starts this long before the line
const $ = id => document.getElementById(id);
const au = $('au');    // the instrumental: what the controls and the lyrics go by
const vo = $('vo');    // the vocals, loaded and heard in edit mode only, following au

let doc;              // the timing document: edited in place and sent back whole
let lines = [];       // per line, its words as below
let words = [];       // {data: the doc's word, line, saved: start last saved, span: preview, button: editor}
let flagged = new Set();
let selected = null;
let sungLine = -1;   // the line the list last followed the song to
let history = [];     // unsaved edits, each a list of [word, its editable fields before the edit]
let vocals = true, speed = 1;  // edit mode's sound; the preview is instrumental at full speed
let saving = false, rendering = false, renderFailed = false;

const ms = x => Math.round(x * 1000) / 1000;
const editable = w => ({start: w.data.start});  // every field an edit may change, for undo
const dirty = () => words.some(w => w.data.start !== w.saved);
const flagKeys = d => new Set((d.review || []).map(r => r.line + ':' + r.word));

async function getJSON(url, options) {
  const r = await fetch(url, {cache: 'no-store', ...options});
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(body.detail || 'HTTP ' + r.status), {status: r.status});
  return body;
}

function build() {
  let section, box;
  doc.lines.forEach((l, li) => {
    if (l.section !== section || !box) {
      section = l.section;
      box = $('lines').appendChild(document.createElement('section'));
    }
    const row = box.appendChild(document.createElement('div'));
    row.className = 'line';
    lines.push(l.words.map((data, wi) => {
      const w = {data, line: li, key: li + ':' + wi, i: words.length, saved: data.start,
                 span: document.createElement('span'), button: document.createElement('button')};
      w.span.textContent = data.text + ' ';
      w.button.textContent = data.text;
      w.button.onclick = () => { selected = w; show(); };
      row.appendChild(w.button);
      words.push(w);
      return w;
    }));
  });
}

function show() {
  for (const w of words) {
    const flag = flagged.has(w.key) ? ' f' : '';
    w.span.className = 'w' + flag;
    w.button.className = 'w' + flag;
    w.span.title = w.button.title = w.data.start.toFixed(2) + 's';
    w.button.setAttribute('aria-pressed', w === selected);
  }
  if (selected) $('selected').textContent = selected.data.text + ': ' + selected.data.start.toFixed(2) + ' s';
  $('replay').disabled = !selected;
  $('undo').disabled = !history.length;
  $('save').disabled = saving || rendering || !(dirty() || renderFailed);
  light();
}

// words light up once sung, in the preview and in the list
function light() {
  const t = au.currentTime;
  for (const w of words) {
    w.span.classList.toggle('s', t >= w.data.start);
    w.button.classList.toggle('s', t >= w.data.start);
  }
}

// Move a run of neighbouring words by one step, stopping GAP short of the words around it.
// Words already closer than that are not brought closer still.
function nudge(group, direction) {
  const first = group[0], last = group[group.length - 1];
  const before = words[first.i - 1], after = words[last.i + 1];
  const room = direction < 0
    ? first.data.start - (before ? before.data.start + GAP : 0)
    : (after ? after.data.start - GAP : doc.duration) - last.data.start;
  const delta = direction * ms(Math.min(STEP, Math.max(0, room)));
  if (!delta) return;
  history.push(group.map(w => [w, editable(w)]));
  for (const w of group) w.data.start = ms(w.data.start + delta);
  show();
  replay();
}

// play the selected word's line, to hear it in context
function replay() {
  if (!selected) return;
  au.currentTime = Math.max(0, lines[selected.line][0].data.start - LEAD);
  au.play().catch(() => {});
}

function undo() {
  for (const [w, fields] of history.pop() || []) Object.assign(w.data, fields);
  show();
}

// Take the server's end times and review list, keeping the starts as they are here. The server
// takes an end that differs from its own for one set by hand, so ends must never go stale.
async function sync() {
  const server = await getJSON(C.timing);
  const theirs = server.lines.flatMap(l => l.words);
  if (theirs.length === words.length) words.forEach((w, i) => { w.data.end = theirs[i].end; });
  flagged = flagKeys(server);
}

// the break bars move with the lyrics: read them again from this page
async function refreshBars() {
  const html = await (await fetch(location.href, {cache: 'no-store'})).text();
  const config = html.match(/const C=(\{.*\});/);
  if (config) C.bars = JSON.parse(config[1]).bars;
}

function say(...content) { $('status').replaceChildren(...content); }

async function save() {
  saving = true;
  say('Saving…');
  show();
  try {
    await sync();
    const sent = new Set(history), starts = words.map(w => w.data.start);
    await getJSON(C.timing, {method: 'PUT', headers: {'Content-Type': 'application/json'},
                             body: JSON.stringify(doc)});
    words.forEach((w, i) => { w.saved = starts[i]; });
    history = history.filter(edit => !sent.has(edit));
  } catch (e) {
    say('Not saved: ' + e.message + '. Your changes are kept.');
    saving = false;
    show();
    if (e.status === 409) watch();  // already rendering: offer Save again once that is over
    return;
  }
  saving = false;
  rendering = true;
  renderFailed = false;
  say('Saved. Rendering the new video…');
  show();
  // if either fails, the next save syncs again and a reload brings the bars up to date
  await Promise.all([sync(), refreshBars()]).catch(() => {});
  show();
  await watch();
}

// Follow the job until its render is over.
async function watch() {
  rendering = true;
  show();
  let job;
  for (;;) {
    try {
      job = await getJSON(C.job);
      if (job.status !== 'queued' && job.status !== 'running') break;
    } catch (e) {
      if (e.status && e.status < 500) {
        job = {status: 'failed', error: e.message};
        break;
      }
    }
    await new Promise(done => setTimeout(done, 1000));
  }
  rendering = false;
  renderFailed = job.status !== 'done';
  if (renderFailed) {
    say('Render failed: ' + job.error + '. Your changes are kept: save to try again.');
  } else {
    const link = Object.assign(document.createElement('a'), {href: C.video, textContent: 'Download video'});
    say('New video ready. ', link);
  }
  show();
}

function preview(t) {
  // a start nudged past its old end keeps its line up until the save brings a new end
  const end = l => Math.max(l[l.length - 1].data.start, l[l.length - 1].data.end);
  let i = lines.findIndex(l => end(l) + 0.3 > t);
  if (i < 0) i = lines.length;
  // lines after the next break bar (from upTo on) stay off the page until it ends; the line before it
  // stays up until it clears, then there are no lyrics at all
  const next = C.bars.find(b => t < b.end), after = next ? lines.findIndex(l => l[0].data.start >= next.end) : -1,
    upTo = after < 0 ? lines.length : after, hidden = !!next && t >= next.hide_from;
  if (next && !hidden && i >= upTo) i = upTo - 1;
  const slots = [$('a'), $('b')];
  [i, i + 1].forEach((k, n) => {
    const s = slots[(k % 2 + 2) % 2];
    s.replaceChildren(...(k < upTo && lines[k] ? lines[k].map(w => w.span) : []));
  });
  const bar = C.bars.find(b => t >= b.start && t < b.end), box = $('bar');
  slots.forEach(s => s.style.visibility = hidden ? 'hidden' : 'visible');
  box.style.opacity = bar ? Math.min(1, (t - bar.start) / C.fade, (bar.end - t) / C.fade) : 0;
  if (bar) $('fill').style.width = 100 * (t - bar.start) / (bar.end - bar.start) + '%';
}

// set the players up for the mode and the choices made in edit mode
function sound() {
  au.playbackRate = au.defaultPlaybackRate = document.body.classList.contains('edit') ? speed : 1;
  $('vocals').setAttribute('aria-pressed', vocals);
  for (const b of $('speeds').children) b.setAttribute('aria-pressed', +b.dataset.rate === speed);
  follow();
}

// keep the vocals doing what the instrumental does
function follow() {
  if (!vo.src) return;
  vo.muted = au.muted || !vocals || !document.body.classList.contains('edit');
  vo.volume = au.volume;
  vo.playbackRate = au.playbackRate;
  if (au.paused) {
    vo.pause();
  } else if (vo.paused || Math.abs(vo.currentTime - au.currentTime) > DRIFT) {
    vo.currentTime = au.currentTime;
    vo.play().catch(() => {});
  }
}

for (const event of ['play', 'pause', 'volumechange', 'ratechange', 'timeupdate']) au.addEventListener(event, follow);
au.addEventListener('seeking', () => { if (vo.src) vo.currentTime = au.currentTime; });

// When the song reaches another line, bring it into view in the list, unless it is there already.
function scrollToSung() {
  if (!document.body.classList.contains('edit')) return;
  const i = Math.max(0, lines.findLastIndex(l => l[0].data.start <= au.currentTime));
  if (i === sungLine) return;
  sungLine = i;
  const row = lines[i][0].button.parentElement, r = row.getBoundingClientRect();
  if (r.top < $('tools').getBoundingClientRect().bottom || r.bottom > au.getBoundingClientRect().top) {
    row.scrollIntoView({block: 'center'});
  }
}

function tick() {
  preview(au.currentTime);
  light();
  scrollToSung();
  requestAnimationFrame(tick);
}

$('toggle').onclick = () => {
  const editing = document.body.classList.toggle('edit');
  $('toggle').setAttribute('aria-pressed', editing);
  if (editing && !vo.src) vo.src = C.vocals;
  sungLine = -1;
  sound();
};
$('vocals').onclick = () => {
  vocals = !vocals;
  sound();
};
for (const b of $('speeds').children) b.onclick = () => { speed = +b.dataset.rate; sound(); };
au.preservesPitch = vo.preservesPitch = true;
$('replay').onclick = replay;
$('undo').onclick = undo;
$('save').onclick = save;

// capture, so the keys work and do not also seek when the audio control has focus
addEventListener('keydown', e => {
  if (!document.body.classList.contains('edit') || e.altKey) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.shiftKey) {
    undo();
  } else if (!e.ctrlKey && !e.metaKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
    if (selected) nudge(e.shiftKey ? lines[selected.line] : [selected], e.key === 'ArrowLeft' ? -1 : 1);
  } else {
    return;
  }
  e.preventDefault();
  e.stopPropagation();
}, true);

addEventListener('beforeunload', e => {
  if (dirty()) {
    e.preventDefault();
    e.returnValue = '';
  }
});

getJSON(C.timing).then(d => {
  doc = d;
  flagged = flagKeys(d);
  au.src = C.audio;
  build();
  show();
  $('toggle').disabled = false;
  requestAnimationFrame(tick);
  // a render may be under way, or the last one may have failed
  getJSON(C.job).then(job => { if (job.status !== 'done') watch(); }).catch(() => {});
});
