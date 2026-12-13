/* "Choose a surah" (all 114 surahs) and a surah's passages. */
(function () {
  var T = window.TT, esc = T.esc, $ = function (s) { return document.querySelector(s); };

  /* ---- All surahs ---- */
  var listBox = $('[data-surahs]');
  if (listBox) {
    var filter = $('[data-filter]'), surahs = [], counts = null, previews = {};
    var langCode = T.pref.get('lang', 'en');

    var meta = function (s) {
      var m = s.ayah_count + (s.ayah_count === 1 ? ' ayah' : ' ayahs');
      if (counts) {
        var n = counts[s.number] || 0;
        m += n ? ' · ' + n + (n === 1 ? ' passage' : ' passages') : ' · no commentary';
      }
      return m;
    };
    /* The first ayah and its translation, once loaded; the Arabic name until then. */
    var preview = function (s) {
      var c = previews[s.number], v = c && c.verses && c.verses[0];
      if (!v) return '<p class="ayah-arabic" lang="ar" dir="rtl">' + esc(s.name_arabic) + '</p>';
      return '<p class="ayah-arabic" lang="ar" dir="rtl">' + esc(v.text_uthmani) + '</p>' +
        (v.translation ? '<p class="ayah-translation" lang="' + esc(c.language) + '" dir="' + esc(c.direction) + '">' + esc(v.translation) + '</p>' : '') +
        '<p class="source-note">' + (c.translation ? 'Ayah text and ' + esc(c.translation.name) + ' translation, from Quran Foundation' : 'Ayah text from Quran Foundation') + '</p>';
    };
    var load = function (card) {
      var n = Number(card.dataset.n);
      if (previews[n]) return;
      previews[n] = 'loading';
      T.api.get('/content/chapters/' + n + '/first-verse', { language: langCode }).then(function (c) {
        previews[n] = c;
        var box = listBox.querySelector('[data-n="' + n + '"] [data-preview]');
        if (box) box.innerHTML = preview(surahs.filter(function (x) { return x.number === n; })[0]);
      }, function () { previews[n] = 'failed'; });
    };
    var seen = 'IntersectionObserver' in window ? new IntersectionObserver(function (items) {
      items.forEach(function (it) { if (it.isIntersecting) { seen.unobserve(it.target); load(it.target); } });
    }, { rootMargin: '400px 0px' }) : null;

    var draw = function () {
      var term = (filter.value || '').trim().toLowerCase();
      var shown = surahs.filter(function (s) {
        return !term || String(s.number) === term || (s.name_english + ' ' + s.name_arabic).toLowerCase().indexOf(term) > -1;
      });
      if (seen) seen.disconnect();
      listBox.innerHTML = shown.length ? shown.map(function (s) {
        return '<article class="surah-card" data-n="' + s.number + '"><div class="surah-card__title"><h2 class="surah-card__name">' + s.number + ' · ' + esc(s.name_english) + '</h2>' +
          '<span class="surah-card__meta" data-meta>' + meta(s) + '</span></div>' +
          '<div class="surah-card__preview" data-preview>' + preview(s) + '</div>' +
          '<a class="btn btn--secondary" href="surah.html?n=' + s.number + '" aria-label="Open surah, ' + esc(s.name_english) + '">Open surah</a></article>';
      }).join('') : '<p class="loading-note">No surah matches “' + esc(term) + '”.</p>';
      Array.prototype.forEach.call(listBox.querySelectorAll('[data-n]'), function (card) { seen ? seen.observe(card) : load(card); });
    };
    T.api.get('/quran/surahs').then(function (data) {
      surahs = data; listBox.removeAttribute('aria-busy');
      if (!surahs.length) { listBox.innerHTML = '<div class="err-inline"><h2>No surahs yet</h2><p>The Quran has not been imported into this server.</p></div>'; return; }
      draw();
      /* Passages with commentary in the chosen tafsir, for the card headings. */
      return T.sources().then(function (list) {
        var source = T.pickSource(list);
        if (!source) return;
        return T.api.get('/tafsir/sources/' + encodeURIComponent(source.slug) + '/passage-counts').then(function (c) {
          counts = c;
          surahs.forEach(function (s) {
            var el = listBox.querySelector('[data-n="' + s.number + '"] [data-meta]');
            if (el) el.textContent = meta(s);
          });
        });
      }).catch(function () {});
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
        // Blank passages (the author wrote nothing on those ayahs) are listed too, marked as such.
        var passages = r2[0], content = r2[1], byKey = {};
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
          var none = p.blank ? '<p class="passage-card__blank">' + esc(source.name) + ' wrote no commentary on ' + (keys.length === 1 ? 'this ayah' : 'these ayahs') + '.</p>' : '';
          return '<article class="surah-card passage-card"><div class="surah-card__title"><h2 class="surah-card__name">' + esc(label) + '</h2></div>' + preview + none +
            '<a class="btn btn--secondary" href="read.html?s=' + n + '&amp;a=' + first.split(':')[1] + '" aria-label="Read this passage, ' + esc(label) + '">Read this passage</a></article>';
        }).join('');
      });
    }).catch(function (e) {
      if (e && e.status === 404) { location.replace('not-found.html'); return; }
      box.innerHTML = '<div class="err-inline" role="alert"><h2>This surah didn’t load</h2><p>Please try again in a moment.</p><button class="btn btn--secondary" type="button" onclick="location.reload()">Try again</button></div>';
    });
  }
  /* a new language from the header menu: show these pages in it */
  document.addEventListener('tt:lang', function () { location.reload(); });
})();
