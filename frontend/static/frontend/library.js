/* "Choose a surah" (all 114 surahs) and a surah's passages. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (s) { return document.querySelector(s); };

  /* ---- All surahs ---- */
  var listBox = $('[data-surahs]');
  if (listBox) {
    var filter = $('[data-filter]'), surahs = [];
    var draw = function () {
      var term = (filter.value || '').trim().toLowerCase();
      var shown = surahs.filter(function (s) {
        return !term || String(s.number) === term || (s.name_english + ' ' + s.name_arabic).toLowerCase().indexOf(term) > -1;
      });
      listBox.innerHTML = shown.length ? shown.map(function (s) {
        return '<article class="surah-card"><div class="surah-card__title"><h2 class="surah-card__name">' + s.number + ' · ' + esc(s.name_english) + '</h2>' +
          '<span class="surah-card__meta">' + s.ayah_count + (s.ayah_count === 1 ? ' ayah' : ' ayahs') + '</span></div>' +
          '<p class="ayah-arabic" lang="ar" dir="rtl">' + esc(s.name_arabic) + '</p>' +
          '<a class="btn btn--secondary" href="surah.html?n=' + s.number + '" aria-label="Open surah, ' + esc(s.name_english) + '">Open surah</a></article>';
      }).join('') : '<p class="loading-note">No surah matches “' + esc(term) + '”.</p>';
    };
    T.api.get('/quran/surahs').then(function (data) {
      surahs = data; listBox.removeAttribute('aria-busy');
      if (!surahs.length) { listBox.innerHTML = '<div class="err-inline"><h2>No surahs yet</h2><p>The Quran has not been imported into this server.</p></div>'; return; }
      draw();
    }).catch(function () {
      listBox.innerHTML = '<div class="err-inline" role="alert"><h2>The surahs didn’t load</h2><p>Please try again in a moment.</p><button class="btn btn--secondary" type="button" onclick="location.reload()">Try again</button></div>';
    });
    filter.addEventListener('input', draw);
  }

  /* ---- One surah: its passages ---- */
  var box = $('[data-passages]');
  if (box) {
    var n = Number(T.param('n'));
    if (!(n >= 1 && n <= 114)) { location.replace('not-found.html'); return; }
    var langCode = T.pref.get('lang', 'en');

    Promise.all([T.api.get('/quran/surahs/' + n), T.sources()]).then(function (r) {
      var surah = r[0], source = T.pickSource(r[1]);
      document.title = surah.name_english + ' · Translated Tafsirs';
      $('[data-over]').textContent = 'Surah ' + surah.number + ' · ' + surah.name_arabic + ' · ' + surah.ayah_count + ' ayahs';
      $('[data-heading]').textContent = surah.name_english;
      if (!source) { box.innerHTML = '<p class="loading-note">No tafsir has been imported yet.</p>'; return; }

      return Promise.all([
        T.api.get('/tafsir/sources/' + encodeURIComponent(source.slug) + '/surahs/' + n + '/entries'),
        T.api.get('/content/chapters/' + n + '/verses', { language: langCode }).catch(function () { return null; })
      ]).then(function (r2) {
        // Blank passages (the author wrote nothing on those ayahs) are not listed.
        var passages = r2[0].filter(function (p) { return !p.blank; }), content = r2[1], byKey = {};
        (content ? content.verses : []).forEach(function (v) { byKey[v.verse_key] = v; });
        $('[data-sub]').textContent = source.name + (passages.length === 1 ? ' explains it in one passage. Read the ayahs and the tafsir together.'
          : ' explains it in ' + passages.length + ' passages. Pick one to read the ayahs and the tafsir together.');
        box.removeAttribute('aria-busy');
        if (!passages.length) {
          $('[data-sub]').textContent = source.name + ' has no commentary on this surah. Try another tafsir.';
          box.innerHTML = '<p class="loading-note">' + esc(source.name) + ' has no commentary on this surah.</p>'; return;
        }
        var credit = content && content.translation ? 'Ayah text and ' + esc(content.translation.name || 'translation') + ', from Quran Foundation' : 'Ayah text from Quran Foundation';
        box.innerHTML = passages.map(function (p) {
          var keys = p.ayah_keys.filter(function (k) { return Number(k.split(':')[0]) === n; });
          var first = keys[0], v = byKey[first], label = T.rangeLabel(keys);
          var preview = v ? '<p class="ayah-arabic" lang="ar" dir="rtl">' + esc(v.text_uthmani) + '</p>' +
            (v.translation ? '<p class="ayah-translation" dir="' + esc(content.direction) + '">' + esc(v.translation) + '</p>' : '') +
            '<p class="source-note">' + credit + '</p>' : '';
          return '<article class="surah-card passage-card"><div class="surah-card__title"><h2 class="surah-card__name">' + esc(label) + '</h2></div>' + preview +
            '<a class="btn btn--secondary" href="read.html?s=' + n + '&amp;a=' + first.split(':')[1] + '" aria-label="Read this passage, ' + esc(label) + '">Read this passage</a></article>';
        }).join('');
      });
    }).catch(function (e) {
      if (e && e.status === 404) { location.replace('not-found.html'); return; }
      box.innerHTML = '<div class="err-inline" role="alert"><h2>This surah didn’t load</h2><p>Please try again in a moment.</p><button class="btn btn--secondary" type="button" onclick="location.reload()">Try again</button></div>';
    });
  }
})();
