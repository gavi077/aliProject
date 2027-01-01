(() => {
  'use strict';
  const root = document.getElementById('scope');
  const get = selector => root.querySelector(selector);
  const steps = get('#scope-steps');
  const finish = get('#scope-finish');
  const contact = get('#scope-contact');
  const delivery = get('#scope-delivery');
  const endpoint = new URL('api/scope.php', document.baseURI);
  const staticHost = location.hostname.endsWith('.github.io') || root.dataset.static === 'true';
  const storage = 'aliproject.scope';
  let config, state, ticket, pending, sending = false, delivered = false;

  function element(tag, value) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    return node;
  }

  function question(index) {
    if (index === 0) return {
      ...config.start,
      options: Object.entries(config.directions).map(([id, direction]) => ({
        id, label: direction.label, hint: direction.hint
      }))
    };
    if (index === 1) return { ...config.directions[state.answers[0]], label: config.taskLabel };
    return config.questions[index - 2];
  }

  function save() {
    // Never persist the contact form or its consent checkbox.
    try { sessionStorage.setItem(storage, JSON.stringify(state)); } catch { /* Optional storage. */ }
  }

  function restore() {
    state = { version: config.version, answers: [], step: 0 };
    try {
      const saved = JSON.parse(sessionStorage.getItem(storage));
      if (saved?.version !== config.version || !Array.isArray(saved.answers)) return;
      for (let i = 0; i < 4; i++) {
        const value = saved.answers[i];
        if (!question(i).options.some((o, n) => (o.id ?? n) === value)) break;
        state.answers.push(value);
      }
      if (Number.isInteger(saved.step)) state.step = Math.max(0, Math.min(state.answers.length, saved.step));
    } catch { /* Ignore damaged drafts. */ }
  }

  function range([a, b]) { return (a === b ? a : a + '–' + b) + ' нед.'; }

  function summary() {
    let factor = 1;
    const brief = [];
    const answers = get('#scope-answers');
    answers.replaceChildren();
    state.answers.forEach((value, i) => {
      const q = question(i);
      const option = q.options.find((o, n) => (o.id ?? n) === value);
      factor *= option.factor ?? 1;
      brief.push(q.label + ' — ' + option.label);
      answers.append(element('dt', q.label), element('dd', option.label));
    });
    const phases = get('#scope-phases');
    phases.replaceChildren();
    const total = [0, 0];
    for (const phase of config.directions[state.answers[0]].phases) {
      const weeks = phase.weeks.map((base, i) => {
        const duration = Math.ceil(base * factor);
        total[i] += duration;
        return duration;
      });
      const row = element('li');
      row.append(element('span', phase.label), element('strong', range(weeks)));
      phases.append(row);
    }
    get('#scope-total').textContent = range(total);
    brief.push('Ориентировочный срок — ' + range(total));
    const telegram = new URL('https://t.me/share/url');
    telegram.searchParams.set('url', new URL('./#scope', location.href).href);
    telegram.searchParams.set('text', 'Хочу обсудить пред-ТЗ.\n' + brief.join('\n'));
    get('#scope-telegram').href = telegram.href;
  }

  async function request(options = {}) {
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), 20000);
    try {
      const response = await fetch(endpoint, { ...options, signal: abort.signal,
        mode: 'same-origin', cache: 'no-store', credentials: 'omit', redirect: 'error' });
      if (!response.headers.get('content-type')?.includes('application/json')) throw new Error();
      const body = await response.json();
      return { status: response.status, body };
    } finally { clearTimeout(timer); }
  }

  function showDelivery() {
    contact.hidden = !ticket || delivered;
    if (delivered) return;
    if (ticket) {
      get('#scope-policy').href = ticket.policy;
      delivery.textContent = '';
    } else {
      delivery.textContent = pending ? 'Проверяем доступность отправки…' :
        'Отправка через сайт недоступна. Сохраните PDF или поделитесь расчётом через Telegram.';
    }
  }

  async function prepareContact() {
    if (ticket && Date.now() >= ticket.expires) ticket = null;
    if (!staticHost && !ticket && !pending) {
      pending = request().then(({ status, body }) => {
        if (status !== 200 || !body.token || body.version !== config.version) return;
        const policy = new URL(body.policy, location.origin);
        if (policy.origin !== location.origin) return;
        ticket = { token: body.token, policy: policy.href, expires: Date.now() + 3500000 };
      }).catch(() => { ticket = null; }).finally(() => {
        pending = null;
        if (state.step === 4) showDelivery();
      });
    }
    if (state.step === 4) showDelivery();
  }

  function render(focus = true) {
    const i = state.step;
    steps.hidden = i === 4;
    finish.hidden = !steps.hidden;
    get('.scope-progress span').style.width = Math.min(100, (i + 1) * 25) + '%';
    get('#scope-status').textContent = i === 4 ? 'Расчёт готов' : 'Шаг ' + (i + 1) + ' из 4 · ' + question(i).label;
    if (i === 4) {
      summary();
      prepareContact();
    } else {
      const q = question(i);
      get('#scope-question').textContent = q.question;
      const options = get('.scope-options');
      options.replaceChildren();
      q.options.forEach((option, n) => {
        const label = element('label');
        const input = element('input');
        input.type = 'radio';
        input.name = 'choice';
        input.value = String(n);
        input.required = true;
        input.checked = (option.id ?? n) === state.answers[i];
        const description = element('span', option.label);
        if (option.hint) description.append(element('small', option.hint));
        label.append(input, description);
        options.append(label);
      });
      steps.querySelector('[data-back]').hidden = i === 0;
      steps.querySelector('[type=submit]').textContent = i === 3 ? 'Собрать пред-ТЗ' : 'Далее →';
    }
    if (focus) {
      get(i === 4 ? '#scope-summary' : '#scope-question').focus({ preventScroll: true });
      get('.scope-panel').scrollIntoView({ block: 'start', behavior: 'instant' });
    }
  }

  steps.addEventListener('change', () => {
    const i = state.step;
    const n = Number(steps.elements.choice.value);
    const value = question(i).options[n].id ?? n;
    if (i === 0 && value !== state.answers[0]) state.answers = [];
    state.answers[i] = value;
    save();
    if (i === 0) prepareContact();
  });
  steps.addEventListener('submit', event => {
    event.preventDefault();
    if (state.answers[state.step] === undefined) return;
    state.step++;
    save();
    render();
  });
  root.querySelectorAll('[data-back]').forEach(button => button.addEventListener('click', () => {
    if (sending) return;
    state.step = Math.max(0, state.step - 1);
    contact.elements.consent.checked = false;
    save();
    render();
  }));
  get('#scope-reset').addEventListener('click', () => {
    if (sending) return;
    contact.reset();
    delivered = false;
    ticket = null;
    state.step = 0;
    state.answers = [];
    finish.querySelector('[data-back]').hidden = false;
    save();
    render();
  });
  get('#scope-print').addEventListener('click', () => {
    document.body.classList.add('scope-printing');
    window.print();
  });
  window.addEventListener('afterprint', () => document.body.classList.remove('scope-printing'));

  contact.addEventListener('submit', async event => {
    event.preventDefault();
    if (!ticket || sending || delivered) return;
    const data = new FormData(contact);
    const address = data.get('contact').trim();
    const validContact = address.startsWith('@')
      ? /^@[a-zA-Z][a-zA-Z0-9_]{4,31}$/.test(address)
      : /^\+?\d{10,15}$/.test(address.replace(/[ ()-]/g, ''));
    if (!validContact) {
      delivery.textContent = 'Проверьте номер телефона или укажите Telegram в формате @username.';
      contact.elements.contact.focus();
      return;
    }
    sending = true;
    const controls = [...contact.elements, get('#scope-reset'), finish.querySelector('[data-back]')];
    controls.forEach(control => { control.disabled = true; });
    delivery.textContent = 'Отправляем заявку…';
    try {
      const { status, body } = await request({
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...Object.fromEntries(data), consent: data.has('consent'),
          token: ticket.token, version: state.version, answers: state.answers })
      });
      if (status === 200 && body.ok === true) {
        delivered = true;
        contact.hidden = true;
        contact.reset();
        finish.querySelector('[data-back]').hidden = true;
        delivery.textContent = 'Заявка отправлена. Спасибо! Карточку можно сохранить в PDF.';
        try { sessionStorage.removeItem(storage); } catch { /* Optional storage. */ }
      } else if (status === 403) {
        ticket = null;
        await prepareContact();
        if (pending) await pending;
        if (ticket) delivery.textContent = 'Срок формы истёк. Через несколько секунд повторите отправку.';
      } else {
        delivery.textContent = ({
          422: 'Проверьте имя и телефон или Telegram. Уберите ссылки и управляющие символы.',
          425: 'Проверьте данные и повторите отправку через несколько секунд.',
          429: 'Достигнут лимит заявок. Попробуйте через 15 минут или воспользуйтесь Telegram.'
        })[status] || 'Заявку не удалось отправить. Сохраните PDF или свяжитесь через Telegram.';
      }
    } catch {
      delivery.textContent = 'Нет подтверждения доставки. Проверьте соединение или свяжитесь через Telegram.';
    } finally {
      sending = false;
      controls.forEach(control => { control.disabled = false; });
    }
  });

  const matrixUrl = new URL('./scope-config.json', document.currentScript.src);
  async function load() {
    try {
      const response = await fetch(matrixUrl, { cache: 'no-cache' });
      if (!response.ok) throw new Error();
      config = await response.json();
      restore();
      render(false);
      get('#scope-fallback').hidden = true;
    } catch {
      steps.hidden = finish.hidden = true;
      get('#scope-status').textContent = 'Не удалось загрузить расчёт. Обновите страницу.';
    }
  }

  if ('IntersectionObserver' in window && location.hash !== '#scope') {
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      observer.disconnect();
      load();
    }, { rootMargin: '1000px 0px' });
    observer.observe(root);
  } else {
    load();
  }
})();
