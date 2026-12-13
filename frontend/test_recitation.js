/* Run with node --test frontend/test_recitation.js (no npm dependencies).
   The Django suite runs it too when node is installed (frontend/tests.py). */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function load() {
  const window = {TT: {esc: s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')},
    addEventListener() {}};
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
  assert.equal(q.next(), null);
  assert.equal(q.current(), null);
});

test('starts from any ayah, and falls back to the first for a bad index', () => {
  const q = load().recitationQueue(ayahs);
  assert.equal(q.start(2).verse_key, '36:22');
  assert.equal(q.start(9).verse_key, '36:20');
  assert.equal(q.start(-1).verse_key, '36:20');
});

test('the seek bar spans the passage: positions map to an ayah and a time in it', () => {
  const line = load().recitationTimeline([10, 5, 20]);
  assert.equal(line.total, 35);
  assert.equal(line.known, true);
  assert.deepEqual([...line.offsets], [0, 10, 15]);
  assert.deepEqual({...line.locate(0)}, {index: 0, time: 0});
  assert.deepEqual({...line.locate(12)}, {index: 1, time: 2});
  assert.deepEqual({...line.locate(15)}, {index: 2, time: 0});
  assert.deepEqual({...line.locate(99)}, {index: 2, time: 20});   // past the end: the end
  assert.deepEqual({...line.locate(-5)}, {index: 0, time: 0});
  assert.equal(line.at(1, 2.5), 12.5);
});

test('lengths not known yet count as zero, and the total says so', () => {
  const line = load().recitationTimeline([10, NaN, 5]);
  assert.equal(line.known, false);
  assert.equal(line.total, 15);
  assert.deepEqual({...line.locate(12)}, {index: 2, time: 2});
});

test('word markup preserves Arabic, standalone marks, spaces and verse numbers', () => {
  const TT = load(), segments = [[1, 100, 700], [2, 900, 1500]];
  const text = 'بِسْمِ  ۚ ٱللَّهِ ۝١';
  const html = TT.recitationWords(text, segments);
  assert.equal(html.replace(/<\/?span[^>]*>/g, ''), text);
  assert.equal((html.match(/data-recitation-word=/g) || []).length, 2);
  assert.equal(TT.recitationWords(text, []), text);           // no timings: text as it is
  assert.equal(TT.recitationWords(text, [[1, 0, 10]]), text); // timings that don't match: as it is
  assert.equal(TT.recitationWords('<script>', segments), '&lt;script&gt;');
});

test('word states follow the time, including gaps and the end', () => {
  const TT = load(), segments = [[1, 100, 700], [2, 900, 1500]];
  let s = TT.recitationWordStates(segments, 400, false);
  assert.equal(s.current, 1); assert.equal(s.done.size, 0);
  s = TT.recitationWordStates(segments, 800, false);          // between words
  assert.equal(s.current, null); assert.deepEqual([...s.done], [1]);
  s = TT.recitationWordStates(segments, 1000, false);
  assert.equal(s.current, 2);
  s = TT.recitationWordStates(segments, 0, true);             // ended: all done
  assert.deepEqual([...s.done].sort(), [1, 2]);
});

test('an ayah in a surah file plays from its start to its end; its own file plays whole', () => {
  const T = load();
  assert.deepEqual({...T.recitationSpan({start_ms: 6493, end_ms: 11546})},
    {ranged: true, from: 6.493, to: 11.546, length: 5.053});
  const own = T.recitationSpan({url: 'a.mp3', start_ms: null, end_ms: null});
  assert.equal(own.ranged, false);
  assert.equal(own.from, 0);
  assert.equal(own.to, Infinity);
  assert.ok(Number.isNaN(own.length));
  assert.equal(T.recitationSpan({start_ms: 500, end_ms: 500}).ranged, false);   // no length: not a range
  assert.equal(T.recitationSpan(null).ranged, false);
});
