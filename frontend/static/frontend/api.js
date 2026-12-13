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
    })(),
    /* Languages a reader can actually read: ones with passages a maintainer released or
       approved (translated_entries > 0), plus the signed-in reviewer's own languages so they
       can preview work readers can't see yet. If none have anything, every language is
       listed. Arabic (TT.ARABIC: the scholar's original, every tafsir) always comes last.
       For menus that pick a reading language; the reviewer sign-up and review pages use
       languages(). */
    readableLanguages: (function () {
      var p;
      return function () {
        return p || (p = Promise.all([
          TT.api.languages(),
          TT.api.me().catch(function () { return null; })
        ]).then(function (r) {
          var mine = ((r[1] && r[1].reviewer_languages) || []).map(function (l) { return l.language; });
          var ok = r[0].filter(function (l) { return l.translated_entries > 0 || mine.indexOf(l.code) > -1; });
          return (ok.length ? ok : r[0]).filter(function (l) { return l.code !== 'ar'; }).concat([TT.ARABIC]);
        }));
      };
    })()
  };

  TT.esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  /* Tafsir text is markdown. TT.markdown(text, id) returns safe HTML:
     - every line is its own paragraph: the importer keeps one line break between
       paragraphs (it drops blank lines), so a single break must start a new one
     - "# " to "###### " headings, "- " or "* " bullets, "1. " numbered lists, "> " quotes
     - **bold**, *italic*
     - [[note text]] becomes a numbered footnote, listed under the text and linked both ways
     Everything is escaped first, so the text can never add its own HTML.
     id makes the footnote anchors unique when a page shows several texts. */
  TT.markdown = function (text, id) {
    var notes = [], pre = 'fn-' + (id || 'x') + '-';
    var src = String(text == null ? '' : text).replace(/\u0000/g, '').replace(/\r\n?/g, '\n')
      .replace(/\[\[([\s\S]+?)\]\]/g, function (_, note) { notes.push(note.trim()); return '\u0000' + notes.length + '\u0000'; });

    function inline(s) {
      return TT.esc(s)
        .replace(/\*\*(?=\S)([\s\S]*?\S)\*\*/g, '<strong>$1</strong>')
        .replace(/(^|[^*\w])\*(?=\S)([^*\n]*?\S)\*(?![*\w])/g, '$1<em>$2</em>')
        .replace(/\u0000(\d+)\u0000/g, function (_, n) {
          return '<sup class="fn-ref"><a href="#' + pre + n + '" id="' + pre + 'ref-' + n + '" aria-label="Note ' + n + '">' + n + '</a></sup>';
        });
    }

    var html = '', para = [], list = null;
    function flushPara() { if (para.length) { html += '<p>' + para.map(inline).join('<br>') + '</p>'; para = []; } }
    function flushList() { if (list) { html += '<' + list.tag + '>' + list.items.map(function (x) { return '<li>' + inline(x) + '</li>'; }).join('') + '</' + list.tag + '>'; list = null; } }
    function flush() { flushPara(); flushList(); }

    src.split('\n').forEach(function (line) {
      var m;
      if (!line.trim()) { flush(); return; }
      if ((m = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/))) {
        flush(); var lvl = Math.min(m[1].length + 2, 6);
        html += '<h' + lvl + '>' + inline(m[2]) + '</h' + lvl + '>'; return;
      }
      if ((m = line.match(/^\s{0,3}[-*•]\s+(.+)$/)) || (m = line.match(/^\s{0,3}\d{1,3}[.)]\s+(.+)$/))) {
        var tag = /^\s{0,3}[-*•]/.test(line) ? 'ul' : 'ol';
        flushPara(); if (list && list.tag !== tag) flushList();
        if (!list) list = { tag: tag, items: [] };
        list.items.push(m[1]); return;
      }
      if ((m = line.match(/^\s{0,3}>\s?(.*)$/))) { flush(); html += '<blockquote><p>' + inline(m[1]) + '</p></blockquote>'; return; }
      if (list && /^\s{2,}\S/.test(line)) { list.items[list.items.length - 1] += '\n' + line.trim(); return; }
      flush(); para.push(line.trim()); flushPara();
    });
    flush();

    if (notes.length) {
      html += '<ol class="footnotes" aria-label="Notes">' + notes.map(function (note, i) {
        var n = i + 1;
        /* a note's lines are its own paragraphs, like the passage's */
        var lines = note.split(/\n+/).map(function (x) { return x.trim(); }).filter(Boolean);
        var back = ' <a class="fn-back" href="#' + pre + 'ref-' + n + '" aria-label="Back to the text">↩</a>';
        return '<li id="' + pre + n + '">' + (lines.length > 1
          ? lines.map(function (x, j) { return '<p>' + inline(x) + (j === lines.length - 1 ? back : '') + '</p>'; }).join('')
          : inline(note) + back) + '</li>';
      }).join('') + '</ol>';
    }
    return html;
  };

  /* The scholar's Arabic. TT.arabic(html, text, id) formats QUL's original HTML
     safely, or falls back to the stored text (formatted like a translation).
     - Kept: paragraphs, headings (as h3/h4), line breaks, bold, and Quran quotes
       (QUL's qpc-hafs spans) as <span class="quran">. Every attribute is dropped.
     - Unknown tags are unwrapped (their text stays); script, style and other
       embedded content is removed with its content.
     - [[note text]] becomes a numbered footnote, as in TT.markdown, even when the
       note runs over several paragraphs. */
  var AR_KEEP = { P: 'p', H1: 'h3', H2: 'h3', H3: 'h3', H4: 'h4', H5: 'h4', H6: 'h4', BR: 'br', B: 'strong', STRONG: 'strong', BLOCKQUOTE: 'blockquote', UL: 'ul', OL: 'ol', LI: 'li' };
  var AR_DROP = /^(SCRIPT|STYLE|IFRAME|OBJECT|EMBED|TEMPLATE|NOSCRIPT|SVG|MATH|IMG|VIDEO|AUDIO|LINK|META|FORM|INPUT|BUTTON|TEXTAREA|SELECT)$/;
  TT.arabic = function (html, text, id) {
    if (!html || typeof DOMParser === 'undefined') return TT.markdown(text, id || 'ar');
    var doc = new DOMParser().parseFromString('<body>' + html + '</body>', 'text/html');

    function walk(node) {
      var out = '';
      node.childNodes.forEach(function (n) {
        if (n.nodeType === 3) { out += TT.esc(n.nodeValue.replace(/\s+/g, ' ')); return; }
        if (n.nodeType !== 1 || AR_DROP.test(n.tagName)) return;
        var inner = walk(n), tag = AR_KEEP[n.tagName];
        if (tag === 'br') out += '<br>';
        else if (tag) out += inner.trim() ? '<' + tag + '>' + inner.trim() + '</' + tag + '>' : '';
        else if (n.tagName === 'SPAN' && /\bqpc-hafs\b/.test(n.className)) out += '<span class="quran">' + inner + '</span>';
        else out += inner;
      });
      return out;
    }
    var safe = walk(doc.body).trim();
    if (!/<(p|h3|h4|ul|ol|blockquote)>/.test(safe)) safe = safe ? '<p>' + safe + '</p>' : '';

    /* Footnotes. A [[note]] can run over several paragraphs, so the safe HTML is read
       piece by piece (our own tags, [[, ]] and text). Inside a note, text goes to the note
       and every tag stays in the main text, so both stay balanced; paragraph breaks inside
       the note become the note's own paragraphs. A [[ with no ]] after it stays as text. */
    var notes = [], pre = 'fn-' + (id || 'ar') + '-';
    var toks = safe.split(/(<\/?(?:p|h3|h4|strong|blockquote|ul|ol|li|span)(?: class="quran")?>|<br>|\[\[|\]\])/).filter(Boolean);
    var lastClose = toks.lastIndexOf(']]');
    var BLOCK = /^<\/?(?:p|h3|h4|blockquote|ul|ol|li)>$/, OPEN = /^<(strong|span)\b/, CLOSE = /^<\/(strong|span)>$/;
    var main = [], note = null, skip = { strong: 0, span: 0 };
    toks.forEach(function (tok, i) {
      var m;
      if (!note) {
        if (tok === '[[' && i < lastClose) {
          note = { parts: [''], open: [] };
          var n = notes.length + 1;
          main.push('<sup class="fn-ref"><a href="#' + pre + n + '" id="' + pre + 'ref-' + n + '" aria-label="حاشية ' + n + '">' + n + '</a></sup>');
        } else if ((m = tok.match(CLOSE)) && skip[m[1]]) skip[m[1]]--; /* its opener went into a note */
        else main.push(tok);
        return;
      }
      var cur = note.parts.length - 1;
      if (tok === ']]') {
        /* close what the note left open; the matching closers later in the text are dropped */
        note.open.reverse().forEach(function (t) { note.parts[cur] += '</' + t + '>'; skip[t]++; });
        notes.push(note.parts.map(function (x) { return x.trim(); }).filter(Boolean));
        note = null;
      } else if (BLOCK.test(tok)) {
        main.push(tok);
        if (note.parts[cur].trim()) note.parts.push('');
      } else if ((m = tok.match(OPEN))) { note.open.push(m[1]); note.parts[cur] += tok; }
      else if ((m = tok.match(CLOSE))) {
        if (note.open[note.open.length - 1] === m[1]) { note.open.pop(); note.parts[cur] += tok; }
        else main.push(tok); /* opened before the note */
      } else note.parts[cur] += tok === '[[' ? '' : tok;
    });
    safe = main.join('');
    /* drop blocks the notes emptied */
    for (var k = 0; k < 3; k++) safe = safe.replace(/<(p|h3|h4|li|blockquote)>\s*<\/\1>/g, '');
    if (notes.length) {
      safe += '<ol class="footnotes" aria-label="الحواشي">' + notes.map(function (parts, i) {
        var n = i + 1, back = ' <a class="fn-back" href="#' + pre + 'ref-' + n + '" aria-label="العودة إلى النص">↩</a>';
        if (!parts.length) parts = [''];
        return '<li id="' + pre + n + '">' + (parts.length === 1 ? parts[0] + back
          : parts.map(function (x, j) { return '<p>' + x + (j === parts.length - 1 ? back : '') + '</p>'; }).join('')) + '</li>';
      }).join('') + '</ol>';
    }
    return safe;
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
  /* Arabic as a reading language: the scholar's original text, in every tafsir. */
  TT.ARABIC = { code: 'ar', name: 'Arabic', native_name: 'العربية', direction: 'rtl', original: true };
  TT.isArabic = function (code) { return code === 'ar'; };
  /* Whether a tafsir can be read in a language: the server lists the languages (released
     or approved passages, plus a reviewer's own languages); Arabic always works. */
  TT.sourceReadable = function (source, code) {
    return TT.isArabic(code) || (source.languages || []).indexOf(code) > -1;
  };
  /* The remembered tafsir, else the first one. With a language code, only tafsirs
     readable in it count, and null means none is. */
  TT.pickSource = function (sources, code) {
    var want = TT.pref.get('source', 'ibn-kathir');
    var list = code ? sources.filter(function (s) { return TT.sourceReadable(s, code); }) : sources;
    return list.filter(function (s) { return s.slug === want; })[0] || list[0] || null;
  };
  /* The ayah translation language for the Content API: Arabic mode shows no translation,
     so it asks in English and drops the translation. */
  TT.ayahLanguage = function (code) { return TT.isArabic(code) ? 'en' : code; };

  /* "Ayah 1", "Ayahs 2 to 4" from verse keys like ["1:2","1:3","1:4"]. */
  TT.rangeLabel = function (keys) {
    var a = keys.map(function (k) { return Number(k.split(':')[1]); });
    if (!a.length) return '';
    return a.length === 1 ? 'Ayah ' + a[0] : 'Ayahs ' + a[0] + ' to ' + a[a.length - 1];
  };

  /* Word diff (longest common subsequence) as HTML: .add, .rem and .chg spans. */
  TT.wordDiff = function (oldText, newText) {
    /* words, plus line breaks as their own tokens so paragraphs survive */
    function words(x) { return String(x || '').replace(/\r\n?/g, '\n').trim().split(/([ \t]*\n[\s]*)|[ \t]+/).filter(Boolean).map(function (w) { return /\n/.test(w) ? (/\n[\s]*\n/.test(w) ? '\n\n' : '\n') : w; }); }
    function tok(w) { return w === '\n\n' ? '<br><br>' : w === '\n' ? '<br>' : TT.esc(w); }
    var a = words(oldText), b = words(newText), m = a.length, n = b.length, t = [], i, j;
    for (i = 0; i <= m; i++) t.push(new Array(n + 1).fill(0));
    for (i = m - 1; i >= 0; i--) for (j = n - 1; j >= 0; j--) t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    var ops = []; i = 0; j = 0;
    while (i < m && j < n) { if (a[i] === b[j]) { ops.push(['=', a[i]]); i++; j++; } else if (t[i + 1][j] >= t[i][j + 1]) ops.push(['-', a[i++]]); else ops.push(['+', b[j++]]); }
    while (i < m) ops.push(['-', a[i++]]); while (j < n) ops.push(['+', b[j++]]);
    var html = '', k = 0;
    while (k < ops.length) {
      if (ops[k][0] === '=') { html += /\n/.test(ops[k][1]) ? tok(ops[k][1]) : '<span>' + tok(ops[k][1]) + '</span> '; k++; continue; }
      var dels = [], adds = [];
      while (k < ops.length && ops[k][0] !== '=') { (ops[k][0] === '-' ? dels : adds).push(ops[k][1]); k++; }
      if (dels.length === 1 && adds.length === 1 && !/\n/.test(adds[0] + dels[0])) html += '<span class="chg">' + tok(adds[0]) + '</span> ';
      else { if (dels.length) html += '<span class="rem">' + dels.map(tok).join(' ') + '</span> '; if (adds.length) html += '<span class="add">' + adds.map(tok).join(' ') + '</span> '; }
    }
    return html;
  };

  TT.shortDate = function (iso) {
    var d = new Date(iso); return isNaN(d) ? '' : d.getDate() + ' ' + d.toLocaleString('en-GB', { month: 'short' });
  };
})(window.TT);
