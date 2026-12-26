/* Fuleswari EduPortal — Phase 7 Gunotsav & School Communication UI + UX Phase 4 Forms, Search & Pagination */
(() => {
  'use strict';

  function readB64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(file);
    });
  }

  function kpiRow(items) {
    return `<div class="erp-kpi-grid">
      ${items.map((k) => `<div class="erp-kpi-card">
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-val" style="color:${k.color || 'var(--ink)'}">${k.val}</div>
      </div>`).join('')}
    </div>`;
  }

  // ------------------------------------------------------------------ Module L: Gunotsav Management
  async function renderErpGunotsavPage(el) {
    const { api, download, toast, modal, closeModal, renderEmpty, renderPager, ui, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'academic', 'office', 'teacher']);
    const canVerify = can(['super_admin', 'principal', 'academic']);
    let cycleId = '';
    let domainFilter = '';
    let statusFilter = '';
    let searchQ = '';
    let gunPage = 1;
    let gunPageSize = 15;

    async function load() {
      el.innerHTML = ui.skeletonCards ? `${ui.skeletonCards(5)}${ui.skeletonRows(5)}` : '<div class="skeleton" style="height:240px"></div>';
      const qs = new URLSearchParams();
      if (cycleId) qs.set('cycle_id', cycleId);
      if (domainFilter) qs.set('domain', domainFilter);
      if (statusFilter) qs.set('status', statusFilter);
      const qStr = qs.toString() ? `?${qs.toString()}` : '';
      const dash = await api('GET', `/api/erp/gunotsav/dashboard${qStr}`);
      const cycles = dash.cycles || [];
      const active = dash.active_cycle;
      if (!cycleId && active) cycleId = String(active.id);
      const sm = dash.summary || {};
      const allItems = dash.items || [];
      const pg = ui.paginateRows(allItems, {
        query: searchQ,
        page: gunPage,
        pageSize: gunPageSize,
        searchFn: (it, q) => `${it.item_code} ${it.domain} ${it.title} ${it.register_template} ${it.responsible_name}`.toLowerCase().includes(q),
      });
      gunPage = pg.page;
      const teachers = dash.teachers || [];
      const doms = dash.domain_summary || [];

      el.innerHTML = `
        <div class="card erp-header">
          <div>
            <h2 style="margin:0">${ic('trophy')} Gunotsav Quality Assurance &amp; Checklist</h2>
            <p class="muted" style="margin:4px 0 0">Configurable assessment cycles, domain registers, private vault evidence &amp; verification readiness.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <select id="gun-cycle-sel" class="input" style="width:auto" aria-label="Select Gunotsav cycle">
              ${cycles.map((c) => `<option value="${c.id}" ${active && c.id === active.id ? 'selected' : ''}>${esc(c.cycle_name)} (${esc(c.assessment_year)})</option>`).join('')}
            </select>
            ${canVerify ? `<button class="btn btn-sm" id="gun-new-cycle">${ic('plus')} New Cycle</button>` : ''}
            ${canWrite ? `<button class="btn btn-primary btn-sm" id="gun-new-item">${ic('plus')} Add Checklist Item</button>` : ''}
            <button class="btn btn-sm" id="gun-exp-xlsx">${ic('download')} Excel</button>
            <button class="btn btn-sm" id="gun-exp-pdf">${ic('printer')} Summary PDF</button>
          </div>
        </div>

        ${kpiRow([
          { label: 'Checklist Items', val: String(sm.total_items || 0) },
          { label: 'Verified Items', val: String(sm.verified_items || 0), color: '#16A34A' },
          { label: 'Ready For Verify', val: String(sm.ready_for_verify || 0), color: '#D97706' },
          { label: 'Readiness Progress', val: `${Number(sm.readiness_pct || 0).toFixed(1)}%`, color: '#12336B' },
          { label: 'Self-Eval Score', val: `${Number(sm.score_obtained || 0).toFixed(1)} / ${Number(sm.score_max || 0).toFixed(1)}` },
        ])}

        <div class="card" style="margin-bottom:14px">
          <h3 style="margin-top:0">Domain Readiness</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px">
            ${doms.map((d) => {
              const pct = d.total ? Math.round((d.verified / d.total) * 100) : 0;
              const tone = pct >= 80 ? 'ok' : pct >= 35 ? 'primary' : 'warn';
              return `<div style="border:1px solid var(--line,#e2e8f0);border-radius:10px;padding:10px 12px">
                <div style="display:flex;justify-content:space-between;font-size:.82rem;font-weight:600;margin-bottom:6px">
                  <span>${esc(d.domain.replace(/_/g, ' '))}</span>
                  <span>${d.verified}/${d.total} (${pct}%)</span>
                </div>
                ${ui.progressBar ? ui.progressBar(pct, tone) : `<div class="erp-progress"><span class="erp-progress-bar" style="width:${pct}%"></span></div>`}
              </div>`;
            }).join('')}
          </div>
        </div>

        <div class="card">
          <div class="erp-toolbar">
            <h3 style="margin:0">Gunotsav Checklist &amp; Evidence Vault</h3>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="gun-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search code, title, teacher…" aria-label="Search Gunotsav items">
              <select id="gun-dom-filter" class="input" style="width:auto" aria-label="Filter Gunotsav domain">
                <option value="">All Domains</option>
                ${['SCHOOL_PROFILE', 'ACADEMIC_ASSESSMENT', 'INFRASTRUCTURE_WASH', 'HEALTH_WELLNESS', 'LIFE_SKILLS_SPORTS', 'BIODIVERSITY_GARDEN', 'LIBRARY_TLM', 'SMDC_COMMUNITY', 'DOCUMENTATION'].map((d) => `<option value="${d}" ${domainFilter === d ? 'selected' : ''}>${d.replace(/_/g, ' ')}</option>`).join('')}
              </select>
              <select id="gun-st-filter" class="input" style="width:auto" aria-label="Filter Gunotsav status">
                <option value="">All Statuses</option>
                ${['NOT_STARTED', 'IN_PROGRESS', 'READY_FOR_VERIFY', 'VERIFIED'].map((s) => `<option value="${s}" ${statusFilter === s ? 'selected' : ''}>${s}</option>`).join('')}
              </select>
            </div>
          </div>
          ${pg.items.length ? `<div class="table-wrap"><table class="table erp-table-sticky">
            <thead><tr><th>Code</th><th>Domain &amp; Requirement</th><th>Responsible</th><th>Status</th><th>Score</th><th>Vault Evidence</th><th>Actions</th></tr></thead>
            <tbody>
              ${pg.items.map((it) => {
                const stTone = it.status === 'VERIFIED' ? 'ok' : it.status === 'READY_FOR_VERIFY' ? 'info' : it.status === 'IN_PROGRESS' ? 'warn' : 'neutral';
                return `<tr>
                <td><code>${esc(it.item_code)}</code></td>
                <td>
                  <div style="font-size:.75rem;opacity:.75">${esc(it.domain)}</div>
                  <strong>${esc(it.title)}</strong>
                  ${it.register_template ? `<div class="muted" style="font-size:.78rem">Register: ${esc(it.register_template)}</div>` : ''}
                </td>
                <td>${esc(it.responsible_name || 'Unassigned')}${it.preparation_date ? `<div class="muted" style="font-size:.76rem">${esc(it.preparation_date)}</div>` : ''}</td>
                <td>${ui.statusBadge ? ui.statusBadge(it.status, stTone) : `<span class="badge ${it.status === 'VERIFIED' ? 'green' : 'amber'}">${esc(it.status)}</span>`}</td>
                <td>${Number(it.score_obtained).toFixed(1)} / ${Number(it.score_max).toFixed(0)}</td>
                <td>
                  ${(it.documents || []).map((d) => `<div><button class="btn btn-sm gun-dl-doc" data-doc="${d.id}" data-name="${esc(d.original_name)}">${ic('download')} ${esc(d.original_name)}</button></div>`).join('')}
                  ${canWrite ? `<button class="btn btn-sm gun-up-doc" data-id="${it.id}" data-code="${esc(it.item_code)}" style="margin-top:4px">${ic('plus')} Attach</button>` : ''}
                </td>
                <td style="white-space:nowrap">
                  ${canWrite ? `<button class="btn btn-sm gun-edit-btn" data-id="${it.id}">Update</button>` : ''}
                  ${canVerify ? ` <button class="btn btn-primary btn-sm gun-ver-btn" data-id="${it.id}">Verify</button>` : ''}
                </td>
              </tr>`;
              }).join('')}
            </tbody>
          </table></div>` : renderEmpty({ icon: 'trophy', title: 'No checklist items match', text: 'Adjust your domain/status filter or add a new checklist requirement.' })}
          ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, pageSize: gunPageSize, idPrefix: 'gun-pg' })}
        </div>
      `;

      ui.wirePager(el, 'gun-pg', {
        page: pg.page,
        totalPages: pg.totalPages,
        onPage: (np) => { gunPage = np; load(); },
        onPageSize: (ns) => { gunPageSize = ns; gunPage = 1; load(); },
      });
      el.querySelector('#gun-search')?.addEventListener('change', (e) => { searchQ = e.target.value; gunPage = 1; load(); });
      el.querySelector('#gun-cycle-sel')?.addEventListener('change', (e) => { cycleId = e.target.value; gunPage = 1; load(); });
      el.querySelector('#gun-dom-filter')?.addEventListener('change', (e) => { domainFilter = e.target.value; gunPage = 1; load(); });
      el.querySelector('#gun-st-filter')?.addEventListener('change', (e) => { statusFilter = e.target.value; gunPage = 1; load(); });
      el.querySelector('#gun-exp-xlsx')?.addEventListener('click', () => download(`/api/erp/gunotsav/export-xlsx?cycle_id=${encodeURIComponent(cycleId)}`, 'Gunotsav_Readiness.xlsx'));
      el.querySelector('#gun-exp-pdf')?.addEventListener('click', () => download(`/api/erp/gunotsav/export-pdf?cycle_id=${encodeURIComponent(cycleId)}`, 'Gunotsav_Summary.pdf'));

      el.querySelectorAll('.gun-dl-doc').forEach((b) => {
        b.addEventListener('click', () => download(`/api/erp/gunotsav/documents/${b.dataset.doc}`, b.dataset.name));
      });

      el.querySelectorAll('.gun-up-doc').forEach((b) => {
        b.addEventListener('click', () => {
          modal({
            title: `Attach Evidence to ${b.dataset.code}`,
            body: `
              <form id="gun-doc-form" class="erp-form-grid" novalidate>
                <label>Evidence File (PDF, Image, Excel, DOCX up to 5 MB) <span class="req">*</span>
                  <input name="file" type="file" class="input" required accept=".pdf,.png,.jpg,.jpeg,.xlsx,.csv,.txt,.docx">
                </label>
                <button class="btn btn-primary" type="submit">Upload to Private Vault</button>
              </form>
            `,
          });
          document.querySelector('#gun-doc-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const file = form.querySelector('input[type="file"]').files[0];
            if (!file) return;
            const btn = form.querySelector('button[type="submit"]');
            ui.setBusy(btn, true, 'Uploading…');
            try {
              const b64 = await readB64(file);
              await api('POST', `/api/erp/gunotsav/items/${b.dataset.id}/documents`, {
                filename: file.name,
                mime_type: file.type || 'application/octet-stream',
                content_base64: b64,
              });
              toast('Evidence stored in private vault', 'success');
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(btn, false);
            }
          });
        });
      });

      const openItemModal = (existing) => {
        const it = existing || {};
        modal({
          title: it.id ? `Update ${it.item_code}` : 'Add Gunotsav Checklist Item',
          body: `
            <form id="gun-item-form" class="erp-form-grid" novalidate>
              <input type="hidden" name="id" value="${it.id || ''}">
              <input type="hidden" name="cycle_id" value="${cycleId}">
              <label>Domain
                <select name="domain" class="input">
                  ${['SCHOOL_PROFILE', 'ACADEMIC_ASSESSMENT', 'INFRASTRUCTURE_WASH', 'HEALTH_WELLNESS', 'LIFE_SKILLS_SPORTS', 'BIODIVERSITY_GARDEN', 'LIBRARY_TLM', 'SMDC_COMMUNITY', 'DOCUMENTATION'].map((d) => `<option value="${d}" ${it.domain === d ? 'selected' : ''}>${d}</option>`).join('')}
                </select>
              </label>
              <label>Title <span class="req">*</span> <input name="title" class="input" required value="${esc(it.title || '')}"></label>
              <label>Register / Template Name <input name="register_template" class="input" value="${esc(it.register_template || '')}"></label>
              <div class="erp-form-row">
                <label>Responsible Teacher
                  <select name="responsible_teacher_id" class="input">
                    <option value="">-- Select / Custom --</option>
                    ${teachers.map((t) => `<option value="${t.id}" ${it.responsible_teacher_id === t.id ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}
                  </select>
                </label>
                <label>Prep Status
                  <select name="status" class="input">
                    <option value="NOT_STARTED" ${it.status === 'NOT_STARTED' ? 'selected' : ''}>NOT_STARTED</option>
                    <option value="IN_PROGRESS" ${!it.status || it.status === 'IN_PROGRESS' ? 'selected' : ''}>IN_PROGRESS</option>
                    <option value="READY_FOR_VERIFY" ${it.status === 'READY_FOR_VERIFY' ? 'selected' : ''}>READY_FOR_VERIFY</option>
                  </select>
                </label>
              </div>
              <label>Evidence Notes <textarea name="evidence_notes" rows="2" class="input">${esc(it.evidence_notes || '')}</textarea></label>
              <button class="btn btn-primary" type="submit">Save Checklist Item</button>
            </form>
          `,
        });
        document.querySelector('#gun-item-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving Item…');
          try {
            await api('POST', '/api/erp/gunotsav/items', Object.fromEntries(new FormData(form)));
            toast('Checklist item saved', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      };

      el.querySelector('#gun-new-item')?.addEventListener('click', () => openItemModal(null));
      el.querySelectorAll('.gun-edit-btn').forEach((b) => {
        b.addEventListener('click', () => openItemModal(allItems.find((x) => String(x.id) === b.dataset.id)));
      });

      el.querySelectorAll('.gun-ver-btn').forEach((b) => {
        b.addEventListener('click', () => {
          const it = allItems.find((x) => String(x.id) === b.dataset.id);
          if (!it) return;
          modal({
            title: `Verify ${it.item_code}`,
            body: `
              <form id="gun-ver-form" class="erp-form-grid" novalidate>
                <p style="margin:0"><strong>${esc(it.title)}</strong></p>
                <div class="erp-form-row">
                  <label>Verification Decision
                    <select name="status" class="input">
                      <option value="VERIFIED">VERIFIED (Approved)</option>
                      <option value="IN_PROGRESS">Return for Correction (IN_PROGRESS)</option>
                    </select>
                  </label>
                  <label>Score Obtained (Max ${it.score_max})
                    <input name="score_obtained" type="number" step="0.5" min="0" max="${it.score_max}" value="${it.score_obtained || it.score_max}" class="input" required>
                  </label>
                </div>
                <label>Verification Remarks <textarea name="evidence_notes" rows="2" class="input">${esc(it.evidence_notes || '')}</textarea></label>
                <button class="btn btn-primary" type="submit">Submit Verification</button>
              </form>
            `,
          });
          document.querySelector('#gun-ver-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const btn = form.querySelector('button[type="submit"]');
            ui.setBusy(btn, true, 'Submitting…');
            try {
              await api('POST', `/api/erp/gunotsav/items/${it.id}/verify`, Object.fromEntries(new FormData(form)));
              toast('Verification updated', 'success');
              window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Gunotsav Item Verified', message: 'Assessment score & verification updated.' });
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(btn, false);
            }
          });
        });
      });

      el.querySelector('#gun-new-cycle')?.addEventListener('click', () => {
        modal({
          title: 'Create New Gunotsav Assessment Cycle',
          body: `
            <form id="gun-cyc-form" class="erp-form-grid" novalidate>
              <label>Cycle Name <span class="req">*</span> <input name="cycle_name" class="input" required placeholder="e.g. Gunotsav Round-II 2026-27"></label>
              <div class="erp-form-row">
                <label>Assessment Year <span class="req">*</span> <input name="assessment_year" class="input" value="2026-27" required></label>
                <label>Target Date <input name="target_date" type="date" class="input"></label>
              </div>
              <label>Nodal Coordinator <input name="coordinator_name" class="input"></label>
              <button class="btn btn-primary" type="submit">Create Cycle &amp; Seed Default Checklist</button>
            </form>
          `,
        });
        document.querySelector('#gun-cyc-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Creating Cycle…');
          try {
            const res = await api('POST', '/api/erp/gunotsav/cycles', Object.fromEntries(new FormData(form)));
            cycleId = String(res.cycle.id);
            gunPage = 1;
            toast('Gunotsav cycle created', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });
    }

    await load();
  }

  // ------------------------------------------------------------------ Module N: School Communication & Calendar
  async function renderErpCommunicationPage(el) {
    const { api, download, toast, modal, closeModal, confirmBox, renderEmpty, renderPager, ui, esc, ic, can, getMeta } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'academic', 'office']);
    const canSeeAcks = can(['super_admin', 'principal', 'academic', 'office', 'auditor']);
    const canDispatch = can(['super_admin', 'principal']);
    const sections = (getMeta()?.sections) || [];

    const reqTab = window.PortalRouteQuery?.get('tab') || '';
    let tab = (reqTab === 'reports' && canSeeAcks) ? 'reports' : reqTab === 'calendar' ? 'calendar' : 'notices';
    let catFilter = '';
    let searchQ = '';
    let cmPage = 1;
    let showDrafts = canWrite;

    async function load() {
      if (tab === 'notices') {
        const qs = new URLSearchParams();
        if (catFilter) qs.set('category', catFilter);
        if (showDrafts) qs.set('include_drafts', '1');
        const res = await api('GET', `/api/erp/comm/announcements?${qs.toString()}`);
        const pg = ui.paginateRows(res.items || [], {
          query: searchQ,
          page: cmPage,
          pageSize: 10,
          searchFn: (a, q) => `${a.title} ${a.title_as} ${a.body_text} ${a.category} ${a.audience}`.toLowerCase().includes(q),
        });
        cmPage = pg.page;

        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('mail')} School Communication &amp; Circulars</h2>
              <p class="muted" style="margin:4px 0 0">Role &amp; section-targeted notices, bilingual circulars, read/acknowledgement receipts &amp; controlled dispatch.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-primary btn-sm" id="cm-tab-notices">${ic('mail')} Notices &amp; Circulars</button>
              <button class="btn btn-sm" id="cm-tab-cal">${ic('calendar')} Academic Calendar</button>
              ${canSeeAcks ? `<button class="btn btn-sm" id="cm-tab-rep">${ic('clipboard')} UDISE+, Archive &amp; Exports</button>` : ''}
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="cm-new-btn">${ic('plus')} New Announcement</button>` : ''}
            </div>
          </div>

          <div class="card erp-toolbar">
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="cm-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search title, notice text…" aria-label="Search announcements">
              <select id="cm-cat-filter" class="input" style="width:auto" aria-label="Filter category">
                <option value="">All Categories</option>
                ${['ANNOUNCEMENT', 'EXAM_NOTICE', 'TEACHER_CIRCULAR', 'EVENT_REMINDER', 'HOLIDAY_ALERT', 'SMDC_NOTICE'].map((c) => `<option value="${c}" ${catFilter === c ? 'selected' : ''}>${c.replace(/_/g, ' ')}</option>`).join('')}
              </select>
            </div>
            ${canWrite ? `<label style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="cm-draft-chk" ${showDrafts ? 'checked' : ''}> Include Drafts</label>` : ''}
          </div>

          <div style="display:grid;gap:12px">
            ${pg.items.length ? pg.items.map((a) => `
              <div class="card" style="margin:0;border-left:4px solid ${a.priority === 'URGENT' ? '#DC2626' : a.priority === 'IMPORTANT' ? '#D97706' : '#2563EB'}">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px">
                  <div>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
                      <span class="badge">${esc(a.category)}</span>
                      <span class="badge green">${esc(a.audience)}${a.section_label ? `: ${esc(a.section_label)}` : ''}</span>
                      <span class="badge ${a.publish_status === 'PUBLISHED' ? 'green' : 'amber'}">${esc(a.publish_status)}</span>
                      ${a.priority !== 'NORMAL' ? `<span class="badge amber">${esc(a.priority)}</span>` : ''}
                    </div>
                    <h3 style="margin:0">${esc(a.title)}</h3>
                    ${a.title_as ? `<div style="font-weight:600;opacity:.85;margin-top:2px">${esc(a.title_as)}</div>` : ''}
                  </div>
                  <div style="text-align:right;font-size:.8rem" class="muted">
                    ${a.event_date ? `<div>Event: <strong>${esc(a.event_date)}</strong></div>` : ''}
                    <div>Reads: ${a.read_count} | Acks: ${a.ack_count}</div>
                  </div>
                </div>
                ${a.body_text ? `<p style="margin:10px 0 6px;white-space:pre-wrap">${esc(a.body_text)}</p>` : ''}
                ${a.body_as ? `<p style="margin:4px 0 8px;opacity:.9;white-space:pre-wrap">${esc(a.body_as)}</p>` : ''}

                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-top:10px;padding-top:10px;border-top:1px solid var(--line,#e2e8f0)">
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    ${(a.attachments || []).map((att) => `<button class="btn btn-sm cm-dl-att" data-doc="${att.id}" data-name="${esc(att.original_name)}">${ic('download')} ${esc(att.original_name)}</button>`).join('')}
                    ${canWrite ? `<button class="btn btn-sm cm-up-att" data-id="${a.id}">${ic('plus')} Attach File</button>` : ''}
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    ${a.publish_status === 'DRAFT' && canWrite ? `<button class="btn btn-primary btn-sm cm-pub-btn" data-id="${a.id}" data-title="${esc(a.title)}">Publish Now</button>` : ''}
                    ${a.publish_status === 'PUBLISHED' ? `<button class="btn btn-sm ${a.is_acknowledged ? 'btn-primary' : ''} cm-ack-btn" data-id="${a.id}">${ic('check')} ${a.is_acknowledged ? 'Acknowledged' : 'Mark Read & Acknowledge'}</button>` : ''}
                    ${canSeeAcks ? `<button class="btn btn-sm cm-acks-btn" data-id="${a.id}">${ic('clipboard')} Receipts &amp; Dispatch</button>` : ''}
                  </div>
                </div>
              </div>
            `).join('') : renderEmpty({ icon: 'mail', title: 'No announcements found', text: 'Try clearing the category or search filter, or publish a new circular.' })}
          </div>
          ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, idPrefix: 'cm-pg' })}
        `;

        ui.wirePager(el, 'cm-pg', { page: pg.page, totalPages: pg.totalPages, onPage: (np) => { cmPage = np; load(); } });
        el.querySelector('#cm-search')?.addEventListener('change', (e) => { searchQ = e.target.value; cmPage = 1; load(); });
        el.querySelector('#cm-tab-cal')?.addEventListener('click', () => { tab = 'calendar'; load(); });
        el.querySelector('#cm-tab-rep')?.addEventListener('click', () => { tab = 'reports'; load(); });
        el.querySelector('#cm-cat-filter')?.addEventListener('change', (e) => { catFilter = e.target.value; cmPage = 1; load(); });
        el.querySelector('#cm-draft-chk')?.addEventListener('change', (e) => { showDrafts = e.target.checked; cmPage = 1; load(); });

        el.querySelectorAll('.cm-dl-att').forEach((b) => {
          b.addEventListener('click', () => download(`/api/erp/comm/attachments/${b.dataset.doc}`, b.dataset.name));
        });

        el.querySelectorAll('.cm-pub-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            const ok = await confirmBox('Publish Announcement?', `Publish "${b.dataset.title}" to its selected target audience now?`, 'Publish Now', 'mail');
            if (!ok) return;
            ui.setBusy(b, true, 'Publishing…');
            try {
              await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/publish`, {});
              toast('Announcement published', 'success');
              await load();
            } catch (err) {
              toast(err.message, 'error');
              ui.setBusy(b, false);
            }
          });
        });

        el.querySelectorAll('.cm-ack-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            ui.setBusy(b, true, 'Recording…');
            try {
              await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/ack`, { acknowledge: true });
              toast('Read acknowledgement recorded', 'success');
              await load();
            } catch (err) {
              toast(err.message, 'error');
              ui.setBusy(b, false);
            }
          });
        });

        el.querySelectorAll('.cm-up-att').forEach((b) => {
          b.addEventListener('click', () => {
            modal({
              title: 'Attach Circular / PDF Notice',
              body: `
                <form id="cm-att-form" class="erp-form-grid" novalidate>
                  <label>Select Attachment <span class="req">*</span>
                    <input name="file" type="file" class="input" required accept=".pdf,.png,.jpg,.jpeg,.xlsx,.csv,.txt,.docx">
                  </label>
                  <button class="btn btn-primary" type="submit">Upload Attachment</button>
                </form>
              `,
            });
            document.querySelector('#cm-att-form')?.addEventListener('submit', async (ev) => {
              ev.preventDefault();
              const form = ev.target;
              if (!ui.validateFormInline(form)) return;
              const file = form.querySelector('input[type="file"]').files[0];
              if (!file) return;
              const btn = form.querySelector('button[type="submit"]');
              ui.setBusy(btn, true, 'Uploading…');
              try {
                const b64 = await readB64(file);
                await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/attachments`, {
                  filename: file.name,
                  mime_type: file.type || 'application/octet-stream',
                  content_base64: b64,
                });
                toast('Attachment uploaded', 'success');
                closeModal();
                await load();
              } catch (err) {
                ui.showFormError(form, err.message);
                toast(err.message, 'error');
                ui.setBusy(btn, false);
              }
            });
          });
        });

        el.querySelectorAll('.cm-acks-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            try {
              const rpt = await api('GET', `/api/erp/comm/announcements/${b.dataset.id}/acks`);
              const ann = rpt.announcement;
              modal({
                title: `Receipts & Dispatch: ${ann.title}`,
                body: `
                  <div style="display:grid;gap:12px">
                    <div><strong>Reads:</strong> ${rpt.read_count} &nbsp;|&nbsp; <strong>Acknowledged:</strong> ${rpt.ack_count}</div>
                    <div class="table-wrap" style="max-height:170px">
                      <table class="table">
                        <thead><tr><th>User</th><th>Role</th><th>Read At</th><th>Ack At</th></tr></thead>
                        <tbody>
                          ${(rpt.reads || []).length ? rpt.reads.map((r) => `<tr><td>${esc(r.full_name)} (@${esc(r.username)})</td><td>${esc(r.role)}</td><td>${esc(r.read_at)}</td><td>${esc(r.acknowledged_at || '—')}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">No reads yet.</td></tr>'}
                        </tbody>
                      </table>
                    </div>
                    ${canDispatch && ann.publish_status === 'PUBLISHED' ? `
                      <form id="cm-disp-form" class="erp-form-grid" style="border-top:1px solid var(--line,#e2e8f0);padding-top:10px" novalidate>
                        <strong>Privacy-Controlled External Notification Dispatch</strong>
                        <select name="channel" class="input">
                          <option value="SMS">SMS Gateway (Redacted Log)</option>
                          <option value="EMAIL">Email Gateway (Redacted Log)</option>
                          <option value="WHATSAPP">WhatsApp Official (Redacted Log)</option>
                        </select>
                        <label style="display:flex;gap:8px;align-items:flex-start;font-size:.85rem">
                          <input type="checkbox" name="privacy_confirmed" value="1" required>
                          <span>Confirm privacy policy: contact phone/email PII remains redacted from dispatch logs.</span>
                        </label>
                        <button class="btn btn-primary btn-sm" type="submit">Dispatch Authorised Notice</button>
                      </form>
                    ` : ''}
                    ${(rpt.dispatches || []).length ? `<div class="muted" style="font-size:.82rem">Recent Dispatches: ${rpt.dispatches.map((d) => `${d.channel} (${d.recipient_count} recipients, ${d.status})`).join(' · ')}</div>` : ''}
                  </div>
                `,
              });
              document.querySelector('#cm-disp-form')?.addEventListener('submit', async (ev) => {
                ev.preventDefault();
                const form = ev.target;
                if (!ui.validateFormInline(form)) return;
                const fd = Object.fromEntries(new FormData(form));
                fd.privacy_confirmed = Boolean(fd.privacy_confirmed);
                const ok = await confirmBox('Dispatch External Notification?', `Send redacted ${fd.channel} notification to audience "${ann.audience}"?`, 'Dispatch Notice', 'mail');
                if (!ok) return;
                const subBtn = form.querySelector('button[type="submit"]');
                ui.setBusy(subBtn, true, 'Dispatching…');
                try {
                  await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/dispatch`, fd);
                  toast('Privacy-controlled notification dispatched', 'success');
                  closeModal();
                  await load();
                } catch (err) {
                  ui.showFormError(form, err.message);
                  toast(err.message, 'error');
                  ui.setBusy(subBtn, false);
                }
              });
            } catch (err) { toast(err.message, 'error'); }
          });
        });

        el.querySelector('#cm-new-btn')?.addEventListener('click', () => {
          const CIRCULAR_TEMPLATES = [
            {
              id: 'exam_notice',
              name: 'Unit / Terminal Examination Schedule Notice',
              category: 'EXAM_NOTICE',
              audience: 'STUDENTS',
              priority: 'IMPORTANT',
              title: 'Examination Schedule & General Instructions',
              title_as: 'পৰীক্ষাৰ সময়সূচী আৰু সাধাৰণ নিৰ্দেশনা',
              body_text: 'All students are informed that the upcoming school examination will commence as per the notified timetable. Admit cards/Roll numbers must be carried daily.',
              body_as: 'সকলো ছাত্ৰীক জনোৱা যায় যে আগন্তুক বিদ্যালয় পৰীক্ষা নিৰ্ধাৰিত সময়সূচী অনুসৰি অনুষ্ঠিত হ’ব।',
            },
            {
              id: 'teacher_circular',
              name: 'Staff & Teacher Academic Review Circular',
              category: 'TEACHER_CIRCULAR',
              audience: 'TEACHERS',
              priority: 'IMPORTANT',
              title: 'Faculty Academic & Marks Entry Circular',
              title_as: 'শিক্ষক-শিক্ষয়িত্ৰীৰ বাবে শৈক্ষিক জাননী',
              body_text: 'All teaching staff are requested to complete syllabus progress logs, daily attendance verification, and scheduled marks entry in Fuleswari EduPortal before the deadline.',
              body_as: 'সকলো শিক্ষক-শিক্ষয়িত্ৰীক সময়মতে পাঠ্যক্ৰম আৰু নম্বৰ দাখিল সম্পূৰ্ণ কৰিবলৈ অনুৰোধ জনোৱা হ’ল।',
            },
            {
              id: 'holiday_alert',
              name: 'School Holiday & Reopening Announcement',
              category: 'HOLIDAY_ALERT',
              audience: 'ALL',
              priority: 'NORMAL',
              title: 'School Holiday Notification',
              title_as: 'বিদ্যালয় বন্ধৰ জাননী',
              body_text: 'Fuleswari Girls’ Higher Secondary School will remain closed on the notified holiday. Regular morning assembly and classes resume on the next working day.',
              body_as: 'নিৰ্ধাৰিত বন্ধৰ দিনা বিদ্যালয় বন্ধ থাকিব আৰু পৰৱৰ্তী কৰ্মদিনত নিয়মিত শ্ৰেণীসমূহ চলিব।',
            },
            {
              id: 'smdc_notice',
              name: 'SMDC & Guardian Review Meeting Notice',
              category: 'SMDC_NOTICE',
              audience: 'PARENTS',
              priority: 'IMPORTANT',
              title: 'Notice for SMDC & Parent-Teacher Consultation',
              title_as: 'SMDC আৰু অভিভাৱক সভাৰ জাননী',
              body_text: 'Members of SMDC and parents/guardians are cordially invited to attend the review meeting on student attendance, academic progress, and school development.',
              body_as: 'ছাত্ৰীৰ উপস্থিতি আৰু শৈক্ষিক অগ্ৰগতি সম্পৰ্কীয় আলোচনাত উপস্থিত থাকিবলৈ বিনম্ৰ অনুৰোধ জনোৱা হ’ল।',
            },
          ];
          modal({
            title: 'Create School Announcement / Circular',
            body: `
              <form id="cm-save-form" class="erp-form-grid" novalidate>
                <label>Use Circular Template
                  <select id="cm-tpl-select" class="input">
                    <option value="">-- Blank Circular (Custom Entry) --</option>
                    ${CIRCULAR_TEMPLATES.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('')}
                  </select>
                </label>
                <div class="erp-form-row">
                  <label>Category
                    <select name="category" class="input">
                      <option value="ANNOUNCEMENT">ANNOUNCEMENT</option>
                      <option value="EXAM_NOTICE">EXAM_NOTICE</option>
                      <option value="TEACHER_CIRCULAR">TEACHER_CIRCULAR</option>
                      <option value="EVENT_REMINDER">EVENT_REMINDER</option>
                      <option value="HOLIDAY_ALERT">HOLIDAY_ALERT</option>
                      <option value="SMDC_NOTICE">SMDC_NOTICE</option>
                    </select>
                  </label>
                  <label>Audience
                    <select name="audience" class="input">
                      <option value="ALL">ALL</option>
                      <option value="STAFF">STAFF</option>
                      <option value="TEACHERS">TEACHERS</option>
                      <option value="STUDENTS">STUDENTS</option>
                      <option value="PARENTS">PARENTS</option>
                      <option value="SECTION">SPECIFIC SECTION</option>
                    </select>
                  </label>
                </div>
                <div class="erp-form-row">
                  <label>Section (if SECTION)
                    <select name="target_section_id" class="input">
                      <option value="">-- None --</option>
                      ${sections.map((s) => `<option value="${s.id}">${esc(s.class_name)} - ${esc(s.name)}</option>`).join('')}
                    </select>
                  </label>
                  <label>Priority
                    <select name="priority" class="input">
                      <option value="NORMAL">NORMAL</option>
                      <option value="IMPORTANT">IMPORTANT</option>
                      <option value="URGENT">URGENT</option>
                    </select>
                  </label>
                  <label>Publish Status
                    <select name="publish_status" class="input">
                      <option value="PUBLISHED">PUBLISHED</option>
                      <option value="DRAFT">DRAFT</option>
                    </select>
                  </label>
                </div>
                <div class="erp-form-row">
                  <label>Title (English) <span class="req">*</span> <input name="title" class="input" required placeholder="Clear subject"></label>
                  <label>Event Date (Optional) <input name="event_date" type="date" class="input"></label>
                </div>
                <label>Title (Assamese — Optional) <input name="title_as" class="input" placeholder="অসমীয়া শিৰোনাম"></label>
                <label>Message Body <textarea name="body_text" rows="3" class="input"></textarea></label>
                <label>Assamese Message Body (Optional) <textarea name="body_as" rows="2" class="input" placeholder="অসমীয়া জাননী"></textarea></label>
                <button class="btn btn-primary" type="submit">Save Announcement</button>
              </form>
            `,
          });
          document.querySelector('#cm-tpl-select')?.addEventListener('change', (ev) => {
            const tpl = CIRCULAR_TEMPLATES.find((t) => t.id === ev.target.value);
            const form = document.querySelector('#cm-save-form');
            if (!tpl || !form) return;
            form.elements.category.value = tpl.category || 'ANNOUNCEMENT';
            form.elements.audience.value = tpl.audience || 'ALL';
            form.elements.priority.value = tpl.priority || 'NORMAL';
            form.elements.title.value = tpl.title || '';
            form.elements.title_as.value = tpl.title_as || '';
            form.elements.body_text.value = tpl.body_text || '';
            form.elements.body_as.value = tpl.body_as || '';
          });
          document.querySelector('#cm-save-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form, {
              target_section_id: (v, f) => (f.audience?.value === 'SECTION' && !v ? 'Please choose a target section when audience is SPECIFIC SECTION.' : ''),
            })) return;
            const fd = Object.fromEntries(new FormData(form));
            fd.language = (fd.title_as || fd.body_as) ? 'BILINGUAL' : 'EN';
            const btn = form.querySelector('button[type="submit"]');
            ui.setBusy(btn, true, 'Saving Announcement…');
            try {
              await api('POST', '/api/erp/comm/announcements', fd);
              toast('Announcement saved', 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Official Notice Published', message: fd.title || 'Announcement saved' });
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(btn, false);
            }
          });
        });
      } else {
        const cal = await api('GET', '/api/erp/comm/calendar');
        const events = cal.events || [];
        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('calendar')} Unified Academic Calendar (${esc(cal.session?.session_name || '')})</h2>
              <p class="muted" style="margin:4px 0 0">Consolidated school holidays, examination schedules &amp; announced events.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-sm" id="cm-tab-notices">${ic('mail')} Notices &amp; Circulars</button>
              <button class="btn btn-primary btn-sm" id="cm-tab-cal">${ic('calendar')} Academic Calendar</button>
              ${canSeeAcks ? `<button class="btn btn-sm" id="cm-tab-rep">${ic('clipboard')} UDISE+, Archive &amp; Exports</button>` : ''}
            </div>
          </div>
          <div class="card">
            ${events.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Date</th><th>Source</th><th>Category</th><th>Event / Notice</th><th>Details</th></tr></thead>
              <tbody>
                ${events.map((ev) => `<tr>
                  <td><code>${esc(ev.date)}</code></td>
                  <td><span class="badge">${esc(ev.source)}</span></td>
                  <td>${esc(ev.category)}</td>
                  <td><strong>${esc(ev.title)}</strong>${ev.title_as ? `<div class="muted">${esc(ev.title_as)}</div>` : ''}</td>
                  <td>${esc(ev.notes)}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'calendar', title: 'No dated calendar events yet', text: 'Holidays, dated exams, and event announcements appear here automatically.' })}
          </div>
        `;
        el.querySelector('#cm-tab-notices')?.addEventListener('click', () => { tab = 'notices'; load(); });
        el.querySelector('#cm-tab-rep')?.addEventListener('click', () => { tab = 'reports'; load(); });
      }
      if (tab === 'reports') {
        const [mis, arch] = await Promise.all([
          api('GET', '/api/erp/reports/udise-mis'),
          api('GET', '/api/erp/reports/archive'),
        ]);
        const enrol = mis.enrolment_by_class || [];
        const files = arch.items || [];
        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('clipboard')} Documents, UDISE+ MIS &amp; Report Center</h2>
              <p class="muted" style="margin:4px 0 0">Live UDISE+ enrolment/staff extract, multi-module Excel/PDF export catalog &amp; unified private vault archive.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-sm" id="cm-tab-notices">${ic('mail')} Notices &amp; Circulars</button>
              <button class="btn btn-sm" id="cm-tab-cal">${ic('calendar')} Academic Calendar</button>
              <button class="btn btn-primary btn-sm" id="cm-tab-rep">${ic('clipboard')} UDISE+, Archive &amp; Exports</button>
              <button class="btn btn-primary btn-sm" id="rep-udise-dl">${ic('download')} Export UDISE+ MIS (.xlsx)</button>
            </div>
          </div>
          <div class="erp-kpi-grid" style="margin-bottom:14px">
            <div class="erp-kpi-card"><div class="kpi-label">Active Enrolment</div><div class="kpi-val">${mis.total_enrolment ?? 0}</div><div class="field-hint">${mis.sections_count ?? 0} section(s)</div></div>
            <div class="erp-kpi-card"><div class="kpi-label">Active Staff</div><div class="kpi-val">${mis.total_staff ?? 0}</div></div>
            <div class="erp-kpi-card"><div class="kpi-label">Library / Assets</div><div class="kpi-val">${mis.library_books ?? 0} / ${mis.active_assets ?? 0}</div></div>
            <div class="erp-kpi-card"><div class="kpi-label">PM POSHAN Meals</div><div class="kpi-val">${mis.pm_poshan_meals ?? 0}</div><div class="field-hint">${mis.pm_poshan_days ?? 0} day(s) logged</div></div>
            <div class="erp-kpi-card"><div class="kpi-label">Gunotsav Readiness</div><div class="kpi-val">${mis.gunotsav_readiness_pct ?? 0}%</div></div>
          </div>
          <div class="grid g-2" style="margin-bottom:14px">
            <div class="card" style="margin:0">
              <h3 style="margin-top:0">UDISE+ Class &amp; Gender Summary</h3>
              ${enrol.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Class</th><th>Total</th><th>Girls</th><th>Boys</th><th>Category Missing</th></tr></thead>
                <tbody>${enrol.map((r) => `<tr><td><strong>${esc(r.class_name)}</strong></td><td>${r.total_students}</td><td>${r.girls}</td><td>${r.boys}</td><td>${r.missing_category}</td></tr>`).join('')}</tbody>
              </table></div>` : '<p class="muted">No active student enrolments recorded in current session.</p>'}
            </div>
            <div class="card" style="margin:0">
              <h3 style="margin-top:0">Institutional Export Catalog</h3>
              <div style="display:grid;gap:8px">
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/reports/udise-mis/export" data-fn="UDISE_MIS_Summary.xlsx">${ic('download')} UDISE+ &amp; Institutional MIS Summary (.xlsx)</button>
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/office/records/export" data-fn="Office_Correspondence_Register.xlsx">${ic('download')} Office Correspondence &amp; SMDC Register (.xlsx)</button>
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/office/assets/export" data-fn="Assets_Inventory_Register.xlsx">${ic('download')} Assets, Movements &amp; Stocktaking (.xlsx)</button>
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/pm-poshan/export" data-fn="PM_POSHAN_Register.xlsx">${ic('download')} PM POSHAN Mid-Day Meal Register (.xlsx)</button>
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/finance/export" data-fn="Finance_Registers.xlsx">${ic('download')} Finance Grants &amp; Cashbook Ledger (.xlsx)</button>
                <button class="btn btn-sm rep-cat-btn" data-url="/api/erp/gunotsav/export-pdf" data-fn="Gunotsav_Report.pdf">${ic('download')} Gunotsav Portfolio Report (.pdf)</button>
              </div>
            </div>
          </div>
          <div class="card">
            <h3 style="margin-top:0">Unified Digital Vault Archive (${files.length})</h3>
            ${files.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Module</th><th>File Name</th><th>Category</th><th>Size</th><th>Uploaded By</th></tr></thead>
              <tbody>
                ${files.slice(0, 30).map((f) => `<tr><td><span class="badge">${esc(f.module_code)}</span></td><td><strong>${esc(f.original_name)}</strong></td><td>${esc(f.document_category)}</td><td>${Math.max(1, Math.round((f.size_bytes || 0) / 1024))} KB</td><td>${esc(f.uploaded_by)}</td></tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'file', title: 'Vault archive is empty', text: 'Uploaded office attachments, bills, student documents, and Gunotsav evidence appear here.' })}
          </div>
        `;
        el.querySelector('#cm-tab-notices')?.addEventListener('click', () => { tab = 'notices'; load(); });
        el.querySelector('#cm-tab-cal')?.addEventListener('click', () => { tab = 'calendar'; load(); });
        el.querySelector('#rep-udise-dl')?.addEventListener('click', () => download('/api/erp/reports/udise-mis/export', 'UDISE_MIS_Summary.xlsx'));
        el.querySelectorAll('.rep-cat-btn').forEach((b) => {
          b.addEventListener('click', () => download(b.dataset.url, b.dataset.fn));
        });
      }
    }

    await load();
  }

  window.renderErpGunotsavPage = renderErpGunotsavPage;
  window.renderErpCommunicationPage = renderErpCommunicationPage;
})();
