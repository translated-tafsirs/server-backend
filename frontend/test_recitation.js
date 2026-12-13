/* Run with node --test frontend/test_recitation.js (no npm dependencies).
   The Django suite runs it too when node is installed (frontend/tests.py). */
/* Run: node --test frontend/test_recitation.js (no npm dependencies). */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function load() {
  const window = {TT: {}, addEventListener() {}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'static/frontend/recitation.js'), 'utf8'), {window});
  return window.TT;
function fixture() {
  const listeners = {}, windowListeners = {}, frames = new Map();
  let nextFrame = 0;
  const segments = [[1, 100, 700], [2, 900, 1500]];
  function row(key) {
    const words = [1, 2].map(n => {
      const classes = new Set();
      return {dataset: {recitationWord: String(n)}, classes,
        classList: {toggle: (name, on) => on ? classes.add(name) : classes.delete(name)}};
    });
    const button = {innerHTML: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, closest: () => r};
    const error = {hidden: true};
    const audio = {dataset: {ayahAudio: key, segments: JSON.stringify(segments)}, paused: true, ended: false,
      currentTime: 0, play() { this.paused = false; this.ended = false; return Promise.resolve(); },
      pause() { this.paused = true; }};
    const r = {audio, button, words, error, querySelector(s) {
      return s.startsWith('audio') ? audio : s === '[data-recitation-toggle]' ? button : error;
    }, querySelectorAll: () => words};
    return r;
  }
  const a = row('1:1'), b = row('1:2');
  const container = {contains: () => true, addEventListener(name, fn) { listeners[name] = fn; }};
  const window = {TT: {esc: s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')},
    addEventListener: (name, fn) => { windowListeners[name] = fn; },
    requestAnimationFrame(fn) { frames.set(++nextFrame, fn); return nextFrame; },
    cancelAnimationFrame(id) { frames.delete(id); }};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'static/frontend/recitation.js'), 'utf8'), {window});
  return {a, b, segments, frames, windowListeners, player: window.TT.recitation(container),
    click: r => listeners.click({target: {closest: () => r.button}}),
    event: (name, r) => listeners[name]({target: r.audio})};
}
const ayahs = ['36:20', '36:21', '36:22'].map((k, i) => ({verse_key: k, url: `https://example.test/${i}.mp3`}));

test('plays the passage in order, then stops', () => {
  const q = load().recitationQueue(ayahs);
  assert.equal(q.current(), null);
  assert.equal(q.start(0).verse_key, '36:20');
  assert.equal(q.status(), '36:20 · 1 of 3');
  assert.equal(q.next().verse_key, '36:21');
  assert.equal(q.next().verse_key, '36:22');
  assert.equal(q.status(), '36:22 · 3 of 3');
  assert.equal(q.next(), null);          // after the last ayah
  assert.equal(q.current(), null);
  assert.equal(q.status(), '');
});

test('starts from any ayah, and falls back to the first for a bad index', () => {
  const q = load().recitationQueue(ayahs);
  assert.equal(q.start(2).verse_key, '36:22');
  assert.equal(q.start(9).verse_key, '36:20');
  assert.equal(q.start(-1).verse_key, '36:20');
});

test('reset forgets the position', () => {
  const q = load().recitationQueue(ayahs);
  q.start(1); q.reset();
  assert.equal(q.current(), null);
  assert.equal(q.index, -1);
test('single accessible button, no native controls, correct attribution', () => {
  const {player, segments} = fixture();
  const verse = {verse_key: '1:1', audio_url: 'https://example.test/001001.mp3', audio_segments: segments, audio_source: 'qul'};
  const html = player.markup(verse);
  assert.match(html, /aria-label="Play recitation of ayah 1:1"/);
  assert.match(html, /<audio hidden preload="none"/);
  assert.doesNotMatch(html, /\bcontrols\b|autoplay/);
  assert.match(html, /data-segments="\[\[1,100,700\],\[2,900,1500\]\]"/);
  assert.equal(player.markup({verse_key: '1:1'}), '');
  assert.match(player.credit([verse]), />QUL</);
  assert.match(player.credit([{...verse, audio_source: 'alquran_cloud'}]), /Al Quran Cloud/);
});

test('word markup preserves Arabic, standalone marks, spaces and verse numbers', () => {
  const {player, segments} = fixture();
  const text = 'بِسْمِ  ۚ ٱللَّهِ ۝١';
  const html = player.words({audio_segments: segments}, text);
  assert.equal(html.replace(/<\/?span[^>]*>/g, ''), text);
  assert.equal((html.match(/data-recitation-word=/g) || []).length, 2);
  assert.equal(player.words({audio_segments: []}, text), text);
  assert.equal(player.words({audio_segments: [[1,0,10]]}, text), text);
  assert.equal(player.words({audio_segments: segments}, '<script>'), '&lt;script&gt;');
});

test('play, timed highlighting, gaps, pause, resume and buffering', async () => {
  const {a, click, event, frames} = fixture();
  click(a); event('playing', a);
  assert.match(a.button.attrs['aria-label'], /^Pause/);
  assert.equal(frames.size, 1);
  a.audio.currentTime = 0.4; event('timeupdate', a);
  assert(a.words[0].classes.has('is-reciting'));
  a.audio.currentTime = 0.8; event('timeupdate', a);
  assert(a.words[0].classes.has('is-recited'));
  assert(!a.words[1].classes.has('is-reciting'));
  a.audio.currentTime = 1; event('timeupdate', a);
  assert(a.words[1].classes.has('is-reciting'));
  event('waiting', a); assert.equal(frames.size, 0);
  click(a); event('pause', a); assert.equal(a.audio.currentTime, 1);
  assert(a.words[1].classes.has('is-reciting'));
  assert.match(a.button.attrs['aria-label'], /^Play/);
  click(a); event('playing', a); assert.equal(a.audio.currentTime, 1);
  await Promise.resolve();
});

test('completion, replay, switching and navigation reset', () => {
  const {a, b, click, event, player, windowListeners} = fixture();
  click(a); event('playing', a);
  a.audio.ended = true; a.audio.paused = true; a.audio.currentTime = 1.5; event('ended', a);
  assert(a.words.every(w => w.classes.has('is-recited')));
  assert.match(a.button.attrs['aria-label'], /^Play/);
  click(a); event('playing', a); assert.equal(a.audio.currentTime, 0);
  assert(a.words.every(w => w.classes.size === 0));
  a.audio.currentTime = 1; event('timeupdate', a);
  click(b); event('playing', b);
  assert(a.audio.paused); assert.equal(a.audio.currentTime, 0);
  assert(a.words.every(w => w.classes.size === 0));
  event('ended', a); assert(a.words.every(w => w.classes.size === 0));
  windowListeners.pagehide(); assert(b.audio.paused);
  player.stop();
});

test('rejected play shows error, stale rejection after switching is ignored', async () => {
  const {a, b, click, event} = fixture();
  a.audio.play = () => Promise.reject(new Error('offline'));
  click(a); await new Promise(resolve => setImmediate(resolve));
  assert.equal(a.error.hidden, false);
  assert.match(a.button.attrs['aria-label'], /^Play/);
  click(a); click(b); event('playing', b);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(b.error.hidden, true); assert.equal(b.audio.paused, false);
  event('error', b); assert.equal(b.error.hidden, false);
});
