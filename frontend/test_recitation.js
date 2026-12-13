/* Run with node --test frontend/test_recitation.js (no npm dependencies).
   The Django suite runs it too when node is installed (frontend/tests.py). */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function load() {
  const window = {TT: {}, addEventListener() {}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'static/frontend/recitation.js'), 'utf8'), {window});
  return window.TT;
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
});
