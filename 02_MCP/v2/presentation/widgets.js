/* Slide-specific widgets. deck.js calls DeckWidgets[name](el) for every
 * [data-widget="name"] before it collects the steps, so widgets may emit
 * elements with data-step="k" and the engine animates them like hand-written ones.
 * Functions named in data-onstep / data-onenter get (slide, step) / (slide).
 */
window.DeckWidgets = (function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  function s(tag, attrs, parent, text) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (text !== undefined) el.textContent = text;
    if (parent) parent.appendChild(el);
    return el;
  }
  function h(tag, cls, html) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (html !== undefined) el.innerHTML = html;
    return el;
  }

  /* ------------------------------------------------------------ N × M diagram */
  function nxm(el) {
    // left side: own agents [framework, language] and AI apps that run an agent inside
    const apps = [
      ['Agent 1', ['LangChain', 'JavaScript / TypeScript']],
      ['Agent 2', ['Google ADK', 'Python']],
      ['Agent 3', ['Microsoft Agent Framework', 'C#']],
      ['Claude Desktop', [null, 'AI app']],
      ['ChatGPT', [null, 'AI app']],
    ];
    const tools = ['GitHub', 'Postgres', 'Slack', 'Browser', 'Filesystem'];
    const Wd = 1424, Hd = 520, bw = 300, bh = 76;
    const svg = s('svg', { viewBox: `0 0 ${Wd} ${Hd}`, width: '100%', height: Hd });
    const ay = apps.map((_, i) => 50 + i * 105);
    const ty = tools.map((_, i) => 50 + i * 105);
    const ax = 40, tx = Wd - 40 - bw, hx = Wd / 2, hy = 260;

    // step 0 only: every app wired to every tool
    const mesh = s('g', { class: 'svg-f', 'data-step': '0-0' }, svg);
    ay.forEach((y1) => ty.forEach((y2) => {
      s('path', { class: 'dg-line o', d: `M${ax + bw},${y1} C${hx},${y1} ${hx},${y2} ${tx},${y2}`, 'stroke-width': 1.6, opacity: .75 }, mesh);
    }));
    s('rect', { x: hx - 190, y: hy - 40, width: 380, height: 80, rx: 14, fill: '#fff', stroke: '#F0603C', 'stroke-width': 2 }, mesh);
    s('text', { x: hx, y: hy - 4, 'text-anchor': 'middle', class: 'dg-t l', fill: '#B9401F' }, mesh, '5 × 5 = 25');
    s('text', { x: hx, y: hy + 24, 'text-anchor': 'middle', class: 'dg-t s' }, mesh, 'custom integrations');

    // step 1: one protocol in the middle
    const hub = s('g', { class: 'svg-f', 'data-step': '1' }, svg);
    ay.forEach((y) => {
      const d = `M${ax + bw},${y} L${hx - 80},${hy}`;
      s('path', { class: 'dg-line a', d }, hub);
      const c = s('circle', { r: 5, class: 'dot-a' }, hub);
      s('animateMotion', { dur: '1.8s', repeatCount: 'indefinite', path: d, begin: '-' + (Math.random() * 1.8).toFixed(2) + 's' }, c);
    });
    ty.forEach((y) => {
      const d = `M${hx + 80},${hy} L${tx},${y}`;
      s('path', { class: 'dg-line a', d }, hub);
      const c = s('circle', { r: 5, class: 'dot-a' }, hub);
      s('animateMotion', { dur: '1.8s', repeatCount: 'indefinite', path: d, begin: '-' + (Math.random() * 1.8).toFixed(2) + 's' }, c);
    });
    s('circle', { cx: hx, cy: hy, r: 80, fill: 'none', stroke: '#5B4FE0', 'stroke-width': 3, class: 'hub-ring' }, hub);
    s('circle', { cx: hx, cy: hy, r: 80, fill: '#5B4FE0' }, hub);
    s('text', { x: hx, y: hy + 4, 'text-anchor': 'middle', class: 'dg-t l w', style: 'font-size:34px' }, hub, 'MCP');
    s('text', { x: hx, y: hy + 30, 'text-anchor': 'middle', class: 'dg-t s', fill: '#fff', style: 'fill:#E9E7FC' }, hub, 'one protocol');
    s('text', { x: hx, y: hy + 140, 'text-anchor': 'middle', class: 'dg-t l a' }, hub, '5 + 5 = 10 connections');

    // nodes on top
    // badge = pill under the name: framework in accent, language / kind in grey
    // (mono font: 0.6em per char → width without measuring the DOM)
    const bfs = 12, bpad = 9, bgap = 8, bht = 24;
    const bwidth = (t) => t.length * bfs * 0.6 + bpad * 2;
    const badges = (cx, y, [fw, lang]) => {
      const list = [fw && [fw, true], lang && [lang, false]].filter(Boolean);
      const total = list.reduce((w, [t]) => w + bwidth(t), 0) + bgap * (list.length - 1);
      let bx = cx - total / 2;
      list.forEach(([t, acc]) => {
        const w = bwidth(t);
        s('rect', { x: bx, y, width: w, height: bht, rx: bht / 2, class: 'dg-box' + (acc ? ' soft' : ''), 'stroke-width': 1 }, svg);
        s('text', { x: bx + w / 2, y: y + 16, 'text-anchor': 'middle', class: 'dg-t s' + (acc ? ' a' : ''), style: `font-size:${bfs}px` }, svg, t);
        bx += w + bgap;
      });
    };
    const node = (x, y, label, tags) => {
      const h = tags ? bh : 58;
      s('rect', { x, y: y - h / 2, width: bw, height: h, rx: 12, class: 'dg-box' }, svg);
      s('text', { x: x + bw / 2, y: tags ? y - 10 : y + 6, 'text-anchor': 'middle', class: 'dg-t' }, svg, label);
      if (tags) badges(x + bw / 2, y + 2, tags);
    };
    apps.forEach(([a, tags], i) => node(ax, ay[i], a, tags));
    tools.forEach((t, i) => node(tx, ty[i], t));
    s('text', { x: ax + bw / 2, y: 0, 'text-anchor': 'middle', class: 'dg-t s' }, svg, 'AGENTS & AI APPS');
    s('text', { x: tx + bw / 2, y: 0, 'text-anchor': 'middle', class: 'dg-t s' }, svg, 'TOOLS & DATA');
    el.appendChild(svg);
  }

  /* ------------------------------------------------------------ N × M slider */
  function slider(el) {
    el.innerHTML = `
      <div class="grid2" style="gap:40px;align-items:start">
        <div class="col">
          <label class="sl"><span>Agents &amp; AI apps</span><input type="range" min="1" max="30" value="8" data-k="n"><b data-o="n">8</b></label>
          <label class="sl"><span>Tools &amp; data sources</span><input type="range" min="1" max="60" value="25" data-k="m"><b data-o="m">25</b></label>
          <p class="small" style="margin-top:6px">Drag the sliders. Try a mid-size company: 10 apps, 50 internal systems.</p>
        </div>
        <div class="col">
          <div class="cmp">
            <div class="cmp-h"><span>Without MCP · N × M</span><b data-o="nm" class="bad-t">200</b></div>
            <div class="cmp-tr"><div data-b="nm" class="o"></div></div>
          </div>
          <div class="cmp">
            <div class="cmp-h"><span>With MCP · N + M</span><b data-o="np" class="acc-t">33</b></div>
            <div class="cmp-tr"><div data-b="np"></div></div>
          </div>
          <div class="ratio"><b data-o="r">6×</b> fewer integrations to build, test and keep alive</div>
        </div>
      </div>`;
    const q = (k) => el.querySelector(k);
    function upd() {
      const n = +q('[data-k=n]').value, m = +q('[data-k=m]').value;
      const nm = n * m, np = n + m;
      q('[data-o=n]').textContent = n;
      q('[data-o=m]').textContent = m;
      q('[data-o=nm]').textContent = nm.toLocaleString('en');
      q('[data-o=np]').textContent = np;
      q('[data-o=r]').textContent = (nm / np).toFixed(1).replace(/\.0$/, '') + '×';
      const max = Math.max(nm, 1);
      q('[data-b=nm]').style.width = (nm / max * 100) + '%';
      q('[data-b=np]').style.width = Math.max(np / max * 100, 1.2) + '%';
    }
    el.addEventListener('input', upd);
    upd();
  }

  /* ------------------------------------------------------------ lines-of-code chart */
  const LOC = {
    lessons: ['1.0 hello', '1.2 server', '1.3 tools', '1.4 resources', '1.5 prompts', '1.6 context'],
    server: [[8, 8, 34], [16, 16, 34], [30, 30, 82], [24, 24, 71], [16, 16, 60], [30, 38, 48]],
    client: [[9, 13, 17], [14, 17, 20], [19, 22, 24], [19, 26, 25], [18, 21, 23], [21, 30, 25]],
  };
  const API = [['fast', 'FastMCP'], ['off', 'MCPServer'], ['low', 'low-level Server']];
  function loc(el) {
    const max = 90;
    el.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center">
        <div class="chart-legend">${API.map(([c, n]) => `<span><i class="sw ${c}"></i>${n}</span>`).join('')}</div>
        <div class="seg"><button class="on" data-view="server">Server</button><button data-view="client">Client</button><button data-view="table">Table</button></div>
      </div>
      <div class="plot-wrap">
        <div class="plot">
          ${[0, 20, 40, 60, 80].map((v) => `<div class="grid-line" style="bottom:${v / max * 100}%"></div><div class="tick" style="bottom:${v / max * 100}%;transform:translateY(50%)">${v}</div>`).join('')}
          <div class="groups">${LOC.lessons.map((l, gi) => `<div class="group">${API.map(([c, n], ai) => `<div class="bar ${c}" data-g="${gi}" data-a="${ai}"></div>`).join('')}<div class="glabel">${l}</div></div>`).join('')}</div>
          <div class="tooltip"></div>
        </div>
      </div>
      <div class="loc-table" style="display:none"></div>`;
    const bars = Array.from(el.querySelectorAll('.bar'));
    const tip = el.querySelector('.tooltip');
    const plot = el.querySelector('.plot');
    let view = 'server';
    function draw(animate) {
      const data = LOC[view];
      bars.forEach((b) => {
        const v = data[b.dataset.g][b.dataset.a];
        b.style.height = animate === false ? '0%' : (v / max * 100) + '%';
        b.dataset.v = v;
        b.innerHTML = b.dataset.a === '2' ? `<span class="v">${v}</span>` : '';
      });
    }
    function table() {
      const t = el.querySelector('.loc-table');
      t.innerHTML = `<table class="t compact"><tr><th>Lesson</th>${API.map(([c, n]) => `<th class="${c}">${n}<br>server / client</th>`).join('')}</tr>` +
        LOC.lessons.map((l, i) => `<tr><td>${l}</td>${[0, 1, 2].map((a) => `<td>${LOC.server[i][a]} / ${LOC.client[i][a]}</td>`).join('')}</tr>`).join('') + '</table>';
    }
    el.querySelector('.seg').addEventListener('click', (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      el.querySelectorAll('.seg button').forEach((x) => x.classList.toggle('on', x === b));
      const v = b.dataset.view;
      el.querySelector('.plot-wrap').style.display = v === 'table' ? 'none' : '';
      el.querySelector('.loc-table').style.display = v === 'table' ? '' : 'none';
      if (v === 'table') table(); else { view = v; draw(); }
    });
    plot.addEventListener('mousemove', (e) => {
      const b = e.target.closest('.bar');
      if (!b) { tip.classList.remove('show'); return; }
      const r = plot.getBoundingClientRect(), br = b.getBoundingClientRect();
      const sc = r.width / plot.offsetWidth;
      tip.innerHTML = `<b>${API[b.dataset.a][1]}</b> · ${LOC.lessons[b.dataset.g]}<br>${view}: ${b.dataset.v} lines`;
      tip.style.left = ((br.left + br.width / 2 - r.left) / sc) + 'px';
      tip.style.top = ((br.top - r.top) / sc) + 'px';
      tip.classList.add('show');
    });
    plot.addEventListener('mouseleave', () => tip.classList.remove('show'));
    el._draw = draw;
    draw(false);
  }
  function locEnter(slide) {
    const w = slide.querySelector('[data-widget=loc]');
    if (!w || !w._draw) return;
    w._draw(false);
    requestAnimationFrame(() => requestAnimationFrame(() => w._draw()));
  }

  /* ------------------------------------------------------------ 60-tool grid */
  const DOMAINS = {
    database: ['query', 'insert', 'update', 'delete', 'migrate', 'backup', 'restore', 'vacuum', 'index', 'explain'],
    email: ['send', 'draft', 'search', 'archive', 'label', 'forward', 'reply', 'schedule', 'unsubscribe', 'spam'],
    calendar: ['create_event', 'move_event', 'cancel_event', 'find_slot', 'invite', 'rsvp', 'remind', 'recur', 'share', 'busy'],
    files: ['read', 'write', 'move', 'copy', 'delete', 'search', 'compress', 'extract', 'checksum', 'watch'],
    billing: ['create_invoice', 'void_invoice', 'refund', 'charge', 'subscribe', 'cancel_sub', 'list_plans', 'apply_coupon', 'tax_report', 'dunning'],
    monitoring: ['fire_alert', 'ack_alert', 'silence', 'list_incidents', 'escalate', 'postmortem', 'slo_status', 'trace', 'log_query', 'heartbeat'],
  };
  function toolgrid(el) {
    const rows = Object.entries(DOMAINS).map(([d, verbs]) =>
      `<div class="tg-row"><span class="tg-d">${d}</span>${verbs.map((v) => {
        const n = d + '_' + v;
        const cls = n === 'monitoring_heartbeat' ? ' pin' : n === 'billing_create_invoice' ? ' hit' : '';
        return `<i class="tg-c${cls}" title="${n}"></i>`;
      }).join('')}</div>`).join('');
    el.innerHTML = `<div class="tg-grid" data-step="1">${rows}</div>`;
  }

  /* ------------------------------------------------------------ authorization */
  const ROLES = [
    ['reader', ['read']],
    ['editor', ['read', 'write']],
    ['admin', ['read', 'write', 'admin']],
  ];
  const FAST = [
    ['list_books', [], 'tool'],
    ['add_book', ['write'], 'tool'],
    ['purge_catalogue', ['admin'], 'tool'],
    ['rebuild_index', ['admin', 'write'], 'tool'],
    ['library://secrets', ['admin'], 'resource'],
  ];
  const OFF = [
    ['list_books', []],
    ['add_book', ['write']],
    ['purge_catalogue', ['admin']],
  ];
  function auth(el) {
    el.innerHTML = `
      <div class="roles">${ROLES.map(([r], i) => `<button data-goto="${i}" data-role="${i}">${r}</button>`).join('')}<span class="scopes"></span></div>
      <div class="grid2 mt-m">
        <div class="card fast tight"><div class="kicker fast">FastMCP · per-component auth=</div><div data-p="fast"></div></div>
        <div class="card off tight"><div class="kicker off">MCPServer · checks inside the body</div><div data-p="off"></div></div>
      </div>`;
    authRender(el, 0);
  }
  function authRender(el, k) {
    const [role, scopes] = ROLES[k];
    el.querySelectorAll('[data-role]').forEach((b) => b.classList.toggle('on', Number(b.dataset.role) === k));
    el.querySelector('.scopes').textContent = 'token scopes = ' + JSON.stringify(scopes);
    const has = (need) => need.every((x) => scopes.includes(x));
    const need = (n) => n.length ? 'needs ' + n.join(' + ') : 'any valid token';
    el.querySelector('[data-p=fast]').innerHTML = FAST.map(([n, nd, kind]) => {
      const ok = has(nd);
      return `<div class="authrow ${ok ? '' : 'hidden'}"><div><div class="nm">${n}</div><div class="need">${kind} · ${need(nd)}</div></div>
        <div class="res">${ok ? '<span class="tag ok">listed · call ok</span>' : '<span class="tag grey">not listed · call → not found</span>'}</div></div>`;
    }).join('');
    el.querySelector('[data-p=off]').innerHTML = OFF.map(([n, nd]) => {
      const ok = has(nd);
      return `<div class="authrow"><div><div class="nm">${n}</div><div class="need">tool · ${need(nd)} (hand-written check)</div></div>
        <div class="res">${ok ? '<span class="tag ok">listed · call ok</span>' : `<span class="tag bad">listed · ERROR: missing required scope: ${nd.find((x) => !scopes.includes(x))}</span>`}</div></div>`;
    }).join('') + `<div class="authrow" style="opacity:.0;pointer-events:none"><div><div class="nm">&nbsp;</div><div class="need">&nbsp;</div></div></div>`;
  }
  function authStep(slide, k) {
    const w = slide.querySelector('[data-widget=auth]');
    if (w) authRender(w, Math.min(k, 2));
  }

  /* ------------------------------------------------------------ tasks progress */
  function tasksStep(slide, k) {
    const p = slide.querySelector('[data-pbar]');
    if (p) p.style.width = (Math.min(Math.max(k - 1, 0), 3) / 3 * 100) + '%';
  }

  return { nxm, slider, loc, locEnter, toolgrid, auth, authStep, tasksStep };
})();
