/* My suggestions: the signed-in person's suggested fixes, from
   GET /api/v1/reviews/my-suggestions, with where each one stands. Suggestions saved
   on this device before readers could send them are listed after, as they were.
   Also used by suggestion-sent.html, for its "Back to the passage" link. */
(function () {
  var T = window.TT, esc = T.esc;

  var sentBack = document.querySelector('[data-sent-back]'), back = T.param('back');
  if (sentBack && back && /^[\w-]+\.html(\?.*)?$/.test(back)) sentBack.href = back;

  var box = document.querySelector('.sugg-list');
  if (!box) return;
  var STATES = {
    waiting: ['Waiting for review', 'open'],
    approved: ['Approved · readers see your wording', 'ok'],
    sent_back: ['Sent back by a maintainer', 'no'],
    not_used: ['Not used', 'no']
  };
  T.account.then(function (acc) {
    if (!acc) { location.replace(T.signInUrl()); return; }
    var local = JSON.parse(localStorage.getItem('tt-suggestions') || '[]');
    Promise.all([
      T.api.get('/reviews/my-suggestions'),
      T.api.languages().catch(function () { return []; })
    ]).then(function (r) {
      var mine = r[0], names = {};
      r[1].forEach(function (l) { names[l.code] = l.name; });
      var total = mine.length + local.length;
      document.querySelector('[data-count]').textContent = total + (total === 1 ? ' suggestion' : ' suggestions');
      document.querySelector('.empty').hidden = total > 0;
      box.innerHTML = mine.map(function (s) {
        var st = STATES[s.state] || STATES.waiting;
        var where = s.source_name + ' · ' + (s.surah_name ? s.surah_name + ' ' : '') + s.reference + ' · ' + (names[s.language] || s.language);
        return '<article class="sugg"><h2>' + esc(where) + ' · ' + esc(T.shortDate(s.created_at)) + '</h2>' +
          '<div class="prose" lang="' + esc(s.language) + '">' + T.markdown(s.text, 'sugg-' + s.id) + '</div>' +
          (s.comment ? '<p class="sugg__comment">“' + esc(s.comment) + '”</p>' : '') +
          '<span class="status status--' + st[1] + '"><i></i>' + esc(st[0]) + '</span></article>';
      }).join('') + local.map(function (s) {
        return '<article class="sugg"><h2>' + esc(s.ref) + ' · ' + esc(s.date) + '</h2><p>' + esc(s.text) + '</p><span class="status"><i></i>Kept on this device, not sent</span></article>';
      }).join('');
    }).catch(function (e) {
      if (T.handleAuthError(e)) return;
      box.innerHTML = '<div class="err-inline" role="alert"><h2>Your suggestions didn’t load</h2><p>Please try again in a moment.</p></div>';
    });
  });
})();
