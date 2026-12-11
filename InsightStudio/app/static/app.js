/* Insight Studio frontend: hash-routed single page app, no framework, no external requests. */
(() => {
  const { F, esc } = C;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const safe = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } } };

  const ICON = {
    overview: '<path d="M3 13h8V3H3zM13 21h8V11h-8zM13 3v6h8V3zM3 21h8v-6H3z"/>',
    profit: '<circle cx="12" cy="12" r="9"/><path d="M8 16l8-8"/><circle cx="8.5" cy="8.5" r="1"/><circle cx="15.5" cy="15.5" r="1"/>',
    forecast: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
    segments: '<circle cx="8" cy="9" r="4"/><circle cx="17" cy="15" r="4"/><circle cx="7" cy="19" r="2"/>',
    anomalies: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    actions: '<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/>',
    lab: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
    data: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  };
  Object.assign(ICON, {
    leaders: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/>',
    orders: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    whatif: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
  });
  Object.assign(ICON, {
    customer: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    compare: '<path d="M6 20V10M12 20V4M18 20v-7"/>',
  });
  const COLOURS = [['blue', '#2F5BEA'], ['purple', '#7C3AED'], ['pink', '#DB2777'], ['teal', '#0F766E'], ['orange', '#C2410C']];
  const NAV = [
    { id: 'overview', label: 'Overview', title: 'Overview', sub: 'What is happening, and how much of the growth is real.' },
    { id: 'profit', label: 'Profit & discounts', needs: 'profit', title: 'Profit & discounts', sub: 'Where money is made or lost, and what discounts really do.' },
    { id: 'forecast', label: 'Forecast', title: 'Forecast', sub: 'Baseline vs stronger models on a held-out period, never on shuffled data.' },
    { id: 'segments', label: 'Segments', title: 'Segments', sub: 'K-Means groups fitted on the past and validated on the held-out period.' },
    { id: 'anomalies', label: 'Anomalies', title: 'Anomaly investigation', sub: 'Unusual periods and order lines, each with a suggested cause.' },
    { id: 'actions', label: 'Actions', title: 'Recommendations', sub: 'Every recommendation carries its evidence, confidence and caveat.' },
    { id: 'leaders', label: 'Leaderboard', needs: 'profit', title: 'Leaderboard', sub: 'Best and weakest products, customers, states and cities.' },
    { id: 'orders', label: 'Order explorer', needs: 'profit', title: 'Order explorer', sub: 'Search any order line and download the result.' },
    { id: 'customer', label: 'Customer 360', needs: 'profit', title: 'Customer 360', sub: 'Everything about one customer: spend, products and recent orders.' },
    { id: 'compare', label: 'Year compare', needs: 'profit', title: 'Year compare', sub: 'Put two years side by side.' },
    { id: 'whatif', label: 'What-if', needs: 'profit', title: 'What-if simulator', sub: 'Try a discount cap and see the effect under your own assumption.' },
    { id: 'lab', label: 'Robustness lab', needs: 'lab', title: 'Robustness lab', sub: 'Do the conclusions survive different settings?' },
    { id: 'data', label: 'Data & quality', title: 'Data & quality', sub: 'Import, validation, cleaning log and data dictionary.' },
  ];

  const state = {
    ds: 'superstore', datasets: [], meta: null, route: 'overview', seq: 0, redraws: [], poll: null, retry: null,
    f: { category: 'All', region: 'All', segment: 'All' }, truth: { window: 3, basis: 'prev', end: '' },
    by: 'sub_category', fc: { target: '', models: { snaive: true, ma: false, ets: true, ridge: true } }, segKind: 'customers',
    cap: 0.3, contam: null, actionFilter: 'All',
    lb: { by: 'product', metric: 'sales' }, ord: { q: '', year: '', loss: '' }, wi: { cap: 0.2, retention: 0.7 }, cust: '', cy: { y1: '', y2: '' },
  };

  // ------------------------------------------------------------- helpers
  async function api(path, params = {}, opts = {}) {
    const q = new URLSearchParams();
    const p = Object.assign({ ds: state.ds }, params);
    Object.keys(p).forEach((k) => { if (p[k] !== undefined && p[k] !== null && p[k] !== '' && p[k] !== 'All') q.set(k, p[k]); });
    let r;
    try { r = await fetch('/api' + path + '?' + q.toString(), opts); } catch (e) { const er = new Error('Cannot reach the server. Is it running?'); er.status = 0; throw er; }
    let j = null; try { j = await r.json(); } catch (e) { /* not json */ }
    if (!r.ok) { const er = new Error((j && j.error) || ('Request failed (' + r.status + ')')); er.status = r.status; throw er; }
    return j;
  }
  const card = (title, sub, body, cls = 's12', right = '') =>
    `<section class="card ${cls} fade"><header><div><h2>${title}</h2>${sub ? `<div class="sub">${sub}</div>` : ''}</div>${right}</header>${body}</section>`;
  const chip = (t, kind = '') => `<span class="chip ${kind}">${esc(t)}</span>`;
  const kpi = (label, value, small = '') => `<div class="kpi"><span>${esc(label)}</span><b class="mono">${value}</b>${small ? `<small>${small}</small>` : ''}</div>`;
  const table = (cols, rows, o = {}) => {
    const head = cols.map((c) => `<th${c.left ? ' class="l"' : ''}>${esc(c.h)}</th>`).join('');
    const body = rows.map((r, i) => `<tr${o.bestIdx === i ? ' class="best"' : ''}>${cols.map((c) => `<td${c.left ? ' class="l"' : ''}>${c.f ? c.f(r, i) : esc(r[c.k])}</td>`).join('')}</tr>`).join('');
    return `<div class="tbl-wrap"><table class="tbl"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  };
  const signed = (v, f) => `<span class="${v < 0 ? 'neg' : v > 0 ? 'pos' : ''}">${f(v)}</span>`;
  const sel = (id, opts, val) => `<select class="sel" id="${id}">${opts.map((o) => `<option value="${esc(o.v)}"${String(o.v) === String(val) ? ' selected' : ''}>${esc(o.t)}</option>`).join('')}</select>`;
  const reg = (fn) => { fn(); state.redraws.push(fn); };
  const skeleton = () => '<div class="grid"><div class="s12 skel" style="height:260px"></div><div class="s6 skel"></div><div class="s6 skel"></div></div>';
  const mfmt = (s) => (state.meta && state.meta.months && s && s.length === 7 ? F.mon(s) : F.day(s));
  const countTo = (el, val, fmt) => {
    if (!el) return;
    if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = fmt(val); return; }
    const t0 = performance.now(), D = 800;
    const step = (t) => { const k = Math.min(1, (t - t0) / D), e = 1 - Math.pow(1 - k, 3); el.textContent = fmt(val * e); if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  };
  const isRetail = () => state.meta && state.meta.kind === 'retail';
  const dsName = () => (state.datasets.find((d) => d.id === state.ds) || {}).name || state.ds;

  // ------------------------------------------------------------- shell
  function buildNav() {
    $('#nav').innerHTML = NAV.map((n) => {
      const off = n.needs && state.meta && !state.meta.caps[n.needs];
      return `<a href="#/${n.id}" data-r="${n.id}" class="${state.route === n.id ? 'active' : ''}${off ? ' off' : ''}" ${off ? 'aria-disabled="true" title="Not available for this dataset"' : ''}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICON[n.id]}</svg><span>${n.label}</span></a>`;
    }).join('');
  }
  function buildTop() {
    const n = NAV.find((x) => x.id === state.route);
    const segs = state.datasets.map((d) => `<button data-ds="${d.id}" class="${d.id === state.ds ? 'on' : ''}" ${d.status === 'missing' ? 'disabled title="File not found - add it in Data & quality"' : ''}><i class="dot ${d.status === 'ready' ? 'ready' : d.status}"></i>${esc(d.name)}</button>`).join('');
    const filt = (isRetail() && ['overview', 'profit'].includes(state.route) && state.meta)
      ? ['category', 'region', 'segment'].map((k) => sel('f_' + k, [{ v: 'All', t: 'All ' + (k === 'category' ? 'categories' : k + 's') }].concat(state.meta.options[k].map((o) => ({ v: o, t: o }))), state.f[k])).join('') : '';
    $('#top').innerHTML = `<div><h1>${esc(n.title)}</h1><p>${esc(n.sub)}</p></div>
      <div class="tools">${filt ? `<div class="fl">${filt}</div>` : ''}<div class="seg" role="group" aria-label="Dataset">${segs}</div>
      <div class="swatches" role="group" aria-label="Colour theme">${COLOURS.map(([n, c]) => `<button data-colour="${n}" style="background:${c}" title="${n}" aria-label="${n} theme" class="${(document.documentElement.dataset.colour || 'blue') === n ? 'on' : ''}"></button>`).join('')}</div>
      <button class="icon-btn" id="print" title="Print or save as PDF" aria-label="Print or save as PDF"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7 9V3h10v6M7 18H4v-7h16v7h-3M7 14h10v7H7z"/></svg></button>
      <button class="icon-btn" id="theme" title="Toggle theme" aria-label="Toggle theme"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg></button></div>`;
    $$('#top [data-ds]').forEach((b) => b.addEventListener('click', () => switchDs(b.dataset.ds)));
    $('#theme').addEventListener('click', toggleTheme);
    $('#print').addEventListener('click', () => window.print());
    $$('#top [data-colour]').forEach((b) => b.addEventListener('click', () => {
      document.documentElement.dataset.colour = b.dataset.colour; safe.set('sl-colour', b.dataset.colour);
      buildTop(); state.redraws.forEach((fn) => { try { fn(); } catch (e) { /* ignore */ } });
    }));
    $$('#top [id^=f_]').forEach((s) => s.addEventListener('change', () => { state.f[s.id.slice(2)] = s.value; state.truth.end = ''; render(); }));
  }
  function toggleTheme() {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t; safe.set('sl-theme', t);
    state.redraws.forEach((fn) => { try { fn(); } catch (e) { /* ignore */ } });
  }
  async function switchDs(id) {
    if (id === state.ds) return;
    state.ds = id; safe.set('sl-ds', id); state.meta = null; state.truth.end = ''; state.fc.target = '';
    state.f = { category: 'All', region: 'All', segment: 'All' }; state.contam = null; state.by = 'sub_category';
    await loadMeta(); if (!allowed(state.route)) location.hash = '#/overview'; else render();
  }
  function allowed(r) { const n = NAV.find((x) => x.id === r); return !!n && !(n.needs && state.meta && !state.meta.caps[n.needs]); }
  async function loadDatasets() {
    try { state.datasets = await api('/datasets'); } catch (e) { state.datasets = []; }
    return state.datasets;
  }
  async function loadMeta() {
    try { state.meta = await api('/meta'); C.F.cur = state.meta.currency || '$'; } catch (e) { state.meta = null; state.metaErr = e; }
    buildNav();
  }
  function startPoll() {
    clearInterval(state.poll);
    state.poll = setInterval(async () => {
      const before = JSON.stringify(state.datasets.map((d) => d.status));
      await loadDatasets();
      if (JSON.stringify(state.datasets.map((d) => d.status)) !== before) {
        const cur = state.datasets.find((d) => d.id === state.ds);
        if (cur && cur.status === 'ready' && !state.meta) await loadMeta();
        buildTop(); if (state.route === 'data' || (cur && cur.status === 'ready' && !state.rendered)) render();
      }
      if (!state.datasets.some((d) => d.status === 'loading')) { clearInterval(state.poll); state.poll = null; }
    }, 2000);
  }

  // ------------------------------------------------------------- router
  function route() { const r = (location.hash || '#/overview').replace('#/', ''); return NAV.some((n) => n.id === r) ? r : 'overview'; }
  async function render() {
    const my = ++state.seq; clearTimeout(state.retry); state.redraws = []; state.rendered = false;
    state.route = route();
    if (state.meta && !allowed(state.route)) { location.hash = '#/overview'; return; }
    buildNav(); buildTop();
    const root = $('#page'); root.innerHTML = skeleton();
    const alive = () => my === state.seq;
    try {
      if (!state.meta && state.route !== 'data') { await loadMeta(); if (!state.meta) throw state.metaErr || new Error('Dataset not available'); buildNav(); buildTop(); }
      root.innerHTML = '';
      await PAGES[state.route](root, alive);
      state.rendered = true;
    } catch (e) {
      if (!alive()) return;
      if (e.status === 503) {
        root.innerHTML = `<div class="card loadbox"><div class="spin"></div><b>${esc(dsName())} is loading</b><div class="note">Reading and cleaning the data. This page refreshes by itself.</div></div>`;
        state.retry = setTimeout(async () => { await loadDatasets(); buildTop(); state.meta = null; render(); }, 2500); startPoll();
      } else if (e.status === 404) {
        root.innerHTML = `<div class="card err"><b>${esc(e.message)}</b><p class="note">Add the file to <code>data/raw/</code> or upload it on the Data &amp; quality page.</p><a class="btn primary" href="#/data">Go to Data &amp; quality</a></div>`;
      } else {
        root.innerHTML = `<div class="card err"><b>Something went wrong</b><p>${esc(e.message)}</p><button class="btn" id="retry">Try again</button></div>`;
        const b = $('#retry'); if (b) b.addEventListener('click', render);
      }
    }
  }

  // ------------------------------------------------------------- Overview
  const PAGES = {};
  function renderHero(host, tr, qparams) {
    if (tr.error) {
      host.innerHTML = `<div class="eyebrow">Growth Truth Meter</div><p style="font-size:16px;margin-top:14px">${esc(tr.error)}</p>${heroCtrl(tr, true)}`;
      bindHero(host, qparams); return;
    }
    host.innerHTML = `<div class="eyebrow"><span>◎ Growth Truth Meter</span><span style="color:#7C8DB8">- is the growth real?</span></div>
      <div class="hero-grid"><div>
        <span class="verdict ${tr.tone}"><i></i>${esc(tr.verdict)}</span>
        <div class="big mono"><span id="bignum">0%</span><small>reported</small></div>
        <p>${esc(tr.sentence)}</p>
        <div class="note" style="color:#9DB4FF;margin-top:10px">${esc(tr.current)} <span style="opacity:.7">vs</span> ${esc(tr.compare)}</div>
        ${heroCtrl(tr)}
        ${tr.short_history ? '<div class="note" style="color:#FBBF24;margin-top:8px">Only ' + (tr.months.length) + ' months of history: the seasonal pattern rests on one or two observations per month.</div>' : ''}
      </div><div id="wf" class="chart"></div></div>`;
    countTo($('#bignum', host), tr.reported, (v) => F.spct(v));
    const steps = [{ label: 'Reported change', from: 0, to: tr.reported, kind: 'total' },
      { label: 'Less: one-off bulk orders', from: tr.reported, to: tr.reported - tr.oneoff, kind: 'delta' },
      { label: 'Less: seasonality', from: tr.reported - tr.oneoff, to: tr.genuine, kind: 'delta' },
      { label: 'Genuine change', from: 0, to: tr.genuine, kind: 'final' }];
    reg(() => C.waterfall($('#wf', host), steps));
    bindHero(host, qparams);
  }
  function heroCtrl(tr) {
    const ends = (tr.valid_ends || []).slice().reverse();
    return `<div class="ctrl">${sel('t_window', [1, 3, 6, 12].map((v) => ({ v, t: v + (v === 1 ? ' month' : ' months') })), state.truth.window)}
      ${sel('t_basis', [{ v: 'prev', t: 'vs previous period' }, { v: 'yoy', t: 'vs same months last year' }], state.truth.basis)}
      ${ends.length ? sel('t_end', ends.map((v) => ({ v, t: 'ending ' + F.mon(v) })), tr.end || ends[0]) : ''}</div>`;
  }
  function bindHero(host, qp) {
    ['t_window', 't_basis', 't_end'].forEach((id) => {
      const s = $('#' + id, host); if (!s) return;
      s.addEventListener('change', async () => {
        state.truth.window = +$('#t_window', host).value; state.truth.basis = $('#t_basis', host).value;
        state.truth.end = $('#t_end', host) && id === 't_end' ? $('#t_end', host).value : '';
        const params = Object.assign({}, qp, state.truth);
        try { const tr = await api('/truth', params); if (tr.error && !state.truth.end) { /* keep message */ } renderHero(host, tr, qp); markBands(tr); } catch (e) { host.insertAdjacentHTML('beforeend', `<div class="note" style="color:#FBBF24">${esc(e.message)}</div>`); }
      });
    });
  }
  let monthlyRedraw = null;
  function markBands(tr) { if (monthlyRedraw) monthlyRedraw(tr); }

  PAGES.overview = async (root, alive) => {
    const q = isRetail() ? state.f : {};
    const [ov, tr] = await Promise.all([api('/overview', q), api('/truth', Object.assign({}, q, state.truth))]);
    if (!alive()) return;
    const k = ov.kpis, retail = isRetail();
    const kp = retail ? [kpi('Sales', F.moneyShort(k.sales), F.int(k.orders) + ' orders'), kpi('Profit', `<span class="${k.profit < 0 ? 'neg' : ''}">${F.moneyShort(k.profit)}</span>`, F.pct(k.margin) + ' margin'),
      kpi('Customers', F.int(k.customers)), kpi('Avg order', F.money(k.avg_order)), kpi('Avg discount', F.pct(k.avg_discount), 'per order line'), kpi('Loss-making lines', F.pct(k.loss_share), 'profit below zero')]
      : [kpi('Revenue', F.moneyShort(k.sales), F.int(k.orders) + ' invoices'), kpi('Customers', F.int(k.customers), F.pct(k.guest_share) + ' lines are guest'), kpi('Countries', F.int(k.countries)),
        kpi('Products', F.int(k.products)), kpi('Avg invoice', F.money(k.avg_order)), kpi('Returns', F.moneyShort(k.returns_value), F.pct(k.returns_share) + ' of sales')];
    root.innerHTML = `<section class="hero fade" id="hero"></section><div class="kpis fade">${kp.join('')}</div>
      <div class="grid"><div id="c_month_card" class="s8"></div><div id="c_si_card" class="s4"></div></div><div class="grid" id="row3"></div>`;
    renderHero($('#hero'), tr, q);
    $('#c_month_card').outerHTML = card(retail ? 'Monthly sales' : 'Monthly revenue', 'Actual vs seasonally adjusted. Shaded: the two windows behind the Truth Meter.',
      `<div id="c_month" class="chart"></div><div class="legend"><span><i style="background:var(--c1)"></i>Actual</span><span><i style="background:var(--c2);height:0;border-top:2px dashed var(--c2)"></i>Seasonally adjusted</span><span><i style="background:var(--c1);opacity:.25;height:10px"></i>Current window</span><span><i style="background:var(--c2);opacity:.25;height:10px"></i>Comparison window</span></div>`, 's8');
    $('#c_si_card').outerHTML = card('Seasonal index', 'Typical month vs an average month (1.0).', '<div id="c_si" class="chart"></div>', 's4');
    const months = ov.monthly.map((m) => m.m);
    const drawMonthly = (t) => {
      const bands = [];
      const cur = t.months.map((m, i) => (m.role === 'current' ? i : -1)).filter((i) => i >= 0), cmp = t.months.map((m, i) => (m.role === 'compare' ? i : -1)).filter((i) => i >= 0);
      if (cur.length) bands.push({ from: cur[0], to: cur[cur.length - 1], color: C.css('--c1'), opacity: 0.14 });
      if (cmp.length) bands.push({ from: cmp[0], to: cmp[cmp.length - 1], color: C.css('--c2'), opacity: 0.16 });
      C.line($('#c_month'), { x: months, xFmt: F.mon, yFmt: F.moneyShort, tipFmt: F.money, height: 280, bands,
        series: [{ name: 'Actual', color: C.css('--c1'), values: ov.monthly.map((m) => m.sales), area: true }, { name: 'Seasonally adjusted', color: C.css('--c2'), dash: '5 4', width: 2, values: ov.monthly.map((m) => m.adjusted) }] });
    };
    monthlyRedraw = (t) => { state.lastTruth = t || state.lastTruth; reg(() => drawMonthly(state.lastTruth)); };
    state.lastTruth = tr.error ? { months: [] } : tr; reg(() => drawMonthly(state.lastTruth));
    reg(() => C.columns($('#c_si'), { height: 280, base: 1, yFmt: (v) => v.toFixed(1), data: ov.seasonal_index.map((v, i) => ({ label: MONTHS[i], value: v, color: v >= 1 ? C.css('--c1') : C.css('--faint'), tip: `<b>${MONTHS[i]}</b><div><span>Index</span><span>${v.toFixed(2)}x</span></div>` })) }));
    const row3 = $('#row3');
    if (retail) {
      const cats = [...new Set(ov.heat.map((h) => h.category))], regs = [...new Set(ov.heat.map((h) => h.region))];
      const val = cats.map((c) => regs.map((r) => { const h = ov.heat.find((x) => x.category === c && x.region === r); return h ? h.margin : null; }));
      row3.innerHTML = card('Profit margin: category × region', 'Green earns, red loses. Hover for sales and profit.', '<div id="c_heat" class="chart"></div>', 's5') +
        card('Profit by sub-category', 'Best at the top. Three sub-categories lose money.', '<div id="c_sub" class="chart"></div>', 's7');
      reg(() => C.heat($('#c_heat'), { rows: cats, cols: regs, values: val, fmt: (v) => F.pct(v, 1), tip: (i, j) => { const h = ov.heat.find((x) => x.category === cats[i] && x.region === regs[j]); return `<b>${esc(cats[i])} / ${esc(regs[j])}</b><div><span>Sales</span><span>${F.money(h.sales)}</span></div><div><span>Profit</span><span>${F.money(h.profit)}</span></div>`; } }));
      reg(() => C.bars($('#c_sub'), { data: ov.subcats.slice().reverse().map((s) => ({ label: s.sub_category, value: s.profit, tip: `<b>${esc(s.sub_category)}</b><div><span>Profit</span><span>${F.money(s.profit)}</span></div><div><span>Sales</span><span>${F.money(s.sales)}</span></div><div><span>Margin</span><span>${F.pct(s.margin)}</span></div>` })) }));
    } else {
      row3.innerHTML = card('Returns by month', 'Value of cancellations and returned items.', '<div id="c_ret" class="chart"></div>', 's4') +
        card('Top countries', 'By revenue.', '<div id="c_cty" class="chart"></div>', 's4') + card('Top products', 'By revenue.', '<div id="c_prd" class="chart"></div>', 's4');
      reg(() => C.columns($('#c_ret'), { height: 250, yFmt: F.moneyShort, data: ov.monthly.map((m) => ({ label: F.mon(m.m), value: m.returns, color: C.css('--c4'), tip: `<b>${F.mon(m.m)}</b><div><span>Returns</span><span>${F.money(m.returns)}</span></div>` })) }));
      reg(() => C.bars($('#c_cty'), { color: C.css('--c1'), rowH: 26, data: ov.countries.map((c) => ({ label: c.name, value: c.sales })) }));
      reg(() => C.bars($('#c_prd'), { color: C.css('--c3'), rowH: 26, data: ov.products.map((c) => ({ label: c.name, value: c.sales })) }));
    }
    if (ov.note) root.insertAdjacentHTML('beforeend', `<p class="note">${esc(ov.note)}</p>`);
  };

  // ------------------------------------------------------------- Profit
  PAGES.profit = async (root, alive) => {
    const q = state.f;
    const [p, d] = await Promise.all([api('/profit', Object.assign({ by: state.by }, q)), api('/discount', Object.assign({ cap: state.cap }, q))]);
    if (!alive()) return;
    const dims = [['category', 'Category'], ['sub_category', 'Sub-category'], ['region', 'Region'], ['segment', 'Segment'], ['state', 'State']];
    const rows = p.rows;
    const shown = rows.length > 17 ? rows.slice(0, 8).concat(rows.slice(-8)) : rows;
    const tabs = `<div class="seg" id="dims">${dims.map(([k, t]) => `<button data-k="${k}" class="${k === state.by ? 'on' : ''}">${t}</button>`).join('')}</div>`;
    const w = p.watch;
    root.innerHTML = `<div class="grid">${card('Profit by ' + dims.find((x) => x[0] === state.by)[1].toLowerCase(), rows.length > 17 ? 'Top 8 and bottom 8 of ' + rows.length : 'Sorted from most to least profitable', '<div id="c_p" class="chart"></div>', 's6', tabs)}
      ${card('Detail', 'Sales, margin and how often a line loses money', table([{ h: 'Name', left: 1, f: (r) => esc(r.name) }, { h: 'Sales', f: (r) => F.money(r.sales) }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }, { h: 'Margin', f: (r) => signed(r.margin, (v) => F.pct(v)) }, { h: 'Avg disc.', f: (r) => F.pct(r.avg_discount, 0) }, { h: 'Loss lines', f: (r) => F.pct(r.loss_share, 0) }], rows), 's6')}</div>
      <section class="card fade" style="margin-bottom:16px"><header><div><h2>Discount lab</h2><div class="sub">Do discounts raise revenue? They cost profit. Pick a discount cap to see what sits above it.</div></div>
      <div class="fl"><span>Cap</span><input id="cap" class="range" type="range" min="0" max="0.6" step="0.05" value="${state.cap}" style="width:180px"><b id="capv" class="mono">${F.pct(state.cap, 0)}</b></div></header>
      <div class="kpis" id="capk" style="margin-bottom:14px"></div>
      <div class="grid" style="margin-bottom:0"><div class="s6"><div class="sub" style="margin-bottom:6px">Profit by discount level</div><div id="c_lv" class="chart"></div></div>
      <div class="s6"><div class="sub" style="margin-bottom:6px">Average units per order line by discount level</div><div id="c_q" class="chart"></div></div></div>
      <div id="corr" class="cav" style="margin-top:14px"></div></section>
      <div class="grid">${card('Sub-categories and their discount ceiling', 'Ceiling = highest discount level before the first loss-making level (levels with at least 5 lines).', table([{ h: 'Sub-category', left: 1, f: (r) => esc(r.name) }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }, { h: 'Lines >20% disc.', f: (r) => F.int(r.lines_high) }, { h: 'Profit ≤20%', f: (r) => signed(r.profit_low, F.money) }, { h: 'Profit >20%', f: (r) => signed(r.profit_high, F.money) }, { h: 'Avg disc.', f: (r) => F.pct(r.avg_discount, 0) }, { h: 'Ceiling', f: (r) => F.pct(r.ceiling, 0) }], d.subcategories), 's7')}
      ${card('Product watchlist', 'Sparse and new products are not forecast individually.', `<div class="chips" style="margin-bottom:12px">${chip(F.int(w.n_sparse) + ' products with <3 lines (' + F.pct(w.sparse_share, 0) + ')', 'warn')}${chip(F.int(w.n_new) + ' new in test year (' + F.pct(w.new_sales_share, 1) + ' of sales)', 'accent')}${chip(F.int(w.n_loss_products) + ' loss-making products', 'bad')}</div>` + table([{ h: 'Biggest losers', left: 1, f: (r) => `${esc(r.name)}<div class="note">${esc(r.sub_category)}</div>` }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }, { h: 'Disc.', f: (r) => F.pct(r.avg_discount, 0) }], w.losers.slice(0, 8)), 's5')}</div>`;
    $$('#dims button').forEach((b) => b.addEventListener('click', () => { state.by = b.dataset.k; render(); }));
    reg(() => C.bars($('#c_p'), { data: shown.map((r) => ({ label: r.name, value: r.profit, tip: `<b>${esc(r.name)}</b><div><span>Profit</span><span>${F.money(r.profit)}</span></div><div><span>Margin</span><span>${F.pct(r.margin)}</span></div><div><span>Lines</span><span>${F.int(r.lines)}</span></div>` })) }));
    reg(() => C.columns($('#c_lv'), { height: 230, yFmt: F.moneyShort, data: d.levels.map((l) => ({ label: F.pct(l.discount, 0), value: l.profit, color: l.profit < 0 ? C.css('--bad') : C.css('--good'), tip: `<b>Discount ${F.pct(l.discount, 0)}</b><div><span>Profit</span><span>${F.money(l.profit)}</span></div><div><span>Lines</span><span>${F.int(l.lines)}</span></div><div><span>Loss-making</span><span>${F.pct(l.loss_share, 0)}</span></div>` })) }));
    const avgq = d.levels.reduce((a, l) => a + l.avg_qty * l.lines, 0) / d.levels.reduce((a, l) => a + l.lines, 0);
    reg(() => C.columns($('#c_q'), { height: 230, base: avgq, yFmt: (v) => v.toFixed(1), data: d.levels.map((l) => ({ label: F.pct(l.discount, 0), value: l.avg_qty, color: C.css('--c1'), tip: `<b>Discount ${F.pct(l.discount, 0)}</b><div><span>Avg units / line</span><span>${l.avg_qty.toFixed(2)}</span></div><div><span>Avg sales / line</span><span>${F.money(l.avg_line_sales)}</span></div>` })) }));
    const sp = d.spearman, word = (v) => (Math.abs(v) < 0.1 ? 'almost no' : Math.abs(v) < 0.4 ? 'a weak' : Math.abs(v) < 0.7 ? 'a moderate' : 'a strong');
    $('#corr').innerHTML = `<b>Reading the numbers.</b> Discount vs units per line: Spearman ${sp.disc_qty >= 0 ? '+' : ''}${sp.disc_qty.toFixed(2)} (${word(sp.disc_qty)} link - deeper discounts ${Math.abs(sp.disc_qty) < 0.1 ? 'do not sell more units' : sp.disc_qty > 0 ? 'sell somewhat more units' : 'sell fewer units'}). Discount vs profit margin: ${sp.disc_margin >= 0 ? '+' : ''}${sp.disc_margin.toFixed(2)} overall and ${sp.disc_margin_within >= 0 ? '+' : ''}${sp.disc_margin_within.toFixed(2)} within sub-categories (${word(sp.disc_margin_within)} ${sp.disc_margin_within < 0 ? 'negative' : 'positive'} link even after comparing like with like). This is association in observational data - it does not prove that discounts cause the losses.`;
    const tiles = (ci, cap) => `${kpi('Lines above ' + F.pct(cap, 0), F.int(ci.lines_above), F.pct(ci.share_lines) + ' of all lines')}${kpi('Their profit', `<span class="${ci.profit_above < 0 ? 'neg' : 'pos'}">${F.moneyShort(ci.profit_above)}</span>`, 'on ' + F.moneyShort(ci.sales_above) + ' sales')}${kpi('Share of all losses', F.pct(ci.share_of_total_loss, 0), 'from lines above the cap')}${kpi('Profit at or below cap', `<span class="pos">${F.moneyShort(ci.profit_below)}</span>`)}`;
    $('#capk').innerHTML = tiles(d.cap_impact, d.cap);
    let tmr; $('#cap').addEventListener('input', (e) => {
      state.cap = +e.target.value; $('#capv').textContent = F.pct(state.cap, 0); clearTimeout(tmr);
      tmr = setTimeout(async () => { try { const dd = await api('/discount', Object.assign({ cap: state.cap }, q)); if (alive()) $('#capk').innerHTML = tiles(dd.cap_impact, dd.cap); } catch (er) { $('#capk').innerHTML = `<div class="err">${esc(er.message)}</div>`; } }, 120);
    });
  };

  // ------------------------------------------------------------- Forecast
  const MODEL_COL = () => ({ snaive: C.css('--c2'), ma: C.css('--c6'), ets: C.css('--c3'), ridge: C.css('--c5') });
  PAGES.forecast = async (root, alive) => {
    if (!state.fc.target) state.fc.target = state.meta.targets[0];
    const [p, sum] = await Promise.all([api('/forecast', { target: state.fc.target }), api('/forecast_summary')]);
    if (!alive()) return;
    const names = { snaive: 'Seasonal-naive (baseline)', ma: 'Moving average (baseline)', ets: 'Holt-Winters ETS', ridge: 'Ridge on lag features' };
    const best = p.metrics.find((m) => m.key === p.best), base = p.metrics.find((m) => m.key === 'snaive');
    const daily = p.freq === 'D', xf = daily ? F.day : (s) => F.mon(s.slice(0, 7)), cur = F.moneyShort;
    const targetSel = state.meta.targets.length > 1 ? sel('f_target', state.meta.targets.map((t) => ({ v: t, t })), state.fc.target) : '';
    const info = p.info.ets ? `ETS chosen by rolling-origin validation inside the training data: ${p.info.ets.season === 'add' ? 'additive' : 'multiplicative'} seasonality, ${p.info.ets.damped ? 'damped trend' : 'no trend'}.` : '';
    root.innerHTML = `<div class="grid">
      ${card('Best model on the hold-out', esc(state.fc.target) + ' · ' + p.test.dates.length + (daily ? ' days' : ' months') + ' never seen in training',
        `<div class="bigstat">${esc(names[p.best])}</div><div style="margin:10px 0 14px" class="chips">${chip((best.vs_baseline >= 0 ? '' : '') + F.spct(best.vs_baseline) + ' MAE vs seasonal-naive', best.vs_baseline > 0 ? 'good' : 'bad')}${chip('Target ≥ ' + F.pct(p.criterion.target, 0) + ': ' + (p.criterion.met ? 'met' : 'not met'), p.criterion.met ? 'good' : 'warn')}</div>
        <div class="two"><div><div class="note">MAE</div><b class="mono" style="font-size:20px">${F.money(best.mae)}</b></div><div><div class="note">RMSE</div><b class="mono" style="font-size:20px">${F.money(best.rmse)}</b></div></div>
        <p class="note" style="margin-top:14px">${esc(info)} Forecast range = ±1.28 × hold-out RMSE (about 80%).</p>`, 's4')}
      ${card('Forecast', 'History, hold-out predictions and the next ' + p.future.dates.length + (daily ? ' days' : ' months'), '<div id="c_fc" class="chart"></div><div class="chips" id="mchips" style="margin-top:10px"></div>', 's8', targetSel)}</div>
      <div class="grid">${card('Model comparison', 'Same chronological protocol for every model (MAE and RMSE in currency units).', table([{ h: 'Model', left: 1, f: (r) => esc(r.model) + (r.key === p.best ? ' ' + chip('best', 'accent') : '') }, { h: 'MAE', f: (r) => F.money(r.mae) }, { h: 'RMSE', f: (r) => F.money(r.rmse) }, { h: 'MAE vs baseline', f: (r) => (r.key === 'snaive' ? '-' : signed(r.vs_baseline, (v) => F.spct(v))) }], p.metrics, { bestIdx: p.metrics.findIndex((m) => m.key === p.best) }) + `<div style="margin-top:8px"><a class="btn" href="/api/export/model_comparison.csv?ds=${state.ds}">Download comparison CSV</a></div>`, 's6')}
      ${card('Where the errors come from', 'Absolute error of the best model per ' + (daily ? 'day' : 'month') + '. Orange = holiday season or unusual period.', '<div id="c_err" class="chart"></div>', 's6')}</div>
      <div class="grid">${card('Largest misses', 'Top 6 errors of the best model with likely reasons', table([{ h: 'Period', left: 1, f: (r) => xf(r.date) }, { h: 'Actual', f: (r) => F.money(r.actual) }, { h: 'Predicted', f: (r) => F.money(r.pred) }, { h: 'Error', f: (r) => signed(r.error, F.money) }, { h: 'Share', f: (r) => F.pct(r.share, 0) }, { h: 'Why', left: 1, f: (r) => (r.notes && r.notes.length ? r.notes.map((n) => chip(n, 'warn')).join(' ') : '<span class="note">-</span>') }], p.errors.slice().sort((a, b) => b.abs_error - a.abs_error).slice(0, 6)), 's7')}
      ${card('All forecast targets', 'Best model per target. Small segments are noisier.', table([{ h: 'Target', left: 1, f: (r) => esc(r.target) }, { h: 'Best', left: 1, f: (r) => esc(r.best_name) }, { h: 'MAE', f: (r) => F.money(r.mae_best) }, { h: 'vs naive', f: (r) => signed(r.improvement, (v) => F.spct(v, 0)) }, { h: 'Error share', f: (r) => (r.error_share == null ? '-' : F.pct(r.error_share, 0)) }], sum), 's5')}</div>`;
    const sel1 = $('#f_target'); if (sel1) sel1.addEventListener('change', () => { state.fc.target = sel1.value; render(); });
    const cols = MODEL_COL();
    const mc = $('#mchips');
    const drawChips = () => { mc.innerHTML = Object.keys(names).map((k) => `<button class="chip-btn ${state.fc.models[k] ? 'on' : ''}" data-k="${k}"><i style="background:${cols[k]}"></i>${esc(names[k])}</button>`).join(''); $$('button', mc).forEach((b) => b.addEventListener('click', () => { state.fc.models[b.dataset.k] = !state.fc.models[b.dataset.k]; drawChips(); drawFc(); })); };
    const drawFc = () => {
      const h = p.history, n = h.dates.length, nt = p.n_train, H = p.future.dates.length, off = daily ? Math.max(0, nt - 120) : 0;
      const x = h.dates.concat(p.future.dates), tot = n + H, c2 = MODEL_COL();
      const series = [{ name: 'Actual', color: C.css('--ink'), width: 2.2, values: h.values.concat(Array(H).fill(null)) }];
      Object.keys(names).forEach((k) => { if (!state.fc.models[k]) return; const v = Array(tot).fill(null); p.test.preds[k].forEach((val, i) => { v[nt + i] = val; }); series.push({ name: names[k], color: c2[k], width: 1.9, dash: k === 'snaive' || k === 'ma' ? '5 4' : null, values: v }); });
      const fv = Array(tot).fill(null); fv[n - 1] = h.values[n - 1]; p.future.values.forEach((v, i) => { fv[n + i] = v; });
      series.push({ name: 'Forecast', color: C.css('--c1'), width: 2.8, values: fv });
      const lo = Array(tot).fill(null), hi = Array(tot).fill(null); lo[n - 1] = hi[n - 1] = h.values[n - 1]; p.future.lo.forEach((v, i) => { lo[n + i] = v; }); p.future.hi.forEach((v, i) => { hi[n + i] = v; });
      const cut = (a) => a.slice(off);
      C.line($('#c_fc'), { x: cut(x), xFmt: xf, yFmt: cur, tipFmt: F.money, height: 330, series: series.map((s) => Object.assign({}, s, { values: cut(s.values) })), band: { lo: cut(lo), hi: cut(hi), color: C.css('--c1') },
        vlines: [{ i: nt - off, label: 'Hold-out' }, { i: n - 1 - off, label: 'Forecast' }] });
    };
    drawChips(); reg(drawFc);
    reg(() => C.columns($('#c_err'), { height: 250, yFmt: F.moneyShort, data: p.errors.map((e) => ({ label: daily ? F.day(e.date) : F.mon(e.date.slice(0, 7)), value: e.abs_error, color: e.notes && e.notes.length ? C.css('--c2') : C.css('--c1'),
      tip: `<b>${xf(e.date)}</b><div><span>Actual</span><span>${F.money(e.actual)}</span></div><div><span>Predicted</span><span>${F.money(e.pred)}</span></div><div><span>Abs. error</span><span>${F.money(e.abs_error)}</span></div>${(e.notes || []).map((n) => `<div><span style="color:#FBBF24">${esc(n)}</span></div>`).join('')}` })) }));
  };

  // ------------------------------------------------------------- Segments
  PAGES.segments = async (root, alive) => {
    const kinds = isRetail() ? [['customers', 'Customers'], ['products', 'Products']] : [['customers', 'Customers']];
    if (!kinds.some((k) => k[0] === state.segKind)) state.segKind = 'customers';
    const s = await api('/segments', { kind: state.segKind });
    if (!alive()) return;
    const pal = C.PAL(), names = {}; s.clusters.forEach((c) => { names[c.id] = c.name; });
    const tabs = kinds.length > 1 ? `<div class="seg" id="kinds">${kinds.map(([k, t]) => `<button data-k="${k}" class="${k === state.segKind ? 'on' : ''}">${t}</button>`).join('')}</div>` : '';
    const cust = s.kind === 'customers';
    const cards = s.clusters.map((c) => `<section class="card fade s4"><header><div><h2><span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${pal[c.id % pal.length]};margin-right:8px"></span>${esc(c.name)}</h2><div class="sub">${F.int(c.n)} ${cust ? 'customers' : 'products'} · ${F.pct(c.share_sales, 0)} of sales</div></div></header>
      <table class="tbl"><tbody>${cust ? `<tr><td class="l">Last order</td><td>${Math.round(c.recency)} days ago</td></tr><tr><td class="l">Orders</td><td>${c.frequency.toFixed(1)}</td></tr><tr><td class="l">Avg spend</td><td>${F.money(c.monetary)}</td></tr>${c.margin || c.profit ? `<tr><td class="l">Profit margin</td><td>${signed(c.margin, (v) => F.pct(v, 0))}</td></tr>` : ''}`
        : `<tr><td class="l">Total sales</td><td>${F.money(c.sales)}</td></tr><tr><td class="l">Profit margin</td><td>${signed(c.margin, (v) => F.pct(v, 0))}</td></tr><tr><td class="l">Avg discount</td><td>${F.pct(c.avg_discount, 0)}</td></tr><tr><td class="l">Order lines each</td><td>${c.lines.toFixed(1)}</td></tr>`}
      <tr><td class="l"><b>Held-out year</b></td><td></td></tr><tr><td class="l">Still active</td><td>${F.pct(c.active_after, 0)}</td></tr><tr><td class="l">Sales</td><td>${F.money(c.sales_after)}</td></tr>${s.kind === 'products' || c.profit_after || c.profit ? `<tr><td class="l">Profit</td><td>${signed(c.profit_after, F.money)}</td></tr>` : ''}</tbody></table></section>`).join('');
    const ariMin = Math.min(...s.ari);
    root.innerHTML = `<div class="grid">${card(cust ? 'Customer segments' : 'Product segments', 'PCA view of the K-Means result. ' + esc(s.features), '<div id="c_sc" class="chart"></div><div class="legend" id="sleg"></div>', 's7', tabs)}
      ${card('How good is the clustering?', 'Fitted on data up to ' + esc(s.cutoff) + ', no peeking at later data.', `<div class="two"><div><div class="note">Segments (k)</div><b class="bigstat">${s.k}</b></div><div><div class="note">Silhouette</div><b class="bigstat">${s.silhouette.toFixed(2)}</b> ${chip(s.silhouette >= 0.25 ? 'target 0.25 met' : 'below 0.25', s.silhouette >= 0.25 ? 'good' : 'warn')}</div></div>
      <div class="two" style="margin-top:14px"><div><div class="note">Stability (min ARI, 10 seeds)</div><b class="bigstat">${ariMin.toFixed(2)}</b> ${chip(ariMin >= 0.8 ? 'target 0.80 met' : 'unstable', ariMin >= 0.8 ? 'good' : 'bad')}</div><div><div class="note">${cust ? 'Customers' : 'Products'} clustered</div><b class="bigstat">${F.int(s.n)}</b>${s.n_sparse ? `<div class="note">${F.int(s.n_sparse)} sparse products left out</div>` : ''}</div></div>
      <div class="sub" style="margin:16px 0 6px">Silhouette by number of segments</div><div id="c_k" class="chart"></div>`, 's5')}</div>
      <div class="grid">${cards}</div>`;
    $$('#kinds button').forEach((b) => b.addEventListener('click', () => { state.segKind = b.dataset.k; render(); }));
    $('#sleg').innerHTML = s.clusters.map((c) => `<span><i style="background:${pal[c.id % pal.length]};height:10px;width:10px;border-radius:50%"></i>${esc(c.name)}</span>`).join('');
    reg(() => C.scatter($('#c_sc'), { points: s.points, names, height: 360, xLabel: 'PC1 (' + F.pct(s.explained[0], 0) + ' of variance)', yLabel: 'PC2 (' + F.pct(s.explained[1], 0) + ')' }));
    reg(() => C.columns($('#c_k'), { height: 170, yFmt: (v) => v.toFixed(2), data: s.ksweep.map((r) => ({ label: 'k=' + r.k, value: r.silhouette, color: r.k === s.k ? C.css('--c1') : C.css('--faint'), tip: `<b>k = ${r.k}</b><div><span>Silhouette</span><span>${r.silhouette.toFixed(3)}</span></div><div><span>Davies-Bouldin</span><span>${r.davies_bouldin.toFixed(2)}</span></div>` })) }));
  };

  // ------------------------------------------------------------- Anomalies
  const causeKind = (c) => (/loss|Heavy|closed|shutdown|low/i.test(c) ? 'bad' : /bulk|large|many|high/i.test(c) ? 'accent' : 'warn');
  PAGES.anomalies = async (root, alive) => {
    const a = await api('/anomalies', state.contam ? { contamination: state.contam } : {});
    if (!alive()) return;
    state.contam = a.contamination;
    const retail = isRetail();
    let hist = null; if (!retail) hist = await api('/forecast'); if (!alive()) return;
    const flagged = a.months.filter((m) => m.flag);
    const pct = a.contamination;
    root.innerHTML = `<div class="grid">${card(retail ? 'Unusual months' : 'Unusual days', retail ? 'Actual sales vs what the trend and season predict. Rings mark unusual months (robust z-score ≥ 2.5, leave-one-out).' : 'Daily revenue; rings mark unusual days (robust z ≥ 3.5, leave-one-out).', '<div id="c_an" class="chart"></div>', 's7')}
      ${card('Flagged periods', flagged.length + ' flagged', flagged.length ? table([{ h: retail ? 'Month' : 'Day', left: 1, f: (r) => (retail ? F.mon(r.month) : F.day(r.month)) }, { h: 'Actual', f: (r) => F.money(r.actual) }, { h: 'Expected', f: (r) => F.money(r.expected) }, { h: 'z', f: (r) => r.z.toFixed(1) }, { h: 'Suggested cause', left: 1, f: (r) => chip(r.cause, causeKind(r.cause)) }], flagged.slice(0, 12)) : '<div class="empty">Nothing unusual at this threshold.</div>', 's5')}</div>
      <section class="card fade" style="margin-bottom:16px"><header><div><h2>Unusual ${retail ? 'order lines' : 'invoices'}</h2><div class="sub">Isolation Forest, 200 trees, seed 42. Causes are rule-based suggestions that a person must confirm.</div></div>
      <div class="fl"><span>Share flagged</span><input id="contam" class="range" type="range" min="0.01" max="0.05" step="0.01" value="${Math.min(0.05, Math.max(0.01, pct))}" style="width:160px"><b id="contv" class="mono">${F.pct(pct, 0)}</b><a class="btn" href="/api/export/anomalies.csv?ds=${state.ds}">Download CSV</a></div></header>
      <div class="kpis" style="margin-bottom:14px">${kpi('Flagged', F.int(a.n_flagged), 'of all ' + (retail ? 'order lines' : 'invoices'))}${a.flagged_loss != null ? kpi('Their profit', `<span class="${a.flagged_loss < 0 ? 'neg' : ''}">${F.moneyShort(a.flagged_loss)}</span>`) : ''}${kpi('Their sales', F.moneyShort(a.flagged_sales))}${kpi('Top cause', esc((a.cause_counts[0] || { cause: '-' }).cause))}</div>
      <div class="grid" style="margin-bottom:12px"><div class="s5"><div class="sub" style="margin-bottom:6px">Why they were flagged</div><div id="c_cause" class="chart"></div></div><div class="s7"><div class="tbl-wrap" style="max-height:360px">${table([{ h: 'Order', f: (r) => esc(r.order_id) }, { h: 'Date', f: (r) => F.day(r.date) }, { h: retail ? 'Sub-category' : 'Country', left: 1, f: (r) => esc(r.sub_category) }, { h: 'Sales', f: (r) => F.money(r.sales) }, { h: 'Qty', f: (r) => F.int(r.quantity) }, ...(retail ? [{ h: 'Disc.', f: (r) => F.pct(r.discount, 0) }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }] : []), { h: 'Cause', left: 1, f: (r) => chip(r.cause, causeKind(r.cause)) }], a.lines)}</div></div></div></section>`;
    reg(() => {
      if (retail) {
        const x = a.months.map((m) => m.month); const marks = a.months.map((m, i) => (m.flag ? { i, y: m.actual, color: m.z < 0 ? C.css('--bad') : C.css('--c2'), label: m.cause } : null)).filter(Boolean);
        C.line($('#c_an'), { x, xFmt: F.mon, yFmt: F.moneyShort, tipFmt: F.money, height: 300, marks, series: [{ name: 'Actual', color: C.css('--c1'), values: a.months.map((m) => m.actual), area: true }, { name: 'Expected', color: C.css('--faint'), dash: '5 4', width: 2, values: a.months.map((m) => m.expected) }] });
      } else {
        const h = hist.history, off = Math.max(0, h.dates.length - 365); const x = h.dates.slice(off), idx = new Map(x.map((d, i) => [d, i]));
        const marks = a.months.filter((m) => idx.has(m.month)).map((m) => ({ i: idx.get(m.month), y: m.actual, color: m.z < 0 ? C.css('--bad') : C.css('--c2'), label: m.cause }));
        C.line($('#c_an'), { x, xFmt: F.day, yFmt: F.moneyShort, tipFmt: F.money, height: 300, marks, series: [{ name: 'Revenue', color: C.css('--c1'), values: h.values.slice(off) }] });
      }
    });
    reg(() => C.bars($('#c_cause'), { color: C.css('--c1'), rowH: 30, data: a.cause_counts.map((c) => ({ label: c.cause, value: c.n, color: C.css('--c1') })), fmt: (v) => F.int(v) }));
    let tmr; $('#contam').addEventListener('input', (e) => { $('#contv').textContent = F.pct(+e.target.value, 0); clearTimeout(tmr); tmr = setTimeout(() => { state.contam = +e.target.value; render(); }, 300); });
  };

  // ------------------------------------------------------------- Actions
  PAGES.actions = async (root, alive) => {
    const recs = await api('/actions'); if (!alive()) return;
    const pr = ['All', 'High', 'Medium', 'Low'];
    const draw = () => {
      const list = recs.filter((r) => state.actionFilter === 'All' || r.priority === state.actionFilter);
      $('#recs').innerHTML = list.map((r) => `<section class="card fade s6"><div class="rec"><div class="meta">${chip(r.priority + ' priority', r.priority === 'High' ? 'bad' : r.priority === 'Medium' ? 'warn' : '')}${chip(r.area, 'accent')}${chip('Confidence: ' + r.confidence, r.confidence === 'High' ? 'good' : r.confidence === 'Low' ? 'bad' : 'warn')}</div>
        <h3>${esc(r.title)}</h3><div style="color:var(--muted)">${esc(r.action)}</div><ul class="ev">${r.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>${r.caveat ? `<div class="cav"><b>Caveat.</b> ${esc(r.caveat)}</div>` : ''}</div></section>`).join('') || '<div class="empty s12">No recommendations at this priority.</div>';
    };
    root.innerHTML = `<div class="chips" id="pf" style="margin-bottom:16px">${pr.map((p) => `<button class="chip-btn ${state.actionFilter === p ? 'on' : ''}" data-p="${p}">${p === 'All' ? 'All priorities' : p}</button>`).join('')}</div><div class="grid" id="recs"></div>
      <p class="note">Recommendations are generated from the data by explicit rules. They describe associations in observational data and need human review before action.</p>`;
    $$('#pf button').forEach((b) => b.addEventListener('click', () => { state.actionFilter = b.dataset.p; $$('#pf button').forEach((x) => x.classList.toggle('on', x === b)); draw(); }));
    draw();
  };

  // ------------------------------------------------------------- Lab
  PAGES.lab = async (root, alive) => {
    const l = await api('/lab'); if (!alive()) return;
    const f = l.forecast, mcols = [{ h: 'Setting', left: 1, f: (r) => esc(r.setting) }, { h: 'Seasonal-naive', f: (r) => F.money(r.snaive) }, { h: 'Moving avg.', f: (r) => F.money(r.ma) }, { h: 'ETS', f: (r) => F.money(r.ets) }, { h: 'Ridge', f: (r) => F.money(r.ridge) }, { h: 'Winner', left: 1, f: (r) => chip(r.winner, r.winner_key === f.base_winner_key ? 'good' : 'warn') }];
    f.base_winner_key = (f.ma.concat(f.window, f.bulk).find((r) => r.winner === f.base_winner) || {}).winner_key;
    const pal = C.PAL();
    root.innerHTML = `<div class="kpis"><div class="kpi"><span>Forecast winner</span><b style="font-size:19px">${esc(f.base_winner)}</b><small>${f.stable ? 'same winner in every setting below' : 'winner changes in some settings'}</small></div>
      <div class="kpi"><span>K-Means stability</span><b class="mono">${l.kmeans.ari_min.toFixed(2)}</b><small>min ARI across 10 seeds</small></div>
      <div class="kpi"><span>Anomaly overlap</span><b class="mono">${F.pct(l.anomaly_seeds.min_jaccard, 0)}</b><small>min Jaccard across 5 seeds</small></div>
      <div class="kpi"><span>Segments (k)</span><b class="mono">${l.kmeans.k}</b><small>silhouette ${l.kmeans.silhouette.toFixed(2)}</small></div></div>
      <div class="grid">${card('Forecast sensitivity', 'MAE of each model on the 2017 hold-out when one setting changes.', table(mcols, f.ma.concat(f.window, f.bulk)), 's12')}
      ${card('Rolling-origin check', 'Three origins (24, 30, 36 months of training), 12-month horizon. Mean MAE ± standard deviation.', table([{ h: 'Model', left: 1, f: (r) => esc(r.model) }, { h: 'Mean MAE', f: (r) => F.money(r.mean) }, { h: '± std', f: (r) => F.money(r.std) }, { h: 'Fold 1', f: (r) => F.money(r.folds[0]) }, { h: 'Fold 2', f: (r) => F.money(r.folds[1]) }, { h: 'Fold 3', f: (r) => F.money(r.folds[2]) }], f.rolling), 's7')}
      ${card('K-Means seeds', 'Adjusted Rand index against the seed-42 solution.', '<div id="c_ari" class="chart"></div>', 's5')}</div>
      <div class="grid">${card('Anomaly threshold', 'Share of order lines flagged by the Isolation Forest; overlap with the 2% solution.', table([{ h: 'Share flagged', left: 1, f: (r) => F.pct(r.contamination, 0) }, { h: 'Lines', f: (r) => F.int(r.flagged) }, { h: 'Overlap with 2%', f: (r) => F.pct(r.jaccard, 0) }, { h: 'Loss-making', f: (r) => F.pct(r.loss_share, 0) }], l.anomaly), 's6')}
      ${card('Discount cap', 'How much of the loss sits above each cap.', table([{ h: 'Cap', left: 1, f: (r) => F.pct(r.cap, 0) }, { h: 'Lines above', f: (r) => F.int(r.lines_above) }, { h: 'Their profit', f: (r) => signed(r.profit_above, F.money) }, { h: 'Share of all losses', f: (r) => F.pct(r.share_of_total_loss, 0) }], l.discount_caps), 's6')}</div>`;
    reg(() => C.columns($('#c_ari'), { height: 200, yFmt: (v) => v.toFixed(2), data: l.kmeans.ari.map((v, i) => ({ label: 's' + i, value: v, color: pal[0], tip: `<b>Seed ${i}</b><div><span>ARI</span><span>${v.toFixed(3)}</span></div>` })) }));
  };

  // ------------------------------------------------------------- Data
  PAGES.data = async (root, alive) => {
    await loadDatasets(); if (!alive()) return;
    buildTop();
    const dsCards = state.datasets.map((d) => {
      const ok = d.status === 'ready', cls = ok ? 'good' : d.status === 'loading' ? 'warn' : d.status === 'error' ? 'bad' : '';
      return `<section class="card fade s6"><header><div><h2>${esc(d.name)}</h2><div class="sub">Expected file: ${esc(d.expected)}${d.custom ? ' · using your upload' : ''}</div></div>${chip(d.status === 'missing' ? 'file not found' : d.status, cls)}</header>
        ${d.error ? `<div class="cav" style="color:var(--bad)">${esc(d.error)}</div>` : ''}
        <div class="drop" data-ds="${d.id}"><div style="margin-bottom:8px">${d.status === 'loading' ? '<div class="spin"></div>Loading… this can take a minute for large files.' : 'Drop a ' + (d.id === 'superstore' ? 'CSV' : 'CSV or XLSX') + ' here, or'}</div>
        <label class="btn primary"><input type="file" hidden accept="${d.id === 'superstore' ? '.csv' : '.csv,.xlsx'}">Choose file</label>${d.custom ? ` <button class="btn" data-reset="${d.id}">Use bundled file</button>` : ''}<div class="note up-msg" style="margin-top:10px"></div></div></section>`;
    }).join('');
    root.innerHTML = `<div class="grid">${dsCards}</div><div id="rep"></div>`;
    $$('.drop').forEach((box) => {
      const ds = box.dataset.ds, input = $('input', box), msg = $('.up-msg', box);
      const send = async (file) => {
        if (!file) return; msg.style.color = ''; msg.textContent = 'Uploading and validating ' + file.name + '…';
        const fd = new FormData(); fd.append('file', file);
        try {
          const r = await fetch('/api/upload/' + ds, { method: 'POST', body: fd }); const j = await r.json().catch(() => ({}));
          if (!r.ok) throw new Error(j.error || 'Upload failed');
          msg.textContent = j.message; await loadDatasets(); if (ds === state.ds) { state.meta = null; await loadMeta(); } buildTop(); startPoll(); render();
        } catch (e) { msg.style.color = 'var(--bad)'; msg.textContent = e.message; }
      };
      input.addEventListener('change', () => send(input.files[0]));
      ['dragenter', 'dragover'].forEach((ev) => box.addEventListener(ev, (e) => { e.preventDefault(); box.classList.add('over'); }));
      ['dragleave', 'drop'].forEach((ev) => box.addEventListener(ev, (e) => { e.preventDefault(); box.classList.remove('over'); }));
      box.addEventListener('drop', (e) => send(e.dataTransfer.files[0]));
    });
    $$('[data-reset]').forEach((b) => b.addEventListener('click', async () => { await fetch('/api/reset/' + b.dataset.reset, { method: 'POST' }); await loadDatasets(); state.meta = null; await loadMeta(); startPoll(); render(); }));
    if (state.datasets.some((d) => d.status === 'loading')) startPoll();
    const cur = state.datasets.find((d) => d.id === state.ds);
    if (!cur || cur.status !== 'ready') { $('#rep').innerHTML = `<div class="card empty">Select a loaded dataset above to see its validation report.</div>`; return; }
    const q = await api('/quality'); if (!alive()) return;
    const miss = Object.values(q.missing_by_column).reduce((a, b) => a + b, 0);
    $('#rep').innerHTML = `<div class="kpis">${kpi('Raw rows', F.int(q.rows_raw))}${kpi('Clean rows', F.int(q.rows_clean))}${kpi('Columns', F.int(q.columns))}${kpi('Date range', esc(q.date_min.slice(0, 7)) + ' → ' + esc(q.date_max.slice(0, 7)))}${kpi('Missing cells', F.int(miss))}</div>
      <div class="grid">${card('Validation checks', esc(dsName()), table([{ h: 'Check', left: 1, f: (r) => esc(r.name) }, { h: 'Count', f: (r) => F.int(r.count) }, { h: 'Status', f: (r) => chip(r.level === 'ok' ? 'ok' : r.level === 'fail' ? 'fail' : r.level === 'warn' ? 'review' : 'info', r.level === 'ok' ? 'good' : r.level === 'fail' ? 'bad' : r.level === 'warn' ? 'warn' : '') }, { h: 'Note', left: 1, f: (r) => `<span class="note">${esc(r.detail)}</span>` }], q.checks), 's7')}
      ${card('Cleaning log', 'Every treatment and why', table([{ h: 'Step', left: 1, f: (r) => esc(r.step) }, { h: 'Removed', f: (r) => F.int(r.rows_removed) }, { h: 'What and why', left: 1, f: (r) => `${esc(r.action)}<div class="note">${esc(r.reason)}</div>` }], q.cleaning_log) + `<div style="margin-top:10px"><a class="btn" href="/api/export/cleaning_log.csv?ds=${state.ds}">Download log CSV</a></div>`, 's5')}</div>
      <div class="grid">${card('Data dictionary', 'Columns, types and how the project uses them', table([{ h: 'Column', left: 1, f: (r) => esc(r[0]) }, { h: 'Type', left: 1, f: (r) => esc(r[1]) }, { h: 'Role', left: 1, f: (r) => esc(r[2]) }], q.dictionary), 's12')}</div>
      <p class="note">Source: ${esc(state.meta.source)}.</p>`;
  };

  // ------------------------------------------------------------- Leaderboard
  PAGES.leaders = async (root, alive) => {
    const s = await api('/leaderboard', state.lb); if (!alive()) return;
    const m = state.lb.metric, fmt = m === 'units' ? F.int : F.money;
    root.innerHTML = `<div class="fl" style="margin-bottom:14px">${sel('lb_by', [{ v: 'product', t: 'Products' }, { v: 'customer', t: 'Customers' }, { v: 'state', t: 'States' }, { v: 'city', t: 'Cities' }], state.lb.by)}
      ${sel('lb_metric', [{ v: 'sales', t: 'Ranked by sales' }, { v: 'profit', t: 'Ranked by profit' }, { v: 'units', t: 'Ranked by units' }], m)}<span>${F.int(s.total)} in total</span></div>
      <div class="grid">${[['top', 'Top 10'], ['bottom', 'Bottom 10']].map(([k, t]) => card(t, '', table([
        { h: '#', left: 1, f: (r, i) => (k === 'top' && i < 3 ? ['🥇', '🥈', '🥉'][i] : i + 1) }, { h: 'Name', left: 1, f: (r) => esc(r.name) },
        { h: m, f: (r) => signed(r[m], fmt) }, { h: 'Orders', f: (r) => F.int(r.orders) }], s[k]), 's6')).join('')}</div>`;
    ['by', 'metric'].forEach((k) => $('#lb_' + k).addEventListener('change', (e) => { state.lb[k] = e.target.value; render(); }));
  };

  // ------------------------------------------------------------- Order explorer
  PAGES.orders = async (root, alive) => {
    const o = state.ord;
    const y0 = +state.meta.date_min.slice(0, 4), y1 = +state.meta.date_max.slice(0, 4);
    const years = [{ v: '', t: 'All years' }].concat(Array.from({ length: y1 - y0 + 1 }, (_, i) => ({ v: y1 - i, t: y1 - i })));
    root.innerHTML = `<div class="fl" style="margin-bottom:14px"><input id="oq" class="search" type="search" placeholder="Search product, order ID, customer ID, state, city" value="${esc(o.q)}" aria-label="Search orders">
      ${sel('oy', years, o.year)}${sel('ol', [{ v: '', t: 'All lines' }, { v: '1', t: 'Loss-making only' }], o.loss)}<a class="btn primary" id="odl">Download CSV</a></div><div id="ores"></div>`;
    let n = 0;
    const load = async () => {
      const my = ++n, r = await api('/orders', o); if (!alive() || my !== n) return;
      $('#odl').href = '/api/export/orders.csv?' + new URLSearchParams(Object.assign({ ds: state.ds }, o));
      $('#ores').innerHTML = `<div class="kpis">${kpi('Matching lines', F.int(r.total))}${kpi('Sales', F.moneyShort(r.sales))}${kpi('Profit', signed(r.profit, F.moneyShort))}</div>` +
        card('Order lines', r.total > 200 ? 'Latest 200 shown. The CSV has all of them.' : 'Newest first', r.total ? table([
          { h: 'Date', left: 1, f: (x) => `<span style="white-space:nowrap">${esc(x.order_date)}</span>` }, { h: 'Order', left: 1, f: (x) => `<span style="white-space:nowrap">${esc(x.order_id)}</span>` }, { h: 'Product', left: 1, f: (x) => esc(x.product_name) },
          { h: 'State', left: 1, f: (x) => esc(x.state) }, { h: 'Sales', f: (x) => F.money(x.sales) }, { h: 'Disc.', f: (x) => F.pct(x.discount, 0) }, { h: 'Profit', f: (x) => signed(x.profit, F.money) }], r.rows)
          : '<div class="empty">No order lines match. Try a shorter search.</div>');
    };
    const safeLoad = () => load().catch((e) => { const h = $('#ores'); if (h) h.innerHTML = `<div class="card err">${esc(e.message)}</div>`; });
    let tmr; $('#oq').addEventListener('input', (e) => { o.q = e.target.value; clearTimeout(tmr); tmr = setTimeout(safeLoad, 250); });
    $('#oy').addEventListener('change', (e) => { o.year = e.target.value; safeLoad(); });
    $('#ol').addEventListener('change', (e) => { o.loss = e.target.value; safeLoad(); });
    await load();
  };

  // ------------------------------------------------------------- Customer 360
  PAGES.customer = async (root, alive) => {
    root.innerHTML = `<div class="fl" style="margin-bottom:14px"><input id="cq" class="search" type="search" placeholder="Type part of a customer ID, e.g. AB-10" aria-label="Search customers"></div><div id="cl" class="chips" style="margin-bottom:14px"></div><div id="cp"></div>`;
    const show = async (id) => {
      state.cust = id;
      let p; try { p = await api('/customer', { id }); } catch (e) { $('#cp').innerHTML = `<div class="card err">${esc(e.message)}</div>`; return; }
      if (!alive()) return;
      const rec = p.days_since > 365 ? ['Inactive for over a year', 'bad'] : p.days_since > 120 ? ['Slipping away', 'warn'] : ['Recently active', 'good'];
      $('#cp').innerHTML = `<div class="kpis">${kpi('Customer', esc(p.id), esc(p.segment) + ' · ' + esc(p.city) + ', ' + esc(p.state))}${kpi('Total sales', F.moneyShort(p.sales), F.int(p.orders) + ' orders')}${kpi('Profit', signed(p.profit, F.moneyShort))}${kpi('Avg discount', F.pct(p.avg_discount, 0))}${kpi('Last order', esc(p.last), p.days_since + ' days before data ends')}</div>
        <div class="chips" style="margin-bottom:14px">${chip(rec[0], rec[1])}${chip('Customer since ' + p.first, '')}</div>
        <div class="grid">${card('Spend by month', '', '<div id="c_cm" class="chart"></div>', 's7')}${card('Spend by category', '', '<div id="c_cc" class="chart"></div>', 's5')}</div>
        <div class="grid">${card('Top products', '', table([{ h: 'Product', left: 1, f: (r) => esc(r.product_name) }, { h: 'Sales', f: (r) => F.money(r.sales) }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }], p.products), 's6')}
        ${card('Recent order lines', '', table([{ h: 'Date', left: 1, f: (r) => esc(r.order_date) }, { h: 'Product', left: 1, f: (r) => esc(r.product_name) }, { h: 'Sales', f: (r) => F.money(r.sales) }, { h: 'Profit', f: (r) => signed(r.profit, F.money) }], p.recent), 's6')}</div>`;
      reg(() => C.columns($('#c_cm'), { height: 230, yFmt: F.moneyShort, data: p.monthly.map((m) => ({ label: F.mon(m.m), value: m.sales, color: C.css('--accent'), tip: `<b>${F.mon(m.m)}</b><div><span>Sales</span><span>${F.money(m.sales)}</span></div>` })) }));
      reg(() => C.bars($('#c_cc'), { color: C.css('--c3'), rowH: 34, data: p.categories.map((c) => ({ label: c.name, value: c.sales })) }));
    };
    const list = async (q) => {
      let r; try { r = await api('/customers', { q }); } catch (e) { return; }
      if (!alive()) return;
      $('#cl').innerHTML = r.map((c) => `<button class="chip-btn ${c.customer_id === state.cust ? 'on' : ''}" data-id="${esc(c.customer_id)}">${esc(c.customer_id)} · ${F.moneyShort(c.sales)}</button>`).join('') || '<span class="note">No customer matches.</span>';
      $$('#cl button').forEach((b) => b.addEventListener('click', () => { show(b.dataset.id); $$('#cl button').forEach((x) => x.classList.toggle('on', x === b)); }));
      return r;
    };
    let tmr; $('#cq').addEventListener('input', (e) => { clearTimeout(tmr); tmr = setTimeout(() => list(e.target.value), 250); });
    const first = await list(''); if (first && first.length) show(state.cust || first[0].customer_id);
  };

  // ------------------------------------------------------------- Year compare
  PAGES.compare = async (root, alive) => {
    const y0 = +state.meta.date_min.slice(0, 4), y1 = +state.meta.date_max.slice(0, 4);
    const ys = Array.from({ length: y1 - y0 + 1 }, (_, i) => ({ v: y0 + i, t: y0 + i }));
    const cy = state.cy; if (!cy.y1) { cy.y1 = y1 - 1; cy.y2 = y1; }
    const d = await api('/compare', cy); if (!alive()) return;
    const ch = (a, b) => (a ? (b - a) / Math.abs(a) : 0);
    const k = (label, key, fmt) => kpi(label, fmt(d.k2[key]), `<span class="${d.k2[key] >= d.k1[key] ? 'pos' : 'neg'}">${F.spct(ch(d.k1[key], d.k2[key]))}</span> vs ${d.y1} (${fmt(d.k1[key])})`);
    const grp = (rows) => table([{ h: 'Name', left: 1, f: (r) => esc(r.name) }, { h: 'Sales ' + d.y1, f: (r) => F.money(r.sales1) }, { h: 'Sales ' + d.y2, f: (r) => F.money(r.sales2) }, { h: 'Change', f: (r) => signed(ch(r.sales1, r.sales2), (v) => F.spct(v, 0)) }, { h: 'Profit ' + d.y2, f: (r) => signed(r.profit2, F.money) }], rows);
    root.innerHTML = `<div class="fl" style="margin-bottom:14px">Compare ${sel('cy1', ys, cy.y1)} with ${sel('cy2', ys, cy.y2)}</div>
      <div class="kpis">${k('Sales', 'sales', F.moneyShort)}${k('Profit', 'profit', F.moneyShort)}${k('Orders', 'orders', F.int)}${k('Customers', 'customers', F.int)}</div>
      <div class="grid">${card('Sales by category', '', '<div id="c_yc" class="chart"></div><div class="legend"><span><i style="background:var(--faint)"></i>' + d.y1 + '</span><span><i style="background:var(--accent)"></i>' + d.y2 + '</span></div>', 's6')}
      ${card('Sales by region', '', '<div id="c_yr" class="chart"></div>', 's6')}</div>
      <div class="grid">${card('Categories', '', grp(d.category), 's6')}${card('Regions', '', grp(d.region), 's6')}</div>`;
    ['cy1', 'cy2'].forEach((id) => $('#' + id).addEventListener('change', () => { cy.y1 = +$('#cy1').value; cy.y2 = +$('#cy2').value; render(); }));
    const two = (rows) => rows.map((r) => [{ label: r.name + ' ' + d.y1, value: r.sales1, color: C.css('--faint') }, { label: r.name + ' ' + d.y2, value: r.sales2, color: C.css('--accent') }]).flat();
    reg(() => C.bars($('#c_yc'), { rowH: 24, data: two(d.category) }));
    reg(() => C.bars($('#c_yr'), { rowH: 24, data: two(d.region) }));
  };

  // ------------------------------------------------------------- What-if
  PAGES.whatif = async (root, alive) => {
    const w = state.wi;
    const slider = (id, label, max, val) => `<label class="slider"><span>${label}: <b id="${id}v">${F.pct(val, 0)}</b></span><input id="${id}" class="range" type="range" min="0" max="${max}" step="0.05" value="${val}"></label>`;
    root.innerHTML = `<div class="grid">${card('Your scenario', '', slider('cap', 'Maximum discount allowed', 0.8, w.cap) + slider('retention', 'Affected lines that still sell', 1, w.retention), 's4')}
      <div class="s8" id="wires"></div></div>
      <div class="cav">This is a scenario, not a prediction. It assumes the same unit cost and quantity for each line that still sells, and that you choose how many customers stay.</div>`;
    let n = 0;
    const load = async () => {
      const my = ++n, r = await api('/whatif', w); if (!alive() || my !== n) return;
      const delta = (a, b) => `${a - b >= 0 ? '+' : ''}${F.money(a - b)} vs now`;
      $('#wires').innerHTML = `<div class="kpis">${kpi('Profit now', F.moneyShort(r.profit_before))}${kpi('Profit in scenario', signed(r.profit_after, F.moneyShort), delta(r.profit_after, r.profit_before))}
        ${kpi('Sales in scenario', F.moneyShort(r.sales_after), delta(r.sales_after, r.sales_before))}${kpi('Lines affected', F.int(r.lines_affected))}</div>` + card('Profit: now vs scenario', '', '<div id="c_wi" class="chart"></div>');
      const draw = () => C.bars($('#c_wi'), { data: [{ label: 'Now', value: r.profit_before, color: C.css('--faint') }, { label: 'Scenario', value: r.profit_after, color: C.css('--accent') }] });
      state.redraws = []; reg(draw);
    };
    let tmr; ['cap', 'retention'].forEach((id) => $('#' + id).addEventListener('input', (e) => {
      w[id] = +e.target.value; $('#' + id + 'v').textContent = F.pct(w[id], 0); clearTimeout(tmr);
      tmr = setTimeout(() => load().catch((er) => { $('#wires').innerHTML = `<div class="card err">${esc(er.message)}</div>`; }), 150);
    }));
    await load();
  };

  // ------------------------------------------------------------- boot
  async function boot() {
    const th = safe.get('sl-theme') || (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    document.documentElement.dataset.theme = th;
    document.documentElement.dataset.colour = safe.get('sl-colour') || 'blue';
    await loadDatasets();
    const saved = safe.get('sl-ds'); const sd = state.datasets.find((d) => d.id === saved);
    state.ds = sd && sd.status !== 'missing' ? sd.id : 'superstore';
    if (state.datasets.some((d) => d.status === 'loading')) startPoll();
    await loadMeta();
    window.addEventListener('hashchange', render);
    let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => state.redraws.forEach((fn) => { try { fn(); } catch (e) { /* ignore */ } }), 150); });
    render();
  }
  boot();
})();
