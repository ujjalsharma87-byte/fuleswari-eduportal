/* Class XI & ASSEB Result Preparation Workspace inside Examination Tab */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(String(fr.result || '').split(',')[1] || '');
      fr.onerror = () => reject(new Error('Could not read file.'));
      fr.readAsDataURL(file);
    });
  }

  function badgeCls(st) {
    const u = String(st || '').toUpperCase();
    if (['PROMOTED', 'PUBLISHED', 'APPROVED', 'ACTIVE', 'PRESENT'].includes(u)) return 'badge-ok';
    if (['COMPARTMENT', 'WITHHELD', 'ABSENT', 'FAIL', 'ERROR'].includes(u)) return 'badge-err';
    if (['VERIFIED', 'DRAFT', 'INCOMPLETE', 'EXEMPT'].includes(u)) return 'badge-warn';
    return '';
  }

  async function renderAssebResultsWorkspace(stageEl) {
    const B = window.PortalBridge || {};
    const { api, download, toast, modal, closeModal, esc, getUser } = B;
    if (!api) {
      stageEl.innerHTML = '<div class="empty"><h3>Portal Bridge unavailable</h3></div>';
      return;
    }
    const user = (typeof getUser === 'function' ? getUser() : null) || {};
    const role = user.role || '';
    const canWrite = ['super_admin', 'principal', 'academic', 'office', 'teacher'].includes(role);
    const canConfig = ['super_admin', 'principal', 'academic'].includes(role);
    const isPrincipal = ['super_admin', 'principal'].includes(role);

    const st = {
      classCode: 'XI-ARTS',
      sectionFilter: 'ALL',
      examCode: 'annual',
      subTab: 'tabulation',
      overview: null,
    };

    async function load() {
      st.overview = await api('GET', `/api/erp/asseb/overview?class_code=${encodeURIComponent(st.classCode)}`);
    }

    try {
      await load();
    } catch (e) {
      stageEl.innerHTML = `<div class="empty"><h3>ASSEB Class XI Result Load Error</h3><p>${esc(e.message)}</p></div>`;
      return;
    }

    function render() {
      const ov = st.overview || {};
      const cls = ov.active_class || {};
      const classes = ov.classes || [];
      const kp = ov.kpis || {};
      const cyc = ov.cycle || {};
      const locked = Number(cyc.results_locked || 0) === 1;
      const w = cls.weightage || { ut: 20, hy: 30, annual: 50, pass_pct: 30 };

      stageEl.innerHTML = `
        <div class="asseb-root">
          <div class="stu-hub-hero" style="margin-bottom:14px">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">
              <div>
                <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#fde047;font-weight:700">
                  ASSEB Class XI (Arts / Science / Commerce) &amp; Secondary Integrated Result Engine
                </div>
                <h3 style="margin:2px 0 4px;color:#fff;font-size:20px">${esc(cls.class_label || st.classCode)} &mdash; Result Preparation</h3>
                <div style="font-size:12px;color:#c7d2fe">
                  Formula Weightage: UT Avg ${w.ut}% + Half-Yearly ${w.hy}% + Annual ${w.annual}% &bull; Pass Criteria: ${w.pass_pct}% + Subject Theory/Practical Check
                </div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <select id="as-sel-class" style="padding:7px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.35);background:rgba(15,23,42,.45);color:#fff">
                  ${classes.map(c => `<option value="${esc(c.class_code)}" ${c.class_code === st.classCode ? 'selected' : ''}>${esc(c.class_label)}</option>`).join('')}
                </select>
                <span class="badge ${badgeCls(cyc.workflow_status)}">${esc(cyc.workflow_status || 'DRAFT')} ${locked ? '(LOCKED)' : ''}</span>
                ${canConfig ? '<button class="btn btn-sm" id="as-btn-rules" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">Rules &amp; Weightage</button>' : ''}
                ${canConfig ? '<button class="btn btn-sm" id="as-btn-vlsync" style="background:#fde047;color:#1e1b4b;border-color:#fde047;font-weight:700">Sync VidyaLedger DB</button>' : ''}
              </div>
            </div>

            <div class="stu-hub-kpis" style="margin-top:12px;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px">
              <div class="stu-kpi-glass"><small>Students Enrolled</small><strong>${kp.total_students || 0}</strong></div>
              <div class="stu-kpi-glass"><small>Promoted</small><strong>${kp.promoted || 0}</strong></div>
              <div class="stu-kpi-glass"><small>Compartment</small><strong>${kp.compartment || 0}</strong></div>
              <div class="stu-kpi-glass"><small>Withheld</small><strong>${kp.withheld || 0}</strong></div>
              <div class="stu-kpi-glass"><small>Pass Rate</small><strong>${Number(kp.pass_rate_pct || 0).toFixed(1)}%</strong></div>
              <div class="stu-kpi-glass"><small>Class Average</small><strong>${Number(kp.average_pct || 0).toFixed(1)}%</strong></div>
              <div class="stu-kpi-glass"><small>20-Pt Checklist</small><strong>${kp.checklist_done || 0}/${kp.checklist_total || 20}</strong></div>
            </div>
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px" id="as-subnav">
            ${[
              ['students', '1. Students & Stream Import'],
              ['marks', '2. Marks Entry & Excel Upload'],
              ['tabulation', '3. Tabulation & Marksheets'],
              ['checklist', '4. Checklist, Approval & Audit'],
            ].map(([id, lbl]) => `
              <button class="btn btn-sm ${st.subTab === id ? 'btn-primary' : ''}" data-as-tab="${id}">${esc(lbl)}</button>
            `).join('')}
          </div>

          <div id="as-body"></div>
        </div>`;

      $('#as-sel-class', stageEl).addEventListener('change', async e => {
        st.classCode = e.target.value;
        st.sectionFilter = 'ALL';
        await load();
        render();
      });

      $$('[data-as-tab]', stageEl).forEach(b => {
        b.addEventListener('click', () => {
          st.subTab = b.dataset.asTab;
          render();
        });
      });

      const rulesBtn = $('#as-btn-rules', stageEl);
      if (rulesBtn && modal) {
        rulesBtn.addEventListener('click', () => {
          modal(`Configure ${esc(cls.class_label)} Rules &amp; Weightage`, `
            <form id="as-rules-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label style="grid-column:span 2">Class / Stream Label<input class="inp" name="class_label" value="${esc(cls.class_label)}"></label>
              <label style="grid-column:span 2">Sections (comma separated)<input class="inp" name="sections" value="${esc((cls.sections || ['A']).join(', '))}"></label>
              <label>Unit Tests Weight (%)<input class="inp" type="number" name="ut" value="${w.ut ?? 20}"></label>
              <label>Half-Yearly Weight (%)<input class="inp" type="number" name="hy" value="${w.hy ?? 30}"></label>
              <label>Annual Weight (%)<input class="inp" type="number" name="annual" value="${w.annual ?? 50}"></label>
              <label>Minimum Overall Pass (%)<input class="inp" type="number" name="pass_pct" value="${w.pass_pct ?? 30}"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Rules</button></div>
            </form>`);
          const rf = $('#as-rules-f');
          rf.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('POST', '/api/erp/asseb/classes/config', {
                class_code: cls.class_code,
                class_label: rf.class_label.value,
                stream_name: cls.stream_name,
                class_level: cls.class_level,
                sections: rf.sections.value,
                weightage: {
                  ut: Number(rf.ut.value || 0),
                  hy: Number(rf.hy.value || 0),
                  annual: Number(rf.annual.value || 0),
                  pass_pct: Number(rf.pass_pct.value || 30),
                },
              });
              closeModal();
              toast('Class rules & weightage saved.', 'ok');
              await load();
              render();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const syncBtn = $('#as-btn-vlsync', stageEl);
      if (syncBtn) {
        syncBtn.addEventListener('click', async () => {
          try {
            const res = await api('POST', '/api/erp/asseb/sync-vidyaledger', {});
            toast(`Synced ${res.imported_students} students and ${res.imported_marks_ops} mark entries from VidyaLedger DB.`, 'ok');
            await load();
            render();
          } catch (err) { toast(err.message, 'err'); }
        });
      }

      const body = $('#as-body', stageEl);
      if (st.subTab === 'students') renderStudentsSubTab(body);
      else if (st.subTab === 'marks') renderMarksSubTab(body);
      else if (st.subTab === 'tabulation') renderTabulationSubTab(body);
      else renderChecklistSubTab(body);
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 1: STUDENTS & STREAM IMPORT
    // -------------------------------------------------------------------------
    function renderStudentsSubTab(body) {
      const ov = st.overview;
      const cls = ov.active_class;
      const studs = ov.students || [];
      const elecs = ov.electives || [];
      const locked = Number(ov.cycle?.results_locked || 0) === 1 && !isPrincipal;

      body.innerHTML = `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
            <h4 style="margin:0">${esc(cls.class_label)} — Students (${studs.length})</h4>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="btn btn-sm" id="as-dl-stu-tpl">Download Student .xlsx Template</button>
              ${canWrite && !locked ? '<button class="btn btn-sm" id="as-up-stu-btn">Import Students (.xlsx/.csv)</button>' : ''}
              ${canWrite && !locked ? '<button class="btn btn-sm btn-primary" id="as-add-stu">+ Add Student</button>' : ''}
            </div>
          </div>
          <div style="overflow:auto">
            <table class="tbl"><thead><tr>
              <th>Roll No</th><th>Sec</th><th>Student Name</th><th>Admission No</th><th>Reg No</th><th>Elective</th><th>Status</th><th>Action</th>
            </tr></thead><tbody>
              ${studs.length ? studs.map(s => `<tr>
                <td><strong>${s.roll_no}</strong></td>
                <td>${esc(s.section_code)}</td>
                <td><strong>${esc(s.student_name)}</strong></td>
                <td>${esc(s.admission_no || '-')}</td>
                <td>${esc(s.registration_no || '-')}</td>
                <td>${esc(s.elective_subject || '-')}</td>
                <td><span class="badge ${badgeCls(s.status)}">${esc(s.status)}</span></td>
                <td>${canWrite && !locked ? `<button class="btn btn-sm" data-as-edstu="${s.id}">Edit</button>` : '-'}</td>
              </tr>`).join('') : '<tr><td colspan="8" class="muted">No students added for this class/stream yet. Add students manually, import an Excel/CSV sheet, or click Sync VidyaLedger DB.</td></tr>'}
            </tbody></table>
          </div>
        </div>`;

      $('#as-dl-stu-tpl', body).addEventListener('click', btn => {
        download(`/api/erp/asseb/students/template?class_code=${encodeURIComponent(st.classCode)}`, btn.currentTarget);
      });

      const upBtn = $('#as-up-stu-btn', body);
      if (upBtn) {
        upBtn.addEventListener('click', () => {
          const inp = document.createElement('input');
          inp.type = 'file';
          inp.accept = '.xlsx,.csv';
          inp.addEventListener('change', async () => {
            const f = inp.files?.[0];
            if (!f) return;
            try {
              const b64 = await fileToBase64(f);
              const res = await api('POST', '/api/erp/asseb/students/import', {
                class_code: st.classCode, filename: f.name, content_base64: b64, mode: 'MERGE',
              });
              toast(`Imported ${res.imported} students (${res.error_count} skipped/errors).`, res.imported > 0 ? 'ok' : 'err');
              await load();
              render();
            } catch (err) { toast(err.message, 'err'); }
          });
          inp.click();
        });
      }

      const openStuModal = (existing) => {
        const s = existing || {};
        modal(existing ? `Edit Student — ${esc(s.student_name)}` : `Add Student to ${esc(cls.class_label)}`, `
          <form id="as-stu-f" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <label>Student Name *<input class="inp" name="student_name" value="${esc(s.student_name || '')}" required></label>
            <label>Roll No *<input class="inp" type="number" min="1" name="roll_no" value="${s.roll_no || (studs.length + 1)}" required></label>
            <label>Section<select class="inp" name="section_code">${(cls.sections || ['A']).map(sc => `<option ${sc === s.section_code ? 'selected' : ''}>${esc(sc)}</option>`).join('')}</select></label>
            <label>Elective Subject<input class="inp" name="elective_subject" list="as-elec-dl" value="${esc(s.elective_subject || '')}"></label>
            <label>Admission No<input class="inp" name="admission_no" value="${esc(s.admission_no || '')}"></label>
            <label>Registration No<input class="inp" name="registration_no" value="${esc(s.registration_no || '')}"></label>
            <label>Guardian Name<input class="inp" name="guardian_name" value="${esc(s.guardian_name || '')}"></label>
            <label>Status<select class="inp" name="status">${['ACTIVE', 'WITHHELD', 'ABSENT', 'TRANSFERRED'].map(x => `<option ${x === (s.status || 'ACTIVE') ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
            <datalist id="as-elec-dl">${elecs.map(e => `<option value="${esc(e.elective_name)}"></option>`).join('')}</datalist>
            <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Student</button></div>
          </form>`);
        const f = $('#as-stu-f');
        f.addEventListener('submit', async e => {
          e.preventDefault();
          const b = Object.fromEntries(new FormData(f).entries());
          b.class_code = st.classCode;
          if (existing?.id) b.id = existing.id;
          try {
            await api('POST', '/api/erp/asseb/students', b);
            closeModal();
            toast('Student record saved.', 'ok');
            await load();
            render();
          } catch (err) { toast(err.message, 'err'); }
        });
      };

      const addBtn = $('#as-add-stu', body);
      if (addBtn) addBtn.addEventListener('click', () => openStuModal(null));
      $$('[data-as-edstu]', body).forEach(b => {
        b.addEventListener('click', () => {
          const found = studs.find(x => String(x.id) === b.dataset.asEdstu);
          if (found) openStuModal(found);
        });
      });
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 2: MARKS ENTRY & EXCEL IMPORT
    // -------------------------------------------------------------------------
    function renderMarksSubTab(body) {
      const ov = st.overview;
      const cls = ov.active_class;
      const subjects = cls.subjects || [];
      const studs = (ov.students || []).filter(s => st.sectionFilter === 'ALL' || s.section_code === st.sectionFilter);
      const isUt = ['ut1', 'ut2'].includes(st.examCode);
      const locked = Number(ov.cycle?.results_locked || 0) === 1 && !isPrincipal;

      body.innerHTML = `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px">
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select class="inp" id="as-mk-exam">
                <option value="ut1" ${st.examCode === 'ut1' ? 'selected' : ''}>First Unit Test (UT1)</option>
                <option value="hy" ${st.examCode === 'hy' ? 'selected' : ''}>Half-Yearly Examination</option>
                <option value="ut2" ${st.examCode === 'ut2' ? 'selected' : ''}>Second Unit Test (UT2)</option>
                <option value="annual" ${st.examCode === 'annual' ? 'selected' : ''}>Annual Examination</option>
              </select>
              <select class="inp" id="as-mk-sec">
                <option value="ALL" ${st.sectionFilter === 'ALL' ? 'selected' : ''}>All Sections</option>
                ${(cls.sections || ['A']).map(sc => `<option value="${esc(sc)}" ${st.sectionFilter === sc ? 'selected' : ''}>Section ${esc(sc)}</option>`).join('')}
              </select>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="btn btn-sm" id="as-dl-mk-tpl">Download Marks .xlsx Template</button>
              ${canWrite && !locked ? '<button class="btn btn-sm" id="as-up-mk-btn">Upload Filled Marks (.xlsx/.csv)</button>' : ''}
              ${canWrite && !locked ? '<button class="btn btn-sm btn-primary" id="as-save-mk-btn">Save All Marks</button>' : ''}
            </div>
          </div>

          <div style="overflow:auto">
            <table class="tbl">
              <thead><tr>
                <th>Roll</th><th>Student Name</th>
                ${subjects.map(sub => `<th>${esc(sub.name)}<br><small class="muted">${isUt ? `Max ${sub.utMax}` : `Th ${sub.theoryMax} + ${sub.iaLabel || 'IA'} ${sub.iaMax}`}</small></th>`).join('')}
              </tr></thead>
              <tbody>
                ${studs.length ? studs.map(stu => `<tr>
                  <td><strong>${stu.roll_no}</strong> (${esc(stu.section_code)})</td>
                  <td style="min-width:150px">${esc(stu.student_name)}</td>
                  ${subjects.map(sub => {
                    const att = (stu.exam_status?.[st.examCode] || {})[sub.key] || 'PRESENT';
                    if (isUt) {
                      const v = (stu.marks?.[st.examCode] || {})[sub.key] ?? '';
                      return `<td>
                        <div style="display:flex;gap:4px;align-items:center">
                          <input class="inp" data-cell="${stu.id}:${sub.key}:ut" type="number" step="0.5" min="0" max="${sub.utMax}" value="${v}" style="width:64px;padding:4px" ${locked ? 'disabled' : ''}>
                          <select class="inp" data-att="${stu.id}:${sub.key}" style="width:64px;padding:4px;font-size:11px" ${locked ? 'disabled' : ''}>
                            ${['PRESENT', 'ABSENT', 'EXEMPT', 'WITHHELD', 'NA'].map(x => `<option value="${x}" ${x === att ? 'selected' : ''}>${x.slice(0, 4)}</option>`).join('')}
                          </select>
                        </div>
                      </td>`;
                    }
                    const m = (stu.marks?.[st.examCode] || {})[sub.key] || {};
                    return `<td style="min-width:185px">
                      <div style="display:flex;gap:3px;align-items:center;flex-wrap:wrap">
                        <input title="MCQ/OMR" placeholder="MCQ" class="inp" data-cell="${stu.id}:${sub.key}:mcq" type="number" step="0.5" min="0" value="${m.mcq ?? ''}" style="width:48px;padding:3px" ${locked ? 'disabled' : ''}>
                        <input title="Descriptive" placeholder="Desc" class="inp" data-cell="${stu.id}:${sub.key}:desc" type="number" step="0.5" min="0" value="${m.desc ?? ''}" style="width:48px;padding:3px" ${locked ? 'disabled' : ''}>
                        <input title="Practical / IA" placeholder="Prac" class="inp" data-cell="${stu.id}:${sub.key}:ia" type="number" step="0.5" min="0" value="${m.ia ?? ''}" style="width:46px;padding:3px" ${locked ? 'disabled' : ''}>
                        <select class="inp" data-att="${stu.id}:${sub.key}" style="width:58px;padding:3px;font-size:11px" ${locked ? 'disabled' : ''}>
                          ${['PRESENT', 'ABSENT', 'EXEMPT', 'WITHHELD', 'NA'].map(x => `<option value="${x}" ${x === att ? 'selected' : ''}>${x.slice(0, 4)}</option>`).join('')}
                        </select>
                      </div>
                    </td>`;
                  }).join('')}
                </tr>`).join('') : `<tr><td colspan="${2 + subjects.length}" class="muted">No students found in selected section.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>`;

      $('#as-mk-exam', body).addEventListener('change', e => { st.examCode = e.target.value; render(); });
      $('#as-mk-sec', body).addEventListener('change', e => { st.sectionFilter = e.target.value; render(); });
      $('#as-dl-mk-tpl', body).addEventListener('click', e => {
        const sec = st.sectionFilter === 'ALL' ? (cls.sections?.[0] || 'A') : st.sectionFilter;
        download(`/api/erp/asseb/marks/template?class_code=${encodeURIComponent(st.classCode)}&exam_code=${encodeURIComponent(st.examCode)}&section_code=${encodeURIComponent(sec)}`, e.currentTarget);
      });

      const upMk = $('#as-up-mk-btn', body);
      if (upMk) {
        upMk.addEventListener('click', () => {
          const inp = document.createElement('input');
          inp.type = 'file';
          inp.accept = '.xlsx,.csv';
          inp.addEventListener('change', async () => {
            const f = inp.files?.[0];
            if (!f) return;
            try {
              const b64 = await fileToBase64(f);
              const res = await api('POST', '/api/erp/asseb/marks/import', {
                class_code: st.classCode, exam_code: st.examCode, filename: f.name, content_base64: b64,
              });
              toast(`Imported ${res.saved} mark entries cleanly.`, 'ok');
              await load();
              render();
            } catch (err) { toast(err.message, 'err'); }
          });
          inp.click();
        });
      }

      const saveBtn = $('#as-save-mk-btn', body);
      if (saveBtn) {
        saveBtn.addEventListener('click', async () => {
          const entries = [];
          studs.forEach(stu => {
            subjects.forEach(sub => {
              const attEl = $(`[data-att="${stu.id}:${sub.key}"]`, body);
              const att = attEl ? attEl.value : 'PRESENT';
              if (isUt) {
                const uEl = $(`[data-cell="${stu.id}:${sub.key}:ut"]`, body);
                entries.push({ student_id: stu.id, subject_key: sub.key, att_status: att, ut_mark: Number(uEl?.value || 0) });
              } else {
                const mEl = $(`[data-cell="${stu.id}:${sub.key}:mcq"]`, body);
                const dEl = $(`[data-cell="${stu.id}:${sub.key}:desc"]`, body);
                const iEl = $(`[data-cell="${stu.id}:${sub.key}:ia"]`, body);
                entries.push({
                  student_id: stu.id, subject_key: sub.key, att_status: att,
                  mcq_mark: Number(mEl?.value || 0), desc_mark: Number(dEl?.value || 0), ia_mark: Number(iEl?.value || 0),
                });
              }
            });
          });
          try {
            const res = await api('POST', '/api/erp/asseb/marks/batch', {
              class_code: st.classCode, exam_code: st.examCode, entries, reason: 'Interactive Grid Save',
            });
            toast(`Saved ${res.saved} subject marks and recalculated promotion results.`, 'ok');
            await load();
            render();
          } catch (err) { toast(err.message, 'err'); }
        });
      }
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 3: TABULATION SHEET & MARKSHEETS
    // -------------------------------------------------------------------------
    function renderTabulationSubTab(body) {
      const ov = st.overview;
      const cls = ov.active_class;
      const studs = ov.students || [];

      body.innerHTML = `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px">
            <h4 style="margin:0">${esc(cls.class_label)} — Broadsheet Tabulation &amp; Promotion Status</h4>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="btn btn-sm btn-primary" id="as-dl-xlsx">Export 7-Sheet Master .xlsx</button>
              <button class="btn btn-sm" id="as-dl-tr-pdf">Download Tabulation Register (PDF)</button>
            </div>
          </div>
          <div style="overflow:auto">
            <table class="tbl"><thead><tr>
              <th>Roll</th><th>Sec</th><th>Student Name</th><th>UT1 %</th><th>UT2 %</th><th>UT Avg</th><th>HY %</th><th>Annual %</th><th>Final Weighted %</th><th>Grade</th><th>Division</th><th>Status</th><th>Failed / Remarks</th><th>Marksheet</th>
            </tr></thead><tbody>
              ${studs.length ? studs.map(s => {
                const ev = s.evaluation || {};
                const failTxt = ev.annual?.allPassed ? 'All Clear' : (ev.annual?.failedSubjects || []).join('; ');
                return `<tr>
                  <td><strong>${s.roll_no}</strong></td>
                  <td>${esc(s.section_code)}</td>
                  <td><strong>${esc(s.student_name)}</strong></td>
                  <td>${ev.ut1?.pct ?? 0}%</td>
                  <td>${ev.ut2?.pct ?? 0}%</td>
                  <td>${ev.utAvgPct ?? 0}%</td>
                  <td>${ev.hy?.pct ?? 0}%</td>
                  <td>${ev.annual?.pct ?? 0}%</td>
                  <td><strong>${ev.finalPct ?? 0}%</strong></td>
                  <td><strong>${esc(ev.grade || '-')}</strong></td>
                  <td>${esc(ev.division || '-')}</td>
                  <td><span class="badge ${badgeCls(ev.status)}">${esc(ev.status)}</span></td>
                  <td style="max-width:240px;font-size:12px">${esc(failTxt)}</td>
                  <td><button class="btn btn-sm" data-as-ms="${s.id}">SERC PDF</button></td>
                </tr>`;
              }).join('') : '<tr><td colspan="14" class="muted">No evaluated student results yet. Import students and enter marks first.</td></tr>'}
            </tbody></table>
          </div>
        </div>`;

      $('#as-dl-xlsx', body).addEventListener('click', e => {
        download(`/api/erp/asseb/export/workbook?class_code=${encodeURIComponent(st.classCode)}`, e.currentTarget);
      });
      $('#as-dl-tr-pdf', body).addEventListener('click', e => {
        download(`/api/erp/asseb/export/tabulation-pdf?class_code=${encodeURIComponent(st.classCode)}`, e.currentTarget);
      });
      $$('[data-as-ms]', body).forEach(b => {
        b.addEventListener('click', () => download(`/api/erp/asseb/marksheet/${b.dataset.asMs}/pdf`, b));
      });
    }

    // -------------------------------------------------------------------------
    // SUB-TAB 4: 20-POINT CHECKLIST, PRINCIPAL APPROVAL & MARKS AUDIT
    // -------------------------------------------------------------------------
    async function renderChecklistSubTab(body) {
      const ov = st.overview;
      const cyc = ov.cycle || {};
      const labels = ov.checklist_labels || [];
      const vals = cyc.checklist || [];
      let audits = [];
      try {
        const ar = await api('GET', '/api/erp/asseb/marks/audit');
        audits = ar.items || [];
      } catch (_) { audits = []; }

      body.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h4 style="margin:0">20-Point Examination Committee Checklist &amp; Principal Lock (${esc(cyc.workflow_status || 'DRAFT')})</h4>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${canWrite ? '<button class="btn btn-sm" id="as-save-chk">Save Checklist</button>' : ''}
                ${canWrite ? '<button class="btn btn-sm" data-cyc="VERIFY">Mark Verified</button>' : ''}
                ${isPrincipal ? '<button class="btn btn-sm btn-primary" data-cyc="APPROVE">Approve &amp; Lock</button>' : ''}
                ${isPrincipal ? '<button class="btn btn-sm btn-primary" data-cyc="PUBLISH">Publish Official Results</button>' : ''}
                ${isPrincipal && Number(cyc.results_locked || 0) === 1 ? '<button class="btn btn-sm" data-cyc="UNLOCK">Unlock Results</button>' : ''}
              </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:6px">
              ${labels.map((lbl, idx) => `
                <label style="display:flex;gap:8px;align-items:flex-start;font-size:13px;padding:6px 8px;border-radius:8px;background:rgba(15,23,42,.04)">
                  <input type="checkbox" data-chk-idx="${idx}" ${vals[idx] ? 'checked' : ''} ${canWrite ? '' : 'disabled'}>
                  <span>${idx + 1}. ${esc(lbl)}</span>
                </label>`).join('')}
            </div>
          </div>

          <div class="card">
            <h4 style="margin-top:0">Audited Marks Modification History (${audits.length})</h4>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Time</th><th>Student</th><th>Exam / Subject</th><th>Old</th><th>New</th><th>Reason</th><th>Edited By</th></tr></thead><tbody>
                ${audits.length ? audits.map(a => `<tr>
                  <td><small>${esc(a.created_at)}</small></td>
                  <td>${esc(a.student_name)} (${esc(a.class_code)} Roll ${a.roll_no})</td>
                  <td>${esc(String(a.exam_code).toUpperCase())} / ${esc(a.subject_key)}</td>
                  <td><small>${esc(a.old_values_json)}</small></td>
                  <td><small>${esc(a.new_values_json)}</small></td>
                  <td>${esc(a.reason)}</td>
                  <td>${esc(a.edited_by)}</td>
                </tr>`).join('') : '<tr><td colspan="7" class="muted">No marks alterations recorded yet.</td></tr>'}
              </tbody></table>
            </div>
          </div>
        </div>`;

      const getChk = () => labels.map((_, idx) => Boolean($(`[data-chk-idx="${idx}"]`, body)?.checked));
      const saveChk = $('#as-save-chk', body);
      if (saveChk) {
        saveChk.addEventListener('click', async () => {
          try {
            await api('POST', '/api/erp/asseb/cycle/workflow', { class_code: st.classCode, checklist: getChk() });
            toast('Checklist saved.', 'ok');
            await load();
            render();
          } catch (err) { toast(err.message, 'err'); }
        });
      }
      $$('[data-cyc]', body).forEach(b => {
        b.addEventListener('click', async () => {
          try {
            await api('POST', '/api/erp/asseb/cycle/workflow', { class_code: st.classCode, action: b.dataset.cyc, checklist: getChk() });
            toast(`Result workflow -> ${b.dataset.cyc} updated.`, 'ok');
            await load();
            render();
          } catch (err) { toast(err.message, 'err'); }
        });
      });
    }

    render();
  }

  window.renderAssebResultsWorkspace = renderAssebResultsWorkspace;
})();
