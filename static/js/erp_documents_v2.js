/* Documents & Reports Module — Letters, Notices, Templates, Gunotsav, UDISE+, MIS, SMDC & Versioned Archive */
(() => {
  'use strict';

  const BRIDGE = () => window.PortalBridge || {};
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ANIM_KEY = 'fghs_docs_anim_enabled';

  const animEnabled = () => {
    const pref = localStorage.getItem(ANIM_KEY);
    if (pref === '0') return false;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches && pref !== '1') return false;
    return true;
  };

  function runCountUps(root) {
    if (!root) return;
    $$('[data-count-to]', root).forEach(el => {
      const to = Number(el.dataset.countTo || 0);
      if (animEnabled() && window.PortalMotion && typeof window.PortalMotion.countUp === 'function') {
        window.PortalMotion.countUp(el, to);
      } else {
        el.textContent = Number.isFinite(to) ? to.toLocaleString() : '0';
      }
    });
  }

  function badgeCls(st) {
    const u = String(st || '').toUpperCase();
    if (['APPROVED', 'ISSUED', 'PUBLISHED', 'FINALISED', 'COMPLETED', 'ACTIVE', 'PRESENT'].includes(u)) return 'badge-ok';
    if (['RETURNED', 'REJECTED', 'OBSOLETE', 'ABSENT', 'CRITICAL', 'CANCELLED'].includes(u)) return 'badge-err';
    if (['VERIFIED', 'SUBMITTED', 'IN_PROGRESS', 'ARCHIVED', 'CONFIDENTIAL'].includes(u)) return 'badge-warn';
    return '';
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '');
      reader.onerror = () => reject(new Error('Failed to read selected file.'));
      reader.readAsDataURL(file);
    });
  }

  async function renderErpDocumentsPage(el) {
    const B = BRIDGE();
    const { api, toast, download, modal, closeModal, esc, ic, getUser } = B;
    if (!api) {
      el.innerHTML = '<div class="card"><p>EduPortal JS Bridge not ready.</p></div>';
      return;
    }

    const user = (typeof getUser === 'function' ? getUser() : null) || {};
    const role = user.role || '';
    const isAdmin = ['super_admin', 'principal', 'academic', 'office', 'auditor'].includes(role);
    const canWrite = ['super_admin', 'principal', 'academic', 'office'].includes(role);
    const canPublish = ['super_admin', 'principal', 'academic'].includes(role);
    const isPrincipal = ['super_admin', 'principal'].includes(role);

    if (!isAdmin) {
      await renderPublicDocumentsView(el, B);
      return;
    }

    const qPart = (window.location.hash || '').split('?')[1] || '';
    const urlParams = new URLSearchParams(qPart);
    let activeTab = window.PortalRouteQuery?.get('tab') || urlParams.get('tab') || 'overview';
    if (!['overview', 'letters', 'notices', 'templates', 'reports', 'smdc', 'archive', 'approvals'].includes(activeTab)) {
      activeTab = 'overview';
    }
    let globalSearch = '';

    let catalogs = { letter_categories: [], notice_categories: [], smdc_categories: [], archive_categories: [], reports: { gunotsav: [], udise: [], mis: [] }, letterhead: {} };
    let dash = { kpis: {}, recent_created: [], recent_updated: [], pending_approvals: [], published_notices: [], frequent_templates: [], upcoming_deadlines: [] };

    try {
      [catalogs, dash] = await Promise.all([
        api('GET', '/api/erp/documents/catalogs'),
        api('GET', '/api/erp/documents/dashboard'),
      ]);
    } catch (ex) {
      el.innerHTML = `<div class="card"><h3>Documents &amp; Reports</h3><p class="muted">${esc(ex.message)}</p></div>`;
      return;
    }

    const kp = dash.kpis || {};
    const animOn = animEnabled();

    el.innerHTML = `
      <div class="doc-shell" data-anim="${animOn ? '1' : '0'}">
        <div class="stu-hub-hero" style="margin-bottom:14px">
          <div class="stu-hub-hero-grid">
            <div class="stu-owl-panel">
              <div class="stu-owl-stage" id="doc-owl-stage"></div>
              <div class="stu-owl-bubble" id="doc-owl-msg">Namaste! Draft Official Letters, publish Notices, compile Gunotsav/UDISE+/MIS &amp; manage SMDC Archives here.</div>
            </div>
            <div>
              <div class="eyebrow" style="color:#fde68a">FULESHWARI GIRLS' HS SCHOOL (EST. 1915) · DOCUMENTS &amp; GOVERNANCE</div>
              <h2 style="margin:4px 0 6px;color:#fff">Documents, Correspondence &amp; Reporting Hub</h2>
              <p class="muted" style="color:rgba(226,232,240,.9);margin:0 0 12px">Verified School Letterhead PDF/DOCX, Bilingual Notice Board, 62 Gunotsav/UDISE+/MIS Reports, SMDC Resolutions &amp; Versioned Digital Archive.</p>
              <div class="ast-hero-actions" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:12px">
                <input id="doc-global-q" placeholder="Search letters, notices, archive docs or Ref No…" value="${esc(globalSearch)}" style="padding:7px 11px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.35);color:#fff;min-width:190px;max-width:100%">
                <button type="button" class="btn btn-primary btn-sm" id="doc-global-find" style="background:#fde047;color:#1e1b4b;border-color:#fde047">${ic('search')} Search</button>
                <button type="button" class="btn btn-ghost btn-sm" id="doc-anim-toggle" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">Animations: ${animOn ? 'ON' : 'OFF'}</button>
                ${isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm" id="doc-lh-cfg" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">${ic('settings')} Letterhead</button>` : ''}
              </div>
              <div class="stu-hub-kpis">
                <div class="stu-kpi-glass"><small>Total Docs</small><strong data-count-to="${kp.total_documents || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Official Letters</small><strong data-count-to="${kp.official_letters || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Notices</small><strong data-count-to="${kp.notices || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Gunotsav</small><strong data-count-to="${kp.gunotsav_documents || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>UDISE+</small><strong data-count-to="${kp.udise_reports || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>MIS Reports</small><strong data-count-to="${kp.mis_reports || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>SMDC / Council</small><strong data-count-to="${kp.smdc_documents || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Archived Files</small><strong data-count-to="${kp.archived_files || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Drafts</small><strong data-count-to="${kp.draft_documents || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Pending Approval</small><strong data-count-to="${kp.pending_approval || 0}">0</strong></div>
                <div class="stu-kpi-glass"><small>Published</small><strong data-count-to="${kp.published_documents || 0}">0</strong></div>
              </div>
            </div>
          </div>
        </div>

        <div class="stu-act-grid" id="doc-act-cards">
          <button type="button" class="stu-act-card ${activeTab === 'letters' || activeTab === 'notices' ? 'active' : ''}" data-dtab="letters">
            <span class="stu-act-badge">${kp.official_letters || 0} letters · ${kp.notices || 0} notices</span>
            <div class="stu-act-icon">${ic('mail')}</div>
            <div class="stu-act-title">1. Official Letters &amp; Notices</div>
            <div class="stu-act-desc">13 Letter categories, 12 Notice types, templates, PDF/DOCX &amp; notice board.</div>
          </button>
          <button type="button" class="stu-act-card ${activeTab === 'reports' ? 'active' : ''}" data-dtab="reports">
            <span class="stu-act-badge">62 Live Reports</span>
            <div class="stu-act-icon">${ic('chart')}</div>
            <div class="stu-act-title">2. Gunotsav, UDISE+ &amp; MIS</div>
            <div class="stu-act-desc">15 Gunotsav, 15 UDISE+ with completeness check &amp; 32 Institutional MIS reports.</div>
          </button>
          <button type="button" class="stu-act-card ${activeTab === 'smdc' ? 'active' : ''}" data-dtab="smdc">
            <span class="stu-act-badge">${kp.smdc_documents || 0} records</span>
            <div class="stu-act-icon">${ic('users')}</div>
            <div class="stu-act-title">3. Council / SMDC Documents</div>
            <div class="stu-act-desc">18 Committee categories, member attendance, agendas, minutes &amp; resolutions.</div>
          </button>
          <button type="button" class="stu-act-card ${activeTab === 'archive' ? 'active' : ''}" data-dtab="archive">
            <span class="stu-act-badge">${kp.archived_files || 0} files</span>
            <div class="stu-act-icon">${ic('layers')}</div>
            <div class="stu-act-title">4. Versioned Digital Archive</div>
            <div class="stu-act-desc">17 Repository folders, check-in versions (v1/v2), classification &amp; retention.</div>
          </button>
          <button type="button" class="stu-act-card ${activeTab === 'approvals' ? 'active' : ''}" data-dtab="approvals">
            <span class="stu-act-badge">${kp.pending_approval || 0} pending</span>
            <div class="stu-act-icon">${ic('check')}</div>
            <div class="stu-act-title">5. Approval &amp; Batch Export</div>
            <div class="stu-act-desc">Principal clearance queue, document templates &amp; PDF/XLSX/CSV/DOCX exports.</div>
          </button>
        </div>

        <div class="ast-subtabs" id="doc-nav-pills" style="display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 14px">
          ${[
            ['overview', 'Dashboard Overview'],
            ['letters', 'Official Letters'],
            ['notices', 'Notices & Circulars'],
            ['reports', 'Gunotsav / UDISE+ / MIS'],
            ['smdc', 'SMDC & Resolutions'],
            ['archive', 'Digital Archive'],
            ['templates', 'Templates'],
            ['approvals', 'Approval Center'],
          ].map(([k, lbl]) => `<button type="button" class="btn btn-sm ${activeTab === k ? 'btn-primary' : 'btn-ghost'}" data-dtab="${k}">${lbl}</button>`).join('')}
        </div>

        <div id="doc-stage"></div>
      </div>
    `;

    window.hydrateIcons(el);
    runCountUps(el);
    window.SmartOwl?.mount($('#doc-owl-stage', el), { size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2200, showBubble: false });

    const stage = $('#doc-stage', el);

    async function refreshDashCounts() {
      try {
        dash = await api('GET', '/api/erp/documents/dashboard');
      } catch (_) {}
    }

    function setActiveVisual(tabKey) {
      activeTab = tabKey;
      $$('[data-dtab]', el).forEach(b => {
        const match = b.dataset.dtab === tabKey || (tabKey === 'notices' && b.classList.contains('stu-act-card') && b.dataset.dtab === 'letters');
        if (b.classList.contains('stu-act-card')) {
          b.classList.toggle('active', match);
        } else {
          b.classList.toggle('btn-primary', b.dataset.dtab === tabKey);
          b.classList.toggle('btn-ghost', b.dataset.dtab !== tabKey);
        }
      });
    }

    $$('[data-dtab]', el).forEach(b => {
      b.onclick = () => {
        setActiveVisual(b.dataset.dtab);
        renderTab();
      };
    });

    $('#doc-anim-toggle', el).onclick = () => {
      const next = !animEnabled();
      localStorage.setItem(ANIM_KEY, next ? '1' : '0');
      $('#doc-anim-toggle', el).textContent = `Animations: ${next ? 'ON' : 'OFF'}`;
      toast(`Module animations ${next ? 'enabled' : 'disabled'}.`, 'info');
    };

    $('#doc-global-find', el).onclick = () => {
      globalSearch = $('#doc-global-q', el).value.trim();
      if (activeTab === 'overview') setActiveVisual('letters');
      renderTab();
    };

    const lhBtn = $('#doc-lh-cfg', el);
    if (lhBtn) {
      lhBtn.onclick = () => {
        const lh = catalogs.letterhead || {};
        modal({
          title: 'School Letterhead & Official Identifiers',
          icon: 'settings',
          body: `
            <div class="erp-form-grid">
              <div class="erp-form-row">
                <div class="fg"><label>School Name</label><input id="lh-sname" value="${esc(lh.school_name || '')}"></div>
                <div class="fg"><label>UDISE+ Code</label><input id="lh-udise" value="${esc(lh.udise_code || '')}"></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>School Address</label><input id="lh-addr" value="${esc(lh.school_address || '')}"></div>
                <div class="fg"><label>Board Affiliation</label><input id="lh-board" value="${esc(lh.board_affiliation || '')}"></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>Contact Phone</label><input id="lh-ph" value="${esc(lh.school_phone || '')}"></div>
                <div class="fg"><label>Official Email</label><input id="lh-em" value="${esc(lh.school_email || '')}"></div>
              </div>
              <div class="fg"><label>Signatory / Principal Name</label><input id="lh-prin" value="${esc(lh.principal_name || '')}"></div>
            </div>
            <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="lh-save">Save Letterhead Config</button></div>
          `,
          onOpen: (f, close) => {
            $('#lh-save', f).onclick = async () => {
              try {
                const res = await api('POST', '/api/erp/documents/letterhead', {
                  school_name: $('#lh-sname', f).value.trim(),
                  udise_code: $('#lh-udise', f).value.trim(),
                  school_address: $('#lh-addr', f).value.trim(),
                  board_affiliation: $('#lh-board', f).value.trim(),
                  school_phone: $('#lh-ph', f).value.trim(),
                  school_email: $('#lh-em', f).value.trim(),
                  principal_name: $('#lh-prin', f).value.trim(),
                });
                catalogs.letterhead = res.letterhead;
                toast('Verified school letterhead updated.', 'success');
                close();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          },
        });
      };
    }

    // ----------------------------------------------------------------- Tab: Overview
    async function renderOverview() {
      await refreshDashCounts();
      const pend = dash.pending_approvals || [];
      const recL = dash.recent_created || [];
      const recU = dash.recent_updated || [];
      const notices = dash.published_notices || [];
      const tpls = dash.frequent_templates || [];
      const dls = dash.upcoming_deadlines || [];

      stage.innerHTML = `
        <div class="grid g-2" style="gap:14px;margin-bottom:14px">
          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">Pending Principal Approval (${pend.length})</h4>
              <button type="button" class="btn btn-ghost btn-sm" id="ov-go-app">Open Queue</button>
            </div>
            ${pend.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Kind / Ref</th><th>Subject / Title</th><th>Status</th></tr></thead><tbody>
              ${pend.map(p => `<tr><td><span class="badge">${esc(p.kind)}</span> <code>${esc(p.ref)}</code></td><td>${esc(p.title)}<div class="muted" style="font-size:11px">By ${esc(p.by)} · ${esc(p.date)}</div></td><td><span class="badge badge-warn">PENDING</span></td></tr>`).join('')}
            </tbody></table></div>` : '<p class="muted">No items awaiting Principal approval.</p>'}
          </div>

          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">Recently Created Correspondence</h4>
              <button type="button" class="btn btn-primary btn-sm" id="ov-new-ltr">${ic('plus')} New Letter</button>
            </div>
            ${recL.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Ref No</th><th>Subject</th><th>Stage</th></tr></thead><tbody>
              ${recL.map(r => `<tr><td><code>${esc(r.ref_no)}</code></td><td><b>${esc(r.subject)}</b><div class="muted" style="font-size:11px">${esc(r.counterparty || '')} · ${esc(r.record_date)}</div></td><td><span class="badge ${badgeCls(r.workflow_stage)}">${esc(r.workflow_stage)}</span></td></tr>`).join('')}
            </tbody></table></div>` : '<p class="muted">No official letters drafted in this session yet.</p>'}
          </div>
        </div>

        <div class="grid g-3" style="gap:14px">
          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">Published Notices (${notices.length})</h4>
              <button type="button" class="btn btn-ghost btn-sm" id="ov-go-ntc">Manage</button>
            </div>
            ${notices.length ? notices.map(n => `<div style="padding:7px 0;border-bottom:1px solid var(--border)"><b>${esc(n.title)}</b><div class="muted" style="font-size:11px">${esc(n.notice_no || n.category)} · ${esc(n.audience)}</div></div>`).join('') : '<p class="muted">No active published notices.</p>'}
          </div>

          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">Frequently Used Templates</h4>
              <button type="button" class="btn btn-ghost btn-sm" id="ov-go-tpl">All Templates</button>
            </div>
            ${tpls.map(t => `<div style="padding:7px 0;border-bottom:1px solid var(--border)"><b>${esc(t.template_name)}</b><div class="muted" style="font-size:11px">${esc(t.doc_kind)} · Used ${t.usage_count || 0} time(s)</div></div>`).join('')}
          </div>

          <div class="card" style="margin:0;padding:14px">
            <h4 style="margin:0 0 8px">Upcoming Deadlines &amp; Archive Updates</h4>
            ${dls.length ? dls.map(d => `<div style="padding:6px 0;border-bottom:1px solid var(--border)"><code>${esc(d.due_date)}</code> <b>${esc(d.ref)}</b><div class="muted" style="font-size:11px">${esc(d.title)}</div></div>`).join('') : ''}
            ${recU.slice(0, 4).map(a => `<div style="padding:6px 0;border-bottom:1px solid var(--border)"><code>${esc(a.archive_uid)}</code> v${a.current_version} — ${esc(a.title)}</div>`).join('')}
            ${(!dls.length && !recU.length) ? '<p class="muted">No pending deadlines or archive revisions logged yet.</p>' : ''}
          </div>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#ov-go-app', stage).onclick = () => { setActiveVisual('approvals'); renderTab(); };
      $('#ov-go-ntc', stage).onclick = () => { setActiveVisual('notices'); renderTab(); };
      $('#ov-go-tpl', stage).onclick = () => { setActiveVisual('templates'); renderTab(); };
      $('#ov-new-ltr', stage).onclick = () => { setActiveVisual('letters'); renderLettersTab(true); };
    }

    // ----------------------------------------------------------------- Tab: Activity 1A Official Letters
    async function renderLettersTab(autoOpenModal = false) {
      let lcatFilter = '';
      let stageFilter = '';
      let archInc = false;

      async function reload() {
        const qs = new URLSearchParams();
        if (lcatFilter) qs.set('letter_category', lcatFilter);
        if (stageFilter) qs.set('workflow_stage', stageFilter);
        if (globalSearch) qs.set('q', globalSearch);
        if (archInc) qs.set('include_archived', '1');
        const res = await api('GET', `/api/erp/documents/letters?${qs.toString()}`);
        const items = res.items || [];
        const lcats = catalogs.letter_categories || [];

        stage.innerHTML = `
          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h3 style="margin:0">${ic('mail')} Official Letters &amp; Correspondence Register (${items.length})</h3>
                <p class="muted" style="margin:2px 0 0">13 Departmental Categories · School Letterhead PDF &amp; DOCX · Principal Clearance Workflow</p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost btn-sm" id="ltr-switch-ntc">${ic('bell')} Switch to Notice Generator</button>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="ltr-new">${ic('plus')} Create Official Letter</button>` : ''}
              </div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="ltr-f-cat" style="max-width:260px">
                <option value="">All 13 Letter Categories</option>
                ${lcats.map(c => `<option value="${esc(c.code)}" ${lcatFilter === c.code ? 'selected' : ''}>${esc(c.label)}</option>`).join('')}
              </select>
              <select id="ltr-f-st" style="max-width:180px">
                <option value="">All Workflow Stages</option>
                ${['DRAFT', 'VERIFIED', 'APPROVED', 'RETURNED', 'ISSUED'].map(s => `<option value="${s}" ${stageFilter === s ? 'selected' : ''}>${s}</option>`).join('')}
              </select>
              <label style="display:flex;gap:6px;align-items:center;font-size:13px"><input type="checkbox" id="ltr-f-arch" ${archInc ? 'checked' : ''}> Include Archived</label>
              <button type="button" class="btn btn-ghost btn-sm" id="ltr-apply">Apply Filter</button>
            </div>
          </div>

          <div class="card" style="padding:14px">
            ${items.length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr><th>Ref No &amp; Date</th><th>Category &amp; Subject</th><th>Recipient</th><th>Stage</th><th style="text-align:right">Actions</th></tr></thead>
              <tbody>
                ${items.map(r => `
                  <tr>
                    <td><code>${esc(r.ref_no)}</code><div class="muted" style="font-size:11px">${esc(r.record_date)} · ${esc(r.financial_year || '')}</div></td>
                    <td><b>${esc(r.subject)}</b><div class="muted" style="font-size:11px">${esc(r.letter_category || r.record_type)} ${r.attachment_count ? `· ${r.attachment_count} attachment(s)` : ''}</div></td>
                    <td>${esc(r.recipient_name || r.counterparty || '—')}<div class="muted" style="font-size:11px">${esc(r.recipient_office || '')}</div></td>
                    <td><span class="badge ${badgeCls(r.workflow_stage)}">${esc(r.workflow_stage)}</span>${r.archived_at ? ' <span class="badge">ARCHIVED</span>' : ''}</td>
                    <td style="text-align:right;white-space:nowrap">
                      <button type="button" class="btn btn-ghost btn-sm l-prev" data-id="${r.id}">Preview</button>
                      <button type="button" class="btn btn-ghost btn-sm l-pdf" data-id="${r.id}">PDF</button>
                      <button type="button" class="btn btn-ghost btn-sm l-docx" data-id="${r.id}">DOCX</button>
                      ${canWrite && !r.archived_at && ['DRAFT', 'RETURNED'].includes(r.workflow_stage) ? `<button type="button" class="btn btn-ghost btn-sm l-edit" data-id="${r.id}">Edit</button> <button type="button" class="btn btn-primary btn-sm l-act" data-id="${r.id}" data-act="SUBMIT">Submit</button>` : ''}
                      ${isPrincipal && ['VERIFIED', 'DRAFT'].includes(r.workflow_stage) ? `<button type="button" class="btn btn-primary btn-sm l-act" data-id="${r.id}" data-act="APPROVE">Approve</button> <button type="button" class="btn btn-danger btn-sm l-ret" data-id="${r.id}">Return</button>` : ''}
                      ${isPrincipal && r.workflow_stage === 'APPROVED' ? `<button type="button" class="btn btn-primary btn-sm l-act" data-id="${r.id}" data-act="PUBLISH">Publish</button>` : ''}
                      ${isPrincipal && !r.archived_at && ['APPROVED', 'ISSUED'].includes(r.workflow_stage) ? `<button type="button" class="btn btn-ghost btn-sm l-act" data-id="${r.id}" data-act="ARCHIVE">Archive</button>` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table></div>` : '<p class="muted">No official letters match your filter criteria.</p>'}
          </div>
        `;
        window.hydrateIcons(stage);

        $('#ltr-switch-ntc', stage).onclick = () => { setActiveVisual('notices'); renderTab(); };
        $('#ltr-apply', stage).onclick = () => {
          lcatFilter = $('#ltr-f-cat', stage).value;
          stageFilter = $('#ltr-f-st', stage).value;
          archInc = $('#ltr-f-arch', stage).checked;
          reload();
        };
        const newBtn = $('#ltr-new', stage);
        if (newBtn) newBtn.onclick = () => openLetterModal(null);

        $$('.l-edit', stage).forEach(b => {
          b.onclick = () => openLetterModal(items.find(x => String(x.id) === b.dataset.id));
        });
        $$('.l-pdf', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/documents/letters/${b.dataset.id}/pdf`, e.currentTarget, `Letter_${b.dataset.id}.pdf`);
        });
        $$('.l-docx', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/documents/letters/${b.dataset.id}/docx`, e.currentTarget, `Letter_${b.dataset.id}.docx`);
        });
        $$('.l-prev', stage).forEach(b => {
          b.onclick = () => openLetterPreviewModal(Number(b.dataset.id));
        });
        $$('.l-act', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/erp/documents/letters/${b.dataset.id}/action`, { action: b.dataset.act });
              toast(`Letter action ${b.dataset.act} completed.`, 'success');
              reload();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
        $$('.l-ret', stage).forEach(b => {
          b.onclick = () => {
            modal({
              title: 'Return Official Letter for Correction',
              body: `<div class="fg"><label>Remarks (Mandatory) <span class="req">*</span></label><textarea id="lr-rem" rows="3"></textarea></div><div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-danger" id="lr-go">Return Letter</button></div>`,
              onOpen: (f, close) => {
                $('#lr-go', f).onclick = async () => {
                  try {
                    await api('POST', `/api/erp/documents/letters/${b.dataset.id}/action`, { action: 'RETURN', remarks: $('#lr-rem', f).value.trim() });
                    toast('Returned letter with remarks.', 'warning');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        });
      }

      async function openLetterPreviewModal(letterId) {
        try {
          const prev = await api('GET', `/api/erp/documents/letters/${letterId}/preview`);
          const r = prev.letter;
          const sch = prev.school || {};
          modal({
            title: `Letterhead Preview — ${esc(r.ref_no)}`,
            icon: 'file',
            body: `
              <div class="card" style="padding:18px;border:1px solid var(--border);margin-bottom:10px;background:var(--surface)">
                <div style="text-align:center;border-bottom:2px solid #1e3a8a;padding-bottom:8px;margin-bottom:10px">
                  <div style="font-weight:800;font-size:16px">${esc(sch.school_name || 'FULESHWARI GIRLS HS SCHOOL')}</div>
                  <div class="muted" style="font-size:12px">${esc(sch.assamese_name || '')} · ${esc(sch.school_address || 'Sivasagar, Assam')}</div>
                  <div class="muted" style="font-size:11px">UDISE: ${esc(sch.udise_code || '—')} | ${esc(sch.board_affiliation || '')}</div>
                </div>
                <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:8px">
                  <span><b>Ref:</b> <code>${esc(r.ref_no)}</code></span>
                  <span><b>Date:</b> ${esc(r.record_date)}</span>
                </div>
                <div style="font-size:13px;margin-bottom:8px"><b>To:</b> ${esc(r.recipient_name || r.counterparty || '')} ${r.recipient_designation ? `, ${esc(r.recipient_designation)}` : ''}<br><span class="muted">${esc(r.recipient_office || '')} ${esc(r.recipient_address || '')}</span></div>
                ${r.reference_note ? `<div style="font-size:12px;margin-bottom:6px"><b>Reference:</b> ${esc(r.reference_note)}</div>` : ''}
                <div style="font-size:14px;font-weight:700;margin-bottom:8px">Subject: ${esc(r.subject)}</div>
                <div style="white-space:pre-wrap;font-size:13px;line-height:1.55;margin-bottom:10px">${esc(r.salutation || 'Sir/Madam,')}\n\n${esc(r.body_text || '')}</div>
                ${r.assamese_text ? `<div style="white-space:pre-wrap;font-size:13px;margin-bottom:10px;padding:8px;border-left:3px solid #6366f1">${esc(r.assamese_text)}</div>` : ''}
                ${r.enclosures ? `<div style="font-size:12px"><b>Enclosures:</b> ${esc(r.enclosures)}</div>` : ''}
                ${r.copy_to ? `<div style="font-size:12px"><b>Copy To:</b> ${esc(r.copy_to)}</div>` : ''}
                <div style="text-align:right;margin-top:16px;font-size:13px"><b>${esc(r.signatory_name || sch.principal_name || 'Principal')}</b><br><span class="muted">${esc(r.signatory_designation || 'Principal')}</span></div>
              </div>
              <div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost" id="lp-prn">${ic('printer')} Print</button>
                <button type="button" class="btn btn-ghost" id="lp-docx">${ic('download')} Download .DOCX</button>
                <button type="button" class="btn btn-primary" id="lp-pdf">${ic('download')} Download PDF</button>
              </div>
            `,
            onOpen: f => {
              $('#lp-prn', f).onclick = () => window.print();
              $('#lp-pdf', f).onclick = e => download(`/api/erp/documents/letters/${letterId}/pdf`, e.currentTarget, `FGHS_Letter_${r.ref_no}.pdf`);
              $('#lp-docx', f).onclick = e => download(`/api/erp/documents/letters/${letterId}/docx`, e.currentTarget, `FGHS_Letter_${r.ref_no}.docx`);
            },
          });
        } catch (ex) { toast(ex.message, 'error'); }
      }

      async function openLetterModal(existing) {
        const tplsRes = await api('GET', '/api/erp/documents/templates?doc_kind=LETTER');
        const tpls = tplsRes.items || [];
        const lcats = catalogs.letter_categories || [];
        const r = existing || {};

        modal({
          title: existing ? `Edit Official Letter (${esc(r.ref_no)})` : 'Create Official School Letter',
          icon: 'mail',
          body: `
            <div class="erp-form-grid">
              ${!existing ? `<div class="fg"><label>Apply Quick Template</label><select id="lm-tpl"><option value="">-- Optional Template --</option>${tpls.map(t => `<option value="${esc(t.template_code)}">${esc(t.template_name)}</option>`).join('')}</select></div>` : ''}
              <div class="erp-form-row">
                <div class="fg"><label>Letter Category <span class="req">*</span></label><select id="lm-cat">${lcats.map(c => `<option value="${esc(c.code)}" ${(r.letter_category || 'GENERAL_OFFICE') === c.code ? 'selected' : ''}>${esc(c.label)}</option>`).join('')}</select></div>
                <div class="fg"><label>Correspondence Type</label><select id="lm-rt">${['OFFICIAL_LETTER', 'OFFICE_ORDER', 'OUTWARD_MAIL', 'INWARD_MAIL'].map(t => `<option value="${t}" ${(r.record_type || 'OFFICIAL_LETTER') === t ? 'selected' : ''}>${t.replace('_', ' ')}</option>`).join('')}</select></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>Reference Number (Auto if blank)</label><input id="lm-ref" value="${esc(r.ref_no || '')}" placeholder="Auto FGHS/LTR/YYYY/NNN"></div>
                <div class="fg"><label>Letter Date</label><input id="lm-dt" type="date" value="${esc(r.record_date || new Date().toISOString().slice(0, 10))}"></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>Recipient Name</label><input id="lm-rn" value="${esc(r.recipient_name || r.counterparty || '')}"></div>
                <div class="fg"><label>Recipient Designation</label><input id="lm-rd" value="${esc(r.recipient_designation || '')}"></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>Recipient Office</label><input id="lm-ro" value="${esc(r.recipient_office || '')}"></div>
                <div class="fg"><label>Recipient Address</label><input id="lm-ra" value="${esc(r.recipient_address || '')}"></div>
              </div>
              <div class="erp-form-row">
                <div class="fg"><label>Reference Note</label><input id="lm-rnote" value="${esc(r.reference_note || '')}" placeholder="Prior letter ref if any"></div>
                <div class="fg"><label>Financial Year</label><input id="lm-fy" value="${esc(r.financial_year || '2026-27')}"></div>
              </div>
              <div class="fg"><label>Subject <span class="req">*</span></label><input id="lm-sub" value="${esc(r.subject || '')}" placeholder="Subject of official letter"></div>
              <div class="erp-form-row">
                <div class="fg"><label>Salutation</label><input id="lm-sal" value="${esc(r.salutation || 'Sir/Madam,')}"></div>
                <div class="fg"><label>Signatory &amp; Designation</label><input id="lm-sig" value="${esc(r.signatory_name || (catalogs.letterhead || {}).principal_name || 'Principal')}"></div>
              </div>
              <div class="fg"><label>Letter Body</label><textarea id="lm-body" rows="4">${esc(r.body_text || '')}</textarea></div>
              <div class="fg"><label>Assamese Text (Optional Bilingual)</label><textarea id="lm-as" rows="2">${esc(r.assamese_text || '')}</textarea></div>
              <div class="erp-form-row">
                <div class="fg"><label>Enclosures</label><input id="lm-enc" value="${esc(r.enclosures || '')}"></div>
                <div class="fg"><label>Copy To</label><input id="lm-cpy" value="${esc(r.copy_to || '')}"></div>
              </div>
              ${!existing ? `<div class="fg"><label>Optional Attachment (PDF/DOCX/IMG)</label><input id="lm-file" type="file" accept=".pdf,.docx,.xlsx,.png,.jpg,.jpeg"></div>` : ''}
            </div>
            <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">
              <button type="button" class="btn btn-ghost" id="lm-draft">Save Draft</button>
              <button type="button" class="btn btn-primary" id="lm-subm">Save &amp; Submit</button>
            </div>
          `,
          onOpen: (f, close) => {
            const tplSel = $('#lm-tpl', f);
            if (tplSel) {
              tplSel.onchange = () => {
                const tp = tpls.find(x => x.template_code === tplSel.value);
                if (!tp) return;
                $('#lm-cat', f).value = tp.category_code || 'GENERAL_OFFICE';
                $('#lm-sub', f).value = tp.default_subject || '';
                $('#lm-sal', f).value = tp.default_salutation || 'Sir/Madam,';
                $('#lm-body', f).value = tp.default_body || '';
                $('#lm-as', f).value = tp.default_assamese || '';
              };
            }
            const submitLetter = async (wfStage) => {
              try {
                const payload = {
                  letter_category: $('#lm-cat', f).value,
                  record_type: $('#lm-rt', f).value,
                  ref_no: $('#lm-ref', f).value.trim(),
                  record_date: $('#lm-dt', f).value,
                  recipient_name: $('#lm-rn', f).value.trim(),
                  recipient_designation: $('#lm-rd', f).value.trim(),
                  recipient_office: $('#lm-ro', f).value.trim(),
                  recipient_address: $('#lm-ra', f).value.trim(),
                  reference_note: $('#lm-rnote', f).value.trim(),
                  financial_year: $('#lm-fy', f).value.trim(),
                  subject: $('#lm-sub', f).value.trim(),
                  salutation: $('#lm-sal', f).value.trim(),
                  signatory_name: $('#lm-sig', f).value.trim(),
                  body_text: $('#lm-body', f).value.trim(),
                  assamese_text: $('#lm-as', f).value.trim(),
                  enclosures: $('#lm-enc', f).value.trim(),
                  copy_to: $('#lm-cpy', f).value.trim(),
                  workflow_stage: wfStage,
                  template_code: tplSel ? tplSel.value : '',
                };
                const res = existing
                  ? await api('PUT', `/api/erp/documents/letters/${r.id}`, payload)
                  : await api('POST', '/api/erp/documents/letters', payload);
                const saved = res.letter;
                const fileEl = $('#lm-file', f);
                if (fileEl && fileEl.files && fileEl.files[0]) {
                  const fl = fileEl.files[0];
                  const b64 = await fileToBase64(fl);
                  await api('POST', `/api/erp/office/records/${saved.id}/attachments`, { filename: fl.name, content_base64: b64 });
                }
                toast(`Letter ${saved.ref_no} saved [${saved.workflow_stage}].`, 'success');
                close();
                reload();
              } catch (ex) { toast(ex.message, 'error'); }
            };
            $('#lm-draft', f).onclick = () => submitLetter('DRAFT');
            $('#lm-subm', f).onclick = () => submitLetter('VERIFIED');
          },
        });
      }

      await reload();
      if (autoOpenModal && canWrite) openLetterModal(null);
    }

    // ----------------------------------------------------------------- Tab: Activity 1B Notices
    async function renderNoticesTab() {
      let ntype = '';
      let nstat = '';

      async function reload() {
        const qs = new URLSearchParams();
        if (ntype) qs.set('notice_type', ntype);
        if (nstat) qs.set('publish_status', nstat);
        if (globalSearch) qs.set('q', globalSearch);
        const res = await api('GET', `/api/erp/documents/notices?${qs.toString()}`);
        const items = res.items || [];
        const ncats = catalogs.notice_categories || [];

        stage.innerHTML = `
          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h3 style="margin:0">${ic('bell')} Official Notice Generator &amp; Board (${items.length})</h3>
                <p class="muted" style="margin:2px 0 0">12 Official Notice Types · Bilingual Support · Portal Board Publication &amp; PDF/DOCX Export</p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost btn-sm" id="ntc-go-ltr">${ic('mail')} Back to Letters</button>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="ntc-new">${ic('plus')} Create Official Notice</button>` : ''}
              </div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <select id="ntc-f-tp" style="max-width:240px">
                <option value="">All 12 Notice Categories</option>
                ${ncats.map(c => `<option value="${esc(c.code)}" ${ntype === c.code ? 'selected' : ''}>${esc(c.label)}</option>`).join('')}
              </select>
              <select id="ntc-f-st" style="max-width:170px">
                <option value="">All Statuses</option>
                ${['DRAFT', 'PUBLISHED', 'ARCHIVED'].map(s => `<option value="${s}" ${nstat === s ? 'selected' : ''}>${s}</option>`).join('')}
              </select>
              <button type="button" class="btn btn-ghost btn-sm" id="ntc-apply">Filter</button>
            </div>
          </div>

          <div class="card" style="padding:14px">
            ${items.length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr><th>Notice No &amp; Type</th><th>Title &amp; Schedule</th><th>Audience</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead>
              <tbody>
                ${items.map(n => `
                  <tr>
                    <td><code>${esc(n.notice_no || `NTC-${n.id}`)}</code><div class="muted" style="font-size:11px">${esc(n.notice_type || n.category)}</div></td>
                    <td><b>${esc(n.title)}</b><div class="muted" style="font-size:11px">${n.event_date ? `Event: ${esc(n.event_date)} ${esc(n.event_time || '')} @ ${esc(n.venue || 'Campus')}` : 'Portal Notice Board'}</div></td>
                    <td>${esc(n.audience)} ${n.applicable_classes ? `<div class="muted" style="font-size:11px">${esc(n.applicable_classes)}</div>` : ''}</td>
                    <td><span class="badge ${badgeCls(n.publish_status)}">${esc(n.publish_status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      <button type="button" class="btn btn-ghost btn-sm n-pdf" data-id="${n.id}">PDF</button>
                      <button type="button" class="btn btn-ghost btn-sm n-docx" data-id="${n.id}">DOCX</button>
                      ${canPublish && n.publish_status === 'DRAFT' ? `<button type="button" class="btn btn-primary btn-sm n-act" data-id="${n.id}" data-act="PUBLISH">Publish</button>` : ''}
                      ${canWrite && n.publish_status !== 'ARCHIVED' ? `<button type="button" class="btn btn-ghost btn-sm n-act" data-id="${n.id}" data-act="ARCHIVE">Archive</button>` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table></div>` : '<p class="muted">No notices matched.</p>'}
          </div>
        `;
        window.hydrateIcons(stage);

        $('#ntc-go-ltr', stage).onclick = () => { setActiveVisual('letters'); renderTab(); };
        $('#ntc-apply', stage).onclick = () => {
          ntype = $('#ntc-f-tp', stage).value;
          nstat = $('#ntc-f-st', stage).value;
          reload();
        };
        $$('.n-pdf', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/documents/notices/${b.dataset.id}/pdf`, e.currentTarget, `Notice_${b.dataset.id}.pdf`);
        });
        $$('.n-docx', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/documents/notices/${b.dataset.id}/docx`, e.currentTarget, `Notice_${b.dataset.id}.docx`);
        });
        $$('.n-act', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/erp/documents/notices/${b.dataset.id}/action`, { action: b.dataset.act });
              toast(`Notice ${b.dataset.act} successful.`, 'success');
              reload();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });

        const newNB = $('#ntc-new', stage);
        if (newNB) {
          newNB.onclick = async () => {
            const tRes = await api('GET', '/api/erp/documents/templates?doc_kind=NOTICE');
            const tpls = tRes.items || [];
            modal({
              title: 'Official Notice Generator',
              icon: 'bell',
              body: `
                <div class="erp-form-grid">
                  <div class="fg"><label>Apply Notice Template</label><select id="nm-tpl"><option value="">-- Optional Template --</option>${tpls.map(t => `<option value="${esc(t.template_code)}">${esc(t.template_name)}</option>`).join('')}</select></div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Notice Category <span class="req">*</span></label><select id="nm-tp">${ncats.map(c => `<option value="${esc(c.code)}">${esc(c.label)}</option>`).join('')}</select></div>
                    <div class="fg"><label>Target Audience</label><select id="nm-aud">${['ALL', 'STAFF', 'TEACHERS', 'STUDENTS', 'PARENTS'].map(a => `<option value="${a}">${a}</option>`).join('')}</select></div>
                  </div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Notice Title <span class="req">*</span></label><input id="nm-tit" placeholder="e.g. Pre-Test Examination Routine"></div>
                    <div class="fg"><label>Applicable Classes</label><input id="nm-cls" placeholder="e.g. VI to X / XI-XII"></div>
                  </div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Event Date</label><input id="nm-edt" type="date"></div>
                    <div class="fg"><label>Event Time &amp; Venue</label><input id="nm-ven" placeholder="10:30 AM · Main Hall"></div>
                  </div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Priority</label><select id="nm-pri"><option value="NORMAL">Normal</option><option value="IMPORTANT">Important</option><option value="URGENT">Urgent</option></select></div>
                    <div class="fg"><label>Issuing Authority</label><input id="nm-auth" value="${esc((catalogs.letterhead || {}).principal_name || 'Principal')}"></div>
                  </div>
                  <div class="fg"><label>Notice Body</label><textarea id="nm-body" rows="4"></textarea></div>
                  <div class="fg"><label>Assamese Notice Text (Optional)</label><textarea id="nm-as" rows="2"></textarea></div>
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">
                  <button type="button" class="btn btn-ghost" id="nm-drf">Save Draft</button>
                  ${canPublish ? '<button type="button" class="btn btn-primary" id="nm-pub">Publish to Notice Board</button>' : ''}
                </div>
              `,
              onOpen: (f, close) => {
                $('#nm-tpl', f).onchange = () => {
                  const tp = tpls.find(x => x.template_code === $('#nm-tpl', f).value);
                  if (!tp) return;
                  $('#nm-tp', f).value = tp.category_code || 'GENERAL';
                  $('#nm-tit', f).value = tp.default_subject || '';
                  $('#nm-body', f).value = tp.default_body || '';
                  $('#nm-as', f).value = tp.default_assamese || '';
                };
                const goSave = async (pubStat) => {
                  try {
                    const tv = $('#nm-ven', f).value.trim();
                    const res = await api('POST', '/api/erp/documents/notices', {
                      notice_type: $('#nm-tp', f).value,
                      audience: $('#nm-aud', f).value,
                      title: $('#nm-tit', f).value.trim(),
                      applicable_classes: $('#nm-cls', f).value.trim(),
                      event_date: $('#nm-edt', f).value,
                      venue: tv,
                      priority: $('#nm-pri', f).value,
                      issuing_authority: $('#nm-auth', f).value.trim(),
                      body_text: $('#nm-body', f).value.trim(),
                      body_as: $('#nm-as', f).value.trim(),
                      language: $('#nm-as', f).value.trim() ? 'BILINGUAL' : 'EN',
                      publish_status: pubStat,
                      template_code: $('#nm-tpl', f).value,
                    });
                    toast(`Notice ${res.notice.notice_no} ${pubStat === 'PUBLISHED' ? 'published' : 'saved as draft'}.`, 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
                $('#nm-drf', f).onclick = () => goSave('DRAFT');
                const pubB = $('#nm-pub', f);
                if (pubB) pubB.onclick = () => goSave('PUBLISHED');
              },
            });
          };
        }
      }
      await reload();
    }

    // ----------------------------------------------------------------- Tab: Activity 2 & 5 Gunotsav / UDISE+ / MIS Reports
    async function renderReportsTab() {
      const gunCat = catalogs.reports?.gunotsav || [];
      const udiCat = catalogs.reports?.udise || [];
      const misCat = catalogs.reports?.mis || [];
      const all = [...gunCat, ...udiCat, ...misCat];
      let suiteFilter = 'ALL';
      let selType = udiCat[udiCat.length - 1]?.key || all[0]?.key || 'udise_consolidated_session';
      let orient = 'portrait';
      let fyFilter = '';
      let fromD = '';
      let toD = '';
      let lastReport = null;

      async function loadAndDraw() {
        const list = suiteFilter === 'GUNOTSAV' ? gunCat : (suiteFilter === 'UDISE' ? udiCat : (suiteFilter === 'MIS' ? misCat : all));
        if (!list.some(x => x.key === selType) && list.length) selType = list[0].key;
        const [rep, subsRes] = await Promise.all([
          api('POST', '/api/erp/documents/reports/generate', { report_type: selType, financial_year: fyFilter, from_date: fromD, to_date: toD }),
          api('GET', '/api/erp/documents/reports/submissions'),
        ]);
        lastReport = rep;
        const subs = subsRes.items || [];

        stage.innerHTML = `
          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h3 style="margin:0">${ic('chart')} Gunotsav (15), UDISE+ (15) &amp; Institutional MIS (32) Center</h3>
                <p class="muted" style="margin:2px 0 0">Total ${all.length} Official Data Reports · Live Completeness Validation · Portrait/Landscape PDF, XLSX &amp; CSV</p>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${[['ALL', `All (${all.length})`], ['GUNOTSAV', `Gunotsav (${gunCat.length})`], ['UDISE', `UDISE+ (${udiCat.length})`], ['MIS', `MIS (${misCat.length})`]].map(([k, l]) => `<button type="button" class="btn btn-sm ${suiteFilter === k ? 'btn-primary' : 'btn-ghost'} dr-suite" data-s="${k}">${l}</button>`).join('')}
              </div>
            </div>

            <div class="grid g-4" style="gap:8px;margin-bottom:10px">
              <div class="fg" style="grid-column:span 2"><label>Select Official Report</label>
                <select id="dr-sel">${list.map(r => `<option value="${esc(r.key)}" ${selType === r.key ? 'selected' : ''}>${esc(r.title)}</option>`).join('')}</select>
              </div>
              <div class="fg"><label>From Date (Optional)</label><input id="dr-df" type="date" value="${esc(fromD)}"></div>
              <div class="fg"><label>To Date (Optional)</label><input id="dr-dt" type="date" value="${esc(toD)}"></div>
            </div>

            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="dr-ori" style="max-width:140px"><option value="portrait" ${orient === 'portrait' ? 'selected' : ''}>PDF Portrait</option><option value="landscape" ${orient === 'landscape' ? 'selected' : ''}>PDF Landscape</option></select>
              <button type="button" class="btn btn-primary btn-sm" id="dr-run">${ic('refresh')} Generate Preview</button>
              <button type="button" class="btn btn-ghost btn-sm" id="dr-dl-pdf">${ic('download')} PDF</button>
              <button type="button" class="btn btn-ghost btn-sm" id="dr-dl-xlsx">${ic('download')} Excel (.xlsx)</button>
              <button type="button" class="btn btn-ghost btn-sm" id="dr-dl-csv">${ic('download')} CSV</button>
              ${canWrite && ['GUNOTSAV', 'UDISE'].includes(rep.suite) ? `<button type="button" class="btn btn-primary btn-sm" id="dr-sub">${ic('check')} Save &amp; Submit for Approval</button>` : ''}
            </div>
          </div>

          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px">
              <div>
                <h4 style="margin:0">${esc(rep.title)}</h4>
                <div class="muted" style="font-size:12px">Source: ${esc(rep.source_module)} · Session: ${esc(rep.session_name)} · By: ${esc(rep.prepared_by)} · ${esc(rep.generated_at)}</div>
              </div>
              <span class="badge ${rep.completeness_pct >= 80 ? 'badge-ok' : 'badge-warn'}">Completeness: ${rep.completeness_pct}%</span>
            </div>
            ${rep.disclaimer ? `<div class="muted" style="font-size:12px;padding:8px 10px;border-left:3px solid #f59e0b;background:rgba(245,158,11,.08);margin-bottom:10px">${esc(rep.disclaimer)}</div>` : ''}
            ${(rep.missing_alerts || []).length ? `
              <div style="margin-bottom:10px">
                ${(rep.missing_alerts || []).slice(0, 6).map(a => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 10px;margin-bottom:4px;border-radius:8px;background:rgba(239,68,68,.08);font-size:12px">
                  <span><b>${esc(a.severity)}:</b> ${esc(a.message)}</span>
                  ${a.fix_route ? `<a class="btn btn-ghost btn-sm" href="#/${esc(a.fix_route)}">Fix in Source</a>` : ''}
                </div>`).join('')}
              </div>
            ` : ''}
            ${(rep.rows || []).length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr>${(rep.columns || []).map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
              <tbody>${(rep.rows || []).slice(0, 60).map(row => `<tr>${row.map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody>
            </table></div>` : '<p class="muted">No matching source records found for the selected filters.</p>'}
          </div>

          <div class="card" style="padding:14px">
            <h4 style="margin:0 0 8px">Gunotsav &amp; UDISE+ Approval Submissions (${subs.length})</h4>
            ${subs.length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr><th>Suite &amp; Report</th><th>Completeness</th><th>Status</th><th>Prepared / Approved</th><th style="text-align:right">Actions</th></tr></thead>
              <tbody>${subs.map(s => `
                <tr>
                  <td><span class="badge">${esc(s.report_suite)}</span> <b>${esc(s.category_title)}</b></td>
                  <td>${s.completeness_pct}%</td>
                  <td><span class="badge ${badgeCls(s.status)}">${esc(s.status)}</span></td>
                  <td>${esc(s.prepared_by)}${s.approved_by ? ` · App: ${esc(s.approved_by)}` : ''}</td>
                  <td style="text-align:right">
                    ${isPrincipal && s.status === 'SUBMITTED' ? `<button type="button" class="btn btn-primary btn-sm rs-act" data-id="${s.id}" data-act="APPROVED">Approve</button> <button type="button" class="btn btn-danger btn-sm rs-ret" data-id="${s.id}">Return</button>` : ''}
                    ${isPrincipal && s.status === 'APPROVED' ? `<button type="button" class="btn btn-primary btn-sm rs-act" data-id="${s.id}" data-act="FINALISED">Finalise</button>` : ''}
                  </td>
                </tr>
              `).join('')}</tbody>
            </table></div>` : '<p class="muted">No Gunotsav / UDISE+ approval packets submitted yet.</p>'}
          </div>
        `;
        window.hydrateIcons(stage);

        $$('.dr-suite', stage).forEach(b => { b.onclick = () => { suiteFilter = b.dataset.s; loadAndDraw(); }; });
        $('#dr-run', stage).onclick = () => {
          selType = $('#dr-sel', stage).value;
          fromD = $('#dr-df', stage).value;
          toD = $('#dr-dt', stage).value;
          orient = $('#dr-ori', stage).value;
          loadAndDraw();
        };
        const expUrl = fmt => {
          const qs = new URLSearchParams({ report_type: selType, format: fmt, orientation: $('#dr-ori', stage).value });
          if (fromD) qs.set('from_date', fromD);
          if (toD) qs.set('to_date', toD);
          return `/api/erp/documents/reports/export?${qs.toString()}`;
        };
        $('#dr-dl-pdf', stage).onclick = e => download(expUrl('pdf'), e.currentTarget, `${selType}.pdf`);
        $('#dr-dl-xlsx', stage).onclick = e => download(expUrl('xlsx'), e.currentTarget, `${selType}.xlsx`);
        $('#dr-dl-csv', stage).onclick = e => download(expUrl('csv'), e.currentTarget, `${selType}.csv`);

        const subB = $('#dr-sub', stage);
        if (subB && lastReport) {
          subB.onclick = async () => {
            try {
              await api('POST', '/api/erp/documents/reports/submissions', { report_type: selType, submit_now: true });
              toast(`${lastReport.suite} report submitted for Principal approval.`, 'success');
              loadAndDraw();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        }
        $$('.rs-act', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/erp/documents/reports/submissions/${b.dataset.id}/transition`, { action: b.dataset.act });
              toast(`Submission -> ${b.dataset.act}.`, 'success');
              loadAndDraw();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
        $$('.rs-ret', stage).forEach(b => {
          b.onclick = () => {
            modal({
              title: 'Return Submission for Correction',
              body: `<div class="fg"><label>Review Remarks <span class="req">*</span></label><textarea id="rs-rem" rows="3"></textarea></div><div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-danger" id="rs-go">Return</button></div>`,
              onOpen: (f, close) => {
                $('#rs-go', f).onclick = async () => {
                  try {
                    await api('POST', `/api/erp/documents/reports/submissions/${b.dataset.id}/transition`, { action: 'RETURNED', remarks: $('#rs-rem', f).value.trim() });
                    toast('Returned with remarks.', 'warning');
                    close();
                    loadAndDraw();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        });
      }
      await loadAndDraw();
    }

    // ----------------------------------------------------------------- Tab: Activity 3 SMDC & Resolutions
    async function renderSmdcTab() {
      let selectedMtgId = null;
      async function reload() {
        const [mRes, rRes] = await Promise.all([
          api('GET', `/api/erp/documents/smdc/meetings?${globalSearch ? `q=${encodeURIComponent(globalSearch)}` : ''}`),
          api('GET', '/api/erp/documents/smdc/resolutions'),
        ]);
        const mtgs = mRes.items || [];
        const ress = rRes.items || [];
        if (!selectedMtgId && mtgs.length) selectedMtgId = mtgs[0].id;
        let det = null;
        if (selectedMtgId) {
          try { det = await api('GET', `/api/erp/documents/smdc/meetings/${selectedMtgId}`); } catch (_) {}
        }
        const scats = catalogs.smdc_categories || [];

        stage.innerHTML = `
          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
              <div>
                <h3 style="margin:0">${ic('users')} SMDC &amp; School Council Meetings (${mtgs.length})</h3>
                <p class="muted" style="margin:2px 0 0">18 Committee Document Categories · Member Attendance · Resolutions &amp; Action Taken Tracking</p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost btn-sm" id="sm-atr-pdf">${ic('download')} Action Taken PDF</button>
                <button type="button" class="btn btn-ghost btn-sm" id="sm-atr-xlsx">${ic('download')} Action Taken XLSX</button>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="sm-new">${ic('plus')} Create Meeting / Record</button>` : ''}
              </div>
            </div>
          </div>

          <div class="grid g-2" style="gap:14px;margin-bottom:14px">
            <div class="card" style="padding:14px;margin:0">
              <h4 style="margin:0 0 8px">Meetings &amp; Committee Proceedings</h4>
              ${mtgs.length ? `<div class="table-wrap"><table class="tbl">
                <thead><tr><th>Meeting No &amp; Date</th><th>Category &amp; Title</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead>
                <tbody>
                  ${mtgs.map(m => `
                    <tr>
                      <td><code>${esc(m.meeting_no)}</code><div class="muted" style="font-size:11px">${esc(m.meeting_date)}</div></td>
                      <td><b>${esc(m.meeting_title)}</b><div class="muted" style="font-size:11px">${esc(m.doc_category)} · Att: ${m.present_count || 0}/${m.total_members || 0} · Res: ${m.resolution_count || 0}</div></td>
                      <td><span class="badge ${badgeCls(m.status)}">${esc(m.status)}</span></td>
                      <td style="text-align:right;white-space:nowrap">
                        <button type="button" class="btn btn-ghost btn-sm sm-open" data-id="${m.id}">Open</button>
                        <button type="button" class="btn btn-ghost btn-sm sm-pdf" data-id="${m.id}">PDF</button>
                      </td>
                    </tr>
                  `).join('')}
                </tbody>
              </table></div>` : '<p class="muted">No SMDC meetings recorded yet.</p>'}
            </div>

            <div class="card" style="padding:14px;margin:0">
              ${det ? `
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px">
                  <h4 style="margin:0">${esc(det.meeting.meeting_no)} — ${esc(det.meeting.meeting_title)}</h4>
                  <span class="badge ${badgeCls(det.meeting.status)}">${esc(det.meeting.status)}</span>
                </div>
                <div class="muted" style="font-size:12px;margin-bottom:8px">${esc(det.meeting.meeting_date)} ${esc(det.meeting.meeting_time)} · ${esc(det.meeting.venue)} · Chair: ${esc(det.meeting.chairperson_name || 'Principal')}</div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
                  ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-add-att">${ic('plus')} Attendance</button>` : ''}
                  ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-add-res">${ic('plus')} Resolution</button>` : ''}
                  ${canWrite && ['DRAFT', 'RETURNED'].includes(det.meeting.status) ? `<button type="button" class="btn btn-primary btn-sm sm-tr" data-id="${det.meeting.id}" data-act="SUBMIT">Submit</button>` : ''}
                  ${isPrincipal && det.meeting.status === 'SUBMITTED' ? `<button type="button" class="btn btn-primary btn-sm sm-tr" data-id="${det.meeting.id}" data-act="APPROVED">Approve</button> <button type="button" class="btn btn-danger btn-sm sm-ret" data-id="${det.meeting.id}">Return</button>` : ''}
                  ${isPrincipal && ['APPROVED', 'SUBMITTED'].includes(det.meeting.status) ? `<button type="button" class="btn btn-primary btn-sm sm-tr" data-id="${det.meeting.id}" data-act="FINALISED">Finalise</button>` : ''}
                  <button type="button" class="btn btn-ghost btn-sm sm-pdf" data-id="${det.meeting.id}">${ic('download')} Minutes PDF</button>
                </div>
                <div style="font-size:12px;margin-bottom:8px"><b>Agenda:</b> ${esc(det.meeting.agenda_summary || '—')}</div>
                <div style="font-size:12px;margin-bottom:10px"><b>Members Recorded (${det.attendance.length}):</b> ${det.attendance.map(a => `<span class="badge ${badgeCls(a.attendance_status)}">${esc(a.member_name)} (${esc(a.attendance_status)})</span>`).join(' ') || 'None yet'}</div>
              ` : '<p class="muted">Select or create a meeting to manage attendance, resolutions &amp; approvals.</p>'}
            </div>
          </div>

          <div class="card" style="padding:14px">
            <h4 style="margin:0 0 8px">SMDC Resolution &amp; Action Taken Register (${ress.length})</h4>
            ${ress.length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr><th>Resolution ID &amp; Meeting</th><th>Description</th><th>Responsible / Target</th><th>Status</th><th style="text-align:right">Update</th></tr></thead>
              <tbody>${ress.map(r => `
                <tr>
                  <td><code>${esc(r.resolution_no)}</code><div class="muted" style="font-size:11px">${esc(r.meeting_no)} (${esc(r.resolution_date)})</div></td>
                  <td><b>${esc(r.description)}</b>${r.action_taken_details ? `<div class="muted" style="font-size:11px">Action: ${esc(r.action_taken_details)}</div>` : ''}</td>
                  <td>${esc(r.responsible_person || '—')}<div class="muted" style="font-size:11px">Due: ${esc(r.target_date || '—')}</div></td>
                  <td><span class="badge ${badgeCls(r.status)}">${esc(r.status)}</span></td>
                  <td style="text-align:right">${canWrite && r.status !== 'COMPLETED' ? `<button type="button" class="btn btn-primary btn-sm sr-done" data-id="${r.id}">Mark Completed</button>` : '—'}</td>
                </tr>
              `).join('')}</tbody>
            </table></div>` : '<p class="muted">No resolutions added yet.</p>'}
          </div>
        `;
        window.hydrateIcons(stage);

        $('#sm-atr-pdf', stage).onclick = e => download('/api/erp/documents/smdc/resolutions/export?format=pdf', e.currentTarget, 'SMDC_Action_Taken_Report.pdf');
        $('#sm-atr-xlsx', stage).onclick = e => download('/api/erp/documents/smdc/resolutions/export?format=xlsx', e.currentTarget, 'SMDC_Action_Taken_Report.xlsx');
        $$('.sm-open', stage).forEach(b => { b.onclick = () => { selectedMtgId = Number(b.dataset.id); reload(); }; });
        $$('.sm-pdf', stage).forEach(b => { b.onclick = e => download(`/api/erp/documents/smdc/meetings/${b.dataset.id}/pdf`, e.currentTarget, `SMDC_Minutes_${b.dataset.id}.pdf`); });

        $$('.sm-tr', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/erp/documents/smdc/meetings/${b.dataset.id}/transition`, { action: b.dataset.act });
              toast(`Meeting minutes -> ${b.dataset.act}.`, 'success');
              reload();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
        $$('.sm-ret', stage).forEach(b => {
          b.onclick = () => {
            modal({
              title: 'Return SMDC Minutes for Correction',
              body: `<div class="fg"><label>Remarks <span class="req">*</span></label><textarea id="sr-rem" rows="3"></textarea></div><div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-danger" id="sr-go">Return</button></div>`,
              onOpen: (f, close) => {
                $('#sr-go', f).onclick = async () => {
                  try {
                    await api('POST', `/api/erp/documents/smdc/meetings/${b.dataset.id}/transition`, { action: 'RETURNED', remarks: $('#sr-rem', f).value.trim() });
                    toast('Returned with remarks.', 'warning');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        });
        $$('.sr-done', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('PUT', `/api/erp/documents/smdc/resolutions/${b.dataset.id}`, { status: 'COMPLETED', action_taken_details: 'Verified & executed' });
              toast('Resolution marked completed.', 'success');
              reload();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });

        const newB = $('#sm-new', stage);
        if (newB) {
          newB.onclick = () => {
            modal({
              title: 'Create SMDC / Council Meeting Record',
              icon: 'users',
              body: `
                <div class="erp-form-grid">
                  <div class="erp-form-row">
                    <div class="fg"><label>Document Category</label><select id="smm-cat">${scats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select></div>
                    <div class="fg"><label>Meeting Date</label><input id="smm-dt" type="date" value="${new Date().toISOString().slice(0, 10)}"></div>
                  </div>
                  <div class="fg"><label>Meeting / Document Title <span class="req">*</span></label><input id="smm-tit" placeholder="e.g. Quarterly SMDC Review & School Plan"></div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Chairperson</label><input id="smm-chr" value="${esc((catalogs.letterhead || {}).principal_name || 'Principal')}"></div>
                    <div class="fg"><label>Time &amp; Venue</label><input id="smm-ven" value="School Conference Hall"></div>
                  </div>
                  <div class="fg"><label>Agenda Items</label><textarea id="smm-ag" rows="2"></textarea></div>
                  <div class="fg"><label>Discussions &amp; Proceedings</label><textarea id="smm-dis" rows="3"></textarea></div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="smm-go">Save Meeting Draft</button></div>
              `,
              onOpen: (f, close) => {
                $('#smm-go', f).onclick = async () => {
                  try {
                    const res = await api('POST', '/api/erp/documents/smdc/meetings', {
                      doc_category: $('#smm-cat', f).value,
                      meeting_date: $('#smm-dt', f).value,
                      meeting_title: $('#smm-tit', f).value.trim(),
                      chairperson_name: $('#smm-chr', f).value.trim(),
                      venue: $('#smm-ven', f).value.trim(),
                      agenda_summary: $('#smm-ag', f).value.trim(),
                      discussion_details: $('#smm-dis', f).value.trim(),
                    });
                    selectedMtgId = res.meeting.id;
                    toast(`Created ${res.meeting.meeting_no}.`, 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }

        const attB = $('#sm-add-att', stage);
        if (attB && det) {
          attB.onclick = () => {
            modal({
              title: `Record SMDC Member Attendance (${esc(det.meeting.meeting_no)})`,
              body: `
                <div class="erp-form-grid">
                  <div class="erp-form-row">
                    <div class="fg"><label>Member Name <span class="req">*</span></label><input id="sa-nm"></div>
                    <div class="fg"><label>Role / Designation</label><input id="sa-rl" value="SMDC Member"></div>
                  </div>
                  <div class="fg"><label>Attendance Status</label><select id="sa-st"><option value="PRESENT">Present</option><option value="ABSENT">Absent</option><option value="EXCUSED">Excused</option></select></div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-primary" id="sa-go">Add Member</button></div>
              `,
              onOpen: (f, close) => {
                $('#sa-go', f).onclick = async () => {
                  try {
                    await api('POST', `/api/erp/documents/smdc/meetings/${det.meeting.id}/attendance`, {
                      member_name: $('#sa-nm', f).value.trim(),
                      role_designation: $('#sa-rl', f).value.trim(),
                      attendance_status: $('#sa-st', f).value,
                    });
                    toast('Attendance recorded.', 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }

        const resB = $('#sm-add-res', stage);
        if (resB && det) {
          resB.onclick = () => {
            modal({
              title: `Add SMDC Resolution (${esc(det.meeting.meeting_no)})`,
              body: `
                <div class="erp-form-grid">
                  <div class="fg"><label>Resolution Description <span class="req">*</span></label><textarea id="sre-ds" rows="3"></textarea></div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Responsible Person</label><input id="sre-rp"></div>
                    <div class="fg"><label>Department</label><input id="sre-dp" value="Office / Academic"></div>
                  </div>
                  <div class="fg"><label>Target Completion Date</label><input id="sre-td" type="date"></div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-primary" id="sre-go">Save Resolution</button></div>
              `,
              onOpen: (f, close) => {
                $('#sre-go', f).onclick = async () => {
                  try {
                    await api('POST', `/api/erp/documents/smdc/meetings/${det.meeting.id}/resolutions`, {
                      description: $('#sre-ds', f).value.trim(),
                      responsible_person: $('#sre-rp', f).value.trim(),
                      assigned_department: $('#sre-dp', f).value.trim(),
                      target_date: $('#sre-td', f).value,
                    });
                    toast('Resolution added.', 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }
      }
      await reload();
    }

    // ----------------------------------------------------------------- Tab: Activity 4 Digital Archive & Versions
    async function renderArchiveTab() {
      let catFilter = '';
      let stFilter = '';
      const acats = catalogs.archive_categories || [];

      async function reload() {
        const qs = new URLSearchParams();
        if (catFilter) qs.set('category', catFilter);
        if (stFilter) qs.set('status', stFilter);
        if (globalSearch) qs.set('q', globalSearch);
        const res = await api('GET', `/api/erp/documents/archive?${qs.toString()}`);
        const items = res.items || [];
        const vault = res.vault_files || [];

        stage.innerHTML = `
          <div class="card" style="padding:14px;margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h3 style="margin:0">${ic('layers')} Versioned Digital Document Archive (${items.length})</h3>
                <p class="muted" style="margin:2px 0 0">17 Structured Repository Folders · Check-In New Versions (Non-Destructive) · Access Classification &amp; Audit</p>
              </div>
              ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="ar-up">${ic('upload')} Upload to Archive</button>` : ''}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <select id="ar-f-cat" style="max-width:250px"><option value="">All 17 Archive Categories</option>${acats.map(c => `<option value="${esc(c)}" ${catFilter === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
              <select id="ar-f-st" style="max-width:160px"><option value="">All Statuses</option>${['ACTIVE', 'APPROVED', 'ARCHIVED', 'OBSOLETE'].map(s => `<option value="${s}" ${stFilter === s ? 'selected' : ''}>${s}</option>`).join('')}</select>
              <button type="button" class="btn btn-ghost btn-sm" id="ar-apply">Apply Filter</button>
            </div>
          </div>

          <div class="card" style="padding:14px;margin-bottom:14px">
            ${items.length ? `<div class="table-wrap"><table class="tbl">
              <thead><tr><th>Archive UID &amp; Date</th><th>Title &amp; Category</th><th>Class &amp; Status</th><th>Version / Downloads</th><th style="text-align:right">Actions</th></tr></thead>
              <tbody>
                ${items.map(a => `
                  <tr>
                    <td><code>${esc(a.archive_uid)}</code><div class="muted" style="font-size:11px">${esc(a.doc_date)} · ${esc(a.financial_year || '')}</div></td>
                    <td><b>${esc(a.title)}</b><div class="muted" style="font-size:11px">${esc(a.category)} · ${esc(a.original_name || '')}</div></td>
                    <td><span class="badge ${badgeCls(a.access_classification)}">${esc(a.access_classification)}</span> <span class="badge ${badgeCls(a.status)}">${esc(a.status)}</span></td>
                    <td><b>v${a.current_version}</b> <span class="muted" style="font-size:11px">(${a.download_count || 0} DL)</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      <button type="button" class="btn btn-ghost btn-sm ar-dl" data-id="${a.id}" data-fn="${esc(a.original_name || `doc_${a.id}.pdf`)}">Download</button>
                      <button type="button" class="btn btn-ghost btn-sm ar-ver" data-id="${a.id}">Versions</button>
                      ${canWrite && a.status !== 'OBSOLETE' ? `<button type="button" class="btn btn-primary btn-sm ar-ci" data-id="${a.id}">New Revision</button>` : ''}
                      ${isPrincipal && a.status === 'ACTIVE' ? `<button type="button" class="btn btn-danger btn-sm ar-obs" data-id="${a.id}">Obsolete</button>` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table></div>` : '<p class="muted">No archived documents matched. Upload official PDFs, DOCX or XLSX files to build your permanent repository.</p>'}
          </div>

          <div class="card" style="padding:14px">
            <h4 style="margin:0 0 8px">Cross-Module Encrypted Vault Index (${vault.length})</h4>
            ${vault.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Module</th><th>File Name</th><th>Category</th><th>Size</th><th>Uploaded By</th></tr></thead><tbody>
              ${vault.slice(0, 20).map(v => `<tr><td><span class="badge">${esc(v.module_code)}</span></td><td><b>${esc(v.original_name)}</b></td><td>${esc(v.document_category)}</td><td>${Math.max(1, Math.round((v.size_bytes || 0) / 1024))} KB</td><td>${esc(v.uploaded_by)}</td></tr>`).join('')}
            </tbody></table></div>` : '<p class="muted">No cross-module vault uploads recorded.</p>'}
          </div>
        `;
        window.hydrateIcons(stage);

        $('#ar-apply', stage).onclick = () => {
          catFilter = $('#ar-f-cat', stage).value;
          stFilter = $('#ar-f-st', stage).value;
          reload();
        };
        $$('.ar-dl', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/documents/archive/${b.dataset.id}/download`, e.currentTarget, b.dataset.fn);
        });
        $$('.ar-obs', stage).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/erp/documents/archive/${b.dataset.id}/status`, { status: 'OBSOLETE', remarks: 'Superseded by Principal' });
              toast('Document marked obsolete (history preserved).', 'warning');
              reload();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
        $$('.ar-ver', stage).forEach(b => {
          b.onclick = async () => {
            try {
              const det = await api('GET', `/api/erp/documents/archive/${b.dataset.id}`);
              const vers = det.versions || [];
              modal({
                title: `Version History — ${esc(det.item.archive_uid)}`,
                icon: 'clock',
                body: `<div class="table-wrap"><table class="tbl"><thead><tr><th>Version</th><th>File</th><th>Date / Revised By</th><th>Remarks</th><th>Download</th></tr></thead><tbody>
                  ${vers.map(v => `<tr><td><b>v${v.version_no}</b></td><td>${esc(v.file_name)}</td><td>${esc(v.revision_date)} · ${esc(v.revised_by)}</td><td>${esc(v.revision_remarks)}</td><td><button type="button" class="btn btn-ghost btn-sm av-dl" data-aid="${det.item.id}" data-ver="${v.version_no}" data-fn="v${v.version_no}_${esc(v.file_name)}">Get v${v.version_no}</button></td></tr>`).join('')}
                </tbody></table></div>`,
                onOpen: f => {
                  $$('.av-dl', f).forEach(db => {
                    db.onclick = e => download(`/api/erp/documents/archive/${db.dataset.aid}/download?version=${db.dataset.ver}`, e.currentTarget, db.dataset.fn);
                  });
                },
              });
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
        $$('.ar-ci', stage).forEach(b => {
          b.onclick = () => {
            modal({
              title: 'Check In New Document Version',
              icon: 'upload',
              body: `
                <div class="erp-form-grid">
                  <div class="fg"><label>Select Revised File <span class="req">*</span></label><input id="ci-file" type="file" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt"></div>
                  <div class="fg"><label>Revision Remarks <span class="req">*</span></label><input id="ci-rem" placeholder="e.g. Updated figures per Audit Committee"></div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="ci-go">Upload New Version</button></div>
              `,
              onOpen: (f, close) => {
                $('#ci-go', f).onclick = async () => {
                  const fl = $('#ci-file', f).files[0];
                  if (!fl) { toast('Please select a file.', 'error'); return; }
                  try {
                    const b64 = await fileToBase64(fl);
                    const det = await api('POST', `/api/erp/documents/archive/${b.dataset.id}/version`, {
                      filename: fl.name, content_base64: b64, revision_remarks: $('#ci-rem', f).value.trim(),
                    });
                    toast(`Checked in version v${det.item.current_version}.`, 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        });

        const upB = $('#ar-up', stage);
        if (upB) {
          upB.onclick = () => {
            modal({
              title: 'Upload Official Document to Digital Archive',
              icon: 'upload',
              body: `
                <div class="erp-form-grid">
                  <div class="erp-form-row">
                    <div class="fg"><label>Document Title <span class="req">*</span></label><input id="au-tit"></div>
                    <div class="fg"><label>Category</label><select id="au-cat">${acats.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select></div>
                  </div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Access Classification</label><select id="au-cls"><option value="INTERNAL">Internal (School Admin)</option><option value="PUBLIC">Public (Staff/Teachers)</option><option value="CONFIDENTIAL">Confidential (Principal/Audit Only)</option></select></div>
                    <div class="fg"><label>Reference No / FY</label><input id="au-ref" placeholder="Ref No"></div>
                  </div>
                  <div class="erp-form-row">
                    <div class="fg"><label>Department</label><input id="au-dept" value="Office Administration"></div>
                    <div class="fg"><label>Keywords / Tags</label><input id="au-kw" placeholder="audit, grant, circular"></div>
                  </div>
                  <div class="fg"><label>Select File (PDF, DOCX, XLSX, CSV, IMG) <span class="req">*</span></label><input id="au-file" type="file" accept=".pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.txt"></div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="au-go">Store in Vault Archive</button></div>
              `,
              onOpen: (f, close) => {
                $('#au-go', f).onclick = async () => {
                  const fl = $('#au-file', f).files[0];
                  if (!fl) { toast('Please select a file.', 'error'); return; }
                  try {
                    const b64 = await fileToBase64(fl);
                    const res = await api('POST', '/api/erp/documents/archive', {
                      title: $('#au-tit', f).value.trim(),
                      category: $('#au-cat', f).value,
                      access_classification: $('#au-cls', f).value,
                      ref_no: $('#au-ref', f).value.trim(),
                      department: $('#au-dept', f).value.trim(),
                      keywords: $('#au-kw', f).value.trim(),
                      filename: fl.name,
                      content_base64: b64,
                    });
                    toast(`Archived as ${res.item.archive_uid}.`, 'success');
                    close();
                    reload();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }
      }
      await reload();
    }

    // ----------------------------------------------------------------- Tab: Templates & Approvals
    async function renderTemplatesTab() {
      const res = await api('GET', '/api/erp/documents/templates');
      const items = res.items || [];
      stage.innerHTML = `
        <div class="card" style="padding:14px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
            <h3 style="margin:0">${ic('file')} Official Letter &amp; Notice Templates (${items.length})</h3>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="tp-new">${ic('plus')} New Custom Template</button>` : ''}
          </div>
          <div class="table-wrap"><table class="tbl"><thead><tr><th>Template Name &amp; Code</th><th>Kind / Category</th><th>Language</th><th>Default Subject</th><th>Usage</th></tr></thead><tbody>
            ${items.map(t => `<tr><td><b>${esc(t.template_name)}</b><div class="muted" style="font-size:11px"><code>${esc(t.template_code)}</code></div></td><td><span class="badge">${esc(t.doc_kind)}</span> ${esc(t.category_code)}</td><td>${esc(t.language)}</td><td>${esc(t.default_subject)}</td><td>${t.usage_count || 0}</td></tr>`).join('')}
          </tbody></table></div>
        </div>
      `;
      window.hydrateIcons(stage);
      const nb = $('#tp-new', stage);
      if (nb) {
        nb.onclick = () => {
          modal({
            title: 'Create Document Template',
            body: `
              <div class="erp-form-grid">
                <div class="erp-form-row"><div class="fg"><label>Template Name <span class="req">*</span></label><input id="tn-nm"></div><div class="fg"><label>Kind</label><select id="tn-kd"><option value="LETTER">LETTER</option><option value="NOTICE">NOTICE</option></select></div></div>
                <div class="fg"><label>Default Subject</label><input id="tn-sub"></div>
                <div class="fg"><label>Default Body</label><textarea id="tn-bd" rows="4"></textarea></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-primary" id="tn-go">Save Template</button></div>
            `,
            onOpen: (f, close) => {
              $('#tn-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/documents/templates', {
                    template_name: $('#tn-nm', f).value.trim(), doc_kind: $('#tn-kd', f).value,
                    default_subject: $('#tn-sub', f).value.trim(), default_body: $('#tn-bd', f).value.trim(),
                  });
                  toast('Template saved.', 'success');
                  close();
                  renderTemplatesTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
    }

    async function renderApprovalsTab() {
      await refreshDashCounts();
      const pend = dash.pending_approvals || [];
      stage.innerHTML = `
        <div class="grid g-2" style="gap:14px">
          <div class="card" style="padding:14px;margin:0;min-width:0">
            <h3 style="margin:0 0 8px">${ic('check')} Unified Principal Clearance Queue (${pend.length})</h3>
            ${pend.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Type / Ref</th><th>Title</th><th>By</th><th style="text-align:right">Action</th></tr></thead><tbody>
              ${pend.map(p => `<tr>
                <td><span class="badge">${esc(p.kind)}</span> <code>${esc(p.ref)}</code></td>
                <td><b>${esc(p.title)}</b></td>
                <td>${esc(p.by)}</td>
                <td style="text-align:right">${isPrincipal ? `<button type="button" class="btn btn-primary btn-sm ap-go" data-kind="${p.kind}" data-id="${p.id}">Approve</button>` : 'Awaiting Principal'}</td>
              </tr>`).join('')}
            </tbody></table></div>` : '<p class="muted">No items currently awaiting clearance.</p>'}
          </div>
          <div class="card" style="padding:14px;margin:0">
            <h3 style="margin:0 0 8px">${ic('download')} Quick Institutional Exports</h3>
            <div style="display:grid;gap:8px">
              <button type="button" class="btn btn-ghost btn-sm ap-dl" data-url="/api/erp/documents/reports/export?report_type=udise_consolidated_session&format=xlsx" data-fn="UDISE_Session_Consolidated.xlsx">${ic('download')} UDISE+ Consolidated Workbook (.xlsx)</button>
              <button type="button" class="btn btn-ghost btn-sm ap-dl" data-url="/api/erp/documents/reports/export?report_type=gun_consolidated_annual&format=pdf" data-fn="Gunotsav_Annual_Report.pdf">${ic('download')} Gunotsav Consolidated Report (.pdf)</button>
              <button type="button" class="btn btn-ghost btn-sm ap-dl" data-url="/api/erp/documents/smdc/resolutions/export?format=pdf" data-fn="SMDC_Action_Taken_Report.pdf">${ic('download')} SMDC Action Taken Report (.pdf)</button>
              <button type="button" class="btn btn-ghost btn-sm ap-dl" data-url="/api/erp/office/records/export" data-fn="Office_Correspondence_Register.xlsx">${ic('download')} Office Correspondence Register (.xlsx)</button>
            </div>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);
      $$('.ap-dl', stage).forEach(b => { b.onclick = e => download(b.dataset.url, e.currentTarget, b.dataset.fn); });
      $$('.ap-go', stage).forEach(b => {
        b.onclick = async () => {
          try {
            if (b.dataset.kind === 'LETTER') await api('POST', `/api/erp/documents/letters/${b.dataset.id}/action`, { action: 'APPROVE' });
            else if (b.dataset.kind === 'SMDC') await api('POST', `/api/erp/documents/smdc/meetings/${b.dataset.id}/transition`, { action: 'APPROVED' });
            else await api('POST', `/api/erp/documents/reports/submissions/${b.dataset.id}/transition`, { action: 'APPROVED' });
            toast(`${b.dataset.kind} item approved.`, 'success');
            renderApprovalsTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
    }

    async function renderTab() {
      if (activeTab === 'letters') await renderLettersTab();
      else if (activeTab === 'notices') await renderNoticesTab();
      else if (activeTab === 'reports') await renderReportsTab();
      else if (activeTab === 'smdc') await renderSmdcTab();
      else if (activeTab === 'archive') await renderArchiveTab();
      else if (activeTab === 'templates') await renderTemplatesTab();
      else if (activeTab === 'approvals') await renderApprovalsTab();
      else await renderOverview();
    }

    await renderTab();
  }

  // Scoped Teacher / Public Notice & Circular View
  async function renderPublicDocumentsView(el, B) {
    const { api, download, esc, ic } = B;
    const [nRes, aRes] = await Promise.all([
      api('GET', '/api/erp/documents/notices'),
      api('GET', '/api/erp/documents/archive'),
    ]);
    const notices = nRes.items || [];
    const pubArch = aRes.items || [];
    el.innerHTML = `
      <div class="stu-hub-hero" style="margin-bottom:14px">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel"><div class="stu-owl-stage" id="pdoc-owl"></div><div class="stu-owl-bubble">Official School Notices &amp; Public Circulars.</div></div>
          <div>
            <h2 style="margin:0 0 6px;color:#fff">Published School Notices &amp; Circulars</h2>
            <p class="muted" style="color:rgba(226,232,240,.9);margin:0">View &amp; download officially published notices and public documents authorised for your role.</p>
          </div>
        </div>
      </div>
      <div class="card" style="padding:14px;margin-bottom:14px">
        <h3 style="margin:0 0 8px">${ic('bell')} Published Official Notices (${notices.length})</h3>
        ${notices.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Notice No</th><th>Title</th><th>Event / Audience</th><th style="text-align:right">Download</th></tr></thead><tbody>
          ${notices.map(n => `<tr><td><code>${esc(n.notice_no || `NTC-${n.id}`)}</code></td><td><b>${esc(n.title)}</b></td><td>${esc(n.event_date || 'Notice')} · ${esc(n.audience)}</td><td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm pn-pdf" data-id="${n.id}">PDF</button> <button type="button" class="btn btn-ghost btn-sm pn-docx" data-id="${n.id}">DOCX</button></td></tr>`).join('')}
        </tbody></table></div>` : '<p class="muted">No published notices available right now.</p>'}
      </div>
      <div class="card" style="padding:14px">
        <h3 style="margin:0 0 8px">${ic('layers')} Public Digital Archive Documents (${pubArch.length})</h3>
        ${pubArch.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Archive ID</th><th>Title</th><th>Category</th><th style="text-align:right">Download</th></tr></thead><tbody>
          ${pubArch.map(a => `<tr><td><code>${esc(a.archive_uid)}</code></td><td><b>${esc(a.title)}</b></td><td>${esc(a.category)}</td><td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm pa-dl" data-id="${a.id}" data-fn="${esc(a.original_name || `doc_${a.id}.pdf`)}">Download</button></td></tr>`).join('')}
        </tbody></table></div>` : '<p class="muted">No public circulars in archive.</p>'}
      </div>
    `;
    window.hydrateIcons(el);
    window.SmartOwl?.mount($('#pdoc-owl', el), { size: 'sm', theme: 'dark', state: 'idle', showBubble: false });
    $$('.pn-pdf', el).forEach(b => { b.onclick = e => download(`/api/erp/documents/notices/${b.dataset.id}/pdf`, e.currentTarget, `Notice_${b.dataset.id}.pdf`); });
    $$('.pn-docx', el).forEach(b => { b.onclick = e => download(`/api/erp/documents/notices/${b.dataset.id}/docx`, e.currentTarget, `Notice_${b.dataset.id}.docx`); });
    $$('.pa-dl', el).forEach(b => { b.onclick = e => download(`/api/erp/documents/archive/${b.dataset.id}/download`, e.currentTarget, b.dataset.fn); });
  }

  window.renderErpDocumentsPage = renderErpDocumentsPage;
})();
