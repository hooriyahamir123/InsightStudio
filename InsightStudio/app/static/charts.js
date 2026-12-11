/* Insight Studio charts: small dependency-free SVG chart helpers. */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const mk = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in (attrs || {})) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  };
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const F = {
    cur: '$',
    int: (v) => Math.round(v).toLocaleString('en-US'),
    num: (v, d = 2) => (v == null ? '-' : Number(v).toLocaleString('en-US', { maximumFractionDigits: d })),
    money: (v, d = 0) => (v == null ? '-' : (v < 0 ? '-' : '') + F.cur + Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: d })),
    short: (v) => { const a = Math.abs(v); const s = v < 0 ? '-' : ''; return a >= 1e6 ? s + (a / 1e6).toFixed(a >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'M' : a >= 1e3 ? s + (a / 1e3).toFixed(a >= 1e4 ? 0 : 1).replace(/\.0$/, '') + 'K' : s + Math.round(a); },
    moneyShort: (v) => (v == null ? '-' : (v < 0 ? '-' : '') + F.cur + F.short(Math.abs(v))),
    pct: (v, d = 1) => (v == null ? '-' : (v * 100).toFixed(d) + '%'),
    spct: (v, d = 1) => (v == null ? '-' : (v >= 0 ? '+' : '') + (v * 100).toFixed(d) + '%'),
    pts: (v, d = 1) => (v >= 0 ? '+' : '') + (v * 100).toFixed(d) + ' pts',
    mon: (s) => { const [y, m] = s.split('-'); return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m - 1] + " '" + y.slice(2); },
    day: (s) => { const d = new Date(s + 'T00:00:00'); return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: '2-digit' }); },
  };
  const PAL = () => [css('--c1'), css('--c2'), css('--c3'), css('--c4'), css('--c5'), css('--c6')];

  // ---- tooltip
  let tipEl;
  function tip() { if (!tipEl) { tipEl = document.getElementById('tip'); } return tipEl; }
  function showTip(html, x, y) {
    const t = tip(); if (!t) return;
    t.innerHTML = html; t.style.opacity = 1;
    const w = t.offsetWidth, h = t.offsetHeight;
    let left = x + 14, top = y + 14;
    if (left + w > window.innerWidth - 8) left = x - w - 14;
    if (top + h > window.innerHeight - 8) top = y - h - 14;
    t.style.left = Math.max(8, left) + 'px'; t.style.top = Math.max(8, top) + 'px';
  }
  function hideTip() { const t = tip(); if (t) t.style.opacity = 0; }

  function niceTicks(min, max, n = 5) {
    if (min === max) { max = min + 1; }
    const span = max - min, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0))), norm = step0 / mag;
    const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step, ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(+v.toFixed(10));
    return { ticks, lo, hi };
  }
  function setup(host, h, pad) {
    host.innerHTML = '';
    const W = Math.max(280, host.clientWidth || 600);
    const svg = mk('svg', { width: W, height: h, viewBox: `0 0 ${W} ${h}`, role: 'img' }, host);
    return { W, H: h, svg, pad };
  }
  const delay = (e, i, step = 25) => { e.style.animationDelay = (i * step) + 'ms'; };

  // ---- line chart
  function line(host, o) {
    const H = o.height || 260, pad = Object.assign({ l: 58, r: 16, t: 12, b: 28 }, o.pad || {});
    const { W, svg } = setup(host, H, pad);
    const n = o.x.length, xf = o.xFmt || ((s) => s), yf = o.yFmt || F.short;
    const vals = [];
    o.series.forEach((s) => s.values.forEach((v) => { if (v != null) vals.push(v); }));
    if (o.band) { o.band.lo.concat(o.band.hi).forEach((v) => { if (v != null) vals.push(v); }); }
    let mn = o.yMin != null ? o.yMin : Math.min(0, ...vals), mx = o.yMax != null ? o.yMax : Math.max(...vals);
    if (!isFinite(mn) || !isFinite(mx)) { mn = 0; mx = 1; }
    const nt = niceTicks(mn, mx, 5), lo = nt.lo, hi = nt.hi;
    const X = (i) => pad.l + (n <= 1 ? 0 : i * (W - pad.l - pad.r) / (n - 1));
    const Y = (v) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * (H - pad.t - pad.b);
    nt.ticks.forEach((t) => {
      mk('line', { x1: pad.l, x2: W - pad.r, y1: Y(t), y2: Y(t), class: t === 0 ? 'axis-l' : 'grid-l' }, svg);
      const tx = mk('text', { x: pad.l - 8, y: Y(t) + 4, 'text-anchor': 'end' }, svg); tx.textContent = yf(t);
    });
    const k = Math.max(1, Math.ceil(n / (o.maxTicks || Math.max(3, Math.floor((W - pad.l) / 78)))));
    for (let i = 0; i < n; i += k) { const tx = mk('text', { x: X(i), y: H - 8, 'text-anchor': i === 0 ? 'start' : 'middle' }, svg); tx.textContent = xf(o.x[i]); }
    (o.bands || []).forEach((b) => {
      mk('rect', { x: X(b.from) - (n > 1 ? (X(1) - X(0)) / 2 : 0), width: Math.max(2, X(b.to) - X(b.from) + (n > 1 ? X(1) - X(0) : 0)), y: pad.t, height: H - pad.t - pad.b, fill: b.color, opacity: b.opacity || 0.12, rx: 4 }, svg);
      if (b.label) { const t = mk('text', { x: X(b.from), y: pad.t + 10, style: 'font-weight:700;font-size:10.5px' }, svg); t.textContent = b.label; }
    });
    (o.vlines || []).forEach((v) => {
      mk('line', { x1: X(v.i), x2: X(v.i), y1: pad.t, y2: H - pad.b, stroke: css('--faint'), 'stroke-dasharray': '4 4' }, svg);
      const t = mk('text', { x: X(v.i) + 5, y: pad.t + 10, style: 'font-weight:700;font-size:10.5px' }, svg); t.textContent = v.label;
    });
    if (o.band) {
      let d = '', started = false;
      o.band.hi.forEach((v, i) => { if (v != null) { d += (started ? 'L' : 'M') + X(i) + ' ' + Y(v); started = true; } });
      for (let i = n - 1; i >= 0; i--) { const v = o.band.lo[i]; if (v != null) d += 'L' + X(i) + ' ' + Y(v); }
      mk('path', { d: d + 'Z', fill: o.band.color, opacity: 0.16 }, svg);
    }
    o.series.forEach((s, si) => {
      let d = '', pen = false, last = null;
      s.values.forEach((v, i) => { if (v == null) { pen = false; return; } d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; last = i; });
      if (s.area && d) { const first = s.values.findIndex((v) => v != null); mk('path', { d: d + `L${X(last)} ${Y(lo)}L${X(first)} ${Y(lo)}Z`, fill: s.color, opacity: 0.1 }, svg); }
      const p = mk('path', { d, class: 'ln', stroke: s.color, 'stroke-width': s.width || 2.2, 'stroke-dasharray': s.dash || null }, svg);
      if (!s.dash && n < 400 && d) { try { const L = p.getTotalLength(); p.style.setProperty('--len', L); p.setAttribute('class', 'ln draw'); p.style.strokeDasharray = L; } catch (e) { /* ignore */ } }
      if (s.dots) s.values.forEach((v, i) => { if (v != null) mk('circle', { cx: X(i), cy: Y(v), r: 3, fill: s.color }, svg); });
    });
    (o.marks || []).forEach((m) => {
      mk('circle', { cx: X(m.i), cy: Y(m.y), r: 6.5, fill: 'none', stroke: m.color, 'stroke-width': 2 }, svg);
      mk('circle', { cx: X(m.i), cy: Y(m.y), r: 2.6, fill: m.color }, svg);
    });
    // hover
    const cross = mk('line', { y1: pad.t, y2: H - pad.b, stroke: css('--faint'), opacity: 0 }, svg);
    const hit = mk('rect', { x: pad.l, y: pad.t, width: W - pad.l - pad.r, height: H - pad.t - pad.b, fill: 'transparent' }, svg);
    hit.addEventListener('pointermove', (ev) => {
      const r = svg.getBoundingClientRect(); const px = ev.clientX - r.left;
      let i = Math.round((px - pad.l) / ((W - pad.l - pad.r) / Math.max(1, n - 1))); i = Math.max(0, Math.min(n - 1, i));
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i)); cross.setAttribute('opacity', 0.6);
      let html = `<b>${esc(xf(o.x[i]))}</b>`;
      o.series.forEach((s) => { if (s.values[i] != null && !s.hideTip) html += `<div><span><i style="background:${s.color}"></i>${esc(s.name)}</span><span>${(o.tipFmt || yf)(s.values[i])}</span></div>`; });
      if (o.band && o.band.hi[i] != null) html += `<div><span>Range</span><span>${(o.tipFmt || yf)(o.band.lo[i])} - ${(o.tipFmt || yf)(o.band.hi[i])}</span></div>`;
      (o.marks || []).forEach((m) => { if (m.i === i && m.label) html += `<div><span style="color:#FBBF24">${esc(m.label)}</span></div>`; });
      showTip(html, ev.clientX, ev.clientY);
    });
    hit.addEventListener('pointerleave', () => { cross.setAttribute('opacity', 0); hideTip(); });
  }

  // ---- horizontal bars (signed)
  function bars(host, o) {
    const rowH = o.rowH || 28, data = o.data, pad = { l: o.labelW || Math.min(190, Math.max(90, (host.clientWidth || 600) * 0.34)), r: 70, t: 4, b: 4 };
    const H = data.length * rowH + pad.t + pad.b;
    const { W, svg } = setup(host, H, pad);
    const vals = data.map((d) => d.value);
    let mn = Math.min(0, ...vals), mx = Math.max(0, ...vals); if (mx === mn) mx = mn + 1;
    const lo = pad.l + (mn < 0 ? 58 : 0);
    const X = (v) => lo + (v - mn) / (mx - mn) * (W - lo - pad.r), x0 = X(0);
    const fm = o.fmt || F.moneyShort;
    if (mn < 0) mk('line', { x1: x0, x2: x0, y1: 0, y2: H, class: 'axis-l' }, svg);
    data.forEach((d, i) => {
      const y = pad.t + i * rowH, c = d.color || (d.value < 0 ? css('--bad') : (o.color || css('--good')));
      const t = mk('text', { x: pad.l - 10, y: y + rowH / 2 + 4, 'text-anchor': 'end' }, svg);
      const lab = String(d.label); t.textContent = lab.length > 26 ? lab.slice(0, 25) + '…' : lab;
      const x1 = Math.min(x0, X(d.value)), w = Math.max(2, Math.abs(X(d.value) - x0));
      const r = mk('rect', { x: x1, y: y + 5, width: w, height: rowH - 10, rx: 4, fill: c, class: 'grow', opacity: 0.92 }, svg);
      r.style.transformOrigin = (d.value < 0 ? x0 + 'px' : x1 + 'px') + ' center'; delay(r, i, 22);
      const vt = mk('text', { x: d.value < 0 ? x1 - 6 : x1 + w + 6, y: y + rowH / 2 + 4, 'text-anchor': d.value < 0 ? 'end' : 'start', style: 'font-weight:650;fill:' + css('--ink') }, svg);
      vt.textContent = fm(d.value);
      const hit = mk('rect', { x: 0, y, width: W, height: rowH, fill: 'transparent' }, svg);
      hit.addEventListener('pointermove', (ev) => showTip(d.tip || `<b>${esc(d.label)}</b><div><span>Value</span><span>${fm(d.value)}</span></div>`, ev.clientX, ev.clientY));
      hit.addEventListener('pointerleave', hideTip);
    });
  }

  // ---- vertical columns
  function columns(host, o) {
    const H = o.height || 220, pad = { l: 52, r: 10, t: 12, b: 30 };
    const { W, svg } = setup(host, H, pad);
    const d = o.data, n = d.length, yf = o.yFmt || F.short;
    const vals = d.map((x) => x.value);
    const nt = niceTicks(Math.min(0, ...vals, o.base != null ? o.base : 0), Math.max(...vals, o.base != null ? o.base : 0), 4);
    const Y = (v) => pad.t + (1 - (v - nt.lo) / (nt.hi - nt.lo || 1)) * (H - pad.t - pad.b);
    nt.ticks.forEach((t) => { mk('line', { x1: pad.l, x2: W - pad.r, y1: Y(t), y2: Y(t), class: t === 0 ? 'axis-l' : 'grid-l' }, svg); const tx = mk('text', { x: pad.l - 8, y: Y(t) + 4, 'text-anchor': 'end' }, svg); tx.textContent = yf(t); });
    const bw = (W - pad.l - pad.r) / n, k = Math.max(1, Math.ceil(n / Math.max(3, Math.floor((W - pad.l) / 46))));
    d.forEach((x, i) => {
      const c = x.color || css('--accent'), y1 = Y(Math.max(0, x.value)), y2 = Y(Math.min(0, x.value));
      const r = mk('rect', { x: pad.l + i * bw + bw * 0.14, y: y1, width: bw * 0.72, height: Math.max(1.5, y2 - y1), rx: 3, fill: c, class: 'rise', opacity: 0.92 }, svg); delay(r, i, 15);
      if (i % k === 0) { const t = mk('text', { x: pad.l + i * bw + bw / 2, y: H - 10, 'text-anchor': 'middle' }, svg); t.textContent = x.label; }
      const hit = mk('rect', { x: pad.l + i * bw, y: pad.t, width: bw, height: H - pad.t - pad.b, fill: 'transparent' }, svg);
      hit.addEventListener('pointermove', (ev) => showTip(x.tip || `<b>${esc(x.label)}</b><div><span>Value</span><span>${yf(x.value)}</span></div>`, ev.clientX, ev.clientY));
      hit.addEventListener('pointerleave', hideTip);
    });
    if (o.base != null) { mk('line', { x1: pad.l, x2: W - pad.r, y1: Y(o.base), y2: Y(o.base), stroke: css('--ink'), 'stroke-dasharray': '4 4', opacity: 0.6 }, svg); }
  }

  // ---- heatmap
  function heat(host, o) {
    const rows = o.rows, cols = o.cols, cw = Math.max(70, ((host.clientWidth || 600) - 120) / cols.length), ch = 44, pad = { l: 110, t: 28 };
    const H = pad.t + rows.length * ch + 4;
    const { W, svg } = setup(host, H, pad);
    const flat = o.values.flat().filter((v) => v != null), mxa = Math.max(...flat.map(Math.abs), 1e-9);
    cols.forEach((c, j) => { const t = mk('text', { x: pad.l + j * cw + cw / 2, y: 16, 'text-anchor': 'middle', style: 'font-weight:650' }, svg); t.textContent = c; });
    rows.forEach((r, i) => {
      const t = mk('text', { x: pad.l - 10, y: pad.t + i * ch + ch / 2 + 4, 'text-anchor': 'end', style: 'font-weight:650' }, svg); t.textContent = r;
      cols.forEach((c, j) => {
        const v = o.values[i][j]; if (v == null) return;
        const a = 0.12 + 0.78 * Math.abs(v) / mxa, col = v < 0 ? css('--bad') : css('--good');
        const g = mk('g', {}, svg);
        mk('rect', { x: pad.l + j * cw + 2, y: pad.t + i * ch + 2, width: cw - 4, height: ch - 4, rx: 9, fill: col, opacity: a }, g);
        const tx = mk('text', { x: pad.l + j * cw + cw / 2, y: pad.t + i * ch + ch / 2 + 4, 'text-anchor': 'middle', style: 'font-weight:700;fill:' + css('--ink') }, g); tx.textContent = (o.fmt || F.pct)(v);
        const hit = mk('rect', { x: pad.l + j * cw, y: pad.t + i * ch, width: cw, height: ch, fill: 'transparent' }, g);
        hit.addEventListener('pointermove', (ev) => showTip(o.tip ? o.tip(i, j) : `<b>${esc(r)} / ${esc(c)}</b>`, ev.clientX, ev.clientY));
        hit.addEventListener('pointerleave', hideTip);
      });
    });
  }

  // ---- scatter
  function scatter(host, o) {
    const H = o.height || 340, pad = { l: 30, r: 14, t: 10, b: 30 };
    const { W, svg } = setup(host, H, pad);
    const xs = o.points.map((p) => p.x), ys = o.points.map((p) => p.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const X = (v) => pad.l + (v - x0) / (x1 - x0 || 1) * (W - pad.l - pad.r), Y = (v) => pad.t + (1 - (v - y0) / (y1 - y0 || 1)) * (H - pad.t - pad.b);
    mk('rect', { x: pad.l, y: pad.t, width: W - pad.l - pad.r, height: H - pad.t - pad.b, fill: 'none', stroke: css('--line') }, svg);
    const pal = PAL();
    const xl = mk('text', { x: W / 2, y: H - 8, 'text-anchor': 'middle' }, svg); xl.textContent = o.xLabel || '';
    const yl = mk('text', { x: 10, y: H / 2, 'text-anchor': 'middle', transform: `rotate(-90 10 ${H / 2})` }, svg); yl.textContent = o.yLabel || '';
    o.points.forEach((p, i) => {
      const c = mk('circle', { cx: X(p.x), cy: Y(p.y), r: 3.4, fill: pal[p.c % pal.length], opacity: 0.68 }, svg);
      c.addEventListener('pointermove', (ev) => { c.setAttribute('r', 6); showTip(`<b>${esc(o.names[p.c] || 'Segment ' + p.c)}</b>`, ev.clientX, ev.clientY); });
      c.addEventListener('pointerleave', () => { c.setAttribute('r', 3.4); hideTip(); });
    });
  }

  // ---- waterfall (Growth Truth Meter)
  function waterfall(host, steps, o = {}) {
    const rowH = 46, pad = { l: 176, r: 64, t: 6, b: 6 }, H = steps.length * rowH + pad.t + pad.b;
    host.innerHTML = '';
    const W = Math.max(280, host.clientWidth || 500);
    const svg = mk('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'wf' }, host);
    const pts = steps.flatMap((s) => [s.from, s.to]).concat([0]);
    let mn = Math.min(...pts), mx = Math.max(...pts); const sp = (mx - mn) || 0.1; mn -= sp * 0.06; mx += sp * 0.06;
    const lo = pad.l + 64;
    const X = (v) => lo + (v - mn) / (mx - mn) * (W - lo - pad.r);
    mk('line', { x1: X(0), x2: X(0), y1: 0, y2: H, class: 'axis' }, svg);
    steps.forEach((s, i) => {
      const y = pad.t + i * rowH, a = Math.min(X(s.from), X(s.to)), w = Math.max(3, Math.abs(X(s.to) - X(s.from)));
      const col = s.kind === 'total' ? '#7C9BFF' : s.kind === 'final' ? (s.to >= 0 ? '#34D399' : '#F87171') : (s.to - s.from >= 0 ? '#5EEAD4' : '#FBBF24');
      const t = mk('text', { x: pad.l - 12, y: y + rowH / 2 + 4, 'text-anchor': 'end' }, svg); t.textContent = s.label;
      if (i > 0 && steps[i - 1].kind !== 'final') mk('line', { x1: X(s.from), x2: X(s.from), y1: y - 6, y2: y + 8, stroke: 'rgba(255,255,255,.3)', 'stroke-dasharray': '2 3' }, svg);
      const r = mk('rect', { x: a, y: y + 9, width: w, height: rowH - 18, rx: 7, fill: col, class: 'grow' }, svg); r.style.transformOrigin = X(s.from) + 'px center'; r.style.animationDelay = (i * 140) + 'ms';
      const val = s.kind === 'delta' ? (s.to - s.from) : s.to;
      const lt = mk('text', { x: s.to >= s.from ? a + w + 8 : a - 8, y: y + rowH / 2 + 4, 'text-anchor': s.to >= s.from ? 'start' : 'end', class: 'lbl' }, svg);
      lt.textContent = s.kind === 'delta' ? F.pts(val) : F.spct(val);
    });
  }

  window.C = { F, line, bars, columns, heat, scatter, waterfall, showTip, hideTip, esc, css, PAL };
})();
