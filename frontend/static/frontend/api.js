/* API client for the Django backend on the same origin.
   - GET/POST JSON under /api/v1, with the CSRF token on POST.
   - TT.api.me() resolves to the signed-in account, or null.
   - TT.esc() escapes text for HTML. */
window.TT = window.TT || {};
(function (TT) {
  var BASE = '/api/v1';

  function cookie(name) {
    var m = document.cookie.match('(?:^|; )' + name + '=([^;]*)');
    return m ? decodeURIComponent(m[1]) : '';
  }

  function ApiError(status, detail) {
    this.status = status; this.message = detail || ('Request failed (' + status + ')');
  }
  ApiError.prototype = Object.create(Error.prototype);

  function request(method, path, body) {
    var opts = { method: method, credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.headers['X-CSRFToken'] = cookie('csrftoken');
      opts.body = JSON.stringify(body);
    }
    return fetch(BASE + path, opts).then(function (r) {
      return r.text().then(function (t) {
        var data = null; try { data = t ? JSON.parse(t) : null; } catch (e) {}
        if (!r.ok) {
          var d = data && data.detail;
          throw new ApiError(r.status, typeof d === 'string' ? d : (d && d[0] && d[0].msg) || '');
        }
        return data;
      });
    });
  }

  function qs(params) {
    var q = Object.keys(params || {}).filter(function (k) { return params[k] !== undefined && params[k] !== null && params[k] !== ''; })
      .map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(params[k]); }).join('&');
    return q ? '?' + q : '';
  }

  var mePromise;
  TT.api = {
    Error: ApiError,
    get: function (path, params) { return request('GET', path + qs(params)); },
    post: function (path, body) { return request('POST', path, body || {}); },
    me: function () {
      if (!mePromise) {
        mePromise = request('GET', '/accounts/me').catch(function (e) { if (e.status === 401 || e.status === 403) return null; throw e; });
      }
      return mePromise;
    },
    languages: (function () {
      var p; return function () { return p || (p = request('GET', '/languages')); };
    })()
  };

  TT.esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  TT.param = function (name) { return new URLSearchParams(location.search).get(name); };

  /* Pages that need a signed-in user: send them to sign in, then back here. */
  TT.signInUrl = function (next) {
    return 'sign-in.html?next=' + encodeURIComponent(next || (location.pathname + location.search));
  };

  /* An expired session on a POST: show the designed "session expired" page. */
  TT.handleAuthError = function (e) {
    if (e && e.status === 401) { location.href = 'session-expired.html?next=' + encodeURIComponent(location.pathname + location.search); return true; }
    return false;
  };

  TT.languageByCode = function (code) {
    return TT.api.languages().then(function (ls) { return ls.filter(function (l) { return l.code === code; })[0] || null; });
  };

  /* Reader preferences: tafsir source and language, remembered in this browser. */
  TT.pref = {
    get: function (k, d) { return TT.param(k) || localStorage.getItem('tt-' + k) || d; },
    set: function (k, v) { localStorage.setItem('tt-' + k, v); }
  };
  TT.sources = (function () {
    var p; return function () { return p || (p = request('GET', '/tafsir/sources')); };
  })();
  TT.pickSource = function (sources) {
    var want = TT.pref.get('source', 'ibn-kathir');
    return sources.filter(function (s) { return s.slug === want; })[0] || sources[0] || null;
  };

  /* "Ayah 1", "Ayahs 2 to 4" from verse keys like ["1:2","1:3","1:4"]. */
  TT.rangeLabel = function (keys) {
    var a = keys.map(function (k) { return Number(k.split(':')[1]); });
    if (!a.length) return '';
    return a.length === 1 ? 'Ayah ' + a[0] : 'Ayahs ' + a[0] + ' to ' + a[a.length - 1];
  };

  /* Word diff (longest common subsequence) as HTML: .add, .rem and .chg spans. */
  TT.wordDiff = function (oldText, newText) {
    function words(x) { return String(x || '').trim().split(/\s+/).filter(Boolean); }
    var a = words(oldText), b = words(newText), m = a.length, n = b.length, t = [], i, j;
    for (i = 0; i <= m; i++) t.push(new Array(n + 1).fill(0));
    for (i = m - 1; i >= 0; i--) for (j = n - 1; j >= 0; j--) t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    var ops = []; i = 0; j = 0;
    while (i < m && j < n) { if (a[i] === b[j]) { ops.push(['=', a[i]]); i++; j++; } else if (t[i + 1][j] >= t[i][j + 1]) ops.push(['-', a[i++]]); else ops.push(['+', b[j++]]); }
    while (i < m) ops.push(['-', a[i++]]); while (j < n) ops.push(['+', b[j++]]);
    var html = '', k = 0;
    while (k < ops.length) {
      if (ops[k][0] === '=') { html += '<span>' + TT.esc(ops[k][1]) + '</span> '; k++; continue; }
      var dels = [], adds = [];
      while (k < ops.length && ops[k][0] !== '=') { (ops[k][0] === '-' ? dels : adds).push(ops[k][1]); k++; }
      if (dels.length === 1 && adds.length === 1) html += '<span class="chg">' + TT.esc(adds[0]) + '</span> ';
      else { if (dels.length) html += '<span class="rem">' + TT.esc(dels.join(' ')) + '</span> '; if (adds.length) html += '<span class="add">' + TT.esc(adds.join(' ')) + '</span> '; }
    }
    return html;
  };

  TT.shortDate = function (iso) {
    var d = new Date(iso); return isNaN(d) ? '' : d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'short' });
  };
})(window.TT);
