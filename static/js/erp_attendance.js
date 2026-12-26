/* Fuleswari EduPortal — Phase 4 Attendance & Leave UI (Modules E & F) */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  async function renderErpAttendancePage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, esc, ic, can, getUser } = B;
    const user = getUser();
    const isTeacher = user?.role === 'teacher';
    const isAuditor = user?.role === 'auditor';
    const canMarkStudent = can(['super_admin', 'principal', 'academic', 'office', 'teacher']);
    const canMarkStaff = can(['super_admin', 'principal', 'academic', 'office']);
    const canReviewLeave = can(['super_admin', 'principal', 'academic']);

    const meta = await api('GET', '/api/erp/attendance/sections');
    const sections = meta.sections || [];
    const sessions = meta.sessions || [];
    const activeSess = meta.active_session || sessions[0];

    const today = new Date().toISOString().slice(0, 10);
    const curMonth = today.slice(0, 7);

    let activeTab = 'stu_daily';
    let selSessId = activeSess ? String(activeSess.id) : '';
    let selSecId = sections[0] ? String(sections[0].id) : '';
    let selDate = today;
    let selMonth = curMonth;

    const tabs = [
      { id: 'stu_daily', label: 'Student Daily Attendance', icon: 'check' },
      { id: 'stu_monthly', label: 'Monthly Register & Alerts', icon: 'calendar' },
    ];
    if (!isTeacher) {
      tabs.push({ id: 'stf_daily', label: 'Staff Attendance', icon: 'users' });
    }
    tabs.push({ id: 'leaves', label: 'Leave & Substitute Alerts', icon: 'clock' });

    el.innerHTML = `
      <div class="card">
        <div class="erp-tabs" id="att-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" role="tab" aria-selected="${t.id === activeTab ? 'true' : 'false'}" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="att-stage" style="margin-top:16px"></div>
      </div>
    `;
    const stage = $('#att-stage', el);

    async function renderTab() {
      $$('#att-tabs .erp-tab', el).forEach(b => {
        const isAct = b.dataset.tab === activeTab;
        b.classList.toggle('active', isAct);
        b.setAttribute('aria-selected', String(isAct));
      });
      stage.innerHTML = B.ui?.skeletonCards(3) || '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'stu_daily') await renderStudentDailyTab();
        else if (activeTab === 'stu_monthly') await renderStudentMonthlyTab();
        else if (activeTab === 'stf_daily') await renderStaffDailyTab();
        else await renderLeavesTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    async function renderStudentDailyTab() {
      if (!sections.length) {
        stage.innerHTML = `<div class="empty">${ic('info')}<h3>No Authorized Sections</h3><p>No class/section is currently assigned to your account.</p></div>`;
        return;
      }
      const res = await api(
        'GET',
        `/api/erp/attendance/students/daily?section_id=${encodeURIComponent(selSecId)}&date=${encodeURIComponent(selDate)}&session_id=${encodeURIComponent(selSessId)}`,
      );
      const items = res.items || [];
      const sum = res.summary || {};
      const hasMarked = items.some(x => !!x.att_status);

      stage.innerHTML = `
        <div class="grid g-4" style="margin-bottom:14px">
          <div class="stat"><div class="stat-top"><span>Enrolled Active</span>${ic('users')}</div><b>${sum.total || 0}</b><small>Unmarked: ${sum.unmarked || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>Present / Late</span>${ic('check')}</div><b>${(sum.PRESENT || 0) + (sum.LATE || 0)}</b><small>Late: ${sum.LATE || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>Absent</span>${ic('alert')}</div><b>${sum.ABSENT || 0}</b><small>On Leave/Excused: ${(sum.ON_LEAVE || 0) + (sum.EXCUSED || 0)}</small></div>
          <div class="stat"><div class="stat-top"><span>Section &amp; Date</span>${ic('calendar')}</div><b style="font-size:15px">${esc(res.section_label)}</b><small>${esc(selDate)}</small></div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
            <div class="fg" style="margin:0"><label>Section</label>
              <select id="sd-sec">${sections.map(s => `<option value="${s.id}" ${String(s.id) === selSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg" style="margin:0"><label>Date</label><input type="date" id="sd-date" value="${esc(selDate)}"></div>
            <button type="button" class="btn btn-primary btn-sm" id="sd-load">${ic('search')} Load Register</button>
          </div>
          ${canMarkStudent && items.length ? `
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-ghost btn-sm" id="sd-all-p">${ic('check')} Mark All Present</button>
              <button type="button" class="btn btn-primary btn-sm" id="sd-save">${ic('check')} Save Attendance</button>
            </div>
          ` : ''}
        </div>

        ${canMarkStudent && hasMarked ? `
          <div class="fg" style="margin-bottom:12px">
            <label>Correction Reason (required only if changing an already marked student status)</label>
            <input id="sd-reason" placeholder="e.g. Student arrived late after morning assembly">
          </div>
        ` : ''}

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Roll</th><th>Student</th><th>Status</th><th>Remarks</th><th>Audit</th></tr></thead>
            <tbody>
              ${items.length ? items.map(s => {
                const cur = s.att_status || 'PRESENT';
                return `
                  <tr data-eid="${s.enrolment_id}">
                    <td><b>${esc(s.roll_no)}</b></td>
                    <td><strong>${esc(s.full_name)}</strong><div class="muted" style="font-size:11.5px">${esc(s.student_uid)}${s.att_status ? '' : ' · <i>Unmarked (default Present)</i>'}</div></td>
                    <td>
                      <select class="att-st-sel" ${canMarkStudent ? '' : 'disabled'} style="padding:6px 8px;border:1px solid var(--line);border-radius:8px">
                        ${['PRESENT', 'ABSENT', 'LATE', 'ON_LEAVE', 'EXCUSED'].map(st => `<option value="${st}" ${cur === st ? 'selected' : ''}>${st}</option>`).join('')}
                      </select>
                    </td>
                    <td><input class="att-rem-inp" value="${esc(s.remarks || '')}" ${canMarkStudent ? '' : 'disabled'} placeholder="Optional note" style="padding:6px 8px;border:1px solid var(--line);border-radius:8px;width:100%"></td>
                    <td style="font-size:12px">${s.correction_count ? `<span class="badge amber">${s.correction_count} edit(s)</span>` : s.updated_by ? `<span class="muted">${esc(s.updated_by)}</span>` : '—'}</td>
                  </tr>
                `;
              }).join('') : '<tr><td colspan="5" class="muted">No active enrolled students found in this section.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      $('#sd-load', stage).onclick = () => {
        selSecId = $('#sd-sec', stage).value;
        selDate = $('#sd-date', stage).value;
        renderStudentDailyTab();
      };
      const allP = $('#sd-all-p', stage);
      if (allP) {
        allP.onclick = () => $$('.att-st-sel', stage).forEach(s => { s.value = 'PRESENT'; });
      }
      const saveBtn = $('#sd-save', stage);
      if (saveBtn) {
        saveBtn.onclick = async () => {
          const rows = $$('tbody tr[data-eid]', stage);
          const records = rows.map(tr => ({
            enrolment_id: Number(tr.dataset.eid),
            status: $('.att-st-sel', tr).value,
            remarks: $('.att-rem-inp', tr).value.trim(),
          }));
          const correction_reason = ($('#sd-reason', stage)?.value || '').trim();
          saveBtn.disabled = true;
          try {
            const out = await api('POST', '/api/erp/attendance/students/daily', {
              session_id: selSessId ? Number(selSessId) : undefined,
              section_id: Number(selSecId),
              att_date: selDate,
              records,
              correction_reason,
            });
            toast(`Saved attendance (${out.inserted} new, ${out.updated} updated, ${out.corrections} audited correction(s)).`, 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Attendance Saved', message: `${out.inserted} new · ${out.updated} updated` });
            await renderStudentDailyTab();
          } catch (ex) {
            toast(ex.message, 'error');
            saveBtn.disabled = false;
          }
        };
      }
    }

    async function renderStudentMonthlyTab() {
      if (!sections.length) {
        stage.innerHTML = `<div class="empty"><p>No authorized sections.</p></div>`;
        return;
      }
      const [reg, corr] = await Promise.all([
        api('GET', `/api/erp/attendance/students/monthly?section_id=${encodeURIComponent(selSecId)}&month=${encodeURIComponent(selMonth)}&session_id=${encodeURIComponent(selSessId)}`),
        isTeacher ? Promise.resolve({ items: [] }) : api('GET', `/api/erp/attendance/students/corrections?section_id=${encodeURIComponent(selSecId)}&month=${encodeURIComponent(selMonth)}`),
      ]);
      const sum = reg.summary || {};
      const alerts = reg.alerts || [];
      const students = reg.students || [];
      const corrections = corr.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:14px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
            <div class="fg" style="margin:0"><label>Section</label>
              <select id="sm-sec">${sections.map(s => `<option value="${s.id}" ${String(s.id) === selSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg" style="margin:0"><label>Month</label><input type="month" id="sm-month" value="${esc(selMonth)}"></div>
            <button type="button" class="btn btn-primary btn-sm" id="sm-load">${ic('search')} View Register</button>
          </div>
          ${!isTeacher ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-exp">${ic('download')} Export Monthly Register (.xlsx)</button>` : ''}
        </div>

        <div class="grid g-4" style="margin-bottom:14px">
          <div class="stat"><div class="stat-top"><span>Students in Register</span>${ic('users')}</div><b>${sum.total_students || 0}</b><small>Includes promoted/transferred with records</small></div>
          <div class="stat"><div class="stat-top"><span>Days Marked</span>${ic('calendar')}</div><b>${sum.working_days_marked || 0}</b><small>${esc(reg.month)}</small></div>
          <div class="stat"><div class="stat-top"><span>Average Attendance</span>${ic('chart')}</div><b>${sum.average_attendance_pct || 0}%</b><small>${esc(reg.section_label)}</small></div>
          <div class="stat"><div class="stat-top"><span>Long-Absence Alerts</span>${ic('alert')}</div><b>${sum.alert_count || 0}</b><small>3+ consecutive or &lt;75%</small></div>
        </div>

        ${alerts.length ? `
          <div class="card" style="padding:12px;background:#fef2f2;border-color:#fecaca;margin-bottom:14px">
            <b style="color:#991b1b">Long-Absence &amp; Low-Attendance Alerts (${alerts.length}):</b>
            <ul style="margin:6px 0 0 18px;font-size:13px">
              ${alerts.map(a => `<li><b>${esc(a.full_name)}</b> (Roll ${esc(a.roll_no)}, ${esc(a.student_uid)}): ${esc(a.reason)}</li>`).join('')}
            </ul>
          </div>
        ` : ''}

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Roll</th><th>Student</th><th>Enrolment</th><th>Marked</th><th>Present</th><th>Absent</th><th>%</th><th>Max Streak</th></tr></thead>
            <tbody>
              ${students.length ? students.map(s => `
                <tr>
                  <td><b>${esc(s.roll_no)}</b></td>
                  <td><strong>${esc(s.full_name)}</strong> <small class="muted">${esc(s.student_uid)}</small></td>
                  <td><span class="badge ${s.enrolment_status === 'ACTIVE' ? 'green' : 'indigo'}">${esc(s.enrolment_status)}</span></td>
                  <td>${s.days_marked}</td>
                  <td>${s.present_days}</td>
                  <td>${s.absent_days}</td>
                  <td><span class="badge ${s.long_absence_alert ? 'red' : 'green'}">${s.attendance_pct}%</span></td>
                  <td>${s.max_consecutive_absences}</td>
                </tr>
              `).join('') : '<tr><td colspan="8" class="muted">No students found.</td></tr>'}
            </tbody>
          </table>
        </div>

        ${corrections.length ? `
          <h3 style="margin:16px 0 8px;font-size:15px">Audited Attendance Corrections (${corrections.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Date</th><th>Student</th><th>Change</th><th>Reason</th><th>Corrected By</th></tr></thead>
              <tbody>
                ${corrections.map(c => `
                  <tr>
                    <td>${esc(c.att_date)}</td>
                    <td><b>${esc(c.full_name)}</b> (Roll ${esc(c.roll_no)})</td>
                    <td><span class="badge">${esc(c.old_status)}</span> → <span class="badge indigo">${esc(c.new_status)}</span></td>
                    <td style="font-size:12.5px">${esc(c.reason)}</td>
                    <td>${esc(c.corrected_by)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        ` : ''}
      `;
      window.hydrateIcons(stage);
      $('#sm-load', stage).onclick = () => {
        selSecId = $('#sm-sec', stage).value;
        selMonth = $('#sm-month', stage).value;
        renderStudentMonthlyTab();
      };
      const expBtn = $('#sm-exp', stage);
      if (expBtn) {
        expBtn.onclick = e => download(
          `/api/erp/attendance/students/monthly/export?section_id=${encodeURIComponent(selSecId)}&month=${encodeURIComponent(selMonth)}&session_id=${encodeURIComponent(selSessId)}`,
          e.currentTarget,
        );
      }
    }

    async function renderStaffDailyTab() {
      const [daily, monthly] = await Promise.all([
        api('GET', `/api/erp/attendance/staff/daily?date=${encodeURIComponent(selDate)}`),
        api('GET', `/api/erp/attendance/staff/monthly?month=${encodeURIComponent(selMonth)}`),
      ]);
      const items = daily.items || [];
      const sum = daily.summary || {};

      stage.innerHTML = `
        <div class="grid g-4" style="margin-bottom:14px">
          <div class="stat"><div class="stat-top"><span>Total Active Staff</span>${ic('users')}</div><b>${sum.total || 0}</b><small>Unmarked: ${sum.unmarked || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>Present / On Duty</span>${ic('check')}</div><b>${(sum.PRESENT || 0) + (sum.ON_DUTY || 0)}</b><small>Half Day: ${sum.HALF_DAY || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>On Leave</span>${ic('clock')}</div><b>${sum.ON_LEAVE || 0}</b><small>Absent: ${sum.ABSENT || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>Monthly Export</span>${ic('download')}</div><b>${esc(selMonth)}</b><small>${(monthly.items || []).length} staff</small></div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap">
            <div class="fg" style="margin:0"><label>Date</label><input type="date" id="stf-att-date" value="${esc(selDate)}"></div>
            <button type="button" class="btn btn-primary btn-sm" id="stf-att-load">${ic('search')} Load</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${!isAuditor ? `<button type="button" class="btn btn-ghost btn-sm" id="stf-att-exp">${ic('download')} Monthly Excel</button>` : ''}
            ${canMarkStaff ? `<button type="button" class="btn btn-primary btn-sm" id="stf-att-save">${ic('check')} Save Staff Attendance</button>` : ''}
          </div>
        </div>

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Emp Code</th><th>Staff Name</th><th>Category</th><th>Status</th><th>Remarks</th></tr></thead>
            <tbody>
              ${items.map(s => {
                const cur = s.att_status || (s.approved_leave_label ? 'ON_LEAVE' : 'PRESENT');
                return `
                  <tr data-sid="${s.staff_id}">
                    <td><code>${esc(s.employee_code)}</code></td>
                    <td><strong>${esc(s.full_name)}</strong>${s.approved_leave_label ? `<div class="muted" style="font-size:11.5px">Leave: ${esc(s.approved_leave_label)}</div>` : ''}</td>
                    <td><span class="badge">${esc(s.staff_category)}</span></td>
                    <td>
                      <select class="stf-att-sel" ${canMarkStaff ? '' : 'disabled'} style="padding:6px 8px;border:1px solid var(--line);border-radius:8px">
                        ${['PRESENT', 'ABSENT', 'HALF_DAY', 'ON_LEAVE', 'ON_DUTY'].map(st => `<option value="${st}" ${cur === st ? 'selected' : ''}>${st}</option>`).join('')}
                      </select>
                    </td>
                    <td><input class="stf-att-rem" value="${esc(s.remarks || '')}" ${canMarkStaff ? '' : 'disabled'} style="padding:6px 8px;border:1px solid var(--line);border-radius:8px;width:100%"></td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#stf-att-load', stage).onclick = () => { selDate = $('#stf-att-date', stage).value; selMonth = selDate.slice(0, 7); renderStaffDailyTab(); };
      const expBtn = $('#stf-att-exp', stage);
      if (expBtn) expBtn.onclick = e => download(`/api/erp/attendance/staff/monthly/export?month=${encodeURIComponent(selMonth)}`, e.currentTarget);
      const svBtn = $('#stf-att-save', stage);
      if (svBtn) {
        svBtn.onclick = async () => {
          const records = $$('tbody tr[data-sid]', stage).map(tr => ({
            staff_id: Number(tr.dataset.sid),
            status: $('.stf-att-sel', tr).value,
            remarks: $('.stf-att-rem', tr).value.trim(),
          }));
          svBtn.disabled = true;
          try {
            await api('POST', '/api/erp/attendance/staff/daily', { att_date: selDate, records });
            toast('Staff attendance saved.', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Staff Attendance Saved', message: `Recorded for ${selDate}` });
            await renderStaffDailyTab();
          } catch (ex) {
            toast(ex.message, 'error');
            svBtn.disabled = false;
          }
        };
      }
    }

    async function renderLeavesTab() {
      const reqs = [api('GET', '/api/erp/leaves')];
      if (!isTeacher) {
        reqs.push(api('GET', `/api/erp/attendance/substitute-alerts?date=${encodeURIComponent(selDate)}`));
        reqs.push(api('GET', '/api/erp/staff?service_status=ACTIVE'));
      }
      const [lvRes, alertsRes, staffRes] = await Promise.all(reqs);
      const leaves = lvRes.items || [];
      const alerts = alertsRes?.items || [];
      const staffList = staffRes?.items || [];

      stage.innerHTML = `
        ${!isAuditor ? `
          <div class="card" style="padding:14px;background:var(--bg);margin-bottom:14px">
            <h3 style="margin:0 0 8px;font-size:15px">Apply for Staff Leave</h3>
            <div class="grid g-4" style="gap:10px;margin-bottom:10px">
              ${!isTeacher ? `
                <div class="fg"><label>Staff Member</label>
                  <select id="lv-staff">${staffList.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select>
                </div>
              ` : ''}
              <div class="fg"><label>Leave Type</label>
                <select id="lv-type"><option value="CASUAL">CASUAL</option><option value="MEDICAL">MEDICAL</option><option value="EARNED">EARNED</option><option value="DUTY">DUTY</option><option value="OTHER">OTHER</option></select>
              </div>
              <div class="fg"><label>Start Date</label><input type="date" id="lv-sd" value="${esc(selDate)}"></div>
              <div class="fg"><label>End Date</label><input type="date" id="lv-ed" value="${esc(selDate)}"></div>
            </div>
            <div style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">
              <div class="fg" style="flex:1;min-width:220px;margin:0"><label>Reason <span class="req">*</span></label><input id="lv-reason" placeholder="Reason for leave"></div>
              <button type="button" class="btn btn-primary btn-sm" id="lv-submit">${ic('check')} Submit Application</button>
            </div>
          </div>
        ` : ''}

        ${!isTeacher ? `
          <div class="card" style="padding:12px;margin-bottom:14px;border-color:${alertsRes?.uncovered_count ? '#fde68a' : 'var(--line)'};background:${alertsRes?.uncovered_count ? '#fffbeb' : 'var(--card)'}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px">
              <div>
                <h3 style="margin:0;font-size:15px">Substitute-Teacher Requirement Alerts (${esc(selDate)})</h3>
                <small class="muted">Uncovered periods on approved leave / absent teachers: <b>${alertsRes?.uncovered_count || 0}</b></small>
              </div>
              <a href="#/erp-timetable" class="btn btn-ghost btn-sm">${ic('wand')} Open Timetable Substitutions</a>
            </div>
            ${alerts.length ? `
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Period</th><th>Section</th><th>Subject</th><th>Absent Teacher</th><th>Coverage</th></tr></thead>
                  <tbody>
                    ${alerts.map(a => `
                      <tr>
                        <td><b>P${a.period}</b></td>
                        <td>${esc(a.section_label)}</td>
                        <td>${esc(a.subject_name)}</td>
                        <td>${esc(a.teacher_name)}</td>
                        <td>${a.covered ? `<span class="badge green">Covered: ${esc(a.substitute_teacher_name)}</span>` : '<span class="badge red">Needs Substitute</span>'}</td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
            ` : '<div class="muted" style="font-size:12.5px">No uncovered classes triggered by staff leave/absence on this date.</div>'}
          </div>
        ` : ''}

        <h3 style="margin:0 0 8px;font-size:15px">Leave Applications (${leaves.length})</h3>
        <div class="table-wrap">
          <table class="tbl erp-table-sticky">
            <thead><tr><th>Staff</th><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th>${canReviewLeave ? '<th style="text-align:right">Decision</th>' : ''}</tr></thead>
            <tbody>
              ${leaves.length ? leaves.map(l => `
                <tr>
                  <td><b>${esc(l.full_name)}</b><div class="muted" style="font-size:11.5px">${esc(l.employee_code)}</div></td>
                  <td><span class="badge">${esc(l.leave_type)}</span></td>
                  <td style="font-size:12.5px">${esc(l.start_date)} → ${esc(l.end_date)} (${l.days_count}d)</td>
                  <td style="font-size:12.5px">${esc(l.reason)}</td>
                  <td><span class="badge ${l.status === 'APPROVED' ? 'green' : l.status === 'PENDING' ? 'amber' : 'red'}">${esc(l.status)}</span>${l.substitute_alert_count ? `<div class="muted" style="font-size:11px">${l.substitute_alert_count} sub alert(s)</div>` : ''}</td>
                  ${canReviewLeave ? `<td style="text-align:right;white-space:nowrap">${l.status === 'PENDING' ? `<button type="button" class="btn btn-primary btn-sm lv-dec" data-id="${l.id}" data-dec="APPROVED">Approve</button> <button type="button" class="btn btn-danger btn-sm lv-dec" data-id="${l.id}" data-dec="REJECTED">Reject</button>` : `<span class="muted">${esc(l.reviewed_by || '—')}</span>`}</td>` : ''}
                </tr>
              `).join('') : `<tr><td colspan="6">${B.renderEmpty({ icon: 'clock', title: 'No Leave Applications', text: 'No staff leave requests recorded yet.' })}</td></tr>`}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      const subBtn = $('#lv-submit', stage);
      if (subBtn) {
        subBtn.onclick = async () => {
          subBtn.disabled = true;
          try {
            await api('POST', '/api/erp/leaves', {
              staff_id: !isTeacher ? Number($('#lv-staff', stage).value) : undefined,
              leave_type: $('#lv-type', stage).value,
              start_date: $('#lv-sd', stage).value,
              end_date: $('#lv-ed', stage).value,
              reason: $('#lv-reason', stage).value.trim(),
            });
            toast('Leave application submitted.', 'success');
            await renderLeavesTab();
          } catch (ex) {
            toast(ex.message, 'error');
            subBtn.disabled = false;
          }
        };
      }

      $$('.lv-dec', stage).forEach(btn => {
        btn.onclick = async () => {
          btn.disabled = true;
          try {
            const r = await api('POST', `/api/erp/leaves/${btn.dataset.id}/review`, { decision: btn.dataset.dec });
            toast(`Leave ${btn.dataset.dec.toLowerCase()} (${(r.substitute_slots || []).length} substitute period(s) flagged).`, 'success');
            await renderLeavesTab();
          } catch (ex) {
            toast(ex.message, 'error');
            btn.disabled = false;
          }
        };
      });
    }

    $$('#att-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await renderTab();
  }

  window.renderErpAttendancePage = renderErpAttendancePage;
})();
