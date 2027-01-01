(() => {
  'use strict';
  const root = document.documentElement;
  const themeButtons = document.querySelectorAll('[data-toggle-blueprint]');
  const storageKey = 'aliproject.view.v1';

  function update(blueprint) {
    if (blueprint) root.dataset.theme = 'blueprint';
    else delete root.dataset.theme;
    themeButtons.forEach(button => button.setAttribute('aria-pressed', String(blueprint)));
    document.getElementById('cad-status').textContent = blueprint ? 'CAD · Сетка включена' : 'Стандарт';
  }

  function restore(value) {
    try { update(JSON.parse(value)?.blueprint === true); }
    catch { update(false); }
  }

  try { restore(localStorage.getItem(storageKey)); } catch { update(false); }
  window.addEventListener('storage', event => {
    if (event.key === storageKey || event.key === null) restore(event.newValue);
  });
  themeButtons.forEach(button => button.addEventListener('click', () => {
    const blueprint = root.dataset.theme !== 'blueprint';
    update(blueprint);
    try { localStorage.setItem(storageKey, JSON.stringify({ blueprint })); }
    catch { /* Private browsing can disable storage. */ }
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
    range.disabled = false;
    range.addEventListener('input', split);
    split();
  }
})();
