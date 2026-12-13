/* Run with node --test frontend/test_recitation.js (no npm dependencies). */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function fixture() {
  const listeners = {}, windowListeners = {};
  function audio() {
    const error = {hidden: true};
    return {error, pauses: 0, matches: () => true,
      pause() { this.pauses++; }, parentElement: {querySelector: () => error}};
  }
  const a = audio(), b = audio();
  const container = {querySelectorAll: () => [a, b],
    addEventListener: (name, fn, capture) => { assert.equal(capture, true); listeners[name] = fn; }};
  const window = {TT: {esc: s => String(s).replace(/"/g, '&quot;')},
    addEventListener: (name, fn) => { windowListeners[name] = fn; }};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'static/frontend/recitation.js'), 'utf8'), {window});
  return {a, b, listeners, windowListeners, player: window.TT.recitation(container)};
}

test('native controls use the supplied verse URL, with no autoplay', () => {
  const {player} = fixture();
  const verse = {verse_key: '2:255', audio_url: 'https://example.test/262.mp3'};
  const html = player.markup(verse);
  assert.match(html, /controls preload="none"/);
  assert.match(html, /src="https:\/\/example.test\/262.mp3"/);
  assert.match(html, /Recitation of ayah 2:255/);
  assert.doesNotMatch(html, /autoplay/);
  assert.equal(player.markup({verse_key: '2:255'}), '');
  assert.match(player.credit([verse]), /Al Quran Cloud/);
  assert.equal(player.credit([]), '');
});

test('starting a second verse pauses the first, and cleanup pauses all', () => {
  const {a, b, listeners, player, windowListeners} = fixture();
  listeners.play({target: b});
  assert.equal(a.pauses, 1);
  assert.equal(b.pauses, 0);
  player.stop();
  assert.equal(a.pauses, 2);
  assert.equal(b.pauses, 1);
  windowListeners.pagehide();
  assert.equal(a.pauses, 3);
  assert.equal(b.pauses, 2);
});

test('media failure reports an error and playback clears it', () => {
  const {a, listeners} = fixture();
  listeners.error({target: a});
  assert.equal(a.error.hidden, false);
  listeners.play({target: a});
  assert.equal(a.error.hidden, true);
});
