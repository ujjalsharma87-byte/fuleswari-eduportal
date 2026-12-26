/* Fuleswari EduPortal — Principal Timetable Approval, Clearance, Publishing, Review & Version Comparison UI */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const PERIODS = [1, 2, 3, 4, 5, 6, 7, 8];

  async function renderErpTimetableApprovalPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, closeModal, renderEmpty, renderAlert, esc, ic, getUser } = B;

    let statusFilter = 'ALL';
    let searchQuery = '';
    let sessionFilter = 'ALL';
    let wingFilter = 'ALL';
    let sortBy = 'default';
    let sortDir = 'asc';
    let allItems = [];
    let allSessions = [];
    let allWings = [];
    let pubVer = null;
    let pendingCnt = 0;

    const statusTone = st => {
      if (st === 'PUBLISHED') return 'green';
      if (st === 'APPROVED' || st === 'VALIDATED') return 'indigo';
      if (st === 'SUBMITTED_FOR_APPROVAL' || st === 'UNDER_PRINCIPAL_REVIEW') return 'amber';
      if (st === 'REJECTED' || st === 'WITHDRAWN') return 'red';
      if (st === 'RETURNED_FOR_CORRECTION') return 'amber';
      return '';
    };

    const validationTone = v => {
      if (!v || !v.placed_slots) return { cls: 'amber', text: 'Empty' };
      if ((v.critical_count || 0) > 0) return { cls: 'red', text: `${v.critical_count} Critical` };
      if ((v.warning_count || 0) > 0 || (v.missing_periods_count || 0) > 0) {
        return { cls: 'amber', text: `Valid (${v.warning_count || 0} warn · ${v.missing_periods_count || 0} missing)` };
      }
      return { cls: 'green', text: 'Passed (0 Conflicts)' };
    };

    const matchesStatus = (v, sf) => {
      const st = String(v.state || '').toUpperCase();
      if (!sf || sf === 'ALL') return true;
      if (sf === 'PENDING_REVIEW') return st === 'SUBMITTED_FOR_APPROVAL' || st === 'UNDER_PRINCIPAL_REVIEW';
      if (sf === 'NEEDS_REVISION') return st === 'REJECTED' || st === 'RETURNED_FOR_CORRECTION';
      return st === sf;
    };

    const getFilteredSortedItems = () => {
      const q = searchQuery.trim().toLowerCase();
      const filtered = allItems.filter(v => {
        if (!matchesStatus(v, statusFilter)) return false;
        const sess = String(v.session_name || v.session || '2026-27');
        if (sessionFilter !== 'ALL' && sess !== sessionFilter) return false;
        const wing = String(v.wing || 'secondary').toLowerCase();
        if (wingFilter !== 'ALL' && wing !== wingFilter) return false;
        if (q) {
          const hay = [
            v.name,
            `#${v.id}`,
            v.submitted_by,
            v.created_by,
            v.approved_by,
            v.class_scope,
            v.section_scope,
            v.stream_scope,
            v.state_label,
            v.state,
            v.rejection_remarks,
          ]
            .filter(Boolean)
            .join(' ')
            .toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      if (sortBy === 'default') return filtered;

      const dir = sortDir === 'desc' ? -1 : 1;
      const getVal = v => {
        if (sortBy === 'session_name') return String(v.session_name || v.session || '');
        if (sortBy === 'name') return String(v.name || '');
        if (sortBy === 'submitted_by') return String(v.submitted_by || v.created_by || '');
        if (sortBy === 'submitted_at') return String(v.submitted_at || '');
        if (sortBy === 'critical_count') {
          const val = v.validation_summary || {};
          return Number((val.critical_count || 0) * 1000 + (val.missing_periods_count || 0));
        }
        if (sortBy === 'state') return String(v.state_label || v.state || '');
        return '';
      };

      return [...filtered].sort((a, b) => {
        const va = getVal(a);
        const vb = getVal(b);
        if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * dir;
        return String(va).localeCompare(String(vb)) * dir;
      });
    };

    const syncAndReload = async () => {
      if (typeof B.refreshMeta === 'function') await B.refreshMeta();
      await load();
    };

    function promptRemarksAction(title, endpoint, label, placeholder, danger = true) {
      const isReturn = endpoint.includes('/return');
      modal({
        title,
        icon: danger ? 'alert' : 'edit',
        size: 'sm',
        danger,
        submitText: label,
        body: `
          <div class="owl-workflow-banner" id="tta-rem-owl-banner">
            <div id="tta-rem-owl-slot"></div>
            <div style="flex:1;min-width:0">
              <strong id="tta-rem-owl-title" style="display:block;font-size:12.5px">Smart Owl Assistant</strong>
              <span id="tta-rem-owl-msg" class="muted" style="font-size:12px">Provide clear remarks for the institutional audit trail.</span>
            </div>
          </div>
          <div class="form-grid">
            <div class="fg full">
              <label>Mandatory Principal Remarks <span class="req">*</span></label>
              <textarea name="remarks" rows="3" required minlength="5" placeholder="${esc(placeholder)}"></textarea>
            </div>
          </div>
        `,
        onOpen: mDlg => {
          const slot = $('#tta-rem-owl-slot', mDlg);
          mDlg._owl = window.SmartOwl ? window.SmartOwl.mount(slot, { size: 'xs', theme: 'light', state: isReturn ? 'guide' : 'idle', showBubble: false }) : null;
        },
        onSubmit: async form => {
          const owl = form?._owl;
          const banner = $('#tta-rem-owl-banner', form);
          const remarks = (form.querySelector('textarea[name="remarks"]')?.value || '').trim();
          if (remarks.length < 5) {
            if (owl) owl.setState('error');
            throw new Error('Please enter at least 5 characters of remarks.');
          }
          if (owl) owl.setState('working');
          await api('POST', endpoint, { remarks, reason: remarks });
          banner?.classList.add('is-success');
          if (owl) owl.setState(isReturn ? 'guide' : 'success');
          if (window.PortalMotion?.isEnabled()) await new Promise(r => setTimeout(r, 550));
          toast(`${title} completed.`, 'info');
          await syncAndReload();
        },
      });
    }

    function openApprovalConfirmModal(vObj, mode) {
      const user = getUser() || {};
      const val = vObj.validation_summary || {};
      const isPublish = mode === 'publish';
      const isBoth = mode === 'approve-and-publish';
      const title = isBoth
        ? 'Confirm Approve & Official Publish'
        : isPublish
          ? 'Confirm Official Timetable Publish'
          : 'Confirm Principal Timetable Approval';
      const submitText = isBoth
        ? 'Confirm Approve & Publish'
        : isPublish
          ? 'Confirm Official Publish'
          : 'Confirm Approval';
      const endpoint = isBoth
        ? `/api/erp/timetable/approvals/${vObj.id}/approve-and-publish`
        : isPublish
          ? `/api/erp/timetable/approvals/${vObj.id}/publish`
          : `/api/erp/timetable/approvals/${vObj.id}/approve`;
      const defaultRemarks = isBoth
        ? 'Approved and published by Principal'
        : isPublish
          ? 'Officially published by Principal'
          : 'Approved and cleared by Principal';

      const subAt = String(vObj.submitted_at || '').slice(0, 19);
      const updAt = String(vObj.updated_at || '').slice(0, 19);
      const staleWarning = Boolean(subAt && updAt && updAt > subAt);
      const valTone = validationTone(val);

      const warningsList = [];
      if (staleWarning) {
        warningsList.push(`Version timestamp (${updAt}) is newer than submission timestamp (${subAt}). Verify timetable grid before clearing.`);
      }
      if ((val.missing_periods_count || 0) > 0 || (val.warning_count || 0) > 0) {
        warningsList.push(`Validation notes ${val.warning_count || 0} warning(s) and ${val.missing_periods_count || 0} missing assignment period(s).`);
      }

      modal({
        title,
        icon: isPublish || isBoth ? 'check' : 'shield',
        size: 'md',
        submitText,
        body: `
          <div style="display:grid;gap:12px">
            <div class="owl-workflow-banner" id="tta-app-owl-banner">
              <div id="tta-app-owl-slot"></div>
              <div style="flex:1;min-width:0">
                <strong id="tta-app-owl-title" style="display:block;font-size:13px">Principal Clearance Ready</strong>
                <span id="tta-app-owl-msg" class="muted" style="font-size:12px">Approval stamp activates only after server confirmation.</span>
              </div>
            </div>
            <div class="tta-confirm-box">
              <div class="tta-confirm-kv">
                <span class="muted">Timetable Version</span>
                <strong>#${vObj.id} · ${esc(vObj.name)}</strong>
                <span class="muted">Academic Session</span>
                <span>${esc(vObj.session_name || vObj.session || '2026-27')} (${esc(String(vObj.wing || 'secondary').toUpperCase())})</span>
                <span class="muted">Scope</span>
                <span>${esc(vObj.class_scope || 'All Classes')} · ${esc(vObj.section_scope || 'All Sections')}</span>
                <span class="muted">Submitted By</span>
                <span>${esc(vObj.submitted_by || vObj.created_by || '—')}${subAt ? ` · <code>${esc(subAt.slice(0, 16))}</code>` : ''}</span>
                <span class="muted">Last Modified</span>
                <code>${esc(updAt ? updAt.slice(0, 16) : '—')}</code>
                <span class="muted">Validation Check</span>
                <span><span class="badge ${valTone.cls}">${esc(valTone.text)}</span> · ${val.placed_slots || vObj.slots_count || 0} slot(s)</span>
              </div>
            </div>
            ${warningsList.length ? renderAlert('warning', 'Pre-Clearance Notice:', warningsList.join(' ')) : ''}
            ${(isPublish || isBoth) ? renderAlert('info', 'Official Publication Effect:', 'Publishing makes this schedule visible to all teachers, students, and office staff, supersedes any prior published version, and automatically freezes the master timetable.') : ''}
            <div class="fg full">
              <label>Principal Clearance Remarks</label>
              <input name="remarks" value="${esc(defaultRemarks)}" placeholder="Optional clearance note…">
            </div>
          </div>
        `,
        onOpen: mDlg => {
          const slot = $('#tta-app-owl-slot', mDlg);
          mDlg._owl = window.SmartOwl ? window.SmartOwl.mount(slot, { size: 'sm', theme: 'light', state: 'guide', showBubble: false }) : null;
        },
        onSubmit: async form => {
          const owl = form?._owl;
          const banner = $('#tta-app-owl-banner', form);
          const titleEl = $('#tta-app-owl-title', form);
          const msgEl = $('#tta-app-owl-msg', form);
          if (owl) owl.setState('working');
          if (titleEl) titleEl.textContent = 'Saving Principal Decision…';
          const remarks = (form.querySelector('input[name="remarks"]')?.value || '').trim();
          try {
            const res = await api('POST', endpoint, { remarks: remarks || defaultRemarks });
            const upd = res.version || vObj;
            banner?.classList.add('is-success');
            if (owl) owl.setState(isPublish || isBoth ? 'approval' : 'approval');
            if (titleEl) titleEl.textContent = isBoth ? 'Approved & Officially Published!' : isPublish ? 'Officially Published!' : 'Principal Approval Recorded!';
            if (msgEl) msgEl.textContent = `Confirmed on server by ${upd.published_by || upd.approved_by || user.username || 'Principal'}.`;
            if (window.PortalMotion?.isEnabled()) {
              await new Promise(r => setTimeout(r, 850));
            }
            const stamp = String(upd.published_at || upd.approved_at || '').slice(0, 16);
            if (isBoth) {
              toast(`Approved and officially published '${upd.name}' by ${upd.published_by || user.username || 'Principal'}.`, 'success');
            } else if (isPublish) {
              toast(`Officially published '${upd.name}' (Master timetable auto-frozen).`, 'success');
            } else {
              toast(`Approved '${upd.name}' by ${upd.approved_by || user.username || 'Principal'}${stamp ? ` on ${stamp}` : ''}. Ready to Publish.`, 'success');
            }
            await syncAndReload();
          } catch (ex) {
            banner?.classList.add('is-error');
            if (owl) owl.setState('error');
            if (titleEl) titleEl.textContent = 'Clearance Blocked';
            if (msgEl) msgEl.textContent = ex.message || 'Server rejected approval.';
            throw ex;
          }
        },
      });
    }

    function buildMatrixHtml(slots, isTeacherView) {
      const grid = {};
      DAYS.forEach((_, di) => {
        grid[di] = {};
        PERIODS.forEach(p => { grid[di][p] = []; });
      });
      (slots || []).forEach(sl => {
        const d = Number(sl.day);
        const p = Number(sl.period);
        if (grid[d] && grid[d][p]) grid[d][p].push(sl);
      });
      return `
        <div class="table-wrap">
          <table class="table tta-matrix">
            <thead>
              <tr>
                <th>Day</th>
                ${PERIODS.map(p => `<th>P${p}</th>`).join('')}
              </tr>
            </thead>
            <tbody>
              ${DAYS.map((dayName, di) => `
                <tr>
                  <td><strong>${esc(dayName.slice(0, 3))}</strong></td>
                  ${PERIODS.map(p => {
                    const list = grid[di][p] || [];
                    if (!list.length) return `<td class="tta-matrix-cell muted">—</td>`;
                    return `<td class="tta-matrix-cell">${list.map(sl => `
                      <div class="tta-slot-chip" style="border-left-color:${esc(sl.subject_color || '#3563F5')}">
                        <strong>${esc(sl.subject_code || sl.subject_name || 'Subject')}</strong>
                        <span class="muted" style="font-size:11px">${esc(isTeacherView ? (sl.section_label || '') : (sl.teacher_name || ''))}</span>
                      </div>
                    `).join('')}</td>`;
                  }).join('')}
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      `;
    }

    async function openReviewModal(vid, initialTab = 'preview') {
      const det = await api('GET', `/api/erp/timetable/approvals/${vid}`);
      const v = det.version;
      const val = det.validation || {};
      const secList = det.class_section_view || [];
      const tchList = det.teacher_view || [];
      const wlList = det.workload_summary || [];
      const wlStats = det.workload_stats || {};
      const hist = det.history || [];

      const user = getUser() || {};
      const isPrincipal = user.role === 'principal';
      const st = v.state || 'DRAFT';
      const canPrinReview = isPrincipal && (st === 'SUBMITTED_FOR_APPROVAL' || st === 'UNDER_PRINCIPAL_REVIEW');
      const valBadge = validationTone(val);

      let activeTab = initialTab || 'preview';
      let pvMode = 'section';
      let pvFilterId = 'ALL';

      const renderIssueList = (arr, emptyMsg) => arr && arr.length
        ? `<ul style="margin:6px 0 0 18px">${arr.map(x => `<li style="margin-bottom:4px"><code>${esc(x.rule_id || 'RULE')}</code> ${esc(x.message)}</li>`).join('')}</ul>`
        : `<div class="muted" style="font-size:12.5px">${esc(emptyMsg)}</div>`;

      modal({
        title: `Timetable Review · ${v.name}`,
        icon: 'clipboard',
        size: 'lg',
        hideCancel: true,
        closeText: 'Close',
        body: `
          <div style="display:grid;gap:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                <span class="badge ${statusTone(st)}">${esc(v.state_label || st)}</span>
                ${st === 'PUBLISHED' ? `<span class="badge ${v.is_frozen ? 'indigo' : 'amber'}">${v.is_frozen ? 'Frozen' : 'Unfrozen'}</span>` : ''}
                <span class="badge ${valBadge.cls}">${esc(valBadge.text)}</span>
                <span class="badge">${esc(v.session_name || v.session || '2026-27')} · ${esc(String(v.wing || 'secondary').toUpperCase())}</span>
                <span class="badge">${v.slots_count || 0} slot(s)</span>
              </div>
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
                ${pubVer && Number(pubVer.id) !== Number(v.id) ? `<button type="button" class="btn btn-sm btn-ghost" id="tta-rev-cmp-pub">${ic('layers')} Compare vs Published</button>` : ''}
                <span class="muted" style="font-size:12px">Updated: <code>${esc(String(v.updated_at || '').slice(0, 16) || '—')}</code></span>
              </div>
            </div>

            <div class="tta-tabs" role="tablist">
              <button type="button" class="btn btn-sm tta-tab-btn tta-rev-tab" id="tta-rev-tab-preview" data-tab="preview" role="tab">Timetable Preview</button>
              <button type="button" class="btn btn-sm tta-tab-btn tta-rev-tab" id="tta-rev-tab-validation" data-tab="validation" role="tab">Validation (${val.critical_count || 0} crit / ${val.missing_periods_count || 0} miss)</button>
              <button type="button" class="btn btn-sm tta-tab-btn tta-rev-tab" id="tta-rev-tab-workload" data-tab="workload" role="tab">Workload (${wlList.length})</button>
              <button type="button" class="btn btn-sm tta-tab-btn tta-rev-tab" id="tta-rev-tab-history" data-tab="history" role="tab">Approval History (${hist.length})</button>
            </div>

            <div id="tta-rev-body" style="max-height:54vh;overflow:auto;padding-right:2px"></div>

            ${(canPrinReview || (isPrincipal && st === 'APPROVED')) ? `
              <div id="tta-rev-decision-footer" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding-top:10px;border-top:1px solid #e2e8f0">
                <span class="muted" style="font-size:12.5px">Principal Clearance Decision for <strong>${esc(v.name)}</strong>:</span>
                <div style="display:flex;gap:6px;flex-wrap:wrap">
                  ${canPrinReview ? `<button type="button" class="btn btn-sm btn-primary" id="tta-md-approve">Approve</button>` : ''}
                  ${canPrinReview ? `<button type="button" class="btn btn-sm btn-success" id="tta-md-app-pub">Approve &amp; Publish</button>` : ''}
                  ${canPrinReview ? `<button type="button" class="btn btn-sm btn-ghost" id="tta-md-return">Return</button>` : ''}
                  ${canPrinReview ? `<button type="button" class="btn btn-sm btn-danger" id="tta-md-reject">Reject</button>` : ''}
                  ${isPrincipal && st === 'APPROVED' ? `<button type="button" class="btn btn-sm btn-success" id="tta-md-publish">Publish Official</button>` : ''}
                </div>
              </div>
            ` : ''}
          </div>
        `,
        onOpen: mDlg => {
          const bodyHost = $('#tta-rev-body', mDlg);

          const renderTab = () => {
            $$('.tta-rev-tab', mDlg).forEach(btn => {
              const isAct = btn.dataset.tab === activeTab;
              btn.classList.toggle('active', isAct);
              btn.classList.toggle('btn-primary', isAct);
              btn.classList.toggle('btn-ghost', !isAct);
            });

            if (activeTab === 'preview') {
              const opts = pvMode === 'section'
                ? secList.map(s => `<option value="${s.section_id}"${String(s.section_id) === String(pvFilterId) ? ' selected' : ''}>${esc(s.section_label)}</option>`).join('')
                : tchList.map(t => `<option value="${t.teacher_id}"${String(t.teacher_id) === String(pvFilterId) ? ' selected' : ''}>${esc(t.teacher_name)} (${t.slots.length})</option>`).join('');
              const list = pvMode === 'section'
                ? (pvFilterId === 'ALL' ? secList : secList.filter(s => String(s.section_id) === String(pvFilterId)))
                : (pvFilterId === 'ALL' ? tchList : tchList.filter(t => String(t.teacher_id) === String(pvFilterId)));

              bodyHost.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
                  <div style="display:flex;gap:6px">
                    <button type="button" class="btn btn-sm ${pvMode === 'section' ? 'btn-primary' : 'btn-ghost'}" id="tta-pv-sec">Class &amp; Section (${secList.length})</button>
                    <button type="button" class="btn btn-sm ${pvMode === 'teacher' ? 'btn-primary' : 'btn-ghost'}" id="tta-pv-tch">Teacher-Wise (${tchList.length})</button>
                  </div>
                  <select id="tta-pv-filter" style="min-width:200px">
                    <option value="ALL">${pvMode === 'section' ? 'All Sections' : 'All Teachers'}</option>
                    ${opts}
                  </select>
                </div>
                ${pvMode === 'section'
                  ? (list.length ? list.map(sec => `
                      <div class="card" style="margin-bottom:10px;padding:12px">
                        <h4 style="margin:0 0 8px">${esc(sec.section_label)} ${sec.room ? `<span class="badge">Room ${esc(sec.room)}</span>` : ''} <span class="badge">${sec.slots.length} periods</span></h4>
                        ${buildMatrixHtml(sec.slots, false)}
                      </div>
                    `).join('') : '<div class="empty">No section slots placed in this version yet.</div>')
                  : (list.length ? list.map(tc => `
                      <div class="card" style="margin-bottom:10px;padding:12px">
                        <h4 style="margin:0 0 8px">${esc(tc.teacher_name)} <span class="badge">${tc.slots.length} section slot(s)</span></h4>
                        ${buildMatrixHtml(tc.slots, true)}
                      </div>
                    `).join('') : '<div class="empty">No teacher schedule slots in this version yet.</div>')
                }
              `;

              $('#tta-pv-sec', bodyHost)?.addEventListener('click', () => {
                pvMode = 'section';
                pvFilterId = 'ALL';
                renderTab();
              });
              $('#tta-pv-tch', bodyHost)?.addEventListener('click', () => {
                pvMode = 'teacher';
                pvFilterId = 'ALL';
                renderTab();
              });
              $('#tta-pv-filter', bodyHost)?.addEventListener('change', e => {
                pvFilterId = e.target.value || 'ALL';
                renderTab();
              });
            } else if (activeTab === 'validation') {
              bodyHost.innerHTML = `
                <div style="display:grid;gap:10px">
                  <div style="display:flex;gap:8px;flex-wrap:wrap">
                    <span class="badge ${val.valid ? 'green' : 'red'}">${val.valid ? 'Validation Passed (No Critical Conflicts)' : `Blocked: ${val.critical_count} Critical Conflict(s)`}</span>
                    <span class="badge">Placed Slots: ${val.placed_slots || 0}</span>
                    <span class="badge ${(val.missing_periods_count || 0) > 0 ? 'amber' : 'green'}">Missing Periods: ${val.missing_periods_count || 0}</span>
                    <span class="badge">Warnings: ${val.warning_count || 0}</span>
                  </div>
                  <div class="card" style="padding:12px"><strong>Teacher Scheduling Conflicts</strong>${renderIssueList(val.teacher_conflicts, 'No teacher conflicts detected.')}</div>
                  <div class="card" style="padding:12px"><strong>Class / Section Overlaps</strong>${renderIssueList(val.class_section_conflicts, 'No class or section overlap conflicts.')}</div>
                  <div class="card" style="padding:12px"><strong>Room / Laboratory Conflicts</strong>${renderIssueList(val.room_conflicts, 'No room conflicts detected.')}</div>
                  <div class="card" style="padding:12px"><strong>Configured Institutional Rules</strong>${renderIssueList(val.rule_violations, 'All hard school rules satisfied.')}</div>
                  <div class="card" style="padding:12px">
                    <strong>Missing Periods (${(val.missing_periods || []).length} assignment(s))</strong>
                    ${(val.missing_periods || []).length ? `<div class="table-wrap" style="margin-top:8px"><table class="table">
                      <thead><tr><th>Section</th><th>Subject</th><th>Teacher</th><th>Placed / Required</th></tr></thead>
                      <tbody>${val.missing_periods.slice(0, 30).map(m => `<tr><td>${esc(m.section_label)}</td><td>${esc(m.subject_name)}</td><td>${esc(m.teacher_name)}</td><td><span class="badge amber">${m.placed}/${m.required} (-${m.missing})</span></td></tr>`).join('')}</tbody>
                    </table></div>` : '<div class="muted" style="font-size:12.5px">All subject period quotas fulfilled.</div>'}
                  </div>
                </div>
              `;
            } else if (activeTab === 'workload') {
              bodyHost.innerHTML = `
                <div style="display:grid;gap:10px">
                  <div style="display:flex;gap:8px;flex-wrap:wrap">
                    <span class="badge indigo">Teachers: ${wlStats.teacher_count || 0}</span>
                    <span class="badge">Min / Avg / Max Actual: ${wlStats.min_periods || 0} / ${wlStats.avg_periods || 0} / ${wlStats.max_periods || 0}</span>
                    <span class="badge">Combined-Class Teachers: ${wlStats.combined_teachers_count || 0}</span>
                    <span class="badge ${(wlStats.overloaded_count || 0) > 0 ? 'red' : 'green'}">Over Limit: ${wlStats.overloaded_count || 0}</span>
                  </div>
                  ${wlStats.combined_teachers_count ? `<div class="muted" style="font-size:12.5px">Simultaneous combined-class lessons count as <strong>1 actual teaching period</strong> for the teacher while recording full <strong>section coverage</strong> across sections.</div>` : ''}
                  ${wlList.length ? `<div class="table-wrap"><table class="table">
                    <thead>
                      <tr>
                        <th>Teacher</th>
                        <th>Actual Weekly</th>
                        <th>Section Coverage</th>
                        <th>Combined</th>
                        <th>Max / Day</th>
                        <th>Weekly Cap</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${wlList.map(w => `
                        <tr>
                          <td><strong>${esc(w.teacher_name)}</strong>${w.department ? `<div class="muted" style="font-size:11.5px">${esc(w.department)}</div>` : ''}</td>
                          <td><strong>${w.actual_weekly_periods}</strong></td>
                          <td>${w.section_coverage_periods}</td>
                          <td>${w.combined_periods > 0 ? `<span class="badge indigo">+${w.combined_periods} combined</span>` : '<span class="muted">0</span>'}</td>
                          <td>${w.max_daily}</td>
                          <td>${w.max_per_week}</td>
                          <td><span class="badge ${w.status === 'OVERLOADED' ? 'red' : w.status === 'HIGH' ? 'amber' : 'green'}">${esc(w.status)}</span></td>
                        </tr>
                      `).join('')}
                    </tbody>
                  </table></div>` : '<div class="empty">No teacher workload data in this version.</div>'}
                </div>
              `;
            } else {
              bodyHost.innerHTML = hist.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Action</th><th>Transition</th><th>Actor</th><th>Remarks</th><th>Timestamp</th></tr></thead>
                <tbody>${hist.map(h => `<tr>
                  <td><code>${esc(h.action)}</code></td>
                  <td>${esc(h.from_state || 'START')} &rarr; <strong>${esc(h.to_state)}</strong></td>
                  <td>${esc(h.actor_username)} <span class="badge">${esc(h.actor_role)}</span></td>
                  <td>${esc(h.remarks || '—')}</td>
                  <td><code>${esc(h.created_at)}</code></td>
                </tr>`).join('')}</tbody>
              </table></div>` : '<div class="empty">No approval history recorded yet.</div>';
            }
          };

          $$('.tta-rev-tab', mDlg).forEach(btn => {
            btn.addEventListener('click', () => {
              activeTab = btn.dataset.tab || 'preview';
              renderTab();
            });
          });

          $('#tta-rev-cmp-pub', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => openCompareModal(pubVer.id, v.id).catch(e => toast(e.message, 'error')), 220);
          });

          $('#tta-md-approve', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => openApprovalConfirmModal(v, 'approve'), 220);
          });
          $('#tta-md-app-pub', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => openApprovalConfirmModal(v, 'approve-and-publish'), 220);
          });
          $('#tta-md-publish', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => openApprovalConfirmModal(v, 'publish'), 220);
          });
          $('#tta-md-reject', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => promptRemarksAction('Reject Timetable Submission', `/api/erp/timetable/approvals/${v.id}/reject`, 'Reject Timetable', 'Specify conflicts or policy corrections needed…', true), 220);
          });
          $('#tta-md-return', mDlg)?.addEventListener('click', () => {
            closeModal();
            setTimeout(() => promptRemarksAction('Return Timetable for Correction', `/api/erp/timetable/approvals/${v.id}/return`, 'Return for Correction', 'Describe requested adjustments…', false), 220);
          });

          renderTab();
        },
      });
    }

    async function openCompareModal(defaultBaseId = null, defaultTargetId = null) {
      if (allItems.length < 2) {
        toast('At least two timetable versions are required for comparison.', 'info');
        return;
      }
      let baseId = Number(defaultBaseId || pubVer?.id || allItems[1]?.id || allItems[0].id);
      let targetId = Number(defaultTargetId || allItems.find(x => Number(x.id) !== baseId)?.id || allItems[0].id);
      if (baseId === targetId && allItems.length > 1) {
        targetId = Number(allItems.find(x => Number(x.id) !== baseId)?.id || targetId);
      }
      let subTab = 'slots';

      const verOptions = selId => allItems.map(x => `<option value="${x.id}"${Number(x.id) === Number(selId) ? ' selected' : ''}>#${x.id} · ${esc(x.name)} (${esc(x.state_label || x.state)})</option>`).join('');

      modal({
        title: 'Compare Timetable Versions',
        icon: 'layers',
        size: 'lg',
        hideCancel: true,
        closeText: 'Close',
        body: `
          <div style="display:grid;gap:12px">
            <div class="tta-filter-controls">
              <div style="flex:1 1 220px">
                <label class="muted" style="font-size:11.5px;display:block;margin-bottom:4px">Base Version (Before)</label>
                <select id="tta-cmp-base" style="width:100%">${verOptions(baseId)}</select>
              </div>
              <div style="flex:1 1 220px">
                <label class="muted" style="font-size:11.5px;display:block;margin-bottom:4px">Compare Version (After)</label>
                <select id="tta-cmp-target" style="width:100%">${verOptions(targetId)}</select>
              </div>
              <div style="align-self:flex-end">
                <button type="button" class="btn btn-primary btn-sm" id="tta-cmp-run">Compare</button>
              </div>
            </div>
            <div id="tta-cmp-result" style="max-height:56vh;overflow:auto"></div>
          </div>
        `,
        onOpen: mDlg => {
          const host = $('#tta-cmp-result', mDlg);
          const formatEntries = arr => (arr && arr.length)
            ? arr.map(e => `<div><strong>${esc(e.subject_name || e.subject_code)}</strong> <span class="muted">(${esc(e.teacher_name)})</span></div>`).join('')
            : '<span class="muted">— Free —</span>';

          const runCompare = async () => {
            const bVal = Number($('#tta-cmp-base', mDlg)?.value || baseId);
            const tVal = Number($('#tta-cmp-target', mDlg)?.value || targetId);
            if (!bVal || !tVal || bVal === tVal) {
              host.innerHTML = renderAlert('info', 'Select Different Versions:', 'Choose two distinct timetable versions above to view slot differences and workload deltas.');
              return;
            }
            host.innerHTML = '<div class="muted" style="padding:12px">Computing slot and teacher workload comparison…</div>';
            try {
              const res = await api('GET', `/api/erp/timetable/approvals/${bVal}/compare/${tVal}`);
              const s = res.summary || {};
              const diffs = res.diffs || [];
              const deltas = res.teacher_deltas || [];

              const renderDiffContent = () => {
                const subBody = subTab === 'slots'
                  ? (diffs.length ? `<div class="table-wrap"><table class="table">
                      <thead><tr><th>Change</th><th>Section</th><th>Day &amp; Period</th><th>Before (#${bVal})</th><th>After (#${tVal})</th></tr></thead>
                      <tbody>
                        ${diffs.map(d => {
                          const cls = d.change === 'ADDED' ? 'tta-diff-added' : d.change === 'REMOVED' ? 'tta-diff-removed' : 'tta-diff-changed';
                          const tone = d.change === 'ADDED' ? 'green' : d.change === 'REMOVED' ? 'red' : 'amber';
                          return `<tr class="${cls}">
                            <td><span class="badge ${tone}">${esc(d.change)}</span></td>
                            <td><strong>${esc(d.section_label)}</strong></td>
                            <td>${esc(d.day_name)} P${d.period}</td>
                            <td>${formatEntries(d.before)}</td>
                            <td>${formatEntries(d.after)}</td>
                          </tr>`;
                        }).join('')}
                      </tbody>
                    </table></div>` : renderAlert('success', 'Identical Grids:', 'No slot differences found between these two versions.'))
                  : (deltas.length ? `<div class="table-wrap"><table class="table">
                      <thead><tr><th>Teacher</th><th>Before (Actual / Coverage)</th><th>After (Actual / Coverage)</th><th>Delta (Actual)</th></tr></thead>
                      <tbody>
                        ${deltas.map(td => {
                          const sign = td.delta > 0 ? '+' : '';
                          const tone = td.delta > 0 ? 'amber' : td.delta < 0 ? 'green' : '';
                          return `<tr>
                            <td><strong>${esc(td.teacher_name)}</strong>${td.department ? `<div class="muted" style="font-size:11.5px">${esc(td.department)}</div>` : ''}</td>
                            <td>${td.before_periods} <span class="muted">(${td.before_coverage} cov)</span></td>
                            <td>${td.after_periods} <span class="muted">(${td.after_coverage} cov)</span></td>
                            <td><span class="badge ${tone}">${sign}${td.delta} period(s)</span></td>
                          </tr>`;
                        }).join('')}
                      </tbody>
                    </table></div>` : renderAlert('info', 'No Workload Shifts:', 'Actual weekly teacher period totals are unchanged between these versions.'));

                host.innerHTML = `
                  <div style="display:grid;gap:10px">
                    <div style="display:flex;gap:8px;flex-wrap:wrap">
                      <span class="badge green">Added: ${s.added || 0}</span>
                      <span class="badge red">Removed: ${s.removed || 0}</span>
                      <span class="badge amber">Changed: ${s.changed || 0}</span>
                      <span class="badge">Unchanged: ${s.unchanged || 0}</span>
                      <span class="badge indigo">Teachers Impacted: ${s.teachers_impacted || 0}</span>
                    </div>
                    <div class="tta-tabs">
                      <button type="button" class="btn btn-sm tta-tab-btn ${subTab === 'slots' ? 'active btn-primary' : 'btn-ghost'}" id="tta-cmp-tab-slots">Slot Changes (${diffs.length})</button>
                      <button type="button" class="btn btn-sm tta-tab-btn ${subTab === 'teachers' ? 'active btn-primary' : 'btn-ghost'}" id="tta-cmp-tab-teachers">Teacher Workload Impact (${deltas.length})</button>
                    </div>
                    ${subBody}
                  </div>
                `;
                $('#tta-cmp-tab-slots', host)?.addEventListener('click', () => { subTab = 'slots'; renderDiffContent(); });
                $('#tta-cmp-tab-teachers', host)?.addEventListener('click', () => { subTab = 'teachers'; renderDiffContent(); });
              };
              renderDiffContent();
            } catch (ex) {
              host.innerHTML = renderAlert('danger', 'Comparison Failed:', ex.message || 'Unable to compare versions.');
            }
          };

          $('#tta-cmp-run', mDlg)?.addEventListener('click', runCompare);
          runCompare();
        },
      });
    }

    function bindRowActions(container) {
      const findVer = id => allItems.find(x => Number(x.id) === Number(id));
      $$('.tta-view-btn', container).forEach(b => b.addEventListener('click', () => openReviewModal(b.dataset.id, 'preview').catch(e => toast(e.message, 'error'))));
      $$('.tta-val-btn', container).forEach(b => b.addEventListener('click', () => openReviewModal(b.dataset.id, 'validation').catch(e => toast(e.message, 'error'))));
      $$('.tta-hist-btn', container).forEach(b => b.addEventListener('click', () => openReviewModal(b.dataset.id, 'history').catch(e => toast(e.message, 'error'))));
      $$('.tta-row-cmp-btn', container).forEach(b => b.addEventListener('click', () => openCompareModal(pubVer?.id, b.dataset.id).catch(e => toast(e.message, 'error'))));

      $$('.tta-sync-btn', container).forEach(b => b.addEventListener('click', async () => {
        try {
          await api('POST', `/api/erp/timetable/approvals/${b.dataset.id}/sync-working`, {});
          toast('Synchronized working timetable periods into draft.', 'success');
          await syncAndReload();
        } catch (ex) { toast(ex.message, 'error'); }
      }));

      $$('.tta-submit-btn', container).forEach(b => b.addEventListener('click', async () => {
        modal({
          title: 'Submit Timetable for Principal Approval',
          icon: 'clipboard',
          size: 'sm',
          submitText: 'Validate & Submit',
          body: `
            <div class="owl-workflow-banner" id="tta-sub-owl-banner">
              <div id="tta-sub-owl-slot"></div>
              <div style="flex:1;min-width:0">
                <strong id="tta-sub-owl-title" style="display:block;font-size:12.5px">Smart Owl Ready</strong>
                <span id="tta-sub-owl-msg" class="muted" style="font-size:12px">Validates conflicts before forwarding to Principal.</span>
              </div>
            </div>
            <p class="muted" style="margin:0 0 10px;font-size:13px">The system will run full conflict validation before routing this timetable to the Principal for clearance.</p>
            <div class="fg full"><label>Submission Note (Optional)</label><input name="remarks" placeholder="e.g. Verified Class Teacher P1 & electives"></div>
          `,
          onOpen: mDlg => {
            const slot = $('#tta-sub-owl-slot', mDlg);
            mDlg._owl = window.SmartOwl ? window.SmartOwl.mount(slot, { size: 'xs', theme: 'light', state: 'guide', showBubble: false }) : null;
          },
          onSubmit: async form => {
            const owl = form?._owl;
            const banner = $('#tta-sub-owl-banner', form);
            if (owl) owl.setState('working');
            const remarks = (form.querySelector('input[name="remarks"]')?.value || '').trim();
            await api('POST', `/api/erp/timetable/approvals/${b.dataset.id}/submit`, { remarks });
            banner?.classList.add('is-success');
            if (owl) owl.setState('success');
            if (window.PortalMotion?.isEnabled()) await new Promise(r => setTimeout(r, 550));
            toast('Timetable validated and submitted for Principal approval.', 'success');
            await syncAndReload();
          },
        });
      }));

      $$('.tta-revise-btn', container).forEach(b => b.addEventListener('click', async () => {
        try {
          await api('POST', `/api/erp/timetable/approvals/${b.dataset.id}/revise`, {});
          toast('Timetable reopened as Draft for revision and re-validation.', 'info');
          await syncAndReload();
        } catch (ex) { toast(ex.message, 'error'); }
      }));

      $$('.tta-review-btn', container).forEach(b => b.addEventListener('click', async () => {
        try {
          await api('POST', `/api/erp/timetable/approvals/${b.dataset.id}/start-review`, {});
          toast('Marked Under Principal Review.', 'info');
          await syncAndReload();
        } catch (ex) { toast(ex.message, 'error'); }
      }));

      $$('.tta-approve-btn', container).forEach(b => b.addEventListener('click', () => {
        const vObj = findVer(b.dataset.id);
        if (vObj) openApprovalConfirmModal(vObj, 'approve');
      }));

      $$('.tta-app-pub-btn', container).forEach(b => b.addEventListener('click', () => {
        const vObj = findVer(b.dataset.id);
        if (vObj) openApprovalConfirmModal(vObj, 'approve-and-publish');
      }));

      $$('.tta-pub-btn', container).forEach(b => b.addEventListener('click', () => {
        const vObj = findVer(b.dataset.id);
        if (vObj) openApprovalConfirmModal(vObj, 'publish');
      }));

      $$('.tta-reject-btn', container).forEach(b => b.addEventListener('click', () => {
        promptRemarksAction('Reject Timetable Submission', `/api/erp/timetable/approvals/${b.dataset.id}/reject`, 'Reject Timetable', 'Specify conflicts or policy corrections needed…', true);
      }));

      $$('.tta-return-btn', container).forEach(b => b.addEventListener('click', () => {
        promptRemarksAction('Return Timetable for Correction', `/api/erp/timetable/approvals/${b.dataset.id}/return`, 'Return for Correction', 'Describe requested adjustments…', false);
      }));

      $$('.tta-freeze-btn', container).forEach(b => b.addEventListener('click', () => {
        promptRemarksAction('Freeze Official Published Timetable', `/api/erp/timetable/approvals/${b.dataset.id}/freeze`, 'Freeze Timetable', 'Reason for locking this published timetable (e.g. Term schedule finalized)…', false);
      }));

      $$('.tta-unfreeze-btn', container).forEach(b => b.addEventListener('click', () => {
        promptRemarksAction('Unfreeze Published Timetable', `/api/erp/timetable/approvals/${b.dataset.id}/unfreeze`, 'Unfreeze Timetable', 'Mandatory reason for temporarily unlocking the published schedule…', true);
      }));

      $$('.tta-withdraw-btn', container).forEach(b => b.addEventListener('click', () => {
        promptRemarksAction('Withdraw Official Published Timetable', `/api/erp/timetable/approvals/${b.dataset.id}/withdraw`, 'Withdraw Official Timetable', 'Reason for withdrawing official published schedule…', true);
      }));
    }

    function applyFiltersAndRender() {
      const user = getUser() || {};
      const isPrincipal = user.role === 'principal';
      const isAcademic = user.role === 'academic';
      const canSubmit = isPrincipal || isAcademic;
      const rows = getFilteredSortedItems();

      $$('.tta-filter-chip', el).forEach(btn => {
        const active = (btn.dataset.status || 'ALL') === statusFilter;
        btn.classList.toggle('btn-primary', active);
        btn.classList.toggle('btn-ghost', !active);
      });

      const countPill = $('#tta-count-pill', el);
      if (countPill) countPill.textContent = `Showing ${rows.length} of ${allItems.length} version(s)`;

      const resetBtn = $('#tta-reset-filters-btn', el);
      const isDirty = statusFilter !== 'ALL' || searchQuery !== '' || sessionFilter !== 'ALL' || wingFilter !== 'ALL' || sortBy !== 'default';
      if (resetBtn) resetBtn.disabled = !isDirty;

      $$('.tta-sort-btn', el).forEach(sb => {
        const key = sb.dataset.sort;
        const active = sortBy === key;
        sb.classList.toggle('active', active);
        const ind = $('.tta-sort-ind', sb);
        if (ind) ind.textContent = active ? (sortDir === 'desc' ? '↓' : '↑') : '↕';
      });

      const tableHost = $('#tta-table-host', el);
      if (!tableHost) return;
      if (!rows.length) {
        tableHost.innerHTML = renderEmpty({
          icon: 'calendar',
          title: 'No timetable versions match filters',
          text: isDirty ? 'Click Reset Filters above or adjust search criteria.' : 'Create a Draft Revision to begin the approval workflow.',
        });
        return;
      }

      const sortHdr = (key, label) => `<button type="button" class="tta-sort-btn ${sortBy === key ? 'active' : ''}" data-sort="${key}"><span>${esc(label)}</span><span class="tta-sort-ind">${sortBy === key ? (sortDir === 'desc' ? '↓' : '↑') : '↕'}</span></button>`;

      tableHost.innerHTML = `
        <div class="table-wrap"><table class="table">
          <thead>
            <tr>
              <th>${sortHdr('session_name', 'Academic Session')}</th>
              <th>Class / Section / Stream</th>
              <th>${sortHdr('name', 'Timetable Version')}</th>
              <th>${sortHdr('submitted_by', 'Submitted By')}</th>
              <th>${sortHdr('submitted_at', 'Submission Date')}</th>
              <th>${sortHdr('critical_count', 'Validation Status')}</th>
              <th>${sortHdr('state', 'Approval Status')}</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody id="tta-tbody">
            ${rows.map(v => {
              const valBadge = validationTone(v.validation_summary);
              const st = v.state || 'DRAFT';
              const canPrinReview = isPrincipal && (st === 'SUBMITTED_FOR_APPROVAL' || st === 'UNDER_PRINCIPAL_REVIEW');
              const canAcadDraft = canSubmit && ['DRAFT', 'VALIDATED'].includes(st);
              const canAcadReopen = canSubmit && ['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(st);
              const showCmp = Boolean(pubVer && Number(pubVer.id) !== Number(v.id));

              const primaryBtns = [];
              const moreBtns = [];

              if (canPrinReview) {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-primary tta-view-btn" data-id="${v.id}">Review &amp; Decide</button>`);
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-approve-btn" data-id="${v.id}">Approve</button>`);
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-success tta-app-pub-btn" data-id="${v.id}">Approve &amp; Publish</button>`);
                if (st === 'SUBMITTED_FOR_APPROVAL') moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-review-btn" data-id="${v.id}">Start Review</button>`);
                moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-return-btn" data-id="${v.id}">Return</button>`);
                moreBtns.push(`<button type="button" class="btn btn-sm btn-danger tta-reject-btn" data-id="${v.id}">Reject</button>`);
              } else if (isPrincipal && st === 'APPROVED') {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-view-btn" data-id="${v.id}">Review</button>`);
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-success tta-pub-btn" data-id="${v.id}">Publish</button>`);
              } else if (isPrincipal && st === 'PUBLISHED') {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-view-btn" data-id="${v.id}">Review</button>`);
                primaryBtns.push(v.is_frozen
                  ? `<button type="button" class="btn btn-sm btn-ghost tta-unfreeze-btn" data-id="${v.id}">Unfreeze</button>`
                  : `<button type="button" class="btn btn-sm btn-primary tta-freeze-btn" data-id="${v.id}">Freeze</button>`);
                moreBtns.push(`<button type="button" class="btn btn-sm btn-danger tta-withdraw-btn" data-id="${v.id}">Withdraw</button>`);
              } else if (canAcadDraft) {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-primary tta-submit-btn" data-id="${v.id}">Submit to Principal</button>`);
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-view-btn" data-id="${v.id}">Review</button>`);
                moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-sync-btn" data-id="${v.id}">Sync Working</button>`);
              } else if (canAcadReopen) {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-primary tta-revise-btn" data-id="${v.id}">Revise &amp; Reopen</button>`);
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-view-btn" data-id="${v.id}">Review</button>`);
              } else {
                primaryBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-view-btn" data-id="${v.id}">Review</button>`);
              }

              moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-val-btn" data-id="${v.id}">Validation</button>`);
              moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-hist-btn" data-id="${v.id}">History</button>`);
              if (showCmp) moreBtns.push(`<button type="button" class="btn btn-sm btn-ghost tta-row-cmp-btn" data-id="${v.id}">Compare vs Published</button>`);

              return `<tr>
                <td><strong>${esc(v.session_name || v.session || '2026-27')}</strong><div class="muted" style="font-size:.75rem">${esc(String(v.wing || 'secondary').toUpperCase())}</div></td>
                <td>
                  <div><strong>${esc(v.class_scope || 'All Classes')}</strong></div>
                  <div class="muted" style="font-size:.75rem">${esc(v.section_scope || 'All Sections')}${v.stream_scope ? ` · ${esc(v.stream_scope)}` : ''}</div>
                </td>
                <td>
                  <strong>${esc(v.name)}</strong>
                  <div class="muted" style="font-size:.75rem">${esc(v.mode)} · ${v.slots_count || 0} slot(s)${v.parent_version_id ? ` · From #${v.parent_version_id}` : ''}</div>
                </td>
                <td>${v.submitted_by ? esc(v.submitted_by) : `<span class="muted">${esc(v.created_by || '—')}</span>`}</td>
                <td><code>${esc(String(v.submitted_at || 'Not submitted').slice(0, 16))}</code></td>
                <td><span class="badge ${valBadge.cls}">${esc(valBadge.text)}</span></td>
                <td>
                  <span class="badge ${statusTone(st)}">${esc(v.state_label || st)}</span>
                  ${st === 'PUBLISHED' ? ` <span class="badge ${v.is_frozen ? 'indigo' : 'amber'}">${v.is_frozen ? 'Frozen' : 'Unfrozen'}</span>` : ''}
                  ${v.approved_by && ['APPROVED', 'PUBLISHED', 'SUPERSEDED'].includes(st) ? `<div class="muted" style="font-size:.73rem">Approved by ${esc(v.approved_by)}${v.approved_at ? ` · ${esc(String(v.approved_at).slice(0, 16))}` : ''}</div>` : ''}
                  ${v.published_by && ['PUBLISHED', 'SUPERSEDED'].includes(st) ? `<div class="muted" style="font-size:.73rem">Published by ${esc(v.published_by)}${v.published_at ? ` · ${esc(String(v.published_at).slice(0, 16))}` : ''}</div>` : ''}
                  ${st === 'PUBLISHED' && v.is_frozen && v.frozen_by ? `<div class="muted" style="font-size:.73rem">Frozen by ${esc(v.frozen_by)}${v.frozen_at ? ` · ${esc(String(v.frozen_at).slice(0, 16))}` : ''}</div>` : ''}
                  ${st === 'PUBLISHED' && !v.is_frozen && v.unfrozen_by ? `<div class="muted" style="font-size:.73rem;color:var(--warning)">Unfrozen by ${esc(v.unfrozen_by)}: ${esc(v.unfreeze_reason || '')}</div>` : ''}
                  ${v.rejection_remarks ? `<div class="muted" style="font-size:.73rem;color:var(--danger);max-width:220px">${esc(v.rejection_remarks)}</div>` : ''}
                </td>
                <td>
                  <div class="tta-actions-cell">
                    <div class="tta-actions-primary">
                      ${primaryBtns.join('')}
                      ${moreBtns.length ? `<details class="tta-more-menu"><summary class="btn btn-sm btn-ghost">More ▾</summary><div class="tta-more-tray">${moreBtns.join('')}</div></details>` : ''}
                    </div>
                  </div>
                </td>
              </tr>`;
            }).join('')}
          </tbody>
        </table></div>
      `;

      $$('.tta-sort-btn', tableHost).forEach(sb => {
        sb.addEventListener('click', () => {
          const key = sb.dataset.sort;
          if (sortBy === key) {
            sortDir = sortDir === 'asc' ? 'desc' : 'asc';
          } else {
            sortBy = key;
            sortDir = key === 'submitted_at' ? 'desc' : 'asc';
          }
          applyFiltersAndRender();
        });
      });
      bindRowActions(tableHost);
    }

    async function load() {
      const user = getUser() || {};
      const isPrincipal = user.role === 'principal';
      const isAcademic = user.role === 'academic';
      const canSubmit = isPrincipal || isAcademic;

      const [listRes, notifRes] = await Promise.all([
        api('GET', '/api/erp/timetable/approvals'),
        api('GET', '/api/erp/timetable/notifications').catch(() => ({ items: [] })),
      ]);
      allItems = listRes.items || [];
      allSessions = listRes.sessions || ['2026-27'];
      allWings = listRes.wings || ['secondary'];
      pendingCnt = Number(listRes.pending_count || 0);
      pubVer = listRes.published_version;
      const notifs = (notifRes.items || []).slice(0, 6);

      const chip = (val, lbl) =>
        `<button type="button" class="btn btn-sm ${statusFilter === val ? 'btn-primary' : 'btn-ghost'} tta-filter-chip" data-status="${esc(val)}">${esc(lbl)}</button>`;

      const roleNotice = isPrincipal
        ? renderAlert('info', 'Principal Clearance Authority:', 'Review validation results, inspect Class/Section & Teacher matrices, check reconciled workload, compare versions, approve, publish, freeze, or reject with remarks.')
        : isAcademic
          ? renderAlert('info', 'Academic In-Charge Workflow:', 'Validate drafts, submit clash-free timetables to the Principal for approval, or revise returned/rejected drafts. Only the Principal can approve or publish official timetables.')
          : renderAlert('info', 'Official Published Timetable Access:', 'Approved and officially published school timetables are available for viewing and official PDF/Excel download.');

      el.innerHTML = `
        <div class="card erp-header">
          <div>
            <h2 style="margin:0">${ic('clipboard')} Timetable Approval &amp; Clearance</h2>
            <p class="muted" style="margin:4px 0 0">Academic Management &rsaquo; Official Principal Clearance, Validation Audit, Version Control &amp; Publishing</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${canSubmit ? `<button type="button" class="btn btn-primary btn-sm" id="tta-new-draft-btn">${ic('plus')} New Draft Revision</button>` : ''}
            ${allItems.length >= 2 ? `<button type="button" class="btn btn-ghost btn-sm" id="tta-compare-btn">${ic('layers')} Compare Versions</button>` : ''}
            ${pubVer ? `<button type="button" class="btn btn-ghost btn-sm" id="tta-view-official-btn">${ic('calendar')} View Official Published</button>` : ''}
            ${pubVer ? `<button type="button" class="btn btn-ghost btn-sm" id="tta-dl-excel-btn">${ic('download')} Master Excel</button>` : ''}
            ${pubVer ? `<button type="button" class="btn btn-ghost btn-sm" id="tta-dl-pdf-btn">${ic('download')} Official PDF</button>` : ''}
            <button type="button" class="btn btn-ghost btn-sm" id="tta-refresh-btn">${ic('refresh')} Refresh</button>
          </div>
        </div>

        <div class="grid g-4" style="margin-bottom:14px">
          <div class="card stat" style="--c:#f59e0b;--g:linear-gradient(135deg,#f59e0b,#f97316)">
            <div class="stat-ic">${ic('clock')}</div>
            <div><b>${pendingCnt}</b><span>Pending Principal Review</span></div>
          </div>
          <div class="card stat" style="--c:#10b981;--g:linear-gradient(135deg,#10b981,#059669)">
            <div class="stat-ic">${ic('check')}</div>
            <div><b>${pubVer ? esc(pubVer.name.split('·').pop().trim()) : 'None'}</b><span>Official Published Version</span></div>
          </div>
          <div class="card stat" style="--c:#6366f1;--g:linear-gradient(135deg,#6366f1,#8b5cf6)">
            <div class="stat-ic">${ic('layers')}</div>
            <div><b>${allItems.length}</b><span>Total Versions</span></div>
          </div>
          <div class="card stat" style="--c:#0ea5e9;--g:linear-gradient(135deg,#0ea5e9,#0284c7)">
            <div class="stat-ic">${ic('shield')}</div>
            <div><b>${pubVer && pubVer.published_by ? esc(pubVer.published_by) : '—'}</b><span>Published By (Principal)</span></div>
          </div>
        </div>

        ${roleNotice}

        <div class="card tta-filter-bar" style="margin:14px 0">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            ${chip('ALL', `All Versions (${allItems.length})`)}
            ${chip('PENDING_REVIEW', `Pending Review (${pendingCnt})`)}
            ${chip('APPROVED', 'Approved')}
            ${chip('PUBLISHED', 'Published')}
            ${chip('NEEDS_REVISION', 'Rejected / Returned')}
            ${chip('DRAFT', 'Draft')}
            ${chip('VALIDATED', 'Validated')}
          </div>
          <div class="tta-filter-controls">
            <div class="tta-search-wrap">
              <input type="search" id="tta-search-input" value="${esc(searchQuery)}" placeholder="Search version name, submitter, class, remarks…" aria-label="Search timetable versions">
            </div>
            <select id="tta-session-filter" aria-label="Filter by Academic Session">
              <option value="ALL">All Sessions</option>
              ${allSessions.map(s => `<option value="${esc(s)}"${sessionFilter === s ? ' selected' : ''}>${esc(s)}</option>`).join('')}
            </select>
            <select id="tta-wing-filter" aria-label="Filter by Wing">
              <option value="ALL">All Wings</option>
              ${allWings.map(w => `<option value="${esc(w)}"${wingFilter === w ? ' selected' : ''}>${esc(w.toUpperCase())}</option>`).join('')}
            </select>
            <button type="button" class="btn btn-sm btn-ghost" id="tta-reset-filters-btn">Reset Filters</button>
            <span class="tta-count-pill" id="tta-count-pill"></span>
          </div>
        </div>

        <div class="card" id="tta-table-host" style="margin-bottom:14px"></div>

        <div class="card">
          <div class="card-h"><h3>${ic('mail')} Timetable Approval &amp; Publication Notifications</h3></div>
          ${notifs.length ? `<div class="list">${notifs.map(n => `
            <div class="list-item">
              <div style="flex:1">
                <strong>${esc(n.title)}</strong> <span class="badge">${esc(n.category)}</span>
                <div class="muted" style="font-size:12.5px">${esc(n.message)}</div>
                <small class="muted">${esc(n.created_at)} · by ${esc(n.created_by || 'system')}</small>
              </div>
            </div>`).join('')}</div>` : '<div class="empty">No recent timetable notifications.</div>'}
        </div>
      `;

      $$('.tta-filter-chip', el).forEach(btn => {
        btn.addEventListener('click', () => {
          statusFilter = btn.dataset.status || 'ALL';
          applyFiltersAndRender();
        });
      });

      $('#tta-search-input', el)?.addEventListener('input', e => {
        searchQuery = e.target.value || '';
        applyFiltersAndRender();
      });
      $('#tta-session-filter', el)?.addEventListener('change', e => {
        sessionFilter = e.target.value || 'ALL';
        applyFiltersAndRender();
      });
      $('#tta-wing-filter', el)?.addEventListener('change', e => {
        wingFilter = e.target.value || 'ALL';
        applyFiltersAndRender();
      });
      $('#tta-reset-filters-btn', el)?.addEventListener('click', () => {
        statusFilter = 'ALL';
        searchQuery = '';
        sessionFilter = 'ALL';
        wingFilter = 'ALL';
        sortBy = 'default';
        sortDir = 'asc';
        const si = $('#tta-search-input', el);
        const sf = $('#tta-session-filter', el);
        const wf = $('#tta-wing-filter', el);
        if (si) si.value = '';
        if (sf) sf.value = 'ALL';
        if (wf) wf.value = 'ALL';
        applyFiltersAndRender();
      });

      $('#tta-refresh-btn', el)?.addEventListener('click', load);
      $('#tta-dl-excel-btn', el)?.addEventListener('click', e => download('/api/export/all', e.currentTarget));
      $('#tta-dl-pdf-btn', el)?.addEventListener('click', e => download('/api/export/pdf/all', e.currentTarget));
      $('#tta-compare-btn', el)?.addEventListener('click', () => openCompareModal().catch(e => toast(e.message, 'error')));
      $('#tta-view-official-btn', el)?.addEventListener('click', () => {
        if (pubVer) openReviewModal(pubVer.id, 'preview').catch(e => toast(e.message, 'error'));
      });

      $('#tta-new-draft-btn', el)?.addEventListener('click', () => {
        modal({
          title: 'Create New Timetable Draft Revision',
          icon: 'plus',
          size: 'sm',
          submitText: 'Create Draft Revision',
          body: `
            <div class="form-grid">
              <div class="fg full">
                <label>Version Name <span class="req">*</span></label>
                <input name="name" required value="Timetable 2026-27 · Revision ${allItems.length + 1}">
              </div>
              <div class="fg full">
                <label>Source Grid</label>
                <select name="from_working">
                  <option value="true">Current Working Timetable (Secondary VI–X)</option>
                  ${pubVer ? `<option value="clone_pub">Clone Official Published (${esc(pubVer.name)})</option>` : ''}
                </select>
              </div>
              <div class="fg full">
                <label>Revision Notes</label>
                <input name="remarks" placeholder="Reason for revision…">
              </div>
            </div>
          `,
          onSubmit: async form => {
            const fd = Object.fromEntries(new FormData(form));
            const clonePub = fd.from_working === 'clone_pub' && pubVer;
            await api('POST', '/api/erp/timetable/approvals/draft-revision', {
              name: fd.name,
              source_version_id: clonePub ? pubVer.id : (pubVer?.id || allItems[0]?.id || null),
              from_working: !clonePub,
              remarks: fd.remarks || '',
            });
            toast('Created new Draft timetable revision (requires Principal approval before publish).', 'success');
            await syncAndReload();
          },
        });
      });

      applyFiltersAndRender();
    }

    await load();
  }

  window.renderErpTimetableApprovalPage = renderErpTimetableApprovalPage;
})();
