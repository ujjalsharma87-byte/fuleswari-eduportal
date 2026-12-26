/* Fuleswari EduPortal — Phase 8 Student, Teacher & Parent Portals UI (Modules O, P & Q) */
(() => {
  'use strict';
  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  function readB64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(file);
    });
  }

  function renderWeeklyGrid(slots, esc, isTeacher) {
    if (!slots || !slots.length) return '<p class="muted">No timetable periods scheduled yet.</p>';
    const byKey = {};
    slots.forEach((s) => { byKey[`${s.day}_${s.period}`] = s; });
    const periods = [1, 2, 3, 4, 5, 6, 7, 8];
    return `<div class="table-wrap"><table class="table">
      <thead><tr><th>Day</th>${periods.map((p) => `<th>P${p}</th>`).join('')}</tr></thead>
      <tbody>
        ${DAYS.map((dname, di) => `<tr><td><strong>${dname}</strong></td>${periods.map((p) => {
          const c = byKey[`${di}_${p}`];
          if (!c) return '<td class="muted">—</td>';
          const sub = esc(c.subject_name || '');
          const line2 = esc(isTeacher ? (c.section_label || '') : (c.teacher_name || ''));
          return `<td><strong>${sub}</strong><div class="muted" style="font-size:.75rem">${line2}</div></td>`;
        }).join('')}</tr>`).join('')}
      </tbody>
    </table></div>`;
  }

  function renderSharedStudentSections(ov, { esc, ic, reportUrlPrefix }) {
    const att = ov.attendance_summary || {};
    const enrol = ov.enrolment || {};
    const st = ov.student || {};
    const resList = ov.published_results || [];
    const hwList = ov.homework || [];
    const mats = ov.materials || [];
    const exSched = ov.exam_schedule || [];
    const loans = ov.library_loans || [];
    const anns = ov.announcements || [];

    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:14px">
        <div class="card" style="padding:12px;margin:0"><div class="muted" style="font-size:.78rem">Student UID</div><div style="font-weight:700;margin-top:4px">${esc(st.student_uid)}</div></div>
        <div class="card" style="padding:12px;margin:0"><div class="muted" style="font-size:.78rem">Class & Roll</div><div style="font-weight:700;margin-top:4px">${esc(enrol.section_label || 'Not Enrolled')} ${enrol.roll_no ? `(Roll ${esc(enrol.roll_no)})` : ''}</div></div>
        <div class="card" style="padding:12px;margin:0"><div class="muted" style="font-size:.78rem">Attendance</div><div style="font-weight:700;margin-top:4px;color:#15803d">${att.attendance_pct || 0}% (${att.present_days || 0}/${att.marked_days || 0})</div></div>
        <div class="card" style="padding:12px;margin:0"><div class="muted" style="font-size:.78rem">Published Results</div><div style="font-weight:700;margin-top:4px;color:#1d4ed8">${resList.length}</div></div>
      </div>

      <div class="card" style="margin-bottom:14px">
        <h3 style="margin-top:0">${ic('calendar')} Weekly Class Timetable</h3>
        ${renderWeeklyGrid(ov.timetable || [], esc, false)}
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;margin-bottom:14px">
        <div class="card" style="margin:0">
          <h3 style="margin-top:0">${ic('trophy')} Published Examination Results</h3>
          ${resList.length ? resList.map((r) => `
            <div style="border:1px solid var(--border,#e2e8f0);border-radius:8px;padding:10px;margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                <div><strong>${esc(r.exam_name)}</strong> <span class="badge green">${r.percentage}% (${r.grand_total}/${r.grand_max})</span></div>
                <button class="btn btn-primary btn-sm portal-rc-pdf" data-exam="${r.exam_id}" data-url="${reportUrlPrefix}${r.exam_id}/pdf">${ic('printer')} Report Card PDF</button>
              </div>
              <div style="overflow:auto;margin-top:8px"><table class="table">
                <thead><tr><th>Subject</th><th>Total</th><th>Grade</th></tr></thead>
                <tbody>${r.subjects.map((s) => `<tr><td>${esc(s.subject_name)}</td><td>${s.total_marks} / ${s.max_total}</td><td><strong>${esc(s.grade)}</strong></td></tr>`).join('')}</tbody>
              </table></div>
            </div>
          `).join('') : '<p class="muted">No published examination results yet.</p>'}
        </div>

        <div class="card" style="margin:0">
          <h3 style="margin-top:0">${ic('book')} Assignments, Notes & Learning Materials</h3>
          ${mats.length ? `<div style="margin-bottom:10px">${mats.map((m) => `
            <div style="padding:6px 0;border-bottom:1px solid var(--border,#e2e8f0);display:flex;justify-content:space-between;align-items:center;gap:8px">
              <div><span class="badge">${esc(m.material_type)}</span> <strong>${esc(m.title)}</strong><div class="muted" style="font-size:.78rem">${esc(m.subject_name)} · ${esc(m.teacher_name || '')}</div></div>
              ${m.doc_id ? `<button class="btn btn-sm portal-mat-dl" data-id="${m.id}" data-name="${esc(m.file_name || 'material')}">${ic('download')} File</button>` : (m.resource_url ? `<a class="btn btn-sm" href="${esc(m.resource_url)}" target="_blank" rel="noopener">Open</a>` : '')}
            </div>
          `).join('')}</div>` : ''}
          ${hwList.length ? `<strong>Active Homework & Projects</strong>${hwList.map((h) => `<div style="padding:5px 0;border-bottom:1px solid var(--border,#e2e8f0)"><strong>${esc(h.title)}</strong> <span class="muted">(${esc(h.subject_name)}, Due: ${esc(h.due_date || '—')})</span></div>`).join('')}` : '<p class="muted">No active homework posted.</p>'}
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
        <div class="card" style="margin:0">
          <h3 style="margin-top:0">${ic('calendar')} Exam Schedule & Attendance Log</h3>
          ${exSched.length ? `<div style="margin-bottom:10px">${exSched.map((e) => `<div style="font-size:.86rem;padding:3px 0"><code>${esc(e.exam_date || e.start_date || 'TBA')}</code> <strong>${esc(e.subject_name)}</strong> — ${esc(e.exam_name)}</div>`).join('')}</div>` : ''}
          <div style="max-height:170px;overflow:auto"><table class="table">
            <thead><tr><th>Date</th><th>Status</th><th>Remarks</th></tr></thead>
            <tbody>${(ov.attendance_recent || []).length ? ov.attendance_recent.slice(0, 15).map((a) => `<tr><td><code>${esc(a.att_date)}</code></td><td><span class="badge ${a.status === 'ABSENT' ? 'badge amber' : 'badge green'}">${esc(a.status)}</span></td><td>${esc(a.remarks)}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">No attendance records marked yet.</td></tr>'}</tbody>
          </table></div>
        </div>

        <div class="card" style="margin:0">
          <h3 style="margin-top:0">${ic('mail')} Permitted Notices & Library Loans</h3>
          ${anns.length ? anns.slice(0, 6).map((a) => `
            <div style="padding:6px 0;border-bottom:1px solid var(--border,#e2e8f0)">
              <div style="display:flex;justify-content:space-between;gap:8px;align-items:center">
                <strong>${esc(a.title)}</strong>
                <button class="btn btn-sm portal-ann-ack" data-id="${a.id}">${a.is_acknowledged ? 'Acknowledged' : 'Acknowledge'}</button>
              </div>
              <div class="muted" style="font-size:.8rem">${esc(a.category)} · ${esc(a.body_text || '')}</div>
            </div>
          `).join('') : '<p class="muted">No announcements right now.</p>'}
          ${loans.length ? `<div style="margin-top:10px"><strong>Library Borrowings:</strong> ${loans.map((l) => `<div><code>${esc(l.accession_no)}</code> ${esc(l.title)} — <span class="badge">${esc(l.status)}</span></div>`).join('')}</div>` : ''}
        </div>
      </div>
    `;
  }

  function wireSharedDownloadAndAck(el, refreshFn) {
    const { api, download, toast } = window.PortalBridge;
    el.querySelectorAll('.portal-rc-pdf').forEach((b) => {
      b.addEventListener('click', () => download(b.dataset.url, `ReportCard_Exam_${b.dataset.exam}.pdf`));
    });
    el.querySelectorAll('.portal-mat-dl').forEach((b) => {
      b.addEventListener('click', () => download(`/api/erp/portal/materials/${b.dataset.id}/download`, b.dataset.name));
    });
    el.querySelectorAll('.portal-ann-ack').forEach((b) => {
      b.addEventListener('click', async () => {
        try {
          await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/ack`, { acknowledge: true });
          toast('Notice acknowledged', 'success');
          await refreshFn();
        } catch (err) { toast(err.message, 'error'); }
      });
    });
  }

  // ------------------------------------------------------------------ Module O: Student Portal
  async function renderStudentPortalPage(el) {
    const { esc, ic } = window.PortalBridge;
    async function load() {
      const ov = await window.PortalBridge.api('GET', '/api/erp/portal/student/overview');
      if (!ov.linked) {
        el.innerHTML = `<div class="card"><h2>${ic('user')} Student Portal</h2><p>${esc(ov.message)}</p></div>`;
        return;
      }
      const att = ov.attendance_summary || {};
      const resList = ov.published_results || [];
      el.innerHTML = `
        <div class="dash-hero" style="margin-bottom:14px">
          <div>
            <div class="dh-kicker">Fuleswari Girls’ HS School · Student Portal</div>
            <h2>Welcome, ${esc(ov.student.full_name)}</h2>
            <p>Track your class routine, attendance (${att.attendance_pct || 0}%), published exam results (${resList.length}), homework &amp; library loans.</p>
          </div>
          <div id="student-hero-owl" class="dh-owl-wrap"></div>
        </div>
        <div class="portal-quick-bar">
          <strong style="font-size:12.5px">Quick Links:</strong>
          <a class="btn btn-sm" href="#/erp-comm">${ic('mail')} School Notices &amp; Calendar</a>
          <a class="btn btn-sm" href="#/erp-library">${ic('book')} Library Catalogue</a>
        </div>
        ${renderSharedStudentSections(ov, { esc, ic, reportUrlPrefix: '/api/erp/portal/student/report-card/' })}
      `;
      if (window.SmartOwl) {
        window.SmartOwl.mount(el.querySelector('#student-hero-owl'), {
          size: 'sm', theme: 'dark', variant: 'academic', state: 'welcome',
          heading: 'Student Companion', message: 'Check homework & today classes!',
          durationMs: 2200, thenState: 'idle', thenMessage: 'Stay ahead every day.',
        });
      }
      wireSharedDownloadAndAck(el, load);
    }
    await load();
  }

  // ------------------------------------------------------------------ Module P: Teacher Portal
  async function renderTeacherPortalPage(el) {
    if (typeof window.renderTeacherPortalV2 === 'function') {
      return window.renderTeacherPortalV2(el);
    }
    const { api, download, toast, modal, closeModal, esc, ic } = window.PortalBridge;
    async function load() {
      const ov = await api('GET', '/api/erp/portal/teacher/overview');
      const tc = ov.teacher || {};
      const asgs = ov.assignments || [];
      const msgs = ov.messages || [];
      const mats = ov.materials || [];
      const leaves = ov.leaves || [];
      const anns = ov.announcements || [];
      const uniqSecs = [];
      const seenSec = new Set();
      asgs.forEach((a) => {
        if (!seenSec.has(a.section_id)) { seenSec.add(a.section_id); uniqSecs.push(a); }
      });

      el.innerHTML = `
        <div class="dash-hero" style="margin-bottom:14px">
          <div>
            <div class="dh-kicker">Fuleswari Girls’ HS School · Faculty Workspace</div>
            <h2>Welcome, ${esc(tc.name || 'Teacher')}</h2>
            <p>${asgs.length} subject assignment(s) across ${uniqSecs.length} section(s) · Manage attendance, marks, study materials &amp; parent messages.</p>
          </div>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <button class="btn btn-primary btn-sm" id="tp-add-mat">${ic('plus')} Publish Study Material</button>
            <div id="teacher-hero-owl" class="dh-owl-wrap"></div>
          </div>
        </div>
        <div class="portal-quick-bar">
          <strong style="font-size:12.5px">Daily Tasks:</strong>
          <a class="btn btn-primary btn-sm" href="#/erp-attendance">${ic('check')} Mark Attendance &amp; Leave</a>
          <a class="btn btn-sm" href="#/erp-academics">${ic('book')} Enter Marks &amp; Syllabus</a>
          <a class="btn btn-sm" href="#/my-timetable">${ic('calendar')} My Weekly Timetable</a>
          <a class="btn btn-sm" href="#/class9-prep">${ic('target')} Class IX Prep</a>
          <a class="btn btn-sm" href="#/erp-comm">${ic('mail')} Notices &amp; Calendar</a>
        </div>

        <div class="card" style="margin-bottom:14px">
          <h3 style="margin-top:0">${ic('book')} My Assigned Sections & Subjects</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
            ${uniqSecs.map((s) => `<button class="btn btn-sm tp-sec-rpt" data-sec="${s.section_id}" data-label="${esc(s.section_label)}">${ic('users')} Report: ${esc(s.section_label)}</button>`).join('')}
          </div>
          <div class="table-wrap"><table class="table">
            <thead><tr><th>Class & Section</th><th>Subject</th><th>Periods / Week</th></tr></thead>
            <tbody>${asgs.map((a) => `<tr><td>${esc(a.section_label)}</td><td><strong>${esc(a.subject_name)}</strong> (${esc(a.subject_code)})</td><td>${a.periods_per_week}</td></tr>`).join('')}</tbody>
          </table></div>
        </div>

        <div class="card" style="margin-bottom:14px">
          <h3 style="margin-top:0">${ic('calendar')} My Weekly Teaching Routine</h3>
          ${renderWeeklyGrid(ov.timetable || [], esc, true)}
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
          <div class="card" style="margin:0">
            <h3 style="margin-top:0">${ic('mail')} Parent-Teacher Messages (${msgs.length})</h3>
            ${msgs.length ? msgs.map((m) => `
              <div style="padding:8px 0;border-bottom:1px solid var(--border,#e2e8f0)">
                <div style="display:flex;justify-content:space-between;gap:8px;align-items:center">
                  <strong>${esc(m.subject)}</strong>
                  <button class="btn btn-sm tp-reply-btn" data-sid="${m.student_id}" data-guid="${m.guardian_user_id}" data-st="${esc(m.student_name)}">Reply</button>
                </div>
                <div class="muted" style="font-size:.78rem">Student: ${esc(m.student_name)} (${esc(m.student_uid)}) · From: ${esc(m.sender_role)}</div>
                <div style="margin-top:4px;font-size:.88rem">${esc(m.message_text)}</div>
              </div>
            `).join('') : '<p class="muted">No parent messages yet.</p>'}
          </div>

          <div class="card" style="margin:0">
            <h3 style="margin-top:0">${ic('clipboard')} Learning Materials, Leaves & Notices</h3>
            ${mats.slice(0, 5).map((m) => `<div style="padding:4px 0;border-bottom:1px solid var(--border,#e2e8f0)"><strong>${esc(m.title)}</strong> (${esc(m.section_label)} · ${esc(m.subject_name)}) ${m.doc_id ? `<button class="btn btn-sm tp-dl-mat" data-id="${m.id}" data-name="${esc(m.file_name || 'file')}">${ic('download')}</button>` : ''}</div>`).join('')}
            ${leaves.length ? `<div style="margin-top:8px"><strong>Recent Leaves:</strong> ${leaves.slice(0, 3).map((l) => `<div>${esc(l.start_date)} to ${esc(l.end_date)} (${esc(l.leave_type)}) — <span class="badge">${esc(l.status)}</span></div>`).join('')}</div>` : ''}
            ${anns.slice(0, 4).map((a) => `<div style="margin-top:8px"><strong>${esc(a.title)}</strong> <span class="muted">(${esc(a.category)})</span></div>`).join('')}
          </div>
        </div>
      `;

      if (window.SmartOwl) {
        window.SmartOwl.mount(el.querySelector('#teacher-hero-owl'), {
          size: 'sm', theme: 'dark', variant: 'academic', state: 'welcome',
          heading: 'Faculty Companion', message: 'Mark attendance & manage your classes!',
          durationMs: 2200, thenState: 'idle', thenMessage: 'Your schedule is ready.',
        });
      }

      el.querySelectorAll('.tp-dl-mat').forEach((b) => {
        b.addEventListener('click', () => download(`/api/erp/portal/materials/${b.dataset.id}/download`, b.dataset.name));
      });

      el.querySelectorAll('.tp-sec-rpt').forEach((b) => {
        b.addEventListener('click', async () => {
          try {
            const rpt = await api('GET', `/api/erp/portal/teacher/section/${b.dataset.sec}/report`);
            const stList = rpt.students || [];
            modal({ title: `Authorized Section Report: ${b.dataset.label}`, body: `
              <p class="muted" style="margin-top:0">Scoped to subjects taught by you: ${(rpt.assigned_subjects || []).map((x) => esc(x.subject_name)).join(', ')}</p>
              <div style="max-height:340px;overflow:auto"><table class="table">
                <thead><tr><th>Roll</th><th>Student UID</th><th>Name</th><th>Attendance</th><th>Assigned Subject Marks</th></tr></thead>
                <tbody>
                  ${stList.length ? stList.map((s) => `<tr><td>${esc(s.roll_no)}</td><td><code>${esc(s.student_uid)}</code></td><td><strong>${esc(s.full_name)}</strong></td><td>${s.attendance_pct}% (${s.attendance_present}/${s.attendance_marked})</td><td>${(s.assigned_subject_marks || []).map((m) => `${esc(m.subject_name)} (${esc(m.exam_name)}): ${m.total_marks}/${m.max_total}`).join('<br>') || '—'}</td></tr>`).join('') : '<tr><td colspan="5" class="muted">No enrolled students found.</td></tr>'}
                </tbody>
              </table></div>
            ` });
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelector('#tp-add-mat')?.addEventListener('click', () => {
        if (!asgs.length) { toast('No section assignments found.', 'error'); return; }
        modal({ title: 'Publish Study Material / Notes', body: `
          <form id="tp-mat-form" style="display:grid;gap:10px">
            <label>Assigned Section & Subject
              <select name="asg_idx" class="input">
                ${asgs.map((a, idx) => `<option value="${idx}">${esc(a.section_label)} — ${esc(a.subject_name)}</option>`).join('')}
              </select>
            </label>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <label>Type
                <select name="material_type" class="input">
                  <option value="NOTES">NOTES</option>
                  <option value="WORKSHEET">WORKSHEET</option>
                  <option value="SYLLABUS_GUIDE">SYLLABUS_GUIDE</option>
                  <option value="LAB_MANUAL">LAB_MANUAL</option>
                  <option value="LINK">LINK</option>
                </select>
              </label>
              <label>Title <input name="title" class="input" required></label>
            </div>
            <label>Description <textarea name="description" rows="2" class="input"></textarea></label>
            <label>Attach File (Optional PDF/DOCX/Image) <input name="file" type="file" class="input"></label>
            <button class="btn btn-primary" type="submit">Publish Material</button>
          </form>
        ` });
        document.querySelector('#tp-mat-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const fd = Object.fromEntries(new FormData(ev.target));
          const asg = asgs[Number(fd.asg_idx)];
          const payload = {
            section_id: asg.section_id,
            subject_id: asg.subject_id,
            material_type: fd.material_type,
            title: fd.title,
            description: fd.description,
          };
          const file = ev.target.querySelector('input[type="file"]')?.files?.[0];
          try {
            if (file) {
              payload.filename = file.name;
              payload.mime_type = file.type || 'application/octet-stream';
              payload.content_base64 = await readB64(file);
            }
            await api('POST', '/api/erp/portal/materials', payload);
            toast('Material published', 'success');
            closeModal();
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelectorAll('.tp-reply-btn').forEach((b) => {
        b.addEventListener('click', () => {
          modal({ title: `Reply to Parent (${b.dataset.st})`, body: `
            <form id="tp-msg-form" style="display:grid;gap:10px">
              <input type="hidden" name="student_id" value="${b.dataset.sid}">
              <input type="hidden" name="guardian_user_id" value="${b.dataset.guid}">
              <label>Subject <input name="subject" class="input" required value="Re: Student Progress"></label>
              <label>Message <textarea name="message_text" rows="3" class="input" required></textarea></label>
              <button class="btn btn-primary" type="submit">Send Reply</button>
            </form>
          ` });
          document.querySelector('#tp-msg-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            try {
              await api('POST', '/api/erp/portal/messages', Object.fromEntries(new FormData(ev.target)));
              toast('Reply sent', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
      });
    }
    await load();
  }

  // ------------------------------------------------------------------ Module Q: Parent Portal
  async function renderParentPortalPage(el) {
    const { api, toast, modal, closeModal, esc, ic } = window.PortalBridge;
    let selectedChildId = '';

    async function load() {
      const qs = selectedChildId ? `?student_id=${encodeURIComponent(selectedChildId)}` : '';
      const ov = await api('GET', `/api/erp/portal/parent/overview${qs}`);
      if (!ov.linked) {
        el.innerHTML = `<div class="card"><h2>${ic('users')} Parent / Guardian Portal</h2><p>${esc(ov.message)}</p></div>`;
        return;
      }
      const children = ov.children || [];
      selectedChildId = String(ov.selected_student_id);
      const teachers = ov.section_teachers || [];
      const msgs = ov.messages || [];

      el.innerHTML = `
        <div class="dash-hero" style="margin-bottom:14px">
          <div>
            <div class="dh-kicker">Fuleswari Girls’ HS School · Parent &amp; Guardian Portal</div>
            <h2>Ward Overview — ${esc(ov.student.full_name)}</h2>
            <p>Verified relationship access to linked children’s attendance, weekly routine, report cards &amp; teacher messages.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <select id="pp-child-sel" class="input" style="width:auto;min-width:190px">
              ${children.map((c) => `<option value="${c.student_id}" ${String(c.student_id) === selectedChildId ? 'selected' : ''}>${esc(c.full_name)} (${esc(c.section_label || c.student_uid)})</option>`).join('')}
            </select>
            ${teachers.length ? `<button class="btn btn-primary btn-sm" id="pp-msg-btn">${ic('mail')} Message Teacher</button>` : ''}
            <div id="parent-hero-owl" class="dh-owl-wrap"></div>
          </div>
        </div>
        <div class="portal-quick-bar">
          <span class="badge badge-info">Viewing Child: ${esc(ov.student.full_name)} (${children.length} linked)</span>
          <a class="btn btn-sm" href="#/erp-comm">${ic('mail')} School Notices &amp; Calendar</a>
        </div>
        ${renderSharedStudentSections(ov, { esc, ic, reportUrlPrefix: `/api/erp/portal/parent/child/${selectedChildId}/report-card/` })}
        <div class="card" style="margin-top:14px">
          <h3 style="margin-top:0">${ic('mail')} Teacher Communication Log</h3>
          ${msgs.length ? msgs.map((m) => `<div style="padding:6px 0;border-bottom:1px solid var(--border,#e2e8f0)"><strong>${esc(m.subject)}</strong> <span class="muted">(${esc(m.sender_role)} · Teacher: ${esc(m.teacher_name)})</span><div>${esc(m.message_text)}</div></div>`).join('') : '<p class="muted">No messages exchanged yet for this child.</p>'}
        </div>
      `;
      if (window.SmartOwl) {
        window.SmartOwl.mount(el.querySelector('#parent-hero-owl'), {
          size: 'sm', theme: 'dark', variant: 'academic', state: 'welcome',
          heading: 'Parent Companion', message: 'Track attendance & exam progress.',
          durationMs: 2200, thenState: 'idle', thenMessage: 'Stay connected with faculty.',
        });
      }

      wireSharedDownloadAndAck(el, load);
      el.querySelector('#pp-child-sel')?.addEventListener('change', (e) => { selectedChildId = e.target.value; load(); });
      el.querySelector('#pp-msg-btn')?.addEventListener('click', () => {
        modal({ title: `Message Class / Subject Teacher (${ov.student.full_name})`, body: `
          <form id="pp-msg-form" style="display:grid;gap:10px">
            <input type="hidden" name="student_id" value="${selectedChildId}">
            <label>Teacher
              <select name="teacher_id" class="input">
                ${teachers.map((t) => `<option value="${t.teacher_id}">${esc(t.teacher_name)} (${esc(t.subject_name)})</option>`).join('')}
              </select>
            </label>
            <label>Subject <input name="subject" class="input" required></label>
            <label>Message <textarea name="message_text" rows="3" class="input" required></textarea></label>
            <button class="btn btn-primary" type="submit">Send Message</button>
          </form>
        ` });
        document.querySelector('#pp-msg-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          try {
            await api('POST', '/api/erp/portal/messages', Object.fromEntries(new FormData(ev.target)));
            toast('Message sent to teacher', 'success');
            closeModal();
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });
    }
    await load();
  }

  // ------------------------------------------------------------------ Admin Portal Account Linking
  async function renderPortalAccessAdminPage(el) {
    const { api, toast, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'office']);

    async function load() {
      const data = await api('GET', '/api/erp/portals/links');
      el.innerHTML = `
        <div class="card" style="margin-bottom:14px">
          <h2 style="margin:0">${ic('link')} Portal Account Linking & Verification</h2>
          <p class="muted" style="margin:4px 0 0">Bind Student and Parent user logins to verified master student profiles before portal exposure.</p>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;margin-bottom:14px">
          <div class="card" style="margin:0">
            <h3 style="margin-top:0">Link Student Login</h3>
            ${canWrite ? `<form id="pa-stu-form" style="display:grid;gap:8px;margin-bottom:12px">
              <select name="user_id" class="input">${(data.student_users || []).map((u) => `<option value="${u.id}">@${esc(u.username)} — ${esc(u.full_name)}</option>`).join('')}</select>
              <select name="student_id" class="input">${(data.students || []).map((s) => `<option value="${s.id}">${esc(s.student_uid)} — ${esc(s.full_name)}</option>`).join('')}</select>
              <button class="btn btn-primary btn-sm" type="submit">Bind Student Account</button>
            </form>` : ''}
            <table class="table"><thead><tr><th>User</th><th>Student UID</th></tr></thead>
            <tbody>${(data.student_links || []).map((l) => `<tr><td>@${esc(l.username)}</td><td><code>${esc(l.student_uid)}</code> ${esc(l.student_name)}</td></tr>`).join('') || '<tr><td colspan="2" class="muted">No links yet.</td></tr>'}</tbody></table>
          </div>
          <div class="card" style="margin:0">
            <h3 style="margin-top:0">Link & Verify Parent Child</h3>
            ${canWrite ? `<form id="pa-par-form" style="display:grid;gap:8px;margin-bottom:12px">
              <select name="user_id" class="input">${(data.parent_users || []).map((u) => `<option value="${u.id}">@${esc(u.username)} — ${esc(u.full_name)}</option>`).join('')}</select>
              <select name="student_id" class="input">${(data.students || []).map((s) => `<option value="${s.id}">${esc(s.student_uid)} — ${esc(s.full_name)}</option>`).join('')}</select>
              <input name="relation" class="input" value="Mother" placeholder="Relation">
              <button class="btn btn-primary btn-sm" type="submit">Verify & Link Child</button>
            </form>` : ''}
            <table class="table"><thead><tr><th>Parent User</th><th>Child</th><th>Verified</th></tr></thead>
            <tbody>${(data.parent_links || []).map((l) => `<tr><td>@${esc(l.username || 'N/A')}</td><td><code>${esc(l.student_uid)}</code> ${esc(l.student_name)} (${esc(l.relation)})</td><td>${l.is_verified ? 'YES' : 'NO'}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No links yet.</td></tr>'}</tbody></table>
          </div>
        </div>
      `;

      el.querySelector('#pa-stu-form')?.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        try {
          await api('POST', '/api/erp/portals/link-student', Object.fromEntries(new FormData(ev.target)));
          toast('Student portal link saved', 'success');
          await load();
        } catch (err) { toast(err.message, 'error'); }
      });
      el.querySelector('#pa-par-form')?.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        try {
          await api('POST', '/api/erp/portals/link-parent', { ...Object.fromEntries(new FormData(ev.target)), is_verified: true });
          toast('Parent-child link verified', 'success');
          await load();
        } catch (err) { toast(err.message, 'error'); }
      });
    }
    await load();
  }

  window.renderStudentPortalPage = renderStudentPortalPage;
  window.renderTeacherPortalPage = renderTeacherPortalPage;
  window.renderParentPortalPage = renderParentPortalPage;
  window.renderPortalAccessAdminPage = renderPortalAccessAdminPage;
})();
