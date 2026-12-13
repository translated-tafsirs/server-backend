/* Landing page behaviour: the live demo's language tabs, the checking steps and the
   languages strip. The demo and the steps loop on their own; see loop() below. No dependencies. */
(function () {
  var data = {
    en: { name: 'English', ayah: '[All] praise is [due] to Allah, Lord of the worlds -', credit: 'Saheeh International' },
    ha: { name: 'Hausa', ayah: 'Godiya ta tabbata ga Allah, Ubangijin halittu;', credit: 'Abubakar Mahmoud Gumi' },
    sd: { name: 'Sindhi', ayah: 'سڀ ساراھ (خاص) جھانن جي پالڻھار الله کي جڳائي.', credit: 'Taj Mehmood Amroti' },
    sw: { name: 'Swahili', ayah: 'Sifa njema zote ni za Mwenyezi Mungu, Mola Mlezi wa viumbe vyote;', credit: 'Ali Muhsin Al-Barwani' },
    zh: { name: 'Chinese', ayah: '一切赞颂全归真主，众世界 的主，', credit: 'Ma Jian' },
    ja: { name: 'Japanese', ayah: '万有の主，アッラーにこそ凡ての称讃あれ，', credit: 'Ryoichi Mita' }
  };
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Calls next() every `ms` while `root` is on screen. Waits while the pointer is over it,
     while it has keyboard focus, or while the browser tab is hidden. hold() is for a
     visitor's own click: the loop waits 10 seconds, then carries on from their choice.
     Off for reduced motion. */
  var loop = function (root, ms, next) {
    if (reduce || !root) return { hold: function () {}, start: function () {} };
    var timer, over = false, seen = true, heldUntil = 0, started = false;
    var paused = function () {
      return over || !seen || document.hidden || Date.now() < heldUntil ||
        !!root.querySelector(':focus-visible');
    };
    var wait = function (d) { clearTimeout(timer); timer = setTimeout(tick, d); };
    var tick = function () { if (paused()) return wait(500); next(); wait(ms); };
    root.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') over = true; });
    root.addEventListener('pointerleave', function () { over = false; });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) { seen = es[es.length - 1].isIntersecting; }, { threshold: 0.3 }).observe(root);
    }
    return {
      start: function () { if (!started) { started = true; wait(ms); } },
      hold: function () { heldUntil = Date.now() + 10000; wait(ms); }
    };
  };
  /* The scrolling languages strip, from the site's language list. The list is repeated
     three times and slides by one copy, so it loops without a gap on wide screens. */
  var strip = function (ls) {
    var track = document.querySelector('.section--langs .track'), list = document.querySelector('[data-lang-list]');
    if (!track) return;
    var one = ls.map(function (l) {
      return '<div class="lang-item"><b lang="' + TT.esc(l.code) + '">' + TT.esc(l.native_name) + '</b><span>' + TT.esc(l.name) + '</span></div>';
    }).join('');
    track.innerHTML = one + one + one;
    track.style.setProperty('--n', ls.length);
    if (list) {
      var names = ls.map(function (l) { return l.name; });
      list.textContent = names.length > 1 ? names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1] + '.' : names.join('') + '.';
    }
  };
  var demo = document.querySelector('.demo');
  if (demo) {
    /* Tabs come from /api/v1/languages and the ayah translation from the Content API
       (through the server). The built-in samples above are used if either is unavailable. */
    var tablist = demo.querySelector('[role=tablist]'), timer, live = {}, langs = {};
    /* Each language shows "Translating", then "Draft ready", then the next one. */
    var demoLoop = loop(demo, (reduce ? 0 : 2400) + 4600, function () {
      var tabs = tablist.querySelectorAll('[role=tab]'), sel = tablist.querySelector('[aria-selected=true]');
      var i = Array.prototype.indexOf.call(tabs, sel);
      if (tabs.length) show(tabs[(i + 1) % tabs.length].dataset.lang);
    });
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
        t.addEventListener('click', function () { show(t.dataset.lang); demoLoop.hold(); });
        t.addEventListener('keydown', function (e) {
          var n = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (n) { var next = tabs[(i + n + tabs.length) % tabs.length]; next.focus(); show(next.dataset.lang); demoLoop.hold(); e.preventDefault(); }
        });
      });
      if (tabs.length) show(tabs[0].dataset.lang);
      demoLoop.start();
    };
    if (window.TT && TT.api) {
      TT.api.languages().then(function (ls) {
        if (!ls.length) throw new Error('no languages');
        ls.forEach(function (l) { langs[l.code] = l; });
        tablist.innerHTML = ls.map(function (l) {
          return '<button class="tab" role="tab" type="button" data-lang="' + TT.esc(l.code) + '" lang="' + TT.esc(l.code) + '" aria-selected="false" tabindex="-1">' + TT.esc(l.native_name) + '</button>';
        }).join('');
        strip(ls);
      }).catch(function () {}).then(wire);
    } else wire();
  }
  /* The checking steps: a vertical tab list that moves 1 to 4 and back to 1. */
  var steps = document.querySelectorAll('.step');
  var visuals = document.querySelectorAll('.visual');
  var current = 0;
  var select = function (i) {
    current = i;
    steps.forEach(function (o, j) { o.setAttribute('aria-selected', String(i === j)); o.tabIndex = i === j ? 0 : -1; });
    visuals.forEach(function (v, j) { v.classList.toggle('is-on', i === j); });
  };
  var stepLoop = loop(document.querySelector('.steps-card'), 5000, function () { select((current + 1) % steps.length); });
  steps.forEach(function (s, i) {
    s.addEventListener('click', function () { select(i); stepLoop.hold(); });
    s.addEventListener('keydown', function (e) {
      var n = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0;
      if (!n) return;
      var j = (i + n + steps.length) % steps.length;
      select(j); steps[j].focus(); stepLoop.hold(); e.preventDefault();
    });
  });
  if (steps.length) stepLoop.start();
})();
