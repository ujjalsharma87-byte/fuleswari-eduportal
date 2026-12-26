/* Fuleswari EduPortal — Phase 3 Timetable Hub: Health Bridge, Controlled Actions, Reports, Substitutions & Notifications */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  async function renderErpTimetableHub(el) {
    const B = window.PortalBridge;
    const { api, download, toast, esc, ic, can } = B;
    const canEdit = can(['super_admin', 'principal', 'academic']);
    let activeTab = 'health';
    let reportType = 'room';

    const tabs = [
      { id: 'health', label: 'Health & Controlled Actions', icon: 'shield' },
      { id: 'reports', label: 'Room, Stream & Subject Reports', icon: 'chart' },
      { id: 'balance', label: 'Workload Balancing', icon: 'wand' },
      { id: 'subs', label: 'Daily Substitutions', icon: 'users' },
      { id: 'analytics', label: 'Live Analytics', icon: 'chart' },
      { id: 'notifs', label: 'Timetable Notifications', icon: 'mail' },
    ];

    el.innerHTML = `
      <div class="card">
        <div class="erp-tabs" id="ett-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" role="tab" aria-selected="${t.id === activeTab ? 'true' : 'false'}" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="ett-stage" style="margin-top:16px"></div>
      </div>
    `;
    const stage = $('#ett-stage', el);

    async function renderTab() {
      $$('#ett-tabs .erp-tab', el).forEach(b => {
        const isAct = b.dataset.tab === activeTab;
        b.classList.toggle('active', isAct);
        b.setAttribute('aria-selected', String(isAct));
      });
      stage.innerHTML = B.ui?.skeletonCards(3) || '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'health') await renderHealthTab();
        else if (activeTab === 'reports') await renderReportsTab();
        else if (activeTab === 'balance') await renderBalanceTab();
        else if (activeTab === 'subs') await renderSubsTab();
        else if (activeTab === 'analytics') await renderAnalyticsTab();
        else await renderNotifsTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    async function renderHealthTab() {
      const h = await api('GET', '/api/erp/timetable/health-bridge');
      const s = h.summary || {};
      const alerts = h.inactive_staff_alerts || [];
      const roomConflicts = h.room_conflicts || [];
      const unsched = h.unscheduled_assignments || [];
      const hard = h.hard_conflicts || [];
      let unschedQ = '';
      let unschedPage = 1;

      const opMeta = {
        fill_empty: {
          title: 'Fill Empty Slots Only',
          desc: 'Places remaining weekly subjects into blank slots only. Existing, manual, and locked periods remain untouched.',
          impact: [
            `Fills up to ${s.missing_periods || 0} missing period(s) where free conflict-free slots exist.`,
            'Preserves 100% of existing, manual, and locked timetable periods.',
            'Creates an automatic SQLite snapshot before applying changes.',
          ],
          danger: false,
        },
        optimize: {
          title: 'Optimise Existing (Keep Locks)',
          desc: 'Rebalances teacher daily spread and resolves soft warnings while preserving locked entries.',
          impact: [
            'Adjusts unlocked periods to reduce conflicts and improve daily subject spread.',
            'Preserves locked entries and manual rules according to school policy.',
            'Creates an automatic SQLite snapshot before optimising.',
          ],
          danger: false,
        },
        fresh: {
          title: 'Generate Fresh Timetable',
          desc: 'Rebuilds the schedule from scratch after backing up the current SQLite database.',
          impact: [
            'Clears unlocked legacy grid entries and generates a complete fresh schedule.',
            `Checks ${s.total_required || 0} required weekly periods across all active classes.`,
            'Creates a full automatic SQLite backup so you can restore anytime.',
          ],
          danger: true,
        },
      };

      stage.innerHTML = `
        <div class="erp-toolbar">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge ${h.hard_valid ? 'green' : 'red'}">${h.hard_valid ? '✓ VALIDATED CLEAR' : '⚠ CONFLICTS DETECTED'}</span>
            <span style="font-size:13px;color:#334155">
              ${h.hard_valid && !unsched.length && !roomConflicts.length
                ? 'All scheduled periods pass hard teacher and room checks.'
                : `${s.hard_conflict_count || 0} hard conflict(s), ${s.room_conflict_count || 0} room clash(es), and ${s.missing_periods || 0} unresolved period(s).`}
            </span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="ett-open-workspace">${ic('grid')} Open Interactive Timetable Workspace</button>
        </div>

        <div class="grid g-4" style="margin-bottom:14px">
          <div class="stat"><div class="stat-top"><span>Hard Validation</span><span class="badge ${h.hard_valid ? 'green' : 'red'}">${h.hard_valid ? '✓ Valid' : '⚠ Conflicts'}</span></div><b>${s.hard_conflict_count || 0}</b><small>Teacher/Section/Rule clashes</small></div>
          <div class="stat"><div class="stat-top"><span>Periods Scheduled</span>${ic('calendar')}</div><b>${s.total_scheduled || 0} / ${s.total_required || 0}</b><small>Missing: ${s.missing_periods || 0} period(s)</small></div>
          <div class="stat"><div class="stat-top"><span>Inactive Staff Alerts</span>${ic('alert')}</div><b>${s.inactive_staff_count || 0}</b><small>Retired/Transferred with slots</small></div>
          <div class="stat"><div class="stat-top"><span>Room Clashes</span>${ic('grid')}</div><b>${s.room_conflict_count || 0}</b><small>Shared room double-booking</small></div>
        </div>

        ${canEdit ? `
          <div class="card" style="padding:14px;background:var(--bg);margin-bottom:14px">
            <div style="margin-bottom:8px">
              <h3 style="margin:0;font-size:15px">Controlled Timetable Operations (Preview Before Apply)</h3>
              <p class="muted" style="margin:2px 0 0;font-size:12.5px">Each mode previews what will change and creates an automatic SQLite backup before updating the timetable.</p>
            </div>
            <div class="tt-op-cards">
              <div class="tt-op-card tt-op-fill">
                <div><h4>1. Fill Empty Slots Only</h4><p>${esc(opMeta.fill_empty.desc)}</p></div>
                <button type="button" class="btn btn-primary btn-sm tt-op" data-mode="fill_empty">${ic('plus')} Preview Fill Empty</button>
              </div>
              <div class="tt-op-card tt-op-opt">
                <div><h4>2. Optimise Existing (Keep Locks)</h4><p>${esc(opMeta.optimize.desc)}</p></div>
                <button type="button" class="btn btn-ghost btn-sm tt-op" data-mode="optimize">${ic('wand')} Preview Optimise</button>
              </div>
              <div class="tt-op-card tt-op-fresh">
                <div><h4>3. Generate Fresh</h4><p>${esc(opMeta.fresh.desc)}</p></div>
                <button type="button" class="btn btn-danger-outline btn-sm tt-op" data-mode="fresh">${ic('refresh')} Preview Fresh</button>
              </div>
            </div>
            <div id="ett-op-out" style="margin-top:10px"></div>
          </div>
        ` : ''}

        ${alerts.length ? `
          <div class="card" style="padding:12px;background:#fef2f2;border-color:#fecaca;margin-bottom:14px">
            <b style="color:#991b1b">⚠ STAFF ALERT · Retired/Transferred Staff Holdings (${alerts.length}):</b>
            <ul style="margin:6px 0 0 18px;font-size:13px">
              ${alerts.map(a => `<li><b>${esc(a.full_name)}</b> (${esc(a.employee_code)}, status: <code>${esc(a.service_status)}</code>) still holds ${a.assignment_count} assignment(s) and ${a.live_slots} live timetable period(s).</li>`).join('')}
            </ul>
          </div>
        ` : ''}

        ${roomConflicts.length ? `
          <div class="card" style="padding:12px;background:#fffbeb;border-color:#fde68a;margin-bottom:14px">
            <b style="color:#92400e">⚠ ROOM CLASH · Double-Booking Alerts (${roomConflicts.length}):</b>
            <ul style="margin:6px 0 0 18px;font-size:13px">
              ${roomConflicts.map(r => `<li><b>${esc(r.room_name)}</b> on ${esc(r.day_name)} Period ${r.period}: shared by ${esc(r.sections)}</li>`).join('')}
            </ul>
          </div>
        ` : ''}

        <div class="erp-toolbar" style="margin-top:8px">
          <h3 style="margin:0;font-size:15px">Unresolved / Unscheduled Assignments (${unsched.length})</h3>
          ${unsched.length ? `<div class="search erp-search">${ic('search')}<input id="ett-unsched-search" type="search" placeholder="Filter section, subject, teacher…" aria-label="Filter unscheduled assignments"></div>` : ''}
        </div>
        <div id="ett-unsched-box"></div>

        ${hard.length ? `
          <h3 style="margin:14px 0 6px;font-size:15px;color:#b91c1c">⚠ Hard Rule Violations (${hard.length})</h3>
          <div class="list">${hard.map(c => `<div class="list-item"><span class="badge red" style="margin-right:8px">CRITICAL</span>${esc(c.message || JSON.stringify(c))}</div>`).join('')}</div>
        ` : ''}
      `;
      window.hydrateIcons(stage);

      const drawUnsched = () => {
        const box = $('#ett-unsched-box', stage);
        const filtered = unsched.filter(u => !unschedQ || `${u.section_label} ${u.subject_name} ${u.teacher_name}`.toLowerCase().includes(unschedQ));
        if (!filtered.length) {
          box.innerHTML = B.renderEmpty({
            icon: 'check',
            title: unschedQ ? 'No matching unresolved assignments' : 'All weekly periods scheduled',
            text: unschedQ ? 'Clear the search filter to see all assignments.' : 'Every active subject-teacher allocation meets its weekly quota.',
          });
          return;
        }
        const pg = B.ui.paginateRows(filtered, { page: unschedPage, pageSize: 10 });
        unschedPage = pg.page;
        box.innerHTML = `
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Class &amp; Section</th><th>Subject</th><th>Teacher</th><th>Scheduled / Required</th></tr></thead>
              <tbody>
                ${pg.items.map(u => `
                  <tr>
                    <td><b>${esc(u.section_label)}</b></td>
                    <td>${esc(u.subject_name)}</td>
                    <td>${esc(u.teacher_name)}</td>
                    <td><span class="badge amber">⚠ MISSING · ${u.scheduled_count} / ${u.periods_per_week}</span></td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
          ${B.renderPager({ ...pg, idPrefix: 'ett-unsched' })}`;
        B.ui.wirePager(box, 'ett-unsched', {
          page: pg.page,
          totalPages: pg.totalPages,
          onPage: nextP => { unschedPage = nextP; drawUnsched(); },
        });
      };
      drawUnsched();
      const uSearch = $('#ett-unsched-search', stage);
      if (uSearch) uSearch.oninput = () => { unschedQ = uSearch.value.trim().toLowerCase(); unschedPage = 1; drawUnsched(); };

      const wsBtn = $('#ett-open-workspace', stage);
      if (wsBtn) wsBtn.onclick = () => { location.hash = '#timetable'; };

      $$('.tt-op', stage).forEach(btn => {
        btn.onclick = () => {
          const mode = btn.dataset.mode;
          const meta = opMeta[mode] || opMeta.fill_empty;
          B.modal({
            title: `Impact Preview — ${meta.title}`,
            icon: mode === 'fresh' ? 'refresh' : 'wand',
            size: 'lg',
            danger: meta.danger,
            submitText: `Confirm & Run ${meta.title}`,
            body: `
              <div class="owl-workflow-banner" id="ett-gen-owl-banner">
                <div id="ett-gen-owl-slot"></div>
                <div style="flex:1;min-width:0">
                  <strong id="ett-gen-owl-title" style="display:block;font-size:13px;color:#1e293b">Smart Owl Ready</strong>
                  <span id="ett-gen-owl-msg" class="muted" style="font-size:12px">Review impact details below, then confirm to run solver &amp; safety backup.</span>
                  <div class="owl-progress-track hidden" id="ett-gen-progress"><div class="owl-progress-bar" id="ett-gen-bar"></div></div>
                </div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
                <span class="badge indigo">Current Scheduled: ${s.total_scheduled || 0} / ${s.total_required || 0}</span>
                <span class="badge ${(s.missing_periods || 0) ? 'amber' : 'green'}">Missing Periods: ${s.missing_periods || 0}</span>
                <span class="badge ${(s.hard_conflict_count || 0) ? 'red' : 'green'}">Current Conflicts: ${s.hard_conflict_count || 0}</span>
              </div>
              <div class="card" style="padding:12px 14px;background:#f8fafc;border-color:#cbd5e1">
                <strong style="display:block;font-size:13px;margin-bottom:6px">What This Operation Will Do:</strong>
                <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.55;color:#334155">
                  ${meta.impact.map(line => `<li>${esc(line)}</li>`).join('')}
                </ul>
              </div>
            `,
            onOpen: mDlg => {
              const slot = $('#ett-gen-owl-slot', mDlg);
              mDlg._owl = window.SmartOwl ? window.SmartOwl.mount(slot, { size: 'sm', theme: 'light', state: 'guide', showBubble: false }) : null;
            },
            onSubmit: async dlg => {
              const owl = dlg?._owl;
              const banner = $('#ett-gen-owl-banner', dlg);
              const prog = $('#ett-gen-progress', dlg);
              const bar = $('#ett-gen-bar', dlg);
              const titleEl = $('#ett-gen-owl-title', dlg);
              const msgEl = $('#ett-gen-owl-msg', dlg);
              if (owl) owl.setState('thinking');
              if (prog) prog.classList.remove('hidden');
              if (bar) bar.classList.remove('is-complete');
              if (titleEl) titleEl.textContent = 'Smart Owl Thinking…';
              if (msgEl) msgEl.textContent = `Running '${meta.title}' and verifying constraints on the server…`;
              try {
                const res = await api('POST', '/api/erp/timetable/generate-controlled', { mode });
                if (bar) bar.classList.add('is-complete');
                if (res.valid) {
                  banner?.classList.add('is-success');
                  if (owl) owl.setState('success');
                  if (titleEl) titleEl.textContent = 'Schedule Verified & Updated!';
                  if (msgEl) msgEl.textContent = 'Zero hard conflicts detected. Snapshot saved.';
                } else {
                  banner?.classList.add('is-error');
                  if (owl) owl.setState('error');
                  if (titleEl) titleEl.textContent = 'Completed With Validation Notices';
                  if (msgEl) msgEl.textContent = 'Review any remaining missing periods or warnings in Health tab.';
                }
                if (window.PortalMotion?.isEnabled()) {
                  await new Promise(r => setTimeout(r, 750));
                }
                toast(`Operation '${meta.title}' completed (valid=${res.valid}).`, res.valid ? 'success' : 'warn');
                await renderHealthTab();
              } catch (ex) {
                banner?.classList.add('is-error');
                if (prog) prog.classList.add('hidden');
                if (owl) owl.setState('error');
                if (titleEl) titleEl.textContent = 'Operation Halted';
                if (msgEl) msgEl.textContent = ex.message || 'Unable to update timetable.';
                throw ex;
              }
            },
          });
        };
      });
    }

    async function renderReportsTab() {
      const rep = await api('GET', `/api/erp/timetable/reports?type=${encodeURIComponent(reportType)}`);
      const items = rep.items || [];
      let headHtml = '';
      let rowsHtml = '';

      if (reportType === 'room') {
        headHtml = '<tr><th>Room</th><th>Sections</th><th>Assigned Sections</th><th>Scheduled Periods</th><th>Status</th></tr>';
        rowsHtml = items.map(r => `
          <tr>
            <td><b>${esc(r.room_name)}</b></td>
            <td>${r.section_count}</td>
            <td style="font-size:12.5px">${esc(r.sections || '—')}</td>
            <td><b>${r.scheduled_periods}</b></td>
            <td><span class="badge ${r.has_clash ? 'red' : 'green'}">${r.has_clash ? 'Clash' : 'Clear'}</span></td>
          </tr>
        `).join('');
      } else if (reportType === 'stream') {
        headHtml = '<tr><th>Stream</th><th>Sections</th><th>Included Sections</th><th>Scheduled / Required</th><th>Completion</th></tr>';
        rowsHtml = items.map(r => `
          <tr>
            <td><b>${esc(r.stream_name)}</b></td>
            <td>${r.section_count}</td>
            <td style="font-size:12.5px">${esc(r.sections || '—')}</td>
            <td>${r.scheduled_periods} / ${r.required_periods}</td>
            <td><span class="badge indigo">${r.completion_pct}%</span></td>
          </tr>
        `).join('');
      } else {
        headHtml = '<tr><th>Subject</th><th>Code / Type</th><th>Sections</th><th>Teachers</th><th>Scheduled / Required</th><th>Completion</th></tr>';
        rowsHtml = items.map(r => `
          <tr>
            <td><b>${esc(r.subject_name)}</b></td>
            <td><code>${esc(r.code)}</code> <small class="muted">${esc(r.subject_type)}</small></td>
            <td>${r.section_count}</td>
            <td>${r.teacher_count}</td>
            <td>${r.scheduled_periods} / ${r.required_periods}</td>
            <td><span class="badge indigo">${r.completion_pct}%</span></td>
          </tr>
        `).join('');
      }

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;align-items:center">
            <label for="rep-type" style="font-weight:600;font-size:13px">Report Dimension:</label>
            <select id="rep-type" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
              <option value="room" ${reportType === 'room' ? 'selected' : ''}>Room-Wise Utilization &amp; Clash Report</option>
              <option value="stream" ${reportType === 'stream' ? 'selected' : ''}>Stream-Wise Timetable Report</option>
              <option value="subject" ${reportType === 'subject' ? 'selected' : ''}>Subject-Wise Coverage Report</option>
            </select>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="rep-xlsx">${ic('download')} Export Excel (.xlsx)</button>
        </div>
        <div class="table-wrap">
          <table class="tbl"><thead>${headHtml}</thead><tbody>${rowsHtml || '<tr><td colspan="6" class="muted">No data found.</td></tr>'}</tbody></table>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#rep-type', stage).onchange = e => { reportType = e.target.value; renderReportsTab(); };
      $('#rep-xlsx', stage).onclick = e => download(`/api/erp/timetable/reports/export?type=${encodeURIComponent(reportType)}`, e.currentTarget);
    }

    async function renderSubsTab() {
      const today = new Date().toISOString().slice(0, 10);
      const [secRes, subRes] = await Promise.all([api('GET', '/api/sections'), api('GET', '/api/erp/timetable/substitutions')]);
      const sections = secRes.items || [];
      const subs = subRes.items || [];

      stage.innerHTML = `
        ${canEdit ? `
          <div class="card" style="padding:14px;background:var(--bg);margin-bottom:14px">
            <h3 style="margin:0 0 8px;font-size:15px">Allocate Daily Substitute Teacher</h3>
            <div class="grid g-4" style="gap:10px;margin-bottom:10px">
              <div class="fg"><label for="sub-date">Date</label><input type="date" id="sub-date" value="${esc(today)}"></div>
              <div class="fg"><label for="sub-sec">Class &amp; Section</label>
                <select id="sub-sec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
              </div>
              <div class="fg"><label for="sub-per">Period (1–8)</label>
                <select id="sub-per">${[1,2,3,4,5,6,7,8].map(p => `<option value="${p}">Period ${p}</option>`).join('')}</select>
              </div>
              <div class="fg"><label for="sub-reason">Reason</label><input id="sub-reason" value="Teacher on leave"></div>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <button type="button" class="btn btn-primary btn-sm" id="sub-find">${ic('search')} Find Available Substitutes</button>
            </div>
            <div id="sub-cands" style="margin-top:12px"></div>
          </div>
        ` : ''}
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
          <h3 style="margin:0;font-size:15px">Substitute Allocation Ledger (${subs.length})</h3>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn btn-ghost btn-sm" id="sub-daily-rep">${ic('clipboard')} Daily Report Summary</button>
            <button type="button" class="btn btn-success btn-sm" id="sub-daily-xlsx">${ic('download')} Daily Report (.xlsx)</button>
          </div>
        </div>
        <div id="sub-rep-box" style="margin-bottom:12px"></div>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Date</th><th>Period</th><th>Section</th><th>Original Teacher</th><th>Substitute</th><th>Status</th>${canEdit ? '<th style="text-align:right">Action</th>' : ''}</tr></thead>
            <tbody>
              ${subs.length ? subs.map(s => `
                <tr>
                  <td><b>${esc(s.sub_date)}</b></td>
                  <td>P${s.period}</td>
                  <td>${esc(s.section_label)}</td>
                  <td>${esc(s.original_teacher_name)}</td>
                  <td><b>${esc(s.substitute_teacher_name)}</b><div class="muted" style="font-size:11.5px">${esc(s.reason)}</div></td>
                  <td><span class="badge ${s.status === 'APPROVED' ? 'green' : 'red'}">${esc(s.status)}</span></td>
                  ${canEdit ? `<td style="text-align:right">${s.status === 'APPROVED' ? `<button type="button" class="btn btn-danger btn-sm sub-can" data-id="${s.id}">Cancel</button>` : '—'}</td>` : ''}
                </tr>
              `).join('') : '<tr><td colspan="7" class="muted">No substitutions recorded yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      const findBtn = $('#sub-find', stage);
      if (findBtn) {
        findBtn.onclick = async () => {
          const sdate = $('#sub-date', stage).value;
          const sid = Number($('#sub-sec', stage).value);
          const per = Number($('#sub-per', stage).value);
          const dt = new Date(sdate + 'T00:00:00');
          const dayIdx = (dt.getDay() + 6) % 7;
          if (dayIdx === 6) { toast('Sunday has no regular school periods.', 'warn'); return; }
          try {
            const [sched, rec] = await Promise.all([
              api('GET', `/api/erp/timetable/unified?section_id=${sid}&day=${dayIdx}`),
              api('GET', `/api/erp/timetable/substitutes/recommend?section_id=${sid}&day_index=${dayIdx}&period=${per}&sub_date=${encodeURIComponent(sdate)}`),
            ]);
            const slot = (sched.items || []).find(x => x.period === per);
            const cands = rec.candidates || [];
            if (!slot) {
              $('#sub-cands', stage).innerHTML = `<div class="badge amber">No scheduled period found for this section on that day &amp; period.</div>`;
              return;
            }
            $('#sub-cands', stage).innerHTML = `
              <div style="margin-bottom:8px;font-size:13px">Scheduled Class: <b>${esc(slot.subject_name)}</b> by <b>${esc(slot.teacher_name)}</b></div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Candidate Teacher</th><th>Dept</th><th>Load Today</th><th>Rationale</th><th style="text-align:right">Assign</th></tr></thead>
                  <tbody>
                    ${cands.length ? cands.map(c => `
                      <tr>
                        <td><b>${esc(c.teacher_name)}</b></td>
                        <td>${esc(c.department)}</td>
                        <td>${c.day_load}</td>
                        <td style="font-size:12px">${esc(c.rationale)}</td>
                        <td style="text-align:right"><button type="button" class="btn btn-primary btn-sm sub-pick" data-tid="${c.teacher_id}">Allocate</button></td>
                      </tr>
                    `).join('') : '<tr><td colspan="5" class="muted">No active free substitutes available for this period.</td></tr>'}
                  </tbody>
                </table>
              </div>
            `;
            $$('.sub-pick', stage).forEach(pb => {
              pb.onclick = async () => {
                try {
                  await api('POST', '/api/erp/timetable/substitutions', {
                    sub_date: sdate,
                    day_index: dayIdx,
                    period: per,
                    section_id: sid,
                    subject_id: slot.subject_id,
                    original_teacher_id: slot.teacher_id,
                    substitute_teacher_id: Number(pb.dataset.tid),
                    reason: $('#sub-reason', stage).value.trim(),
                  });
                  toast('Substitute allocated and teachers notified.', 'success');
                  window.SmartOwl?.flashFeedback({ state: 'success', title: 'Substitute Assigned', message: 'Teacher substitution saved and alert dispatched.' });
                  await renderSubsTab();
                  window.ErpUiKit?.animateRowHighlight('tbody tr:first-child', stage);
                } catch (ex) {
                  toast(ex.message, 'error');
                }
              };
            });
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      }

      $$('.sub-can', stage).forEach(cb => {
        cb.onclick = async () => {
          const ok = await B.confirmBox('Cancel Substitution', 'Cancel this approved daily substitute teacher allocation and notify affected teachers?', 'Cancel Substitution', 'alert');
          if (!ok) return;
          try {
            await api('POST', `/api/erp/timetable/substitutions/${cb.dataset.id}/cancel`, {});
            toast('Substitution cancelled.', 'info');
            await renderSubsTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      });

      const repBtn = $('#sub-daily-rep', stage);
      if (repBtn) {
        repBtn.onclick = async () => {
          const dVal = ($('#sub-date', stage)?.value || new Date().toISOString().slice(0, 10)).trim();
          const rep = await api('GET', `/api/erp/timetable/substitutions/report?sub_date=${encodeURIComponent(dVal)}`);
          $('#sub-rep-box', stage).innerHTML = `
            <div class="card" style="padding:12px 14px;background:#f8fafc;border:1px solid #cbd5e1">
              <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
                <div><b>Daily Substitution Summary — ${esc(rep.sub_date)}</b> <span class="badge green">Master Timetable Preserved</span></div>
                <span class="muted" style="font-size:12px">${esc(rep.academic_session)}</span>
              </div>
              <div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:8px;font-size:13px">
                <span>Active Substitutions: <b>${rep.approved_count}</b></span>
                <span>Absent Teachers Covered: <b>${rep.absent_teachers_count}</b></span>
                <span>Covering Teachers: <b>${rep.covering_teachers_count}</b></span>
                <span>Cancelled: <b>${rep.cancelled_count}</b></span>
              </div>
            </div>
          `;
        };
      }
      const repXlsxBtn = $('#sub-daily-xlsx', stage);
      if (repXlsxBtn) {
        repXlsxBtn.onclick = () => {
          const dVal = ($('#sub-date', stage)?.value || new Date().toISOString().slice(0, 10)).trim();
          download(`/api/erp/timetable/substitutions/report/export?sub_date=${encodeURIComponent(dVal)}`, repXlsxBtn);
        };
      }
    }

    async function renderBalanceTab() {
      const res = await api('GET', '/api/erp/timetable/balancing-suggestions');
      const bm = res.before_metrics || {};
      const am = res.after_metrics || {};
      const imbal = res.imbalanced_teachers || [];
      const sugs = res.suggestions || [];

      stage.innerHTML = `
        ${B.renderAlert('info', 'Non-Destructive Smart Workload Balancing:', 'Analyzes consecutive-period streaks (≥4), same-day subject repeats, and heavy daily peaks without altering any saved or published schedule. Applying selected swaps creates a fresh DRAFT revision for Principal approval.')}
        <div class="grid g-3" style="margin-bottom:14px">
          <div class="stat"><div class="stat-ic">${ic('chart')}</div><div style="min-width:0;flex:1"><span>Quality Score (Before &rarr; After)</span><b style="font-size:21px;margin:2px 0">${bm.quality_score ?? 100} &rarr; ${am.quality_score ?? 100}</b><div class="muted" style="font-size:12px">Weekly range: ${bm.min_periods ?? 0}&ndash;${bm.max_periods ?? 0} (&sigma;=${bm.std_dev ?? 0})</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('clock')}</div><div style="min-width:0;flex:1"><span>Long Streaks &ge;4 (Before &rarr; After)</span><b style="font-size:21px;margin:2px 0">${bm.long_streaks_count ?? 0} &rarr; ${am.long_streaks_count ?? 0}</b><div class="muted" style="font-size:12px">Same-day repeats: ${bm.same_day_repeats_count ?? 0} &rarr; ${am.same_day_repeats_count ?? 0}</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('users')}</div><div style="min-width:0;flex:1"><span>Imbalanced Faculty &amp; Swaps</span><b style="font-size:21px;margin:2px 0">${bm.imbalanced_teachers_count ?? 0} &rarr; ${am.imbalanced_teachers_count ?? 0}</b><div class="muted" style="font-size:12px">${sugs.length} conflict-free swap proposal(s)</div></div></div>
        </div>
        ${imbal.length ? `
          <h3 style="margin:0 0 8px;font-size:14.5px">Teachers With Detected Workload Imbalance (${imbal.length})</h3>
          <div class="table-wrap" style="margin-bottom:16px">
            <table class="tbl">
              <thead><tr><th>Teacher</th><th>Department</th><th>Weekly Load</th><th>Peak / Mon–Fri Spread</th><th>Findings</th></tr></thead>
              <tbody>
                ${imbal.map(t => `
                  <tr>
                    <td><b>${esc(t.teacher_name)}</b></td>
                    <td>${esc(t.department || '-')}</td>
                    <td>${t.actual_weekly_periods} periods</td>
                    <td>Peak ${t.max_daily} / Spread ${t.spread}</td>
                    <td style="font-size:12px">${esc(t.reason || '-')}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        ` : '<div class="badge green" style="margin-bottom:14px">No significant Mon–Fri spread or daily peak imbalances detected.</div>'}

        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px">
          <h3 style="margin:0;font-size:14.5px">Recommended Period Swap Proposals (${sugs.length})</h3>
          ${canEdit && sugs.length ? `<button type="button" class="btn btn-primary btn-sm" id="bal-apply">${ic('check')} Apply Selected to New Draft Revision</button>` : ''}
        </div>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr>${canEdit ? '<th>Pick</th>' : ''}<th>Section &amp; Schedule</th><th>Before &rarr; After Move</th><th>Expected Improvement</th></tr></thead>
            <tbody>
              ${sugs.length ? sugs.map((sg, idx) => `
                <tr>
                  ${canEdit ? `<td><input type="checkbox" class="bal-chk" data-idx="${idx}" checked aria-label="Select suggestion ${idx + 1}"></td>` : ''}
                  <td><b>${esc(sg.section_label)}</b><div class="muted" style="font-size:12px">${esc(sg.day_from_name || '')} P${sg.period_from} &harr; ${esc(sg.day_to_name || '')} P${sg.period_to}</div></td>
                  <td style="font-size:12.5px">
                    <div><b>Before:</b> ${esc(sg.before_after_note || '')}</div>
                    <div class="muted">Swap ${esc(sg.move_from?.teacher || '')} (${esc(sg.move_from?.subject || '')}) &harr; ${esc(sg.move_to?.teacher || '')} (${esc(sg.move_to?.subject || '')})</div>
                  </td>
                  <td style="font-size:12.5px">${esc(sg.reason || '')}</td>
                </tr>
              `).join('') : '<tr><td colspan="4" class="muted">No conflict-free improving period swaps needed right now.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      const applyBtn = $('#bal-apply', stage);
      if (applyBtn) {
        applyBtn.onclick = async () => {
          const picked = $$('.bal-chk', stage).filter(c => c.checked).map(c => sugs[Number(c.dataset.idx)]).filter(Boolean);
          if (!picked.length) { toast('Select at least one balancing suggestion.', 'warn'); return; }
          const ok = await B.confirmBox(
            'Create Draft Revision From Balancing Suggestions?',
            `Apply ${picked.length} selected swap(s) into a brand-new DRAFT revision? Published versions remain unchanged and fresh Principal approval will be required.`,
            'Create Balanced Draft',
            'primary'
          );
          if (!ok) return;
          applyBtn.disabled = true;
          try {
            const out = await api('POST', '/api/erp/timetable/balancing-suggestions/apply', {
              swaps: picked,
              name: `Balanced Draft (${picked.length} swaps)`,
            });
            toast(`Created ${out.version?.name || 'Draft'} (${out.swaps_applied} swaps applied). Submit it in Timetable Approval.`, 'success', 4800);
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Balanced Draft Created', message: `${out.swaps_applied} swap(s) saved in new draft.` });
            await renderBalanceTab();
          } catch (ex) {
            toast(ex.message || 'Could not apply balancing suggestions.', 'error');
          } finally {
            applyBtn.disabled = false;
          }
        };
      }
    }

    async function renderAnalyticsTab() {
      const data = await api('GET', '/api/erp/timetable/analytics');
      const fr = data.freeze_status || {};
      const tw = data.teacher_workload || {};
      const val = data.validation || {};
      const ds = data.daily_substitutions || {};
      const changes = data.recent_changes || [];
      const topLoad = tw.top_teachers || [];

      stage.innerHTML = `
        <div class="grid g-3" style="margin-bottom:14px">
          <div class="stat"><div class="stat-ic">${ic('clipboard')}</div><div style="min-width:0;flex:1"><span>Pending Approvals</span><b style="font-size:21px;margin:2px 0">${data.pending_approvals ?? 0}</b><div class="muted" style="font-size:12px">Total tracked versions: ${data.total_versions ?? 0}</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('check')}</div><div style="min-width:0;flex:1"><span>Published Versions</span><b style="font-size:21px;margin:2px 0">${data.published_versions_count ?? 0} Active</b><div class="muted" style="font-size:12px">${data.published_version ? esc(data.published_version.name) : 'None published yet'}</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('lock')}</div><div style="min-width:0;flex:1"><span>Freeze Status</span><b style="font-size:21px;margin:2px 0">${fr.is_frozen ? 'FROZEN' : 'UNFROZEN'}</b><div class="muted" style="font-size:12px">${fr.frozen_by ? `By ${esc(fr.frozen_by)}` : 'No active master freeze'}</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('shield')}</div><div style="min-width:0;flex:1"><span>Validation Status</span><b style="font-size:21px;margin:2px 0">${val.critical_conflicts ?? 0} Err / ${val.warnings ?? 0} Warn</b><div class="muted" style="font-size:12px">${val.missing_periods ?? 0} missing &middot; ${val.excess_periods ?? 0} excess &middot; ${val.room_conflicts ?? 0} room</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('users')}</div><div style="min-width:0;flex:1"><span>Workload Range &amp; Spread</span><b style="font-size:21px;margin:2px 0">${tw.min_periods ?? 0}&ndash;${tw.max_periods ?? 0} / wk</b><div class="muted" style="font-size:12px">${tw.imbalance_count ?? 0} imbalanced &middot; ${tw.overloaded_count ?? 0} overloaded &middot; Avg ${tw.avg_periods ?? 0}</div></div></div>
          <div class="stat"><div class="stat-ic">${ic('calendar')}</div><div style="min-width:0;flex:1"><span>Daily Substitutions</span><b style="font-size:21px;margin:2px 0">${ds.today_count ?? 0} Today</b><div class="muted" style="font-size:12px">${ds.total_approved ?? 0} active total (${esc(ds.today_date || '')})</div></div></div>
        </div>
        <div class="grid g-2">
          <div class="card" style="margin:0">
            <h3 style="margin:0 0 8px;font-size:15px">Live Reconciled Teacher Workload (${tw.teacher_count ?? 0} Teachers)</h3>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Teacher</th><th>Actual/Wk</th><th>Coverage</th><th>Combined</th><th>Peak/Day</th></tr></thead>
                <tbody>
                  ${topLoad.length ? topLoad.map(t => `
                    <tr>
                      <td><b>${esc(t.name)}</b></td>
                      <td>${t.actual_weekly_periods} / ${t.max_weekly_periods ?? 30}</td>
                      <td>${t.section_coverage}</td>
                      <td>${t.combined_periods}</td>
                      <td>${t.max_daily ?? 0}</td>
                    </tr>
                  `).join('') : '<tr><td colspan="5" class="muted">No scheduled teacher records.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
          <div class="card" style="margin:0">
            <h3 style="margin:0 0 8px;font-size:15px">Recent Timetable &amp; Approval Changes</h3>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Summary / Remarks</th></tr></thead>
                <tbody>
                  ${changes.length ? changes.map(c => `
                    <tr>
                      <td style="font-size:11.5px">${esc(String(c.created_at || '').slice(0, 16))}</td>
                      <td><b>${esc(c.actor_username || '-')}</b></td>
                      <td><span class="badge indigo">${esc(c.action || '')}</span></td>
                      <td style="font-size:12px">${esc(c.version_name ? `${c.version_name}: ` : '')}${esc(c.remarks || `${c.from_state || ''} -> ${c.to_state || ''}`)}</td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">No recent timetable change events logged.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);
    }

    async function renderNotifsTab() {
      const res = await api('GET', '/api/erp/timetable/notifications');
      const items = res.items || [];
      stage.innerHTML = `
        <h3 style="margin:0 0 10px;font-size:15px">Timetable &amp; Substitution Notifications (${items.length})</h3>
        <div class="list">
          ${items.length ? items.map(n => `
            <div class="list-item" style="${n.is_read ? 'opacity:.72' : ''}">
              <div style="flex:1">
                <div><span class="badge ${n.category === 'SUBSTITUTION' ? 'amber' : 'indigo'}">${esc(n.category)}</span> <b>${esc(n.title)}</b></div>
                <div style="font-size:13px;margin-top:4px">${esc(n.message)}</div>
                <small class="muted">${esc(n.created_at)}${n.teacher_name ? ' · To: ' + esc(n.teacher_name) : ''}</small>
              </div>
              ${!n.is_read ? `<button type="button" class="btn btn-ghost btn-sm n-read" data-id="${n.id}">Mark Read</button>` : '<span class="badge green">Read</span>'}
            </div>
          `).join('') : '<div class="empty"><p>No timetable notifications yet.</p></div>'}
        </div>
      `;
      $$('.n-read', stage).forEach(b => {
        b.onclick = async () => {
          await api('POST', `/api/erp/timetable/notifications/${b.dataset.id}/read`, {});
          await renderNotifsTab();
        };
      });
    }

    $$('#ett-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await renderTab();
  }

  window.renderErpTimetableHub = renderErpTimetableHub;
})();
