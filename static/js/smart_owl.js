/* Fuleswari Smart Owl — Original Volumetric 3D School Mascot & Motion Controller */
(() => {
  'use strict';

  const STORAGE_KEY = 'fghs_motion_pref';
  let uidCounter = 0;

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ------------------------------------------------------------ Accessible Motion Store */
  const mediaReduce = typeof window !== 'undefined' && window.matchMedia
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null;
  const listeners = new Set();

  function computeMotionEnabled() {
    if (mediaReduce && mediaReduce.matches) return false;
    try {
      return localStorage.getItem(STORAGE_KEY) !== 'off';
    } catch (_) {
      return true;
    }
  }

  function applyMotionClass() {
    const on = computeMotionEnabled();
    if (typeof document !== 'undefined' && document.body) {
      document.body.classList.toggle('motion-off', !on);
    }
    listeners.forEach(fn => {
      try { fn(on); } catch (_) { /* ignore */ }
    });
    return on;
  }

  if (mediaReduce && typeof mediaReduce.addEventListener === 'function') {
    mediaReduce.addEventListener('change', applyMotionClass);
  }

  const PortalMotion = {
    isEnabled: computeMotionEnabled,
    isReducedSystem: () => !!(mediaReduce && mediaReduce.matches),
    setEnabled(val) {
      try {
        localStorage.setItem(STORAGE_KEY, val ? 'on' : 'off');
      } catch (_) { /* ignore */ }
      return applyMotionClass();
    },
    toggle() {
      return PortalMotion.setEnabled(!PortalMotion.isEnabled());
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    syncBody: applyMotionClass,
    countUp(el, to, ms = 720) {
      if (!el) return;
      const target = Number(to || 0);
      if (!PortalMotion.isEnabled() || !Number.isFinite(target) || target === 0) {
        el.textContent = Number.isFinite(target) ? target.toLocaleString() : String(to ?? '');
        return;
      }
      const start = performance.now();
      const step = now => {
        if (!PortalMotion.isEnabled()) {
          el.textContent = target.toLocaleString();
          return;
        }
        const p = Math.min(1, (now - start) / ms);
        const eased = 1 - Math.pow(1 - p, 3);
        el.textContent = Math.round(target * eased).toLocaleString();
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    },
  };

  window.PortalMotion = PortalMotion;

  /* ------------------------------------------------------------ Volumetric SVG Artwork */
  function buildOwlSvg(uid) {
    return `
      <svg class="owl-svg" viewBox="0 0 200 205" role="img" aria-label="Fuleswari Smart Owl School Mascot">
        <defs>
          <radialGradient id="${uid}-shadow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#0b1120" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#0b1120" stop-opacity="0"/>
          </radialGradient>
          <radialGradient id="${uid}-navy" cx="38%" cy="28%" r="72%">
            <stop offset="0%" stop-color="#3b82f6"/>
            <stop offset="38%" stop-color="#1e3a8a"/>
            <stop offset="82%" stop-color="#0f2557"/>
            <stop offset="100%" stop-color="#091536"/>
          </radialGradient>
          <linearGradient id="${uid}-teal" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#2dd4bf"/>
            <stop offset="55%" stop-color="#0d9488"/>
            <stop offset="100%" stop-color="#0f4c5c"/>
          </linearGradient>
          <radialGradient id="${uid}-belly" cx="46%" cy="35%" r="65%">
            <stop offset="0%" stop-color="#fffbeb"/>
            <stop offset="60%" stop-color="#fde68a"/>
            <stop offset="100%" stop-color="#d97706"/>
          </radialGradient>
          <radialGradient id="${uid}-disc" cx="48%" cy="40%" r="60%">
            <stop offset="0%" stop-color="#fffdf4"/>
            <stop offset="72%" stop-color="#fef3c7"/>
            <stop offset="100%" stop-color="#e9c46a"/>
          </radialGradient>
          <radialGradient id="${uid}-iris" cx="42%" cy="38%" r="58%">
            <stop offset="0%" stop-color="#fbbf24"/>
            <stop offset="58%" stop-color="#b45309"/>
            <stop offset="100%" stop-color="#451a03"/>
          </radialGradient>
          <linearGradient id="${uid}-gold" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#fef08a"/>
            <stop offset="50%" stop-color="#f59e0b"/>
            <stop offset="100%" stop-color="#b45309"/>
          </linearGradient>
          <linearGradient id="${uid}-cap" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#334155"/>
            <stop offset="60%" stop-color="#1e293b"/>
            <stop offset="100%" stop-color="#0f172a"/>
          </linearGradient>
          <linearGradient id="${uid}-vest" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#1e293b"/>
            <stop offset="100%" stop-color="#0f172a"/>
          </linearGradient>
          <linearGradient id="${uid}-book" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#7c3aed"/>
            <stop offset="100%" stop-color="#4338ca"/>
          </linearGradient>
        </defs>

        <!-- Soft studio ground shadow -->
        <ellipse cx="100" cy="190" rx="52" ry="10" fill="url(#${uid}-shadow)"/>

        <!-- Left & Right Golden Feet -->
        <g fill="url(#${uid}-gold)" stroke="#92400e" stroke-width="1">
          <ellipse cx="78" cy="182" rx="13" ry="5.5"/>
          <circle cx="71" cy="185" r="3.2"/>
          <circle cx="78" cy="186" r="3.4"/>
          <circle cx="85" cy="185" r="3.2"/>
          <ellipse cx="122" cy="182" rx="13" ry="5.5"/>
          <circle cx="115" cy="185" r="3.2"/>
          <circle cx="122" cy="186" r="3.4"/>
          <circle cx="129" cy="185" r="3.2"/>
        </g>

        <g class="owl-body-rig">
          <!-- Back teal tail feather tips -->
          <path d="M84 173 Q100 189 116 173 Q100 180 84 173 Z" fill="url(#${uid}-teal)"/>

          <!-- Rounded Navy Body + Soft Belly -->
          <ellipse cx="100" cy="141" rx="46" ry="43" fill="url(#${uid}-navy)"/>
          <ellipse cx="100" cy="146" rx="31" ry="33" fill="url(#${uid}-belly)"/>

          <!-- Academic Garb: Scholarly Vest + Gold Trim + Teal Collar + Crimson Tie -->
          <g class="owl-academic-garb">
            <path d="M68 122 Q69 169 94 178 L97 148 Q84 134 80 120 Z" fill="url(#${uid}-vest)" stroke="#eab308" stroke-width="1.2"/>
            <path d="M132 122 Q131 169 106 178 L103 148 Q116 134 120 120 Z" fill="url(#${uid}-vest)" stroke="#eab308" stroke-width="1.2"/>
            <path d="M86 121 L100 133 L114 121 L106 116 L94 116 Z" fill="#f8fafc"/>
            <path d="M97 129 L103 129 L105 151 L100 158 L95 151 Z" fill="#e11d48" stroke="#9f1239" stroke-width="0.7"/>
            <circle cx="100" cy="129" r="3.5" fill="#be123c"/>
            <circle cx="119" cy="147" r="7.2" fill="#0f172a" stroke="url(#${uid}-gold)" stroke-width="1.4"/>
            <text x="119" y="150.5" text-anchor="middle" font-size="8.5" font-weight="800" fill="#fde047" font-family="Georgia, serif">F</text>
          </g>

          <!-- Office Garb: Formal Navy Blazer + Crisp White Shirt + Navy/Gold Tie + Gold Emblem -->
          <g class="owl-office-garb">
            <path d="M62 120 Q60 172 95 179 L97 144 Q82 132 76 118 Z" fill="#0b1f44" stroke="#f59e0b" stroke-width="1.3"/>
            <path d="M138 120 Q140 172 105 179 L103 144 Q118 132 124 118 Z" fill="#0b1f44" stroke="#f59e0b" stroke-width="1.3"/>
            <path d="M82 119 L100 136 L118 119 L108 114 L92 114 Z" fill="#ffffff"/>
            <path d="M77 119 L91 143 L95 135 Z" fill="#172554" stroke="#60a5fa" stroke-width="0.6"/>
            <path d="M123 119 L109 143 L105 135 Z" fill="#172554" stroke="#60a5fa" stroke-width="0.6"/>
            <path d="M96.5 129 L103.5 129 L106 154 L100 162 L94 154 Z" fill="#1e3a8a" stroke="#facc15" stroke-width="0.8"/>
            <line x1="96" y1="140" x2="104" y2="145" stroke="#fde047" stroke-width="1.4"/>
            <line x1="95.5" y1="149" x2="104.5" y2="154" stroke="#fde047" stroke-width="1.4"/>
            <circle cx="100" cy="129" r="3.6" fill="#0f172a" stroke="#facc15" stroke-width="0.9"/>
            <circle cx="121" cy="147" r="7.4" fill="#1e293b" stroke="url(#${uid}-gold)" stroke-width="1.6"/>
            <text x="121" y="150.5" text-anchor="middle" font-size="8.5" font-weight="800" fill="#fde047" font-family="Georgia, serif">F</text>
          </g>

          <!-- Left Wing holding Book (Academic) OR Digital Office Register Tablet (Office) -->
          <g class="owl-wing-l">
            <path d="M62 117 Q37 134 49 161 Q59 170 72 153 Q74 132 62 117 Z" fill="url(#${uid}-navy)" stroke="#2dd4bf" stroke-width="1.4"/>
            <path d="M51 140 Q56 156 66 153" fill="none" stroke="url(#${uid}-teal)" stroke-width="2.4" stroke-linecap="round"/>
            <!-- Mini Hardcover Book with School Leaf Emblem -->
            <g class="owl-academic-garb" transform="translate(36, 132) rotate(-11)">
              <rect x="0" y="0" width="28" height="34" rx="4" fill="#fde68a"/>
              <rect x="2.5" y="1.5" width="25.5" height="31" rx="3.5" fill="url(#${uid}-book)" stroke="#c4b5fd" stroke-width="1"/>
              <line x1="6.5" y1="2" x2="6.5" y2="32" stroke="#a78bfa" stroke-width="1.2"/>
              <path d="M12 18 Q17 13 17 22 Q13 21 12 18 Z" fill="#fef08a"/>
              <path d="M22 18 Q17 13 17 22 Q21 21 22 18 Z" fill="#34d399"/>
              <circle cx="17" cy="12" r="2.2" fill="#f8fafc"/>
            </g>
            <!-- Sleek Office Digital Register Tablet -->
            <g class="owl-office-garb owl-office-tablet" transform="translate(32, 130) rotate(-10)">
              <rect x="0" y="0" width="32" height="38" rx="5" fill="#0f172a" stroke="#facc15" stroke-width="1.4"/>
              <rect x="3" y="4" width="26" height="30" rx="2.5" fill="#f8fafc"/>
              <rect x="3" y="4" width="26" height="6" rx="1.5" fill="#1e3a8a"/>
              <line x1="7" y1="15" x2="25" y2="15" stroke="#94a3b8" stroke-width="1.8" stroke-linecap="round"/>
              <line x1="7" y1="20" x2="23" y2="20" stroke="#94a3b8" stroke-width="1.8" stroke-linecap="round"/>
              <line x1="7" y1="25" x2="20" y2="25" stroke="#10b981" stroke-width="2" stroke-linecap="round"/>
              <rect class="owl-tablet-scan" x="4" y="12" width="24" height="4" rx="1" fill="rgba(53,99,245,0.35)"/>
            </g>
          </g>

          <!-- Right Expressive Wing (Waves / Points / Thumbs / Thinks) -->
          <g class="owl-wing-r">
            <path d="M138 117 Q163 134 151 161 Q141 170 128 153 Q126 132 138 117 Z" fill="url(#${uid}-navy)" stroke="#2dd4bf" stroke-width="1.4"/>
            <path d="M149 140 Q144 156 134 153" fill="none" stroke="url(#${uid}-teal)" stroke-width="2.4" stroke-linecap="round"/>
          </g>

          <!-- Head Assembly -->
          <g class="owl-head-group">
            <!-- Plump Ear Tufts -->
            <path d="M58 64 Q49 45 71 53 Z" fill="url(#${uid}-navy)" stroke="#1d4ed8" stroke-width="1"/>
            <path d="M142 64 Q151 45 129 53 Z" fill="url(#${uid}-navy)" stroke="#1d4ed8" stroke-width="1"/>

            <!-- Main Rounded Head -->
            <ellipse cx="100" cy="86" rx="48" ry="42" fill="url(#${uid}-navy)"/>

            <!-- Studio Top Rim Glow -->
            <path d="M62 60 Q100 44 138 60" fill="none" stroke="rgba(147,197,253,0.45)" stroke-width="3" stroke-linecap="round"/>

            <!-- Warm Golden-Cream Sculpted Owl Facial Disc -->
            <path d="M57 84 C57 62 84 62 100 74 C116 62 143 62 143 84 C143 108 122 121 100 119 C78 121 57 108 57 84 Z" fill="url(#${uid}-disc)"/>

            <!-- Expressive Golden Brow Arches -->
            <path d="M61 68 Q78 58 94 69" fill="none" stroke="url(#${uid}-gold)" stroke-width="2.6" stroke-linecap="round"/>
            <path d="M106 69 Q122 58 139 68" fill="none" stroke="url(#${uid}-gold)" stroke-width="2.6" stroke-linecap="round"/>

            <!-- Eyes Open + Pupil Tracking -->
            <g class="owl-eyes-open">
              <circle cx="79" cy="86" r="15.5" fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>
              <circle cx="121" cy="86" r="15.5" fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>
              <g class="owl-pupils">
                <circle cx="79" cy="86" r="11" fill="url(#${uid}-iris)"/>
                <circle cx="79" cy="86" r="6.4" fill="#090d16"/>
                <circle cx="75.5" cy="82" r="3.1" fill="#ffffff"/>
                <circle cx="82.5" cy="90" r="1.4" fill="#ffffff" opacity="0.85"/>

                <circle cx="121" cy="86" r="11" fill="url(#${uid}-iris)"/>
                <circle cx="121" cy="86" r="6.4" fill="#090d16"/>
                <circle cx="117.5" cy="82" r="3.1" fill="#ffffff"/>
                <circle cx="124.5" cy="90" r="1.4" fill="#ffffff" opacity="0.85"/>
              </g>
            </g>

            <!-- Joyful Happy Arc Eyes (Success State) -->
            <g class="owl-happy-eyes" fill="none" stroke="#1e293b" stroke-width="3.2" stroke-linecap="round">
              <path d="M68 87 Q79 76 90 87"/>
              <path d="M110 87 Q121 76 132 87"/>
            </g>

            <!-- Soft Eyelid Shutters (Blink & Sleep) -->
            <g class="owl-eyelids">
              <rect class="owl-eyelid" x="63" y="70" width="32" height="32" rx="15" fill="url(#${uid}-disc)"/>
              <rect class="owl-eyelid" x="105" y="70" width="32" height="32" rx="15" fill="url(#${uid}-disc)"/>
            </g>

            <!-- Soft Rosy Cheeks -->
            <ellipse cx="62" cy="99" rx="5.5" ry="3" fill="#fda4af" opacity="0.55"/>
            <ellipse cx="138" cy="99" rx="5.5" ry="3" fill="#fda4af" opacity="0.55"/>

            <!-- Round Scholarly Spectacles with Specular Reflection -->
            <g fill="none" stroke="#0f172a" stroke-width="2.6">
              <circle cx="79" cy="86" r="17.8"/>
              <circle cx="121" cy="86" r="17.8"/>
              <path d="M97 85 Q100 82 103 85" stroke-width="2.4"/>
            </g>
            <path d="M67 78 Q71 74 75 76" fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="1.6" stroke-linecap="round"/>
            <path d="M109 78 Q113 74 117 76" fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="1.6" stroke-linecap="round"/>

            <!-- Cheerful Golden Beak -->
            <path d="M93 95 Q100 91 107 95 L100 107 Z" fill="url(#${uid}-gold)" stroke="#b45309" stroke-width="0.9" stroke-linejoin="round"/>
            <path d="M96 98 Q100 102 104 98" fill="none" stroke="#78350f" stroke-width="1.2" stroke-linecap="round"/>

            <!-- Miniature Graduation Cap & Swaying Gold Tassel (Academic Variant Only) -->
            <g class="owl-grad-cap" transform="rotate(-7, 100, 46)">
              <path d="M72 48 Q100 57 128 48 L124 38 Q100 44 76 38 Z" fill="#1e293b" stroke="#0f172a" stroke-width="1"/>
              <polygon points="100,20 152,33 100,45 48,33" fill="url(#${uid}-cap)" stroke="#475569" stroke-width="1.2" stroke-linejoin="round"/>
              <circle cx="100" cy="33" r="3" fill="url(#${uid}-gold)"/>
              <path d="M100 33 L144 37" stroke="#facc15" stroke-width="2" stroke-linecap="round"/>
              <g class="owl-tassel">
                <line x1="146" y1="36" x2="149" y2="57" stroke="#facc15" stroke-width="2.4" stroke-linecap="round"/>
                <path d="M145 55 L153 55 L155 66 L143 66 Z" fill="url(#${uid}-gold)"/>
              </g>
            </g>

            <!-- Playful Privacy Wings Covering Eyes on Password Input -->
            <g class="owl-privacy-wing">
              <g class="owl-wing-cover-l">
                <path d="M55 110 C55 82 72 72 91 80 C95 92 86 105 64 114 Z" fill="url(#${uid}-navy)" stroke="#2dd4bf" stroke-width="1.6"/>
              </g>
              <g class="owl-wing-cover-r">
                <path d="M145 110 C145 82 128 72 109 80 C105 92 114 105 136 114 Z" fill="url(#${uid}-navy)" stroke="#2dd4bf" stroke-width="1.6"/>
              </g>
            </g>
          </g>
        </g>

        <!-- State Overlay Props -->
        <g class="owl-prop owl-prop-think">
          <circle cx="163" cy="54" r="17" fill="#eff6ff" stroke="#3563f5" stroke-width="2"/>
          <circle cx="147" cy="74" r="5" fill="#eff6ff" stroke="#3563f5" stroke-width="1.5"/>
          <circle cx="139" cy="83" r="3" fill="#eff6ff" stroke="#3563f5" stroke-width="1.2"/>
          <text x="163" y="61" text-anchor="middle" font-size="20" font-weight="900" fill="#1d4ed8" font-family="system-ui, sans-serif">?</text>
        </g>

        <g class="owl-prop owl-prop-work">
          <g class="owl-gear-a" fill="#3563f5">
            <circle cx="162" cy="46" r="10"/>
            <circle cx="162" cy="46" r="4" fill="#ffffff"/>
          </g>
          <g class="owl-gear-b" fill="#0d9488">
            <circle cx="175" cy="60" r="7"/>
            <circle cx="175" cy="60" r="2.8" fill="#ffffff"/>
          </g>
        </g>

        <g class="owl-prop owl-prop-success">
          <path d="M164 26 L167 34 L175 37 L167 40 L164 48 L161 40 L153 37 L161 34 Z" fill="#facc15"/>
          <circle cx="38" cy="42" r="5.5" fill="#10b981"/>
          <path d="M35.5 42 L37.5 44.2 L41 40" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
        </g>

        <g class="owl-prop owl-prop-approval">
          <g transform="translate(120, 128) rotate(-8)">
            <rect x="0" y="0" width="70" height="26" rx="6" fill="#ecfdf5" stroke="#059669" stroke-width="2.4"/>
            <text x="35" y="17" text-anchor="middle" font-size="10.5" font-weight="900" fill="#047857" letter-spacing="0.8" font-family="system-ui, sans-serif">APPROVED</text>
          </g>
        </g>

        <g class="owl-prop owl-prop-error">
          <circle cx="163" cy="52" r="15" fill="#fff1f2" stroke="#f43f5e" stroke-width="2"/>
          <text x="163" y="59" text-anchor="middle" font-size="19" font-weight="900" fill="#e11d48" font-family="system-ui, sans-serif">!</text>
        </g>

        <g class="owl-prop owl-prop-guide">
          <rect x="144" y="42" width="48" height="26" rx="8" fill="#1d4ed8"/>
          <path d="M156 55 L178 55 M172 49 L179 55 L172 61" fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
        </g>

        <g class="owl-prop owl-prop-sleep">
          <text x="146" y="54" font-size="14" font-weight="800" fill="#818cf8" font-family="system-ui, sans-serif">z</text>
          <text x="160" y="40" font-size="18" font-weight="900" fill="#a5b4fc" font-family="system-ui, sans-serif">Z</text>
        </g>
      </svg>
    `;
  }

  /* ------------------------------------------------------------ Controller API */
  function createSmartOwl(container, opts = {}) {
    if (!container) return null;
    const uid = `owl${++uidCounter}`;
    const size = opts.size || 'md'; // lg | md | sm | xs
    const theme = opts.theme || 'dark'; // dark | light
    const layout = opts.layout || 'row'; // row | stack
    let variant = opts.variant || 'academic'; // academic | office
    const STATE_MAP = {
      loading: 'working',
      empty: 'sleep',
      help: 'guide',
      notification: 'guide',
    };
    const normalizeState = s => STATE_MAP[s] || s || 'idle';
    let state = normalizeState(opts.state || 'idle');
    let rawState = opts.state || 'idle';
    let destroyed = false;
    let blinkTimer = null;
    let revertTimer = null;

    const host = document.createElement('div');
    host.className = `owl-host owl-size-${size} owl-theme-${theme} owl-layout-${layout}`;
    host.dataset.state = state;
    host.dataset.variant = variant;
    host.innerHTML = `
      <div class="owl-stage">${buildOwlSvg(uid)}</div>
      ${opts.showBubble !== false ? `<div class="owl-bubble" aria-live="polite"></div>` : ''}
    `;
    container.innerHTML = '';
    container.appendChild(host);

    const pupils = host.querySelector('.owl-pupils');
    const head = host.querySelector('.owl-head-group');
    const bubble = host.querySelector('.owl-bubble');

    function setMessage(text, heading = '') {
      if (!bubble) return;
      if (!text && !heading) {
        bubble.classList.add('hidden');
        return;
      }
      bubble.classList.remove('hidden');
      bubble.innerHTML = `${heading ? `<strong>${esc(heading)}</strong>` : ''}<span>${esc(text)}</span>`;
    }

    if (opts.message || opts.heading) {
      setMessage(opts.message || '', opts.heading || '');
    } else if (bubble) {
      bubble.classList.add('hidden');
    }

    function scheduleBlink() {
      clearTimeout(blinkTimer);
      if (destroyed) return;
      const delay = 2700 + Math.random() * 2400;
      blinkTimer = setTimeout(() => {
        if (destroyed) return;
        if (PortalMotion.isEnabled() && state !== 'sleep' && state !== 'success' && !host.classList.contains('is-covering')) {
          host.classList.add('is-blinking');
          setTimeout(() => host.classList.remove('is-blinking'), 150);
        }
        scheduleBlink();
      }, delay);
    }
    scheduleBlink();

    const api = {
      el: host,
      getState: () => state,
      getVariant: () => variant,
      setVariant(nextVariant) {
        variant = nextVariant || 'academic';
        host.dataset.variant = variant;
      },
      setState(nextState, cfg = {}) {
        clearTimeout(revertTimer);
        rawState = nextState || 'idle';
        state = normalizeState(rawState);
        host.dataset.state = rawState;
        host.dataset.visualState = state;
        if (cfg.message !== undefined || cfg.heading !== undefined) {
          setMessage(cfg.message || '', cfg.heading || '');
        }
        if (cfg.durationMs && cfg.durationMs > 0) {
          const fallbackState = cfg.thenState || 'idle';
          revertTimer = setTimeout(() => {
            if (destroyed) return;
            state = fallbackState;
            host.dataset.state = fallbackState;
            if (cfg.thenMessage !== undefined) setMessage(cfg.thenMessage, cfg.thenHeading || '');
          }, cfg.durationMs);
        }
      },
      setMessage,
      look(nx = 0, ny = 0) {
        if (!pupils) return;
        const cx = Math.max(-1, Math.min(1, Number(nx || 0)));
        const cy = Math.max(-1, Math.min(1, Number(ny || 0)));
        const tx = (cx * 4.2).toFixed(2);
        const ty = (cy * 3.4).toFixed(2);
        pupils.style.transform = `translate(${tx}px, ${ty}px)`;
        if (head && PortalMotion.isEnabled() && state !== 'thinking' && state !== 'error') {
          head.style.transform = `rotate(${(cx * 4.5).toFixed(2)}deg) translateY(${(cy * 2).toFixed(2)}px)`;
        }
      },
      resetLook() {
        if (pupils) pupils.style.transform = '';
        if (head) head.style.transform = '';
      },
      coverEyes(active) {
        host.classList.toggle('is-covering', Boolean(active));
        if (!active) host.classList.remove('is-peeking');
      },
      peekOneEye(active) {
        host.classList.toggle('is-peeking', Boolean(active));
      },
      destroy() {
        destroyed = true;
        clearTimeout(blinkTimer);
        clearTimeout(revertTimer);
        host.remove();
      },
    };
    return api;
  }

  let miniToastTimer = null;
  let miniToastInst = null;

  function flashFeedback({ state = 'success', title = 'Completed', message = '', durationMs = 2800 } = {}) {
    if (typeof document === 'undefined' || !document.body) return;
    let host = document.getElementById('owl-mini-toast');
    if (!host) {
      host = document.createElement('div');
      host.id = 'owl-mini-toast';
      host.className = 'owl-mini-toast';
      host.setAttribute('role', 'status');
      host.setAttribute('aria-live', 'polite');
      host.innerHTML = `<div id="owl-mini-toast-slot"></div><div><strong id="owl-mini-toast-title"></strong><span id="owl-mini-toast-msg"></span></div>`;
      document.body.appendChild(host);
    }
    const slot = document.getElementById('owl-mini-toast-slot');
    if (!miniToastInst || !slot?.querySelector('.owl-host')) {
      miniToastInst = createSmartOwl(slot, { size: 'xs', theme: 'dark', state, showBubble: false });
    } else {
      miniToastInst.setState(state);
    }
    const tEl = document.getElementById('owl-mini-toast-title');
    const mEl = document.getElementById('owl-mini-toast-msg');
    if (tEl) tEl.textContent = String(title || '');
    if (mEl) mEl.textContent = String(message || '');
    host.classList.add('show');
    clearTimeout(miniToastTimer);
    if (durationMs > 0) {
      miniToastTimer = setTimeout(() => {
        host.classList.remove('show');
      }, durationMs);
    }
  }

  window.SmartOwl = {
    STATES: ['idle', 'welcome', 'thinking', 'loading', 'working', 'success', 'approval', 'error', 'empty', 'notification', 'help', 'guide', 'sleep'],
    mount: createSmartOwl,
    flashFeedback,
  };
  window.EduPortalMascot = window.SmartOwl;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', applyMotionClass);
  } else {
    applyMotionClass();
  }
})();
