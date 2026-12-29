/* Fuleswari EduPortal — Legal Policy Centre, Consent UI, Cookie Preferences & Governance */
(() => {
  'use strict';

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ic = (n, cls) => (window.icon ? window.icon(n, cls) : '');
  const COOKIE_PREF_KEY = 'edtech-cookie-prefs-v1';

  async function reqJson(method, url, body = null) {
    const res = await fetch(url, {
      method,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
      body: body !== null ? JSON.stringify(body) : undefined,
    });
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text }; }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function getSavedCookiePrefs() {
    try {
      const raw = localStorage.getItem(COOKIE_PREF_KEY);
      if (raw) return JSON.parse(raw);
    } catch { /* ignore */ }
    return { essential_accepted: true, preferences_accepted: true, analytics_accepted: false, external_embeds_accepted: false, saved: false };
  }

  function getOrCreateVisitorKey() {
    try {
      let k = localStorage.getItem('edtech-visitor-ref');
      if (!k) {
        k = 'v_' + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
        localStorage.setItem('edtech-visitor-ref', k);
      }
      return k;
    } catch {
      return 'visitor-session';
    }
  }

  function applyCookiePrefsLocally(prefs) {
    try {
      localStorage.setItem(COOKIE_PREF_KEY, JSON.stringify({ ...prefs, saved: true }));
      if (!prefs.preferences_accepted) {
        ['edtech-theme', 'edtech-appearance', 'edtech-sb-compact', 'edtech-sb-groups', 'erp_lang'].forEach(k => {
          try { localStorage.removeItem(k); } catch { /* ignore */ }
        });
      }
    } catch { /* ignore */ }
  }

  function renderConsentBlock({
    checkboxId = 'consent-privacy-cb',
    purposeCode = 'GENERAL_PROCESSING',
    purposeLabel = 'Account & Institutional Record Processing',
    consentText = 'I have read the Privacy Policy and understand how my personal information will be collected and used for the stated purpose.',
    includeGuardian = false,
    guardianNameId = 'consent-guardian-name',
    guardianRelId = 'consent-guardian-rel',
    guardianName = '',
    guardianRelation = '',
    required = false,
  } = {}) {
    return `
      <div class="legal-consent-box" data-consent-box="1" data-purpose-code="${esc(purposeCode)}" data-purpose-label="${esc(purposeLabel)}">
        <div class="legal-consent-head">
          <strong>${ic('shield')} Privacy &amp; Purpose-Specific Consent</strong>
          <span class="badge indigo">${esc(purposeLabel)}</span>
        </div>
        ${includeGuardian ? `
          <div class="grid g-2" style="gap:8px;margin-bottom:8px">
            <div class="fg">
              <label for="${esc(guardianNameId)}">Parent / Guardian Authorising Consent (Optional for Portal Access)</label>
              <input id="${esc(guardianNameId)}" type="text" class="input" value="${esc(guardianName)}" placeholder="Full name of Parent / Guardian">
            </div>
            <div class="fg">
              <label for="${esc(guardianRelId)}">Relationship to Student</label>
              <input id="${esc(guardianRelId)}" type="text" class="input" value="${esc(guardianRelation)}" placeholder="e.g. Father, Mother, Legal Guardian">
            </div>
          </div>
        ` : ''}
        <label class="legal-consent-check" for="${esc(checkboxId)}">
          <input type="checkbox" id="${esc(checkboxId)}" name="${esc(checkboxId)}"${required ? ' required' : ''}>
          <span>${esc(consentText)} ${required ? '<span class="req" aria-label="Required">*</span>' : '<span class="muted">(Optional — never bundled or pre-checked)</span>'}</span>
        </label>
        <div class="legal-consent-links">
          <button type="button" class="auth-switch-link" data-legal-open="privacy-policy">Read Privacy Policy</button>
          <span aria-hidden="true">·</span>
          <button type="button" class="auth-switch-link" data-legal-open="terms-of-use">Read Terms of Use</button>
          <span aria-hidden="true">·</span>
          <button type="button" class="auth-switch-link" data-legal-open="user-consent-policy">Consent &amp; Child Privacy Rules</button>
        </div>
      </div>
    `;
  }

  function wireLegalTriggers(root = document) {
    if (!root) return;
    root.querySelectorAll('[data-legal-open]').forEach(btn => {
      if (btn.dataset.legalBound) return;
      btn.dataset.legalBound = '1';
      btn.addEventListener('click', e => {
        e.preventDefault();
        openLegalCentre(btn.dataset.legalOpen || 'privacy-policy', btn.dataset.legalTab || 'policies');
      });
    });
    root.querySelectorAll('[data-cookie-prefs]').forEach(btn => {
      if (btn.dataset.cookieBound) return;
      btn.dataset.cookieBound = '1';
      btn.addEventListener('click', e => {
        e.preventDefault();
        openCookiePreferences();
      });
    });
  }

  function openStandaloneDialog({ title, bodyHtml, width = '960px', onMount }) {
    const prevFocus = document.activeElement;
    const host = document.createElement('div');
    host.className = 'modal-bg open legal-modal-bg';
    host.innerHTML = `
      <div class="modal legal-modal" role="dialog" aria-modal="true" aria-labelledby="legal-dlg-title" style="width:min(${esc(width)},96vw);max-height:92vh;display:flex;flex-direction:column">
        <div class="modal-h">
          <h3 id="legal-dlg-title">${title}</h3>
          <div style="display:flex;gap:8px;align-items:center">
            <button type="button" class="btn btn-ghost btn-sm legal-print-btn" aria-label="Print current legal document">${ic('print')} <span>Print</span></button>
            <button type="button" class="icon-btn legal-close-btn" aria-label="Close legal dialog">${ic('x')}</button>
          </div>
        </div>
        <div class="modal-b legal-modal-body" style="overflow-y:auto;flex:1;padding:18px 20px">${bodyHtml}</div>
      </div>
    `;
    document.body.appendChild(host);
    const cleanup = () => {
      document.removeEventListener('keydown', onKey);
      host.remove();
      if (prevFocus && typeof prevFocus.focus === 'function') prevFocus.focus();
    };
    const onKey = e => { if (e.key === 'Escape') cleanup(); };
    document.addEventListener('keydown', onKey);
    host.addEventListener('click', e => { if (e.target === host) cleanup(); });
    host.querySelector('.legal-close-btn')?.addEventListener('click', cleanup);
    host.querySelector('.legal-print-btn')?.addEventListener('click', () => window.print());
    if (typeof onMount === 'function') onMount(host, cleanup);
    host.querySelector('.legal-close-btn')?.focus();
    return { el: host, close: cleanup };
  }

  async function openCookiePreferences() {
    const cur = getSavedCookiePrefs();
    let auditRows = [];
    try {
      const c = await reqJson('GET', '/api/legal/centre');
      auditRows = c.cookies_and_storage || [];
    } catch { auditRows = []; }

    openStandaloneDialog({
      title: `${ic('lock')} Cookie &amp; Browser Storage Preferences`,
      width: '680px',
      bodyHtml: `
        <div class="legal-cookie-intro">
          <p><strong>No Advertising or Tracking Cookies:</strong> An audit of Fuleswari EduPortal confirms only <strong>1 essential session cookie</strong> (<code>sid</code>) is issued by the server. Optional UI preferences stay locally in your browser.</p>
        </div>
        <div class="legal-pref-cards">
          <div class="legal-pref-row">
            <div>
              <strong>Essential Authentication Cookie (<code>sid</code>)</strong>
              <p class="muted">Required for login security, CSRF session integrity &amp; role access control (HttpOnly, SameSite=Strict).</p>
            </div>
            <span class="badge green">Always Active</span>
          </div>
          <label class="legal-pref-row" for="ck-pref-ui">
            <div>
              <strong>UI, Language &amp; Accessibility Preferences (<code>localStorage</code>)</strong>
              <p class="muted">Stores selected palette, Light/Dark appearance, Assamese/English toggle &amp; animation setting.</p>
            </div>
            <input type="checkbox" id="ck-pref-ui" ${cur.preferences_accepted !== false ? 'checked' : ''}>
          </label>
          <div class="legal-pref-row">
            <div>
              <strong>Analytics &amp; Advertising Trackers</strong>
              <p class="muted">Disabled across this school portal to protect student privacy.</p>
            </div>
            <span class="badge">Not Used (0)</span>
          </div>
        </div>
        ${auditRows.length ? `
          <details style="margin:12px 0">
            <summary style="cursor:pointer;font-weight:700;font-size:13px">View Audited Cookie &amp; Browser Storage Inventory (${auditRows.length})</summary>
            <div class="table-wrap" style="margin-top:8px">
              <table class="tbl"><thead><tr><th>Key / Cookie</th><th>Category</th><th>Purpose</th></tr></thead><tbody>
                ${auditRows.map(r => `<tr><td><code>${esc(r.name)}</code></td><td>${esc(r.category)}</td><td>${esc(r.purpose)}</td></tr>`).join('')}
              </tbody></table>
            </div>
          </details>
        ` : ''}
        <div id="ck-save-status" class="muted" style="font-size:12.5px;min-height:18px;margin-bottom:10px" role="status"></div>
        <div class="legal-cookie-actions">
          <button type="button" class="btn btn-primary" id="ck-accept-all">Accept Essential &amp; UI Preferences</button>
          <button type="button" class="btn btn-ghost" id="ck-reject-opt">Reject Optional Storage (Essential Only)</button>
          <button type="button" class="btn btn-ghost" id="ck-save-custom">Save Selected Choices</button>
        </div>
      `,
      onMount: (dlg, close) => {
        const persist = async prefs => {
          const stEl = dlg.querySelector('#ck-save-status');
          applyCookiePrefsLocally(prefs);
          try {
            await reqJson('POST', '/api/legal/cookie-preferences', { ...prefs, visitor_key: getOrCreateVisitorKey() });
            if (stEl) stEl.textContent = 'Preferences saved securely.';
            window.PortalBridge?.toast('Cookie & storage preferences saved.', 'success');
            setTimeout(close, 350);
          } catch (ex) {
            if (stEl) stEl.textContent = ex.message || 'Saved locally.';
          }
        };
        dlg.querySelector('#ck-accept-all')?.addEventListener('click', () => persist({ preferences_accepted: true, external_embeds_accepted: false }));
        dlg.querySelector('#ck-reject-opt')?.addEventListener('click', () => persist({ preferences_accepted: false, external_embeds_accepted: false }));
        dlg.querySelector('#ck-save-custom')?.addEventListener('click', () => {
          const uiOk = Boolean(dlg.querySelector('#ck-pref-ui')?.checked);
          persist({ preferences_accepted: uiOk, external_embeds_accepted: false });
        });
      },
    });
  }

  async function openLegalCentre(initialSlug = 'privacy-policy', initialTab = 'policies') {
    const dlgRef = openStandaloneDialog({
      title: `${ic('shield')} Fuleswari EduPortal — Legal, Privacy &amp; Compliance Centre`,
      width: '1080px',
      bodyHtml: `<div class="muted" style="padding:24px;text-align:center">Loading Legal &amp; Compliance Centre…</div>`,
    });
    const host = dlgRef.el.querySelector('.legal-modal-body');

    let data;
    try {
      data = await reqJson('GET', '/api/legal/centre');
    } catch (ex) {
      host.innerHTML = `<div class="empty"><h3>Unable to load Legal Centre</h3><p>${esc(ex.message)}</p></div>`;
      return;
    }

    const policies = data.policies || [];
    const cfg = data.config || {};
    let activeView = initialTab || 'policies';
    let activeSlug = policies.some(p => p.slug === initialSlug) ? initialSlug : (policies[0]?.slug || 'privacy-policy');
    let searchQ = '';

    function statusBadgeHtml(st) {
      if (st === 'APPROVED') return '<span class="badge green">Approved by School Authority</span>';
      if (st === 'UNDER_LEGAL_REVIEW') return '<span class="badge amber">Under Legal Review</span>';
      return '<span class="badge amber">Draft — Pending School Authority &amp; Legal Review</span>';
    }

    function render() {
      const topTabs = [
        { id: 'policies', label: 'Legal Policies (12)' },
        { id: 'inventory', label: 'Data Minimisation Inventory' },
        { id: 'cookies', label: 'Cookies & Storage' },
        { id: 'thirdparty', label: 'Third-Party Embeds' },
        { id: 'copyright', label: 'Copyright & Assets' },
        { id: 'grievance', label: 'Submit Grievance / Removal' },
      ];
      const filteredPols = searchQ
        ? policies.filter(p =>
            p.title.toLowerCase().includes(searchQ) ||
            p.summary.toLowerCase().includes(searchQ) ||
            (p.sections || []).some(s => s.heading.toLowerCase().includes(searchQ) || s.body.toLowerCase().includes(searchQ))
          )
        : policies;
      const currentPol = policies.find(p => p.slug === activeSlug) || policies[0];

      let mainHtml = '';
      if (activeView === 'policies') {
        mainHtml = `
          <div class="legal-centre-layout">
            <aside class="legal-nav-rail" aria-label="Legal policy list">
              <label for="legal-search-inp" class="sr-only">Search legal policies</label>
              <input id="legal-search-inp" type="search" class="input" value="${esc(searchQ)}" placeholder="Search policies…" style="margin-bottom:8px">
              <div class="legal-pol-list">
                ${filteredPols.map(p => `
                  <button type="button" class="legal-pol-btn${p.slug === activeSlug ? ' active' : ''}" data-pol-slug="${esc(p.slug)}">
                    <span>${esc(p.title)}</span>
                    <small>${esc(p.version)}</small>
                  </button>
                `).join('') || '<p class="muted" style="font-size:12px">No policy matches your search.</p>'}
              </div>
            </aside>
            <article class="legal-pol-doc legal-print-area" aria-live="polite">
              <div class="legal-doc-meta">
                <div>
                  <h2>${esc(currentPol.title)}</h2>
                  <p class="muted">${esc(currentPol.summary)}</p>
                </div>
                <div class="legal-meta-badges">
                  ${statusBadgeHtml(currentPol.review_status)}
                  <span class="badge indigo">Version: ${esc(currentPol.version)}</span>
                  <span class="badge">Effective: ${esc(currentPol.effective_date || 'Pending Approval')}</span>
                  <span class="badge">Last Updated: ${esc(currentPol.last_updated || '—')}</span>
                </div>
              </div>
              <div class="legal-contact-banner">
                <strong>${esc(cfg.institution_name || 'Fuleswari Girls’ HS School')}</strong> · ${esc(cfg.location || 'Sivasagar, Assam')}<br>
                <span>Grievance / Data Privacy Officer: ${esc(cfg.privacy_officer_name)} · Email: ${esc(cfg.grievance_email)} · Phone: ${esc(cfg.grievance_phone)}</span>
              </div>
              <div class="legal-sections">
                ${(currentPol.sections || []).map(sec => `
                  <section class="legal-sec-item">
                    <h3>${esc(sec.heading)}</h3>
                    <p>${esc(sec.body).replace(/\n/g, '<br>')}</p>
                  </section>
                `).join('')}
              </div>
              <details class="legal-hist-box">
                <summary>Policy Change History (${(currentPol.change_history || []).length})</summary>
                <ul>
                  ${(currentPol.change_history || []).map(h => `<li><strong>${esc(h.version || '')}</strong> (${esc(h.date || '')}) — ${esc(h.note || '')}</li>`).join('')}
                </ul>
              </details>
            </article>
          </div>
        `;
      } else if (activeView === 'inventory') {
        mainHtml = `
          <div class="legal-print-area">
            <h3>Data Minimisation &amp; Purpose Inventory</h3>
            <p class="muted">Principle: Collect only the data necessary for the specific school purpose. High-risk identifiers remain optional &amp; masked where supported.</p>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Module</th><th>Required / Core Fields</th><th>Optional / Sensitive Fields</th><th>Classification &amp; Purpose</th><th>Authorised Roles</th><th>Retention</th></tr></thead>
              <tbody>${(data.data_inventory || []).map(d => `
                <tr>
                  <td><strong>${esc(d.module)}</strong><div class="muted">${esc(d.table)}</div></td>
                  <td>${esc(d.fields)}</td>
                  <td>${esc(d.optional_sensitive_fields)}</td>
                  <td><span class="badge indigo">${esc(d.classification)}</span><div style="margin-top:4px">${esc(d.purpose)}</div></td>
                  <td>${esc(d.authorized_roles)}</td>
                  <td>${esc(d.retention)}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>
          </div>
        `;
      } else if (activeView === 'cookies') {
        mainHtml = `
          <div class="legal-print-area">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
              <div><h3 style="margin:0">Audited Cookies &amp; Client Storage Register</h3><p class="muted" style="margin:4px 0 0">Zero advertising, analytics, or third-party tracking cookies are present.</p></div>
              <button type="button" class="btn btn-primary btn-sm" id="lc-open-cookie-mgr">Manage Cookie Preferences</button>
            </div>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Cookie / Key</th><th>Type</th><th>Category</th><th>Purpose</th><th>Duration</th></tr></thead>
              <tbody>${(data.cookies_and_storage || []).map(c => `
                <tr>
                  <td><code>${esc(c.name)}</code></td>
                  <td>${esc(c.storage_type)}</td>
                  <td><span class="badge ${c.essential ? 'green' : 'indigo'}">${esc(c.category)}</span></td>
                  <td>${esc(c.purpose)}</td>
                  <td>${esc(c.duration)}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>
          </div>
        `;
      } else if (activeView === 'thirdparty') {
        mainHtml = `
          <div class="legal-print-area">
            <h3>Third-Party Services &amp; Embedded Content Register</h3>
            <p class="muted">Portal enforces strict <code>default-src 'self'; script-src 'self'; connect-src 'self'</code> CSP. No external fonts, maps, YouTube iframes, or tracking pixels are embedded.</p>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>ID</th><th>Service / Provider</th><th>Status</th><th>Data Shared &amp; Safeguard</th></tr></thead>
              <tbody>${(data.third_party_services || []).map(t => `
                <tr>
                  <td><code>${esc(t.service_id)}</code></td>
                  <td><strong>${esc(t.provider)}</strong><div class="muted">${esc(t.service_url)}</div></td>
                  <td><span class="badge amber">${esc(t.status)}</span></td>
                  <td><div><strong>Purpose:</strong> ${esc(t.purpose)}</div><div><strong>Shared:</strong> ${esc(t.data_shared)}</div><div class="muted">${esc(t.review_notes)}</div></td>
                </tr>`).join('')}
              </tbody>
            </table></div>
          </div>
        `;
      } else if (activeView === 'copyright') {
        mainHtml = `
          <div class="legal-print-area">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
              <div><h3 style="margin:0">Copyright &amp; Media Asset Attribution Register</h3><p class="muted" style="margin:4px 0 0">Audited institutional emblems, illustrations, inline vector artwork &amp; upload controls.</p></div>
              <button type="button" class="btn btn-ghost btn-sm" id="lc-goto-removal">Request Image / Content Removal</button>
            </div>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>ID</th><th>Asset Path</th><th>Title &amp; Origin</th><th>License Status</th><th>Alt Text &amp; Notes</th></tr></thead>
              <tbody>${(data.asset_register || []).map(a => `
                <tr>
                  <td><code>${esc(a.asset_id)}</code></td>
                  <td><code>${esc(a.path)}</code></td>
                  <td><strong>${esc(a.title)}</strong><div class="muted">${esc(a.source_origin)}</div></td>
                  <td><span class="badge indigo">${esc(a.license_status)}</span></td>
                  <td><div>${esc(a.alt_text_standard)}</div><div class="muted">${esc(a.notes)}</div></td>
                </tr>`).join('')}
              </tbody>
            </table></div>
          </div>
        `;
      } else {
        mainHtml = `
          <div>
            <h3>Privacy Grievance, Data Correction &amp; Copyright Removal Form</h3>
            <p class="muted">Use this form to submit a personal data correction request, consent withdrawal request, accessibility barrier report, or copyright/image removal notice.</p>
            <div class="legal-contact-banner" style="margin-bottom:12px">
              <strong>Officer:</strong> ${esc(cfg.privacy_officer_name)} · <strong>Email:</strong> ${esc(cfg.grievance_email)} · <strong>Phone:</strong> ${esc(cfg.grievance_phone)}
            </div>
            <form id="lc-grv-form" class="grid g-2" style="gap:10px" novalidate>
              <div class="fg"><label for="grv-name">Your Full Name <span class="req">*</span></label><input id="grv-name" name="requester_name" class="input" required placeholder="Full Name"></div>
              <div class="fg"><label for="grv-contact">Email or Phone Number <span class="req">*</span></label><input id="grv-contact" name="contact_info" class="input" required placeholder="Official contact"></div>
              <div class="fg"><label for="grv-cat">Request Category <span class="req">*</span></label>
                <select id="grv-cat" name="category" class="input">
                  <option value="PRIVACY">Privacy / Data Protection Inquiry</option>
                  <option value="DATA_CORRECTION">Data Access or Correction Request</option>
                  <option value="CONSENT_WITHDRAWAL">Consent Withdrawal Request</option>
                  <option value="COPYRIGHT_REMOVAL">Copyright / Image Removal Request</option>
                  <option value="ACCESSIBILITY">Accessibility Support / Barrier Report</option>
                  <option value="GENERAL">General Legal / Terms Inquiry</option>
                </select>
              </div>
              <div class="fg"><label for="grv-asset">Record / Asset / Page Reference (Optional)</label><input id="grv-asset" name="asset_ref" class="input" placeholder="e.g. Student UID or Page/Image path"></div>
              <div class="fg full"><label for="grv-det">Request Details <span class="req">*</span></label><textarea id="grv-det" name="details" class="input" rows="4" required placeholder="Describe your request clearly (at least 10 characters)"></textarea></div>
              <div class="fg full">
                <div id="lc-grv-msg" class="muted" role="status" style="margin-bottom:8px"></div>
                <button type="submit" class="btn btn-primary">Submit Grievance / Request</button>
              </div>
            </form>
          </div>
        `;
      }

      host.innerHTML = `
        <div class="erp-tabs" role="tablist" style="margin-bottom:14px">
          ${topTabs.map(t => `<button type="button" class="erp-tab${activeView === t.id ? ' active' : ''}" data-lc-tab="${t.id}" role="tab" aria-selected="${activeView === t.id}">${esc(t.label)}</button>`).join('')}
        </div>
        ${mainHtml}
      `;

      host.querySelectorAll('[data-lc-tab]').forEach(b => b.addEventListener('click', () => { activeView = b.dataset.lcTab; render(); }));
      host.querySelectorAll('[data-pol-slug]').forEach(b => b.addEventListener('click', () => { activeSlug = b.dataset.polSlug; render(); }));
      const sInp = host.querySelector('#legal-search-inp');
      if (sInp) {
        sInp.addEventListener('input', () => { searchQ = sInp.value.trim().toLowerCase(); render(); host.querySelector('#legal-search-inp')?.focus(); });
      }
      host.querySelector('#lc-open-cookie-mgr')?.addEventListener('click', () => openCookiePreferences());
      host.querySelector('#lc-goto-removal')?.addEventListener('click', () => {
        activeView = 'grievance';
        render();
        const cat = host.querySelector('#grv-cat');
        if (cat) cat.value = 'COPYRIGHT_REMOVAL';
      });
      host.querySelector('#lc-grv-form')?.addEventListener('submit', async ev => {
        ev.preventDefault();
        const msgEl = host.querySelector('#lc-grv-msg');
        const fd = Object.fromEntries(new FormData(ev.target));
        try {
          const res = await reqJson('POST', '/api/legal/grievance', fd);
          ev.target.reset();
          if (msgEl) msgEl.innerHTML = `<span class="badge green">Ticket ${esc(res.grievance?.ticket_no)} Created</span> Your request has been logged for review by the School Authority.`;
        } catch (ex) {
          if (msgEl) msgEl.innerHTML = `<span class="badge red">Error</span> ${esc(ex.message)}`;
        }
      });
    }

    render();
  }

  async function renderLegalGovernanceSection(el) {
    const B = window.PortalBridge;
    const { api, toast, can } = B;
    const isAdmin = can(['super_admin', 'principal']);
    let subTab = 'matrix';
    let gov;
    try {
      gov = await api('GET', '/api/erp/compliance/governance');
    } catch (ex) {
      el.innerHTML = `<div class="empty"><h3>Unable to load Compliance Governance</h3><p>${esc(ex.message)}</p></div>`;
      return;
    }

    function draw() {
      const cfg = gov.config || {};
      const ps = gov.policy_summary || { total: 12, approved: 0, pending_review: 12 };
      const hyg = gov.retention_hygiene || {};
      const subTabs = [
        { id: 'matrix', label: 'Legal Applicability Matrix' },
        { id: 'risks', label: `Risk Register (${(gov.risk_register || []).length})` },
        { id: 'retention', label: 'Data Retention & Cleanup' },
        { id: 'policies', label: `Policy Sign-Off & Contact (${ps.approved}/${ps.total})` },
        { id: 'consents', label: `Consents & Grievances (${(gov.grievances || []).length})` },
      ];

      let body = '';
      if (subTab === 'matrix') {
        body = `
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Law / Standard</th><th>Portal Applicability &amp; Modules</th><th>Implemented Controls &amp; Evidence</th><th>Status</th><th>Responsible</th></tr></thead>
            <tbody>${(gov.legal_applicability_matrix || []).map(m => `
              <tr>
                <td><strong>${esc(m.law)}</strong></td>
                <td><div>${esc(m.applicability)}</div><small class="muted">${esc(m.functionality)}</small></td>
                <td><div>${esc(m.required_control)}</div><small class="muted">Evidence: ${esc(m.evidence)}</small></td>
                <td><span class="badge ${m.status.includes('VERIFIED') || m.status.includes('IMPLEMENTED') ? 'indigo' : 'amber'}">${esc(m.status)}</span></td>
                <td>${esc(m.responsible)}</td>
              </tr>`).join('')}
            </tbody>
          </table></div>
        `;
      } else if (subTab === 'risks') {
        body = `
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Risk ID</th><th>Category &amp; Description</th><th>Severity / Likelihood / Impact</th><th>Mitigation Controls</th><th>Owner &amp; Status</th></tr></thead>
            <tbody>${(gov.risk_register || []).map(r => `
              <tr>
                <td><code>${esc(r.risk_id)}</code></td>
                <td><strong>${esc(r.category)}</strong><div>${esc(r.description)}</div></td>
                <td><span class="badge ${r.severity === 'HIGH' ? 'red' : 'amber'}">${esc(r.severity)}</span> · L:${esc(r.likelihood)} / I:${esc(r.impact)}</td>
                <td>${esc(r.mitigation)}</td>
                <td><div><strong>${esc(r.owner)}</strong></div><span class="badge ${r.status.includes('OPEN') ? 'amber' : 'green'}">${esc(r.status)}</span></td>
              </tr>`).join('')}
            </tbody>
          </table></div>
        `;
      } else if (subTab === 'retention') {
        body = `
          <div class="card" style="margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
              <div>
                <h4 style="margin:0">Token &amp; Ephemeral Storage Hygiene (Statutory Student Records Preserved)</h4>
                <p class="muted" style="margin:4px 0 0">Expired sessions found: <strong>${hyg.expired_sessions_found ?? 0}</strong> · Expired/used reset tokens: <strong>${hyg.expired_resets_found ?? 0}</strong> · Inactive accounts: <strong>${hyg.inactive_accounts_count ?? 0}</strong></p>
              </div>
              ${isAdmin ? `<button type="button" class="btn btn-primary btn-sm" id="gov-run-hygiene">Purge Expired Ephemeral Tokens</button>` : ''}
            </div>
          </div>
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Category</th><th>Retention Rule</th><th>Years (0=Rule/Event)</th><th>Statutory Basis &amp; Method</th><th>Action</th></tr></thead>
            <tbody>${(gov.retention_policies || []).map(rp => `
              <tr>
                <td><strong>${esc(rp.category_label)}</strong><div class="muted"><code>${esc(rp.category_code)}</code></div></td>
                <td>${esc(rp.retention_rule)}</td>
                <td>${isAdmin ? `<input type="number" class="input gov-ret-yrs" data-ret-code="${esc(rp.category_code)}" value="${esc(rp.retention_years)}" min="0" max="100" style="width:78px">` : esc(rp.retention_years)}</td>
                <td><div>${esc(rp.statutory_basis)}</div><span class="badge">${esc(rp.deletion_method)}</span> · <small>${esc(rp.review_status)}</small></td>
                <td>${isAdmin ? `<button type="button" class="btn btn-ghost btn-sm gov-ret-save" data-ret-save="${esc(rp.category_code)}">Save Schedule</button>` : '<span class="muted">Read-only</span>'}</td>
              </tr>`).join('')}
            </tbody>
          </table></div>
        `;
      } else if (subTab === 'policies') {
        body = `
          <div class="grid g-2" style="margin-bottom:14px">
            <div class="card" style="margin:0">
              <h4 style="margin:0 0 8px">Official Privacy &amp; Grievance Officer Configuration</h4>
              <p class="muted" style="font-size:12.5px;margin:0 0 10px">Configure verified institutional officer details. Placeholders remain clearly labelled until updated by School Authority.</p>
              <form id="gov-contact-form" class="grid g-2" style="gap:8px">
                <div class="fg"><label for="gc-name">Officer Name</label><input id="gc-name" name="privacy_officer_name" class="input" value="${esc(cfg.privacy_officer_name || '')}"></div>
                <div class="fg"><label for="gc-desig">Designation</label><input id="gc-desig" name="privacy_officer_designation" class="input" value="${esc(cfg.privacy_officer_designation || '')}"></div>
                <div class="fg"><label for="gc-email">Official Grievance Email</label><input id="gc-email" name="grievance_email" class="input" value="${esc(cfg.grievance_email || '')}"></div>
                <div class="fg"><label for="gc-phone">Official Phone</label><input id="gc-phone" name="grievance_phone" class="input" value="${esc(cfg.grievance_phone || '')}"></div>
                <div class="fg full"><label for="gc-addr">School Office Address</label><input id="gc-addr" name="office_address" class="input" value="${esc(cfg.office_address || '')}"></div>
                ${isAdmin ? `<div class="fg full"><button type="submit" class="btn btn-primary btn-sm">Save Officer Contact Details</button></div>` : ''}
              </form>
            </div>
            <div class="card" style="margin:0">
              <h4 style="margin:0 0 8px">Policy Review Summary</h4>
              <p class="muted">Approved by Competent Authority: <strong>${ps.approved} / ${ps.total}</strong> · Pending Review: <strong>${ps.pending_review}</strong></p>
              <button type="button" class="btn btn-ghost btn-sm" id="gov-open-centre">Open Full Legal &amp; Policy Centre (12 Policies)</button>
            </div>
          </div>
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Policy</th><th>Version &amp; Effective Date</th><th>Review Status</th>${isAdmin ? '<th>Authority Review</th>' : ''}</tr></thead>
            <tbody>${(gov.policies || []).map(p => `
              <tr>
                <td><strong>${esc(p.title)}</strong><div class="muted">${esc(p.slug)}</div></td>
                <td><code>${esc(p.version)}</code><div class="muted">Effective: ${esc(p.effective_date || 'Pending')}</div></td>
                <td><span class="badge ${p.review_status === 'APPROVED' ? 'green' : 'amber'}">${esc(p.review_status)}</span></td>
                ${isAdmin ? `<td style="display:flex;gap:6px;flex-wrap:wrap">
                  <select class="input gov-pol-sel" data-pol-sel="${esc(p.slug)}" style="min-width:165px">
                    <option value="DRAFT_PENDING_REVIEW" ${p.review_status === 'DRAFT_PENDING_REVIEW' ? 'selected' : ''}>Draft — Pending Review</option>
                    <option value="UNDER_LEGAL_REVIEW" ${p.review_status === 'UNDER_LEGAL_REVIEW' ? 'selected' : ''}>Under Legal Review</option>
                    <option value="APPROVED" ${p.review_status === 'APPROVED' ? 'selected' : ''}>Approved</option>
                  </select>
                  <button type="button" class="btn btn-ghost btn-sm" data-pol-save="${esc(p.slug)}">Update Status</button>
                </td>` : ''}
              </tr>`).join('')}
            </tbody>
          </table></div>
        `;
      } else {
        body = `
          <div class="grid g-2" style="gap:14px">
            <div class="card" style="margin:0">
              <h4 style="margin:0 0 8px">Submitted Grievances, Correction &amp; Removal Requests</h4>
              <div class="table-wrap"><table class="tbl">
                <thead><tr><th>Ticket</th><th>Requester &amp; Category</th><th>Status &amp; Details</th>${isAdmin ? '<th>Action</th>' : ''}</tr></thead>
                <tbody>${(gov.grievances || []).map(g => `
                  <tr>
                    <td><code>${esc(g.ticket_no)}</code></td>
                    <td><strong>${esc(g.requester_name)}</strong><div class="muted">${esc(g.category)} · ${esc(g.contact_info)}</div></td>
                    <td><span class="badge ${g.status === 'RESOLVED' || g.status === 'CLOSED' ? 'green' : 'amber'}">${esc(g.status)}</span><div style="font-size:12px;margin-top:4px">${esc(g.details)}</div></td>
                    ${isAdmin ? `<td>${g.status !== 'RESOLVED' ? `<button type="button" class="btn btn-ghost btn-sm" data-grv-resolve="${g.id}">Mark Resolved</button>` : esc(g.handled_by || 'Done')}</td>` : ''}
                  </tr>`).join('') || '<tr><td colspan="4" class="muted">No grievance tickets submitted yet.</td></tr>'}
                </tbody>
              </table></div>
            </div>
            <div class="card" style="margin:0">
              <h4 style="margin:0 0 8px">Recorded Consent &amp; Guardian Consent Ledger</h4>
              <div class="table-wrap"><table class="tbl">
                <thead><tr><th>Subject</th><th>Purpose &amp; Version</th><th>Guardian</th><th>State &amp; Timestamp</th></tr></thead>
                <tbody>${(gov.consents || []).map(c => `
                  <tr>
                    <td><span class="badge indigo">${esc(c.subject_type)}</span><div><code>${esc(c.subject_ref)}</code></div></td>
                    <td><strong>${esc(c.purpose_code)}</strong><div class="muted">v${esc(c.consent_version)}</div></td>
                    <td>${c.guardian_name ? `${esc(c.guardian_name)} (${esc(c.guardian_relation || 'Guardian')})` : '—'}</td>
                    <td><span class="badge ${c.accepted ? 'green' : 'red'}">${c.accepted ? 'Granted' : 'Withdrawn'}</span><div class="muted">${esc(c.withdrawn_at || c.granted_at)}</div></td>
                  </tr>`).join('') || '<tr><td colspan="4" class="muted">No consent records stored yet.</td></tr>'}
                </tbody>
              </table></div>
            </div>
          </div>
        `;
      }

      el.innerHTML = `
        <div class="erp-tabs" style="margin-bottom:14px">
          ${subTabs.map(t => `<button type="button" class="erp-tab${subTab === t.id ? ' active' : ''}" data-gov-tab="${t.id}">${esc(t.label)}</button>`).join('')}
        </div>
        ${body}
      `;

      el.querySelectorAll('[data-gov-tab]').forEach(b => b.addEventListener('click', () => { subTab = b.dataset.govTab; draw(); }));
      el.querySelector('#gov-open-centre')?.addEventListener('click', () => openLegalCentre('privacy-policy', 'policies'));
      el.querySelector('#gov-run-hygiene')?.addEventListener('click', async () => {
        try {
          const r = await api('POST', '/api/erp/compliance/retention/run-cleanup', { dry_run: false });
          toast(`Purged ${r.deleted_sessions} expired sessions & ${r.deleted_resets} reset tokens. Statutory student records preserved.`, 'success');
          gov = await api('GET', '/api/erp/compliance/governance');
          draw();
        } catch (ex) { toast(ex.message, 'error'); }
      });
      el.querySelectorAll('[data-ret-save]').forEach(btn => btn.addEventListener('click', async () => {
        const code = btn.dataset.retSave;
        const inp = el.querySelector(`[data-ret-code="${code}"]`);
        try {
          await api('PUT', `/api/erp/compliance/retention/${encodeURIComponent(code)}`, {
            retention_years: Number(inp?.value || 0),
            review_status: 'CONFIGURED_BY_AUTHORITY',
          });
          toast(`Saved retention schedule for ${code}`, 'success');
          gov = await api('GET', '/api/erp/compliance/governance');
          draw();
        } catch (ex) { toast(ex.message, 'error'); }
      }));
      el.querySelector('#gov-contact-form')?.addEventListener('submit', async ev => {
        ev.preventDefault();
        const fd = Object.fromEntries(new FormData(ev.target));
        try {
          await api('PUT', '/api/erp/compliance/grievance-contact', fd);
          toast('Official Grievance & Privacy Officer contact updated.', 'success');
          gov = await api('GET', '/api/erp/compliance/governance');
          draw();
        } catch (ex) { toast(ex.message, 'error'); }
      });
      el.querySelectorAll('[data-pol-save]').forEach(btn => btn.addEventListener('click', async () => {
        const slug = btn.dataset.polSave;
        const sel = el.querySelector(`[data-pol-sel="${slug}"]`);
        const newSt = sel?.value || 'DRAFT_PENDING_REVIEW';
        const eff = newSt === 'APPROVED' ? new Date().toISOString().slice(0, 10) : '';
        try {
          await api('PUT', `/api/erp/compliance/policies/${encodeURIComponent(slug)}/status`, {
            review_status: newSt,
            effective_date: eff,
            version: newSt === 'APPROVED' ? '1.0' : '1.0-draft',
            change_note: `Updated status to ${newSt} via Governance Center`,
          });
          toast(`Policy '${slug}' status updated.`, 'success');
          gov = await api('GET', '/api/erp/compliance/governance');
          draw();
        } catch (ex) { toast(ex.message, 'error'); }
      }));
      el.querySelectorAll('[data-grv-resolve]').forEach(btn => btn.addEventListener('click', async () => {
        const gid = btn.dataset.grvResolve;
        try {
          await api('POST', `/api/erp/compliance/grievances/${gid}/resolve`, { status: 'RESOLVED', resolution_notes: 'Reviewed and resolved by School Authority.' });
          toast('Grievance marked Resolved.', 'success');
          gov = await api('GET', '/api/erp/compliance/governance');
          draw();
        } catch (ex) { toast(ex.message, 'error'); }
      }));
    }

    draw();
  }

  async function openMyPrivacyConsentsModal() {
    const B = window.PortalBridge;
    if (!B) return;
    let items = [];
    try {
      const res = await B.api('GET', '/api/erp/compliance/my-consents');
      items = res.items || [];
    } catch { items = []; }

    openStandaloneDialog({
      title: `${ic('shield')} My Privacy Consents &amp; Controls`,
      width: '720px',
      bodyHtml: `
        <p class="muted">Review recorded consent acknowledgements, withdraw optional consents, or submit a data correction request.</p>
        <div id="my-con-list">
          ${items.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Purpose</th><th>Version &amp; Time</th><th>Status</th><th>Action</th></tr></thead><tbody>
            ${items.map(c => `<tr>
              <td><strong>${esc(c.purpose_label)}</strong><div class="muted">${esc(c.purpose_code)}</div></td>
              <td>v${esc(c.consent_version)}<div class="muted">${esc(c.granted_at)}</div></td>
              <td><span class="badge ${c.accepted ? 'green' : 'red'}">${c.accepted ? 'Active' : 'Withdrawn'}</span></td>
              <td>${c.accepted ? `<button type="button" class="btn btn-ghost btn-sm my-con-wd" data-cid="${c.id}">Withdraw Optional Consent</button>` : esc(c.withdrawn_at || 'Withdrawn')}</td>
            </tr>`).join('')}
          </tbody></table></div>` : '<p class="muted">No consent receipts recorded on this account yet.</p>'}
        </div>
        <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-primary btn-sm" id="my-con-open-legal">Open Privacy Policy &amp; Grievance Form</button>
          <button type="button" class="btn btn-ghost btn-sm" id="my-con-cookies">Manage Cookie Preferences</button>
        </div>
      `,
      onMount: (dlg, close) => {
        dlg.querySelectorAll('.my-con-wd').forEach(btn => btn.addEventListener('click', async () => {
          try {
            await B.api('POST', `/api/erp/compliance/consents/${btn.dataset.cid}/withdraw`, { reason: 'User initiated withdrawal' });
            B.toast('Optional consent withdrawn.', 'success');
            close();
            openMyPrivacyConsentsModal();
          } catch (ex) { B.toast(ex.message, 'error'); }
        }));
        dlg.querySelector('#my-con-open-legal')?.addEventListener('click', () => { close(); openLegalCentre('privacy-policy', 'grievance'); });
        dlg.querySelector('#my-con-cookies')?.addEventListener('click', () => { close(); openCookiePreferences(); });
      },
    });
  }

  document.addEventListener('DOMContentLoaded', () => wireLegalTriggers(document));

  window.ErpLegal = {
    openLegalCentre,
    openCookiePreferences,
    openMyPrivacyConsentsModal,
    renderConsentBlock,
    renderLegalGovernanceSection,
    wireLegalTriggers,
    getSavedCookiePrefs,
  };
})();
