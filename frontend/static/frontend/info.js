/* Contact form: no server yet, so nothing is sent. */
(function () {
  var f = document.querySelector('.form'); if (!f) return;
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var m = f.querySelector('textarea'), done = f.querySelector('.form__done');
    if (!m.value.trim()) { m.focus(); return; }
    done.hidden = false; done.textContent = 'Thanks. This preview does not send messages yet, so nothing has left your browser.';
  });
})();
