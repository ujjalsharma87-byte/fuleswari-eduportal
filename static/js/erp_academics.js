/* Fuleswari EduPortal — Phase 5 Academics & Examinations UI (Modules G & H) */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  function readB64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(file);
    });
  }

  async function renderErpAcademicsPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, esc, ic, can, getUser } = B;
    const user = getUser();
    const isTeacher = user?.role === 'teacher';
    const isAuditor = user?.role === 'auditor';
    const canWriteAcad = can(['super_admin', 'principal', 'academic', 'office', 'teacher']);
    const canConfigExam = can(['super_admin', 'principal', 'academic']);

    const meta = await api('GET', '/api/erp/academics/meta');
    const sections = meta.sections || [];
    const subjects = meta.subjects || [];
    const activeSess = meta.active_session;

    const rawTab = window.PortalRouteQuery?.get('tab') || '';
    const reqTab = rawTab === 'seating' ? 'logistics' : rawTab;
    const defaultTab = isTeacher ? 'syllabus' : 'exam_hub';
    let activeTab = ['exam_hub', 'syllabus', 'homework', 'exams', 'asseb', 'logistics', 'reports'].includes(reqTab) ? reqTab : defaultTab;
    let selSecId = sections[0] ? String(sections[0].id) : '';
    let selSubId = subjects[0] ? String(subjects[0].id) : '';
    let selExamId = '';
    let selExamSubId = '';

    const tabs = [
      { id: 'exam_hub', label: 'Examination Hub', icon: 'award' },
      { id: 'syllabus', label: 'Syllabus & Progress', icon: 'book' },
      { id: 'homework', label: 'Homework & Projects', icon: 'clipboard' },
      { id: 'exams', label: 'Exams & Marks Entry', icon: 'target' },
      { id: 'asseb', label: 'Class XI / ASSEB Results', icon: 'chart' },
      ...(!isTeacher ? [{ id: 'logistics', label: 'Routine, Seating & Duties', icon: 'grid' }] : []),
      { id: 'reports', label: 'Report Cards & Analysis', icon: 'chart' },
    ];

    el.innerHTML = `
      <div class="card">
        <div class="erp-tabs" id="eac-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" role="tab" aria-selected="${t.id === activeTab ? 'true' : 'false'}" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="eac-stage" style="margin-top:16px"></div>
      </div>
    `;
    const stage = $('#eac-stage', el);

    async function renderTab() {
      $$('#eac-tabs .erp-tab', el).forEach(b => {
        const isAct = b.dataset.tab === activeTab;
        b.classList.toggle('active', isAct);
        b.setAttribute('aria-selected', String(isAct));
      });
      stage.innerHTML = B.ui?.skeletonCards(3) || '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'exam_hub') {
          if (typeof window.renderExamManagementHub === 'function') {
            await window.renderExamManagementHub(stage, meta);
          } else {
            stage.innerHTML = '<div class="empty"><h3>Examination Hub UI not loaded.</h3></div>';
          }
        }
        else if (activeTab === 'syllabus') await renderSyllabusTab();
        else if (activeTab === 'homework') await renderHomeworkTab();
        else if (activeTab === 'exams') await renderExamsTab();
        else if (activeTab === 'asseb') {
          if (typeof window.renderAssebResultsWorkspace === 'function') {
            await window.renderAssebResultsWorkspace(stage);
          } else {
            stage.innerHTML = '<div class="empty"><h3>ASSEB Results UI not loaded.</h3></div>';
          }
        }
        else if (activeTab === 'logistics') await renderLogisticsTab();
        else await renderReportsTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    async function renderSyllabusTab() {
      const qs = new URLSearchParams();
      if (selSecId) qs.set('section_id', selSecId);
      if (selSubId) qs.set('subject_id', selSubId);
      const reqs = [api('GET', `/api/erp/academics/syllabus?${qs.toString()}`)];
      if (!isTeacher) reqs.push(api('GET', '/api/erp/academics/progress'));
      const [sylRes, progRes] = await Promise.all(reqs);
      const units = sylRes.items || [];
      const bySub = progRes?.by_subject || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
            <div class="fg" style="margin:0"><label>Section</label>
              <select id="syl-sec"><option value="">All</option>${sections.map(s => `<option value="${s.id}" ${String(s.id) === selSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg" style="margin:0"><label>Subject</label>
              <select id="syl-sub"><option value="">All</option>${subjects.map(s => `<option value="${s.id}" ${String(s.id) === selSubId ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select>
            </div>
            <button type="button" class="btn btn-primary btn-sm" id="syl-load">${ic('search')} Filter</button>
          </div>
          ${canWriteAcad && sections.length && subjects.length ? `<button type="button" class="btn btn-primary btn-sm" id="syl-add">${ic('plus')} Save Syllabus Unit</button>` : ''}
        </div>

        ${canWriteAcad && sections.length && subjects.length ? `
          <form id="syl-form" class="hidden" style="padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);margin-bottom:14px">
            <div class="grid g-4" style="gap:10px">
              <div class="fg"><label>Unit No</label><input type="number" id="sf-no" min="1" value="${units.length + 1}"></div>
              <div class="fg"><label>Unit Title <span class="req">*</span></label><input id="sf-title" placeholder="e.g. Algebra & Equations" required></div>
              <div class="fg"><label>Planned / Completed Periods</label>
                <div style="display:flex;gap:6px"><input type="number" id="sf-plan" min="1" value="6" style="width:50%"><input type="number" id="sf-done" min="0" value="0" style="width:50%"></div>
              </div>
              <div class="fg"><label>Status</label>
                <select id="sf-st"><option value="PENDING">PENDING</option><option value="IN_PROGRESS">IN_PROGRESS</option><option value="COMPLETED">COMPLETED</option><option value="REVISION">REVISION</option></select>
              </div>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
              <button type="button" class="btn btn-ghost btn-sm" id="sf-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">${ic('check')} Save Unit</button>
            </div>
          </form>
        ` : ''}

        <div class="table-wrap" style="margin-bottom:14px">
          <table class="tbl">
            <thead><tr><th>Unit</th><th>Section &amp; Subject</th><th>Title</th><th>Periods</th><th>Status</th></tr></thead>
            <tbody>
              ${units.length ? units.map(u => `
                <tr>
                  <td><b>#${u.unit_no}</b></td>
                  <td>${esc(u.section_label)} · <b>${esc(u.subject_name)}</b></td>
                  <td>${esc(u.unit_title)}</td>
                  <td>${u.completed_periods} / ${u.planned_periods}</td>
                  <td><span class="badge ${u.status === 'COMPLETED' || u.status === 'REVISION' ? 'green' : u.status === 'IN_PROGRESS' ? 'indigo' : 'amber'}">${esc(u.status)}</span></td>
                </tr>
              `).join('') : '<tr><td colspan="5" class="muted">No syllabus units recorded for this filter.</td></tr>'}
            </tbody>
          </table>
        </div>

        ${bySub.length ? `
          <h3 style="margin:0 0 8px;font-size:15px">Syllabus Completion Summary</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Section</th><th>Subject</th><th>Units Completed</th><th>Periods</th><th>Completion %</th></tr></thead>
              <tbody>
                ${bySub.map(p => `<tr><td>${esc(p.section_label)}</td><td><b>${esc(p.subject_name)}</b></td><td>${p.completed_units} / ${p.total_units}</td><td>${p.completed_periods} / ${p.planned_periods}</td><td><span class="badge indigo">${p.completion_pct}%</span></td></tr>`).join('')}
              </tbody>
            </table>
          </div>
        ` : ''}
      `;
      window.hydrateIcons(stage);
      $('#syl-load', stage).onclick = () => { selSecId = $('#syl-sec', stage).value; selSubId = $('#syl-sub', stage).value; renderSyllabusTab(); };
      const addBtn = $('#syl-add', stage);
      if (addBtn) {
        const form = $('#syl-form', stage);
        addBtn.onclick = () => form.classList.toggle('hidden');
        $('#sf-cancel', stage).onclick = () => form.classList.add('hidden');
        form.onsubmit = async e => {
          e.preventDefault();
          const sec = Number($('#syl-sec', stage).value || sections[0].id);
          const sub = Number($('#syl-sub', stage).value || subjects[0].id);
          try {
            await api('POST', '/api/erp/academics/syllabus', {
              session_id: activeSess?.id,
              section_id: sec,
              subject_id: sub,
              unit_no: Number($('#sf-no', stage).value || 1),
              unit_title: $('#sf-title', stage).value.trim(),
              planned_periods: Number($('#sf-plan', stage).value || 6),
              completed_periods: Number($('#sf-done', stage).value || 0),
              status: $('#sf-st', stage).value,
            });
            toast('Syllabus unit saved.', 'success');
            await renderSyllabusTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      }
    }

    async function renderHomeworkTab() {
      const qs = new URLSearchParams();
      if (selSecId) qs.set('section_id', selSecId);
      if (selSubId) qs.set('subject_id', selSubId);
      const res = await api('GET', `/api/erp/academics/homework?${qs.toString()}`);
      const items = res.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
            <div class="fg" style="margin:0"><label>Section</label>
              <select id="hw-sec"><option value="">All</option>${sections.map(s => `<option value="${s.id}" ${String(s.id) === selSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg" style="margin:0"><label>Subject</label>
              <select id="hw-sub"><option value="">All</option>${subjects.map(s => `<option value="${s.id}" ${String(s.id) === selSubId ? 'selected' : ''}>${esc(s.name)}</option>`).join('')}</select>
            </div>
            <button type="button" class="btn btn-primary btn-sm" id="hw-load">${ic('search')} Filter</button>
          </div>
          ${canWriteAcad && sections.length && subjects.length ? `<button type="button" class="btn btn-primary btn-sm" id="hw-add">${ic('plus')} Post Homework / Project</button>` : ''}
        </div>

        ${canWriteAcad && sections.length && subjects.length ? `
          <form id="hw-form" class="hidden" style="padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);margin-bottom:14px">
            <div class="grid g-4" style="gap:10px">
              <div class="fg"><label>Type</label>
                <select id="hw-type"><option value="HOMEWORK">HOMEWORK</option><option value="ASSIGNMENT">ASSIGNMENT</option><option value="PROJECT">PROJECT</option><option value="PRACTICAL">PRACTICAL</option></select>
              </div>
              <div class="fg"><label>Title <span class="req">*</span></label><input id="hw-title" required placeholder="Topic / Exercise"></div>
              <div class="fg"><label>Due Date</label><input type="date" id="hw-due"></div>
              <div class="fg"><label>Max Marks</label><input type="number" id="hw-max" min="0" value="10"></div>
            </div>
            <div class="fg" style="margin-top:8px"><label>Instructions</label><input id="hw-inst" placeholder="Submission instructions"></div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
              <button type="button" class="btn btn-ghost btn-sm" id="hw-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">${ic('check')} Post</button>
            </div>
          </form>
        ` : ''}

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Type</th><th>Title &amp; Instructions</th><th>Section &amp; Subject</th><th>Dates</th><th>Max Marks</th></tr></thead>
            <tbody>
              ${items.length ? items.map(h => `
                <tr>
                  <td><span class="badge indigo">${esc(h.item_type)}</span></td>
                  <td><b>${esc(h.title)}</b>${h.instructions ? `<div class="muted" style="font-size:12px">${esc(h.instructions)}</div>` : ''}</td>
                  <td>${esc(h.section_label)} · ${esc(h.subject_name)}</td>
                  <td style="font-size:12px">Assigned: ${esc(h.assigned_date)}${h.due_date ? `<br>Due: ${esc(h.due_date)}` : ''}</td>
                  <td>${h.max_marks || '—'}</td>
                </tr>
              `).join('') : '<tr><td colspan="5" class="muted">No homework or learning activities posted yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#hw-load', stage).onclick = () => { selSecId = $('#hw-sec', stage).value; selSubId = $('#hw-sub', stage).value; renderHomeworkTab(); };
      const addBtn = $('#hw-add', stage);
      if (addBtn) {
        const form = $('#hw-form', stage);
        addBtn.onclick = () => form.classList.toggle('hidden');
        $('#hw-cancel', stage).onclick = () => form.classList.add('hidden');
        form.onsubmit = async e => {
          e.preventDefault();
          try {
            await api('POST', '/api/erp/academics/homework', {
              session_id: activeSess?.id,
              section_id: Number($('#hw-sec', stage).value || sections[0].id),
              subject_id: Number($('#hw-sub', stage).value || subjects[0].id),
              item_type: $('#hw-type', stage).value,
              title: $('#hw-title', stage).value.trim(),
              due_date: $('#hw-due', stage).value,
              max_marks: Number($('#hw-max', stage).value || 0),
              instructions: $('#hw-inst', stage).value.trim(),
            });
            toast('Homework posted.', 'success');
            await renderHomeworkTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      }
    }

    async function renderExamsTab() {
      const exRes = await api('GET', '/api/erp/exams');
      const exams = exRes.items || [];
      if (!selExamId && exams[0]) selExamId = String(exams[0].id);
      const curExam = exams.find(e => String(e.id) === selExamId) || exams[0];
      const exSubs = curExam?.subjects || [];
      if (curExam && (!selExamSubId || !exSubs.some(s => String(s.id) === selExamSubId))) {
        selExamSubId = exSubs[0] ? String(exSubs[0].id) : '';
      }

      let marksData = null;
      let auditItems = [];
      if (selExamSubId) {
        try {
          marksData = await api('GET', `/api/erp/exams/subjects/${selExamSubId}/marks`);
        } catch (_) {
          marksData = null;
        }
      }
      if (curExam && !isTeacher) {
        try {
          const ah = await api('GET', `/api/erp/exams/${curExam.id}/audit-history`);
          auditItems = ah.items || [];
        } catch (_) {
          auditItems = [];
        }
      }

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end">
            <div class="fg" style="margin:0"><label>Examination</label>
              <select id="ex-sel">${exams.length ? exams.map(e => `<option value="${e.id}" ${curExam && e.id === curExam.id ? 'selected' : ''}>${esc(e.exam_name)} (${esc(e.status)})</option>`).join('') : '<option value="">No exams yet</option>'}</select>
            </div>
            <div class="fg" style="margin:0"><label>Subject &amp; Section</label>
              <select id="ex-sub-sel">${exSubs.length ? exSubs.map(s => `<option value="${s.id}" ${String(s.id) === selExamSubId ? 'selected' : ''}>${esc(s.section_label)} · ${esc(s.subject_name)} (Max ${s.max_total})</option>`).join('') : '<option value="">No subjects configured</option>'}</select>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${canConfigExam ? `<button type="button" class="btn btn-primary btn-sm" id="ex-new">${ic('plus')} New Exam</button>` : ''}
            ${canConfigExam && curExam ? `<button type="button" class="btn btn-ghost btn-sm" id="ex-cfg">${ic('plus')} Add Subject</button>` : ''}
            ${canConfigExam && curExam && curExam.status !== 'PUBLISHED' ? `<button type="button" class="btn btn-ghost btn-sm" id="ex-pub">${ic('check')} Publish Results</button>` : ''}
          </div>
        </div>

        ${marksData ? `
          <div class="card" style="padding:12px;background:var(--bg);margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
              <div style="font-size:13px">
                <b>${esc(marksData.exam_subject.section_label)} · ${esc(marksData.exam_subject.subject_name)}</b>
                <span class="muted"> (Max Theory: ${marksData.exam_subject.max_theory} · Prac: ${marksData.exam_subject.max_practical} · Int: ${marksData.exam_subject.max_internal} · Pass: ${marksData.exam_subject.pass_marks})</span>
              </div>
              ${canWriteAcad ? `<button type="button" class="btn btn-primary btn-sm" id="mk-save">${ic('check')} Save Marks</button>` : ''}
            </div>
            ${canWriteAcad ? `
              <div class="grid g-2" style="gap:10px;margin-bottom:10px">
                <div class="fg" style="margin:0"><label>Correction Reason (required when editing existing marks)</label><input id="mk-reason" placeholder="e.g. Rechecking script correction"></div>
                <div class="fg" style="margin:0"><label>Bulk Upload Marks (.csv / .xlsx)</label>
                  <div style="display:flex;gap:6px"><input type="file" id="mk-file" accept=".csv,.xlsx"><button type="button" class="btn btn-ghost btn-sm" id="mk-bulk-prev">Preview</button><button type="button" class="btn btn-primary btn-sm" id="mk-bulk-go">Upload</button></div>
                </div>
              </div>
              <div id="mk-bulk-out" style="margin-bottom:10px"></div>
            ` : ''}
            <div class="table-wrap">
              <table class="tbl erp-table-sticky erp-marks-tbl">
                <thead><tr><th class="erp-sticky-col col-1">Roll</th><th class="erp-sticky-col col-2">Student</th><th>Theory</th><th>Prac</th><th>Int</th><th>Total / Grade</th><th>Status</th><th>Audit</th></tr></thead>
                <tbody>
                  ${(marksData.items || []).map(r => `
                    <tr data-eid="${r.enrolment_id}">
                      <td class="erp-sticky-col col-1"><b>${esc(r.roll_no)}</b></td>
                      <td class="erp-sticky-col col-2"><b>${esc(r.full_name)}</b><div class="muted" style="font-size:11px">${esc(r.student_uid)}</div></td>
                      <td><input type="number" step="0.5" min="0" max="${marksData.exam_subject.max_theory}" class="mk-th" value="${r.theory_marks ?? 0}" ${canWriteAcad ? '' : 'disabled'} style="width:74px;padding:5px"></td>
                      <td><input type="number" step="0.5" min="0" max="${marksData.exam_subject.max_practical}" class="mk-pr" value="${r.practical_marks ?? 0}" ${canWriteAcad ? '' : 'disabled'} style="width:66px;padding:5px"></td>
                      <td><input type="number" step="0.5" min="0" max="${marksData.exam_subject.max_internal}" class="mk-in" value="${r.internal_marks ?? 0}" ${canWriteAcad ? '' : 'disabled'} style="width:66px;padding:5px"></td>
                      <td><b>${r.total_marks ?? '—'}</b> ${r.grade ? `<span class="badge ${r.passed ? 'green' : 'red'}">${esc(r.grade)}</span>` : ''}</td>
                      <td>
                        <select class="mk-st" ${canWriteAcad ? '' : 'disabled'} style="padding:5px">
                          ${['PRESENT', 'ABSENT', 'EXEMPTED'].map(st => `<option value="${st}" ${(r.mark_status || 'PRESENT') === st ? 'selected' : ''}>${st}</option>`).join('')}
                        </select>
                      </td>
                      <td>${r.audit_count ? `<span class="badge amber">${r.audit_count} edit(s)</span>` : '—'}</td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
        ` : B.renderEmpty({ icon: 'target', title: 'Select an Exam & Subject', text: 'Create an exam and configure a subject/section to enter marks.' })}

        ${auditItems.length ? `
          <h3 style="margin:12px 0 8px;font-size:15px">Audited Mark Corrections (${auditItems.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Student</th><th>Subject</th><th>Old → New</th><th>Reason</th><th>Editor &amp; Time</th></tr></thead>
              <tbody>
                ${auditItems.map(a => `
                  <tr>
                    <td><b>${esc(a.full_name)}</b> (Roll ${esc(a.roll_no)})</td>
                    <td>${esc(a.section_label)} · ${esc(a.subject_name)}</td>
                    <td><span class="badge">${a.old_total} (${esc(a.old_status)})</span> → <span class="badge indigo">${a.new_total} (${esc(a.new_status)})</span></td>
                    <td style="font-size:12.5px">${esc(a.reason)}</td>
                    <td style="font-size:12px">${esc(a.edited_by)} · ${esc(a.created_at)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        ` : ''}
      `;
      window.hydrateIcons(stage);

      $('#ex-sel', stage).onchange = e => { selExamId = e.target.value; selExamSubId = ''; renderExamsTab(); };
      $('#ex-sub-sel', stage).onchange = e => { selExamSubId = e.target.value; renderExamsTab(); };

      const newBtn = $('#ex-new', stage);
      if (newBtn) {
        newBtn.onclick = () => modal({
          title: 'Create Examination',
          icon: 'target',
          size: 'sm',
          body: `
            <div class="fg" style="margin-bottom:8px"><label>Exam Name <span class="req">*</span></label><input id="ne-name" placeholder="e.g. Half Yearly Examination 2026"></div>
            <div class="fg" style="margin-bottom:8px"><label>Exam Type</label>
              <select id="ne-type"><option value="UNIT_TEST">UNIT_TEST</option><option value="HALF_YEARLY">HALF_YEARLY</option><option value="ANNUAL">ANNUAL</option><option value="PRE_BOARD">PRE_BOARD</option><option value="PRACTICAL">PRACTICAL</option><option value="INTERNAL">INTERNAL</option></select>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
              <button type="button" class="btn btn-ghost" id="ne-cancel">Cancel</button>
              <button type="button" class="btn btn-primary" id="ne-save">Create</button>
            </div>
          `,
          onOpen: (f, close) => {
            $('#ne-cancel', f).onclick = () => close();
            $('#ne-save', f).onclick = async () => {
              try {
                const res = await api('POST', '/api/erp/exams', {
                  session_id: activeSess?.id,
                  exam_name: $('#ne-name', f).value.trim(),
                  exam_type: $('#ne-type', f).value,
                });
                selExamId = String(res.exam.id);
                selExamSubId = '';
                close();
                toast('Exam created.', 'success');
                await renderExamsTab();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          },
        });
      }

      const cfgBtn = $('#ex-cfg', stage);
      if (cfgBtn && curExam) {
        cfgBtn.onclick = () => modal({
          title: `Configure Subject · ${curExam.exam_name}`,
          icon: 'book',
          size: 'sm',
          body: `
            <div class="fg" style="margin-bottom:8px"><label>Section</label><select id="cs-sec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></div>
            <div class="fg" style="margin-bottom:8px"><label>Subject</label><select id="cs-sub">${subjects.map(s => `<option value="${s.id}">${esc(s.name)}</option>`).join('')}</select></div>
            <div class="grid g-2" style="gap:8px;margin-bottom:8px">
              <div class="fg"><label>Max Theory</label><input type="number" id="cs-th" value="80"></div>
              <div class="fg"><label>Max Practical</label><input type="number" id="cs-pr" value="0"></div>
              <div class="fg"><label>Max Internal</label><input type="number" id="cs-in" value="20"></div>
              <div class="fg"><label>Pass Marks</label><input type="number" id="cs-pass" value="30"></div>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
              <button type="button" class="btn btn-ghost" id="cs-cancel">Cancel</button>
              <button type="button" class="btn btn-primary" id="cs-save">Save Config</button>
            </div>
          `,
          onOpen: (f, close) => {
            $('#cs-cancel', f).onclick = () => close();
            $('#cs-save', f).onclick = async () => {
              try {
                const res = await api('POST', `/api/erp/exams/${curExam.id}/subjects`, {
                  section_id: Number($('#cs-sec', f).value),
                  subject_id: Number($('#cs-sub', f).value),
                  max_theory: Number($('#cs-th', f).value || 0),
                  max_practical: Number($('#cs-pr', f).value || 0),
                  max_internal: Number($('#cs-in', f).value || 0),
                  pass_marks: Number($('#cs-pass', f).value || 0),
                });
                selExamSubId = String(res.exam_subject.id);
                close();
                toast('Exam subject configured.', 'success');
                await renderExamsTab();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          },
        });
      }

      const pubBtn = $('#ex-pub', stage);
      if (pubBtn && curExam) {
        pubBtn.onclick = async () => {
          await api('POST', `/api/erp/exams/${curExam.id}/status`, { status: 'PUBLISHED' });
          toast('Exam results published.', 'success');
          await renderExamsTab();
        };
      }

      const saveMk = $('#mk-save', stage);
      if (saveMk) {
        saveMk.onclick = async () => {
          const records = $$('tbody tr[data-eid]', stage).map(tr => ({
            enrolment_id: Number(tr.dataset.eid),
            theory_marks: Number($('.mk-th', tr).value || 0),
            practical_marks: Number($('.mk-pr', tr).value || 0),
            internal_marks: Number($('.mk-in', tr).value || 0),
            status: $('.mk-st', tr).value,
          }));
          try {
            const out = await api('POST', `/api/erp/exams/subjects/${selExamSubId}/marks`, {
              records,
              correction_reason: ($('#mk-reason', stage)?.value || '').trim(),
            });
            toast(`Saved marks (${out.inserted} entered, ${out.corrected} corrected).`, 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Marks Saved', message: `${out.inserted} entered · ${out.corrected} corrected` });
            await renderExamsTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      }

      const runBulk = async commit => {
        const f = $('#mk-file', stage)?.files[0];
        if (!f) { toast('Select a .csv or .xlsx marks file first.', 'warn'); return; }
        try {
          const b64 = await readB64(f);
          const out = await api('POST', `/api/erp/exams/subjects/${selExamSubId}/marks/bulk`, {
            filename: f.name,
            content_base64: b64,
            commit,
            correction_reason: ($('#mk-reason', stage)?.value || '').trim(),
          });
          $('#mk-bulk-out', stage).innerHTML = `
            <div class="card" style="padding:10px 12px;background:#fff">
              <b>${commit ? 'Committed' : 'Preview'}:</b> Valid: ${out.valid_count} · Errors: ${out.error_count}
              ${out.error_rows?.length ? `<ul style="color:#b91c1c;margin:6px 0 0 18px;font-size:12px">${out.error_rows.map(e => `<li>Row ${e.row} (Roll ${esc(e.roll_no)}): ${esc(e.reason)}</li>`).join('')}</ul>` : ''}
            </div>
          `;
          if (commit) {
            toast('Bulk marks uploaded.', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Bulk Marks Committed', message: `${out.valid_count} row(s) recorded` });
            await renderExamsTab();
          }
        } catch (ex) {
          toast(ex.message, 'error');
        }
      };
      if ($('#mk-bulk-prev', stage)) $('#mk-bulk-prev', stage).onclick = () => runBulk(false);
      if ($('#mk-bulk-go', stage)) $('#mk-bulk-go', stage).onclick = () => runBulk(true);
    }

    async function renderLogisticsTab() {
      const [exRes, tchRes] = await Promise.all([api('GET', '/api/erp/exams'), api('GET', '/api/erp/staff').catch(() => ({ teachers: [] }))]);
      const exams = exRes.items || [];
      if (!selExamId && exams[0]) selExamId = String(exams[0].id);
      const curExam = exams.find(e => String(e.id) === selExamId) || exams[0];
      if (!curExam) {
        stage.innerHTML = '<div class="empty"><p>Create an examination in Exams &amp; Marks Entry first.</p></div>';
        return;
      }
      const log = await api('GET', `/api/erp/exams/${curExam.id}/logistics`);
      const routine = log.routine || [];
      const seating = log.seating || [];
      const duties = log.duties || [];
      const teachers = tchRes.teachers || tchRes.items || [];
      const canPlan = can(['super_admin', 'principal', 'academic', 'office']);

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:14px">
          <div class="fg" style="margin:0"><label>Examination</label>
            <select id="log-ex">${exams.map(e => `<option value="${e.id}" ${e.id === curExam.id ? 'selected' : ''}>${esc(e.exam_name)} (${esc(e.status)})</option>`).join('')}</select>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${canPlan && routine.length ? `<button class="btn btn-sm" id="log-sched-btn">${ic('calendar')} Schedule Paper</button>` : ''}
            ${canPlan ? `<button class="btn btn-primary btn-sm" id="log-seat-btn">${ic('grid')} Generate Room Seating</button>
            <button class="btn btn-sm" id="log-duty-btn">${ic('users')} Assign Invigilation Duty</button>` : ''}
          </div>
        </div>
        <div class="grid g-2" style="margin-bottom:14px">
          <div class="card" style="margin:0">
            <h3 style="margin-top:0">Exam Routine &amp; Marks Verification (${routine.length})</h3>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Class / Subject</th><th>Date &amp; Time</th><th>Room</th><th>Verification</th><th>Action</th></tr></thead>
              <tbody>
                ${routine.map(r => `<tr>
                  <td><strong>${esc(r.subject_name)}</strong><div class="muted" style="font-size:.75rem">${esc(r.section_label)}</div></td>
                  <td>${esc(r.exam_date || 'TBD')} <small class="muted">${esc(r.start_time || '')}-${esc(r.end_time || '')}</small></td>
                  <td>${esc(r.room_no || '—')}</td>
                  <td><span class="badge ${r.verified_by ? 'green' : 'amber'}">${r.verified_by ? `Verified (${esc(r.verified_by)})` : 'Pending'}</span></td>
                  <td>${canConfigExam && !r.verified_by ? `<button class="btn btn-sm log-ver-btn" data-id="${r.id}">Verify Marks</button>` : '—'}</td>
                </tr>`).join('') || '<tr><td colspan="5" class="muted">No exam papers configured yet.</td></tr>'}
              </tbody>
            </table></div>
          </div>
          <div class="card" style="margin:0">
            <h3 style="margin-top:0">Invigilation &amp; Supervision Duties (${duties.length})</h3>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Date &amp; Window</th><th>Room</th><th>Teacher</th><th>Role</th></tr></thead>
              <tbody>
                ${duties.map(d => `<tr>
                  <td><code>${esc(d.duty_date)}</code> <small>${esc(d.start_time)}-${esc(d.end_time)}</small></td>
                  <td>${esc(d.room_no)}</td>
                  <td><strong>${esc(d.teacher_name)}</strong></td>
                  <td><span class="badge indigo">${esc(d.role_type)}</span></td>
                </tr>`).join('') || '<tr><td colspan="4" class="muted">No exam duties allocated yet.</td></tr>'}
              </tbody>
            </table></div>
          </div>
        </div>
        <div class="card" style="margin:0">
          <h3 style="margin-top:0">Room-Wise Seating Chart (${seating.length} seat(s))</h3>
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Room &amp; Seat</th><th>Roll No</th><th>Student Name</th><th>UID</th><th>Section</th></tr></thead>
            <tbody>
              ${seating.map(s => `<tr>
                <td><strong>${esc(s.seat_no)}</strong> <small class="muted">(Room ${esc(s.room_no)})</small></td>
                <td>${esc(s.roll_no)}</td>
                <td><strong>${esc(s.full_name)}</strong></td>
                <td><code>${esc(s.student_uid)}</code></td>
                <td>${esc(s.section_label)}</td>
              </tr>`).join('') || '<tr><td colspan="5" class="muted">Use Generate Room Seating above to allocate active section students into exam rooms.</td></tr>'}
            </tbody>
          </table></div>
        </div>
      `;
      $('#log-ex', stage).onchange = e => { selExamId = e.target.value; renderLogisticsTab(); };
      $$('.log-ver-btn', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/exams/subjects/${b.dataset.id}/verify`, {}); toast('Subject marks verified.', 'success'); renderLogisticsTab(); } catch (err) { toast(err.message, 'error'); }
        };
      });
      $('#log-sched-btn', stage)?.addEventListener('click', () => {
        modal({
          title: 'Schedule Exam Paper & Check Room Clash',
          body: `<form id="log-sc-form" class="erp-form-grid" novalidate>
            <label>Exam Paper <select name="es_id" class="input">${routine.map(r => `<option value="${r.id}">${esc(r.section_label)} — ${esc(r.subject_name)}</option>`).join('')}</select></label>
            <div class="erp-form-row"><label>Date <span class="req">*</span><input name="exam_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label><label>Room No<input name="room_no" class="input" placeholder="Hall-1 / R-102"></label></div>
            <div class="erp-form-row"><label>Start <input name="start_time" value="09:30" class="input"></label><label>End <input name="end_time" value="12:30" class="input"></label></div>
            <button class="btn btn-primary" type="submit">Save Paper Schedule</button>
          </form>`,
        });
        document.querySelector('#log-sc-form')?.addEventListener('submit', async ev => {
          ev.preventDefault();
          const f = ev.target;
          const d = Object.fromEntries(new FormData(f));
          try { await api('POST', `/api/erp/exams/subjects/${d.es_id}/schedule`, d); toast('Paper scheduled.', 'success'); B.closeModal(); renderLogisticsTab(); } catch (err) { toast(err.message, 'error'); }
        });
      });
      $('#log-seat-btn', stage)?.addEventListener('click', () => {
        modal({
          title: 'Generate Room Seating Plan',
          body: `<form id="log-st-form" class="erp-form-grid" novalidate>
            <label>Class Section <select name="section_id" class="input">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></label>
            <div class="erp-form-row"><label>Room No <span class="req">*</span><input name="room_no" class="input" required placeholder="Exam Hall A"></label><label>Room Capacity <input name="room_capacity" type="number" min="1" value="40" class="input" required></label></div>
            <button class="btn btn-primary" type="submit">Generate Seating</button>
          </form>`,
        });
        document.querySelector('#log-st-form')?.addEventListener('submit', async ev => {
          ev.preventDefault();
          const f = ev.target;
          if (!B.ui.validateFormInline(f)) return;
          try { await api('POST', `/api/erp/exams/${curExam.id}/seating`, Object.fromEntries(new FormData(f))); toast('Seating plan generated.', 'success'); B.closeModal(); renderLogisticsTab(); } catch (err) { toast(err.message, 'error'); }
        });
      });
      $('#log-duty-btn', stage)?.addEventListener('click', () => {
        if (!teachers.length) { toast('No staff/teacher directory entries available.', 'warn'); return; }
        modal({
          title: 'Allocate Invigilation Duty',
          body: `<form id="log-du-form" class="erp-form-grid" novalidate>
            <label>Teacher <select name="teacher_id" class="input">${teachers.filter(t => t.teacher_id || t.id).map(t => `<option value="${t.teacher_id || t.id}">${esc(t.full_name || t.name)}</option>`).join('')}</select></label>
            <div class="erp-form-row"><label>Date <input name="duty_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label><label>Room No <span class="req">*</span><input name="room_no" class="input" required></label></div>
            <div class="erp-form-row"><label>Role <select name="role_type" class="input"><option value="INVIGILATOR">INVIGILATOR</option><option value="SUPERVISOR">SUPERVISOR</option><option value="RELIEF">RELIEF</option></select></label><label>Start Time <input name="start_time" value="09:30" class="input"></label></div>
            <button class="btn btn-primary" type="submit">Assign Duty</button>
          </form>`,
        });
        document.querySelector('#log-du-form')?.addEventListener('submit', async ev => {
          ev.preventDefault();
          const f = ev.target;
          if (!B.ui.validateFormInline(f)) return;
          try { await api('POST', `/api/erp/exams/${curExam.id}/duties`, Object.fromEntries(new FormData(f))); toast('Duty allocated.', 'success'); B.closeModal(); renderLogisticsTab(); } catch (err) { toast(err.message, 'error'); }
        });
      });
    }

    async function renderReportsTab() {
      const [exRes, bridge] = await Promise.all([
        api('GET', '/api/erp/exams'),
        isTeacher ? Promise.resolve(null) : api('GET', '/api/erp/exams/class9-bridge'),
      ]);
      const exams = exRes.items || [];
      if (!selExamId && exams[0]) selExamId = String(exams[0].id);
      const curExam = exams.find(e => String(e.id) === selExamId) || exams[0];

      let analysis = null;
      if (curExam) {
        analysis = await api('GET', `/api/erp/exams/${curExam.id}/analysis`);
      }

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:14px">
          <div class="fg" style="margin:0"><label>Select Examination</label>
            <select id="rep-ex">${exams.length ? exams.map(e => `<option value="${e.id}" ${curExam && e.id === curExam.id ? 'selected' : ''}>${esc(e.exam_name)}</option>`).join('') : '<option value="">No exams yet</option>'}</select>
          </div>
          ${curExam && !isTeacher ? `<button type="button" class="btn btn-primary btn-sm" id="rep-xlsx">${ic('download')} Export Marksheet (.xlsx)</button>` : ''}
        </div>

        ${bridge ? `
          <div class="card" style="padding:10px 14px;background:var(--primary-50);border-color:var(--primary-100);margin-bottom:14px;font-size:13px">
            <b>Class IX ASSEB Bridge:</b> Integrated Class IX Students: <b>${bridge.integrated_class9_students}</b> · Subject Marks Records: <b>${bridge.integrated_class9_subject_marks}</b> · Standalone VidyaLedger IX DB detected: <b>${bridge.vidyaledger_sibling_detected ? 'Yes' : 'No'}</b>
          </div>
        ` : ''}

        ${analysis ? `
          <h3 style="margin:0 0 8px;font-size:15px">Subject-Wise Analysis</h3>
          <div class="table-wrap" style="margin-bottom:16px">
            <table class="tbl">
              <thead><tr><th>Section</th><th>Subject</th><th>Appeared</th><th>Passed</th><th>Pass %</th><th>Average</th><th>Highest</th></tr></thead>
              <tbody>
                ${(analysis.subject_stats || []).map(s => `
                  <tr>
                    <td>${esc(s.section_label)}</td>
                    <td><b>${esc(s.subject_name)}</b></td>
                    <td>${s.appeared || 0}</td>
                    <td>${s.passed_count || 0}</td>
                    <td><span class="badge indigo">${s.pass_pct}%</span></td>
                    <td>${s.avg_marks ?? '—'}</td>
                    <td>${s.highest_marks ?? '—'}</td>
                  </tr>
                `).join('') || '<tr><td colspan="7" class="muted">No subject results recorded yet.</td></tr>'}
              </tbody>
            </table>
          </div>

          <h3 style="margin:0 0 8px;font-size:15px">Student Tabulation &amp; Report Cards</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Rank</th><th>Student</th><th>Section</th><th>Grand Total</th><th>%</th><th>Result</th><th style="text-align:right">Report Card</th></tr></thead>
              <tbody>
                ${(analysis.tabulation || []).map(t => `
                  <tr>
                    <td><b>#${t.rank}</b></td>
                    <td><b>${esc(t.full_name)}</b> <small class="muted">Roll ${esc(t.roll_no)}</small></td>
                    <td>${esc(t.section_label)}</td>
                    <td>${t.grand_total} / ${t.grand_max}</td>
                    <td>${t.percentage}%</td>
                    <td><span class="badge ${t.overall_result === 'PASS' ? 'green' : 'red'}">${esc(t.overall_result)}</span></td>
                    <td style="text-align:right">${!isTeacher ? `<button type="button" class="btn btn-ghost btn-sm rc-pdf" data-eid="${t.enrolment_id}">${ic('download')} PDF</button>` : '—'}</td>
                  </tr>
                `).join('') || '<tr><td colspan="7" class="muted">No marks entered for this exam yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        ` : '<div class="empty"><p>No examination data available yet.</p></div>'}
      `;
      window.hydrateIcons(stage);
      $('#rep-ex', stage).onchange = e => { selExamId = e.target.value; renderReportsTab(); };
      const xlBtn = $('#rep-xlsx', stage);
      if (xlBtn && curExam) xlBtn.onclick = e => download(`/api/erp/exams/${curExam.id}/export-xlsx`, e.currentTarget);
      $$('.rc-pdf', stage).forEach(b => {
        b.onclick = () => download(`/api/erp/exams/${curExam.id}/report-card/${b.dataset.eid}/pdf`, b);
      });
    }

    $$('#eac-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await renderTab();
  }

  window.renderErpAcademicsPage = renderErpAcademicsPage;
})();
