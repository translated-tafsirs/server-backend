/* Reviewer pages, wired to /api/v1/reviews:
   - review-queue.html             GET  /reviews/pending
   - change.html?id=<translation>  GET  translation, history and reports
                                   POST report (approve = recommend, dispute = issue)
                                   POST approve / reject (maintainers), resolve reports
   - verify-passage.html?id=       POST report (recommendation)
   - raise-a-change.html           picks a passage, then suggest-a-fix or dispute
   Permissions are enforced by the server; the page only hides what you can't do. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (x) { return document.querySelector(x); };
  var page = location.pathname.split('/').pop();
  var langNames = {};

  function langName(code) { return langNames[code] || code; }
  function canDecide(acc, code) {
    return (acc.reviewer_languages || []).some(function (l) { return l.language === code && l.can_decide; });
  }
  function pillFor(t) {
    if (t.has_open_reports) return ['Reported', 'Disputed'];
    if (t.latest_status === 'approved') return ['Approved', 'Approved'];
    if (t.latest_status === 'rejected') return ['Sent back', 'Disputed'];
    return ['Open', 'Open'];
  }
  function fail(box, e) {
    if (T.handleAuthError(e)) return;
    box.innerHTML = '<div class="err-inline" role="alert"><h2>This didn’t load</h2><p>' + esc(e && e.message || 'Please try again in a moment.') + '</p></div>';
  }

  Promise.all([T.account, T.api.languages().catch(function () { return []; })]).then(function (r) {
    var acc = r[0];
    r[1].forEach(function (l) { langNames[l.code] = l.name; });
    if (!acc) { location.replace(T.signInUrl()); return; }
    if (!T.isReviewer(acc)) { location.replace('reviewers-only.html'); return; }
    if (page === 'review-queue.html') queue(acc);
    else if (page === 'change.html') change(acc);
    else if (page === 'verify-passage.html') verify();
    else if (page === 'raise-a-change.html') raise(acc);
  });

  /* ---- Queue ---- */
  function queue(acc) {
    var ql = $('.qlist'), f = 'All', items = [];
    var codes = (acc.reviewer_languages || []).map(function (l) { return l.language; });
    var isM = acc.role === 'maintainer';
    $('[data-qtitle]').textContent = isM ? 'Final review' : 'Review queue';
    $('[data-qlead]').textContent = 'Passages waiting for a ' + codes.map(langName).join(', ') + (isM ? ' maintainer' : ' reviewer');
    var chips = [['All', 'All'], ['Open', 'Open'], ['Reported', 'Reported'], ['Approved', 'Approved']];
    $('.chips').innerHTML = chips.map(function (c, i) { return '<button class="chip" data-f="' + c[1] + '" aria-pressed="' + (i === 0) + '">' + c[0] + '</button>'; }).join('');

    function draw() {
      var shown = items.filter(function (t) { return f === 'All' || pillFor(t)[0] === f; });
      ql.innerHTML = shown.length ? '' : '<p class="empty-q">Nothing here.</p>';
      shown.forEach(function (t) {
        var p = pillFor(t), el = document.createElement('a');
        el.className = 'qcard'; el.href = 'change.html?id=' + encodeURIComponent(t.id);
        el.innerHTML = '<span><b></b><small></small></span><span class="pill pill--' + p[1] + '">' + p[0] + '</span>';
        el.querySelector('b').textContent = t.segment_id;
        el.querySelector('small').textContent = langName(t.language) + ' · version ' + t.latest_version + (t.has_pending_revision ? ' · fix proposed' : '');
        ql.appendChild(el);
      });
    }
    document.querySelectorAll('.chip').forEach(function (b) {
      b.addEventListener('click', function () { f = b.dataset.f; document.querySelectorAll('.chip').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); }); draw(); });
    });
    T.api.get('/reviews/pending', { limit: 100 }).then(function (pg) { items = pg.items; ql.removeAttribute('aria-busy'); draw(); })
      .catch(function (e) { fail(ql, e); });
  }

  /* ---- One change ---- */
  function change(acc) {
    var id = T.param('id'), det = $('.detail'), msg = $('[data-msg]');
    if (!id) { location.replace('review-queue.html'); return; }
    var data = null;

    function load() {
      return Promise.all([
        T.api.get('/reviews/translations/' + encodeURIComponent(id)),
        T.api.get('/reviews/translations/' + encodeURIComponent(id) + '/history'),
        T.api.get('/reviews/translations/' + encodeURIComponent(id) + '/reports', { limit: 100 })
      ]).then(function (r) { data = { t: r[0], history: r[1], reports: r[2].items }; render(); })
        .catch(function (e) { fail(det.querySelector('.rv__col'), e); });
    }

    function render() {
      var t = data.t, latest = t.latest_revision, isM = canDecide(acc, t.language);
      /* A fix is a pending revision after version 1. Compare it with the last
         approved version, or with the version it replaced if none was approved. */
      var older = data.history.filter(function (v) { return v.version < latest.version; }).sort(function (x, y) { return x.version - y.version; });
      var approved = older.filter(function (v) { return v.status === 'approved'; });
      var base = approved.length ? approved[approved.length - 1] : older[older.length - 1] || null;
      var isFix = latest.status === 'pending' && !!base;

      $('[data-title]').textContent = isFix ? 'Proposed fix' : latest.status === 'pending' ? 'AI translation waiting for review' : 'Translation';
      $('[data-meta]').textContent = langName(t.language) + ' · ' + t.segment_id + ' · version ' + latest.version + ' · ' + T.shortDate(latest.created_at);
      var p = pillFor({ latest_status: latest.status, has_open_reports: data.reports.some(function (x) { return x.status === 'open'; }) });
      var pill = $('[data-pill]'); pill.textContent = p[0]; pill.className = 'pill pill--' + p[1];

      $('[data-cur]').textContent = (base || latest).text;
      $('[data-prop]').innerHTML = isFix
        ? T.wordDiff(base.text, latest.text)
          .replace(/<span class="(?:add|chg)">(.*?)<\/span>/g, '<ins>$1</ins>')
          .replace(/<span class="rem">(.*?)<\/span>/g, '<del>$1</del>')
        : '<span>No fix proposed. ' + (latest.amendment_reason ? esc(latest.amendment_reason) : 'This is the version under review.') + '</span>';
      $('[data-ar]').textContent = t.source_arabic;

      var list = $('[data-reports]');
      list.innerHTML = data.reports.length ? data.reports.map(function (x) {
        var kind = x.kind === 'recommendation' ? 'Recommended for approval' : 'Problem reported';
        var tools = isM && x.status === 'open' ? ' <button class="btn btn--secondary" type="button" data-act="resolve" data-id="' + x.id + '">Resolve</button> <button class="btn btn--secondary" type="button" data-act="dismiss" data-id="' + x.id + '">Dismiss</button>' : '';
        return '<div class="cm"><b>' + kind + ' · ' + esc(x.status) + '</b><small>' + T.shortDate(x.created_at) + ' · version ' + x.revision_version + '</small><p>' + esc(x.description) + '</p>' +
          (x.resolution_comment ? '<p><small>' + esc(x.resolution_comment) + '</small></p>' : '') + tools + '</div>';
      }).join('') : '<p class="note-s">No reports yet.</p>';

      var pending = latest.status === 'pending';
      $('[data-rev]').hidden = !pending || isM;
      $('[data-mnt]').hidden = !pending || !isM;
      $('[data-check]').href = 'verify-passage.html?id=' + encodeURIComponent(id);
      var ban = $('[data-banner]');
      ban.hidden = latest.status !== 'approved';
      if (!ban.hidden) ban.textContent = 'Approved by a maintainer. Readers now see this version, marked as reviewed.';
    }

    function act(promise, text) {
      return promise.then(function () { msg.textContent = text; T.toast(text); return load(); })
        .catch(function (e) { if (!T.handleAuthError(e)) { msg.textContent = e.message; } });
    }
    var version = function () { return data.t.latest_revision.version; };
    var base = '/reviews/translations/' + encodeURIComponent(id);

    det.addEventListener('click', function (e) {
      var a = e.target.closest('[data-act]'); if (!a || !data) return;
      var k = a.dataset.act, dlg = a.closest('dialog');
      if (k === 'close') { dlg.close(); return; }
      if (k === 'approve') act(T.api.post(base + '/report', { version: version(), kind: 'recommendation', description: 'Recommended for approval.' }), 'Approved. It now waits for a maintainer.');
      if (k === 'dispute') $('#dispute').showModal();
      if (k === 'merge') $('#merge').showModal();
      if (k === 'sendback') $('#back').showModal();
      if (k === 'send-dispute') {
        var reason = $('#dr').value.trim(); if (!reason) { $('#dr').focus(); return; }
        dlg.close(); act(T.api.post(base + '/report', { version: version(), kind: 'issue', description: reason }), 'Disputed. Your reason is on the passage.');
      }
      if (k === 'do-merge') { dlg.close(); act(T.api.post(base + '/approve', { version: version(), comment: 'Approved by a maintainer.' }), 'Approved. Readers now see this version.'); }
      if (k === 'do-back') {
        var why = $('#br').value.trim(); if (!why) { $('#br').focus(); return; }
        dlg.close(); act(T.api.post(base + '/reject', { version: version(), comment: why }), 'Sent back with your reason.');
      }
      if (k === 'resolve' || k === 'dismiss') {
        act(T.api.post(base + '/reports/' + a.dataset.id + '/resolve', { outcome: k === 'resolve' ? 'resolved' : 'dismissed', comment: k === 'resolve' ? 'Resolved by a maintainer.' : 'Dismissed by a maintainer.' }),
          k === 'resolve' ? 'Report resolved.' : 'Report dismissed.');
      }
    });

    load().then(function () { if (T.param('flag') && data && !$('[data-rev]').hidden) $('#dispute').showModal(); });
  }

  /* ---- Check a passage line by line ---- */
  function verify() {
    var id = T.param('id'), col = $('.verify .rv__col');
    if (!id) { location.replace('review-queue.html'); return; }
    var path = '/reviews/translations/' + encodeURIComponent(id), t;
    T.api.get(path).then(function (x) {
      t = x; var r = t.latest_revision;
      $('[data-meta]').textContent = langName(t.language) + ' · ' + t.segment_id + ' · version ' + r.version + ' · ' + (r.status === 'pending' ? 'not yet checked' : r.status);
      $('[data-tr-label]').textContent = 'AI translation (' + langName(t.language) + ')';
      $('[data-tr]').textContent = r.text; $('[data-ar]').textContent = t.source_arabic;
      $('[data-fix]').href = 'suggest-a-fix.html?t=' + encodeURIComponent(id) + '&back=' + encodeURIComponent('verify-passage.html?id=' + id);
    }).catch(function (e) { fail(col, e); });

    var boxes = document.querySelectorAll('.verify input[type=checkbox]'), vm = $('[data-vmsg]');
    $('[data-mark]').addEventListener('click', function () {
      if (![].every.call(boxes, function (b) { return b.checked; })) { vm.textContent = 'Tick all three checks first.'; return; }
      if (!t) return;
      var note = $('#vn').value.trim();
      T.api.post(path + '/report', {
        version: t.latest_revision.version, kind: 'recommendation',
        description: note || 'Checked line by line: meaning matches the Arabic, quoted ayahs use the published translation, names and terms are consistent.'
      }).then(function () { vm.textContent = 'Marked as checked. It now waits for a maintainer to approve.'; T.toast('Sent to a maintainer for approval'); })
        .catch(function (e) { if (!T.handleAuthError(e)) vm.textContent = e.message; });
    });
  }

  /* ---- Raise a change: pick surah, passage, tafsir and language ---- */
  function raise(acc) {
    var rc = $('.raise'), sel = function (n) { return rc.querySelector('[data-sel="' + n + '"]'); }, er = rc.querySelector('.wz-err');
    var opt = function (v, l) { return '<option value="' + esc(v) + '">' + esc(l) + '</option>'; };
    sel('lang').innerHTML = (acc.reviewer_languages || []).map(function (l) { return opt(l.language, langName(l.language)); }).join('');

    function passages() {
      sel('passage').innerHTML = '';
      return T.api.get('/tafsir/sources/' + encodeURIComponent(sel('source').value) + '/surahs/' + sel('surah').value + '/entries').then(function (ps) {
        sel('passage').innerHTML = ps.map(function (p) { return opt(p.id, T.rangeLabel(p.ayah_keys)); }).join('');
      });
    }
    Promise.all([T.api.get('/quran/surahs'), T.sources()]).then(function (r) {
      sel('surah').innerHTML = r[0].map(function (s) { return opt(s.number, s.number + ' · ' + s.name_english); }).join('');
      sel('source').innerHTML = r[1].map(function (s) { return opt(s.slug, s.name); }).join('');
      var pick = T.pickSource(r[1]); if (pick) sel('source').value = pick.slug;
      return passages();
    }).catch(function (e) { er.textContent = e.message; });
    sel('surah').addEventListener('change', passages);
    sel('source').addEventListener('change', passages);

    rc.querySelector('[data-go]').addEventListener('click', function () {
      var k = rc.querySelector('input[name=kind]:checked'); er.textContent = '';
      if (!k) { er.textContent = 'Choose what you want to do.'; return; }
      var entry = sel('passage').value, code = sel('lang').value;
      if (!entry) { er.textContent = 'Pick a passage.'; return; }
      T.api.get('/translations/by-entry/' + entry, { language: code }).then(function (pg) {
        if (!pg.items.length) { er.textContent = 'This passage has no ' + langName(code) + ' translation yet.'; return; }
        location.href = k.value === 'fix'
          ? 'suggest-a-fix.html?e=' + entry + '&lang=' + encodeURIComponent(code) + '&back=raise-a-change.html'
          : 'change.html?id=' + encodeURIComponent(pg.items[0].id) + '&flag=1';
      }).catch(function (e) { er.textContent = e.message; });
    });
  }
})();
