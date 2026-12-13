/* Shared behaviour: mobile menu drawer, toast, notes kept on this device,
   and the signed-in header (from /api/v1/accounts/me). */
(function () {
  var btn = document.querySelector('.menu-button'), dr = document.getElementById('drawer');
  if (!btn || !dr) return;
  function set(open) {
    dr.hidden = !open; btn.setAttribute('aria-expanded', String(open));
    document.body.style.overflow = open ? 'hidden' : '';
    (open ? dr.querySelector('.drawer__close') : btn).focus();
  }
  btn.addEventListener('click', function () { set(true); });
  dr.addEventListener('click', function (e) { if (e.target.closest('[data-close]')) set(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !dr.hidden) set(false); });
})();

(function (T) {
  var NOTES = 'tt-notes';
  function get(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }

  T.notes = function () { return get(NOTES, []); };
  T.saveNotes = function (n) { localStorage.setItem(NOTES, JSON.stringify(n)); };
  T.toast = function (msg) {
    var t = document.querySelector('.toast') || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'toast', role: 'status' }));
    t.textContent = msg; t.classList.add('is-on'); clearTimeout(t._h); t._h = setTimeout(function () { t.classList.remove('is-on'); }, 4000);
  };
  T.isReviewer = function (a) { return !!a && (a.role === 'reviewer' || a.role === 'maintainer'); };
  T.signOut = function () {
    return T.api.post('/accounts/logout').catch(function () {}).then(function () { location.href = 'signed-out.html'; });
  };

  /* Language: one choice for the whole site, picked in the header on every
     page. T.setLang() remembers it and tells the page ("tt:lang" event); the
     reader reloads its passage, the surah pages reload. */
  T.setLang = function (code) {
    if (!code) return;
    T.pref.set('lang', code);
    if (T.param('lang')) {
      var u = new URL(location.href); u.searchParams.delete('lang');
      history.replaceState(null, '', u.pathname + u.search + u.hash);
    }
    document.querySelectorAll('[data-lang-pick]').forEach(function (sel) { sel.value = code; });
    document.dispatchEvent(new CustomEvent('tt:lang', { detail: { code: code } }));
  };
  var picks = document.querySelectorAll('[data-lang-pick]');
  if (picks.length) {
    T.api.readableLanguages().then(function (ls) {
      if (!ls.length) return;
      var cur = T.pref.get('lang', 'en');
      if (!ls.some(function (l) { return l.code === cur; })) cur = ls[0].code;
      picks.forEach(function (sel) {
        sel.innerHTML = ls.map(function (l) {
          var label = l.native_name && l.native_name !== l.name ? l.native_name + ' · ' + l.name : l.name;
          return '<option value="' + T.esc(l.code) + '" lang="' + T.esc(l.code) + '">' + T.esc(label) + '</option>';
        }).join('');
        sel.value = cur;
        sel.addEventListener('change', function () { T.setLang(sel.value); });
      });
    }).catch(function () { picks.forEach(function (sel) { sel.closest('.lang-pick').hidden = true; }); });
  }

  /* Sign-in links go to sign-in.html with a way back to this page. */
  var here = location.pathname + location.search;
  if (!/sign-in|signed-out|session-expired/.test(location.pathname)) {
    document.querySelectorAll('a[href="sign-in.html"]').forEach(function (a) { a.href = T.signInUrl(here); });
  }

  /* The account itself. The header shows the name Quran ID shared, or "My account". */
  T.account = T.api.me().catch(function () { return null; });
  T.account.then(function (acc) {
    if (!acc) return;
    var btn = document.querySelector('.site-header .account-button');
    if (btn) {
      var wrap = document.createElement('div'); wrap.className = 'account-wrap';
      btn.parentNode.insertBefore(wrap, btn); wrap.appendChild(btn);
      var role = acc.role === 'maintainer' ? 'Maintainer' : acc.role === 'reviewer' ? 'Reviewer' : 'Reader';
      var name = acc.display_name || '', label = name ? name.split(' ')[0] : 'My account';
      btn.outerHTML = '<button class="account-button account-button--in" type="button" aria-expanded="false" aria-haspopup="menu"><span class="avatar" aria-hidden="true">' + T.esc((name || role).charAt(0).toUpperCase()) + '</span><span>' + T.esc(label) + '</span><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" style="width:16px;height:16px"><path d="m6 9 6 6 6-6"/></svg></button>';
      var nb = wrap.querySelector('button'), m = document.createElement('div');
      m.className = 'account-menu'; m.hidden = true; m.setAttribute('role', 'menu');
      m.innerHTML = '<p>' + (name ? 'Signed in as ' + T.esc(name) + ' · ' : 'Signed in with Quran ID · ') + role + (acc.reviewer_status === 'pending' ? ' (reviewer application pending)' : '') + '</p>' +
        '<a href="my-notes.html" role="menuitem">My notes</a>' +
        '<a href="my-suggestions.html" role="menuitem">My suggestions</a>' +
        (T.isReviewer(acc) ? '<a href="ai-review.html" role="menuitem">AI translation review</a><a href="review-queue.html" role="menuitem">Review queue</a>' : '') +
        '<button type="button" role="menuitem" data-out>Sign out</button>';
      wrap.appendChild(m);
      nb.addEventListener('click', function (e) { e.stopPropagation(); m.hidden = !m.hidden; nb.setAttribute('aria-expanded', String(!m.hidden)); });
      document.addEventListener('click', function () { m.hidden = true; nb.setAttribute('aria-expanded', 'false'); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !m.hidden) { m.hidden = true; nb.focus(); } });
      m.querySelector('[data-out]').addEventListener('click', T.signOut);
    }
    /* the phone menu gets My suggestions too, after My notes */
    var drawerNotes = document.querySelector('.drawer__panel a[href="my-notes.html"]');
    if (drawerNotes) {
      var ds = document.createElement('a');
      ds.className = 'nav-link'; ds.href = 'my-suggestions.html'; ds.textContent = 'My suggestions';
      if (/my-suggestions\.html$/.test(location.pathname)) ds.setAttribute('aria-current', 'page');
      drawerNotes.insertAdjacentElement('afterend', ds);
    }
    var drawerBtn = document.querySelector('.drawer__panel .btn--primary');
    if (drawerBtn) { drawerBtn.textContent = 'Sign out'; drawerBtn.removeAttribute('href'); drawerBtn.setAttribute('role', 'button'); drawerBtn.addEventListener('click', function (e) { e.preventDefault(); T.signOut(); }); }

    /* Reviewers see "Review queue" in place of "Become a reviewer". */
    if (T.isReviewer(acc)) {
      var on = /(review-queue|ai-review|change|verify-passage|raise-a-change)\.html$/.test(location.pathname);
      document.querySelectorAll('a[href="become-a-reviewer.html"]').forEach(function (a) {
        if (a.closest('footer')) return;
        a.href = 'review-queue.html'; a.textContent = 'Review queue';
        if (on) a.setAttribute('aria-current', 'page');
      });
    }
  });
})(window.TT);
