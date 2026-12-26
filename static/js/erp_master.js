/* Fuleswari EduPortal — Phase 2 Master Data UI: Students (Admissions, Promotions, TC, Vault), Staff Service & Holidays */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(file);
    });
  }

  /* ------------------------------------------------------------------ 1. HOLIDAYS WIDGET (inside School Setup) */
  async function renderHolidaysWidget(container, canEdit) {
    if (!container) return;
    const { api, toast, esc, ic } = window.PortalBridge;
    let sessRes, holRes;
    try {
      [sessRes, holRes] = await Promise.all([api('GET', '/api/academic-sessions'), api('GET', '/api/erp/holidays')]);
    } catch (ex) {
      container.innerHTML = `<div class="card"><div class="empty"><p>${esc(ex.message)}</p></div></div>`;
      return;
    }
    const items = holRes.items || [];
    const activeSess = sessRes.active;

    container.innerHTML = `
      <div class="card" style="margin-top:16px">
        <div class="card-h">
          <h3>${ic('calendar')} School Calendar &amp; Holidays (${items.length})</h3>
          <div style="display:flex;gap:8px;align-items:center">
            <span class="badge indigo">${esc(activeSess?.session_name || '')}</span>
            ${canEdit ? `<button type="button" class="btn btn-primary btn-sm" id="add-hol-btn">${ic('plus')} Add Holiday / Event</button>` : ''}
          </div>
        </div>
        ${canEdit ? `
          <form id="hol-inline-form" class="hidden" style="margin-bottom:14px;padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--bg)">
            <div class="grid g-4" style="gap:10px">
              <div class="fg"><label>Date <span class="req">*</span></label><input type="date" id="hol-date" required></div>
              <div class="fg"><label>Title (English) <span class="req">*</span></label><input id="hol-title" placeholder="e.g. Bohag Bihu Vacation" required></div>
              <div class="fg"><label>Title (Assamese)</label><input id="hol-title-as" placeholder="ব'হাগ বিহু বন্ধ"></div>
              <div class="fg"><label>Category</label>
                <select id="hol-cat">
                  <option value="HOLIDAY">HOLIDAY</option>
                  <option value="VACATION">VACATION</option>
                  <option value="EXAM">EXAM</option>
                  <option value="EVENT">EVENT</option>
                  <option value="OBSERVANCE">OBSERVANCE</option>
                </select>
              </div>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
              <button type="button" class="btn btn-ghost btn-sm" id="hol-cancel">Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">${ic('check')} Save Holiday</button>
            </div>
          </form>
        ` : ''}
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Date</th><th>Title</th><th>Category</th>${canEdit ? '<th style="text-align:right">Action</th>' : ''}</tr></thead>
            <tbody>
              ${items.length ? items.map(h => `
                <tr>
                  <td style="white-space:nowrap"><b>${esc(h.holiday_date)}</b></td>
                  <td><strong>${esc(h.title)}</strong>${h.title_as ? `<div class="muted" style="font-size:12px">${esc(h.title_as)}</div>` : ''}</td>
                  <td><span class="badge ${h.category === 'EXAM' ? 'amber' : h.category === 'VACATION' ? 'indigo' : 'green'}">${esc(h.category)}</span></td>
                  ${canEdit ? `<td style="text-align:right"><button type="button" class="icon-btn danger del-hol" data-id="${h.id}">${ic('trash')}</button></td>` : ''}
                </tr>
              `).join('') : '<tr><td colspan="4" class="muted">No holidays or calendar events recorded for this session yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    window.hydrateIcons(container);

    if (canEdit) {
      const form = $('#hol-inline-form', container);
      $('#add-hol-btn', container).onclick = () => form.classList.toggle('hidden');
      $('#hol-cancel', container).onclick = () => form.classList.add('hidden');
      form.onsubmit = async e => {
        e.preventDefault();
        try {
          await api('POST', '/api/erp/holidays', {
            session_id: activeSess?.id,
            holiday_date: $('#hol-date', container).value,
            title: $('#hol-title', container).value.trim(),
            title_as: $('#hol-title-as', container).value.trim(),
            category: $('#hol-cat', container).value,
          });
          toast('Holiday added to school calendar.', 'success');
          await renderHolidaysWidget(container, canEdit);
        } catch (ex) {
          toast(ex.message, 'error');
        }
      };
      $$('.del-hol', container).forEach(btn => {
        btn.onclick = async () => {
          try {
            await api('DELETE', `/api/erp/holidays/${btn.dataset.id}`);
            toast('Holiday removed.', 'info');
            await renderHolidaysWidget(container, canEdit);
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      });
    }
  }

  /* ------------------------------------------------------------------ 2. STUDENT ADMISSION & MANAGEMENT (Module B) */
  async function renderErpStudentsPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, esc, ic, can } = B;
    const canWrite = can(['super_admin', 'principal', 'academic', 'office']);
    const canPromoteOrTc = can(['super_admin', 'principal', 'academic']);

    const [sessRes, secRes] = await Promise.all([api('GET', '/api/academic-sessions'), api('GET', '/api/sections')]);
    const sessions = sessRes.items || [];
    const activeSess = sessRes.active || sessions[0];
    const sections = secRes.items || [];

    const reqStuTab = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = ['roster', 'import', 'promote', 'tc'].includes(reqStuTab) ? reqStuTab : 'roster';
    let filterSessId = activeSess ? String(activeSess.id) : '';
    let filterSecId = '';
    let filterStatus = '';
    let filterQuery = '';
    let page = 1;
    let previewData = null;

    const tabs = [
      { id: 'roster', label: 'Admissions & Roster', icon: 'users' },
      { id: 'import', label: 'Bulk Excel Import', icon: 'download' },
      { id: 'promote', label: 'Session Promotion', icon: 'layers' },
      { id: 'tc', label: 'TC & Certificates Register', icon: 'clipboard' },
    ];

    el.innerHTML = `
      <div class="card">
        <div class="erp-tabs" id="stu-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" role="tab" aria-selected="${t.id === activeTab ? 'true' : 'false'}" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="stu-stage" style="margin-top:16px"></div>
      </div>
    `;
    const stage = $('#stu-stage', el);

    async function renderTab() {
      $$('#stu-tabs .erp-tab', el).forEach(b => {
        const isAct = b.dataset.tab === activeTab;
        b.classList.toggle('active', isAct);
        b.setAttribute('aria-selected', String(isAct));
      });
      stage.innerHTML = B.ui?.skeletonCards(4) || '<div class="skeleton" style="height:240px"></div>';
      try {
        if (activeTab === 'roster') await renderRosterTab();
        else if (activeTab === 'import') await renderImportTab();
        else if (activeTab === 'promote') await renderPromoteTab();
        else if (activeTab === 'tc') await renderTcRegisterTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    function openAdmissionModal() {
      modal({
        title: 'New Student Admission',
        icon: 'user',
        body: `
          <div class="form-grid">
            <div class="fg full"><label>Student Full Name <span class="req">*</span></label><input id="adm-name" placeholder="Full name"></div>
            <div class="fg"><label>Registration No</label><input id="adm-reg" placeholder="Optional unique Reg No"></div>
            <div class="fg"><label>Date of Birth</label><input id="adm-dob" type="date"></div>
            <div class="fg"><label>Class &amp; Section <span class="req">*</span></label>
              <select id="adm-sec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Roll No <span class="req">*</span></label><input id="adm-roll" placeholder="e.g. 1"></div>
            <div class="fg"><label>Gender</label>
              <select id="adm-gender"><option value="Female">Female</option><option value="Male">Male</option><option value="Other">Other</option></select>
            </div>
            <div class="fg"><label>Category</label><input id="adm-cat" placeholder="General / OBC / SC / ST"></div>
            <div class="fg"><label>Guardian Name</label><input id="adm-gname" placeholder="Parent / Guardian full name"></div>
            <div class="fg"><label>Guardian Phone</label><input id="adm-gphone" placeholder="Mobile number"></div>
            <div class="fg"><label>Relation</label><input id="adm-grel" value="Guardian"></div>
            <div class="fg"><label>Previous School</label><input id="adm-prev" placeholder="Previous institution"></div>
            <div class="fg full"><label>Elective / Stream</label><input id="adm-elec" placeholder="Optional elective subjects"></div>
            <div class="fg full"><label>Address</label><input id="adm-addr" placeholder="Residential address"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:14px">
            <button type="button" class="btn btn-ghost" id="adm-cancel">Cancel</button>
            <button type="button" class="btn btn-primary" id="adm-save">${ic('check')} Admit Student</button>
          </div>
        `,
        onOpen: (form, close) => {
          $('#adm-cancel', form).onclick = () => close();
          $('#adm-save', form).onclick = async () => {
            const payload = {
              session_id: filterSessId ? Number(filterSessId) : undefined,
              full_name: $('#adm-name', form).value.trim(),
              registration_no: $('#adm-reg', form).value.trim(),
              dob: $('#adm-dob', form).value,
              section_id: Number($('#adm-sec', form).value),
              roll_no: $('#adm-roll', form).value.trim(),
              gender: $('#adm-gender', form).value,
              category: $('#adm-cat', form).value.trim(),
              guardian_name: $('#adm-gname', form).value.trim(),
              guardian_phone: $('#adm-gphone', form).value.trim(),
              guardian_relation: $('#adm-grel', form).value.trim(),
              previous_school: $('#adm-prev', form).value.trim(),
              elective_subjects: $('#adm-elec', form).value.trim(),
              address: $('#adm-addr', form).value.trim(),
            };
            const btn = $('#adm-save', form);
            btn.disabled = true;
            try {
              const res = await api('POST', '/api/erp/students', payload);
              close();
              toast(`Admitted ${res.profile.full_name} (${res.profile.student_uid})`, 'success', 5000);
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Student Admitted', message: `${res.profile.full_name} (${res.profile.student_uid})` });
              await renderRosterTab();
            } catch (ex) {
              toast(ex.message, 'error');
              btn.disabled = false;
            }
          };
        },
      });
    }

    async function openStudentDetailModal(studentId) {
      const d = await api('GET', `/api/erp/students/${studentId}`);
      const p = d.profile;
      const g = (d.guardians && d.guardians[0]) || {};
      const enrols = d.enrolments || [];
      const docs = d.documents || [];
      const ck = p.doc_checklist || {};

      modal({
        title: `${p.full_name} · ${p.student_uid}`,
        icon: 'user',
        body: `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
            <div>
              <span class="badge indigo">${esc(p.student_uid)}</span>
              <span class="badge ${p.status === 'ACTIVE' ? 'green' : 'red'}">${esc(p.status)}</span>
              ${p.tc_number ? `<span class="badge amber">TC: ${esc(p.tc_number)}</span>` : ''}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-ghost btn-sm" id="sd-idcard">${ic('printer')} ID Card</button>
              ${canPromoteOrTc && p.status === 'ACTIVE' ? `<button type="button" class="btn btn-danger btn-sm" id="sd-tc">${ic('alert')} Issue TC / Withdraw</button>` : ''}
            </div>
          </div>

          <div class="grid g-2" style="gap:10px;margin-bottom:12px;font-size:13px">
            <div class="card" style="padding:10px 12px">
              <div><b>Registration No:</b> ${esc(p.registration_no || '—')}</div>
              <div><b>DOB / Gender:</b> ${esc(p.dob || '—')} · ${esc(p.gender)}</div>
              <div><b>Category:</b> ${esc(p.category || '—')}</div>
              <div><b>Previous School:</b> ${esc(p.previous_school || '—')}</div>
            </div>
            <div class="card" style="padding:10px 12px">
              <div><b>Guardian:</b> ${esc(g.full_name || '—')} (${esc(g.relation || 'Guardian')})</div>
              <div><b>Phone:</b> ${esc(g.phone || p.phone || '—')}</div>
              <div><b>Address:</b> ${esc(p.address || g.address || '—')}</div>
              <div><b>Checklist:</b> ${Object.entries(ck).filter(([, v]) => v).map(([k]) => k).join(', ') || 'None verified'}</div>
            </div>
          </div>

          <h4 style="margin:8px 0 6px;font-size:13.5px">Enrolment History Across Sessions (${enrols.length})</h4>
          <div class="table-wrap" style="margin-bottom:12px">
            <table class="tbl">
              <thead><tr><th>Session</th><th>Class &amp; Section</th><th>Roll</th><th>Status</th><th>Remarks</th></tr></thead>
              <tbody>
                ${enrols.map(e => `
                  <tr>
                    <td><b>${esc(e.session_name)}</b></td>
                    <td>${esc(e.section_label)}</td>
                    <td>${esc(e.roll_no)}</td>
                    <td><span class="badge ${e.enrolment_status === 'ACTIVE' ? 'green' : e.enrolment_status === 'PROMOTED' ? 'indigo' : 'red'}">${esc(e.enrolment_status)}</span></td>
                    <td style="font-size:12px">${esc(e.remarks || '—')}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>

          <h4 style="margin:8px 0 6px;font-size:13.5px">Private Document Vault (${docs.length})</h4>
          ${canWrite ? `
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
              <select id="sd-doctype" style="padding:6px 8px;border:1px solid var(--line);border-radius:8px">
                <option value="birth_certificate">Birth Certificate</option>
                <option value="previous_tc">Previous TC</option>
                <option value="aadhaar_copy">Aadhaar Copy</option>
                <option value="passport_photo">Passport Photo</option>
                <option value="other">Other Document</option>
              </select>
              <input type="file" id="sd-docfile" accept=".pdf,.jpg,.jpeg,.png,.webp">
              <button type="button" class="btn btn-primary btn-sm" id="sd-docupload">Upload</button>
            </div>
          ` : ''}
          <div class="list">
            ${docs.length ? docs.map(doc => `
              <div class="list-item">
                <div><b>${esc(doc.original_name)}</b> <small class="muted">(${Math.round(doc.size_bytes / 1024)} KB)</small></div>
                <button type="button" class="btn btn-ghost btn-sm sd-dl" data-doc="${doc.id}" data-name="${esc(doc.original_name)}">${ic('download')} Download</button>
              </div>
            `).join('') : '<div class="muted" style="font-size:12.5px">No documents uploaded yet.</div>'}
          </div>
        `,
        onOpen: (form, close) => {
          $$('.sd-dl', form).forEach(b => {
            b.onclick = () => download(`/api/erp/documents/${b.dataset.doc}/download`, b, b.dataset.name);
          });
          const upBtn = $('#sd-docupload', form);
          if (upBtn) {
            upBtn.onclick = async () => {
              const f = $('#sd-docfile', form).files[0];
              if (!f) { toast('Select a file first.', 'warn'); return; }
              upBtn.disabled = true;
              try {
                const b64 = await readFileBase64(f);
                await api('POST', `/api/erp/students/${studentId}/documents`, {
                  filename: f.name,
                  doc_type: $('#sd-doctype', form).value,
                  content_base64: b64,
                });
                close();
                toast('Document stored in private vault.', 'success');
                window.SmartOwl?.flashFeedback({ state: 'success', title: 'Document Archived', message: f.name });
                await openStudentDetailModal(studentId);
              } catch (ex) {
                toast(ex.message, 'error');
                upBtn.disabled = false;
              }
            };
          }
          $('#sd-idcard', form).onclick = () => {
            const cur = enrols[0] || {};
            modal({
              title: 'Student Identity Card',
              icon: 'user',
              size: 'sm',
              body: `
                <div class="card" style="padding:16px;border:2px solid var(--primary);text-align:center">
                  <div style="font-weight:800;color:var(--primary-700);font-size:14px">FULESHWARI GIRLS’ HS SCHOOL</div>
                  <div class="muted" style="font-size:11.5px;margin-bottom:10px">Sivasagar, Assam · Student Identity Card</div>
                  <div style="font-size:17px;font-weight:800">${esc(p.full_name)}</div>
                  <div style="margin:6px 0"><span class="badge indigo">${esc(p.student_uid)}</span></div>
                  <div style="font-size:13px;margin-top:8px;text-align:left">
                    <div><b>Session:</b> ${esc(cur.session_name || '')}</div>
                    <div><b>Class &amp; Section:</b> ${esc(cur.section_label || '')} · <b>Roll:</b> ${esc(cur.roll_no || '')}</div>
                    <div><b>Guardian:</b> ${esc(g.full_name || '—')}</div>
                    <div><b>Contact:</b> ${esc(g.phone || p.phone || '—')}</div>
                  </div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:12px">
                  <button type="button" class="btn btn-primary btn-sm" id="id-print-btn">${ic('printer')} Print</button>
                </div>
              `,
              onOpen: f2 => { $('#id-print-btn', f2).onclick = () => window.print(); },
            });
          };
          const tcBtn = $('#sd-tc', form);
          if (tcBtn) {
            tcBtn.onclick = () => {
              close();
              modal({
                title: `Issue TC / Withdraw · ${p.full_name}`,
                icon: 'alert',
                size: 'sm',
                body: `
                  <div class="fg" style="margin-bottom:8px"><label>Action</label>
                    <select id="tc-act"><option value="TRANSFERRED">Transfer Certificate (TC)</option><option value="WITHDRAWN">Withdrawal</option></select>
                  </div>
                  <div class="fg" style="margin-bottom:8px"><label>TC / Withdrawal Date</label><input type="date" id="tc-date"></div>
                  <div class="fg" style="margin-bottom:12px"><label>Reason <span class="req">*</span></label><input id="tc-reason" placeholder="e.g. Parent transferred to Guwahati"></div>
                  <div style="display:flex;justify-content:flex-end;gap:8px">
                    <button type="button" class="btn btn-ghost" id="tc-cancel">Cancel</button>
                    <button type="button" class="btn btn-danger" id="tc-go">Confirm &amp; Issue</button>
                  </div>
                `,
                onOpen: (f2, c2) => {
                  $('#tc-cancel', f2).onclick = () => c2();
                  $('#tc-go', f2).onclick = async () => {
                    try {
                      const res = await api('POST', `/api/erp/students/${studentId}/tc`, {
                        action: $('#tc-act', f2).value,
                        tc_date: $('#tc-date', f2).value,
                        tc_reason: $('#tc-reason', f2).value.trim(),
                      });
                      c2();
                      toast(`Issued ${res.profile.tc_number} (${res.profile.status}).`, 'success');
                      window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Certificate Issued', message: `${res.profile.tc_number} (${res.profile.status})` });
                      await renderRosterTab();
                    } catch (ex) {
                      toast(ex.message, 'error');
                    }
                  };
                },
              });
            };
          }
        },
      });
    }

    async function renderRosterTab() {
      const qs = new URLSearchParams({ page: String(page), page_size: '30' });
      if (filterSessId) qs.set('session_id', filterSessId);
      if (filterSecId) qs.set('section_id', filterSecId);
      if (filterStatus) qs.set('status', filterStatus);
      if (filterQuery) qs.set('q', filterQuery);

      const res = await api('GET', `/api/erp/students?${qs.toString()}`);
      const items = res.items || [];
      const sum = res.summary || {};
      const total = res.total || 0;
      const totalPages = Math.max(1, Math.ceil(total / 30));

      stage.innerHTML = `
        <div class="grid g-4" style="margin-bottom:14px">
          <div class="stat"><div class="stat-top"><span>Enrolled Students</span>${ic('users')}</div><b>${sum.total || 0}</b><small>Active: ${sum.active_count || 0}</small></div>
          <div class="stat"><div class="stat-top"><span>Female / Male</span>${ic('user')}</div><b>${sum.female_count || 0} / ${sum.male_count || 0}</b><small>Filtered session</small></div>
          <div class="stat"><div class="stat-top"><span>Promoted</span>${ic('layers')}</div><b>${sum.promoted_count || 0}</b><small>Historical records kept</small></div>
          <div class="stat"><div class="stat-top"><span>TC / Withdrawn</span>${ic('alert')}</div><b>${sum.exit_count || 0}</b><small>Audited exits</small></div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <select id="stu-f-sess" style="padding:7px 9px;border:1px solid var(--line);border-radius:8px">
              ${sessions.map(s => `<option value="${s.id}" ${String(s.id) === filterSessId ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}
            </select>
            <select id="stu-f-sec" style="padding:7px 9px;border:1px solid var(--line);border-radius:8px">
              <option value="">All Classes &amp; Sections</option>
              ${sections.map(s => `<option value="${s.id}" ${String(s.id) === filterSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}
            </select>
            <select id="stu-f-st" style="padding:7px 9px;border:1px solid var(--line);border-radius:8px">
              <option value="">All Statuses</option>
              <option value="ACTIVE" ${filterStatus === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
              <option value="PROMOTED" ${filterStatus === 'PROMOTED' ? 'selected' : ''}>PROMOTED</option>
              <option value="TRANSFERRED" ${filterStatus === 'TRANSFERRED' ? 'selected' : ''}>TRANSFERRED</option>
              <option value="WITHDRAWN" ${filterStatus === 'WITHDRAWN' ? 'selected' : ''}>WITHDRAWN</option>
            </select>
            <input id="stu-f-q" value="${esc(filterQuery)}" placeholder="Search UID, name, roll…" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
            <button type="button" class="btn btn-primary btn-sm" id="stu-f-go">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-ghost btn-sm" id="stu-export-btn">${ic('download')} Export Excel</button>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="stu-add-btn">${ic('plus')} New Admission</button>` : ''}
          </div>
        </div>
        <div class="table-wrap">
          <table class="tbl erp-table-sticky">
            <thead><tr><th>Student UID</th><th>Roll</th><th>Student Name</th><th>Class &amp; Section</th><th>Guardian</th><th>Status</th><th style="text-align:right">Profile</th></tr></thead>
            <tbody>
              ${items.length ? items.map(s => `
                <tr>
                  <td><code>${esc(s.student_uid)}</code>${s.registration_no ? `<div class="muted" style="font-size:11px">Reg: ${esc(s.registration_no)}</div>` : ''}</td>
                  <td><b>${esc(s.roll_no)}</b></td>
                  <td><strong>${esc(s.full_name)}</strong><div class="muted" style="font-size:11.5px">${esc(s.gender)}${s.dob ? ' · ' + esc(s.dob) : ''}</div></td>
                  <td><span class="badge">${esc(s.section_label)}</span></td>
                  <td style="font-size:12.5px">${esc(s.guardian_name || '—')}<div class="muted" style="font-size:11.5px">${esc(s.guardian_phone || s.phone || '')}</div></td>
                  <td><span class="badge ${s.enrolment_status === 'ACTIVE' ? 'green' : s.enrolment_status === 'PROMOTED' ? 'indigo' : 'red'}">${esc(s.enrolment_status)}</span></td>
                  <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm stu-open" data-id="${s.student_id}">View 360°</button></td>
                </tr>
              `).join('') : `<tr><td colspan="7">${B.renderEmpty({ icon: 'users', title: 'No Student Enrolments Found', text: 'Adjust your session, section, status, or search filter.' })}</td></tr>`}
            </tbody>
          </table>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12.5px">
          <span class="muted">Total: ${total} student(s) · Page ${page} of ${totalPages}</span>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn btn-ghost btn-sm" id="stu-prev" ${page <= 1 ? 'disabled' : ''}>Prev</button>
            <button type="button" class="btn btn-ghost btn-sm" id="stu-next" ${page >= totalPages ? 'disabled' : ''}>Next</button>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      const applyStuFilter = () => {
        filterSessId = $('#stu-f-sess', stage).value;
        filterSecId = $('#stu-f-sec', stage).value;
        filterStatus = $('#stu-f-st', stage).value;
        filterQuery = $('#stu-f-q', stage).value.trim();
        page = 1;
        renderRosterTab();
      };
      $('#stu-f-go', stage).onclick = applyStuFilter;
      $('#stu-f-q', stage)?.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); applyStuFilter(); }
      });
      $('#stu-export-btn', stage).onclick = e => {
        const eq = new URLSearchParams();
        if (filterSessId) eq.set('session_id', filterSessId);
        if (filterSecId) eq.set('section_id', filterSecId);
        download(`/api/erp/students/export?${eq.toString()}`, e.currentTarget, 'Fuleswari_EduPortal_Students.xlsx');
      };
      const addBtn = $('#stu-add-btn', stage);
      if (addBtn) addBtn.onclick = openAdmissionModal;
      $$('.stu-open', stage).forEach(b => { b.onclick = () => openStudentDetailModal(b.dataset.id); });
      $('#stu-prev', stage).onclick = () => { if (page > 1) { page--; renderRosterTab(); } };
      $('#stu-next', stage).onclick = () => { if (page < totalPages) { page++; renderRosterTab(); } };
    }

    async function renderImportTab() {
      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Duplicate-Checked Bulk Excel / CSV Admission Import</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Preview new admissions, detect Registration No / Roll No / Name+DOB duplicates, and resolve safely.</p>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" id="imp-tpl">${ic('download')} Download ERP Template (.xlsx)</button>
        </div>
        ${canWrite ? `
          <div class="grid g-3" style="gap:10px;margin-bottom:12px">
            <div class="fg"><label>Target Session</label>
              <select id="imp-sess">${sessions.map(s => `<option value="${s.id}" ${s.is_active ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Default Section (if missing in file)</label>
              <select id="imp-sec"><option value="">Use Class &amp; Section columns</option>${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Duplicate Resolution</label>
              <select id="imp-dup"><option value="skip">Skip Duplicate Rows</option><option value="update">Update Existing Records</option></select>
            </div>
          </div>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:14px">
            <input type="file" id="imp-file" accept=".xlsx,.csv">
            <button type="button" class="btn btn-ghost btn-sm" id="imp-preview">${ic('search')} Preview &amp; Check Duplicates</button>
            <button type="button" class="btn btn-primary btn-sm" id="imp-commit" disabled>${ic('check')} Commit Import</button>
          </div>
          <div id="imp-out"></div>
        ` : '<span class="badge amber">Read-only Role</span>'}
      `;
      window.hydrateIcons(stage);
      $('#imp-tpl', stage).onclick = e => download('/api/erp/students/template', e.currentTarget, 'ERP_Student_Admission_Template.xlsx');
      if (!canWrite) return;

      const run = async commit => {
        const f = $('#imp-file', stage).files[0];
        if (!f) { toast('Select an .xlsx or .csv file first.', 'warn'); return; }
        const b64 = await readFileBase64(f);
        const res = await api('POST', '/api/erp/students/import', {
          filename: f.name,
          content_base64: b64,
          session_id: Number($('#imp-sess', stage).value),
          section_id: $('#imp-sec', stage).value ? Number($('#imp-sec', stage).value) : null,
          duplicate_strategy: $('#imp-dup', stage).value,
          commit,
        });
        previewData = res;
        $('#imp-commit', stage).disabled = commit || (res.valid_count === 0 && res.duplicate_count === 0);
        $('#imp-out', stage).innerHTML = `
          <div class="card" style="padding:12px 14px;background:#f8fafc">
            <div><b>${commit ? 'Import Committed' : 'Preview Ready'}:</b> Valid: <b>${res.valid_count}</b> · Duplicates: <b>${res.duplicate_count}</b> · Invalid: <b>${res.invalid_count}</b>${commit ? ` · Imported: <b>${res.imported}</b> · Updated: <b>${res.updated}</b> · Skipped: <b>${res.skipped_duplicates}</b>` : ''}</div>
            ${res.duplicate_rows?.length ? `<div style="margin-top:8px;font-size:12.5px;color:#b45309"><b>Duplicate Warnings:</b><ul>${res.duplicate_rows.slice(0, 10).map(d => `<li>Row ${d.row} (${esc(d.student_name || d.full_name)}): ${esc(d.reason)}</li>`).join('')}</ul></div>` : ''}
            ${res.invalid_rows?.length ? `<div style="margin-top:8px;font-size:12.5px;color:#b91c1c"><b>Invalid Rows:</b><ul>${res.invalid_rows.slice(0, 10).map(d => `<li>Row ${d.row}: ${esc(d.reason)}</li>`).join('')}</ul></div>` : ''}
          </div>
        `;
        if (commit) {
          toast(`Imported ${res.imported}, updated ${res.updated} student(s).`, 'success');
          window.SmartOwl?.flashFeedback({ state: 'success', title: 'Bulk Import Committed', message: `${res.imported} new · ${res.updated} updated` });
        }
      };

      $('#imp-preview', stage).onclick = () => run(false).catch(ex => toast(ex.message, 'error'));
      $('#imp-commit', stage).onclick = () => run(true).catch(ex => toast(ex.message, 'error'));
    }

    async function renderTcRegisterTab() {
      let tcQ = '';
      const loadTc = async () => {
        const qs = new URLSearchParams();
        if (tcQ) qs.set('search', tcQ);
        const [regRes, actRes] = await Promise.all([
          api('GET', `/api/erp/students/tc-register?${qs.toString()}`),
          api('GET', '/api/erp/students?status=ACTIVE&page=1&page_size=20' + (tcQ ? `&q=${encodeURIComponent(tcQ)}` : '')),
        ]);
        const tcRows = regRes.items || [];
        const activeRows = actRes.items || [];
        stage.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
            <div>
              <h3 style="margin:0;font-size:15px">Transfer Certificate (TC) &amp; Character Certificate Register</h3>
              <p class="muted" style="margin:2px 0 0;font-size:12.5px">Duplicate-guarded TC issuance log, verified leaving status, and printable PDF certificates.</p>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <input id="tc-reg-q" value="${esc(tcQ)}" placeholder="Search UID, Name, TC No…" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
              <button type="button" class="btn btn-primary btn-sm" id="tc-reg-go">${ic('search')} Search</button>
            </div>
          </div>
          <div class="table-wrap" style="margin-bottom:16px">
            <table class="tbl">
              <thead><tr><th>TC No</th><th>Student UID</th><th>Student Name</th><th>Last Class</th><th>TC Date</th><th>Status &amp; Reason</th><th style="text-align:right">Certificates PDF</th></tr></thead>
              <tbody>
                ${tcRows.length ? tcRows.map(r => `
                  <tr>
                    <td><code>${esc(r.tc_number || '—')}</code></td>
                    <td><code>${esc(r.student_uid)}</code></td>
                    <td><strong>${esc(r.full_name)}</strong></td>
                    <td>${esc(r.last_class || '—')}</td>
                    <td>${esc(r.tc_date || '—')}</td>
                    <td><span class="badge red">${esc(r.status)}</span><div class="muted" style="font-size:11.5px">${esc(r.tc_reason || '—')}</div></td>
                    <td style="text-align:right;white-space:nowrap">
                      ${r.tc_number ? `<button type="button" class="btn btn-primary btn-sm tc-pdf-btn" data-id="${r.id}" data-type="TC" data-uid="${esc(r.student_uid)}">${ic('printer')} TC PDF</button>` : ''}
                      <button type="button" class="btn btn-ghost btn-sm tc-pdf-btn" data-id="${r.id}" data-type="CHARACTER" data-uid="${esc(r.student_uid)}">${ic('printer')} Character PDF</button>
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="7" class="muted">No Transfer Certificates or withdrawals recorded yet.</td></tr>'}
              </tbody>
            </table>
          </div>
          <div class="card" style="padding:14px;background:#f8fafc">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
              <strong style="font-size:13.5px">Active Students — Bonafide / Character Certificate &amp; TC Issuance</strong>
              <span class="muted" style="font-size:12px">Showing up to 20 active matches</span>
            </div>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>UID</th><th>Name</th><th>Class &amp; Section</th><th style="text-align:right">Actions</th></tr></thead>
                <tbody>
                  ${activeRows.length ? activeRows.map(s => `
                    <tr>
                      <td><code>${esc(s.student_uid)}</code></td>
                      <td><b>${esc(s.full_name)}</b></td>
                      <td>${esc(s.section_label || '—')}</td>
                      <td style="text-align:right;white-space:nowrap">
                        <button type="button" class="btn btn-ghost btn-sm tc-pdf-btn" data-id="${s.id}" data-type="CHARACTER" data-uid="${esc(s.student_uid)}">${ic('printer')} Character PDF</button>
                        ${canPromoteOrTc ? `<button type="button" class="btn btn-danger btn-sm tc-issue-quick" data-id="${s.id}" data-name="${esc(s.full_name)}">Issue TC</button>` : ''}
                      </td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">No active students match this query.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        `;
        window.hydrateIcons(stage);
        $('#tc-reg-go', stage).onclick = () => { tcQ = $('#tc-reg-q', stage).value.trim(); loadTc(); };
        $('#tc-reg-q', stage).addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); tcQ = e.target.value.trim(); loadTc(); } });
        $$('.tc-pdf-btn', stage).forEach(b => {
          b.onclick = e => {
            const ctype = b.dataset.type || 'TC';
            download(`/api/erp/students/${b.dataset.id}/certificate-pdf?type=${encodeURIComponent(ctype)}`, e.currentTarget, `${ctype}_${b.dataset.uid || b.dataset.id}.pdf`);
          };
        });
        $$('.tc-issue-quick', stage).forEach(b => {
          b.onclick = () => {
            const sid = b.dataset.id;
            const sname = b.dataset.name;
            modal({
              title: `Issue TC / Withdraw · ${sname}`,
              icon: 'alert',
              size: 'sm',
              body: `
                <div class="fg" style="margin-bottom:8px"><label>Action</label>
                  <select id="tcq-act"><option value="TRANSFERRED">Transfer Certificate (TC)</option><option value="WITHDRAWN">Withdrawal</option></select>
                </div>
                <div class="fg" style="margin-bottom:8px"><label>TC / Withdrawal Date</label><input type="date" id="tcq-date"></div>
                <div class="fg" style="margin-bottom:12px"><label>Reason <span class="req">*</span></label><input id="tcq-reason" placeholder="e.g. Guardian relocation"></div>
                <div style="display:flex;justify-content:flex-end;gap:8px">
                  <button type="button" class="btn btn-ghost" id="tcq-cancel">Cancel</button>
                  <button type="button" class="btn btn-danger" id="tcq-go">Confirm &amp; Issue</button>
                </div>
              `,
              onOpen: (f2, c2) => {
                $('#tcq-cancel', f2).onclick = () => c2();
                $('#tcq-go', f2).onclick = async () => {
                  try {
                    const out = await api('POST', `/api/erp/students/${sid}/tc`, {
                      action: $('#tcq-act', f2).value,
                      tc_date: $('#tcq-date', f2).value,
                      tc_reason: $('#tcq-reason', f2).value.trim(),
                    });
                    c2();
                    toast(`Issued ${out.profile.tc_number} (${out.profile.status}).`, 'success');
                    await loadTc();
                  } catch (ex) {
                    toast(ex.message, 'error');
                  }
                };
              },
            });
          };
        });
      };
      await loadTc();
    }

    async function renderPromoteTab() {
      const res = await api('GET', `/api/erp/students?session_id=${encodeURIComponent(filterSessId || '')}&status=ACTIVE&page=1&page_size=200`);
      const candidates = res.items || [];
      stage.innerHTML = `
        <h3 style="margin:0 0 6px;font-size:15px">Session Promotion (Preserves All Historical Enrolments)</h3>
        <p class="muted" style="margin:0 0 12px;font-size:12.5px">Select active students from the source session and promote them into a new academic session &amp; class/section.</p>
        ${canPromoteOrTc ? `
          <div class="grid g-3" style="gap:10px;margin-bottom:12px">
            <div class="fg"><label>Target Session <span class="req">*</span></label>
              <select id="prm-tsess">${sessions.map(s => `<option value="${s.id}">${esc(s.session_name)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Target Class &amp; Section <span class="req">*</span></label>
              <select id="prm-tsec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Remarks</label><input id="prm-rem" value="Annual promotion"></div>
          </div>
          <div class="table-wrap" style="margin-bottom:12px">
            <table class="tbl">
              <thead><tr><th><input type="checkbox" id="prm-all"></th><th>UID</th><th>Student Name</th><th>Current Class &amp; Roll</th></tr></thead>
              <tbody>
                ${candidates.length ? candidates.map(c => `
                  <tr>
                    <td><input type="checkbox" class="prm-chk" value="${c.student_id}"></td>
                    <td><code>${esc(c.student_uid)}</code></td>
                    <td><b>${esc(c.full_name)}</b></td>
                    <td>${esc(c.section_label)} · Roll ${esc(c.roll_no)}</td>
                  </tr>
                `).join('') : '<tr><td colspan="4" class="muted">No active students available in the selected source session.</td></tr>'}
              </tbody>
            </table>
          </div>
          <button type="button" class="btn btn-primary" id="prm-go">${ic('layers')} Promote Selected Students</button>
        ` : '<span class="badge amber">Only Principal or Academic In-Charge can promote students.</span>'}
      `;
      window.hydrateIcons(stage);
      if (!canPromoteOrTc) return;
      $('#prm-all', stage).onchange = e => $$('.prm-chk', stage).forEach(c => { c.checked = e.target.checked; });
      $('#prm-go', stage).onclick = async () => {
        const ids = $$('.prm-chk:checked', stage).map(c => Number(c.value));
        if (!ids.length) { toast('Select at least one student.', 'warn'); return; }
        try {
          const out = await api('POST', '/api/erp/students/promote', {
            student_ids: ids,
            source_session_id: filterSessId ? Number(filterSessId) : null,
            target_session_id: Number($('#prm-tsess', stage).value),
            target_section_id: Number($('#prm-tsec', stage).value),
            remarks: $('#prm-rem', stage).value.trim(),
          });
          toast(`Promoted ${out.promoted_count} student(s) (skipped ${out.skipped_count}).`, 'success');
          await renderPromoteTab();
        } catch (ex) {
          toast(ex.message, 'error');
        }
      };
    }

    $$('#stu-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await renderTab();
  }

  /* ------------------------------------------------------------------ 3. STAFF & SERVICE RECORDS (Module C) */
  async function renderErpStaffPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, esc, ic, can } = B;
    const canWrite = can(['super_admin', 'principal', 'academic', 'office']);
    const canAssign = can(['super_admin', 'principal', 'academic']);

    const reqStfTab = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = ['directory', 'assign', 'duties'].includes(reqStfTab) ? reqStfTab : 'directory';
    let filterCat = '';
    let filterStatus = '';
    let filterQuery = '';

    const tabs = [
      { id: 'directory', label: 'Staff Directory', icon: 'users' },
      { id: 'assign', label: 'Teacher-Subject Assignment', icon: 'link' },
      { id: 'duties', label: 'Duties, Vault & Milestones', icon: 'shield' },
    ];

    el.innerHTML = `
      <div class="card">
        <div class="erp-tabs" id="stf-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="stf-stage" style="margin-top:16px"></div>
      </div>
    `;
    const stage = $('#stf-stage', el);

    async function renderTab() {
      $$('#stf-tabs .erp-tab', el).forEach(b => b.classList.toggle('active', b.dataset.tab === activeTab));
      stage.innerHTML = '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'directory') await renderDirectoryTab();
        else if (activeTab === 'assign') await renderAssignTab();
        else if (activeTab === 'duties') await renderDutiesTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    function openStaffModal() {
      modal({
        title: 'Add Staff Member',
        icon: 'user',
        body: `
          <div class="form-grid">
            <div class="fg full"><label>Full Name <span class="req">*</span></label><input id="stf-name" placeholder="Full name"></div>
            <div class="fg"><label>Employee Code</label><input id="stf-code" placeholder="Auto-generated if blank"></div>
            <div class="fg"><label>Category</label>
              <select id="stf-cat"><option value="TEACHING">TEACHING</option><option value="NON_TEACHING">NON_TEACHING</option><option value="ADMINISTRATION">ADMINISTRATION</option><option value="SUPPORT">SUPPORT</option></select>
            </div>
            <div class="fg"><label>Designation</label><input id="stf-desig" value="Assistant Teacher"></div>
            <div class="fg"><label>Department</label><input id="stf-dept" placeholder="e.g. Science, Mathematics, Office"></div>
            <div class="fg"><label>Qualification</label><input id="stf-qual" placeholder="e.g. M.Sc., B.Ed."></div>
            <div class="fg"><label>Max Weekly Periods</label><input id="stf-maxp" type="number" min="1" max="48" value="30"></div>
            <div class="fg"><label>Phone</label><input id="stf-phone"></div>
            <div class="fg"><label>Email</label><input id="stf-email" type="email"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-ghost" id="stf-cancel">Cancel</button>
            <button type="button" class="btn btn-primary" id="stf-save">${ic('check')} Save Staff</button>
          </div>
        `,
        onOpen: (form, close) => {
          $('#stf-cancel', form).onclick = () => close();
          $('#stf-save', form).onclick = async () => {
            try {
              const res = await api('POST', '/api/erp/staff', {
                full_name: $('#stf-name', form).value.trim(),
                employee_code: $('#stf-code', form).value.trim(),
                staff_category: $('#stf-cat', form).value,
                designation: $('#stf-desig', form).value.trim(),
                department: $('#stf-dept', form).value.trim(),
                qualification: $('#stf-qual', form).value.trim(),
                max_weekly_periods: Number($('#stf-maxp', form).value || 30),
                phone: $('#stf-phone', form).value.trim(),
                email: $('#stf-email', form).value.trim(),
              });
              close();
              toast(`Added staff ${res.profile.full_name} (${res.profile.employee_code}).`, 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Staff Profile Saved', message: `${res.profile.full_name} (${res.profile.employee_code})` });
              await renderDirectoryTab();
            } catch (ex) {
              toast(ex.message, 'error');
            }
          };
        },
      });
    }

    async function renderDutiesTab() {
      const [dutyRes, staffRes] = await Promise.all([
        api('GET', '/api/erp/staff/duties'),
        api('GET', '/api/erp/staff?service_status=ACTIVE'),
      ]);
      const duties = dutyRes.duties || [];
      const milestones = dutyRes.milestones || [];
      const docs = dutyRes.documents || [];
      const activeStaff = staffRes.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Staff Duties, Digital Service Vault &amp; Retirement Milestones</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Approved leave conflicts are automatically blocked during duty allocation.</p>
          </div>
          ${canWrite ? `
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-primary btn-sm" id="stf-duty-add">${ic('plus')} Assign Duty</button>
              <button type="button" class="btn btn-ghost btn-sm" id="stf-doc-add">${ic('upload')} Upload Staff Doc</button>
            </div>
          ` : ''}
        </div>

        <div class="grid g-2" style="gap:14px;margin-bottom:14px">
          <div class="card" style="padding:14px">
            <h4 style="margin:0 0 8px">Assigned Duties (${duties.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Staff</th><th>Category / Title</th><th>Dates &amp; Venue</th></tr></thead>
                <tbody>
                  ${duties.length ? duties.map(d => `
                    <tr>
                      <td><strong>${esc(d.full_name)}</strong><div class="muted" style="font-size:11px">${esc(d.employee_code)}</div></td>
                      <td><span class="badge indigo">${esc(d.duty_category)}</span> <b>${esc(d.title)}</b></td>
                      <td>${esc(d.start_date)} to ${esc(d.end_date)}<div class="muted" style="font-size:11px">${esc(d.venue || '—')}</div></td>
                    </tr>
                  `).join('') : '<tr><td colspan="3" class="muted">No staff duties assigned yet.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" style="padding:14px">
            <h4 style="margin:0 0 8px">Staff Service Vault Documents (${docs.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Staff</th><th>Category / File</th><th style="text-align:right">Download</th></tr></thead>
                <tbody>
                  ${docs.length ? docs.map(doc => `
                    <tr>
                      <td><strong>${esc(doc.full_name || '—')}</strong><div class="muted" style="font-size:11px">${esc(doc.employee_code || '')}</div></td>
                      <td><span class="badge">${esc(doc.document_category)}</span><div style="font-size:12px">${esc(doc.original_name)}</div></td>
                      <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm stf-doc-dl" data-id="${doc.id}" data-name="${esc(doc.original_name)}">${ic('download')} Download</button></td>
                    </tr>
                  `).join('') : '<tr><td colspan="3" class="muted">No documents archived in staff vault.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h4 style="margin:0 0 8px">DOB, Joining &amp; Upcoming Retirement Milestones (${milestones.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Code</th><th>Name &amp; Designation</th><th>DOB</th><th>Date of Joining</th><th>Retirement Date</th><th>Status</th></tr></thead>
              <tbody>
                ${milestones.length ? milestones.map(m => `
                  <tr>
                    <td><code>${esc(m.employee_code)}</code></td>
                    <td><b>${esc(m.full_name)}</b> <span class="muted" style="font-size:11.5px">${esc(m.designation || '')}</span></td>
                    <td>${esc(m.date_of_birth || '—')}</td>
                    <td>${esc(m.date_of_joining || '—')}</td>
                    <td><strong>${esc(m.date_of_retirement || '—')}</strong></td>
                    <td><span class="badge ${m.service_status === 'ACTIVE' ? 'green' : 'red'}">${esc(m.service_status)}</span></td>
                  </tr>
                `).join('') : '<tr><td colspan="6" class="muted">No milestone records available.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      $$('.stf-doc-dl', stage).forEach(b => {
        b.onclick = e => download(`/api/erp/staff/documents/${b.dataset.id}/download`, e.currentTarget, b.dataset.name || 'staff_document');
      });

      const addDutyBtn = $('#stf-duty-add', stage);
      if (addDutyBtn) {
        addDutyBtn.onclick = () => {
          const today = new Date().toISOString().slice(0, 10);
          modal({
            title: 'Assign Official Staff Duty',
            icon: 'shield',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Staff Member <span class="req">*</span></label>
                  <select id="sd-staff">${activeStaff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Duty Category</label>
                    <select id="sd-cat"><option value="EXAM">EXAM</option><option value="EVENT">EVENT</option><option value="COMMITTEE">COMMITTEE</option><option value="ADMIN_DUTY">ADMIN_DUTY</option><option value="DISCIPLINE">DISCIPLINE</option></select>
                  </div>
                  <div class="fg"><label>Venue</label><input id="sd-venue" placeholder="e.g. Hall A / Campus"></div>
                </div>
                <div class="fg"><label>Duty Title <span class="req">*</span></label><input id="sd-title" placeholder="e.g. Admission Verification Desk"></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Start Date <span class="req">*</span></label><input id="sd-sdate" type="date" value="${today}"></div>
                  <div class="fg"><label>End Date</label><input id="sd-edate" type="date" value="${today}"></div>
                </div>
                <div class="fg"><label>Remarks</label><input id="sd-rem"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                <button type="button" class="btn btn-ghost" id="sd-cancel">Cancel</button>
                <button type="button" class="btn btn-primary" id="sd-go">${ic('check')} Assign Duty</button>
              </div>
            `,
            onOpen: (f2, c2) => {
              $('#sd-cancel', f2).onclick = () => c2();
              $('#sd-go', f2).onclick = async () => {
                try {
                  await api('POST', '/api/erp/staff/duties', {
                    staff_id: Number($('#sd-staff', f2).value),
                    duty_category: $('#sd-cat', f2).value,
                    title: $('#sd-title', f2).value.trim(),
                    start_date: $('#sd-sdate', f2).value,
                    end_date: $('#sd-edate', f2).value || $('#sd-sdate', f2).value,
                    venue: $('#sd-venue', f2).value.trim(),
                    remarks: $('#sd-rem', f2).value.trim(),
                  });
                  c2();
                  toast('Staff duty assigned.', 'success');
                  await renderDutiesTab();
                } catch (ex) {
                  toast(ex.message, 'error');
                }
              };
            },
          });
        };
      }

      const addDocBtn = $('#stf-doc-add', stage);
      if (addDocBtn) {
        addDocBtn.onclick = () => {
          modal({
            title: 'Upload Document to Staff Service Vault',
            icon: 'upload',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Staff Member <span class="req">*</span></label>
                  <select id="sdoc-staff">${activeStaff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select>
                </div>
                <div class="fg"><label>Document Category</label>
                  <select id="sdoc-cat"><option value="SERVICE_DOC">Service Book / Order</option><option value="APPOINTMENT">Appointment Letter</option><option value="QUALIFICATION">Qualification Certificate</option><option value="ID_PROOF">ID / PAN / Aadhaar</option></select>
                </div>
                <div class="fg"><label>Select File (PDF, Image, DOCX, XLSX) <span class="req">*</span></label><input id="sdoc-file" type="file" accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                <button type="button" class="btn btn-ghost" id="sdoc-cancel">Cancel</button>
                <button type="button" class="btn btn-primary" id="sdoc-go">${ic('upload')} Upload to Vault</button>
              </div>
            `,
            onOpen: (f2, c2) => {
              $('#sdoc-cancel', f2).onclick = () => c2();
              $('#sdoc-go', f2).onclick = async () => {
                const file = $('#sdoc-file', f2).files[0];
                if (!file) { toast('Choose a file first.', 'warn'); return; }
                try {
                  const b64 = await readFileBase64(file);
                  await api('POST', `/api/erp/staff/${Number($('#sdoc-staff', f2).value)}/documents`, {
                    filename: file.name,
                    mime_type: file.type,
                    doc_type: $('#sdoc-cat', f2).value,
                    content_base64: b64,
                  });
                  c2();
                  toast('Document archived in Staff Vault.', 'success');
                  await renderDutiesTab();
                } catch (ex) {
                  toast(ex.message, 'error');
                }
              };
            },
          });
        };
      }
    }

    async function openStaffDetailModal(staffId) {
      const d = await api('GET', `/api/erp/staff/${staffId}`);
      const p = d.profile;
      const imp = d.timetable_impact || {};
      const hist = d.service_history || [];

      modal({
        title: `${p.full_name} · ${p.employee_code}`,
        icon: 'briefcase',
        body: `
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
            <span class="badge indigo">${esc(p.staff_category)}</span>
            <span class="badge ${p.service_status === 'ACTIVE' ? 'green' : 'red'}">${esc(p.service_status)}</span>
            <span class="badge">${esc(p.designation || '—')}</span>
          </div>
          <div class="card" style="padding:12px;background:#fffbeb;border-color:#fde68a;margin-bottom:12px">
            <div style="font-weight:700;color:#92400e;margin-bottom:4px">Timetable Impact Review</div>
            <div style="font-size:13px">
              Assigned Subjects: <b>${imp.assignments_count || 0}</b> · Weekly Periods: <b>${imp.weekly_periods || 0}</b> · Live Scheduled Periods: <b>${imp.scheduled_slots || 0}</b>
              ${(imp.class_teacher_sections || []).length ? `<div style="margin-top:4px">Class Teacher of: <b>${esc(imp.class_teacher_sections.join(', '))}</b></div>` : ''}
            </div>
          </div>
          ${canAssign ? `
            <div class="card" style="padding:12px;margin-bottom:12px">
              <div style="font-weight:700;margin-bottom:8px">Record Service Event (Promotion / Transfer / Retirement)</div>
              <div class="grid g-3" style="gap:8px">
                <select id="sev-type">
                  <option value="PROMOTION">PROMOTION</option>
                  <option value="DESIGNATION_CHANGE">DESIGNATION_CHANGE</option>
                  <option value="TRANSFER">TRANSFER</option>
                  <option value="RETIREMENT">RETIREMENT</option>
                  <option value="RESIGNATION">RESIGNATION</option>
                  <option value="STATUS_CHANGE">STATUS_CHANGE</option>
                </select>
                <input id="sev-val" placeholder="New designation or status">
                <input id="sev-rem" placeholder="Remarks / order no">
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:8px">
                <button type="button" class="btn btn-primary btn-sm" id="sev-save">Record Event</button>
              </div>
            </div>
          ` : ''}
          <h4 style="margin:6px 0;font-size:13.5px">Service History (${hist.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Date</th><th>Event</th><th>Change</th><th>Remarks</th></tr></thead>
              <tbody>
                ${hist.map(h => `<tr><td>${esc(h.effective_date)}</td><td><span class="badge">${esc(h.event_type)}</span></td><td>${esc(h.old_value ? `${h.old_value} → ${h.new_value}` : h.new_value)}</td><td>${esc(h.remarks || '—')}</td></tr>`).join('')}
              </tbody>
            </table>
          </div>
        `,
        onOpen: (form, close) => {
          const svBtn = $('#sev-save', form);
          if (svBtn) {
            svBtn.onclick = async () => {
              try {
                await api('POST', `/api/erp/staff/${staffId}/service-event`, {
                  event_type: $('#sev-type', form).value,
                  new_value: $('#sev-val', form).value.trim(),
                  remarks: $('#sev-rem', form).value.trim(),
                });
                close();
                toast('Service event recorded.', 'success');
                window.SmartOwl?.flashFeedback({ state: 'success', title: 'Service Record Updated', message: $('#sev-type', form).value });
                await renderDirectoryTab();
              } catch (ex) {
                toast(ex.message, 'error');
              }
            };
          }
        },
      });
    }

    async function renderDirectoryTab() {
      const qs = new URLSearchParams();
      if (filterCat) qs.set('category', filterCat);
      if (filterStatus) qs.set('service_status', filterStatus);
      if (filterQuery) qs.set('q', filterQuery);

      const res = await api('GET', `/api/erp/staff?${qs.toString()}`);
      const items = res.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <select id="stf-f-cat" style="padding:7px 9px;border:1px solid var(--line);border-radius:8px">
              <option value="">All Categories</option>
              <option value="TEACHING" ${filterCat === 'TEACHING' ? 'selected' : ''}>TEACHING</option>
              <option value="NON_TEACHING" ${filterCat === 'NON_TEACHING' ? 'selected' : ''}>NON_TEACHING</option>
              <option value="ADMINISTRATION" ${filterCat === 'ADMINISTRATION' ? 'selected' : ''}>ADMINISTRATION</option>
              <option value="SUPPORT" ${filterCat === 'SUPPORT' ? 'selected' : ''}>SUPPORT</option>
            </select>
            <select id="stf-f-st" style="padding:7px 9px;border:1px solid var(--line);border-radius:8px">
              <option value="">All Statuses</option>
              <option value="ACTIVE" ${filterStatus === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
              <option value="ON_LEAVE" ${filterStatus === 'ON_LEAVE' ? 'selected' : ''}>ON_LEAVE</option>
              <option value="TRANSFERRED" ${filterStatus === 'TRANSFERRED' ? 'selected' : ''}>TRANSFERRED</option>
              <option value="RETIRED" ${filterStatus === 'RETIRED' ? 'selected' : ''}>RETIRED</option>
            </select>
            <input id="stf-f-q" value="${esc(filterQuery)}" placeholder="Search code, name, dept…" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
            <button type="button" class="btn btn-primary btn-sm" id="stf-f-go">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-ghost btn-sm" id="stf-exp">${ic('download')} Export Excel</button>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="stf-add">${ic('plus')} Add Staff</button>` : ''}
          </div>
        </div>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Emp Code</th><th>Name &amp; Designation</th><th>Category / Dept</th><th>Weekly Load</th><th>Status</th><th style="text-align:right">Service &amp; Impact</th></tr></thead>
            <tbody>
              ${items.length ? items.map(s => `
                <tr>
                  <td><code>${esc(s.employee_code)}</code></td>
                  <td><strong>${esc(s.full_name)}</strong><div class="muted" style="font-size:11.5px">${esc(s.designation || '—')}${s.qualification ? ' · ' + esc(s.qualification) : ''}</div></td>
                  <td><span class="badge">${esc(s.staff_category)}</span><div class="muted" style="font-size:11.5px">${esc(s.department || '—')}</div></td>
                  <td><b>${s.weekly_load || 0}</b> / ${s.max_weekly_periods || 30} <small class="muted">(${s.scheduled_periods || 0} sched.)</small></td>
                  <td><span class="badge ${s.service_status === 'ACTIVE' ? 'green' : 'red'}">${esc(s.service_status)}</span></td>
                  <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm stf-open" data-id="${s.id}">Service &amp; Impact</button></td>
                </tr>
              `).join('') : '<tr><td colspan="6" class="muted">No staff records found.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      $('#stf-f-go', stage).onclick = () => {
        filterCat = $('#stf-f-cat', stage).value;
        filterStatus = $('#stf-f-st', stage).value;
        filterQuery = $('#stf-f-q', stage).value.trim();
        renderDirectoryTab();
      };
      $('#stf-exp', stage).onclick = e => download('/api/erp/staff/export', e.currentTarget, 'Fuleswari_EduPortal_Staff_Directory.xlsx');
      const addBtn = $('#stf-add', stage);
      if (addBtn) addBtn.onclick = openStaffModal;
      $$('.stf-open', stage).forEach(b => { b.onclick = () => openStaffDetailModal(b.dataset.id); });
    }

    async function renderAssignTab() {
      const [staffRes, subRes, secRes] = await Promise.all([
        api('GET', '/api/erp/staff?category=TEACHING&service_status=ACTIVE'),
        api('GET', '/api/subjects'),
        api('GET', '/api/sections'),
      ]);
      const staff = staffRes.items || [];
      const subjects = subRes.items || [];
      const sections = secRes.items || [];

      stage.innerHTML = `
        <h3 style="margin:0 0 6px;font-size:15px">Validated Teacher-to-Subject Assignment</h3>
        <p class="muted" style="margin:0 0 12px;font-size:12.5px">Blocks inactive/retired teachers and checks weekly period load against each teacher's configured limit.</p>
        ${canAssign ? `
          <div class="grid g-4" style="gap:10px;margin-bottom:12px">
            <div class="fg"><label>Active Teaching Staff</label>
              <select id="asg-stf">${staff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${s.weekly_load || 0}/${s.max_weekly_periods || 30})</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Subject</label>
              <select id="asg-sub">${subjects.map(s => `<option value="${s.id}">${esc(s.name)} (${esc(s.code)})</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Class &amp; Section</label>
              <select id="asg-sec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Periods / Week</label><input id="asg-ppw" type="number" min="1" max="48" value="6"></div>
          </div>
          <label class="fg-check" style="margin-bottom:12px"><input type="checkbox" id="asg-rep" checked> Replace existing teacher if subject is already assigned in this section</label>
          <button type="button" class="btn btn-primary" id="asg-save">${ic('check')} Save &amp; Validate Assignment</button>
          <div id="asg-out" style="margin-top:12px"></div>
        ` : '<span class="badge amber">Only Principal or Academic In-Charge can assign teachers to subjects.</span>'}
      `;
      window.hydrateIcons(stage);
      if (!canAssign) return;

      $('#asg-save', stage).onclick = async () => {
        try {
          const out = await api('POST', '/api/erp/staff/assign-subject', {
            staff_id: Number($('#asg-stf', stage).value),
            subject_id: Number($('#asg-sub', stage).value),
            section_id: Number($('#asg-sec', stage).value),
            periods_per_week: Number($('#asg-ppw', stage).value || 6),
            replace_existing: $('#asg-rep', stage).checked,
          });
          $('#asg-out', stage).innerHTML = `
            <div class="card" style="padding:10px 14px;background:#ecfdf5;border-color:#a7f3d0">
              <b>Saved:</b> ${esc(out.subject_name)} in ${esc(out.section_label)} (${out.periods_per_week} periods/wk).
              Total teacher load: <b>${out.total_weekly_load} / ${out.max_weekly_periods}</b>.
              ${out.overload_warning ? `<div style="color:#b45309;margin-top:4px">${esc(out.overload_warning)}</div>` : ''}
            </div>
          `;
          toast('Teacher-subject assignment validated & saved.', 'success');
        } catch (ex) {
          toast(ex.message, 'error');
        }
      };
    }

    $$('#stf-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await renderTab();
  }

  window.renderHolidaysWidget = renderHolidaysWidget;
  window.renderErpStudentsPage = renderErpStudentsPage;
  window.renderErpStaffPage = renderErpStaffPage;
})();
