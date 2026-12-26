/* PM POSHAN (Mid-Day Meal) Management Module v2 — Complete 3D Smart Owl Glassmorphism ERP */
(() => {
  'use strict';

  const BRIDGE = () => window.PortalBridge || {};
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ANIM_KEY = 'fghs_pm_poshan_anim_enabled';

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
    if (['APPROVED', 'CONFIRMED', 'ACTIVE', 'PAID', 'ON_NORM', 'PASS', 'OK', 'CLEAN', 'ADEQUATE', 'GOOD', 'LOCKED'].includes(u)) return 'badge-ok';
    if (['RETURNED', 'REJECTED', 'CANCELLED', 'REVERSED', 'ERROR', 'LOW', 'OVER', 'ISSUE', 'SHORTAGE', 'SPOILAGE'].includes(u)) return 'badge-err';
    if (['SUBMITTED', 'VERIFIED', 'PENDING', 'UNDER', 'WARNING', 'DRAFT'].includes(u)) return 'badge-warn';
    return '';
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '');
      reader.onerror = () => reject(new Error('Failed to read selected file.'));
      reader.readAsDataURL(file);
    });
  }

  let owlCtrl = null;
  function setOwl(root, st, text) {
    if (owlCtrl && typeof owlCtrl.setState === 'function') {
      owlCtrl.setState(st);
    }
    const bub = $('#pm-owl-say', root);
    if (bub && text) bub.textContent = text;
  }

  function currentFy() {
    const d = new Date();
    const y = d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1;
    return `${y}-${String(y + 1).slice(-2)}`;
  }

  async function renderErpPmPoshanPage(el) {
    const B = BRIDGE();
    const { api: rawApi, toast, download, modal, closeModal, esc, ic, getUser, getMeta } = B;
    if (!rawApi) {
      el.innerHTML = '<div class="card"><p>EduPortal Bridge not ready.</p></div>';
      return;
    }
    const api = (url, opts) => (opts && opts.method ? rawApi(opts.method, url, opts.body) : rawApi('GET', url));

    const user = (typeof getUser === 'function' ? getUser() : null) || {};
    const meta = (typeof getMeta === 'function' ? getMeta() : null) || {};
    const role = user.role || '';
    const canRead = ['super_admin', 'principal', 'office', 'pm_poshan', 'auditor'].includes(role);
    const canWrite = ['super_admin', 'principal', 'office', 'pm_poshan'].includes(role);
    const canVerify = ['super_admin', 'principal', 'office'].includes(role);
    const isPrincipal = ['super_admin', 'principal'].includes(role);

    if (!canRead) {
      el.innerHTML = `
        <div class="card">
          <h3>PM POSHAN / Mid-Day Meal (MDM)</h3>
          <p class="muted">You do not have permission to view PM POSHAN institutional registers and accounts. Contact Principal or Office Administration.</p>
        </div>`;
      return;
    }

    const today = new Date().toISOString().slice(0, 10);
    const monthNow = today.slice(0, 7);
    const sessions = meta.sessions || [];
    const activeSess = sessions.find(s => s.is_active) || sessions[0];

    const state = {
      tab: 'overview',
      sessionId: activeSess ? String(activeSess.id) : '',
      financialYear: currentFy(),
      monthKey: monthNow,
      quarterKey: 'Q1',
      date: today,
      dateFrom: `${monthNow}-01`,
      dateTo: today,
      activeRegister: 'REG01',
      activeReport: 'M01',
      search: '',
      dashboard: null,
      catalogs: null,
    };

    const qParams = () => {
      const p = new URLSearchParams();
      if (state.sessionId) p.set('session_id', state.sessionId);
      if (state.financialYear) p.set('financial_year', state.financialYear);
      if (state.monthKey) p.set('month_key', state.monthKey);
      if (state.date) p.set('date', state.date);
      return p.toString();
    };

    async function loadBase() {
      const [dash, cfg] = await Promise.all([
        api(`/api/erp/pm-poshan/v2/dashboard?${qParams()}`),
        api('/api/erp/pm-poshan/v2/config'),
      ]);
      state.dashboard = dash;
      state.catalogs = cfg;
    }

    try {
      await loadBase();
    } catch (e) {
      el.innerHTML = `<div class="card"><h3>PM POSHAN Module Error</h3><p class="muted">${esc(e.message)}</p></div>`;
      return;
    }

    function renderShell() {
      const d = state.dashboard || {};
      const k = d.kpis || {};
      const animOn = animEnabled();
      const covPct = Number(k.daily_coverage_pct || 0);
      const grainKg = Number(k.current_food_grain_stock || 0);
      const ingKg = Number(k.current_ingredient_stock || 0);
      const fundBal = Number(k.available_fund_balance || 0);
      const fRec = Number(k.total_fund_received || 0);
      const fExp = Number(k.total_expenditure || 0);

      const sessOpts = sessions.map(s => `<option value="${s.id}" ${String(s.id) === String(state.sessionId) ? 'selected' : ''}>${esc(s.name)}</option>`).join('');
      const fyOpts = ['2024-25', '2025-26', '2026-27', '2027-28'].map(f => `<option value="${f}" ${f === state.financialYear ? 'selected' : ''}>FY ${esc(f)}</option>`).join('');

      el.innerHTML = `
        <div class="pm-v2-root ${animOn ? 'pm-anim-on' : 'pm-anim-off'}">
          <div class="stu-hub-hero" style="margin-bottom:16px">
            <div class="stu-hub-hero-grid">
              <div class="stu-owl-panel">
                <div id="pm-owl-stage" style="width:108px;min-height:112px;margin:0 auto"></div>
                <div id="pm-owl-say" style="margin-top:6px;font-size:12px;color:#e0e7ff;line-height:1.35">
                  Namaste! I am ready to track today's PM POSHAN meals, grain stock, funds &amp; registers.
                </div>
              </div>
              <div style="display:flex;flex-direction:column;gap:12px">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px">
                  <div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#fde047;font-weight:700">
                      Fuleswari Girls' HS School, Sivasagar &bull; Integrated MDM System
                    </div>
                    <h2 style="margin:2px 0 4px;color:#fff;font-size:22px">PM POSHAN (Mid-Day Meal) Management</h2>
                    <p style="margin:0;color:#c7d2fe;font-size:13px">
                      Daily Feeding, Food Grain &amp; Stock Control, Fund Accounting, 10 Official Registers &amp; 24 Statutory Reports
                    </p>
                  </div>
                  <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                    ${sessOpts ? `<select id="pm-sel-session" aria-label="Academic Session" style="padding:7px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.45);color:#fff">${sessOpts}</select>` : ''}
                    <select id="pm-sel-fy" aria-label="Financial Year" style="padding:7px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.45);color:#fff">${fyOpts}</select>
                    <input id="pm-sel-month" type="month" value="${esc(state.monthKey)}" aria-label="Month Filter" style="padding:6px 10px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.45);color:#fff">
                    <button id="pm-btn-anim" class="btn btn-sm" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">
                      Animations: ${animOn ? 'ON' : 'OFF'}
                    </button>
                    ${canWrite ? `<button id="pm-qa-daily" class="btn btn-sm" style="background:#fde047;color:#1e1b4b;border-color:#fde047;font-weight:700">+ Record Today's Meal</button>` : ''}
                  </div>
                </div>

                <div class="stu-hub-kpis" style="grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px">
                  <div class="stu-kpi-glass"><small>Enrolled Students</small><strong data-count-to="${k.total_enrolled_students || 0}">${k.total_enrolled_students || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Present Today</small><strong data-count-to="${k.students_present_today || 0}">${k.students_present_today || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Availed Meal Today</small><strong data-count-to="${k.students_availed_today || 0}">${k.students_availed_today || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Total Meals Served</small><strong data-count-to="${k.total_meals_served || 0}">${k.total_meals_served || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Daily Coverage %</small><strong>${covPct.toFixed(1)}%</strong></div>
                  <div class="stu-kpi-glass"><small>Food Grain Stock</small><strong>${grainKg.toFixed(1)} kg</strong></div>
                  <div class="stu-kpi-glass"><small>Ingredient Stock</small><strong>${ingKg.toFixed(1)} kg</strong></div>
                  <div class="stu-kpi-glass"><small>Low Stock Alerts</small><strong data-count-to="${k.low_stock_items || 0}">${k.low_stock_items || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Fund Received</small><strong>Rs. ${Math.round(fRec).toLocaleString()}</strong></div>
                  <div class="stu-kpi-glass"><small>Expenditure</small><strong>Rs. ${Math.round(fExp).toLocaleString()}</strong></div>
                  <div class="stu-kpi-glass"><small>Available Balance</small><strong>Rs. ${Math.round(fundBal).toLocaleString()}</strong></div>
                  <div class="stu-kpi-glass"><small>Pending Daily Entries</small><strong data-count-to="${k.pending_daily_entries || 0}">${k.pending_daily_entries || 0}</strong></div>
                  <div class="stu-kpi-glass"><small>Monthly Report</small><strong style="font-size:13px">${esc(k.monthly_report_status || 'OPEN')}</strong></div>
                  <div class="stu-kpi-glass"><small>Quarterly Status</small><strong style="font-size:13px">${esc(k.quarterly_report_status || 'ACTIVE')}</strong></div>
                </div>
              </div>
            </div>
          </div>

          <div class="card" style="padding:10px 14px;margin-bottom:14px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
            <div style="display:flex;gap:6px;flex-wrap:wrap" id="pm-nav-tabs">
              ${[
                ['overview', 'Overview Hub'],
                ['daily', '1. Daily Meals & Menus'],
                ['stock', '2. Grain & Stock Control'],
                ['funds', '3. Funds, CCH & Inspections'],
                ['registers', '4. Digital Registers (10)'],
                ['reports', '5. Monthly & Quarterly (24)'],
                ['approvals', 'Clearance & Rules'],
              ].map(([id, lbl]) => `
                <button class="btn btn-sm ${state.tab === id ? 'btn-primary' : ''}" data-pm-tab="${id}">${esc(lbl)}</button>
              `).join('')}
            </div>
            <div style="font-size:12px;color:var(--muted)">
              Formula: <strong>${esc(d.coverage?.definition || 'Coverage = (Availed / Present) x 100')}</strong>
            </div>
          </div>

          <div id="pm-tab-body"></div>
        </div>`;

      owlCtrl = null;
      if (window.SmartOwl && $('#pm-owl-stage', el)) {
        owlCtrl = window.SmartOwl.mount($('#pm-owl-stage', el), {
          size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2000, showBubble: false,
        });
      }
      runCountUps(el);

      $('#pm-btn-anim', el).addEventListener('click', () => {
        localStorage.setItem(ANIM_KEY, animEnabled() ? '0' : '1');
        renderShell();
      });
      $('#pm-sel-fy', el).addEventListener('change', async e => {
        state.financialYear = e.target.value;
        await reloadAndRender();
      });
      $('#pm-sel-month', el).addEventListener('change', async e => {
        state.monthKey = e.target.value || monthNow;
        state.dateFrom = `${state.monthKey}-01`;
        await reloadAndRender();
      });
      const selSess = $('#pm-sel-session', el);
      if (selSess) {
        selSess.addEventListener('change', async e => {
          state.sessionId = e.target.value;
          await reloadAndRender();
        });
      }
      const qaBtn = $('#pm-qa-daily', el);
      if (qaBtn) {
        qaBtn.addEventListener('click', () => {
          state.tab = 'daily';
          renderShell();
        });
      }
      $$('[data-pm-tab]', el).forEach(btn => {
        btn.addEventListener('click', () => {
          state.tab = btn.dataset.pmTab;
          $$('[data-pm-tab]', el).forEach(b => b.classList.toggle('btn-primary', b.dataset.pmTab === state.tab));
          renderTab();
        });
      });

      renderTab();
    }

    async function reloadAndRender() {
      await loadBase();
      renderShell();
    }

    async function renderTab() {
      const host = $('#pm-tab-body', el);
      if (!host) return;
      host.innerHTML = B.renderLoading ? B.renderLoading('Loading PM POSHAN workspace...') : '<div class="card">Loading...</div>';
      try {
        if (state.tab === 'overview') await renderOverviewTab(host);
        else if (state.tab === 'daily') await renderDailyTab(host);
        else if (state.tab === 'stock') await renderStockTab(host);
        else if (state.tab === 'funds') await renderFundsTab(host);
        else if (state.tab === 'registers') await renderRegistersTab(host);
        else if (state.tab === 'reports') await renderReportsTab(host);
        else if (state.tab === 'approvals') await renderApprovalsTab(host);
      } catch (err) {
        host.innerHTML = `<div class="card"><h3>Error Loading Section</h3><p class="muted">${esc(err.message)}</p></div>`;
        setOwl(el, 'error', 'Something needed attention while loading this view.');
      }
    }

    // =========================================================================
    // TAB 0: OVERVIEW HUB
    // =========================================================================
    async function renderOverviewTab(host) {
      const d = state.dashboard || {};
      const k = d.kpis || {};
      const low = (d.balances || []).filter(b => b.low_stock);
      const recs = d.recent_receipts || [];
      const fnds = (d.recent_issues || []);
      const pend = (d.meals || []).filter(m => ['DRAFT', 'SUBMITTED', 'RETURNED'].includes((m.verification_status || 'DRAFT').toUpperCase()));
      const acts = [
        ['daily', '1. Daily Meal & Attendance', 'Log daily attendance, menu, meal timings, hygiene & verification workflow.', `${k.students_availed_today || 0} Today`, '#3563f5'],
        ['stock', '2. Food Grain & Stock Control', 'Stock receipts, issue vouchers, chronological ledger, adjustments & grain variance.', `${k.low_stock_items || 0} Low`, '#7546f5'],
        ['funds', '3. Fund & CCH Management', 'Grants, expenditure approval gate, UC bills, Cook-Cum-Helper attendance & kitchen logs.', `Rs. ${Math.round(k.available_fund_balance || 0)}`, '#0ea5e9'],
        ['registers', '4. Ten Digital Registers', 'Official attendance, preparation, grain, ingredients, funds, CCH & monitoring registers.', '10 Registers', '#10b981'],
        ['reports', '5. Monthly & Quarterly Reports', '14 Monthly + 10 Quarterly reports with Data Quality Validator & Letterhead PDF/XLSX.', '24 Reports', '#f59e0b'],
      ];

      host.innerHTML = `
        <div class="stu-act-grid" style="margin-bottom:16px">
          ${acts.map(([tabId, title, desc, badge, clr]) => `
            <div class="stu-act-card" data-jump-tab="${tabId}" style="cursor:pointer">
              <span class="stu-act-badge" style="background:${clr}20;color:${clr}">${esc(badge)}</span>
              <div class="stu-act-icon" style="background:${clr}18;color:${clr}">${ic ? ic('clipboard') : ''}</div>
              <div class="stu-act-title">${esc(title)}</div>
              <div class="stu-act-desc">${esc(desc)}</div>
            </div>
          `).join('')}
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
          <div class="card">
            <h3 style="margin-top:0">Low Stock &amp; Reorder Alerts (${low.length})</h3>
            ${low.length ? `
              <table class="tbl"><thead><tr><th>Item</th><th>Balance</th><th>Reorder</th><th>Store</th></tr></thead><tbody>
                ${low.map(b => `<tr><td><strong>${esc(b.item_name)}</strong></td><td><span class="badge badge-err">${b.closing_balance} ${esc(b.unit)}</span></td><td>${b.reorder_level}</td><td>${esc(b.store_location)}</td></tr>`).join('')}
              </tbody></table>` : '<p class="muted">All PM POSHAN items are above configured reorder levels.</p>'}
          </div>

          <div class="card">
            <h3 style="margin-top:0">Pending Daily Entries (${pend.length})</h3>
            ${pend.length ? `
              <table class="tbl"><thead><tr><th>Date</th><th>Classes</th><th>Meals</th><th>Status</th></tr></thead><tbody>
                ${pend.slice(0, 6).map(p => `<tr><td>${esc(p.meal_date)}</td><td>${esc(p.classes_served)}</td><td>${p.meals_served}</td><td><span class="badge ${badgeCls(p.verification_status)}">${esc(p.verification_status || 'DRAFT')}</span></td></tr>`).join('')}
              </tbody></table>` : '<p class="muted">No unapproved or returned daily meal entries pending.</p>'}
          </div>

          <div class="card">
            <h3 style="margin-top:0">Recent Stock Receipts</h3>
            ${recs.length ? `
              <table class="tbl"><thead><tr><th>Date</th><th>Voucher</th><th>Item</th><th>Qty</th><th>Status</th></tr></thead><tbody>
                ${recs.map(r => `<tr><td>${esc(r.entry_date)}</td><td>${esc(r.voucher_no || r.vendor_or_ref || '-')}</td><td>${esc(r.item_name)}</td><td>+${r.qty_in} ${esc(r.unit)}</td><td><span class="badge ${badgeCls(r.tx_status)}">${esc(r.tx_status || 'CONFIRMED')}</span></td></tr>`).join('')}
              </tbody></table>` : '<p class="muted">No recent stock receipts recorded.</p>'}
          </div>

          <div class="card">
            <h3 style="margin-top:0">Recent Stock Issues &amp; Consumption</h3>
            ${fnds.length ? `
              <table class="tbl"><thead><tr><th>Date</th><th>Voucher</th><th>Item</th><th>Qty Out</th><th>Type</th></tr></thead><tbody>
                ${fnds.map(f => `<tr><td>${esc(f.entry_date)}</td><td>${esc(f.voucher_no || f.vendor_or_ref || '-')}</td><td>${esc(f.item_name)}</td><td>-${f.qty_out} ${esc(f.unit)}</td><td><span class="badge ${badgeCls(f.tx_status)}">${esc(f.entry_type)}</span></td></tr>`).join('')}
              </tbody></table>` : '<p class="muted">No stock issues recorded yet.</p>'}
          </div>
        </div>`;

      $$('[data-jump-tab]', host).forEach(card => {
        card.addEventListener('click', () => {
          state.tab = card.dataset.jumpTab;
          renderShell();
        });
      });
    }

    // =========================================================================
    // TAB 1: DAILY MEALS & ATTENDANCE + MENUS + NORMS
    // =========================================================================
    async function renderDailyTab(host) {
      const [dailyRes, menusRes] = await Promise.all([
        api(`/api/erp/pm-poshan/v2/daily-entries?session_id=${encodeURIComponent(state.sessionId)}`),
        api('/api/erp/pm-poshan/menus?active_only=false'),
      ]);
      const entries = dailyRes.items || [];
      const menus = menusRes.items || [];
      const norms = state.dashboard?.norms || [];
      const k = state.dashboard?.kpis || {};

      host.innerHTML = `
        <div style="display:grid;grid-template-columns:1fr;gap:14px">
          ${canWrite ? `
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h3 style="margin:0" id="pm-daily-form-title">Daily Meal &amp; Attendance Entry Form</h3>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button class="btn btn-sm" id="pm-btn-pull-att">Pull School Attendance</button>
                <button class="btn btn-sm" id="pm-btn-calc-norms">Auto-Calculate Stock Norms</button>
                <button class="btn btn-sm" id="pm-btn-reset-daily">Clear / New Entry</button>
              </div>
            </div>
            <form id="pm-daily-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px">
              <input type="hidden" name="id" value="">
              <label>Meal Date *<input class="inp" type="date" name="meal_date" value="${esc(today)}" required></label>
              <label>Classes Served *<input class="inp" name="classes_served" value="Class VI - VIII" required></label>
              <label>Grade Band
                <select class="inp" name="grade_band">
                  <option value="UPPER_PRIMARY">Upper Primary (VI-VIII)</option>
                  <option value="PRIMARY">Primary (I-V)</option>
                  <option value="SECONDARY">Secondary (IX-X)</option>
                </select>
              </label>
              <label>Shift Code<input class="inp" name="shift_code" value="MAIN"></label>
              <label>Total Enrolled<input class="inp" type="number" min="0" name="total_enrolled" value="${k.total_enrolled_students || 0}"></label>
              <label>Boys Present<input class="inp" type="number" min="0" name="boys_present" value="0"></label>
              <label>Girls Present<input class="inp" type="number" min="0" name="girls_present" value="0"></label>
              <label>Total Present *<input class="inp" type="number" min="0" name="students_present" value="0" required></label>
              <label>Students Availed Meal *<input class="inp" type="number" min="0" name="meals_served" value="0" required></label>
              <label>Total Meals Prepared<input class="inp" type="number" min="0" name="meals_prepared" value="0"></label>
              <label>Menu of the Day
                <select class="inp" name="menu_id">
                  <option value="">-- Select Configured Menu --</option>
                  ${menus.map(m => `<option value="${m.id}" data-items="${esc(m.menu_items)}">${esc(m.day_of_week)}: ${esc(m.menu_name)}</option>`).join('')}
                </select>
              </label>
              <label>Food Prepared / Items *<input class="inp" name="menu_items" placeholder="Rice, Dal &amp; Sabzi" required></label>
              <label>Meal Type
                <select class="inp" name="meal_type">
                  <option value="HOT_COOKED_LUNCH">Hot Cooked Lunch</option>
                  <option value="SPECIAL_MEAL">Special / Tithi Bhojan</option>
                </select>
              </label>
              <label>Cook-Cum-Helpers Present<input class="inp" type="number" min="0" name="cook_cum_helpers_present" value="2"></label>
              <label>Cook / Helper Names<input class="inp" name="cook_helper_details" placeholder="Head Cook &amp; Helpers"></label>
              <label>Prep Start Time<input class="inp" type="time" name="prep_start_time" value="09:30"></label>
              <label>Serving Time<input class="inp" type="time" name="serving_time" value="12:30"></label>
              <label>Meal Quality
                <select class="inp" name="meal_quality"><option value="GOOD">GOOD</option><option value="SATISFACTORY">SATISFACTORY</option><option value="NEEDS_IMPROVEMENT">NEEDS_IMPROVEMENT</option></select>
              </label>
              <label>Hygiene Status
                <select class="inp" name="hygiene_status"><option value="CLEAN">CLEAN</option><option value="NEEDS_ATTENTION">NEEDS_ATTENTION</option></select>
              </label>
              <label>Drinking Water
                <select class="inp" name="water_availability"><option value="ADEQUATE">ADEQUATE</option><option value="LIMITED">LIMITED</option></select>
              </label>
              <label>Rice Consumed (kg)<input class="inp" type="number" step="0.001" min="0" name="rice_consumed_kg" value="0"></label>
              <label>Dal Consumed (kg)<input class="inp" type="number" step="0.001" min="0" name="dal_consumed_kg" value="0"></label>
              <label>Oil Consumed (kg/L)<input class="inp" type="number" step="0.001" min="0" name="oil_consumed_kg" value="0"></label>
              <label>Veg Cost (Rs.)<input class="inp" type="number" step="0.01" min="0" name="veg_cost" value="0"></label>
              <label>Other Cost (Rs.)<input class="inp" type="number" step="0.01" min="0" name="other_cost" value="0"></label>
              <label style="grid-column:span 2">Remarks<input class="inp" name="remarks" placeholder="Daily observation or notes"></label>
              <div style="grid-column:1/-1;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
                <span id="pm-cov-live" class="badge">Live Coverage: 0.0% | Not Availed: 0</span>
                <button type="submit" class="btn btn-primary" data-submit-mode="draft">Save as Draft</button>
                <button type="button" class="btn" id="pm-btn-save-submit">Save &amp; Submit for Verification</button>
              </div>
            </form>
          </div>` : ''}

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h3 style="margin:0">Daily Meal &amp; Attendance Records (${entries.length})</h3>
              <button class="btn btn-sm" id="pm-btn-daily-pdf">Download Daily Register PDF</button>
            </div>
            <div style="overflow:auto">
              <table class="tbl">
                <thead><tr>
                  <th>Date</th><th>Classes</th><th>Present</th><th>Availed</th><th>Not Availed</th><th>Coverage %</th><th>Prepared</th><th>Food Items</th><th>Quality</th><th>Status</th><th>Actions</th>
                </tr></thead>
                <tbody>
                  ${entries.length ? entries.map(r => {
                    const pres = r.students_present || r.enrolled_present || 0;
                    const cov = pres > 0 ? ((r.meals_served / pres) * 100).toFixed(1) : '0.0';
                    const vs = (r.verification_status || 'DRAFT').toUpperCase();
                    return `<tr>
                      <td><strong>${esc(r.meal_date)}</strong><br><small class="muted">${esc(r.day_of_week || '')}</small></td>
                      <td>${esc(r.classes_served)}</td>
                      <td>${pres}</td>
                      <td><strong>${r.meals_served}</strong></td>
                      <td>${r.students_not_availed != null ? r.students_not_availed : Math.max(0, pres - r.meals_served)}</td>
                      <td>${cov}%</td>
                      <td>${r.meals_prepared || r.meals_served}</td>
                      <td>${esc(r.menu_items)}</td>
                      <td><span class="badge ${badgeCls(r.meal_quality)}">${esc(r.meal_quality || 'GOOD')}</span></td>
                      <td><span class="badge ${badgeCls(vs)}">${esc(vs)}</span></td>
                      <td style="white-space:nowrap">
                        ${canWrite && ['DRAFT', 'RETURNED'].includes(vs) ? `<button class="btn btn-sm" data-daily-edit="${r.id}">Edit</button> <button class="btn btn-sm" data-daily-act="SUBMIT" data-id="${r.id}">Submit</button>` : ''}
                        ${canVerify && vs === 'SUBMITTED' ? `<button class="btn btn-sm" data-daily-act="VERIFY" data-id="${r.id}">Verify</button>` : ''}
                        ${isPrincipal && ['SUBMITTED', 'VERIFIED'].includes(vs) ? `<button class="btn btn-sm btn-primary" data-daily-act="APPROVE" data-id="${r.id}">Approve</button> <button class="btn btn-sm" data-daily-act="RETURN" data-id="${r.id}">Return</button>` : ''}
                      </td>
                    </tr>`;
                  }).join('') : '<tr><td colspan="11" class="muted">No daily meal records logged yet for this session.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <h3 style="margin:0">Weekly Configurable Menu Planner</h3>
                ${canWrite ? '<button class="btn btn-sm" id="pm-btn-new-menu">+ Add / Edit Menu</button>' : ''}
              </div>
              <table class="tbl"><thead><tr><th>Day</th><th>Menu</th><th>Items</th><th>Band</th></tr></thead><tbody>
                ${menus.map(m => `<tr><td>${esc(m.day_of_week)}</td><td>${esc(m.menu_name)}</td><td>${esc(m.menu_items)}</td><td>${esc(m.grade_band)}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">No menus configured.</td></tr>'}
              </tbody></table>
            </div>

            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <h3 style="margin:0">Configured Per-Student Norms (g/day)</h3>
                ${isPrincipal ? '<button class="btn btn-sm" id="pm-btn-edit-norm">+ Configure Norm</button>' : ''}
              </div>
              <table class="tbl"><thead><tr><th>Item</th><th>Code</th><th>Primary</th><th>Upper Pri</th><th>Reorder</th></tr></thead><tbody>
                ${norms.map(n => `<tr><td>${esc(n.item_name)}</td><td>${esc(n.item_code || '-')}</td><td>${n.primary_per_student_g}g</td><td>${n.upper_primary_per_student_g}g</td><td>${n.reorder_level} ${esc(n.unit)}</td></tr>`).join('')}
              </tbody></table>
            </div>
          </div>
        </div>`;

      const form = $('#pm-daily-form', host);
      const updateLiveCov = () => {
        if (!form) return;
        const pres = Number(form.students_present.value || 0);
        const srv = Number(form.meals_served.value || 0);
        const notAv = Math.max(0, pres - srv);
        const pct = pres > 0 ? ((srv / pres) * 100).toFixed(1) : '0.0';
        const badge = $('#pm-cov-live', host);
        if (badge) badge.textContent = `Live Coverage: ${pct}% | Not Availed: ${notAv}`;
      };

      if (form) {
        form.boys_present.addEventListener('input', () => {
          form.students_present.value = Number(form.boys_present.value || 0) + Number(form.girls_present.value || 0);
          updateLiveCov();
        });
        form.girls_present.addEventListener('input', () => {
          form.students_present.value = Number(form.boys_present.value || 0) + Number(form.girls_present.value || 0);
          updateLiveCov();
        });
        form.students_present.addEventListener('input', updateLiveCov);
        form.meals_served.addEventListener('input', updateLiveCov);
        form.menu_id.addEventListener('change', e => {
          const opt = e.target.selectedOptions[0];
          if (opt && opt.dataset.items) form.menu_items.value = opt.dataset.items;
        });

        const submitDaily = async (submitNow) => {
          const fd = Object.fromEntries(new FormData(form).entries());
          fd.session_id = state.sessionId ? Number(state.sessionId) : null;
          fd.submit_now = Boolean(submitNow);
          try {
            setOwl(el, 'working', 'Saving daily PM POSHAN meal entry...');
            const res = await api('/api/erp/pm-poshan/v2/daily-entries', { method: 'POST', body: fd });
            const w = res.item?.warnings || [];
            toast(w.length ? `Saved with notice: ${w[0]}` : (submitNow ? 'Daily entry saved and submitted.' : 'Daily entry saved as draft.'), 'ok');
            setOwl(el, 'success', 'Daily meal entry recorded cleanly.');
            await reloadAndRender();
          } catch (err) {
            setOwl(el, 'error', err.message);
            toast(err.message, 'err');
          }
        };

        form.addEventListener('submit', e => {
          e.preventDefault();
          submitDaily(false);
        });
        $('#pm-btn-save-submit', host).addEventListener('click', () => submitDaily(true));
        $('#pm-btn-reset-daily', host).addEventListener('click', () => {
          form.reset();
          form.id.value = '';
          form.meal_date.value = today;
          $('#pm-daily-form-title', host).textContent = 'Daily Meal & Attendance Entry Form';
          updateLiveCov();
        });
        $('#pm-btn-pull-att', host).addEventListener('click', async () => {
          try {
            const att = await api(`/api/erp/pm-poshan/eligible-attendance?meal_date=${encodeURIComponent(form.meal_date.value || today)}&grade_band=${encodeURIComponent(form.grade_band.value || 'UPPER_PRIMARY')}`);
            const pres = att.suggested_eligible_present || att.attendance_present_count || 0;
            form.total_enrolled.value = att.enrolled_count || form.total_enrolled.value || 0;
            form.students_present.value = pres;
            form.meals_served.value = pres;
            form.meals_prepared.value = pres;
            updateLiveCov();
            toast(`Pulled ${pres} eligible present students (Enrolled: ${att.enrolled_count || 0}).`, 'ok');
          } catch (err) {
            toast(err.message, 'err');
          }
        });
        $('#pm-btn-calc-norms', host).addEventListener('click', async () => {
          try {
            const calc = await api('/api/erp/pm-poshan/calculate', {
              method: 'POST',
              body: { meals_served: Number(form.meals_served.value || 0), grade_band: form.grade_band.value },
            });
            const items = calc.items || [];
            const getK = kw => (items.find(i => i.item_name.toLowerCase().includes(kw)) || {}).required_qty || 0;
            form.rice_consumed_kg.value = getK('rice');
            form.dal_consumed_kg.value = getK('dal');
            form.oil_consumed_kg.value = getK('oil');
            toast('Calculated expected norm quantities for Rice, Dal & Oil.', 'ok');
          } catch (err) {
            toast(err.message, 'err');
          }
        });
      }

      const dailyPdf = $('#pm-btn-daily-pdf', host);
      if (dailyPdf) {
        dailyPdf.addEventListener('click', () => download(`/api/erp/pm-poshan/v2/daily-entries/pdf?session_id=${encodeURIComponent(state.sessionId)}`, dailyPdf));
      }

      $$('[data-daily-edit]', host).forEach(btn => {
        btn.addEventListener('click', () => {
          const row = entries.find(x => String(x.id) === btn.dataset.dailyEdit);
          if (!row || !form) return;
          $('#pm-daily-form-title', host).textContent = `Edit Daily Entry — ${row.meal_date}`;
          Object.keys(row).forEach(k => { if (form.elements[k]) form.elements[k].value = row[k] ?? ''; });
          form.students_present.value = row.students_present || row.enrolled_present || 0;
          updateLiveCov();
          form.scrollIntoView({ behavior: animEnabled() ? 'smooth' : 'auto' });
        });
      });

      $$('[data-daily-act]', host).forEach(btn => {
        btn.addEventListener('click', async () => {
          const act = btn.dataset.dailyAct;
          let remarks = '';
          if (act === 'RETURN') {
            remarks = window.prompt('Enter remarks for returning this daily entry for correction:');
            if (!remarks) return;
          }
          try {
            await api(`/api/erp/pm-poshan/v2/daily-entries/${btn.dataset.id}/transition`, { method: 'POST', body: { action: act, remarks } });
            toast(`Daily entry ${act} completed.`, 'ok');
            await reloadAndRender();
          } catch (err) {
            toast(err.message, 'err');
          }
        });
      });

      const menuBtn = $('#pm-btn-new-menu', host);
      if (menuBtn && modal) {
        menuBtn.addEventListener('click', () => {
          modal('Configure PM POSHAN Menu', `
            <form id="pm-menu-modal" style="display:grid;gap:10px">
              <label>Day of Week<select class="inp" name="day_of_week">
                ${['MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY'].map(d => `<option>${d}</option>`).join('')}
              </select></label>
              <label>Menu Name *<input class="inp" name="menu_name" required placeholder="Khichdi &amp; Boiled Egg / Sabzi"></label>
              <label>Menu Items *<input class="inp" name="menu_items" required placeholder="Rice, Moong Dal, Seasonal Vegetables"></label>
              <label>Grade Band<select class="inp" name="grade_band"><option value="UPPER_PRIMARY">UPPER_PRIMARY</option><option value="PRIMARY">PRIMARY</option><option value="ALL">ALL</option></select></label>
              <div style="display:flex;justify-content:flex-end;gap:8px"><button type="submit" class="btn btn-primary">Save Menu</button></div>
            </form>`);
          const mf = $('#pm-menu-modal');
          mf.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('/api/erp/pm-poshan/menus', { method: 'POST', body: Object.fromEntries(new FormData(mf).entries()) });
              closeModal();
              toast('Menu saved.', 'ok');
              renderTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const normBtn = $('#pm-btn-edit-norm', host);
      if (normBtn && modal) {
        normBtn.addEventListener('click', () => {
          modal('Configure Per-Student Item Norm', `
            <form id="pm-norm-modal" style="display:grid;gap:10px">
              <label>Item Name *<input class="inp" name="item_name" required placeholder="Rice"></label>
              <label>Unit *<input class="inp" name="unit" value="kg" required></label>
              <label>Primary (g/student)<input class="inp" type="number" step="0.1" name="primary_per_student_g" value="100"></label>
              <label>Upper Primary (g/student)<input class="inp" type="number" step="0.1" name="upper_primary_per_student_g" value="150"></label>
              <label>Reorder Level<input class="inp" type="number" step="0.1" name="reorder_level" value="25"></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Norm</button></div>
            </form>`);
          const nf = $('#pm-norm-modal');
          nf.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('/api/erp/pm-poshan/norms', { method: 'POST', body: Object.fromEntries(new FormData(nf).entries()) });
              closeModal();
              toast('Norm saved.', 'ok');
              await reloadAndRender();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }
    }

    // =========================================================================
    // TAB 2: FOOD GRAIN, STOCK RECEIPTS/ISSUES, ADJUSTMENTS & VARIANCE
    // =========================================================================
    async function renderStockTab(host) {
      const [balRes, recRes, ledRes, adjRes, allocRes, varRes] = await Promise.all([
        api('/api/erp/pm-poshan/v2/stock/balances'),
        api('/api/erp/pm-poshan/v2/stock/receipts'),
        api(`/api/erp/pm-poshan/v2/stock/ledger?date_from=${encodeURIComponent(state.dateFrom)}&date_to=${encodeURIComponent(state.dateTo)}`),
        api('/api/erp/pm-poshan/v2/stock/adjustments'),
        api(`/api/erp/pm-poshan/v2/foodgrain/allocations?financial_year=${encodeURIComponent(state.financialYear)}`),
        api(`/api/erp/pm-poshan/v2/foodgrain/variance?date_from=${encodeURIComponent(state.dateFrom)}&date_to=${encodeURIComponent(state.dateTo)}`),
      ]);
      const bals = balRes.items || [];
      const recs = recRes.items || [];
      const adjs = adjRes.items || [];
      const allocs = allocRes.items || [];
      const cats = state.catalogs?.stock_categories || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h3 style="margin:0">Current Store &amp; Stock Balances</h3>
              ${canWrite ? `
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <button class="btn btn-sm btn-primary" id="pm-btn-new-receipt">+ Stock Receipt</button>
                  <button class="btn btn-sm" id="pm-btn-new-issue">+ Stock Issue Voucher</button>
                  <button class="btn btn-sm" id="pm-btn-new-adj">+ Adjustment / Reversal Req</button>
                  <button class="btn btn-sm" id="pm-btn-new-alloc">+ Food Grain Allocation</button>
                </div>` : ''}
            </div>
            <table class="tbl"><thead><tr>
              <th>Code</th><th>Item</th><th>Category</th><th>Opening</th><th>Receipts</th><th>Issued</th><th>Used</th><th>Adj</th><th>Closing</th><th>Reorder</th><th>Alert</th>
            </tr></thead><tbody>
              ${bals.map(b => `<tr>
                <td>${esc(b.item_code || '-')}</td>
                <td><strong>${esc(b.item_name)}</strong><br><small class="muted">${esc(b.store_location)}</small></td>
                <td>${esc(b.stock_category)}</td>
                <td>${b.opening}</td><td>${b.receipts}</td><td>${b.issued}</td><td>${b.consumed}</td><td>${b.adjustments}</td>
                <td><strong>${b.closing_balance} ${esc(b.unit)}</strong></td>
                <td>${b.reorder_level}</td>
                <td><span class="badge ${b.low_stock ? 'badge-err' : 'badge-ok'}">${b.low_stock ? 'LOW STOCK' : 'OK'}</span></td>
              </tr>`).join('')}
            </tbody></table>
          </div>

          <div class="card">
            <h3 style="margin-top:0">Stock Receipts (Draft &rarr; Confirmed Ledger)</h3>
            <table class="tbl"><thead><tr>
              <th>Date</th><th>Voucher</th><th>Item</th><th>Qty</th><th>Total Amt</th><th>Vendor / Challan</th><th>Status</th><th>Actions</th>
            </tr></thead><tbody>
              ${recs.length ? recs.map(r => `<tr>
                <td>${esc(r.receipt_date)}</td>
                <td><strong>${esc(r.voucher_no)}</strong></td>
                <td>${esc(r.item_name)}</td>
                <td>${r.qty_received} ${esc(r.unit)}</td>
                <td>Rs. ${Number(r.total_amount || 0).toFixed(2)}</td>
                <td>${esc(r.vendor_name || '-')} ${r.challan_no ? `/ ${esc(r.challan_no)}` : ''}</td>
                <td><span class="badge ${badgeCls(r.status)}">${esc(r.status)}</span></td>
                <td style="white-space:nowrap">
                  ${canWrite && r.status === 'DRAFT' ? `<button class="btn btn-sm btn-primary" data-rec-confirm="${r.id}">Confirm</button> <button class="btn btn-sm" data-rec-cancel="${r.id}">Cancel</button>` : ''}
                  <button class="btn btn-sm" data-voucher-pdf="RECEIPT:${r.id}">Voucher PDF</button>
                </td>
              </tr>`).join('') : '<tr><td colspan="8" class="muted">No stock receipts recorded yet.</td></tr>'}
            </tbody></table>
          </div>

          <div class="card">
            <h3 style="margin-top:0">Chronological Item Stock Ledger (${ledRes.entries?.length || 0} Entries)</h3>
            <p class="muted" style="font-size:12px">Opening: ${ledRes.opening_balance} + Receipts: ${ledRes.receipts} - Issues: ${ledRes.issues} - Consumption: ${ledRes.consumption} +/- Adjustments: ${ledRes.adjustments} = <strong>Closing: ${ledRes.closing_balance}</strong></p>
            <div style="overflow:auto">
              <table class="tbl"><thead><tr><th>Date</th><th>Voucher</th><th>Item</th><th>Type</th><th>Qty In</th><th>Qty Out</th><th>Balance</th><th>Tx Status</th><th>PDF</th></tr></thead><tbody>
                ${(ledRes.entries || []).map(e => `<tr>
                  <td>${esc(e.entry_date)}</td><td>${esc(e.voucher_no || e.vendor_or_ref || '-')}</td>
                  <td>${esc(e.item_name)}</td><td>${esc(e.entry_type)}</td>
                  <td>${e.qty_in}</td><td>${e.qty_out}</td><td><strong>${e.running_balance}</strong></td>
                  <td><span class="badge ${badgeCls(e.tx_status)}">${esc(e.tx_status || 'CONFIRMED')}</span></td>
                  <td><button class="btn btn-sm" data-voucher-pdf="LEDGER:${e.id}">PDF</button></td>
                </tr>`).join('') || '<tr><td colspan="9" class="muted">No ledger transactions in selected date window.</td></tr>'}
              </tbody></table>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
            <div class="card">
              <h3 style="margin-top:0">Food Grain Variance (Expected Norm vs Actual)</h3>
              <p class="muted" style="font-size:12px">Expected: <strong>${varRes.total_expected_kg} kg</strong> | Actual Recorded: <strong>${varRes.total_actual_kg} kg</strong> | Variance: <strong>${varRes.total_variance_kg} kg</strong></p>
              <table class="tbl"><thead><tr><th>Date</th><th>Meals</th><th>Exp (kg)</th><th>Act (kg)</th><th>Var</th><th>Status</th></tr></thead><tbody>
                ${(varRes.daily_rows || []).map(v => `<tr><td>${esc(v.meal_date)}</td><td>${v.meals_served}</td><td>${v.expected_kg}</td><td>${v.actual_kg}</td><td>${v.variance_kg}</td><td><span class="badge ${badgeCls(v.variance_status)}">${esc(v.variance_status)}</span></td></tr>`).join('') || '<tr><td colspan="6" class="muted">No daily feeding records in range.</td></tr>'}
              </tbody></table>
            </div>

            <div class="card">
              <h3 style="margin-top:0">Stock Adjustments &amp; Food Grain Allocations</h3>
              <table class="tbl"><thead><tr><th>Date</th><th>Item</th><th>Type / Delta</th><th>Status</th><th>Action</th></tr></thead><tbody>
                ${adjs.map(a => `<tr>
                  <td>${esc(a.adj_date)}</td><td>${esc(a.item_name)}<br><small class="muted">${esc(a.reason)}</small></td>
                  <td>${esc(a.adj_type)} (${a.qty_delta})</td>
                  <td><span class="badge ${badgeCls(a.status)}">${esc(a.status)}</span></td>
                  <td>${isPrincipal && a.status === 'PENDING' ? `<button class="btn btn-sm btn-primary" data-adj-act="APPROVE:${a.id}">Approve</button> <button class="btn btn-sm" data-adj-act="REJECT:${a.id}">Reject</button>` : '-'}</td>
                </tr>`).join('') || '<tr><td colspan="5" class="muted">No stock adjustment requests.</td></tr>'}
              </tbody></table>
              ${allocs.length ? `<h4 style="margin:12px 0 6px">FCI / Civil Supplies Allocations (${allocs.length})</h4>
                <table class="tbl"><thead><tr><th>Period</th><th>Item</th><th>Alloc (kg)</th><th>Rec (kg)</th><th>Challan</th></tr></thead><tbody>
                  ${allocs.map(al => `<tr><td>${esc(al.allocation_period)}</td><td>${esc(al.item_name)}</td><td>${al.allocated_qty_kg}</td><td>${al.received_qty_kg}</td><td>${esc(al.challan_no || '-')}</td></tr>`).join('')}
                </tbody></table>` : ''}
            </div>
          </div>
        </div>`;

      $$('[data-voucher-pdf]', host).forEach(btn => {
        btn.addEventListener('click', () => {
          const [kind, id] = btn.dataset.voucherPdf.split(':');
          download(`/api/erp/pm-poshan/v2/stock/vouchers/${encodeURIComponent(kind)}/${encodeURIComponent(id)}/pdf`, btn);
        });
      });
      $$('[data-rec-confirm]', host).forEach(btn => {
        btn.addEventListener('click', async () => {
          try {
            await api(`/api/erp/pm-poshan/v2/stock/receipts/${btn.dataset.recConfirm}/confirm`, { method: 'POST', body: {} });
            toast('Stock receipt confirmed and posted to ledger.', 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });
      $$('[data-rec-cancel]', host).forEach(btn => {
        btn.addEventListener('click', async () => {
          try {
            await api(`/api/erp/pm-poshan/v2/stock/receipts/${btn.dataset.recCancel}/cancel`, { method: 'POST', body: {} });
            toast('Draft stock receipt cancelled.', 'ok');
            renderTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      });
      $$('[data-adj-act]', host).forEach(btn => {
        btn.addEventListener('click', async () => {
          const [act, id] = btn.dataset.adjAct.split(':');
          let remarks = act === 'APPROVE' ? 'Approved by Principal' : window.prompt('Rejection remarks (mandatory):');
          if (!remarks) return;
          try {
            await api(`/api/erp/pm-poshan/v2/stock/adjustments/${id}/transition`, { method: 'POST', body: { action: act, remarks } });
            toast(`Adjustment ${act} processed.`, 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });

      const bindModal = (id, fn) => { const b = $(id, host); if (b && modal) b.addEventListener('click', fn); };
      bindModal('#pm-btn-new-receipt', () => {
        modal('New PM POSHAN Stock Receipt', `
          <form id="pm-rec-form" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <label>Receipt Date *<input class="inp" type="date" name="receipt_date" value="${esc(today)}" required></label>
            <label>Category<select class="inp" name="stock_category">${cats.map(c => `<option value="${esc(c.code)}">${esc(c.label)}</option>`).join('')}</select></label>
            <label>Item Name *<input class="inp" name="item_name" list="pm-item-list" required placeholder="Rice"></label>
            <label>Quantity Received *<input class="inp" type="number" step="0.001" min="0.001" name="qty_received" required></label>
            <label>Unit *<input class="inp" name="unit" value="kg" required></label>
            <label>Unit Rate (Rs.)<input class="inp" type="number" step="0.01" min="0" name="unit_rate" value="0"></label>
            <label>Vendor / Agency<input class="inp" name="vendor_name" placeholder="FCI / Local Supplier"></label>
            <label>Challan / Bill No<input class="inp" name="challan_no"></label>
            <label style="grid-column:span 2"><input type="checkbox" name="confirm_now" value="1" checked> Confirm immediately and post to Stock Ledger</label>
            <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Receipt</button></div>
            <datalist id="pm-item-list">${bals.map(b => `<option value="${esc(b.item_name)}"></option>`).join('')}</datalist>
          </form>`);
        const f = $('#pm-rec-form');
        f.addEventListener('submit', async e => {
          e.preventDefault();
          const b = Object.fromEntries(new FormData(f).entries());
          b.confirm_now = Boolean(f.confirm_now.checked);
          b.financial_year = state.financialYear;
          try {
            await api('/api/erp/pm-poshan/v2/stock/receipts', { method: 'POST', body: b });
            closeModal();
            toast('Stock receipt recorded.', 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });

      bindModal('#pm-btn-new-issue', () => {
        modal('Issue PM POSHAN Stock (Negative-Stock Protected)', `
          <form id="pm-iss-form" style="display:grid;gap:10px">
            <label>Issue Date *<input class="inp" type="date" name="entry_date" value="${esc(today)}" required></label>
            <label>Item *<select class="inp" name="item_name">${bals.map(b => `<option value="${esc(b.item_name)}">${esc(b.item_name)} (Avail: ${b.closing_balance} ${esc(b.unit)})</option>`).join('')}</select></label>
            <label>Quantity to Issue *<input class="inp" type="number" step="0.001" min="0.001" name="qty_out" required></label>
            <label>Purpose *<input class="inp" name="purpose" value="Daily Mid-Day Meal Preparation" required></label>
            <label>Received By (Cook/Helper)<input class="inp" name="received_by" value="Head Cook"></label>
            <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Post Issue Voucher</button></div>
          </form>`);
        const f = $('#pm-iss-form');
        f.addEventListener('submit', async e => {
          e.preventDefault();
          try {
            await api('/api/erp/pm-poshan/v2/stock/issues', { method: 'POST', body: Object.fromEntries(new FormData(f).entries()) });
            closeModal();
            toast('Stock issue voucher posted.', 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });

      bindModal('#pm-btn-new-adj', () => {
        modal('Request Stock Adjustment / Reversal (Principal Approval)', `
          <form id="pm-adj-form" style="display:grid;gap:10px">
            <label>Date *<input class="inp" type="date" name="adj_date" value="${esc(today)}" required></label>
            <label>Type<select class="inp" name="adj_type"><option value="SHORTAGE">SHORTAGE (-)</option><option value="SPOILAGE">SPOILAGE (-)</option><option value="EXCESS">EXCESS (+)</option></select></label>
            <label>Item *<select class="inp" name="item_name">${bals.map(b => `<option value="${esc(b.item_name)}">${esc(b.item_name)}</option>`).join('')}</select></label>
            <label>Quantity *<input class="inp" type="number" step="0.001" min="0.001" name="qty_delta" required></label>
            <label>Audit Reason *<input class="inp" name="reason" required placeholder="Physical verification difference"></label>
            <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Submit Adjustment Request</button></div>
          </form>`);
        const f = $('#pm-adj-form');
        f.addEventListener('submit', async e => {
          e.preventDefault();
          try {
            await api('/api/erp/pm-poshan/v2/stock/adjustments', { method: 'POST', body: Object.fromEntries(new FormData(f).entries()) });
            closeModal();
            toast('Adjustment request submitted to Principal.', 'ok');
            renderTab();
          } catch (err) { toast(err.message, 'err'); }
        });
      });

      bindModal('#pm-btn-new-alloc', () => {
        modal('Record Food Grain Allocation (FCI / Civil Supplies)', `
          <form id="pm-al-form" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <label>Period *<input class="inp" name="allocation_period" required placeholder="Q1 Apr-Jun 2026"></label>
            <label>Item Name<input class="inp" name="item_name" value="Rice" required></label>
            <label>Allocated Qty (kg)<input class="inp" type="number" step="0.001" name="allocated_qty_kg" value="0"></label>
            <label>Received Qty (kg)<input class="inp" type="number" step="0.001" name="received_qty_kg" value="0"></label>
            <label>Agency<input class="inp" name="distribution_agency" value="FCI / State Civil Supplies"></label>
            <label>Challan No<input class="inp" name="challan_no"></label>
            <label style="grid-column:span 2"><input type="checkbox" name="post_to_stock" value="1" checked> Also post Received Qty to Rice Stock Ledger</label>
            <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Allocation</button></div>
          </form>`);
        const f = $('#pm-al-form');
        f.addEventListener('submit', async e => {
          e.preventDefault();
          const b = Object.fromEntries(new FormData(f).entries());
          b.financial_year = state.financialYear;
          b.post_to_stock = Boolean(f.post_to_stock.checked);
          try {
            await api('/api/erp/pm-poshan/v2/foodgrain/allocations', { method: 'POST', body: b });
            closeModal();
            toast('Food grain allocation saved.', 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });
    }

    // =========================================================================
    // TAB 3: FUNDS, CCH STAFF & KITCHEN INSPECTIONS
    // =========================================================================
    async function renderFundsTab(host) {
      const [sumRes, entRes, cchStaffRes, cchAttRes, inspRes] = await Promise.all([
        api(`/api/erp/pm-poshan/v2/funds/summary?financial_year=${encodeURIComponent(state.financialYear)}`),
        api(`/api/erp/pm-poshan/v2/funds/entries?financial_year=${encodeURIComponent(state.financialYear)}`),
        api('/api/erp/pm-poshan/v2/cch/staff'),
        api(`/api/erp/pm-poshan/v2/cch/attendance?month_key=${encodeURIComponent(state.monthKey)}`),
        api(`/api/erp/pm-poshan/kitchen?session_id=${encodeURIComponent(state.sessionId)}`),
      ]);
      const entries = entRes.items || [];
      const cchStaff = cchStaffRes.items || [];
      const cchAtt = cchAttRes.items || [];
      const insps = inspRes.items || [];
      const fcats = state.catalogs?.fund_categories || [];

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
              <h3 style="margin:0">PM POSHAN Fund Summary (${esc(state.financialYear)})</h3>
              ${canWrite ? '<button class="btn btn-sm btn-primary" id="pm-btn-new-fund">+ Record Grant / Expenditure Voucher</button>' : ''}
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:12px">
              <div class="card" style="margin:0;padding:10px"><small class="muted">Opening Fund</small><div style="font-size:18px;font-weight:700">Rs. ${Number(sumRes.opening_fund || 0).toFixed(2)}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Grants Received</small><div style="font-size:18px;font-weight:700;color:#10b981">Rs. ${Number(sumRes.total_received || 0).toFixed(2)}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Approved Expenditure</small><div style="font-size:18px;font-weight:700;color:#3563f5">Rs. ${Number(sumRes.total_approved_expenditure || 0).toFixed(2)}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Pending Vouchers</small><div style="font-size:18px;font-weight:700;color:#f59e0b">Rs. ${Number(sumRes.pending_expenditure || 0).toFixed(2)}</div></div>
              <div class="card" style="margin:0;padding:10px"><small class="muted">Available Balance</small><div style="font-size:18px;font-weight:700">Rs. ${Number(sumRes.available_balance || 0).toFixed(2)}</div></div>
            </div>
            <table class="tbl"><thead><tr>
              <th>Date</th><th>Voucher</th><th>In/Out</th><th>Head</th><th>Party / Bill</th><th>Amount</th><th>Bill Doc</th><th>Status</th><th>Actions</th>
            </tr></thead><tbody>
              ${entries.length ? entries.map(f => {
                const st = (f.approval_status || 'APPROVED').toUpperCase();
                return `<tr>
                  <td>${esc(f.entry_date)}</td>
                  <td><strong>${esc(f.voucher_no)}</strong></td>
                  <td>${esc(f.entry_direction)}</td>
                  <td>${esc(f.fund_head)}</td>
                  <td>${esc(f.party_vendor || '-')} ${f.bill_no ? `/ ${esc(f.bill_no)}` : ''}</td>
                  <td><strong>Rs. ${Number(f.amount || 0).toFixed(2)}</strong></td>
                  <td>
                    ${f.supporting_doc_id ? `<button class="btn btn-sm" data-dl-doc="${f.supporting_doc_id}">Download</button>` : (canWrite ? `<button class="btn btn-sm" data-up-doc="${f.id}">Upload</button>` : '-')}
                  </td>
                  <td><span class="badge ${badgeCls(st)}">${esc(st)}</span></td>
                  <td style="white-space:nowrap">
                    ${canWrite && st === 'DRAFT' ? `<button class="btn btn-sm" data-fund-act="SUBMIT:${f.id}">Submit</button>` : ''}
                    ${canVerify && st === 'SUBMITTED' ? `<button class="btn btn-sm" data-fund-act="VERIFY:${f.id}">Verify</button>` : ''}
                    ${isPrincipal && ['SUBMITTED', 'VERIFIED'].includes(st) ? `<button class="btn btn-sm btn-primary" data-fund-act="APPROVE:${f.id}">Approve</button> <button class="btn btn-sm" data-fund-act="REJECT:${f.id}">Reject</button>` : ''}
                  </td>
                </tr>`;
              }).join('') : '<tr><td colspan="9" class="muted">No fund vouchers recorded for this FY.</td></tr>'}
            </tbody></table>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px">
            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <h3 style="margin:0">Cook-Cum-Helper (CCH) Staff (${cchStaff.length}) &amp; ${esc(state.monthKey)} Attendance</h3>
                ${canWrite ? '<button class="btn btn-sm" id="pm-btn-new-cch">+ Add CCH Staff</button>' : ''}
              </div>
              <table class="tbl"><thead><tr><th>Name</th><th>Working</th><th>Present</th><th>Due</th><th>Paid</th><th>Status</th><th>Action</th></tr></thead><tbody>
                ${cchAtt.length ? cchAtt.map(c => `<tr>
                  <td><strong>${esc(c.full_name)}</strong><br><small class="muted">${esc(c.staff_code)}</small></td>
                  <td>${c.working_days}</td><td>${c.days_present}</td><td>Rs. ${c.honorarium_due}</td><td>Rs. ${c.honorarium_paid}</td>
                  <td><span class="badge ${badgeCls(c.payment_status)}">${esc(c.payment_status)}</span></td>
                  <td>${canWrite ? `<button class="btn btn-sm" data-cch-att="${c.cch_id}">Update</button>` : '-'}</td>
                </tr>`).join('') : '<tr><td colspan="7" class="muted">No Cook-Cum-Helper staff registered yet.</td></tr>'}
              </tbody></table>
            </div>

            <div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <h3 style="margin:0">Daily Kitchen Hygiene &amp; Inspection Logs (${insps.length})</h3>
                ${canWrite ? '<button class="btn btn-sm" id="pm-btn-new-insp">+ Log Inspection</button>' : ''}
              </div>
              <table class="tbl"><thead><tr><th>Date</th><th>Tasted By</th><th>Clean</th><th>Water</th><th>CCH</th><th>Status</th></tr></thead><tbody>
                ${insps.slice(0, 8).map(l => `<tr>
                  <td>${esc(l.log_date)}</td><td>${esc(l.meal_tasted_by || '-')}</td>
                  <td>${l.kitchen_clean ? 'Yes' : 'No'}</td><td>${l.drinking_water_ok ? 'OK' : 'Issue'}</td>
                  <td>${l.cch_present_count}</td><td><span class="badge ${badgeCls(l.status)}">${esc(l.status)}</span></td>
                </tr>`).join('') || '<tr><td colspan="6" class="muted">No kitchen inspections logged.</td></tr>'}
              </tbody></table>
            </div>
          </div>
        </div>`;

      $$('[data-fund-act]', host).forEach(btn => {
        btn.addEventListener('click', async () => {
          const [act, id] = btn.dataset.fundAct.split(':');
          let remarks = act === 'REJECT' ? window.prompt('Rejection remarks (mandatory):') : '';
          if (act === 'REJECT' && !remarks) return;
          try {
            await api(`/api/erp/pm-poshan/v2/funds/entries/${id}/transition`, { method: 'POST', body: { action: act, remarks } });
            toast(`Fund voucher ${act} successful.`, 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      });

      $$('[data-dl-doc]', host).forEach(btn => {
        btn.addEventListener('click', () => download(`/api/erp/pm-poshan/v2/attachments/${btn.dataset.dlDoc}/download`, btn));
      });

      $$('[data-up-doc]', host).forEach(btn => {
        btn.addEventListener('click', () => {
          const inp = document.createElement('input');
          inp.type = 'file';
          inp.accept = '.pdf,.png,.jpg,.jpeg';
          inp.addEventListener('change', async () => {
            const f = inp.files?.[0];
            if (!f) return;
            try {
              const b64 = await fileToBase64(f);
              await api(`/api/erp/pm-poshan/v2/attachments/FUND/${btn.dataset.upDoc}`, { method: 'POST', body: { filename: f.name, content_base64: b64 } });
              toast('Supporting bill uploaded.', 'ok');
              renderTab();
            } catch (err) { toast(err.message, 'err'); }
          });
          inp.click();
        });
      });

      $$('[data-cch-att]', host).forEach(btn => {
        btn.addEventListener('click', () => {
          const row = cchAtt.find(c => String(c.cch_id) === btn.dataset.cchAtt);
          if (!row || !modal) return;
          modal(`CCH Attendance — ${esc(row.full_name)} (${esc(state.monthKey)})`, `
            <form id="pm-cch-att-f" style="display:grid;gap:10px">
              <label>Working Days<input class="inp" type="number" min="0" name="working_days" value="${row.working_days || 22}"></label>
              <label>Days Present<input class="inp" type="number" min="0" name="days_present" value="${row.days_present || 22}"></label>
              <label>Honorarium Due (Rs.)<input class="inp" type="number" step="0.01" name="honorarium_due" value="${row.honorarium_due}"></label>
              <label>Honorarium Paid (Rs.)<input class="inp" type="number" step="0.01" name="honorarium_paid" value="${row.honorarium_paid}"></label>
              <label>Payment Status<select class="inp" name="payment_status"><option>PENDING</option><option>SUBMITTED</option><option>PAID</option></select></label>
              <label>Payment Ref<input class="inp" name="payment_ref" value="${esc(row.payment_ref || '')}"></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Attendance</button></div>
            </form>`);
          const f = $('#pm-cch-att-f');
          f.payment_status.value = row.payment_status || 'PENDING';
          f.addEventListener('submit', async e => {
            e.preventDefault();
            const b = Object.fromEntries(new FormData(f).entries());
            b.cch_id = row.cch_id;
            b.month_key = state.monthKey;
            try {
              await api('/api/erp/pm-poshan/v2/cch/attendance', { method: 'POST', body: b });
              closeModal();
              toast('CCH attendance updated.', 'ok');
              renderTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      });

      const nfBtn = $('#pm-btn-new-fund', host);
      if (nfBtn && modal) {
        nfBtn.addEventListener('click', () => {
          modal('Record PM POSHAN Fund / Expenditure Voucher', `
            <form id="pm-fund-m" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <label>Date *<input class="inp" type="date" name="entry_date" value="${esc(today)}" required></label>
              <label>Fund Head *<select class="inp" name="fund_head">${fcats.map(c => `<option value="${esc(c.code)}">${esc(c.label)} (${esc(c.direction)})</option>`).join('')}</select></label>
              <label>Amount (Rs.) *<input class="inp" type="number" step="0.01" min="1" name="amount" required></label>
              <label>Party / Vendor<input class="inp" name="party_vendor" placeholder="Vendor / State Govt"></label>
              <label>Bill / Sanction Order No<input class="inp" name="bill_no"></label>
              <label>Bank / PFMS Ref<input class="inp" name="payment_ref"></label>
              <label style="grid-column:span 2">Remarks<input class="inp" name="remarks"></label>
              <div style="grid-column:1/-1;display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Voucher</button></div>
            </form>`);
          const f = $('#pm-fund-m');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            const b = Object.fromEntries(new FormData(f).entries());
            b.financial_year = state.financialYear;
            b.session_id = state.sessionId ? Number(state.sessionId) : null;
            try {
              await api('/api/erp/pm-poshan/v2/funds/entries', { method: 'POST', body: b });
              closeModal();
              toast('Fund voucher saved.', 'ok');
              await reloadAndRender();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const cchBtn = $('#pm-btn-new-cch', host);
      if (cchBtn && modal) {
        cchBtn.addEventListener('click', () => {
          modal('Register Cook-Cum-Helper', `
            <form id="pm-cch-f" style="display:grid;gap:10px">
              <label>Full Name *<input class="inp" name="full_name" required></label>
              <label>Designation<input class="inp" name="designation" value="Cook-Cum-Helper"></label>
              <label>Phone<input class="inp" name="phone"></label>
              <label>Monthly Honorarium (Rs.)<input class="inp" type="number" name="monthly_honorarium" value="1000"></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save CCH Staff</button></div>
            </form>`);
          const f = $('#pm-cch-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('/api/erp/pm-poshan/v2/cch/staff', { method: 'POST', body: Object.fromEntries(new FormData(f).entries()) });
              closeModal();
              toast('Cook-Cum-Helper registered.', 'ok');
              renderTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }

      const inspBtn = $('#pm-btn-new-insp', host);
      if (inspBtn && modal) {
        inspBtn.addEventListener('click', () => {
          modal('Daily Kitchen Hygiene & Inspection Log', `
            <form id="pm-insp-f" style="display:grid;gap:10px">
              <label>Date *<input class="inp" type="date" name="log_date" value="${esc(today)}" required></label>
              <label>Meal Tasted By *<input class="inp" name="meal_tasted_by" required placeholder="Nodal Teacher / Principal"></label>
              <label>Cook-Cum-Helpers Present<input class="inp" type="number" name="cch_present_count" value="2"></label>
              <label><input type="checkbox" name="kitchen_clean" value="1" checked> Kitchen Clean &amp; Sanitized</label>
              <label><input type="checkbox" name="utensils_sanitized" value="1" checked> Utensils Sanitized</label>
              <label><input type="checkbox" name="drinking_water_ok" value="1" checked> Drinking Water Adequate</label>
              <label>Incident / Observation Notes<input class="inp" name="incident_notes" value="Satisfactory"></label>
              <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn btn-primary">Save Inspection</button></div>
            </form>`);
          const f = $('#pm-insp-f');
          f.addEventListener('submit', async e => {
            e.preventDefault();
            try {
              await api('/api/erp/pm-poshan/kitchen', {
                method: 'POST',
                body: {
                  log_date: f.log_date.value,
                  meal_tasted_by: f.meal_tasted_by.value,
                  cch_present_count: Number(f.cch_present_count.value || 0),
                  kitchen_clean: f.kitchen_clean.checked ? 1 : 0,
                  utensils_sanitized: f.utensils_sanitized.checked ? 1 : 0,
                  drinking_water_ok: f.drinking_water_ok.checked ? 1 : 0,
                  incident_notes: f.incident_notes.value,
                  status: 'OK',
                },
              });
              closeModal();
              toast('Kitchen inspection logged.', 'ok');
              renderTab();
            } catch (err) { toast(err.message, 'err'); }
          });
        });
      }
    }

    // =========================================================================
    // TAB 4: TEN DIGITAL REGISTERS
    // =========================================================================
    async function renderRegistersTab(host) {
      const regs = state.catalogs?.registers || [];
      const pack = await api(`/api/erp/pm-poshan/v2/registers/${encodeURIComponent(state.activeRegister)}?month_key=${encodeURIComponent(state.monthKey)}&session_id=${encodeURIComponent(state.sessionId)}`);
      renderPackView(host, {
        title: 'Official PM POSHAN Digital Registers (10)',
        items: regs.map(r => ({ code: r.code, label: `${r.code}: ${r.title}` })),
        selectedCode: state.activeRegister,
        pack,
        exportBase: `/api/erp/pm-poshan/v2/registers/${encodeURIComponent(state.activeRegister)}/export?month_key=${encodeURIComponent(state.monthKey)}&session_id=${encodeURIComponent(state.sessionId)}`,
        onSelect: async code => {
          state.activeRegister = code;
          await renderRegistersTab(host);
        },
      });
    }

    // =========================================================================
    // TAB 5: 14 MONTHLY & 10 QUARTERLY REPORTS + MONTH LOCK
    // =========================================================================
    async function renderReportsTab(host) {
      const rcat = state.catalogs?.reports || { monthly: [], quarterly: [] };
      const allReps = [
        ...(rcat.monthly || []).map(r => ({ code: r.code, label: `Monthly ${r.code}: ${r.title}` })),
        ...(rcat.quarterly || []).map(r => ({ code: r.code, label: `Quarterly ${r.code}: ${r.title}` })),
      ];
      const [pack, lockRes] = await Promise.all([
        api(`/api/erp/pm-poshan/v2/reports/${encodeURIComponent(state.activeReport)}?month_key=${encodeURIComponent(state.monthKey)}&quarter_key=${encodeURIComponent(state.quarterKey)}&financial_year=${encodeURIComponent(state.financialYear)}&session_id=${encodeURIComponent(state.sessionId)}`),
        api(`/api/erp/pm-poshan/kitchen?session_id=${encodeURIComponent(state.sessionId)}`),
      ]);
      const locks = lockRes.locks || [];
      const curLock = locks.find(l => l.month_key === state.monthKey);

      renderPackView(host, {
        title: 'PM POSHAN Monthly (14) & Quarterly (10) Reports',
        items: allReps,
        selectedCode: state.activeReport,
        pack,
        extraControlsHtml: `
          <label style="font-size:12px">Quarter
            <select class="inp" id="pm-sel-q">
              ${['Q1', 'Q2', 'Q3', 'Q4'].map(q => `<option value="${q}" ${q === state.quarterKey ? 'selected' : ''}>${q}</option>`).join('')}
            </select>
          </label>
          <div style="display:flex;gap:6px;align-items:center">
            <span class="badge ${badgeCls(curLock?.status || 'OPEN')}">Month ${esc(state.monthKey)}: ${esc(curLock?.status || 'OPEN')}</span>
            ${canWrite && (!curLock || curLock.status === 'OPEN' || curLock.status === 'UNLOCKED') ? '<button class="btn btn-sm" id="pm-lock-sub">Submit Month</button>' : ''}
            ${isPrincipal && curLock?.status === 'SUBMITTED' ? '<button class="btn btn-sm btn-primary" id="pm-lock-app">Approve &amp; Lock Month</button>' : ''}
            ${isPrincipal && curLock?.is_locked ? '<button class="btn btn-sm" id="pm-lock-unl">Unlock Month</button>' : ''}
          </div>`,
        exportBase: `/api/erp/pm-poshan/v2/reports/${encodeURIComponent(state.activeReport)}/export?month_key=${encodeURIComponent(state.monthKey)}&quarter_key=${encodeURIComponent(state.quarterKey)}&financial_year=${encodeURIComponent(state.financialYear)}&session_id=${encodeURIComponent(state.sessionId)}`,
        onSelect: async code => {
          state.activeReport = code;
          await renderReportsTab(host);
        },
      });

      const qSel = $('#pm-sel-q', host);
      if (qSel) qSel.addEventListener('change', async () => { state.quarterKey = qSel.value; await renderReportsTab(host); });

      const doLock = async action => {
        try {
          await api('/api/erp/pm-poshan/month-lock', {
            method: 'POST',
            body: { month_key: state.monthKey, action, session_id: state.sessionId ? Number(state.sessionId) : null },
          });
          toast(`Month ${state.monthKey} -> ${action} completed.`, 'ok');
          await reloadAndRender();
        } catch (err) { toast(err.message, 'err'); }
      };
      const bSub = $('#pm-lock-sub', host); if (bSub) bSub.addEventListener('click', () => doLock('SUBMIT'));
      const bApp = $('#pm-lock-app', host); if (bApp) bApp.addEventListener('click', () => doLock('APPROVE'));
      const bUnl = $('#pm-lock-unl', host); if (bUnl) bUnl.addEventListener('click', () => doLock('UNLOCK'));
    }

    function renderPackView(host, { title, items, selectedCode, pack, exportBase, onSelect, extraControlsHtml = '' }) {
      const val = pack.validation || {};
      const checks = val.checks || [];
      host.innerHTML = `
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:10px;margin-bottom:12px">
            <div>
              <h3 style="margin:0 0 6px">${esc(title)}</h3>
              <select class="inp" id="pm-pack-sel" style="min-width:340px">
                ${items.map(it => `<option value="${esc(it.code)}" ${it.code === selectedCode ? 'selected' : ''}>${esc(it.label)}</option>`).join('')}
              </select>
            </div>
            ${extraControlsHtml}
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button class="btn btn-sm btn-primary" data-exp="pdf&orientation=landscape">PDF (Landscape)</button>
              <button class="btn btn-sm" data-exp="pdf&orientation=portrait">PDF (Portrait)</button>
              <button class="btn btn-sm" data-exp="xlsx">Excel (.xlsx)</button>
              <button class="btn btn-sm" data-exp="csv">CSV</button>
            </div>
          </div>

          ${checks.length ? `
            <div style="padding:10px 12px;border-radius:10px;background:rgba(59,130,246,.08);margin-bottom:12px">
              <strong style="font-size:12px">Pre-Generation Data Quality Validator (${val.error_count || 0} Errors, ${val.warning_count || 0} Warnings)</strong>
              <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">
                ${checks.map(c => `<span class="badge ${badgeCls(c.severity)}" title="${esc(c.code)}">${esc(c.message)}</span>`).join('')}
              </div>
            </div>` : ''}

          <div style="margin-bottom:8px;font-size:13px">
            <strong>${esc(pack.title)}</strong> &bull; Period: <strong>${esc(pack.period_label)}</strong> &bull; Records: <strong>${pack.row_count || 0}</strong>
            ${pack.definition_note ? `<div class="muted" style="font-size:12px">${esc(pack.definition_note)}</div>` : ''}
          </div>

          <div style="overflow:auto">
            <table class="tbl">
              <thead><tr>${(pack.headers || []).map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>
              <tbody>
                ${(pack.rows || []).length ? (pack.rows || []).map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${Math.max(1, (pack.headers || []).length)}" class="muted">No records available for the selected period.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>`;

      $('#pm-pack-sel', host).addEventListener('change', e => onSelect(e.target.value));
      $$('[data-exp]', host).forEach(btn => {
        btn.addEventListener('click', () => download(`${exportBase}&fmt=${btn.dataset.exp}`, btn));
      });
    }

    // =========================================================================
    // TAB 6: PRINCIPAL CLEARANCE QUEUE & CONFIGURABLE RULES
    // =========================================================================
    async function renderApprovalsTab(host) {
      const [dailyRes, fundRes, adjRes] = await Promise.all([
        api('/api/erp/pm-poshan/v2/daily-entries'),
        api('/api/erp/pm-poshan/v2/funds/entries'),
        api('/api/erp/pm-poshan/v2/stock/adjustments?status=PENDING'),
      ]);
      const pDaily = (dailyRes.items || []).filter(x => ['SUBMITTED', 'VERIFIED'].includes((x.verification_status || '').toUpperCase()));
      const pFunds = (fundRes.items || []).filter(x => ['DRAFT', 'SUBMITTED', 'VERIFIED'].includes((x.approval_status || '').toUpperCase()));
      const pAdjs = adjRes.items || [];
      const cfg = state.catalogs?.config || {};

      host.innerHTML = `
        <div style="display:grid;gap:14px">
          <div class="card">
            <h3 style="margin-top:0">Principal Clearance Queue (${pDaily.length} Daily &bull; ${pFunds.length} Fund Vouchers &bull; ${pAdjs.length} Stock Adjustments)</h3>
            ${isPrincipal ? '<p class="muted">As Principal/Admin, review and grant final clearance or return entries below.</p>' : '<p class="muted">Read-only approval queue. Only Principal / Administrator can grant final approvals or configure rules.</p>'}
            <table class="tbl"><thead><tr><th>Queue Type</th><th>Date / Ref</th><th>Details</th><th>Status</th><th>Action</th></tr></thead><tbody>
              ${pDaily.map(d => `<tr>
                <td>Daily Meal</td><td>${esc(d.meal_date)}</td>
                <td>${esc(d.classes_served)} &bull; ${d.meals_served} meals (${esc(d.menu_items)})</td>
                <td><span class="badge ${badgeCls(d.verification_status)}">${esc(d.verification_status)}</span></td>
                <td>${isPrincipal ? `<button class="btn btn-sm btn-primary" data-q-daily="APPROVE:${d.id}">Approve</button> <button class="btn btn-sm" data-q-daily="RETURN:${d.id}">Return</button>` : '-'}</td>
              </tr>`).join('')}
              ${pFunds.map(f => `<tr>
                <td>Fund Voucher</td><td>${esc(f.entry_date)} / ${esc(f.voucher_no)}</td>
                <td>${esc(f.fund_head)} &bull; Rs. ${Number(f.amount || 0).toFixed(2)} (${esc(f.party_vendor || '-')})</td>
                <td><span class="badge ${badgeCls(f.approval_status)}">${esc(f.approval_status)}</span></td>
                <td>${isPrincipal ? `<button class="btn btn-sm btn-primary" data-q-fund="APPROVE:${f.id}">Approve</button> <button class="btn btn-sm" data-q-fund="REJECT:${f.id}">Reject</button>` : '-'}</td>
              </tr>`).join('')}
              ${pAdjs.map(a => `<tr>
                <td>Stock Adjustment</td><td>${esc(a.adj_date)}</td>
                <td>${esc(a.item_name)} &bull; ${esc(a.adj_type)} (${a.qty_delta}) &mdash; ${esc(a.reason)}</td>
                <td><span class="badge badge-warn">PENDING</span></td>
                <td>${isPrincipal ? `<button class="btn btn-sm btn-primary" data-q-adj="APPROVE:${a.id}">Approve</button> <button class="btn btn-sm" data-q-adj="REJECT:${a.id}">Reject</button>` : '-'}</td>
              </tr>`).join('')}
              ${(!pDaily.length && !pFunds.length && !pAdjs.length) ? '<tr><td colspan="5" class="muted">All PM POSHAN queues are cleared.</td></tr>' : ''}
            </tbody></table>
          </div>

          <div class="card">
            <h3 style="margin-top:0">Configurable PM POSHAN Reporting &amp; Stock Rules</h3>
            <form id="pm-cfg-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px">
              <label>Coverage Denominator
                <select class="inp" name="coverage_denominator" ${isPrincipal ? '' : 'disabled'}>
                  <option value="PRESENT" ${(cfg.coverage_denominator || 'PRESENT') === 'PRESENT' ? 'selected' : ''}>(Availed / Students Present) x 100</option>
                  <option value="ENROLLED" ${cfg.coverage_denominator === 'ENROLLED' ? 'selected' : ''}>(Availed / Total Enrolled) x 100</option>
                </select>
              </label>
              <label>Q1 Months (comma MM)<input class="inp" name="q1_months" value="${esc(cfg.q1_months || '04,05,06')}" ${isPrincipal ? '' : 'disabled'}></label>
              <label>Q2 Months (comma MM)<input class="inp" name="q2_months" value="${esc(cfg.q2_months || '07,08,09')}" ${isPrincipal ? '' : 'disabled'}></label>
              <label>Unusual Ratio Warning (%)
                <input class="inp" type="number" name="unusual_ratio_warn_pct" value="${esc(cfg.unusual_ratio_warn_pct || '105')}" ${isPrincipal ? '' : 'disabled'}>
              </label>
              <div style="display:flex;align-items:flex-end">
                ${isPrincipal ? '<button type="submit" class="btn btn-primary">Save Rules</button>' : ''}
              </div>
            </form>
          </div>
        </div>`;

      $$('[data-q-daily]', host).forEach(b => b.addEventListener('click', async () => {
        const [act, id] = b.dataset.qDaily.split(':');
        const remarks = act === 'RETURN' ? window.prompt('Return remarks:') : 'Approved';
        if (act === 'RETURN' && !remarks) return;
        try { await api(`/api/erp/pm-poshan/v2/daily-entries/${id}/transition`, { method: 'POST', body: { action: act, remarks } }); toast('Updated.', 'ok'); await reloadAndRender(); }
        catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-q-fund]', host).forEach(b => b.addEventListener('click', async () => {
        const [act, id] = b.dataset.qFund.split(':');
        const remarks = act === 'REJECT' ? window.prompt('Rejection remarks:') : 'Approved';
        if (act === 'REJECT' && !remarks) return;
        try { await api(`/api/erp/pm-poshan/v2/funds/entries/${id}/transition`, { method: 'POST', body: { action: act, remarks } }); toast('Updated.', 'ok'); await reloadAndRender(); }
        catch (err) { toast(err.message, 'err'); }
      }));
      $$('[data-q-adj]', host).forEach(b => b.addEventListener('click', async () => {
        const [act, id] = b.dataset.qAdj.split(':');
        const remarks = act === 'REJECT' ? window.prompt('Rejection remarks:') : 'Approved';
        if (act === 'REJECT' && !remarks) return;
        try { await api(`/api/erp/pm-poshan/v2/stock/adjustments/${id}/transition`, { method: 'POST', body: { action: act, remarks } }); toast('Updated.', 'ok'); await reloadAndRender(); }
        catch (err) { toast(err.message, 'err'); }
      }));

      const cf = $('#pm-cfg-form', host);
      if (cf && isPrincipal) {
        cf.addEventListener('submit', async e => {
          e.preventDefault();
          try {
            await api('/api/erp/pm-poshan/v2/config', { method: 'POST', body: Object.fromEntries(new FormData(cf).entries()) });
            toast('PM POSHAN rules updated.', 'ok');
            await reloadAndRender();
          } catch (err) { toast(err.message, 'err'); }
        });
      }
    }

    renderShell();
  }

  window.renderErpPmPoshanPage = renderErpPmPoshanPage;
})();
