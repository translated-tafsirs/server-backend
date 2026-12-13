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
/* One-button Quran recitation, driven by the recording's own QUL word timings. */
(function (T) {
  var PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M8 5v14l11-7z"/></svg>';
  var PAUSE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7 5h4v14H7zm6 0h4v14h-4z"/></svg>';

  // Preserve every code point and whitespace. Standalone Quranic pause marks
  // and verse numbers do not consume a word position. Do not split letters.
  var arabicLetter = /[\u0621-\u063A\u0641-\u064A\u066E-\u066F\u0671-\u06D3\u06FA-\u06FC]/u;
  function wordMarkup(text, segments) {
    var parts = String(text || '').split(/(\s+)/u), count = 0;
    var positions = new Set();
    if (Array.isArray(segments)) segments.forEach(function (s) { positions.add(s[0]); });
    parts.forEach(function (part) { if (arabicLetter.test(part)) count++; });
    if (!count || positions.size !== count || !parts.every(function (part) {
      return !/\p{L}/u.test(part) || arabicLetter.test(part) || /^[\u06E5\u06E6]+$/u.test(part);
    })) return T.esc(text || '');
    for (var i = 1; i <= count; i++) if (!positions.has(i)) return T.esc(text || '');
    var position = 0;
    return parts.map(function (part) {
      return arabicLetter.test(part)
        ? '<span data-recitation-word="' + (++position) + '">' + T.esc(part) + '</span>'
        : T.esc(part);
    }).join('');
  }

  function wordStates(segments, ms, ended) {
    var done = new Set(), current = null;
    segments.forEach(function (s) {
      if (ended || ms >= s[2]) done.add(s[0]);
      else if (ms >= s[1]) current = s[0];
    });
    return {done: done, current: current};
  }

  T.recitation = function (container) {
    var active = null, frame = null, generation = 0;
    function cancelFrame() {
      if (frame !== null) window.cancelAnimationFrame(frame);
      frame = null;
    }
    function button(player, playing) {
      player.button.innerHTML = playing ? PAUSE : PLAY;
      player.button.setAttribute('aria-label', (playing ? 'Pause' : 'Play') + ' recitation of ayah ' + player.key);
    }
    function paint(player, ended, reset) {
      if (!player.words.length) return;
      var states = wordStates(player.segments, reset ? -1 : player.audio.currentTime * 1000, ended);
      player.words.forEach(function (word) {
        var position = Number(word.dataset.recitationWord);
        word.classList.toggle('is-recited', states.done.has(position) && states.current !== position);
        word.classList.toggle('is-reciting', states.current === position);
      });
    }
    function tick() {
      frame = null;
      if (!active || active.audio.paused || active.audio.ended) return;
      paint(active, false, false);
      frame = window.requestAnimationFrame(tick);
    }
    function stop() {
      generation++;
      cancelFrame();
      if (!active) return;
      var player = active;
      active = null; // Ignore delayed media events from the old row.
      player.audio.pause();
      try { player.audio.currentTime = 0; } catch (_) {}
      player.pending = false;
      paint(player, false, true);
      button(player, false);
    }
    function fail(player) {
      if (active !== player) return;
      generation++;
      cancelFrame();
      player.pending = false;
      player.audio.pause();
      button(player, false);
      player.error.hidden = false;
    }
    function toggle(row) {
      var audio = row.querySelector('audio[data-ayah-audio]');
      if (!audio) return;
      if (!active || active.audio !== audio) {
        stop();
        active = {audio: audio, key: audio.dataset.ayahAudio,
          button: row.querySelector('[data-recitation-toggle]'),
          error: row.querySelector('[data-audio-error]'),
          words: Array.from(row.querySelectorAll('[data-recitation-word]')),
          segments: JSON.parse(audio.dataset.segments || '[]'), pending: false};
      }
      var player = active;
      if (player.pending || !audio.paused && !audio.ended) {
        generation++;
        player.pending = false;
        audio.pause();
        cancelFrame();
        paint(player, false, false);
        button(player, false);
        return;
      }
      if (audio.ended) { audio.currentTime = 0; paint(player, false, true); }
      player.error.hidden = true;
      if (audio.error) audio.load();
      var token = ++generation;
      player.pending = true;
      button(player, true); // Pause can also cancel a pending play request.
      try {
        Promise.resolve(audio.play()).then(function () {
          if (active === player && token === generation) player.pending = false;
        }).catch(function () {
          if (active === player && token === generation) fail(player);
        });
      } catch (_) { fail(player); }
    }
    container.addEventListener('click', function (event) {
      var control = event.target.closest('[data-recitation-toggle]');
      if (control && container.contains(control)) toggle(control.closest('.ayah-row'));
    });
    // Media events do not bubble; use capture on the dynamically rendered rows.
    ['playing', 'pause', 'waiting', 'ended', 'timeupdate', 'error'].forEach(function (name) {
      container.addEventListener(name, function (event) {
        var player = active;
        if (!player || event.target !== player.audio) return;
        if (name === 'playing' && !player.audio.paused) {
          player.pending = false;
          button(player, true);
          cancelFrame(); tick();
        } else if (name === 'pause' && player.audio.paused && !player.pending && !player.audio.ended) {
          cancelFrame(); paint(player, false, false); button(player, false);
        } else if (name === 'waiting') {
          cancelFrame(); paint(player, false, false);
        } else if (name === 'ended' && player.audio.ended) {
          player.pending = false;
          cancelFrame(); paint(player, true, false); button(player, false);
        } else if (name === 'timeupdate') {
          paint(player, player.audio.ended, false);
        } else if (name === 'error') fail(player);
      }, true);
    });
    window.addEventListener('pagehide', stop);

    return {
      stop: stop,
      words: function (verse, text) { return wordMarkup(text, verse.audio_segments); },
      markup: function (verse) {
        if (!verse.audio_url) return '';
        return '<div class="ayah-recitation"><button class="listen ayah-recitation__toggle" type="button" data-recitation-toggle aria-label="Play recitation of ayah ' +
          T.esc(verse.verse_key) + '">' + PLAY + '</button><audio hidden preload="none" data-ayah-audio="' + T.esc(verse.verse_key) +
          '" data-segments="' + T.esc(JSON.stringify(verse.audio_segments || [])) + '" src="' + T.esc(verse.audio_url) + '"></audio>' +
          '<span class="ayah-recitation__error" data-audio-error role="status" hidden>Recitation unavailable. Check your connection and try again.</span></div>';
      },
      credit: function (verses) {
        var sources = [];
        if (verses.some(function (v) { return v.audio_url && v.audio_source === 'qul'; }))
          sources.push('<a href="https://qul.tarteel.ai/resources/recitation/mishari-rashid-al-afasy-ayah-by-ayah">QUL</a>');
        if (verses.some(function (v) { return v.audio_url && v.audio_source !== 'qul'; }))
          sources.push('<a href="https://alquran.cloud/cdn">Al Quran Cloud</a>');
        return sources.length ? '<p class="ayah-credit">Recitation: Mishary Rashid Alafasy · ' + sources.join(' / ') + '</p>' : '';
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
