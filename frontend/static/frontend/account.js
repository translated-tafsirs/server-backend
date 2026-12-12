/* Sign-in page, My notes and the note composer on the reader.
   Notes are kept in this browser (localStorage), as the design says. */
(function () {
  var T = window.TT;

  /* Sign in: Quran ID through the backend, then back to the page the reader came from. */
  /* Sign-in came back with a problem (set by /auth/quran/callback/). */
  var errBox = document.querySelector('[data-signin-error]');
  var ERRORS = {
    failed: 'Sign-in didn’t finish. This can happen if it was started twice or took too long. Please try again.',
    denied: 'This Quran ID account can’t sign in here. Contact the team if you think this is wrong.',
    unavailable: 'Sign-in is unavailable right now. Please try again later.'
  };
  if (errBox && ERRORS[T.param('error')]) { errBox.textContent = ERRORS[T.param('error')]; errBox.hidden = false; }

  var si = document.querySelector('[data-signin]');
  if (si) si.addEventListener('click', function () {
    var next = T.param('next') || 'surahs.html';
    if (!/^\/?[\w-]+\.html([?#].*)?$/.test(next)) next = 'surahs.html'; // same-site pages only
    if (next.charAt(0) !== '/') next = '/' + next;
    location.href = '/auth/quran/login/?next=' + encodeURIComponent(next);
  });

  /* My notes */
  var grid = document.querySelector('.notes__grid');
  if (grid) {
    var all = T.notes(), search = document.querySelector('.search input'), count = document.querySelector('[data-count]');
    var esc = T.esc;
    var bm = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 3h14v18l-7-5-7 5z"/></svg>';
    var draw = function () {
      var term = (search.value || '').toLowerCase();
      var list = all.filter(function (n) { return !term || (n.text + n.quote + n.ref + n.lang).toLowerCase().indexOf(term) > -1; });
      count.textContent = all.length + (all.length === 1 ? ' note' : ' notes') + ' · kept on this device';
      document.querySelector('.empty').hidden = all.length > 0; document.querySelector('.notes__tools').hidden = !all.length;
      grid.innerHTML = list.map(function (n) {
        var ref = n.href ? '<a href="' + esc(n.href) + '">' + esc(n.ref) + '</a>' : esc(n.ref);
        return '<article class="note-card"><p class="note-card__ref">' + bm + ref + '</p><p class="note-card__quote">' + esc(n.quote) + '</p><p class="note-card__text">' + esc(n.text) + '</p><p class="note-card__foot"><span>' + esc(n.date) + '</span><span>' + esc(n.lang) + ' · <button class="note-card__del" type="button" data-del="' + esc(n.id) + '">Delete</button></span></p></article>';
      }).join('');
    };
    search.addEventListener('input', draw);
    grid.addEventListener('click', function (e) { var d = e.target.closest('[data-del]'); if (!d) return; all = all.filter(function (n) { return String(n.id) !== d.dataset.del; }); T.saveNotes(all); draw(); T.toast('Note deleted'); });
    draw();
  }

  /* Composer on a reader page, and the notes on the passage being read */
  var open = document.querySelector('[data-add-note]'), comp = document.querySelector('.composer');
  var noteBox = document.querySelector('[data-passage-notes]');
  /* The ayahs a note belongs to. Notes saved before keys were stored are
     matched by the ayah in the link they were saved from. */
  var noteKeys = function (n) {
    if (n.keys && n.keys.length) return n.keys;
    var q = new URLSearchParams((n.href || '').split('?')[1] || '');
    return q.get('s') && q.get('a') ? [q.get('s') + ':' + q.get('a')] : [];
  };
  var drawPassageNotes = function () {
    if (!noteBox || !comp || !comp.dataset.keys) return;
    var here = comp.dataset.keys.split(' '), esc = T.esc;
    var list = T.notes().filter(function (n) { return noteKeys(n).some(function (k) { return here.indexOf(k) > -1; }); });
    noteBox.hidden = !list.length;
    noteBox.querySelector('[data-note-list]').innerHTML = list.map(function (n) {
      return '<article class="note-card"><p class="note-card__text">' + esc(n.text) + '</p><p class="note-card__foot"><span>' + esc(n.date) + '</span><span>' + esc(n.lang) +
        ' · <button class="note-card__del" type="button" data-del="' + esc(n.id) + '">Delete</button></span></p></article>';
    }).join('');
  };
  if (noteBox) {
    document.addEventListener('tt:passage', drawPassageNotes);
    noteBox.addEventListener('click', function (e) {
      var d = e.target.closest('[data-del]'); if (!d) return;
      T.saveNotes(T.notes().filter(function (n) { return String(n.id) !== d.dataset.del; }));
      drawPassageNotes(); T.toast('Note deleted');
    });
  }
  if (open && comp) {
    open.addEventListener('click', function (e) {
      e.preventDefault();
      T.account.then(function (acc) {
        if (!acc) { location.href = T.signInUrl(); return; }
        comp.hidden = false; comp.querySelector('textarea').focus();
      });
    });
    comp.querySelector('[data-cancel]').addEventListener('click', function () { comp.hidden = true; });
    comp.addEventListener('submit', function (e) {
      e.preventDefault();
      var ta = comp.querySelector('textarea'), v = ta.value.trim(); if (!v) { ta.focus(); return; }
      var langName = document.querySelector('[data-menu=lang] [data-label]').textContent;
      var text = document.querySelector('[data-text]');
      var notes = T.notes(), d = new Date();
      notes.unshift({ id: Date.now(), ref: comp.dataset.ref, keys: (comp.dataset.keys || '').split(' ').filter(Boolean), href: location.pathname.slice(1) + location.search, quote: (text ? text.textContent : '').trim().slice(0, 120), text: v, lang: langName, date: d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'short' }) });
      T.saveNotes(notes); ta.value = ''; comp.hidden = true; drawPassageNotes(); T.toast('Note saved');
    });
  }
})();
