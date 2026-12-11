// Carousels and the back-to-top button. No jQuery, no tracking.
document.addEventListener('DOMContentLoaded', function () {
  if (window.bulmaCarousel) {
    window.bulmaCarousel.attach('.results-carousel', {
      slidesToScroll: 1,
      slidesToShow: 1,
      loop: true,
      infinite: false,
      navigation: true,
      pagination: true,
      autoplay: false
    });
  }

  var button = document.querySelector('.scroll-to-top');
  if (!button) return;
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  button.addEventListener('click', function () {
    window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
  });
  window.addEventListener('scroll', function () {
    button.classList.toggle('visible', window.pageYOffset > 300);
  }, { passive: true });
});
