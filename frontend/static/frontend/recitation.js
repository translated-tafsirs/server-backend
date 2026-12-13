/* Passage recitation: one player above the ayat of a passage.
   GET /api/v1/quran/surahs/<n>/recitation?from_ayah=&to_ayah=&reciter= gives each ayah's
   recording with its word timings where they exist (apps/quran/recitation.py): a file per
   ayah, or, for surah-file reciters, one file for the surah with each ayah's start_ms and
   end_ms in it. Word timings are always counted from the ayah's start.

   Controls, like a browser's own player: play/pause, stop, previous/next ayah, a seek bar
   across the whole passage (with each ayah's start marked) and the elapsed/total time,
   volume with mute, speed, and the reciter (from GET /api/v1/quran/reciters). Volume, mute,
   speed and reciter are remembered.
   The ayah being recited is highlighted, its words light up as they're recited when timings
   exist, and each ayah's number plays from that ayah.

   The order, timeline and word logic (TT.recitationQueue, .recitationTimeline,
   .recitationWords, .recitationSpan, .recitationWordStates) don't touch the page, so node tests them
   (frontend/test_recitation.js). */
(function (T) {
  /* ---- Logic without the page ---- */

  /* Which ayah is current, and what comes next. items: [{verse_key, url, segments}] */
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

  /* The passage as one timeline. durations: seconds per ayah (NaN while unknown). */
  T.recitationTimeline = function (durations) {
    var offsets = [], total = 0;
    durations.forEach(function (d) { offsets.push(total); total += isFinite(d) && d > 0 ? d : 0; });
    var known = durations.length > 0 && durations.every(function (d) { return isFinite(d) && d > 0; });
    return {
      total: total, offsets: offsets, known: known,
      /* passage time -> {index, time within that ayah} */
      locate: function (t) {
        t = Math.max(0, Math.min(t, total));
        for (var k = durations.length - 1; k >= 0; k--) {
          if (t >= offsets[k]) return { index: k, time: Math.min(t - offsets[k], isFinite(durations[k]) ? durations[k] : 0) };
        }
        return { index: 0, time: 0 };
      },
      at: function (index, time) { return (offsets[index] || 0) + (time || 0); }
    };
  };

  /* QUL word timings belong to words by position. Preserve every code point and space;
     standalone Quranic pause marks and verse numbers don't take a position. If the
     timings don't match the text's words exactly, leave the text as it is. */
  var arabicLetter = /[ء-غف-يٮ-ٯٱ-ۓۺ-ۼ]/u;
  T.recitationWords = function (text, segments) {
    var parts = String(text || '').split(/(\s+)/u), count = 0, positions = new Set();
    if (Array.isArray(segments)) segments.forEach(function (s) { positions.add(s[0]); });
    parts.forEach(function (part) { if (arabicLetter.test(part)) count++; });
    if (!count || positions.size !== count || !parts.every(function (part) {
      return !/\p{L}/u.test(part) || arabicLetter.test(part) || /^[ۥۦ]+$/u.test(part);
    })) return T.esc(text || '');
    for (var k = 1; k <= count; k++) if (!positions.has(k)) return T.esc(text || '');
    var position = 0;
    return parts.map(function (part) {
      return arabicLetter.test(part) ? '<span data-recitation-word="' + (++position) + '">' + T.esc(part) + '</span>' : T.esc(part);
    }).join('');
  };

  /* Which words are done and which is being recited, at ms into the ayah. */
  T.recitationWordStates = function (segments, ms, ended) {
    var done = new Set(), current = null;
    (segments || []).forEach(function (s) {
      if (ended || ms >= s[2]) done.add(s[0]);
      else if (ms >= s[1]) current = s[0];
    });
    return { done: done, current: current };
  };

  /* Where an ayah is in its file, in seconds: from 0 to the end for a file of its own,
     from start_ms to end_ms in a surah file. length is NaN when only the file can tell. */
  T.recitationSpan = function (item) {
    var ranged = !!item && isFinite(item.start_ms) && isFinite(item.end_ms) && item.end_ms > item.start_ms;
    return ranged
      ? { ranged: true, from: item.start_ms / 1000, to: item.end_ms / 1000, length: (item.end_ms - item.start_ms) / 1000 }
      : { ranged: false, from: 0, to: Infinity, length: NaN };
  };

  /* ---- The player ---- */

  var ICONS = {
    play: '<path d="M8 5v14l11-7z"/>',
    pause: '<path d="M7 5h4v14H7zM13 5h4v14h-4z"/>',
    stop: '<path d="M6 6h12v12H6z"/>',
    prev: '<path d="M6 5h2v14H6zM20 5v14L9 12z"/>',
    next: '<path d="M16 5h2v14h-2zM4 5v14l11-7z"/>',
    volume: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>',
    muted: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9l5 6M21 9l-5 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>'
  };
  function icon(name) { return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + ICONS[name] + '</svg>'; }
  function clock(s) {
    if (!isFinite(s) || s < 0) s = 0;
    s = Math.floor(s); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
  }
  var SPEEDS = [0.75, 1, 1.25, 1.5];
  var reciterList = null;
  function reciters() { return reciterList || (reciterList = T.api.get('/quran/reciters').catch(function () { return []; })); }

  T.recitation = function (container) {
    var audio = new Audio(), queue = null, line = null, durations = [], token = 0, bar = null, dragging = false, frame = null, here = null;
    audio.preload = 'none';
    var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var pref = function (k, d) { try { return T.pref.get(k, d); } catch (e) { return d; } };
    audio.volume = Math.min(1, Math.max(0, Number(pref('recite-volume', '1')) || 0));
    audio.muted = pref('recite-muted', '0') === '1';
    audio.playbackRate = SPEEDS.indexOf(Number(pref('recite-speed', '1'))) > -1 ? Number(pref('recite-speed', '1')) : 1;

    function $(sel) { return bar && bar.querySelector(sel); }
    function span() { return T.recitationSpan(queue && queue.current()); }
    /* seconds into the current ayah (a surah file holds the ayah from span.from) */
    function within() { return Math.max(0, audio.currentTime - span().from); }
    function rows() { return container.querySelectorAll('.ayah-row[data-key]'); }
    function rowFor(item) { return item ? container.querySelector('.ayah-row[data-key="' + item.verse_key + '"]') : null; }

    /* highlight the ayah and, with timings, its words */
    function paint(ended) {
      var cur = queue && queue.current();
      rows().forEach(function (r) { r.classList.toggle('is-reciting', !!cur && r.dataset.key === cur.verse_key); });
      container.querySelectorAll('[data-recitation-word]').forEach(function (w) {
        var row = w.closest('.ayah-row'), mine = cur && row && row.dataset.key === cur.verse_key;
        if (!mine) { w.classList.remove('is-reciting', 'is-recited'); return; }
        var st = T.recitationWordStates(cur.segments, within() * 1000, ended);
        var p = Number(w.dataset.recitationWord);
        w.classList.toggle('is-recited', st.done.has(p) && st.current !== p);
        w.classList.toggle('is-reciting', st.current === p);
      });
    }
    function tick() {
      frame = null;
      if (audio.paused) return;
      if (boundary()) return;
      paint(false); progress();
      frame = requestAnimationFrame(tick);
    }
    /* In a surah file the ayah ends before the file does: at its end, go on to the next ayah.
       When the next ayah follows on in the same file, keep playing without a seek. */
    function boundary() {
      var sp = span();
      if (!sp.ranged || audio.paused || audio.currentTime < sp.to) return false;
      paint(true);
      var n = queue.index + 1, next = queue.items[n];
      if (!next) { stop(); return true; }
      var ns = T.recitationSpan(next);
      if (next.url === audio.src && ns.ranged && Math.abs(ns.from - sp.to) < 0.25) {
        queue.start(n); paint(false); ui(); follow(next);
        return false;
      }
      play(n, 0);
      return true;
    }
    function follow(item) {
      var row = rowFor(item);
      if (row && row.scrollIntoView) {
        var r = row.getBoundingClientRect();
        if (r.top < 0 || r.bottom > innerHeight) row.scrollIntoView({ block: 'nearest', behavior: reduce ? 'auto' : 'smooth' });
      }
    }
    function progress() {
      if (!bar) return;
      var i = queue ? queue.index : -1, t = i < 0 ? 0 : line.at(i, within());
      if (!dragging) $('[data-seek]').value = String(t);
      $('[data-time]').textContent = clock(dragging ? Number($('[data-seek]').value) : t) + ' / ' + (line.known ? clock(line.total) : '–:––');
      $('[data-seek]').style.setProperty('--done', (line.total ? Math.min(100, t / line.total * 100) : 0) + '%');
    }
    function ui(message) {
      if (!bar) return;
      var playing = !audio.paused;
      var b = $('[data-recite-toggle]');
      b.innerHTML = icon(playing ? 'pause' : 'play') + '<span>' + (playing ? 'Pause' : 'Listen') + '</span>';
      b.setAttribute('aria-pressed', String(playing));
      $('[data-recite-status]').textContent = message != null ? message : (queue ? (queue.status() ? (playing ? '' : 'Paused · ') + queue.status() : '') : '');
      $('[data-mute]').innerHTML = icon(audio.muted || audio.volume === 0 ? 'muted' : 'volume');
      $('[data-mute]').setAttribute('aria-pressed', String(audio.muted));
      $('[data-mute]').setAttribute('aria-label', audio.muted ? 'Unmute' : 'Mute');
      progress();
    }

    /* start ayah `index` at `time` seconds into it */
    function play(index, time) {
      var item = queue.start(index);
      if (!item) return;
      var target = T.recitationSpan(item).from + (time || 0);
      var seekTo = function () { try { audio.currentTime = target; } catch (e) {} };
      if (audio.src !== item.url) {
        /* a new file: its position can only be set once its details have loaded (the old
           file's readyState still shows until then) */
        audio.src = item.url; audio.playbackRate = Number(pref('recite-speed', '1')) || 1;
        if (target) audio.addEventListener('loadedmetadata', seekTo, { once: true });
      } else seekTo();
      paint(false); ui(); follow(item);
      var p = audio.play();
      if (p && p.catch) p.catch(function (e) { if (e && e.name !== 'AbortError') failed(); });
    }
    function failed() {
      audio.pause(); if (queue) queue.reset(); paint(false);
      ui('Recitation unavailable. Check your connection and try again.');
    }
    function stop() {
      audio.pause(); if (queue) queue.reset();
      try { audio.currentTime = 0; } catch (e) {}
      paint(false); ui();
    }

    audio.addEventListener('ended', function () {
      paint(true);
      var n = queue && queue.index + 1;
      if (queue && n < queue.items.length) play(n, 0); else stop();
    });
    audio.addEventListener('playing', function () { ui(); if (frame === null) frame = requestAnimationFrame(tick); });
    audio.addEventListener('pause', function () { ui(); });
    /* timeupdate also runs in a background tab, where animation frames stop */
    audio.addEventListener('timeupdate', function () { if (!boundary() && audio.paused) { paint(false); progress(); } });
    audio.addEventListener('error', function () { if (queue && queue.current()) failed(); });
    audio.addEventListener('volumechange', function () {
      try { T.pref.set('recite-volume', String(audio.volume)); T.pref.set('recite-muted', audio.muted ? '1' : '0'); } catch (e) {}
      if ($('[data-volume]')) $('[data-volume]').value = String(audio.muted ? 0 : audio.volume);
      ui();
    });
    window.addEventListener('pagehide', stop);

    /* each file's length, for the passage-long seek bar (metadata only) */
    function measure(items, mine) {
      durations = items.map(function (a) {
        var sp = T.recitationSpan(a);
        if (sp.ranged) return sp.length;
        return a.segments && a.segments.length ? a.segments[a.segments.length - 1][2] / 1000 : NaN;
      });
      line = T.recitationTimeline(durations);
      items.forEach(function (a, k) {
        if (T.recitationSpan(a).ranged) return;   /* known already; the file is the whole surah */
        var probe = new Audio(); probe.preload = 'metadata';
        probe.addEventListener('loadedmetadata', function () {
          if (mine !== token || !isFinite(probe.duration)) return;
          durations[k] = probe.duration; line = T.recitationTimeline(durations); marks(); progress();
          probe.removeAttribute('src'); probe.load();
        }, { once: true });
        probe.src = a.url;
      });
    }
    function marks() {
      var m = $('[data-marks]'); if (!m || !line.total) return;
      m.innerHTML = line.offsets.slice(1).map(function (o) { return '<i style="left:' + (o / line.total * 100) + '%"></i>'; }).join('');
      var seek = $('[data-seek]'); seek.max = String(line.total); seek.disabled = !line.total;
    }

    function build(r, list) {
      bar = document.createElement('div');
      bar.className = 'recite'; bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Recitation');
      bar.innerHTML =
        '<div class="recite__row">' +
          '<button class="recite__btn" type="button" data-prev aria-label="Previous ayah">' + icon('prev') + '</button>' +
          '<button class="btn btn--primary recite__toggle" type="button" data-recite-toggle aria-pressed="false"></button>' +
          '<button class="recite__btn" type="button" data-next aria-label="Next ayah">' + icon('next') + '</button>' +
          '<button class="recite__btn" type="button" data-stop aria-label="Stop">' + icon('stop') + '</button>' +
          '<span class="recite__status" data-recite-status aria-live="polite"></span>' +
        '</div>' +
        '<div class="recite__seek"><span class="recite__marks" data-marks aria-hidden="true"></span>' +
          '<input type="range" min="0" max="1" step="0.1" value="0" data-seek disabled aria-label="Position in the passage"></div>' +
        '<div class="recite__row recite__row--end">' +
          '<span class="recite__time" data-time>0:00 / –:––</span>' +
          '<span class="recite__vol"><button class="recite__btn" type="button" data-mute aria-label="Mute"></button>' +
          '<input type="range" min="0" max="1" step="0.05" data-volume aria-label="Volume"></span>' +
          '<label class="recite__speed"><span class="sr-only">Speed</span><select data-speed>' +
            SPEEDS.map(function (s) { return '<option value="' + s + '">' + s + '×</option>'; }).join('') + '</select></label>' +
          (list.length > 1 ? '<label class="recite__reciter"><span class="sr-only">Reciter</span><select data-reciter>' +
            list.map(function (x) { return '<option value="' + x.id + '">' + T.esc(x.name + (x.style ? ' · ' + x.style : '')) + '</option>'; }).join('') +
            '</select></label>' : '') +
        '</div>' +
        '<p class="recite__credit"></p>';
      var credit = bar.querySelector('.recite__credit');
      credit.append('Recitation: ' + r.reciter);
      r.credits.forEach(function (c, k) {
        credit.append(k ? ' / ' : ' · ');
        var a = document.createElement('a'); a.href = c.url; a.textContent = c.name; a.rel = 'noopener';
        credit.appendChild(a);
      });
      container.insertBefore(bar, container.firstChild);

      $('[data-recite-toggle]').addEventListener('click', function () {
        if (!audio.paused) { audio.pause(); return; }
        if (queue.current()) { var p = audio.play(); if (p && p.catch) p.catch(function () { failed(); }); return; }
        play(0, 0);
      });
      $('[data-stop]').addEventListener('click', stop);
      $('[data-prev]').addEventListener('click', function () {
        var i = queue.index;
        if (i < 0) return play(0, 0);
        play(within() > 2 || i === 0 ? i : i - 1, 0); /* like a music player: restart, then go back */
      });
      $('[data-next]').addEventListener('click', function () {
        var i = queue.index + 1;
        if (i < queue.items.length) play(i, 0); else stop();
      });
      var seek = $('[data-seek]');
      seek.addEventListener('input', function () { dragging = true; progress(); });
      seek.addEventListener('change', function () {
        dragging = false;
        /* the same ayah: move within it; another ayah: go there and play */
        var at = line.locate(Number(seek.value));
        if (at.index === queue.index) { try { audio.currentTime = span().from + at.time; } catch (e) {} paint(false); progress(); }
        else play(at.index, at.time);
      });
      var vol = $('[data-volume]');
      vol.value = String(audio.muted ? 0 : audio.volume);
      vol.addEventListener('input', function () { audio.volume = Number(vol.value); audio.muted = audio.volume === 0; });
      $('[data-mute]').addEventListener('click', function () {
        if (audio.muted || audio.volume === 0) { audio.muted = false; if (audio.volume === 0) audio.volume = 1; } else audio.muted = true;
      });
      var who = $('[data-reciter]');
      if (who) {
        who.value = String(r.reciter_id);
        who.addEventListener('change', function () {
          try { T.pref.set('recite-reciter', who.value); } catch (e) {}
          if (here) attach(here[0], here[1]);
        });
      }
      var speed = $('[data-speed]');
      speed.value = String(audio.playbackRate);
      speed.addEventListener('change', function () {
        audio.playbackRate = Number(speed.value);
        try { T.pref.set('recite-speed', speed.value); } catch (e) {}
      });
    }

    /* After the ayat are drawn: fetch the passage's audio, put the player above them, mark
       words when timings exist, and make each ayah's number a play button. A newer call
       (another passage) makes an older one do nothing. */
    function attach(surah, keys) {
      var mine = ++token;
      stop(); queue = null; here = [surah, keys];
      var old = container.querySelector('.recite'); if (old) old.remove();
      bar = null;
      /* the ayat may carry word marks from another reciter: back to plain text */
      container.querySelectorAll('.ayah-row__arabic').forEach(function (ar) { if (ar.querySelector('[data-recitation-word]')) ar.textContent = ar.textContent; });
      var first = Number(keys[0].split(':')[1]), last = Number(keys[keys.length - 1].split(':')[1]);
      var params = { from_ayah: first, to_ayah: last }, chosen = pref('recite-reciter', '');
      return reciters().then(function (list) {
        if (chosen && list.some(function (x) { return String(x.id) === chosen; })) params.reciter = chosen;
        return T.api.get('/quran/surahs/' + surah + '/recitation', params).then(function (r) { return [r, list]; });
      }).then(function (both) {
        var r = both[0], list = both[1];
        if (mine !== token || !r.ayahs.length) return;
        queue = T.recitationQueue(r.ayahs);
        build(r, list);
        measure(r.ayahs, mine); marks();
        var order = r.ayahs.map(function (a) { return a.verse_key; });
        rows().forEach(function (row) {
          var at = order.indexOf(row.dataset.key), m = row.querySelector('.medallion');
          if (at < 0) return;
          var ar = row.querySelector('.ayah-row__arabic'), segs = r.ayahs[at].segments;
          if (ar && segs && segs.length) ar.innerHTML = T.recitationWords(ar.textContent, segs);
          if (!m) return;
          var btn = document.createElement('button');
          btn.type = 'button'; btn.className = 'medallion'; btn.textContent = m.textContent;
          btn.setAttribute('aria-label', 'Play from ayah ' + row.dataset.key); btn.title = 'Play from this ayah';
          btn.addEventListener('click', function () { play(at, 0); });
          m.replaceWith(btn);
        });
        var timed = r.ayahs.some(function (x) { return x.segments && x.segments.length; });
        ui(r.fallback ? 'That reciter isn’t available right now, so ' + r.reciter + ' is playing.'
          : timed ? null : 'This recitation has no word timings, so the words won’t light up.');
      }).catch(function () { /* no audio for this passage: the ayat still read fine */ });
    }

    return { attach: attach, stop: stop };
  };
})(window.TT);
