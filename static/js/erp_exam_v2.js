/* Complete Examination Management Hub v2 — Schedule, Conflict Engine, Seat Plan, Duties, Tabulation, Analytics, Report Cards & 28 Reports */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ANIM_KEY = 'fghs_exam_anim_enabled';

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
    if (['PUBLISHED', 'APPROVED', 'LOCKED', 'PASS', 'PASSED', 'COMPLETED', 'ACTIVE', 'PRESENT', 'VALIDATED'].includes(u)) return 'badge-ok';
    if (['FAIL', 'ABSENT', 'CONFLICT', 'ERROR', 'EXCUSED', 'ARCHIVED'].includes(u)) return 'badge-err';
    if (['DRAFT', 'SUBMITTED', 'VERIFIED', 'PENDING', 'WARNING', 'ASSIGNED', 'EXEMPTED'].includes(u)) return 'badge-warn';
    return '';
  }

  let owlCtrl = null;
  function setOwl(root, st, text) {
    if (owlCtrl && typeof owlCtrl.setState === 'function') owlCtrl.setState(st);
    const bub = $('#exv2-owl-say', root);
    if (bub && text) bub.textContent = text;
  }

  async function renderExamManagementHub(stageEl, acadMeta) {
    const B = window.PortalBridge || {};
    const { api, download, toast, modal, closeModal, esc, ic, getUser, getMeta } = B;
    if (!api) {
      stageEl.innerHTML = '<div class="empty"><h3>Portal Bridge unavailable</h3></div>';
      return;
    }
    const user = (typeof getUser === 'function' ? getUser() : null) || {};
    const meta = (typeof getMeta === 'function' ? getMeta() : null) || {};
    const role = user.role || '';
    const isCoord = ['super_admin', 'principal', 'academic', 'office'].includes(role);
    const isAdmin = ['super_admin', 'principal', 'academic'].includes(role);
    const isPrincipal = ['super_admin', 'principal'].includes(role);
    const sections = acadMeta?.sections || meta.sections || [];
    const subjects = acadMeta?.subjects || meta.subjects || [];
    const sessions = meta.sessions || acadMeta?.sessions || [];
    const activeSess = sessions.find(s => s.is_active) || sessions[0];

    const st = {
      subTab: 'dash',
      sessionId: activeSess ? String(activeSess.id) : '',
      classId: '',
      examType: '',
      examId: '',
      reportCode: 'EXR13',
      dash: null,
      cats: null,
    };

    async function load() {
      const qs = new URLSearchParams();
      if (st.sessionId) qs.set('session_id', st.sessionId);
      if (st.classId) qs.set('class_id', st.classId);
      if (st.examType) qs.set('exam_type', st.examType);
      const [d, c] = await Promise.all([
        api('GET', `/api/erp/exam-v2/dashboard?${qs.toString()}`),
        api('GET', `/api/erp/exam-v2/catalogs${st.examId ? `?exam_id=${encodeURIComponent(st.examId)}` : ''}`),
      ]);
      st.dash = d;
      st.cats = c;
      if (!st.examId && (d.exams || []).length) {
        st.examId = String(d.exams[0].id);
      }
    }

    try {
      await load();
    } catch (e) {
      stageEl.innerHTML = `<div class="empty"><h3>Examination Hub Load Error</h3><p>${esc(e.message)}</p></div>`;
      return;
    }

    function renderShell() {
      const d = st.dash || {};
      const c = st.cats || {};
      const k = d.kpis || {};
      const animOn = animEnabled();
      const exams = d.exams || [];

      stageEl.innerHTML = `
        <div class="exv2-root">
          <div class="stu-hub-hero" style="margin-bottom:14px">
            <div class="stu-hub-hero-grid">
              <div class="stu-owl-panel">
                <div id="exv2-owl-stage" style="width:108px;min-height:112px;margin:0 auto"></div>
                <div id="exv2-owl-say" style="margin-top:6px;font-size:12px;color:#e0e7ff;line-height:1.35">
                  Namaste! Plan exam routines, generate seat plans &amp; duties, verify marks, and publish official report cards.
                </div>
              </div>
              <div style="display:flex;flex-direction:column;gap:10px">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px">
                  <div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#fde047;font-weight:700">
                      Fuleswari Girls' HS School, Sivasagar &bull; Integrated Examination Control
                    </div>
                    <h3 style="margin:2px 0 4px;color:#fff;font-size:21px">Examination Management System (Classes VI&ndash;XII)</h3>
                    <p style="margin:0;color:#c7d2fe;font-size:12.5px">Schedules, Conflict Checks, Seating, 8-Type Duties, Marks Verification, Result Analysis &amp; 28 Official Reports</p>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                    <select id="exv2-sel-exam" aria-label="Selected Examination" style="padding:7px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.45);color:#fff;max-width:230px">
                      ${exams.length ? exams.map(x => `<option value="${x.id}" ${String(x.id) === String(st.examId) ? 'selected' : ''}>${esc(x.exam_name)} (${esc(x.status)})</option>`).join('') : '<option value="">-- No Exams Created --</option>'}
                    </select>
                    <button id="exv2-btn-anim" class="btn btn-sm" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">
                      Animations: ${animOn ? 'ON' : 'OFF'}
                    </button>
                    ${isAdmin ? '<button id="exv2-new-exam" class="btn btn-sm" style="background:#fde047;color:#1e1b4b;border-color:#fde047;font-weight:700">+ Create Exam</button>' : ''}
                  </div>
                </div>

                <div class="stu-hub-kpis" style="grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px">
                  <div class="stu-kpi-glass"><small>Total Exams</small><strong data-count-to="${k.total_examinations || 0}">${k.total_examinations || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Upcoming</small><strong data-count-to="${k.upcoming_examinations || 0}">${k.upcoming_examinations || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Ongoing</small><strong data-count-to="${k.ongoing_examinations || 0}">${k.ongoing_examinations || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Completed</small><strong data-count-to="${k.completed_examinations || 0}">${k.completed_examinations || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Registered Students</small><strong data-count-to="${k.total_students_registered || 0}">${k.total_students_registered || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Marks Completion</small><strong>${Number(k.marks_entry_completion_pct || 0).toFixed(1)}%</strong></div>
                  <div class="stu-kpi-glass"><small>Pending Papers</small><strong data-count-to="${k.pending_marks_entry || 0}">${k.pending_marks_entry || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Awaiting Approval</small><strong data-count-to="${k.results_awaiting_approval || 0}">${k.results_awaiting_approval || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Published</small><strong data-count-to="${k.results_published || 0}">${k.results_published || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Pass Percentage</small><strong>${Number(k.class_pass_percentage || 0).toFixed(1)}%</strong></div>
                </div>
              </div>
            </div>
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:space-between;align-items:center;margin-bottom:14px">
            <div style="display:flex;gap:6px;flex-wrap:wrap" id="exv2-subnav">
              ${[
                ['dash', '1. Dashboard & Routine'],
                ['seating', '2. Seat Plan & Duties'],
                ['tabulation', '3. Marks Verification & Tabulation'],
                ['analytics', '4. Result Processing & Analytics'],
                ['reports', '5. Report Cards & 28 Reports'],
              ].map(([id, lbl]) => `
                <button class="btn btn-sm ${st.subTab === id ? 'btn-primary' : ''}" data-exv2-tab="${id}">${esc(lbl)}</button>
              `).join('')}
            </div>
            <div style="display:flex;gap:6px;align-items:center">
              <select id="exv2-flt-cls" class="inp" style="padding:5px 8px">
                <option value="">All Classes</option>
                ${(c.classes || []).map(cl => `<option value="${cl.id}" ${String(cl.id) === st.classId ? 'selected' : ''}>${esc(cl.name)}</option>`).join('')}
              </select>
              <select id="exv2-flt-type" class="inp" style="padding:5px 8px">
                <option value="">All Exam Types</option>
                ${(c.exam_types || []).map(et => `<option value="${esc(et.code)}" ${et.code === st.examType ? 'selected' : ''}>${esc(et.label)}</option>`).join('')}
              </select>
            </div>
          </div>

          <div id="exv2-body"></div>
        </div>`;

      owlCtrl = null;
      if (window.SmartOwl && $('#exv2-owl-stage', stageEl)) {
        owlCtrl = window.SmartOwl.mount($('#exv2-owl-stage', stageEl), {
          size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2000, showBubble: false,
        });
      }
      runCountUps(stageEl);

      $('#exv2-btn-anim', stageEl).addEventListener('click', () => {
        localStorage.setItem(ANIM_KEY, animEnabled() ? '0' : '1');
        renderShell();
      });
      $('#exv2-sel-exam', stageEl).addEventListener('change', e => {
        st.examId = e.target.value;
        renderActiveSubTab();
      });
      $('#exv2-flt-cls', stageEl).addEventListener('change', async e => {
        st.classId = e.target.value;
        await load();
        renderShell();
      });
      $('#exv2-flt-type', stageEl).addEventListener('change', async e => {
        st.examType = e.target.value;
        await load();
        renderShell();
      });
      $$('[data-exv2-tab]', stageEl).forEach(btn => {
        btn.addEventListener('click', () => {
          st.subTab = btn.dataset.exv2Tab;
          $$('[data-exv2-tab]', stageEl).forEach(b => b.classList.toggle('btn-primary', b.dataset.exv2Tab === st.subTab));
          renderActiveSubTab();
        });
      });

      const newEx = $('#exv2-new-exam', stageEl);
      if (newEx && modal) {
        newEx.addEventListener('click', () => openCreateExamModal());
      }

      renderActiveSubTab();
    }

    function openCreateExamModal() {
      const c = st.cats || {};
      modal('Create New Examination (Classes VI–XII)', `
        <form id="exv2-ce-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <label style="grid-column:span 2">Examination Name *<input class="inp" name="exam_name" required placeholder="Annual Examination 2026-27"></label>
          <label>Exam Type *<select class="inp" name="exam_type">${(c.exam_types || []).map(x => `<option value="${esc(x.code)}">${esc(x.label)}</option>`).join('')}</select></label>
          <label>Target Class<select class="inp" name="class_id"><option value="">All Classes</option>${(c.classes || []).map(cl => `<option value="${cl.id}">${esc(cl.name)}</option>`).join('')}</select></label>
          <label>Stream (Optional)<input class="inp" name="stream_name" placeholder="Arts / Science / Commerce"></label>
          <label>Coordinator<select class="inp" name="coordinator_id"><option value="">-- Select --</option>${(c.teachers || []).map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}</select></label>
          <label>Start Date<input class="inp" type="date" name="start_date"></label>
          <label>End Date<input class="inp" type="date" name="end_date"></label>
          <label style="grid-column:span 2">Remarks<input class="inp" name="remarks"></label>
          <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Create Examination</button></div>
        </form>`);
      const f = $('#exv2-ce-f');
      f.addEventListener('submit', async e => {
        e.preventDefault();
        const b = Object.fromEntries(new FormData(f).entries());
        b.session_id = st.sessionId ? Number(st.sessionId) : null;
        try {
          setOwl(stageEl, 'working', 'Creating examination...');
          const res = await api('POST', '/api/erp/exam-v2/exams', b);
          closeModal();
          st.examId = String(res.exam.id);
          toast(`Created ${res.exam.exam_name}.`, 'ok');
          setOwl(stageEl, 'success', 'Examination created cleanly.');
          await load();
          renderShell();
        } catch (err) { setOwl(stageEl, 'error', err.message); toast(err.message, 'err'); }
      });
    }

    async function renderActiveSubTab() {
      const host = $('#exv2-body', stageEl);
      if (!host) return;
      host.innerHTML = B.renderLoading ? B.renderLoading('Loading examination data...') : '<div class="card">Loading...</div>';
      try {
        if (st.subTab === 'dash') await renderDashRoutineTab(host);
        else if (st.subTab === 'seating') await renderSeatingDutiesTab(host);
        else if (st.subTab === 'tabulation') await renderTabulationWorkflowTab(host);
        else if (st.subTab === 'analytics') await renderAnalyticsRulesTab(host);
        else await renderReportsCardsTab(host);
      } catch (err) {
        host.innerHTML = `<div class="card"><h3>Error</h3><p class="muted">${esc(err.message)}</p></div>`;
      }
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 1: DASHBOARD, EXAM SCHEDULE & ROUTINE CONFLICT BUILDER
    // -------------------------------------------------------------------------
    async function renderDashRoutineTab(host) {
      const d = st.dash || {};
      const eid = st.examId;
      let log = { routine: [] };
      let val = { valid: true, conflicts: [], warnings: [] };
      let vers = [];
      if (eid) {
        [log, val, { items: vers }] = await Promise.all([
          api('GET', `/api/erp/exams/${eid}/logistics`),
          api('GET', `/api/erp/exam-v2/exams/${eid}/routine/validate`),
          api('GET', `/api/erp/exam-v2/exams/${eid}/routine/versions`),
        ]);
      }

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:14px">
            <div class="card">
              <h4 style="margin-top:0">Upcoming &amp; Ongoing Examinations</h4>
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Code</th><th>Examination</th><th>Type</th><th>Dates</th><th>Result Status</th></tr></thead><tbody>
                ${(d.exams || []).slice(0, 8).map(ex => `<tr>
                  <td>${esc(ex.exam_code || ex.id)}</td>
                  <td><strong>${esc(ex.exam_name)}</strong><br><small class="muted">${esc(ex.class_name || 'All Classes')} ${esc(ex.stream_name)}</small></td>
                  <td>${esc(ex.exam_type)}</td>
                  <td>${esc(ex.start_date || '-')} &rarr; ${esc(ex.end_date || '-')}</td>
                  <td><span class="badge ${badgeCls(ex.result_status)}">${esc(ex.result_status || 'PENDING')}</span></td>
                </tr>`).join('') || '<tr><td colspan="5" class="muted">No examinations created yet. Click + Create Exam above.</td></tr>'}
              </tbody></table></div>
            </div>

            <div class="card">
              <h4 style="margin-top:0">Pending Marks Submission Queue (${(d.pending_marks || []).length})</h4>
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Class/Sec</th><th>Subject</th><th>Entered</th><th>Workflow</th></tr></thead><tbody>
                ${(d.pending_marks || []).slice(0, 8).map(p => `<tr>
                  <td>${esc(p.section_label)}</td><td>${esc(p.subject_name)}</td>
                  <td>${p.entered_count}/${p.expected_count}</td>
                  <td><span class="badge ${badgeCls(p.submission_status)}">${esc(p.submission_status)}</span></td>
                </tr>`).join('') || '<tr><td colspan="4" class="muted">No pending subject marks entries.</td></tr>'}
              </tbody></table></div>
            </div>
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Examination Routine Builder &amp; Conflict Validator</h4>
                <small class="muted">${val.valid ? 'No routine conflicts detected.' : `${val.conflict_count} critical conflict(s) detected.`}</small>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${eid && isCoord ? '<button class="btn btn-sm" id="exv2-add-slot">+ Add Routine Paper</button>' : ''}
                ${eid ? '<button class="btn btn-sm" id="exv2-val-rt">Validate Conflicts</button>' : ''}
                ${eid && isAdmin ? '<button class="btn btn-sm btn-primary" id="exv2-pub-rt">Publish Routine</button>' : ''}
              </div>
            </div>

            ${(val.conflicts?.length || val.warnings?.length) ? `
              <div style="margin-bottom:10px;display:flex;gap:6px;flex-wrap:wrap">
                ${(val.conflicts || []).map(cf => `<span class="badge badge-err">${esc(cf.message)}</span>`).join('')}
                ${(val.warnings || []).map(w => `<span class="badge badge-warn">${esc(w.message)}</span>`).join('')}
              </div>` : ''}

            <div style="overflow:auto">
              <table class="tbl"><thead><tr>
                <th>Date</th><th>Time</th><th>Class/Sec</th><th>Subject</th><th>Mode</th><th>Room</th><th>Max / Pass</th><th>Action</th>
              </tr></thead><tbody>
                ${(log.routine || []).map(r => `<tr>
                  <td><strong>${esc(r.exam_date || 'TBD')}</strong></td>
                  <td>${esc(r.start_time || '-')} - ${esc(r.end_time || '-')}</td>
                  <td>${esc(r.section_label)}</td>
                  <td><strong>${esc(r.subject_name)}</strong> ${r.subject_code ? `(${esc(r.subject_code)})` : ''}</td>
                  <td>${esc(r.exam_mode || 'THEORY')}</td>
                  <td>${esc(r.room_no || 'TBD')}</td>
                  <td>${r.max_total} / ${r.pass_marks}</td>
                  <td>${isAdmin ? `<button class="btn btn-sm" data-del-slot="${r.id}">Remove</button>` : '-'}</td>
                </tr>`).join('') || '<tr><td colspan="8" class="muted">No papers scheduled in routine yet.</td></tr>'}
              </tbody></table>
            </div>
            ${vers.length ? `<div style="margin-top:8px;font-size:12px" class="muted">Published Versions: ${vers.map(v => `v${v.version_no} (${v.created_at})`).join(' &bull; ')}</div>` : ''}
          </div>
        </div>`;

      const addSlot = $('#exv2-add-slot', host);
      if (addSlot && modal) {
        addSlot.addEventListener('click', () => {
          const rooms = st.cats?.rooms || [];
          modal('Add Subject Paper to Examination Routine', `
            <form id="exv2-slot-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Class &amp; Section *<select class="inp" name="section_id">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></label>
              <label>Subject *<select class="inp" name="subject_id">${subjects.map(s => `<option value="${s.id}">${esc(s.name)}</option>`).join('')}</select></label>
              <label>Exam Date *<input class="inp" type="date" name="exam_date" required></label>
              <label>Room / Venue<input class="inp" name="room_no" list="exv2-rm-dl" placeholder="Room 101"></label>
              <label>Start Time<input class="inp" type="time" name="start_time" value="09:30"></label>
              <label>End Time<input class="inp" type="time" name="end_time" value="12:30"></label>
              <label>Exam Mode<select class="inp" name="exam_mode"><option value="THEORY">THEORY</option><option value="PRACTICAL">PRACTICAL</option><option value="BOTH">THEORY + PRACTICAL</option><option value="INTERNAL">INTERNAL</option></select></label>
              <label>Max Theory<input class="inp" type="number" name="max_theory" value="80"></label>
              <label>Max Practical<input class="inp" type="number" name="max_practical" value="0"></label>
              <label>Max Internal<input class="inp" type="number" name="max_internal" value="20"></label>
              <label>Pass Marks<input class="inp" type="number" name="pass_marks" value="30"></label>
              <label>Duration (mins)<input class="inp" type="number" name="duration_mins" value="180"></label>
              <datalist id="exv2-rm-dl">${rooms.map(r => `<option value="${esc(r.room_no)}"></option>`).join('')}</datalist>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Routine Slot</button></div>
            </form>`);
          const f = $('#exv2-slot-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('POST', `/api/erp/exam-v2/exams/${eid}/routine-slot`, Object.fromEntries(new FormData(f).entries()));
              closeModal();
              toast('Routine slot saved.', 'ok');
              await load();
              renderActiveSubTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const valBtn = $('#exv2-val-rt', host);
      if (valBtn) {
        valBtn.addEventListener('click', async () => {
          const r = await api('GET', `/api/erp/exam-v2/exams/${eid}/routine/validate`);
          toast(r.valid ? 'Routine validated: 0 conflicts.' : `Found ${r.conflict_count} conflict(s).`, r.valid ? 'ok' : 'err');
          renderActiveSubTab();
        });
      }

      const pubBtn = $('#exv2-pub-rt', host);
      if (pubBtn) {
        pubBtn.addEventListener('click', async () => {
          try {
            const r = await api('POST', `/api/erp/exam-v2/exams/${eid}/routine/publish`, {});
            toast(`Published routine version v${r.version_no}.`, 'ok');
            await load();
            renderActiveSubTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      }

      $$('[data-del-slot]', host).forEach(b => {
        b.addEventListener('click', async () => {
          try {
            await api('DELETE', `/api/erp/exam-v2/routine-slots/${b.dataset.delSlot}`);
            toast('Slot removed.', 'ok');
            renderActiveSubTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      });
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 2: SEAT PLAN & 8-TYPE EXAM DUTIES
    // -------------------------------------------------------------------------
    async function renderSeatingDutiesTab(host) {
      const eid = st.examId;
      if (!eid) {
        host.innerHTML = '<div class="card"><p class="muted">Create or select an examination first.</p></div>';
        return;
      }
      const [seatData, dutyData] = await Promise.all([
        api('GET', `/api/erp/exam-v2/exams/${eid}/seat-plan`),
        api('GET', `/api/erp/exam-v2/exams/${eid}/duties`),
      ]);
      const seats = seatData.seating || [];
      const sVal = seatData.validation || {};
      const duties = dutyData.items || [];
      const rooms = st.cats?.rooms || [];
      const modes = st.cats?.seating_modes || [];
      const dTypes = st.cats?.duty_types || [];
      const teachers = st.cats?.teachers || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Examination Seat Plan (${seats.length} Assigned &bull; ${sVal.unassigned_count || 0} Unassigned)</h4>
                <small class="muted">${sVal.valid ? 'Seat plan passes duplicate and room-capacity checks.' : (sVal.errors || []).join('; ')}</small>
              </div>
              ${isCoord ? `
                <div style="display:flex;gap:6px;flex-wrap:wrap">
                  <button class="btn btn-sm" id="exv2-add-room">+ Configure Room</button>
                  <button class="btn btn-sm btn-primary" id="exv2-gen-seats">Generate Seat Plan</button>
                </div>` : ''}
            </div>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr>
                <th>Room</th><th>Seat No</th><th>Date / Session</th><th>Class/Sec</th><th>Roll</th><th>Student Name</th><th>Mode</th><th>Edit</th>
              </tr></thead><tbody>
                ${seats.map(s => `<tr>
                  <td><strong>${esc(s.room_no)}</strong></td>
                  <td>${esc(s.seat_no)}</td>
                  <td>${esc(s.seat_date || '-')} (${esc(s.exam_session || 'MORNING')})</td>
                  <td>${esc(s.section_label)}</td>
                  <td>${esc(s.roll_no)}</td>
                  <td>${esc(s.full_name)}</td>
                  <td>${esc(s.arrangement_mode || 'SECTION_WISE')}</td>
                  <td>${isCoord ? `<button class="btn btn-sm" data-ed-seat="${s.id}">Move</button>` : '-'}</td>
                </tr>`).join('') || '<tr><td colspan="8" class="muted">No seating generated yet.</td></tr>'}
              </tbody></table>
            </div>
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Examination Invigilation &amp; Supervision Duties (${duties.length})</h4>
              ${isCoord ? `
                <div style="display:flex;gap:6px;flex-wrap:wrap">
                  <button class="btn btn-sm" id="exv2-auto-duty">Auto-Allocate Invigilators</button>
                  <button class="btn btn-sm btn-primary" id="exv2-add-duty">+ Assign Duty</button>
                </div>` : ''}
            </div>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr>
                <th>Date</th><th>Session / Time</th><th>Room</th><th>Teacher</th><th>Duty Type</th><th>Reporting</th><th>Status</th><th>Action</th>
              </tr></thead><tbody>
                ${duties.map(d => `<tr>
                  <td>${esc(d.duty_date)}</td>
                  <td>${esc(d.exam_session || 'MORNING')} (${esc(d.start_time)}-${esc(d.end_time)})</td>
                  <td><strong>${esc(d.room_no)}</strong></td>
                  <td>${esc(d.teacher_name)}</td>
                  <td>${esc(d.role_type)}</td>
                  <td>${esc(d.reporting_time || '09:00')}</td>
                  <td><span class="badge ${badgeCls(d.duty_status)}">${esc(d.duty_status || 'ASSIGNED')}</span></td>
                  <td style="white-space:nowrap">
                    ${isCoord && d.duty_status !== 'COMPLETED' ? `<button class="btn btn-sm" data-cmp-duty="${d.id}">Complete</button>` : ''}
                    ${isCoord ? `<button class="btn btn-sm" data-del-duty="${d.id}">Remove</button>` : ''}
                  </td>
                </tr>`).join('') || '<tr><td colspan="8" class="muted">No exam duties assigned yet.</td></tr>'}
              </tbody></table>
            </div>
          </div>
        </div>`;

      const addRm = $('#exv2-add-room', host);
      if (addRm && modal) {
        addRm.addEventListener('click', () => {
          modal('Configure Examination Room Geometry', `
            <form id="exv2-rm-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Room No *<input class="inp" name="room_no" required placeholder="Room 109"></label>
              <label>Room Name *<input class="inp" name="room_name" required placeholder="Science Hall"></label>
              <label>Rows<input class="inp" type="number" name="rows_count" value="5" min="1"></label>
              <label>Columns<input class="inp" type="number" name="cols_count" value="6" min="1"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Room</button></div>
            </form>`);
          const f = $('#exv2-rm-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try { await api('POST', '/api/erp/exam-v2/rooms', Object.fromEntries(new FormData(f).entries())); closeModal(); toast('Room saved.', 'ok'); await load(); renderActiveSubTab(); }
            catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const genSt = $('#exv2-gen-seats', host);
      if (genSt && modal) {
        genSt.addEventListener('click', () => {
          modal('Generate Automated Seat Plan', `
            <form id="exv2-gs-f" style="display:grid;gap:10px">
              <label>Section *<select class="inp" name="section_id">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></label>
              <label>Arrangement Mode<select class="inp" name="arrangement_mode">${modes.map(m => `<option value="${esc(m.code)}">${esc(m.label)}</option>`).join('')}</select></label>
              <label>Target Room<select class="inp" name="room_no">${rooms.map(r => `<option value="${esc(r.room_no)}">${esc(r.room_no)} (Cap: ${r.total_capacity})</option>`).join('')}</select></label>
              <label>Exam Session<select class="inp" name="exam_session"><option>MORNING</option><option>AFTERNOON</option></select></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Generate Seats</button></div>
            </form>`);
          const f = $('#exv2-gs-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              const res = await api('POST', `/api/erp/exam-v2/exams/${eid}/seat-plan/generate`, Object.fromEntries(new FormData(f).entries()));
              closeModal();
              toast(`Generated seat plan v${res.version_no} (${res.seating.length} seats).`, 'ok');
              renderActiveSubTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      $$('[data-ed-seat]', host).forEach(b => b.addEventListener('click', async () => {
        const sno = window.prompt('Enter new seat number / label (e.g. Room 102-R1C1):');
        if (!sno) return;
        const rno = sno.includes('-') ? sno.split('-')[0] : '';
        try { await api('POST', `/api/erp/exam-v2/seat-plan/${b.dataset.edSeat}`, { room_no: rno || undefined, seat_no: sno }); toast('Seat updated.', 'ok'); renderActiveSubTab(); }
        catch (err) { toast(err.message, 'err'); }
      }));

      const autoDuty = $('#exv2-auto-duty', host);
      if (autoDuty) {
        autoDuty.addEventListener('click', async () => {
          try {
            const res = await api('POST', `/api/erp/exam-v2/exams/${eid}/duties/auto-allocate`, {});
            toast(`Auto-allocated ${res.assigned} invigilation duties.`, 'ok');
            renderActiveSubTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      }

      const addDuty = $('#exv2-add-duty', host);
      if (addDuty && modal) {
        addDuty.addEventListener('click', () => {
          modal('Assign Examination Duty', `
            <form id="exv2-ad-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label style="grid-column:span 2">Teacher *<select class="inp" name="teacher_id">${teachers.map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}</select></label>
              <label>Duty Type<select class="inp" name="role_type">${dTypes.map(d => `<option value="${esc(d.code)}">${esc(d.label)}</option>`).join('')}</select></label>
              <label>Room / Venue *<input class="inp" name="room_no" value="Room 101" required></label>
              <label>Duty Date *<input class="inp" type="date" name="duty_date" required></label>
              <label>Reporting Time<input class="inp" type="time" name="reporting_time" value="09:00"></label>
              <label>Start Time<input class="inp" type="time" name="start_time" value="09:30"></label>
              <label>End Time<input class="inp" type="time" name="end_time" value="12:30"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Assign Duty</button></div>
            </form>`);
          const f = $('#exv2-ad-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('POST', `/api/erp/exam-v2/exams/${eid}/duties`, Object.fromEntries(new FormData(f).entries()));
              closeModal();
              toast('Exam duty assigned.', 'ok');
              renderActiveSubTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      $$('[data-cmp-duty]', host).forEach(b => b.addEventListener('click', async () => {
        try { await api('POST', `/api/erp/exam-v2/duties/${b.dataset.cmpDuty}/status`, { duty_status: 'COMPLETED' }); toast('Duty marked completed.', 'ok'); renderActiveSubTab(); }
        catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-del-duty]', host).forEach(b => b.addEventListener('click', async () => {
        try { await api('DELETE', `/api/erp/exam-v2/duties/${b.dataset.delDuty}`); toast('Duty removed.', 'ok'); renderActiveSubTab(); }
        catch (err) { toast(err.message, 'err'); }
      }));
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 3: MARKS WORKFLOW, TABULATION & GRACE
    // -------------------------------------------------------------------------
    async function renderTabulationWorkflowTab(host) {
      const eid = st.examId;
      if (!eid) {
        host.innerHTML = '<div class="card"><p class="muted">Select or create an examination first.</p></div>';
        return;
      }
      const tab = await api('GET', `/api/erp/exam-v2/exams/${eid}/tabulation`);
      const papers = tab.papers || [];
      const rows = tab.tabulation || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <h4 style="margin-top:0">Subject Marks Verification &amp; Locking Workflow (${papers.length} Papers)</h4>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Class/Sec</th><th>Subject</th><th>Max / Pass</th><th>Workflow Status</th><th>Submitted / Verified / Approved</th><th>Actions</th></tr></thead><tbody>
                ${papers.map(p => {
                  const ws = (p.submission_status || 'DRAFT').toUpperCase();
                  return `<tr>
                    <td>${esc(p.section_label)}</td><td><strong>${esc(p.subject_name)}</strong></td>
                    <td>${p.max_total} / ${p.pass_marks}</td>
                    <td><span class="badge ${badgeCls(ws)}">${esc(ws)}</span></td>
                    <td><small>${esc(p.submitted_by || '-')} / ${esc(p.verified_by || '-')} / ${esc(p.approved_by || '-')}</small></td>
                    <td style="white-space:nowrap">
                      ${ws === 'DRAFT' ? `<button class="btn btn-sm" data-mw="SUBMIT:${p.id}">Submit</button>` : ''}
                      ${isCoord && ws === 'SUBMITTED' ? `<button class="btn btn-sm" data-mw="VERIFY:${p.id}">Verify</button>` : ''}
                      ${isPrincipal && ['SUBMITTED', 'VERIFIED'].includes(ws) ? `<button class="btn btn-sm btn-primary" data-mw="APPROVE:${p.id}">Approve</button> <button class="btn btn-sm" data-mw="RETURN:${p.id}">Return</button>` : ''}
                      ${isPrincipal && ws === 'APPROVED' ? `<button class="btn btn-sm btn-primary" data-mw="LOCK:${p.id}">Lock</button>` : ''}
                      ${isPrincipal && ws === 'LOCKED' ? `<button class="btn btn-sm" data-mw="UNLOCK:${p.id}">Unlock</button>` : ''}
                    </td>
                  </tr>`;
                }).join('') || '<tr><td colspan="6" class="muted">No papers configured.</td></tr>'}
              </tbody></table>
            </div>
          </div>

          <div class="card">
            <h4 style="margin-top:0">Consolidated Examination Tabulation Sheet (${rows.length} Students)</h4>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Rank</th><th>Roll</th><th>Student Name</th><th>Class/Sec</th><th>Obtained / Max</th><th>Pct %</th><th>Grade</th><th>Division</th><th>Result</th><th>Failed Subjects</th></tr></thead><tbody>
                ${rows.map(r => `<tr>
                  <td><strong>${r.rank || '-'}</strong></td>
                  <td>${esc(r.roll_no)}</td>
                  <td><strong>${esc(r.full_name)}</strong><br><small class="muted">${esc(r.student_uid)}</small></td>
                  <td>${esc(r.section_label)}</td>
                  <td>${r.grand_total} / ${r.grand_max}</td>
                  <td><strong>${r.percentage}%</strong></td>
                  <td><strong>${esc(r.overall_grade)}</strong></td>
                  <td>${esc(r.division)}</td>
                  <td><span class="badge ${badgeCls(r.overall_result)}">${esc(r.overall_result)}</span></td>
                  <td style="font-size:12px">${esc((r.failed_subjects || []).join(', ') || 'All Clear')}</td>
                </tr>`).join('') || '<tr><td colspan="10" class="muted">No student tabulation data yet.</td></tr>'}
              </tbody></table>
            </div>
          </div>
        </div>`;

      $$('[data-mw]', host).forEach(b => b.addEventListener('click', async () => {
        const [act, id] = b.dataset.mw.split(':');
        let remarks = '';
        if (act === 'RETURN' || act === 'UNLOCK') {
          remarks = window.prompt(`Remarks for ${act}:`);
          if (!remarks) return;
        }
        try {
          await api('POST', `/api/erp/exam-v2/subjects/${id}/transition`, { action: act, remarks });
          toast(`Paper workflow -> ${act} completed.`, 'ok');
          await load();
          renderActiveSubTab();
        } catch (err) { toast(err.message, 'err'); }
      }));
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 4: RESULT PROCESSING, RULES & VISUAL ANALYTICS
    // -------------------------------------------------------------------------
    async function renderAnalyticsRulesTab(host) {
      const eid = st.examId;
      if (!eid) {
        host.innerHTML = '<div class="card"><p class="muted">Select or create an examination first.</p></div>';
        return;
      }
      const [an, val] = await Promise.all([
        api('GET', `/api/erp/exam-v2/exams/${eid}/analytics`),
        api('GET', `/api/erp/exam-v2/exams/${eid}/results/validate`),
      ]);
      const rules = an.rules || {};
      const gDist = Object.entries(an.grade_distribution || {});
      const maxG = Math.max(1, ...gDist.map(x => x[1]));

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <div>
                <h4 style="margin:0">Result Processing &amp; Approval Gate (${esc(an.exam?.result_status || 'PENDING')})</h4>
                <small class="muted">${val.ready ? 'All validation checks passed — ready to approve/publish.' : `${val.error_count} error(s) blocking publish.`}</small>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${isPrincipal ? '<button class="btn btn-sm" id="exv2-edit-rules">Configure Result Rules</button>' : ''}
                ${isPrincipal ? '<button class="btn btn-sm" data-res-act="VALIDATE">Validate Results</button>' : ''}
                ${isPrincipal ? '<button class="btn btn-sm btn-primary" data-res-act="APPROVE">Approve Results</button>' : ''}
                ${isPrincipal ? '<button class="btn btn-sm btn-primary" data-res-act="PUBLISH">Publish Official Results</button>' : ''}
              </div>
            </div>
            ${(val.errors || []).length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">${val.errors.map(e => `<span class="badge badge-err">${esc(e.message)}</span>`).join('')}</div>` : ''}
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px">
              <div class="card" style="margin:0;padding:10px"><small class="muted">Sample Size</small><div style="font-size:18px;font-weight:700">${an.sample_size}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Pass Rate</small><div style="font-size:18px;font-weight:700;color:#10b981">${an.pass_percentage}%</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Mean %</small><div style="font-size:18px;font-weight:700">${an.mean_pct}%</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Median %</small><div style="font-size:18px;font-weight:700">${an.median_pct}%</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Highest %</small><div style="font-size:18px;font-weight:700;color:#3563f5">${an.highest_pct}%</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Lowest %</small><div style="font-size:18px;font-weight:700;color:#ef4444">${an.lowest_pct}%</div></div>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(310px,100%),1fr));gap:14px">
            <div class="card">
              <h4 style="margin-top:0">Grade Distribution Chart</h4>
              ${gDist.length ? gDist.map(([g, cnt]) => `
                <div style="margin-bottom:8px">
                  <div style="display:flex;justify-content:space-between;font-size:12px"><strong>Grade ${esc(g)}</strong><span>${cnt} student(s)</span></div>
                  <div style="height:10px;border-radius:6px;background:rgba(15,23,42,.08);overflow:hidden">
                    <div style="height:100%;width:${Math.round((cnt / maxG) * 100)}%;background:linear-gradient(90deg,#3563f5,#7546f5)"></div>
                  </div>
                </div>`).join('') : '<p class="muted">No grades calculated yet.</p>'}
            </div>

            <div class="card">
              <h4 style="margin-top:0">Subject-wise Performance Statistics</h4>
              <div style="overflow:auto"><table class="tbl"><thead><tr><th>Subject</th><th>App.</th><th>Pass %</th><th>Mean</th><th>Median</th><th>High / Low</th></tr></thead><tbody>
                ${(an.subject_stats || []).map(s => `<tr>
                  <td>${esc(s.subject_name)}<br><small class="muted">${esc(s.section_label)}</small></td>
                  <td>${s.appeared}</td><td>${s.pass_pct}%</td><td>${s.mean}</td><td>${s.median}</td><td>${s.highest} / ${s.lowest}</td>
                </tr>`).join('') || '<tr><td colspan="6" class="muted">No marks entered yet.</td></tr>'}
              </tbody></table></div>
            </div>
          </div>
        </div>`;

      $$('[data-res-act]', host).forEach(b => b.addEventListener('click', async () => {
        try {
          await api('POST', `/api/erp/exam-v2/exams/${eid}/results/transition`, { action: b.dataset.resAct });
          toast(`Result status -> ${b.dataset.resAct} completed.`, 'ok');
          await load();
          renderActiveSubTab();
        } catch (err) { toast(err.message, 'err'); }
      }));

      const erBtn = $('#exv2-edit-rules', host);
      if (erBtn && modal) {
        erBtn.addEventListener('click', () => {
          modal('Configure Examination Result Rules', `
            <form id="exv2-rl-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Aggregate Pass %<input class="inp" type="number" step="0.5" name="pass_pct" value="${rules.pass_pct ?? 30}"></label>
              <label>Max Grace Marks<input class="inp" type="number" step="0.5" name="grace_max_marks" value="${rules.grace_max_marks ?? 5}"></label>
              <label>Max Duties / Teacher<input class="inp" type="number" name="max_duties_per_teacher" value="${rules.max_duties_per_teacher ?? 6}"></label>
              <label><input type="checkbox" name="separate_theory_practical" ${rules.separate_theory_practical ? 'checked' : ''}> Require Separate Theory/Practical Pass</label>
              <label><input type="checkbox" name="rank_enabled" ${rules.rank_enabled !== 0 ? 'checked' : ''}> Enable Rank &amp; Merit Calculation</label>
              <label><input type="checkbox" name="avoid_own_subject_invigilation" ${rules.avoid_own_subject_invigilation !== 0 ? 'checked' : ''}> Avoid Own-Subject Invigilation</label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Rules</button></div>
            </form>`);
          const f = $('#exv2-rl-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('POST', '/api/erp/exam-v2/rules', {
                exam_id: Number(eid),
                pass_pct: Number(f.pass_pct.value || 30),
                grace_max_marks: Number(f.grace_max_marks.value || 5),
                max_duties_per_teacher: Number(f.max_duties_per_teacher.value || 6),
                separate_theory_practical: Boolean(f.separate_theory_practical.checked),
                rank_enabled: Boolean(f.rank_enabled.checked),
                avoid_own_subject_invigilation: Boolean(f.avoid_own_subject_invigilation.checked),
              });
              closeModal();
              toast('Result rules saved.', 'ok');
              renderActiveSubTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 5: REPORT CARD GENERATOR & ALL 28 OFFICIAL REPORTS
    // -------------------------------------------------------------------------
    async function renderReportsCardsTab(host) {
      const eid = st.examId;
      if (!eid) {
        host.innerHTML = '<div class="card"><p class="muted">Select or create an examination first.</p></div>';
        return;
      }
      const reps = st.cats?.reports || [];
      const [pack, rcList] = await Promise.all([
        api('GET', `/api/erp/exam-v2/reports/${encodeURIComponent(st.reportCode)}?exam_id=${eid}`),
        api('GET', `/api/erp/exam-v2/exams/${eid}/report-cards`),
      ]);

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">Bulk Report Card Generator &amp; Version Archive (${(rcList.items || []).length} Cards)</h4>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${isCoord ? '<button class="btn btn-sm btn-primary" id="exv2-gen-rc">Generate Versioned Report Cards</button>' : ''}
                <button class="btn btn-sm" id="exv2-dl-rc-pdf">Download Bulk Report Cards Booklet (PDF)</button>
              </div>
            </div>
            ${(rcList.items || []).length ? `
              <div style="overflow:auto">
                <table class="tbl"><thead><tr><th>Ver</th><th>Roll</th><th>Student Name</th><th>Class/Sec</th><th>Total</th><th>Pct %</th><th>Grade</th><th>Rank</th><th>Result</th><th>Status</th></tr></thead><tbody>
                  ${(rcList.items || []).slice(0, 15).map(rc => `<tr>
                    <td>v${rc.version_no}</td><td>${esc(rc.roll_no)}</td><td><strong>${esc(rc.full_name)}</strong></td>
                    <td>${esc(rc.section_label)}</td><td>${rc.grand_total}/${rc.grand_max}</td><td>${rc.percentage}%</td>
                    <td>${esc(rc.grade)}</td><td>${rc.rank_no || '-'}</td><td>${esc(rc.overall_result)}</td>
                    <td><span class="badge ${badgeCls(rc.status)}">${esc(rc.status)}</span></td>
                  </tr>`).join('')}
                </tbody></table>
              </div>` : '<p class="muted">Click Generate Versioned Report Cards to snapshot official report cards.</p>'}
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:10px;margin-bottom:12px">
              <div>
                <h4 style="margin:0 0 6px">Official Examination Reports (All 28 Reports)</h4>
                <select class="inp" id="exv2-rep-sel" style="min-width:340px">
                  ${reps.map(r => `<option value="${esc(r.code)}" ${r.code === st.reportCode ? 'selected' : ''}>${esc(r.code)}: ${esc(r.title)}</option>`).join('')}
                </select>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-sm btn-primary" data-ex-exp="pdf&orientation=landscape">PDF (Landscape)</button>
                <button class="btn btn-sm" data-ex-exp="pdf&orientation=portrait">PDF (Portrait)</button>
                <button class="btn btn-sm" data-ex-exp="xlsx">Excel (.xlsx)</button>
                <button class="btn btn-sm" data-ex-exp="csv">CSV</button>
              </div>
            </div>
            <div style="overflow:auto">
              <table class="tbl">
                <thead><tr>${(pack.headers || []).map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>
                <tbody>
                  ${(pack.rows || []).length ? pack.rows.map(r => `<tr>${r.map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${Math.max(1, (pack.headers || []).length)}" class="muted">No records available for this report.</td></tr>`}
                </tbody>
              </table>
            </div>
          </div>
        </div>`;

      const genRc = $('#exv2-gen-rc', host);
      if (genRc) {
        genRc.addEventListener('click', async () => {
          try {
            const r = await api('POST', `/api/erp/exam-v2/exams/${eid}/report-cards/generate`, {});
            toast(`Generated ${r.generated} versioned report cards.`, 'ok');
            renderActiveSubTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      }
      $('#exv2-dl-rc-pdf', host).addEventListener('click', e => download(`/api/erp/exam-v2/exams/${eid}/report-cards/bulk-pdf`, e.currentTarget));
      $('#exv2-rep-sel', host).addEventListener('change', e => { st.reportCode = e.target.value; renderActiveSubTab(); });
      $$('[data-ex-exp]', host).forEach(btn => {
        btn.addEventListener('click', () => download(`/api/erp/exam-v2/reports/${encodeURIComponent(st.reportCode)}/export?exam_id=${eid}&fmt=${btn.dataset.exExp}`, btn));
      });
    }

    renderShell();
  }

  window.renderExamManagementHub = renderExamManagementHub;
})();
