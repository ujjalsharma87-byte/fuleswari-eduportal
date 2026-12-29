/* Fuleswari EduPortal – Complete Approval-Gated Registration, Status Tracker & Admin Management UI */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const ic = (n, c) => window.icon(n, c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  async function reqJson(method, url, body = null) {
    const res = await fetch(url, {
      method,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
      body: body !== null ? JSON.stringify(body) : undefined,
    });
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text }; }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  let regInitDone = false;
  let selectedRegRole = 'teacher';
  let shikshaState = {
    connected: false,
    status: 'NOT_CONFIGURED',
    mode: 'ADMIN_VERIFICATION_FALLBACK',
    missing_requirements: [],
    verifiedRecord: null,
  };

  function renderShikshaStatusUi(msgText = '', tone = 'warn') {
    const badge = $('#reg-shiksha-status-badge');
    const msgEl = $('#reg-shiksha-msg');
    const lockTxt = $('#reg-emp-lock-text');
    const empInp = $('#reg-f-employee-id');
    const isTeacher = selectedRegRole === 'teacher';

    if (shikshaState.verifiedRecord && isTeacher) {
      if (badge) {
        badge.className = 'badge green';
        badge.textContent = 'Shiksha Portal Verified';
      }
      if (lockTxt) lockTxt.textContent = 'Shiksha Verified';
      if (empInp) {
        empInp.value = shikshaState.verifiedRecord.employee_id || '';
        empInp.readOnly = true;
        empInp.setAttribute('aria-readonly', 'true');
      }
    } else if (isTeacher) {
      if (badge) {
        badge.className = shikshaState.connected ? 'badge blue' : 'badge amber';
        badge.textContent = shikshaState.connected
          ? 'Shiksha API Ready · Verification Pending'
          : 'Not Connected · Pending Admin Verification';
      }
      if (lockTxt) lockTxt.textContent = 'Read-only';
      if (empInp) {
        empInp.value = '';
        empInp.readOnly = true;
        empInp.setAttribute('aria-readonly', 'true');
        empInp.placeholder = shikshaState.connected
          ? 'Auto-populated via Shiksha'
          : 'Pending Admin Verification';
      }
    }

    if (msgEl) {
      if (msgText) {
        msgEl.className = `reg-shiksha-msg ${tone}`;
        msgEl.innerHTML = msgText;
        msgEl.classList.remove('hidden');
      } else {
        msgEl.classList.add('hidden');
      }
    }
  }

  async function loadShikshaStatus() {
    const badge = $('#reg-shiksha-status-badge');
    if (badge) { badge.className = 'badge amber'; badge.textContent = 'Checking Connector…'; }
    try {
      const res = await reqJson('GET', '/api/registration/shiksha/status');
      shikshaState.connected = Boolean(res.connected);
      shikshaState.status = res.status || 'NOT_CONFIGURED';
      shikshaState.mode = res.mode || 'ADMIN_VERIFICATION_FALLBACK';
      shikshaState.missing_requirements = Array.isArray(res.missing_requirements) ? res.missing_requirements : [];
      if (!shikshaState.connected) {
        const missingHtml = shikshaState.missing_requirements.length
          ? `<div style="margin-top:4px;font-size:11.5px"><strong>Missing integration requirement:</strong> ${esc(shikshaState.missing_requirements.join('; '))}</div>`
          : '';
        renderShikshaStatusUi(
          `<strong>Authorised Administrator Fallback Active:</strong> ${esc(res.message || 'Official Shiksha Portal API is not connected.')}${missingHtml}`,
          'warn'
        );
      } else {
        renderShikshaStatusUi(
          `<strong>Connected (${esc(res.provider_name || 'Shiksha Portal')}):</strong> Enter your Full Name and Date of Birth / Mobile above, then click <em>Retrieve Employee ID from Shiksha Portal</em>.`,
          'ok'
        );
      }
    } catch (ex) {
      shikshaState.connected = false;
      shikshaState.status = 'UNAVAILABLE';
      renderShikshaStatusUi(`Unable to check Shiksha Portal integration status (${esc(ex.message)}). Employee ID remains pending Administrator verification.`, 'warn');
    }
  }

  function updateProgressSteps(stepNum) {
    $$('#reg-progress .reg-step').forEach((el, idx) => {
      const n = idx + 1;
      el.classList.toggle('active', n === stepNum);
      el.classList.toggle('done', n < stepNum);
    });
  }

  function syncRoleSpecificFields() {
    const view = $('#registration-view');
    if (!view) return;
    $$('.reg-role-card', view).forEach(card => {
      const act = card.dataset.regRole === selectedRegRole;
      card.classList.toggle('selected', act);
      card.setAttribute('aria-pressed', String(act));
    });
    const invWrap = $('#reg-principal-wrap');
    const offNote = $('#reg-office-note');
    const tchNote = $('#reg-teacher-note');
    const deptReq = $('#reg-dept-req');
    const deptInput = $('#reg-dept-subject');
    const shikshaBox = $('#reg-shiksha-box');
    const empInput = $('#reg-f-employee-id');
    const empReq = $('#reg-emp-req');
    const lockTxt = $('#reg-emp-lock-text');
    const empHint = $('#reg-emp-hint');
    const isTeacher = selectedRegRole === 'teacher';

    if (invWrap) invWrap.classList.toggle('hidden', selectedRegRole !== 'principal');
    if (offNote) offNote.classList.toggle('hidden', selectedRegRole !== 'office');
    if (tchNote) tchNote.classList.toggle('hidden', !isTeacher);
    if (deptReq) deptReq.classList.toggle('hidden', !isTeacher);
    if (deptInput) deptInput.required = isTeacher;
    if (shikshaBox) shikshaBox.classList.toggle('hidden', !isTeacher);
    if (empReq) empReq.classList.toggle('hidden', isTeacher);
    if (empInput) {
      empInput.readOnly = isTeacher;
      empInput.required = !isTeacher;
      empInput.setAttribute('aria-readonly', String(isTeacher));
      if (!isTeacher) {
        if (lockTxt) lockTxt.textContent = 'Staff Code';
        empInput.placeholder = 'e.g. EMP-0001';
        if (empHint) empHint.textContent = 'Enter your official school staff code (e.g. EMP-0001).';
      } else {
        if (empHint) empHint.textContent = 'Read-only for teachers: auto-populated when Shiksha Portal API is connected, or kept Pending Administrator Verification.';
        renderShikshaStatusUi($('#reg-shiksha-msg')?.classList.contains('hidden') ? '' : $('#reg-shiksha-msg')?.innerHTML || '', $('#reg-shiksha-msg')?.classList.contains('ok') ? 'ok' : $('#reg-shiksha-msg')?.classList.contains('err') ? 'err' : 'warn');
      }
    }
    if (window.EduPortalIcons3D) {
      $$('[data-reg-art]', view).forEach(el => {
        if (!el.dataset.artHydrated) {
          el.innerHTML = window.EduPortalIcons3D.getSvg(el.dataset.regArt || 'office');
          el.dataset.artHydrated = '1';
        }
      });
    }
  }

  function switchRegTab(tabName) {
    const isStatus = tabName === 'status';
    $$('#reg-mode-tabs button').forEach(b => {
      const act = b.dataset.rmode === tabName;
      b.classList.toggle('active', act);
      b.setAttribute('aria-selected', String(act));
    });
    $('#reg-form-panel')?.classList.toggle('hidden', isStatus);
    $('#reg-status-panel')?.classList.toggle('hidden', !isStatus);
    if (!isStatus) {
      $('#reg-confirm-panel')?.classList.add('hidden');
      $('#reg-main-form')?.classList.remove('hidden');
    }
  }

  function bindRegEventsOnce() {
    if (regInitDone) return;
    regInitDone = true;

    $('#reg-back-login-btn')?.addEventListener('click', () => closeRegistration());
    $('#reg-cancel-btn')?.addEventListener('click', () => closeRegistration());
    $('#reg-confirm-login-btn')?.addEventListener('click', () => closeRegistration());
    $('#reg-confirm-status-btn')?.addEventListener('click', () => {
      const rid = $('#reg-confirm-id')?.textContent.trim() || '';
      switchRegTab('status');
      if ($('#reg-st-id')) $('#reg-st-id').value = rid;
      $('#reg-st-contact')?.focus();
    });

    $('#reg-mode-tabs')?.addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      switchRegTab(b.dataset.rmode);
    });

    $('#reg-role-cards')?.addEventListener('click', e => {
      const card = e.target.closest('.reg-role-card');
      if (!card) return;
      selectedRegRole = card.dataset.regRole || 'teacher';
      syncRoleSpecificFields();
      updateProgressSteps(3);
    });

    const togglePwVis = (inputId, btnId) => {
      const inp = $(inputId);
      const btn = $(btnId);
      if (!inp || !btn) return;
      btn.addEventListener('click', () => {
        const show = inp.type === 'password';
        inp.type = show ? 'text' : 'password';
        btn.innerHTML = ic(show ? 'eyeoff' : 'eye');
        btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      });
    };
    togglePwVis('#reg-f-pw', '#reg-f-pw-toggle');
    togglePwVis('#reg-f-cpw', '#reg-f-cpw-toggle');

    $('#reg-f-pw')?.addEventListener('input', e => {
      const pw = e.target.value || '';
      const hasVal = pw.length > 0;
      const checks = {
        len: pw.length >= 8,
        alpha: /[A-Za-z]/.test(pw),
        num: /[0-9]/.test(pw),
        spec: /[^A-Za-z0-9\s]/.test(pw),
        nospace: hasVal && !/\s/.test(pw),
      };
      const labels = { len: '8+ chars', alpha: 'Letters', num: 'Numbers', spec: 'Special', nospace: 'No spaces' };
      $$('#reg-f-pw-guide .pw-rule').forEach(el => {
        const k = el.dataset.rule;
        const ok = checks[k];
        el.classList.toggle('ok', hasVal && ok);
        el.classList.toggle('bad', hasVal && !ok);
        el.textContent = `${hasVal ? (ok ? '✓' : '✕') : '●'} ${labels[k]}`;
      });
    });

    $('#reg-main-form')?.addEventListener('focusin', e => {
      const sec = e.target.closest('[data-reg-step]');
      if (sec) updateProgressSteps(Number(sec.dataset.regStep) || 1);
    });

    $('#reg-shiksha-fetch-btn')?.addEventListener('click', async () => {
      const form = $('#reg-main-form');
      if (!form) return;
      const btn = $('#reg-shiksha-fetch-btn');
      const badge = $('#reg-shiksha-status-badge');
      const fd = Object.fromEntries(new FormData(form));
      const full_name = String(fd.full_name || '').trim();
      const dob = String(fd.dob || '').trim();
      const mobile = String(fd.mobile || '').trim();
      const reference_code = String(fd.shiksha_reference || '').trim();

      if (!full_name || full_name.length < 2) {
        renderShikshaStatusUi('Enter your <strong>Full Name</strong> in Section A before retrieving your Employee ID from Shiksha Portal.', 'err');
        form.querySelector('input[name="full_name"]')?.focus();
        return;
      }
      if (!dob && !mobile && !reference_code) {
        renderShikshaStatusUi('Enter your <strong>Date of Birth</strong>, registered <strong>Mobile Number</strong>, or an optional verification reference to query Shiksha Portal.', 'err');
        form.querySelector('input[name="mobile"]')?.focus();
        return;
      }

      if (btn) { btn.classList.add('loading'); btn.disabled = true; }
      if (badge) { badge.className = 'badge blue'; badge.textContent = 'Retrieving from Shiksha Portal…'; }
      try {
        const res = await reqJson('POST', '/api/registration/shiksha/lookup', { full_name, dob, mobile, reference_code });
        shikshaState.verifiedRecord = res;
        shikshaState.connected = true;
        const nameInp = form.querySelector('input[name="full_name"]');
        const desigInp = form.querySelector('input[name="designation"]');
        const empStSel = form.querySelector('select[name="employment_status"]');
        if (nameInp && res.official_name) nameInp.value = res.official_name;
        if (desigInp && res.designation) desigInp.value = res.designation;
        if (empStSel && res.employment_status && [...empStSel.options].some(o => o.value === res.employment_status)) {
          empStSel.value = res.employment_status;
        }
        renderShikshaStatusUi(
          `<strong>Verified via Shiksha Portal:</strong> Employee ID <code>${esc(res.employee_id)}</code> · Official Name: <strong>${esc(res.official_name)}</strong>${res.school_posting ? ` · Posting: ${esc(res.school_posting)}` : ''}.`,
          'ok'
        );
        window.PortalBridge?.toast(`Shiksha Portal Employee ID verified (${res.employee_id})`, 'success');
      } catch (ex) {
        shikshaState.verifiedRecord = null;
        const isNotConfigured = ex?.data?.code === 'INTEGRATION_NOT_CONFIGURED' || ex.status === 503;
        if (isNotConfigured) {
          shikshaState.connected = false;
          const missing = Array.isArray(ex?.data?.missing_requirements) ? ex.data.missing_requirements : shikshaState.missing_requirements;
          const missingNote = missing.length ? `<div style="margin-top:4px;font-size:11.5px"><strong>Missing requirement:</strong> ${esc(missing.join('; '))}</div>` : '';
          renderShikshaStatusUi(
            `<strong>Employee ID Retrieval Unavailable:</strong> ${esc(ex.message)}${missingNote}<div style="margin-top:4px">Your application will remain in <strong>Pending Administrator Verification</strong> so the Principal / Administrator can verify and link your Employee ID.</div>`,
            'warn'
          );
          if (badge) { badge.className = 'badge amber'; badge.textContent = 'Not Connected · Pending Admin Verification'; }
        } else {
          renderShikshaStatusUi(`<strong>Retrieval Failed:</strong> ${esc(ex.message || 'Unable to verify Employee ID with Shiksha Portal.')}`, 'err');
          if (badge) { badge.className = 'badge red'; badge.textContent = 'Verification Failed'; }
        }
      } finally {
        if (btn) { btn.classList.remove('loading'); btn.disabled = false; }
      }
    });

    $('#reg-main-form')?.addEventListener('submit', async ev => {
      ev.preventDefault();
      const form = ev.target;
      const errBox = $('#reg-form-error');
      const btn = $('#reg-submit-btn');
      const showErr = msg => {
        if (errBox) {
          errBox.textContent = msg;
          errBox.classList.add('show');
          errBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
        window.PortalBridge?.toast(msg, 'error');
        if (/employee id/i.test(msg)) {
          form.querySelector('input[name="employee_id"]')?.focus();
        }
      };
      if (errBox) errBox.classList.remove('show');

      const fd = Object.fromEntries(new FormData(form));
      fd.requested_role = selectedRegRole;
      fd.declaration_accepted = Boolean($('#reg-f-decl')?.checked);
      fd.privacy_consent_accepted = Boolean($('#reg-f-priv-consent')?.checked);
      fd.privacy_consent_text = 'I have read the Privacy Policy and Terms of Use, and I consent to the processing of my submitted details solely for identity verification and account approval.';

      if (selectedRegRole === 'teacher') {
        if (shikshaState.verifiedRecord?.verification_token) {
          fd.shiksha_verification_token = shikshaState.verifiedRecord.verification_token;
          fd.employee_id = shikshaState.verifiedRecord.employee_id;
          fd.verification_mode = 'SHIKSHA_PORTAL';
        } else if (!shikshaState.connected) {
          fd.verification_mode = 'ADMIN_FALLBACK';
          fd.employee_id = '';
        } else {
          return showErr('Please retrieve and verify your Employee ID from Shiksha Portal before submitting.');
        }
      }

      const needsEmpOnClient = selectedRegRole !== 'teacher';
      if (!fd.full_name || !fd.mobile || !fd.email || (needsEmpOnClient && !fd.employee_id) || !fd.designation || !fd.username || !fd.password) {
        return showErr('Please fill in all required personal, employment, and account fields.');
      }
      if (selectedRegRole === 'teacher' && !fd.department_subject) {
        return showErr('Department / Subject is required for Teacher registration.');
      }
      if (selectedRegRole === 'principal' && !fd.invitation_code) {
        return showErr('Principal registration requires an administrator-issued invitation code.');
      }
      if (fd.password !== fd.confirm_password) {
        return showErr('Password and Confirm Password do not match.');
      }
      if (!fd.privacy_consent_accepted) {
        return showErr('Please read and confirm the Privacy Policy & Terms consent checkbox to proceed.');
      }
      if (!fd.declaration_accepted) {
        return showErr('Please confirm the declaration checkbox to proceed.');
      }

      if (btn) { btn.classList.add('loading'); btn.disabled = true; }
      try {
        const res = await reqJson('POST', '/api/registration/submit', fd);
        form.reset();
        shikshaState.verifiedRecord = null;
        $('#reg-main-form')?.classList.add('hidden');
        const cPanel = $('#reg-confirm-panel');
        if (cPanel) {
          cPanel.classList.remove('hidden');
          if ($('#reg-confirm-id')) $('#reg-confirm-id').textContent = res.request_id || '';
          if ($('#reg-confirm-msg')) $('#reg-confirm-msg').textContent = res.message || '';
        }
        updateProgressSteps(4);
        window.PortalBridge?.toast(`Registration submitted (${res.request_id})`, 'success');
        window.SmartOwl?.flashFeedback({ state: 'success', title: 'Registration Submitted', message: `Request ID ${res.request_id || ''} awaiting approval` });
      } catch (ex) {
        window.SmartOwl?.flashFeedback({ state: 'error', title: 'Registration Check', message: ex.message || 'Check your inputs.' });
        showErr(ex.message || 'Unable to submit registration request.');
      } finally {
        if (btn) { btn.classList.remove('loading'); btn.disabled = false; }
      }
    });

    $('#reg-status-form')?.addEventListener('submit', async ev => {
      ev.preventDefault();
      const out = $('#reg-status-result');
      const errBox = $('#reg-status-error');
      const corrBox = $('#reg-correction-box');
      if (errBox) errBox.classList.remove('show');
      if (out) out.classList.add('hidden');
      if (corrBox) corrBox.classList.add('hidden');

      const request_id = ($('#reg-st-id')?.value || '').trim();
      const contact = ($('#reg-st-contact')?.value || '').trim();
      if (!request_id || !contact) {
        if (errBox) { errBox.textContent = 'Enter both Registration Request ID and registered Mobile Number or Email.'; errBox.classList.add('show'); }
        return;
      }

      try {
        const res = await reqJson('POST', '/api/registration/status', { request_id, contact });
        const tone = res.status === 'APPROVED' ? 'green' : res.status === 'REJECTED' ? 'red' : 'amber';
        window.SmartOwl?.flashFeedback({
          state: res.status === 'APPROVED' ? 'approval' : res.status === 'REJECTED' ? 'error' : 'guide',
          title: 'Application Status',
          message: res.status_label || res.status || 'Checked',
        });
        if (out) {
          out.classList.remove('hidden');
          out.innerHTML = `
            <div class="prov-card">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
                <div>
                  <div class="muted" style="font-size:12px">Registration Request ID</div>
                  <strong style="font-size:18px;color:#fff">${esc(res.request_id)}</strong>
                </div>
                <span class="badge ${tone}">${esc(res.status_label || res.status)}</span>
              </div>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;font-size:13px;color:#CBD5E1">
                <div><span class="muted">Requested Role:</span><br><strong>${esc(String(res.requested_role || '').toUpperCase())}</strong></div>
                <div><span class="muted">Submitted:</span><br><strong>${esc(res.submitted_at || '')}</strong></div>
                <div><span class="muted">Last Reviewed:</span><br><strong>${esc(res.reviewed_at || 'Pending review')}</strong></div>
              </div>
              ${res.rejection_reason ? `<div class="login-error show" style="margin-top:12px">Rejection Reason: ${esc(res.rejection_reason)}</div>` : ''}
              ${res.correction_notes ? `<div class="prov-card" style="margin-top:12px;border-color:rgba(251,191,36,.45);background:rgba(245,158,11,.12)"><strong>Correction Instructions:</strong><p style="margin:6px 0 0">${esc(res.correction_notes)}</p></div>` : ''}
            </div>
          `;
        }
        if (res.can_correct && corrBox) {
          corrBox.classList.remove('hidden');
          if ($('#reg-corr-reqid')) $('#reg-corr-reqid').value = res.request_id;
          if ($('#reg-corr-verify')) $('#reg-corr-verify').value = contact;
        }
      } catch (ex) {
        if (errBox) { errBox.textContent = ex.message || 'No matching registration request found.'; errBox.classList.add('show'); }
      }
    });

    $('#reg-corr-form')?.addEventListener('submit', async ev => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target));
      const clean = { request_id: fd.request_id, verify_contact: fd.verify_contact };
      ['full_name', 'employee_id', 'designation', 'department_subject', 'mobile', 'email', 'username'].forEach(k => {
        if (String(fd[k] || '').trim()) clean[k] = String(fd[k]).trim();
      });
      if (String(fd.password || '')) {
        clean.password = fd.password;
        clean.confirm_password = fd.confirm_password;
      }
      try {
        const res = await reqJson('POST', '/api/registration/correct', clean);
        window.PortalBridge?.toast(res.message || 'Corrections resubmitted.', 'success');
        $('#reg-correction-box')?.classList.add('hidden');
        $('#reg-status-form')?.dispatchEvent(new Event('submit', { cancelable: true }));
      } catch (ex) {
        window.PortalBridge?.toast(ex.message || 'Correction failed.', 'error');
      }
    });
  }

  function openRegistration(tab = 'register') {
    bindRegEventsOnce();
    $('#login-view')?.classList.add('hidden');
    $('#office-role-view')?.classList.add('hidden');
    $('#app-view')?.classList.add('hidden');
    const rv = $('#registration-view');
    if (rv) {
      rv.classList.remove('hidden');
      const schoolName = $('#login-school-h1')?.childNodes?.[0]?.textContent?.trim() || 'Fuleswari Girls HS School, Sivasagar, Assam';
      if ($('#reg-school-readonly')) $('#reg-school-readonly').value = schoolName.includes('Assam') ? schoolName : `${schoolName}, Sivasagar, Assam`;
      selectedRegRole = 'teacher';
      shikshaState.verifiedRecord = null;
      syncRoleSpecificFields();
      switchRegTab(tab);
      updateProgressSteps(1);
      if ($('#reg-scroll-container')) $('#reg-scroll-container').scrollTop = 0;
      loadShikshaStatus();
      window.hydrateIcons?.();
    }
  }

  function closeRegistration() {
    $('#registration-view')?.classList.add('hidden');
    $('#login-view')?.classList.remove('hidden');
    if (location.hash === '#/register' || location.hash === '#/registration-status') {
      history.replaceState(null, '', '/');
    }
  }

  // ------------------------------------------------------------------ Admin Dashboard: User Registration Management
  async function renderRegistrationAdminPage(el) {
    const { api, toast, modal, closeModal, renderEmpty, ui, esc, ic, can, getUser } = window.PortalBridge;
    const isSuper = can(['super_admin']);
    let statusFilter = 'ALL';
    let roleFilter = 'all';
    let searchQ = '';

    let officeRoleOptions = [];

    async function loadOfficeRoleOptions() {
      const adminCodes = ['office', 'pm_poshan', 'librarian', 'auditor', ...(isSuper ? ['super_admin'] : [])];
      try {
        const res = await api('GET', '/api/erp/roles');
        const byCode = new Map((res.items || []).map(x => [x.role_code, x]));
        officeRoleOptions = adminCodes
          .map(code => byCode.get(code))
          .filter(Boolean)
          .map(x => ({ code: x.role_code, label: x.role_label, desc: x.description }));
      } catch {
        officeRoleOptions = [
          { code: 'office', label: 'Office Staff', desc: '' },
          { code: 'pm_poshan', label: 'PM POSHAN', desc: 'PM POSHAN meal management, daily meal records, beneficiary records, stock registers, fund records and reports.' },
          { code: 'librarian', label: 'Librarian', desc: '' },
          { code: 'auditor', label: 'Auditor / Inspector', desc: '' },
          ...(isSuper ? [{ code: 'super_admin', label: 'Super Administrator', desc: '' }] : []),
        ];
      }
    }

    async function load() {
      if (!officeRoleOptions.length) await loadOfficeRoleOptions();
      const q = new URLSearchParams();
      if (statusFilter && statusFilter !== 'ALL') q.set('status', statusFilter);
      if (roleFilter && roleFilter !== 'all') q.set('role', roleFilter);
      if (searchQ) q.set('q', searchQ);
      const res = await api('GET', `/api/erp/registrations?${q.toString()}`);
      const items = res.items || [];

      const chip = (kind, val, label, active) =>
        `<button type="button" class="btn btn-sm ${active ? 'btn-primary' : ''} reg-filter-chip" data-kind="${kind}" data-val="${esc(val)}">${esc(label)}</button>`;

      const statusBadge = st => {
        const cls = st === 'APPROVED' ? 'green' : st === 'REJECTED' ? 'red' : 'amber';
        return `<span class="badge ${cls}">${esc(st.replace(/_/g, ' '))}</span>`;
      };

      el.innerHTML = `
        <div class="card erp-header">
          <div>
            <h2 style="margin:0">${ic('users')} User Registration Management</h2>
            <p class="muted" style="margin:4px 0 0">Review Principal, Office, and Teacher applications, verify Employee IDs, assign specialised Office roles, and activate or deactivate accounts.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${isSuper ? `<button type="button" class="btn btn-primary btn-sm" id="reg-adm-inv-btn">${ic('key')} Principal Invite Codes</button>` : ''}
            <button type="button" class="btn btn-sm" id="reg-adm-refresh-btn">${ic('refresh')} Refresh</button>
          </div>
        </div>

        <div class="card" style="margin-bottom:14px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${chip('status', 'ALL', 'All Requests', statusFilter === 'ALL')}
              ${chip('status', 'PENDING_APPROVAL', 'Pending', statusFilter === 'PENDING_APPROVAL')}
              ${chip('status', 'UNDER_VERIFICATION', 'Under Verification', statusFilter === 'UNDER_VERIFICATION')}
              ${chip('status', 'CORRECTION_REQUIRED', 'Correction Required', statusFilter === 'CORRECTION_REQUIRED')}
              ${chip('status', 'APPROVED', 'Approved', statusFilter === 'APPROVED')}
              ${chip('status', 'REJECTED', 'Rejected', statusFilter === 'REJECTED')}
              <span style="width:1px;background:var(--line);margin:0 4px"></span>
              ${chip('role', 'all', 'All Roles', roleFilter === 'all')}
              ${chip('role', 'principal', 'Principal', roleFilter === 'principal')}
              ${chip('role', 'office', 'Office', roleFilter === 'office')}
              ${chip('role', 'teacher', 'Teacher', roleFilter === 'teacher')}
            </div>
            <input id="reg-adm-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search ID, name, Emp ID, mobile…" aria-label="Search registration requests">
          </div>
        </div>

        <div class="card">
          ${items.length ? `<div class="table-wrap"><table class="table">
            <thead>
              <tr>
                <th>Request ID</th>
                <th>Applicant Name</th>
                <th>Employee ID</th>
                <th>Designation</th>
                <th>Requested Role</th>
                <th>Mobile Number</th>
                <th>Submission Date</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${items.map(r => `<tr>
                <td><code>${esc(r.request_id)}</code></td>
                <td><strong>${esc(r.full_name)}</strong><div class="muted" style="font-size:.75rem">@${esc(r.username)}</div></td>
                <td><code>${esc(r.employee_id || 'Pending')}</code> ${
                  r.employee_verification_source === 'SHIKSHA_PORTAL'
                    ? '<span class="badge green">Shiksha Verified</span>'
                    : r.employee_verification_source === 'ADMIN_VERIFIED'
                      ? '<span class="badge green">Admin Verified</span>'
                      : r.employee_verified
                        ? '<span class="badge blue">Directory Matched</span>'
                        : '<span class="badge amber">Pending Admin Verification</span>'
                }</td>
                <td>${esc(r.designation)}${r.department_subject ? `<div class="muted" style="font-size:.75rem">${esc(r.department_subject)}</div>` : ''}</td>
                <td><span class="badge">${esc(String(r.requested_role || '').toUpperCase())}</span></td>
                <td>${esc(r.mobile)}</td>
                <td><code>${esc(String(r.created_at || '').slice(0, 16))}</code></td>
                <td>${statusBadge(r.status)}${r.activated_user_id && r.activated_user_active === 0 ? ' <span class="badge red">Deactivated</span>' : ''}</td>
                <td>
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    <button type="button" class="btn btn-sm btn-primary reg-view-btn" data-id="${r.id}">View Details</button>
                  </div>
                </td>
              </tr>`).join('')}
            </tbody>
          </table></div>` : renderEmpty({ icon: 'users', title: 'No registration requests found', text: 'Registration applications submitted by applicants will appear here for verification and approval.' })}
        </div>
      `;

      el.querySelectorAll('.reg-filter-chip').forEach(btn => {
        btn.addEventListener('click', () => {
          if (btn.dataset.kind === 'status') statusFilter = btn.dataset.val;
          else roleFilter = btn.dataset.val;
          load();
        });
      });
      el.querySelector('#reg-adm-search')?.addEventListener('change', e => {
        searchQ = e.target.value;
        load();
      });
      el.querySelector('#reg-adm-refresh-btn')?.addEventListener('click', load);

      el.querySelector('#reg-adm-inv-btn')?.addEventListener('click', async () => {
        try {
          const invRes = await api('GET', '/api/erp/registrations/principal-invitations');
          const invs = invRes.items || [];
          modal({
            title: 'Principal Registration Invitation Codes',
            size: 'lg',
            body: `
              <form id="reg-inv-create-form" class="erp-form-grid" novalidate>
                <div class="erp-form-row">
                  <label>Intended Candidate Name <input name="intended_name" class="input" placeholder="Optional"></label>
                  <label>Intended Employee ID <input name="intended_employee_id" class="input" placeholder="Optional (enforced if set)"></label>
                  <label>Valid Days <input name="valid_days" type="number" min="1" max="30" value="7" class="input"></label>
                </div>
                <button type="submit" class="btn btn-primary btn-sm">Generate Invitation Code</button>
              </form>
              <div id="reg-inv-new-box" class="hidden" style="margin:10px 0;padding:10px;border-radius:10px;background:#ecfdf5;border:1px solid #86efac;color:#14532d"></div>
              <div class="table-wrap" style="margin-top:12px"><table class="table">
                <thead><tr><th>Hint</th><th>Candidate</th><th>Employee ID</th><th>Uses</th><th>Created By</th></tr></thead>
                <tbody>
                  ${invs.map(v => `<tr><td><code>${esc(v.code_hint)}</code></td><td>${esc(v.intended_name || '—')}</td><td>${esc(v.intended_employee_id || 'Any')}</td><td>${v.uses_count}/${v.max_uses}</td><td>${esc(v.created_by)}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">No invitations generated yet.</td></tr>'}
                </tbody>
              </table></div>
            `,
          });
          document.querySelector('#reg-inv-create-form')?.addEventListener('submit', async ev => {
            ev.preventDefault();
            try {
              const out = await api('POST', '/api/erp/registrations/principal-invitations', Object.fromEntries(new FormData(ev.target)));
              const box = document.querySelector('#reg-inv-new-box');
              if (box) {
                box.classList.remove('hidden');
                box.innerHTML = `Issued Code (copy now — stored hashed): <code><strong>${esc(out.invitation.invitation_code)}</strong></code>`;
              }
              toast('Principal invitation code issued', 'success');
            } catch (err) { toast(err.message, 'error'); }
          });
        } catch (err) { toast(err.message, 'error'); }
      });

      el.querySelectorAll('.reg-view-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
          try {
            const det = await api('GET', `/api/erp/registrations/${btn.dataset.id}`);
            const r = det.request;
            const hist = det.history || [];
            const staff = det.staff_match;
            const canAct = !['APPROVED', 'REJECTED'].includes(r.status);
            const canApproveRole = r.requested_role !== 'principal' || isSuper;
            let liveAssignedCodes = new Set(r.assigned_office_roles || []);
            let staffCandidates = [];
            if (canAct && r.requested_role === 'teacher' && (!r.employee_id || !staff)) {
              try {
                const cRes = await api('GET', '/api/erp/registrations/staff-candidates');
                staffCandidates = (cRes.items || []).filter(s => s.staff_category === 'TEACHING' || !r.employee_id);
              } catch { staffCandidates = []; }
            }
            if (r.status === 'APPROVED' && r.requested_role === 'office' && r.activated_user_id) {
              try {
                const uRes = await api('GET', '/api/users');
                const matchedUser = (uRes.items || []).find(u => Number(u.id) === Number(r.activated_user_id));
                if (matchedUser) {
                  liveAssignedCodes = new Set((matchedUser.assigned_office_roles || []).map(x => x.role_code));
                }
              } catch { /* fallback to request snapshot */ }
            }

            modal({
              title: `Registration Review — ${r.request_id}`,
              size: 'lg',
              body: `
                <div style="display:grid;gap:14px">
                  <div class="card" style="padding:14px;background:var(--bg)">
                    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px">
                      <strong>${esc(r.full_name)} (@${esc(r.username)})</strong>
                      <span class="badge">${esc(r.status_label || r.status)} · ${esc(String(r.requested_role).toUpperCase())}</span>
                    </div>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;font-size:13px">
                      <div><strong>Employee ID:</strong> ${esc(r.employee_id || 'Pending Assignment')} ${
                        r.employee_verification_source === 'SHIKSHA_PORTAL'
                          ? '<span class="badge green">Shiksha Verified</span>'
                          : staff
                            ? `<span class="badge green">Matched ${esc(staff.full_name)}</span>`
                            : '<span class="badge amber">Pending Admin Verification</span>'
                      }</div>
                      <div><strong>Designation:</strong> ${esc(r.designation)}</div>
                      <div><strong>Dept / Subject:</strong> ${esc(r.department_subject || '—')}</div>
                      <div><strong>Employment:</strong> ${esc(r.employment_status)} (DOJ: ${esc(r.date_of_joining || '—')})</div>
                      <div><strong>Mobile:</strong> ${esc(r.mobile)}</div>
                      <div><strong>Email:</strong> ${esc(r.email)}</div>
                      <div><strong>Gender / DOB:</strong> ${esc(r.gender || '—')} / ${esc(r.dob || '—')}</div>
                      <div><strong>School:</strong> ${esc(r.school_name)}</div>
                    </div>
                    ${r.address ? `<div style="font-size:12.5px;margin-top:6px"><strong>Address:</strong> ${esc(r.address)}</div>` : ''}
                  </div>

                  ${canAct ? `
                    <div style="display:flex;gap:8px;flex-wrap:wrap">
                      ${r.status === 'PENDING_APPROVAL' ? `<button type="button" class="btn btn-sm" id="reg-m-verify">Mark Under Verification</button>` : ''}
                    </div>
                    ${canApproveRole ? `<form id="reg-m-approve-form" class="card" style="padding:14px;border:1px solid #86efac" novalidate>
                      <h4 style="margin:0 0 8px">Approve &amp; Activate Account</h4>
                      ${r.requested_role === 'teacher' && (!r.employee_id || !staff) ? `<div style="margin-bottom:10px;padding:10px;border-radius:10px;background:#fffbeb;border:1px solid #fcd34d">
                        <label style="display:block;font-size:12.5px;font-weight:700;color:#92400e">Assign &amp; Verify Official School Employee ID <span class="req">*</span>
                          <select name="assign_employee_id" class="input" required style="margin-top:6px">
                            <option value="">-- Select unlinked active staff record --</option>
                            ${staffCandidates.map(s => `<option value="${esc(s.employee_code)}" ${s.linked_user_id ? 'disabled' : ''}>${esc(s.employee_code)} · ${esc(s.official_name || s.full_name)}${s.specialization_subject ? ` (${esc(s.specialization_subject)})` : ''}${s.linked_user_id ? ` [Linked @${esc(s.linked_username)}]` : ''}</option>`).join('')}
                          </select>
                        </label>
                      </div>` : ''}
                      <label style="display:flex;gap:8px;align-items:center;font-size:13px;margin-bottom:10px">
                        <input type="checkbox" name="verify_employee_id" checked required> I verify applicant identity and Employee ID (${esc(r.employee_id || 'selected above')})
                      </label>
                      ${r.requested_role === 'office' ? `<div style="margin-bottom:10px">
                        <div style="font-size:12.5px;font-weight:700;margin-bottom:6px">Assign Specialised Office ERP Roles:</div>
                        <div style="display:flex;gap:10px;flex-wrap:wrap">
                          ${officeRoleOptions.map(o => `<label style="display:flex;gap:6px;align-items:center;font-size:12.5px"><input type="checkbox" name="office_roles" value="${esc(o.code)}" ${o.code === 'office' ? 'checked' : ''}> ${esc(o.label)}</label>`).join('')}
                        </div>
                      </div>` : ''}
                      <label>Approval Notes <input name="admin_notes" class="input" placeholder="Optional verification remark"></label>
                      <button type="submit" class="btn btn-success btn-sm" style="margin-top:8px">${ic('check')} Approve Registration</button>
                    </form>` : `<div class="muted" style="font-size:13px">Only a Super Administrator can approve Principal registrations.</div>`}

                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px">
                      <form id="reg-m-corr-form" class="card" style="padding:12px" novalidate>
                        <h4 style="margin:0 0 8px">Request Correction</h4>
                        <input name="notes" class="input" placeholder="Correction instructions for applicant…" required>
                        <button type="submit" class="btn btn-sm" style="margin-top:8px">Send Correction Request</button>
                      </form>
                      <form id="reg-m-rej-form" class="card" style="padding:12px;border:1px solid #fecaca" novalidate>
                        <h4 style="margin:0 0 8px;color:var(--danger)">Reject Registration</h4>
                        <input name="reason" class="input" placeholder="Mandatory rejection reason…" required>
                        <button type="submit" class="btn btn-danger btn-sm" style="margin-top:8px">Reject Request</button>
                      </form>
                    </div>
                  ` : ''}

                  ${r.status === 'APPROVED' && r.requested_role === 'office' && r.activated_user_id && (isSuper || !liveAssignedCodes.has('super_admin')) ? `
                    <form id="reg-m-office-roles-form" class="card" style="padding:12px" novalidate>
                      <h4 style="margin:0 0 8px">Update Assigned Office ERP Roles</h4>
                      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px">
                        ${officeRoleOptions.map(o => `<label style="display:flex;gap:6px;align-items:center;font-size:12.5px"><input type="checkbox" name="edit_office_roles" value="${esc(o.code)}" ${liveAssignedCodes.has(o.code) ? 'checked' : ''}> ${esc(o.label)}</label>`).join('')}
                      </div>
                      <button type="submit" class="btn btn-primary btn-sm">Update Office ERP Roles</button>
                    </form>
                  ` : ''}

                  ${r.status === 'APPROVED' && r.activated_user_id && r.activated_user_active !== 0 && r.activated_user_id !== getUser()?.id ? `
                    <form id="reg-m-deact-form" class="card" style="padding:12px;border:1px solid #fecaca" novalidate>
                      <h4 style="margin:0 0 8px;color:var(--danger)">Deactivate Activated Account</h4>
                      <div style="display:flex;gap:8px">
                        <input name="reason" class="input" placeholder="Reason for deactivation…" required>
                        <button type="submit" class="btn btn-danger btn-sm">Deactivate Account</button>
                      </div>
                    </form>
                  ` : ''}

                  <div>
                    <h4 style="margin:0 0 6px">Request Timeline History</h4>
                    <div class="table-wrap"><table class="table">
                      <thead><tr><th>Action</th><th>Actor</th><th>Notes</th><th>Timestamp</th></tr></thead>
                      <tbody>
                        ${hist.map(h => `<tr><td><code>${esc(h.action)}</code></td><td>${esc(h.actor_username)} (${esc(h.actor_role)})</td><td>${esc(h.notes)}</td><td><code>${esc(h.created_at)}</code></td></tr>`).join('')}
                      </tbody>
                    </table></div>
                  </div>
                </div>
              `,
            });

            document.querySelector('#reg-m-verify')?.addEventListener('click', async () => {
              try {
                await api('POST', `/api/erp/registrations/${r.id}/verify`, {});
                toast('Marked Under Verification', 'success');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });

            document.querySelector('#reg-m-approve-form')?.addEventListener('submit', async ev => {
              ev.preventDefault();
              const form = ev.target;
              const assignEmp = form.querySelector('select[name="assign_employee_id"]')?.value || '';
              const payload = {
                verify_employee_id: Boolean(form.querySelector('input[name="verify_employee_id"]')?.checked),
                admin_notes: form.querySelector('input[name="admin_notes"]')?.value || '',
              };
              if (assignEmp) payload.assign_employee_id = assignEmp;
              if (r.requested_role === 'office') {
                payload.office_roles = [...form.querySelectorAll('input[name="office_roles"]:checked')].map(c => c.value);
              }
              try {
                await api('POST', `/api/erp/registrations/${r.id}/approve`, payload);
                toast(`Approved registration ${r.request_id}`, 'success');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });

            document.querySelector('#reg-m-corr-form')?.addEventListener('submit', async ev => {
              ev.preventDefault();
              const notes = ev.target.querySelector('input[name="notes"]')?.value.trim() || '';
              if (!notes) { toast('Enter correction instructions.', 'warn'); return; }
              try {
                await api('POST', `/api/erp/registrations/${r.id}/request-correction`, { notes });
                toast('Correction request sent', 'info');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });

            document.querySelector('#reg-m-rej-form')?.addEventListener('submit', async ev => {
              ev.preventDefault();
              const reason = ev.target.querySelector('input[name="reason"]')?.value.trim() || '';
              if (!reason) { toast('Rejection reason is required.', 'warn'); return; }
              try {
                await api('POST', `/api/erp/registrations/${r.id}/reject`, { reason });
                toast('Registration rejected', 'info');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });

            document.querySelector('#reg-m-office-roles-form')?.addEventListener('submit', async ev => {
              ev.preventDefault();
              const selected = [...ev.target.querySelectorAll('input[name="edit_office_roles"]:checked')].map(c => c.value);
              try {
                await api('PUT', `/api/erp/users/${r.activated_user_id}/office-roles`, { role_codes: selected });
                toast('Assigned Office ERP roles updated', 'success');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });

            document.querySelector('#reg-m-deact-form')?.addEventListener('submit', async ev => {
              ev.preventDefault();
              const reason = ev.target.querySelector('input[name="reason"]')?.value.trim() || '';
              try {
                await api('POST', `/api/erp/registrations/${r.id}/deactivate`, { reason });
                toast('Account deactivated & sessions cleared', 'info');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });
          } catch (err) { toast(err.message, 'error'); }
        });
      });
    }

    await load();
  }

  window.ErpRegistration = {
    openRegistration,
    openStatusCheck: () => openRegistration('status'),
    closeRegistration,
    renderRegistrationAdminPage,
  };
})();
