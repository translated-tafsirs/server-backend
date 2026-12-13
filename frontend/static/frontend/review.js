/* Reviewer pages, wired to /api/v1/reviews:
   - review-queue.html, ai-review.html  GET  /reviews/pending (view=changes / drafts)
   - change.html?id=<translation>  GET  translation, history and reports
                                   POST report (approve = recommend, dispute = issue)
                                   POST approve / reject (maintainers), resolve reports
   - verify-passage.html?id=       POST report (recommendation)
   - raise-a-change.html           picks a passage, then suggest-a-fix or dispute
   - releases.html (maintainers)   GET/POST /reviews/releases: show a whole translation to readers
   - reviewers.html (maintainers)  GET /accounts/reviewers, POST /accounts/reviewers/<id>:
                                   approve or decline applications, remove reviewers
   Permissions are enforced by the server; the page only hides what you can't do. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (x) { return document.querySelector(x); };
  var page = location.pathname.split('/').pop();
  var langNames = {};

  var dn = null;
  try { dn = new Intl.DisplayNames(['en'], { type: 'language' }); } catch (e) {}
  /* the site's name for a language, else the browser's (applicants may ask for any language) */
  function langName(code) {
    if (langNames[code]) return langNames[code];
    try { return (dn && dn.of(code)) || code; } catch (e) { return code; }
  }
  function canDecide(acc, code) {
    return (acc.reviewer_languages || []).some(function (l) { return l.language === code && l.can_decide; });
  }
  function pillFor(t) {
    if (t.latest_status === 'rejected') return ['Sent back', 'Sent'];
    if (t.has_open_reports) return ['Reported', 'Disputed'];
    if (t.latest_status === 'approved') return ['Approved', 'Approved'];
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
    if (acc.role === 'maintainer') {
      document.querySelectorAll('[data-maint-only]').forEach(function (el) { el.hidden = false; });
      /* on a phone the tabs can run past the edge: bring the current one into view */
      var tabs = $('.qtabs'), cur = tabs && tabs.querySelector('[aria-current=page]');
      if (cur && tabs.scrollWidth > tabs.clientWidth) tabs.scrollLeft = cur.offsetLeft + cur.offsetWidth - tabs.clientWidth;
      if (page !== 'reviewers.html') T.api.get('/accounts/reviewers').then(waiting).catch(function () {});
    }
    if (page === 'review-queue.html' || page === 'ai-review.html') queue(acc);
    else if (page === 'change.html') change(acc);
    else if (page === 'verify-passage.html') verify();
    else if (page === 'raise-a-change.html') raise(acc);
    else if (page === 'releases.html') releases(acc);
    else if (page === 'reviewers.html') reviewers(acc);
  });

  /* the Reviewers tab shows how many applications are waiting */
  function waiting(rows) {
    var n = rows.filter(function (r) { return r.status === 'pending'; }).length;
    document.querySelectorAll('[data-waiting]').forEach(function (el) {
      el.hidden = !n; el.textContent = String(n);
      el.setAttribute('aria-label', n + ' waiting');
    });
  }

  /* ---- Reviewers (maintainers) ----
     Applications and reviewers sharing a language the maintainer maintains. Approve gives
     every language asked for; decline and remove ask first. The server decides who may do
     what (each row's `actions`) and checks again. */
  function reviewers(acc) {
    if (acc.role !== 'maintainer') { location.replace('review-queue.html'); return; }
    var dlg = $('#rv-confirm'), pending = null;
    var mine = (acc.reviewer_languages || []).filter(function (l) { return l.can_decide; }).map(function (l) { return langName(l.language); });
    $('[data-qlead]').textContent = 'Applications and reviewers in ' + mine.join(', ') + '.';
    var STATUS = { pending: ['Waiting', 'pill--Open'], approved: ['Reviewer', 'pill--Approved'], rejected: ['Declined', 'pill--Disputed'], suspended: ['Removed', 'pill--Disputed'] };
    var LABEL = { approve: 'Approve', decline: 'Decline', remove: 'Remove' };
    function names(r) { return r.languages.map(langName).join(', '); }
    function line(r) {
      var bits = [names(r), 'applied ' + T.shortDate(r.applied_at)];
      if (r.decided_at && r.status !== 'pending') {
        var what = { approved: 'approved', rejected: 'declined', suspended: 'removed' }[r.status];
        bits.push(what + (r.decided_by ? ' by ' + r.decided_by : '') + ' on ' + T.shortDate(r.decided_at));
      }
      return bits.join(' · ');
    }
    function row(r) {
      var el = document.createElement('div');
      el.className = 'qcard rel-card';
      el.innerHTML = '<span><b></b><small></small></span><span class="rel-side"><span class="pill"></span></span>';
      el.querySelector('b').textContent = r.name + (r.name !== r.username ? ' (' + r.username + ')' : '');
      el.querySelector('small').textContent = line(r);
      var pill = el.querySelector('.pill'), st = r.maintainer && r.status === 'approved' ? ['Maintainer', 'pill--Approved'] : STATUS[r.status];
      pill.textContent = st[0]; pill.className = 'pill ' + st[1];
      var side = el.querySelector('.rel-side');
      r.actions.forEach(function (a) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'btn btn--sm ' + (a === 'approve' ? 'btn--primary' : 'btn--secondary');
        b.textContent = LABEL[a];
        b.setAttribute('aria-label', LABEL[a] + ' ' + r.name);
        b.addEventListener('click', function () { a === 'approve' ? act(r, a) : ask(r, a); });
        side.appendChild(b);
      });
      return el;
    }
    function ask(r, a) {
      pending = [r, a];
      $('#rvt').textContent = a === 'decline' ? 'Decline ' + r.name + '’s application?' : 'Remove ' + r.name + ' as a reviewer?';
      $('[data-rv-body]').textContent = a === 'decline'
        ? 'They won’t be able to review in ' + names(r) + '. You can approve them later from “Declined or removed”.'
        : 'They will lose reviewer access in ' + names(r) + ' straight away. Their past work stays. You can approve them again later.';
      $('[data-rv-do]').textContent = LABEL[a];
      dlg.showModal();
    }
    function act(r, a) {
      return T.api.post('/accounts/reviewers/' + r.id, { action: a }).then(function (n) {
        T.toast({ approve: n.name + ' can now review in ' + names(n) + '.', decline: 'Application declined.', remove: n.name + ' is no longer a reviewer.' }[a]);
        load();
      }).catch(function (e) { if (!T.handleAuthError(e)) { T.toast(e.message); load(); } });
    }
    $('[data-rv-close]').addEventListener('click', function () { dlg.close(); });
    $('[data-rv-do]').addEventListener('click', function () {
      var p = pending; dlg.close(); pending = null; if (p) act(p[0], p[1]);
    });
    var EMPTY = { pending: 'No applications are waiting.', approved: 'No reviewers in your languages yet.', other: 'Nobody has been declined or removed.' };
    function load() {
      return T.api.get('/accounts/reviewers').then(function (rows) {
        waiting(rows);
        document.querySelectorAll('[data-rv-list]').forEach(function (box) {
          var kind = box.dataset.rvList, list = rows.filter(function (r) {
            return kind === 'other' ? r.status === 'rejected' || r.status === 'suspended' : r.status === kind;
          });
          box.removeAttribute('aria-busy');
          box.innerHTML = list.length ? '' : '<p class="empty-q">' + EMPTY[kind] + '</p>';
          list.forEach(function (r) { box.appendChild(row(r)); });
        });
      }).catch(function (e) { document.querySelectorAll('[data-rv-list]').forEach(function (box) { box.removeAttribute('aria-busy'); }); fail($('[data-rv-list=pending]'), e); });
    }
    load();
  }

  /* ---- Releases (maintainers) ----
     One row per tafsir and language in the maintainer's languages. Releasing shows every
     passage to readers (unchecked ones still say "Not reviewed yet"); withdrawing hides
     all but the passages a maintainer approved. */
  function releases(acc) {
    if (acc.role !== 'maintainer') { location.replace('review-queue.html'); return; }
    var box = $('[data-releases]'), dlg = $('#release'), pending = null;
    var mine = (acc.reviewer_languages || []).filter(function (l) { return l.can_decide; }).map(function (l) { return langName(l.language); });
    $('[data-qlead]').textContent = 'Translations in ' + mine.join(', ') + ' you can show to readers.';
    function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
    function line(r) {
      var bits = [plural(r.passages, 'passage', 'passages'), r.approved + ' approved by a maintainer'];
      if (r.open_reports) bits.push(plural(r.open_reports, 'open report', 'open reports'));
      if (r.changed_at) bits.push((r.released ? 'released' : 'withdrawn') + (r.changed_by ? ' by ' + r.changed_by : '') + ' on ' + T.shortDate(r.changed_at));
      return bits.join(' · ');
    }
    function row(r) {
      var el = document.createElement('div');
      el.className = 'qcard rel-card';
      el.innerHTML = '<span><b></b><small></small></span><span class="rel-side"><span class="pill"></span><button class="btn btn--secondary btn--sm" type="button"></button></span>';
      el.querySelector('b').textContent = r.source_name + ' · ' + langName(r.language);
      el.querySelector('small').textContent = line(r);
      var pill = el.querySelector('.pill');
      pill.textContent = r.released ? 'Released' : (r.approved ? 'Approved passages only' : 'Hidden');
      pill.className = 'pill ' + (r.released ? 'pill--Approved' : 'pill--Open');
      var b = el.querySelector('button');
      b.textContent = r.released ? 'Withdraw' : 'Release to readers';
      b.addEventListener('click', function () { ask(r); });
      return el;
    }
    function ask(r) {
      var name = r.source_name + ' in ' + langName(r.language), unchecked = r.passages - r.approved;
      pending = r;
      $('#rt').textContent = r.released ? 'Withdraw ' + name + '?' : 'Release ' + name + ' to readers?';
      $('[data-rel-body]').textContent = r.released
        ? 'Readers will only see the ' + plural(r.approved, 'passage', 'passages') + ' a maintainer approved. The rest stays here for reviewers.'
        : 'Readers will see all ' + plural(r.passages, 'passage', 'passages') + '. ' + (unchecked ? plural(unchecked, 'passage nobody has approved', 'passages nobody has approved') + ' will say “Not reviewed yet”.' : 'Every passage has been approved.') + (r.open_reports ? ' There ' + (r.open_reports === 1 ? 'is 1 open report' : 'are ' + r.open_reports + ' open reports') + ' on them.' : '');
      $('[data-rel-do]').textContent = r.released ? 'Withdraw' : 'Release';
      dlg.showModal();
    }
    $('[data-rel-close]').addEventListener('click', function () { dlg.close(); });
    $('[data-rel-do]').addEventListener('click', function () {
      var r = pending; dlg.close(); if (!r) return;
      T.api.post('/reviews/releases', { source: r.source, language: r.language, released: !r.released }).then(function (n) {
        T.toast(n.released ? 'Released. Readers can now read ' + n.source_name + ' in ' + langName(n.language) + '.' : 'Withdrawn. Readers only see approved passages.');
        load();
      }).catch(function (e) { if (!T.handleAuthError(e)) T.toast(e.message); });
    });
    function load() {
      return T.api.get('/reviews/releases').then(function (rows) {
        box.removeAttribute('aria-busy');
        box.innerHTML = rows.length ? '' : '<p class="empty-q">No translations in your languages yet.</p>';
        rows.forEach(function (r) { box.appendChild(row(r)); });
      }).catch(function (e) { fail(box, e); });
    }
    load();
  }

  /* ---- Queues ----
     ai-review.html     view=drafts   the AI version, not yet edited by a person
     review-queue.html  view=changes  a reviewer has proposed a new version */
  function cardTitle(t) {
    var where = t.surah ? (t.surah_name ? t.surah_name + ' ' : 'Surah ') + t.reference : t.reference;
    return t.source_name + ' · ' + where + (t.segment_count > 1 ? ' · part ' + t.segment_order + ' of ' + t.segment_count : '');
  }
  function cardLine(t, view) {
    var bits = [langName(t.language)];
    if (view === 'changes') bits.push('version ' + t.latest_version);
    if (t.latest_status === 'pending' && t.latest_version > 1) bits.push('fix waiting for review');
    if (t.open_reports) bits.push(t.open_reports + (t.open_reports === 1 ? ' open report' : ' open reports'));
    if (t.updated_at) bits.push('updated ' + T.shortDate(t.updated_at));
    return bits.join(' · ');
  }
  function queue(acc) {
    var ql = $('.qlist'), more = $('[data-more]'), view = $('[data-view]').dataset.view;
    var codes = (acc.reviewer_languages || []).map(function (l) { return l.language; });
    var isM = acc.role === 'maintainer';
    var status = T.param('status') || 'open', sort = T.param('sort') || T.pref.get('queue-sort', 'passage'), next = 0;
    if (view === 'changes') $('[data-qtitle]').textContent = isM ? 'Final review' : 'Review queue';
    $('[data-qlead]').textContent = (view === 'drafts'
      ? 'AI translations that no one has edited yet, in '
      : 'Fixes suggested by readers and reviewers, and reports on them, in ') + codes.map(langName).join(', ') + '.';
    var chips = [['Waiting', 'open'], ['Reported', 'reported'], ['Approved', 'approved'], ['Sent back', 'sent_back'], ['All', 'all']];
    $('.chips').innerHTML = chips.map(function (c) { return '<button class="chip" type="button" data-f="' + c[1] + '" aria-pressed="' + (c[1] === status) + '">' + c[0] + '</button>'; }).join('');
    var sortSel = $('[data-sort]'); sortSel.value = sort;

    function card(t) {
      var p = pillFor(t), el = document.createElement('a');
      el.className = 'qcard'; el.href = 'change.html?id=' + encodeURIComponent(t.id) + '&from=' + encodeURIComponent(page);
      el.innerHTML = '<span><b></b><small></small></span><span class="pill pill--' + p[1] + '">' + p[0] + '</span>';
      el.querySelector('b').textContent = cardTitle(t);
      el.querySelector('small').textContent = cardLine(t, view);
      if (t.updated_at) el.title = 'Last activity ' + new Date(t.updated_at).toLocaleString();
      return el;
    }
    function load(reset) {
      if (reset) { next = 0; ql.innerHTML = '<p class="empty-q">Loading</p>'; ql.setAttribute('aria-busy', 'true'); }
      more.hidden = true;
      return T.api.get('/reviews/pending', { view: view, status: status, sort: sort, offset: next, limit: 50 }).then(function (pg) {
        if (reset) ql.innerHTML = '';
        ql.removeAttribute('aria-busy');
        pg.items.forEach(function (t) { ql.appendChild(card(t)); });
        if (!ql.children.length) ql.innerHTML = '<p class="empty-q">Nothing here.</p>';
        next = pg.next_offset; more.hidden = next == null;
      }).catch(function (e) { fail(ql, e); });
    }
    function remember() {
      var u = new URL(location.href); u.searchParams.set('status', status); u.searchParams.set('sort', sort);
      history.replaceState(null, '', u.pathname.split('/').pop() + u.search);
    }
    document.querySelectorAll('.chip').forEach(function (b) {
      b.addEventListener('click', function () {
        status = b.dataset.f;
        document.querySelectorAll('.chip').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        remember(); load(true);
      });
    });
    sortSel.addEventListener('change', function () { sort = sortSel.value; T.pref.set('queue-sort', sort); remember(); load(true); });
    more.addEventListener('click', function () { load(false); });
    load(true);
  }

  /* ---- One change ---- */
  function change(acc) {
    var id = T.param('id'), det = $('.detail'), msg = $('[data-msg]');
    if (!id) { location.replace('review-queue.html'); return; }
    var data = null, from = T.param('from') === 'ai-review.html' ? 'ai-review.html' : 'review-queue.html';
    $('[data-backlink]').href = from;
    $('[data-backlabel]').textContent = from === 'ai-review.html' ? 'AI translations' : 'Review queue';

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
      $('[data-meta]').textContent = [t.source_name, t.reference && ((t.surah_name ? t.surah_name + ' ' : '') + t.reference), langName(t.language), 'version ' + latest.version, T.shortDate(latest.created_at)].filter(Boolean).join(' · ');
      var p = pillFor({ latest_status: latest.status, has_open_reports: data.reports.some(function (x) { return x.status === 'open'; }) });
      var pill = $('[data-pill]'); pill.textContent = p[0]; pill.className = 'pill pill--' + p[1];

      $('[data-cur]').innerHTML = T.markdown((base || latest).text, 'cur');
      $('[data-prop]').innerHTML = isFix
        ? T.wordDiff(base.text, latest.text)
          .replace(/<span class="(?:add|chg)">(.*?)<\/span>/g, '<ins>$1</ins>')
          .replace(/<span class="rem">(.*?)<\/span>/g, '<del>$1</del>')
        : '<span>No fix proposed. ' + (latest.amendment_reason ? esc(latest.amendment_reason) : 'This is the version under review.') + '</span>';
      $('[data-ar]').innerHTML = T.arabic(t.source_html, t.source_arabic, 'ar');

      var list = $('[data-reports]');
      list.innerHTML = data.reports.length ? data.reports.map(function (x) {
        var kind = x.kind === 'recommendation' ? 'Recommended for approval' : x.proposed_version ? 'Fix proposed (version ' + x.proposed_version + ')' : 'Problem reported';
        /* a report that proposed a fix still waiting for a decision closes
           when the maintainer merges or sends back that version */
        var waiting = x.proposed_version && data.history.some(function (v) { return v.version === x.proposed_version && v.status === 'pending'; });
        if (isM && x.status === 'open' && waiting) return '<div class="cm"><b>' + kind + ' · open</b><small>' + T.shortDate(x.created_at) + ' · on version ' + x.revision_version + '</small><p>' + esc(x.description) + '</p><p><small>Closes when you merge or send back version ' + x.proposed_version + '.</small></p></div>';
        var tools = isM && x.status === 'open' ? '<div class="row"><button class="btn btn--secondary" type="button" data-act="resolve" data-id="' + x.id + '">Resolve</button><button class="btn btn--secondary" type="button" data-act="dismiss" data-id="' + x.id + '">Dismiss</button></div>' : '';
        return '<div class="cm"><b>' + kind + ' · ' + esc(x.status) + '</b><small>' + T.shortDate(x.created_at) + ' · on version ' + x.revision_version + '</small><p>' + esc(x.description) + '</p>' +
          (x.resolution_comment ? '<p><small>' + esc(x.resolution_comment) + '</small></p>' : '') + tools + '</div>';
      }).join('') : '<p class="note-s">No reports yet.</p>';

      var pending = latest.status === 'pending';
      /* maintainers can do everything reviewers can, then merge or send back */
      $('[data-rev]').hidden = !pending;
      $('[data-mnt]').hidden = !pending || !isM;
      var rec = $('[data-rev] [data-act=approve]');
      rec.textContent = isM ? 'Recommend' : 'Approve';
      rec.className = 'btn ' + (isM ? 'btn--secondary' : 'btn--primary');
      $('[data-rev] .note-s').textContent = isM
        ? 'Reviewer actions. Recommending adds your approval; merging below publishes it.'
        : 'Approving sends it to a maintainer to merge.';
      $('[data-check]').href = 'verify-passage.html?id=' + encodeURIComponent(id);
      var fixUrl = 'suggest-a-fix.html?t=' + encodeURIComponent(id) + '&back=' + encodeURIComponent('change.html?id=' + id + '&from=' + from);
      document.querySelectorAll('[data-fixlink]').forEach(function (a) { a.href = fixUrl; });
      var sent = latest.status === 'rejected', why = (latest.reviews || []).slice(-1)[0];
      $('[data-sent]').hidden = !sent;
      $('[data-sentwhy]').textContent = sent ? 'Sent back' + (why ? ': ' + why.comment : '.') + ' Write a new version to send it for review again.' : '';
      var ban = $('[data-banner]');
      ban.hidden = latest.status !== 'approved' && !sent;
      if (latest.status === 'approved') ban.textContent = 'Approved by a maintainer. Readers now see this version, marked as reviewed.';
      if (sent) ban.textContent = 'A maintainer sent this version back. Readers still see the earlier version.';
    }

    function act(promise, text) {
      return promise.then(function () { msg.textContent = text; T.toast(text); return load(); })
        .catch(function (e) { if (!T.handleAuthError(e)) { msg.textContent = e.message; T.toast(e.message); } });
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
      $('[data-meta]').textContent = [t.source_name, t.reference && ((t.surah_name ? t.surah_name + ' ' : '') + t.reference), langName(t.language), 'version ' + r.version, r.status === 'pending' ? 'not yet checked' : r.status === 'rejected' ? 'sent back' : r.status].filter(Boolean).join(' · ');
      $('[data-tr-label]').textContent = 'AI translation (' + langName(t.language) + ')';
      $('[data-tr]').innerHTML = T.markdown(r.text, 'tr'); $('[data-ar]').innerHTML = T.arabic(t.source_html, t.source_arabic, 'ar');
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
