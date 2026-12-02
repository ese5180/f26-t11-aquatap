"use strict";
const menuButton = document.querySelector('.menu-toggle');
const navigation = document.querySelector('#navigation');
if (menuButton && navigation) {
  const closeMenu = () => { navigation.classList.remove('open'); menuButton.setAttribute('aria-expanded', 'false'); };
  menuButton.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') !== 'true';
    menuButton.setAttribute('aria-expanded', String(open));
    navigation.classList.toggle('open', open);
  });
  navigation.addEventListener('click', event => { if (event.target.closest('a')) closeMenu(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && menuButton.getAttribute('aria-expanded') === 'true') { closeMenu(); menuButton.focus(); } });
  window.matchMedia('(min-width: 781px)').addEventListener('change', event => { if (event.matches) closeMenu(); });
}
const demo = document.querySelector('[data-cue-demo]');
if (demo) {
  const stages = [
    { title: 'Clear water', left: '10%', text: 'Outside the warning zone, the wearable stays quiet.' },
    { title: 'Wall in range', left: '44%', text: 'Slow pulses signal that the wall has entered the warning zone.' },
    { title: 'Getting close', left: '68%', text: 'Faster pulses communicate a shorter distance to the wall.' },
    { title: 'Time to turn', left: '85%', text: 'A continuous cue marks the closest zone. Actual zone distances and swimmer responses require pool testing.' }
  ];
  demo.dataset.stage = '0';
  demo.querySelectorAll('[data-cue]').forEach(button => button.addEventListener('click', () => {
    const stageIndex = Number(button.dataset.cue);
    const stage = stages[stageIndex];
    demo.dataset.stage = String(stageIndex);
    demo.querySelectorAll('[data-cue]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    demo.querySelector('.pool-marker').style.left = stage.left;
    document.querySelector('#cue-caption').textContent = stage.title;
    document.querySelector('#cue-explanation').textContent = stage.text;
  }));
}
document.querySelectorAll('[data-print]').forEach(button => button.addEventListener('click', () => window.print()));
if ('IntersectionObserver' in window) {
  const sections = document.querySelectorAll('.report-section[id]');
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      document.querySelectorAll('.report-toc a').forEach(link => link.classList.toggle('active', link.getAttribute('href') === '#' + entry.target.id));
    }
  }, { rootMargin: '-15% 0px -70% 0px' });
  sections.forEach(section => observer.observe(section));
}
