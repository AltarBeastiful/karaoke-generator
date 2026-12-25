// PROTOTYPE
import {engines} from './engines.js';
const $ = id => document.getElementById(id);
let ctx, gains, shifter, sources = [], buffers, loaded = '', engine = 'signalsmith', key = 0;
let playing = false, offset = 0, startedAt = 0, busy = '', turn = 0;
const cache = new Map(), made = {};

const position = () => playing ? Math.min(offset + ctx.currentTime - startedAt, buffers[0].duration) : offset;
const name = t => `songs/${$('song').value}/${t}${engine === 'ffmpeg' && key ? key : ''}.m4a`;
async function fetched(url) {
  if (!cache.has(url)) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(url + ' ' + r.status);
    cache.set(url, await ctx.decodeAudioData(await r.arrayBuffer()));
    while (cache.size > 6) cache.delete(cache.keys().next().value);  // decoded audio is large
  }
  return cache.get(url);
}
function stop() { offset = position(); playing = false; for (const s of sources) s.stop(); sources = []; }
function start() {
  sources = buffers.map((b, i) => { const s = ctx.createBufferSource(); s.buffer = b; s.connect(gains[i]); s.start(0, offset); return s; });
  startedAt = ctx.currentTime; playing = true;
}
// load what the song, engine and key need, and put it in place
async function update() {
  const mine = ++turn, t0 = performance.now();
  busy = 'loading…'; render();
  try {
    if (!ctx) { ctx = new AudioContext(); gains = [ctx.createGain(), ctx.createGain()]; }
    const urls = [name('instrumental'), name('vocals')];
    let next = null;
    if (engine !== 'ffmpeg') next = made[engine] ??= await engines[engine](ctx);
    const fresh = urls.join() === loaded ? buffers : await Promise.all(urls.map(fetched));
    if (mine !== turn) return;
    next?.set(key);
    if (fresh !== buffers || next !== shifter) {
      const was = playing;
      if (was) stop();
      for (const g of gains) g.disconnect();
      shifter?.node.disconnect();
      buffers = fresh; loaded = urls.join(); shifter = next;
      for (const g of gains) g.connect(shifter ? shifter.node : ctx.destination);
      shifter?.node.connect(ctx.destination);
      volume();
      $('seek').max = buffers[0].duration;
      offset = Math.min(offset, buffers[0].duration);
      if (was) start();
    }
    busy = `ready in ${Math.round(performance.now() - t0)} ms`;
  } catch (e) { busy = 'FAILED: ' + e.message; console.error(e); }
  render();
}
function volume() {
  if (gains) { gains[0].gain.value = 1; gains[1].gain.value = $('vol').value / 100; }
  $('vl').textContent = $('vol').value + ' %';
}
function render() {
  $('key').textContent = key > 0 ? '+' + key : key;
  for (const b of $('engines').children) b.setAttribute('aria-pressed', b.dataset.e === engine);
  $('play').textContent = playing ? 'Pause' : 'Play';
  $('state').textContent = [`engine ${engine}, key ${key}, ${busy}`, shifter?.info(), ctx && `audio ${ctx.state}, ${ctx.sampleRate} Hz`].filter(Boolean).join('\n');
}
function seek(t) { const was = playing; if (was) stop(); offset = Math.max(0, t); if (was) start(); }
$('play').onclick = async () => {
  if (!buffers) await update();
  if (!buffers) return;
  await ctx.resume();
  playing ? stop() : start();
  render();
};
$('back').onclick = () => buffers && seek(position() - 10);
$('seek').oninput = () => buffers && seek(+$('seek').value);
$('vol').oninput = volume;
const to = k => { key = Math.max(-6, Math.min(6, k)); update(); };
$('down').onclick = () => to(key - 1);
$('up').onclick = () => to(key + 1);
$('zero').onclick = () => to(0);
for (const b of $('engines').children) b.onclick = () => { engine = b.dataset.e; update(); };
$('song').onchange = () => { if (playing) stop(); offset = 0; update(); };
setInterval(() => {
  if (!buffers) return;
  const t = position();
  if (playing && t >= buffers[0].duration) { stop(); offset = 0; }
  $('seek').value = t;
  $('time').textContent = `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
  render();
}, 500);
render();
