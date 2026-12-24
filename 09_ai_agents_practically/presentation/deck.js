/* Lesson deck — a small, dependency-free slide engine (copied from 02_MCP/v2).
 *
 * Slides are <section class="slide">. Anything inside a slide with
 * data-step="k" gets the class `on` once step >= k ("k-m" = only steps k..m),
 * and `now` while step == k. Plain `.f` fragments are numbered 1..n in order.
 * → / Space / PageDown advance a step, then the slide. ← goes back.
 */
(function () {
  'use strict';

  const W = 1600, H = 900;
  const DECK = document.body.dataset.deck || 'Deck';   // label in the footer and the presenter window
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

  const stage = $('.stage');
  const slides = $$('.slide', stage);
  let cur = 0, step = 0;

  /* ---------------------------------------------------------------- highlighter */
  const IDENT = ['', /[A-Za-z_][\w]*/y];
  const LANGS = {
    py: [
      ['c', /#[^\n]*/y],
      ['s', /[rbfuRBFU]{0,2}(?:"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')/y],
      ['d', /@[\w.]+/y],
      ['k', /\b(?:def|async|await|return|import|from|class|if|elif|else|raise|with|as|for|in|not|is|None|True|False|try|except|finally|pass|lambda|global|and|or|yield|while|del)\b/y],
      ['n', /\b\d[\d_]*(?:\.\d+)?\b/y],
      ['f', /\b[A-Za-z_]\w*(?=\()/y],
      IDENT,
    ],
    json: [
      ['c', /\/\/[^\n]*/y],
      ['key', /"(?:\\.|[^"\\])*"(?=\s*:)/y],
      ['s', /"(?:\\.|[^"\\])*"/y],
      ['b', /\b(?:true|false|null)\b/y],
      ['n', /-?\b\d+(?:\.\d+)?\b/y],
      ['c', /…/y],
    ],
    http: [
      ['k', /^(?:POST|GET|DELETE|HTTP\/1\.1|HTTP\/2)\b/my],
      ['h', /^[A-Za-z][\w-]*(?=:)/my],
      ['c', /#[^\n]*/y],
    ],
    bash: [
      ['c', /#[^\n]*/y],
      ['p', /^\$/my],
      ['s', /"(?:\\.|[^"\\])*"|'[^'\n]*'/y],
      ['k', /\b(?:cd|uv|python3?|npx|curl|export)\b/y],
      ['n', /--?[a-z][\w-]*/y],
    ],
    toml: [
      ['c', /#[^\n]*/y],
      ['d', /^\[[^\]\n]+\]/my],
      ['key', /^[\w.-]+(?=\s*=)/my],
      ['s', /"(?:\\.|[^"\\])*"/y],
      ['n', /\b\d+(?:\.\d+)*\b/y],
    ],
    yaml: [
      ['c', /#[^\n]*/y],
      ['key', /^[ \t]*(?:- )?[\w.-]+(?=:)/my],
      ['s', /"(?:\\.|[^"\\\n])*"/y],
      ['n', /\b\d+(?:Mi|Gi|m)?\b/y],
    ],
    docker: [
      ['c', /#[^\n]*/y],
      ['k', /^(?:FROM|WORKDIR|ENV|COPY|RUN|USER|CMD|ENTRYPOINT|ARG|EXPOSE)\b/my],
      ['s', /"(?:\\.|[^"\\\n])*"/y],
      ['n', /--?[a-z][\w-]*/y],
    ],
    text: [
      ['err', /\b(?:ERROR|Error|MCPError|refused|✗|ValueError|ModuleNotFoundError|has expired[^\n]*)/y],
      ['ok', /✓|✅/y],
      ['c', /#[^\n]*/y],
    ],
  };

  function tokenize(src, rules) {
    const out = [];
    let i = 0, plain = '';
    const flush = () => { if (plain) { out.push(['', plain]); plain = ''; } };
    while (i < src.length) {
      let hit = null;
      for (const [cls, re] of rules) {
        re.lastIndex = i;
        const m = re.exec(src);
        if (m && m.index === i && m[0].length) { hit = [cls, m[0]]; break; }
      }
      if (hit) { flush(); out.push(hit); i += hit[1].length; }
      else { plain += src[i]; i++; }
    }
    flush();
    return out;
  }

  function parseLines(spec) {               // "3,5-7" -> Set{3,5,6,7}
    const s = new Set();
    String(spec || '').split(/[\s,]+/).filter(Boolean).forEach((p) => {
      const [a, b] = p.split('-').map(Number);
      for (let k = a; k <= (b || a); k++) s.add(k);
    });
    return s;
  }

  function highlight(pre) {
    const codeEl = pre.querySelector('code') || pre;
    let src = codeEl.textContent.replace(/^\n/, '').replace(/\s+$/, '');
    const rules = LANGS[pre.dataset.lang] || LANGS.text;
    const toks = tokenize(src, rules);
    const lines = [[]];
    for (const [cls, text] of toks) {
      text.split('\n').forEach((part, k) => {
        if (k > 0) lines.push([]);
        if (part) lines[lines.length - 1].push(cls ? `<span class="tk-${cls}">${esc(part)}</span>` : esc(part));
      });
    }
    const hl = parseLines(pre.dataset.hl);
    const stepMap = {};                     // data-lines="3-7@1-1 9@2"
    String(pre.dataset.lines || '').split(/\s+/).filter(Boolean).forEach((spec) => {
      const [ls, range] = spec.split('@');
      parseLines(ls).forEach((n) => { stepMap[n] = stepMap[n] ? stepMap[n] + '|' + range : range; });
    });
    codeEl.innerHTML = lines.map((parts, k) => {
      const n = k + 1;
      const cls = 'ln' + (hl.has(n) ? ' hl' : '');
      const st = stepMap[n] ? ` data-step="${stepMap[n]}"` : '';
      return `<span class="${cls}"${st}>${parts.join('') || ' '}</span>`;
    }).join('');
  }

  $$('pre.code').forEach(highlight);

  /* ---------------------------------------------------------------- widgets */
  const W_ = window.DeckWidgets || {};
  $$('[data-widget]').forEach((el) => {
    const fn = W_[el.dataset.widget];
    if (fn) { try { fn(el); } catch (e) { console.error('widget', el.dataset.widget, e); } }
  });

  /* ---------------------------------------------------------------- steps */
  // "2" -> on from step 2; "2-3" -> steps 2..3; "1-1|4" -> step 1, and again from 4
  function parseRanges(v) {
    return String(v).split('|').map((part) => {
      const m = part.trim().match(/^(\d+)(?:-(\d+))?$/);
      if (!m) return [0, Infinity];
      return [Number(m[1]), m[2] !== undefined ? Number(m[2]) : Infinity];
    });
  }

  slides.forEach((s, i) => {
    let n = 0;
    $$('.f:not([data-step])', s).forEach((el) => { el.dataset.step = String(++n); });
    s._steps = $$('[data-step]', s).map((el) => ({ el, rs: parseRanges(el.dataset.step) }));
    s._max = s._steps.reduce((m, o) => o.rs.reduce((mm, r) => Math.max(mm, r[0], r[1] === Infinity ? 0 : r[1]), m), 0);
    if (s.dataset.steps) s._max = Math.max(s._max, Number(s.dataset.steps));
    s._index = i;
    s._title = s.dataset.title || ($('.title', s) || $('h2', s) || { textContent: 'Slide ' + (i + 1) }).textContent.trim();
  });

  // sections: a divider starts one; data-min is its time budget
  const sections = [];
  slides.forEach((s) => {
    if (s.classList.contains('divider') || !sections.length) {
      sections.push({ name: s.dataset.section || s._title, min: Number(s.dataset.min || 0), start: 0, slides: [] });
    }
    const sec = sections[sections.length - 1];
    sec.slides.push(s);
    s._section = sec;
  });
  let acc = 0;
  sections.forEach((sec) => { sec.start = acc; acc += sec.min; });

  function applyStep(s, k) {
    s._steps.forEach(({ el, rs }) => {
      el.classList.toggle('on', rs.some((r) => k >= r[0] && k <= r[1]));
      el.classList.toggle('now', rs.some((r) => k === r[0]));
    });
    s.dataset.cur = String(k);
    const hook = s.dataset.onstep;
    if (hook && W_[hook]) { try { W_[hook](s, k); } catch (e) { console.error(e); } }
    renderChrome();
  }

  /* ---------------------------------------------------------------- chrome */
  const chrome = document.createElement('div');
  chrome.className = 'chrome';
  stage.appendChild(chrome);
  const progress = document.createElement('div');
  progress.className = 'progress';
  document.body.appendChild(progress);

  function renderChrome() {
    const s = slides[cur];
    let dots = '';
    if (s._max > 0) {
      dots = '<span class="dots">' + Array.from({ length: s._max + 1 }, (_, k) => `<i class="${k <= step ? 'done' : ''}"></i>`).join('') + '</span>';
    }
    chrome.classList.toggle('dark', s.classList.contains('demo'));
    chrome.innerHTML = `<span>${esc(DECK)} · ${esc(s._section.name)}</span><span>${dots}${cur + 1} / ${slides.length}</span>`;
    chrome.style.display = s.classList.contains('cover') ? 'none' : '';
    progress.style.width = ((cur + (s._max ? step / (s._max + 1) : 0)) / (slides.length - 1) * 100).toFixed(2) + '%';
    renderNotes();
    syncPresenter();
  }

  /* ---------------------------------------------------------------- navigation */
  function go(i, k = 0) {
    i = clamp(i, 0, slides.length - 1);
    const changed = i !== cur;
    slides.forEach((s, j) => {
      s.classList.toggle('active', j === i);
      s.classList.toggle('past', j < i);
    });
    cur = i;
    step = clamp(k, 0, slides[i]._max);
    applyStep(slides[i], step);
    if (changed || !go._booted) {
      const hook = slides[i].dataset.onenter;
      if (hook && W_[hook]) { try { W_[hook](slides[i]); } catch (e) { console.error(e); } }
    }
    go._booted = true;
    try { history.replaceState(null, '', '#' + (i + 1)); } catch (e) { /* file:// in some browsers */ }
  }
  function next() {
    const s = slides[cur];
    if (step < s._max) { step++; applyStep(s, step); }
    else if (cur < slides.length - 1) go(cur + 1, 0);
  }
  function prev() {
    if (step > 0) { step--; applyStep(slides[cur], step); }
    else if (cur > 0) go(cur - 1, slides[cur - 1]._max);
  }
  function setStep(k) { step = clamp(k, 0, slides[cur]._max); applyStep(slides[cur], step); }

  window.Deck = { go, next, prev, setStep, get index() { return cur; }, get step() { return step; } };

  /* ---------------------------------------------------------------- scale */
  function fit() {
    const sc = Math.min(window.innerWidth / W, window.innerHeight / H);
    stage.style.transform = `translate(-50%, -50%) scale(${sc})`;
  }
  window.addEventListener('resize', fit);
  fit();

  /* ---------------------------------------------------------------- overlays */
  function mk(cls, html) {
    const d = document.createElement('div');
    d.className = cls;
    if (html) d.innerHTML = html;
    document.body.appendChild(d);
    return d;
  }
  const overview = mk('overlay');
  const help = mk('overlay', `
    <h2>Keys <small>Esc to close</small></h2>
    <div class="help-list">
      <div><kbd>→</kbd><kbd>Space</kbd><kbd>PgDn</kbd></div><div>Next step, then next slide</div>
      <div><kbd>←</kbd><kbd>PgUp</kbd></div><div>Previous step / slide</div>
      <div><kbd>Home</kbd><kbd>End</kbd></div><div>First / last slide</div>
      <div><kbd>12</kbd> <kbd>Enter</kbd></div><div>Jump to slide 12</div>
      <div><kbd>O</kbd></div><div>Overview of all slides</div>
      <div><kbd>N</kbd></div><div>Speaker notes (bottom drawer)</div>
      <div><kbd>P</kbd></div><div>Presenter window: notes, next slide, timer, pace</div>
      <div><kbd>F</kbd></div><div>Fullscreen</div>
      <div><kbd>B</kbd></div><div>Black screen</div>
      <div><kbd>?</kbd></div><div>This help</div>
    </div>`);
  const notesDrawer = mk('notes-drawer');
  const black = mk('black');
  const toastEl = mk('toast');

  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toast._t);
    toast._t = setTimeout(() => toastEl.classList.remove('show'), 1600);
  }
  window.Deck.toast = toast;

  function buildOverview() {
    overview.innerHTML = `<h2>All slides <small>click to jump · Esc to close</small></h2><div class="ov-grid">` +
      sections.map((sec) => `<div class="ov-sec"><h3>${esc(sec.name)}${sec.min ? ' · ' + sec.min + ' min' : ''}</h3>` +
        sec.slides.map((s) => `<a data-go="${s._index}" class="${s._index === cur ? 'cur' : ''}"><span>${s._index + 1}</span>${esc(s._title)}</a>`).join('') +
        `</div>`).join('') + `</div>`;
  }
  overview.addEventListener('click', (e) => {
    const a = e.target.closest('[data-go]');
    if (a) { go(Number(a.dataset.go)); closeAll(); }
  });

  function toggle(el, build) {
    const open = !el.classList.contains('open');
    closeAll();
    if (open) { if (build) build(); el.classList.add('open'); }
  }
  function closeAll() { [overview, help, black].forEach((el) => el.classList.remove('open')); }

  function notesHTML(s) {
    const n = $('.notes', s);
    return n ? n.innerHTML : '<p><i>No notes for this slide.</i></p>';
  }
  function renderNotes() {
    if (!notesDrawer.classList.contains('open')) return;
    const s = slides[cur];
    notesDrawer.innerHTML = `<div class="nh">Notes · slide ${cur + 1} · ${esc(s._title)}${s._max ? ' · step ' + step + '/' + s._max : ''}</div>` + notesHTML(s);
  }

  /* ---------------------------------------------------------------- presenter window */
  let pres = null, t0 = null, paused = 0, pauseAt = null;
  const fmt = (ms) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    return Math.floor(s / 3600) + ':' + String(Math.floor(s / 60) % 60).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  };
  function elapsed() { if (!t0) return 0; return (pauseAt || Date.now()) - t0 - paused; }

  const PRES_HTML = `<!doctype html><html><head><meta charset="utf-8"><title>Presenter · ${esc(DECK)}</title>
<style>
body{margin:0;background:#181919;color:#ECEDEF;font:16px/1.5 'Open Sans',system-ui,sans-serif;display:grid;grid-template-rows:auto 1fr auto;height:100vh}
header{display:flex;gap:24px;align-items:center;padding:14px 24px;background:#0F1015;font-family:'IBM Plex Mono',monospace}
#clock{font-size:34px;font-weight:700;color:#26D9D9}
#pace{font-size:15px;padding:4px 10px;border-radius:6px;background:#2A2B33}
#pace.behind{background:#5A1F1A;color:#FFB4A9}#pace.ahead{background:#173B28;color:#9BE7C4}
button{font:600 14px 'IBM Plex Mono',monospace;background:#2A2B33;color:#fff;border:1px solid #3A3C48;border-radius:8px;padding:7px 12px;cursor:pointer}
main{display:grid;grid-template-columns:2fr 1fr;gap:0;min-height:0}
#cur{padding:22px 28px;overflow:auto;border-right:1px solid #2A2B33}
#cur h1{font:700 24px/1.25 'IBM Plex Mono',monospace;margin:0 0 4px}
.meta{font:500 14px 'IBM Plex Mono',monospace;color:#9AA3AD;margin-bottom:16px}
#notes{font-size:20px;line-height:1.55}#notes ul{padding-left:22px}#notes li{margin:5px 0}#notes b{color:#fff}
#notes code{background:#2A2B33;padding:1px 6px;border-radius:4px;font-size:.88em}
aside{padding:22px 24px;overflow:auto;color:#C9CDD4}
aside h2{font:700 13px 'IBM Plex Mono',monospace;letter-spacing:.1em;text-transform:uppercase;color:#26D9D9;margin:0 0 8px}
#next{font:700 19px/1.3 'IBM Plex Mono',monospace;color:#fff;margin-bottom:22px}
footer{display:flex;gap:10px;padding:10px 24px;background:#0F1015;align-items:center;font:500 13px 'IBM Plex Mono',monospace;color:#9AA3AD}
</style></head><body>
<header><div id="clock">0:00:00</div><button id="startb">Start</button><button id="pauseb">Pause</button><button id="resetb">Reset</button>
<span id="pace"></span><span style="flex:1"></span><span id="pos"></span></header>
<main><section id="cur"><h1 id="ctitle"></h1><div class="meta" id="cmeta"></div><div id="notes"></div></section>
<aside><h2>Next</h2><div id="next"></div><h2>Section</h2><div id="sec"></div></aside></main>
<footer><button id="prevb">← Prev</button><button id="nextb">Next →</button><span>Keys work here too. Close this window to stop.</span></footer>
</body></html>`;

  function openPresenter() {
    try {
      if (!pres || pres.closed) {
        pres = window.open('', 'deck-presenter', 'width=1100,height=760');
        if (!pres) { toast('Pop-up blocked. Use N for the notes drawer.'); return; }
        pres.document.open();
        pres.document.write(PRES_HTML);
        pres.document.close();
        const d = pres.document;
        d.addEventListener('keydown', onKey);
        d.getElementById('prevb').onclick = () => prev();
        d.getElementById('nextb').onclick = () => next();
        d.getElementById('startb').onclick = () => { if (!t0) t0 = Date.now(); if (pauseAt) { paused += Date.now() - pauseAt; pauseAt = null; } tick(); };
        d.getElementById('pauseb').onclick = () => { if (t0 && !pauseAt) pauseAt = Date.now(); tick(); };
        d.getElementById('resetb').onclick = () => { t0 = null; paused = 0; pauseAt = null; tick(); };
        if (!openPresenter._iv) openPresenter._iv = setInterval(tick, 1000);
      }
      pres.focus();
      syncPresenter();
    } catch (e) {
      console.error(e);
      toast('Presenter window not available here. Use N.');
    }
  }
  function tick() {
    if (!pres || pres.closed) return;
    try {
      const d = pres.document;
      d.getElementById('clock').textContent = fmt(elapsed());
      const sec = slides[cur]._section;
      const pace = d.getElementById('pace');
      if (t0 && sec.min) {
        const diffMin = Math.round((elapsed() / 60000) - sec.start);
        pace.className = diffMin > 2 ? 'behind' : diffMin < -2 ? 'ahead' : '';
        pace.textContent = 'section planned at ' + sec.start + ' min · ' + (diffMin > 0 ? diffMin + ' min behind' : diffMin < 0 ? (-diffMin) + ' min ahead' : 'on time');
      } else {
        pace.className = '';
        pace.textContent = 'press Start when you begin';
      }
    } catch (e) { /* window closed */ }
  }
  function syncPresenter() {
    if (!pres || pres.closed) return;
    try {
      const d = pres.document;
      const s = slides[cur], nx = slides[cur + 1];
      d.getElementById('ctitle').textContent = s._title;
      d.getElementById('cmeta').textContent = `slide ${cur + 1}/${slides.length}` + (s._max ? ` · step ${step}/${s._max}` : '');
      d.getElementById('notes').innerHTML = notesHTML(s);
      d.getElementById('next').textContent = step < s._max ? '(more steps on this slide)' : (nx ? (cur + 2) + ' · ' + nx._title : '— end —');
      const sec = s._section;
      d.getElementById('sec').textContent = sec.name + (sec.min ? ` · budget ${sec.min} min · planned start ${sec.start} min` : '');
      d.getElementById('pos').textContent = `${cur + 1} / ${slides.length}`;
      tick();
    } catch (e) { /* ignore */ }
  }

  /* ---------------------------------------------------------------- input */
  let numBuf = '';
  function onKey(e) {
    const t = e.target;
    const tag = t && t.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || (t && t.isContentEditable)) {
      if (e.key === 'Escape') t.blur();
      if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
    }
    if (tag === 'BUTTON' && (e.key === ' ' || e.key === 'Enter')) { t.blur(); }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key;
    let handled = true;
    if (/^[0-9]$/.test(k)) { numBuf += k; clearTimeout(onKey._nb); onKey._nb = setTimeout(() => { numBuf = ''; }, 1500); toast('Go to slide ' + numBuf + ' … Enter'); return; }
    switch (k) {
      case 'Enter':
        if (numBuf) { go(Number(numBuf) - 1); numBuf = ''; } else next();
        break;
      case 'ArrowRight': case 'ArrowDown': case 'PageDown': case ' ': next(); break;
      case 'ArrowLeft': case 'ArrowUp': case 'PageUp': case 'Backspace': prev(); break;
      case 'Home': go(0); break;
      case 'End': go(slides.length - 1, slides[slides.length - 1]._max); break;
      case 'o': case 'O': case 'g': case 'G': toggle(overview, buildOverview); break;
      case '?': case 'h': case 'H': toggle(help); break;
      case 'n': case 'N':
        notesDrawer.classList.toggle('open'); renderNotes(); break;
      case 'p': case 'P': openPresenter(); break;
      case 'f': case 'F':
        if (!document.fullscreenElement) document.documentElement.requestFullscreen && document.documentElement.requestFullscreen().catch(() => {});
        else document.exitFullscreen && document.exitFullscreen();
        break;
      case 'b': case 'B': case '.': toggle(black); break;
      case 'Escape': closeAll(); notesDrawer.classList.remove('open'); break;
      default: handled = false;
    }
    if (handled) e.preventDefault();
  }
  document.addEventListener('keydown', onKey);

  // blur buttons and sliders after use, so Space / arrows drive the deck again
  document.addEventListener('pointerup', (e) => {
    const el = e.target.closest('button, input[type=range]');
    if (el) setTimeout(() => el.blur(), 0);
  });

  // tabs / segmented controls that jump to a step
  stage.addEventListener('click', (e) => {
    const b = e.target.closest('[data-goto]');
    if (b) { setStep(Number(b.dataset.goto)); return; }
    const c = e.target.closest('.cmd');
    if (c) {
      const txt = c.textContent.trim();
      (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(
        () => toast('Copied: ' + (txt.length > 60 ? txt.slice(0, 57) + '…' : txt)),
        () => toast('Copy not allowed here'));
    }
  });

  // touch swipe
  let tx = null;
  document.addEventListener('touchstart', (e) => { tx = e.touches[0].clientX; }, { passive: true });
  document.addEventListener('touchend', (e) => {
    if (tx === null) return;
    const dx = e.changedTouches[0].clientX - tx;
    if (Math.abs(dx) > 50) (dx < 0 ? next : prev)();
    tx = null;
  });

  /* ---------------------------------------------------------------- layout audit
   * index.html?audit puts every slide on its last step, measures it at scale 1
   * and writes anything that leaves the safe area into <pre id="audit">. */
  function freeze() {
    const st = document.createElement('style');
    st.textContent = '*,*::before,*::after{transition:none!important;animation:none!important}';
    document.head.appendChild(st);
    $$('svg').forEach((svg) => { try { svg.pauseAnimations(); } catch (e) { /* not an SVG root */ } });
  }
  function runAudit() {
    stage.style.transform = 'translate(-50%, -50%) scale(1)';
    const out = [];
    slides.forEach((s, i) => {
      go(i, s._max);
      const sr = s.getBoundingClientRect();
      const flagged = new Set();
      const issues = [];
      $$('*', s).forEach((el) => {
        if (el.closest('.notes')) return;
        if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') return;
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return;
        const r = el.getBoundingClientRect();
        if (!r.width && !r.height) return;
        const L = r.left - sr.left, R = r.right - sr.left, B = r.bottom - sr.top, T = r.top - sr.top;
        if (R > 1532 || L < 60 || B > 852 || T < 30) {
          let p = el.parentElement, nested = false;
          while (p && p !== s) { if (flagged.has(p)) { nested = true; break; } p = p.parentElement; }
          flagged.add(el);
          if (!nested) issues.push({ el: el.tagName.toLowerCase() + '.' + String(el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className).trim().replace(/\s+/g, '.'), box: [Math.round(L), Math.round(T), Math.round(R), Math.round(B)], text: (el.textContent || '').trim().slice(0, 50) });
        }
      });
      $$('pre', s).forEach((p) => {
        if (p.scrollWidth > p.clientWidth + 2) issues.push({ el: 'pre (clipped line)', over: p.scrollWidth - p.clientWidth, text: p.textContent.trim().slice(0, 50) });
      });
      if (s.scrollHeight > s.clientHeight + 2) issues.push({ el: 'slide (vertical overflow)', over: s.scrollHeight - s.clientHeight });
      if (issues.length) out.push({ slide: i + 1, title: s._title, issues });
    });
    const pre = document.createElement('pre');
    pre.id = 'audit';
    pre.textContent = JSON.stringify({ slides: slides.length, problems: out });
    document.body.appendChild(pre);
  }

  /* ---------------------------------------------------------------- boot */
  const fromHash = parseInt((location.hash || '').replace(/[^0-9]/g, ''), 10);
  const startAt = Number.isFinite(fromHash) ? fromHash - 1 : 0;
  const q = location.search;
  if (/[?&](audit|shot)\b/.test(q)) freeze();          // static render for checks and screenshots
  const finalStep = /[?&](final|shot)\b/.test(q);
  go(startAt, finalStep ? slides[clamp(startAt, 0, slides.length - 1)]._max : 0);
  if (/[?&]audit\b/.test(q)) runAudit();
})();
