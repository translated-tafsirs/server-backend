/* Native verse-by-verse Quran recitation player. The Django API provides
   the audio URL for the canonical verse key; no speech synthesis is used. */
(function (T) {
  T.recitation = function (container) {
    function stop(except) {
      container.querySelectorAll('audio[data-ayah-audio]').forEach(function (audio) {
        if (audio !== except) audio.pause();
      });
    }
    // Media events do not bubble, so use capture for dynamically rendered rows.
    container.addEventListener('play', function (event) {
      if (!event.target.matches('audio[data-ayah-audio]')) return;
      stop(event.target);
      event.target.parentElement.querySelector('[data-audio-error]').hidden = true;
    }, true);
    container.addEventListener('error', function (event) {
      if (!event.target.matches('audio[data-ayah-audio]')) return;
      event.target.parentElement.querySelector('[data-audio-error]').hidden = false;
    }, true);
    window.addEventListener('pagehide', function () { stop(); });

    return {
      stop: function () { stop(); },
      markup: function (verse) {
        if (!verse.audio_url) return '';
        return '<div class="ayah-recitation"><audio data-ayah-audio controls preload="none" src="' +
          T.esc(verse.audio_url) + '" aria-label="Recitation of ayah ' + T.esc(verse.verse_key) +
          ' by Mishary Rashid Alafasy"></audio><span class="ayah-recitation__error" data-audio-error role="status" hidden>' +
          'Recitation unavailable. Check your connection or reload the page to try again.</span></div>';
      },
      credit: function (verses) {
        return verses.some(function (v) { return v.audio_url; })
          ? '<p class="ayah-credit">Recitation: Mishary Rashid Alafasy · <a href="https://alquran.cloud/cdn">Al Quran Cloud</a></p>' : '';
      }
    };
  };
})(window.TT);
