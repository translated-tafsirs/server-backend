/* Reader: one tafsir passage and the ayahs it explains.
   read.html?s=<surah>&a=<ayah> opens the passage of the chosen tafsir that covers that ayah.
   - Ayah text and ayah translation: /api/v1/content (Quran Foundation Content API, via the server)
   - Tafsir passage (the scholar's Arabic): /api/v1/tafsir
   - Tafsir translation and its review status: /api/v1/translations
   - Languages and tafsirs in the menus: /api/v1/languages and /api/v1/tafsir/sources.
     The tafsir menu lists only tafsirs readable in the chosen language. Arabic (TT.ARABIC)
     shows the scholar's original as the main text, in every tafsir.
   - The "Arabic" switch (the original beside a translation) is remembered across pages. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (s) { return document.querySelector(s); };
  var s = Number(T.param('s')), a = Number(T.param('a') || 1);
  if (!(s >= 1 && s <= 114) || !(a >= 1)) { location.replace('not-found.html'); return; }

  var ic = function (n) { return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-' + n + '"/></svg>'; };
  var state = { lang: T.pref.get('lang', 'en'), source: null };
  var langs = [], sources = [], surah = null, entry = null;

  var ayahBox = $('[data-ayahs]'), textBox = $('[data-text]'), trust = $('[data-trust]');
  var recitation = T.recitation(ayahBox);
  var arWrap = $('.tafsir__arabic'), sw = $('[data-arabic-switch]');
  sw.checked = T.pref.get('show-arabic', '0') === '1';
  sw.addEventListener('change', function () { T.pref.set('show-arabic', sw.checked ? '1' : '0'); syncSwitch(); });
  /* in Arabic mode the main text is the original, so the switch rests (its setting is kept) */
  function syncSwitch() {
    var ar = T.isArabic(state.lang);
    sw.disabled = ar; sw.closest('.switch').title = ar ? 'You are already reading the scholar’s Arabic' : '';
    arWrap.hidden = ar || !sw.checked;
  }

  function lang() { return langs.filter(function (l) { return l.code === state.lang; })[0] || langs[0]; }
  function failBox(title, msg) {
    return '<div class="err-inline" role="alert"><h2>' + title + '</h2><p>' + msg + '</p><button class="btn btn--secondary" type="button" onclick="location.reload()">Try again</button></div>';
  }

  /* ---- Ayahs ---- */
  function renderAyahs(keys) {
    var first = Number(keys[0].split(':')[1]), last = Number(keys[keys.length - 1].split(':')[1]);
    recitation.stop();
    ayahBox.setAttribute('aria-busy', 'true');
    var arabicOnly = T.isArabic(state.lang);
    return T.api.get('/content/chapters/' + s + '/verses', { language: T.ayahLanguage(state.lang), from_ayah: first, to_ayah: last }).then(function (c) {
      if (arabicOnly) { c.translation = null; c.verses.forEach(function (v) { v.translation = ''; }); }
      var rows = c.verses.map(function (v) {
        return '<div class="ayah-row" data-key="' + esc(v.verse_key) + '"><span class="medallion">' + esc(v.verse_key) + '</span><div class="ayah-row__text">' +
          '<p class="ayah-row__arabic" lang="ar" dir="rtl">' + esc(v.text_uthmani) + '</p>' +
        return '<div class="ayah-row"><span class="medallion">' + esc(v.verse_key) + '</span><div class="ayah-row__text">' +
          '<p class="ayah-row__arabic" lang="ar" dir="rtl">' + recitation.words(v, v.text_uthmani) + '</p>' +
          recitation.markup(v) +
          (v.translation ? '<p class="ayah-row__tr" lang="' + esc(c.language) + '" dir="' + esc(c.direction) + '">' + esc(v.translation) + '</p>' : '') +
          '</div></div>';
      }).join('');
      var credit = c.translation ? 'Translation: ' + esc(c.translation.name || 'Quran Foundation') + ' · Quran Foundation'
        : arabicOnly ? 'Arabic from Quran Foundation'
        : 'No ayah translation in ' + esc(lang().name) + ' yet · Arabic from Quran Foundation';
      ayahBox.innerHTML = rows + '<p class="ayah-credit">' + credit + '</p>';
      recitation.attach(s, keys);
    }).catch(function () {
      /* Content API unavailable: fall back to the Arabic stored on this server. */
      return T.api.get('/quran/surahs/' + s + '/ayahs').then(function (all) {
        var verses = all.filter(function (v) { return keys.indexOf(v.verse_key) > -1; });
        ayahBox.innerHTML = verses.map(function (v) {
          return '<div class="ayah-row" data-key="' + esc(v.verse_key) + '"><span class="medallion">' + esc(v.verse_key) + '</span><div class="ayah-row__text"><p class="ayah-row__arabic" lang="ar" dir="rtl">' + esc(v.arabic_text) + '</p></div></div>';
        }).join('') + '<p class="ayah-credit">' + (arabicOnly ? '' : 'The ayah translation is unavailable right now. ') + 'Arabic text: Quranic Universal Library (QUL).</p>';
        recitation.attach(s, keys);
          return '<div class="ayah-row"><span class="medallion">' + esc(v.verse_key) + '</span><div class="ayah-row__text"><p class="ayah-row__arabic" lang="ar" dir="rtl">' + recitation.words(v, v.arabic_text) + '</p>' + recitation.markup(v) + '</div></div>';
        }).join('') + '<p class="ayah-credit">' + (arabicOnly ? '' : 'The ayah translation is unavailable right now. ') + 'Arabic text: Quranic Universal Library (QUL).</p>' + recitation.credit(verses);
      }).catch(function () { recitation.stop(); ayahBox.innerHTML = failBox('The ayahs didn’t load', 'Please try again in a moment.'); });
    }).then(function () { ayahBox.removeAttribute('aria-busy'); });
  }

  /* ---- Tafsir ---- */
  function renderTafsir() {
    var L = lang(), src = state.source;
    $('[data-ar-label]').textContent = 'The scholar’s Arabic · ' + src.name + ' on QUL · shown exactly as published, never changed by AI';
    $('[data-arabic]').innerHTML = T.arabic(entry.source_html, entry.source_arabic, 'ar');
    trust.hidden = true; $('[data-suggest]').hidden = true;

    if (T.isArabic(L.code)) {
      /* Arabic mode: the scholar's original is the text; nothing to review or fix */
      textBox.innerHTML = '<div class="tafsir__arabic-text tafsir__text prose" lang="ar" dir="rtl">' + T.arabic(entry.source_html, entry.source_arabic, 'ar-main') + '</div>' +
        '<p class="ar-credit">The scholar’s Arabic · ' + esc(src.name) + ' on QUL · shown exactly as published, never changed by AI</p>';
      return Promise.resolve();
    }

    return T.api.get('/translations/by-entry/' + entry.id, { language: L.code, limit: 100 }).then(function (page) {
      var items = page.items;
      if (!items.length) {
        textBox.innerHTML = '<div class="state-note"><h2>Not available in ' + esc(L.name) + ' yet</h2><p>It will appear here once a maintainer has checked or released it. Meanwhile, here is the scholar’s Arabic.</p>' +
          '<div class="tafsir__arabic-text prose" lang="ar" dir="rtl">' + T.arabic(entry.source_html, entry.source_arabic, 'ar-only') + '</div><small>The scholar’s Arabic · ' + esc(src.name) + ' on QUL · never changed by AI</small></div>';
        return;
      }
      /* the translation is markdown: paragraphs, emphasis, lists and [[footnotes]] */
      /* reviewers also get passages readers can't see yet (public: false); say so */
      var hidden = items.filter(function (t) { return t.public === false; }).length;
      textBox.innerHTML = (hidden ? '<p class="hidden-note" role="note"><strong>Readers can’t see ' + (hidden === items.length ? 'this' : hidden + ' of ' + items.length + ' parts') + ' yet.</strong> You see it because you review ' + esc(L.name) + '. It shows to readers once a maintainer approves it or releases ' + esc(src.name) + ' in ' + esc(L.name) + '.</p>' : '') +
        '<div class="tafsir__text prose" lang="' + esc(items[0].language) + '" dir="' + esc(L.direction) + '">' +
        T.markdown(items.map(function (t) { return t.text; }).join('\n\n'), 'tafsir') + '</div>';
      var reviewed = items.every(function (t) { return t.verified; });
      trust.classList.toggle('is-unreviewed', !reviewed);
      trust.innerHTML = reviewed
        ? ic('circle-check') + '<p><strong>Reviewed</strong><span>Checked by a ' + esc(L.name) + ' reviewer against the scholar’s Arabic. Translated by AI, then checked by a person.</span></p>'
        : ic('circle-alert') + '<p><strong>Not reviewed yet</strong><span>Translated by AI from the scholar’s Arabic on QUL, and shown beside the original. A person hasn’t checked it yet.</span></p>';
      trust.hidden = false;
      var sug = $('[data-suggest]');
      sug.href = 'suggest-a-fix.html?e=' + entry.id + '&lang=' + encodeURIComponent(L.code) + '&back=' + encodeURIComponent('read.html' + location.search);
      sug.hidden = false;
    }).catch(function () {
      textBox.innerHTML = '<div class="err-inline" role="alert"><h2>Commentary is temporarily unavailable</h2><p>The ayahs above are still here. The tafsir didn’t load, so we can’t show ' + esc(src.name) + ' right now.</p><button class="btn btn--secondary" type="button" onclick="location.reload()">Try again</button></div>';
    });
  }

  /* ---- Header, pager and composer ---- */
  function renderFrame(keys) {
    var first = Number(keys[0].split(':')[1]), last = Number(keys[keys.length - 1].split(':')[1]);
    var label = T.rangeLabel(keys);
    document.title = label + ' · ' + surah.name_english + ' · Translated Tafsirs';
    $('[data-over]').textContent = 'Surah ' + surah.number + ' · ' + surah.name_english + ' · \u2067' + surah.name_arabic + '\u2069';
    $('[data-heading]').textContent = label;
    $('[data-sub]').textContent = keys.length === 1 ? 'One tafsir passage explains this ayah, so you read it on its own.'
      : 'One tafsir passage explains these ' + keys.length + ' ayahs, so you read them together.';
    $('[data-range]').textContent = label;
    var back = $('[data-back]'); back.href = 'surah.html?n=' + s; back.querySelector('span').textContent = 'Back to ' + surah.name_english;
    var comp = $('.composer'); comp.dataset.ref = surah.name_english + ' ' + keys[0] + (keys.length > 1 ? ' to ' + keys[keys.length - 1] : '');
    comp.dataset.keys = keys.join(' ');
    document.dispatchEvent(new CustomEvent('tt:passage', { detail: { keys: keys } }));
    $('[data-quote]').textContent = label + ' · ' + surah.name_english;

    renderPager(first, last, null);
    surahPassages().then(function (list) { renderPager(first, last, list); }, function () {});
  }

  /* Passages of this surah, blank ones included, in reading order (once per tafsir). */
  var passageCache = {};
  function surahPassages() {
    if (!state.source) return Promise.reject(new Error('no tafsir'));
    var slug = state.source.slug;
    if (!passageCache[slug]) {
      passageCache[slug] = T.api.get('/tafsir/sources/' + encodeURIComponent(slug) + '/surahs/' + s + '/entries').then(function (list) {
        return list.map(function (p) {
          return p.ayah_keys.filter(function (k) { return Number(k.split(':')[0]) === s; });
        }).filter(function (keys) { return keys.length; });
      });
      passageCache[slug].catch(function () { delete passageCache[slug]; });
    }
    return passageCache[slug];
  }

  /* Previous and next passage. Without the passage list yet, step one ayah. */
  function renderPager(first, last, list) {
    function link(keys, small) {
      return { href: 'read.html?s=' + s + '&a=' + keys[0].split(':')[1], small: small, b: T.rangeLabel(keys) };
    }
    var before = null, after = null;
    if (list) {
      list.forEach(function (keys) {
        var a = Number(keys[0].split(':')[1]);
        if (a < first) before = keys;
        if (a > last && !after) after = keys;
      });
    } else {
      if (first > 1) before = [s + ':' + (first - 1)];
      if (last < surah.ayah_count) after = [s + ':' + (last + 1)];
    }
    var prev = before ? link(before, 'Previous passage')
      : s > 1 ? { href: 'surah.html?n=' + (s - 1), small: 'Previous surah', b: 'Surah ' + (s - 1) } : { href: 'surahs.html', small: 'Back to', b: 'All surahs' };
    var next = after ? link(after, 'Next passage')
      : s < 114 ? { href: 'surah.html?n=' + (s + 1), small: 'Next surah', b: 'Surah ' + (s + 1) } : { href: 'surahs.html', small: 'Back to', b: 'All surahs' };
    $('[data-pager]').innerHTML =
      '<a href="' + esc(prev.href) + '">' + ic('arrow-left') + '<span><small>' + prev.small + '</small><b>' + prev.b + '</b></span></a>' +
      '<a class="next" href="' + esc(next.href) + '"><span><small>' + next.small + '</small><b>' + next.b + '</b></span>' + ic('arrow-right') + '</a>';
  }

  /* No tafsir can be read in this language: say so and offer the Arabic. */
  function noneReadable() {
    var L = lang();
    $('[data-menu=tafsir]').hidden = true; syncSwitch();
    trust.hidden = true; $('[data-suggest]').hidden = true;
    textBox.innerHTML = '<div class="state-note"><h2>No tafsir is available in ' + esc(L.name) + ' yet</h2><p>Translations appear here once a maintainer has checked or released them. Meanwhile, every tafsir can be read in the scholar’s Arabic.</p>' +
      '<button class="btn btn--primary" type="button" data-read-arabic>Read in Arabic</button></div>';
    textBox.querySelector('[data-read-arabic]').addEventListener('click', function () { T.setLang('ar'); });
    var keys = [s + ':' + a]; renderFrame(keys); return renderAyahs(keys);
  }

  function load() {
    recitation.stop();
    /* the tafsir must be readable in the chosen language; pick another if not */
    if (!state.source || !T.sourceReadable(state.source, state.lang)) state.source = T.pickSource(sources, state.lang);
    if (!state.source) return noneReadable();
    $('[data-menu=tafsir]').hidden = false; syncSwitch();
    textBox.innerHTML = '<div class="skeleton" style="width:90%"></div><div class="skeleton" style="width:80%;margin-top:12px"></div>';
    syncLabels();
    return T.api.get('/tafsir/ayah/' + s + '/' + a, { source: state.source.slug }).then(function (entries) {
      entry = entries[0] || null;
      var keys = entry ? entry.ayah_keys.filter(function (k) { return Number(k.split(':')[0]) === s; }) : [s + ':' + a];
      if (!keys.length) keys = [s + ':' + a];
      renderFrame(keys);
      var jobs = [renderAyahs(keys)];
      if (entry && !entry.source_arabic) {
        /* the scholar wrote nothing on these ayahs, so there is nothing to translate */
        trust.hidden = true; $('[data-suggest]').hidden = true; $('[data-arabic]').textContent = '';
        $('[data-ar-label]').textContent = '';
        textBox.innerHTML = '<div class="state-note"><h2>No commentary on ' + (keys.length === 1 ? 'this ayah' : 'these ayahs') + '</h2><p>' + esc(state.source.name) +
          ' wrote nothing on ' + (keys.length === 1 ? 'it' : 'them') + ', so there is nothing to translate. The ayahs are above; read on with the next passage.</p></div>';
      } else if (entry) jobs.push(renderTafsir());
      else {
        trust.hidden = true; $('[data-suggest]').hidden = true; $('[data-arabic]').textContent = '';
        textBox.innerHTML = '<div class="state-note"><h2>No ' + esc(state.source.name) + ' passage for this ayah</h2><p>Try another tafsir from the menu above.</p></div>';
      }
      return Promise.all(jobs);
    }).catch(function (e) {
      if (e && e.status === 404) { location.replace('not-found.html'); return; }
      textBox.innerHTML = failBox('This passage didn’t load', 'Please try again in a moment.');
    });
  }

  /* ---- Menus (languages and tafsirs come from the server) ---- */
  function syncLabels() {
    var L = lang();
    $('[data-menu=lang] [data-label]').textContent = L ? L.name : 'Language';
    $('[data-menu=tafsir] [data-label]').textContent = state.source ? state.source.name : 'Tafsir';
  }
  function closeAll(except) {
    document.querySelectorAll('.menu-wrap').forEach(function (w) {
      if (w === except) return;
      w.querySelector('.menu').hidden = true; w.querySelector('.select').setAttribute('aria-expanded', 'false');
    });
  }
  /* items: a function, so a menu's choices can change (the tafsirs follow the language) */
  function setupMenu(w, items, current, choose) {
    var btn = w.querySelector('.select'), ul = w.querySelector('.menu');
    function fill() {
      ul.innerHTML = items().map(function (it) {
        return '<li role="option" tabindex="-1" data-v="' + esc(it.v) + '"' + (it.lang ? ' lang="' + esc(it.lang) + '"' : '') + '><span class="menu__tick">' + ic('check') + '</span><span class="menu__label">' + esc(it.label) + '</span></li>';
      }).join('');
    }
    function sync() { ul.querySelectorAll('li').forEach(function (li) { li.setAttribute('aria-selected', String(li.dataset.v === current())); }); }
    function open() { closeAll(w); fill(); ul.hidden = false; btn.setAttribute('aria-expanded', 'true'); sync(); (ul.querySelector('[aria-selected=true]') || ul.firstChild).focus(); }
    function close() { ul.hidden = true; btn.setAttribute('aria-expanded', 'false'); }
    btn.addEventListener('click', function () { ul.hidden ? open() : close(); });
    btn.addEventListener('keydown', function (e) { if (e.key === 'ArrowDown') { e.preventDefault(); open(); } });
    ul.addEventListener('click', function (e) { var li = e.target.closest('li'); if (!li) return; close(); btn.focus(); if (li.dataset.v !== current()) choose(li.dataset.v); });
    ul.addEventListener('keydown', function (e) {
      var all = [].slice.call(ul.querySelectorAll('li')), i = all.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); all[(i + 1) % all.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); all[(i - 1 + all.length) % all.length].focus(); }
      else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); document.activeElement.click(); }
      else if (e.key === 'Escape' || e.key === 'Tab') { close(); btn.focus(); }
    });
  }
  document.addEventListener('click', function (e) { if (!e.target.closest('.menu-wrap')) closeAll(); });

  Promise.all([T.api.get('/quran/surahs/' + s), T.sources(), T.api.readableLanguages()]).then(function (r) {
    surah = r[0]; sources = r[1]; langs = r[2];
    if (a > surah.ayah_count) { location.replace('not-found.html'); return; }
    if (!langs.length) langs = [{ code: 'en', name: 'English', native_name: 'English', direction: 'ltr' }];
    if (!lang() || lang().code !== state.lang) state.lang = langs[0].code;
    if (!sources.length) { textBox.innerHTML = '<p class="loading-note">No tafsir has been imported yet.</p>'; return; }

    setupMenu($('[data-menu=lang]'), function () {
      return langs.map(function (l) {
        return { v: l.code, lang: l.code, label: l.native_name && l.native_name !== l.name ? l.name + ' · ' + l.native_name : l.name };
      });
    }, function () { return state.lang; }, function (v) { T.setLang(v); });
    setupMenu($('[data-menu=tafsir]'), function () {
      return sources.filter(function (x) { return T.sourceReadable(x, state.lang); }).map(function (x) { return { v: x.slug, label: x.name }; });
    }, function () { return state.source && state.source.slug; },
      function (v) { state.source = sources.filter(function (x) { return x.slug === v; })[0]; T.pref.set('source', v); load(); });
    /* the header's language menu and this one stay in step */
    document.addEventListener('tt:lang', function (e) {
      if (e.detail.code === state.lang || !langs.some(function (l) { return l.code === e.detail.code; })) return;
      state.lang = e.detail.code; load();
    });
    return load();
  }).catch(function (e) {
    if (e && e.status === 404) { location.replace('not-found.html'); return; }
    recitation.stop();
    ayahBox.innerHTML = failBox('This passage didn’t load', 'Please try again in a moment.');
    textBox.innerHTML = '';
  });
})();
