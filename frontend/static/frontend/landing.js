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
  /* How long each language stays in the demo: "Translating" (2.4 s), "Draft ready" fading in
     (0.7 s), then half a second. The checking steps below stay just as long. */
  var DEMO_STEP_MS = 2400 + 700 + 500;

  /* Calls next() every `ms` (a number, or a function giving the next wait) while `root` is on screen. Waits while the pointer is over it,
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
    var gap = function () { return typeof ms === 'function' ? ms() : ms; };
    var tick = function () { if (paused()) return wait(500); next(); wait(gap()); };
    root.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') over = true; });
    root.addEventListener('pointerleave', function () { over = false; });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) { seen = es[es.length - 1].isIntersecting; }, { threshold: 0.3 }).observe(root);
    }
    return {
      start: function () { if (!started) { started = true; wait(gap()); } },
      hold: function () { heldUntil = Date.now() + 10000; wait(gap()); }
    };
  };
  /* The scrolling languages strip, from the languages readers can read. The list is
     repeated enough times to fill a wide screen twice over and slides by one copy, so it
     loops without a gap however few languages there are. */
  var strip = function (ls) {
    var track = document.querySelector('.section--langs .track'), list = document.querySelector('[data-lang-list]');
    if (!track) return;
    var one = ls.map(function (l) {
      return '<div class="lang-item"><b lang="' + TT.esc(l.code) + '">' + TT.esc(l.native_name) + '</b><span>' + TT.esc(l.name) + '</span></div>';
    }).join('');
    var copies = Math.max(3, Math.ceil(2600 / (ls.length * 220)) + 1);
    track.innerHTML = new Array(copies + 1).join(one);
    track.style.setProperty('--n', ls.length);
    track.style.setProperty('--copies', copies);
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
    /* The ayah's length differs by language. The ayah box keeps the tallest height seen so far
       (starting from the built-in samples), so the page below doesn't jump. */
    var ayahBox = demo.querySelector('.demo__ayah'), tr0 = demo.querySelector('.demo__translation');
    var keepAyah = function () { ayahBox.style.minHeight = Math.max(parseFloat(ayahBox.style.minHeight) || 0, ayahBox.offsetHeight) + 'px'; };
    var measureAyah = function () {
      var was = tr0.textContent; ayahBox.style.minHeight = '';
      Object.keys(data).concat(Object.keys(live)).forEach(function (k) { tr0.textContent = (live[k] || data[k]).ayah; keepAyah(); });
      tr0.textContent = was; keepAyah();
    };
    var ayahWidth = innerWidth;
    window.addEventListener('resize', function () { if (innerWidth !== ayahWidth) { ayahWidth = innerWidth; measureAyah(); } });
    /* Each language shows "Translating" (2.4 s), then "Draft ready" fades in (0.7 s) and
       stays half a second before the next language. */
    var demoLoop = loop(demo, DEMO_STEP_MS, function () {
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
      keepAyah();
      if (!live[code] && window.TT && TT.api) {
        TT.api.get('/content/chapters/1/verses', { language: code, from_ayah: 2, to_ayah: 2 }).then(function (c) {
          var v = c.verses[0]; if (!v || !v.translation) return;
          live[code] = { name: L.name, ayah: v.translation, credit: c.translation ? c.translation.name : '' };
          var sel = tablist.querySelector('[aria-selected=true]');
          if (sel && sel.dataset.lang === code) { tr.textContent = live[code].ayah; keepAyah(); demo.querySelector('.demo__credit').textContent = live[code].credit ? 'Ayah translation: ' + live[code].credit + ' · Quran Foundation' : ''; }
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
      measureAyah();
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(measureAyah);
      if (tabs.length) show(tabs[0].dataset.lang);
      demoLoop.start();
    };
    if (window.TT && TT.api) {
      TT.api.readableLanguages().then(function (ls) {
        /* the demo and the strip show translations, so not the Arabic original */
        ls = ls.filter(function (l) { return !l.original; });
        if (!ls.length) throw new Error('no languages');
        ls.forEach(function (l) { langs[l.code] = l; });
        tablist.innerHTML = ls.map(function (l) {
          return '<button class="tab" role="tab" type="button" data-lang="' + TT.esc(l.code) + '" lang="' + TT.esc(l.code) + '" aria-selected="false" tabindex="-1">' + TT.esc(l.native_name) + '</button>';
        }).join('');
        strip(ls);
      }).catch(function () {}).then(wire);
    } else wire();
  }
  /* The checking steps: a vertical tab list that moves 1 to 4 and back to 1. Each panel plays
     its animation (data-anim, in ms) and the loop moves on half a second after it ends. */
  var steps = document.querySelectorAll('.step');
  var visuals = document.querySelectorAll('.visual');
  var current = 0, timers = [];
  var later = function (f, ms) { timers.push(setTimeout(f, ms)); };
  var stopFix = function () { timers.forEach(clearTimeout); timers = []; };
  /* Step 3: strike the removed words, type the new ones, then mark the changed ones. */
  var playFix = function (v) {
    var rem = v.querySelector('.rem'), add = v.querySelector('.add'), chg = v.querySelector('.chg');
    if (!rem || !add || !chg) return;
    var text = add.dataset.text || (add.dataset.text = add.textContent), n = 0;
    var row = v.querySelector('.diffrow');
    stopFix();
    /* Keep the finished sentence's height while the words are typed in. */
    row.style.minHeight = ''; row.style.minHeight = row.offsetHeight + 'px';
    [rem, add, chg].forEach(function (x) { x.classList.remove('on'); });
    add.textContent = '';
    var type = function () {
      add.textContent = text.slice(0, ++n);
      if (n < text.length) later(type, 28);
      else later(function () { chg.classList.add('on'); }, 250);
    };
    later(function () { rem.classList.add('on'); }, 400);
    later(function () { add.classList.add('on'); type(); }, 800);
  };
  var finishFix = function (v) {
    var add = v.querySelector('.add');
    stopFix();
    if (add && add.dataset.text) add.textContent = add.dataset.text;
    v.querySelectorAll('.diffrow span').forEach(function (x) { x.classList.add('on'); });
  };
  var select = function (i) {
    current = i;
    steps.forEach(function (o, j) { o.setAttribute('aria-selected', String(i === j)); o.tabIndex = i === j ? 0 : -1; });
    visuals.forEach(function (v, j) {
      v.classList.toggle('is-on', i === j);
      v.classList.remove('play');
      if (v.querySelector('.diffrow')) finishFix(v);
      if (i === j && !reduce) {
        void v.offsetWidth; /* restart the CSS animations */
        v.classList.add('play');
        if (v.querySelector('.diffrow')) playFix(v);
      }
    });
  };
  /* The open step shows its text, so the list's height changes with the step. Keep it at the
     tallest so the page below doesn't jump; measured again when the width changes. */
  var list = document.querySelector('.steps');
  var keepHeight = function () {
    if (!list) return;
    list.style.minHeight = '';
    var tallest = 0;
    steps.forEach(function (o, j) {
      steps.forEach(function (x, k) { x.setAttribute('aria-selected', String(j === k)); });
      tallest = Math.max(tallest, list.offsetHeight);
    });
    steps.forEach(function (x, k) { x.setAttribute('aria-selected', String(current === k)); });
    list.style.minHeight = tallest + 'px';
  };
  var lastWidth = 0;
  window.addEventListener('resize', function () { if (innerWidth !== lastWidth) { lastWidth = innerWidth; keepHeight(); } });
  /* as long as a language in the demo above, and never before the step's animation has ended */
  var stepGap = function () { return Math.max(DEMO_STEP_MS, (+(visuals[current] && visuals[current].dataset.anim) || 0) + 500); };
  var stepLoop = loop(document.querySelector('.steps-card'), stepGap, function () { select((current + 1) % steps.length); });
  steps.forEach(function (s, i) {
    s.addEventListener('click', function () { select(i); stepLoop.hold(); });
    s.addEventListener('keydown', function (e) {
      var n = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0;
      if (!n) return;
      var j = (i + n + steps.length) % steps.length;
      select(j); steps[j].focus(); stepLoop.hold(); e.preventDefault();
    });
  });
  if (steps.length) {
    lastWidth = innerWidth; keepHeight();
    /* Play the first step when the section first comes into view. */
    var card = document.querySelector('.steps-card');
    if (card && 'IntersectionObserver' in window) {
      var first = new IntersectionObserver(function (es) {
        if (es[es.length - 1].isIntersecting) { first.disconnect(); select(current); stepLoop.start(); }
      }, { threshold: 0.3 });
      first.observe(card);
    } else stepLoop.start();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(keepHeight);
  }
})();
