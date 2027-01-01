(() => {
  'use strict';
  const root = document.documentElement;
  const lensButtons = document.querySelectorAll('[data-set-lens]');
  const themeButtons = document.querySelectorAll('[data-toggle-blueprint]');
  const storageKey = 'aliproject.view.v1';

  function update(lens, blueprint) {
    root.dataset.lens = lens;
    if (blueprint) root.dataset.theme = 'blueprint';
    else delete root.dataset.theme;
    lensButtons.forEach(button => {
      button.setAttribute('aria-pressed', String(lens === button.dataset.setLens));
    });
    themeButtons.forEach(button => button.setAttribute('aria-pressed', String(blueprint)));
    document.getElementById('lens-status').textContent =
      (lens === 'engineering' ? 'Инженерия' : 'Бизнес') + (blueprint ? ' · Чертёж' : ' · Стандарт');
  }

  function restore(value) {
    let choice;
    try { choice = JSON.parse(value); } catch { /* Invalid preferences use defaults. */ }
    update(choice?.lens === 'engineering' ? 'engineering' : 'business', choice?.blueprint === true);
  }

  function select(lens, blueprint) {
    update(lens, blueprint);
    try { localStorage.setItem(storageKey, JSON.stringify({ lens, blueprint })); }
    catch { /* Private browsing can disable storage. */ }
  }

  try { restore(localStorage.getItem(storageKey)); } catch { restore(null); }
  window.addEventListener('storage', event => {
    if (event.key === storageKey || event.key === null) restore(event.newValue);
  });
  lensButtons.forEach(button => button.addEventListener('click', () => {
    select(button.dataset.setLens, root.dataset.theme === 'blueprint');
  }));
  themeButtons.forEach(button => button.addEventListener('click', () => {
    select(root.dataset.lens, root.dataset.theme !== 'blueprint');
  }));

  // Keep the existing floating tips clear of touch controls on narrow screens.
  if ('IntersectionObserver' in window) {
    const active = new Set();
    const observer = new IntersectionObserver(entries => {
      entries.forEach(({ target, isIntersecting }) => {
        if (isIntersecting) active.add(target);
        else active.delete(target);
      });
      document.body.classList.toggle('ap-reading', active.size > 0);
    });
    document.querySelectorAll('#scope, #projects, .ap-status').forEach(section => observer.observe(section));
  }

  for (const comparison of document.querySelectorAll('[data-comparison]')) {
    const range = comparison.querySelector('input[type="range"]');
    function split() {
      const percent = range.valueAsNumber;
      comparison.style.setProperty('--split', percent + '%');
      range.setAttribute('aria-valuetext', 'Схема ' + percent + ' %, фото ' + (100 - percent) + ' %');
    }
    range.addEventListener('input', split);
    split();
  }
})();
