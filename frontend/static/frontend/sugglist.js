/* My suggestions: reader suggestions kept on this device (the backend has
   no reader suggestions yet; reviewers' fixes go to the review queue). */
(function () {
  var T = window.TT;
  T.account.then(function (acc) {
    if (!acc) { location.replace(T.signInUrl()); return; }
    var list = JSON.parse(localStorage.getItem('tt-suggestions') || '[]'), box = document.querySelector('.sugg-list'), esc = T.esc;
    document.querySelector('[data-count]').textContent = list.length + (list.length === 1 ? ' suggestion' : ' suggestions') + ' · kept on this device';
    document.querySelector('.empty').hidden = list.length > 0;
    box.innerHTML = list.map(function (s) { return '<article class="sugg"><h2>' + esc(s.ref) + ' · ' + esc(s.date) + '</h2><p>' + esc(s.text) + '</p><span class="status"><i></i>' + esc(s.status) + '</span></article>'; }).join('');
  });
})();
