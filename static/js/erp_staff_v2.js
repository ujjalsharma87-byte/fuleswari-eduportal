/* Fuleswari EduPortal — Comprehensive 3D Staff Management Hub & All 5 Submodules */
(() => {
  'use strict';

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  const SERVICE_EVENTS = [
    'INITIAL_APPOINTMENT', 'JOINING_REPORT', 'CONFIRMATION',
    'PROMOTION', 'DESIGNATION_CHANGE', 'PAY_REVISION', 'INCREMENT', 'PAY_LEVEL_CHANGE',
    'TRANSFER', 'DEPUTATION', 'TRAINING', 'LEAVE_ENTRY',
    'SUSPENSION', 'REINSTATEMENT', 'RETIREMENT', 'RESIGNATION', 'STATUS_CHANGE', 'CORRECTION',
  ];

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

  function calcAssamRetireDate(dobStr) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dobStr || '').trim());
    if (!m) return '';
    const y = Number(m[1]) + 60;
    const mo = Number(m[2]);
    const lastDay = new Date(y, mo, 0).getDate();
    return `${y}-${String(mo).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`;
  }

  function staffSvg(kind) {
    const icons = {
      master: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="3" y="4" width="22" height="20" rx="5" fill="#4f46e5"/><circle cx="11" cy="11.5" r="3" fill="#fde047"/><path d="M6.5 19c.7-2.5 2.4-3.6 4.5-3.6s3.8 1.1 4.5 3.6" fill="#e0e7ff"/><rect x="17" y="10" width="5" height="2" rx="1" fill="#c7d2fe"/><rect x="17" y="14" width="4" height="2" rx="1" fill="#c7d2fe"/></svg>',
      leaves: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="5" width="20" height="19" rx="4" fill="#0ea5e9"/><path d="M4 10.5h20" stroke="#e0f2fe" stroke-width="2"/><path d="M9 3.5v4M19 3.5v4" stroke="#38bdf8" stroke-width="2.4" stroke-linecap="round"/><path d="M9.5 16.5l2.8 2.8 6.2-6" stroke="#fef08a" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      duties: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><path d="M14 3l9 4v6.5c0 5.3-3.8 9.6-9 11.5-5.2-1.9-9-6.2-9-11.5V7l9-4z" fill="#7c3aed"/><path d="M10.5 14l2.5 2.5 4.8-5" stroke="#fde047" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      service: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="4" width="17" height="20" rx="3" fill="#10b981"/><path d="M8 9h9M8 13h7M8 17h5" stroke="#ecfdf5" stroke-width="2" stroke-linecap="round"/><circle cx="20.5" cy="19.5" r="4.5" fill="#f59e0b"/><path d="M18.8 19.5l1.3 1.3 2.5-2.6" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      reports: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="4" width="20" height="20" rx="4" fill="#ec4899"/><rect x="8" y="14" width="3" height="6" rx="1" fill="#fef08a"/><rect x="12.5" y="10" width="3" height="10" rx="1" fill="#ffffff"/><rect x="17" y="7" width="3" height="13" rx="1" fill="#fde047"/></svg>',
    };
    return icons[kind] || icons.master;
  }

  function avatarHtml(s, lg = false) {
    if (s.photo_doc_id) {
      return `<img class="${lg ? 'stf-photo-lg' : 'stf-photo-thumb'}" src="/api/erp/staff/documents/${s.photo_doc_id}/download" alt="${String(s.full_name || '').replace(/"/g, '')}">`;
    }
    const initials = String(s.full_name || 'ST').trim().split(/\s+/).slice(0, 2).map(w => w[0] || '').join('').toUpperCase() || 'ST';
    return `<span class="${lg ? 'stf-photo-lg' : 'stf-photo-thumb'}" style="${lg ? 'display:inline-flex;align-items:center;justify-content:center;font-size:24px;font-weight:800;background:#eef2ff;color:#4338ca' : ''}">${initials}</span>`;
  }

  function mapStaffTab(raw) {
    const t = String(raw || '').toLowerCase();
    if (t === 'directory') return 'master';
    if (t === 'assign') return 'master';
    if (t === 'vault' || t === 'milestones' || t === 'servicebook') return 'service';
    if (['hub', 'master', 'leaves', 'duties', 'service', 'reports'].includes(t)) return t;
    return 'hub';
  }

  function statusBadgeCls(st) {
    const s = String(st || '').toUpperCase();
    if (['ACTIVE', 'APPROVED', 'VERIFIED', 'COMPLETED'].includes(s)) return 'green';
    if (['PENDING', 'SUBMITTED', 'IN_PROGRESS', 'RETURNED'].includes(s)) return 'amber';
    if (['REJECTED', 'RETIRED', 'RESIGNED', 'CANCELLED', 'URGENT', 'HIGH'].includes(s)) return 'red';
    return 'indigo';
  }

  // ------------------------------------------------------------------------- Staff Self-Service (Teacher / Non-Admin Staff)
  async function renderTeacherSelfService(el, B) {
    const { api, toast, modal, confirmBox, download, esc, ic } = B;
    let ov = null;
    try {
      ov = await api('GET', '/api/erp/staff/me');
    } catch (ex) {
      el.innerHTML = `<div class="card"><div class="empty">${ic('alert')}<h3>Staff Profile Not Linked</h3><p>${esc(ex.message)}</p></div></div>`;
      window.hydrateIcons(el);
      return;
    }

    const p = ov.profile || {};
    const leaves = ov.leave_history || [];
    const balances = ov.leave_balances || [];
    const duties = ov.duty_history || [];
    const srv = ov.service_history || [];
    const corrs = ov.correction_requests || [];
    const ltypes = ov.leave_types || [];

    el.innerHTML = `
      <div class="stu-hub-hero">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel">
            <div class="stu-owl-stage" id="me-owl-stage"></div>
            <div class="stu-owl-bubble">Your personal Staff Service Book, Leaves &amp; Official Duties</div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
              <div style="display:flex;align-items:center;gap:12px">
                ${avatarHtml(p, true)}
                <div>
                  <div style="font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:#fde047;font-weight:800">${esc(p.employee_code || 'STAFF')} · ${esc(p.staff_category || '')}</div>
                  <h2 style="margin:2px 0 4px;font-size:22px;color:#fff">${esc(p.full_name)} ${p.full_name_as ? `<small style="font-weight:500;color:#e0e7ff">(${esc(p.full_name_as)})</small>` : ''}</h2>
                  <p style="margin:0;color:#e0e7ff;font-size:13px">${esc(p.designation || 'Teacher')} · ${esc(p.department || 'General')} · Status: <b>${esc(p.service_status)}</b></p>
                </div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-primary btn-sm" id="me-apply-leave">${ic('plus')} Apply Leave</button>
                <button type="button" class="btn btn-ghost btn-sm" id="me-req-corr" style="background:rgba(255,255,255,.16);color:#fff">${ic('edit')} Request Detail Correction</button>
              </div>
            </div>
            <div class="stu-hub-kpis">
              <div class="stu-kpi-glass"><small>Leave Applications</small><strong>${leaves.length}</strong></div>
              <div class="stu-kpi-glass"><small>Assigned Duties</small><strong>${duties.length}</strong></div>
              <div class="stu-kpi-glass"><small>Service Entries</small><strong>${srv.length}</strong></div>
              <div class="stu-kpi-glass"><small>Service Book No</small><strong style="font-size:15px">${esc(p.service_book_no || 'Pending')}</strong></div>
              <div class="stu-kpi-glass"><small>Retirement Date</small><strong style="font-size:15px">${esc(p.date_of_retirement || '—')}</strong></div>
            </div>
          </div>
        </div>
      </div>

      <div class="grid g-2" style="gap:14px;margin-bottom:14px">
        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('user')} Personal &amp; Service Profile (Sensitive Data Masked)</h3>
          <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;font-size:13px">
            <div><span class="muted">Mobile:</span> <b>${esc(p.phone || '—')}</b></div>
            <div><span class="muted">Email:</span> <b>${esc(p.email || '—')}</b></div>
            <div><span class="muted">Qualification:</span> <b>${esc(p.qualification || '—')}</b></div>
            <div><span class="muted">Joining Date:</span> <b>${esc(p.date_of_joining || '—')}</b></div>
            <div><span class="muted">PAN (Masked):</span> <code>${esc(p.pan_masked || '—')}</code></div>
            <div><span class="muted">Bank A/C (Masked):</span> <code>${esc(p.bank_account_masked || '—')}</code></div>
            <div style="grid-column:1/-1"><span class="muted">Address:</span> ${esc(p.present_address || p.address || '—')}, ${esc(p.district || '')} ${esc(p.pin_code || '')}</div>
          </div>
        </div>
        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('clock')} Session Leave Balances</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Leave Type</th><th>Allocated + CF</th><th>Used</th><th>Remaining</th></tr></thead>
              <tbody>
                ${balances.length ? balances.map(b => `
                  <tr>
                    <td><b>${esc(b.leave_type_name || b.leave_code)}</b></td>
                    <td>${Number(b.allocated_days || 0) + Number(b.carried_forward || 0)}</td>
                    <td>${b.used_days || 0}</td>
                    <td><span class="badge indigo">${(Number(b.allocated_days || 0) + Number(b.carried_forward || 0) - Number(b.used_days || 0)).toFixed(1)}</span></td>
                  </tr>
                `).join('') : '<tr><td colspan="4" class="muted">No session leave quotas configured yet by Principal.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="grid g-2" style="gap:14px;margin-bottom:14px">
        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('calendar')} My Leave Applications (${leaves.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Dates</th><th>Type</th><th>Days</th><th>Status</th><th style="text-align:right">Action</th></tr></thead>
              <tbody>
                ${leaves.length ? leaves.map(l => `
                  <tr>
                    <td>${esc(l.start_date)} → ${esc(l.end_date)}<div class="muted" style="font-size:11px">${esc(l.reason)}</div></td>
                    <td><span class="badge">${esc(l.leave_type_name || l.leave_type)}</span></td>
                    <td>${l.days_count}</td>
                    <td><span class="badge ${statusBadgeCls(l.status)}">${esc(l.status)}</span>${l.review_note ? `<div class="muted" style="font-size:11px">${esc(l.review_note)}</div>` : ''}</td>
                    <td style="text-align:right;white-space:nowrap">
                      ${['DRAFT', 'RETURNED'].includes(l.status) ? `<button type="button" class="btn btn-primary btn-sm me-lv-sub" data-id="${l.id}">Submit</button> ` : ''}
                      ${['DRAFT', 'PENDING', 'SUBMITTED', 'RETURNED'].includes(l.status) ? `<button type="button" class="btn btn-ghost btn-sm me-lv-can" data-id="${l.id}">Cancel</button>` : '—'}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No leave applications recorded.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('shield')} My Official &amp; Exam Duties (${duties.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Category</th><th>Duty Title &amp; Venue</th><th>Schedule</th><th style="text-align:right">Order</th></tr></thead>
              <tbody>
                ${duties.length ? duties.map(d => `
                  <tr>
                    <td><span class="badge indigo">${esc(d.category_label || d.duty_category)}</span></td>
                    <td><b>${esc(d.title)}</b><div class="muted" style="font-size:11px">${esc(d.venue || 'Campus')}</div></td>
                    <td>${esc(d.start_date)}${d.end_date && d.end_date !== d.start_date ? ` → ${esc(d.end_date)}` : ''}<div class="muted" style="font-size:11px">${esc(d.start_time || '')}${d.end_time ? `–${esc(d.end_time)}` : ''}</div></td>
                    <td style="text-align:right">${d.source === 'STAFF_DUTY' ? `<button type="button" class="btn btn-ghost btn-sm me-duty-pdf" data-id="${d.id}">${ic('download')} PDF</button>` : '<span class="muted">Exam</span>'}</td>
                  </tr>
                `).join('') : '<tr><td colspan="4" class="muted">No official duties assigned yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="grid g-2" style="gap:14px">
        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('book')} My Service Book History (${srv.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Effective</th><th>Entry Type</th><th>Order &amp; Details</th><th>Verification</th></tr></thead>
              <tbody>
                ${srv.length ? srv.map(h => `
                  <tr>
                    <td>${esc(h.effective_date)}</td>
                    <td><span class="badge">${esc(h.event_type)}</span></td>
                    <td><b>${esc(h.old_value ? `${h.old_value} → ${h.new_value}` : (h.new_value || '—'))}</b><div class="muted" style="font-size:11px">${h.order_no ? `Order: ${esc(h.order_no)}` : ''} ${esc(h.remarks || '')}</div></td>
                    <td><span class="badge ${statusBadgeCls(h.verification_status)}">${esc(h.verification_status || 'VERIFIED')}</span></td>
                  </tr>
                `).join('') : '<tr><td colspan="4" class="muted">No service history recorded yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('edit')} My Personal Correction Requests (${corrs.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Submitted</th><th>Reason</th><th>Status</th><th>Review Remarks</th></tr></thead>
              <tbody>
                ${corrs.length ? corrs.map(c => `
                  <tr>
                    <td>${esc((c.created_at || '').slice(0, 10))}</td>
                    <td>${esc(c.reason)}</td>
                    <td><span class="badge ${statusBadgeCls(c.status)}">${esc(c.status)}</span></td>
                    <td>${esc(c.review_remarks || '—')}</td>
                  </tr>
                `).join('') : '<tr><td colspan="4" class="muted">No personal correction requests submitted.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;

    if (window.SmartOwl) {
      window.SmartOwl.mount($('#me-owl-stage', el), { size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2200, showBubble: false });
    }
    window.hydrateIcons(el);

    $('#me-apply-leave', el).onclick = () => {
      const today = new Date().toISOString().slice(0, 10);
      modal({
        title: 'Apply for Leave',
        icon: 'calendar',
        body: `
          <div class="erp-form-grid">
            <div class="erp-form-row">
              <div class="fg"><label>Leave Type</label>
                <select id="mlv-type">${(ltypes.length ? ltypes : [{ code: 'CASUAL', name: 'Casual Leave' }]).map(lt => `<option value="${esc(lt.code)}">${esc(lt.name)}</option>`).join('')}</select>
              </div>
              <div class="fg"><label>Contact During Leave</label><input id="mlv-cont" value="${esc(p.phone || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>From Date <span class="req">*</span></label><input id="mlv-sd" type="date" value="${today}"></div>
              <div class="fg"><label>To Date <span class="req">*</span></label><input id="mlv-ed" type="date" value="${today}"></div>
            </div>
            <div class="fg"><label>Address During Leave</label><input id="mlv-addr" value="${esc(p.present_address || p.address || '')}"></div>
            <div class="fg"><label>Reason <span class="req">*</span></label><textarea id="mlv-rsn" rows="2" placeholder="Reason for leave..."></textarea></div>
            <label class="fg-check"><input type="checkbox" id="mlv-exhw" checked> Exclude Sundays &amp; school holidays from leave days count</label>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-ghost" id="mlv-draft">Save Draft</button>
            <button type="button" class="btn btn-primary" id="mlv-go">${ic('check')} Submit Leave</button>
          </div>
        `,
        onOpen: (f, close) => {
          const send = async (asDraft) => {
            try {
              await api('POST', '/api/erp/leaves', {
                leave_type: $('#mlv-type', f).value,
                start_date: $('#mlv-sd', f).value,
                end_date: $('#mlv-ed', f).value,
                contact_during_leave: $('#mlv-cont', f).value.trim(),
                address_during_leave: $('#mlv-addr', f).value.trim(),
                reason: $('#mlv-rsn', f).value.trim(),
                exclude_holidays_weekends: $('#mlv-exhw', f).checked,
                as_draft: asDraft,
              });
              close();
              toast(asDraft ? 'Leave saved as draft.' : 'Leave application submitted.', 'success');
              renderTeacherSelfService(el, B);
            } catch (ex) {
              toast(ex.message, 'error');
            }
          };
          $('#mlv-draft', f).onclick = () => send(true);
          $('#mlv-go', f).onclick = () => send(false);
        },
      });
    };

    $('#me-req-corr', el).onclick = () => {
      modal({
        title: 'Request Personal Detail Correction',
        icon: 'edit',
        body: `
          <div class="erp-form-grid">
            <div class="erp-form-row">
              <div class="fg"><label>Mobile Number</label><input id="mc-ph" value="${esc(p.phone || '')}"></div>
              <div class="fg"><label>Email</label><input id="mc-em" value="${esc(p.email || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Blood Group</label><input id="mc-bg" value="${esc(p.blood_group || '')}"></div>
              <div class="fg"><label>Emergency Contact</label><input id="mc-ec" value="${esc(p.emergency_contact || '')}"></div>
            </div>
            <div class="fg"><label>Present Address</label><input id="mc-pa" value="${esc(p.present_address || p.address || '')}"></div>
            <div class="fg"><label>Qualification</label><input id="mc-ql" value="${esc(p.qualification || '')}"></div>
            <div class="fg"><label>Reason / Supporting Note <span class="req">*</span></label><input id="mc-rsn" placeholder="e.g. Updated mobile number"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-primary" id="mc-go">${ic('check')} Submit Request</button>
          </div>
        `,
        onOpen: (f, close) => {
          $('#mc-go', f).onclick = async () => {
            try {
              await api('POST', '/api/erp/staff/me/correction-request', {
                phone: $('#mc-ph', f).value.trim(),
                email: $('#mc-em', f).value.trim(),
                blood_group: $('#mc-bg', f).value.trim(),
                emergency_contact: $('#mc-ec', f).value.trim(),
                present_address: $('#mc-pa', f).value.trim(),
                qualification: $('#mc-ql', f).value.trim(),
                reason: $('#mc-rsn', f).value.trim() || 'Personal update request',
              });
              close();
              toast('Personal correction request submitted for Principal/Office approval.', 'success');
              renderTeacherSelfService(el, B);
            } catch (ex) {
              toast(ex.message, 'error');
            }
          };
        },
      });
    };

    $$('.me-lv-sub', el).forEach(b => {
      b.onclick = async () => {
        try {
          await api('PUT', `/api/erp/leaves/${b.dataset.id}`, { submit: true });
          toast('Leave draft submitted.', 'success');
          renderTeacherSelfService(el, B);
        } catch (ex) { toast(ex.message, 'error'); }
      };
    });
    $$('.me-lv-can', el).forEach(b => {
      b.onclick = async () => {
        if (!await confirmBox('Cancel Leave Application', 'Cancel this leave application?')) return;
        try {
          await api('POST', `/api/erp/leaves/${b.dataset.id}/cancel`, {});
          toast('Leave cancelled.', 'success');
          renderTeacherSelfService(el, B);
        } catch (ex) { toast(ex.message, 'error'); }
      };
    });
    $$('.me-duty-pdf', el).forEach(b => {
      b.onclick = e => download(`/api/erp/staff/duties/order-pdf?duty_id=${b.dataset.id}`, e.currentTarget, `Duty_Order_${b.dataset.id}.pdf`);
    });
  }

  // ------------------------------------------------------------------------- Main 3D Staff Management Hub
  async function renderErpStaffPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, confirmBox, esc, ic, can, getUser } = B;
    const user = getUser() || {};

    if (user.role === 'teacher') {
      await renderTeacherSelfService(el, B);
      return;
    }

    const canWrite = can(['super_admin', 'principal', 'academic', 'office']);
    const isPrincipal = can(['super_admin', 'principal']);
    const canApproveLeave = can(['super_admin', 'principal', 'academic']);

    const reqTabRaw = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = mapStaffTab(reqTabRaw);
    let dashData = {};

    let filterCat = '';
    let filterEmpType = '';
    let filterStatus = '';
    let filterSortBy = 'default';
    let filterSortDir = 'asc';
    let showArchived = false;
    let incompleteOnly = false;
    let filterQuery = '';
    let staffPage = 1;

    const subTabs = [
      { id: 'hub', label: 'Staff Hub', icon: 'home' },
      { id: 'master', label: '1. Staff Master', icon: 'users' },
      { id: 'leaves', label: '2. Leave Management', icon: 'clock' },
      { id: 'duties', label: '3. Duty Assignment', icon: 'shield' },
      { id: 'service', label: '4. Service Book & Profile', icon: 'book' },
      { id: 'reports', label: '5. 24 Staff Reports', icon: 'chart' },
    ];

    el.innerHTML = `
      <div class="stu-hub-hero" id="stf-hero-box">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel">
            <div class="stu-owl-stage" id="stf-owl-stage"></div>
            <div class="stu-owl-bubble" id="stf-owl-msg">Welcome! Manage all 5 Staff ERP operations below.</div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
              <div>
                <div style="font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:#fde047;font-weight:800">Fuleswari Girls' HS School · Human Resource &amp; Service ERP</div>
                <h2 style="margin:2px 0 4px;font-size:24px;color:#fff">Staff Management &amp; Service Hub</h2>
                <p style="margin:0;color:#e0e7ff;font-size:13px">Master personnel directory, configurable leave approval, conflict-safe duty orders, verifiable service book &amp; 24 reports.</p>
              </div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <input id="stf-q-quick" placeholder="Quick search Emp ID, name, subject…" style="padding:7px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.35);color:#fff;min-width:210px">
                <button type="button" class="btn btn-primary btn-sm" id="stf-q-quick-go" style="background:#fde047;color:#1e1b4b;border-color:#fde047">${ic('search')} Find</button>
                <button type="button" class="btn btn-ghost btn-sm" id="stf-anim-toggle" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">${window.PortalMotion?.isEnabled() !== false ? 'Animations: ON' : 'Animations: OFF'}</button>
              </div>
            </div>
            <div class="stu-hub-kpis" id="stf-kpi-row">
              <div class="stu-kpi-glass"><small>Loading</small><strong>…</strong></div>
            </div>
          </div>
        </div>
      </div>

      <div class="stu-act-grid" id="stf-act-cards"></div>

      <div class="card">
        <div class="erp-tabs" id="stf-tabs" role="tablist">
          ${subTabs.map(t => `<button type="button" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="stf-stage" style="margin-top:16px"></div>
      </div>
    `;

    const stage = $('#stf-stage', el);
    let hubOwl = null;
    if (window.SmartOwl) {
      hubOwl = window.SmartOwl.mount($('#stf-owl-stage', el), {
        size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2400, showBubble: false,
      });
    }

    const animBtn = $('#stf-anim-toggle', el);
    if (animBtn && window.PortalMotion) {
      animBtn.onclick = () => {
        const next = window.PortalMotion.toggle();
        animBtn.textContent = next ? 'Animations: ON' : 'Animations: OFF';
        toast(`Portal animations ${next ? 'enabled' : 'disabled'}.`, 'info');
      };
    }

    $('#stf-q-quick-go', el).onclick = () => {
      filterQuery = $('#stf-q-quick', el).value.trim();
      staffPage = 1;
      activeTab = 'master';
      renderTab();
    };

    async function refreshHubMetrics() {
      try {
        dashData = await api('GET', '/api/erp/staff/dashboard');
      } catch (_) {
        dashData = {};
      }
      const d = dashData || {};
      const kpis = [
        { label: 'Total Staff', val: d.total_staff ?? 0 },
        { label: 'Teaching', val: d.teaching_staff ?? 0 },
        { label: 'Non-Teaching', val: d.non_teaching_staff ?? 0 },
        { label: 'Active Staff', val: d.active_staff ?? 0 },
        { label: 'On Leave Today', val: d.on_leave_today ?? 0 },
        { label: 'Pending Leaves', val: d.pending_leaves ?? 0 },
        { label: 'Upcoming Duties', val: d.upcoming_duties ?? 0 },
        { label: 'Retired Staff', val: d.retired_staff ?? 0 },
        { label: 'Incomplete Records', val: d.incomplete_service_records ?? 0 },
      ];
      const kpiRow = $('#stf-kpi-row', el);
      if (kpiRow) {
        kpiRow.innerHTML = kpis.map(k => `<div class="stu-kpi-glass"><small>${esc(k.label)}</small><strong data-count-to="${Number(k.val) || 0}">${esc(String(k.val))}</strong></div>`).join('');
        $$('[data-count-to]', kpiRow).forEach(node => {
          window.PortalMotion?.countUp(node, Number(node.dataset.countTo || 0));
        });
      }

      const cards = [
        {
          id: 'master',
          kind: 'master',
          title: 'Maintain Staff Master Records',
          desc: 'Complete personal, employment, qualification, photo, Excel import & 360° profile.',
          badge: `${d.incomplete_service_records ?? 0} incomplete`,
          count: `${d.active_staff ?? 0} active`,
        },
        {
          id: 'leaves',
          kind: 'leaves',
          title: 'Leave Management & Approval',
          desc: 'Configurable Assam leave types, balances, holiday exclusion, calendar & review queue.',
          badge: `${d.pending_leaves ?? 0} pending`,
          count: `${d.on_leave_today ?? 0} on leave`,
        },
        {
          id: 'duties',
          kind: 'duties',
          title: 'Duty Assignment (Exam & Events)',
          desc: '14 duty categories, multi-staff schedule, conflict override & A4 Duty Order PDF.',
          badge: `${d.duty_categories_count ?? 14} categories`,
          count: `${d.upcoming_duties ?? 0} upcoming`,
        },
        {
          id: 'service',
          kind: 'service',
          title: 'Service Book & Personal Details',
          desc: 'Chronological service book, Principal verification lock, vault & correction requests.',
          badge: `${d.service_pending_verify ?? 0} to verify`,
          count: `${d.retiring_soon_6m ?? 0} retiring <6m`,
        },
        {
          id: 'reports',
          kind: 'reports',
          title: 'Generate Staff Reports',
          desc: 'All 24 institutional registers & custom report builder in Excel, CSV & PDF.',
          badge: 'XLSX · CSV · PDF',
          count: '24 reports',
        },
      ];
      const actGrid = $('#stf-act-cards', el);
      if (actGrid) {
        actGrid.innerHTML = cards.map(c => `
          <button type="button" class="stu-act-card ${activeTab === c.id ? 'active' : ''}" data-act="${c.id}">
            <span class="stu-act-badge">${esc(c.badge)}</span>
            <div class="stu-act-icon">${staffSvg(c.kind)}</div>
            <div class="stu-act-title">${esc(c.title)}</div>
            <div class="stu-act-desc">${esc(c.desc)}</div>
            <div class="stu-act-foot"><span>${esc(c.count)}</span><span>Open →</span></div>
          </button>
        `).join('');
        $$('.stu-act-card', actGrid).forEach(btn => {
          btn.onclick = () => {
            activeTab = btn.dataset.act;
            hubOwl?.setState('guide', { showBubble: false, durationMs: 1200, thenState: 'idle' });
            const msgEl = $('#stf-owl-msg', el);
            if (msgEl) msgEl.textContent = `Opened "${btn.querySelector('.stu-act-title').textContent}"`;
            renderTab();
          };
        });
      }
    }

    // ----------------------------------------------------------------------- Activity 1 Form (Create / Edit Staff)
    function openStaffFormModal(existing = null, onSaved = null) {
      const p = existing || {};
      const isEdit = Boolean(p.id);
      let fam = {};
      try { fam = typeof p.family_nominee === 'object' && p.family_nominee ? p.family_nominee : JSON.parse(p.family_nominee_json || '{}'); } catch (_) { fam = {}; }

      modal({
        title: isEdit ? `Edit Staff Profile · ${p.employee_code}` : 'Register New Staff Member',
        icon: 'user',
        body: `
          <div class="erp-form-grid" style="max-height:70vh;overflow-y:auto;padding-right:4px">
            <h4 style="margin:2px 0 6px;color:#312e81">A. Identification &amp; Contact</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Employee ID / Code</label><input id="sf-code" value="${esc(p.employee_code || '')}" ${isEdit ? 'disabled' : ''} placeholder="Auto-generated if blank"></div>
              <div class="fg"><label>Full Name <span class="req">*</span></label><input id="sf-name" value="${esc(p.full_name || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Name in Assamese (অসমীয়া)</label><input id="sf-name-as" value="${esc(p.full_name_as || '')}" placeholder="অসমীয়া নাম"></div>
              <div class="fg"><label>Gender / Blood Group</label>
                <div style="display:flex;gap:6px">
                  <input id="sf-bg" value="${esc(p.blood_group || '')}" placeholder="Blood Group e.g. O+" style="flex:1">
                  <input id="sf-nat" value="${esc(p.nationality || 'Indian')}" placeholder="Nationality" style="flex:1">
                </div>
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Date of Birth</label><input id="sf-dob" type="date" value="${esc(p.date_of_birth || '')}"></div>
              <div class="fg"><label>Mobile Number</label><input id="sf-phone" value="${esc(p.phone || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Email Address</label><input id="sf-email" type="email" value="${esc(p.email || '')}"></div>
              <div class="fg"><label>Emergency Contact</label><input id="sf-emg" value="${esc(p.emergency_contact || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Present Address</label><input id="sf-paddr" value="${esc(p.present_address || p.address || '')}"></div>
              <div class="fg"><label>Permanent Address</label><input id="sf-permaddr" value="${esc(p.permanent_address || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>District / State</label>
                <div style="display:flex;gap:6px">
                  <input id="sf-dist" value="${esc(p.district || 'Sivasagar')}" placeholder="District" style="flex:1">
                  <input id="sf-state" value="${esc(p.state || 'Assam')}" placeholder="State" style="flex:1">
                </div>
              </div>
              <div class="fg"><label>PIN Code</label><input id="sf-pin" maxlength="6" value="${esc(p.pin_code || '')}" placeholder="785640"></div>
            </div>

            <h4 style="margin:10px 0 6px;color:#312e81">B. Employment &amp; Academic Assignment Details</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Staff Category</label>
                <select id="sf-cat">
                  ${['TEACHING', 'NON_TEACHING', 'ADMINISTRATION', 'SUPPORT'].map(c => `<option value="${c}" ${p.staff_category === c ? 'selected' : ''}>${c}</option>`).join('')}
                </select>
              </div>
              <div class="fg"><label>Designation</label><input id="sf-desig" value="${esc(p.designation || 'Assistant Teacher')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Department</label><input id="sf-dept" value="${esc(p.department || '')}" placeholder="Science, Arts, Office…"></div>
              <div class="fg"><label>Teaching Subject</label><input id="sf-subj" value="${esc(p.specialization_subject || '')}" placeholder="e.g. Mathematics, Assamese"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Academic Qualification</label><input id="sf-qual" value="${esc(p.qualification || '')}" placeholder="e.g. M.Sc., B.A."></div>
              <div class="fg"><label>Professional Qualification</label><input id="sf-pqual" value="${esc(p.prof_qualification || '')}" placeholder="e.g. B.Ed., D.El.Ed."></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Employment Type</label>
                <select id="sf-empt">
                  ${['REGULAR', 'CONTRACTUAL', 'PART_TIME', 'DEPUTATION'].map(c => `<option value="${c}" ${p.employment_type === c ? 'selected' : ''}>${c}</option>`).join('')}
                </select>
              </div>
              <div class="fg"><label>Appointment Type</label>
                <select id="sf-appt">
                  ${['SUBSTANTIVE', 'CONTRACTUAL', 'ADHOC', 'FIXED_PAY', 'DEPUTATION', 'PART_TIME', 'HONORARY'].map(c => `<option value="${c}" ${p.appointment_type === c ? 'selected' : ''}>${c}</option>`).join('')}
                </select>
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Date of Appointment</label><input id="sf-doa" type="date" value="${esc(p.date_of_appointment || '')}"></div>
              <div class="fg"><label>Date of Joining Service</label><input id="sf-doj" type="date" value="${esc(p.date_of_joining || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Joining Date (Present School)</label><input id="sf-dojs" type="date" value="${esc(p.date_of_joining_school || '')}"></div>
              <div class="fg"><label>Retirement Date <button type="button" class="btn btn-ghost btn-sm" id="sf-calc-ret" style="padding:1px 6px;font-size:11px">Calc Age 60</button></label><input id="sf-dor" type="date" value="${esc(p.date_of_retirement || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Pay Scale / Level</label><input id="sf-payl" value="${esc(p.pay_scale_level || '')}" placeholder="e.g. Pay Band-3 / Level 10"></div>
              <div class="fg"><label>Current Basic Pay (Rs)</label><input id="sf-bpay" type="number" min="0" value="${esc(String(p.current_basic_pay || 0))}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Max Weekly Periods</label><input id="sf-maxp" type="number" min="1" max="48" value="${esc(String(p.max_weekly_periods || 30))}"></div>
              <div class="fg"><label>Academic Role / Responsibilities</label><input id="sf-arole" value="${esc(p.academic_role || p.additional_responsibilities || '')}"></div>
            </div>

            <h4 style="margin:10px 0 6px;color:#312e81">C. Administrative, Statutory &amp; Nominee Details (Restricted)</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Service Book Number</label><input id="sf-sbno" value="${esc(p.service_book_no || '')}"></div>
              <div class="fg"><label>Employee File Number</label><input id="sf-fileno" value="${esc(p.employee_file_no || '')}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>PAN Number</label><input id="sf-pan" value="${esc(p.sensitive_restricted ? (p.pan_masked || '') : (p.pan_no || ''))}" placeholder="10-char PAN (masked for non-Principal)"></div>
              <div class="fg"><label>PRAN / Pension Identifier</label><input id="sf-pran" value="${esc(p.sensitive_restricted ? (p.pran_masked || '') : (p.pran_no || ''))}"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Bank Name &amp; IFSC</label>
                <div style="display:flex;gap:6px">
                  <input id="sf-bname" value="${esc(p.bank_name || '')}" placeholder="Bank Name" style="flex:1">
                  <input id="sf-ifsc" value="${esc(p.sensitive_restricted ? (p.bank_ifsc_masked || '') : (p.bank_ifsc || ''))}" placeholder="IFSC" style="flex:1">
                </div>
              </div>
              <div class="fg"><label>Bank Account Number</label><input id="sf-bac" value="${esc(p.sensitive_restricted ? (p.bank_account_masked || '') : (p.bank_account_no || ''))}" placeholder="Restricted"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Nominee Name &amp; Relation</label>
                <div style="display:flex;gap:6px">
                  <input id="sf-nom" value="${esc(fam.nominee_name || '')}" placeholder="Nominee Name" style="flex:1">
                  <input id="sf-nomrel" value="${esc(fam.relation || '')}" placeholder="Relation" style="flex:1">
                </div>
              </div>
              <div class="fg"><label>Remarks / Notes</label><input id="sf-notes" value="${esc(p.notes || '')}"></div>
            </div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-ghost" id="sf-cancel">Cancel</button>
            <button type="button" class="btn btn-primary" id="sf-save">${ic('check')} ${isEdit ? 'Save Changes' : 'Register Staff'}</button>
          </div>
        `,
        onOpen: (f, close) => {
          $('#sf-cancel', f).onclick = () => close();
          $('#sf-calc-ret', f).onclick = () => {
            const ret = calcAssamRetireDate($('#sf-dob', f).value);
            if (!ret) { toast('Enter Date of Birth first.', 'warn'); return; }
            $('#sf-dor', f).value = ret;
            toast(`Suggested Assam age-60 retirement date: ${ret} (verify before saving).`, 'info');
          };
          $('#sf-save', f).onclick = async () => {
            const payload = {
              employee_code: $('#sf-code', f).value.trim(),
              full_name: $('#sf-name', f).value.trim(),
              full_name_as: $('#sf-name-as', f).value.trim(),
              blood_group: $('#sf-bg', f).value.trim(),
              nationality: $('#sf-nat', f).value.trim() || 'Indian',
              date_of_birth: $('#sf-dob', f).value,
              phone: $('#sf-phone', f).value.trim(),
              email: $('#sf-email', f).value.trim(),
              emergency_contact: $('#sf-emg', f).value.trim(),
              present_address: $('#sf-paddr', f).value.trim(),
              permanent_address: $('#sf-permaddr', f).value.trim(),
              district: $('#sf-dist', f).value.trim(),
              state: $('#sf-state', f).value.trim(),
              pin_code: $('#sf-pin', f).value.trim(),
              staff_category: $('#sf-cat', f).value,
              designation: $('#sf-desig', f).value.trim(),
              department: $('#sf-dept', f).value.trim(),
              specialization_subject: $('#sf-subj', f).value.trim(),
              qualification: $('#sf-qual', f).value.trim(),
              prof_qualification: $('#sf-pqual', f).value.trim(),
              employment_type: $('#sf-empt', f).value,
              appointment_type: $('#sf-appt', f).value,
              date_of_appointment: $('#sf-doa', f).value,
              date_of_joining: $('#sf-doj', f).value,
              date_of_joining_school: $('#sf-dojs', f).value,
              date_of_retirement: $('#sf-dor', f).value,
              pay_scale_level: $('#sf-payl', f).value.trim(),
              current_basic_pay: Number($('#sf-bpay', f).value || 0),
              max_weekly_periods: Number($('#sf-maxp', f).value || 30),
              academic_role: $('#sf-arole', f).value.trim(),
              service_book_no: $('#sf-sbno', f).value.trim(),
              employee_file_no: $('#sf-fileno', f).value.trim(),
              pan_no: $('#sf-pan', f).value.trim(),
              pran_no: $('#sf-pran', f).value.trim(),
              bank_name: $('#sf-bname', f).value.trim(),
              bank_ifsc: $('#sf-ifsc', f).value.trim(),
              bank_account_no: $('#sf-bac', f).value.trim(),
              family_nominee: { nominee_name: $('#sf-nom', f).value.trim(), relation: $('#sf-nomrel', f).value.trim() },
              notes: $('#sf-notes', f).value.trim(),
            };
            try {
              const res = isEdit
                ? await api('PUT', `/api/erp/staff/${p.id}`, payload)
                : await api('POST', '/api/erp/staff', payload);
              close();
              toast(isEdit ? 'Staff profile updated cleanly.' : `Registered ${res.profile.full_name} (${res.profile.employee_code}).`, 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Staff Profile Saved', message: res.profile.full_name });
              await refreshHubMetrics();
              if (onSaved) await onSaved(res.profile.id);
              else await renderTab();
            } catch (ex) {
              toast(ex.message, 'error');
            }
          };
        },
      });
    }

    // ----------------------------------------------------------------------- 360° Staff Profile Modal
    async function openStaffProfileModal(staffId) {
      const d = await api('GET', `/api/erp/staff/${staffId}`);
      const p = d.profile;
      const imp = d.timetable_impact || {};
      const hist = d.service_history || [];
      const leaves = d.leave_history || [];
      const balances = d.leave_balances || [];
      const duties = d.duty_history || [];
      const docs = d.documents || [];
      const att = d.attendance_summary || {};
      const audits = d.audit_trail || [];

      modal({
        title: `${p.full_name} · ${p.employee_code}`,
        icon: 'briefcase',
        body: `
          <div style="max-height:74vh;overflow-y:auto;padding-right:4px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px;padding:12px;border-radius:14px;background:linear-gradient(135deg,#eef2ff,#f5f3ff);border:1px solid #c7d2fe">
              <div style="display:flex;align-items:center;gap:12px">
                ${avatarHtml(p, true)}
                <div>
                  <h3 style="margin:0;color:#1e1b4b">${esc(p.full_name)} ${p.full_name_as ? `<small style="font-weight:500">(${esc(p.full_name_as)})</small>` : ''}</h3>
                  <div style="margin-top:4px;display:flex;gap:6px;flex-wrap:wrap">
                    <span class="badge indigo">${esc(p.staff_category)}</span>
                    <span class="badge ${statusBadgeCls(p.service_status)}">${esc(p.service_status)}</span>
                    <span class="badge">${esc(p.designation || '—')}</span>
                    <span class="badge ${p.completeness_pct >= 85 ? 'green' : 'amber'}">${p.completeness_pct || 0}% Complete</span>
                    ${p.is_archived ? '<span class="badge red">ARCHIVED</span>' : ''}
                  </div>
                </div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="sp-edit-btn">${ic('edit')} Edit Profile</button>` : ''}
                ${canWrite ? `<label class="btn btn-ghost btn-sm" style="cursor:pointer">${ic('upload')} Photo<input type="file" id="sp-photo-inp" accept=".png,.jpg,.jpeg" class="hidden"></label>` : ''}
                ${isPrincipal ? (p.is_archived
                  ? `<button type="button" class="btn btn-primary btn-sm" id="sp-rest-btn">Restore</button>`
                  : `<button type="button" class="btn btn-danger btn-sm" id="sp-arch-btn">Archive</button>`) : ''}
              </div>
            </div>

            <div class="grid g-2" style="gap:10px;margin-bottom:12px;font-size:13px">
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px;color:#312e81">Personal &amp; Contact</h4>
                <div><b>DOB:</b> ${esc(p.date_of_birth || '—')} · <b>Blood:</b> ${esc(p.blood_group || '—')}</div>
                <div><b>Mobile:</b> ${esc(p.phone || '—')} · <b>Email:</b> ${esc(p.email || '—')}</div>
                <div><b>Emergency:</b> ${esc(p.emergency_contact || '—')}</div>
                <div><b>Present:</b> ${esc(p.present_address || p.address || '—')}</div>
                <div><b>District/PIN:</b> ${esc(p.district || '—')}, ${esc(p.state || 'Assam')} ${esc(p.pin_code || '')}</div>
              </div>
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px;color:#312e81">Employment, Pay &amp; Restricted IDs</h4>
                <div><b>Qualification:</b> ${esc(p.qualification || '—')} ${p.prof_qualification ? `(${esc(p.prof_qualification)})` : ''}</div>
                <div><b>Joining / Appt:</b> ${esc(p.date_of_joining || '—')} · <b>Retire:</b> ${esc(p.date_of_retirement || '—')}</div>
                <div><b>Pay Level:</b> ${esc(p.pay_scale_level || '—')} · <b>Basic:</b> Rs ${esc(String(p.current_basic_pay || 0))}</div>
                <div><b>Service Book / File:</b> ${esc(p.service_book_no || '—')} / ${esc(p.employee_file_no || '—')}</div>
                <div><b>PAN:</b> <code>${esc(p.pan_masked || '—')}</code> · <b>PRAN:</b> <code>${esc(p.pran_masked || '—')}</code> · <b>Bank:</b> <code>${esc(p.bank_account_masked || '—')}</code></div>
              </div>
            </div>

            <div class="card" style="padding:12px;background:#fffbeb;border-color:#fde68a;margin-bottom:12px">
              <div style="font-weight:700;color:#92400e;margin-bottom:4px">Timetable Impact &amp; Attendance Summary</div>
              <div style="font-size:13px">
                Subjects Assigned: <b>${imp.assignments_count || 0}</b> · Weekly Periods: <b>${imp.weekly_periods || 0}</b> · Scheduled: <b>${imp.scheduled_slots || 0}</b>
                · Staff Attendance Days: <b>${att.days_marked || 0}</b> (Present: <b>${att.present || 0}</b>, Leave: <b>${att.on_leave || 0}</b>)
              </div>
            </div>

            <div class="grid g-2" style="gap:10px;margin-bottom:12px">
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px">Leave History (${leaves.length}) &amp; Balances (${balances.length})</h4>
                <div class="table-wrap">
                  <table class="tbl">
                    <thead><tr><th>Dates</th><th>Type</th><th>Days</th><th>Status</th></tr></thead>
                    <tbody>
                      ${leaves.length ? leaves.slice(0, 8).map(l => `<tr><td>${esc(l.start_date)} → ${esc(l.end_date)}</td><td>${esc(l.leave_type)}</td><td>${l.days_count}</td><td><span class="badge ${statusBadgeCls(l.status)}">${esc(l.status)}</span></td></tr>`).join('') : '<tr><td colspan="4" class="muted">No leave records.</td></tr>'}
                    </tbody>
                  </table>
                </div>
              </div>
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px">Official Duties (${duties.length})</h4>
                <div class="table-wrap">
                  <table class="tbl">
                    <thead><tr><th>Date</th><th>Category</th><th>Title</th></tr></thead>
                    <tbody>
                      ${duties.length ? duties.slice(0, 8).map(dt => `<tr><td>${esc(dt.start_date)}</td><td><span class="badge indigo">${esc(dt.duty_category)}</span></td><td>${esc(dt.title)}</td></tr>`).join('') : '<tr><td colspan="3" class="muted">No duties recorded.</td></tr>'}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            <div class="card" style="padding:12px;margin-bottom:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <h4 style="margin:0">Uploaded Documents Vault (${docs.length})</h4>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="sp-doc-up">${ic('upload')} Upload Document</button>` : ''}
              </div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Category</th><th>File Name</th><th style="text-align:right">Download</th></tr></thead>
                  <tbody>
                    ${docs.length ? docs.map(doc => `<tr><td><span class="badge">${esc(doc.document_category)}</span></td><td>${esc(doc.original_name)}</td><td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm sp-doc-dl" data-id="${doc.id}" data-name="${esc(doc.original_name)}">Download</button></td></tr>`).join('') : '<tr><td colspan="3" class="muted">No documents uploaded.</td></tr>'}
                  </tbody>
                </table>
              </div>
            </div>

            <h4 style="margin:6px 0">Service Book History (${hist.length}) &amp; Recent Audits (${audits.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Effective</th><th>Entry Type</th><th>Details / Order</th><th>Verification</th></tr></thead>
                <tbody>
                  ${hist.map(h => `<tr><td>${esc(h.effective_date)}</td><td><span class="badge">${esc(h.event_type)}</span></td><td>${esc(h.old_value ? `${h.old_value} → ${h.new_value}` : (h.new_value || '—'))} <span class="muted">${h.order_no ? `(${esc(h.order_no)})` : ''} ${esc(h.remarks || '')}</span></td><td><span class="badge ${statusBadgeCls(h.verification_status)}">${esc(h.verification_status || 'VERIFIED')}</span></td></tr>`).join('')}
                </tbody>
              </table>
            </div>
          </div>
        `,
        onOpen: (f, close) => {
          const editBtn = $('#sp-edit-btn', f);
          if (editBtn) editBtn.onclick = () => { close(); openStaffFormModal(p, id => openStaffProfileModal(id)); };

          const phInp = $('#sp-photo-inp', f);
          if (phInp) {
            phInp.onchange = async () => {
              const file = phInp.files[0];
              if (!file) return;
              try {
                const b64 = await readFileBase64(file);
                await api('POST', `/api/erp/staff/${staffId}/photo`, { filename: file.name, content_base64: b64 });
                close();
                toast('Staff photograph updated.', 'success');
                openStaffProfileModal(staffId);
              } catch (ex) { toast(ex.message, 'error'); }
            };
          }

          const archBtn = $('#sp-arch-btn', f);
          if (archBtn) {
            archBtn.onclick = async () => {
              const rsn = window.prompt('Reason for archiving retired/inactive staff record:');
              if (!rsn || rsn.trim().length < 3) return;
              try {
                await api('POST', `/api/erp/staff/${staffId}/archive`, { reason: rsn.trim() });
                close();
                toast('Staff record archived.', 'success');
                refreshHubMetrics();
                renderTab();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          }

          const restBtn = $('#sp-rest-btn', f);
          if (restBtn) {
            restBtn.onclick = async () => {
              try {
                await api('POST', `/api/erp/staff/${staffId}/restore`, { reason: 'Restored by Principal' });
                close();
                toast('Staff record restored.', 'success');
                refreshHubMetrics();
                renderTab();
              } catch (ex) { toast(ex.message, 'error'); }
            };
          }

          const upBtn = $('#sp-doc-up', f);
          if (upBtn) {
            upBtn.onclick = () => {
              close();
              openUploadDocModal(staffId);
            };
          }
          $$('.sp-doc-dl', f).forEach(b => {
            b.onclick = e => download(`/api/erp/staff/documents/${b.dataset.id}/download`, e.currentTarget, b.dataset.name || 'staff_doc');
          });
        },
      });
    }

    function openUploadDocModal(preStaffId = null) {
      modal({
        title: 'Upload Staff Vault Document',
        icon: 'upload',
        body: `
          <div class="erp-form-grid">
            <div class="fg"><label>Staff ID</label><input id="ud-sid" type="number" value="${preStaffId || ''}" placeholder="Enter Staff numeric ID"></div>
            <div class="fg"><label>Document Type</label>
              <select id="ud-cat">
                <option value="APPOINTMENT">Appointment Order</option>
                <option value="JOINING_REPORT">Joining Report</option>
                <option value="QUALIFICATION">Qualification Certificate</option>
                <option value="PROMOTION">Promotion Order</option>
                <option value="TRANSFER">Transfer / Release Order</option>
                <option value="PAY_REVISION">Pay Revision / Fixation Order</option>
                <option value="TRAINING">Training Certificate</option>
                <option value="SERVICE_DOC">Service Book Document</option>
                <option value="ID_PROOF">ID / PAN / Verification</option>
              </select>
            </div>
            <div class="fg"><label>File (PDF, PNG, JPG, DOCX, XLSX)</label><input id="ud-file" type="file" accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-primary" id="ud-go">${ic('upload')} Upload to Vault</button>
          </div>
        `,
        onOpen: (f, close) => {
          $('#ud-go', f).onclick = async () => {
            const file = $('#ud-file', f).files[0];
            const sid = Number($('#ud-sid', f).value || 0);
            if (!sid || !file) { toast('Select a staff ID and file.', 'warn'); return; }
            try {
              const b64 = await readFileBase64(file);
              await api('POST', `/api/erp/staff/${sid}/documents`, {
                filename: file.name, mime_type: file.type, doc_type: $('#ud-cat', f).value, content_base64: b64,
              });
              close();
              toast('Staff document uploaded to private vault.', 'success');
              refreshHubMetrics();
              renderTab();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        },
      });
    }

    function openBulkImportModal() {
      modal({
        title: 'Bulk Import Staff via Excel / CSV',
        icon: 'upload',
        body: `
          <div class="erp-form-grid">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <span class="muted" style="font-size:12.5px">Download template, fill columns, preview duplicates, then commit.</span>
              <button type="button" class="btn btn-ghost btn-sm" id="imp-tpl">${ic('download')} Download Template</button>
            </div>
            <div class="fg"><label>Choose .xlsx or .csv File</label><input id="imp-file" type="file" accept=".xlsx,.csv"></div>
            <div class="fg"><label>Duplicate Employee Code Handling</label>
              <select id="imp-dup"><option value="skip">Skip Existing Employee Codes</option><option value="update">Update Existing Staff Profiles</option></select>
            </div>
            <div id="imp-res"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-ghost" id="imp-prev">Dry-Run Preview</button>
            <button type="button" class="btn btn-primary" id="imp-go" disabled>${ic('check')} Commit Import</button>
          </div>
        `,
        onOpen: (f, close) => {
          $('#imp-tpl', f).onclick = e => download('/api/erp/staff/template', e.currentTarget, 'ERP_Staff_Import_Template.xlsx');
          const runImport = async (commit) => {
            const file = $('#imp-file', f).files[0];
            if (!file) { toast('Choose an Excel or CSV file first.', 'warn'); return; }
            try {
              const b64 = await readFileBase64(file);
              const out = await api('POST', '/api/erp/staff/import', {
                filename: file.name, content_base64: b64, commit, duplicate_strategy: $('#imp-dup', f).value,
              });
              const sum = out.summary || {};
              $('#imp-res', f).innerHTML = `<div class="card" style="padding:10px;background:#eef2ff;font-size:12.5px">Valid: <b>${sum.valid || 0}</b> · Duplicates: <b>${sum.duplicates || 0}</b> · Invalid: <b>${sum.invalid || 0}</b></div>`;
              if (!commit) {
                $('#imp-go', f).disabled = false;
                toast('Dry-run validation ready.', 'info');
              } else {
                close();
                toast(`Staff import completed (${out.inserted} added, ${out.updated} updated).`, 'success');
                refreshHubMetrics();
                renderTab();
              }
            } catch (ex) { toast(ex.message, 'error'); }
          };
          $('#imp-prev', f).onclick = () => runImport(false);
          $('#imp-go', f).onclick = () => runImport(true);
        },
      });
    }

    // ----------------------------------------------------------------------- Render Submodule 0: Hub Overview
    async function renderHubTab() {
      const d = dashData || {};
      const ret = d.retiring_list || [];
      const inc = d.incomplete_list || [];
      stage.innerHTML = `
        <div class="grid g-2" style="gap:14px">
          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">${ic('alert')} Incomplete Staff &amp; Service Records (${inc.length})</h4>
              <button type="button" class="btn btn-ghost btn-sm" id="hub-go-inc">Open Filter →</button>
            </div>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Staff</th><th>Completion</th><th>Missing Items</th><th style="text-align:right">Open</th></tr></thead>
                <tbody>
                  ${inc.length ? inc.map(x => `
                    <tr>
                      <td><b>${esc(x.full_name)}</b><div class="muted" style="font-size:11px">${esc(x.employee_code)}</div></td>
                      <td><b>${x.completeness_pct}%</b></td>
                      <td style="font-size:12px">${esc((x.gaps || []).join(', '))}</td>
                      <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm hub-open-stf" data-id="${x.id}">Open</button></td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">All active staff records are 100% complete.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" style="margin:0;padding:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <h4 style="margin:0">${ic('clock')} Upcoming Superannuation / Retirements</h4>
              <button type="button" class="btn btn-ghost btn-sm" id="hub-go-srv">Service Book →</button>
            </div>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Emp Code</th><th>Name &amp; Designation</th><th>Retirement Date</th></tr></thead>
                <tbody>
                  ${ret.length ? ret.map(r => `
                    <tr>
                      <td><code>${esc(r.employee_code)}</code></td>
                      <td><b>${esc(r.full_name)}</b><div class="muted" style="font-size:11px">${esc(r.designation || '')}</div></td>
                      <td><b>${esc(r.date_of_retirement)}</b></td>
                    </tr>
                  `).join('') : '<tr><td colspan="3" class="muted">No upcoming retirement dates configured yet.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);
      $('#hub-go-inc', stage).onclick = () => { incompleteOnly = true; activeTab = 'master'; renderTab(); };
      $('#hub-go-srv', stage).onclick = () => { activeTab = 'service'; renderTab(); };
      $$('.hub-open-stf', stage).forEach(b => { b.onclick = () => openStaffProfileModal(b.dataset.id); });
    }

    // ----------------------------------------------------------------------- Render Submodule 1: Staff Master Records
    async function renderMasterTab() {
      const qs = new URLSearchParams({
        page: String(staffPage),
        page_size: '40',
        sort_by: filterSortBy,
        sort_dir: filterSortDir,
      });
      if (filterCat) qs.set('category', filterCat);
      if (filterEmpType) qs.set('employment_type', filterEmpType);
      if (filterStatus) qs.set('service_status', filterStatus);
      if (filterQuery) qs.set('q', filterQuery);
      if (showArchived) qs.set('include_archived', '1');
      if (incompleteOnly) qs.set('incomplete_only', '1');

      const res = await api('GET', `/api/erp/staff?${qs.toString()}`);
      const items = res.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <select id="sm-cat"><option value="">All Categories</option>${['TEACHING', 'NON_TEACHING', 'ADMINISTRATION', 'SUPPORT'].map(c => `<option value="${c}" ${filterCat === c ? 'selected' : ''}>${c}</option>`).join('')}</select>
            <select id="sm-et"><option value="">All Emp Types</option>${['REGULAR', 'CONTRACTUAL', 'PART_TIME', 'DEPUTATION'].map(c => `<option value="${c}" ${filterEmpType === c ? 'selected' : ''}>${c}</option>`).join('')}</select>
            <select id="sm-st"><option value="">All Statuses</option>${['ACTIVE', 'ON_LEAVE', 'TRANSFERRED', 'RETIRED', 'RESIGNED'].map(c => `<option value="${c}" ${filterStatus === c ? 'selected' : ''}>${c}</option>`).join('')}</select>
            <select id="sm-sort">
              <option value="default" ${filterSortBy === 'default' ? 'selected' : ''}>Sort: Default</option>
              <option value="name" ${filterSortBy === 'name' ? 'selected' : ''}>Name</option>
              <option value="code" ${filterSortBy === 'code' ? 'selected' : ''}>Emp Code</option>
              <option value="joining" ${filterSortBy === 'joining' ? 'selected' : ''}>Joining Date</option>
              <option value="retirement" ${filterSortBy === 'retirement' ? 'selected' : ''}>Retirement Date</option>
              <option value="load" ${filterSortBy === 'load' ? 'selected' : ''}>Weekly Load</option>
            </select>
            <input id="sm-q" value="${esc(filterQuery)}" placeholder="Search name, code, subject…">
            <label class="fg-check"><input type="checkbox" id="sm-arch" ${showArchived ? 'checked' : ''}> Archived</label>
            <label class="fg-check"><input type="checkbox" id="sm-inc" ${incompleteOnly ? 'checked' : ''}> Incomplete</label>
            <button type="button" class="btn btn-primary btn-sm" id="sm-fgo">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${canApproveLeave ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-asg-btn">${ic('link')} Subject Assign</button>` : ''}
            ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sm-imp-btn">${ic('upload')} Bulk Import</button>` : ''}
            <button type="button" class="btn btn-ghost btn-sm" id="sm-exp-btn">${ic('download')} Export XLSX</button>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="sm-add-btn">${ic('plus')} New Staff</button>` : ''}
          </div>
        </div>

        <div class="muted" style="font-size:12px;margin-bottom:8px">Showing <b>${items.length}</b> of <b>${res.total || 0}</b> staff record(s) (sensitive PAN/Bank masked).</div>

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Staff</th><th>Code</th><th>Category / Dept</th><th>Load</th><th>Completeness</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead>
            <tbody>
              ${items.length ? items.map(s => `
                <tr>
                  <td>
                    <div style="display:flex;align-items:center;gap:8px">
                      ${avatarHtml(s)}
                      <div>
                        <b>${esc(s.full_name)}</b> ${s.full_name_as ? `<small class="muted">(${esc(s.full_name_as)})</small>` : ''}
                        <div class="muted" style="font-size:11.5px">${esc(s.designation || '—')} ${s.qualification ? `· ${esc(s.qualification)}` : ''}</div>
                      </div>
                    </div>
                  </td>
                  <td><code>${esc(s.employee_code)}</code><div class="muted" style="font-size:11px">${esc(s.service_book_no || 'No SB#')}</div></td>
                  <td><span class="badge">${esc(s.staff_category)}</span><div class="muted" style="font-size:11.5px">${esc(s.department || '—')} ${s.specialization_subject ? `· ${esc(s.specialization_subject)}` : ''}</div></td>
                  <td><b>${s.weekly_load || 0}</b> / ${s.max_weekly_periods || 30}</td>
                  <td>
                    <div class="stf-progress-bar"><div class="stf-progress-fill" style="width:${s.completeness_pct || 0}%"></div></div>
                    <small style="margin-left:4px"><b>${s.completeness_pct || 0}%</b></small>
                  </td>
                  <td><span class="badge ${statusBadgeCls(s.service_status)}">${esc(s.service_status)}</span>${s.is_archived ? ' <span class="badge red">ARCH</span>' : ''}</td>
                  <td style="text-align:right;white-space:nowrap">
                    <button type="button" class="btn btn-ghost btn-sm sm-prof" data-id="${s.id}">Profile</button>
                    ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm sm-edit" data-id="${s.id}">Edit</button>` : ''}
                  </td>
                </tr>
              `).join('') : '<tr><td colspan="7" class="muted">No staff records match current filters.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      $('#sm-fgo', stage).onclick = () => {
        filterCat = $('#sm-cat', stage).value;
        filterEmpType = $('#sm-et', stage).value;
        filterStatus = $('#sm-st', stage).value;
        filterSortBy = $('#sm-sort', stage).value;
        filterQuery = $('#sm-q', stage).value.trim();
        showArchived = $('#sm-arch', stage).checked;
        incompleteOnly = $('#sm-inc', stage).checked;
        staffPage = 1;
        renderMasterTab();
      };
      $('#sm-exp-btn', stage).onclick = e => download('/api/erp/staff/export', e.currentTarget, 'Fuleswari_EduPortal_Staff_Directory.xlsx');
      const addB = $('#sm-add-btn', stage); if (addB) addB.onclick = () => openStaffFormModal(null);
      const impB = $('#sm-imp-btn', stage); if (impB) impB.onclick = openBulkImportModal;
      const asgB = $('#sm-asg-btn', stage);
      if (asgB) {
        asgB.onclick = async () => {
          const [tRes, subRes, secRes] = await Promise.all([
            api('GET', '/api/erp/staff?category=TEACHING&service_status=ACTIVE'),
            api('GET', '/api/subjects'),
            api('GET', '/api/sections'),
          ]);
          modal({
            title: 'Validated Teacher-to-Subject Assignment',
            icon: 'link',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Teaching Staff</label><select id="va-stf">${(tRes.items || []).map(x => `<option value="${x.id}">${esc(x.full_name)} (${x.weekly_load || 0}/${x.max_weekly_periods || 30})</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Subject</label><select id="va-sub">${(subRes.items || []).map(x => `<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></div>
                  <div class="fg"><label>Section</label><select id="va-sec">${(secRes.items || []).map(x => `<option value="${x.id}">${esc(x.label)}</option>`).join('')}</select></div>
                </div>
                <div class="fg"><label>Periods / Week</label><input id="va-ppw" type="number" min="1" max="48" value="6"></div>
                <label class="fg-check"><input type="checkbox" id="va-rep" checked> Replace existing teacher if subject already assigned</label>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px"><button type="button" class="btn btn-primary" id="va-go">Save Assignment</button></div>
            `,
            onOpen: (f, close) => {
              $('#va-go', f).onclick = async () => {
                try {
                  const out = await api('POST', '/api/erp/staff/assign-subject', {
                    staff_id: Number($('#va-stf', f).value),
                    subject_id: Number($('#va-sub', f).value),
                    section_id: Number($('#va-sec', f).value),
                    periods_per_week: Number($('#va-ppw', f).value || 6),
                    replace_existing: $('#va-rep', f).checked,
                  });
                  close();
                  toast(out.overload_warning || 'Subject assignment saved & validated.', out.overload_warning ? 'warn' : 'success');
                  renderMasterTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
      $$('.sm-prof', stage).forEach(b => { b.onclick = () => openStaffProfileModal(b.dataset.id); });
      $$('.sm-edit', stage).forEach(b => {
        b.onclick = async () => {
          const det = await api('GET', `/api/erp/staff/${b.dataset.id}`);
          openStaffFormModal(det.profile);
        };
      });
    }

    // ----------------------------------------------------------------------- Render Submodule 2: Leave Management
    async function renderLeavesTab() {
      const [lvDash, staffRes, balRes] = await Promise.all([
        api('GET', '/api/erp/leaves/dashboard'),
        api('GET', '/api/erp/staff?service_status=ACTIVE&page_size=250'),
        api('GET', '/api/erp/leaves/balances'),
      ]);
      const counts = lvDash.counts || {};
      const leaves = lvDash.items || [];
      const ltypes = lvDash.types || [];
      const cal = lvDash.calendar || [];
      const activeStaff = staffRes.items || [];
      const balances = balRes.items || [];
      const today = lvDash.today || new Date().toISOString().slice(0, 10);

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <span class="badge amber">Pending: ${counts.pending || 0}</span>
            <span class="badge green">Approved: ${counts.approved || 0}</span>
            <span class="badge indigo">On Leave Today: ${counts.on_leave_today || 0}</span>
            <span class="badge">Drafts: ${counts.draft || 0} · Returned: ${counts.returned || 0} · Rejected: ${counts.rejected || 0}</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm" id="lv-cfg-type">${ic('settings')} Leave Types (${ltypes.length})</button>` : ''}
            ${isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm" id="lv-set-bal">${ic('plus')} Set Leave Balance</button>` : ''}
          </div>
        </div>

        ${canWrite ? `
          <div class="card" style="padding:14px;background:#f8fafc;margin-bottom:14px">
            <h4 style="margin:0 0 8px">${ic('plus')} Apply / Save Draft Staff Leave</h4>
            <div class="grid g-4" style="gap:8px;margin-bottom:8px">
              <div class="fg"><label>Staff Member</label><select id="lv-stf">${activeStaff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select></div>
              <div class="fg"><label>Leave Type</label><select id="lv-tp">${ltypes.filter(x => x.is_active).map(lt => `<option value="${esc(lt.code)}">${esc(lt.name)}</option>`).join('')}</select></div>
              <div class="fg"><label>From Date</label><input id="lv-sd" type="date" value="${today}"></div>
              <div class="fg"><label>To Date</label><input id="lv-ed" type="date" value="${today}"></div>
            </div>
            <div class="grid g-4" style="gap:8px;margin-bottom:8px">
              <div class="fg"><label>Reliever / Alternate</label><select id="lv-rel"><option value="">— Optional Reliever —</option>${activeStaff.map(s => `<option value="${s.id}">${esc(s.full_name)}</option>`).join('')}</select></div>
              <div class="fg"><label>Address During Leave</label><input id="lv-addr" placeholder="Address"></div>
              <div class="fg"><label>Contact During Leave</label><input id="lv-cont" placeholder="Phone"></div>
              <div class="fg"><label>Reason <span class="req">*</span></label><input id="lv-rsn" placeholder="Reason for leave"></div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <label class="fg-check"><input type="checkbox" id="lv-exhw" checked> Exclude Sundays &amp; school holidays from days count</label>
              <div style="display:flex;gap:8px">
                <button type="button" class="btn btn-ghost btn-sm" id="lv-draft">Save Draft</button>
                <button type="button" class="btn btn-primary btn-sm" id="lv-sub">${ic('check')} Submit Application</button>
              </div>
            </div>
          </div>
        ` : ''}

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Leave Applications Queue &amp; Register (${leaves.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Staff</th><th>Type &amp; Days</th><th>Dates &amp; Reliever</th><th>Reason</th><th>Status</th><th style="text-align:right">Workflow Actions</th></tr></thead>
              <tbody>
                ${leaves.length ? leaves.map(l => `
                  <tr>
                    <td><b>${esc(l.full_name)}</b><div class="muted" style="font-size:11px">${esc(l.employee_code)} · ${esc(l.designation || '')}</div></td>
                    <td><span class="badge indigo">${esc(l.leave_type_name || l.leave_type)}</span><div><b>${l.days_count}</b> day(s)</div></td>
                    <td>${esc(l.start_date)} → ${esc(l.end_date)}<div class="muted" style="font-size:11px">${l.reliever_name ? `Reliever: ${esc(l.reliever_name)}` : ''}</div></td>
                    <td>${esc(l.reason)}</td>
                    <td><span class="badge ${statusBadgeCls(l.status)}">${esc(l.status)}</span>${l.review_note ? `<div class="muted" style="font-size:11px">${esc(l.review_note)}</div>` : ''}</td>
                    <td style="text-align:right;white-space:nowrap">
                      ${['PENDING', 'SUBMITTED'].includes(l.status) && canApproveLeave ? `
                        <button type="button" class="btn btn-primary btn-sm lv-act" data-id="${l.id}" data-dec="APPROVED">Approve</button>
                        <button type="button" class="btn btn-ghost btn-sm lv-act" data-id="${l.id}" data-dec="RETURNED">Return</button>
                        <button type="button" class="btn btn-danger btn-sm lv-act" data-id="${l.id}" data-dec="REJECTED">Reject</button>
                      ` : ''}
                      ${['DRAFT', 'RETURNED'].includes(l.status) && canWrite ? `<button type="button" class="btn btn-primary btn-sm lv-resub" data-id="${l.id}">Submit</button> ` : ''}
                      ${['DRAFT', 'PENDING', 'RETURNED'].includes(l.status) || (l.status === 'APPROVED' && isPrincipal) ? `<button type="button" class="btn btn-ghost btn-sm lv-can" data-id="${l.id}">Cancel</button>` : ''}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="6" class="muted">No leave applications recorded.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="grid g-2" style="gap:14px">
          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Upcoming Approved Leave Calendar (${cal.length})</h4>
            ${cal.length ? `<div class="stf-calendar-grid">${cal.slice(0, 8).map(c => `<div class="stf-cal-card"><b>${esc(c.full_name)}</b><div class="muted" style="font-size:12px">${esc(c.leave_type)} · ${c.days_count}d</div><div style="font-size:12px;margin-top:4px">${esc(c.start_date)} → ${esc(c.end_date)}</div></div>`).join('')}</div>` : '<p class="muted">No upcoming approved leaves scheduled.</p>'}
          </div>
          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Configured Staff Leave Balances (${balances.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Staff</th><th>Type</th><th>Alloc+CF</th><th>Used</th><th>Balance</th></tr></thead>
                <tbody>
                  ${balances.length ? balances.slice(0, 12).map(b => `<tr><td>${esc(b.full_name)}</td><td>${esc(b.leave_code)}</td><td>${Number(b.allocated_days) + Number(b.carried_forward)}</td><td>${b.used_days}</td><td><b>${b.remaining_days}</b></td></tr>`).join('') : '<tr><td colspan="5" class="muted">Balances adjust upon confirmed approval once allocated by Principal.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      const postLeave = async (asDraft) => {
        try {
          await api('POST', '/api/erp/leaves', {
            staff_id: Number($('#lv-stf', stage).value),
            leave_type: $('#lv-tp', stage).value,
            start_date: $('#lv-sd', stage).value,
            end_date: $('#lv-ed', stage).value,
            reliever_staff_id: $('#lv-rel', stage).value ? Number($('#lv-rel', stage).value) : null,
            address_during_leave: $('#lv-addr', stage).value.trim(),
            contact_during_leave: $('#lv-cont', stage).value.trim(),
            reason: $('#lv-rsn', stage).value.trim(),
            exclude_holidays_weekends: $('#lv-exhw', stage).checked,
            as_draft: asDraft,
          });
          toast(asDraft ? 'Leave saved as draft.' : 'Leave application submitted.', 'success');
          await refreshHubMetrics();
          renderLeavesTab();
        } catch (ex) { toast(ex.message, 'error'); }
      };
      const db = $('#lv-draft', stage); if (db) db.onclick = () => postLeave(true);
      const sb = $('#lv-sub', stage); if (sb) sb.onclick = () => postLeave(false);

      $$('.lv-act', stage).forEach(b => {
        b.onclick = async () => {
          const dec = b.dataset.dec;
          let note = 'Approved';
          if (dec !== 'APPROVED') {
            note = window.prompt(`Remarks for ${dec} leave application:`, '');
            if (note === null) return;
          }
          try {
            const out = await api('POST', `/api/erp/leaves/${b.dataset.id}/review`, { decision: dec, review_note: note });
            toast(`Leave ${dec.toLowerCase()} cleanly.${(out.substitute_slots || []).length ? ` ${out.substitute_slots.length} substitute alert(s) triggered.` : ''}`, 'success');
            if (dec === 'APPROVED') window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Leave Approved', message: `Balance & attendance synced` });
            await refreshHubMetrics();
            renderLeavesTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.lv-resub', stage).forEach(b => {
        b.onclick = async () => {
          try {
            await api('PUT', `/api/erp/leaves/${b.dataset.id}`, { submit: true });
            toast('Leave submitted for review.', 'success');
            await refreshHubMetrics();
            renderLeavesTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.lv-can', stage).forEach(b => {
        b.onclick = async () => {
          if (!await confirmBox('Cancel Leave', 'Cancel this leave application?')) return;
          try {
            await api('POST', `/api/erp/leaves/${b.dataset.id}/cancel`, {});
            toast('Leave cancelled.', 'success');
            await refreshHubMetrics();
            renderLeavesTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      const cfgBtn = $('#lv-cfg-type', stage);
      if (cfgBtn) {
        cfgBtn.onclick = () => {
          modal({
            title: 'Configure Assam / Institutional Leave Category',
            icon: 'settings',
            body: `
              <div class="erp-form-grid">
                <div class="erp-form-row">
                  <div class="fg"><label>Leave Code <span class="req">*</span></label><input id="lt-code" placeholder="e.g. CHILD_CARE"></div>
                  <div class="fg"><label>Display Name <span class="req">*</span></label><input id="lt-name" placeholder="Child Care Leave"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Default Annual Days (optional)</label><input id="lt-days" type="number" min="0" value="0"></div>
                  <div class="fg"><label>Exclude Holidays &amp; Sundays</label><select id="lt-exh"><option value="1">Yes</option><option value="0">No</option></select></div>
                </div>
                <div class="fg"><label>Rule Description</label><input id="lt-desc" placeholder="As per verified school/Assam service rules"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="lt-go">Save Leave Category</button></div>
            `,
            onOpen: (f, close) => {
              $('#lt-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/leaves/types', {
                    code: $('#lt-code', f).value.trim(),
                    name: $('#lt-name', f).value.trim(),
                    annual_default_days: Number($('#lt-days', f).value || 0),
                    exclude_holidays: $('#lt-exh', f).value === '1',
                    description: $('#lt-desc', f).value.trim(),
                  });
                  close();
                  toast('Leave category configured.', 'success');
                  renderLeavesTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }

      const balBtn = $('#lv-set-bal', stage);
      if (balBtn) {
        balBtn.onclick = () => {
          modal({
            title: 'Set Verified Staff Session Leave Balance',
            icon: 'clock',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Staff Member</label><select id="lb-stf">${activeStaff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select></div>
                <div class="fg"><label>Leave Type</label><select id="lb-tp">${ltypes.map(lt => `<option value="${esc(lt.code)}">${esc(lt.name)}</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Allocated Days</label><input id="lb-al" type="number" min="0" value="12"></div>
                  <div class="fg"><label>Carried Forward</label><input id="lb-cf" type="number" min="0" value="0"></div>
                </div>
                <div class="fg"><label>Verification Remarks</label><input id="lb-rem" placeholder="Verified from register"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="lb-go">Save Balance</button></div>
            `,
            onOpen: (f, close) => {
              $('#lb-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/leaves/balances', {
                    staff_id: Number($('#lb-stf', f).value),
                    leave_code: $('#lb-tp', f).value,
                    allocated_days: Number($('#lb-al', f).value || 0),
                    carried_forward: Number($('#lb-cf', f).value || 0),
                    remarks: $('#lb-rem', f).value.trim(),
                  });
                  close();
                  toast('Session leave balance saved & verified.', 'success');
                  renderLeavesTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
    }

    // ----------------------------------------------------------------------- Render Submodule 3: Duty Assignment & Orders
    async function renderDutiesTab() {
      const [dutyRes, staffRes] = await Promise.all([
        api('GET', '/api/erp/staff/duties'),
        api('GET', '/api/erp/staff?service_status=ACTIVE&page_size=250'),
      ]);
      const duties = dutyRes.duties || [];
      const exDuties = dutyRes.exam_duties || [];
      const cats = dutyRes.categories || [];
      const activeStaff = staffRes.items || [];

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Staff Duty Assignment, Exam Roster &amp; Formal Duty Orders</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Automatically detects overlapping time-window duties, exam invigilation &amp; approved leave conflicts.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="dt-assign-btn">${ic('plus')} Assign Duty (Single/Multi)</button>` : ''}
            ${isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm" id="dt-cat-btn">${ic('settings')} Duty Categories (${cats.length})</button>` : ''}
          </div>
        </div>

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Official Duties Register (${duties.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Order / Code</th><th>Staff Member</th><th>Category &amp; Duty</th><th>Schedule &amp; Venue</th><th>Priority / Status</th><th style="text-align:right">Order &amp; Actions</th></tr></thead>
              <tbody>
                ${duties.length ? duties.map(d => `
                  <tr>
                    <td><code>${esc(d.duty_code || `DUTY-${d.id}`)}</code><div class="muted" style="font-size:11px">${esc(d.order_no || '')}</div></td>
                    <td><b>${esc(d.full_name)}</b><div class="muted" style="font-size:11px">${esc(d.employee_code)}</div></td>
                    <td><span class="badge indigo">${esc(d.category_label || d.duty_category)}</span><div><b>${esc(d.title)}</b></div>${d.override_reason ? `<div style="font-size:11px;color:#b45309">Override: ${esc(d.override_reason)}</div>` : ''}</td>
                    <td>${esc(d.start_date)} → ${esc(d.end_date)}<div class="muted" style="font-size:11px">${esc(d.start_time || '09:00')}–${esc(d.end_time || '15:00')} · ${esc(d.venue || 'Campus')}</div></td>
                    <td><span class="badge">${esc(d.priority || 'NORMAL')}</span> <span class="badge ${statusBadgeCls(d.status)}">${esc(d.status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      <button type="button" class="btn btn-ghost btn-sm dt-print" data-id="${d.id}">Order A4</button>
                      <button type="button" class="btn btn-ghost btn-sm dt-pdf" data-id="${d.id}">PDF</button>
                      ${canWrite && d.status === 'ASSIGNED' ? `<button type="button" class="btn btn-ghost btn-sm dt-done" data-id="${d.id}">Complete</button>` : ''}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="6" class="muted">No official duties assigned yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h4 style="margin:0 0 8px">Synchronised Examination Hall &amp; Invigilation Duties (${exDuties.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Exam</th><th>Staff / Teacher</th><th>Role</th><th>Date &amp; Shift</th><th>Room</th></tr></thead>
              <tbody>
                ${exDuties.length ? exDuties.map(e => `
                  <tr>
                    <td><b>${esc(e.exam_name)}</b></td>
                    <td>${esc(e.full_name)} ${e.employee_code ? `<code>(${esc(e.employee_code)})</code>` : ''}</td>
                    <td><span class="badge indigo">${esc(e.role_type)}</span></td>
                    <td>${esc(e.duty_date)} (${esc(e.start_time)}–${esc(e.end_time)})</td>
                    <td>Room ${esc(e.room_no)}</td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No exam invigilation duties scheduled in Exam Logistics yet.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      $$('.dt-pdf', stage).forEach(b => {
        b.onclick = e => download(`/api/erp/staff/duties/order-pdf?duty_id=${b.dataset.id}`, e.currentTarget, `Duty_Order_${b.dataset.id}.pdf`);
      });

      $$('.dt-done', stage).forEach(b => {
        b.onclick = async () => {
          try {
            await api('PUT', `/api/erp/staff/duties/${b.dataset.id}`, { status: 'COMPLETED' });
            toast('Duty marked COMPLETED.', 'success');
            await refreshHubMetrics();
            renderDutiesTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      $$('.dt-print', stage).forEach(b => {
        b.onclick = async () => {
          try {
            const pd = await api('GET', `/api/erp/staff/duties/order-print?duty_id=${b.dataset.id}`);
            modal({
              title: `Official Office Duty Order · ${pd.order_no}`,
              icon: 'printer',
              body: `
                <div class="cert-a4-sheet">
                  <div style="text-align:center;border-bottom:2px solid #1e3a8a;padding-bottom:8px;margin-bottom:12px">
                    <div style="font-size:17px;font-weight:800;color:#1e3a8a">${esc(pd.school.name_en)}</div>
                    <div style="font-size:14px;font-weight:700;color:#312e81">${esc(pd.school.name_as)}</div>
                    <div style="font-size:12px;color:#475569">${esc(pd.school.location)}</div>
                  </div>
                  <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:10px">
                    <span><b>Order No:</b> ${esc(pd.order_no)}</span>
                    <span><b>Date:</b> ${esc(pd.issue_date)}</span>
                  </div>
                  <p style="font-weight:700;text-decoration:underline;margin:0 0 8px">OFFICE ORDER: ${esc(pd.title)} (${esc(pd.category_label)})</p>
                  <p style="font-size:13px">The following member(s) of staff are hereby deputed on official duty from <b>${esc(pd.start_date)}</b> to <b>${esc(pd.end_date)}</b> (${esc(pd.start_time)} – ${esc(pd.end_time)}) at <b>${esc(pd.venue)}</b>:</p>
                  <table class="tbl" style="margin:10px 0">
                    <thead><tr><th>Emp Code</th><th>Name</th><th>Designation</th><th>Remarks</th></tr></thead>
                    <tbody>${pd.items.map(it => `<tr><td>${esc(it.employee_code)}</td><td><b>${esc(it.full_name)}</b></td><td>${esc(it.designation || '—')}</td><td>${esc(it.remarks || '—')}</td></tr>`).join('')}</tbody>
                  </table>
                  <p style="font-size:12.5px"><b>Instructions:</b> ${esc(pd.instructions)}</p>
                  <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:28px;font-size:12.5px">
                    <div>[Official School Seal]<br>Supervising Officer: ${esc(pd.responsible_officer)}</div>
                    <div style="text-align:right"><b>Principal</b><br>${esc(pd.school.name_en)}</div>
                  </div>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                  <button type="button" class="btn btn-primary" id="po-pdf">${ic('download')} Download PDF</button>
                  <button type="button" class="btn btn-ghost" id="po-win">${ic('printer')} Browser Print</button>
                </div>
              `,
              onOpen: f => {
                $('#po-pdf', f).onclick = e => download(`/api/erp/staff/duties/order-pdf?duty_id=${b.dataset.id}`, e.currentTarget, `${pd.order_no}.pdf`);
                $('#po-win', f).onclick = () => window.print();
              },
            });
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      const asgBtn = $('#dt-assign-btn', stage);
      if (asgBtn) {
        asgBtn.onclick = () => {
          const today = new Date().toISOString().slice(0, 10);
          modal({
            title: 'Assign Official Duty (Single or Multi-Staff Batch)',
            icon: 'shield',
            body: `
              <div class="erp-form-grid" style="max-height:70vh;overflow-y:auto">
                <div class="fg"><label>Select Staff Member(s) <span class="req">*</span></label>
                  <div class="stf-multi-box">
                    ${activeStaff.map(s => `<label style="display:flex;align-items:center;gap:6px;font-size:12.5px"><input type="checkbox" class="dt-chk" value="${s.id}"> <span><b>${esc(s.full_name)}</b> (${esc(s.employee_code)})</span></label>`).join('')}
                  </div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Duty Category</label><select id="da-cat">${cats.map(c => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('')}</select></div>
                  <div class="fg"><label>Priority</label><select id="da-prio"><option value="NORMAL">NORMAL</option><option value="HIGH">HIGH</option><option value="URGENT">URGENT</option><option value="LOW">LOW</option></select></div>
                </div>
                <div class="fg"><label>Duty Title <span class="req">*</span></label><input id="da-title" placeholder="e.g. HSLC Invigilation / Gunotsav Verification Desk"></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Start Date</label><input id="da-sd" type="date" value="${today}"></div>
                  <div class="fg"><label>End Date</label><input id="da-ed" type="date" value="${today}"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Start Time</label><input id="da-st" type="time" value="09:00"></div>
                  <div class="fg"><label>End Time</label><input id="da-et" type="time" value="15:00"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Venue / Room</label><input id="da-ven" placeholder="e.g. Hall 1 / Office"></div>
                  <div class="fg"><label>Responsible Officer</label><input id="da-off" value="Principal"></div>
                </div>
                <div class="fg"><label>Instructions / Duty Order Remarks</label><input id="da-inst" placeholder="Special instructions for official duty order"></div>
                ${isPrincipal ? `<div class="fg"><label>Principal Conflict Override Reason (only if overriding leave/overlap)</label><input id="da-ovr" placeholder="Leave blank unless overriding an overlap"></div>` : ''}
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                <button type="button" class="btn btn-primary" id="da-go">${ic('check')} Assign &amp; Generate Order</button>
              </div>
            `,
            onOpen: (f, close) => {
              $('#da-go', f).onclick = async () => {
                const sids = $$('.dt-chk:checked', f).map(c => Number(c.value));
                if (!sids.length) { toast('Select at least one staff member.', 'warn'); return; }
                try {
                  await api('POST', '/api/erp/staff/duties', {
                    staff_ids: sids,
                    duty_category: $('#da-cat', f).value,
                    priority: $('#da-prio', f).value,
                    title: $('#da-title', f).value.trim(),
                    start_date: $('#da-sd', f).value,
                    end_date: $('#da-ed', f).value || $('#da-sd', f).value,
                    start_time: $('#da-st', f).value,
                    end_time: $('#da-et', f).value,
                    venue: $('#da-ven', f).value.trim(),
                    responsible_officer: $('#da-off', f).value.trim(),
                    instructions: $('#da-inst', f).value.trim(),
                    override_reason: ($('#da-ovr', f)?.value || '').trim(),
                  });
                  close();
                  toast(`Assigned duty order for ${sids.length} staff member(s).`, 'success');
                  await refreshHubMetrics();
                  renderDutiesTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }

      const catBtn = $('#dt-cat-btn', stage);
      if (catBtn) {
        catBtn.onclick = () => {
          modal({
            title: 'Add / Configure Duty Category',
            icon: 'settings',
            body: `
              <div class="erp-form-grid">
                <div class="erp-form-row">
                  <div class="fg"><label>Category Code</label><input id="dc-code" placeholder="e.g. CULTURAL"></div>
                  <div class="fg"><label>Category Name</label><input id="dc-name" placeholder="Cultural Programme Duty"></div>
                </div>
                <div class="fg"><label>Description</label><input id="dc-desc"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="dc-go">Save Category</button></div>
            `,
            onOpen: (f, close) => {
              $('#dc-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/staff/duty-categories', {
                    code: $('#dc-code', f).value.trim(),
                    name: $('#dc-name', f).value.trim(),
                    description: $('#dc-desc', f).value.trim(),
                  });
                  close();
                  toast('Duty category saved.', 'success');
                  renderDutiesTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
    }

    // ----------------------------------------------------------------------- Render Submodule 4: Service Book & Personal Corrections
    async function renderServiceTab() {
      const [sbRes, corrRes, staffRes] = await Promise.all([
        api('GET', '/api/erp/staff/service-book'),
        api('GET', '/api/erp/staff/correction-requests'),
        api('GET', '/api/erp/staff?page_size=250'),
      ]);
      const entries = sbRes.items || [];
      const corrs = corrRes.items || [];
      const allStaff = staffRes.items || [];
      const today = new Date().toISOString().slice(0, 10);

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Verifiable Digital Service Book, Vault &amp; Personal Detail Corrections</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Verified service entries are locked and immutable; staff corrections require Principal/Office review with full audit trail.</p>
          </div>
          ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="sb-up-doc">${ic('upload')} Upload Service Doc</button>` : ''}
        </div>

        ${canWrite ? `
          <div class="card" style="padding:14px;background:#f8fafc;margin-bottom:14px">
            <h4 style="margin:0 0 8px">${ic('plus')} Add Chronological Service Book Entry</h4>
            <div class="grid g-4" style="gap:8px;margin-bottom:8px">
              <div class="fg"><label>Staff Member</label><select id="sb-stf">${allStaff.map(s => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select></div>
              <div class="fg"><label>Entry Type</label><select id="sb-ev">${SERVICE_EVENTS.map(ev => `<option value="${ev}">${esc(ev.replace(/_/g, ' '))}</option>`).join('')}</select></div>
              <div class="fg"><label>Effective Date</label><input id="sb-dt" type="date" value="${today}"></div>
              <div class="fg"><label>Order No</label><input id="sb-ord" placeholder="Order / Memo No"></div>
            </div>
            <div class="grid g-3" style="gap:8px;margin-bottom:8px">
              <div class="fg"><label>Previous Value (optional)</label><input id="sb-old" placeholder="Previous designation / pay"></div>
              <div class="fg"><label>New Value / Achievement <span class="req">*</span></label><input id="sb-new" placeholder="New designation, pay level or training topic"></div>
              <div class="fg"><label>Remarks</label><input id="sb-rem" placeholder="Verification / order remarks"></div>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px">
              <button type="button" class="btn btn-ghost btn-sm" id="sb-draft">Save Draft</button>
              <button type="button" class="btn btn-primary btn-sm" id="sb-sub">${ic('check')} Submit for Verification</button>
            </div>
          </div>
        ` : ''}

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Service Book Register (${entries.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Staff</th><th>Entry Type &amp; Date</th><th>Order &amp; Transition</th><th>Status</th><th style="text-align:right">Verification</th></tr></thead>
              <tbody>
                ${entries.length ? entries.map(e => `
                  <tr>
                    <td><b>${esc(e.full_name)}</b><div class="muted" style="font-size:11px">${esc(e.employee_code)} · SB: ${esc(e.service_book_no || '—')}</div></td>
                    <td><span class="badge indigo">${esc(e.event_type)}</span><div class="muted" style="font-size:11px">${esc(e.effective_date)}</div></td>
                    <td><b>${esc(e.old_value ? `${e.old_value} → ${e.new_value}` : (e.new_value || '—'))}</b><div class="muted" style="font-size:11px">${e.order_no ? `Order: ${esc(e.order_no)}` : ''} ${esc(e.remarks || '')}</div></td>
                    <td><span class="badge ${statusBadgeCls(e.verification_status)}">${esc(e.verification_status)}</span>${e.verified_by ? `<div class="muted" style="font-size:11px">By ${esc(e.verified_by)}</div>` : ''}</td>
                    <td style="text-align:right;white-space:nowrap">
                      ${['DRAFT', 'SUBMITTED'].includes(e.verification_status) && isPrincipal ? `
                        <button type="button" class="btn btn-primary btn-sm sb-ver" data-id="${e.id}" data-dec="VERIFIED">Verify</button>
                        <button type="button" class="btn btn-ghost btn-sm sb-ver" data-id="${e.id}" data-dec="RETURNED">Return</button>
                        <button type="button" class="btn btn-danger btn-sm sb-ver" data-id="${e.id}" data-dec="REJECTED">Reject</button>
                      ` : (e.verification_status === 'VERIFIED' ? '<span class="muted">Locked ✓</span>' : '<span class="muted">Pending Principal</span>')}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No service book entries recorded.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h4 style="margin:0 0 8px">Staff Personal Detail Correction Requests (${corrs.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Staff</th><th>Reason</th><th>Requested Changes</th><th>Status</th><th style="text-align:right">Review</th></tr></thead>
              <tbody>
                ${corrs.length ? corrs.map(c => `
                  <tr>
                    <td><b>${esc(c.full_name)}</b><div class="muted" style="font-size:11px">${esc(c.employee_code)}</div></td>
                    <td>${esc(c.reason)}</td>
                    <td style="font-size:12px"><code>${esc(c.payload_json)}</code></td>
                    <td><span class="badge ${statusBadgeCls(c.status)}">${esc(c.status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      ${c.status === 'PENDING' && canWrite ? `
                        <button type="button" class="btn btn-primary btn-sm cr-rev" data-id="${c.id}" data-dec="APPROVED">Approve</button>
                        <button type="button" class="btn btn-danger btn-sm cr-rev" data-id="${c.id}" data-dec="REJECTED">Reject</button>
                      ` : `<span class="muted">${esc(c.reviewed_by || '—')}</span>`}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No personal detail correction requests pending.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      const upB = $('#sb-up-doc', stage); if (upB) upB.onclick = () => openUploadDocModal();
      const postEntry = async (sub) => {
        const sid = Number($('#sb-stf', stage).value);
        try {
          await api('POST', `/api/erp/staff/${sid}/service-book`, {
            event_type: $('#sb-ev', stage).value,
            effective_date: $('#sb-dt', stage).value,
            order_no: $('#sb-ord', stage).value.trim(),
            old_value: $('#sb-old', stage).value.trim(),
            new_value: $('#sb-new', stage).value.trim(),
            remarks: $('#sb-rem', stage).value.trim(),
            submit_now: sub,
          });
          toast(sub ? 'Service entry submitted for Principal verification.' : 'Service entry saved as draft.', 'success');
          await refreshHubMetrics();
          renderServiceTab();
        } catch (ex) { toast(ex.message, 'error'); }
      };
      const sdB = $('#sb-draft', stage); if (sdB) sdB.onclick = () => postEntry(false);
      const ssB = $('#sb-sub', stage); if (ssB) ssB.onclick = () => postEntry(true);

      $$('.sb-ver', stage).forEach(b => {
        b.onclick = async () => {
          const dec = b.dataset.dec;
          let rem = 'Verified against original order';
          if (dec !== 'VERIFIED') {
            rem = window.prompt(`Remarks for ${dec} service entry:`, '');
            if (!rem || rem.trim().length < 3) return;
          }
          try {
            await api('POST', `/api/erp/staff/service-book/${b.dataset.id}/verify`, { decision: dec, remarks: rem.trim() });
            toast(`Service entry marked ${dec}.`, 'success');
            if (dec === 'VERIFIED') window.SmartOwl?.flashFeedback({ state: 'approval', title: 'Service Book Verified', message: 'Entry locked & official record updated' });
            await refreshHubMetrics();
            renderServiceTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      $$('.cr-rev', stage).forEach(b => {
        b.onclick = async () => {
          try {
            await api('POST', `/api/erp/staff/correction-requests/${b.dataset.id}/review`, { decision: b.dataset.dec, remarks: `${b.dataset.dec} by administration` });
            toast(`Correction request ${b.dataset.dec.toLowerCase()}.`, 'success');
            await refreshHubMetrics();
            renderServiceTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
    }

    // ----------------------------------------------------------------------- Render Submodule 5: 24 Staff Reports Center
    async function renderReportsTab() {
      const catRes = await api('GET', '/api/erp/staff/reports/catalog');
      const catalog = catRes.catalog || [];
      const customCols = catRes.custom_columns || [];
      const defaultCustom = ['employee_code', 'full_name', 'staff_category', 'designation', 'department', 'phone', 'service_status'];

      stage.innerHTML = `
        <div class="card" style="padding:14px;background:#f8fafc;margin-bottom:14px">
          <h4 style="margin:0 0 10px">${ic('chart')} Comprehensive Staff Reports Center (24 Official &amp; Custom Reports)</h4>
          <div class="grid g-4" style="gap:8px;margin-bottom:8px">
            <div class="fg" style="grid-column:span 2"><label>Select Report (1–24)</label>
              <select id="sr-type">${catalog.map(c => `<option value="${esc(c.key)}">${esc(c.title)} [${esc(c.category)}]</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Category</label><select id="sr-cat"><option value="">All</option><option value="TEACHING">TEACHING</option><option value="NON_TEACHING">NON_TEACHING</option><option value="ADMINISTRATION">ADMINISTRATION</option><option value="SUPPORT">SUPPORT</option></select></div>
            <div class="fg"><label>Status</label><select id="sr-st"><option value="">All</option><option value="ACTIVE">ACTIVE</option><option value="ON_LEAVE">ON_LEAVE</option><option value="RETIRED">RETIRED</option><option value="TRANSFERRED">TRANSFERRED</option></select></div>
          </div>
          <div class="grid g-4" style="gap:8px;margin-bottom:10px">
            <div class="fg"><label>Search Name / Code</label><input id="sr-q" placeholder="Emp Code, Name…"></div>
            <div class="fg"><label>Designation / Subject</label><input id="sr-desig" placeholder="e.g. Assistant Teacher"></div>
            <div class="fg"><label>Leave Status (if Leave report)</label><select id="sr-lst"><option value="">All</option><option value="PENDING">PENDING</option><option value="APPROVED">APPROVED</option><option value="REJECTED">REJECTED</option><option value="RETURNED">RETURNED</option></select></div>
            <div class="fg"><label>Duty Date (if Duty report)</label><input id="sr-ddt" type="date"></div>
          </div>
          <div id="sr-custom-box" class="hidden" style="margin-bottom:10px;padding:10px;border:1px dashed #94a3b8;border-radius:10px;background:#fff">
            <div style="font-weight:700;font-size:12.5px;margin-bottom:6px">Custom Report Columns:</div>
            <div style="display:flex;gap:10px;flex-wrap:wrap">
              ${customCols.map(c => `<label style="font-size:12px;display:inline-flex;align-items:center;gap:4px"><input type="checkbox" class="sr-col-chk" value="${esc(c[0])}" ${defaultCustom.includes(c[0]) ? 'checked' : ''}> ${esc(c[1])}</label>`).join('')}
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-primary btn-sm" id="sr-gen">${ic('search')} Preview Report</button>
            <button type="button" class="btn btn-ghost btn-sm" id="sr-xlsx">${ic('download')} Export Excel (.xlsx)</button>
            <button type="button" class="btn btn-ghost btn-sm" id="sr-csv">${ic('download')} Export CSV (.csv)</button>
            <button type="button" class="btn btn-ghost btn-sm" id="sr-pdf">${ic('printer')} Print / PDF (.pdf)</button>
          </div>
        </div>
        <div id="sr-preview"></div>
      `;
      window.hydrateIcons(stage);

      const syncCustomVis = () => {
        $('#sr-custom-box', stage).classList.toggle('hidden', $('#sr-type', stage).value !== 'custom_report');
      };
      $('#sr-type', stage).onchange = syncCustomVis;

      const buildFilters = () => ({
        report_type: $('#sr-type', stage).value,
        staff_category: $('#sr-cat', stage).value,
        service_status: $('#sr-st', stage).value,
        q: $('#sr-q', stage).value.trim(),
        designation: $('#sr-desig', stage).value.trim(),
        leave_status: $('#sr-lst', stage).value,
        duty_date: $('#sr-ddt', stage).value,
        columns: $$('.sr-col-chk:checked', stage).map(c => c.value),
      });

      const runPreview = async () => {
        try {
          const rep = await api('POST', '/api/erp/staff/reports/generate', buildFilters());
          const cols = rep.columns || [];
          const rows = rep.rows || [];
          $('#sr-preview', stage).innerHTML = `
            <div class="card" style="padding:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px">
                <div><b>${esc(rep.title)}</b> · <span class="muted">${esc(rep.generated_at)} · By ${esc(rep.prepared_by)}</span></div>
                <span class="badge indigo">${rep.total_rows || 0} row(s)</span>
              </div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                  <tbody>${rows.length ? rows.slice(0, 100).map(r => `<tr>${r.map(v => `<td>${esc(v ?? '—')}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${Math.max(1, cols.length)}" class="muted">No records matched selected criteria.</td></tr>`}</tbody>
                </table>
              </div>
            </div>
          `;
        } catch (ex) { toast(ex.message, 'error'); }
      };

      const exportReport = (fmt, btn) => {
        const f = buildFilters();
        const qs = new URLSearchParams({
          report_type: f.report_type,
          format: fmt,
          staff_category: f.staff_category || '',
          service_status: f.service_status || '',
          q: f.q || '',
          designation: f.designation || '',
          leave_status: f.leave_status || '',
          duty_date: f.duty_date || '',
          columns: (f.columns || []).join(','),
        });
        download(`/api/erp/staff/reports/export?${qs.toString()}`, btn, `FGHS_Staff_${f.report_type}.${fmt}`);
      };

      $('#sr-gen', stage).onclick = runPreview;
      $('#sr-xlsx', stage).onclick = e => exportReport('xlsx', e.currentTarget);
      $('#sr-csv', stage).onclick = e => exportReport('csv', e.currentTarget);
      $('#sr-pdf', stage).onclick = e => exportReport('pdf', e.currentTarget);
      await runPreview();
    }

    async function renderTab() {
      $$('#stf-tabs .erp-tab', el).forEach(b => b.classList.toggle('active', b.dataset.tab === activeTab));
      $$('.stu-act-card', el).forEach(b => b.classList.toggle('active', b.dataset.act === activeTab));
      stage.innerHTML = '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'hub') await renderHubTab();
        else if (activeTab === 'master') await renderMasterTab();
        else if (activeTab === 'leaves') await renderLeavesTab();
        else if (activeTab === 'duties') await renderDutiesTab();
        else if (activeTab === 'service') await renderServiceTab();
        else if (activeTab === 'reports') await renderReportsTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    $$('#stf-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });

    await refreshHubMetrics();
    await renderTab();
  }

  window.renderErpStaffPage = renderErpStaffPage;
})();
