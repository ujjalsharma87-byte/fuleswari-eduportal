/* Fuleswari EduPortal — UX Phase 4 Shared Form Validation, Busy Feedback, Search & Pagination Kit */
(() => {
  'use strict';

  function clearFieldError(input) {
    if (!input) return;
    input.classList.remove('is-invalid');
    input.removeAttribute('aria-invalid');
    const next = input.nextElementSibling;
    if (next && next.classList.contains('field-err')) next.remove();
  }

  function setFieldError(input, msg) {
    if (!input) return;
    clearFieldError(input);
    input.classList.add('is-invalid');
    input.setAttribute('aria-invalid', 'true');
    const span = document.createElement('span');
    span.className = 'field-err';
    span.setAttribute('role', 'alert');
    span.textContent = msg;
    input.insertAdjacentElement('afterend', span);
    if (!input.dataset.errWired) {
      input.dataset.errWired = '1';
      const clear = () => clearFieldError(input);
      input.addEventListener('input', clear);
      input.addEventListener('change', clear);
    }
  }

  function validateFormInline(form, rules = {}) {
    if (!form) return true;
    const oldBanner = form.querySelector('.form-top-err');
    if (oldBanner) oldBanner.remove();
    let firstBad = null;
    const fields = [...form.querySelectorAll('input[name], select[name], textarea[name]')];

    fields.forEach((el) => {
      clearFieldError(el);
      if (el.disabled || el.type === 'hidden' || el.closest('.hidden')) return;
      const val = el.type === 'checkbox' ? (el.checked ? '1' : '') : String(el.value || '').trim();
      let msg = '';

      if (el.hasAttribute('required') && !val) {
        msg = 'This field is required.';
      } else if (el.type === 'number' && val !== '') {
        const num = Number(val);
        if (Number.isNaN(num)) {
          msg = 'Please enter a valid number.';
        } else {
          if (el.hasAttribute('min') && num < Number(el.getAttribute('min'))) {
            msg = `Must be at least ${el.getAttribute('min')}.`;
          }
          if (!msg && el.hasAttribute('max') && num > Number(el.getAttribute('max'))) {
            msg = `Cannot exceed ${el.getAttribute('max')}.`;
          }
        }
      }
      if (!msg && typeof rules[el.name] === 'function') {
        msg = String(rules[el.name](val, form) || '');
      }
      if (msg) {
        setFieldError(el, msg);
        if (!firstBad) firstBad = el;
      }
    });

    if (firstBad) {
      firstBad.focus();
      return false;
    }
    return true;
  }

  function showFormError(form, message) {
    if (!form) return;
    let banner = form.querySelector('.form-top-err');
    if (!banner) {
      banner = document.createElement('div');
      banner.className = 'erp-alert error form-top-err';
      banner.setAttribute('role', 'alert');
      form.prepend(banner);
    }
    banner.textContent = message || 'Unable to save. Please review the highlighted fields and try again.';
  }

  function setBusy(btn, busy, busyLabel = 'Saving…') {
    if (!btn) return;
    if (busy) {
      if (!btn.dataset.origHtml) btn.dataset.origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.textContent = busyLabel;
    } else {
      btn.disabled = false;
      if (btn.dataset.origHtml) {
        btn.innerHTML = btn.dataset.origHtml;
        delete btn.dataset.origHtml;
      }
    }
  }

  function sortRows(rows, { key = '', dir = 'asc', getValue = null } = {}) {
    const arr = [...(rows || [])];
    if (!key) return arr;
    const mult = dir === 'desc' ? -1 : 1;
    arr.sort((a, b) => {
      const av = typeof getValue === 'function' ? getValue(a, key) : a?.[key];
      const bv = typeof getValue === 'function' ? getValue(b, key) : b?.[key];
      const an = Number(av);
      const bn = Number(bv);
      if (av !== '' && av !== null && bv !== '' && bv !== null && !Number.isNaN(an) && !Number.isNaN(bn)) {
        return (an - bn) * mult;
      }
      return String(av ?? '').localeCompare(String(bv ?? ''), undefined, { numeric: true, sensitivity: 'base' }) * mult;
    });
    return arr;
  }

  function paginateRows(rows, { query = '', searchFn = null, page = 1, pageSize = 15 } = {}) {
    const q = String(query || '').trim().toLowerCase();
    const filtered = q && typeof searchFn === 'function' ? rows.filter((r) => searchFn(r, q)) : rows;
    const totalItems = filtered.length;
    const size = Math.max(1, Number(pageSize) || 15);
    const totalPages = Math.max(1, Math.ceil(totalItems / size));
    const safePage = Math.min(Math.max(1, Number(page) || 1), totalPages);
    const start = (safePage - 1) * size;
    return {
      items: filtered.slice(start, start + size),
      page: safePage,
      pageSize: size,
      totalPages,
      totalItems,
    };
  }

  function wirePager(container, idPrefix, { page, totalPages, onPage, onPageSize = null } = {}) {
    if (!container || typeof onPage !== 'function') return;
    container.querySelector(`#${idPrefix}-prev`)?.addEventListener('click', () => {
      if (page > 1) onPage(page - 1);
    });
    container.querySelector(`#${idPrefix}-next`)?.addEventListener('click', () => {
      if (page < totalPages) onPage(page + 1);
    });
    const szSel = container.querySelector(`#${idPrefix}-size`);
    if (szSel && typeof onPageSize === 'function') {
      szSel.addEventListener('change', () => {
        const nextSz = Number(szSel.value) || 15;
        onPageSize(nextSz);
      });
    }
  }

  let _autoLabelSeq = 1;
  function bindAccessibleLabels(root = document) {
    if (!root || typeof root.querySelectorAll !== 'function') return;
    root.querySelectorAll('label:not([for])').forEach((lbl) => {
      if (lbl.querySelector('input, select, textarea')) return;
      const host = lbl.closest('.fg, .erp-form-row, .field') || lbl.parentElement;
      let ctrl = null;
      if (lbl.nextElementSibling && lbl.nextElementSibling.matches('input:not([type="hidden"]), select, textarea')) {
        ctrl = lbl.nextElementSibling;
      } else if (host) {
        ctrl = host.querySelector('input:not([type="hidden"]), select, textarea');
      }
      if (!ctrl) return;
      if (!ctrl.id) ctrl.id = `erp-fld-${_autoLabelSeq++}`;
      lbl.setAttribute('for', ctrl.id);
    });
    root.querySelectorAll('button, a').forEach((el) => {
      const txt = (el.textContent || '').trim();
      if (!txt) return;
      el.querySelectorAll('i[data-icon], svg.ic').forEach((ico) => {
        if (!ico.hasAttribute('aria-hidden')) ico.setAttribute('aria-hidden', 'true');
      });
    });
  }

  function installA11yObserver() {
    let rafId = 0;
    const scheduleBind = () => {
      if (rafId) return;
      rafId = requestAnimationFrame(() => {
        rafId = 0;
        bindAccessibleLabels(document);
      });
    };
    const attach = () => {
      bindAccessibleLabels(document);
      ['content', 'modal-root'].forEach((tid) => {
        const node = document.getElementById(tid);
        if (!node || node.dataset.a11yObserved) return;
        node.dataset.a11yObserved = '1';
        const obs = new MutationObserver(scheduleBind);
        obs.observe(node, { childList: true, subtree: true });
      });
    };
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', attach, { once: true });
    } else {
      attach();
    }
  }
  if (typeof window !== 'undefined' && typeof MutationObserver !== 'undefined') {
    installA11yObserver();
  }

  const escHtml = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function statusBadge(label, tone = 'info', iconName = '') {
    const toneMap = {
      ok: 'badge badge-ok',
      success: 'badge badge-ok',
      green: 'badge badge-ok',
      warn: 'badge badge-warn',
      warning: 'badge badge-warn',
      amber: 'badge badge-warn',
      err: 'badge badge-err',
      error: 'badge badge-err',
      bad: 'badge badge-err',
      red: 'badge badge-err',
      info: 'badge badge-info',
      neutral: 'badge badge-neutral',
    };
    const cls = toneMap[String(tone || 'info').toLowerCase()] || 'badge badge-info';
    const ico = iconName ? `<i data-icon="${escHtml(iconName)}"></i>` : '';
    return `<span class="${cls}">${ico}${escHtml(label)}</span>`;
  }

  function kpiCard({ label, val, sub = '', color = '', icon = '', countTo = null } = {}) {
    const raw = String(val ?? '');
    const countVal = countTo !== null ? countTo : (/^\d+$/.test(raw.trim()) ? raw.trim() : null);
    return `<div class="erp-kpi-card">
      <div class="erp-kpi-top">
        <div class="kpi-label">${escHtml(label)}</div>
        ${icon ? `<span class="erp-kpi-ico" aria-hidden="true"><i data-icon="${escHtml(icon)}"></i></span>` : ''}
      </div>
      <div class="kpi-val"${countVal !== null ? ` data-count-to="${escHtml(countVal)}"` : ''}${color ? ` style="color:${escHtml(color)}"` : ''}>${escHtml(raw)}</div>
      ${sub ? `<div class="field-hint">${escHtml(sub)}</div>` : ''}
    </div>`;
  }

  function sectionHeader({ title, sub = '', icon = '', badgeHtml = '', actionsHtml = '' } = {}) {
    return `<div class="erp-section-h">
      <div class="erp-section-title">
        ${icon ? `<span class="erp-section-ico" aria-hidden="true"><i data-icon="${escHtml(icon)}"></i></span>` : ''}
        <div>
          <h3>${escHtml(title)} ${badgeHtml || ''}</h3>
          ${sub ? `<p>${escHtml(sub)}</p>` : ''}
        </div>
      </div>
      ${actionsHtml ? `<div class="erp-section-actions">${actionsHtml}</div>` : ''}
    </div>`;
  }

  function breadcrumbs(items = []) {
    if (!Array.isArray(items) || !items.length) return '';
    return `<nav class="erp-breadcrumbs" aria-label="Breadcrumb">${items.map((it, idx) => {
      const last = idx === items.length - 1;
      const lbl = escHtml(it.label || '');
      if (last || !it.href) return `<span class="erp-bc-item${last ? ' is-current' : ''}"${last ? ' aria-current="page"' : ''}>${lbl}</span>`;
      return `<a class="erp-bc-item" href="${escHtml(it.href)}">${lbl}</a><span class="erp-bc-sep" aria-hidden="true">›</span>`;
    }).join('')}</nav>`;
  }

  function progressBar(pct = 0, tone = 'primary', label = '') {
    const val = Math.max(0, Math.min(100, Number(pct) || 0));
    const toneCls = tone === 'ok' || tone === 'success' ? 'is-ok' : tone === 'warn' ? 'is-warn' : tone === 'err' ? 'is-err' : '';
    return `<div class="erp-progress-wrap">
      ${label ? `<div class="erp-progress-meta"><span>${escHtml(label)}</span><strong>${val}%</strong></div>` : ''}
      <div class="erp-progress ${toneCls}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${val}">
        <span class="erp-progress-bar" style="width:${val}%"></span>
      </div>
    </div>`;
  }

  function timeline(events = []) {
    if (!Array.isArray(events) || !events.length) return '';
    return `<ul class="erp-timeline">${events.map(ev => {
      const tone = escHtml(ev.tone || 'info');
      return `<li class="erp-tl-item tone-${tone}">
        <span class="erp-tl-dot" aria-hidden="true"></span>
        <div class="erp-tl-body">
          <div class="erp-tl-head"><strong>${escHtml(ev.title || '')}</strong>${ev.meta ? `<small>${escHtml(ev.meta)}</small>` : ''}</div>
          ${ev.note ? `<p>${escHtml(ev.note)}</p>` : ''}
        </div>
      </li>`;
    }).join('')}</ul>`;
  }

  function skeletonCards(count = 4) {
    return `<div class="erp-skel-grid">${'<div class="skeleton erp-skel-card"></div>'.repeat(Math.max(1, count))}</div>`;
  }

  function skeletonRows(rows = 5) {
    return `<div class="erp-skel-list">${'<div class="skeleton erp-skel-row"></div>'.repeat(Math.max(1, rows))}</div>`;
  }

  let _activeDrawerCleanup = null;
  function closeDrawer() {
    if (typeof _activeDrawerCleanup === 'function') {
      const fn = _activeDrawerCleanup;
      _activeDrawerCleanup = null;
      fn();
    }
  }

  function openDrawer({ title = 'Details', subtitle = '', bodyHtml = '', footerHtml = '', width = '520px', onOpen = null } = {}) {
    closeDrawer();
    const root = document.getElementById('drawer-root') || document.body;
    const prevFocus = document.activeElement;
    const wrap = document.createElement('div');
    wrap.className = 'erp-drawer-backdrop';
    wrap.innerHTML = `
      <aside class="erp-drawer" role="dialog" aria-modal="true" aria-labelledby="erp-drawer-title" style="--drawer-w:${escHtml(width)}">
        <div class="erp-drawer-head">
          <div class="erp-drawer-titles">
            <h3 id="erp-drawer-title">${escHtml(title)}</h3>
            ${subtitle ? `<p>${escHtml(subtitle)}</p>` : ''}
          </div>
          <button type="button" class="icon-btn erp-drawer-close" aria-label="Close drawer"><i data-icon="x"></i></button>
        </div>
        <div class="erp-drawer-body">${bodyHtml}</div>
        ${footerHtml ? `<div class="erp-drawer-foot">${footerHtml}</div>` : ''}
      </aside>
    `;
    root.appendChild(wrap);
    window.hydrateIcons?.(wrap);
    bindAccessibleLabels(wrap);

    const onKey = e => { if (e.key === 'Escape') closeDrawer(); };
    document.addEventListener('keydown', onKey);
    wrap.addEventListener('click', e => { if (e.target === wrap) closeDrawer(); });
    wrap.querySelector('.erp-drawer-close')?.addEventListener('click', closeDrawer);

    _activeDrawerCleanup = () => {
      document.removeEventListener('keydown', onKey);
      wrap.remove();
      if (prevFocus && typeof prevFocus.focus === 'function') prevFocus.focus();
    };
    const panel = wrap.querySelector('.erp-drawer');
    if (typeof onOpen === 'function') onOpen(panel, closeDrawer);
    requestAnimationFrame(() => wrap.classList.add('open'));
    wrap.querySelector('.erp-drawer-close')?.focus();
    return { el: panel, close: closeDrawer };
  }

  function animateRowHighlight(rowOrSelector, root = document) {
    const el = typeof rowOrSelector === 'string' ? root.querySelector(rowOrSelector) : rowOrSelector;
    if (!el) return;
    el.classList.remove('erp-row-flash');
    void el.offsetWidth;
    el.classList.add('erp-row-flash');
    setTimeout(() => el.classList.remove('erp-row-flash'), 1600);
  }

  function moduleCard({ route = '', iconKey = '', title = '', desc = '', badge = '', badgeTone = 'info' } = {}) {
    const art = window.EduPortalIcons3D?.getSvg(iconKey || route) || '';
    return `<a class="edu-mod-card" href="#/${escHtml(route)}">
      <div class="edu-mod-art">${art}</div>
      <div class="edu-mod-body">
        <div class="edu-mod-top">
          <strong>${escHtml(title)}</strong>
          ${badge ? statusBadge(badge, badgeTone) : ''}
        </div>
        ${desc ? `<p>${escHtml(desc)}</p>` : ''}
      </div>
    </a>`;
  }

  function donutChartCard({ title = '', subtitle = '', centerValue = '0', centerLabel = '', segments = [] } = {}) {
    const valid = (Array.isArray(segments) ? segments : []).filter(s => Number(s.value || 0) >= 0);
    const total = valid.reduce((a, s) => a + Number(s.value || 0), 0);
    const r = 46;
    const circ = 2 * Math.PI * r;
    let offset = 0;
    const arcs = total > 0
      ? valid.filter(s => Number(s.value || 0) > 0).map(s => {
          const val = Number(s.value || 0);
          const len = (val / total) * circ;
          const dashOffset = -offset;
          offset += len;
          return `<circle cx="66" cy="66" r="${r}" fill="none" stroke="${escHtml(s.color || '#4F46E5')}" stroke-width="14" stroke-dasharray="${len.toFixed(2)} ${(circ - len).toFixed(2)}" stroke-dashoffset="${dashOffset.toFixed(2)}" stroke-linecap="butt" transform="rotate(-90 66 66)" />`;
        }).join('')
      : '';
    const legend = valid.map(s => {
      const val = Number(s.value || 0);
      const pct = total > 0 ? Math.round((val / total) * 100) : 0;
      return `<div class="saas-legend-row">
        <span class="saas-legend-lbl"><span class="saas-legend-dot" style="background:${escHtml(s.color || '#4F46E5')}"></span>${escHtml(s.label || '')}</span>
        <strong>${escHtml(s.display != null ? s.display : val)} <small class="muted">(${pct}%)</small></strong>
      </div>`;
    }).join('');
    return `<div class="saas-chart-card">
      <div class="saas-chart-head">
        <h3>${escHtml(title)}</h3>
        ${subtitle ? `<small>${escHtml(subtitle)}</small>` : ''}
      </div>
      <div class="saas-donut-wrap">
        <span class="sr-only">${escHtml(title)}: ${escHtml(centerValue)} ${escHtml(centerLabel)}. ${valid.map(s => `${s.label}: ${s.display != null ? s.display : s.value}`).join(', ')}</span>
        <svg class="saas-donut-svg" viewBox="0 0 132 132" aria-hidden="true">
          <circle cx="66" cy="66" r="${r}" fill="none" stroke="rgba(148,163,184,0.22)" stroke-width="14" />
          ${arcs}
          <text x="66" y="63" text-anchor="middle" font-size="21" font-weight="800" fill="currentColor">${escHtml(centerValue)}</text>
          ${centerLabel ? `<text x="66" y="81" text-anchor="middle" font-size="10.5" font-weight="600" fill="#64748B">${escHtml(centerLabel)}</text>` : ''}
        </svg>
        <div class="saas-legend">${legend || '<div class="muted" style="font-size:12.5px">No data recorded yet.</div>'}</div>
      </div>
    </div>`;
  }

  function barBreakdownCard({ title = '', subtitle = '', items = [] } = {}) {
    const list = Array.isArray(items) ? items : [];
    const maxVal = list.reduce((m, it) => Math.max(m, Number(it.max != null ? it.max : it.value || 0)), 0) || 1;
    const rows = list.map(it => {
      const val = Number(it.value || 0);
      const denom = Number(it.max || maxVal) || 1;
      const pct = Math.max(0, Math.min(100, Math.round((val / denom) * 100)));
      const bg = it.color ? `background:${escHtml(it.color)}` : '';
      return `<div class="saas-bar-item">
        <span class="saas-bar-name" title="${escHtml(it.label || '')}">${escHtml(it.label || '')}</span>
        <div class="saas-bar-track"><div class="saas-bar-fill" style="width:${pct}%;${bg}"></div></div>
        <span class="saas-bar-val">${escHtml(it.display != null ? it.display : val)}</span>
      </div>`;
    }).join('');
    return `<div class="saas-chart-card">
      <div class="saas-chart-head">
        <h3>${escHtml(title)}</h3>
        ${subtitle ? `<small>${escHtml(subtitle)}</small>` : ''}
      </div>
      <div class="saas-bar-list">${rows || '<div class="muted" style="font-size:12.5px">No breakdown records available.</div>'}</div>
    </div>`;
  }

  function areaOverviewCard({ title = '', subtitle = '', headline = '', headlineSub = '', points = [], focusIndex = -1 } = {}) {
    const pts = (Array.isArray(points) && points.length ? points : [{ label: 'Now', value: 0 }]).map(p => ({
      label: String(p.label || ''),
      value: Math.max(0, Math.min(100, Number(p.value || 0))),
      display: p.display != null ? String(p.display) : `${Math.round(Number(p.value || 0))}%`,
    }));
    const W = 520, H = 165, padL = 38, padR = 18, padT = 20, padB = 26;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const n = pts.length;
    const coords = pts.map((p, i) => {
      const x = n === 1 ? padL + plotW / 2 : padL + (i / (n - 1)) * plotW;
      const y = padT + (1 - p.value / 100) * plotH;
      return { ...p, x, y };
    });
    const smoothPath = coords.map((pt, i, arr) => {
      if (i === 0) return `M ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`;
      const prev = arr[i - 1];
      const cx = ((prev.x + pt.x) / 2).toFixed(1);
      return `C ${cx} ${prev.y.toFixed(1)}, ${cx} ${pt.y.toFixed(1)}, ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`;
    }).join(' ');
    const areaPath = coords.length
      ? `${smoothPath} L ${coords[coords.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`
      : '';
    const fIdx = focusIndex >= 0 && focusIndex < coords.length ? focusIndex : Math.max(0, coords.length - 1);
    const focus = coords[fIdx] || { x: padL, y: padT + plotH, label: '', display: '0%' };
    const tipX = Math.max(padL + 36, Math.min(W - 86, focus.x - 42));
    const tipY = Math.max(4, focus.y - 36);
    const gridTicks = [0, 50, 100].map(v => {
      const y = (padT + (1 - v / 100) * plotH).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(255,255,255,0.14)" stroke-dasharray="3 4" />
        <text x="${padL - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="10" fill="rgba(226,232,240,0.75)">${v}%</text>`;
    }).join('');
    const xLabels = coords.map(c =>
      `<text x="${c.x.toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10.5" font-weight="600" fill="rgba(241,245,249,0.86)">${escHtml(c.label)}</text>`
    ).join('');
    return `<div class="saas-chart-card">
      <div class="saas-chart-head">
        <h3>${escHtml(title)}</h3>
        ${subtitle ? `<span class="saas-pill-chip">${escHtml(subtitle)}</span>` : ''}
      </div>
      ${headline ? `<div class="saas-area-headline"><b>${escHtml(headline)}</b>${headlineSub ? `<span>${escHtml(headlineSub)}</span>` : ''}</div>` : ''}
      <span class="sr-only">${escHtml(title)}: ${escHtml(headline)} ${escHtml(headlineSub)}. Breakdown: ${pts.map(p => `${p.label} ${p.display}`).join(', ')}</span>
      <svg class="saas-area-svg" viewBox="0 0 ${W} ${H}" aria-hidden="true">
        <defs>
          <linearGradient id="luminaAreaFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.34" />
            <stop offset="100%" stop-color="#38BDF8" stop-opacity="0.02" />
          </linearGradient>
        </defs>
        ${gridTicks}
        ${areaPath ? `<path d="${areaPath}" fill="url(#luminaAreaFill)" />` : ''}
        ${smoothPath ? `<path d="${smoothPath}" fill="none" stroke="#FFFFFF" stroke-width="2.6" stroke-linecap="round" />` : ''}
        <line x1="${focus.x.toFixed(1)}" y1="${focus.y.toFixed(1)}" x2="${focus.x.toFixed(1)}" y2="${(padT + plotH).toFixed(1)}" stroke="rgba(255,255,255,0.45)" stroke-width="1.2" />
        <circle cx="${focus.x.toFixed(1)}" cy="${focus.y.toFixed(1)}" r="5" fill="#FFFFFF" stroke="#4F46E5" stroke-width="2.5" />
        <g transform="translate(${tipX.toFixed(1)}, ${tipY.toFixed(1)})">
          <rect width="84" height="28" rx="8" fill="rgba(15, 23, 64, 0.72)" stroke="rgba(255,255,255,0.42)" />
          <text x="42" y="12" text-anchor="middle" font-size="8.5" fill="rgba(226,232,240,0.88)">${escHtml(focus.label)}</text>
          <text x="42" y="23" text-anchor="middle" font-size="10.5" font-weight="800" fill="#FFFFFF">${escHtml(focus.display)}</text>
        </g>
        ${xLabels}
      </svg>
    </div>`;
  }

  window.ErpUiKit = {
    clearFieldError,
    setFieldError,
    validateFormInline,
    showFormError,
    setBusy,
    sortRows,
    paginateRows,
    wirePager,
    bindAccessibleLabels,
    statusBadge,
    kpiCard,
    sectionHeader,
    breadcrumbs,
    progressBar,
    timeline,
    skeletonCards,
    skeletonRows,
    openDrawer,
    closeDrawer,
    animateRowHighlight,
    moduleCard,
    donutChartCard,
    barBreakdownCard,
    areaOverviewCard,
  };

  window.EduPortalUI = {
    ...window.ErpUiKit,
    EduPortalLayout: () => document.getElementById('app-view'),
    EduPortalHeader: () => document.querySelector('.topbar'),
    EduPortalSidebar: () => document.getElementById('sidebar'),
    EduPortalMascot: (el, opts) => window.SmartOwl?.mount(el, opts),
    EduPortalGlassCard: (html, cls = '') => `<div class="card edu-glass-card ${escHtml(cls)}">${html}</div>`,
    EduPortalModuleCard: moduleCard,
    EduPortalAnimatedButton: setBusy,
    EduPortalLoading: skeletonCards,
    EduPortalSuccess: (title, msg) => window.SmartOwl?.flashFeedback({ state: 'success', title, message: msg }),
    EduPortalError: (title, msg) => window.SmartOwl?.flashFeedback({ state: 'error', title, message: msg }),
    EduPortalEmptyState: opts => window.PortalBridge?.renderEmpty(opts) || '',
    EduPortalNotification: (msg, type = 'info') => window.PortalBridge?.toast(msg, type),
    EduPortalPageTransition: () => document.getElementById('page'),
    EduPortalConfirmDialog: (title, msg, okText, icon) => window.PortalBridge?.confirmBox(title, msg, okText, icon),
  };
})();
