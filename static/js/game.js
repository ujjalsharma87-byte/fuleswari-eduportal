/* Brain Break – animated sliding-tile puzzle for teachers */
(() => {
  'use strict';
  const LEVELS = {
    easy: { n: 3, label: 'Easy', sub: '3 × 3', shuffle: 90 },
    medium: { n: 4, label: 'Medium', sub: '4 × 4', shuffle: 220 },
    hard: { n: 5, label: 'Hard', sub: '5 × 5', shuffle: 450 },
  };
  const DEFAULT_RULES = { easy: { base: 1000, move: 8, sec: 5 }, medium: { base: 3000, move: 6, sec: 4 }, hard: { base: 6000, move: 5, sec: 3 } };
  const PEEK_PENALTY = 10;

  const SCENE = 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400">
    <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6366f1"/><stop offset=".6" stop-color="#c084fc"/><stop offset="1" stop-color="#fbcfe8"/></linearGradient>
    <linearGradient id="hill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#34d399"/><stop offset="1" stop-color="#047857"/></linearGradient></defs>
    <rect width="400" height="400" fill="url(#sky)"/>
    <circle cx="320" cy="80" r="42" fill="#fde047"/><circle cx="320" cy="80" r="58" fill="#fde047" opacity=".25"/>
    <g fill="#fff" opacity=".85"><ellipse cx="80" cy="70" rx="40" ry="14"/><ellipse cx="110" cy="60" rx="28" ry="14"/><ellipse cx="220" cy="120" rx="34" ry="11"/></g>
    <path d="M0 270 Q100 210 200 260 T400 240 V400 H0Z" fill="#10b981" opacity=".7"/>
    <path d="M0 300 Q120 250 230 295 T400 285 V400 H0Z" fill="url(#hill)"/>
    <rect x="120" y="190" width="160" height="110" fill="#fef3c7" stroke="#b45309" stroke-width="3"/>
    <polygon points="110,192 200,135 290,192" fill="#ef4444" stroke="#991b1b" stroke-width="3"/>
    <rect x="182" y="240" width="36" height="60" fill="#92400e"/><circle cx="210" cy="272" r="3" fill="#fde047"/>
    <g fill="#38bdf8" stroke="#0369a1" stroke-width="2"><rect x="138" y="210" width="28" height="24"/><rect x="234" y="210" width="28" height="24"/><rect x="138" y="252" width="28" height="24"/><rect x="234" y="252" width="28" height="24"/></g>
    <circle cx="200" cy="170" r="13" fill="#fff" stroke="#991b1b" stroke-width="3"/><path d="M200 162v8l5 4" stroke="#1e1b4b" stroke-width="2.5" fill="none" stroke-linecap="round"/>
    <line x1="200" y1="135" x2="200" y2="105" stroke="#1e1b4b" stroke-width="3"/><path d="M200 105h26l-6 7 6 7h-26z" fill="#f59e0b"/>
    <g><rect x="52" y="250" width="10" height="40" fill="#78350f"/><circle cx="57" cy="240" r="24" fill="#16a34a"/><circle cx="45" cy="250" r="16" fill="#22c55e"/></g>
    <g><rect x="335" y="245" width="10" height="45" fill="#78350f"/><circle cx="340" cy="232" r="26" fill="#16a34a"/><circle cx="354" cy="245" r="16" fill="#22c55e"/></g>
    <path d="M182 300 L160 400 H240 L218 300Z" fill="#fcd34d" opacity=".8"/>
    <g fill="#f472b6"><circle cx="100" cy="330" r="5"/><circle cx="300" cy="340" r="5"/><circle cx="70" cy="365" r="5"/><circle cx="330" cy="372" r="5"/></g>
    <text x="200" y="384" font-family="Segoe UI,Arial" font-size="18" font-weight="800" text-anchor="middle" fill="#fff">FULESWARI GIRLS’ HS</text></svg>`);

  function mount(el, ctx) {
    const { api, toast, confetti, icon, esc } = ctx;
    const g = {
      diff: localStorage.getItem('pz-diff') || 'easy', picture: localStorage.getItem('pz-pic') === '1',
      board: [], n: 3, moves: 0, start: 0, elapsed: 0, penalty: 0, timer: null, playing: false, won: false,
      rules: DEFAULT_RULES, stats: null, lbTab: null,
    };
    if (!LEVELS[g.diff]) g.diff = 'easy';
    g.lbTab = g.diff;

    el.innerHTML = `<div class="game-layout">
      <div class="card game-stage">
        <div class="game-controls">
          <div class="diff-pills" id="pz-diff">${Object.entries(LEVELS).map(([k, v]) => `<button data-d="${k}">${v.label}<small>${v.sub}</small></button>`).join('')}</div>
          <label class="switch"><input type="checkbox" id="pz-pic" ${g.picture ? 'checked' : ''}><i></i>${icon('image')} Picture mode</label>
        </div>
        <div class="game-hud">
          <div class="hud"><small>Moves</small><b id="pz-moves">0</b></div>
          <div class="hud"><small>Time</small><b id="pz-time">0:00</b></div>
          <div class="hud"><small>Score</small><b id="pz-score">–</b></div>
          <div class="hud"><small>Best</small><b id="pz-best">–</b></div>
        </div>
        <div class="board-wrap"><div class="board" id="pz-board" tabindex="0" aria-label="Sliding puzzle board"><div class="board-inner" id="pz-inner"></div></div></div>
        <div class="game-controls">
          <button class="btn btn-primary" id="pz-new">${icon('refresh')} New game</button>
          <button class="btn btn-ghost" id="pz-peek">${icon('eye')} Peek <small class="muted">(+${PEEK_PENALTY}s)</small></button>
        </div>
        <p class="muted" style="margin:0;font-size:12.5px;text-align:center">Tap a tile next to the gap · swipe on mobile · or use <span class="kbd">←</span> <span class="kbd">↑</span> <span class="kbd">→</span> <span class="kbd">↓</span></p>
      </div>
      <div class="grid" style="align-content:start">
        <div class="card"><div class="card-h"><h3>${icon('info')} How to play</h3></div>
          <ol class="how"><li>Pick a difficulty and press <b>Start</b>.</li><li>Slide tiles into the empty space to put them back in order${g.picture ? '' : ' (1, 2, 3…)'} — or rebuild the picture.</li>
          <li>A green dot means a tile is in its correct place.</li><li>Fewer moves and less time = higher score. Peeking costs ${PEEK_PENALTY} seconds.</li></ol></div>
        <div class="card"><div class="card-h"><h3>${icon('star')} My best scores</h3></div><div class="best-grid" id="pz-mybest"></div></div>
        <div class="card"><div class="card-h"><h3>${icon('trophy')} Staffroom leaderboard</h3></div>
          <div class="tabs" id="pz-lbtabs" style="margin-bottom:12px">${Object.entries(LEVELS).map(([k, v]) => `<button data-d="${k}">${v.label}</button>`).join('')}</div>
          <div id="pz-lb"></div></div>
      </div></div>`;

    const $ = s => el.querySelector(s);
    const board = $('#pz-board'), inner = $('#pz-inner');
    let tiles = [];

    const elapsedSec = () => Math.floor(g.elapsed + (g.playing && g.start ? (Date.now() - g.start) / 1000 : 0)) + g.penalty;
    const fmt = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    const calcScore = (moves, secs) => { const r = g.rules[g.diff]; return Math.round(Math.max(r.base * .1, r.base - moves * r.move - secs * r.sec)); };
    const solved = () => g.board.every((v, i) => (i === g.board.length - 1 ? v === 0 : v === i + 1));

    function bump(id, val) { const b = $(id); b.textContent = val; b.classList.remove('bump'); void b.offsetWidth; b.classList.add('bump'); }
    function hud() {
      $('#pz-moves').textContent = g.moves;
      const s = elapsedSec();
      $('#pz-time').textContent = fmt(s);
      $('#pz-score').textContent = g.playing || g.won ? calcScore(g.moves, s).toLocaleString() : '–';
      const best = g.stats?.personal?.[g.diff]?.best;
      $('#pz-best').textContent = best ? best.toLocaleString() : '–';
    }

    function tileColor(v, N) {
      const t = (v - 1) / Math.max(1, N - 2);
      return `linear-gradient(135deg, hsl(${235 + t * 95} 80% 62%), hsl(${250 + t * 95} 75% 52%))`;
    }

    function build() {
      const n = g.n = LEVELS[g.diff].n, N = n * n;
      const gap = n === 3 ? 10 : n === 4 ? 8 : 6;
      inner.innerHTML = '';
      tiles = [];
      for (let v = 1; v < N; v++) {
        const t = document.createElement('div');
        t.className = 'tile' + (g.picture ? ' picture' : '');
        t.style.width = t.style.height = `calc((100% - ${(n - 1) * gap}px) / ${n})`;
        t.style.fontSize = `${n === 3 ? 42 : n === 4 ? 32 : 24}px`;
        t.dataset.gap = gap;
        const home = v - 1, hr = Math.floor(home / n), hc = home % n;
        if (g.picture) {
          t.style.backgroundImage = `url("${SCENE}")`;
          t.style.backgroundSize = `${n * 100}% ${n * 100}%`;
          t.style.backgroundPosition = `${hc / (n - 1) * 100}% ${hr / (n - 1) * 100}%`;
          t.innerHTML = `<span>${v}</span>`;
        } else {
          t.style.background = tileColor(v, N);
          t.textContent = v;
        }
        t.addEventListener('click', () => clickTile(v));
        inner.appendChild(t);
        tiles[v] = t;
      }
      g.board = Array.from({ length: N }, (_, i) => (i === N - 1 ? 0 : i + 1));
      place();
    }

    function place() {
      const n = g.n, blank = g.board.indexOf(0), br = Math.floor(blank / n), bc = blank % n;
      g.board.forEach((v, i) => {
        if (!v) return;
        const t = tiles[v], r = Math.floor(i / n), c = i % n, gap = t.dataset.gap;
        t.style.transform = `translate(calc(${c} * (100% + ${gap}px)), calc(${r} * (100% + ${gap}px)))`;
        t.classList.toggle('correct', i === v - 1);
        t.classList.toggle('movable', g.playing && (r === br || c === bc));
      });
    }

    function neighbours(idx) {
      const n = g.n, r = Math.floor(idx / n), c = idx % n, out = [];
      if (r > 0) out.push(idx - n); if (r < n - 1) out.push(idx + n);
      if (c > 0) out.push(idx - 1); if (c < n - 1) out.push(idx + 1);
      return out;
    }

    function shuffle() {
      let blank = g.board.indexOf(0), prev = -1;
      const steps = LEVELS[g.diff].shuffle;
      for (let i = 0; i < steps || solved(); i++) {
        const opts = neighbours(blank).filter(x => x !== prev);
        const pick = opts[Math.floor(Math.random() * opts.length)];
        [g.board[blank], g.board[pick]] = [g.board[pick], g.board[blank]];
        prev = blank; blank = pick;
      }
    }

    // slide all tiles between the clicked tile and the gap (same row/column)
    function clickTile(v) {
      if (!g.playing) return;
      const n = g.n, idx = g.board.indexOf(v), blank = g.board.indexOf(0);
      const r = Math.floor(idx / n), c = idx % n, br = Math.floor(blank / n), bc = blank % n;
      if (r !== br && c !== bc) { tiles[v].animate([{ transform: tiles[v].style.transform + ' translateX(0)' }, { transform: tiles[v].style.transform + ' translateX(-4px)' }, { transform: tiles[v].style.transform + ' translateX(4px)' }, { transform: tiles[v].style.transform }], { duration: 220 }); return; }
      const step = r === br ? (c < bc ? -1 : 1) : (r < br ? -n : n);
      let b = blank;
      while (b !== idx) { const next = b + step; g.board[b] = g.board[next]; g.board[next] = 0; b = next; g.moves++; }
      afterMove();
    }

    function moveDir(dir) { // dir: direction the tile moves
      if (!g.playing) return;
      const n = g.n, blank = g.board.indexOf(0), br = Math.floor(blank / n), bc = blank % n;
      let from = null;
      if (dir === 'left' && bc < n - 1) from = blank + 1;
      if (dir === 'right' && bc > 0) from = blank - 1;
      if (dir === 'up' && br < n - 1) from = blank + n;
      if (dir === 'down' && br > 0) from = blank - n;
      if (from === null) return;
      g.board[blank] = g.board[from]; g.board[from] = 0; g.moves++;
      afterMove();
    }

    function afterMove() {
      if (!g.start) { g.start = Date.now(); }
      place();
      bump('#pz-moves', g.moves);
      hud();
      if (solved()) win();
    }

    function overlay(html) {
      board.querySelector('.board-overlay')?.remove();
      if (!html) return;
      const o = document.createElement('div');
      o.className = 'board-overlay';
      o.innerHTML = `<div>${html}</div>`;
      board.appendChild(o);
      return o;
    }

    function startScreen() {
      stopTimer();
      g.playing = false; g.won = false; g.moves = 0; g.elapsed = 0; g.start = 0; g.penalty = 0;
      board.classList.remove('won');
      build(); hud();
      const L = LEVELS[g.diff];
      const o = overlay(`<div class="big-ic">${icon('puzzle')}</div><h3>Ready for a brain break?</h3>
        <p>${L.label} · ${L.sub} grid · up to ${g.rules[g.diff].base.toLocaleString()} points</p>
        <button class="btn btn-lg" style="background:#fff;color:#4f46e5">${icon('play')} Start</button>`);
      o.querySelector('button').onclick = begin;
    }

    function begin() {
      overlay(null);
      shuffle();
      g.playing = true;
      place();
      board.focus({ preventScroll: true });
      g.timer = setInterval(hud, 500);
      hud();
    }

    function stopTimer() { if (g.timer) clearInterval(g.timer); g.timer = null; }

    async function win() {
      const secs = Math.max(1, elapsedSec());
      g.playing = false; g.won = true;
      g.elapsed = secs - g.penalty; g.start = 0;
      stopTimer(); place(); hud();
      board.classList.add('won');
      confetti();
      let result = { score: calcScore(g.moves, secs), new_best: false };
      try { result = await api('POST', '/api/game/score', { difficulty: g.diff, moves: g.moves, seconds: secs }); }
      catch (e) { toast('Score could not be saved: ' + (e.message || e), 'warn'); }
      const next = g.diff === 'easy' ? 'medium' : g.diff === 'medium' ? 'hard' : null;
      setTimeout(() => {
        const o = overlay(`<div class="big-ic">${icon('trophy')}</div><h3>${result.new_best ? 'New personal best! 🎉' : 'Puzzle solved! 🎉'}</h3>
          <p><b style="font-size:34px;display:block">${result.score.toLocaleString()}</b>points · ${g.moves} moves · ${fmt(secs)}</p>
          <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">
            <button class="btn" data-a="again" style="background:#fff;color:#4f46e5">${icon('refresh')} Play again</button>
            ${next ? `<button class="btn btn-ghost" data-a="next" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">${icon('zap')} Try ${LEVELS[next].label}</button>` : ''}</div>`);
        o.querySelector('[data-a=again]').onclick = startScreen;
        const nb = o.querySelector('[data-a=next]');
        if (nb) nb.onclick = () => setDiff(next);
      }, 700);
      if (result.new_best) toast(`New best on ${LEVELS[g.diff].label}: ${result.score.toLocaleString()} points!`, 'success');
      loadStats();
    }

    function peek() {
      if (!g.playing || board.querySelector('.peek, .peek-grid')) return;
      g.penalty += PEEK_PENALTY; hud();
      let p;
      if (g.picture) { p = document.createElement('div'); p.className = 'peek'; p.style.backgroundImage = `url("${SCENE}")`; }
      else {
        const N = g.n * g.n;
        p = document.createElement('div'); p.className = 'peek-grid';
        p.style.gridTemplateColumns = `repeat(${g.n}, 1fr)`;
        p.innerHTML = Array.from({ length: N }, (_, i) => i < N - 1 ? `<div style="background:${tileColor(i + 1, N)};font-size:${g.n === 3 ? 36 : g.n === 4 ? 28 : 20}px">${i + 1}</div>` : '<div></div>').join('');
      }
      board.appendChild(p);
      setTimeout(() => p.remove(), 1600);
    }

    function setDiff(d) {
      g.diff = d; g.lbTab = d; localStorage.setItem('pz-diff', d);
      el.querySelectorAll('#pz-diff button').forEach(b => b.classList.toggle('active', b.dataset.d === d));
      renderStats();
      startScreen();
    }

    function renderStats() {
      const s = g.stats; if (!s) return;
      $('#pz-mybest').innerHTML = Object.entries(LEVELS).map(([k, v]) => {
        const p = s.personal[k];
        return `<div><small>${v.label}</small><b>${p ? p.best.toLocaleString() : '–'}</b><br><small style="text-transform:none;font-weight:500">${p ? `${p.games} game${p.games > 1 ? 's' : ''} · ${p.fewest_moves} moves` : 'not played'}</small></div>`;
      }).join('');
      el.querySelectorAll('#pz-lbtabs button').forEach(b => b.classList.toggle('active', b.dataset.d === g.lbTab));
      const rows = s.leaderboard[g.lbTab] || [];
      $('#pz-lb').innerHTML = rows.length ? rows.map((r, i) => `<div class="lb-row ${r.me ? 'me' : ''}" style="animation-delay:${i * 40}ms"><span class="lb-rank">${i + 1}</span><span class="lb-name">${esc(r.name)}${r.me ? ' (you)' : ''}</span><span class="lb-score">${Number(r.score).toLocaleString()}</span></div>`).join('')
        : '<div class="empty" style="padding:20px">No scores yet — be the first!</div>';
      hud();
    }

    async function loadStats() {
      try { g.stats = await api('GET', '/api/game/stats'); if (g.stats.rules) g.rules = g.stats.rules; renderStats(); }
      catch (e) { /* ignore */ }
    }

    // ---- input handlers
    const onKey = e => {
      const map = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down', a: 'left', d: 'right', w: 'up', s: 'down' };
      if (!map[e.key] || !g.playing) return;
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
      e.preventDefault(); moveDir(map[e.key]);
    };
    let touch = null;
    board.addEventListener('touchstart', e => { touch = { x: e.touches[0].clientX, y: e.touches[0].clientY }; }, { passive: true });
    board.addEventListener('touchend', e => {
      if (!touch) return;
      const dx = e.changedTouches[0].clientX - touch.x, dy = e.changedTouches[0].clientY - touch.y;
      touch = null;
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 30) return; // treat as tap
      e.preventDefault();
      moveDir(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : (dy > 0 ? 'down' : 'up'));
    });
    document.addEventListener('keydown', onKey);
    $('#pz-diff').onclick = e => { const b = e.target.closest('button'); if (b && b.dataset.d !== g.diff) setDiff(b.dataset.d); };
    $('#pz-lbtabs').onclick = e => { const b = e.target.closest('button'); if (b) { g.lbTab = b.dataset.d; renderStats(); } };
    $('#pz-pic').onchange = e => { g.picture = e.target.checked; localStorage.setItem('pz-pic', g.picture ? '1' : '0'); startScreen(); };
    $('#pz-new').onclick = startScreen;
    $('#pz-peek').onclick = peek;

    setDiff(g.diff);
    loadStats();

    return () => { stopTimer(); document.removeEventListener('keydown', onKey); };
  }

  window.PuzzleGame = { mount };
})();
