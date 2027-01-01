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
  const answer = async (i, direction) => {
    for (const field of matrix.steps[i].fields) {
      if (!field.options) continue;
      const value = field.id === 'direction' ? direction : Object.keys(field.options)[0];
      await el('#scope-steps input[name="' + field.id + '"][value="' + value + '"]').check();
    }
    await el('#scope-steps [type=submit]').click();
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
  await el('.header .blueprint-toggle').press('Space');
  await reload();
  assert.equal(await el('html').getAttribute('data-theme'), 'blueprint');
  assert.equal(await el('[data-set-lens], [data-layer]').count(), 0);
  await el('#projects .project-card').first().getByText('Открыть портфолио').click();
  const ranges = el('#objects-mkd [data-comparison] input');
  assert.equal(await ranges.count(), 6);
  // A moving range alone does not mean the drawing is visible above the photo.
  assert.ok(await ranges.evaluateAll(inputs => inputs.every(input => {
    const stage = input.parentElement;
    const layer = selector => Number(getComputedStyle(stage.querySelector(selector)).zIndex);
    return layer('.comparison-plan') > layer(':scope > img') &&
      layer('.comparison-tag') > layer('.comparison-plan') &&
      layer('input') > layer('.comparison-handle');
  })));
  const range = ranges.first();
  await range.press('ArrowRight');
  assert.equal(await range.inputValue(), '51');
  await width(360);
  const bar = await range.boundingBox();
  await range.tap({ position: { x: Math.round(bar.width * .75), y: 50 } });
  assert.ok(Number(await range.inputValue()) > 60);
  assert.equal(await el('#case-forum-1-2').isVisible(), false);
  await el('#objects-mkd .object-portfolio-close').click();
  await el('.ap-status .blueprint-toggle').click();
  assert.equal(await el('html').getAttribute('data-theme'), null);

  const directions = matrix.steps[0].fields[0].options;
  const id = 'housing';
  await answer(0, id);
  await answer(1, id);
  await reload();
  await el('#scope-status').getByText(/Шаг 3/).waitFor();
  for (let i = 2; i < matrix.steps.length; i++) await answer(i, id);
  await el('#scope-contact').waitFor();
  assert.equal(await el('#scope-answers dd').first().textContent(), directions[id]);
  assert.equal(await el('#scope-phases li').count(), 2);
  assert.ok(await el('#scope-documents li').count());

  await width(320);
  await el('#scope-finish [data-back]').click();
  assert.ok(await el('#scope-steps input').first().isChecked());
  await answer(matrix.steps.length - 1, id);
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
  assert.equal(submissions[0].answers.direction, id);
  assert.deepEqual(submissions[0].answers.systems, ['hvac']);
  assert.deepEqual(submissions[0].answers.inputs, ['gpzu']);
  assert.deepEqual(submissions[0].answers.roles, ['design']);

  enabled = false;
  await reload();
  for (let i = 0; i < matrix.steps.length; i++) await answer(i, id);
  await el('#scope-delivery').getByText(/недоступна/).waitFor();
  assert.equal(await el('#scope-contact').isVisible(), false);
  assert.ok((await el('#scope-telegram').getAttribute('href')).startsWith('https://t.me/'));
  assert.deepEqual(errors, []);
  console.log('OK: responsive layout, CAD theme, slider, estimates, storage, print, consent, delivery and fallback');
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH });
  try { await test(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
