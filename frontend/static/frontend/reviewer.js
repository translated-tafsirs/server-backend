/* Become a reviewer: 3 steps, then the application is sent to
   POST /api/v1/accounts/reviewer/apply. Languages come from /api/v1/languages. */
(function () {
  var T = window.TT, root = document.querySelector('.wz'); if (!root) return;
  var esc = T.esc, steps = root.querySelectorAll('[data-step]'), cur = 1, names = {};
  var tick = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';

  function err() { return root.querySelector('[data-step="' + cur + '"] .wz-err') || root.querySelector('.wz-err'); }
  function go(n) {
    cur = n; root.querySelectorAll('.wz-err').forEach(function (e) { e.textContent = ''; });
    steps.forEach(function (e) { e.hidden = Number(e.dataset.step) !== n; }); window.scrollTo(0, 0);
    if (window.__wz) root.querySelector('[data-step="' + n + '"] h1').focus(); window.__wz = 1;
  }
  function langs() { return [].slice.call(root.querySelectorAll('input[name=lang]:checked')).map(function (i) { return i.value; }); }
  function done(title, lead) {
    if (title) root.querySelector('[data-done-title]').textContent = title;
    if (lead) root.querySelector('[data-done-lead]').textContent = lead;
    go(4);
  }

  T.account.then(function (acc) {
    if (!acc) { location.replace(T.signInUrl()); return; }
    if (acc.reviewer_status) {
      var approved = acc.reviewer_status === 'approved';
      done(approved ? 'You’re a reviewer' : 'Your application is in',
        approved ? 'Open the review queue from your account menu to see changes waiting for you.'
          : 'A maintainer will confirm your languages. Your application status: ' + acc.reviewer_status + '.');
      return;
    }
    go(1);
  });

  T.api.languages().then(function (ls) {
    var box = root.querySelector('[data-langs]'); box.removeAttribute('aria-busy');
    box.innerHTML = ls.map(function (l) {
      names[l.code] = l.name;
      return '<label class="opt"><input type="checkbox" name="lang" value="' + esc(l.code) + '"><span class="box">' + tick + '</span><b>' + esc(l.name) + '</b><span class="sp"></span>' +
        '<span class="nat" lang="' + esc(l.code) + '" dir="' + esc(l.direction) + '">' + esc(l.native_name) + '</span></label>';
    }).join('');
  }).catch(function () {
    root.querySelector('[data-langs]').innerHTML = '<p class="wz-err" role="alert">The languages didn’t load. Please reload the page.</p>';
  });

  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-go]'); if (!b) return; var to = b.dataset.go;
    if (to === 'back') { go(cur - 1); return; }
    if (cur === 1) {
      if (!langs().length) { err().textContent = 'Pick at least one language.'; return; }
      if (!root.querySelector('input[name=ar]:checked')) { err().textContent = 'Say whether you can read the scholar\'s Arabic.'; return; }
      root.querySelectorAll('[data-lang]').forEach(function (n) { n.textContent = names[langs()[0]]; });
      root.querySelector('[data-arshow]').hidden = root.querySelector('input[name=ar]:checked').value !== 'yes';
      go(2);
    } else if (cur === 2) {
      if (!root.querySelector('#fix').value.trim()) { err().textContent = 'Type your corrected version first.'; root.querySelector('#fix').focus(); return; }
      root.querySelector('[data-sum-lang]').textContent = langs().map(function (c) { return names[c]; }).join(', ');
      root.querySelector('[data-sum-ar]').textContent = root.querySelector('input[name=ar]:checked').value === 'yes' ? 'Yes. You\'ll compare each line with the scholar\'s Arabic.' : 'No. You\'ll review grammar, spelling and style.';
      go(3);
    } else if (cur === 3) {
      if (root.querySelectorAll('.promises input:checked').length < 3) { err().textContent = 'Please agree to all three to continue.'; return; }
      b.disabled = true;
      T.api.post('/accounts/reviewer/apply', { languages: langs() }).then(function () { done(); })
        .catch(function (x) {
          b.disabled = false;
          if (T.handleAuthError(x)) return;
          err().textContent = x.status === 409 ? 'You have already applied.' : (x.message || 'Your application didn’t send. Please try again.');
        });
    }
  });
})();
