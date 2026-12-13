/* Suggest a fix, for one translated tafsir segment.
   suggest-a-fix.html?t=<translation id>  or  ?e=<tafsir entry>&lang=<code>
   Reviewers for the language: sent as a report with the new text
   (POST /api/v1/reviews/translations/<id>/report, kind "issue").
   Other readers: the backend has no reader suggestions yet, so it is kept
   on this device and shown in My suggestions. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (x) { return document.querySelector(x); };
  var ta = document.getElementById('mine'); if (!ta) return;
  var curEl = document.getElementById('cur'), diff = $('.diff'), cnt = $('.count'), err = $('.err'), form = $('form');
  var current = null, acc = null, langs = {};

  var back = T.param('back');
  if (back && /^[\w-]+\.html(\?.*)?$/.test(back)) $('[data-back]').href = back;

  function render() { diff.innerHTML = T.wordDiff(curEl.dataset.text, ta.value); cnt.textContent = ta.value.length.toLocaleString() + (ta.value.length === 1 ? ' character' : ' characters'); }
  ta.addEventListener('input', render);
  var sw = $('[data-arabic-switch]'), ar = $('.current-ar');
  sw.addEventListener('change', function () { ar.hidden = !sw.checked; });
  document.querySelectorAll('.chip').forEach(function (c) { c.addEventListener('click', function () { c.setAttribute('aria-pressed', String(c.getAttribute('aria-pressed') !== 'true')); }); });

  function isReviewerFor(code) {
    return !!acc && (acc.reviewer_languages || []).some(function (l) { return l.language === code; });
  }
  /* Reviewers build on the newest version, even one that is waiting or was
     sent back: the server only accepts a fix based on the newest version. */
  function newest(t) {
    if (!isReviewerFor(t.language)) return Promise.resolve(t);
    return T.api.get('/reviews/translations/' + encodeURIComponent(t.id)).then(function (d) {
      var r = d.latest_revision, c = {}; Object.keys(t).forEach(function (k) { c[k] = t[k]; });
      c.version = r.version; c.text = r.text; c.latest_status = r.status;
      return c;
    }).catch(function () { return t; });
  }
  function show(t) {
    return newest(t).then(draw);
  }
  function draw(t) {
    current = t;
    var L = langs[t.language] || { name: t.language, direction: 'ltr' };
    $('[data-sub]').textContent = L.name + ' · ' + t.segment_id + ' · part ' + t.segment_order;
    $('[data-status]').textContent = t.latest_status === 'rejected' ? 'Version ' + t.version + ', sent back by a maintainer'
      : t.latest_status === 'pending' && t.version > 1 ? 'Version ' + t.version + ', a fix waiting for review'
      : t.verified ? 'Reviewed translation' : 'AI translation, not yet reviewed';
    curEl.dataset.text = t.text; curEl.innerHTML = T.markdown(t.text, 'cur'); curEl.dir = L.direction; curEl.lang = t.language;
    ar.innerHTML = T.arabic(t.source_html, t.source_arabic, 'ar');
    ta.value = t.text; ta.dir = L.direction; ta.lang = t.language;
    $('[data-send-note]').textContent = isReviewerFor(t.language)
      ? 'You review ' + L.name + ', so this goes straight to the review queue.'
      : 'Reader suggestions are kept on this device for now. You can follow them in My suggestions.';
    render();
  }
  function fail(m) { $('[data-sub]').textContent = m; form.hidden = true; }

  Promise.all([T.account, T.api.languages().catch(function () { return []; })]).then(function (r) {
    acc = r[0]; r[1].forEach(function (l) { langs[l.code] = l; });
    if (!acc) { location.replace(T.signInUrl()); return; }
    var t = T.param('t'), e = T.param('e'), code = T.param('lang');
    if (t) return T.api.get('/translations/' + encodeURIComponent(t)).then(show);
    if (e && code) {
      return T.api.get('/translations/by-entry/' + encodeURIComponent(e), { language: code, limit: 100 }).then(function (pg) {
        if (!pg.items.length) { fail('This passage has no translation in this language yet.'); return; }
        if (pg.items.length > 1) {
          var part = $('[data-part]'); part.hidden = false;
          part.innerHTML = '<label class="fieldlabel">Which part of the passage?<select data-part-sel>' + pg.items.map(function (x, i) {
            return '<option value="' + i + '">Part ' + x.segment_order + ': ' + esc(x.text.slice(0, 60)) + '…</option>';
          }).join('') + '</select></label>';
          part.querySelector('select').addEventListener('change', function (ev) { show(pg.items[Number(ev.target.value)]); });
        }
        show(pg.items[0]);
      });
    }
    fail('Open a passage in the reader and choose “Suggest a fix”.');
  }).catch(function () { fail('This passage didn’t load. Please go back and try again.'); });

  form.addEventListener('submit', function (ev) {
    ev.preventDefault(); err.textContent = '';
    if (!current) return;
    var text = ta.value.trim();
    if (text === current.text.trim()) { err.textContent = 'Change something in your version first.'; ta.focus(); return; }
    var reasons = [].slice.call(document.querySelectorAll('.chip[aria-pressed=true]')).map(function (c) { return c.textContent.trim(); });
    var comment = document.getElementById('why').value.trim();
    var description = (reasons.length ? reasons.join(', ') + '. ' : '') + comment || 'Proposed fix.';

    if (isReviewerFor(current.language)) {
      T.api.post('/reviews/translations/' + encodeURIComponent(current.id) + '/report', {
        version: current.version, kind: 'issue', description: description, new_text: text
      }).then(function () { location.href = 'suggestion-sent.html'; })
        .catch(function (e) { if (!T.handleAuthError(e)) err.textContent = e.message; });
      return;
    }
    var list = JSON.parse(localStorage.getItem('tt-suggestions') || '[]'), d = new Date();
    list.unshift({ id: Date.now(), ref: (langs[current.language] || {}).name + ' · ' + current.segment_id, text: text, reasons: reasons, comment: comment,
      date: d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'short' }), status: 'Kept on this device' });
    localStorage.setItem('tt-suggestions', JSON.stringify(list)); location.href = 'suggestion-sent.html';
  });
})();
