// The preview page: two lines of lyrics, and an edit mode that lists every
// line and moves word starts.
// the page carries its settings as JSON: URLs, break bar times and fade, the gap between words
const config = page => JSON.parse(page.getElementById('config').textContent);
const C = config(document);
const STEP = 0.05;  // one nudge
const GAP = C.gap;  // nudged words stay this far apart
const DRIFT = 0.08; // the vocals are put back in step when further off than this
const LEAD = 1;     // a replay starts this long before the line
const CORRECTION = 'karaoke.correction';  // where the browser keeps the value set on the page
const $ = id => document.getElementById(id);
const au = $('au');    // the instrumental: what the controls and the lyrics go by
const vo = $('vo');    // the vocals, loaded and heard in edit mode only, following au

let doc;              // the timing document: edited in place and sent back whole
let lines = [];       // per line, its words as below
let words = [];       // {data: the doc's word, line, saved: snapshot() last saved, span: preview, button: editor}
let flagged = new Set();  // keys of the words on the server's review list
let selected = null;
let sungLine = -1;   // the line the list last followed the song to
let history = [];     // unsaved edits, each a list of [word, its editable fields before the edit]
let vocals = true, speed = 1;  // edit mode's sound; the preview is instrumental at full speed
let blocked = false;  // the browser would not start the vocals: only a click or a key can
let correction = 0.1;  // reaction time: a tap counts as this much earlier, in the listener's seconds
let saving = false, rendering = false, renderFailed = false;
let stale = false;    // the last save could not bring the page's ends and bars up to date

const ms = x => Math.round(x * 1000) / 1000;
// every field an edit may change, for undo
const editable = w => ({start: w.data.start, flags: w.data.flags, checked: w.data.checked});
const snapshot = w => JSON.stringify(editable(w));
const dirty = () => words.some(w => snapshot(w) !== w.saved);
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
      const w = {data, line: li, key: li + ':' + wi, i: words.length,
                 span: document.createElement('span'), button: document.createElement('button')};
      w.saved = snapshot(w);
      w.span.textContent = data.text + ' ';
      w.button.textContent = data.text;
      w.button.onclick = () => { selected = w; show(); };
      row.appendChild(w.button);
      words.push(w);
      return w;
    }));
  });
}

// on the server's review list, or flagged here by an edit not yet saved
const isFlagged = w => !w.data.checked && (flagged.has(w.key) || !!w.data.flags?.length);

function show() {
  for (const w of words) {
    const flag = isFlagged(w) ? ' f' : '';
    w.span.className = 'w' + flag;
    w.button.className = 'w' + flag;
    w.span.title = w.button.title = w.data.start.toFixed(2) + 's';
    w.button.setAttribute('aria-pressed', w === selected);
  }
  if (selected) $('selected').textContent = selected.data.text + ': ' + selected.data.start.toFixed(2) + ' s';
  for (const id of ['tap', 'earlier', 'later', 'replay']) $(id).disabled = !selected;
  const left = words.filter(isFlagged).length;
  $('flags').textContent = left ? left + ' flagged word' + (left > 1 ? 's' : '') + ' left' : 'No flagged words left';
  $('mark').disabled = !(selected && isFlagged(selected));
  $('next').disabled = !left;
  $('undo').disabled = !history.length;
  $('save').disabled = saving || rendering || !(dirty() || renderFailed);
  highlightSung();
}

// words light up once sung, in the preview and in the list
function highlightSung() {
  const t = au.currentTime;
  for (const w of words) {
    w.span.classList.toggle('s', t >= w.data.start);
    w.button.classList.toggle('s', t >= w.data.start);
  }
}

// a word a person has retimed or marked as right needs no other look
function markChecked(w) {
  Object.assign(w.data, {checked: true, flags: []});
}

function mark() {
  history.push([[selected, editable(selected)]]);
  markChecked(selected);
  show();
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
  for (const w of group) {
    w.data.start = ms(w.data.start + delta);
    markChecked(w);
  }
  show();
  replay();
}

// Move the words on one side of `w` just far enough to stay in order and GAP apart.
// They are flagged: their new times are only made up, so they still need to be tapped.
function push(w, side) {
  const moved = [];
  for (let i = w.i + side; words[i]; i += side) {
    const limit = ms(words[i - side].data.start + side * GAP), other = words[i];
    if (side * (other.data.start - limit) >= 0) break;
    moved.push([other, editable(other)]);
    Object.assign(other.data, {start: limit, checked: undefined,
                               flags: [...new Set([...(other.data.flags || []), 'pushed'])]});
  }
  return moved;
}

// Set the selected word's start to the moment being heard, and move on while the song plays.
function tap() {
  if (!selected || au.paused) return;
  const w = selected;
  const before = editable(w);
  // within the song, leaving room for the words on either side
  const t = au.currentTime - correction * au.playbackRate;
  w.data.start = ms(Math.max(w.i * GAP, Math.min(t, doc.duration - (words.length - 1 - w.i) * GAP)));
  markChecked(w);
  history.push([[w, before], ...push(w, -1), ...push(w, 1)]);
  selected = words[w.i + 1] || w;
  show();
}

// play the selected word's line, to hear it in context
function replay() {
  if (!selected) return;
  au.currentTime = Math.max(0, lines[selected.line][0].data.start - LEAD);
  au.play().catch(() => {});
  blocked = false;
  follow();  // here, inside the click or key press, and not only from the play event
  showVocals();
}

function undo() {
  for (const [w, fields] of history.pop() || []) Object.assign(w.data, fields);
  show();
}

// Select the first flagged word after the selected one, going round to the start of the song.
function nextFlagged() {
  const from = selected ? selected.i + 1 : 0;
  const next = [...words.slice(from), ...words.slice(0, from)].find(isFlagged);
  if (!next) return;
  selected = next;
  show();
  next.button.scrollIntoView({block: 'center'});
}

// Take the server's end times and review list, keeping the starts as they are here. The server
// takes an end that differs from its own for one set by hand, so ends must never go stale.
async function pullServerEnds() {
  const server = await getJSON(C.timing);
  const theirs = server.lines.flatMap(l => l.words);
  if (theirs.length === words.length) words.forEach((w, i) => { w.data.end = theirs[i].end; });
  flagged = flagKeys(server);
}

// the break bars move with the lyrics: read them again from this page
async function refreshBars() {
  const r = await fetch(location.href, {cache: 'no-store'});
  if (!r.ok) throw new Error('HTTP ' + r.status);
  C.bars = config(new DOMParser().parseFromString(await r.text(), 'text/html')).bars;
}

function say(...content) { $('status').replaceChildren(...content); }

async function save() {
  saving = true;
  say('Saving…');
  show();
  try {
    await pullServerEnds();
    const sent = new Set(history), sentWords = words.map(snapshot);
    await getJSON(C.timing, {method: 'PUT', headers: {'Content-Type': 'application/json'},
                             body: JSON.stringify(doc)});
    words.forEach((w, i) => { w.saved = sentWords[i]; });
    history = history.filter(edit => !sent.has(edit));
  } catch (e) {
    say('Not saved: ' + e.message + '. Your changes are kept.');
    saving = false;
    show();
    if (e.status === 409) followRender(true);  // already rendering: offer Save again once that is over
    return;
  }
  saving = false;
  rendering = true;
  renderFailed = false;
  say('Saved. Rendering the new video…');
  show();
  // if either fails, the next save pulls the ends again and a reload brings the bars up to date
  stale = false;
  await Promise.all([pullServerEnds(), refreshBars()]).catch(e => {
    stale = true;
    console.error(e);
  });
  show();
  await followRender();
}

// Follow the job until its render is over. `refused` says a save was turned down because of it.
async function followRender(refused) {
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
  } else if (refused) {
    say('Your changes are still not saved: you can save them now.');
  } else {
    const link = Object.assign(document.createElement('a'), {href: C.video, textContent: 'Download video'});
    say('New video ready. ', link, stale ? ' Reload the page to update the preview.' : '');
  }
  show();
}

function preview(t) {
  // a start nudged past its old end keeps its line up until the save brings a new end
  const end = l => Math.max(l[l.length - 1].data.start, l[l.length - 1].data.end);
  let i = lines.findIndex(l => end(l) + 0.3 > t);
  if (i < 0) i = lines.length;
  // lines after the next break (from upTo on) stay off the page until its lead-in; the line before it
  // stays up until it clears, then there are no lyrics at all
  const next = C.bars.find(b => t < b.lyrics_from),
    after = next ? lines.findIndex(l => l[0].data.start >= next.lyrics_from) : -1,
    upTo = after < 0 ? lines.length : after, hidden = !!next && t >= next.hide_from;
  if (next && !hidden && i >= upTo) i = upTo - 1;
  const slots = [$('a'), $('b')];
  [i, i + 1].forEach((k, n) => {
    const s = slots[(k % 2 + 2) % 2];
    s.replaceChildren(...(k < upTo && lines[k] ? lines[k].map(w => w.span) : []));
  });
  const bar = C.bars.find(b => t >= b.start && t < b.end), box = $('bar');
  slots.forEach(s => s.style.visibility = hidden ? 'hidden' : 'visible');
  box.style.opacity = bar ? Math.min(1, (t - bar.start) / C.fade) : 0;  // no fade out, as in the video
  if (bar) $('fill').style.width = 100 * (t - bar.start) / (bar.end - bar.start) + '%';
}

// set the players up for the mode and the choices made in edit mode
function sound() {
  au.playbackRate = au.defaultPlaybackRate = document.body.classList.contains('edit') ? speed : 1;
  showVocals();
  for (const b of $('speeds').children) b.setAttribute('aria-pressed', +b.dataset.rate === speed);
  follow();
}

function showVocals() {
  $('vocals').setAttribute('aria-pressed', vocals && !blocked);
  $('vocals').textContent = blocked ? 'Vocals blocked: press to hear' : 'Vocals';
}

function playVocals() {
  vo.play().catch(e => {
    if (e.name !== 'NotAllowedError') return;  // a pause got in first
    blocked = true;
    showVocals();
  });
}

// Some browsers (iOS Safari) let script start a player only after it has been started inside
// a click or a key press: call this inside one, so that play events can start the vocals later.
function unlockVocals() {
  blocked = false;
  if (au.paused) {
    playVocals();
    vo.pause();
  }
  showVocals();
}

// Whether to seek the vocals back into step. Not while they are still seeking or fetching:
// on a slow connection another seek would only start that over, and they would stutter.
const drifted = () => !vo.seeking && vo.readyState >= HTMLMediaElement.HAVE_FUTURE_DATA &&
  Math.abs(vo.currentTime - au.currentTime) > DRIFT;

// keep the vocals doing what the instrumental does
function follow() {
  if (!vo.src) return;
  vo.muted = au.muted || !vocals || !document.body.classList.contains('edit');
  vo.volume = au.volume;
  vo.playbackRate = au.playbackRate;
  if (au.paused) {
    vo.pause();
  } else if (!blocked && (vo.paused || drifted())) {
    vo.currentTime = au.currentTime;
    playVocals();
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
  // on a phone the buttons lie above the audio control; elsewhere their box is empty
  const dock = $('actions').getBoundingClientRect();
  const floor = dock.height ? dock.top : au.getBoundingClientRect().top;
  if (r.top < $('tools').getBoundingClientRect().bottom || r.bottom > floor) {
    row.scrollIntoView({block: 'center'});
  }
}

function tick() {
  preview(au.currentTime);
  highlightSung();
  scrollToSung();
  requestAnimationFrame(tick);
}

$('toggle').onclick = () => {
  const editing = document.body.classList.toggle('edit');
  $('toggle').setAttribute('aria-pressed', editing);
  if (editing) {
    if (!vo.src) vo.src = C.vocals;
    unlockVocals();
  }
  sungLine = -1;
  sound();
};
$('vocals').onclick = () => {
  vocals = blocked || !vocals;  // pressing blocked vocals asks for them again
  blocked = false;
  sound();
};
for (const b of $('speeds').children) b.onclick = () => { speed = +b.dataset.rate; sound(); };
au.preservesPitch = vo.preservesPitch = true;
function setCorrection(value) {
  const n = parseFloat(value);
  if (n >= 0) correction = n;
}
try { setCorrection(localStorage.getItem(CORRECTION)); } catch (e) {}  // storage may be turned off
$('correction').value = correction;
$('correction').oninput = () => {
  setCorrection($('correction').value);
  try { localStorage.setItem(CORRECTION, correction); } catch (e) {}
};
// a tap counts from the press: waiting for the release would make it late
$('tap').onpointerdown = e => { if (e.button === 0) tap(); };
$('tap').onclick = e => { if (!e.detail) tap(); };  // pressed without a pointer, as screen readers do
$('earlier').onclick = () => nudge([selected], -1);
$('later').onclick = () => nudge([selected], 1);
$('next').onclick = nextFlagged;
$('replay').onclick = replay;
$('mark').onclick = mark;
$('undo').onclick = undo;
$('save').onclick = save;

// capture, so the keys work and do not also seek when the audio control has focus
addEventListener('keydown', e => {
  if (!document.body.classList.contains('edit') || e.altKey) return;
  // in the correction field the arrows and Ctrl+Z edit its text
  if (e.target === $('correction') && e.key !== ' ' && e.key !== 'Enter') return;
  const command = e.ctrlKey || e.metaKey;  // Ctrl+Z is the only shortcut taken with one of these
  if (command && e.key.toLowerCase() === 'z' && !e.shiftKey) {
    undo();
  } else if (command) {
    return;
  } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    if (selected) nudge(e.shiftKey ? lines[selected.line] : [selected], e.key === 'ArrowLeft' ? -1 : 1);
  } else if (e.key === ' ') {
    if (!e.repeat) tap();  // a held key is one tap
  } else if (e.key === 'Enter') {
    nextFlagged();
  } else {
    return;
  }
  e.preventDefault();
  e.stopPropagation();
}, true);

// some browsers press a focused button when Space is let go
addEventListener('keyup', e => {
  if (e.key === ' ' && document.body.classList.contains('edit')) e.preventDefault();
}, true);

addEventListener('beforeunload', e => {
  if (dirty()) {
    e.preventDefault();
    e.returnValue = '';
  }
});

// Vocals and instrumental unused for a long time are cleared: opening this page rebuilds them.
// Wait for that; false if it failed.
async function rebuilt() {
  const info = $('info'), usual = info.textContent;
  for (;;) {
    let job;
    try {
      job = await getJSON(C.job);
    } catch (e) {
      if (e.status && e.status < 500) throw e;
    }
    if (job && job.action !== 'rebuild') break;
    if (job?.status === 'done') break;
    if (job?.status === 'failed') {
      const again = Object.assign(document.createElement('button'), {textContent: 'Try again'});
      again.onclick = () => location.reload();
      info.replaceChildren('Rebuilding the audio failed: ' + job.error + ' ', again);
      return false;
    }
    if (job) info.textContent = 'Rebuilding the audio of this karaoke. The preview starts when it is ready…';
    await new Promise(done => setTimeout(done, 1000));
  }
  info.textContent = usual;
  return true;
}

rebuilt().then(async ready => {
  if (!ready) return;
  const d = await getJSON(C.timing);
  doc = d;
  flagged = flagKeys(d);
  au.src = C.audio;
  build();
  show();
  $('toggle').disabled = false;
  requestAnimationFrame(tick);
  // a render may be under way, or the last one may have failed
  getJSON(C.job).then(job => { if (job.status !== 'done') followRender(); }).catch(() => {});
});
