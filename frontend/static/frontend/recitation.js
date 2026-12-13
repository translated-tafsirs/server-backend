/* Passage recitation: one player for the ayat of a passage.
   GET /api/v1/quran/surahs/<n>/recitation?from_ayah=&to_ayah= gives one recorded file per
   ayah (Mishary Rashid Alafasy, streamed from Al Quran Cloud's CDN; see apps/quran/recitation.py).
   - "Listen" plays the passage's ayat in order; the bar says which one is playing.
   - The ayah being recited is highlighted; each ayah's number starts from that ayah.
   - Nothing downloads until someone presses play (preload "none").
   TT.recitationQueue holds the order logic, without the page, so node can test it
   (frontend/test_recitation.js). */
(function (T) {
  /* Which ayah is current, and what comes next. items: [{verse_key, url}] */
  T.recitationQueue = function (items) {
    var i = -1;
    return {
      items: items,
      get index() { return i; },
      current: function () { return items[i] || null; },
      start: function (at) { i = at >= 0 && at < items.length ? at : 0; return items[i] || null; },
      next: function () { if (i + 1 < items.length) { i += 1; return items[i]; } i = -1; return null; },
      reset: function () { i = -1; },
      status: function () { return i < 0 ? '' : items[i].verse_key + ' · ' + (i + 1) + ' of ' + items.length; }
    };
  };

  var ICON_PLAY = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5v14l12-7z"/></svg>';
  var ICON_PAUSE = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>';

  T.recitation = function (container) {
    var audio = new Audio(), queue = null, token = 0, bar = null;
    audio.preload = 'none';
    var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

    function rows() { return container.querySelectorAll('.ayah-row[data-key]'); }
    function mark() {
      var cur = queue && queue.current();
      rows().forEach(function (r) { r.classList.toggle('is-reciting', !!cur && r.dataset.key === cur.verse_key); });
    }
    function ui(playing, message) {
      if (!bar) return;
      var b = bar.querySelector('[data-recite-toggle]');
      b.innerHTML = (playing ? ICON_PAUSE : ICON_PLAY) + '<span>' + (playing ? 'Pause' : 'Listen') + '</span>';
      b.setAttribute('aria-pressed', String(playing));
      bar.querySelector('[data-recite-status]').textContent = message != null ? message : (queue ? queue.status() : '');
    }
    function playItem(item) {
      if (!item) { stop(); return; }
      if (audio.src !== item.url) audio.src = item.url;
      mark(); ui(true);
      var row = container.querySelector('.ayah-row[data-key="' + item.verse_key + '"]');
      if (row && row.scrollIntoView) {
        var r = row.getBoundingClientRect();
        if (r.top < 0 || r.bottom > innerHeight) row.scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
      }
      var p = audio.play();
      if (p && p.catch) p.catch(function (e) { if (e && e.name !== 'AbortError') failed(); });
    }
    function failed() {
      audio.pause(); if (queue) queue.reset(); mark();
      ui(false, 'Recitation unavailable. Check your connection and try again.');
    }
    function stop() {
      audio.pause(); if (queue) queue.reset(); mark(); ui(false);
    }

    audio.addEventListener('ended', function () { if (queue) playItem(queue.next()); });
    audio.addEventListener('error', function () { if (queue && queue.current()) failed(); });
    window.addEventListener('pagehide', stop);

    /* After the ayat are drawn: fetch the passage's audio, add the bar, and make each ayah's
       number a play button. A newer call (another passage) makes an older one do nothing. */
    function attach(surah, keys) {
      var mine = ++token;
      stop(); queue = null; bar = null;
      var first = Number(keys[0].split(':')[1]), last = Number(keys[keys.length - 1].split(':')[1]);
      return T.api.get('/quran/surahs/' + surah + '/recitation', { from_ayah: first, to_ayah: last }).then(function (r) {
        if (mine !== token || !r.ayahs.length) return;
        queue = T.recitationQueue(r.ayahs);
        bar = document.createElement('div');
        bar.className = 'recite'; bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Recitation');
        bar.innerHTML = '<button class="btn btn--secondary recite__toggle" type="button" data-recite-toggle aria-pressed="false"></button>' +
          '<span class="recite__status" data-recite-status aria-live="polite"></span>';
        container.insertBefore(bar, container.querySelector('.ayah-row'));
        bar.querySelector('[data-recite-toggle]').addEventListener('click', function () {
          if (!audio.paused) { audio.pause(); ui(false, queue.status() ? 'Paused · ' + queue.status() : ''); return; }
          if (queue.current()) { playItem(queue.current()); return; }
          playItem(queue.start(0));
        });
        rows().forEach(function (row) {
          var at = r.ayahs.map(function (a) { return a.verse_key; }).indexOf(row.dataset.key), m = row.querySelector('.medallion');
          if (at < 0 || !m) return;
          var btn = document.createElement('button');
          btn.type = 'button'; btn.className = 'medallion'; btn.textContent = m.textContent;
          btn.setAttribute('aria-label', 'Play ayah ' + row.dataset.key);
          btn.title = 'Play from this ayah';
          btn.addEventListener('click', function () { playItem(queue.start(at)); });
          m.replaceWith(btn);
        });
        var credit = document.createElement('p');
        credit.className = 'ayah-credit';
        credit.append('Recitation: ' + r.reciter + ' · ');
        var a = document.createElement('a'); a.href = r.provider_url; a.textContent = r.provider; a.rel = 'noopener';
        credit.appendChild(a);
        container.appendChild(credit);
        ui(false);
      }).catch(function () { /* no audio for this passage: the ayat still read fine */ });
    }

    return { attach: attach, stop: stop };
  };
})(window.TT);
