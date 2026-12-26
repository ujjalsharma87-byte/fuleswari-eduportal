/* Fuleswari EduPortal — UX Phase 3: Role-Specific Dashboards (Super Admin, Principal, Office Admin, Academic) */
(() => {
  'use strict';

  function greeting() {
    const h = new Date().getHours();
    return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  }

  function actionCardsGrid(cards, ic, esc) {
    const icons3d = window.EduPortalIcons3D;
    return `<div class="dash-action-grid dash-stagger">
      ${cards.map((c) => {
        const artKey = icons3d ? icons3d.forRoute(c.route) : 'school';
        const artSvg = icons3d ? icons3d.getSvg(artKey) : ic(c.icon);
        return `
        <a class="dash-action-card edu-mod-card" href="#/${esc(c.route)}" style="text-align:left;flex-direction:row;align-items:center;gap:12px;padding:14px 16px">
          <div class="edu-mod-art" style="width:48px;height:48px;flex-shrink:0">${artSvg}</div>
          <div class="dac-body" style="flex:1;min-width:0">
            <strong>${esc(c.title)}</strong>
            <span>${esc(c.sub)}</span>
          </div>
          ${c.badge ? `<span class="badge ${esc(c.badgeCls || 'badge-info')}">${esc(c.badge)}</span>` : ''}
        </a>
      `;
      }).join('')}
    </div>`;
  }

  function kpiCards(items, esc) {
    return `<div class="erp-kpi-grid dash-stagger">
      ${items.map((k) => {
        const raw = String(k.val ?? '');
        const isInt = /^\d+$/.test(raw.trim());
        return `<div class="erp-kpi-card">
        <div class="kpi-label">${esc(k.label)}</div>
        <div class="kpi-val"${isInt ? ` data-count-to="${raw.trim()}"` : ''} style="color:${k.color || 'var(--ink)'}">${esc(raw)}</div>
        ${k.sub ? `<div class="field-hint">${esc(k.sub)}</div>` : ''}
      </div>`;
      }).join('')}
    </div>`;
  }

  function noticesBox(anns, ic, esc) {
    return `<div class="card" style="margin:0">
      <div class="card-h">
        <h3>${ic('mail')} Recent Notices &amp; Circulars</h3>
        <a class="btn btn-sm" href="#/erp-comm">Open Communication</a>
      </div>
      ${anns.length ? anns.map((a) => `
        <div style="padding:8px 0;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:8px;align-items:center">
          <div style="min-width:0">
            <strong>${esc(a.title)}</strong>
            <div class="muted" style="font-size:12px">${esc(a.category)} · Audience: ${esc(a.audience)}</div>
          </div>
          <span class="badge badge-info">${esc(a.event_date || 'Notice')}</span>
        </div>
      `).join('') : '<p class="muted" style="margin:6px 0">No active published notices in this session.</p>'}
    </div>`;
  }

  async function renderErpRoleDashboard(el, baseStats, renderTimetableDetailFn) {
    const { api, esc, ic, getUser, getMeta, renderAlert } = window.PortalBridge;
    const user = getUser() || {};
    const role = user.role || 'principal';
    const meta = getMeta() || {};
    const ttPct = baseStats.required ? Math.round((baseStats.scheduled / baseStats.required) * 100) : 0;

    let sum = {};
    try {
      sum = await api('GET', '/api/erp/dashboard/summary');
    } catch (_) {
      sum = { role };
    }

    const att = sum.attendance || {};
    const ex = sum.exams || {};
    const gun = sum.gunotsav || {};
    const fin = sum.finance || {};
    const pm = sum.pm_poshan || {};
    const off = sum.office || {};
    const pl = sum.portal_links || {};
    const sys = sum.system || {};
    const anns = sum.recent_announcements || [];
    const sessName = sum.active_session?.session_name || baseStats.active_session?.session_name || '2026–27';

    let topHtml = '';

    if (role === 'super_admin') {
      const alertBanner = sys.production_ready
        ? renderAlert('success', 'System Readiness Verified:', `DB integrity ${sys.integrity_check || 'ok'} · ${sys.migrations_count || 10} migrations active · ${sys.recovery_bundles_count || 0} full recovery bundle(s).`)
        : renderAlert('warn', 'System Check Required:', 'Open Security & Settings → QA & Readiness to review integrity or vault checks.');

      topHtml = `
        <div class="dash-hero">
          <div>
            <div class="dh-kicker">${esc(meta.school || 'Fuleswari Girls HS School')} · System Administration · Session ${esc(sessName)}</div>
            <h2>${greeting()}, ${esc(user.full_name || 'Administrator')}</h2>
            <p>Monitor platform health, user access governance, role permissions, security audits, and disaster recovery bundles.</p>
          </div>
          <div class="dh-actions">
            <a class="btn btn-primary btn-sm" href="#/security-settings">${ic('shield')} QA &amp; Recovery</a>
            <a class="btn btn-ghost btn-sm" href="#/users" style="background:rgba(255,255,255,.15);color:#fff">${ic('users')} Manage Users</a>
          </div>
        </div>
        ${alertBanner}
        ${kpiCards([
          { label: 'Active User Accounts', val: String(sys.users_active ?? 0), sub: `${sys.active_sessions ?? 0} active session(s)` },
          { label: 'Security Denied Events', val: String(sys.denied_events ?? 0), color: (sys.denied_events || 0) > 0 ? 'var(--warning)' : 'var(--success)', sub: 'Logged in central audit trail' },
          { label: 'SQLite Backups / Bundles', val: `${sys.db_backups_count ?? 0} / ${sys.recovery_bundles_count ?? 0}`, sub: sys.latest_backup ? `Latest: ${sys.latest_backup}` : 'Run backup regularly' },
          { label: 'Master Records', val: `${sum.students_active ?? 0} Stu / ${sum.teachers_count ?? 0} Tch`, sub: `${pl.student_links ?? 0} student portal links` },
        ], esc)}
        <div class="grid g-2" style="margin-bottom:14px">
          <div class="card" style="margin:0">
            <div class="card-h"><h3>${ic('lock')} System Governance &amp; Administration</h3></div>
            ${actionCardsGrid([
              { route: 'users', icon: 'users', title: 'User Accounts & Roles', sub: 'Provision 10-role accounts & reset codes' },
              { route: 'security-settings', icon: 'shield', title: 'Security, Audit & Backups', sub: 'RBAC matrix, audit trail & DR bundles' },
              { route: 'school-setup', icon: 'school', title: 'School & Sessions', sub: 'Institutional profile & session rollover' },
              { route: 'portal-links', icon: 'link', title: 'Portal Access Links', sub: 'Bind student & parent accounts', badge: `${pl.student_links ?? 0} linked` },
            ], ic, esc)}
          </div>
          ${noticesBox(anns, ic, esc)}
        </div>
      `;
    } else if (role === 'principal') {
      const tta = sum.timetable_approval || {};
      const pendTt = Number(tta.pending_review ?? sum.pending_timetable_approvals ?? 0);
      const appReadyTt = Number(tta.approved_ready ?? 0);
      const totalPending = (sum.pending_leaves || 0) + (sum.pending_approvals || 0) + (gun.ready_for_verify || 0) + pendTt;
      topHtml = `
        <div class="dash-hero">
          <div>
            <div class="dh-kicker">${esc(meta.school || 'Fuleswari Girls HS School')} · Principal Overview · Session ${esc(sessName)}</div>
            <h2>${greeting()}, ${esc(user.full_name || 'Principal')}</h2>
            <p>School-wide overview of attendance, academic exams, pending approvals, finances, PM POSHAN, and Gunotsav readiness.</p>
          </div>
          <div class="dh-actions">
            <a class="btn btn-primary btn-sm" href="#/erp-timetable-approval">${ic('shield')} ${pendTt > 0 ? `Review Pending (${pendTt})` : appReadyTt > 0 ? `Publish Approved (${appReadyTt})` : 'Timetable Approval'}</a>
            <a class="btn btn-ghost btn-sm" href="#/erp-timetable" style="background:rgba(255,255,255,.15);color:#fff">${ic('chart')} Analytics &amp; Subs</a>
            <a class="btn btn-ghost btn-sm" href="#/erp-academics" style="background:rgba(255,255,255,.15);color:#fff">${ic('chart')} Exam Reports</a>
          </div>
        </div>
        ${totalPending > 0 ? renderAlert('warn', 'Items Awaiting Review:', `${pendTt} timetable submission(s)${appReadyTt > 0 ? ` (${appReadyTt} approved awaiting publish)` : ''}, ${sum.pending_leaves || 0} staff leave(s), ${gun.ready_for_verify || 0} Gunotsav item(s), and ${sum.pending_approvals || 0} approval request(s).`) : appReadyTt > 0 ? renderAlert('info', 'Approved Timetable Ready:', `${appReadyTt} Principal-approved timetable version(s) ready for official publication in Timetable Approval.`) : ''}
        ${kpiCards([
          { label: 'Active Students', val: String(sum.students_active ?? 0), sub: `${sum.enrolled_current_session ?? 0} enrolled in ${sessName}` },
          { label: 'Latest Attendance', val: att.date ? `${att.pct}%` : '—', color: 'var(--success)', sub: att.date ? `${att.present}/${att.marked} present (${att.date})` : 'No attendance marked yet' },
          { label: 'Timetable & Exams', val: `${ttPct}% / ${ex.published ?? 0} Pub`, color: 'var(--primary)', sub: `${ex.total ?? 0} exam(s) configured` },
          { label: 'Finance & PM POSHAN', val: `Rs ${(fin.total_balance ?? 0).toFixed(0)}`, sub: `${pm.total_meals ?? 0} meals · ${pm.low_stock_items ?? 0} low stock` },
          { label: 'Gunotsav Readiness', val: `${gun.readiness_pct ?? 0}%`, sub: `${gun.verified_items ?? 0}/${gun.total_items ?? 0} items verified` },
        ], esc)}
        <div class="grid g-2" style="margin-bottom:14px">
          <div class="card" style="margin:0">
            <div class="card-h"><h3>${ic('clipboard')} Principal Approval Queue &amp; Executive Controls</h3></div>
            ${actionCardsGrid([
              { route: 'erp-timetable-approval', icon: 'shield', title: 'Academic Management · Timetable Approval', sub: 'Clear, approve, reject, freeze or publish official timetables', badge: pendTt > 0 ? `${pendTt} pending` : appReadyTt > 0 ? `${appReadyTt} approved` : tta.is_frozen ? 'Published · Frozen' : '0 pending', badgeCls: pendTt > 0 ? 'badge-warn' : appReadyTt > 0 ? 'badge-info' : 'badge-ok' },
              { route: 'erp-attendance', icon: 'check', title: 'Staff Leaves & Attendance', sub: 'Review leave & substitute impact', badge: `${sum.pending_leaves ?? 0} pending`, badgeCls: (sum.pending_leaves || 0) > 0 ? 'badge-warn' : 'badge-ok' },
              { route: 'erp-gunotsav', icon: 'trophy', title: 'Gunotsav Verification', sub: 'Verify domain items & scores', badge: `${gun.ready_for_verify ?? 0} ready`, badgeCls: (gun.ready_for_verify || 0) > 0 ? 'badge-warn' : 'badge-ok' },
              { route: 'erp-office', icon: 'briefcase', title: 'Office Orders & SMDC', sub: 'Letters, circulars & asset condition', badge: `${off.open_records ?? 0} open` },
            ], ic, esc)}
          </div>
          ${noticesBox(anns, ic, esc)}
        </div>
      `;
    } else if (role === 'office') {
      const tta = sum.timetable_approval || {};
      const pubV = tta.published_version;
      topHtml = `
        <div class="dash-hero">
          <div>
            <div class="dh-kicker">${esc(meta.school || 'Fuleswari Girls HS School')} · Office Administration · Session ${esc(sessName)}</div>
            <h2>${greeting()}, ${esc(user.full_name || 'Office Admin')}</h2>
            <p>Manage admissions, permanent student records, TC &amp; vault files, staff service records, correspondence, and vouchers.</p>
          </div>
          <div class="dh-actions">
            <a class="btn btn-primary btn-sm" href="#/erp-timetable-approval">${ic('shield')} Official Timetables</a>
            <a class="btn btn-ghost btn-sm" href="#/students-import" style="background:rgba(255,255,255,.15);color:#fff">${ic('plus')} Admit / Import Student</a>
          </div>
        </div>
        ${kpiCards([
          { label: 'Active Students', val: String(sum.students_active ?? 0), sub: `${sum.enrolled_current_session ?? 0} enrolled in ${sessName}` },
          { label: 'Staff & Faculty', val: String(sum.staff_active ?? sum.teachers_count ?? 0), sub: `${sum.teachers_count ?? 0} teaching posts` },
          { label: 'Open Office Mail/Orders', val: String(off.open_records ?? 0), sub: `${off.total_records ?? 0} total · ${off.assets_needing_repair ?? 0} asset repair` },
          { label: 'Fund Closing Balance', val: `Rs ${(fin.total_balance ?? 0).toFixed(2)}`, color: 'var(--primary)', sub: `${fin.funds_count ?? 0} active fund heads` },
          { label: 'Portal Links Active', val: `${pl.student_links ?? 0} / ${pl.verified_parent_links ?? 0}`, sub: 'Student / Verified Parent links' },
        ], esc)}
        <div class="grid g-2" style="margin-bottom:14px">
          <div class="card" style="margin:0">
            <div class="card-h"><h3>${ic('briefcase')} Office Administration Tasks</h3></div>
            ${actionCardsGrid([
              { route: 'erp-timetable-approval', icon: 'shield', title: 'Official Published Timetables', sub: 'View & print Principal-approved timetables', badge: pubV ? 'Published' : 'None', badgeCls: pubV ? 'badge-ok' : 'badge-warn' },
              { route: 'students-import', icon: 'users', title: 'Admissions & Student Records', sub: 'New admissions, Excel import, TC & vault' },
              { route: 'erp-staff', icon: 'briefcase', title: 'Staff & Service Register', sub: 'Profiles, service history & transfers' },
              { route: 'erp-office', icon: 'clipboard', title: 'Office Letters, SMDC & Assets', sub: 'Inward/outward mail, orders & PDFs' },
            ], ic, esc)}
          </div>
          ${noticesBox(anns, ic, esc)}
        </div>
      `;
    } else {
      const tta = sum.timetable_approval || {};
      const lv = tta.latest_version || null;
      const lvState = String(lv?.state || 'DRAFT').toUpperCase();
      const lvBadge = lvState === 'PUBLISHED' && tta.is_frozen ? 'Published · Frozen' : (lv?.state_label || 'Draft');
      const lvCls = lvState === 'PUBLISHED' ? 'badge-ok'
        : lvState === 'APPROVED' ? 'badge-info'
        : ['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(lvState) ? 'badge-warn'
        : ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(lvState) ? 'badge-warn'
        : 'badge-info';
      let acadAlert = '';
      if (lv && ['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(lvState)) {
        acadAlert = renderAlert('warn', `Timetable ${lvBadge} (${lv.name}):`, `${lv.rejection_remarks || 'Please review Principal feedback, adjust the schedule, and resubmit.'}`);
      } else if (lv && lvState === 'APPROVED') {
        acadAlert = renderAlert('success', `Timetable Approved (${lv.name}):`, `Cleared by Principal ${lv.approved_by || ''} on ${String(lv.approved_at || '').slice(0, 16)}. Awaiting Principal publication.`);
      } else if (lv && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(lvState)) {
        acadAlert = renderAlert('info', `Timetable ${lvBadge} (${lv.name}):`, 'Submitted for Principal review and clearance.');
      }
      topHtml = `
        <div class="dash-hero">
          <div>
            <div class="dh-kicker">${esc(meta.school || 'Fuleswari Girls HS School')} · Academic Operations · Session ${esc(sessName)}</div>
            <h2>${greeting()}, ${esc(user.full_name || 'Academic In-Charge')}</h2>
            <p>Coordinate class routines, syllabus pacing, examinations, marks verification, Class IX ASSEB guide, and substitutions.</p>
          </div>
          <div class="dh-actions">
            <a class="btn btn-primary btn-sm" href="#/erp-timetable-approval">${ic('clipboard')} ${['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(lvState) ? 'Revise & Resubmit' : 'Timetable Approval'}</a>
            <a class="btn btn-ghost btn-sm" href="#/timetable" style="background:rgba(255,255,255,.15);color:#fff">${ic('calendar')} Timetable VI–X</a>
          </div>
        </div>
        ${acadAlert}
        ${kpiCards([
          { label: 'Timetable Scheduled', val: `${ttPct}%`, color: 'var(--primary)', sub: `${baseStats.scheduled}/${baseStats.required} weekly periods` },
          { label: 'Active Examinations', val: `${ex.active ?? 0} Active / ${ex.published ?? 0} Pub`, sub: `${ex.total ?? 0} total exams configured` },
          { label: 'Latest Attendance', val: att.date ? `${att.pct}%` : '—', color: 'var(--success)', sub: att.date ? `${att.present}/${att.marked} marked (${att.date})` : 'Not marked yet' },
          { label: 'Gunotsav Readiness', val: `${gun.readiness_pct ?? 0}%`, sub: `${gun.verified_items ?? 0}/${gun.total_items ?? 0} verified` },
        ], esc)}
        <div class="grid g-2" style="margin-bottom:14px">
          <div class="card" style="margin:0">
            <div class="card-h"><h3>${ic('wand')} Academic &amp; Timetable Workflows</h3></div>
            ${actionCardsGrid([
              { route: 'erp-timetable-approval', icon: 'clipboard', title: 'Timetable Approval Status', sub: 'Validate drafts, submit for Principal clearance & view remarks', badge: lvBadge, badgeCls: lvCls },
              { route: 'erp-timetable', icon: 'wand', title: 'Timetable Hub, Analytics & Balancing', sub: 'Health, balancing swaps, live analytics & daily subs' },
              { route: 'hs-engine', icon: 'zap', title: 'Higher Secondary (XI–XII)', sub: 'ASSEB streams, labs & elective blocks' },
              { route: 'erp-academics', icon: 'book', title: 'Exams, Marks & Report Cards', sub: 'Bulk marksheets & PDF report cards' },
            ], ic, esc)}
          </div>
          ${noticesBox(anns, ic, esc)}
        </div>
      `;
    }

    const tlEvents = [];
    const ttaInfo = sum.timetable_approval || {};
    if (ttaInfo.latest_version) {
      const lv = ttaInfo.latest_version;
      tlEvents.push({
        title: `Timetable ${lv.name || 'Version'}: ${lv.state_label || lv.state || 'Draft'}`,
        meta: lv.published_at || lv.approved_at || lv.submitted_at || `Session ${sessName}`,
        note: lv.rejection_remarks || (ttaInfo.is_frozen ? 'Published routine is frozen against accidental edits.' : 'Track validation, approval, and publication in Timetable Approval.'),
        tone: String(lv.state || '').toUpperCase() === 'PUBLISHED' ? 'ok' : ['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(String(lv.state || '').toUpperCase()) ? 'warn' : 'info',
      });
    }
    anns.slice(0, 4).forEach((a) => {
      tlEvents.push({
        title: a.title || 'School Notice',
        meta: `${a.category || 'Notice'}${a.event_date ? ` · ${a.event_date}` : ''}`,
        note: `Audience: ${a.audience || 'All'}`,
        tone: 'info',
      });
    });
    const timelineHtml = tlEvents.length && window.ErpUiKit?.timeline
      ? `<div class="card" style="margin-bottom:14px">
          <div class="card-h"><h3>${ic('clock')} Recent Activity &amp; Upcoming Schedule</h3><a class="btn btn-sm" href="#/erp-comm">Calendar &amp; Notices</a></div>
          ${window.ErpUiKit.timeline(tlEvents)}
        </div>`
      : '';

    el.innerHTML = `${topHtml}${timelineHtml}<div id="dash-timetable-wrap"></div>`;
    const heroEl = el.querySelector('.dash-hero');
    if (heroEl && window.SmartOwl) {
      let owlSlot = el.querySelector('#dash-hero-owl');
      if (!owlSlot) {
        owlSlot = document.createElement('div');
        owlSlot.id = 'dash-hero-owl';
        owlSlot.className = 'dh-owl-wrap';
        heroEl.appendChild(owlSlot);
      }
      const firstName = String(user.full_name || 'Colleague').replace(/^(Dr|Mr|Mrs|Ms)\.?\s+/i, '').trim().split(/\s+/)[0] || 'Colleague';
      const isOfficeDash = role === 'office' || user.base_role === 'office' || Boolean(user.office_portal_entry);
      window.SmartOwl.mount(owlSlot, {
        size: 'sm',
        theme: 'dark',
        variant: isOfficeDash ? 'office' : 'academic',
        state: 'welcome',
        heading: isOfficeDash ? 'Welcome to the Office Administration Portal!' : 'Smart Owl Companion',
        message: isOfficeDash ? "Good day! Let's manage today's school work." : `${greeting()}, ${firstName}! Everything is ready.`,
        durationMs: 2800,
        thenState: 'idle',
        thenHeading: isOfficeDash ? 'Office Assistant' : 'Smart Owl',
        thenMessage: isOfficeDash ? `Session ${sessName} · Office workspace ready.` : `Session ${sessName} · Portal online.`,
      });
    }
    el.querySelectorAll('[data-count-to]').forEach(node => {
      window.PortalMotion?.countUp(node, Number(node.dataset.countTo || 0), 650);
    });
    const ttWrap = el.querySelector('#dash-timetable-wrap');
    if (ttWrap && typeof renderTimetableDetailFn === 'function') {
      renderTimetableDetailFn(ttWrap, { embed: true });
    }
  }

  window.renderErpRoleDashboard = renderErpRoleDashboard;
})();
