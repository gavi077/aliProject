// Run against the local site only. No requests reach delivery services or remote analytics.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const matrix = require('../site/js/scope-config.json');

async function test(browser) {
  const base = 'http://127.0.0.1:8766/';
  const context = await browser.newContext({
    hasTouch: true, reducedMotion: 'reduce', viewport: { width: 390, height: 844 },
    serviceWorkers: 'block'
  });
  const errors = [];
  const submissions = [];
  let enabled = true;
  await context.route('**/*', route => {
    const req = route.request();
    if (!req.url().startsWith(base)) return route.fulfill({ contentType: 'text/javascript', body: '' });
    if (req.url() === base + 'api/scope.php') {
      if (req.method() === 'POST') {
        submissions.push(req.postDataJSON());
        return route.fulfill({ json: { ok: true } });
      }
      return route.fulfill({ json: enabled
        ? { enabled, version: matrix.version, policy: '/consent.html', token: 'test' }
        : { enabled } });
    }
    if (!['GET', 'HEAD'].includes(req.method())) {
      errors.push('Unexpected request: ' + req.method());
      return route.abort();
    }
    return route.continue();
  });
  const page = await context.newPage();
  const el = selector => page.locator(selector);
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => {
    if (message.type() === 'error') errors.push(message.text());
  });
  const width = async value => {
    await page.setViewportSize({ width: value, height: 844 });
    const measured = await page.evaluate(() => document.documentElement.scrollWidth);
    assert.equal(measured, value, 'Page width at ' + value);
  };
  const choose = async index => {
    const radio = el('#scope-steps input').nth(index);
    await radio.press('Space');
    await radio.press('Enter');
  };
  const reload = async () => {
    await page.reload();
    await el('#scope').scrollIntoViewIfNeeded();
    await el('#scope-steps').waitFor();
  };

  await page.goto(base);
  await el('[href="#scope"]').click();
  await el('#scope-steps').waitFor();
  for (const w of [320, 360, 375, 390, 414, 768, 980, 981, 1280]) await width(w);
  await el('[data-set-lens=engineering]').click();
  await el('.header .blueprint-toggle').press('Space');
  await reload();
  assert.equal(await el('html').getAttribute('data-lens'), 'engineering');
  assert.equal(await el('html').getAttribute('data-theme'), 'blueprint');
  assert.equal(await el('#projects [data-layer=engineering]:visible').count(), 4);
  assert.equal(await el('#projects [data-layer=business]:visible').count(), 0);
  assert.equal(await el('.portfolio-object-body [data-layer=engineering]').count(), 24);
  const range = el('[data-comparison] input');
  await range.press('ArrowRight');
  assert.equal(await range.inputValue(), '51');
  await range.click({ position: { x: 120, y: 60 } });
  assert.ok(Number(await range.inputValue()) < 30);
  await width(360);
  await range.tap({ position: { x: 240, y: 100 } });
  assert.ok(Number(await range.inputValue()) > 60);
  await el('.ap-status .blueprint-toggle').click();
  assert.equal(await el('html').getAttribute('data-theme'), null);
  await el('[data-set-lens=business]').press('Enter');
  assert.equal(await el('html').getAttribute('data-lens'), 'business');

  const directions = Object.keys(matrix.directions);
  for (const [index, id] of directions.entries()) {
    const w = [360, 375, 390, 414][index % 4];
    await width(w);
    await choose(index);
    await choose(0);
    await reload();
    await el('#scope-status').getByText(/Шаг 3/).waitFor();
    await choose(0);
    await choose(0);
    await el('#scope-contact').waitFor();
    await width(w);
    assert.equal(await el('#scope-answers dd').first().textContent(), matrix.directions[id].label);
    assert.equal(await el('#scope-phases li').count(), matrix.directions[id].phases.length);
    if (index < directions.length - 1) await el('#scope-reset').click();
  }

  await width(320);
  await el('#scope-finish [data-back]').click();
  assert.ok(await el('#scope-steps input').first().isChecked());
  await choose(0);
  await el('#scope-contact [name=name]').fill('Тестовый инженер');
  await el('#scope-contact [name=contact]').fill('@test_user');
  await el('#scope-contact textarea').fill('Локальная проверка');
  assert.ok(!decodeURIComponent(await el('#scope-telegram').getAttribute('href')).includes('test_user'));
  assert.ok(!(await page.evaluate(() => JSON.stringify(sessionStorage))).includes('test_user'));
  await el('#scope-contact [type=submit]').click();
  assert.equal(submissions.length, 0);
  await el('#scope-contact [name=consent]').check();
  await page.evaluate(() => { window.print = () => { window.printCalled = true; }; });
  await el('#scope-print').click();
  assert.equal(await page.evaluate(() => window.printCalled), true);
  await page.emulateMedia({ media: 'print' });
  assert.equal(await el('#scope-sheet').isVisible(), true);
  assert.equal(await el('#scope-contact').isVisible(), false);
  await page.emulateMedia({ media: 'screen' });
  await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
  await el('#scope-contact [type=submit]').click();
  await el('#scope-delivery').getByText(/отправлена/).waitFor();
  assert.equal(submissions.length, 1);
  assert.equal(submissions[0].consent, true);
  assert.deepEqual(submissions[0].answers, [directions.at(-1), 0, 0, 0]);

  enabled = false;
  await reload();
  for (let i = 0; i < 4; i++) await choose(0);
  await el('#scope-delivery').getByText(/недоступна/).waitFor();
  assert.equal(await el('#scope-contact').isVisible(), false);
  assert.ok((await el('#scope-telegram').getAttribute('href')).startsWith('https://t.me/'));
  assert.deepEqual(errors, []);
  console.log('OK: responsive layout, lens, theme, slider, estimates, storage, print, consent, delivery and fallback');
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH });
  try { await test(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
