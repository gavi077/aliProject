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
  let config, state, ticket, pending, shareText = '', sending = false, delivered = false;

  function element(tag, value) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    return node;
  }

  function restore() {
    state = { version: config.version, answers: {}, step: 0 };
    try {
      const saved = JSON.parse(sessionStorage.getItem(storage));
      if (saved?.version === config.version && Number.isInteger(saved.step)) {
        for (const step of config.steps) {
          const valid = step.fields.every(field => validAnswer(field, saved.answers?.[field.id]));
          if (!valid) break;
          for (const field of step.fields) state.answers[field.id] = saved.answers[field.id];
          state.step++;
        }
        state.step = Math.max(0, Math.min(state.step, saved.step));
      }
    } catch { /* Optional storage. */ }
  }

  function validAnswer(field, value) {
    if (!field.options) {
      return value === null || (Number.isInteger(value) && value >= field.min && value <= field.max);
    }
    const known = id => typeof id === 'string' && Object.hasOwn(field.options, id);
    return field.multiple
      ? Array.isArray(value) && (!field.required || value.length > 0) && new Set(value).size === value.length && value.every(known)
      : known(value);
  }

  function save() {
    try { sessionStorage.setItem(storage, JSON.stringify(state)); } catch { /* Optional storage. */ }
  }

  function documentsFor(a) {
    return config.documents.filter(doc =>
      (!doc.without || !a.inputs.includes(doc.without)) &&
      (!doc.directions || doc.directions.includes(a.direction)) &&
      (!doc.stages || doc.stages.includes(a.stage)) &&
      (!doc.risk || a.risks.includes(doc.risk)) &&
      (!doc.anyRisk || doc.anyRisk.some(risk => a.risks.includes(risk))) &&
      (!doc.withSystems || a.systems.length));
  }

  function phaseRange(phase, a) {
    const allowance = a.risks.filter(r => r !== 'schedule').length +
      Number((a.area ?? 0) > 10000 || (a.storeys ?? 0) > 12) + Number(a.systems.length >= 4);
    return phase.weeks.map((weeks, i) => Math.ceil(weeks * (10 + allowance * (i + 1)) / 10));
  }

  function describe(field, value) {
    if (!field.options) return value === null ? 'Уточняется' : String(value);
    if (!field.multiple) return field.options[value];
    return Object.keys(field.options).filter(id => value.includes(id)).map(id => field.options[id]).join(', ')
      || (field.id === 'inputs' ? 'Не предоставлены' : 'Уточняются');
  }

  function summary() {
    const answers = get('#scope-answers');
    const documents = get('#scope-documents');
    const phases = get('#scope-phases');
    const brief = ['Пред-ТЗ · ALI PROJECT'];
    const a = state.answers;
    answers.replaceChildren();
    for (const { fields } of config.steps) {
      for (const field of fields) {
        const text = describe(field, a[field.id]);
        answers.append(element('dt', field.label), element('dd', text));
        brief.push(field.label + ' — ' + text);
      }
    }
    const parameters = brief.slice();
    documents.replaceChildren();
    brief.push('', 'Документы для старта');
    for (const { label } of documentsFor(a)) {
      documents.append(element('li', label));
      brief.push('• ' + label);
    }
    phases.replaceChildren();
    const schedule = ['','Ориентировочный план работ'];
    for (const phase of config.phases.filter(p => !p.role || a.roles.includes(p.role))) {
      const [min, max] = phaseRange(phase, a);
      const duration = min + '–' + max + ' нед.';
      const row = element('li');
      row.append(element('span', phase.label), element('strong', duration));
      phases.append(row);
      schedule.push(phase.label + ' — ' + duration);
    }
    shareText = [...brief, ...schedule, config.estimateNote].join('\n');
    const telegram = new URL('https://t.me/share/url');
    telegram.searchParams.set('url', new URL('./#scope', location.href).href);
    telegram.searchParams.set('text', shareText);
    const compact = telegram.href.length > 7300;
    if (compact) {
      telegram.searchParams.set('text', [...parameters, ...schedule,
        'Полный перечень документов можно отдельно скопировать из карточки.'].join('\n'));
    }
    get('#scope-copy').hidden = !compact;
    get('#scope-share-status').textContent = '';
    get('#scope-telegram').href = telegram.href;
    get('#scope-estimate-note').textContent = config.estimateNote;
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
        if (state.step === config.steps.length) showDelivery();
      });
    }
    if (state.step === config.steps.length) showDelivery();
  }

  function renderField(field) {
    const saved = state.answers[field.id];
    if (!field.options) {
      const label = element('label', field.label + ' (если известно)');
      const input = element('input');
      input.type = 'number';
      input.name = field.id;
      input.min = field.min;
      input.max = field.max;
      input.step = 1;
      input.inputMode = 'numeric';
      input.value = saved ?? '';
      label.className = 'scope-number';
      label.append(input);
      return label;
    }

    const group = element('fieldset');
    group.append(element('legend', field.label));
    if (field.hint) {
      const hint = element('p', field.hint);
      hint.className = 'scope-note';
      group.append(hint);
    }
    const options = element('div');
    options.className = 'scope-options';
    for (const [id, text] of Object.entries(field.options)) {
      const label = element('label');
      const input = element('input');
      input.type = field.multiple ? 'checkbox' : 'radio';
      input.name = field.id;
      input.value = id;
      input.required = !field.multiple;
      input.checked = field.multiple ? saved?.includes(id) ?? false : saved === id;
      label.append(input, element('span', text));
      options.append(label);
    }
    group.append(options);
    return group;
  }

  function render(focus = true) {
    const i = state.step;
    const count = config.steps.length;
    steps.hidden = i === count;
    finish.hidden = !steps.hidden;
    get('.scope-progress span').style.width = Math.min(100, (i + 1) * 100 / count) + '%';
    get('#scope-status').textContent = i === count ? 'Расчёт готов' : 'Шаг ' + (i + 1) + ' из ' + count;
    if (i === count) {
      summary();
      prepareContact();
    } else {
      const step = config.steps[i];
      get('#scope-question').textContent = step.title;
      get('.scope-fields-stack').replaceChildren(...step.fields.map(renderField));
      get('#scope-step-error').textContent = '';
      steps.querySelector('[data-back]').hidden = i === 0;
      steps.querySelector('[type=submit]').textContent = i === count - 1 ? 'Собрать пред-ТЗ' : 'Далее →';
    }
    if (focus) {
      get(i === count ? '#scope-summary' : '#scope-question').focus({ preventScroll: true });
      get('.scope-panel').scrollIntoView({ block: 'start', behavior: 'instant' });
    }
  }

  function saveStep() {
    const data = new FormData(steps);
    const { fields } = config.steps[state.step];
    const values = {};
    for (const field of fields) {
      const raw = data.get(field.id);
      values[field.id] = field.multiple ? data.getAll(field.id) :
        field.options ? raw : raw === '' ? null : Number(raw);
      if (!validAnswer(field, values[field.id])) return field;
    }
    Object.assign(state.answers, values);
    return null;
  }

  steps.addEventListener('change', () => {
    if (!saveStep()) {
      get('#scope-step-error').textContent = '';
      save();
    }
  });
  steps.addEventListener('submit', event => {
    event.preventDefault();
    const missing = saveStep();
    if (missing) {
      get('#scope-step-error').textContent = 'Проверьте поле «' + missing.label + '».';
      steps.querySelector('[name="' + missing.id + '"]').focus();
      return;
    }
    state.step++;
    save();
    if (state.step === 1) prepareContact();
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
    state.answers = {};
    finish.querySelector('[data-back]').hidden = false;
    save();
    render();
  });
  get('#scope-copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(shareText);
      get('#scope-share-status').textContent = 'Полное пред-ТЗ скопировано.';
    } catch {
      get('#scope-share-status').textContent = 'Копирование недоступно. Сохраните полное пред-ТЗ в PDF.';
    }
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
        // Keep contact details and the specification out of analytics.
        try {
          if (window.ALI_METRIKA_ID) window.ym?.(window.ALI_METRIKA_ID, 'reachGoal', 'scope_request_sent');
        } catch { /* A blocked counter must not interfere with delivery. */ }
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
