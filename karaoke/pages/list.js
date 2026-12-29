const add = (to, tag, text, cls) => {
  const e = document.createElement(tag);
  if (text) e.textContent = text;
  if (cls) e.className = cls;
  to.append(e);
  return e;
};
const busy = j => j.status === 'queued' || j.status === 'running';
const nameOf = j => j.options.title || j.filename || 'untitled';
const count = (n, one) => n + ' ' + one + (n === 1 ? '' : 's');
const took = s => s < 1 ? '<1 s' : (s = Math.round(s)) < 60 ? s + ' s' : Math.floor(s / 60) + ' min ' + s % 60 + ' s';
// minutes:seconds, to `places` decimals of a second
const clock = (s, places) => {
  const u = 10 ** places, n = Math.floor(Math.round(s * u * 1000) / 1000), m = Math.floor(n / (60 * u));
  return m + ':' + ((n - m * 60 * u) / u).toFixed(places).padStart(places ? places + 3 : 2, '0');
};
const num = n => n.toLocaleString('en-US');

// ------------------------------------------------- a karaoke's details
// Fetched when opened, and again once it has changed since.
const opened = new Set(), known = new Map();
const STEPS = {separate: 'Separate vocals', separate_timing: 'Vocals for word timing', review_lyrics: 'Review lyrics', align: 'Align words',
               review_timing: 'Review timing', render: 'Render'};
const WHERE = {modal: 'on Modal', server: 'on the server'};
const video = o => [o.resolution || 'resolution not recorded', 'guide vocal ' + (o.guide_vocal ?? 'not recorded'),
  o.break_bar == null ? 'break bar not recorded' : o.break_bar ? 'break bar' : 'no break bar'].join(' · ')
  .replace('guide vocal 0 ', 'guide vocal off ');
function block(to, title, value) {
  const b = add(to, 'div', '', 'block');
  if (!title) return b;
  const h = add(b, 'h3');
  add(h, 'span', title, 'label');
  if (value) { h.append(' '); add(h, 'span', value, 'value'); }
  return b;
}
function madeBlock(box, o, m, separation) {
  if (!m) {
    const b = block(box, 'Made in', 'not recorded');
    add(b, 'p', video(o));
    if (separation) add(b, 'p', 'Separated with ' + separation);
    return;
  }
  if (!m.steps.length) {
    const b = block(box, 'Steps finished');
    add(b, 'p', 'No step has finished yet');
    add(b, 'p', video(o));
    return;
  }
  const total = took(m.steps.reduce((s, x) => s + x.seconds, 0));
  const made = m.steps.some(s => s.name === 'render');
  const b = block(box, made ? 'Made in' : 'Steps finished', total), rows = add(b, 'div', '', 'timings');
  for (const s of m.steps) {
    const row = add(rows, 'div');
    add(row, 'span', STEPS[s.name] || s.name);
    add(row, 'span', took(s.seconds), 'time');
    add(row, 'span', s.name === 'render' ? video(o) : [s.model, WHERE[s.where], s.cached && 'stems from cache',
      s.cost != null && '$' + s.cost.toFixed(3)].filter(Boolean).join(' · ') || ' ');
    if (s.fallback) add(row, 'span', 'Modal not used: ' + s.fallback, 'note');
    if (s.ai) add(row, 'span', 'AI', 'ai');
  }
  if (!made) add(b, 'p', video(o));
}
function reviewBlock(box, j, d) {
  const changes = d.review ? d.review.changes : [], skipped = d.review && d.review.skipped;
  if (!j.options.llm_review && !changes.length && !skipped) {
    add(block(box, 'AI review'), 'p', 'Made without the AI review');
    return;
  }
  const steps = (d.making ? d.making.steps : []).filter(s => s.name.startsWith('review_'));
  const sum = k => steps.some(s => s[k] != null) ? steps.reduce((t, s) => t + (s[k] || 0), 0) : null;
  const cost = sum('cost'), tokens = sum('tokens_in'),
    partly = steps.some(s => s.cost == null) ? ', not every step reported' : '';
  const b = block(box, 'AI review', d.making ? [cost != null && '$' + cost.toFixed(3) + ' (API price' + partly + ')',
    tokens != null && num(tokens) + ' tokens in, ' + num(sum('tokens_out')) + ' out'].filter(Boolean).join(' · ')
    : 'cost not recorded');
  if (!d.review) { add(b, 'p', busy(j) ? 'No result saved yet' : 'No result was saved'); return; }
  if (skipped) add(b, 'p', 'Skipped: ' + skipped);
  for (const c of changes) {
    if (c.field === 'lyrics') {
      add(b, 'p', c.rejected ? 'Lyrics split rejected: ' + c.rejected
        : 'Lyrics re-split: ' + c.old_lines + ' → ' + c.new_lines + ' lines');
    } else if (c.field === 'timing') add(b, 'p', 'Timing review rejected: ' + c.rejected);
  }
  const fixes = changes.filter(c => c.field === 'start'), no = fixes.filter(c => c.rejected).length;
  if (fixes.length) add(b, 'p', (fixes.length - no) + ' timing fix' + (fixes.length - no === 1 ? '' : 'es')
    + (no ? ', ' + no + ' rejected' : ''));
  for (const c of fixes) {
    const row = add(b, 'div', '', 'fix');
    if (c.text != null) add(row, 'span', '“' + c.text + '”');
    if (c.rejected) add(row, 'span', 'rejected: ' + c.rejected);
    else { add(row, 'span', clock(c.old, 2) + ' → ' + clock(c.new, 2), 'time'); add(row, 'span', c.why); }
  }
  if (!changes.length && !skipped) add(b, 'p', 'No changes');
}
function checkBlock(box, d) {
  if (!d.flagged) return;
  const b = block(box, 'To check'), why = Object.entries(d.flagged.reasons).map(([r, n]) => n + ' ' + r.replaceAll('_', ' '));
  add(b, 'p', d.flagged.words ? d.flagged.words + ' flagged: ' + why.join(', ') : 'Nothing flagged');
  const w = d.lowest;
  if (w) add(b, 'p', 'Lowest aligner confidence: “' + w.text + '” at ' + clock(w.start, 0) + ' (' + w.confidence.toFixed(2) + ')');
  add(b, 'p', 'Retimed by you: ' + (d.retimed == null ? 'not recorded' : count(d.retimed, 'word')));
}
function draw(box, j, d) {
  box.replaceChildren();
  const s = d.song;
  if (s) add(box, 'p', [clock(s.seconds, 0) + ' song', count(s.words, 'word'), count(s.lines, 'line'),
    count(s.sections, 'section')].join(' · '));
  madeBlock(box, d.options, d.making, d.separation);
  reviewBlock(box, j, d);
  checkBlock(box, d);
  add(block(box), 'p', 'Version ' + (d.making ? d.making.version : 'not recorded'));
}
async function fill(box, j) {
  const stamp = JSON.stringify([query(), j.updated]), had = known.get(j.id);
  if (had) { draw(box, j, had.d); if (had.stamp === stamp) return; }  // drawn at once, so the page does not jump
  try {
    const r = await fetch('jobs/' + j.id + '/details', {headers: headers()}), d = await r.json();
    if (!r.ok) throw new Error(d.detail || r.status);
    known.set(j.id, {stamp, d});
    draw(box, j, d);
  } catch (e) {
    box.replaceChildren();
    add(box, 'p', 'Could not load the details: ' + e.message);
  }
}

// ------------------------------------------------- what can be done with a karaoke
// data-f names a control, so that focus survives the list being rebuilt around it
function button(to, j, name, text, cls) {
  const b = add(to, 'button', text, cls);
  b.type = 'button';
  b.dataset.f = j.id + ':' + name;
  return b;
}
function links(to, j) {
  if (j.player) {
    const a = add(to, 'a', 'Sing', 'btn');
    a.href = '#sing/' + j.id;
    a.dataset.f = j.id + ':preview';
    iconOnly(editorLink(to, j, 'edit', '', 'btn'), 'Edit timing', PENCIL);
  }
  if (j.files['karaoke.mp4']) {
    const a = add(to, 'a', '', 'btn');
    a.href = j.files['karaoke.mp4'] + query();
    a.dataset.f = j.id + ':download';
    iconOnly(a, 'Download', DOWNLOAD);
  }
}
// its name is what a tooltip and a screen reader say
function iconOnly(e, name, icon) {
  e.title = name;
  e.setAttribute('aria-label', name);
  e.innerHTML = icon;
}
const svg = d => '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" ' +
  'stroke-width="1.5" stroke-linejoin="round" aria-hidden="true"><path d="' + d + '"/></svg>';
const PENCIL = svg('M11 2l3 3-9 9H2v-3zM9 4l3 3');
const DOWNLOAD = svg('M8 2v8M4.5 7L8 10.5 11.5 7M2.5 13.5h11');
const YOUTUBE_ICON = svg('M3.5 3.5h9a2 2 0 012 2v5a2 2 0 01-2 2h-9a2 2 0 01-2-2v-5a2 2 0 012-2zM6.5 5.8L10.5 8l-4 2.2z');
// the preview page, opened in edit mode
function editorLink(to, j, name, text, cls) {
  const a = add(to, 'a', text, cls);
  a.href = '#edit/' + j.id;
  a.dataset.f = j.id + ':' + name;
  return a;
}
async function refused(r, what) {
  await load();
  if (!r.ok && r.status !== 404) $('msg').textContent = 'Could not ' + what + ': ' + (await r.json()).detail;
}
// for a karaoke that is not to sound as its video does
function videoButton(to, j) {
  const b = button(to, j, 'make-video', j.key !== j.video_key ? 'Make video in this key'
    : 'Make video ' + (j.backing ? 'with' : 'without') + ' backing vocals');
  b.onclick = async () => {
    b.disabled = true;
    await refused(await fetch('jobs/' + j.id + '/render', {method: 'POST', headers: headers()}), 'make the video');
  };
}
function deleteButton(to, j) {
  button(to, j, 'delete', 'Delete').onclick = async () => {
    const stay = j.youtube ? ' Its YouTube videos stay on your channel.' : '';
    if (!confirm('Delete "' + nameOf(j) + '"? Its video and timing are removed for good.' + stay)) return;
    await refused(await fetch('jobs/' + j.id, {method: 'DELETE', headers: headers()}), 'delete');
  };
}
function cancelButton(to, j) {
  const b = button(to, j, 'cancel', j.cancelling ? 'Cancelling…' : 'Cancel', j.status === 'queued' ? 'quiet' : '');
  b.disabled = j.cancelling;
  b.onclick = async () => {
    // it may have started since the page was drawn
    let status = j.status;
    try {
      status = (await (await fetch('jobs/' + j.id, {headers: headers()})).json()).status;
    } catch { /* go by what is shown */ }
    const loses = j.action === 'run' ? 'The work done so far is thrown away.'
      : j.action === 'upload' ? 'The karaoke stays as it was, and so does what is already on YouTube.'
      : j.action === 'split' ? 'The karaoke stays as it was.'
      : 'The earlier video and your saved timing stay.';
    if (status === 'running' && !confirm('Cancel "' + nameOf(j) + '"? ' + loses)) return;
    b.disabled = true;
    await refused(await fetch('jobs/' + j.id + '/cancel', {method: 'POST', headers: headers()}), 'cancel');
  };
}

const MODELS = {htdemucs: 'Fast', resurrection: 'High quality', kim: 'Alternative'};  // as the form for a new one names them
const BETTER = __BETTER__;  // whether the server offers the last two: see api.py
function separateControl(to, j) {
  const group = add(to, 'div', '', 'again');
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', 'Separate again');
  add(group, 'span', 'Separate again', 'sm muted');
  for (const [model, name] of Object.entries(MODELS)) {
    const b = button(group, j, 'separate-' + model, name + (model === j.options.model ? ' (current)' : ''));
    if (!BETTER && model !== 'htdemucs') {
      b.disabled = true;
      b.title = 'Needs Modal, which is not set up on this server';
    }
    b.onclick = async () => {
      b.disabled = true;
      const body = new FormData();
      body.set('model', model);
      await refused(await fetch('jobs/' + j.id + '/separate', {method: 'POST', headers: headers(), body}),
        'separate again');
    };
  }
}

// The "more" button: the details, fetched when opened, and for one that is not being processed, what can be done.
function more(li, acts, j) {
  const b = button(acts, j, 'more', '⋯', 'quiet');
  b.setAttribute('aria-label', busy(j) ? 'More: details' : 'More: details and delete');
  const panel = add(li, 'div', '', 'panel'), all = add(panel, 'details');
  all.open = true;
  add(all, 'summary', 'Details').dataset.f = j.id + ':details';
  const box = add(all, 'div');
  if (!busy(j) && j.player) separateControl(panel, j);
  if (!busy(j) && j.status !== 'cancelled') deleteButton(panel, j);  // a cancelled one has it beside Cancelled
  const set = open => {
    panel.hidden = !open;
    b.setAttribute('aria-expanded', open);
    if (open) { opened.add(j.id); fill(box, j); }
    else opened.delete(j.id);
  };
  set(opened.has(j.id));
  b.onclick = () => { all.open = true; set(panel.hidden); };
}

// ------------------------------------------------- the running karaoke
const PHASES = {
  decoding: ['Decoding', 'Decoded'],
  separating: ['Separating vocals', 'Vocals separated'],
  'reviewing lyrics': ['Reviewing lyrics', 'Lyrics reviewed'],
  aligning: ['Aligning words', 'Words aligned'],
  'reviewing timing': ['Reviewing timing', 'Timing reviewed'],
  'fixing words': ['Fixing marked words', 'Marked words fixed'],
  rendering: ['Rendering', 'Rendered'],
  uploading: ['Uploading', 'Uploaded'],
  splitting: ['Splitting backing vocals', 'Backing vocals split'],
};
function phases(j) {
  // a video asked for after the tracks were cleared makes them again first
  if (j.action === 'render') return ['decoding', 'separating'].includes(j.stage)
    ? ['decoding', 'separating', 'rendering'] : ['rendering'];
  if (j.action === 'upload') {
    // each version is rendered if it has to be, then sent; only what follows the current step is known
    const steps = ['decoding', 'separating', 'rendering', 'uploading'];
    return steps.slice(j.stage ? steps.indexOf(j.stage) : steps.length - 1);
  }
  if (j.action === 'align' && j.fixing) return ['fixing words'];
  if (j.action === 'align') return j.options.llm_review ? ['aligning', 'reviewing timing'] : ['aligning'];
  if (j.action === 'rebuild') return ['decoding', 'separating'];
  if (j.action === 'split') return ['decoding', 'separating'].includes(j.stage)
    ? ['decoding', 'separating', 'splitting'] : ['splitting'];
  if (j.action === 'separate') return ['decoding', 'separating', 'rendering'];
  return Object.keys(PHASES).filter(p => p !== 'fixing words' && p !== 'uploading' && p !== 'splitting' &&
    (j.options.llm_review || !p.startsWith('reviewing')));
}
const KIND = {render: 'new video', rebuild: 'rebuilding audio', separate: 'separating again', align: 'aligning again',
  upload: 'uploading to YouTube',
  split: 'splitting the backing vocals'};
function kind(j) {
  if (j.action === 'align' && j.fixing) return 'fixing marked words';
  // the version an upload is on; one still waiting has not started on any
  if (j.status === 'running' && j.uploading_version) return 'uploading ' + VERSIONS[j.uploading_version] + ' to YouTube';
  return KIND[j.action];
}
const byline = j => [j.options.artist, kind(j)].filter(Boolean).join(' · ');

function running(box, j) {
  const li = add(add(box, 'ul'), 'li', '', 'entry');
  li.dataset.id = j.id;
  const top = add(li, 'div', '', 'row'), title = add(top, 'div', '', 'grow');
  add(title, 'h3', nameOf(j), 'fill');
  add(title, 'div', byline(j), 'muted');
  uploadedLinks(title, j);
  const acts = add(top, 'div', '', 'acts');
  links(acts, j);
  cancelButton(acts, j);
  const bar = add(li, 'div', '', 'bar');
  bar.setAttribute('role', 'progressbar');
  bar.setAttribute('aria-label', 'Current step');
  add(bar, 'i');
  const track = add(li, 'ol', '', 'track'), all = phases(j), at = all.indexOf(j.stage);
  all.forEach((p, i) => {
    const step = add(track, 'li', PHASES[p][i < at ? 1 : 0], i < at ? 'done' : i === at ? 'current' : '');
    if (i === at) step.setAttribute('aria-current', 'step');
  });
  add(li, 'div', '', 'sm muted elapsed');
  more(li, acts, j);
}
// What changes on every report is set in place, so that the rest of the page holds still.
let since = null;  // {elapsed, at}: the running job's time when last heard of
function showProgress(j) {
  const li = $('now').querySelector('.entry');
  if (!li) return;
  const percent = j.fraction == null ? null : Math.floor(j.fraction * 100);
  li.style.setProperty('--p', (percent ?? 0) + '%');
  const bar = li.querySelector('.bar');
  bar.hidden = percent == null;
  if (percent != null) bar.setAttribute('aria-valuenow', percent);
  const step = li.querySelector('.current');
  if (step) step.textContent = PHASES[j.stage][0] + (percent == null ? '' : ' ' + percent + ' %');
  since = j.elapsed == null ? null : {elapsed: j.elapsed, at: performance.now()};
  showElapsed();
}
function showElapsed() {
  const at = $('now').querySelector('.elapsed');
  if (at) at.textContent = since ? took(since.elapsed + (performance.now() - since.at) / 1000) + ' elapsed' : '';
}
setInterval(showElapsed, 1000);

// ------------------------------------------------- uploading to YouTube
const VERSIONS = {karaoke: 'Karaoke', with_vocals: 'With vocals'};  // as the server names them
function uploadedLinks(to, j) {
  for (const [version, video] of Object.entries(j.youtube || {})) {
    const line = add(to, 'div', '', 'sm'), a = add(line, 'a', (VERSIONS[version] || version) + ' on YouTube');
    a.href = video.link;
    a.target = '_blank';
    a.rel = 'noopener';
    a.dataset.f = j.id + ':youtube-' + version;
    add(line, 'span', ' · ' + video.visibility, 'muted');
    if (video.outdated) {
      line.append(' · ');
      add(line, 'span', 'out of date', 'flag').title = 'The video has been made again since this upload';
    }
  }
}
let dialogFor = null;  // the karaoke the dialog is about
function sayOfUpload(text) {
  $('upload-msg').textContent = text;
  $('upload-msg').hidden = !text;
}
function openUpload(j) {
  dialogFor = j;
  $('upload-form').reset();  // Public every time
  sayOfUpload('');
  $('upload-versions').replaceChildren();
  for (const [version, name] of Object.entries(VERSIONS)) {
    const group = add($('upload-versions'), 'div'), label = add(group, 'label', '', 'check');
    const tick = add(label, 'input'), input = add(group, 'input');
    label.append(name);
    tick.type = 'checkbox';
    tick.name = 'send-' + version;
    tick.checked = true;
    tick.onchange = () => { input.disabled = !tick.checked; };
    input.name = version;
    input.value = j.youtube_titles[version];
    input.setAttribute('aria-label', name + ' title');
    if (j.youtube?.[version])
      add(group, 'p', name + ' is already on YouTube. Uploading it again makes another video, ' +
        'and the list then links to the new one.', 'sm flag');
  }
  $('upload').showModal();
}
// why YouTube would not take the title, if it would not
const wrongTitle = t => !t ? 'Give the video a title.' : [...t].length > 100 ? 'A title can have at most 100 characters.'
  : /[<>]/.test(t) ? 'A title cannot contain < or >.' : '';
$('upload-cancel').onclick = () => $('upload').close();
$('upload-form').onsubmit = async e => {
  e.preventDefault();
  const form = e.target;
  const versions = Object.keys(VERSIONS).filter(name => form.elements['send-' + name].checked)
    .map(name => ({name, title: form.elements[name].value.trim()}));
  const wrong = versions.length ? versions.map(v => wrongTitle(v.title)).find(Boolean) : 'Tick at least one version.';
  sayOfUpload(wrong || '');
  if (wrong) return;
  const send = e.submitter;
  send.disabled = true;  // a second press would be refused: the karaoke is queued by then
  try {
    const r = await fetch('jobs/' + dialogFor.id + '/youtube', {method: 'POST',
      headers: {...headers(), 'Content-Type': 'application/json'},
      body: JSON.stringify({versions, visibility: form.elements.visibility.value})});
    if (!r.ok) return sayOfUpload('Could not upload: ' + (await r.json()).detail);
    $('upload').close();
    await load();
  } catch {
    sayOfUpload('Could not reach the server.');
  } finally {
    send.disabled = false;
  }
};

// ------------------------------------------------- the rest
function waiting(ol, j) {
  const li = add(ol, 'li', '', 'entry');
  li.dataset.id = j.id;
  const title = add(li, 'div', '', 'grow');
  add(title, 'h3', nameOf(j));
  add(title, 'div', byline(j), 'sm muted');
  uploadedLinks(title, j);
  const acts = add(li, 'div', '', 'acts');
  links(acts, j);
  cancelButton(acts, j);
  more(li, acts, j);
}
function finished(ul, j) {
  const li = add(ul, 'li', '', 'entry'), o = j.options, n = (j.review || []).length;
  li.dataset.id = j.id;
  const row = add(li, 'div', '', 'row'), title = add(row, 'div', '', 'grow');
  add(title, 'h3', nameOf(j));
  const line = add(title, 'div', [o.artist, new Date(j.created * 1000).toLocaleDateString()].filter(Boolean).join(' · '),
    'sm muted');
  if (n) {
    line.append(' · ');
    if (j.player) editorLink(line, j, 'check', n + ' to check', 'flag');
    else add(line, 'span', n + ' to check', 'flag');
  }
  if (j.status === 'failed') add(title, 'div', 'Failed: ' + j.error, 'sm bad');
  if (j.status === 'cancelled') add(title, 'div', 'Cancelled', 'sm muted');
  if (j.upload_error) add(title, 'div', 'Upload to YouTube failed: ' + j.upload_error, 'sm bad');
  if (j.split_error) add(title, 'div', 'Splitting the backing vocals failed: ' + j.split_error, 'sm bad');
  if (j.review_skipped) add(title, 'div', 'AI review skipped: ' + j.review_skipped, 'sm flag');
  if (j.separation_fallback) add(title, 'div', 'Modal not used: ' + j.separation_fallback, 'sm flag');
  uploadedLinks(title, j);
  const acts = add(row, 'div', '', 'acts');
  links(acts, j);
  if (j.player && (j.key !== j.video_key || j.backing !== j.video_backing)) videoButton(acts, j);
  if (connected && j.files['karaoke.mp4']) {
    const b = button(acts, j, 'upload', '');
    iconOnly(b, 'Upload to YouTube', YOUTUBE_ICON);
    b.onclick = () => openUpload(j);
  }
  if (j.status === 'cancelled') deleteButton(acts, j);
  more(li, acts, j);
}

function show(jobs) {
  const now = jobs.filter(j => j.status === 'running');
  const next = jobs.filter(j => j.status === 'queued').sort((a, b) => a.position - b.position);
  const done = jobs.filter(j => !busy(j));  // newest first, as they come
  const focus = document.activeElement.dataset.f;
  $('now').replaceChildren();
  $('waiting').querySelector('ol').replaceChildren();
  $('ready').querySelector('ul').replaceChildren();
  now.forEach(j => running($('now'), j));
  next.forEach(j => waiting($('waiting').querySelector('ol'), j));
  done.forEach(j => finished($('ready').querySelector('ul'), j));
  $('now').hidden = !now.length;
  $('waiting').hidden = !next.length;
  $('ready').hidden = !done.length;
  if (focus) document.querySelector('[data-f="' + focus + '"]')?.focus({preventScroll: true});
}

async function showUsage() {
  try {
    const r = await fetch('storage', {headers: headers()});
    if (!r.ok) return;
    const {used, limit} = await r.json(), gb = n => +(n / 1e9).toFixed(1) + ' GB';
    $('usage').textContent = gb(used) + ' of ' + gb(limit) + ' used';
  } catch { /* the list itself says when the server cannot be reached */ }
}

// ------------------------------------------------- the YouTube channel
const YOUTUBE = __YOUTUBE__;  // whether the server can upload there: see api.py
// how connecting went, as the server says it in the address it sends the browser back to
const CONNECTING = {
  connected: 'YouTube is connected.',
  refused: 'YouTube was not connected: access was refused on Google’s page.',
  failed: 'YouTube was not connected: it could not be completed with Google. Try again.',
  expired: 'YouTube was not connected: the attempt had expired or was already used. Try again.',
};
let connected = false;
function sayOfChannel(text) {
  $('youtube-msg').textContent = text;
  $('youtube-msg').hidden = !text;
}
async function youtube(method, path) {
  const r = await fetch(path, {method, headers: headers()}), body = await r.json();
  if (!r.ok) throw new Error(body.detail || r.status);
  return body;
}
function showChannel(now) {
  connected = now;
  $('youtube').hidden = false;
  $('youtube-state').hidden = !connected;
  $('youtube-button').textContent = connected ? 'Disconnect' : 'Connect YouTube';
}
async function loadChannel() {
  if (!YOUTUBE) return;
  try {
    showChannel((await youtube('GET', 'youtube')).connected);
  } catch { $('youtube').hidden = true; /* the list itself says what is wrong */ }
}
$('youtube-button').onclick = async () => {
  sayOfChannel('');
  try {
    if (connected) {
      showChannel((await youtube('DELETE', 'youtube')).connected);
      load();  // the upload buttons go with it
    }
    else location.href = (await youtube('POST', 'youtube/connect')).url;
  } catch (e) {
    sayOfChannel('Could not ' + (connected ? 'disconnect' : 'connect') + ' YouTube: ' + e.message);
  }
};
function sayHowConnectingWent() {
  const address = new URL(location.href), said = CONNECTING[address.searchParams.get('youtube')];
  if (!said) return;
  sayOfChannel(said);
  address.searchParams.delete('youtube');
  history.replaceState(null, '', address);
}
sayHowConnectingWent();

// Only the latest load counts, and only it plans the next one.
let asked = 0, timer, shown = '';
async function load() {
  const n = ++asked;
  clearTimeout(timer);
  let r, jobs;
  try {
    r = await fetch('jobs', {headers: headers()});
    jobs = await r.json();
  } catch {
    if (n === asked) { $('msg').textContent = 'Could not reach the server, trying again...'; timer = setTimeout(load, 5000); }
    return;
  }
  if (n !== asked) return;
  askForKey(r.status === 401);
  await loadChannel();  // the upload buttons depend on it
  if (n !== asked) return;
  if (!r.ok) {
    show([]);
    shown = '';
    $('empty').hidden = true;
    $('msg').textContent = 'Error: ' + (jobs.detail || r.status);
    timer = setTimeout(load, 30000);
    return;
  }
  // rebuilt only on a change, so a button is not swapped out from under a finger
  const now = JSON.stringify([query(), connected, jobs.map(j => ({...j, fraction: 0, elapsed: 0}))]);
  if (now !== shown) { shown = now; show(jobs); showUsage(); }
  const current = jobs.find(j => j.status === 'running');
  if (current) showProgress(current);
  $('empty').hidden = jobs.length > 0;
  $('msg').textContent = '';
  // slowly when nothing is going on: a rebuild or an upload may be started elsewhere
  timer = setTimeout(load, jobs.some(busy) ? 2000 : 30000);
}
// ------------------------------------------------- a song or the form, opened over the list
// The address says which: #sing/<id>, #edit/<id> or #new. So the browser's back and forward work, and a reload
// opens the same one. Each is its own page in a frame, and the list stays as it was underneath.
const VIEW = /^#(?:(sing|edit)\/([\w-]+)|new)$/;
let frame = null, viewing = '', titles;
const TITLE = document.title;
function address(hash) {
  const [, mode, id] = VIEW.exec(hash);
  return id ? 'jobs/' + id + '/player' + query() + (mode === 'edit' ? '#edit' : '') : 'new' + query();
}
// what the page inside calls itself, such as the step under way, is what the tab says
function sayTitle() {
  const title = frame.contentDocument?.querySelector('title');
  if (!title) return;
  const say = () => { document.title = title.textContent; };
  titles?.disconnect();
  titles = new MutationObserver(say);
  titles.observe(title, {childList: true});
  say();
}
function route() {
  const hash = VIEW.test(location.hash) ? location.hash : '';
  if (hash === viewing) return;
  if (frame?.contentWindow.unsavedWork?.() && !confirm('Leave without saving your changes?')) {
    history.pushState({fromList: true}, '', viewing);
    return;
  }
  // marks the entry as one that back leads to the list from
  if (hash && !viewing && !history.state && routed) history.replaceState({fromList: true}, '');
  viewing = hash;
  titles?.disconnect();
  frame?.remove();  // its sound stops with it
  frame = null;
  $('view').hidden = !hash;
  $('home').inert = !!hash;
  document.body.classList.toggle('viewing', !!hash);
  if (!hash) {
    document.title = TITLE;
    load();
    return;
  }
  // a new frame each time: changing the address of one would add to the browser's history
  frame = document.createElement('iframe');
  frame.title = hash === '#new' ? 'New karaoke' : 'Song';
  frame.allow = 'autoplay; fullscreen; screen-wake-lock';
  frame.onload = () => { sayTitle(); frame.contentWindow.focus(); };
  frame.src = address(hash);
  $('view').append(frame);
}
function goBack() {
  if (history.state?.fromList) return history.back();
  history.replaceState(null, '', location.pathname + location.search);  // opened directly: there is no list behind
  route();
}
$('back').onclick = goBack;
let routed = false;
addEventListener('hashchange', route);
route();
routed = true;

onKey(load);
onfocus = load;
document.onvisibilitychange = () => { if (!document.hidden) load(); };
load();
