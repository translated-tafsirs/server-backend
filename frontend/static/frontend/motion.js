/* Landing-only scroll reveals, no library. Skipped for reduced motion and when IntersectionObserver is missing. */
(function () {
  if (!document.querySelector('.hero')) return;
  var items = document.querySelectorAll('.hero h1, .hero__arches, .hero__actions, .section__head, .step, .trust-card, .take__copy, .fix');
  if (!items.length || !('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.documentElement.classList.add('motion-on');
  var i = 0;
  items.forEach(function (el) { el.setAttribute('data-reveal', ''); el.style.setProperty('--d', (i++ % 4) * 0.08 + 's'); });
  var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }); }, { threshold: 0.12 });
  items.forEach(function (el) { io.observe(el); });
})();
