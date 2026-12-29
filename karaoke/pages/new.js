const f = $('f'), el = n => f.elements[n], status = $('status');

// ------------------------------------------------- the lyric finder
// It only replaces what it filled in itself: typing makes a field yours.
const list = $('matches'), msg = $('found');
const FOUND = ['title', 'artist', 'lyrics'];
let matches = [], asked = 0, own = '';
const swap = $('swap');  // offered when nothing but the order in one text says which is the artist
FOUND.forEach(n => el(n).addEventListener('input', () => {
  delete el(n).dataset.auto;
  if (n !== 'lyrics') swap.hidden = true;
}));
const fill = (n, v) => { const i = el(n); if (v && (!i.value || i.dataset.auto)) { i.value = v; i.dataset.auto = 1; } };
// a match also names the artist, where the file did not; what was typed stays
const use = m => { el('lyrics').value = m.lyrics; el('lyrics').dataset.auto = 1; fill('artist', m.artist); };
const time = s => s ? Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0') : '?';
// nothing the search may fill can be typed in meanwhile; only the latest search ends the wait
function busy(on) {
  FOUND.forEach(k => { el(k).inert = on; });
  $('spin').hidden = !on;
  swap.disabled = on;
}
async function find() {
  const n = ++asked;
  busy(true);
  try { await search(n); } finally { if (n === asked) busy(false); }
}
// The song's tags and length, read here so that the search does not have to upload it
let read = {};
async function readSong(file) {
  if (read.file !== file) {
    read = {file, info: import('./music-metadata.js')
      .then(m => m.parseBlob(file, {duration: true, skipCovers: true}))
      .then(m => ({tag_artist: m.common.artist, tag_title: m.common.title, duration: m.format.duration}))
      .catch(() => ({}))};  // an unreadable file still has a name to search by
  }
  return {filename: file.name, ...await read.info};
}
async function search(n) {
  const fd = new FormData(), file = el('audio').files[0];
  for (const k of ['title', 'artist']) if (!el(k).dataset.auto) fd.append(k, el(k).value);
  list.hidden = true;
  msg.textContent = '';
  if (file) for (const [k, v] of Object.entries(await readSong(file))) if (v) fd.append(k, v);
  if (n !== asked) return;
  let r, j;
  try {
    r = await fetch('lyrics/search', {method: 'POST', body: fd, headers: headers()});
    j = await r.json();
  } catch (e) {
    if (n === asked) msg.textContent = 'Lyric search failed: ' + e.message;
    return;
  }
  if (n !== asked) return;
  askForKey(r.status === 401);
  if (!r.ok) { msg.textContent = 'Lyric search failed: ' + (j.detail || r.status); return; }
  fill('title', j.title);
  fill('artist', j.artist);
  if (j.guessed) swap.hidden = false;
  matches = j.matches;
  if (!matches.length) {
    msg.textContent = j.title ? 'No lyrics found.' : 'No title to search for.';
    return;
  }
  const lyrics = el('lyrics');
  // a match that is not certainly this recording is left for the uploader to pick
  if (lyrics.dataset.auto && !matches[0].exact) { lyrics.value = ''; delete lyrics.dataset.auto; }
  const keep = lyrics.value && !lyrics.dataset.auto;
  own = keep ? lyrics.value : '';
  const take = !keep && matches[0].exact;
  list.replaceChildren(...(keep ? [row(-1, 'Your lyrics (kept)', true)] : []), ...matches.map((m, i) =>
    row(i, m.artist + ' - ' + m.title + ' (' + time(m.duration) + (m.album ? ', ' + m.album : '') + ')', take && !i)));
  if (take) use(matches[0]);
  list.hidden = take && matches.length === 1;
}
// no form owns the radio buttons, so they are not sent with the job
function row(i, text, checked) {
  const l = document.createElement('label'), r = document.createElement('input');
  r.type = 'radio';
  r.name = 'match';
  r.value = i;
  r.checked = checked;
  r.setAttribute('form', 'none');
  l.append(r, text);
  return l;
}
list.onchange = e => {
  const m = matches[e.target.value];
  if (m) use(m);
  else { el('lyrics').value = own; delete el('lyrics').dataset.auto; }
};
$('find').onclick = find;
// the two swapped count as typed: they are searched for as they are, and the button stays to swap back
swap.onclick = () => {
  const title = el('title'), artist = el('artist'), lyrics = el('lyrics');
  [title.value, artist.value] = [artist.value, title.value];
  delete title.dataset.auto;
  delete artist.dataset.auto;
  if (lyrics.dataset.auto) { lyrics.value = ''; delete lyrics.dataset.auto; }  // they were the other order's
  find();
};

// ------------------------------------------------- the song
el('audio').onchange = () => {
  $('songname').textContent = el('audio').files[0]?.name || 'Choose a song';
  swap.hidden = true;
  FOUND.forEach(k => { if (el(k).dataset.auto) { el(k).value = ''; delete el(k).dataset.auto; } });
  if (el('audio').files[0]) find();
};
// anywhere on the page: a file dropped beside the box would otherwise replace the page
const files = e => e.dataTransfer.types.includes('Files');
document.ondragover = e => { if (files(e)) { e.preventDefault(); $('drop').classList.add('over'); } };
document.ondragleave = e => { if (!e.relatedTarget) $('drop').classList.remove('over'); };
document.ondrop = e => {
  if (!files(e)) return;
  e.preventDefault();
  $('drop').classList.remove('over');
  const one = new DataTransfer();
  one.items.add(e.dataTransfer.files[0]);
  el('audio').files = one.files;
  el('audio').onchange();
};

// ------------------------------------------------- the background
const bg = el('background');
function showBackground() {  // the thumbnails show the choices; this, an image of one's own
  const file = bg.files[0];
  if ($('bgimg').src.startsWith('blob:')) URL.revokeObjectURL($('bgimg').src);
  if (file) $('bgimg').src = URL.createObjectURL(file);
  else $('bgimg').removeAttribute('src');
  $('bgname').textContent = file ? file.name : '';
  $('bgimg').hidden = $('bgname').hidden = $('bgreset').hidden = !file;
}
const backdrops = [...$('backdrops').querySelectorAll('input')];
bg.onchange = () => {
  if (bg.files.length) for (const radio of backdrops) radio.checked = false;
  else if (!backdrops.some(radio => radio.checked)) backdrops[0].checked = true;
  showBackground();
};
for (const radio of backdrops) radio.onchange = () => { bg.value = ''; showBackground(); };
$('bgreset').onclick = () => { bg.value = ''; backdrops[0].checked = true; showBackground(); bg.focus(); };
showBackground();  // a browser may bring the choice back with the page

// ------------------------------------------------- leaving
const framed = parent !== window;  // opened over the list, which then has the way back
if (framed) document.querySelector('header a').hidden = true;
let sent = false;
// asked by the list before it closes the form
function unsavedWork() { return !sent && !!(el('audio').files.length || el('lyrics').value.trim()); }

// ------------------------------------------------- sending it
// XMLHttpRequest, because fetch cannot say how much of an upload has gone
f.onsubmit = e => {
  e.preventDefault();
  const fd = new FormData(f), x = new XMLHttpRequest();
  if (!bg.files.length) fd.delete('background');
  const failed = why => { status.textContent = 'Error: ' + why; $('make').disabled = false; };
  x.open('POST', 'jobs');
  for (const [name, value] of Object.entries(headers())) x.setRequestHeader(name, value);
  x.upload.onprogress = p => {
    if (p.lengthComputable) status.textContent = 'Uploading… ' + Math.floor(100 * p.loaded / p.total) + ' %';
  };
  x.onerror = () => failed('could not reach the server');
  x.onload = () => {
    askForKey(x.status === 401);
    if (x.status === 202) {
      sent = true;
      if (framed) parent.goBack();
      else location.assign('./');
      return;
    }
    let why = x.status;
    try { why = JSON.parse(x.responseText).detail || why; } catch { /* not from the app */ }
    failed(why);
  };
  $('make').disabled = true;
  status.textContent = 'Uploading…';
  x.send(fd);
};
// ask for the key before anything is typed, if it is missing or wrong
async function checkKey() {
  try { askForKey((await fetch('jobs', {headers: headers()})).status === 401); } catch { /* submitting will say */ }
}
onKey(async () => { await checkKey(); status.textContent = ''; });
checkKey();
