/* Fuleswari EduPortal — Complete 10-Section Teacher Login Portal UI */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ANIM_KEY = 'fghs_tp_anim_enabled';

  const animEnabled = () => {
    const p = localStorage.getItem(ANIM_KEY);
    if (p === '0') return false;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches && p !== '1') return false;
    return true;
  };

  function readB64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(file);
    });
  }

  function badgeCls(st) {
    const u = String(st || '').toUpperCase();
    if (['APPROVED', 'COMPLETED', 'PRESENT', 'PUBLISHED', 'VERIFIED', 'LOCKED', 'EXCELLENT', 'GOOD', 'ONGOING', 'ON_DUTY'].includes(u)) return 'badge-ok';
    if (['REJECTED', 'RETURNED', 'ABSENT', 'NEEDS_IMPROVEMENT', 'HIGH'].includes(u)) return 'badge-err';
    if (['DRAFT', 'PENDING', 'SUBMITTED', 'REVIEWED', 'UPCOMING', 'HALF_DAY', 'ON_LEAVE', 'SATISFACTORY'].includes(u)) return 'badge-warn';
    return '';
  }

  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  async function renderTeacherPortalV2(stageEl) {
    const B = window.PortalBridge || {};
    const { api, download, toast, modal, closeModal, confirmBox, esc, ic } = B;
    if (!api) {
      stageEl.innerHTML = '<div class="empty"><h3>Portal Bridge unavailable</h3></div>';
      return;
    }

    const reqTab = window.PortalRouteQuery?.get('tab') || '';
    const VALID_TABS = ['dash', 'profile', 'att_leave', 'academics', 'stu_att', 'exams', 'tt_duties', 'reports', 'notices', 'settings'];
    const st = {
      tab: VALID_TABS.includes(reqTab) ? reqTab : 'dash',
      acadSub: 'assigned',
      attMonth: new Date().toISOString().slice(0, 7),
      stuDate: new Date().toISOString().slice(0, 10),
      stuSecId: '',
      stuMonth: new Date().toISOString().slice(0, 7),
      stuThr: 75,
      examId: '',
      examPaperId: '',
      ttMode: 'week',
      reportCode: 'TR01',
      dash: null,
    };

    async function loadDash() {
      st.dash = await api('GET', '/api/erp/portal/teacher/v2/dashboard');
      const secs = st.dash?.academic_overview?.assigned_sections || [];
      if (!st.stuSecId && secs.length) st.stuSecId = String(secs[0].section_id);
    }

    try {
      await loadDash();
    } catch (e) {
      stageEl.innerHTML = `<div class="card"><div class="empty"><h3>Teacher Portal Unavailable</h3><p>${esc(e.message)}</p></div></div>`;
      return;
    }

    function runCountUps(root) {
      $$('[data-tp-count]', root).forEach((el) => {
        const to = Number(el.dataset.tpCount || 0);
        if (animEnabled() && window.PortalMotion && typeof window.PortalMotion.countUp === 'function') {
          window.PortalMotion.countUp(el, to);
        } else {
          el.textContent = Number.isFinite(to) ? to.toLocaleString() : '0';
        }
      });
    }

    function renderFrame() {
      const d = st.dash || {};
      const idn = d.identity || {};
      const k = d.kpis || {};
      const sess = d.active_session || {};
      const animOn = animEnabled();
      const photoUrl = idn.photo_doc_id ? '/api/erp/portal/teacher/v2/profile/photo' : '';

      const navTabs = [
        ['dash', 'Dashboard', 'home'],
        ['profile', 'My Profile', 'user'],
        ['att_leave', 'My Attendance & Leave', 'clock'],
        ['academics', 'Academic Management', 'book'],
        ['stu_att', 'Student Attendance', 'check'],
        ['exams', 'Examination & Marks', 'target'],
        ['tt_duties', 'Timetable & Duties', 'calendar'],
        ['reports', 'Reports & Documents', 'file'],
        ['notices', `Notices & Alerts (${(k.unread_notices || 0)})`, 'mail'],
        ['settings', 'Settings', 'lock'],
      ];

      stageEl.innerHTML = `
        <div class="tp2-root">
          <div class="stu-hub-hero" style="margin-bottom:14px">
            <div class="stu-hub-hero-grid">
              <div class="stu-owl-panel">
                ${photoUrl ? `<img src="${esc(photoUrl)}" alt="Teacher Photo" style="width:56px;height:56px;border-radius:50%;object-fit:cover;border:2px solid #fde047;margin:0 auto 6px;display:block">` : ''}
                <div id="tp2-owl-stage" style="width:96px;min-height:98px;margin:0 auto"></div>
                <div id="tp2-owl-say" style="margin-top:4px;font-size:11.5px;color:#e0e7ff;line-height:1.35">
                  Good day! Manage classes, attendance, marks, lesson plans &amp; official duties.
                </div>
              </div>
              <div style="display:flex;flex-direction:column;gap:10px">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px">
                  <div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#fde047;font-weight:700">
                      ${esc(d.school_name || "Fuleswari Girls' HS School, Sivasagar")} &bull; Session ${esc(sess.session_name || 'Current')} &bull; ${esc(d.today_date)}
                    </div>
                    <h2 style="margin:2px 0 4px;color:#fff;font-size:21px">Welcome Back, ${esc(idn.full_name || 'Teacher')}</h2>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                      <span class="badge" style="background:rgba(255,255,255,.16);color:#fff">${esc(idn.designation || 'Teacher')}</span>
                      <span class="badge" style="background:rgba(255,255,255,.12);color:#e0e7ff">@${esc(idn.username || '')}</span>
                      ${idn.employee_code ? `<span class="badge" style="background:rgba(255,255,255,.12);color:#e0e7ff">Emp: ${esc(idn.employee_code)}</span>` : ''}
                      ${idn.is_class_teacher ? `<span class="badge" style="background:#fde047;color:#1e1b4b;font-weight:700">Class Teacher (${esc((idn.class_teacher_sections || []).map((s) => s.section_label).join(', '))})</span>` : ''}
                      ${idn.is_academic_incharge ? '<span class="badge" style="background:#38bdf8;color:#0f172a;font-weight:700">Academic In-Charge</span>' : ''}
                    </div>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                    <button id="tp2-btn-notices" class="btn btn-sm" style="background:rgba(255,255,255,.16);color:#fff;border-color:rgba(255,255,255,.3)">
                      ${ic('mail')} Alerts (${k.unread_notices || 0})
                    </button>
                    <button id="tp2-btn-anim" class="btn btn-sm" style="background:rgba(255,255,255,.16);color:#fff;border-color:rgba(255,255,255,.3)">
                      Animations: ${animOn ? 'ON' : 'OFF'}
                    </button>
                  </div>
                </div>

                <div class="stu-hub-kpis" style="grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px">
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="academics" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>My Classes</small><strong data-tp-count="${k.my_classes || 0}">${k.my_classes || 0}</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="academics" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>My Subjects</small><strong data-tp-count="${k.my_subjects || 0}">${k.my_subjects || 0}</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="tt_duties" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>Today's Classes</small><strong data-tp-count="${k.today_classes || 0}">${k.today_classes || 0}</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="att_leave" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>My Attendance</small><strong>${Number(k.my_attendance_pct || 0).toFixed(1)}%</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="att_leave" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>Leave Balance</small><strong>${Number(k.my_leave_balance || 0)} d</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="dash" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>Pending Tasks</small><strong data-tp-count="${k.pending_tasks || 0}">${k.pending_tasks || 0}</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="tt_duties" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>Exam &amp; Other Duties</small><strong data-tp-count="${k.upcoming_duties || 0}">${k.upcoming_duties || 0}</strong></button>
                  <button type="button" class="stu-kpi-glass tp2-kpi-jump" data-jump="notices" style="text-align:left;cursor:pointer;border:1px solid rgba(255,255,255,.22)"><small>Unread Notices</small><strong data-tp-count="${k.unread_notices || 0}">${k.unread_notices || 0}</strong></button>
                </div>
              </div>
            </div>
          </div>

          <div class="card" style="margin-bottom:14px;padding:10px 12px">
            <div style="display:flex;gap:6px;flex-wrap:wrap" id="tp2-nav" role="tablist">
              ${navTabs.map(([id, lbl, iconName]) => `
                <button type="button" role="tab" aria-selected="${st.tab === id ? 'true' : 'false'}"
                  class="btn btn-sm ${st.tab === id ? 'btn-primary' : ''}" data-tp2-tab="${id}">
                  ${ic(iconName)} <span>${esc(lbl)}</span>
                </button>`).join('')}
            </div>
          </div>

          <div id="tp2-body"></div>
        </div>
      `;

      if (window.SmartOwl && $('#tp2-owl-stage', stageEl)) {
        window.SmartOwl.mount($('#tp2-owl-stage', stageEl), {
          size: 'sm', theme: 'dark', variant: 'academic', state: 'welcome', thenState: 'idle', durationMs: 2000, showBubble: false,
        });
      }
      runCountUps(stageEl);

      $('#tp2-btn-anim', stageEl).onclick = () => {
        localStorage.setItem(ANIM_KEY, animEnabled() ? '0' : '1');
        renderFrame();
      };
      $('#tp2-btn-notices', stageEl).onclick = () => {
        st.tab = 'notices';
        renderFrame();
      };
      $$('.tp2-kpi-jump', stageEl).forEach((b) => {
        b.onclick = () => {
          st.tab = b.dataset.jump || 'dash';
          renderFrame();
        };
      });
      $$('[data-tp2-tab]', stageEl).forEach((b) => {
        b.onclick = () => {
          st.tab = b.dataset.tp2Tab;
          renderFrame();
        };
      });

      renderActiveTab();
    }

    async function renderActiveTab() {
      const host = $('#tp2-body', stageEl);
      if (!host) return;
      host.innerHTML = B.ui?.skeletonCards(2) || '<div class="card"><p class="muted">Loading workspace...</p></div>';
      try {
        if (st.tab === 'dash') await renderDashTab(host);
        else if (st.tab === 'profile') await renderProfileTab(host);
        else if (st.tab === 'att_leave') await renderAttLeaveTab(host);
        else if (st.tab === 'academics') await renderAcademicsTab(host);
        else if (st.tab === 'stu_att') await renderStudentAttendanceTab(host);
        else if (st.tab === 'exams') await renderExamsTab(host);
        else if (st.tab === 'tt_duties') await renderTimetableDutiesTab(host);
        else if (st.tab === 'reports') await renderReportsTab(host);
        else if (st.tab === 'notices') await renderNoticesTab(host);
        else await renderSettingsTab(host);
      } catch (err) {
        host.innerHTML = `<div class="card"><div class="empty"><h3>Section Load Error</h3><p>${esc(err.message)}</p></div></div>`;
      }
    }

    // ------------------------------------------------------------------------- 1. DASHBOARD
    async function renderDashTab(host) {
      const d = st.dash || {};
      const ttt = d.today_timetable || [];
      const duties = d.upcoming_duties || [];
      const tasks = d.pending_tasks || [];
      const notices = d.recent_notices || [];
      const ov = d.academic_overview || {};

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
              <strong>Quick Actions</strong>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button class="btn btn-primary btn-sm tp2-qa" data-go="stu_att">${ic('check')} Mark Student Attendance</button>
                <button class="btn btn-sm tp2-qa" data-go="exams">${ic('target')} Enter Examination Marks</button>
                <button class="btn btn-sm tp2-qa" data-go="att_leave">${ic('clock')} Apply for Leave</button>
                <button class="btn btn-sm tp2-qa" data-go="tt_duties">${ic('calendar')} View Timetable</button>
                <button class="btn btn-sm tp2-qa" data-go="academics">${ic('book')} Upload Lesson Plan</button>
              </div>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px">
            <div class="card" style="margin:0">
              <h4 style="margin-top:0">A. Today's Timetable (${ttt.length} Periods)</h4>
              <div style="overflow:auto">
                <table class="tbl"><thead><tr><th>Period</th><th>Time</th><th>Class &amp; Sec</th><th>Subject</th><th>Room</th><th>Status</th></tr></thead><tbody>
                  ${ttt.map((c) => `<tr>
                    <td><strong>P${c.period}</strong></td>
                    <td>${c.start_time ? `${esc(c.start_time)}–${esc(c.end_time)}` : '-'}</td>
                    <td>${esc(c.section_label)}</td>
                    <td>${esc(c.subject_name)}</td>
                    <td>${esc(c.room || '-')}</td>
                    <td><span class="badge ${badgeCls(c.status)}">${esc(c.status)}</span></td>
                  </tr>`).join('') || '<tr><td colspan="6" class="muted">No scheduled periods for today (or Sunday/unpublished).</td></tr>'}
                </tbody></table>
              </div>
            </div>

            <div class="card" style="margin:0">
              <h4 style="margin-top:0">D. Pending Tasks (${tasks.length})</h4>
              ${tasks.length ? tasks.map((t) => `
                <div style="padding:8px 0;border-bottom:1px solid var(--border,#e2e8f0);display:flex;justify-content:space-between;align-items:center;gap:8px">
                  <div>
                    <span class="badge ${badgeCls(t.priority)}">${esc(t.type.replace('_', ' '))}</span>
                    <strong style="margin-left:4px">${esc(t.title)}</strong>
                    <div class="muted" style="font-size:12px">${esc(t.detail)}</div>
                  </div>
                  <button class="btn btn-sm tp2-task-go" data-go="${esc(t.target_tab === 'stu_attendance' ? 'stu_att' : t.target_tab)}" data-sec="${t.section_id || ''}">Open</button>
                </div>`).join('') : '<p class="muted">All daily attendance, marks &amp; lesson plan tasks are up to date.</p>'}
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:14px">
            <div class="card" style="margin:0">
              <h4 style="margin-top:0">C. Upcoming Duties (${duties.length})</h4>
              ${duties.length ? duties.map((du) => `
                <div style="padding:7px 0;border-bottom:1px solid var(--border,#e2e8f0)">
                  <div><span class="badge">${esc(du.category.replace('_', ' '))}</span> <strong>${esc(du.title)}</strong></div>
                  <small class="muted">${esc(du.duty_date)} &bull; ${esc(du.time_window)} &bull; ${esc(du.location)}</small>
                </div>`).join('') : '<p class="muted">No upcoming examination, assembly, substitution or event duties.</p>'}
            </div>

            <div class="card" style="margin:0">
              <h4 style="margin-top:0">E. Recent School Notices (${notices.length})</h4>
              ${notices.slice(0, 6).map((n) => `
                <div style="padding:7px 0;border-bottom:1px solid var(--border,#e2e8f0)">
                  <div style="display:flex;justify-content:space-between;gap:6px">
                    <strong>${esc(n.title)}</strong>
                    <span class="badge ${n.is_acknowledged ? 'badge-ok' : 'badge-warn'}">${n.is_acknowledged ? 'Read' : 'Unread'}</span>
                  </div>
                  <small class="muted">${esc(n.category || 'GENERAL')} &bull; ${esc((n.body_text || '').slice(0, 100))}</small>
                </div>`).join('') || '<p class="muted">No active notices right now.</p>'}
            </div>

            <div class="card" style="margin:0">
              <h4 style="margin-top:0">F. Academic Overview</h4>
              <div style="margin-bottom:10px">
                <div style="display:flex;justify-content:space-between;font-size:13px"><strong>Syllabus Completion</strong><span>${ov.syllabus_completion_pct || 0}% (${ov.syllabus_completed_units || 0}/${ov.syllabus_total_units || 0} units)</span></div>
                <div style="height:10px;border-radius:6px;background:rgba(15,23,42,.08);overflow:hidden;margin-top:4px">
                  <div style="height:100%;width:${Math.min(100, ov.syllabus_completion_pct || 0)}%;background:linear-gradient(90deg,#3563f5,#7546f5)"></div>
                </div>
              </div>
              <strong>Upcoming / Active Examinations</strong>
              ${(ov.upcoming_exams || []).map((ex) => `<div style="padding:4px 0;border-bottom:1px solid var(--border,#e2e8f0)">${esc(ex.exam_name)} <span class="badge ${badgeCls(ex.status)}">${esc(ex.status)}</span></div>`).join('') || '<p class="muted">No active examinations mapped yet.</p>'}
            </div>
          </div>
        </div>`;

      $$('.tp2-qa, .tp2-task-go', host).forEach((b) => {
        b.onclick = () => {
          if (b.dataset.sec) st.stuSecId = b.dataset.sec;
          st.tab = b.dataset.go || 'dash';
          renderFrame();
        };
      });
    }

    // ------------------------------------------------------------------------- 2. MY PROFILE
    async function renderProfileTab(host) {
      const data = await api('GET', '/api/erp/portal/teacher/v2/profile');
      const p = data.profile || {};
      const asgs = data.assignments || [];
      const corr = data.correction_requests || [];
      const photoUrl = p.photo_doc_id ? `/api/erp/portal/teacher/v2/profile/photo?t=${Date.now()}` : '';

      host.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:14px">
          <div class="card" style="margin:0">
            <h4 style="margin-top:0">Official Identity (Admin Controlled)</h4>
            <div style="display:flex;gap:14px;align-items:center;margin-bottom:12px;flex-wrap:wrap">
              ${photoUrl ? `<img src="${esc(photoUrl)}" alt="Profile" style="width:74px;height:74px;border-radius:50%;object-fit:cover;border:2px solid #3563f5">` : '<div style="width:74px;height:74px;border-radius:50%;background:rgba(53,99,245,.15);display:grid;place-items:center;font-weight:700">Photo</div>'}
              <div>
                <strong style="font-size:16px">${esc(p.full_name)}</strong>
                <div class="muted">${esc(p.designation)} &bull; ${esc(p.department || 'Faculty')}</div>
                <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">
                  <label class="btn btn-sm" style="cursor:pointer">Upload Photo<input type="file" id="tp2-photo-inp" accept="image/png,image/jpeg" style="display:none"></label>
                  <button class="btn btn-sm btn-primary" id="tp2-chpwd-btn">Change Password</button>
                </div>
              </div>
            </div>
            <div style="overflow:auto">
              <table class="tbl"><tbody>
                <tr><th>Official Teacher Name</th><td><strong>${esc(p.full_name)}</strong></td></tr>
                <tr><th>Login Username</th><td>@${esc(p.username || '-')}</td></tr>
                <tr><th>Employee ID</th><td>${esc(p.employee_code || '-')}</td></tr>
                <tr><th>Official Designation</th><td>${esc(p.designation)}</td></tr>
                <tr><th>Subject</th><td>${esc(p.specialization_subject || '-')}</td></tr>
                <tr><th>Date of Joining</th><td>${esc(p.date_of_joining || '-')}</td></tr>
                <tr><th>Class Teacher</th><td>${p.is_class_teacher ? esc((p.class_teacher_sections || []).map((s) => s.section_label).join(', ')) : 'No'}</td></tr>
                <tr><th>Academic In-Charge</th><td>${p.is_academic_incharge ? 'Yes' : 'No'}</td></tr>
                <tr><th>Assigned Classes</th><td>${asgs.map((a) => `${esc(a.section_label)} (${esc(a.subject_name)})`).join(', ') || 'None'}</td></tr>
              </tbody></table>
            </div>
          </div>

          <div class="card" style="margin:0">
            <h4 style="margin-top:0">Edit Permitted Personal Details</h4>
            <form id="tp2-prof-form" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Assamese Name<input class="inp" name="full_name_as" value="${esc(p.full_name_as)}"></label>
              <label>Blood Group<input class="inp" name="blood_group" value="${esc(p.blood_group)}" placeholder="e.g. O+"></label>
              <label>Mobile Number<input class="inp" name="phone" value="${esc(p.phone)}"></label>
              <label>Email Address<input class="inp" type="email" name="email" value="${esc(p.email)}"></label>
              <label>Qualification<input class="inp" name="qualification" value="${esc(p.qualification)}"></label>
              <label>Emergency Contact<input class="inp" name="emergency_contact" value="${esc(p.emergency_contact)}"></label>
              <label style="grid-column:1/-1">Present Address<input class="inp" name="present_address" value="${esc(p.present_address)}"></label>
              <label style="grid-column:1/-1">Permanent Address<input class="inp" name="permanent_address" value="${esc(p.permanent_address)}"></label>
              <label>District<input class="inp" name="district" value="${esc(p.district)}"></label>
              <label>PIN Code<input class="inp" name="pin_code" value="${esc(p.pin_code)}"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:8px">
                <button type="submit" class="btn btn-primary">Save Personal Details</button>
              </div>
            </form>
            ${corr.length ? `<div style="margin-top:12px"><strong>Correction Request Log (${corr.length})</strong><div style="font-size:12px">${corr.slice(0, 4).map((c) => `<div>#${c.id}: <span class="badge ${badgeCls(c.status)}">${esc(c.status)}</span> ${esc(c.reason)}</div>`).join('')}</div></div>` : ''}
          </div>
        </div>`;

      $('#tp2-photo-inp', host).onchange = async (e) => {
        const f = e.target.files?.[0];
        if (!f) return;
        try {
          const b64 = await readB64(f);
          await api('POST', '/api/erp/portal/teacher/v2/profile/photo', { filename: f.name, content_base64: b64 });
          toast('Profile photo updated.', 'success');
          await loadDash();
          renderFrame();
        } catch (err) { toast(err.message, 'error'); }
      };

      $('#tp2-chpwd-btn', host).onclick = () => openChangePasswordModal();

      $('#tp2-prof-form', host).onsubmit = async (e) => {
        e.preventDefault();
        try {
          await api('PUT', '/api/erp/portal/teacher/v2/profile', Object.fromEntries(new FormData(e.target)));
          toast('Permitted personal details updated.', 'success');
          renderProfileTab(host);
        } catch (err) { toast(err.message, 'error'); }
      };
    }

    function openChangePasswordModal() {
      modal('Change Account Password', `
        <form id="tp2-pwd-form" style="display:grid;gap:10px">
          <label>Current Password *<input class="inp" type="password" name="current_password" required></label>
          <label>New Password *<input class="inp" type="password" name="new_password" required minlength="6"></label>
          <label>Confirm New Password *<input class="inp" type="password" name="confirm_password" required minlength="6"></label>
          <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Update Password</button></div>
        </form>`);
      const f = $('#tp2-pwd-form');
      if (f) {
        f.onsubmit = async (e) => {
          e.preventDefault();
          const fd = Object.fromEntries(new FormData(f));
          if (fd.new_password !== fd.confirm_password) { toast('New passwords do not match.', 'error'); return; }
          try {
            await api('POST', '/api/me/password', { current_password: fd.current_password, new_password: fd.new_password });
            closeModal();
            toast('Password changed successfully.', 'success');
          } catch (err) { toast(err.message, 'error'); }
        };
      }
    }

    // ------------------------------------------------------------------------- 3. MY ATTENDANCE & LEAVE
    async function renderAttLeaveTab(host) {
      const [att, lv] = await Promise.all([
        api('GET', `/api/erp/portal/teacher/v2/my-attendance?month=${encodeURIComponent(st.attMonth)}`),
        api('GET', '/api/erp/portal/teacher/v2/leaves'),
      ]);
      const bals = lv.balances || [];
      const leaves = lv.leaves || [];
      const ltypes = lv.leave_types || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Personal Attendance (${esc(att.month)}) &mdash; ${att.present_pct}%</h4>
                <small class="muted">${esc(att.formula)}</small>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                <input type="month" class="inp" id="tp2-att-mo" value="${esc(st.attMonth)}">
                <button class="btn btn-sm" id="tp2-att-pdf">${ic('printer')} PDF</button>
                <button class="btn btn-sm" id="tp2-att-xlsx">${ic('download')} Excel</button>
              </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:8px;margin-bottom:12px">
              <div class="card" style="margin:0;padding:10px"><small class="muted">Working Days</small><div style="font-size:18px;font-weight:700">${att.counted_working_days}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Present Equiv.</small><div style="font-size:18px;font-weight:700;color:#10b981">${att.present_count}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">On Leave</small><div style="font-size:18px;font-weight:700;color:#f59e0b">${att.leave_days}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Absent</small><div style="font-size:18px;font-weight:700;color:#ef4444">${att.absent_days}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Present %</small><div style="font-size:18px;font-weight:700;color:#3563f5">${att.present_pct}%</div></div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(115px,1fr));gap:6px;margin-bottom:12px">
              ${(att.calendar || []).map((c) => `
                <div style="padding:6px 8px;border:1px solid var(--border,#e2e8f0);border-radius:8px;font-size:11.5px;background:${c.is_sunday || c.holiday_title ? 'rgba(148,163,184,.08)' : '#fff'}">
                  <div style="display:flex;justify-content:space-between"><strong>${c.day} ${esc(c.weekday)}</strong><span class="badge ${badgeCls(c.status)}">${esc(c.status)}</span></div>
                  ${c.holiday_title ? `<div class="muted">${esc(c.holiday_title)}</div>` : ''}
                </div>`).join('')}
            </div>
            <details>
              <summary style="cursor:pointer;font-weight:600">Annual Attendance Summary (${att.annual_summary?.year}) &mdash; ${att.annual_summary?.present_pct}%</summary>
              <div style="overflow:auto;margin-top:8px">
                <table class="tbl"><thead><tr><th>Month</th><th>Working Days</th><th>Present</th><th>Leave</th><th>Absent</th><th>Present %</th></tr></thead><tbody>
                  ${(att.annual_summary?.months || []).map((m) => `<tr><td>${esc(m.month_label)}</td><td>${m.counted_working_days}</td><td>${m.present_days}</td><td>${m.leave_days}</td><td>${m.absent_days}</td><td>${m.present_pct}%</td></tr>`).join('')}
                </tbody></table>
              </div>
            </details>
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Leave Balances &amp; Applications (${leaves.length})</h4>
              <button class="btn btn-primary btn-sm" id="tp2-lv-new">+ Apply for Leave</button>
            </div>
            ${bals.length ? `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">${bals.map((b) => `<span class="badge">${esc(b.leave_code || b.leave_name)}: ${b.remaining_days} / ${b.allocated_days} days left</span>`).join('')}</div>` : ''}
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Type</th><th>Applied</th><th>Period</th><th>Days</th><th>Status</th><th>Approver Remarks</th><th>Actions</th></tr></thead><tbody>
                ${leaves.map((l) => `<tr>
                  <td><strong>${esc(l.leave_type)}</strong></td>
                  <td>${esc(l.application_date || String(l.created_at || '').slice(0, 10))}</td>
                  <td>${esc(l.start_date)} &rarr; ${esc(l.end_date)}</td>
                  <td>${l.days_count}</td>
                  <td><span class="badge ${badgeCls(l.status)}">${esc(l.status)}</span></td>
                  <td>${esc(l.returned_reason || l.review_note || l.reason || '-')}</td>
                  <td>
                    ${l.status === 'DRAFT' || l.status === 'RETURNED' ? `<button class="btn btn-sm btn-primary tp2-lv-sub" data-id="${l.id}">Submit</button>` : ''}
                    ${l.status === 'PENDING' || l.status === 'DRAFT' ? `<button class="btn btn-sm tp2-lv-can" data-id="${l.id}">Cancel</button>` : ''}
                    ${l.supporting_doc_id ? `<button class="btn btn-sm tp2-lv-doc" data-id="${l.supporting_doc_id}">Doc</button>` : ''}
                  </td>
                </tr>`).join('') || '<tr><td colspan="7" class="muted">No leave applications filed yet.</td></tr>'}
              </tbody></table>
            </div>
          </div>
        </div>`;

      $('#tp2-att-mo', host).onchange = (e) => { st.attMonth = e.target.value; renderAttLeaveTab(host); };
      $('#tp2-att-pdf', host).onclick = (e) => download(`/api/erp/portal/teacher/v2/my-attendance/export?month=${encodeURIComponent(st.attMonth)}&fmt=pdf`, e.currentTarget);
      $('#tp2-att-xlsx', host).onclick = (e) => download(`/api/erp/portal/teacher/v2/my-attendance/export?month=${encodeURIComponent(st.attMonth)}&fmt=xlsx`, e.currentTarget);
      $$('.tp2-lv-doc', host).forEach((b) => { b.onclick = (e) => download(`/api/erp/portal/teacher/v2/leaves/attachment/${b.dataset.id}`, e.currentTarget); });
      $$('.tp2-lv-sub', host).forEach((b) => {
        b.onclick = async () => {
          try {
            await api('PUT', `/api/erp/leaves/${b.dataset.id}`, { submit: true });
            toast('Leave application submitted.', 'success');
            await loadDash();
            renderAttLeaveTab(host);
          } catch (err) { toast(err.message, 'error'); }
        };
      });
      $$('.tp2-lv-can', host).forEach((b) => {
        b.onclick = async () => {
          if (!await confirmBox('Cancel Leave Application', 'Cancel this leave request?', 'Cancel Leave')) return;
          try {
            await api('POST', `/api/erp/leaves/${b.dataset.id}/cancel`, {});
            toast('Leave cancelled.', 'success');
            renderAttLeaveTab(host);
          } catch (err) { toast(err.message, 'error'); }
        };
      });
      $('#tp2-lv-new', host).onclick = () => {
        modal('Apply for Leave', `
          <form id="tp2-lv-form" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <label>Leave Type *<select class="inp" name="leave_type">${ltypes.map((t) => `<option value="${esc(t.code)}">${esc(t.name)} (${esc(t.code)})</option>`).join('')}</select></label>
            <label>Supporting Document (PDF/JPG/PNG)<input class="inp" type="file" name="file" accept=".pdf,.png,.jpg,.jpeg"></label>
            <label>Start Date *<input class="inp" type="date" name="start_date" required></label>
            <label>End Date *<input class="inp" type="date" name="end_date" required></label>
            <label>Number of Days (Auto if blank)<input class="inp" type="number" step="0.5" min="0.5" name="days_count"></label>
            <label>Remarks<input class="inp" name="remarks"></label>
            <label style="grid-column:1/-1">Reason for Leave *<textarea class="inp" name="reason" rows="2" required minlength="3"></textarea></label>
            <div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:8px">
              <button type="button" class="btn" id="tp2-lv-draft-btn">Save Draft</button>
              <button type="submit" class="btn btn-primary">Submit Leave Application</button>
            </div>
          </form>`);
        const f = $('#tp2-lv-form');
        const submitLeave = async (asDraft) => {
          const fd = Object.fromEntries(new FormData(f));
          try {
            let docId = null;
            const file = f.querySelector('input[type="file"]')?.files?.[0];
            if (file) {
              const b64 = await readB64(file);
              const up = await api('POST', '/api/erp/portal/teacher/v2/leaves/attachment', {
                filename: file.name, mime_type: file.type || 'application/pdf', content_base64: b64,
              });
              docId = up.document?.id || null;
            }
            await api('POST', '/api/erp/leaves', {
              leave_type: fd.leave_type, start_date: fd.start_date, end_date: fd.end_date,
              days_count: fd.days_count ? Number(fd.days_count) : undefined,
              reason: fd.reason, remarks: fd.remarks, supporting_doc_id: docId, as_draft: asDraft,
            });
            closeModal();
            toast(asDraft ? 'Leave draft saved.' : 'Leave application submitted.', 'success');
            await loadDash();
            renderAttLeaveTab(host);
          } catch (err) { toast(err.message, 'error'); }
        };
        $('#tp2-lv-draft-btn').onclick = () => submitLeave(true);
        f.onsubmit = (e) => { e.preventDefault(); submitLeave(false); };
      };
    }

    // ------------------------------------------------------------------------- 4. ACADEMIC MANAGEMENT
    async function renderAcademicsTab(host) {
      const asgs = st.dash?.academic_overview?.assigned_sections || [];
      const allAsgs = st.dash?.academic_overview?.assignments || [];
      const subTabs = [
        ['assigned', 'Assigned Classes & Subjects'],
        ['lessons', 'Lesson Plans'],
        ['syllabus', 'Syllabus Tracking'],
        ['activities', 'Classroom Activities'],
        ['materials', 'Learning Materials'],
        ['progress', 'Student Progress'],
      ];
      host.innerHTML = `
        <div class="card" style="margin-bottom:12px">
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${subTabs.map(([id, lbl]) => `<button class="btn btn-sm ${st.acadSub === id ? 'btn-primary' : ''}" data-asub="${id}">${esc(lbl)}</button>`).join('')}
          </div>
        </div>
        <div id="tp2-acad-body"></div>`;
      $$('[data-asub]', host).forEach((b) => { b.onclick = () => { st.acadSub = b.dataset.asub; renderAcademicsTab(host); }; });

      const subHost = $('#tp2-acad-body', host);
      if (st.acadSub === 'assigned') {
        subHost.innerHTML = `
          <div class="card"><h4 style="margin-top:0">My Assigned Classes, Sections &amp; Subjects</h4>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Class &amp; Section</th><th>Subject</th><th>Code</th><th>Periods / Week</th></tr></thead><tbody>
              ${allAsgs.map((a) => `<tr><td>${esc(a.section_label)}</td><td><strong>${esc(a.subject_name)}</strong></td><td>${esc(a.subject_code)}</td><td>${a.periods_per_week}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">No assignments linked.</td></tr>'}
            </tbody></table></div>
          </div>`;
      } else if (st.acadSub === 'lessons') {
        const res = await api('GET', '/api/erp/portal/teacher/v2/lesson-plans');
        const items = res.items || [];
        subHost.innerHTML = `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Lesson Plan Management (${items.length})</h4>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-sm" id="tp2-lp-pdf">${ic('printer')} PDF</button>
                <button class="btn btn-sm" id="tp2-lp-xlsx">${ic('download')} Excel</button>
                <button class="btn btn-primary btn-sm" id="tp2-lp-new">+ Create Lesson Plan</button>
              </div>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Class &amp; Subject</th><th>Chapter / Topic</th><th>Planned / Done</th><th>Status</th><th>Remarks</th><th>Actions</th></tr></thead><tbody>
              ${items.map((l) => `<tr>
                <td>${esc(l.section_label)}<br><small class="muted">${esc(l.subject_name)}</small></td>
                <td><strong>${esc(l.chapter)}</strong><br><small>${esc(l.topic)}</small></td>
                <td>${esc(l.planned_date || '-')} / ${esc(l.completion_date || '-')}</td>
                <td><span class="badge ${badgeCls(l.status)}">${esc(l.status)}</span></td>
                <td>${esc(l.reviewer_remarks || l.teacher_remarks || '-')}</td>
                <td>${(l.status === 'DRAFT' || l.status === 'RETURNED') ? `<button class="btn btn-sm btn-primary tp2-lp-sub" data-id="${l.id}">Submit</button>` : '-'}</td>
              </tr>`).join('') || '<tr><td colspan="6" class="muted">No lesson plans created yet.</td></tr>'}
            </tbody></table></div>
          </div>`;
        $('#tp2-lp-pdf', subHost).onclick = (e) => download('/api/erp/portal/teacher/v2/lesson-plans/export?fmt=pdf', e.currentTarget);
        $('#tp2-lp-xlsx', subHost).onclick = (e) => download('/api/erp/portal/teacher/v2/lesson-plans/export?fmt=xlsx', e.currentTarget);
        $$('.tp2-lp-sub', subHost).forEach((b) => {
          b.onclick = async () => {
            try { await api('POST', `/api/erp/portal/teacher/v2/lesson-plans/${b.dataset.id}/transition`, { action: 'SUBMIT' }); toast('Lesson plan submitted for review.', 'success'); renderAcademicsTab(host); }
            catch (err) { toast(err.message, 'error'); }
          };
        });
        $('#tp2-lp-new', subHost).onclick = () => {
          if (!allAsgs.length) { toast('No subject assignments found.', 'error'); return; }
          modal('Create Lesson Plan', `
            <form id="tp2-lp-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label style="grid-column:1/-1">Class &amp; Subject *<select class="inp" name="asg_idx">${allAsgs.map((a, i) => `<option value="${i}">${esc(a.section_label)} — ${esc(a.subject_name)}</option>`).join('')}</select></label>
              <label>Chapter *<input class="inp" name="chapter" required></label>
              <label>Topic *<input class="inp" name="topic" required></label>
              <label>Planned Date<input class="inp" type="date" name="planned_date"></label>
              <label>Assessment Method<input class="inp" name="assessment_method" placeholder="Quiz / Oral / Worksheet"></label>
              <label style="grid-column:1/-1">Learning Objectives<textarea class="inp" name="learning_objectives" rows="2"></textarea></label>
              <label>Methodology<input class="inp" name="methodology"></label>
              <label>Teaching-Learning Materials<input class="inp" name="tlm_materials"></label>
              <label style="grid-column:1/-1">Classroom Activities<input class="inp" name="classroom_activities"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Draft Plan</button></div>
            </form>`);
          const f = $('#tp2-lp-f');
          f.onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(f));
            const a = allAsgs[Number(fd.asg_idx)];
            try {
              await api('POST', '/api/erp/portal/teacher/v2/lesson-plans', { ...fd, section_id: a.section_id, subject_id: a.subject_id });
              closeModal(); toast('Lesson plan draft saved.', 'success'); renderAcademicsTab(host);
            } catch (err) { toast(err.message, 'error'); }
          };
        };
      } else if (st.acadSub === 'syllabus') {
        const res = await api('GET', '/api/erp/portal/teacher/v2/syllabus');
        const units = res.units || [];
        const sum = res.summary || [];
        subHost.innerHTML = `
          <div style="display:grid;gap:12px">
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px">
                <h4 style="margin:0">Syllabus Completion Summary</h4>
                <button class="btn btn-primary btn-sm" id="tp2-syl-new">+ Add / Update Syllabus Unit</button>
              </div>
              ${sum.map((s) => `
                <div style="margin-bottom:8px">
                  <div style="display:flex;justify-content:space-between;font-size:13px"><strong>${esc(s.section_label)} &mdash; ${esc(s.subject_name)}</strong><span>${s.completion_pct}% (${s.completed_topics}/${s.total_topics} topics &bull; ${s.completed_periods}/${s.planned_periods} periods)</span></div>
                  <div style="height:9px;border-radius:6px;background:rgba(15,23,42,.08);overflow:hidden;margin-top:3px"><div style="height:100%;width:${s.completion_pct}%;background:linear-gradient(90deg,#3563f5,#7546f5)"></div></div>
                </div>`).join('') || '<p class="muted">No syllabus units recorded yet.</p>'}
            </div>
            <div class="card">
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Section &amp; Subject</th><th>Unit</th><th>Periods</th><th>Status</th></tr></thead><tbody>
                ${units.map((u) => `<tr><td>${esc(u.section_label)} &bull; ${esc(u.subject_name)}</td><td>#${u.unit_no} ${esc(u.unit_title)}</td><td>${u.completed_periods}/${u.planned_periods}</td><td><span class="badge ${badgeCls(u.status)}">${esc(u.status)}</span></td></tr>`).join('') || '<tr><td colspan="4" class="muted">No units recorded.</td></tr>'}
              </tbody></table></div>
            </div>
          </div>`;
        $('#tp2-syl-new', subHost).onclick = () => {
          if (!allAsgs.length) { toast('No subject assignments found.', 'error'); return; }
          modal('Save Syllabus Unit', `
            <form id="tp2-syl-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label style="grid-column:1/-1">Class &amp; Subject *<select class="inp" name="asg_idx">${allAsgs.map((a, i) => `<option value="${i}">${esc(a.section_label)} — ${esc(a.subject_name)}</option>`).join('')}</select></label>
              <label>Unit No *<input class="inp" type="number" name="unit_no" value="1" min="1" required></label>
              <label>Unit / Chapter Title *<input class="inp" name="unit_title" required></label>
              <label>Planned Periods *<input class="inp" type="number" name="planned_periods" value="6" min="1"></label>
              <label>Completed Periods<input class="inp" type="number" name="completed_periods" value="0" min="0"></label>
              <label>Status<select class="inp" name="status"><option value="PENDING">PENDING</option><option value="IN_PROGRESS">IN_PROGRESS</option><option value="COMPLETED">COMPLETED</option></select></label>
              <label>Remarks<input class="inp" name="remarks"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Syllabus Unit</button></div>
            </form>`);
          const f = $('#tp2-syl-f');
          f.onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(f));
            const a = allAsgs[Number(fd.asg_idx)];
            try {
              await api('POST', '/api/erp/academics/syllabus', {
                section_id: a.section_id, subject_id: a.subject_id,
                unit_no: Number(fd.unit_no), unit_title: fd.unit_title,
                planned_periods: Number(fd.planned_periods), completed_periods: Number(fd.completed_periods),
                status: fd.status, remarks: fd.remarks,
              });
              closeModal(); toast('Syllabus progress saved.', 'success'); await loadDash(); renderAcademicsTab(host);
            } catch (err) { toast(err.message, 'error'); }
          };
        };
      } else if (st.acadSub === 'activities') {
        const res = await api('GET', '/api/erp/portal/teacher/v2/activities');
        const items = res.items || [];
        subHost.innerHTML = `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
              <h4 style="margin:0">Classroom Activities (${items.length})</h4>
              <button class="btn btn-primary btn-sm" id="tp2-ca-new">+ Record Activity</button>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Date</th><th>Section &amp; Subject</th><th>Title</th><th>Outcome</th><th>Attachment</th></tr></thead><tbody>
              ${items.map((a) => `<tr><td>${esc(a.activity_date)}</td><td>${esc(a.section_label)} &bull; ${esc(a.subject_name)}</td><td><strong>${esc(a.title)}</strong></td><td>${esc(a.learning_outcome || a.description || '-')}</td><td>${a.doc_id ? `<button class="btn btn-sm tp2-ca-dl" data-id="${a.id}">Download</button>` : '-'}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">No classroom activities logged yet.</td></tr>'}
            </tbody></table></div>
          </div>`;
        $$('.tp2-ca-dl', subHost).forEach((b) => { b.onclick = (e) => download(`/api/erp/portal/teacher/v2/activities/${b.dataset.id}/download`, e.currentTarget); });
        $('#tp2-ca-new', subHost).onclick = () => {
          if (!allAsgs.length) { toast('No subject assignments found.', 'error'); return; }
          modal('Record Classroom Activity', `
            <form id="tp2-ca-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label style="grid-column:1/-1">Class &amp; Subject *<select class="inp" name="asg_idx">${allAsgs.map((a, i) => `<option value="${i}">${esc(a.section_label)} — ${esc(a.subject_name)}</option>`).join('')}</select></label>
              <label>Activity Title *<input class="inp" name="title" required></label>
              <label>Activity Date *<input class="inp" type="date" name="activity_date" value="${esc(st.stuDate)}" required></label>
              <label>Participation<input class="inp" name="student_participation" placeholder="e.g. 38/40 students"></label>
              <label>Attachment (Optional)<input class="inp" type="file" name="file"></label>
              <label style="grid-column:1/-1">Description<textarea class="inp" name="description" rows="2"></textarea></label>
              <label style="grid-column:1/-1">Learning Outcome<input class="inp" name="learning_outcome"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Activity</button></div>
            </form>`);
          const f = $('#tp2-ca-f');
          f.onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(f));
            const a = allAsgs[Number(fd.asg_idx)];
            const payload = { ...fd, section_id: a.section_id, subject_id: a.subject_id };
            const file = f.querySelector('input[type="file"]')?.files?.[0];
            try {
              if (file) { payload.filename = file.name; payload.mime_type = file.type || 'application/pdf'; payload.content_base64 = await readB64(file); }
              await api('POST', '/api/erp/portal/teacher/v2/activities', payload);
              closeModal(); toast('Classroom activity recorded.', 'success'); renderAcademicsTab(host);
            } catch (err) { toast(err.message, 'error'); }
          };
        };
      } else if (st.acadSub === 'materials') {
        const ov = await api('GET', '/api/erp/portal/teacher/overview');
        const mats = ov.materials || [];
        subHost.innerHTML = `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
              <h4 style="margin:0">Worksheets &amp; Learning Materials (${mats.length})</h4>
              <button class="btn btn-primary btn-sm" id="tp2-mat-new">+ Upload Material / Worksheet</button>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Type</th><th>Title</th><th>Section &amp; Subject</th><th>File</th></tr></thead><tbody>
              ${mats.map((m) => `<tr><td><span class="badge">${esc(m.material_type)}</span></td><td><strong>${esc(m.title)}</strong><br><small class="muted">${esc(m.description || '')}</small></td><td>${esc(m.section_label)} &bull; ${esc(m.subject_name)}</td><td>${m.doc_id ? `<button class="btn btn-sm tp2-mat-dl" data-id="${m.id}">Download</button>` : '-'}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">No materials uploaded yet.</td></tr>'}
            </tbody></table></div>
          </div>`;
        $$('.tp2-mat-dl', subHost).forEach((b) => { b.onclick = (e) => download(`/api/erp/portal/materials/${b.dataset.id}/download`, e.currentTarget); });
        $('#tp2-mat-new', subHost).onclick = () => {
          if (!allAsgs.length) { toast('No assignments found.', 'error'); return; }
          modal('Upload Learning Material / Worksheet', `
            <form id="tp2-mat-f" style="display:grid;gap:10px">
              <label>Class &amp; Subject *<select class="inp" name="asg_idx">${allAsgs.map((a, i) => `<option value="${i}">${esc(a.section_label)} — ${esc(a.subject_name)}</option>`).join('')}</select></label>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                <label>Material Type<select class="inp" name="material_type"><option value="WORKSHEET">WORKSHEET</option><option value="NOTES">NOTES</option><option value="SYLLABUS_GUIDE">SYLLABUS_GUIDE</option><option value="LAB_MANUAL">LAB_MANUAL</option><option value="LINK">LINK</option></select></label>
                <label>Title *<input class="inp" name="title" required></label>
              </div>
              <label>Description<textarea class="inp" name="description" rows="2"></textarea></label>
              <label>Attach File (PDF / DOCX / Image)<input class="inp" type="file" name="file"></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Publish Material</button></div>
            </form>`);
          const f = $('#tp2-mat-f');
          f.onsubmit = async (e) => {
            e.preventDefault();
            const fd = Object.fromEntries(new FormData(f));
            const a = allAsgs[Number(fd.asg_idx)];
            const payload = { section_id: a.section_id, subject_id: a.subject_id, material_type: fd.material_type, title: fd.title, description: fd.description };
            const file = f.querySelector('input[type="file"]')?.files?.[0];
            try {
              if (file) { payload.filename = file.name; payload.mime_type = file.type || 'application/pdf'; payload.content_base64 = await readB64(file); }
              await api('POST', '/api/erp/portal/materials', payload);
              closeModal(); toast('Material published.', 'success'); renderAcademicsTab(host);
            } catch (err) { toast(err.message, 'error'); }
          };
        };
      } else {
        const secId = st.stuSecId || (asgs[0]?.section_id || '');
        const res = await api('GET', `/api/erp/portal/teacher/v2/student-progress${secId ? `?section_id=${encodeURIComponent(secId)}` : ''}`);
        const sts = res.students || [];
        const secAsgs = allAsgs.filter((a) => String(a.section_id) === String(res.section_id));
        subHost.innerHTML = `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Student Academic Progress ${res.is_class_teacher_for_section ? '<span class="badge badge-ok">Class Teacher Full Overview</span>' : ''}</h4>
              </div>
              <select class="inp" id="tp2-prog-sec">${asgs.map((s) => `<option value="${s.section_id}" ${String(s.section_id) === String(res.section_id) ? 'selected' : ''}>${esc(s.section_label)}</option>`).join('')}</select>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Roll</th><th>Student</th><th>Assessment Marks</th><th>Progress &amp; Remarks</th><th>Update</th></tr></thead><tbody>
              ${sts.map((s) => `<tr>
                <td>${esc(s.roll_no)}</td>
                <td><strong>${esc(s.full_name)}</strong><br><small class="muted">${esc(s.student_uid)}</small></td>
                <td>${s.marks.slice(0, 4).map((m) => `<div>${esc(m.subject_name)}: <b>${m.total_marks}/${m.max_total}</b> (${esc(m.grade)})</div>`).join('') || '<span class="muted">No marks yet</span>'}</td>
                <td>${s.progress_notes.slice(0, 2).map((n) => `<div><span class="badge ${badgeCls(n.learning_progress)}">${esc(n.learning_progress)}</span> ${esc(n.teacher_remarks || '')}</div>`).join('') || '-'}</td>
                <td><button class="btn btn-sm tp2-prog-ed" data-eid="${s.enrolment_id}" data-name="${esc(s.full_name)}">Add Remark</button></td>
              </tr>`).join('') || '<tr><td colspan="5" class="muted">No active students found.</td></tr>'}
            </tbody></table></div>
          </div>`;
        $('#tp2-prog-sec', subHost).onchange = (e) => { st.stuSecId = e.target.value; renderAcademicsTab(host); };
        $$('.tp2-prog-ed', subHost).forEach((b) => {
          b.onclick = () => {
            if (!secAsgs.length && !allAsgs.length) { toast('No subject context found.', 'error'); return; }
            const subOpts = secAsgs.length ? secAsgs : allAsgs;
            modal(`Progress Note: ${b.dataset.name}`, `
              <form id="tp2-pn-f" style="display:grid;gap:10px">
                <label>Subject *<select class="inp" name="subject_id">${subOpts.map((a) => `<option value="${a.subject_id}">${esc(a.subject_name)}</option>`).join('')}</select></label>
                <label>Progress Rating<select class="inp" name="learning_progress"><option value="EXCELLENT">EXCELLENT</option><option value="GOOD">GOOD</option><option value="SATISFACTORY" selected>SATISFACTORY</option><option value="NEEDS_IMPROVEMENT">NEEDS_IMPROVEMENT</option></select></label>
                <label>Assessment Summary<input class="inp" name="assessment_summary"></label>
                <label>Teacher Remarks<textarea class="inp" name="teacher_remarks" rows="2"></textarea></label>
                <label>Improvement Support Notes<input class="inp" name="improvement_notes"></label>
                <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Progress Note</button></div>
              </form>`);
            const f = $('#tp2-pn-f');
            f.onsubmit = async (e) => {
              e.preventDefault();
              try {
                await api('POST', '/api/erp/portal/teacher/v2/student-progress', {
                  ...Object.fromEntries(new FormData(f)),
                  enrolment_id: Number(b.dataset.eid),
                  section_id: Number(res.section_id),
                });
                closeModal(); toast('Student progress updated.', 'success'); renderAcademicsTab(host);
              } catch (err) { toast(err.message, 'error'); }
            };
          };
        });
      }
    }

    // ------------------------------------------------------------------------- 5. STUDENT ATTENDANCE
    async function renderStudentAttendanceTab(host) {
      const secs = st.dash?.academic_overview?.assigned_sections || [];
      if (!secs.length) { host.innerHTML = '<div class="card"><p class="muted">No sections assigned to you.</p></div>'; return; }
      const sid = st.stuSecId || String(secs[0].section_id);
      const [daily, mon] = await Promise.all([
        api('GET', `/api/erp/attendance/students/daily?section_id=${encodeURIComponent(sid)}&date=${encodeURIComponent(st.stuDate)}`),
        api('GET', `/api/erp/portal/teacher/v2/student-monitoring?section_id=${encodeURIComponent(sid)}&month=${encodeURIComponent(st.stuMonth)}&threshold=${st.stuThr}`),
      ]);
      const items = daily.items || [];
      const below = mon.below_threshold_students || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <label>Section<select class="inp" id="tp2-sa-sec">${secs.map((s) => `<option value="${s.section_id}" ${String(s.section_id) === String(sid) ? 'selected' : ''}>${esc(s.section_label)}</option>`).join('')}</select></label>
                <label>Date<input type="date" class="inp" id="tp2-sa-date" value="${esc(st.stuDate)}"></label>
                <label>Alert Threshold %<input type="number" class="inp" id="tp2-sa-thr" value="${st.stuThr}" style="width:90px"></label>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-sm" id="tp2-sa-allp">Mark All Present</button>
                <button class="btn btn-sm" id="tp2-sa-alla">Mark All Absent</button>
                <button class="btn btn-sm" id="tp2-sa-draft">Save Draft</button>
                <button class="btn btn-primary btn-sm" id="tp2-sa-sub">Submit Attendance</button>
              </div>
            </div>
            <div style="margin-bottom:8px"><input class="inp" id="tp2-sa-reason" placeholder="Correction Reason (required only if editing already submitted register)" style="width:100%"></div>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Roll</th><th>Student</th><th>Status</th><th>Remarks</th></tr></thead><tbody>
                ${items.map((s) => `<tr data-eid="${s.enrolment_id}">
                  <td><strong>${esc(s.roll_no)}</strong></td>
                  <td>${esc(s.full_name)}<br><small class="muted">${esc(s.student_uid)}</small></td>
                  <td><select class="inp tp2-sa-sel">${['PRESENT', 'ABSENT', 'LATE', 'ON_LEAVE', 'EXCUSED'].map((v) => `<option value="${v}" ${(s.att_status || 'PRESENT') === v ? 'selected' : ''}>${v}</option>`).join('')}</select></td>
                  <td><input class="inp tp2-sa-rem" value="${esc(s.remarks || '')}" placeholder="Note"></td>
                </tr>`).join('') || '<tr><td colspan="4" class="muted">No active enrolled students found.</td></tr>'}
              </tbody></table>
            </div>
          </div>

          <div class="card">
            <h4 style="margin-top:0">Monthly Attendance Monitor (${esc(st.stuMonth)}) &mdash; Below ${st.stuThr}% Threshold (${below.length})</h4>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Roll</th><th>Student</th><th>Present / Marked</th><th>Absences</th><th>Attendance %</th><th>Status</th></tr></thead><tbody>
              ${(mon.items || []).map((m) => `<tr>
                <td>${esc(m.roll_no)}</td><td><strong>${esc(m.full_name)}</strong></td>
                <td>${m.present_days || 0} / ${m.days_marked || 0}</td>
                <td>${m.absent_days || 0}</td>
                <td>${m.attendance_pct}%</td>
                <td>${m.below_threshold ? `<span class="badge badge-warn">Below ${st.stuThr}% Threshold</span>` : '<span class="badge badge-ok">Normal</span>'}</td>
              </tr>`).join('') || '<tr><td colspan="6" class="muted">No monthly register data yet.</td></tr>'}
            </tbody></table></div>
          </div>
        </div>`;

      $('#tp2-sa-sec', host).onchange = (e) => { st.stuSecId = e.target.value; renderStudentAttendanceTab(host); };
      $('#tp2-sa-date', host).onchange = (e) => { st.stuDate = e.target.value; renderStudentAttendanceTab(host); };
      $('#tp2-sa-thr', host).onchange = (e) => { st.stuThr = Number(e.target.value || 75); renderStudentAttendanceTab(host); };
      $('#tp2-sa-allp', host).onclick = () => $$('.tp2-sa-sel', host).forEach((s) => { s.value = 'PRESENT'; });
      $('#tp2-sa-alla', host).onclick = async () => {
        if (!await confirmBox('Mark All Absent', 'Set every student in this section to ABSENT?', 'Mark All Absent')) return;
        $$('.tp2-sa-sel', host).forEach((s) => { s.value = 'ABSENT'; });
      };
      const saveAtt = async (mode) => {
        const recs = $$('tr[data-eid]', host).map((tr) => ({
          enrolment_id: Number(tr.dataset.eid),
          status: $('.tp2-sa-sel', tr).value,
          remarks: $('.tp2-sa-rem', tr).value.trim(),
        }));
        try {
          await api('POST', '/api/erp/portal/teacher/v2/student-attendance', {
            section_id: Number(sid), att_date: st.stuDate, register_status: mode,
            correction_reason: $('#tp2-sa-reason', host).value.trim(), records: recs,
          });
          toast(mode === 'DRAFT' ? 'Attendance saved as draft.' : 'Student attendance submitted.', 'success');
          await loadDash();
          renderStudentAttendanceTab(host);
        } catch (err) { toast(err.message, 'error'); }
      };
      $('#tp2-sa-draft', host).onclick = () => saveAtt('DRAFT');
      $('#tp2-sa-sub', host).onclick = () => saveAtt('SUBMITTED');
    }

    // ------------------------------------------------------------------------- 6. EXAMINATION & MARKS
    async function renderExamsTab(host) {
      const ws = await api('GET', `/api/erp/portal/teacher/v2/exams${st.examId ? `?exam_id=${encodeURIComponent(st.examId)}` : ''}`);
      const exams = ws.exams || [];
      if (!exams.length) { host.innerHTML = '<div class="card"><p class="muted">No examinations scheduled for your assigned subjects yet.</p></div>'; return; }
      st.examId = String(ws.selected_exam_id);
      const papers = ws.papers || [];
      if (!st.examPaperId || !papers.some((p) => String(p.id) === String(st.examPaperId))) {
        const edP = papers.find((p) => p.can_edit_marks) || papers[0];
        st.examPaperId = edP ? String(edP.id) : '';
      }

      let sheet = { exam_subject: {}, items: [] };
      if (st.examPaperId) {
        sheet = await api('GET', `/api/erp/exams/subjects/${st.examPaperId}/marks`);
      }
      const es = sheet.exam_subject || {};
      const mrows = sheet.items || [];
      const tabRows = ws.tabulation || [];
      const subStats = ws.analytics?.subject_stats || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Examination Routine &amp; Paper Status</h4>
              <select class="inp" id="tp2-ex-sel">${exams.map((x) => `<option value="${x.id}" ${String(x.id) === String(st.examId) ? 'selected' : ''}>${esc(x.exam_name)} (${esc(x.status)})</option>`).join('')}</select>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Date &amp; Time</th><th>Room</th><th>Section</th><th>Subject</th><th>Max</th><th>Workflow</th><th>Action</th></tr></thead><tbody>
              ${papers.map((p) => `<tr>
                <td>${esc(p.exam_date || 'TBA')} ${esc(p.start_time || '')}</td>
                <td>${esc(p.room_no || '-')}</td>
                <td>${esc(p.section_label)}</td>
                <td><strong>${esc(p.subject_name)}</strong>${p.instructions ? `<br><small class="muted">Note: ${esc(p.instructions)}</small>` : ''}</td>
                <td>${p.max_total}</td>
                <td><span class="badge ${badgeCls(p.submission_status || 'DRAFT')}">${esc(p.submission_status || 'DRAFT')}</span></td>
                <td>
                  <button class="btn btn-sm tp2-ex-open" data-id="${p.id}">Marks Sheet</button>
                  ${p.can_edit_marks && ['DRAFT', 'RETURNED'].includes((p.submission_status || 'DRAFT').toUpperCase()) ? `<button class="btn btn-sm btn-primary tp2-ex-sub" data-id="${p.id}">Submit</button>` : ''}
                </td>
              </tr>`).join('')}
            </tbody></table></div>
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Marks Entry: ${esc(es.section_label || '-')} &mdash; ${esc(es.subject_name || '-')}</h4>
                <small class="muted">Max Total: ${es.max_total || 100} (Theory: ${es.max_theory || 80} / Prac: ${es.max_practical || 0} / Int: ${es.max_internal || 20})</small>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <input class="inp" id="tp2-mk-reason" placeholder="Correction reason (if editing saved marks)">
                <button class="btn btn-primary btn-sm" id="tp2-mk-save">Save Draft Marks</button>
              </div>
            </div>
            <div style="overflow:auto"><table class="tbl"><thead><tr><th>Roll</th><th>Student</th><th>Theory</th><th>Practical</th><th>Internal</th><th>Status</th><th>Total</th><th>Grade</th></tr></thead><tbody>
              ${mrows.map((r) => `<tr data-enid="${r.enrolment_id}">
                <td>${esc(r.roll_no)}</td>
                <td><strong>${esc(r.full_name)}</strong></td>
                <td><input class="inp tp2-mk-th" type="number" step="0.5" min="0" max="${es.max_theory || 100}" value="${r.theory_marks ?? 0}" style="width:72px"></td>
                <td><input class="inp tp2-mk-pr" type="number" step="0.5" min="0" max="${es.max_practical || 100}" value="${r.practical_marks ?? 0}" style="width:72px"></td>
                <td><input class="inp tp2-mk-in" type="number" step="0.5" min="0" max="${es.max_internal || 100}" value="${r.internal_marks ?? 0}" style="width:72px"></td>
                <td><select class="inp tp2-mk-st">${['PRESENT', 'ABSENT', 'EXEMPTED'].map((v) => `<option value="${v}" ${(r.mark_status || 'PRESENT') === v ? 'selected' : ''}>${v}</option>`).join('')}</select></td>
                <td><b>${r.total_marks ?? 0}</b></td>
                <td><span class="badge">${esc(r.grade || '-')}</span></td>
              </tr>`).join('') || '<tr><td colspan="8" class="muted">Select a paper above to enter marks.</td></tr>'}
            </tbody></table></div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:14px">
            <div class="card" style="margin:0">
              <h4 style="margin-top:0">Subject Result Analysis</h4>
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Subject</th><th>App.</th><th>Pass %</th><th>Mean</th><th>High / Low</th></tr></thead><tbody>
                ${subStats.map((s) => `<tr><td>${esc(s.subject_name)} (${esc(s.section_label)})</td><td>${s.appeared}</td><td>${s.pass_pct}%</td><td>${s.mean}</td><td>${s.highest} / ${s.lowest}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">No marks entered yet.</td></tr>'}
              </tbody></table></div>
            </div>
            <div class="card" style="margin:0">
              <h4 style="margin-top:0">Authorized Student Performance (${tabRows.length})</h4>
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Roll</th><th>Student</th><th>Subjects</th></tr></thead><tbody>
                ${tabRows.slice(0, 12).map((t) => `<tr><td>${esc(t.roll_no)}</td><td><strong>${esc(t.full_name)}</strong></td><td>${(t.subjects || []).map((s) => `${esc(s.subject_name)}: ${s.total_marks} (${esc(s.grade)})`).join(', ') || '-'}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No tabulation rows yet.</td></tr>'}
              </tbody></table></div>
            </div>
          </div>
        </div>`;

      $('#tp2-ex-sel', host).onchange = (e) => { st.examId = e.target.value; st.examPaperId = ''; renderExamsTab(host); };
      $$('.tp2-ex-open', host).forEach((b) => { b.onclick = () => { st.examPaperId = b.dataset.id; renderExamsTab(host); }; });
      $$('.tp2-ex-sub', host).forEach((b) => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/exam-v2/subjects/${b.dataset.id}/transition`, { action: 'SUBMIT' }); toast('Paper marks submitted for verification.', 'success'); await loadDash(); renderExamsTab(host); }
          catch (err) { toast(err.message, 'error'); }
        };
      });
      $('#tp2-mk-save', host).onclick = async () => {
        const recs = $$('tr[data-enid]', host).map((tr) => ({
          enrolment_id: Number(tr.dataset.enid),
          theory_marks: Number($('.tp2-mk-th', tr).value || 0),
          practical_marks: Number($('.tp2-mk-pr', tr).value || 0),
          internal_marks: Number($('.tp2-mk-in', tr).value || 0),
          status: $('.tp2-mk-st', tr).value,
        }));
        try {
          await api('POST', '/api/erp/portal/teacher/v2/exams/marks', {
            exam_subject_id: Number(st.examPaperId), correction_reason: $('#tp2-mk-reason', host).value.trim(), records: recs,
          });
          toast('Marks saved cleanly.', 'success');
          renderExamsTab(host);
        } catch (err) { toast(err.message, 'error'); }
      };
    }

    // ------------------------------------------------------------------------- 7. TIMETABLE & DUTIES
    async function renderTimetableDutiesTab(host) {
      const td = await api('GET', '/api/erp/portal/teacher/v2/timetable-duties');
      const slots = td.slots || [];
      const byKey = {};
      slots.forEach((s) => { byKey[`${s.day}_${s.period}`] = s; });
      const periods = [1, 2, 3, 4, 5, 6, 7, 8];
      const dow = new Date().getDay() - 1;
      const daySlots = slots.filter((s) => s.day === (dow >= 0 && dow < 6 ? dow : 0));

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">My Official Timetable</h4>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-sm ${st.ttMode === 'day' ? 'btn-primary' : ''}" id="tp2-tt-day">Day View</button>
                <button class="btn btn-sm ${st.ttMode === 'week' ? 'btn-primary' : ''}" id="tp2-tt-week">Week View</button>
                <button class="btn btn-sm" id="tp2-tt-pdf">${ic('printer')} Download PDF</button>
              </div>
            </div>
            ${st.ttMode === 'day' ? `
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Period</th><th>Time</th><th>Section</th><th>Subject</th><th>Room</th></tr></thead><tbody>
                ${daySlots.map((s) => `<tr><td><strong>P${s.period}</strong></td><td>${s.start_time ? `${esc(s.start_time)}–${esc(s.end_time)}` : '-'}</td><td>${esc(s.section_label)}</td><td>${esc(s.subject_name)}</td><td>${esc(s.room || '-')}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">No classes scheduled for today.</td></tr>'}
              </tbody></table></div>` : `
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Day</th>${periods.map((p) => `<th>P${p}</th>`).join('')}</tr></thead><tbody>
                ${DAYS.map((dn, di) => `<tr><td><strong>${dn}</strong></td>${periods.map((p) => {
                  const c = byKey[`${di}_${p}`];
                  return c ? `<td><strong>${esc(c.subject_name)}</strong><br><small class="muted">${esc(c.section_label)}</small></td>` : '<td class="muted">&mdash;</td>';
                }).join('')}</tr>`).join('')}
              </tbody></table></div>`}
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Official Duty Assignments (Read-Only)</h4>
              <small class="muted">${esc(td.read_only_notice)}</small>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:12px">
              <div><strong>Examination Invigilation Duties (${td.invigilation_duties.length})</strong>${td.invigilation_duties.map((x) => `<div style="padding:5px 0;border-bottom:1px solid var(--border,#e2e8f0)">${esc(x.exam_name)} &bull; <b>${esc(x.role_type)}</b><br><small class="muted">${esc(x.duty_date)} ${esc(x.start_time)}–${esc(x.end_time)} &bull; ${esc(x.room_no)}</small></div>`).join('') || '<p class="muted">None assigned.</p>'}</div>
              <div><strong>Assembly Duties (${td.assembly_duties.length})</strong>${td.assembly_duties.map((x) => `<div style="padding:5px 0;border-bottom:1px solid var(--border,#e2e8f0)"><b>${esc(x.duty_title)}</b><br><small class="muted">${esc(x.start_date)} &bull; ${esc(x.location_or_room || 'Campus')}</small></div>`).join('') || '<p class="muted">None assigned.</p>'}</div>
              <div><strong>Substitution Duties (${td.substitution_duties.length})</strong>${td.substitution_duties.map((x) => `<div style="padding:5px 0;border-bottom:1px solid var(--border,#e2e8f0)"><b>${esc(x.section_label || '')} P${x.period}</b> (${esc(x.sub_date)})<br><small class="muted">For ${esc(x.absent_teacher_name)} &bull; ${esc(x.status)}</small></div>`).join('') || '<p class="muted">None assigned.</p>'}</div>
              <div><strong>School Event Responsibilities (${td.event_duties.length})</strong>${td.event_duties.map((x) => `<div style="padding:5px 0;border-bottom:1px solid var(--border,#e2e8f0)"><b>${esc(x.duty_title)}</b><br><small class="muted">${esc(x.start_date)} &bull; ${esc(x.status)}</small></div>`).join('') || '<p class="muted">None assigned.</p>'}</div>
            </div>
          </div>
        </div>`;

      $('#tp2-tt-day', host).onclick = () => { st.ttMode = 'day'; renderTimetableDutiesTab(host); };
      $('#tp2-tt-week', host).onclick = () => { st.ttMode = 'week'; renderTimetableDutiesTab(host); };
      $('#tp2-tt-pdf', host).onclick = (e) => download('/api/erp/portal/teacher/v2/timetable/pdf', e.currentTarget);
    }

    // ------------------------------------------------------------------------- 8. REPORTS & DOCUMENTS
    async function renderReportsTab(host) {
      const [catRes, rpt] = await Promise.all([
        api('GET', '/api/erp/portal/teacher/v2/reports/catalog'),
        api('GET', `/api/erp/portal/teacher/v2/reports/${encodeURIComponent(st.reportCode)}?month=${encodeURIComponent(st.attMonth)}${st.stuSecId ? `&section_id=${encodeURIComponent(st.stuSecId)}` : ''}`),
      ]);
      const cat = catRes.items || [];
      const secs = st.dash?.academic_overview?.assigned_sections || [];

      host.innerHTML = `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin-bottom:12px">
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <label>Report<select class="inp" id="tp2-rp-code">${cat.map((c) => `<option value="${esc(c.code)}" ${c.code === st.reportCode ? 'selected' : ''}>${esc(c.code)}: ${esc(c.title)}</option>`).join('')}</select></label>
              <label>Section<select class="inp" id="tp2-rp-sec"><option value="">All Assigned</option>${secs.map((s) => `<option value="${s.section_id}" ${String(s.section_id) === String(st.stuSecId) ? 'selected' : ''}>${esc(s.section_label)}</option>`).join('')}</select></label>
              <label>Search<input class="inp" id="tp2-rp-q" placeholder="Filter table..."></label>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="btn btn-sm" id="tp2-rp-pdf">${ic('printer')} PDF</button>
              <button class="btn btn-sm" id="tp2-rp-xlsx">${ic('download')} Excel</button>
              <button class="btn btn-sm" id="tp2-rp-csv">CSV</button>
            </div>
          </div>
          <div style="margin-bottom:8px"><strong>${esc(rpt.title)}</strong> &mdash; <small class="muted">${esc(rpt.academic_session)} &bull; ${esc(rpt.totals)}</small></div>
          <div style="overflow:auto">
            <table class="tbl">
              <thead><tr>${(rpt.headers || []).map((h) => `<th>${esc(h)}</th>`).join('')}</tr></thead>
              <tbody id="tp2-rp-tbody">${(rpt.rows || []).map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${Math.max(1, (rpt.headers || []).length)}" class="muted">No matching records.</td></tr>`}</tbody>
            </table>
          </div>
        </div>`;

      const expUrl = (fmt) => `/api/erp/portal/teacher/v2/reports/${encodeURIComponent(st.reportCode)}/export?fmt=${fmt}&month=${encodeURIComponent(st.attMonth)}${st.stuSecId ? `&section_id=${encodeURIComponent(st.stuSecId)}` : ''}`;
      $('#tp2-rp-code', host).onchange = (e) => { st.reportCode = e.target.value; renderReportsTab(host); };
      $('#tp2-rp-sec', host).onchange = (e) => { st.stuSecId = e.target.value; renderReportsTab(host); };
      $('#tp2-rp-q', host).oninput = async (e) => {
        const res = await api('GET', `/api/erp/portal/teacher/v2/reports/${encodeURIComponent(st.reportCode)}?month=${encodeURIComponent(st.attMonth)}&q=${encodeURIComponent(e.target.value)}${st.stuSecId ? `&section_id=${encodeURIComponent(st.stuSecId)}` : ''}`);
        $('#tp2-rp-tbody', host).innerHTML = (res.rows || []).map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${Math.max(1, (res.headers || []).length)}" class="muted">No matching rows.</td></tr>`;
      };
      $('#tp2-rp-pdf', host).onclick = (e) => download(expUrl('pdf'), e.currentTarget);
      $('#tp2-rp-xlsx', host).onclick = (e) => download(expUrl('xlsx'), e.currentTarget);
      $('#tp2-rp-csv', host).onclick = (e) => download(expUrl('csv'), e.currentTarget);
    }

    // ------------------------------------------------------------------------- 9. NOTICES & NOTIFICATIONS
    async function renderNoticesTab(host) {
      const res = await api('GET', '/api/erp/portal/teacher/v2/notifications');
      const notices = res.notices || [];
      const notifs = res.notifications || [];

      host.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:14px">
          <div class="card" style="margin:0">
            <h4 style="margin-top:0">Official School Notices (${notices.length} &bull; ${res.unread_notices_count} Unread)</h4>
            ${notices.map((n) => `
              <div style="padding:10px 0;border-bottom:1px solid var(--border,#e2e8f0)">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                  <strong>${esc(n.title)}</strong>
                  <button class="btn btn-sm ${n.is_acknowledged ? '' : 'btn-primary'} tp2-n-ack" data-id="${n.id}">${n.is_acknowledged ? 'Acknowledged' : 'Acknowledge Read'}</button>
                </div>
                <small class="muted">${esc(n.category)} &bull; ${esc(n.published_at || n.created_at || '')}</small>
                <div style="margin-top:4px;font-size:13px">${esc(n.body_text || '')}</div>
              </div>`).join('') || '<p class="muted">No published notices.</p>'}
          </div>
          <div class="card" style="margin:0">
            <h4 style="margin-top:0">Personal Alerts Feed (${res.unread_notifications_count} Unread)</h4>
            ${notifs.map((a) => `
              <div style="padding:10px 0;border-bottom:1px solid var(--border,#e2e8f0)">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                  <strong>${esc(a.title)}</strong>
                  ${a.is_read ? '<span class="badge badge-ok">Read</span>' : `<button class="btn btn-sm tp2-al-rd" data-key="${esc(a.notif_key)}">Mark Read</button>`}
                </div>
                <small class="muted">${esc(a.category)} &bull; ${esc(a.created_at || '')}</small>
                <div style="margin-top:4px;font-size:13px">${esc(a.message)}</div>
              </div>`).join('') || '<p class="muted">No notifications right now.</p>'}
          </div>
        </div>`;

      $$('.tp2-n-ack', host).forEach((b) => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/comm/announcements/${b.dataset.id}/ack`, { acknowledge: true }); toast('Notice acknowledged.', 'success'); await loadDash(); renderNoticesTab(host); }
          catch (err) { toast(err.message, 'error'); }
        };
      });
      $$('.tp2-al-rd', host).forEach((b) => {
        b.onclick = async () => {
          try { await api('POST', '/api/erp/portal/teacher/v2/notifications/read', { notif_key: b.dataset.key }); toast('Alert marked as read.', 'success'); renderNoticesTab(host); }
          catch (err) { toast(err.message, 'error'); }
        };
      });
    }

    // ------------------------------------------------------------------------- 10. SETTINGS
    async function renderSettingsTab(host) {
      const res = await api('GET', '/api/erp/portal/teacher/v2/settings');
      const s = res.settings || {};
      host.innerHTML = `
        <div class="card" style="max-width:640px">
          <h4 style="margin-top:0">Teacher Workspace Preferences &amp; Security</h4>
          <form id="tp2-set-form" style="display:grid;gap:10px">
            <label><input type="checkbox" name="notify_notices" ${s.notify_notices !== 0 ? 'checked' : ''}> Notify on New School Notices</label>
            <label><input type="checkbox" name="notify_leaves" ${s.notify_leaves !== 0 ? 'checked' : ''}> Notify on Leave Approvals / Returns</label>
            <label><input type="checkbox" name="notify_marks" ${s.notify_marks !== 0 ? 'checked' : ''}> Notify on Marks Submission &amp; Returns</label>
            <label><input type="checkbox" name="notify_duties" ${s.notify_duties !== 0 ? 'checked' : ''}> Notify on Duty &amp; Substitution Assignments</label>
            <label><input type="checkbox" name="notify_lesson_plans" ${s.notify_lesson_plans !== 0 ? 'checked' : ''}> Notify on Lesson Plan Reviews</label>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Language Preference<select class="inp" name="language_pref"><option value="en" ${s.language_pref === 'en' ? 'selected' : ''}>English</option><option value="as" ${s.language_pref === 'as' ? 'selected' : ''}>Assamese (অসমীয়া)</option></select></label>
              <label>Theme Preference<select class="inp" name="theme_pref"><option value="system" ${s.theme_pref === 'system' ? 'selected' : ''}>Portal Default</option><option value="light" ${s.theme_pref === 'light' ? 'selected' : ''}>Light</option><option value="dark" ${s.theme_pref === 'dark' ? 'selected' : ''}>Dark</option></select></label>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px">
              <button type="button" class="btn btn-sm" id="tp2-set-pwd">Change Account Password</button>
              <button type="submit" class="btn btn-primary">Save Preferences</button>
            </div>
          </form>
        </div>`;

      $('#tp2-set-pwd', host).onclick = () => openChangePasswordModal();
      $('#tp2-set-form', host).onsubmit = async (e) => {
        e.preventDefault();
        const f = e.target;
        try {
          await api('PUT', '/api/erp/portal/teacher/v2/settings', {
            notify_notices: f.notify_notices.checked,
            notify_leaves: f.notify_leaves.checked,
            notify_marks: f.notify_marks.checked,
            notify_duties: f.notify_duties.checked,
            notify_lesson_plans: f.notify_lesson_plans.checked,
            language_pref: f.language_pref.value,
            theme_pref: f.theme_pref.value,
          });
          toast('Preferences saved.', 'success');
        } catch (err) { toast(err.message, 'error'); }
      };
    }

    renderFrame();
  }

  window.renderTeacherPortalV2 = renderTeacherPortalV2;
})();
