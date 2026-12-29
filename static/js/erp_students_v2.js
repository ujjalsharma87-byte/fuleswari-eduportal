/* Fuleswari EduPortal — Comprehensive 3D Student Records Hub (All 5 Activity Submodules) */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  function readFileBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || '');
        const idx = res.indexOf(',');
        resolve(idx >= 0 ? res.slice(idx + 1) : res);
      };
      reader.onerror = () => reject(new Error('Could not read file.'));
      reader.readAsDataURL(file);
    });
  }

  function activitySvg(kind) {
    const icons = {
      master: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="3" y="4" width="22" height="20" rx="5" fill="#4f46e5"/><circle cx="10.5" cy="12" r="3" fill="#fde047"/><path d="M6.5 19c.6-2.4 2.2-3.5 4-3.5s3.4 1.1 4 3.5" fill="#e0e7ff"/><rect x="16" y="10" width="6" height="2" rx="1" fill="#c7d2fe"/><rect x="16" y="14" width="5" height="2" rx="1" fill="#c7d2fe"/></svg>',
      enrolment: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="6" width="20" height="17" rx="4" fill="#0ea5e9"/><path d="M4 11h20" stroke="#e0f2fe" stroke-width="2"/><path d="M9 4v4M19 4v4" stroke="#38bdf8" stroke-width="2.4" stroke-linecap="round"/><path d="M9 16l3 3 7-6" stroke="#fef08a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      certificates: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="4" width="16" height="20" rx="3" fill="#7c3aed"/><path d="M8 9h8M8 13h6" stroke="#ede9fe" stroke-width="2" stroke-linecap="round"/><circle cx="20" cy="19" r="5" fill="#f59e0b"/><path d="M18 19l1.5 1.5L22.5 17" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      attendance: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><circle cx="14" cy="14" r="10.5" fill="#10b981"/><path d="M9.5 14.2l3.1 3.1 6.2-6.2" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      reports: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="4" width="20" height="20" rx="4" fill="#ec4899"/><rect x="8" y="14" width="3" height="6" rx="1" fill="#fef08a"/><rect x="12.5" y="10" width="3" height="10" rx="1" fill="#ffffff"/><rect x="17" y="7" width="3" height="13" rx="1" fill="#fde047"/></svg>',
    };
    return icons[kind] || icons.master;
  }

  function mapTabAlias(raw) {
    const t = String(raw || '').toLowerCase();
    if (t === 'roster') return 'master';
    if (t === 'promote' || t === 'import') return 'enrolment';
    if (t === 'tc') return 'certificates';
    if (['hub', 'master', 'enrolment', 'certificates', 'attendance', 'reports'].includes(t)) return t;
    return 'hub';
  }

  async function renderErpStudentsPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, closeModal, confirmBox, esc, ic, can } = B;
    const canWrite = can(['super_admin', 'principal', 'academic', 'office']);
    const canPromoteOrTc = can(['super_admin', 'principal', 'academic']);
    const isPrincipal = can(['super_admin', 'principal']);

    const [sessRes, secRes, clsRes] = await Promise.all([
      api('GET', '/api/academic-sessions'),
      api('GET', '/api/sections'),
      api('GET', '/api/classes'),
    ]);
    let sessions = sessRes.items || [];
    let activeSess = sessRes.active || sessions[0];
    let sections = secRes.items || [];
    let classes = clsRes.items || [];

    const reqTabRaw = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = mapTabAlias(reqTabRaw);
    let dashData = null;

    let filterSessId = activeSess ? String(activeSess.id) : '';
    let filterSecId = '';
    let filterGender = '';
    let filterStream = '';
    let filterStatus = '';
    let filterRecState = '';
    let filterSortBy = 'roll';
    let filterSortDir = 'ASC';
    let showArchived = false;
    let filterQuery = '';
    let page = 1;
    let selectedStudentIds = new Set();

    const subTabs = [
      { id: 'hub', label: 'Student Hub', icon: 'home' },
      { id: 'master', label: '1. Master Data', icon: 'users' },
      { id: 'enrolment', label: '2. Enrolment & Promotion', icon: 'layers' },
      { id: 'certificates', label: '3. TC & Character Certs', icon: 'clipboard' },
      { id: 'attendance', label: '4. Attendance & Profile', icon: 'check' },
      { id: 'reports', label: '5. 24 Reports Center', icon: 'chart' },
    ];

    el.innerHTML = `
      <div class="stu-hub-hero" id="stu-hero-box">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel">
            <div class="stu-owl-stage" id="stu-owl-stage"></div>
            <div class="stu-owl-bubble" id="stu-owl-msg">Welcome! Explore any of the 5 Student Records modules below.</div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
              <div>
                <div style="font-size:11.5px;text-transform:uppercase;letter-spacing:.08em;color:#fde047;font-weight:700">Fuleswari Girls’ HS School · Student Information System</div>
                <h2 style="margin:4px 0 4px;font-size:24px;font-weight:800;color:#ffffff">Student Records Management Hub</h2>
                <p style="margin:0;font-size:13px;color:#e0e7ff">Master records, Classes VI–XII enrolment, Principal-approved TC/Character certificates, attendance sync &amp; 24 institutional reports.</p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <input id="stu-global-q" type="search" value="${esc(filterQuery)}" placeholder="Quick search student UID / name…" style="padding:7px 11px;border-radius:10px;border:1px solid rgba(255,255,255,0.3);background:rgba(255,255,255,0.14);color:#fff;font-size:12.5px;min-width:210px">
                <button type="button" class="btn btn-sm" id="stu-global-go" style="background:#fde047;color:#1e1b4b;font-weight:700;border:none">${ic('search')} Find</button>
                <button type="button" class="btn btn-sm" id="stu-motion-btn" style="background:rgba(255,255,255,0.15);color:#fff;border:1px solid rgba(255,255,255,0.28)"></button>
              </div>
            </div>
            <div class="stu-hub-kpis" id="stu-hero-kpis"></div>
          </div>
        </div>
      </div>

      <div class="stu-act-grid" id="stu-act-grid" aria-label="Student Records Activity Cards"></div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px">
          <div class="erp-tabs" id="stu-tabs" role="tablist" style="margin:0">
            ${subTabs.map(t => `<button type="button" role="tab" aria-selected="${t.id === activeTab ? 'true' : 'false'}" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
          </div>
          ${activeTab !== 'hub' ? `<button type="button" class="btn btn-ghost btn-sm" id="stu-back-hub">${ic('arrowLeft')} Back to Hub</button>` : ''}
        </div>
        <div id="stu-stage" style="margin-top:12px"></div>
      </div>
    `;

    const owlHost = $('#stu-owl-stage', el);
    let hubOwl = null;
    if (owlHost && window.SmartOwl) {
      hubOwl = window.SmartOwl.mount(owlHost, { size: 'md', theme: 'dark', variant: 'office', state: 'welcome', showBubble: false, durationMs: 2400, thenState: 'idle' });
    }
    const owlMsg = $('#stu-owl-msg', el);
    const setOwlMood = (state, msg) => {
      hubOwl?.setState(state, { showBubble: false });
      if (owlMsg && msg) owlMsg.textContent = msg;
    };

    const syncMotionLabel = () => {
      const mBtn = $('#stu-motion-btn', el);
      if (!mBtn) return;
      const on = window.PortalMotion ? window.PortalMotion.isEnabled() : true;
      mBtn.textContent = `Animations: ${on ? 'ON' : 'OFF'}`;
    };
    syncMotionLabel();
    $('#stu-motion-btn', el).onclick = () => {
      if (window.PortalMotion) window.PortalMotion.toggle();
      syncMotionLabel();
    };

    $('#stu-global-go', el).onclick = () => {
      filterQuery = $('#stu-global-q', el).value.trim();
      activeTab = 'master';
      page = 1;
      renderTab();
    };
    $('#stu-global-q', el).addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        $('#stu-global-go', el).click();
      }
    });
    const backHubBtn = $('#stu-back-hub', el);
    if (backHubBtn) backHubBtn.onclick = () => { activeTab = 'hub'; renderTab(); };

    async function refreshDashboardShell() {
      dashData = await api('GET', `/api/erp/students/dashboard${filterSessId ? `?session_id=${encodeURIComponent(filterSessId)}` : ''}`);
      const k = dashData.kpis || {};
      const g = k.gender_counts || {};
      const att = dashData.attendance_summary || {};

      const kpiHost = $('#stu-hero-kpis', el);
      const kTiles = [
        { label: 'Total Students', val: k.total_students || 0 },
        { label: 'Active Enrolled', val: k.total_enrolled || 0 },
        { label: 'Female / Male', val: `${g.Female || 0} / ${g.Male || 0}`, rawText: true },
        { label: 'TC / Exited', val: (k.transferred_students || 0) + (k.withdrawn_students || 0) },
        { label: 'Pending Docs', val: k.pending_documents || 0 },
        { label: 'Latest Attendance', val: att.pct !== null && att.pct !== undefined ? `${att.pct}%` : '—', rawText: true },
      ];
      kpiHost.innerHTML = kTiles.map((kt, i) => `
        <div class="stu-kpi-glass">
          <small>${esc(kt.label)}</small>
          <strong class="stu-kpi-num" data-idx="${i}">${kt.rawText ? esc(kt.val) : '0'}</strong>
        </div>
      `).join('');
      kTiles.forEach((kt, i) => {
        if (!kt.rawText) {
          const numEl = $(`.stu-kpi-num[data-idx="${i}"]`, kpiHost);
          if (window.PortalMotion) window.PortalMotion.countUp(numEl, kt.val, 520);
          else if (numEl) numEl.textContent = String(kt.val);
        }
      });

      const cards = [
        { id: 'master', key: 'master', title: 'Maintain Student Master Data', desc: 'Registration, Assamese details, IDs, docs, search & audit profile', count: `${k.total_students || 0} profiles`, badge: `${k.pending_documents || 0} docs pending`, bg: 'linear-gradient(135deg,#e0e7ff,#c7d2fe)' },
        { id: 'enrolment', key: 'enrolment', title: 'Enrolment & Section Management', desc: 'Sessions VI–XII, section capacity, transfers & batch promotion', count: `${k.total_enrolled || 0} enrolled`, badge: `${(dashData.section_wise || []).length} sections`, bg: 'linear-gradient(135deg,#e0f2fe,#bae6fd)' },
        { id: 'certificates', key: 'certificates', title: 'TC & Character Certificate', desc: 'Apply, verify, Principal approval, serial lock & bilingual A4 PDF', count: `${k.certificates_issued || 0} issued`, badge: `${k.certificates_pending || 0} in queue`, bg: 'linear-gradient(135deg,#f3e8ff,#ddd6fe)' },
        { id: 'attendance', key: 'attendance', title: 'Attendance & Student Profile', desc: 'Daily class summary, <75% alerts, absentees & profile sync', count: `${att.marked_total || 0} entries`, badge: att.pct !== null && att.pct !== undefined ? `${att.pct}%` : 'Ready', bg: 'linear-gradient(135deg,#d1fae5,#a7f3d0)' },
        { id: 'reports', key: 'reports', title: 'Generate Student Reports', desc: '24 institutional registers & custom builder in Excel, CSV & PDF', count: '24 reports', badge: 'XLSX · CSV · PDF', bg: 'linear-gradient(135deg,#fce7f3,#fbcfe8)' },
      ];
      const actGrid = $('#stu-act-grid', el);
      actGrid.innerHTML = cards.map(c => `
        <button type="button" class="stu-act-card ${activeTab === c.id ? 'active' : ''}" data-act="${c.id}">
          <span class="stu-act-badge">${esc(c.badge)}</span>
          <div class="stu-act-icon" style="background:${c.bg}">${activitySvg(c.key)}</div>
          <div class="stu-act-title">${esc(c.title)}</div>
          <div class="stu-act-desc">${esc(c.desc)}</div>
          <div class="stu-act-foot"><span>${esc(c.count)}</span><span>Open →</span></div>
        </button>
      `).join('');
      $$('.stu-act-card', actGrid).forEach(card => {
        card.onmouseenter = () => {
          hubOwl?.look(0.8, 0.1);
          if (owlMsg) owlMsg.textContent = `Open "${card.querySelector('.stu-act-title').textContent}"`;
        };
        card.onclick = () => {
          activeTab = card.dataset.act;
          setOwlMood('guide', `Opening ${card.querySelector('.stu-act-title').textContent}…`);
          renderTab();
        };
      });
    }

    const stage = $('#stu-stage', el);

    function renderHubStage() {
      const k = dashData?.kpis || {};
      const cw = dashData?.class_wise || [];
      const sw = dashData?.section_wise || [];
      const recent = dashData?.recent_students || [];
      const att = dashData?.attendance_summary || {};
      stage.innerHTML = `
        <div class="grid g-2" style="gap:14px;margin-bottom:14px">
          <div class="card" style="padding:14px">
            <h3 style="margin:0 0 8px;font-size:15px">Class-wise &amp; Section-wise Strength</h3>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Section</th><th>Class Teacher</th><th>Enrolled / Cap</th></tr></thead>
                <tbody>
                  ${sw.map(s => `
                    <tr>
                      <td><strong>${esc(s.section_label)}</strong> ${s.stream ? `<span class="badge indigo">${esc(s.stream)}</span>` : ''}</td>
                      <td>${esc(s.class_teacher_name || '—')}</td>
                      <td><b>${s.enrolled_count}</b> / ${s.student_capacity}</td>
                    </tr>
                  `).join('') || '<tr><td colspan="3" class="muted">No sections configured.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" style="padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h3 style="margin:0;font-size:15px">Institutional Snapshot &amp; Recent Admissions</h3>
              ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="hub-add-stu">${ic('plus')} New Admission</button>` : ''}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;font-size:12px">
              <span class="badge green">Active: ${k.active_students || 0}</span>
              <span class="badge amber">Draft/Pending: ${k.pending_admissions || 0}</span>
              <span class="badge indigo">Cert Queue: ${k.certificates_pending || 0}</span>
              <span class="badge">Attendance (${esc(att.date || '—')}): ${att.present || 0}P / ${att.absent || 0}A</span>
            </div>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>UID</th><th>Name</th><th>Class</th><th style="text-align:right">Profile</th></tr></thead>
                <tbody>
                  ${recent.map(r => `
                    <tr>
                      <td><code>${esc(r.student_uid)}</code></td>
                      <td><strong>${esc(r.full_name)}</strong> <span class="badge">${esc(r.record_state || 'CONFIRMED')}</span></td>
                      <td>${esc(r.section_label || '—')}</td>
                      <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm hub-open-stu" data-id="${r.student_id}">Profile</button></td>
                    </tr>
                  `).join('') || '<tr><td colspan="4" class="muted">No students registered yet.</td></tr>'}
                </tbody>
              </table>
            </div>
            ${cw.length ? `<div class="muted" style="font-size:12px;margin-top:8px">Classes: ${cw.map(c => `${c.class_name}: ${c.enrolled_count}`).join(' · ')}</div>` : ''}
          </div>
        </div>
      `;
      window.hydrateIcons(stage);
      const addBtn = $('#hub-add-stu', stage);
      if (addBtn) addBtn.onclick = () => openStudentFormModal(null);
      $$('.hub-open-stu', stage).forEach(b => { b.onclick = () => openStudentDetailModal(b.dataset.id); });
    }

    function openStudentFormModal(existingDetail) {
      const p = existingDetail?.profile || {};
      const g = (existingDetail?.guardians && existingDetail.guardians[0]) || {};
      const curEnr = (existingDetail?.enrolments && existingDetail.enrolments[0]) || {};
      const ck = p.doc_checklist || {};
      const isEdit = Boolean(p.id);
      const defaultSecId = curEnr.section_id || (sections[0] ? sections[0].id : '');

      modal({
        title: isEdit ? `Edit Student · ${p.full_name} (${p.student_uid})` : 'New Student Registration / Admission',
        icon: 'user',
        body: `
          <form id="stu-master-form" novalidate style="max-height:72vh;overflow-y:auto;padding-right:4px">
            <div style="font-weight:700;color:#312e81;margin:0 0 6px;border-bottom:1px solid var(--line);padding-bottom:4px">A. Personal &amp; Identity Details</div>
            <div class="grid g-2" style="gap:8px;margin-bottom:10px">
              <div class="fg"><label>Student Full Name <span class="req">*</span></label><input id="sf-name" value="${esc(p.full_name || '')}" required placeholder="English full name"></div>
              <div class="fg"><label>Name in Assamese (অসমীয়াত নাম)</label><input id="sf-name-as" value="${esc(p.full_name_as || '')}" placeholder="ছাত্ৰীৰ নাম"></div>
              <div class="fg"><label>Date of Birth</label><input id="sf-dob" type="date" value="${esc(p.dob || '')}"></div>
              <div class="fg"><label>Gender</label>
                <select id="sf-gender"><option value="Female" ${(p.gender || 'Female') === 'Female' ? 'selected' : ''}>Female</option><option value="Male" ${p.gender === 'Male' ? 'selected' : ''}>Male</option><option value="Other" ${p.gender === 'Other' ? 'selected' : ''}>Other</option></select>
              </div>
              <div class="fg"><label>Blood Group (Optional)</label><input id="sf-bg" value="${esc(p.blood_group || '')}" placeholder="e.g. O+, A+"></div>
              <div class="fg"><label>Category (Optional — scheme/statutory use)</label><select id="sf-cat">${['', 'General', 'OBC', 'MOBC', 'SC', 'ST(P)', 'ST(H)', 'EWS'].map(c => `<option value="${c}" ${p.category === c ? 'selected' : ''}>${c || 'Select'}</option>`).join('')}</select></div>
              <div class="fg"><label>Religion (Optional — statutory register only)</label><input id="sf-rel" value="${esc(p.religion || '')}"></div>
              <div class="fg"><label>Nationality / Mother Tongue</label><div style="display:flex;gap:6px"><input id="sf-nat" value="${esc(p.nationality || 'Indian')}" placeholder="Nationality"><input id="sf-mt" value="${esc(p.mother_tongue || 'Assamese')}" placeholder="Mother tongue"></div></div>
              <div class="fg"><label>Aadhaar Last 4 (Optional — masked; collect only if required)</label><input id="sf-aadhaar" value="${esc(p.aadhaar_last4 || '')}" maxlength="16" placeholder="${p.aadhaar_masked ? esc(p.aadhaar_masked) : 'Optional · Last 4 digits stored masked'}"></div>
              <div class="fg"><label>APAAR ID / Samagra ID (Optional — official board use)</label><div style="display:flex;gap:6px"><input id="sf-apaar" value="${esc(p.aadhaar_restricted ? '' : (p.apaar_id || ''))}" placeholder="Optional APAAR ID"><input id="sf-samagra" value="${esc(p.aadhaar_restricted ? '' : (p.samagra_id || ''))}" placeholder="Optional Samagra ID"></div></div>
            </div>

            <div style="font-weight:700;color:#312e81;margin:8px 0 6px;border-bottom:1px solid var(--line);padding-bottom:4px">B. Parents, Guardian &amp; Contact</div>
            <div class="grid g-2" style="gap:8px;margin-bottom:10px">
              <div class="fg"><label>Father's Name</label><input id="sf-fname" value="${esc(p.father_name || '')}"></div>
              <div class="fg"><label>Father's Occupation</label><input id="sf-focc" value="${esc(p.father_occupation || '')}"></div>
              <div class="fg"><label>Mother's Name</label><input id="sf-mname" value="${esc(p.mother_name || '')}"></div>
              <div class="fg"><label>Mother's Occupation</label><input id="sf-mocc" value="${esc(p.mother_occupation || '')}"></div>
              <div class="fg"><label>Primary Guardian Name</label><input id="sf-gname" value="${esc(g.full_name || p.father_name || '')}"></div>
              <div class="fg"><label>Guardian Relationship</label><input id="sf-grel" value="${esc(g.relation || 'Father')}"></div>
              <div class="fg"><label>Guardian Mobile (10-15 digits)</label><input id="sf-gphone" value="${esc(g.phone || p.phone || '')}" placeholder="10-digit mobile"></div>
              <div class="fg"><label>Emergency Contact / Email</label><div style="display:flex;gap:6px"><input id="sf-emg" value="${esc(p.emergency_contact || '')}" placeholder="Emergency phone"><input id="sf-email" type="email" value="${esc(p.email || '')}" placeholder="Email"></div></div>
            </div>

            <div style="font-weight:700;color:#312e81;margin:8px 0 6px;border-bottom:1px solid var(--line);padding-bottom:4px">C. Address Details</div>
            <div class="grid g-2" style="gap:8px;margin-bottom:10px">
              <div class="fg"><label>Present Address</label><input id="sf-addr" value="${esc(p.address || '')}"></div>
              <div class="fg"><label>Permanent Address</label><input id="sf-paddr" value="${esc(p.permanent_address || '')}"></div>
              <div class="fg"><label>Village / Town &amp; Post Office</label><div style="display:flex;gap:6px"><input id="sf-vil" value="${esc(p.village_town || '')}" placeholder="Village/Town"><input id="sf-po" value="${esc(p.post_office || '')}" placeholder="Post Office"></div></div>
              <div class="fg"><label>Police Station &amp; District</label><div style="display:flex;gap:6px"><input id="sf-ps" value="${esc(p.police_station || '')}" placeholder="Police Station"><input id="sf-dist" value="${esc(p.district || 'Sivasagar')}" placeholder="District"></div></div>
              <div class="fg"><label>State &amp; 6-digit PIN</label><div style="display:flex;gap:6px"><input id="sf-state" value="${esc(p.state || 'Assam')}" placeholder="State"><input id="sf-pin" value="${esc(p.pin_code || '')}" maxlength="6" placeholder="785640"></div></div>
              <div class="fg"><label>Previous School / Class / Prev Adm No</label><div style="display:flex;gap:4px"><input id="sf-prev" value="${esc(p.previous_school || '')}" placeholder="Prev school"><input id="sf-pcls" value="${esc(p.previous_class || '')}" placeholder="Class"><input id="sf-padm" value="${esc(p.previous_adm_no || '')}" placeholder="Prev Adm"></div></div>
            </div>

            <div style="font-weight:700;color:#312e81;margin:8px 0 6px;border-bottom:1px solid var(--line);padding-bottom:4px">D. Academic Admission &amp; Documents Checklist</div>
            <div class="grid g-2" style="gap:8px;margin-bottom:10px">
              <div class="fg"><label>Admission / Registration No</label><input id="sf-reg" value="${esc(p.registration_no || '')}" placeholder="e.g. ADM-2026-001"></div>
              <div class="fg"><label>Date of Admission</label><input id="sf-admdate" type="date" value="${esc(p.admission_date || new Date().toISOString().slice(0, 10))}"></div>
              ${!isEdit ? `<div class="fg"><label>Session</label><select id="sf-sess">${sessions.map(s => `<option value="${s.id}" ${s.is_active ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}</select></div>` : ''}
              <div class="fg"><label>Class &amp; Section <span class="req">*</span></label><select id="sf-sec">${sections.map(s => `<option value="${s.id}" ${String(s.id) === String(defaultSecId) ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select></div>
              <div class="fg"><label>Roll Number <span class="req">*</span></label><input id="sf-roll" value="${esc(curEnr.roll_no || '')}" required placeholder="e.g. 12"></div>
              <div class="fg"><label>Medium &amp; Stream (XI–XII)</label><div style="display:flex;gap:6px"><select id="sf-med">${['Assamese', 'English', 'Bilingual'].map(m => `<option value="${m}" ${(p.medium || 'Assamese') === m ? 'selected' : ''}>${m}</option>`).join('')}</select><select id="sf-stream"><option value="">No Stream</option>${['Arts', 'Science', 'Commerce'].map(st => `<option value="${st}" ${(curEnr.stream || '') === st ? 'selected' : ''}>${st}</option>`).join('')}</select></div></div>
              <div class="fg full"><label>Elective Subjects / Remarks</label><div style="display:flex;gap:6px"><input id="sf-elec" value="${esc(curEnr.elective_subjects || '')}" placeholder="Comma-separated electives"><input id="sf-rem" value="${esc(p.remarks || '')}" placeholder="Remarks"></div></div>
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:12px;margin-bottom:10px">
              ${[['birth_certificate', 'Birth Cert'], ['previous_tc', 'Prev TC'], ['aadhaar_copy', 'Aadhaar Copy'], ['passport_photo', 'Photo'], ['bank_passbook', 'Passbook'], ['caste_certificate', 'Caste Cert']].map(([k, lbl]) => `
                <label style="display:inline-flex;gap:4px;align-items:center"><input type="checkbox" class="sf-ck" value="${k}" ${ck[k] ? 'checked' : ''}> ${lbl}</label>
              `).join('')}
            </div>
            ${window.ErpLegal?.renderConsentBlock ? window.ErpLegal.renderConsentBlock({
              checkboxId: 'sf-guard-consent',
              purposeCode: 'STUDENT_PORTAL_DATA_PROCESSING',
              purposeLabel: 'Minor Student Digital & Portal Consent',
              consentText: 'Parent/Guardian confirms receipt of Privacy Policy and authorises optional student/parent digital portal processing (never mandatory for core school admission).',
              includeGuardian: true,
              guardianNameId: 'sf-guard-con-name',
              guardianRelId: 'sf-guard-con-rel',
              guardianName: g.full_name || p.father_name || '',
              guardianRelation: g.relation || 'Guardian',
              required: false,
            }) : ''}
            <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:8px;border-top:1px solid var(--line)">
              <button type="button" class="btn btn-ghost" id="sf-cancel">Cancel</button>
              <button type="button" class="btn btn-ghost" id="sf-save-draft">${ic('save')} Save Student Draft</button>
              <button type="button" class="btn btn-primary" id="sf-save-confirm">${ic('check')} ${isEdit ? 'Save Student Changes' : 'Save &amp; Confirm Admission'}</button>
            </div>
          </form>
        `,
        onOpen: (form, close) => {
          window.ErpLegal?.wireLegalTriggers(form);
          $('#sf-cancel', form).onclick = () => close();
          const submitProfile = async recState => {
            const checklistObj = {};
            $$('.sf-ck', form).forEach(cb => { checklistObj[cb.value] = cb.checked; });
            const payload = {
              full_name: $('#sf-name', form).value.trim(),
              full_name_as: $('#sf-name-as', form).value.trim(),
              dob: $('#sf-dob', form).value,
              gender: $('#sf-gender', form).value,
              blood_group: $('#sf-bg', form).value.trim(),
              category: $('#sf-cat', form).value,
              religion: $('#sf-rel', form).value.trim(),
              nationality: $('#sf-nat', form).value.trim(),
              mother_tongue: $('#sf-mt', form).value.trim(),
              aadhaar_number: $('#sf-aadhaar', form).value.trim(),
              apaar_id: $('#sf-apaar', form).value.trim(),
              samagra_id: $('#sf-samagra', form).value.trim(),
              father_name: $('#sf-fname', form).value.trim(),
              father_occupation: $('#sf-focc', form).value.trim(),
              mother_name: $('#sf-mname', form).value.trim(),
              mother_occupation: $('#sf-mocc', form).value.trim(),
              guardian_name: $('#sf-gname', form).value.trim(),
              guardian_relation: $('#sf-grel', form).value.trim(),
              guardian_phone: $('#sf-gphone', form).value.trim(),
              phone: $('#sf-gphone', form).value.trim(),
              emergency_contact: $('#sf-emg', form).value.trim(),
              email: $('#sf-email', form).value.trim(),
              address: $('#sf-addr', form).value.trim(),
              permanent_address: $('#sf-paddr', form).value.trim(),
              village_town: $('#sf-vil', form).value.trim(),
              post_office: $('#sf-po', form).value.trim(),
              police_station: $('#sf-ps', form).value.trim(),
              district: $('#sf-dist', form).value.trim(),
              state: $('#sf-state', form).value.trim(),
              pin_code: $('#sf-pin', form).value.trim(),
              previous_school: $('#sf-prev', form).value.trim(),
              previous_class: $('#sf-pcls', form).value.trim(),
              previous_adm_no: $('#sf-padm', form).value.trim(),
              registration_no: $('#sf-reg', form).value.trim(),
              admission_date: $('#sf-admdate', form).value,
              section_id: Number($('#sf-sec', form).value),
              roll_no: $('#sf-roll', form).value.trim(),
              medium: $('#sf-med', form).value,
              stream: $('#sf-stream', form).value,
              elective_subjects: $('#sf-elec', form).value.trim(),
              remarks: $('#sf-rem', form).value.trim(),
              record_state: recState,
              doc_checklist: checklistObj,
              guardian_consent_accepted: Boolean($('#sf-guard-consent', form)?.checked),
              guardian_consent_name: ($('#sf-guard-con-name', form)?.value || '').trim(),
              guardian_consent_relation: ($('#sf-guard-con-rel', form)?.value || '').trim(),
            };
            if (!isEdit) payload.session_id = Number($('#sf-sess', form).value);
            try {
              const out = isEdit
                ? await api('PUT', `/api/erp/students/${p.id}`, payload)
                : await api('POST', '/api/erp/students', payload);
              close();
              toast(isEdit ? 'Student record updated.' : `Student ${out.profile.full_name} (${out.profile.student_uid}) saved [${recState}].`, 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: isEdit ? 'Record Updated' : 'Student Saved', message: out.profile.student_uid });
              await refreshDashboardShell();
              await renderTab();
            } catch (ex) {
              setOwlMood('error', ex.message);
              toast(ex.message, 'error');
            }
          };
          $('#sf-save-draft', form).onclick = () => submitProfile('DRAFT');
          $('#sf-save-confirm', form).onclick = () => submitProfile('CONFIRMED');
        },
      });
    }

    async function openStudentDetailModal(studentId) {
      const d = await api('GET', `/api/erp/students/${studentId}`);
      const p = d.profile;
      const g = (d.guardians && d.guardians[0]) || {};
      const enrols = d.enrolments || [];
      const docs = d.documents || [];
      const att = d.attendance_summary || {};
      const marks = d.exam_results || [];
      const certs = d.certificates || [];
      const timeline = d.timeline || [];

      modal({
        title: `${p.full_name} · ${p.student_uid}`,
        icon: 'user',
        body: `
          <div style="max-height:74vh;overflow-y:auto;padding-right:4px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
              <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                <span class="badge indigo">${esc(p.student_uid)}</span>
                <span class="badge ${p.status === 'ACTIVE' ? 'green' : 'red'}">${esc(p.status)}</span>
                <span class="badge">${esc(p.record_state || 'CONFIRMED')}</span>
                ${p.is_archived ? '<span class="badge red">ARCHIVED</span>' : ''}
                ${p.tc_number ? `<span class="badge amber">TC: ${esc(p.tc_number)}</span>` : ''}
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="sd-edit">${ic('edit')} Edit Profile</button>` : ''}
                <button type="button" class="btn btn-ghost btn-sm" id="sd-idcard">${ic('printer')} ID Card</button>
                <button type="button" class="btn btn-ghost btn-sm" id="sd-att-pdf">${ic('download')} Att PDF</button>
                <button type="button" class="btn btn-ghost btn-sm" id="sd-char-pdf">${ic('download')} Character PDF</button>
                ${isPrincipal ? `<button type="button" class="btn btn-danger btn-sm" id="sd-arch-btn">${p.is_archived ? 'Restore' : 'Archive'}</button>` : ''}
              </div>
            </div>

            <div class="grid g-2" style="gap:10px;margin-bottom:10px;font-size:12.5px">
              <div class="card" style="padding:10px 12px">
                <div><b>Assamese Name:</b> ${esc(p.full_name_as || '—')}</div>
                <div><b>Adm No:</b> ${esc(p.registration_no || '—')} · <b>Adm Date:</b> ${esc(p.admission_date || '—')}</div>
                <div><b>DOB / Gender / BG:</b> ${esc(p.dob || '—')} · ${esc(p.gender)} · ${esc(p.blood_group || '—')}</div>
                <div><b>Category / Medium:</b> ${esc(p.category || '—')} · ${esc(p.medium || 'Assamese')}</div>
                <div><b>Aadhaar (Masked):</b> <code>${esc(p.aadhaar_masked || '—')}</code> · <b>APAAR:</b> <code>${esc(p.apaar_masked || '—')}</code></div>
              </div>
              <div class="card" style="padding:10px 12px">
                <div><b>Father:</b> ${esc(p.father_name || '—')} ${p.father_occupation ? `(${esc(p.father_occupation)})` : ''}</div>
                <div><b>Mother:</b> ${esc(p.mother_name || '—')} ${p.mother_occupation ? `(${esc(p.mother_occupation)})` : ''}</div>
                <div><b>Guardian:</b> ${esc(g.full_name || '—')} (${esc(g.relation || '')}) · ${esc(g.phone || p.phone || '—')}</div>
                <div><b>Emergency:</b> ${esc(p.emergency_contact || '—')} · <b>PIN:</b> ${esc(p.pin_code || '—')}</div>
                <div><b>Address:</b> ${esc([p.address, p.village_town, p.district, p.state].filter(Boolean).join(', ') || '—')}</div>
              </div>
            </div>

            <div class="card" style="padding:10px 12px;margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <strong style="font-size:13px">Academic Enrolments &amp; History (${enrols.length})</strong>
                ${canWrite && p.status === 'ACTIVE' && !p.is_archived ? `<button type="button" class="btn btn-ghost btn-sm" id="sd-xfer-sec">${ic('layers')} Transfer Section</button>` : ''}
              </div>
              <div class="table-wrap"><table class="tbl">
                <thead><tr><th>Session</th><th>Class &amp; Section</th><th>Roll</th><th>Stream / Electives</th><th>Status</th></tr></thead>
                <tbody>${enrols.map(e => `<tr><td>${esc(e.session_name)}</td><td>${esc(e.section_label)}</td><td>${esc(e.roll_no)}</td><td>${esc(e.stream || '—')} ${e.elective_subjects ? `· ${esc(e.elective_subjects)}` : ''}</td><td><span class="badge">${esc(e.enrolment_status)}</span></td></tr>`).join('')}</tbody>
              </table></div>
            </div>

            <div class="grid g-2" style="gap:10px;margin-bottom:10px">
              <div class="card" style="padding:10px 12px;font-size:12.5px">
                <strong>Attendance Summary</strong>
                <div style="margin-top:4px">Marked: <b>${att.total_days || 0}</b> · Present: <b>${att.present || 0}</b> · Absent: <b>${att.absent || 0}</b> · Leave: <b>${att.on_leave || 0}</b> · Rate: <b>${att.pct !== null && att.pct !== undefined ? `${att.pct}%` : '—'}</b></div>
              </div>
              <div class="card" style="padding:10px 12px;font-size:12.5px">
                <strong>Exam Results &amp; Certificates</strong>
                <div style="margin-top:4px">Exam Papers: <b>${marks.length}</b> · Certificate Applications: <b>${certs.length}</b></div>
              </div>
            </div>

            <div class="card" style="padding:10px 12px;margin-bottom:10px">
              <strong style="font-size:13px">Private Document Vault (${docs.length})</strong>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin:6px 0">
                ${docs.map(doc => `<button type="button" class="btn btn-ghost btn-sm sd-doc-dl" data-docid="${doc.id}" data-fname="${esc(doc.original_name)}">${ic('download')} ${esc(doc.original_name)}</button>`).join('') || '<span class="muted">No files uploaded yet.</span>'}
              </div>
              ${canWrite ? `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:6px">
                <select id="sd-up-type" style="padding:5px 8px;border:1px solid var(--line);border-radius:8px;font-size:12px">
                  <option value="passport_photo">Passport Photo</option><option value="birth_certificate">Birth Certificate</option><option value="previous_tc">Previous TC</option><option value="aadhaar_copy">Aadhaar Copy</option><option value="bank_passbook">Bank Passbook</option><option value="caste_certificate">Caste Certificate</option>
                </select>
                <input id="sd-up-file" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" style="font-size:12px">
                <button type="button" class="btn btn-primary btn-sm" id="sd-up-go">${ic('upload')} Upload</button>
              </div>` : ''}
            </div>

            <div class="card" style="padding:10px 12px;font-size:12px">
              <strong>Audit Timeline (${timeline.length})</strong>
              ${timeline.slice(0, 6).map(tl => `<div class="muted" style="margin-top:3px"><code>${esc(tl.created_at)}</code> · <b>${esc(tl.actor_username)}</b>: ${esc(tl.summary)}</div>`).join('') || '<div class="muted">No timeline entries yet.</div>'}
            </div>
          </div>
        `,
        onOpen: (form, close) => {
          const editBtn = $('#sd-edit', form);
          if (editBtn) editBtn.onclick = () => { close(); openStudentFormModal(d); };
          $('#sd-att-pdf', form).onclick = e => download(`/api/erp/students/${studentId}/attendance-pdf`, e.currentTarget, `Attendance_${p.student_uid}.pdf`);
          $('#sd-char-pdf', form).onclick = e => download(`/api/erp/students/${studentId}/certificate-pdf?type=CHARACTER`, e.currentTarget, `CHARACTER_${p.student_uid}.pdf`);
          $('#sd-idcard', form).onclick = () => {
            const cur = enrols[0] || {};
            modal({
              title: `Student ID Card · ${p.student_uid}`,
              icon: 'printer',
              size: 'sm',
              body: `
                <div class="card" style="padding:16px;border:2px solid #1e3a8a;text-align:center">
                  <div style="font-weight:800;color:#1e3a8a">FULESHWARI GIRLS’ HS SCHOOL</div>
                  <div class="muted" style="font-size:12px;margin-bottom:8px">Sivasagar, Assam · Official Student Identity Card</div>
                  <div style="font-size:16px;font-weight:800">${esc(p.full_name)}</div>
                  <div class="muted" style="font-size:12.5px">Student ID: <b>${esc(p.student_uid)}</b> · Adm: <b>${esc(p.registration_no || '—')}</b></div>
                  <div style="font-size:12.5px;margin-top:8px;text-align:left">
                    <div><b>Class &amp; Section:</b> ${esc(cur.section_label || '—')} · <b>Roll:</b> ${esc(cur.roll_no || '—')}</div>
                    <div><b>Guardian:</b> ${esc(g.full_name || p.father_name || '—')}</div>
                    <div><b>Contact:</b> ${esc(g.phone || p.phone || '—')}</div>
                  </div>
                </div>
                <div style="display:flex;justify-content:flex-end;margin-top:10px"><button type="button" class="btn btn-primary btn-sm" id="sd-id-print">Print</button></div>
              `,
              onOpen: f2 => { $('#sd-id-print', f2).onclick = () => window.print(); },
            });
          };
          $$('.sd-doc-dl', form).forEach(b => {
            b.onclick = e => download(`/api/erp/documents/${b.dataset.docid}/download`, e.currentTarget, b.dataset.fname || 'document');
          });
          const upGo = $('#sd-up-go', form);
          if (upGo) {
            upGo.onclick = async () => {
              const f = $('#sd-up-file', form).files[0];
              if (!f) { toast('Choose a file first.', 'warn'); return; }
              try {
                const b64 = await readFileBase64(f);
                await api('POST', `/api/erp/students/${studentId}/documents`, { filename: f.name, doc_type: $('#sd-up-type', form).value, content_base64: b64 });
                toast('Document uploaded to private vault.', 'success');
                close();
                await openStudentDetailModal(studentId);
              } catch (ex) { toast(ex.message, 'error'); }
            };
          }
          const xferBtn = $('#sd-xfer-sec', form);
          if (xferBtn) {
            xferBtn.onclick = () => {
              modal({
                title: `Transfer Section · ${p.full_name}`,
                icon: 'layers',
                size: 'sm',
                body: `
                  <div class="erp-form-grid">
                    <div class="fg"><label>Target Class &amp; Section</label><select id="xf-sec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></div>
                    <div class="fg"><label>New Roll No (blank = auto)</label><input id="xf-roll" placeholder="Auto assign"></div>
                    <div class="fg"><label>Reason</label><input id="xf-reason" value="Administrative section transfer"></div>
                  </div>
                  <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
                    <button type="button" class="btn btn-ghost" id="xf-cancel">Cancel</button>
                    <button type="button" class="btn btn-primary" id="xf-go">Transfer</button>
                  </div>
                `,
                onOpen: (f2, c2) => {
                  $('#xf-cancel', f2).onclick = () => c2();
                  $('#xf-go', f2).onclick = async () => {
                    try {
                      await api('POST', `/api/erp/students/${studentId}/transfer-section`, {
                        target_section_id: Number($('#xf-sec', f2).value),
                        roll_no: $('#xf-roll', f2).value.trim(),
                        reason: $('#xf-reason', f2).value.trim(),
                      });
                      c2();
                      close();
                      toast('Student section transferred.', 'success');
                      await refreshDashboardShell();
                      await renderTab();
                    } catch (ex) { toast(ex.message, 'error'); }
                  };
                },
              });
            };
          }
          const archBtn = $('#sd-arch-btn', form);
          if (archBtn) {
            archBtn.onclick = async () => {
              const act = p.is_archived ? 'RESTORE' : 'ARCHIVE';
              let reason = act === 'RESTORE' ? 'Restored by Principal' : (window.prompt('Enter reason for archiving student (min 3 chars):') || '');
              if (act === 'ARCHIVE') {
                const okLen = reason.trim().length >= 3;
                if (!okLen) { toast('Reason must be at least 3 characters.', 'warn'); return; }
              }
              try {
                await api('POST', `/api/erp/students/${studentId}/${act.toLowerCase()}`, { reason: reason.trim() });
                toast(act === 'ARCHIVE' ? 'Student archived.' : 'Student record restored.', 'success');
                close();
                await refreshDashboardShell();
                await renderTab();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          }
        },
      });
    }

    async function renderMasterTab() {
      const qs = new URLSearchParams({ page: String(page), page_size: '25', sort_by: filterSortBy, sort_dir: filterSortDir });
      if (filterSessId) qs.set('session_id', filterSessId);
      if (filterSecId) qs.set('section_id', filterSecId);
      if (filterGender) qs.set('gender', filterGender);
      if (filterStream) qs.set('stream', filterStream);
      if (filterStatus) qs.set('status', filterStatus);
      if (filterRecState) qs.set('record_state', filterRecState);
      if (showArchived) qs.set('include_archived', '1');
      if (filterQuery) qs.set('q', filterQuery);

      const res = await api('GET', `/api/erp/students?${qs.toString()}`);
      const items = res.items || [];
      const totalPages = Math.max(1, Math.ceil((res.total || 0) / (res.page_size || 25)));

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <select id="sm-sess" class="input" style="width:auto">${sessions.map(s => `<option value="${s.id}" ${String(s.id) === filterSessId ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}</select>
            <select id="sm-sec" class="input" style="width:auto"><option value="">All Sections</option>${sections.map(s => `<option value="${s.id}" ${String(s.id) === filterSecId ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select>
            <select id="sm-gen" class="input" style="width:auto"><option value="">All Genders</option><option value="Female" ${filterGender === 'Female' ? 'selected' : ''}>Female</option><option value="Male" ${filterGender === 'Male' ? 'selected' : ''}>Male</option></select>
            <select id="sm-state" class="input" style="width:auto"><option value="">All States</option>${['CONFIRMED', 'DRAFT', 'PENDING', 'REJECTED'].map(st => `<option value="${st}" ${filterRecState === st ? 'selected' : ''}>${st}</option>`).join('')}</select>
            <select id="sm-sort" class="input" style="width:auto">${[['roll', 'Sort: Roll'], ['name', 'Sort: Name'], ['uid', 'Sort: Student ID'], ['admission_date', 'Sort: Adm Date']].map(([k, l]) => `<option value="${k}" ${filterSortBy === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
            <input id="sm-q" class="input" style="width:170px" value="${esc(filterQuery)}" placeholder="Search UID, Adm, Name…">
            ${isPrincipal ? `<label style="font-size:12px;display:inline-flex;gap:4px;align-items:center"><input type="checkbox" id="sm-arch" ${showArchived ? 'checked' : ''}> Archived</label>` : ''}
            <button type="button" class="btn btn-primary btn-sm" id="sm-go">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-bulk-btn">${ic('edit')} Bulk Update (${selectedStudentIds.size})</button>` : ''}
            ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-imp-btn">${ic('upload')} Bulk Import</button>` : ''}
            <button type="button" class="btn btn-ghost btn-sm" id="stu-export-btn">${ic('download')} Export XLSX</button>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="stu-add-btn">${ic('plus')} New Admission</button>` : ''}
          </div>
        </div>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr>
              <th><input type="checkbox" id="sm-all"></th>
              <th>UID / Adm No</th><th>Student Name</th><th>Class &amp; Roll</th><th>Aadhaar</th><th>Guardian</th><th>Status / State</th><th style="text-align:right">Profile</th>
            </tr></thead>
            <tbody>
              ${items.map(s => `
                <tr>
                  <td><input type="checkbox" class="sm-chk" value="${s.student_id}" ${selectedStudentIds.has(s.student_id) ? 'checked' : ''}></td>
                  <td><code>${esc(s.student_uid)}</code><div class="muted" style="font-size:11px">${esc(s.registration_no || 'No Adm No')}</div></td>
                  <td><strong>${esc(s.full_name)}</strong>${s.full_name_as ? `<div class="muted" style="font-size:11px">${esc(s.full_name_as)}</div>` : ''}</td>
                  <td>${esc(s.section_label)} · <b>#${esc(s.roll_no)}</b><div class="muted" style="font-size:11px">${esc(s.medium || 'Assamese')} ${s.stream ? `· ${esc(s.stream)}` : ''}</div></td>
                  <td><code>${esc(s.aadhaar_masked || '—')}</code></td>
                  <td>${esc(s.guardian_name || '—')}<div class="muted" style="font-size:11px">${esc(s.guardian_phone || s.phone || '')}</div></td>
                  <td><span class="badge ${s.enrolment_status === 'ACTIVE' ? 'green' : 'amber'}">${esc(s.enrolment_status)}</span> <span class="badge">${esc(s.record_state || 'CONFIRMED')}</span></td>
                  <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm stu-open" data-id="${s.student_id}">Profile</button></td>
                </tr>
              `).join('') || '<tr><td colspan="8" class="muted">No students match the selected filters.</td></tr>'}
            </tbody>
          </table>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12.5px">
          <span class="muted">Showing ${items.length} of ${res.total || 0} record(s) · Page ${page}/${totalPages}</span>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn btn-ghost btn-sm" id="stu-prev" ${page <= 1 ? 'disabled' : ''}>Prev</button>
            <button type="button" class="btn btn-ghost btn-sm" id="stu-next" ${page >= totalPages ? 'disabled' : ''}>Next</button>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      $('#sm-go', stage).onclick = () => {
        filterSessId = $('#sm-sess', stage).value;
        filterSecId = $('#sm-sec', stage).value;
        filterGender = $('#sm-gen', stage).value;
        filterRecState = $('#sm-state', stage).value;
        filterSortBy = $('#sm-sort', stage).value;
        filterQuery = $('#sm-q', stage).value.trim();
        showArchived = Boolean($('#sm-arch', stage)?.checked);
        page = 1;
        renderMasterTab();
      };
      $('#sm-q', stage).addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('#sm-go', stage).click(); } });
      $('#sm-all', stage).onchange = e => {
        $$('.sm-chk', stage).forEach(cb => {
          cb.checked = e.target.checked;
          const id = Number(cb.value);
          if (e.target.checked) selectedStudentIds.add(id); else selectedStudentIds.delete(id);
        });
        const bb = $('#sm-bulk-btn', stage);
        if (bb) bb.textContent = `Bulk Update (${selectedStudentIds.size})`;
      };
      $$('.sm-chk', stage).forEach(cb => {
        cb.onchange = () => {
          const id = Number(cb.value);
          if (cb.checked) selectedStudentIds.add(id); else selectedStudentIds.delete(id);
          const bb = $('#sm-bulk-btn', stage);
          if (bb) bb.textContent = `Bulk Update (${selectedStudentIds.size})`;
        };
      });
      const addBtn = $('#stu-add-btn', stage);
      if (addBtn) addBtn.onclick = () => openStudentFormModal(null);
      $('#stu-export-btn', stage).onclick = e => {
        const eq = new URLSearchParams();
        if (filterSessId) eq.set('session_id', filterSessId);
        if (filterSecId) eq.set('section_id', filterSecId);
        download(`/api/erp/students/export?${eq.toString()}`, e.currentTarget, 'Fuleswari_EduPortal_Students.xlsx');
      };
      $$('.stu-open', stage).forEach(b => { b.onclick = () => openStudentDetailModal(b.dataset.id); });
      $('#stu-prev', stage).onclick = () => { if (page > 1) { page--; renderMasterTab(); } };
      $('#stu-next', stage).onclick = () => { if (page < totalPages) { page++; renderMasterTab(); } };

      const impBtn = $('#sm-imp-btn', stage);
      if (impBtn) {
        impBtn.onclick = () => {
          modal({
            title: 'Bulk Excel / CSV Student Admission Import',
            icon: 'upload',
            body: `
              <div class="erp-form-grid">
                <div style="display:flex;justify-content:space-between;align-items:center">
                  <span class="muted" style="font-size:12px">Duplicate-checked against Reg No, Roll No &amp; Name+DOB</span>
                  <button type="button" class="btn btn-ghost btn-sm" id="imp-tpl">${ic('download')} Template (.xlsx)</button>
                </div>
                <div class="grid g-3" style="gap:8px">
                  <div class="fg"><label>Target Session</label><select id="imp-sess">${sessions.map(s => `<option value="${s.id}" ${s.is_active ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}</select></div>
                  <div class="fg"><label>Default Section</label><select id="imp-sec"><option value="">Use columns</option>${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></div>
                  <div class="fg"><label>Duplicates</label><select id="imp-dup"><option value="skip">Skip</option><option value="update">Update</option></select></div>
                </div>
                <input id="imp-file" type="file" accept=".xlsx,.csv">
                <div style="display:flex;gap:8px">
                  <button type="button" class="btn btn-ghost btn-sm" id="imp-preview">Preview &amp; Check</button>
                  <button type="button" class="btn btn-primary btn-sm" id="imp-commit" disabled>Commit Import</button>
                </div>
                <div id="imp-out" style="font-size:12.5px"></div>
              </div>
            `,
            onOpen: (f2, c2) => {
              $('#imp-tpl', f2).onclick = e => download('/api/erp/students/template', e.currentTarget, 'ERP_Student_Admission_Template.xlsx');
              const runImp = async commit => {
                const f = $('#imp-file', f2).files[0];
                if (!f) { toast('Choose an .xlsx or .csv file first.', 'warn'); return; }
                const b64 = await readFileBase64(f);
                const r = await api('POST', '/api/erp/students/import', {
                  filename: f.name, content_base64: b64,
                  session_id: Number($('#imp-sess', f2).value),
                  section_id: $('#imp-sec', f2).value ? Number($('#imp-sec', f2).value) : null,
                  duplicate_strategy: $('#imp-dup', f2).value,
                  commit,
                });
                $('#imp-commit', f2).disabled = commit || (r.valid_count === 0 && r.duplicate_count === 0);
                $('#imp-out', f2).innerHTML = `<div class="card" style="padding:8px 10px">Valid: <b>${r.valid_count}</b> · Duplicates: <b>${r.duplicate_count}</b> · Invalid: <b>${r.invalid_count}</b>${commit ? ` · Imported: <b>${r.imported}</b>` : ''}</div>`;
                if (commit) {
                  toast(`Imported ${r.imported}, updated ${r.updated}.`, 'success');
                  c2();
                  await refreshDashboardShell();
                  await renderMasterTab();
                }
              };
              $('#imp-preview', f2).onclick = () => runImp(false).catch(ex => toast(ex.message, 'error'));
              $('#imp-commit', f2).onclick = () => runImp(true).catch(ex => toast(ex.message, 'error'));
            },
          });
        };
      }

      const bulkBtn = $('#sm-bulk-btn', stage);
      if (bulkBtn) {
        bulkBtn.onclick = () => {
          if (!selectedStudentIds.size) { toast('Select at least one student checkbox first.', 'warn'); return; }
          modal({
            title: `Bulk Update (${selectedStudentIds.size} Student(s))`,
            icon: 'edit',
            size: 'sm',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Category (blank = keep)</label><select id="bu-cat"><option value="">Keep existing</option><option>General</option><option>OBC</option><option>MOBC</option><option>SC</option><option>ST(P)</option><option>ST(H)</option></select></div>
                <div class="fg"><label>Medium (blank = keep)</label><select id="bu-med"><option value="">Keep existing</option><option>Assamese</option><option>English</option><option>Bilingual</option></select></div>
                <div class="fg"><label>Stream (XI–XII)</label><select id="bu-str"><option value="">Keep existing</option><option>Arts</option><option>Science</option><option>Commerce</option></select></div>
                <div class="fg"><label>Admission State</label><select id="bu-state"><option value="">Keep existing</option><option>CONFIRMED</option><option>PENDING</option><option>DRAFT</option><option>REJECTED</option></select></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
                <button type="button" class="btn btn-ghost" id="bu-cancel">Cancel</button>
                <button type="button" class="btn btn-primary" id="bu-go">Apply Bulk Update</button>
              </div>
            `,
            onOpen: (f2, c2) => {
              $('#bu-cancel', f2).onclick = () => c2();
              $('#bu-go', f2).onclick = async () => {
                const body = { student_ids: Array.from(selectedStudentIds) };
                if ($('#bu-cat', f2).value) body.category = $('#bu-cat', f2).value;
                if ($('#bu-med', f2).value) body.medium = $('#bu-med', f2).value;
                if ($('#bu-str', f2).value) body.stream = $('#bu-str', f2).value;
                if ($('#bu-state', f2).value) body.record_state = $('#bu-state', f2).value;
                try {
                  const out = await api('POST', '/api/erp/students/bulk-update', body);
                  c2();
                  selectedStudentIds.clear();
                  toast(`Bulk updated ${out.updated_count} record(s).`, 'success');
                  await renderMasterTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
    }

    async function renderEnrolmentTab() {
      const stuRes = await api('GET', `/api/erp/students?session_id=${encodeURIComponent(filterSessId)}&status=ACTIVE&page=1&page_size=150`);
      const candidates = stuRes.items || [];
      const sw = dashData?.section_wise || [];

      stage.innerHTML = `
        <div class="grid g-2" style="gap:14px;margin-bottom:14px">
          <div class="card" style="padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h3 style="margin:0;font-size:15px">Academic Sessions</h3>
              ${canPromoteOrTc ? `<button type="button" class="btn btn-primary btn-sm" id="enr-new-sess">${ic('plus')} New Session</button>` : ''}
            </div>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Session</th><th>Dates</th><th>Status</th><th style="text-align:right">Action</th></tr></thead>
              <tbody>
                ${sessions.map(s => `
                  <tr>
                    <td><strong>${esc(s.session_name)}</strong> ${s.is_active ? '<span class="badge green">ACTIVE</span>' : ''}</td>
                    <td style="font-size:11.5px">${esc(s.start_date)} → ${esc(s.end_date)}</td>
                    <td><span class="badge">${esc(s.status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      ${canPromoteOrTc && !s.is_active && s.status !== 'ARCHIVED' ? `<button type="button" class="btn btn-ghost btn-sm enr-act-sess" data-id="${s.id}">Activate</button>` : ''}
                      ${canPromoteOrTc && !s.is_active && s.status !== 'ARCHIVED' ? `<button type="button" class="btn btn-ghost btn-sm enr-arch-sess" data-id="${s.id}">Archive</button>` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table></div>
          </div>

          <div class="card" style="padding:14px">
            <h3 style="margin:0 0 8px;font-size:15px">Classes VI–XII Section Capacity &amp; Strength</h3>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Class &amp; Section</th><th>Class Teacher</th><th>Enrolled / Capacity</th><th style="text-align:right">Config</th></tr></thead>
              <tbody>
                ${sw.map(s => `
                  <tr>
                    <td><b>${esc(s.section_label)}</b></td>
                    <td>${esc(s.class_teacher_name || '—')}</td>
                    <td><b>${s.enrolled_count}</b> / ${s.student_capacity}</td>
                    <td style="text-align:right">${canWrite ? `<button type="button" class="btn btn-ghost btn-sm enr-cap-btn" data-id="${s.section_id}" data-lbl="${esc(s.section_label)}" data-cap="${s.student_capacity}">Set Cap</button>` : '—'}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table></div>
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h3 style="margin:0 0 6px;font-size:15px">Student Promotion &amp; Detention Workflow</h3>
          <p class="muted" style="margin:0 0 10px;font-size:12.5px">Preview target class capacity and roll assignments before confirming; previous session records stay untouched.</p>
          ${canPromoteOrTc ? `
            <div class="grid g-4" style="gap:10px;margin-bottom:10px">
              <div class="fg"><label>Target Session</label><select id="prm-tsess">${sessions.filter(s => s.status !== 'ARCHIVED').map(s => `<option value="${s.id}">${esc(s.session_name)}</option>`).join('')}</select></div>
              <div class="fg"><label>Target Section</label><select id="prm-tsec">${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></div>
              <div class="fg"><label>Outcome</label><select id="prm-out"><option value="PROMOTED">Promote to Next Class</option><option value="DETAINED">Detain / Repeat Same Class</option></select></div>
              <div class="fg"><label>Remarks</label><input id="prm-rem" value="Annual promotion"></div>
            </div>
            <div class="table-wrap" style="margin-bottom:10px;max-height:240px;overflow-y:auto">
              <table class="tbl">
                <thead><tr><th><input type="checkbox" id="prm-all"></th><th>UID</th><th>Student Name</th><th>Current Class &amp; Roll</th></tr></thead>
                <tbody>
                  ${candidates.map(c => `
                    <tr><td><input type="checkbox" class="prm-chk" value="${c.student_id}"></td><td><code>${esc(c.student_uid)}</code></td><td><b>${esc(c.full_name)}</b></td><td>${esc(c.section_label)} · Roll ${esc(c.roll_no)}</td></tr>
                  `).join('') || '<tr><td colspan="4" class="muted">No active students in current session.</td></tr>'}
                </tbody>
              </table>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
              <button type="button" class="btn btn-ghost btn-sm" id="prm-preview-btn">${ic('search')} Preview Eligibility &amp; Rolls</button>
              <button type="button" class="btn btn-primary btn-sm" id="prm-go">${ic('check')} Confirm &amp; Execute</button>
            </div>
            <div id="prm-preview-out" style="font-size:12.5px"></div>
          ` : '<span class="badge amber">Only Principal or Academic In-Charge can promote or archive sessions.</span>'}
        </div>
      `;
      window.hydrateIcons(stage);

      const newSessBtn = $('#enr-new-sess', stage);
      if (newSessBtn) {
        newSessBtn.onclick = () => {
          modal({
            title: 'Create Academic Session',
            icon: 'calendar',
            size: 'sm',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Session Name <span class="req">*</span></label><input id="ns-name" placeholder="e.g. 2027-2028"></div>
                <div class="fg"><label>Start Date</label><input id="ns-s" type="date" value="2027-04-01"></div>
                <div class="fg"><label>End Date</label><input id="ns-e" type="date" value="2028-03-31"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
                <button type="button" class="btn btn-ghost" id="ns-cancel">Cancel</button>
                <button type="button" class="btn btn-primary" id="ns-go">Create</button>
              </div>
            `,
            onOpen: (f2, c2) => {
              $('#ns-cancel', f2).onclick = () => c2();
              $('#ns-go', f2).onclick = async () => {
                try {
                  await api('POST', '/api/academic-sessions', { session_name: $('#ns-name', f2).value.trim(), start_date: $('#ns-s', f2).value, end_date: $('#ns-e', f2).value });
                  c2();
                  toast('Academic session created.', 'success');
                  const sr = await api('GET', '/api/academic-sessions');
                  sessions = sr.items || [];
                  await renderEnrolmentTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
      $$('.enr-act-sess', stage).forEach(b => {
        b.onclick = async () => {
          try {
            await api('POST', `/api/academic-sessions/${b.dataset.id}/activate`, {});
            toast('Session activated.', 'success');
            const sr = await api('GET', '/api/academic-sessions');
            sessions = sr.items || [];
            activeSess = sr.active || sessions[0];
            await refreshDashboardShell();
            await renderEnrolmentTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.enr-arch-sess', stage).forEach(b => {
        b.onclick = async () => {
          const ok = await confirmBox('Archive Academic Session?', 'Archived sessions become read-only to protect historical student records.', 'Archive Session', 'alert');
          if (!ok) return;
          try {
            await api('POST', `/api/academic-sessions/${b.dataset.id}/archive`, {});
            toast('Session archived.', 'success');
            const sr = await api('GET', '/api/academic-sessions');
            sessions = sr.items || [];
            await renderEnrolmentTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.enr-cap-btn', stage).forEach(b => {
        b.onclick = async () => {
          const val = window.prompt(`Set student capacity for ${b.dataset.lbl} (1-250):`, b.dataset.cap || '60');
          if (!val) return;
          try {
            await api('POST', `/api/erp/sections/${b.dataset.id}/capacity`, { student_capacity: Number(val) });
            toast('Section capacity updated.', 'success');
            await refreshDashboardShell();
            await renderEnrolmentTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      if (!canPromoteOrTc) return;
      $('#prm-all', stage).onchange = e => $$('.prm-chk', stage).forEach(c => { c.checked = e.target.checked; });
      $('#prm-preview-btn', stage).onclick = async () => {
        const ids = $$('.prm-chk:checked', stage).map(c => Number(c.value));
        if (!ids.length) { toast('Select at least one student to preview.', 'warn'); return; }
        try {
          const prev = await api('POST', '/api/erp/students/promote/preview', {
            student_ids: ids,
            source_session_id: filterSessId ? Number(filterSessId) : null,
            target_session_id: Number($('#prm-tsess', stage).value),
            target_section_id: Number($('#prm-tsec', stage).value),
          });
          $('#prm-preview-out', stage).innerHTML = `
            <div class="card" style="padding:10px 12px;background:#f8fafc">
              <div><b>Preview (${esc(prev.target_section)}):</b> Eligible: <b>${prev.eligible_count}</b> · Section Capacity: <b>${prev.currently_enrolled}/${prev.section_capacity}</b></div>
              ${prev.capacity_warning ? `<div style="color:#b45309;font-weight:700;margin-top:4px">${esc(prev.capacity_warning)}</div>` : ''}
              <ul style="margin:6px 0 0;padding-left:18px">${(prev.items || []).slice(0, 12).map(it => `<li>${esc(it.student_uid)} ${esc(it.full_name)}: ${it.eligible ? `Eligible → Roll ${esc(it.proposed_roll)}` : `Skipped (${esc(it.reason)})`}</li>`).join('')}</ul>
            </div>
          `;
        } catch (ex) { toast(ex.message, 'error'); }
      };
      $('#prm-go', stage).onclick = async () => {
        const ids = $$('.prm-chk:checked', stage).map(c => Number(c.value));
        if (!ids.length) { toast('Select at least one student.', 'warn'); return; }
        const ok = await confirmBox('Confirm Student Promotion?', `Process ${ids.length} student(s) with outcome ${$('#prm-out', stage).value}?`, 'Execute', 'check');
        if (!ok) return;
        try {
          const out = await api('POST', '/api/erp/students/promote', {
            student_ids: ids,
            source_session_id: filterSessId ? Number(filterSessId) : null,
            target_session_id: Number($('#prm-tsess', stage).value),
            target_section_id: Number($('#prm-tsec', stage).value),
            outcome: $('#prm-out', stage).value,
            remarks: $('#prm-rem', stage).value.trim(),
          });
          toast(`Processed ${out.promoted_count} student(s) (skipped ${out.skipped_count}).`, 'success');
          window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Promotion Completed', message: `${out.promoted_count} record(s) processed` });
          await refreshDashboardShell();
          await renderEnrolmentTab();
        } catch (ex) { toast(ex.message, 'error'); }
      };
    }

    async function renderCertificatesTab() {
      let cSearch = '';
      let cTypeFilter = '';
      const loadCerts = async () => {
        const qs = new URLSearchParams();
        if (cTypeFilter) qs.set('cert_type', cTypeFilter);
        if (cSearch) qs.set('search', cSearch);
        const [certRes, legRes, actStuRes] = await Promise.all([
          api('GET', `/api/erp/certificates?${qs.toString()}`),
          api('GET', `/api/erp/students/tc-register${cSearch ? `?search=${encodeURIComponent(cSearch)}` : ''}`),
          api('GET', `/api/erp/students?status=ACTIVE&page=1&page_size=50${cSearch ? `&q=${encodeURIComponent(cSearch)}` : ''}`),
        ]);
        const reqs = certRes.items || [];
        const assets = certRes.authority_assets || [];
        const tcLegacy = legRes.items || [];
        const activeStus = actStuRes.items || [];

        stage.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <select id="cert-type-f" class="input" style="width:auto"><option value="">All Certificate Types</option><option value="TC" ${cTypeFilter === 'TC' ? 'selected' : ''}>Transfer Certificate (TC)</option><option value="CHARACTER" ${cTypeFilter === 'CHARACTER' ? 'selected' : ''}>Character Certificate</option></select>
              <input id="cert-q" class="input" style="width:190px" value="${esc(cSearch)}" placeholder="Search UID, Name, Serial…">
              <button type="button" class="btn btn-primary btn-sm" id="cert-search-go">${ic('search')} Filter</button>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm" id="cert-asset-btn">${ic('upload')} Authority Seal / Sign</button>` : ''}
              ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="cert-apply-btn">${ic('plus')} New TC / Character App</button>` : ''}
            </div>
          </div>

          <div class="card" style="padding:12px;margin-bottom:14px">
            <h3 style="margin:0 0 8px;font-size:15px">TC &amp; Character Approval Pipeline (${reqs.length})</h3>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Type / Serial</th><th>Student</th><th>App / Leaving Date</th><th>Lang</th><th>Status</th><th>Workflow Actions</th></tr></thead>
              <tbody>
                ${reqs.map(r => `
                  <tr>
                    <td><span class="badge indigo">${esc(r.cert_type)}</span> <code>${esc(r.serial_no || `#APP-${r.id}`)}</code></td>
                    <td><strong>${esc(r.full_name)}</strong><div class="muted" style="font-size:11px">${esc(r.student_uid)} · ${esc(r.last_class || '')}</div></td>
                    <td>${esc(r.application_date || '—')} / ${esc(r.leaving_date || '—')}<div class="muted" style="font-size:11px">${esc(r.reason || '')}</div></td>
                    <td><span class="badge">${esc(r.language)}</span></td>
                    <td><span class="badge ${r.status === 'ISSUED' ? 'green' : r.status === 'APPROVED' ? 'indigo' : (r.status === 'REJECTED' || r.status === 'CANCELLED') ? 'red' : 'amber'}">${esc(r.status)}</span></td>
                    <td>
                      <div style="display:flex;gap:4px;flex-wrap:wrap">
                        ${canWrite && r.status === 'SUBMITTED' ? `<button type="button" class="btn btn-ghost btn-sm cert-tr" data-id="${r.id}" data-act="VERIFY">Verify</button>` : ''}
                        ${canWrite && (r.status === 'SUBMITTED' || r.status === 'VERIFIED') ? `<button type="button" class="btn btn-ghost btn-sm cert-tr" data-id="${r.id}" data-act="SUBMIT_APPROVAL">Send to Principal</button>` : ''}
                        ${isPrincipal && ['SUBMITTED', 'VERIFIED', 'PENDING_APPROVAL'].includes(r.status) ? `<button type="button" class="btn btn-primary btn-sm cert-tr" data-id="${r.id}" data-act="APPROVE">Approve</button><button type="button" class="btn btn-danger btn-sm cert-tr" data-id="${r.id}" data-act="REJECT">Reject</button>` : ''}
                        ${canWrite && r.status === 'APPROVED' ? `<button type="button" class="btn btn-primary btn-sm cert-tr" data-id="${r.id}" data-act="ISSUE">Issue Serial</button>` : ''}
                        ${r.status === 'ISSUED' ? `<button type="button" class="btn btn-primary btn-sm cert-print-prev" data-id="${r.id}">${ic('printer')} A4 Bilingual</button><button type="button" class="btn btn-ghost btn-sm cert-dl-pdf" data-id="${r.id}" data-sn="${esc(r.serial_no)}">${ic('download')} PDF</button>` : ''}
                        ${isPrincipal && r.status === 'ISSUED' ? `<button type="button" class="btn btn-danger btn-sm cert-tr" data-id="${r.id}" data-act="CANCEL">Cancel</button>` : ''}
                      </div>
                    </td>
                  </tr>
                `).join('') || '<tr><td colspan="6" class="muted">No TC or Character applications submitted yet. Click "New TC / Character App" to start the approval workflow.</td></tr>'}
              </tbody>
            </table></div>
            ${assets.length ? `<div class="muted" style="font-size:11.5px;margin-top:6px">Configured Institutional Assets: ${assets.map(a => `${a.asset_kind}: ${a.original_name}`).join(' · ')}</div>` : ''}
          </div>

          <div class="card" style="padding:12px">
            <h4 style="margin:0 0 8px">Issued TC Register (${tcLegacy.length})</h4>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>TC No</th><th>Student UID</th><th>Name</th><th>Last Class</th><th>TC Date</th><th style="text-align:right">Quick PDF</th></tr></thead>
              <tbody>
                ${tcLegacy.map(r => `
                  <tr>
                    <td><code>${esc(r.tc_number || '—')}</code></td><td><code>${esc(r.student_uid)}</code></td>
                    <td><strong>${esc(r.full_name)}</strong></td><td>${esc(r.last_class || '—')}</td><td>${esc(r.tc_date || '—')}</td>
                    <td style="text-align:right;white-space:nowrap">
                      ${r.tc_number ? `<button type="button" class="btn btn-ghost btn-sm leg-pdf" data-id="${r.id}" data-type="TC" data-uid="${esc(r.student_uid)}">TC PDF</button>` : ''}
                      <button type="button" class="btn btn-ghost btn-sm leg-pdf" data-id="${r.id}" data-type="CHARACTER" data-uid="${esc(r.student_uid)}">Char PDF</button>
                    </td>
                  </tr>
                `).join('') || '<tr><td colspan="6" class="muted">No legacy TCs on record.</td></tr>'}
              </tbody>
            </table></div>
          </div>
        `;
        window.hydrateIcons(stage);
        $('#cert-search-go', stage).onclick = () => { cTypeFilter = $('#cert-type-f', stage).value; cSearch = $('#cert-q', stage).value.trim(); loadCerts(); };

        const applyBtn = $('#cert-apply-btn', stage);
        if (applyBtn) {
          applyBtn.onclick = () => {
            modal({
              title: 'Submit TC / Character Certificate Application',
              icon: 'clipboard',
              body: `
                <div class="erp-form-grid">
                  <div class="fg"><label>Student <span class="req">*</span></label><select id="ca-stu">${activeStus.map(s => `<option value="${s.student_id}">${esc(s.student_uid)} · ${esc(s.full_name)} (${esc(s.section_label)})</option>`).join('')}</select></div>
                  <div class="grid g-2" style="gap:8px">
                    <div class="fg"><label>Certificate Type</label><select id="ca-type"><option value="TC">Transfer Certificate (TC)</option><option value="CHARACTER">Character Certificate</option></select></div>
                    <div class="fg"><label>Format / Language</label><select id="ca-lang"><option value="BILINGUAL">Bilingual (English &amp; Assamese)</option><option value="EN">English</option><option value="AS">Assamese (অসমীয়া)</option></select></div>
                  </div>
                  <div class="grid g-2" style="gap:8px">
                    <div class="fg"><label>Date of Leaving</label><input id="ca-ldate" type="date" value="${new Date().toISOString().slice(0, 10)}"></div>
                    <div class="fg"><label>Last Exam Passed</label><input id="ca-exam" placeholder="e.g. Annual Class IX"></div>
                  </div>
                  <div class="fg"><label>Reason / Purpose <span class="req">*</span></label><input id="ca-reason" placeholder="e.g. Guardian transfer / Higher studies"></div>
                  <div class="fg"><label>Conduct &amp; Character Remarks</label><input id="ca-cond" value="Good moral character and regular institutional conduct."></div>
                  <label style="font-size:12.5px;display:inline-flex;gap:6px;align-items:center"><input type="checkbox" id="ca-fee" checked> Fee &amp; Library Dues Cleared</label>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                  <button type="button" class="btn btn-ghost" id="ca-cancel">Cancel</button>
                  <button type="button" class="btn btn-primary" id="ca-go">Submit Application</button>
                </div>
              `,
              onOpen: (f2, c2) => {
                $('#ca-cancel', f2).onclick = () => c2();
                $('#ca-go', f2).onclick = async () => {
                  const sid = $('#ca-stu', f2).value;
                  if (!sid) { toast('No active student available.', 'warn'); return; }
                  try {
                    await api('POST', `/api/erp/students/${sid}/certificates/apply`, {
                      cert_type: $('#ca-type', f2).value,
                      language: $('#ca-lang', f2).value,
                      leaving_date: $('#ca-ldate', f2).value,
                      last_exam_passed: $('#ca-exam', f2).value.trim(),
                      reason: $('#ca-reason', f2).value.trim(),
                      conduct_remarks: $('#ca-cond', f2).value.trim(),
                      fee_cleared: $('#ca-fee', f2).checked,
                    });
                    c2();
                    toast('Certificate application submitted.', 'success');
                    await refreshDashboardShell();
                    await loadCerts();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }

        const assetBtn = $('#cert-asset-btn', stage);
        if (assetBtn) {
          assetBtn.onclick = () => {
            modal({
              title: 'Upload Official Institutional Seal or Principal Signature',
              icon: 'shield',
              size: 'sm',
              body: `
                <div class="erp-form-grid">
                  <div class="fg"><label>Asset Kind</label><select id="as-kind"><option value="SEAL">Official School Seal</option><option value="SIGNATURE">Authorized Principal Signature</option></select></div>
                  <div class="fg"><label>PNG / JPG Image <span class="req">*</span></label><input id="as-file" type="file" accept=".png,.jpg,.jpeg"></div>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
                  <button type="button" class="btn btn-ghost" id="as-cancel">Cancel</button>
                  <button type="button" class="btn btn-primary" id="as-go">Upload Asset</button>
                </div>
              `,
              onOpen: (f2, c2) => {
                $('#as-cancel', f2).onclick = () => c2();
                $('#as-go', f2).onclick = async () => {
                  const file = $('#as-file', f2).files[0];
                  if (!file) { toast('Choose PNG or JPG file first.', 'warn'); return; }
                  try {
                    const b64 = await readFileBase64(file);
                    await api('POST', '/api/erp/certificates/authority-asset', { asset_kind: $('#as-kind', f2).value, filename: file.name, content_base64: b64 });
                    c2();
                    toast('Institutional asset uploaded securely.', 'success');
                    await loadCerts();
                  } catch (ex) { toast(ex.message, 'error'); }
                };
              },
            });
          };
        }

        $$('.cert-tr', stage).forEach(b => {
          b.onclick = async () => {
            const act = b.dataset.act;
            let remarks = '';
            if (act === 'REJECT' || act === 'CANCEL') {
              remarks = window.prompt(`Enter mandatory reason to ${act.toLowerCase()} certificate (min 3 chars):`) || '';
              if (remarks.trim().length < 3) {
                toast('Reason must be at least 3 characters.', 'warn');
                return;
              }
            }
            try {
              await api('POST', `/api/erp/certificates/${b.dataset.id}/transition`, { action: act, remarks: remarks.trim() });
              toast(`Certificate updated: ${act}.`, 'success');
              window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Certificate Workflow', message: act });
              await refreshDashboardShell();
              await loadCerts();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });

        $$('.cert-dl-pdf', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/certificates/${b.dataset.id}/pdf`, e.currentTarget, `${b.dataset.sn || 'Certificate'}.pdf`);
        });
        $$('.leg-pdf', stage).forEach(b => {
          b.onclick = e => download(`/api/erp/students/${b.dataset.id}/certificate-pdf?type=${encodeURIComponent(b.dataset.type)}`, e.currentTarget, `${b.dataset.type}_${b.dataset.uid}.pdf`);
        });
        $$('.cert-print-prev', stage).forEach(b => {
          b.onclick = async () => {
            try {
              const pd = await api('GET', `/api/erp/certificates/${b.dataset.id}/print-data`);
              const c = pd.certificate;
              const s = pd.student;
              const g = pd.guardian || {};
              modal({
                title: `Bilingual A4 Print Preview · ${c.serial_no}`,
                icon: 'printer',
                body: `
                  <div class="cert-a4-sheet">
                    <div style="text-align:center;border-bottom:2px solid #1e3a8a;padding-bottom:8px;margin-bottom:12px">
                      <div style="font-size:16px;font-weight:800;color:#1e3a8a">${esc(pd.school.name_en)}</div>
                      <div style="font-size:14px;font-weight:700;color:#312e81">${esc(pd.school.name_as)}</div>
                      <div style="font-size:11.5px;color:#475569">${esc(pd.school.location)}</div>
                      <div style="font-size:14px;font-weight:800;margin-top:6px;text-decoration:underline">${c.cert_type === 'CHARACTER' ? 'CHARACTER & BONAFIDE CERTIFICATE / চৰিত্ৰ প্ৰমাণ পত্ৰ' : 'TRANSFER CERTIFICATE / স্থানান্তৰ প্ৰমাণ পত্ৰ'}</div>
                    </div>
                    <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:10px">
                      <span><b>Serial No:</b> ${esc(c.serial_no)}</span>
                      <span><b>Adm No:</b> ${esc(s.registration_no || '—')}</span>
                      <span><b>Date:</b> ${esc(c.issue_date)}</span>
                    </div>
                    <p style="font-size:13px">Certified that <b>${esc(s.full_name)}</b>${s.full_name_as ? ` (${esc(s.full_name_as)})` : ''}, Daughter/Ward of <b>${esc(s.father_name || g.full_name || '—')}</b> (Student ID: <b>${esc(s.student_uid)}</b>, DOB: <b>${esc(s.dob || '—')}</b>), was admitted on <b>${esc(s.admission_date || '—')}</b> and studied in <b>${esc(c.last_class || '—')}</b>.</p>
                    <p style="font-size:13px"><b>অসমীয়া বাৰ্তা:</b> প্ৰমাণ কৰা হ’ল যে <b>${esc(s.full_name_as || s.full_name)}</b> বিদ্যালয়ৰ এজন নিয়মিত ছাত্ৰী আছিল আৰু তেওঁৰ চৰিত্ৰ উত্তম।</p>
                    <p style="font-size:12.5px"><b>Conduct &amp; Reason:</b> ${esc(c.conduct_remarks)} · ${esc(c.reason)}</p>
                    <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:24px;font-size:12px">
                      <div><div>Verify Code: <code>${esc(c.verification_code)}</code></div><div class="muted">Prepared / Verified by ${esc(c.verified_by || 'Office')}</div></div>
                      <div style="text-align:right">
                        ${c.signature_doc_id ? `<img src="/api/erp/certificates/authority-asset/${c.signature_doc_id}" alt="Authorised Signature" style="max-height:42px;display:block;margin-left:auto">` : ''}
                        <div style="border-top:1px solid #0f172a;padding-top:4px;margin-top:6px">Principal / Head of Institution (${esc(c.approved_by || 'Approved')})</div>
                      </div>
                    </div>
                  </div>
                  <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
                    <button type="button" class="btn btn-primary btn-sm" id="cp-print">Print A4</button>
                  </div>
                `,
                onOpen: f2 => { $('#cp-print', f2).onclick = () => window.print(); },
              });
            } catch (ex) { toast(ex.message, 'error'); }
          };
        });
      };
      await loadCerts();
    }

    async function renderAttendanceTab() {
      const ad = await api('GET', `/api/erp/students/attendance-dashboard${filterSessId ? `?session_id=${encodeURIComponent(filterSessId)}` : ''}`);
      const sm = ad.summary || {};
      const cc = ad.class_comparison || [];
      const low = ad.low_attendance || [];
      const ab = ad.absentees || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
          <div>
            <h3 style="margin:0;font-size:15px">Student Attendance Analytics &amp; Profile Integration</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Live sync with Class/Section Attendance Register · Latest date: ${esc(ad.latest_date || 'No marks yet')}</p>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="att-open-reg">${ic('check')} Open Daily Attendance Register →</button>
        </div>

        <div class="grid g-4" style="gap:10px;margin-bottom:12px">
          <div class="card" style="padding:10px 12px"><div class="muted" style="font-size:11.5px">Working Days</div><strong style="font-size:18px">${sm.working_days || 0}</strong></div>
          <div class="card" style="padding:10px 12px"><div class="muted" style="font-size:11.5px">Marked Entries</div><strong style="font-size:18px">${sm.marked_entries || 0}</strong></div>
          <div class="card" style="padding:10px 12px"><div class="muted" style="font-size:11.5px">Present / Absent</div><strong style="font-size:18px;color:#16a34a">${sm.present || 0} <span style="color:#dc2626">/ ${sm.absent || 0}</span></strong></div>
          <div class="card" style="padding:10px 12px"><div class="muted" style="font-size:11.5px">Cumulative Rate</div><strong style="font-size:18px;color:#4f46e5">${sm.overall_pct !== null && sm.overall_pct !== undefined ? `${sm.overall_pct}%` : '—'}</strong></div>
        </div>

        <div class="grid g-2" style="gap:12px;margin-bottom:12px">
          <div class="card" style="padding:12px">
            <h4 style="margin:0 0 8px">Class-wise Attendance Comparison</h4>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Class</th><th>Marked</th><th>Present</th><th>Rate %</th></tr></thead>
              <tbody>${cc.map(c => `<tr><td><b>${esc(c.class_name)}</b></td><td>${c.marked}</td><td>${c.present}</td><td><b>${c.pct}%</b></td></tr>`).join('') || '<tr><td colspan="4" class="muted">No attendance records marked yet.</td></tr>'}</tbody>
            </table></div>
          </div>

          <div class="card" style="padding:12px">
            <h4 style="margin:0 0 8px">Low Attendance Alerts (&lt;75%) (${low.length})</h4>
            <div class="table-wrap"><table class="tbl">
              <thead><tr><th>Student</th><th>Class</th><th>Rate %</th><th style="text-align:right">Report</th></tr></thead>
              <tbody>
                ${low.map(l => `<tr><td><b>${esc(l.full_name)}</b><div class="muted" style="font-size:11px">${esc(l.student_uid)}</div></td><td>${esc(l.section_label)}</td><td><span class="badge red">${l.pct}%</span></td><td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm att-stu-pdf" data-id="${l.student_id}" data-uid="${esc(l.student_uid)}">PDF</button></td></tr>`).join('') || '<tr><td colspan="4" class="muted">No students below 75% attendance.</td></tr>'}
              </tbody>
            </table></div>
          </div>
        </div>

        <div class="card" style="padding:12px">
          <h4 style="margin:0 0 8px">Latest Date Absentees &amp; Leave List (${esc(ad.latest_date || '—')})</h4>
          <div class="table-wrap"><table class="tbl">
            <thead><tr><th>Student ID</th><th>Name</th><th>Class &amp; Roll</th><th>Status</th><th>Remarks</th></tr></thead>
            <tbody>${ab.map(a => `<tr><td><code>${esc(a.student_uid)}</code></td><td><b>${esc(a.full_name)}</b></td><td>${esc(a.section_label)} · Roll ${esc(a.roll_no)}</td><td><span class="badge amber">${esc(a.status)}</span></td><td>${esc(a.remarks || '—')}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">No absentees on the latest marked date.</td></tr>'}</tbody>
          </table></div>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#att-open-reg', stage).onclick = () => { window.location.hash = '#/erp-attendance'; };
      $$('.att-stu-pdf', stage).forEach(b => {
        b.onclick = e => download(`/api/erp/students/${b.dataset.id}/attendance-pdf`, e.currentTarget, `Attendance_${b.dataset.uid}.pdf`);
      });
    }

    async function renderReportsTab() {
      const catRes = await api('GET', '/api/erp/students/reports/catalog');
      const catalog = catRes.catalog || [];
      const colOpts = catRes.custom_columns || [];
      let selType = catalog[0]?.key || 'master_register';
      let lastReport = null;

      stage.innerHTML = `
        <div class="card" style="padding:14px;margin-bottom:12px">
          <h3 style="margin:0 0 8px;font-size:15px">Student Reports Center (24 Institutional Reports &amp; Custom Builder)</h3>
          <div class="grid g-4" style="gap:8px;margin-bottom:10px">
            <div class="fg full"><label>Select Report (1–24)</label>
              <select id="rep-type">${catalog.map(r => `<option value="${esc(r.key)}">${esc(r.title)} — ${esc(r.desc)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Academic Session</label><select id="rep-sess"><option value="">Active / All</option>${sessions.map(s => `<option value="${s.id}" ${String(s.id) === filterSessId ? 'selected' : ''}>${esc(s.session_name)}</option>`).join('')}</select></div>
            <div class="fg"><label>Class</label><select id="rep-cls"><option value="">All Classes</option>${classes.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select></div>
            <div class="fg"><label>Section</label><select id="rep-sec"><option value="">All Sections</option>${sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select></div>
            <div class="fg"><label>Gender / Status</label><div style="display:flex;gap:6px"><select id="rep-gen"><option value="">All</option><option value="Female">Female</option><option value="Male">Male</option></select><select id="rep-st"><option value="">Any Status</option><option>ACTIVE</option><option>PROMOTED</option><option>TRANSFERRED</option><option>WITHDRAWN</option></select></div></div>
          </div>
          <div id="rep-custom-box" style="display:none;margin-bottom:10px;padding:10px;background:#f8fafc;border-radius:10px">
            <strong style="font-size:12.5px">Select Custom Columns:</strong>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:6px;font-size:12px">
              ${colOpts.map(([k, lbl], idx) => `<label style="display:inline-flex;gap:4px;align-items:center"><input type="checkbox" class="rep-ccol" value="${esc(k)}" ${idx < 8 ? 'checked' : ''}> ${esc(lbl)}</label>`).join('')}
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-primary btn-sm" id="rep-gen-btn">${ic('search')} Generate Preview</button>
            <button type="button" class="btn btn-ghost btn-sm rep-exp-btn" data-fmt="xlsx">${ic('download')} Export Excel (.xlsx)</button>
            <button type="button" class="btn btn-ghost btn-sm rep-exp-btn" data-fmt="csv">${ic('download')} Export CSV (.csv)</button>
            <button type="button" class="btn btn-ghost btn-sm rep-exp-btn" data-fmt="pdf">${ic('printer')} Print / PDF (.pdf)</button>
          </div>
        </div>
        <div id="rep-preview-wrap"></div>
      `;
      window.hydrateIcons(stage);

      const getPayload = () => ({
        report_type: $('#rep-type', stage).value,
        session_id: $('#rep-sess', stage).value || null,
        class_id: $('#rep-cls', stage).value || null,
        section_id: $('#rep-sec', stage).value || null,
        gender: $('#rep-gen', stage).value || '',
        status: $('#rep-st', stage).value || '',
        columns: $$('.rep-ccol:checked', stage).map(c => c.value),
      });

      const runPreview = async () => {
        try {
          lastReport = await api('POST', '/api/erp/students/reports/generate', getPayload());
          $('#rep-preview-wrap', stage).innerHTML = `
            <div class="card" style="padding:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px">
                <div><strong>${esc(lastReport.title)}</strong> · <span class="muted">${esc(lastReport.session_name)}</span></div>
                <span class="badge indigo">${lastReport.total_rows} Record(s) · Prepared by ${esc(lastReport.prepared_by)}</span>
              </div>
              <div class="table-wrap" style="max-height:420px;overflow:auto"><table class="tbl">
                <thead><tr>${lastReport.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                <tbody>${lastReport.rows.slice(0, 150).map(r => `<tr>${r.map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${Math.max(1, lastReport.columns.length)}" class="muted">No records match these filters.</td></tr>`}</tbody>
              </table></div>
            </div>
          `;
        } catch (ex) { toast(ex.message, 'error'); }
      };

      $('#rep-type', stage).onchange = () => {
        selType = $('#rep-type', stage).value;
        $('#rep-custom-box', stage).style.display = selType === 'custom_report' ? 'block' : 'none';
        runPreview();
      };
      $('#rep-gen-btn', stage).onclick = runPreview;
      $$('.rep-exp-btn', stage).forEach(b => {
        b.onclick = e => {
          const p = getPayload();
          const eq = new URLSearchParams({ report_type: p.report_type, format: b.dataset.fmt });
          if (p.session_id) eq.set('session_id', p.session_id);
          if (p.class_id) eq.set('class_id', p.class_id);
          if (p.section_id) eq.set('section_id', p.section_id);
          if (p.gender) eq.set('gender', p.gender);
          if (p.status) eq.set('status', p.status);
          if (p.columns.length) eq.set('columns', p.columns.join(','));
          download(`/api/erp/students/reports/export?${eq.toString()}`, e.currentTarget, `${p.report_type}.${b.dataset.fmt}`);
        };
      });
      await runPreview();
    }

    async function renderTab() {
      $$('#stu-tabs .erp-tab', el).forEach(b => {
        const isAct = b.dataset.tab === activeTab;
        b.classList.toggle('active', isAct);
        b.setAttribute('aria-selected', String(isAct));
      });
      $$('.stu-act-card', el).forEach(c => c.classList.toggle('active', c.dataset.act === activeTab));
      stage.innerHTML = B.ui?.skeletonCards(4) || '<div class="skeleton" style="height:220px"></div>';
      try {
        if (!dashData) await refreshDashboardShell();
        if (activeTab === 'hub') renderHubStage();
        else if (activeTab === 'master') await renderMasterTab();
        else if (activeTab === 'enrolment') await renderEnrolmentTab();
        else if (activeTab === 'certificates') await renderCertificatesTab();
        else if (activeTab === 'attendance') await renderAttendanceTab();
        else if (activeTab === 'reports') await renderReportsTab();
      } catch (ex) {
        setOwlMood('error', ex.message);
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Unable to load section</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    $$('#stu-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });
    await refreshDashboardShell();
    await renderTab();
  }

  window.renderErpStudentsPage = renderErpStudentsPage;
})();
