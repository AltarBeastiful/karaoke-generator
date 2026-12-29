// The player page: the video's picture with its lyrics, run-up bars and break bar, and an edit mode that
// lists every line and moves word starts and ends.
// the page carries its settings as JSON: URLs, what is on screen when (lines, their run-up bars, break bars),
// the run-up bar's figures, fades, the gap between words
const config = page => JSON.parse(page.getElementById('config').textContent);
const C = config(document);
const STEP = 0.05;  // one nudge
const FINE = 0.01;  // one nudge with Alt held
const SKIP = 2;     // seconds the left and right arrows go back or forward
const ZOOMS = [30, 16, 8, 4, 2, 1];  // the seconds of the song the timeline can show
const STICK = 10;   // a dragged word holds at a neighbour until pulled this many px into it
const SLOP = 6;     // a press on the timeline that moves no further than this many px is a click
const EDGE = 24;    // a word dragged to within this many px of the timeline's end scrolls it
const FAR = 0.5;  // a re-time that moved a start by more than this is counted apart, to be checked
const GAP = C.gap;  // nudged words stay this far apart
const LEAD = 1;     // a replay starts this long before the line
const HEARD = 0.5;  // a mark made while the song plays is of the word sung this long before, in the listener's seconds
const CORRECTION = 'karaoke.correction';  // where the browser keeps the value set on the page
const WAVE = 'karaoke.wave';  // and whether the sound wave is hidden
const HIDDEN_ROWS = 'karaoke.hidden-rows';  // and which versions the timeline is not to show
const VOCALS = 'karaoke.vocals';  // and how loud the vocals are in the sing-along player, 0 to 100, for every song
const BACKING = 'karaoke.backing';  // and the backing vocals, where they are apart from the lead: VOCALS is then the lead's
const KEYS = 6;     // the key goes this many semitones down or up from the original
// the earlier versions a re-time's result is compared with, in the order their rows go down the timeline
const EARLIER = {mine: 'Mine', saved: 'Saved'};
// and all those a line can be switched between, in the order its button goes through them
const VERSIONS = {retimed: 'Re-timed', ...EARLIER};
const $ = id => document.getElementById(id);
// a phone, or a window as narrow as one; player.css has the same query
const docked = matchMedia('(max-width:700px),(pointer:coarse)');
// the buttons that then lie at the bottom of the screen, in this order, and under Save how it is going
const DOCK = ['play', 'tap', 'tap-line', 'move-here', 'line-earlier', 'line-later', 'replay', 'pin', 'undo', 'save', 'mark-word', 'next', 'status'];
// and those of the panel and the timeline that a phone keeps among its tools
const TUCKED = ['vocals', 'wave-switch', 'speeds'];

// What the lyrics, the timeline and the keys know of whatever plays the song, so that another player can take
// its place: time (seconds, settable), heard (the time of what is coming out of the speaker, which the lyrics are
// drawn at), paused, rate (settable), play(), pause(), on(event, listener) for
// 'play', 'pause' and 'emptied', load(url), and top, where its control starts on the screen.
function audioPlayer(au) {
  au.preservesPitch = true;
  const play = () => { au.play().catch(() => {}); };  // refused or cut short, it stays paused
  return {
    get time() { return au.currentTime; },
    set time(t) { au.currentTime = t; },
    get heard() { return au.currentTime; },
    get paused() { return au.paused; },
    get rate() { return au.playbackRate; },
    set rate(r) { au.playbackRate = au.defaultPlaybackRate = r; },
    play,
    pause: () => au.pause(),
    on: (event, listener) => au.addEventListener(event, listener),
    // put the track in the player, keeping the place in the song and whether it is playing
    load(url) {
      if (au.getAttribute('src') === url) return;
      const t = au.currentTime, playing = !au.paused;
      au.src = url;
      au.currentTime = t;
      if (playing) play();
    },
    get top() { return au.getBoundingClientRect().top; },
  };
}

// The sing-along player's sound: the instrumental and the vocals (or the lead and the backing vocals), each with
// its own loudness. Two audio elements cannot be kept in step, so the tracks are decoded whole and started on the one clock of Web Audio.
// It has the interface of audioPlayer() but for load(), which takes the tracks. Its rate is always 1.
// A pitch shifter on them together gives it `key`, in semitones from the original song.
function trackPlayer() {
  const context = new AudioContext();
  // sources -> mix -> pitch shifter -> output -> speakers; the vocals go through their own gain first. `output`
  // is what is heard.
  const mix = context.createGain(), vocalGain = context.createGain(), output = context.createGain();
  const backingGain = context.createGain();
  vocalGain.connect(mix);
  backingGain.connect(mix);
  mix.connect(output);
  output.connect(context.destination);
  // on an iPhone, Web Audio is otherwise silenced by the ringer switch
  if (navigator.audioSession) navigator.audioSession.type = 'playback';
  let shifter = null;  // once it is in the graph
  let latency = 0;     // and how many seconds later than without it the sound then comes out
  let key = 0;
  const shift = () => shifter?.schedule({active: true, semitones: key});
  // Put the pitch shifter between mix and output, to stay there at every key, so that the lyrics are always as
  // late as the sound. Where it cannot run (a page neither HTTPS nor localhost has no audio worklets) the song
  // still plays, in its own key.
  async function addShifter() {
    const {default: SignalsmithStretch} = await import('../../signalsmith-stretch.mjs');
    const node = await SignalsmithStretch(context, {numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2]});
    const delay = await node.latency();
    // silence that is always there: without an input the shifter would not let out the last of the sound
    const silence = context.createConstantSource();
    silence.offset.value = 0;
    silence.connect(mix);
    silence.start();
    mix.disconnect(output);
    mix.connect(node);
    node.connect(output);
    shifter = node;
    latency = delay;
    shift();
  }
  const shifting = addShifter().catch(e => console.error(e));
  const listeners = {play: [], pause: [], emptied: []};
  // later, as a media element's events are
  const emit = event => queueMicrotask(() => listeners[event].forEach(listener => listener()));
  let urls = [];       // the instrumental's address and the vocals'
  let buffers = null;  // and the two decoded, once both have arrived
  let sources = [];    // what is sounding
  let offset = 0;      // the place in the song while nothing sounds, or where the sources were started
  let startedAt = 0;   // and when, on the context's clock
  let playing = false, failed = false;
  let asked = 0;       // the load whose answer counts

  const duration = () => buffers ? Math.max(...buffers.map(b => b.duration)) : 0;
  const position = () => sources.length ? Math.min(offset + Math.max(0, context.currentTime - startedAt), duration()) : offset;

  function stopSources() {
    offset = position();
    for (const source of sources) {
      source.onended = null;
      source.stop();
    }
    sources = [];
  }

  // start all at one moment, from the same place
  function start() {
    startedAt = context.currentTime + 0.02;
    sources = buffers.map((buffer, i) => {
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect([mix, vocalGain, backingGain][i]);
      source.start(startedAt, Math.min(offset, buffer.duration));
      return source;
    });
    sources[buffers.findIndex(b => b.duration === duration())].onended = () => {  // the longer one: the song is over
      stopSources();
      offset = duration();
      playing = false;
      emit('pause');
    };
  }

  async function fetchTracks() {
    const mine = ++asked;
    failed = false;
    try {
      const decoded = await Promise.all(urls.map(async url => {
        const r = await fetch(url);
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return context.decodeAudioData(await r.arrayBuffer());
      }));
      await shifting;  // or the song could start without it
      if (mine !== asked) return;
      buffers = decoded;
      offset = Math.min(offset, duration());
      if (playing) start();
    } catch (e) {
      if (mine !== asked) return;
      console.error(e);
      failed = true;
      playing = false;
      emit('pause');
    }
  }

  return {
    get time() { return position(); },
    // never before where playing started: nothing earlier is to be heard
    get heard() { return sources.length ? Math.max(offset, position() - latency) : offset; },
    set time(t) {
      const sounding = sources.length;
      stopSources();
      offset = Math.max(0, buffers ? Math.min(t, duration()) : t);
      if (sounding) start();
    },
    get paused() { return !playing; },
    get rate() { return 1; },
    set rate(r) {},
    play() {
      context.resume().catch(() => {});  // it starts suspended, until asked for by a person
      if (playing) return;
      playing = true;
      if (failed) fetchTracks();
      else if (buffers) {
        if (offset >= duration()) offset = 0;  // from the start again
        start();
      }
      emit('play');
    },
    pause() {
      if (!playing) return;
      stopSources();
      playing = false;
      emit('pause');
    },
    on: (event, listener) => listeners[event].push(listener),
    // fetch the tracks, keeping the place in the song and whether it is playing
    load(...tracks) {
      if (tracks.join() === urls.join()) return;
      stopSources();
      urls = tracks;
      buffers = null;
      emit('emptied');
      fetchTracks();
    },
    get top() { return $('sing').getBoundingClientRect().top; },
    set vocalVolume(volume) { vocalGain.gain.value = volume; },  // 0 to 1
    set backingVolume(volume) { backingGain.gain.value = volume; },
    get key() { return key; },
    set key(semitones) {
      key = semitones;
      shift();
    },
    shifting,  // settled when it is known whether the key can be changed
    get shifts() { return !!shifter; },
    get duration() { return duration(); },  // 0 until the tracks are there
    get failed() { return failed; },
    output,
  };
}

// Edit mode plays with the only audio element: two, one per stem, cannot be kept in step, and putting them back
// is heard as stutter. So it plays the two already mixed, and changes track to drop the vocals.
const editPlayer = audioPlayer($('au'));
const singPlayer = trackPlayer();  // the sing-along player's

// The one in use, which the rest of the page talks to.
let current = singPlayer;
const player = {
  get time() { return current.time; },
  set time(t) { current.time = t; },
  get heard() { return current.heard; },
  get paused() { return current.paused; },
  get rate() { return current.rate; },
  set rate(r) { current.rate = r; },
  play: () => current.play(),
  pause: () => current.pause(),
  on(event, listener) {
    editPlayer.on(event, listener);
    singPlayer.on(event, listener);
  },
  get top() { return current.top; },
  // hand over to the other, at the same place in the song and still playing if it was
  use(next) {
    if (next === current) return;
    const t = current.time, playing = !current.paused;
    current.pause();
    current = next;
    next.time = t;
    if (playing) next.play();
  },
};

let doc;              // the timing document: edited in place and sent back whole
let lines = [];       // per line, its words as below
let words = [];       // {data: the doc's word, line, saved: fields() as last saved, span: preview, button: editor, fill: its text there}
                      // A word added by new lyrics has no `saved` until a save.
                      // `marked` and `kept`: see "The marks" below.
const slots = document.querySelectorAll('.l');  // the four line positions, top to bottom
const runUps = document.querySelectorAll('.r');  // the run-up bar of each
let flagged = new Set();  // keys of the words on the server's review list
let selected = null;
let pick = null;     // a stretch of words selected together: from `from` to `to`, while `to` is the selected word
let sungLine = -1;   // the line the list last followed the song to
let history = [];     // unsaved edits, each a list of [word, its editable fields before the edit, was it as saved]
const unwritten = new Map();  // marks set by hand that the server does not have yet: per word, set or taken back
let writing = Promise.resolve();  // the requests that store them, one at a time
let saveSent = writing;           // done once the last save that changed the words' places had arrived
let setWhileSaving = null;        // while a save is on its way: the marks set by hand since it was asked for
let inRender = [];    // those the render under way was saved with, to take back if it fails
let vocals = true, speed = 1;  // edit mode's sound; the sing-along player has its own, at full speed
let correction = 0.1;  // reaction time: a tap counts as this much earlier, in the listener's seconds
let saving = false, rendering = false, renderFailed = false;
// the key as the server has it, and the one the video is in
let savedKey = C.key, videoKey = C.videoKey;
// the same of whether the backing vocals are in the video, and whether they are apart from the lead at all
let backing = C.backing, savedBacking = C.backing, videoBacking = C.videoBacking;
let split = C.split, splitting = false;
let retiming = null;  // the run under way, or the last one: one of RUNS
let aligning = false; // words are being aligned again, or the marked ones fixed: nothing is edited until the result is in
let serverLines = [];     // the lines of the server's document, which the preview shows while these differ
let lastSavedLines = [];  // the lines as last saved: these, except after a failed render
let savedLayout = ''; // and how they and their sections divided the words
let stale = false;    // the last save could not bring the page's ends and bars up to date
let zoom = docked.matches ? 2 : 4;  // seconds the timeline shows: fewer on a phone's short one
let viewFrom = 0;     // the moment at its left edge
let viewOf = null;    // the word it was last centred for
let viewEdge = null;  // and where the edge being worked on was then
let follow = true;    // whether the view goes with the playhead: not once it has been scrolled by hand
let held = false;     // the play about to start is an edit's replay, which leaves the view on the word
const fingers = new Map();  // the pointers pressed on the timeline's track, each at its latest x
let press = null;     // the one that may yet click or scroll
let pinch = null;     // how far apart the two were at the last zoom step
let wheeled = 0;      // how far the wheel has turned towards the next zoom step
let anchor = 'start';  // the edge of that word being worked on, kept in sight
let drag = null;      // an edge of it being dragged, or a whole word
let showWave = true;  // the sound wave of the vocals, behind the blocks
let peaks = null;     // its outline, a value per 10 ms
let waveAsked = null;  // the request for it whose answer counts
const waveTitle = $('wave-switch').title;

const hiddenRows = new Set();  // versions turned off in the settings

const ms = x => Math.round(x * 1000) / 1000;

// What an edit changes, and what of it is saved. Every edit may change a word's start, flags and checked. Its end
// is apart: the server recalculates ends, and takes one that differs from its own for set by hand. So each word has
// `serverEnd`, the end as the server has it: any other end here was set on this page and is not saved yet.
const editable = w => ({start: w.data.start, flags: w.data.flags, checked: w.data.checked, seen: w.data.seen});
const editableWithEnd = w => ({...editable(w), end: w.data.end, end_set: w.data.end_set});  // for a change of end
const fields = w => ({...editable(w), end_set: w.data.end_set});  // what `saved` keeps
const endUnsaved = w => w.data.end !== w.serverEnd;
// The end as last saved: the server's, except after a failed render, when `savedEnd` has the one from before the save.
const savedEnd = w => w.savedEnd ?? w.serverEnd;
// whether a word with these fields is on the server's review list, or flagged here by an edit not yet saved. After
// a failed render the server's list is ahead of what was last saved: `savedListed` has a word's place on it.
// A word aligned again has `wasListed`, its place on the list as saved: `flagged` then holds the result's list.
const listed = w => (w.wasListed === undefined && w.savedListed) || flagged.has(w.key);
const flaggedAs = (w, {checked, seen, flags}, on = listed(w)) => !checked && !seen && (on || !!flags?.length);
const flaggedSaved = w => flaggedAs(w, w.saved, w.wasListed ?? listed(w));
const isFlagged = w => flaggedAs(w, w.data);
const toCheck = w => w.marked || isFlagged(w);  // what Next to check goes through
// a person has placed or confirmed its start on purpose: the word's "checked" field
const isPinned = w => !!w.data.checked;
// an unsaved change: the word's timing, or whether it was confirmed as right, is not what was last saved
const differs = (w, data = w.data) => !w.saved || data.start !== w.saved.start || data.end !== savedEnd(w)
  || !!data.checked !== !!w.saved.checked || flaggedAs(w, data) !== flaggedSaved(w);
// the words that were saved and are no longer among the lyrics
function removedWords() {
  const here = new Set(words);
  return lastSavedLines.flat().filter(w => !here.has(w));
}
// how many words each line has, and where the sections start
const layout = d => d.lines.map((l, i) => (i && l.section !== d.lines[i - 1].section ? '|' : '') + l.words.length).join();
const relaid = () => !!doc && layout(doc) !== savedLayout;  // no doc: the page is still loading
const dirty = () => words.some(w => differs(w)) || !!removedWords().length || relaid();
// a word put back is as it was saved in all that is sent, too
function settle() {
  for (const w of words) if (!differs(w)) Object.assign(w.data, w.saved);
}
// Put an edit, just made, on the undo history: its words with their fields as they were before it.
// A word it has moved or pinned by hand has been dealt with and loses its mark, which undo gives back, unless
// `clears` is false. One only pushed out of the way keeps it. `byHand` is the words a person placed with it, as
// against those it pushed aside. `apart`: its words have not changed together (see entries).
function remember(changes, {clears = true, byHand, apart} = {}) {
  const dealtWith = changes.filter(([w, before]) => clears && w.marked && (isPinned(w) && !before.checked
    || w.data.start !== before.start && !w.data.flags?.includes('pushed'))).map(([w]) => w);
  for (const w of dealtWith) w.marked = false;
  const action = Object.assign(changes.map(([w, before]) => [w, before, !differs(w, {...w.data, ...before})]),
                               {unmarked: dealtWith, apart});
  // per word placed, each of its times that the edit set
  if (byHand) action.byHand = new Map(changes.filter(([w]) => byHand.includes(w)).map(([w, before]) => [w, {
    start: w.data.start !== before.start ? w.data.start : undefined,
    end: 'end' in before && w.data.end !== before.end ? w.data.end : undefined}]));
  history.push(action);
}
// The times of `w` that are still where a person put them, and not as saved there: {start, end}, either of them
// absent, or nothing. A re-time or a switch of version that has moved a word since leaves it out. An end set by
// hand does not count on a word pushed since, whose start is made up.
function timesByHand(w) {
  const times = {};
  for (const action of history) {
    const at = action.byHand?.get(w);
    if (!at) continue;
    if (at.start === w.data.start && at.start !== w.saved?.start) times.start = at.start;
    if (at.end === w.data.end && at.end !== savedEnd(w) && !w.data.flags?.includes('pushed')) times.end = at.end;
  }
  if (Object.keys(times).length) return times;
}
// the words not pinned that have such a time
const movedByHand = () => words.filter(w => !isPinned(w) && timesByHand(w));
// The stored timing records the hand edits of earlier saves: an end set by hand says so ("end_set"), and the change
// record of each save lists the words a person gave another start ("words"), those merely pushed aside apart
// ("pushed"), and those whose start aligning or fixing replaced ("replaced"). The last record of a word counts.
function noteSavedByHand(stored) {
  const places = new Set();
  for (const c of (stored.changes || []).filter(c => c.by === 'user')) {
    for (const i of c.words || []) c.pushed?.includes(i) ? places.delete(i) : places.add(i);
    for (const i of c.replaced || []) places.delete(i);
  }
  const theirs = stored.lines.flatMap(l => l.words);
  // only of a word the stored timing has where this page does: its lyrics may have been changed elsewhere
  for (const w of words) if (theirs[w.serverAt]?.text === w.data.text) w.savedByHand = places.has(w.serverAt);
}
// What Pin my edits pins and Align again warns of: the words not pinned that a person has ever moved by hand,
// saved or not, and that still has a time they gave it. The start and end of a word pushed since are made up.
const editedByHand = () => words.filter(w => !isPinned(w) && (timesByHand(w)
  || !w.data.flags?.includes('pushed') && (w.data.end_set || w.savedByHand && w.data.start === w.saved?.start)));
// A page reloaded during a re-time has lost its history, but the result holds what was sent: the moves by hand
// among it are kept aside, each with the word's place in the document sent.
const byHandKey = () => 'karaoke.by-hand.' + C.job;
function keepByHand() {
  const moved = movedByHand().map(w => [w.i, timesByHand(w)]);
  try { sessionStorage.setItem(byHandKey(), JSON.stringify(moved)); } catch (e) {}  // storage may be turned off
}
function keptByHand() {
  try { return new Map(JSON.parse(sessionStorage.getItem(byHandKey()))); } catch (e) { return new Map(); }
}
// undo: put back a word's fields as they were before an edit
function restore(w, fields) {
  Object.assign(w.data, fields);
  // only an end set by hand is ours to keep: the server may have recalculated any other since. A word aligned
  // again and not saved has `alignedEnd`, the end that gave it
  if (!w.data.end_set) w.data.end = w.alignedEnd ?? w.serverEnd;
}
// the server's end for a word: taken unless one was set here since the last save
function adoptServerEnd(w, end) {
  if (!endUnsaved(w)) w.data.end = end;
  w.serverEnd = end;
}
// what a save is about to send, and the note that it arrived
function sending() {
  marksIntoDoc();
  return {rows: lines, layout: layout(doc), unwritten: new Map(unwritten),
          words: new Map(words.map(w => [w, {fields: fields(w), end: w.data.end, marked: w.marked}]))};
}
function markSaved(sent) {
  for (const w of serverLines.flat()) w.serverAt = undefined;  // the server no longer has those removed
  // the document carried these: only what was set since it went out is still to be written
  for (const [w, on] of sent.unwritten) if (unwritten.get(w) === on) unwritten.delete(w);
  [...sent.words].forEach(([w, {fields, end, marked}], i) => {
    Object.assign(w, {saved: fields, serverEnd: end, serverAt: i, kept: setWhileSaving?.get(w) ?? unwritten.get(w) ?? marked,
                      savedEnd: undefined, savedListed: undefined, wasListed: undefined, alignedEnd: undefined});
  });
  serverLines = lastSavedLines = sent.rows;
  savedLayout = sent.layout;
  writeAgain(setWhileSaving);
}

const flagKeys = d => new Set((d.review || []).map(r => r.line + ':' + r.word));

async function getJSON(url, options) {
  const r = await fetch(url, {cache: 'no-store', ...options});
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {  // `refused`: see storeMarks
    throw Object.assign(new Error(body.detail || 'HTTP ' + r.status), {status: r.status, refused: body.refused});
  }
  return body;
}

// a word keeps its object, and its button and preview text, when the document is aligned again and when that is undone
function place(w, line, at) {
  Object.assign(w, {line, key: line + ':' + at, i: words.length});
  words.push(w);
}

function newWord(data) {
  const w = {data, marked: !!data.marked, kept: !!data.marked,
             span: document.createElement('span'), button: document.createElement('button')};
  w.span.textContent = data.text;
  w.fill = w.button.appendChild(document.createElement('span'));
  w.fill.className = 'fill';
  w.fill.textContent = data.text;
  w.button.onclick = e => e.shiftKey && selected && !aligning ? markStretch(selected, w)
    : (e.ctrlKey || e.metaKey) && selected ? extend(w) : select(w);
  w.button.ondblclick = () => playFrom(w.data.start);
  return w;
}

function build() {
  words = [];
  lines = doc.lines.map((l, li) => l.words.map((data, wi) => {
    const w = newWord(data);
    place(w, li, wi);
    Object.assign(w, {saved: fields(w), serverEnd: data.end, serverAt: w.i});
    return w;
  }));
  noteSavedByHand(doc);
  serverLines = lastSavedLines = lines;
  savedLayout = layout(doc);
  layOut();
}

// list the lines, section by section
function layOut() {
  let section, box;
  $('lines').replaceChildren();
  doc.lines.forEach((l, li) => {
    if (l.section !== section || !box) {
      section = l.section;
      box = $('lines').appendChild(document.createElement('section'));
    }
    // the words in a box of their own: what compares versions stands beside them
    const lyric = box.appendChild(document.createElement('div'));
    lyric.className = 'lyric';
    const row = lyric.appendChild(document.createElement('div'));
    row.className = 'line';
    row.append(...lines[li].map(w => w.button));
  });
  if (selected && !words.includes(selected)) {  // its word is not in these lyrics
    selected = null;
    $('selected').textContent = 'Select a word to fix its timing.';
  }
  viewOf = null;
  sungLine = -1;
}

// the whole document and each word's place in it, to go back to
const snapshot = () => ({doc, flagged, lines, words, places: [...new Set([...words, ...lastSavedLines.flat()])].map(
  w => [w, {data: w.data, line: w.line, key: w.key, i: w.i, alignedEnd: w.alignedEnd, wasListed: w.wasListed}])});
function goBack(was) {
  ({doc, flagged, lines, words} = was);
  for (const [w, place] of was.places) Object.assign(w, place);
  doc.realigned = true;  // still: the server must not take the ends the aligner gave for set by hand
  layOut();
}

// What the last re-time not yet saved leaves to compare: per word of its result, the word as `retimed` (as the run
// left it), `mine` (just before the run) and `saved` (as last saved), each with the fields of editableWithEnd, or null
// where there is no such version: a new word has neither earlier one, and a page reloaded during the run has no
// `mine`. It is kept on the re-time's action on the history, so undo, discard and save drop it with that.
const versionsSinceRetime = () => history.findLast(action => action.versions)?.versions;

// What a word is like in `version`, given its entry in the comparison. A word new to the lyrics has only its
// re-timed self. One that started elsewhere than the run put it is pinned, to stay there at the next re-time.
function inVersion(entry, version) {
  const at = entry[version] ?? entry.retimed;
  return at.start === entry.retimed.start ? at : {...at, checked: true, flags: []};
}

// whether a person would see no difference between these two sets of fields of a word
const alike = (w, a, b) => a.start === b.start && a.end === b.end && !!a.checked === !!b.checked
  && flaggedAs(w, a) === flaggedAs(w, b);

// The versions a line can be switched between, each unlike those before it, and the one it is on: the one its
// words are like, else the one it was last switched to.
function lineVersions(line, versions) {
  const of = (w, version) => inVersion(versions.get(w), version);
  const same = (a, b) => line.every(w => alike(w, of(w, a), of(w, b)));
  const offered = [];
  for (const version of Object.keys(VERSIONS)) {
    if (!offered.some(other => same(other, version))) offered.push(version);
  }
  const chosen = history.findLast(a => a.switched?.of === versions && a.switched.words.has(line[0]))?.switched.to;
  const last = offered.find(version => same(version, chosen ?? 'retimed')) ?? 'retimed';
  const like = test => offered.filter(version => line.every(w => test(w, of(w, version))));
  let found = like((w, at) => alike(w, w.data, at));
  if (!found.length) found = like((w, at) => w.data.start === at.start && w.data.end === at.end);
  return {offered, on: found.includes(last) || !found.length ? last : found[0]};
}

// What pressing a line's button does: the next version it can be switched to, and the words that then take it,
// its own and, as for a revert, the lines of those they would collide with. Undefined if it can go to none.
function nextSwitch(line, {offered, on}, versions) {
  const from = offered.indexOf(on);
  for (let k = 1; k < offered.length; k++) {
    const version = offered[(from + k) % offered.length];
    const place = w => {
      const at = inVersion(versions.get(w), version);
      return {start: at.start, end: at.end, byHand: at.end_set};
    };
    // only the version's own spacing may be closer than GAP
    const saved = w => versions.get(w)[version] && place(w);
    const {back, fits} = broughtBack(line, lines, place, saved);
    if (fits) return {version, back};
  }
}

function switchLine(line) {
  if (drag || aligning) return;  // one edit at a time
  const versions = versionsSinceRetime();
  const next = nextSwitch(line, lineVersions(line, versions), versions);
  if (!next) return;
  const changes = [], alignedEnds = new Map();
  const home = new Set();  // words it puts back as the run left them: their switches leave no trace
  const held = new Set();  // words marked now, or when switched away: the mark comes back with them
  const replaced = [];     // words whose edit made since the run goes: they are like no version
  // Fix marked took the mark off the words it moved: one switched away from where it put it has its mark again
  const lent = new Set(), newlyMarked = [];
  for (const w of next.back) {
    const to = inVersion(versions.get(w), next.version);
    if (alike(w, w.data, to) && !!w.data.end_set === !!to.end_set) continue;
    if (!Object.keys(VERSIONS).some(version => alike(w, w.data, inVersion(versions.get(w), version)))) replaced.push(w);
    const last = history.findLast(action => action.some(([other]) => other === w));
    const before = last?.switched?.of === versions ? last.switched : null;
    if (w.marked && !before?.lent.has(w) || before?.held.has(w)) held.add(w);
    const run = versions.get(w).retimed;
    if (alike(w, to, run) && !!to.end_set === !!run.end_set) home.add(w);
    else if (versions.fixed?.has(w)) {
      lent.add(w);
      if (!w.marked) newlyMarked.push(w);
    }
    changes.push([w, editableWithEnd(w)]);
    alignedEnds.set(w, w.alignedEnd);
    Object.assign(w.data, to);
    w.alignedEnd = to.end;  // so that undoing a later edit comes back to this end
  }
  remember(changes);
  for (const w of held) if (home.has(w)) w.marked = true;
  for (const w of lent) w.marked = true;
  Object.assign(history.at(-1), {alignedEnds, replaced: replaced.length > 0, newlyMarked,
                                 switched: {of: versions, to: next.version, words: new Set(next.back), home, held, lent}});
  if (replaced.length) {
    say(`Replaced your edit of ${replaced.map(w => w.data.text).join(', ')}. Undo brings it back.`);
  }
  show();
}

// each changed line's button: the version it is on, and what else pressing it would move
function drawVersions() {
  const versions = versionsSinceRetime();
  [...$('lines').querySelectorAll('.lyric')].forEach((lyric, i) => {
    const line = lines[i];
    const found = versions && lineVersions(line, versions);
    const changed = found?.offered.length > 1;
    lyric.classList.toggle('v', changed);
    let button = lyric.querySelector('.version'), note = lyric.querySelector('.also');
    if (!changed) {
      button?.remove();
      note?.remove();
      return;
    }
    if (!button) {
      button = lyric.appendChild(Object.assign(document.createElement('button'), {className: 'version'}));
      button.onclick = () => switchLine(lines[i]);
      note = lyric.appendChild(Object.assign(document.createElement('small'), {className: 'also', id: 'version-also-' + i}));
      button.setAttribute('aria-describedby', note.id);
    }
    const next = nextSwitch(line, found, versions);
    button.textContent = VERSIONS[found.on];
    button.dataset.version = found.on;
    button.ariaLabel = `Line ${i + 1}: ${VERSIONS[found.on]}` + (next ? `. Switch to ${VERSIONS[next.version]}` : '');
    button.disabled = !!drag || aligning || !next;
    button.classList.toggle('waiting', aligning && !!next);
    button.title = aligning && next ? whyWaiting() : next ? '' : 'Cannot switch: too close to the new words';
    const also = next?.back.filter(w => !line.includes(w)
      && !alike(w, w.data, inVersion(versions.get(w), next.version))) ?? [];
    note.textContent = !next ? 'Cannot switch: too close to the new words'
      : also.length ? 'Also switches ' + also.map(w => w.data.text).join(', ') : '';
  });
}

// Take a document aligned again as one edit of the whole. It is on the history as the words it changed, added
// and removed, with the document `was` before. Each of its words says in "was" where it was in the one sent,
// and in "was_saved" where it is in the server's. Only the latter holds if this page was `reloaded` since it was
// sent. False if nothing changed.
function takeAligned(result, reloaded) {
  const was = snapshot(), sent = words;
  const known = [...new Set([...sent, ...lastSavedLines.flat()])];
  const before = new Map(known.map(w => [w, {start: w.data.start, end: w.data.end, flagged: isFlagged(w),
    asSaved: sent.includes(w) && !differs(w), listed: w.wasListed ?? listed(w), here: sent.includes(w),
    mine: sent.includes(w) && !reloaded ? editableWithEnd(w) : null,
    saved: w.saved ? {...w.saved, end: savedEnd(w)} : null}]));
  const onServer = new Map(known.filter(w => w.serverAt !== undefined).map(w => [w.serverAt, w]));
  const entries = result.lines.flatMap(l => l.words);
  const sentAs = entries.map(data => data.was);  // places in the document sent
  // each word's earlier self, if the page has it: first the words that were sent, then those removed before
  const found = entries.map(data => reloaded ? undefined : sent[data.was]);
  const taken = new Set(found);
  entries.forEach((data, i) => {
    const w = onServer.get(data.was_saved);
    if (!found[i] && w && !taken.has(w)) taken.add(found[i] = w);
    delete data.was;
    delete data.was_saved;
  });
  doc = result;
  doc.realigned = true;  // for the save: see timing.settle_ends on the server
  flagged = flagKeys(result);
  words = [];
  const changed = [], cleared = [];
  lines = doc.lines.map((l, li) => l.words.map((data, wi) => {
    const w = found[words.length] ?? Object.assign(newWord(data), {marked: false, kept: false}), old = before.get(w);
    Object.assign(w, {data, wasListed: old?.listed, alignedEnd: data.end});
    // a reloaded page has the stored marks: the result says only which the request, or Fix marked, changed
    if (reloaded && data.marked !== undefined) {
      if (w.marked && !data.marked) cleared.push(w);
      w.marked = data.marked;
    }
    place(w, li, wi);
    if (!old?.here || data.start !== old.start || data.end !== old.end || isFlagged(w) !== old.flagged) {
      changed.push([w, null, old?.asSaved ?? true]);
    }
    return w;
  }));
  const here = new Set(words);
  for (const w of sent) {
    if (here.has(w)) continue;
    w.wasListed = before.get(w).listed;
    changed.push([w, null, before.get(w).asSaved]);
  }
  const versions = new Map(words.map(w => {
    const {mine = null, saved = null} = before.get(w) ?? {};
    return [w, {retimed: editableWithEnd(w), mine, saved}];
  }));
  if (!changed.length && layout(doc) === layout(was.doc)) {
    goBack(was);
    // an earlier run's comparison gives way all the same: this one is compared with what there was before it
    const last = history.findLast(action => action.versions);
    if (last) last.versions = versions;
    return false;
  }
  history.push(Object.assign(changed, {was, versions, unmarked: cleared}));
  if (reloaded) {
    const kept = keptByHand();
    history.at(-1).byHand = new Map(words.flatMap((w, i) => kept.has(sentAs[i]) ? [[w, kept.get(sentAs[i])]] : []));
  }
  layOut();
  return true;
}

// select a word in the lyrics or a list: the timeline brings it into view, even while the song plays
function select(w) {
  pick = null;
  selected = w;
  viewOf = null;
  follow = false;
  show();
}

// The unsaved changes, in entries of the words that change together: those one action changed, and so those
// changed by actions that share a word. What an action did to a word that has been as saved since is over.
// Entries are in song order, each led by the word its action was made on.
function entries() {
  const since = new Map();  // per word, the last action that found it as saved
  history.forEach((action, k) => { for (const [w, , asSaved] of action) if (asSaved) since.set(w, k); });
  const removed = removedWords();
  const entryOf = new Map([...words.filter(w => differs(w)), ...removed].map(w => [w, [w]]));
  // Aligning again with other lyrics is listed, as one entry with the words it added and removed. A re-time that
  // did neither is not: the summary by Align again says what it moved.
  const changedLyrics = action => action.was && action.some(([w]) => !w.saved || removed.includes(w));
  // per word, the last switch of its line: if that put it back as the re-time left it, trying left no trace
  const switches = new Map();
  for (const action of history) {
    if (action.switched) for (const [w] of action) switches.set(w, action.switched);
  }
  const acted = action => action.map(([w]) => w).filter(w => !(action.switched && switches.get(w).home.has(w)));
  history.forEach((action, k) => {
    if (action.apart || action.was && !changedLyrics(action)) return;
    const [first, ...rest] = acted(action).filter(w => entryOf.has(w) && k >= (since.get(w) ?? 0));
    for (const w of rest) {
      const entry = entryOf.get(first), other = entryOf.get(w);
      if (entry === other) continue;
      entry.push(...other);
      for (const o of other) entryOf.set(o, entry);
    }
  });
  // where each word is in the song: a removed one, just before the next that is still there
  const places = new Map(words.map(w => [w, w.i]));
  let next = words.length;
  for (const w of lastSavedLines.flat().reverse()) {
    if (places.has(w)) next = places.get(w);
    else places.set(w, next -= 0.001);
  }
  const at = entry => Math.min(...entry.map(w => places.get(w)));
  const touched = chosen => new Set(history.flatMap((action, k) =>
    chosen(action) ? acted(action).filter(w => k >= (since.get(w) ?? 0)) : []));
  const fromLyrics = touched(changedLyrics), edited = touched(action => !action.was);
  return [...new Set(entryOf.values())].sort((a, b) => at(a) - at(b))
    .map(([head, ...others]) => [head, ...others.sort((a, b) => places.get(a) - places.get(b))])
    .map(entry => Object.assign(entry, {newLyrics: entry.some(w => fromLyrics.has(w)),
                                        listed: entry.some(w => fromLyrics.has(w) || edited.has(w)),
                                        added: entry.filter(w => !w.saved).length,
                                        removed: entry.filter(w => removed.includes(w)).length}));
}

// "love", or "love, +3 pushed": what an entry is called
function entryName(entry) {
  const [head, ...others] = entry;
  if (entry.added || entry.removed) {
    const changed = entry.length - entry.added - entry.removed;
    return 'Lyrics changed: ' + [[entry.added, 'added'], [entry.removed, 'removed'], [changed, 'changed']]
      .filter(([n]) => n).map(n => n.join(' ')).join(', ');
  }
  if (!others.length) return head.data.text;
  const how = others.every(w => w.data.flags?.includes('pushed')) ? 'pushed' : 'more';
  return `${head.data.text}, +${others.length} ${how}`;
}

// The words that go back to an earlier timing along with those of `first`: for as long as one going back would
// then be out of order or too close to a neighbour, or an end set by hand would run past the next word's start
// (where the server would cut it off), that neighbour's whole group of `all`. `earlier(w)` is {start, end, byHand}
// as the word goes back to, or nothing: a word just added may be drawn in, but has nothing to go back to. Words
// which were closer than GAP, or overlapping, as `spaced(w)` has them, may be so again. `fits` says whether all
// are in order in the end.
function broughtBack(first, all, earlier, spaced) {
  const back = new Set(first);
  const at = w => (back.has(w) && earlier(w)) || {start: w.data.start, end: w.data.end, byHand: w.data.end_set};
  const inOrder = (a, b) => {
    const was = spaced(a), then = spaced(b);
    const both = was && then;
    return ms(at(b).start - at(a).start) >= Math.min(GAP, both ? ms(then.start - was.start) : GAP)
      && !(at(a).byHand && ms(at(a).end - at(b).start) > Math.max(0, both ? ms(was.end - then.start) : 0));
  };
  for (let more = true; more;) {
    more = false;
    for (let i = 1; i < words.length; i++) {
      const a = words[i - 1], b = words[i];
      if (back.has(a) === back.has(b) || inOrder(a, b)) continue;
      for (const w of all.find(e => e.includes(back.has(a) ? b : a)) || []) {
        back.add(w);
        more = true;
      }
    }
  }
  const fits = words.every((b, i) => !i || !(back.has(b) || back.has(words[i - 1])) || inOrder(words[i - 1], b));
  return {back: [...back].sort((a, b) => a.i - b.i), fits};
}

// the words that go back to saved when `entry` is reverted
function revertedWith(entry, all) {
  const saved = w => w.saved && {start: w.saved.start, end: savedEnd(w),
    // any other end is the server's to work out again
    byHand: w.saved.end_set || savedEnd(w) !== w.serverEnd};
  return broughtBack(entry, all, saved, saved).back;
}

const putBack = w => Object.assign(w.data, w.saved, {end: savedEnd(w)});

// put words back as they were saved, as one edit
function revert(back) {
  if (drag || aligning) return;  // one edit at a time
  // what goes back is the move, so the mark it cleared comes back, as with undo
  const regained = back.filter(w => !w.marked && history.some(action => action.unmarked?.includes(w)));
  const changes = back.map(w => [w, editableWithEnd(w)]);
  back.forEach(putBack);
  remember(changes, {clears: false});
  for (const w of regained) w.marked = true;
  history.at(-1).newlyMarked = regained;
  show();
}

// a changed word's old and new times, or, its times being as saved, what else changed
function describe(w) {
  if (!words.includes(w)) return 'removed';
  if (!w.saved) return `added at ${w.data.start.toFixed(2)} s`;
  const moved = [['start', w.saved.start, w.data.start], ['end', savedEnd(w), w.data.end]]
    .filter(([, from, to]) => from !== to)
    .map(([name, from, to]) => `${name} ${from.toFixed(2)} → ${to.toFixed(2)} s`);
  if (moved.length) return moved.join(', ');
  const how = isFlagged(w) ? 'to check' : isPinned(w) ? 'confirmed as right'
    : w.saved.checked ? 'unpinned' : 'no longer flagged';
  return `${w.data.start.toFixed(2)} s, ${how}`;
}

// select a word from the list of changes and bring it into view
function jump(w) {
  $('tools').classList.remove('listing');  // on a phone the list is in the way
  select(w);
  w.button.scrollIntoView({block: 'center'});
}

// the count and the list of unsaved changes, in the panel and in the preview
function showChanges() {
  const all = entries(), list = all.filter(entry => entry.listed);
  const lineBreaks = !all.length && relaid();  // the lyrics are divided otherwise, and nothing else is changed
  const n = all.flat().length || +lineBreaks;  // the words a re-time changed count too, listed or not
  const text = n ? `${n} unsaved change${n > 1 ? 's' : ''}` : 'No unsaved changes';
  for (const id of ['total', 'pending-count']) $(id).textContent = text;
  $('count').replaceChildren(`${n} unsaved`, hiddenWhenNarrow(n === 1 ? ' change' : ' changes'));
  if (!n) $('tools').classList.remove('listing');
  $('count').ariaLabel = text;  // whole, however narrow the screen
  $('count').disabled = !n;
  $('count').setAttribute('aria-expanded', $('tools').classList.contains('listing'));
  $('changes').replaceChildren(...list.map((entry, k) => changeItem(entry, k, all)));
  if (lineBreaks) {
    $('changes').append(Object.assign(document.createElement('li'), {textContent: 'Lines and sections changed'}));
  }
  $('pending').hidden = !n && !$('preview-status').textContent;
  $('pending-count').hidden = $('as-saved').hidden = !n;
  $('preview-save').hidden = $('preview-discard').hidden = !(n || renderFailed);
  $('discard').disabled = $('preview-discard').disabled = saving || aligning || !n;
  $('save').disabled = $('preview-save').disabled = saving || aligning || rendering || !(n || renderFailed);
  $('align').disabled = $('edit-lyrics').disabled = saving || aligning || rendering;
  $('fix').disabled = saving || aligning || rendering || !words.some(w => w.marked);
  showWaiting(n);
  showMakeVideo();
  $('align-cancel').hidden = !aligning;
  $('as-saved').textContent = previewLines() === lines ? 'Lines appear and disappear as last saved.'
    : 'The preview shows the karaoke as last saved.';
  revealChange();
}

let revealed = null;  // the selected word whose entry the list has been scrolled to

// Bring the selected word's entry into view in the list of changes, without scrolling the page. Once for each
// selection, so that the list otherwise stays where it was scrolled to.
function revealChange() {
  const list = $('changes'), item = list.querySelector('[aria-current]');
  if (!item) revealed = null;
  if (!item || revealed === selected || !list.clientHeight) return;  // none, done, or a phone's list is closed
  revealed = selected;
  const view = list.getBoundingClientRect(), at = item.getBoundingClientRect();
  // the shortest way there; an entry taller than the list shows from its top
  list.scrollTop += at.top < view.top ? at.top - view.top
    : Math.max(0, Math.min(at.bottom - view.bottom, at.top - view.top));
}

// Why a button is off when there is nothing for it to do.
const NOTHING = {
  ...Object.fromEntries(['tap', 'tap-line', 'move-here', 'mark-word', 'pin', 'line-earlier', 'line-later', 'replay',
    'start-earlier', 'start-later', 'end-earlier', 'end-later'].map(id => [id, 'Select a word first'])),
  next: 'Nothing left to check',
  'pin-changed': 'No word moved by hand to pin',
  fix: 'Mark a word first',
  save: 'Nothing to save', 'preview-save': 'Nothing to save',
  discard: 'No unsaved changes', 'preview-discard': 'No unsaved changes',
  undo: 'Nothing to undo',
};

const whyWaiting = () =>
  `${aligning ? retiming.name : saving ? 'Saving' : 'Rendering the new video'}: back when it is done`;

// Every button that is off says why on hover. Those off only until a re-time, a save or its render is over
// look it too, unlike one with nothing to do.
function showWaiting(n) {
  const why = whyWaiting();
  const busy = aligning || saving || rendering;
  const waiting = new Set();
  for (const [ids, waits] of [
    [['align', 'edit-lyrics'], busy],
    [['fix'], busy && words.some(w => w.marked)],
    [['save', 'preview-save'], busy && !!(n || renderFailed)],
    [['discard', 'preview-discard'], (aligning || saving) && !!n],
    [['undo'], aligning ? !!history.length : !!undoWaits()],
    [['tap', 'tap-line', 'move-here', 'pin', 'line-earlier', 'line-later',
      'start-earlier', 'start-later', 'end-earlier', 'end-later', 'mark-word'], aligning],
    [['pin-changed'], aligning && !!editedByHand().length],
  ]) {
    for (const id of ids) if (waits) waiting.add(id);
  }
  for (const id of ['align', 'edit-lyrics', ...Object.keys(NOTHING)]) {
    const button = $(id), waits = waiting.has(id);
    button.dataset.usual ??= button.title;  // the title to put back
    button.classList.toggle('waiting', waits);
    const title = waits ? why : button.disabled && NOTHING[id] || button.dataset.usual;
    if (title) button.title = title;
    else button.removeAttribute('title');
  }
}

// An entry of the list: its words, each leading to its place, and its revert.
function changeItem(entry, k, all) {
  const item = document.createElement('li');
  if (entry.includes(selected)) item.setAttribute('aria-current', 'true');  // tinted
  const add = (tag, className, ...content) => {
    const element = item.appendChild(Object.assign(document.createElement(tag), {className}));
    element.append(...content);
    return element;
  };
  // new lyrics have no revert of their own: undo and discard take them back
  const name = entryName(entry), back = entry.newLyrics ? entry : revertedWith(entry, all);
  if (entry.length > 1 || entry.newLyrics) add('b', 'name', name);
  else item.className = 'single';
  const buttons = entry.map(w => {
    const button = document.createElement('button');
    const text = button.appendChild(document.createElement('b'));
    text.textContent = w.data.text;
    button.append(' ', describe(w));
    button.className = 'word';
    button.onclick = () => jump(w);
    button.disabled = !words.includes(w);  // removed: it has no place to go to
    if (button.disabled) button.title = 'Removed: it has no place to go to';
    return button;
  });
  if (entry.newLyrics) {
    item.append(...buttons);
    return item;
  }
  if (entry.length === 1) item.append(...buttons);
  const button = add('button', 'revert', 'Revert');
  button.ariaLabel = 'Revert ' + name;
  // words added or removed come and go only with the lyrics, by undo or discard
  const stuck = back.some(w => !w.saved || !words.includes(w));
  button.disabled = !!drag || aligning || stuck;
  button.classList.toggle('waiting', aligning && !stuck);
  if (stuck) button.title = 'Too close to the new lyrics: use Undo or Discard';
  else if (aligning) button.title = whyWaiting();
  button.onclick = () => revert(back);
  if (entry.length > 1) item.append(...buttons);
  const also = back.filter(w => !entry.includes(w));
  if (also.length) {
    const note = add('small', 'also', stuck ? 'Too close to the new lyrics: use Undo or Discard'
      : 'Also reverts ' + also.map(w => w.data.text).join(', '));
    note.id = 'also-' + k;
    button.setAttribute('aria-describedby', note.id);
  }
  return item;
}

// text that narrow phones hide
const hiddenWhenNarrow = words => Object.assign(document.createElement('span'), {className: 'long', textContent: words});

function show() {
  settle();
  const group = picked();
  for (const w of words) {
    const flag = isFlagged(w) ? ' f' : '';
    const changed = differs(w);
    w.span.className = 'w fill' + flag;
    w.button.className = 'w' + flag + (isPinned(w) ? ' p' : '') + (w.marked ? ' x' : '') + (changed ? ' c' : '')
      + (group.length > 1 && group.includes(w) ? ' g' : '');
    const about = [isPinned(w) && 'pinned', w.marked && 'marked', changed && 'unsaved change'].filter(Boolean).join(', ');
    if (about) w.button.setAttribute('aria-description', about);
    else w.button.removeAttribute('aria-description');
    w.span.title = w.button.title = w.data.start.toFixed(2) + 's';
    w.button.setAttribute('aria-pressed', w === selected);
  }
  if (group.length > 1) {
    $('selected').textContent = `${group.length} words: ${group[0].data.start.toFixed(2)} to ${shownEnd(group.at(-1)).toFixed(2)} s`;
  } else if (selected) {
    $('selected').textContent = selected.data.text + ': ' + selected.data.start.toFixed(2) + ' s';
  }
  for (const id of ['tap', 'tap-line', 'move-here', 'line-earlier', 'line-later', 'replay',
                    'start-earlier', 'start-later', 'end-earlier', 'end-later']) {
    $(id).disabled = !selected || aligning && id !== 'replay';
  }
  drawTimeline();
  showSummary();
  drawVersions();
  const left = words.filter(toCheck).length;
  $('flags').replaceChildren(String(left || 'Nothing'),
    hiddenWhenNarrow(left ? ` word${left === 1 ? '' : 's'} left` : ' left'), ' to check');
  // one button for both, as no pinned word is flagged: confirm a flagged word, or unpin a pinned one
  const pinned = !!selected && isPinned(selected);
  $('pin').firstElementChild.textContent = pinned ? 'Unpin' : 'Pin';
  $('pin').disabled = aligning || !selected;
  $('pin-changed').disabled = aligning || !editedByHand().length;
  showMarkButton();
  $('next').disabled = !left;
  $('undo').disabled = aligning || !history.length || undoWaits();
  showChanges();
  highlightSung();
}

// The latest a word's end may be, and the end it has on screen: no shorter than the shortest
// highlight, and never past the next word's start.
function endRange(w) {
  const after = words[w.i + 1];
  return [ms(w.data.start + GAP), after ? after.data.start : doc.duration];
}
const shownEnd = (w, end = w.data.end) => {
  const [least, most] = endRange(w);
  return ms(Math.max(w.data.start, Math.min(Math.max(end, least), most)));
};

// put an element over the stretch of the timeline from `start` to `end`
function span(element, start, end) {
  element.style.left = ms(100 * (start - viewFrom) / zoom) + '%';
  element.style.width = ms(100 * (end - start) / zoom) + '%';
}

// whether the view is being moved along with the playhead
const following = () => follow && !player.paused;

// the view's middle stays within the song
const inSong = from => Math.max(-zoom / 2, Math.min(from, doc.duration - zoom / 2));

// The timeline's rows of old positions, each {key, name, words: [{word, at: {start, end}}]}, drawn under the words
// as they are now and over the same sound wave. A version gets a row if some word is elsewhere in it than in each
// version already shown, the re-timed one first: it is the words as they are, until a line is switched away from it.
// Then it has a row of its own.
function oldRows(versions, switched) {
  if (!versions) return [];
  const elsewhere = (a, b) => [...versions.values()].some(
    v => v[a] && v[b] && (v[a].start !== v[b].start || v[a].end !== v[b].end));
  const shown = ['retimed'];
  for (const key of Object.keys(EARLIER)) {
    if (!hiddenRows.has(key) && shown.every(other => elsewhere(key, other))) shown.push(key);
  }
  return shown.slice(switched ? 0 : 1).map(key => ({key, name: VERSIONS[key],
    words: words.filter(w => versions.get(w)?.[key]).map(w => ({word: w, at: versions.get(w)[key]}))}));
}

function drawRows() {
  const versions = versionsSinceRetime();
  const switched = !!versions && lines.some(line => lineVersions(line, versions).on !== 'retimed');
  const rows = oldRows(versions, switched);
  $('track').style.setProperty('--n', rows.length);
  $('now-name').hidden = !rows.length;
  $('now-name').textContent = switched ? 'Now' : VERSIONS.retimed;
  $('old').replaceChildren(...rows.map(({key, name, words}) => {
    const row = Object.assign(document.createElement('div'), {className: 'row'});
    row.dataset.row = key;
    row.append(...words.filter(({at}) => at.start < viewFrom + zoom && at.end > viewFrom).map(({word, at}) => {
      const block = Object.assign(document.createElement('div'), {textContent: word.data.text,
        className: 'old' + (word === selected ? ' sel' : '')});
      span(block, at.start, at.end);
      return block;
    }), Object.assign(document.createElement('b'), {className: 'row-name', textContent: name}));
    return row;
  }));
}

// The words the last re-time not yet saved moved, in song order, each with how far its start and end went: from where
// they were just before the run or, on a page reloaded during it, as last saved. `by` is the further of the two. A new
// word was nowhere before.
function movedByRetime() {
  const versions = versionsSinceRetime();
  return words.flatMap(w => {
    const {retimed, mine, saved} = versions?.get(w) ?? {}, was = mine ?? saved;
    const moves = was ? ['start', 'end'].map(edge => [edge, ms(retimed[edge] - was[edge])]).filter(([, by]) => by) : [];
    return moves.length ? [{word: w, moves, by: Math.max(...moves.map(([, by]) => Math.abs(by)))}] : [];
  });
}

// "start −0.20 s, end +0.10 s"
const movesSaid = moves => moves.map(([edge, by]) => `${edge} ${by < 0 ? '−' : '+'}${Math.abs(by).toFixed(2)} s`).join(', ');

const count = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`;

// what the re-time did, and the buttons to go through it: in place of an entry for it among the unsaved changes
function showSummary() {
  const re = !!versionsSinceRetime(), moved = movedByRetime();
  $('summary').hidden = $('stepper').hidden = !re;
  $('prev-change').disabled = $('next-change').disabled = !moved.length;
  $('prev-change').title = moved.length ? 'Previous change' : 'No word moved';
  $('next-change').title = moved.length ? 'Next change' : 'No word moved';
  const change = moved.find(({word}) => word === selected);
  $('moved')?.remove();
  if (change && !pick) {  // beside the selected word, where it costs no height
    $('selected').append(' ', Object.assign(document.createElement('small'), {id: 'moved', textContent: movesSaid(change.moves)}));
  }
  if (!re) return;
  const far = moved.filter(({by}) => by > FAR).length;
  $('summary').textContent = moved.length ? `${count(moved.length, 'word')} moved on `
    + `${count(new Set(moved.map(({word}) => word.line)).size, 'line')}, ${far} by more than ${FAR} s.` : 'No word moved.';
}

// The words about this stretch of the song as blocks, the selected one with its edges. The view stays put
// while that word is edited, and moves to it only when another is selected or an edge is about to leave it,
// never during a drag, nor while it follows the playhead.
function drawTimeline() {
  const w = selected;
  if (w !== viewOf) anchor = 'start';
  $('zoom').textContent = zoom + ' s';
  $('zoom-out').disabled = zoom === ZOOMS[0];
  $('zoom-in').disabled = zoom === ZOOMS.at(-1);
  $('zoom-out').title = $('zoom-out').disabled ? 'No further to zoom out' : '';
  $('zoom-in').title = $('zoom-in').disabled ? 'No further to zoom in' : '';
  $('block').hidden = !w;
  const group = picked(), many = group.length > 1;
  $('block').classList.toggle('group', many);
  $('block').classList.toggle('p', !many && !!w && isPinned(w));
  $('block').classList.toggle('x', !many && !!w?.marked);
  const start = w?.data.start, end = w && shownEnd(w), edge = w && (anchor === 'end' ? end : start);
  $('start').textContent = w ? start.toFixed(2) : '–';
  $('end').textContent = w ? end.toFixed(2) : '–';
  if (w && !drag && (w !== viewOf || edge !== viewEdge)) {
    const outside = edge < viewFrom + 0.1 * zoom || edge > viewFrom + 0.9 * zoom;
    // on the whole word if it fits
    if (!following() && (w !== viewOf || outside)) {
      viewFrom = (end - start <= 0.7 * zoom ? (start + end) / 2 : edge) - zoom / 2;
    }
    viewOf = w;
    viewEdge = edge;
  }
  if (w) {
    // a stretch has a frame around its words, with the edges to stretch them all
    span($('block'), many ? group[0].data.start : start, many ? shownEnd(group.at(-1)) : end);
    $('block').firstChild.textContent = many ? '' : w.data.text;
  }
  $('others').replaceChildren(...words.filter(o =>
    (many || o !== w) && o.data.start < viewFrom + zoom && shownEnd(o) > viewFrom).map(o => {
    const block = document.createElement('div');
    block.className = 'block' + (isFlagged(o) ? ' f' : '') + (isPinned(o) ? ' p' : '') + (o.marked ? ' x' : '')
      + (many && group.includes(o) ? ' g' : '');
    block.textContent = o.data.text;
    block.dataset.i = o.i;
    span(block, o.data.start, shownEnd(o));
    return block;
  }));
  drawRows();
  drawWave();
  drawPlayhead(player.time);
}

// Fetched once, when first shown. The server works it out, so the page reads no audio to draw it.
async function wantWave() {
  if (waveAsked || !showWave || !document.body.classList.contains('edit')) return;
  const ask = waveAsked = {};
  try {
    const found = (await getJSON(C.wave)).peaks;
    if (ask !== waveAsked) return;  // of vocals since replaced
    peaks = found;
    drawWave();
  } catch (e) {  // the timeline does without
    if (ask !== waveAsked) return;
    $('wave-switch').disabled = true;
    $('wave-switch').title = 'No sound wave: ' + e.message;
  }
}

// Separating again made new vocals: the wave shown, or the lack of one, is of the earlier ones.
function forgetWave() {
  waveAsked = peaks = null;
  $('wave-switch').disabled = false;
  $('wave-switch').title = waveTitle;
  drawWave();
  wantWave();
}

// The stretch of the song the timeline shows, each column of pixels as tall as its loudest moment.
function drawWave() {
  const canvas = $('wave');
  canvas.hidden = !showWave;
  const width = Math.round(canvas.clientWidth * devicePixelRatio);
  const height = Math.round(canvas.clientHeight * devicePixelRatio);
  Object.assign(canvas, {width, height});  // which also clears it
  if (!peaks || !width) return;
  const ink = canvas.getContext('2d');
  ink.fillStyle = getComputedStyle(canvas).color;
  const loudest = peaks.reduce((a, b) => Math.max(a, b), 0);  // fills the height, however quiet the song
  const at = x => (viewFrom + x / width * zoom) * 100;  // the peak heard at column x
  for (let x = 0; x < width; x++) {
    let peak = 0;
    for (let i = Math.max(0, Math.floor(at(x))); i < Math.min(peaks.length, at(x + 1)); i++) {
      peak = Math.max(peak, peaks[i]);
    }
    if (!peak) continue;
    const tall = Math.max(1, peak / loudest * height);
    ink.fillRect(x, (height - tall) / 2, 1, tall);
  }
}

function drawPlayhead(t) {
  const at = (t - viewFrom) / zoom;
  $('playhead').hidden = at < 0 || at > 1;
  $('playhead').style.left = ms(100 * at) + '%';
  // offered only when the song has got out of view and the view is not going after it
  $('follow').classList.toggle('shown', !player.paused && !follow && $('playhead').hidden);
}

// Turn the view's page if the playhead is at the end of it, or is somewhere else. True if the view moved.
function turnPage() {
  const t = player.time;
  if (t >= viewFrom && t <= viewFrom + 0.95 * zoom) return false;
  const from = inSong(t - 0.2 * zoom);
  if (from === viewFrom) return false;
  viewFrom = from;
  return true;
}

// while the song plays, keep the playhead in view
function followPlayhead() {
  if (!following() || drag || fingers.size || !document.body.classList.contains('edit')) return;
  if (turnPage()) drawTimeline();
}

// the view goes with the playhead again, and with that of an edit's replay no longer about to start
function resumeFollow() {
  follow = true;
  held = false;
}

// Bring the playhead, and the line being sung, into view and follow them again. The song is left as it is.
function followAgain() {
  resumeFollow();
  turnPage();
  drawTimeline();
  sungLine = -1;
  scrollToSung();
}

// how far across the track `x` is, from 0 to 1
function across(x) {
  const track = $('track').getBoundingClientRect();
  return (x - track.left) / track.width;
}

// one zoom step, keeping the moment at `x` where it is: at the middle, for a button
function zoomBy(steps, x) {
  const next = ZOOMS[ZOOMS.indexOf(zoom) + steps];
  if (!next) return;
  const at = x === undefined ? 0.5 : across(x), t = viewFrom + at * zoom;
  zoom = next;
  viewFrom = inSong(t - at * zoom);
  drawTimeline();
}

// move the view by hand, by so many px of the track
function scrollView(px) {
  follow = false;
  viewFrom = inSong(viewFrom + px / $('track').getBoundingClientRect().width * zoom);
  drawTimeline();
}

// the words selected: a stretch of neighbours, or the selected word alone, or none
function picked() {
  if (!selected) return [];
  if (pick?.to !== selected || !words.includes(pick.from)) return [selected];
  return words.slice(Math.min(pick.from.i, selected.i), Math.max(pick.from.i, selected.i) + 1);
}

// select all the words from the selected one, or from where its stretch starts, to `w`
function extend(w) {
  const from = picked().length > 1 ? pick.from : selected;
  selected = viewOf = w;
  anchor = 'start';
  viewEdge = w.data.start;
  follow = false;
  pick = {from, to: w};
  show();
}

// the word being sung at moment t
const wordAt = t => words.find(w => w.data.start <= t && t < shownEnd(w));

// play on from moment t of the song
function playFrom(t) {
  player.time = Math.max(0, Math.min(t, doc.duration));
  resumeFollow();
  player.play();
}

// put the playhead at the moment at `x`, playing on or staying paused, and select `w` if that is on its block; the view stays where it is
function seekAt(x, w) {
  player.time = Math.max(0, Math.min(timeAt(x), doc.duration));
  resumeFollow();
  if (!w) return;
  pick = null;
  if (w !== selected) anchor = 'start';
  selected = viewOf = w;
  viewEdge = anchor === 'end' ? shownEnd(w) : w.data.start;
  show();
}

// the moment of the song at `x`
const timeAt = x => viewFrom + across(x) * zoom;

// A press on the track, off the edges: it clicks if it does not move. If it does, it takes the block it is on
// with it, or else scrolls. A second finger makes the two a pinch.
function pressTrack(e) {
  if (e.button !== 0 || drag || fingers.size > 1 || e.target.tagName === 'I') return;
  e.preventDefault();
  $('track').setPointerCapture(e.pointerId);
  fingers.set(e.pointerId, e.clientX);
  if (fingers.size > 1) {
    const [a, b] = fingers.values();
    pinch = Math.abs(a - b);
    press = null;
    return;
  }
  const block = e.target.closest('.block, #block');
  const at = timeAt(e.clientX);
  // `word` is what a drag takes, `hit` what a click selects: the frame of a stretch is over its words
  const word = block && (block.id ? selected : words[block.dataset.i]);
  const hit = block?.id && picked().length > 1 ? wordAt(at) ?? word : word;
  press = {id: e.pointerId, from: e.clientX, x: e.clientX, at, moved: false, word, hit, shift: e.shiftKey};
}

function moveOnTrack(e) {
  if (!fingers.has(e.pointerId)) return;
  fingers.set(e.pointerId, e.clientX);
  if (fingers.size > 1) {
    const [a, b] = fingers.values(), apart = Math.abs(a - b);
    const steps = apart > 1.4 * pinch ? 1 : apart < pinch / 1.4 ? -1 : 0;
    if (!steps) return;
    pinch = apart;
    zoomBy(steps, (a + b) / 2);
  } else if (press?.id === e.pointerId) {
    press.moved ||= Math.abs(e.clientX - press.from) > SLOP;
    if (!press.moved) return;
    if (aligning) press.word = null;  // no word is taken then: the drag scrolls, as on the background
    if (press.word) {
      if (!drag) takeWord();
      drag.x = e.clientX;
      drag.free = e.altKey || e.ctrlKey || e.metaKey;  // goes through its neighbours without holding
      moveWord();
    } else {
      scrollView(press.x - e.clientX);
      press.x = e.clientX;
    }
  }
}

function liftFromTrack(e, cancelled) {
  if (!fingers.delete(e.pointerId) || press?.id !== e.pointerId) return;
  const {moved, hit, shift} = press;
  press = null;
  if (drag?.edge === 'word') dropWord(cancelled);
  else if (cancelled || moved) return;
  else if (shift && hit && selected) extend(hit);
  else seekAt(e.clientX, hit);
}

// Take the word whose block is pressed, or the stretch it is of: it follows the pointer, keeping its length
// and pushing the words in its way.
function takeWord() {
  const w = press.word;
  if (!picked().includes(w)) pick = null;
  const group = w === selected ? picked() : [w];
  selected = viewOf = w;
  anchor = 'start';
  viewEdge = w.data.start;
  follow = false;
  // `spans` are the words' times as taken; `grabbed` is the moment the pointer took them at; `changes` what
  // the drag has done so far
  drag = {w, edge: 'word', group, spans: group.map(o => [o.data.start, shownEnd(o)]), grabbed: press.at,
          x: press.from, changes: []};
}

const undoChanges = changes => changes.forEach(([w, before]) => restore(w, before));

// A move of `by` seconds, held at `border` while it is no further than `hold` past it, on the `side` it is met.
function stick(by, border, side, hold) {
  const past = side * (by - border);
  return side * ms(border) >= 0 && past > 0 && past < hold ? border : by;
}
// how many seconds of the song a dragged word holds for
const holds = free => free ? 0 : STICK * zoom / $('track').getBoundingClientRect().width;

// put the taken words where the pointer now has them: the words they have moved past on the way are left alone
function moveWord() {
  const {group, spans, grabbed, x, free} = drag;
  undoChanges(drag.changes);  // back where they were, to push only what is in the way now
  drag.changes = [];
  const first = group[0], last = group.at(-1), from = spans[0][0], to = spans.at(-1)[1];
  const before = words[first.i - 1], after = words[last.i + 1];
  let by = Math.round((timeAt(x) - grabbed) / FINE) * FINE;
  if (after) by = stick(by, after.data.start - to, 1, holds(free));
  if (before) by = stick(by, shownEnd(before) - from, -1, holds(free));
  // within the song, leaving room for the words on either side
  const least = first.i * GAP - from;
  const most = Math.min(doc.duration - to, doc.duration - (words.length - 1 - last.i) * GAP - spans.at(-1)[0]);
  by = ms(Math.max(least, Math.min(by, most)));
  if (by) {
    const moved = group.map((w, k) => {
      const change = [w, editableWithEnd(w)];
      Object.assign(w.data, {start: ms(spans[k][0] + by), end: ms(spans[k][1] + by), end_set: true});
      return change;
    });
    unflag(first);  // as for a line moved: only its first word is taken as checked
    unpush(group);
    drag.changes = [...moved, ...push(first, -1), ...push(last, 1, last.data.end)];
  }
  show();
}

// While the taken word is held at an end of the timeline it was dragged towards, the view goes that way,
// a screenful a second, and the word with it.
function scrollDrag(now) {
  if (drag?.edge !== 'word') return;
  const past = Math.min(now - (drag.then ?? now), 100) / 1000;  // seconds since the last frame
  drag.then = now;
  const track = $('track').getBoundingClientRect(), {x} = drag;
  const way = x < track.left + EDGE && x < press.from ? -1 : x > track.right - EDGE && x > press.from ? 1 : 0;
  const from = inSong(viewFrom + way * past * zoom);
  if (!way || from === viewFrom) return;
  viewFrom = from;
  moveWord();
}

// the whole drag is one edit
function dropWord(cancelled) {
  const {changes, group} = drag;
  drag = null;
  if (cancelled) undoChanges(changes);
  else if (changes.length) {
    remember(changes, {byHand: group});
    replay(false);
  }
  show();
}

// the wheel scrolls, and with Ctrl, as a touchpad's pinch comes too, zooms
function wheel(e) {
  e.preventDefault();
  if (drag) return;
  const line = e.deltaMode === 1 ? 16 : 1;  // some browsers count in lines
  if (e.ctrlKey || e.metaKey) {
    wheeled += e.deltaY * line;
    if (Math.abs(wheeled) < 40) return;
    zoomBy(wheeled < 0 ? 1 : -1, e.clientX);
    wheeled = 0;
  } else {
    scrollView((Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) * line);
  }
}

// Take an edge of a stretch of words: they all stretch with it, the other edge staying where it is.
function grabStretch(e, edge, group) {
  const spans = group.map(w => [w.data.start, shownEnd(w)]);
  const first = group[0], last = group.at(-1), start = spans[0][0], end = spans.at(-1)[1];
  // squeezed until two starts are GAP apart, or the last word is that short
  const closest = Math.min(end - spans.at(-1)[0], ...spans.slice(1).map(([s], k) => s - spans[k][0]));
  const length = (end - start) * Math.min(1, GAP / closest);
  const before = words[first.i - 1], after = words[last.i + 1];
  const [from, held, least, most] = edge === 'start'
    ? [start, end, before ? before.data.start + GAP : 0, end - length]
    : [end, start, start + length, after ? after.data.start : doc.duration];
  anchor = edge;
  drag = {w: selected, edge, group, spans, held, x: e.clientX, moved: false, from, least,
          most: Math.max(least, most), value: from, before: group.map(editableWithEnd),
          scale: $('track').getBoundingClientRect().width / zoom};
}

function stretchTo() {
  const {group, spans, held, from, value, before} = drag;
  const by = (value - held) / (from - held), at = t => ms(held + (t - held) * by);
  group.forEach((w, k) => {
    if (value === from) restore(w, before[k]);
    else Object.assign(w.data, {start: at(spans[k][0]), end: at(spans[k][1]), end_set: true});
  });
  if (value !== from) {
    unflag(group[0]);
    unpush(group);
  }
}

// Take an edge of the selected word. It follows the pointer, stopping where a nudge would.
function grab(e, edge) {
  if (e.button !== 0 || !selected || drag || fingers.size || aligning) return;  // nor while the track is pressed
  e.preventDefault();
  e.target.setPointerCapture(e.pointerId);
  const group = picked();
  if (group.length > 1) return grabStretch(e, edge, group);
  const w = selected;
  let from, least, most;
  if (edge === 'start') {
    const [before, after] = room([w]);
    from = w.data.start;
    [least, most] = [from - before, from + after];
  } else {
    from = shownEnd(w);
    [least, most] = endRange(w);
  }
  anchor = edge;
  drag = {w, edge, x: e.clientX, moved: false, from, least, most: Math.max(least, most), value: from,
          before: edge === 'start' ? editable(w) : editableWithEnd(w),
          scale: $('track').getBoundingClientRect().width / zoom};  // px per second
}

function dragTo(e) {
  if (!drag) return;
  const {w, edge, x, from, least, most, before, scale} = drag;
  drag.moved ||= e.clientX !== x;
  let moved = Math.round((e.clientX - x) / scale / FINE) * FINE;
  const previous = words[(drag.group?.[0] ?? w).i - 1];
  // an end stops at the next word, but a start can be taken into the word before: it holds there first
  if (edge === 'start' && previous) {
    moved = stick(moved, shownEnd(previous) - from, -1, holds(e.altKey || e.ctrlKey || e.metaKey));
  }
  drag.value = moved ? ms(Math.max(least, Math.min(from + moved, most))) : from;
  if (drag.group) {
    stretchTo();
  } else if (drag.value === from) {
    restore(w, before);
  } else {
    Object.assign(w.data, edge === 'start' ? {start: drag.value} : {end: drag.value, end_set: true});
    unflag(w);
  }
  show();
}

// the whole drag is one edit
function drop(cancelled, x) {
  if (!drag) return;
  const {w, group = [w], from, value, moved} = drag;
  const before = [drag.before].flat();
  drag = null;
  if (cancelled) group.forEach((o, k) => restore(o, before[k]));
  else if (value !== from) {
    remember(group.map((o, k) => [o, before[k]]), {byHand: group});
    replay(false);
  } else if (!moved) {
    seekAt(x);
  }
  show();
}

// How much of a word has been sung at time t, from 0 to 1: it fills from its start to its end as
// they are here, saved or not, and is full by the time the next word starts.
function sungPart(w, t) {
  const start = w.data.start, next = words[w.i + 1];
  const end = Math.min(w.data.end, next ? next.data.start : Infinity);
  return t < start ? 0 : t >= end ? 1 : (t - start) / (end - start);
}

// paint that much of an element of class "fill", from the left, in the highlight colour
const setFill = (element, part) => element.style.setProperty('--fill', ms(100 * part) + '%');

// words fill as they are sung, in the preview and in the list
function highlightSung() {
  const t = player.heard;
  drawPlayhead(t);
  const asSaved = previewLines() !== lines;
  for (const w of words) {
    const part = sungPart(w, t);
    w.button.classList.toggle('s', t >= w.data.start);
    if (!asSaved) setFill(w.span, part);
    setFill(w.fill, part);
  }
  if (!asSaved) return;
  // the preview's words are those of the server's lines, filled by the times they were saved with
  const shown = serverLines.flat();
  const startOf = w => w.saved?.start ?? w.data.start;  // one added, whose render failed, was never saved
  shown.forEach((w, i) => {
    const start = startOf(w), end = Math.min(w.serverEnd, shown[i + 1] ? startOf(shown[i + 1]) : Infinity);
    setFill(w.span, t < start ? 0 : t >= end ? 1 : (t - start) / (end - start));
  });
}

// a word a person has retimed or marked as right needs no other look
function markChecked(w) {
  Object.assign(w.data, {checked: true, flags: []});
}

// A word moved by hand has been looked at, so it is no longer flagged. Moving it does not pin it.
function unflag(w) {
  Object.assign(w.data, {seen: true, flags: []});
}

// Words a person moves together are placed by hand, each of them: none is any longer only pushed there.
function unpush(group) {
  for (const w of group) {
    if (w.data.flags?.includes('pushed')) w.data.flags = w.data.flags.filter(flag => flag !== 'pushed');
  }
}

function pin() {
  if (!selected || aligning) return;
  const before = editable(selected);
  if (isPinned(selected)) selected.data.checked = undefined;
  else markChecked(selected);
  remember([[selected, before]]);
  show();
}

function pinChanged() {
  const pinning = editedByHand();
  if (!pinning.length || aligning || drag) return;
  const changes = pinning.map(w => [w, editable(w)]);
  pinning.forEach(markChecked);
  remember(changes, {apart: true});  // one step to undo
  show();
}

// The marks. Each word has `marked`, whether a person wants to look at it again or have the AI retime it, and
// `kept`, that as stored or as set by hand since: what discard comes back to. A stored mark may be newer than the
// page, set on another device, so the page says nothing of the marks it has not changed, and the server keeps them.

// into the document, before it is sent: the marks this page set, took off, or cleared by moving the word
function marksIntoDoc() {
  for (const w of words) w.data.marked = w.marked !== w.kept || unwritten.has(w) ? w.marked : undefined;
}

// Paused, the Mark button takes back the mark of the selected word; playing, it only adds one.
function showMarkButton() {
  const button = $('mark-word');
  button.firstElementChild.textContent = player.paused && selected?.marked ? 'Unmark' : 'Mark';
  button.disabled = aligning || !doc || player.paused && !selected;
}

// Mark words, or with `on` false take their marks back. This changes nothing else of them.
function setMarked(marks, on) {
  for (const w of marks) {
    w.marked = w.kept = on;
    unwritten.set(w, on);
    setWhileSaving?.set(w, on);
    // what a person sets stands: undoing an earlier edit does not change it
    for (const action of history) {
      for (const list of ['unmarked', 'newlyMarked']) action[list] = action[list]?.filter(o => o !== w);
    }
  }
  storeMarks();
}

// Write the marks set by hand to the stored karaoke, at once, or after a save that changes the words' places. A
// word not saved yet has no place there: the next save stores its mark. What fails is tried again with the next
// mark. Each word goes with its text, so that a page whose lyrics are no longer the stored ones marks no other.
function storeMarks() {
  const after = saveSent;
  writing = writing.then(() => after).then(async () => {
    let going = [...unwritten].filter(([w]) => w.serverAt !== undefined);
    const gone = [];  // the words that are not where this page has them
    while (going.length) {
      const named = on => going.filter(mark => mark[1] === on).map(([w]) => [w.serverAt, w.data.text]);
      try {
        await getJSON(C.marks, {method: 'PUT', keepalive: true, headers: {'Content-Type': 'application/json'},
                                body: JSON.stringify({mark: named(true), unmark: named(false)})});
        for (const [w, on] of going) if (unwritten.get(w) === on) unwritten.delete(w);
        break;
      } catch (e) {
        const refused = going.filter(([w]) => e.refused?.includes(w.serverAt));
        if (!refused.length) {
          say(`${NOT_MARKED}: ${e.message}. It will be tried again.`);
          return show();
        }
        gone.push(...refused.map(([w]) => `“${w.data.text}”`));
        going = going.filter(mark => !refused.includes(mark));  // the others are stored all the same
      }
    }
    if (gone.length) {
      say(`${NOT_MARKED}: ${gone.join(', ')} is not where it was, as the lyrics were changed elsewhere. Reload the page.`);
    } else if ($('status').textContent.startsWith(NOT_MARKED)) say();
    show();
  });
}
const NOT_MARKED = 'Mark not saved';

// A save may have arrived after a mark made while it was on its way, and undone it: write those once more.
function writeAgain(marks) {
  if (!marks?.size) return;
  writing = writing.then(() => {
    for (const [w, on] of marks) if (w.kept === on) unwritten.set(w, on);
  });
  storeMarks();
}

// what was marked, said for a few seconds
let toldFor;
function tell(text) {
  $('told').textContent = text;
  clearTimeout(toldFor);
  toldFor = setTimeout(() => $('told').textContent = '', 4000);
}

// While the song plays, mark the word just sung: the listener takes a moment to press. Paused, mark or unmark
// the selected one.
function markWord() {
  if (aligning || !doc) return;
  const w = player.paused ? selected : words.findLast(w => w.data.start <= player.heard - HEARD * player.rate);
  if (!w) return;
  setMarked([w], !player.paused || !w.marked);
  tell(`${w.marked ? 'Marked' : 'Unmarked'} “${w.data.text}”`);
  show();
}

// Shift-click: mark the words from the selected one to `w`, or, all of them being marked, unmark them.
function markStretch(from, w) {
  const stretch = words.slice(Math.min(from.i, w.i), Math.max(from.i, w.i) + 1);
  setMarked(stretch, !stretch.every(o => o.marked));
  select(w);
}

// How far a run of neighbouring words can move earlier and later: up to GAP short of the words
// around it. Words already closer than that are not brought closer still.
function room(group) {
  const first = group[0], last = group[group.length - 1];
  const before = words[first.i - 1], after = words[last.i + 1];
  return [first.data.start - (before ? before.data.start + GAP : 0),
          (after ? after.data.start - GAP : doc.duration) - last.data.start].map(r => Math.max(0, r));
}

// what "move the line" moves: the stretch selected, if there is one
const lineOrStretch = () => picked().length > 1 ? picked() : lines[selected.line];

// move the starts of such a run by one step. Only its first word stops being flagged: moving a line
// is a rough move, which does not say that each of its words is now right.
function nudge(group, direction, step) {
  if (aligning) return;
  const delta = direction * ms(Math.min(step, room(group)[direction < 0 ? 0 : 1]));
  if (!delta) return;
  const changes = group.map(w => [w, editable(w)]);
  for (const w of group) {
    w.data.start = ms(w.data.start + delta);
  }
  unflag(group[0]);
  unpush(group);
  remember(changes, {byHand: group});
  anchor = 'start';
  follow = false;  // on the word, which the replay is about to leave behind
  show();
  replay(false);
}

// Move the selected word's end by one step, between the shortest highlight and the next word's start.
function nudgeEnd(direction, step) {
  const w = selected, [least, most] = endRange(w);
  if (aligning || most < least) return;
  const shown = shownEnd(w), end = shownEnd(w, shown + direction * step);
  if (end === shown) return;
  const before = editableWithEnd(w);
  Object.assign(w.data, {end, end_set: true});
  unflag(w);
  remember([[w, before]], {byHand: [w]});
  anchor = 'end';
  follow = false;
  show();
  replay(false);
}

// Move the words on one side of `w` just far enough to stay in order and GAP apart.
// They are flagged: their new times are only made up, so they still need to be tapped.
// `clear` is where the first of them must be clear of, in place of GAP from the start of `w`: its end
function push(w, side, clear) {
  const moved = [];
  for (let i = w.i + side; words[i]; i += side) {
    const other = words[i];
    let limit = ms(words[i - side].data.start + side * GAP);
    if (clear !== undefined && i === w.i + side) {
      limit = Math.max(limit, Math.min(clear, ms(doc.duration - (words.length - i) * GAP)));
    }
    if (side * (other.data.start - limit) >= 0) break;
    moved.push([other, editable(other)]);
    Object.assign(other.data, {start: limit, checked: undefined, seen: undefined,
                               flags: [...new Set([...(other.data.flags || []), 'pushed'])]});
  }
  return moved;
}

// Put a word's start at `t`, however far that is, pushing the words in its way: the edit, for the undo history.
function startAt(w, t, pinning = true) {
  const before = editable(w);
  // within the song, leaving room for the words on either side
  w.data.start = ms(Math.max(w.i * GAP, Math.min(t, doc.duration - (words.length - 1 - w.i) * GAP)));
  (pinning ? markChecked : unflag)(w);
  return [[w, before], ...push(w, -1), ...push(w, 1)];
}

// The moment a tap means: the one being heard, less the reaction time.
const tapped = () => player.time - correction * player.rate;

// Set the selected word's start to the moment being heard, and move on while the song plays.
function tap() {
  if (!selected || player.paused || aligning) return;
  const w = selected;
  remember(startAt(w, tapped()), {byHand: [w]});
  selected = words[w.i + 1] || w;
  show();
}

// The same for the selected word's whole line: its first word starts now, and the next line's is selected.
function tapLine() {
  if (!selected || player.paused || aligning) return;
  const line = lines[selected.line];
  remember(startAt(line[0], tapped()), {byHand: [line[0]]});
  selected = (lines[selected.line + 1] || line)[0];
  show();
}

// Send the selected word to the playhead, as found by ear: it is taken as it is, with no reaction correction.
function moveHere() {
  if (!selected || drag || aligning) return;
  remember(startAt(selected, player.time), {byHand: [selected]});
  anchor = 'start';
  follow = false;
  show();
  replay(false);
}

function playPause() {
  if (player.paused) player.play();
  else player.pause();
}

// Go back or forward in the song; the view follows to where it lands.
function skip(by) {
  follow = true;
  player.time = Math.max(0, Math.min(player.time + by, doc.duration));
}

// Play the selected word's line, to hear it in context. After an edit the view stays on the word.
function replay(followIt = true) {
  if (!selected) return;
  follow = followIt;
  held = !followIt && (player.paused || held);  // an earlier edit's replay may not have started yet
  player.time = Math.max(0, lines[selected.line][0].data.start - LEAD);
  player.play();
}

// a save on its way is of these words: they stay until it has arrived
const undoWaits = () => saving && !!history.at(-1)?.was;

function undo() {
  if (aligning || undoWaits()) return;
  const action = history.pop() || [];
  if (action.was) goBack(action.was);
  else {
    for (const [w, end] of action.alignedEnds ?? []) w.alignedEnd = end;
    for (const [w, fields] of action) restore(w, fields);
  }
  for (const w of action.unmarked || []) w.marked = true;
  for (const w of action.newlyMarked || []) w.marked = false;
  if (action.replaced) say();  // the edit is back
  show();
}

// Select the first marked or flagged word after the selected one, going round to the start of the song.
function nextToCheck() {
  const from = selected ? selected.i + 1 : 0;
  const next = [...words.slice(from), ...words.slice(0, from)].find(toCheck);
  if (!next) return;
  if (!document.body.classList.contains('edit')) $('toggle').click();  // from the preview: the editor first
  select(next);
  next.button.scrollIntoView({block: 'center'});
  replay();
}

// Select the next word the re-time moved, or the one before (-1): the furthest moved first, going round. From a word
// it did not move, next starts at the furthest and previous at the least.
function stepChange(by) {
  const moved = movedByRetime().sort((a, b) => b.by - a.by).map(({word}) => word);
  const from = moved.indexOf(selected);
  const w = moved.at(from < 0 ? (by > 0 ? 0 : -1) : (from + by) % moved.length);
  if (!w) return;
  select(w);
  w.button.scrollIntoView({block: 'center'});
}

function discard() {
  if (aligning || !confirm('Discard all unsaved changes?')) return;
  const first = history.find(action => action.was);
  if (first) goBack(first.was);
  words.forEach(putBack);
  for (const w of words) w.marked = w.kept;
  history = [];
  inRender = [];
  keepDraft(null);
  // after a failed render the server may hold what was just discarded
  if (!rendering) say(...(renderFailed ? ['Discarded. Save to make the video from these times.'] : []));
  show();
}

// Take the server's end times and review list, keeping the starts, and the ends set here since
// the last save, as they are. Ends must never go stale: see serverEnd above.
async function pullServerEnds() {
  const server = await getJSON(C.timing);
  const theirs = server.lines.flatMap(l => l.words);
  for (const w of words) {
    const their = theirs[w.serverAt];
    if (their?.text === w.data.text) adoptServerEnd(w, their.end);
  }
  noteSavedByHand(server);
  // the server's review list goes by line and place: of no use while the lyrics here are others
  const texts = d => JSON.stringify(d.lines.map(l => l.words.map(w => w.text)));
  if (!history.some(action => action.was) && texts(server) === texts(doc)) flagged = flagKeys(server);
}

// lines and break bars move with the timing, and the tracks' addresses with the model: read this page again
async function refreshScreen() {
  const r = await fetch(location.href, {cache: 'no-store'});
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const fresh = config(new DOMParser().parseFromString(await r.text(), 'text/html'));
  Object.assign(C, {lines: fresh.lines, bars: fresh.bars, audio: fresh.audio, tracks: fresh.tracks,
    splitTracks: fresh.splitTracks, mix: fresh.mix});
}

// next to Save, in the panel and in the preview
function say(...content) {
  $('status').replaceChildren(...content);
  $('preview-status').replaceChildren(...content.map(c => c.cloneNode?.(true) ?? c));
}

async function save() {
  saving = true;
  say('Saving…');
  show();
  let going, before;  // what goes out, and what was saved until then
  let job;  // as it was before this save: its render may be cancelled before the page first asks about it
  const marking = writing;  // marks on their way go first
  setWhileSaving = new Map();
  // Marks made from now on are stored at once too, unless this save changes the words' places: then after it
  let arrived = () => {};
  const texts = list => JSON.stringify(list.map(w => w.data.text));
  if (texts(words) !== texts(serverLines.flat())) saveSent = new Promise(done => arrived = done);
  try {
    await marking;
    await pullServerEnds();
    job = await getJSON(C.job);
    const sent = new Set(history);
    going = sending();
    const removed = removedWords();
    before = {rows: lastSavedLines, layout: savedLayout, words: new Map([...words, ...removed].map(w => [w, {
      saved: w.saved, end: savedEnd(w), listed: w.wasListed ?? listed(w), changed: removed.includes(w) || differs(w)}]))};
    await getJSON(C.timing, {method: 'PUT', headers: {'Content-Type': 'application/json'},
                             body: JSON.stringify(doc)});
    markSaved(going);
    setWhileSaving = null;
    arrived();
    keepDraft(null);  // text typed for an alignment that never came through is out of date
    history = history.filter(edit => !sent.has(edit));
    inRender = [...sent];
  } catch (e) {
    setWhileSaving = null;
    arrived();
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
  // if either fails, the next save pulls the ends again and a reload brings the preview up to date
  stale = false;
  await Promise.all([pullServerEnds(), refreshScreen()]).catch(e => {
    stale = true;
    console.error(e);
  });
  show();
  await followRender(false, job);
  if (renderFailed) unsave(going, before);
}

// The render of a save failed: its changes are listed again, to be saved once more.
function unsave(sent, before) {
  lastSavedLines = before.rows;
  savedLayout = before.layout;
  for (const [w, {saved, end, listed, changed}] of before.words) {
    if (changed) Object.assign(w, {saved, savedEnd: sent.words.get(w)?.end === end ? undefined : end, savedListed: listed});
  }
  // the edits made since the save did not find the words it had changed as they are saved after all
  for (const change of history.flat()) if (before.words.get(change[0])?.changed) change[2] = false;
  history = [...inRender, ...history];
  inRender = [];
  show();
}

// Follow the job until its render is over. `refused` says a save was turned down because of it. `before` is the
// job as last seen before that render was over, if it was.
async function followRender(refused, before, forKey = false) {
  rendering = true;
  show();
  let job, waited = false;
  for (;;) {
    try {
      job = await getJSON(C.job);
      if (job.status !== 'queued' && job.status !== 'running') break;
      waited = true;
      const task = percent(job) + (job.action === 'separate' ? 'Separating again…'
        : job.action === 'upload' ? 'Uploading to YouTube…' : job.action === 'split' ? 'Splitting the backing vocals…'
        : 'Rendering the new video…');
      tabTitle(task);
      // the status may be saying something else, as why a save was turned down: only progress is written over
      const said = $('status').textContent;
      if (!said || /(Rendering the new video|Separating again|Uploading to YouTube|Splitting the backing vocals)…$/.test(said)) say(task);
      before ??= job;
    } catch (e) {
      if (e.status && e.status < 500) {
        job = {status: 'failed', error: e.message};
        break;
      }
    }
    await new Promise(done => setTimeout(done, 1000));
  }
  rendering = false;
  videoKey = job.video_key ?? videoKey;
  videoBacking = job.video_backing ?? videoBacking;
  if (job.split && !split) {
    split = true;
    showSplit();
    sound();
  }
  // cancelling puts back the outcome there was before, so the status alone does not tell
  const uploaded = before?.action === 'upload';
  // by aligning or uploading started elsewhere: there was no render
  const noRender = uploaded || before?.action === 'align' || before?.action === 'split';
  const cancelled = job.status === 'cancelled' || !!before && !noRender && job.cancelled_at !== before.cancelled_at;
  const undone = cancelled || job.status !== 'done';
  // Only a video that lacks the saved timings is something to save again: one asked for in another key is not.
  // (A job that could not be asked about says nothing of its video: offer the save.)
  renderFailed = undone && (job.video_behind ?? true);
  if (cancelled || !waited || uploaded) tabTitle();
  else tabDone(undone ? '✗ Render failed' : '✓ Video ready');
  const again = job.action === 'separate';  // new tracks, not just a new video
  if (again && !undone) {
    forgetWave();
    await refreshScreen().then(sound).catch(() => { stale = true; });
  }
  if (again && undone) {
    say(cancelled ? 'Separating again was cancelled.' : 'Separating again failed: ' + job.error);
  } else if (undone && (forKey || !renderFailed)) {  // nothing is waiting to be saved: it is asked for again
    say(cancelled ? 'Making the video was cancelled.' : 'The video could not be made: ' + job.error);
  } else if (cancelled) {
    say('The render was cancelled. Your changes are kept: save to render them.');
  } else if (renderFailed) {
    say('Render failed: ' + job.error + '. Your changes are kept: save to try again.');
  } else if (refused) {
    say('Your changes are still not saved: you can save them now.');
  } else if (uploaded || before?.action === 'split') {
    say('');
  } else {
    const link = Object.assign(document.createElement('a'), {href: C.video, textContent: 'Download video'});
    say('New video ready. ', link, stale ? ' Reload the page to update the preview.' : '');
  }
  show();
}

// what is said of the two runs that re-time words: aligning again, and fixing the marked ones
const RUNS = {
  align: {done: 'Aligned',verb: 'align', name: 'Aligning again', starting: 'Aligning again…', running: 'Aligning…',
          refused: 'Not aligned'},
  fix: {done: 'Fixed', verb: 'fix', name: 'Fixing the marked words', starting: 'Fixing marked words…', running: 'Fixing marked words…',
        refused: 'Not fixed'},
};
const runOf = job => RUNS[job.fixing ? 'fix' : 'align'];

// how the job waits or runs, while its words are aligned again or the marked ones fixed
function progress(job) {
  if (job.cancelling) return 'Cancelling…';
  const run = runOf(job);
  if (job.status === 'queued') return `Waiting to ${run.verb}, number ${job.position} in the queue…`;
  return (job.fixing ? '' : percent(job)) + run.running;
}
// how far the job is, to start a text with: nothing where the server cannot tell
const percent = job => job.fraction == null ? '' : `${Math.floor(job.fraction * 100)} % `;

// The tab's title tells of the task under way, for a person who is on another tab. One that ended while they
// were away blinks there until they come back.
const TITLE = document.title;
let blink = null;
function tabTitle(task) {
  clearInterval(blink);
  blink = null;
  document.title = task ? `${task} · ${TITLE}` : TITLE;
}
function tabDone(outcome) {
  tabTitle();
  if (!document.hidden) return;
  tabTitle(outcome);
  const told = document.title;
  blink = setInterval(() => { document.title = document.title === told ? TITLE : told; }, 1000);
}
addEventListener('visibilitychange', () => { if (!document.hidden && blink) tabTitle(); });

// Have the server align the words again around the pinned ones, with new lyrics if given, and take the result as
// unsaved changes. True if that went well.
// Words edited by hand and not pinned would be moved: the person is asked first what to do about them.
async function alignAgain(lyrics = null) {
  if (aligning || saving || rendering || drag) return false;
  const n = editedByHand().length;
  let pinning;  // the edit that pinned them for this run
  if (n) {
    const answer = await askUnpinned(n);
    if (answer !== 'pin' && answer !== 'align') return false;
    if (answer === 'pin') {
      pinChanged();
      pinning = history.at(-1);
    }
  }
  const done = await retime({lyrics}, RUNS.align);
  // a run that was refused, failed or cancelled says that nothing was changed: take the pins back
  if (!done && pinning && history.at(-1) === pinning) undo();
  return done;
}

// 'pin', 'align', or anything else to leave things as they are
function askUnpinned(n) {
  const dialog = $('unpinned');
  $('unpinned-count').textContent = `${count(n, 'word')} you edited by hand ${n === 1 ? 'is' : 'are'} not pinned. `
    + `Aligning again can move ${n === 1 ? 'it' : 'them'}.`;
  dialog.returnValue = '';  // closing with Escape leaves it as it is
  dialog.showModal();
  return new Promise(done => dialog.addEventListener('close', () => done(dialog.returnValue), {once: true}));
}

// Have the AI move the marked words, and no others: the result comes as that of aligning again does.
const fixMarked = () => retime({marked: words.filter(w => w.marked).map(w => w.i)}, RUNS.fix);

async function retime(asked, run) {
  const {starting, refused} = run;
  if (aligning || saving || rendering || drag) return false;
  aligning = true;
  retiming = run;
  say(starting);
  tabTitle(starting);
  show();
  let job;
  try {
    await writing;  // a mark on its way is then stored, not a change to send along
    await pullServerEnds();  // an end of ours the server has since replaced must not pass for set by hand
    marksIntoDoc();
    keepByHand();
    job = await getJSON(C.align, {method: 'POST', headers: {'Content-Type': 'application/json'},
                                  body: JSON.stringify({timing: doc, ...asked})});
  } catch (e) {
    say(`${refused}: ${e.message}. Nothing was changed.`);
    aligning = false;
    tabDone('✗ ' + refused);
    show();
    return false;
  }
  return followAlign(job);
}

// Follow the job until it is done, then take its result. `first` is the job as first seen aligning or fixing,
// by a page `reloaded` since it was asked for.
async function followAlign(first, reloaded) {
  aligning = true;
  retiming = runOf(first);
  show();
  let job = first;
  while (job.status === 'queued' || job.status === 'running') {
    say(progress(job));
    tabTitle(progress(job));
    $('align-cancel').disabled = job.cancelling;
    $('align-cancel').title = job.cancelling ? 'Cancelling…' : '';
    await new Promise(done => setTimeout(done, 1000));
    try {
      job = await getJSON(C.job);
    } catch (e) {
      if (e.status && e.status < 500) job = {status: 'failed', align_error: e.message, cancelled_at: first.cancelled_at};
    }
  }
  const {name, refused, done: outcome} = runOf(first);
  let done = false;
  try {
    if (job.cancelled_at !== first.cancelled_at) {
      say(`${name} was cancelled. Nothing was changed.`);
    } else if (job.align_error) say(`${refused}: ${job.align_error}. Nothing was changed.`);
    else {
      const result = await getJSON(C.align);
      if (result.unfixed) takeFix(result, reloaded);
      else {
        const skipped = result.review_skipped;
        const unheard = result.second_skipped;
        delete result.review_skipped;  // said once here: neither is part of the document
        delete result.second_skipped;
        const moved = takeAligned(result, reloaded);
        say((moved ? 'Aligned again. Check the result, then save.' : 'Aligned again: no word moved.')
          + (unheard ? ` ${unheard}. Word ends are estimates.` : '')
          + (skipped ? ` The AI review was skipped: ${skipped}` : ''));
        keepDraft(null);  // the lyrics have moved on from what was typed
      }
      done = true;
    }
  } catch (e) {
    say(`${refused}: ${e.message}. Nothing was changed.`);
  }
  aligning = false;
  if (job.cancelled_at !== first.cancelled_at) tabTitle();
  else tabDone(done ? '✓ ' + outcome : '✗ ' + refused);
  show();
  return done;
}

// Take the result of Fix marked, which says how many marked words moved ("fixed") and which did not ("unfixed",
// counted through the song). Those stay marked. The others lose their mark, which is stored as lost by a save.
function takeFix(result, reloaded) {
  const {fixed, unfixed} = result;
  delete result.fixed;  // said once here: neither is part of the document
  delete result.unfixed;
  const marks = words.filter(w => w.marked);
  // with nothing moved there is nothing to take, and an earlier re-time's comparison stays. A reloaded page takes
  // the result all the same: it has the unsaved edits that were sent with the request
  const taken = (fixed || reloaded) && takeAligned(result, reloaded);
  // a reloaded page does not know which words were asked for: takeAligned has taken the marks the result takes off
  const moved = reloaded ? (taken ? history.at(-1).unmarked : []) : marks.filter(w => !unfixed.includes(w.i));
  if (taken) {
    history.at(-1).unmarked = moved;  // for undo
    history.at(-1).versions.fixed = new Set(moved);
  }
  for (const w of moved) w.marked = false;
  const n = unfixed.length;
  const left = `use Move word here on ${n > 1 ? 'each' : 'it'}, then Align again`;
  const plural = k => `${k} marked word${k > 1 ? 's' : ''}`;
  if (!fixed) say(`No marked word moved: ${left}. Nothing was changed.`);
  else if (!n) say(`Fixed ${plural(fixed)}. Check the result, then save.`);
  else {
    say(`Fixed ${fixed} of ${plural(fixed + n)}. ${n} did not move and stay${n > 1 ? '' : 's'} marked: ${left}. `
      + 'Check the result, then save.');
  }
}

// the lyrics as the box holds them: one sung line per line, a blank line between sections
const lyricsText = () => doc.lines.map((l, i) => (i && l.section !== doc.lines[i - 1].section ? '\n' : '')
  + l.words.map(w => w.text).join(' ')).join('\n');
// what of a text makes a difference to its lyrics: not the spaces, nor how many lines are blank
const tidy = text => text.split('\n').map(line => line.trim().split(/\s+/).join(' ')).join('\n')
  .replace(/\n{2,}/g, '\n\n').trim();

// text typed but not yet taken, kept by the browser too: a reload may come before the aligner is done
const draftKey = () => 'karaoke.lyrics.' + C.job;
function draft() {
  try { return JSON.parse(sessionStorage.getItem(draftKey())); } catch (e) { return null; }
}
function keepDraft(text) {
  try {
    if (text === null) sessionStorage.removeItem(draftKey());
    else sessionStorage.setItem(draftKey(), JSON.stringify({text}));
  } catch (e) {}  // storage may be turned off
}

function editLyrics() {
  $('lyrics-text').value = draft()?.text ?? lyricsText();
  $('lyrics').showModal();
}

// Align again with the lyrics in the box, unless they are as they were. The text is kept until that went well.
function applyLyrics() {
  const text = $('lyrics-text').value;
  $('lyrics').close();
  if (tidy(text) === tidy(lyricsText())) {
    keepDraft(null);
    return;
  }
  keepDraft(text);
  alignAgain(text);
}

// how far something that fades in from `from` and out until `to` is visible at time t
const faded = (t, from, fadeIn, to, fadeOut) => Math.max(0, Math.min(1, (t - from) / fadeIn, (to - t) / fadeOut));

// The opacity along a run-up bar faded to `f`, from its front back to its tail, `length` long and with `edge` before
// the front. The video stacks boxes that all end at the front and fades each of them, which is not a fade of the
// whole: this stacks the same opacities, so the bar comes and goes as it does there.
function stacked(f, length, edge, steps, px) {
  let clear = 1;  // how much shows through the boxes so far
  const under = [];
  for (let k = 0; k < steps; k++) {
    clear *= 1 - f / (steps - k);
    under.push(1 - clear);  // where k + 1 boxes overlap
  }
  const stops = [];
  for (let k = steps - 1; k >= 0; k--) {  // the front has them all
    const from = k === steps - 1 ? 0 : edge + length * (1 - (k + 1) / steps);
    stops.push(`rgb(0 0 0 / ${ms(under[k])}) ${from * px}px ${(edge + length * (1 - k / steps)) * px}px`);
  }
  return `linear-gradient(to left, ${stops.join(', ')})`;
}

// Draw the run-up bar of one position at time t, in the video's px. Its front slides to the line's first
// letter, the tail behind it but never behind where the travel started; then the tail catches up.
function runUp(bar, n, t) {
  const {time, travel, tail, shrink, fadeIn, edge, steps} = C.runUpShape;
  const i = C.lines.findIndex(l => l.slot === n && l.runUp && t >= l.runUp.at - time && t < l.runUp.at + shrink);
  const word = i >= 0 && previewLines()[i]?.[0].span;
  bar.style.opacity = 0;
  if (!word || !word.isConnected) return;
  const {at, y, h} = C.lines[i].runUp, stage = $('stage').getBoundingClientRect();
  const px = stage.width / C.width;
  // the browser's text is not quite as wide as the video's: take the letter from the page
  const letter = (word.getBoundingClientRect().left - stage.left) / px;
  let front = letter, length = tail, from = letter - tail, opacity;
  if (t < at) {
    front -= travel * (at - t) / time;
    from = Math.max(letter - travel, front - tail);
    opacity = Math.min(1, (t - at + time) / fadeIn);
  } else {
    opacity = 1 - (t - at) / shrink;
    length *= opacity;
    from = front - length;
  }
  Object.assign(bar.style, {
    opacity: 1, left: from * px + 'px', width: (front - from + edge) * px + 'px',
    top: (y - edge) * px + 'px', height: (h + 2 * edge) * px + 'px',
    borderWidth: [edge, edge, edge, 0].map(e => e * px + 'px').join(' '),
    maskImage: stacked(opacity, length, edge, steps, px),  // of the whole bar, also what is not yet out
  });
}

// The lines whose text the preview shows: these, unless they are not made up as the saved ones are.
const sameLines = (a, b) => a.length === b.length
  && a.every((line, i) => line.length === b[i].length && line.every((w, k) => w === b[i][k]));
const previewLines = () => sameLines(lines, serverLines) ? lines : serverLines;

// draw the video's picture as it is at time t, from the times the server worked out
function preview(t) {
  slots.forEach((slot, n) => {
    // no two lines are ever in one position at once
    const i = C.lines.findIndex(l => l.slot === n && t >= l.show && t < l.hide), l = C.lines[i];
    const row = previewLines()[i], spans = l && row ? row.map(w => w.span) : [];
    // replaced only on a change, as this runs every frame
    if (slot.children.length !== spans.length || spans.some((s, k) => slot.children[k] !== s)) {
      slot.replaceChildren(...spans.flatMap((s, k) => k ? [' ', s] : [s]));
    }
    if (l) {
      slot.style.fontSize = 100 * l.size / C.width + 'cqw';
      slot.style.opacity = faded(t, l.show, C.fade, l.hide, C.fade);
    }
    runUp(runUps[n], n, t);  // once the line is laid out, to measure where it starts
  });
  // full at its end, then out as the lyrics come, as in the video
  const bar = C.bars.find(b => t >= b.start && t < b.full + C.fade), box = $('bar');
  box.style.opacity = bar ? faded(t, bar.start, C.barFade, bar.full + C.fade, C.fade) : 0;
  if (!bar) return;
  box.style.top = 100 * bar.y / C.height + '%';
  $('fill').style.width = 100 * Math.min(1, (t - bar.start) / (bar.full - bar.start)) + '%';
}

// set the player up for the mode and the choices made in edit mode
function sound() {
  const editing = document.body.classList.contains('edit');
  if (editing) editPlayer.load(vocals ? C.mix : C.audio);
  else singPlayer.load(...(split ? C.splitTracks : C.tracks));
  player.use(editing ? editPlayer : singPlayer);
  player.rate = editing ? speed : 1;
  $('vocals').setAttribute('aria-pressed', vocals);
  for (const b of $('speeds').querySelectorAll('button')) b.setAttribute('aria-pressed', +b.dataset.rate === speed);
}

// When the song reaches another line, bring it into view in the list, unless it is there already.
function scrollToSung() {
  if (!document.body.classList.contains('edit')) return;
  const i = Math.max(0, lines.findLastIndex(l => l[0].data.start <= player.time));
  if (i === sungLine) return;
  sungLine = i;
  const row = lines[i][0].button.parentElement, r = row.getBoundingClientRect();
  // the timeline lies above the list; on a phone it is one of the tools, and the buttons are under the list
  const top = $(docked.matches ? 'tools' : 'timeline').getBoundingClientRect().bottom;
  const floor = docked.matches ? $('actions').getBoundingClientRect().top : player.top;
  if (r.top < top || r.bottom > floor) {
    row.scrollIntoView({block: 'center'});
  }
}

// m:ss
const clock = t => Math.floor(t / 60) + ':' + String(Math.floor(t % 60)).padStart(2, '0');

// the sing-along player's controls, as it is now
function showSing() {
  const length = singPlayer.duration || doc.duration, t = singPlayer.time, seek = $('seek');
  const times = singPlayer.failed ? 'No audio: press Play to retry' : clock(t) + ' / ' + clock(length);
  if ($('sing-time').textContent !== times) $('sing-time').textContent = times;
  seek.max = length;
  seek.value = t;
  seek.setAttribute('aria-valuetext', clock(t));
}

function tick(now) {
  showSing();
  scrollDrag(now);
  preview(player.heard);
  followPlayhead();
  highlightSung();
  scrollToSung();
  requestAnimationFrame(tick);
}

$('toggle').onclick = () => {
  const editing = document.body.classList.toggle('edit');
  $('toggle').textContent = editing ? '← Back to preview' : 'Edit timing';  // where it goes
  sungLine = -1;
  if (editing) leaveFullScreen();  // it is the player's: the editor has no button to leave it
  arrange();
  sound();
  wantWave();
};
$('vocals').onclick = () => { vocals = !vocals; sound(); };
try { showWave = localStorage.getItem(WAVE) !== 'off'; } catch (e) {}  // storage may be turned off
$('wave-switch').setAttribute('aria-pressed', showWave);
$('wave-switch').onclick = () => {
  showWave = !showWave;
  $('wave-switch').setAttribute('aria-pressed', showWave);
  try { localStorage.setItem(WAVE, showWave ? 'on' : 'off'); } catch (e) {}
  drawWave();
  wantWave();
};
try {
  for (const key of JSON.parse(localStorage.getItem(HIDDEN_ROWS)) ?? []) hiddenRows.add(key);
} catch (e) {}  // storage may be turned off
for (const box of $('options').querySelectorAll('input[data-row]')) {
  box.checked = !hiddenRows.has(box.dataset.row);
  box.onchange = () => {
    hiddenRows[box.checked ? 'delete' : 'add'](box.dataset.row);
    try { localStorage.setItem(HIDDEN_ROWS, JSON.stringify([...hiddenRows])); } catch (e) {}
    drawTimeline();
  };
}
$('settings').onclick = $('sing-settings').onclick = () => $('options').showModal();
// Mark and Next to check can be put away in the sing-along player, for those who only sing. Their keys stay.
const NO_REVIEW = 'karaoke-no-review-buttons';
function showReviewButtons(on) {
  $('review-buttons').checked = on;
  document.body.classList.toggle('no-review', !on);
}
try { showReviewButtons(!localStorage.getItem(NO_REVIEW)); } catch (e) {}  // storage may be turned off
$('review-buttons').onchange = () => {
  const on = $('review-buttons').checked;
  showReviewButtons(on);
  try { on ? localStorage.removeItem(NO_REVIEW) : localStorage.setItem(NO_REVIEW, '1'); } catch (e) {}
};
// the track's size varies with the screen, and it has none while the preview is shown
new ResizeObserver(drawWave).observe($('track'));
for (const b of $('speeds').querySelectorAll('button')) b.onclick = () => { speed = +b.dataset.rate; sound(); };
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
$('play').onclick = $('sing-play').onclick = playPause;
// The whole page goes full screen, so that the lyrics come with all the controls. Where the browser cannot (an
// iPhone's), the button stays hidden.
const fullScreen = $('full-screen');
fullScreen.hidden = !document.fullscreenEnabled;
const leaveFullScreen = () => { if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); };
fullScreen.onclick = () => {
  if (document.fullscreenElement) leaveFullScreen();
  else document.documentElement.requestFullscreen().catch(() => {});
};
document.addEventListener('fullscreenchange', () => {
  fullScreen.title = document.fullscreenElement ? 'Exit full screen' : 'Full screen';
  fullScreen.setAttribute('aria-label', fullScreen.title);
  wake();
});
// Full screen, the controls of the sing-along player go away while the song plays and nothing is touched.
let idleTimer;
function wake() {
  clearTimeout(idleTimer);
  document.body.classList.remove('idle');
  idleTimer = setTimeout(() => {
    if (document.fullscreenElement && !player.paused && !document.body.classList.contains('edit') && !$('options').open) {
      document.body.classList.add('idle');
    }
  }, 3000);
}
for (const event of ['pointermove', 'pointerdown', 'keydown']) {
  // marking a word by its key does not call for the controls
  addEventListener(event, e => { if (e.key !== 'w' && e.key !== 'W') wake(); }, true);
}
$('seek').oninput = () => {
  follow = true;
  player.time = +$('seek').value;
};
function setVocals(percent) {
  singPlayer.vocalVolume = percent / 100;
  $('vocal-percent').textContent = percent + '%';
}
try { $('vocal-volume').value = localStorage.getItem(VOCALS) ?? 0; } catch (e) {}  // storage may be turned off
setVocals(+$('vocal-volume').value);
function setBacking(percent) {
  singPlayer.backingVolume = percent / 100;
  $('backing-percent').textContent = percent + '%';
}
try { $('backing-volume').value = localStorage.getItem(BACKING) ?? 100; } catch (e) {}
setBacking(+$('backing-volume').value);
$('backing-volume').oninput = () => {
  setBacking(+$('backing-volume').value);
  try { localStorage.setItem(BACKING, $('backing-volume').value); } catch (e) {}
};
$('vocal-volume').oninput = () => {
  setVocals(+$('vocal-volume').value);
  try { localStorage.setItem(VOCALS, $('vocal-volume').value); } catch (e) {}
};
// The key, kept with the karaoke: sent as it is pressed. Edit mode plays the original whatever it is.
let keySaving = null;  // the sending of it, until it is over
function showKey() {
  const key = singPlayer.key;
  $('key-reset').textContent = 'Key ' + (key > 0 ? '+' : key < 0 ? '−' : '') + Math.abs(key);
  $('key-reset').disabled = !key || !singPlayer.shifts;
  $('key-down').disabled = key <= -KEYS || !singPlayer.shifts;
  $('key-up').disabled = key >= KEYS || !singPlayer.shifts;
  showMakeVideo();
}
// offered while the karaoke is not to sound as its video does
function showMakeVideo() {
  const sameKey = singPlayer.key === videoKey;
  $('make-video').hidden = sameKey && backing === videoBacking;
  $('make-video').textContent = !sameKey ? 'Make video in this key'
    : `Make video ${backing ? 'with' : 'without'} backing vocals`;
  $('make-video').disabled = $('split').disabled = saving || aligning || rendering || splitting;
}
// one slider for the vocals until they are split, then one each
function showSplit() {
  $('split').hidden = split || !C.canSplit;
  $('backing-label').hidden = $('video-backing').hidden = !split;
  $('vocals-name').textContent = split ? 'Lead' : 'Vocals';
  $('video-backing-box').checked = backing;
  document.body.classList.toggle('split', split);
  showMakeVideo();
}
// one request at a time, so that an earlier press never arrives after a later one
function saveKey() {
  return keySaving ??= sendKey().finally(() => keySaving = null);
}
async function sendKey() {
  $('told').textContent = '';
  while (singPlayer.key !== savedKey || backing !== savedBacking) {
    const key = singPlayer.key, on = backing, keyNow = key !== savedKey;
    try {
      const r = await fetch(keyNow ? C.keyUrl : C.backingUrl, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(keyNow ? {key} : {on}), keepalive: true});  // sent even if the page is closed at once
      if (!r.ok) throw new Error('HTTP ' + r.status);
      if (keyNow) savedKey = key;
      else savedBacking = on;
    } catch (e) {
      console.error(e);
      $('told').textContent = keyNow ? 'The key could not be saved. Press − or + to try again.'
        : 'The setting could not be saved. Tick the box again to retry.';
      break;
    }
  }
}
$('video-backing-box').onchange = () => {
  backing = $('video-backing-box').checked;
  showMakeVideo();
  saveKey();
};
// Have the server tell the backing vocals apart from the lead, and play them apart once it has.
async function splitVocals() {
  splitting = true;  // one press is enough
  showMakeVideo();
  let job;
  try {
    job = await getJSON(C.splitUrl, {method: 'POST'});
  } catch (e) {
    $('told').textContent = 'The backing vocals could not be split: ' + e.message;
    splitting = false;
    showMakeVideo();
    return;
  }
  await followSplit(job);
}
async function followSplit(job) {
  splitting = true;
  showMakeVideo();
  while (job.status === 'queued' || job.status === 'running') {
    $('told').textContent = job.status === 'queued' ? `Waiting to split, number ${job.position} in the queue…`
      : percent(job) + 'Splitting the backing vocals…';
    await new Promise(done => setTimeout(done, 1000));
    try {
      job = await getJSON(C.job);
    } catch (e) {
      if (e.status && e.status < 500) job = {status: 'failed', split_error: e.message};
    }
  }
  splitting = false;
  split = job.split ?? split;
  $('told').textContent = split ? '' : job.split_error ? 'The backing vocals could not be split: ' + job.split_error
    : 'Splitting was cancelled.';
  showSplit();
  if (split && !document.body.classList.contains('edit')) sound();
}
$('split').onclick = splitVocals;
function setKey(semitones) {
  singPlayer.key = semitones;
  showKey();
  saveKey();
}
// The video is rendered in the key the server has, so the key is saved first.
async function makeVideo() {
  rendering = true;  // one press is enough
  show();
  await saveKey();
  let job;
  if (singPlayer.key === savedKey && backing === savedBacking) {
    try {
      job = await getJSON(C.renderUrl, {method: 'POST'});
    } catch (e) {
      say('The video could not be made: ' + e.message);
    }
  }
  if (job) return followRender(false, job, true);
  rendering = false;
  show();
}
$('make-video').onclick = makeVideo;
$('key-down').onclick = () => setKey(singPlayer.key - 1);
$('key-up').onclick = () => setKey(singPlayer.key + 1);
$('key-reset').onclick = () => setKey(0);
singPlayer.key = C.key;
showKey();
showSplit();
singPlayer.shifting.then(() => {
  showKey();
  if (!singPlayer.shifts) $('key').title = 'The key cannot be changed in this browser, or without HTTPS';
});
// The screen is kept on while the song plays, where the browser can do that. A browser takes the lock back from
// a page that is hidden, so it is asked for again when the page is back.
let wakeLock = null;  // the request for it, from asking until it is given up
function keepAwake() {
  const wanted = !player.paused && !document.hidden;
  if (wanted && !wakeLock) {
    const asked = wakeLock = navigator.wakeLock?.request('screen').then(lock => {
      lock.addEventListener('release', () => { if (wakeLock === asked) wakeLock = null; });
      return lock;
    }).catch(() => { wakeLock = null; });  // refused, as on a low battery: the next play asks again
  } else if (!wanted && wakeLock) {
    wakeLock.then(lock => lock?.release());  // it may not have been granted yet
    wakeLock = null;
  }
}
document.addEventListener('visibilitychange', keepAwake);
// "emptied": putting another track in the player stops it without a "pause"
for (const event of ['play', 'pause', 'emptied']) {
  player.on(event, () => {
    $('play').firstElementChild.textContent = $('sing-play').textContent = player.paused ? 'Play' : 'Pause';
    showMarkButton();
    keepAwake();
    wake();
  });
}
// a tap counts from the press: waiting for the release would make it late
for (const [id, act] of [['tap', tap], ['tap-line', tapLine], ['mark-word', markWord]]) {
  $(id).onpointerdown = e => { if (e.button === 0) act(); };
  $(id).onclick = e => { if (!e.detail) act(); };  // pressed without a pointer, as screen readers do
}
const step = e => e.altKey ? FINE : STEP;
$('line-earlier').onclick = e => nudge(lineOrStretch(), -1, step(e));
$('line-later').onclick = e => nudge(lineOrStretch(), 1, step(e));
$('start-earlier').onclick = e => nudge([selected], -1, step(e));
$('start-later').onclick = e => nudge([selected], 1, step(e));
$('end-earlier').onclick = e => nudgeEnd(-1, step(e));
$('end-later').onclick = e => nudgeEnd(1, step(e));
$('zoom-out').onclick = () => zoomBy(-1);
$('zoom-in').onclick = () => zoomBy(1);
$('track').onpointerdown = pressTrack;
$('track').onpointermove = moveOnTrack;
// the first click has put the playhead there: play from the word, or else from that moment
$('track').ondblclick = e => {
  if (!e.shiftKey) playFrom(wordAt(timeAt(e.clientX))?.data.start ?? timeAt(e.clientX));
};
$('track').onpointerup = e => liftFromTrack(e);
$('track').onpointercancel = $('track').onlostpointercapture = e => liftFromTrack(e, true);
$('track').addEventListener('wheel', wheel, {passive: false});
// a play asked for by a person has the view follow again
player.on('play', () => { follow = !held; held = false; });
for (const edge of ['start', 'end']) {
  const handle = $('edge-' + edge);
  handle.onpointerdown = e => grab(e, edge);
  handle.onpointermove = dragTo;
  handle.onpointerup = e => drop(false, e.clientX);
  handle.onpointercancel = handle.onlostpointercapture = () => drop(true);  // the latter comes after up too
}
$('align').onclick = () => alignAgain();
$('edit-lyrics').onclick = editLyrics;
$('fix').onclick = fixMarked;
$('lyrics-apply').onclick = applyLyrics;
$('lyrics-close').onclick = () => $('lyrics').close();
$('align-cancel').onclick = () => {
  $('align-cancel').disabled = true;
  $('align-cancel').title = 'Cancelling…';
  getJSON(C.cancel, {method: 'POST'}).catch(e => console.error(e));  // too late to cancel: the result comes
};
$('follow').onclick = followAgain;
$('move-here').onclick = moveHere;
$('next').onclick = nextToCheck;
$('prev-change').onclick = () => stepChange(-1);
$('next-change').onclick = () => stepChange(1);
$('replay').onclick = () => replay();
$('pin').onclick = pin;
$('pin-changed').onclick = pinChanged;
$('undo').onclick = undo;
$('save').onclick = $('preview-save').onclick = save;
$('discard').onclick = $('preview-discard').onclick = discard;
$('count').onclick = () => {
  $('tools').classList.toggle('listing');
  showChanges();
  revealed = null;  // opened: the selected word's entry is to be in view
  revealChange();
};
$('help').onclick = () => $('keys').showModal();
// from one help to the other: popovertarget would open it on top of this one
for (const link of document.querySelectorAll('[data-help]')) {
  link.onclick = () => {
    link.closest('.help').hidePopover();
    $(link.dataset.help).showPopover();
  };
}

// each control that a phone moves has a mark left where it was, to come back to
const marked = id => {
  const button = $(id), home = document.createComment(id);
  button.before(home);
  return [button, home];
};
const homes = DOCK.map(marked), tucked = TUCKED.map(marked);
const pinChangedButton = marked('pin-changed');  // there too: the bottom of the screen has no room for it
const gear = marked('settings');  // which a phone keeps with Align again: the tools have no room for it
const helpButton = marked('fix-help-button');  // there too, as a phone shows no heading for it to be beside
// what a re-time did: a phone puts the summary by Align again, and keeps the buttons with the count, to stay at
// hand down the lyrics
const summary = marked('summary'), stepper = marked('stepper');
// Mark and Next to check are under the video in the preview, and among the editor's controls in edit mode.
function arrange() {
  if (docked.matches) {
    $('actions').append(...homes.map(([button]) => button));
    $('sound').append(...tucked.map(([control]) => control));
    $('aligner').querySelector('.buttons').append(pinChangedButton[0], gear[0], helpButton[0]);
    $('aligner').append(summary[0]);
    $('count').after(stepper[0]);
    $('tools').append($('timeline'));  // to stay at the top with them
    $('lines').before($('aligner'));  // above the lyrics and scrolling with them: the top has no room for it
  } else {
    $('unsaved').before($('aligner'));
    for (const [control, home] of [...homes, ...tucked, pinChangedButton, gear, helpButton, summary, stepper]) home.after(control);
    $('main').prepend($('timeline'));
  }
  if (!document.body.classList.contains('edit')) $('under').prepend($('mark-word'), $('next'));
}
docked.onchange = arrange;
arrange();

// with one of these focused in the sing-along player, Enter and Space are left to it
const PRESSABLE = ['toggle', 'preview-save', 'preview-discard', 'split', 'make-video', 'video-backing-box', 'sing-settings',
  'full-screen'];
const pressable = target => PRESSABLE.includes(target.id) || !!target.closest?.('#info, #key');

// what is pressed with the mouse or a finger does not take the focus, so Space goes on playing and pausing
for (const bar of [$('sing'), $('under')]) {
  bar.addEventListener('mousedown', e => { if (e.target.closest('button, #video-backing')) e.preventDefault(); });
}

// capture, so the keys work and do not also seek when the audio control has focus
addEventListener('keydown', e => {
  const marking = (e.key === 'w' || e.key === 'W') && !e.ctrlKey && !e.metaKey && !e.altKey;
  if (!document.body.classList.contains('edit')) {  // the sing-along player has these keys
    if ($('options').open) return;
    if (marking && !e.repeat) markWord();
    if (!doc || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === ' ' && !pressable(e.target)) {
      if (!e.repeat) playPause();
    } else if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && e.target.type !== 'range') {
      skip(e.key === 'ArrowLeft' ? -SKIP : SKIP);
    // with nothing to check, Enter is left to what has the focus
    } else if (e.key === 'Enter' && !pressable(e.target) && words.some(toCheck)) {
      if (!e.repeat) nextToCheck();
    } else {
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    return;
  }
  const arrow = e.key.startsWith('Arrow');
  // Alt with left or right is Back and Forward in the browser: never while editing
  if (e.altKey && arrow) e.preventDefault();
  // with the list of keys open, keys are for the list; Alt is only for finer steps
  if ($('keys').open || $('lyrics').open || $('options').open || $('unpinned').open || document.querySelector('.help:popover-open') || e.altKey && !arrow) return;
  if (drag) {  // one edit at a time
    e.preventDefault();
    return;
  }
  // with Ctrl or ⌘ the arrows change the selected word's times, as they do with Alt or Shift
  const command = e.ctrlKey || e.metaKey;
  if (command && e.key.toLowerCase() === 'z' && !e.shiftKey) {
    undo();
  } else if (command && !arrow) {
    return;
  } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    const by = e.key === 'ArrowLeft' ? -1 : 1;
    if (!command && !e.altKey && !e.shiftKey) skip(by * SKIP);
    else if (!selected) return;
    else if (command && e.shiftKey) nudgeEnd(by, step(e));
    else nudge(e.shiftKey ? lines[selected.line] : [selected], by, step(e));
  } else if (e.key === ' ') {
    if (!e.repeat) playPause();  // a held key is one press
  } else if (e.key === 's' || e.key === 'S') {
    if (!e.repeat) tap();  // a held key is one tap
  } else if (e.key === 'l' || e.key === 'L') {
    if (!e.repeat) tapLine();
  } else if (e.key === 'f' || e.key === 'F') {
    followAgain();
  } else if (e.key === 'p' || e.key === 'P') {
    if (!e.repeat) pin();
  } else if (marking) {
    if (!e.repeat) markWord();
  } else if (e.key === 'Enter') {
    nextToCheck();
  } else if (e.key === '?') {
    $('keys').showModal();
  } else {
    return;
  }
  e.preventDefault();
  e.stopPropagation();
}, true);

// some browsers press a focused button when Space is let go
addEventListener('keyup', e => {
  if (e.key === ' ' && (document.body.classList.contains('edit') || !pressable(e.target)) && !$('lyrics').open && !$('options').open
      && !$('unpinned').open && !document.querySelector('.help:popover-open')) {
    e.preventDefault();
  }
}, true);

// asked by the list too, before it closes a song opened over it
function unsavedWork() { return !!(aligning || dirty()); }
addEventListener('beforeunload', e => {
  if (unsavedWork()) {
    e.preventDefault();
    e.returnValue = '';
  }
});

// Vocals and instrumental are cleared when storage runs out: opening this page rebuilds them.
// Wait for that; false if it failed.
async function rebuilt() {
  const info = $('info'), usual = info.textContent;
  const stopped = why => {
    tabDone('✗ No audio');
    const again = Object.assign(document.createElement('button'), {textContent: 'Try again'});
    again.onclick = () => location.reload();
    info.replaceChildren(why + ' ', again);
    return false;
  };
  let before;  // the job as first seen with the rebuild not ended
  let held = false;  // by an upload, during which cleared tracks are not rebuilt
  for (;;) {
    let job;
    try {
      job = await getJSON(C.job);
    } catch (e) {
      if (e.status && e.status < 500) throw e;
    }
    // cancelling puts back the outcome there was before, which may be an earlier rebuild's
    if (before && job && job.cancelled_at !== before.cancelled_at) return stopped('Rebuilding the audio was cancelled.');
    if (job?.action === 'upload' && (job.status === 'queued' || job.status === 'running') &&
        !job.files['instrumental.wav']) {
      held = true;
      info.textContent = percent(job) + 'Uploading to YouTube. The preview starts when it is done…';
      await new Promise(done => setTimeout(done, 1000));
      continue;
    }
    // opening the page again asks for the tracks the upload left cleared
    if (held && job && !job.files['instrumental.wav']) {
      location.reload();
      return false;
    }
    // separating again brings back tracks that were cleared, too, and so does making the video
    const bringing = job && (job.action === 'rebuild' ||
      ['separate', 'render', 'split'].includes(job.action) && !job.files['instrumental.wav']);
    if (job && !bringing) break;
    if (job?.status === 'done') break;
    // a separation that fails leaves them cleared: the reload that "Try again" does rebuilds them
    if (job?.status === 'failed') return stopped('Rebuilding the audio failed: ' + job.error);
    if (job?.status === 'queued' || job?.status === 'running') before ??= job;
    if (job) {
      const task = job.action === 'separate' ? 'Separating the song again.' : 'Rebuilding the audio of this karaoke.';
      info.textContent = percent(job) + task + ' The preview starts when it is ready…';
      tabTitle(percent(job) + task);
    }
    await new Promise(done => setTimeout(done, 1000));
  }
  info.textContent = usual;
  if (!before) tabTitle();
  else {
    tabDone('✓ Audio ready');
    await refreshScreen();  // the model may have changed while this page waited
  }
  return true;
}

rebuilt().then(async ready => {
  if (!ready) return;
  const d = await getJSON(C.timing);
  doc = d;
  flagged = flagKeys(d);
  $('stage').style.fontFamily = `"${C.font}", system-ui, sans-serif`;
  build();
  show();
  $('toggle').disabled = false;
  $('toggle').removeAttribute('title');
  $('sing').inert = false;
  if (location.hash === '#edit') $('toggle').click();  // the list's links to the editor
  else sound();
  requestAnimationFrame(tick);
  // words may be being aligned again; a render may be under way, or the last one may have failed
  try {
    let job = await getJSON(C.job);
    if (job.action === 'align' && (job.status === 'queued' || job.status === 'running')) {
      await followAlign(job, true);
      job = await getJSON(C.job);
    }
    if (job.action === 'split' && (job.status === 'queued' || job.status === 'running')) {
      await followSplit(job);
      job = await getJSON(C.job);
    }
    if (job.status !== 'done') followRender(false, job);
  } catch (e) {}
});
