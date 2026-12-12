/* Landing page behaviour: language tabs (live demo) and the checking steps. No dependencies. */
(function () {
  var data = {
    ha: { name: 'Hausa', ayah: 'Godiya ta tabbata ga Allah, Ubangijin halittu;', credit: 'Abubakar Mahmoud Gumi' },
    sd: { name: 'Sindhi', ayah: 'سڀ ساراھ (خاص) جھانن جي پالڻھار الله کي جڳائي.', credit: 'Taj Mehmood Amroti' },
    sw: { name: 'Swahili', ayah: 'Sifa njema zote ni za Mwenyezi Mungu, Mola Mlezi wa viumbe vyote;', credit: 'Ali Muhsin Al-Barwani' },
    zh: { name: 'Chinese', ayah: '一切赞颂全归真主，众世界 的主，', credit: 'Ma Jian' },
    ja: { name: 'Japanese', ayah: '万有の主，アッラーにこそ凡ての称讃あれ，', credit: 'Ryoichi Mita' }
  };
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var demo = document.querySelector('.demo');
  if (demo) {
    /* Tabs come from /api/v1/languages and the ayah translation from the Content API
       (through the server). The built-in samples above are used if either is unavailable. */
    var tablist = demo.querySelector('[role=tablist]'), timer, live = {}, langs = {};
    var show = function (code) {
      var tabs = tablist.querySelectorAll('[role=tab]');
      tabs.forEach(function (t) { t.setAttribute('aria-selected', String(t.dataset.lang === code)); t.tabIndex = t.dataset.lang === code ? 0 : -1; });
      var L = langs[code] || {}, d = live[code] || data[code] || { name: L.name || code, ayah: '', credit: '' };
      var tr = demo.querySelector('.demo__translation');
      tr.textContent = d.ayah; tr.lang = code; tr.dir = L.direction || (code === 'sd' ? 'rtl' : 'ltr');
      demo.querySelector('.demo__credit').textContent = d.credit ? 'Ayah translation: ' + d.credit + (live[code] ? ' · Quran Foundation' : ' · Quran.com') : '';
      demo.querySelectorAll('.js-name').forEach(function (n) { n.textContent = L.name || d.name; });
      demo.dataset.stage = 'translating';
      clearTimeout(timer);
      timer = setTimeout(function () { demo.dataset.stage = 'ready'; }, reduce ? 0 : 2400);
      if (!live[code] && window.TT && TT.api) {
        TT.api.get('/content/chapters/1/verses', { language: code, from_ayah: 2, to_ayah: 2 }).then(function (c) {
          var v = c.verses[0]; if (!v || !v.translation) return;
          live[code] = { name: L.name, ayah: v.translation, credit: c.translation ? c.translation.name : '' };
          var sel = tablist.querySelector('[aria-selected=true]');
          if (sel && sel.dataset.lang === code) { tr.textContent = live[code].ayah; demo.querySelector('.demo__credit').textContent = live[code].credit ? 'Ayah translation: ' + live[code].credit + ' · Quran Foundation' : ''; }
        }).catch(function () {});
      }
    };
    var wire = function () {
      var tabs = tablist.querySelectorAll('[role=tab]');
      tabs.forEach(function (t, i) {
        t.addEventListener('click', function () { show(t.dataset.lang); });
        t.addEventListener('keydown', function (e) {
          var n = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (n) { var next = tabs[(i + n + tabs.length) % tabs.length]; next.focus(); show(next.dataset.lang); e.preventDefault(); }
        });
      });
      if (tabs.length) show(tabs[0].dataset.lang);
    };
    if (window.TT && TT.api) {
      TT.api.languages().then(function (ls) {
        ls = ls.filter(function (l) { return l.code !== 'en'; });
        if (!ls.length) throw new Error('no languages');
        ls.forEach(function (l) { langs[l.code] = l; });
        tablist.innerHTML = ls.map(function (l) {
          return '<button class="tab" role="tab" type="button" data-lang="' + TT.esc(l.code) + '" lang="' + TT.esc(l.code) + '" aria-selected="false" tabindex="-1">' + TT.esc(l.native_name) + '</button>';
        }).join('');
      }).catch(function () {}).then(wire);
    } else wire();
  }
  var steps = document.querySelectorAll('.step');
  var visuals = document.querySelectorAll('.visual');
  steps.forEach(function (s, i) {
    s.addEventListener('click', function () {
      steps.forEach(function (o, j) { o.setAttribute('aria-selected', String(i === j)); });
      visuals.forEach(function (v, j) { v.classList.toggle('is-on', i === j); });
    });
  });
})();
