/* Fuleswari EduPortal — Comprehensive 3D Assets & Inventory Management Hub (All 5 Activities + 36 Reports) */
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

  function assetSvg(kind) {
    const icons = {
      master: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="5" y="4" width="18" height="20" rx="4" fill="#4f46e5"/><rect x="10" y="2" width="8" height="4" rx="2" fill="#fde047"/><path d="M9 11h10M9 15h10M9 19h6" stroke="#e0e7ff" stroke-width="2" stroke-linecap="round"/></svg>',
      stock: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><path d="M4 10l10-5 10 5v11l-10 5-10-5V10z" fill="#0ea5e9"/><path d="M4 10l10 5 10-5M14 15v11" stroke="#e0f2fe" stroke-width="2" stroke-linejoin="round"/><path d="M9 7.5l10 5" stroke="#fde047" stroke-width="2"/></svg>',
      specialised: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="3" y="6" width="22" height="14" rx="3" fill="#7c3aed"/><rect x="6" y="9" width="16" height="8" rx="1.5" fill="#ddd6fe"/><path d="M11 22h6M14 20v2" stroke="#fde047" stroke-width="2.2" stroke-linecap="round"/></svg>',
      verification: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><circle cx="12.5" cy="12.5" r="7.5" fill="#10b981"/><path d="M9.5 12.5l2.2 2.2 4.3-4.3" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><path d="M18 18l5.5 5.5" stroke="#fde047" stroke-width="3" stroke-linecap="round"/></svg>',
      reports: '<svg width="28" height="28" viewBox="0 0 28 28" fill="none"><rect x="4" y="4" width="20" height="20" rx="4" fill="#ec4899"/><rect x="8" y="14" width="3" height="6" rx="1" fill="#fef08a"/><rect x="12.5" y="10" width="3" height="10" rx="1" fill="#ffffff"/><rect x="17" y="7" width="3" height="13" rx="1" fill="#fde047"/></svg>',
    };
    return icons[kind] || icons.master;
  }

  function badgeCls(st) {
    const s = String(st || '').toUpperCase();
    if (['NEW', 'GOOD', 'FAIR', 'VERIFIED', 'ISSUED', 'RETURNED', 'IN_STOCK', 'APPROVED', 'RESOLVED', 'COMPLETED', 'FINALISED'].includes(s)) return 'green';
    if (['NEEDS_REPAIR', 'UNDER_REPAIR', 'LOW_STOCK', 'DRAFT', 'SUBMITTED', 'REQUESTED', 'IN_PROGRESS', 'PARTIAL_RETURN', 'OPEN', 'IN_REVIEW', 'PENDING', 'PROPOSED', 'LOCATION_MISMATCH'].includes(s)) return 'amber';
    if (['DAMAGED', 'UNSERVICEABLE', 'MISSING', 'CONDEMNED', 'DISPOSED', 'OUT_OF_STOCK', 'REJECTED', 'NOT_FOUND', 'SHORTAGE'].includes(s)) return 'red';
    return 'indigo';
  }

  function mapAssetTab(raw) {
    const t = String(raw || '').toLowerCase();
    if (['hub', 'master', 'stock', 'specialised', 'verification', 'reports'].includes(t)) return t;
    return 'hub';
  }

  function renderMiniChart(title, rows, esc, valueKey = 'count', suffix = '') {
    const arr = rows || [];
    const maxV = Math.max(1, ...arr.map(r => Number(r[valueKey] || 0)));
    return `
      <div class="ast-chart-card">
        <h4 style="margin:0 0 10px;font-size:13.5px;color:#1e1b4b">${esc(title)}</h4>
        ${arr.length ? arr.slice(0, 6).map(r => {
          const val = Number(r[valueKey] || 0);
          const pct = Math.max(4, Math.round((val / maxV) * 100));
          return `
            <div class="ast-bar-row">
              <span class="ast-bar-lbl" title="${esc(r.label)}">${esc(r.label || '—')}</span>
              <div class="ast-bar-track"><div class="ast-bar-fill" style="width:${pct}%"></div></div>
              <b style="min-width:44px;text-align:right;font-size:11.5px">${esc(String(val))}${esc(suffix)}</b>
            </div>
          `;
        }).join('') : '<div class="muted" style="font-size:12px">No chart records recorded yet.</div>'}
      </div>
    `;
  }

  // ------------------------------------------------------------------------- Teacher Assigned Assets & Stock Requests
  async function renderTeacherAssetsView(el, B) {
    const { api, toast, esc, ic } = B;
    const res = await api('GET', '/api/erp/assets/my');
    const assets = res.assets || [];
    const reqs = res.issue_requests || [];
    const avail = res.available_items || [];

    el.innerHTML = `
      <div class="stu-hub-hero">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel">
            <div class="stu-owl-stage" id="tast-owl-stage"></div>
            <div class="stu-owl-bubble">View department/custodian assets &amp; request store supplies.</div>
          </div>
          <div>
            <div style="font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:#fde047;font-weight:800">Teacher Asset &amp; Store Desk</div>
            <h2 style="margin:2px 0 6px;font-size:22px;color:#fff">My Assigned Assets &amp; Inventory Requests</h2>
            <div class="stu-hub-kpis">
              <div class="stu-kpi-glass"><small>Assigned / Dept Assets</small><strong>${assets.length}</strong></div>
              <div class="stu-kpi-glass"><small>My Stock Requests</small><strong>${reqs.length}</strong></div>
              <div class="stu-kpi-glass"><small>Store Items Available</small><strong>${avail.length}</strong></div>
            </div>
          </div>
        </div>
      </div>

      <div class="grid g-2" style="gap:14px;margin-bottom:14px">
        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('layers')} Assigned Room / Department Assets (${assets.length})</h3>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Code &amp; Name</th><th>Room</th><th>Qty</th><th>Condition</th><th style="text-align:right">Ack</th></tr></thead>
              <tbody>
                ${assets.length ? assets.map(a => `
                  <tr>
                    <td><code>${esc(a.asset_code)}</code> <b>${esc(a.asset_name)}</b></td>
                    <td>${esc(a.room_number || a.location || '—')}</td>
                    <td>${a.quantity}</td>
                    <td><span class="badge ${badgeCls(a.condition_status)}">${esc(a.condition_status)}</span></td>
                    <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm tast-ack" data-kind="asset" data-id="${a.id}">Acknowledge</button></td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No assets currently assigned to your room or department.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h3 style="margin:0 0 8px;font-size:15px">${ic('plus')} Request Inventory Stock Issue</h3>
          <div class="erp-form-grid">
            <div class="fg"><label>Select Available Store Item</label><select id="tr-item">${avail.length ? avail.map(i => `<option value="${i.id}">${esc(i.item_name)} (Avail: ${i.current_balance} ${esc(i.unit)})</option>`).join('') : '<option value="">No stock items available</option>'}</select></div>
            <div class="erp-form-row">
              <div class="fg"><label>Quantity</label><input id="tr-qty" type="number" min="1" value="1"></div>
              <div class="fg"><label>Room / Department</label><input id="tr-room" placeholder="e.g. Science Lab / Class IX-A"></div>
            </div>
            <div class="fg"><label>Purpose</label><input id="tr-purp" placeholder="Classroom / Lab / Teaching requirement"></div>
          </div>
          <div style="display:flex;justify-content:flex-end;margin-top:10px">
            <button type="button" class="btn btn-primary btn-sm" id="tr-send" ${avail.length ? '' : 'disabled'}>${ic('check')} Submit Request</button>
          </div>
        </div>
      </div>

      <div class="card">
        <h3 style="margin:0 0 8px;font-size:15px">${ic('clipboard')} My Stock Issue Requests (${reqs.length})</h3>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Voucher</th><th>Date</th><th>Item &amp; Qty</th><th>Purpose</th><th>Status</th><th style="text-align:right">Acknowledge</th></tr></thead>
            <tbody>
              ${reqs.length ? reqs.map(r => `
                <tr>
                  <td><code>${esc(r.voucher_no)}</code></td>
                  <td>${esc(r.issue_date)}</td>
                  <td><b>${esc(r.item_name)}</b> (${r.qty_issued} ${esc(r.unit)})</td>
                  <td>${esc(r.purpose || '—')}</td>
                  <td><span class="badge ${badgeCls(r.status)}">${esc(r.status)}</span></td>
                  <td style="text-align:right">${r.status === 'ISSUED' ? `<button type="button" class="btn btn-ghost btn-sm tast-ack" data-kind="issue" data-id="${r.id}">Acknowledge Receipt</button>` : '—'}</td>
                </tr>
              `).join('') : '<tr><td colspan="6" class="muted">No stock requests submitted yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
    window.SmartOwl?.mount($('#tast-owl-stage', el), { size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2200, showBubble: false });
    window.hydrateIcons(el);

    const sendBtn = $('#tr-send', el);
    if (sendBtn) {
      sendBtn.onclick = async () => {
        try {
          await api('POST', '/api/erp/stock/issues', {
            item_id: Number($('#tr-item', el).value),
            qty_issued: Number($('#tr-qty', el).value || 1),
            department_room: $('#tr-room', el).value.trim(),
            purpose: $('#tr-purp', el).value.trim(),
            request_only: true,
          });
          toast('Stock issue request submitted to Office/Store.', 'success');
          renderTeacherAssetsView(el, B);
        } catch (ex) { toast(ex.message, 'error'); }
      };
    }

    $$('.tast-ack', el).forEach(b => {
      b.onclick = async () => {
        try {
          await api('POST', '/api/erp/assets/acknowledge', { kind: b.dataset.kind, target_id: Number(b.dataset.id), note: 'Acknowledged receipt in good condition' });
          toast('Acknowledgement recorded in audit trail.', 'success');
          renderTeacherAssetsView(el, B);
        } catch (ex) { toast(ex.message, 'error'); }
      };
    });
  }

  // ------------------------------------------------------------------------- Main 3D Assets & Inventory Hub
  async function renderErpAssetsPage(el, opts = {}) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, confirmBox, esc, ic, can, getUser } = B;
    const user = getUser() || {};
    if (user.role === 'teacher') {
      await renderTeacherAssetsView(el, B);
      return;
    }

    const canWrite = can(['super_admin', 'principal', 'office']);
    const isPrincipal = can(['super_admin', 'principal']);
    const reqTab = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = mapAssetTab(reqTab);
    let dashData = {};
    let catalogs = { categories: [], conditions: [], locations: [], staff: [], funds: [] };

    let filterCat = '';
    let filterType = '';
    let filterCond = '';
    let filterLoc = '';
    let filterFY = '';
    let filterSort = 'asset_code';
    let showArchived = false;
    let filterQuery = '';
    let assetPage = 1;
    let domainFilter = 'ALL';

    const tabs = [
      { id: 'hub', label: 'Assets Hub & Charts', icon: 'home' },
      { id: 'master', label: '1. Asset Master', icon: 'clipboard' },
      { id: 'stock', label: '2. Stock Receipt, Issue & Ledger', icon: 'layers' },
      { id: 'specialised', label: '3. Furniture, ICT, Labs & Rooms', icon: 'grid' },
      { id: 'verification', label: '4. Stocktaking & Discrepancies', icon: 'check' },
      { id: 'reports', label: '5. 36 Asset & Stock Reports', icon: 'chart' },
    ];

    el.innerHTML = `
      <div class="stu-hub-hero">
        <div class="stu-hub-hero-grid">
          <div class="stu-owl-panel">
            <div class="stu-owl-stage" id="ast-owl-stage"></div>
            <div class="stu-owl-bubble" id="ast-owl-msg">Welcome! Track School Assets, Stock Ledger &amp; Annual Verification below.</div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">
              <div>
                <div style="font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:#fde047;font-weight:800">Fuleswari Girls' HS School · Assets &amp; Store Management</div>
                <h2 style="margin:2px 0 4px;font-size:24px;color:#fff">Assets, Stock &amp; Physical Verification Hub</h2>
                <p style="margin:0;color:#e0e7ff;font-size:13px">Asset Master Register, transaction-safe Stock Ledger, Furniture/ICT/Labs/Library/Sports rooms, Stocktaking &amp; 36 Reports.</p>
              </div>
              <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
                ${opts.onOfficeTab ? `<button type="button" class="btn btn-ghost btn-sm" id="ast-back-off" style="background:rgba(255,255,255,.15);color:#fff">← Office Desk</button>` : ''}
                <input id="ast-q-quick" placeholder="Search Tag, Asset, Serial, Room…" style="padding:7px 11px;border-radius:10px;border:1px solid rgba(255,255,255,.3);background:rgba(15,23,42,.35);color:#fff;min-width:200px">
                <button type="button" class="btn btn-primary btn-sm" id="ast-q-go" style="background:#fde047;color:#1e1b4b;border-color:#fde047">${ic('search')} Find</button>
                <button type="button" class="btn btn-ghost btn-sm" id="ast-anim-toggle" style="background:rgba(255,255,255,.15);color:#fff;border-color:rgba(255,255,255,.3)">${window.PortalMotion?.isEnabled() !== false ? 'Animations: ON' : 'Animations: OFF'}</button>
              </div>
            </div>
            <div class="stu-hub-kpis" id="ast-kpi-row"></div>
          </div>
        </div>
      </div>

      <div class="stu-act-grid" id="ast-act-cards"></div>

      <div class="card">
        <div class="erp-tabs" id="ast-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="ast-stage" style="margin-top:16px"></div>
      </div>
    `;

    const stage = $('#ast-stage', el);
    let astOwl = null;
    if (window.SmartOwl) {
      astOwl = window.SmartOwl.mount($('#ast-owl-stage', el), { size: 'sm', theme: 'dark', state: 'welcome', thenState: 'idle', durationMs: 2400, showBubble: false });
    }

    const backOffBtn = $('#ast-back-off', el);
    if (backOffBtn && opts.onOfficeTab) backOffBtn.onclick = () => opts.onOfficeTab('records');

    const animBtn = $('#ast-anim-toggle', el);
    if (animBtn && window.PortalMotion) {
      animBtn.onclick = () => {
        const next = window.PortalMotion.toggle();
        animBtn.textContent = next ? 'Animations: ON' : 'Animations: OFF';
        toast(`Portal animations ${next ? 'enabled' : 'disabled'}.`, 'info');
      };
    }

    $('#ast-q-go', el).onclick = () => {
      filterQuery = $('#ast-q-quick', el).value.trim();
      assetPage = 1;
      activeTab = 'master';
      renderTab();
    };

    async function refreshHub() {
      const [dRes, cRes] = await Promise.all([
        api('GET', '/api/erp/assets/dashboard').catch(() => ({})),
        api('GET', '/api/erp/assets/catalogs').catch(() => ({ categories: [], conditions: [], locations: [], staff: [], funds: [] })),
      ]);
      dashData = dRes || {};
      catalogs = cRes || catalogs;

      const d = dashData;
      const kpis = [
        { label: 'Total Assets', val: d.total_assets ?? 0, count: true },
        { label: 'Categories', val: d.total_categories ?? 0, count: true },
        { label: 'Stock Items', val: d.total_inventory_items ?? 0, count: true },
        { label: 'Available Stock', val: d.available_stock ?? 0, count: true },
        { label: 'Acquisition Value', val: `Rs ${Math.round(Number(d.total_acquisition_value || 0)).toLocaleString()}`, count: false },
        { label: 'Issued Units', val: d.issued_items ?? 0, count: true },
        { label: 'Low Stock Alerts', val: d.low_stock_items ?? 0, count: true },
        { label: 'Damaged Assets', val: d.damaged_assets ?? 0, count: true },
        { label: 'Missing Assets', val: d.missing_assets ?? 0, count: true },
        { label: 'Verify Pending', val: d.verification_pending ?? 0, count: true },
        { label: 'Maintenance Due', val: d.maintenance_due ?? 0, count: true },
        { label: 'Library Titles', val: d.library_summary?.book_titles ?? 0, count: true },
      ];
      const kpiRow = $('#ast-kpi-row', el);
      if (kpiRow) {
        kpiRow.innerHTML = kpis.map(k => `<div class="stu-kpi-glass"><small>${esc(k.label)}</small><strong ${k.count ? `data-count-to="${Number(k.val) || 0}"` : ''}>${esc(String(k.val))}</strong></div>`).join('');
        $$('[data-count-to]', kpiRow).forEach(n => window.PortalMotion?.countUp(n, Number(n.dataset.countTo || 0)));
      }

      if ((d.low_stock_items || 0) > 0 || (d.open_discrepancies || 0) > 0) {
        const msg = $('#ast-owl-msg', el);
        if (msg) msg.textContent = `Heads up! ${d.low_stock_items || 0} low stock & ${d.open_discrepancies || 0} discrepancy alert(s).`;
      }

      const cards = [
        { id: 'master', kind: 'master', title: 'Maintain Asset Master Register', desc: '40+ field registration, tags, photos, invoices, bulk import & 360° profile.', badge: `${d.maintenance_due ?? 0} maint due`, count: `${d.total_assets ?? 0} assets` },
        { id: 'stock', kind: 'stock', title: 'Stock Receipt, Issue & Balance', desc: 'Receipts verification, issue vouchers, returns, adjustments & chronological ledger.', badge: `${d.low_stock_items ?? 0} low stock`, count: `${d.total_inventory_items ?? 0} items` },
        { id: 'specialised', kind: 'specialised', title: 'Furniture, Equipment & Rooms', desc: 'Furniture, ICT computers, labs, library integration, sports & room explorer.', badge: `${(catalogs.locations || []).length} rooms`, count: `${d.total_categories ?? 0} categories` },
        { id: 'verification', kind: 'verification', title: 'Verification & Annual Stocktaking', desc: 'FY cycles, physical checks, discrepancy register & Principal approval workflow.', badge: `${d.open_discrepancies ?? 0} discrepancies`, count: `${d.verification_pending ?? 0} pending` },
        { id: 'reports', kind: 'reports', title: 'Generate Asset / Stock Reports', desc: 'All 36 registers & audit reports in Portrait/Landscape PDF, Excel & CSV.', badge: 'PDF · XLSX · CSV', count: '36 reports' },
      ];
      const grid = $('#ast-act-cards', el);
      if (grid) {
        grid.innerHTML = cards.map(c => `
          <button type="button" class="stu-act-card ${activeTab === c.id ? 'active' : ''}" data-act="${c.id}">
            <span class="stu-act-badge">${esc(c.badge)}</span>
            <div class="stu-act-icon">${assetSvg(c.kind)}</div>
            <div class="stu-act-title">${esc(c.title)}</div>
            <div class="stu-act-desc">${esc(c.desc)}</div>
            <div class="stu-act-foot"><span>${esc(c.count)}</span><span>Open →</span></div>
          </button>
        `).join('');
        $$('.stu-act-card', grid).forEach(b => {
          b.onclick = () => {
            activeTab = b.dataset.act;
            astOwl?.setState('guide', { showBubble: false, durationMs: 1100, thenState: 'idle' });
            renderTab();
          };
        });
      }
    }

    // ----------------------------------------------------------------------- Asset Form Modal (40+ Fields)
    function openAssetFormModal(existing = null, onSaved = null) {
      const a = existing || {};
      const isEdit = Boolean(a.id);
      const cats = catalogs.categories || [];
      const conds = catalogs.conditions || [];
      const locs = catalogs.locations || [];
      const stfs = catalogs.staff || [];
      const funds = catalogs.funds || [];

      modal({
        title: isEdit ? `Edit Asset · ${a.asset_code}` : 'Register New School Asset',
        icon: 'clipboard',
        body: `
          <div class="erp-form-grid" style="max-height:72vh;overflow-y:auto;padding-right:4px">
            <h4 style="margin:2px 0 6px;color:#312e81">A. Identification &amp; Specification</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Asset Tag / Code</label><input id="af-code" value="${esc(a.asset_code || '')}" placeholder="Auto AST-xxxx if blank"></div>
              <div class="fg"><label>Asset Name <span class="req">*</span></label><input id="af-name" value="${esc(a.asset_name || '')}" placeholder="e.g. Smart Interactive Board 65-inch"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Category</label><select id="af-cat">${cats.map(c => `<option value="${esc(c.code)}" ${a.category === c.code ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></div>
              <div class="fg"><label>Asset Type</label><select id="af-type">${['FIXED_ASSET', 'NON_CONSUMABLE', 'CONSUMABLE'].map(t => `<option value="${t}" ${a.asset_type === t ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Subcategory</label><input id="af-sub" value="${esc(a.subcategory || '')}" placeholder="e.g. Classroom Furniture / Desktop"></div>
              <div class="fg"><label>Quantity &amp; Unit</label>
                <div style="display:flex;gap:6px">
                  <input id="af-qty" type="number" min="0" value="${esc(String(a.quantity ?? 1))}" style="flex:1">
                  <input id="af-unit" value="${esc(a.unit || 'Nos')}" placeholder="Nos/Set" style="flex:1">
                </div>
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Brand / Manufacturer</label><input id="af-brand" value="${esc(a.brand || a.manufacturer || '')}" placeholder="Brand / OEM"></div>
              <div class="fg"><label>Model &amp; Serial Number</label>
                <div style="display:flex;gap:6px">
                  <input id="af-mod" value="${esc(a.model_number || '')}" placeholder="Model No" style="flex:1">
                  <input id="af-ser" value="${esc(a.serial_number || '')}" placeholder="Serial No (Unique)" style="flex:1">
                </div>
              </div>
            </div>

            <h4 style="margin:10px 0 6px;color:#312e81">B. Acquisition &amp; Funding</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Purchase Date</label><input id="af-pd" type="date" value="${esc(a.purchase_date || new Date().toISOString().slice(0, 10))}"></div>
              <div class="fg"><label>Financial Year</label><input id="af-fy" value="${esc(a.financial_year || '')}" placeholder="e.g. 2026-27"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Supplier Name</label><input id="af-sup" value="${esc(a.supplier_name || '')}"></div>
              <div class="fg"><label>Invoice No &amp; PO No</label>
                <div style="display:flex;gap:6px">
                  <input id="af-inv" value="${esc(a.invoice_number || '')}" placeholder="Invoice No" style="flex:1">
                  <input id="af-po" value="${esc(a.po_number || '')}" placeholder="PO No" style="flex:1">
                </div>
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Total Acquisition Cost (Rs)</label><input id="af-val" type="number" min="0" value="${esc(String(a.purchase_value || 0))}"></div>
              <div class="fg"><label>Funding Source / Grant</label>
                <select id="af-fund"><option value="">School Fund / General</option>${funds.map(f => `<option value="${f.id}" ${Number(a.fund_id) === Number(f.id) ? 'selected' : ''}>${esc(f.fund_name)}</option>`).join('')}</select>
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Grant / Scheme / Donation</label><input id="af-grant" value="${esc(a.grant_scheme_name || a.donation_details || '')}" placeholder="Samagra Shiksha / CSR / SMDC"></div>
              <div class="fg"><label>Condition Status</label><select id="af-cond">${conds.map(c => `<option value="${esc(c.code)}" ${(a.condition_status || 'GOOD') === c.code ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></div>
            </div>

            <h4 style="margin:10px 0 6px;color:#312e81">C. Room Location, Custodian &amp; Warranty</h4>
            <div class="erp-form-row">
              <div class="fg"><label>Building / Floor</label>
                <div style="display:flex;gap:6px">
                  <input id="af-bld" value="${esc(a.building || 'Main Block')}" placeholder="Building" style="flex:1">
                  <input id="af-flr" value="${esc(a.floor || 'Ground Floor')}" placeholder="Floor" style="flex:1">
                </div>
              </div>
              <div class="fg"><label>Room / Location</label>
                <select id="af-room">
                  <option value="">Select or use custom below</option>
                  ${locs.map(l => `<option value="${esc(l.room_name)}" ${(a.room_number || a.location) === l.room_name ? 'selected' : ''}>${esc(l.room_name)}</option>`).join('')}
                </select>
                <input id="af-loc" value="${esc(a.room_number || a.location || '')}" placeholder="Or type room/location" style="margin-top:4px">
              </div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Assigned Custodian (Staff)</label>
                <select id="af-cust"><option value="">— Office Store —</option>${stfs.map(s => `<option value="${s.id}" ${Number(a.custodian_staff_id) === Number(s.id) ? 'selected' : ''}>${esc(s.full_name)} (${esc(s.employee_code)})</option>`).join('')}</select>
              </div>
              <div class="fg"><label>Responsible Department</label><input id="af-dept" value="${esc(a.department || a.responsible_department || '')}" placeholder="Science, ICT, Office…"></div>
            </div>
            <div class="erp-form-row">
              <div class="fg"><label>Warranty Start / End</label>
                <div style="display:flex;gap:6px">
                  <input id="af-ws" type="date" value="${esc(a.warranty_start || '')}" style="flex:1">
                  <input id="af-we" type="date" value="${esc(a.warranty_end || '')}" style="flex:1">
                </div>
              </div>
              <div class="fg"><label>Maintenance Notes / Schedule</label><input id="af-mnt" value="${esc(a.maintenance_notes || a.maintenance_schedule || '')}"></div>
            </div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
            <button type="button" class="btn btn-ghost" id="af-cancel">Cancel</button>
            <button type="button" class="btn btn-primary" id="af-save">${ic('check')} ${isEdit ? 'Save Changes' : 'Register Asset'}</button>
          </div>
        `,
        onOpen: (f, close) => {
          $('#af-room', f).onchange = () => {
            if ($('#af-room', f).value) $('#af-loc', f).value = $('#af-room', f).value;
          };
          $('#af-cancel', f).onclick = () => close();
          $('#af-save', f).onclick = async () => {
            const locVal = $('#af-loc', f).value.trim() || $('#af-room', f).value.trim();
            const payload = {
              asset_code: $('#af-code', f).value.trim(),
              asset_name: $('#af-name', f).value.trim(),
              category: $('#af-cat', f).value,
              asset_type: $('#af-type', f).value,
              subcategory: $('#af-sub', f).value.trim(),
              quantity: Number($('#af-qty', f).value || 1),
              unit: $('#af-unit', f).value.trim() || 'Nos',
              brand: $('#af-brand', f).value.trim(),
              manufacturer: $('#af-brand', f).value.trim(),
              model_number: $('#af-mod', f).value.trim(),
              serial_number: $('#af-ser', f).value.trim(),
              purchase_date: $('#af-pd', f).value,
              financial_year: $('#af-fy', f).value.trim(),
              supplier_name: $('#af-sup', f).value.trim(),
              invoice_number: $('#af-inv', f).value.trim(),
              po_number: $('#af-po', f).value.trim(),
              purchase_value: Number($('#af-val', f).value || 0),
              fund_id: $('#af-fund', f).value ? Number($('#af-fund', f).value) : null,
              grant_scheme_name: $('#af-grant', f).value.trim(),
              condition_status: $('#af-cond', f).value,
              building: $('#af-bld', f).value.trim(),
              floor: $('#af-flr', f).value.trim(),
              room_number: locVal,
              location: locVal,
              custodian_staff_id: $('#af-cust', f).value ? Number($('#af-cust', f).value) : null,
              department: $('#af-dept', f).value.trim(),
              responsible_department: $('#af-dept', f).value.trim(),
              warranty_start: $('#af-ws', f).value,
              warranty_end: $('#af-we', f).value,
              maintenance_notes: $('#af-mnt', f).value.trim(),
            };
            try {
              const res = isEdit
                ? await api('PUT', `/api/erp/assets/${a.id}`, payload)
                : await api('POST', '/api/erp/assets', payload);
              close();
              toast(isEdit ? 'Asset updated cleanly.' : `Registered ${res.asset.asset_code} (${res.asset.asset_name}).`, 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Asset Register Saved', message: res.asset.asset_code });
              await refreshHub();
              if (onSaved) await onSaved(res.asset.id);
              else await renderTab();
            } catch (ex) { toast(ex.message, 'error'); }
          };
        },
      });
    }

    // ----------------------------------------------------------------------- Printable Asset Tag Label
    async function openAssetTagModal(assetId) {
      const tag = await api('GET', `/api/erp/assets/${assetId}/tag`);
      modal({
        title: `Printable Asset Tag · ${tag.asset_code}`,
        icon: 'printer',
        body: `
          <div class="ast-tag-sticker">
            <div style="font-size:11px;font-weight:800;color:#1e3a8a;border-bottom:1px solid #94a3b8;padding-bottom:4px;margin-bottom:6px">${esc(tag.school_name)}</div>
            <div style="display:flex;justify-content:space-between;align-items:center">
              <div>
                <div style="font-size:20px;font-weight:900;color:#0f172a">${esc(tag.asset_code)}</div>
                <div style="font-size:13px;font-weight:700">${esc(tag.asset_name)}</div>
                <div style="font-size:11.5px;color:#475569">Cat: ${esc(tag.category)} · Room: ${esc(tag.location || 'Campus')}</div>
                <div style="font-size:11px;color:#64748b">S/N: ${esc(tag.serial_number)} · Verify: ${esc(tag.tag_checksum)}</div>
              </div>
              <div style="width:62px;height:62px;border:2px solid #1e1b4b;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:10px;text-align:center;font-weight:800;background:#fff">TAG<br>${esc(tag.asset_code)}</div>
            </div>
          </div>
          <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary btn-sm" id="tag-prt">${ic('printer')} Print Tag</button></div>
        `,
        onOpen: f => { $('#tag-prt', f).onclick = () => window.print(); },
      });
    }

    // ----------------------------------------------------------------------- 360° Asset Profile Modal
    async function openAssetDetailModal(assetId) {
      const d = await api('GET', `/api/erp/assets/${assetId}`);
      const a = d.asset;
      const mvs = d.movements || [];
      const vers = d.verifications || [];
      const mnts = d.maintenance || [];
      const docs = d.documents || [];

      modal({
        title: `${a.asset_code} · ${a.asset_name}`,
        icon: 'clipboard',
        body: `
          <div style="max-height:74vh;overflow-y:auto;padding-right:4px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:12px;border-radius:14px;background:linear-gradient(135deg,#eef2ff,#f5f3ff);border:1px solid #c7d2fe;margin-bottom:12px">
              <div style="display:flex;align-items:center;gap:12px">
                ${a.photo_doc_id ? `<img class="stf-photo-lg" src="/api/erp/assets/documents/${a.photo_doc_id}/download" alt="${esc(a.asset_name)}">` : `<div class="stu-act-icon">${assetSvg('master')}</div>`}
                <div>
                  <h3 style="margin:0;color:#1e1b4b">${esc(a.asset_name)}</h3>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">
                    <span class="badge indigo">${esc(a.category_label)}</span>
                    <span class="badge">${esc(a.asset_type)}</span>
                    <span class="badge ${badgeCls(a.condition_status)}">${esc(a.condition_status)}</span>
                    ${a.is_archived ? '<span class="badge red">ARCHIVED</span>' : ''}
                  </div>
                </div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost btn-sm" id="ad-tag">${ic('printer')} Tag</button>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="ad-edit">${ic('edit')} Edit</button>` : ''}
                ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="ad-mov">Move / Dispose</button>` : ''}
                ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="ad-mnt">+ Maintenance</button>` : ''}
                ${isPrincipal ? (a.is_archived
                  ? `<button type="button" class="btn btn-primary btn-sm" id="ad-rest">Restore</button>`
                  : `<button type="button" class="btn btn-danger btn-sm" id="ad-arch">Archive</button>`) : ''}
              </div>
            </div>

            <div class="grid g-2" style="gap:10px;font-size:13px;margin-bottom:12px">
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px;color:#312e81">Specification &amp; Location</h4>
                <div><b>Asset Tag:</b> <code>${esc(a.asset_code)}</code> · <b>Serial:</b> ${esc(a.serial_number || '—')}</div>
                <div><b>Brand / Model:</b> ${esc(a.brand || '—')} ${esc(a.model_number || '')}</div>
                <div><b>Qty:</b> <b>${a.quantity}</b> ${esc(a.unit || 'Nos')}</div>
                <div><b>Room / Building:</b> ${esc(a.room_number || a.location || '—')} (${esc(a.building || '')} ${esc(a.floor || '')})</div>
                <div><b>Custodian:</b> ${esc(a.custodian_staff_name || a.custodian_name || 'Office Store')} · <b>Dept:</b> ${esc(a.department || '—')}</div>
              </div>
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px;color:#312e81">Acquisition, Cost &amp; Warranty</h4>
                <div><b>Purchase Date:</b> ${esc(a.purchase_date || '—')} · <b>FY:</b> ${esc(a.financial_year || '—')}</div>
                <div><b>Acquisition Cost:</b> <b>Rs ${Number(a.purchase_value || 0).toLocaleString()}</b></div>
                <div><b>Supplier:</b> ${esc(a.supplier_name || '—')} · <b>Inv/PO:</b> ${esc(a.invoice_number || '—')} / ${esc(a.po_number || '—')}</div>
                <div><b>Fund / Grant:</b> ${esc(a.fund_name || a.funding_source || '—')} ${esc(a.grant_scheme_name || '')}</div>
                <div><b>Warranty:</b> ${esc(a.warranty_start || '—')} to ${esc(a.warranty_end || '—')}</div>
              </div>
            </div>

            <div class="card" style="padding:12px;margin-bottom:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                <h4 style="margin:0">Photos, Invoices &amp; Warranty Vault (${docs.length})</h4>
                ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="ad-updoc">${ic('upload')} Upload File</button>` : ''}
              </div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Type</th><th>File</th><th style="text-align:right">Download</th></tr></thead>
                  <tbody>${docs.length ? docs.map(dc => `<tr><td><span class="badge">${esc(dc.doc_category)}</span></td><td>${esc(dc.original_name)}</td><td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm ad-dl" data-id="${dc.id}" data-name="${esc(dc.original_name)}">Download</button></td></tr>`).join('') : '<tr><td colspan="3" class="muted">No documents attached yet.</td></tr>'}</tbody>
                </table>
              </div>
            </div>

            <div class="grid g-2" style="gap:10px">
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px">Movement, Transfer &amp; Disposal History (${mvs.length})</h4>
                <div class="table-wrap">
                  <table class="tbl">
                    <thead><tr><th>Date &amp; Type</th><th>Qty</th><th>To / Reason</th><th>Status</th></tr></thead>
                    <tbody>${mvs.length ? mvs.map(m => `<tr><td>${esc(m.movement_date)} <span class="badge">${esc(m.movement_type)}</span></td><td>${m.qty}</td><td>${esc(m.to_location || m.custodian_name || m.reason || '—')}</td><td><span class="badge ${badgeCls(m.status)}">${esc(m.status)}</span></td></tr>`).join('') : '<tr><td colspan="4" class="muted">No movements yet.</td></tr>'}</tbody>
                  </table>
                </div>
              </div>
              <div class="card" style="padding:12px;margin:0">
                <h4 style="margin:0 0 6px">Maintenance (${mnts.length}) &amp; Verification (${vers.length})</h4>
                <div class="table-wrap">
                  <table class="tbl">
                    <thead><tr><th>Date</th><th>Record</th><th>Result / Status</th></tr></thead>
                    <tbody>
                      ${mnts.map(mt => `<tr><td>${esc(mt.schedule_date)}</td><td>Maint: ${esc(mt.maintenance_type)} (Rs ${mt.cost})</td><td><span class="badge ${badgeCls(mt.status)}">${esc(mt.status)}</span></td></tr>`).join('')}
                      ${vers.map(v => `<tr><td>${esc(v.audit_date)}</td><td>Verify ${esc(v.cycle_code || '')}: Found ${v.found_qty}/${v.recorded_qty}</td><td><span class="badge ${badgeCls(v.verification_status)}">${esc(v.verification_status || 'VERIFIED')}</span></td></tr>`).join('')}
                      ${!mnts.length && !vers.length ? '<tr><td colspan="3" class="muted">No maintenance or physical checks logged.</td></tr>' : ''}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        `,
        onOpen: (f, close) => {
          $('#ad-tag', f).onclick = () => { close(); openAssetTagModal(assetId); };
          const edB = $('#ad-edit', f); if (edB) edB.onclick = () => { close(); openAssetFormModal(a, id => openAssetDetailModal(id)); };
          $$('.ad-dl', f).forEach(b => { b.onclick = e => download(`/api/erp/assets/documents/${b.dataset.id}/download`, e.currentTarget, b.dataset.name || 'asset_doc'); });
          const upB = $('#ad-updoc', f);
          if (upB) {
            upB.onclick = () => {
              close();
              modal({
                title: `Upload Document · ${a.asset_code}`,
                icon: 'upload',
                body: `
                  <div class="erp-form-grid">
                    <div class="fg"><label>Document Type</label><select id="ud-cat"><option value="PHOTO">Asset Photograph (PNG/JPG)</option><option value="INVOICE">Purchase Invoice</option><option value="WARRANTY">Warranty Certificate</option><option value="OTHER">Other Document</option></select></div>
                    <div class="fg"><label>Choose File</label><input id="ud-file" type="file" accept=".png,.jpg,.jpeg,.pdf,.docx,.xlsx"></div>
                  </div>
                  <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="ud-go">Upload</button></div>
                `,
                onOpen: (f2, c2) => {
                  $('#ud-go', f2).onclick = async () => {
                    const file = $('#ud-file', f2).files[0];
                    if (!file) return;
                    try {
                      const b64 = await readFileBase64(file);
                      await api('POST', `/api/erp/assets/${assetId}/documents`, { filename: file.name, doc_category: $('#ud-cat', f2).value, content_base64: b64 });
                      c2();
                      toast('Document uploaded.', 'success');
                      openAssetDetailModal(assetId);
                    } catch (ex) { toast(ex.message, 'error'); }
                  };
                },
              });
            };
          }
          const mvB = $('#ad-mov', f);
          if (mvB) {
            mvB.onclick = () => {
              close();
              modal({
                title: `Asset Issue / Transfer / Disposal · ${a.asset_code}`,
                icon: 'edit',
                body: `
                  <div class="erp-form-grid">
                    <div class="erp-form-row">
                      <div class="fg"><label>Movement Type</label><select id="mv-tp"><option value="TRANSFER">Transfer Location</option><option value="ISSUE">Issue to Custodian</option><option value="RETURN">Return to Store</option><option value="MAINTENANCE">Send to Maintenance</option><option value="DISPOSAL_PROPOSAL">Propose Disposal</option></select></div>
                      <div class="fg"><label>Quantity</label><input id="mv-qty" type="number" min="1" value="1"></div>
                    </div>
                    <div class="erp-form-row">
                      <div class="fg"><label>Target Room / Location</label><input id="mv-loc" value="${esc(a.room_number || a.location || '')}"></div>
                      <div class="fg"><label>Custodian Name</label><input id="mv-cust" value="${esc(a.custodian_name || '')}"></div>
                    </div>
                    <div class="fg"><label>Reason / Remarks</label><input id="mv-rsn" placeholder="Required for disposal"></div>
                  </div>
                  <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="mv-go">Record</button></div>
                `,
                onOpen: (f2, c2) => {
                  $('#mv-go', f2).onclick = async () => {
                    try {
                      await api('POST', '/api/erp/office/assets/movements', {
                        asset_id: assetId, movement_type: $('#mv-tp', f2).value, qty: Number($('#mv-qty', f2).value || 1),
                        to_location: $('#mv-loc', f2).value.trim(), custodian_name: $('#mv-cust', f2).value.trim(), reason: $('#mv-rsn', f2).value.trim(),
                      });
                      c2();
                      toast('Asset movement logged.', 'success');
                      await refreshHub();
                      renderTab();
                    } catch (ex) { toast(ex.message, 'error'); }
                  };
                },
              });
            };
          }
          const mnB = $('#ad-mnt', f);
          if (mnB) {
            mnB.onclick = () => {
              close();
              modal({
                title: `Log Maintenance · ${a.asset_code}`,
                icon: 'settings',
                body: `
                  <div class="erp-form-grid">
                    <div class="erp-form-row">
                      <div class="fg"><label>Maintenance Type</label><select id="mn-tp"><option value="REPAIR">Repair</option><option value="PREVENTIVE">Preventive Check</option><option value="CALIBRATION">Lab Calibration</option><option value="SAFETY_CHECK">Safety Check</option></select></div>
                      <div class="fg"><label>Status</label><select id="mn-st"><option value="SCHEDULED">Scheduled</option><option value="IN_PROGRESS">In Progress</option><option value="COMPLETED">Completed</option></select></div>
                    </div>
                    <div class="erp-form-row">
                      <div class="fg"><label>Vendor / Technician</label><input id="mn-ven"></div>
                      <div class="fg"><label>Cost (Rs)</label><input id="mn-cost" type="number" min="0" value="0"></div>
                    </div>
                    <div class="fg"><label>Notes</label><input id="mn-notes"></div>
                  </div>
                  <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="mn-go">Save Maintenance</button></div>
                `,
                onOpen: (f2, c2) => {
                  $('#mn-go', f2).onclick = async () => {
                    try {
                      await api('POST', '/api/erp/assets/maintenance', {
                        asset_id: assetId, maintenance_type: $('#mn-tp', f2).value, status: $('#mn-st', f2).value,
                        vendor_name: $('#mn-ven', f2).value.trim(), cost: Number($('#mn-cost', f2).value || 0), notes: $('#mn-notes', f2).value.trim(),
                      });
                      c2();
                      toast('Maintenance record saved.', 'success');
                      await refreshHub();
                      renderTab();
                    } catch (ex) { toast(ex.message, 'error'); }
                  };
                },
              });
            };
          }
          const arB = $('#ad-arch', f);
          if (arB) arB.onclick = async () => {
            const rsn = window.prompt('Reason for archiving asset:'); if (!rsn || rsn.trim().length < 3) return;
            try { await api('POST', `/api/erp/assets/${assetId}/archive`, { reason: rsn.trim() }); close(); toast('Asset archived.', 'success'); refreshHub(); renderTab(); } catch (ex) { toast(ex.message, 'error'); }
          };
          const rsB = $('#ad-rest', f);
          if (rsB) rsB.onclick = async () => {
            try { await api('POST', `/api/erp/assets/${assetId}/restore`, {}); close(); toast('Asset restored.', 'success'); refreshHub(); renderTab(); } catch (ex) { toast(ex.message, 'error'); }
          };
        },
      });
    }

    // ----------------------------------------------------------------------- Render Hub & 5 Graphical Charts
    async function renderHubTab() {
      const ch = dashData.charts || {};
      const alerts = await api('GET', '/api/erp/stock/alerts').catch(() => ({ low_stock: [], out_of_stock: [], open_discrepancies: [] }));
      stage.innerHTML = `
        ${(alerts.total_alerts || 0) > 0 ? `<div class="card" style="padding:12px 14px;background:#fffbeb;border-color:#fde68a;margin-bottom:14px"><b>Active Inventory Alerts (${alerts.total_alerts}):</b> Low Stock: <b>${(alerts.low_stock || []).length}</b> · Out of Stock: <b>${(alerts.out_of_stock || []).length}</b> · Pending Receipts/Issues: <b>${(alerts.pending_receipts || []).length + (alerts.pending_issues || []).length}</b> · Open Discrepancies: <b>${(alerts.open_discrepancies || []).length}</b></div>` : ''}
        <div class="ast-charts-grid">
          ${renderMiniChart('Category-wise Assets', ch.category || [], esc, 'count')}
          ${renderMiniChart('Room-wise Distribution', ch.room || [], esc, 'units', ' units')}
          ${renderMiniChart('Asset Condition', ch.condition || [], esc, 'count')}
          ${renderMiniChart('Stock Availability', ch.stock_availability || [], esc, 'count')}
          ${renderMiniChart('Annual Acquisition Value', ch.annual_acquisition || [], esc, 'value', ' Rs')}
        </div>
      `;
    }

    // ----------------------------------------------------------------------- Submodule 1: Asset Master Register
    async function renderMasterTab() {
      const qs = new URLSearchParams({ page: String(assetPage), page_size: '50', sort_by: filterSort });
      if (filterCat) qs.set('category', filterCat);
      if (filterType) qs.set('asset_type', filterType);
      if (filterCond) qs.set('condition_status', filterCond);
      if (filterLoc) qs.set('location', filterLoc);
      if (filterFY) qs.set('financial_year', filterFY);
      if (filterQuery) qs.set('q', filterQuery);
      if (showArchived) qs.set('include_archived', '1');

      const [res, mvRes] = await Promise.all([
        api('GET', `/api/erp/assets?${qs.toString()}`),
        api('GET', '/api/erp/office/assets/movements').catch(() => ({ items: [] })),
      ]);
      const items = res.items || [];
      const dispPending = (mvRes.items || []).filter(m => m.movement_type === 'DISPOSAL_PROPOSAL' && m.status === 'PROPOSED');

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
            <select id="am-cat"><option value="">All Categories</option>${(catalogs.categories || []).map(c => `<option value="${esc(c.code)}" ${filterCat === c.code ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select>
            <select id="am-cond"><option value="">All Conditions</option>${(catalogs.conditions || []).map(c => `<option value="${esc(c.code)}" ${filterCond === c.code ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select>
            <select id="am-sort">
              <option value="asset_code" ${filterSort === 'asset_code' ? 'selected' : ''}>Sort: Tag</option>
              <option value="asset_name" ${filterSort === 'asset_name' ? 'selected' : ''}>Name</option>
              <option value="purchase_value" ${filterSort === 'purchase_value' ? 'selected' : ''}>Value</option>
              <option value="purchase_date" ${filterSort === 'purchase_date' ? 'selected' : ''}>Purchase Date</option>
            </select>
            <input id="am-q" value="${esc(filterQuery)}" placeholder="Search tag, name, serial, room…">
            <label class="fg-check"><input type="checkbox" id="am-arch" ${showArchived ? 'checked' : ''}> Archived</label>
            <button type="button" class="btn btn-primary btn-sm" id="am-go">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm" id="am-imp">${ic('upload')} Bulk Import</button>` : ''}
            <button type="button" class="btn btn-ghost btn-sm" id="am-exp">${ic('download')} Export XLSX</button>
            ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="am-add">${ic('plus')} Register Asset</button>` : ''}
          </div>
        </div>

        ${dispPending.length && isPrincipal ? `
          <div class="card" style="padding:12px;background:#fef2f2;border-color:#fecaca;margin-bottom:12px">
            <b>Pending Disposal Approvals (${dispPending.length}):</b>
            ${dispPending.map(dp => `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px"><span><code>${esc(dp.asset_code)}</code> ${esc(dp.asset_name)} (Qty: ${dp.qty}) — ${esc(dp.reason)}</span><span><button type="button" class="btn btn-primary btn-sm am-disp" data-id="${dp.id}" data-dec="APPROVED">Approve</button> <button type="button" class="btn btn-danger btn-sm am-disp" data-id="${dp.id}" data-dec="REJECTED">Reject</button></span></div>`).join('')}
          </div>
        ` : ''}

        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Asset Tag</th><th>Asset Name &amp; Specs</th><th>Category</th><th>Room &amp; Custodian</th><th>Qty / Value</th><th>Condition</th><th style="text-align:right">Actions</th></tr></thead>
            <tbody>
              ${items.length ? items.map(a => `
                <tr>
                  <td><code>${esc(a.asset_code)}</code><div class="muted" style="font-size:11px">${esc(a.financial_year || '')}</div></td>
                  <td><b>${esc(a.asset_name)}</b><div class="muted" style="font-size:11.5px">${esc(a.brand || '')} ${esc(a.model_number || '')} ${a.serial_number ? `· S/N: ${esc(a.serial_number)}` : ''}</div></td>
                  <td><span class="badge indigo">${esc(a.category_label)}</span><div class="muted" style="font-size:11px">${esc(a.asset_type)}</div></td>
                  <td>${esc(a.room_number || a.location || '—')}<div class="muted" style="font-size:11px">${esc(a.resolved_custodian || 'Office Store')}</div></td>
                  <td><b>${a.quantity}</b> ${esc(a.unit || 'Nos')}<div class="muted" style="font-size:11px">Rs ${Number(a.purchase_value || 0).toLocaleString()}</div></td>
                  <td><span class="badge ${badgeCls(a.condition_status)}">${esc(a.condition_status)}</span>${a.is_archived ? ' <span class="badge red">ARCH</span>' : ''}</td>
                  <td style="text-align:right;white-space:nowrap">
                    <button type="button" class="btn btn-ghost btn-sm am-prof" data-id="${a.id}">Profile</button>
                    <button type="button" class="btn btn-ghost btn-sm am-tag" data-id="${a.id}">Tag</button>
                    ${canWrite ? `<button type="button" class="btn btn-ghost btn-sm am-edit" data-id="${a.id}">Edit</button>` : ''}
                  </td>
                </tr>
              `).join('') : '<tr><td colspan="7" class="muted">No assets registered for these filters.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      window.hydrateIcons(stage);

      $('#am-go', stage).onclick = () => {
        filterCat = $('#am-cat', stage).value;
        filterCond = $('#am-cond', stage).value;
        filterSort = $('#am-sort', stage).value;
        filterQuery = $('#am-q', stage).value.trim();
        showArchived = $('#am-arch', stage).checked;
        assetPage = 1;
        renderMasterTab();
      };
      $('#am-exp', stage).onclick = e => download('/api/erp/office/assets/export', e.currentTarget, 'Assets_Inventory_Register.xlsx');
      const addB = $('#am-add', stage); if (addB) addB.onclick = () => openAssetFormModal(null);
      const impB = $('#am-imp', stage);
      if (impB) {
        impB.onclick = () => {
          modal({
            title: 'Bulk Import Assets (Excel / CSV)',
            icon: 'upload',
            body: `
              <div class="erp-form-grid">
                <div style="display:flex;justify-content:space-between;align-items:center">
                  <span class="muted" style="font-size:12px">Use template headers for clean validation.</span>
                  <button type="button" class="btn btn-ghost btn-sm" id="ai-tpl">${ic('download')} Template</button>
                </div>
                <div class="fg"><label>File (.xlsx / .csv)</label><input id="ai-file" type="file" accept=".xlsx,.csv"></div>
                <div class="fg"><label>Duplicate Tag Rule</label><select id="ai-dup"><option value="skip">Skip Existing Tags</option><option value="update">Update Existing Tags</option></select></div>
                <div id="ai-res"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                <button type="button" class="btn btn-ghost" id="ai-prev">Preview</button>
                <button type="button" class="btn btn-primary" id="ai-go" disabled>Commit Import</button>
              </div>
            `,
            onOpen: (f, close) => {
              $('#ai-tpl', f).onclick = e => download('/api/erp/assets/template', e.currentTarget, 'ERP_Assets_Import_Template.xlsx');
              const run = async commit => {
                const file = $('#ai-file', f).files[0]; if (!file) return;
                try {
                  const b64 = await readFileBase64(file);
                  const out = await api('POST', '/api/erp/assets/import', { filename: file.name, content_base64: b64, commit, duplicate_strategy: $('#ai-dup', f).value });
                  const s = out.summary || {};
                  $('#ai-res', f).innerHTML = `<div class="card" style="padding:10px;background:#eef2ff">Valid: <b>${s.valid}</b> · Duplicates: <b>${s.duplicates}</b> · Invalid: <b>${s.invalid}</b></div>`;
                  if (!commit) { $('#ai-go', f).disabled = false; } else { close(); toast(`Imported ${out.inserted} asset(s).`, 'success'); refreshHub(); renderMasterTab(); }
                } catch (ex) { toast(ex.message, 'error'); }
              };
              $('#ai-prev', f).onclick = () => run(false);
              $('#ai-go', f).onclick = () => run(true);
            },
          });
        };
      }
      $$('.am-disp', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/office/assets/movements/${b.dataset.id}/decision`, { decision: b.dataset.dec, remarks: 'Reviewed by Principal' }); toast(`Disposal ${b.dataset.dec}.`, 'success'); refreshHub(); renderMasterTab(); } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.am-prof', stage).forEach(b => { b.onclick = () => openAssetDetailModal(b.dataset.id); });
      $$('.am-tag', stage).forEach(b => { b.onclick = () => openAssetTagModal(b.dataset.id); });
      $$('.am-edit', stage).forEach(b => {
        b.onclick = async () => { const det = await api('GET', `/api/erp/assets/${b.dataset.id}`); openAssetFormModal(det.asset); };
      });
    }

    // ----------------------------------------------------------------------- Submodule 2: Stock Receipt, Issue & Ledger
    async function renderStockTab() {
      const [itemsRes, rcptRes, issRes, adjRes, ledRes, alRes] = await Promise.all([
        api('GET', '/api/erp/stock/items'),
        api('GET', '/api/erp/stock/receipts'),
        api('GET', '/api/erp/stock/issues'),
        api('GET', '/api/erp/stock/adjustments'),
        api('GET', '/api/erp/stock/ledger'),
        api('GET', '/api/erp/stock/alerts'),
      ]);
      const items = itemsRes.items || [];
      const rcpts = rcptRes.items || [];
      const issues = issRes.items || [];
      const adjs = adjRes.items || [];
      const ledger = ledRes.items || [];
      const today = new Date().toISOString().slice(0, 10);

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <span class="badge indigo">Store Items: ${items.length}</span>
            <span class="badge ${alRes.total_alerts ? 'amber' : 'green'}">Alerts: ${alRes.total_alerts || 0}</span>
          </div>
          ${canWrite ? `
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn btn-primary btn-sm" id="sk-add-item">${ic('plus')} New Stock Item</button>
              <button type="button" class="btn btn-primary btn-sm" id="sk-add-rcpt">${ic('plus')} Stock Receipt</button>
              <button type="button" class="btn btn-ghost btn-sm" id="sk-add-iss">${ic('edit')} Stock Issue</button>
              <button type="button" class="btn btn-ghost btn-sm" id="sk-add-adj">Request Adjustment</button>
            </div>
          ` : ''}
        </div>

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Store Item Catalog &amp; Balances (${items.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Code</th><th>Item Name</th><th>Type &amp; Category</th><th>Balance</th><th>Min Level</th><th>Status</th><th>Store Room</th></tr></thead>
              <tbody>
                ${items.length ? items.map(i => `
                  <tr>
                    <td><code>${esc(i.item_code)}</code></td>
                    <td><b>${esc(i.item_name)}</b></td>
                    <td>${esc(i.item_type)} · ${esc(i.category)}</td>
                    <td><b>${i.current_balance}</b> ${esc(i.unit)}</td>
                    <td>${i.min_stock_level}</td>
                    <td><span class="badge ${badgeCls(i.stock_status)}">${esc(i.stock_status)}</span></td>
                    <td>${esc(i.store_location)}</td>
                  </tr>
                `).join('') : '<tr><td colspan="7" class="muted">No stock items created yet. Add items to track receipts, issues &amp; ledger.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="grid g-2" style="gap:14px;margin-bottom:14px">
          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Stock Receipts (${rcpts.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>No / Date</th><th>Item &amp; Qty</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead>
                <tbody>
                  ${rcpts.length ? rcpts.slice(0, 20).map(r => `
                    <tr>
                      <td><code>${esc(r.receipt_no)}</code><div class="muted" style="font-size:11px">${esc(r.receipt_date)} · ${esc(r.supplier_name || '—')}</div></td>
                      <td><b>${esc(r.item_name)}</b> (+${r.qty_received} ${esc(r.unit)})<div class="muted" style="font-size:11px">Rs ${r.total_cost}</div></td>
                      <td><span class="badge ${badgeCls(r.status)}">${esc(r.status)}</span></td>
                      <td style="text-align:right;white-space:nowrap">
                        ${r.status === 'DRAFT' && canWrite ? `<button type="button" class="btn btn-primary btn-sm sr-dec" data-id="${r.id}" data-dec="SUBMIT">Submit</button> ` : ''}
                        ${['DRAFT', 'SUBMITTED'].includes(r.status) && canWrite ? `<button type="button" class="btn btn-primary btn-sm sr-dec" data-id="${r.id}" data-dec="VERIFIED">Verify</button> ` : ''}
                        <button type="button" class="btn btn-ghost btn-sm sv-print" data-kind="receipt" data-id="${r.id}">Print</button>
                        <button type="button" class="btn btn-ghost btn-sm sv-pdf" data-kind="receipt" data-id="${r.id}">PDF</button>
                      </td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">No receipts yet.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Stock Issues &amp; Returns (${issues.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Voucher</th><th>Item &amp; To</th><th>Status</th><th style="text-align:right">Actions</th></tr></thead>
                <tbody>
                  ${issues.length ? issues.slice(0, 20).map(si => `
                    <tr>
                      <td><code>${esc(si.voucher_no)}</code><div class="muted" style="font-size:11px">${esc(si.issue_date)}</div></td>
                      <td><b>${esc(si.item_name)}</b> (${si.qty_issued}, ret: ${si.returned_qty})<div class="muted" style="font-size:11px">To: ${esc(si.issued_to_name)}</div></td>
                      <td><span class="badge ${badgeCls(si.status)}">${esc(si.status)}</span></td>
                      <td style="text-align:right;white-space:nowrap">
                        ${si.status === 'REQUESTED' && canWrite ? `<button type="button" class="btn btn-primary btn-sm si-act" data-id="${si.id}" data-act="ISSUE">Issue</button> ` : ''}
                        ${si.is_returnable && ['ISSUED', 'PARTIAL_RETURN'].includes(si.status) && canWrite ? `<button type="button" class="btn btn-ghost btn-sm si-act" data-id="${si.id}" data-act="RETURN">Return</button> ` : ''}
                        <button type="button" class="btn btn-ghost btn-sm sv-print" data-kind="issue" data-id="${si.id}">Print</button>
                        <button type="button" class="btn btn-ghost btn-sm sv-pdf" data-kind="issue" data-id="${si.id}">PDF</button>
                      </td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">No stock issues recorded.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="grid g-2" style="gap:14px">
          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Stock Adjustments (${adjs.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Date &amp; Item</th><th>Type / Delta</th><th>Status</th><th style="text-align:right">Approval</th></tr></thead>
                <tbody>
                  ${adjs.length ? adjs.map(ad => `
                    <tr>
                      <td>${esc(ad.adj_date)} · <b>${esc(ad.item_name)}</b><div class="muted" style="font-size:11px">${esc(ad.reason)}</div></td>
                      <td>${esc(ad.adj_type)} (${ad.qty_delta > 0 ? `+${ad.qty_delta}` : ad.qty_delta})</td>
                      <td><span class="badge ${badgeCls(ad.status)}">${esc(ad.status)}</span></td>
                      <td style="text-align:right">${ad.status === 'PENDING' && isPrincipal ? `<button type="button" class="btn btn-primary btn-sm sa-dec" data-id="${ad.id}" data-dec="APPROVED">Approve</button> <button type="button" class="btn btn-danger btn-sm sa-dec" data-id="${ad.id}" data-dec="REJECTED">Reject</button>` : esc(ad.approved_by || '—')}</td>
                    </tr>
                  `).join('') : '<tr><td colspan="4" class="muted">No stock adjustments pending or logged.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card" style="padding:14px;margin:0">
            <h4 style="margin:0 0 8px">Chronological Verified Stock Ledger (${ledger.length})</h4>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Date / Voucher</th><th>Item &amp; Tx</th><th>Open → Close</th></tr></thead>
                <tbody>
                  ${ledger.length ? ledger.slice(0, 20).map(l => `
                    <tr>
                      <td>${esc(l.tx_date)} <code>${esc(l.voucher_no)}</code></td>
                      <td><b>${esc(l.item_name)}</b> <span class="badge">${esc(l.tx_type)}</span></td>
                      <td>${l.opening_balance} ${l.qty_in ? `+${l.qty_in}` : ''}${l.qty_returned ? `+${l.qty_returned}ret` : ''}${l.qty_out ? `-${l.qty_out}` : ''}${l.qty_adjusted ? `(${l.qty_adjusted})` : ''} = <b>${l.closing_balance}</b></td>
                    </tr>
                  `).join('') : '<tr><td colspan="3" class="muted">No ledger postings yet.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      $$('.sv-print', stage).forEach(b => {
        b.onclick = async () => {
          try {
            const v = await api('GET', `/api/erp/stock/voucher/${b.dataset.kind}/${b.dataset.id}/print`);
            modal({
              title: `${esc(v.kind)} — ${esc(v.voucher_no)}`,
              icon: 'file',
              body: `
                <div class="card" style="padding:16px;border:2px dashed var(--border);margin-bottom:10px">
                  <div style="text-align:center;font-weight:800;font-size:15px">FULESHWARI GIRLS' HS SCHOOL, SIVASAGAR</div>
                  <div class="muted" style="text-align:center;font-size:12px;margin-bottom:10px">${esc(v.kind)} (${esc(v.status)})</div>
                  <div class="grid g-2" style="gap:8px;font-size:13px">
                    <div><b>Voucher No:</b> <code>${esc(v.voucher_no)}</code></div>
                    <div><b>Date:</b> ${esc(v.date)}</div>
                    <div><b>Item:</b> ${esc(v.item)}</div>
                    <div><b>Quantity:</b> ${esc(v.qty)}</div>
                    <div><b>${esc(v.party_label)}:</b> ${esc(v.party_value)}</div>
                    <div><b>${v.amount ? 'Amount / Fund' : 'Location'}:</b> ${esc(v.amount || v.location)}</div>
                    <div><b>Location:</b> ${esc(v.location)}</div>
                    <div><b>Remarks:</b> ${esc(v.remarks || '—')}</div>
                    <div>${esc(v.actor_1)}</div>
                    <div>${esc(v.actor_2)}</div>
                  </div>
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end">
                  <button type="button" class="btn btn-ghost" id="sv-pbtn">${ic('printer')} Print</button>
                  <button type="button" class="btn btn-primary" id="sv-dlbtn">${ic('download')} Download PDF</button>
                </div>
              `,
              onOpen: f => {
                $('#sv-pbtn', f).onclick = () => window.print();
                $('#sv-dlbtn', f).onclick = e => download(`/api/erp/stock/voucher/${b.dataset.kind}/${b.dataset.id}/pdf`, e.currentTarget, `Voucher_${esc(v.voucher_no)}.pdf`);
              },
            });
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.sv-pdf', stage).forEach(b => {
        b.onclick = e => download(`/api/erp/stock/voucher/${b.dataset.kind}/${b.dataset.id}/pdf`, e.currentTarget, `Voucher_${b.dataset.kind}_${b.dataset.id}.pdf`);
      });
      $$('.sr-dec', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/stock/receipts/${b.dataset.id}/decision`, { decision: b.dataset.dec, remarks: 'Verified' }); toast(`Receipt ${b.dataset.dec}.`, 'success'); refreshHub(); renderStockTab(); } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.si-act', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/stock/issues/${b.dataset.id}/action`, { action: b.dataset.act }); toast(`Issue ${b.dataset.act} processed.`, 'success'); refreshHub(); renderStockTab(); } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.sa-dec', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/stock/adjustments/${b.dataset.id}/decision`, { decision: b.dataset.dec, remarks: 'Reviewed by Principal' }); toast(`Adjustment ${b.dataset.dec}.`, 'success'); refreshHub(); renderStockTab(); } catch (ex) { toast(ex.message, 'error'); }
        };
      });

      const addIB = $('#sk-add-item', stage);
      if (addIB) {
        addIB.onclick = () => {
          modal({
            title: 'Create Inventory Stock Item',
            icon: 'layers',
            body: `
              <div class="erp-form-grid">
                <div class="erp-form-row">
                  <div class="fg"><label>Item Code</label><input id="si-code" placeholder="Auto STK-xxxx if blank"></div>
                  <div class="fg"><label>Item Name <span class="req">*</span></label><input id="si-name" placeholder="e.g. White Chalk Boxes / A4 Paper"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Item Type</label><select id="si-tp"><option value="CONSUMABLE">Consumable</option><option value="NON_CONSUMABLE">Non-Consumable</option></select></div>
                  <div class="fg"><label>Category</label><input id="si-cat" value="STATIONERY"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Unit</label><input id="si-unit" value="Nos"></div>
                  <div class="fg"><label>Min Alert Level</label><input id="si-min" type="number" min="0" value="5"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Opening Balance</label><input id="si-open" type="number" min="0" value="0"></div>
                  <div class="fg"><label>Store Location</label><input id="si-loc" value="Central Store Room"></div>
                </div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="si-go">Save Stock Item</button></div>
            `,
            onOpen: (f, close) => {
              $('#si-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/stock/items', {
                    item_code: $('#si-code', f).value.trim(), item_name: $('#si-name', f).value.trim(),
                    item_type: $('#si-tp', f).value, category: $('#si-cat', f).value.trim(),
                    unit: $('#si-unit', f).value.trim(), min_stock_level: Number($('#si-min', f).value || 5),
                    opening_balance: Number($('#si-open', f).value || 0), store_location: $('#si-loc', f).value.trim(),
                  });
                  close(); toast('Stock item saved.', 'success'); refreshHub(); renderStockTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }

      const addRB = $('#sk-add-rcpt', stage);
      if (addRB) {
        addRB.onclick = () => {
          if (!items.length) { toast('Add a Stock Item first.', 'warn'); return; }
          modal({
            title: 'Record Stock Receipt Entry',
            icon: 'plus',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Stock Item</label><select id="sr-it">${items.map(i => `<option value="${i.id}">${esc(i.item_name)} (${esc(i.unit)})</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Date</label><input id="sr-dt" type="date" value="${today}"></div>
                  <div class="fg"><label>Qty Received <span class="req">*</span></label><input id="sr-qty" type="number" min="1" value="10"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Unit Cost (Rs)</label><input id="sr-uc" type="number" min="0" value="0"></div>
                  <div class="fg"><label>Supplier / Invoice No</label><input id="sr-sup" placeholder="Vendor & Invoice"></div>
                </div>
                <div class="fg"><label>Remarks / PO</label><input id="sr-rem"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px">
                <button type="button" class="btn btn-ghost" id="sr-dr">Save Draft</button>
                <button type="button" class="btn btn-primary" id="sr-sub">Submit Receipt</button>
              </div>
            `,
            onOpen: (f, close) => {
              const send = async asDraft => {
                try {
                  await api('POST', '/api/erp/stock/receipts', {
                    item_id: Number($('#sr-it', f).value), receipt_date: $('#sr-dt', f).value,
                    qty_received: Number($('#sr-qty', f).value || 1), unit_cost: Number($('#sr-uc', f).value || 0),
                    supplier_name: $('#sr-sup', f).value.trim(), remarks: $('#sr-rem', f).value.trim(), as_draft: asDraft,
                  });
                  close(); toast('Stock receipt saved.', 'success'); refreshHub(); renderStockTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
              $('#sr-dr', f).onclick = () => send(true);
              $('#sr-sub', f).onclick = () => send(false);
            },
          });
        };
      }

      const addIsB = $('#sk-add-iss', stage);
      if (addIsB) {
        addIsB.onclick = () => {
          if (!items.length) { toast('Add a Stock Item first.', 'warn'); return; }
          modal({
            title: 'Issue Stock Item',
            icon: 'edit',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Stock Item</label><select id="is-it">${items.map(i => `<option value="${i.id}">${esc(i.item_name)} (Avail: ${i.current_balance} ${esc(i.unit)})</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Qty Issued <span class="req">*</span></label><input id="is-qty" type="number" min="1" value="1"></div>
                  <div class="fg"><label>Issued To <span class="req">*</span></label><input id="is-to" placeholder="Teacher / Room / Office"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Department / Room</label><input id="is-rm" placeholder="e.g. Science Lab"></div>
                  <div class="fg"><label>Purpose</label><input id="is-purp"></div>
                </div>
                <label class="fg-check"><input type="checkbox" id="is-ret"> Returnable Item</label>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="is-go">Issue Voucher</button></div>
            `,
            onOpen: (f, close) => {
              $('#is-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/stock/issues', {
                    item_id: Number($('#is-it', f).value), qty_issued: Number($('#is-qty', f).value || 1),
                    issued_to_name: $('#is-to', f).value.trim(), department_room: $('#is-rm', f).value.trim(),
                    purpose: $('#is-purp', f).value.trim(), is_returnable: $('#is-ret', f).checked,
                  });
                  close(); toast('Stock issue voucher posted.', 'success'); refreshHub(); renderStockTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }

      const addAdB = $('#sk-add-adj', stage);
      if (addAdB) {
        addAdB.onclick = () => {
          if (!items.length) { toast('Add a Stock Item first.', 'warn'); return; }
          modal({
            title: 'Request Authorised Stock Adjustment',
            icon: 'alert',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Item</label><select id="ad-it">${items.map(i => `<option value="${i.id}">${esc(i.item_name)} (Bal: ${i.current_balance})</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Adjustment Type</label><select id="ad-tp"><option value="SHORTAGE">Physical Shortage (-)</option><option value="EXCESS">Excess Found (+)</option><option value="DAMAGED">Damaged (-)</option><option value="EXPIRED">Expired (-)</option><option value="CORRECTION">Transaction Correction (+/-)</option></select></div>
                  <div class="fg"><label>Quantity Delta</label><input id="ad-dl" type="number" step="0.5" value="-1"></div>
                </div>
                <div class="fg"><label>Reason <span class="req">*</span></label><input id="ad-rsn" placeholder="Requires Principal approval"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="ad-go">Submit Adjustment Request</button></div>
            `,
            onOpen: (f, close) => {
              $('#ad-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/stock/adjustments', {
                    item_id: Number($('#ad-it', f).value), adj_type: $('#ad-tp', f).value,
                    qty_delta: Number($('#ad-dl', f).value || 0), reason: $('#ad-rsn', f).value.trim(),
                  });
                  close(); toast('Stock adjustment submitted for Principal approval.', 'success'); refreshHub(); renderStockTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }
    }

    // ----------------------------------------------------------------------- Submodule 3: Specialised & Room-Wise Inventory
    async function renderSpecialisedTab() {
      const res = await api('GET', `/api/erp/assets/specialised?domain=${encodeURIComponent(domainFilter)}`);
      const items = res.items || [];
      const rooms = res.rooms || [];
      const lib = res.library_integration;

      const domains = [
        ['ALL', 'All Specialised'], ['FURNITURE', 'Furniture'], ['ICT', 'ICT & Computers'],
        ['LAB', 'Science & Labs'], ['LIBRARY', 'Library & Books'], ['SPORTS', 'Sports'],
      ];

      stage.innerHTML = `
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
          ${domains.map(d => `<button type="button" class="btn btn-sm ${domainFilter === d[0] ? 'btn-primary' : 'btn-ghost'} sp-dom" data-dom="${d[0]}">${esc(d[1])}</button>`).join('')}
        </div>

        ${lib ? `
          <div class="card" style="padding:12px 14px;background:#eef2ff;border-color:#c7d2fe;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <div><b>Library Module Integration (Read-Only Sync):</b> ${lib.book_titles || 0} active book titles · ${lib.copies_total || 0} copies (${lib.copies_available || 0} on shelf, ${lib.books_currently_issued || 0} issued) · Book Value: <b>Rs ${Number(lib.catalog_value || 0).toLocaleString()}</b></div>
            <a class="btn btn-ghost btn-sm" href="#/erp-library">Open Library Module →</a>
          </div>
        ` : ''}

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Room-Wise Inventory Explorer (${rooms.length} Rooms)</h4>
          <div class="stf-calendar-grid">
            ${rooms.map(r => `
              <div class="stf-cal-card">
                <div style="font-weight:800;color:#1e1b4b">${esc(r.room_name)}</div>
                <div class="muted" style="font-size:11.5px">${esc(r.building || '')} ${esc(r.floor || '')} · ${esc(r.department || '')}</div>
                <div style="margin-top:6px;font-size:12.5px"><b>${r.assets.length}</b> asset record(s) · <b>${r.total_units}</b> unit(s)</div>
              </div>
            `).join('')}
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h4 style="margin:0 0 8px">${esc(domainFilter)} Inventory List (${items.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Code</th><th>Name &amp; Model / Serial</th><th>Room</th><th>Custodian</th><th>Qty</th><th>Condition</th><th style="text-align:right">Profile</th></tr></thead>
              <tbody>
                ${items.length ? items.map(a => `
                  <tr>
                    <td><code>${esc(a.asset_code)}</code></td>
                    <td><b>${esc(a.asset_name)}</b><div class="muted" style="font-size:11px">${esc(a.brand || '')} ${esc(a.model_number || '')} ${a.serial_number ? `· ${esc(a.serial_number)}` : ''}</div></td>
                    <td>${esc(a.room_number || a.location || '—')}</td>
                    <td>${esc(a.resolved_custodian || 'Office Store')}</td>
                    <td>${a.quantity}</td>
                    <td><span class="badge ${badgeCls(a.condition_status)}">${esc(a.condition_status)}</span></td>
                    <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm sp-prof" data-id="${a.id}">Open</button></td>
                  </tr>
                `).join('') : '<tr><td colspan="7" class="muted">No items in this specialised category.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
      $$('.sp-dom', stage).forEach(b => { b.onclick = () => { domainFilter = b.dataset.dom; renderSpecialisedTab(); }; });
      $$('.sp-prof', stage).forEach(b => { b.onclick = () => openAssetDetailModal(b.dataset.id); });
    }

    // ----------------------------------------------------------------------- Submodule 4: Stocktaking Cycles & Discrepancies
    async function renderVerificationTab() {
      const cycRes = await api('GET', '/api/erp/assets/verification/cycles');
      const cycles = cycRes.items || [];
      let activeCycle = cycles[0] || null;
      let det = activeCycle ? await api('GET', `/api/erp/assets/verification/cycles/${activeCycle.id}`) : { scoped_assets: [], records: [], discrepancies: [] };
      const today = new Date().toISOString().slice(0, 10);

      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Annual Stocktaking Cycles &amp; Discrepancy Management</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Physical counts never auto-overwrite the Master Register; discrepancies require Principal approval.</p>
          </div>
          ${canWrite ? `<button type="button" class="btn btn-primary btn-sm" id="vr-new-cyc">${ic('plus')} New Verification Cycle</button>` : ''}
        </div>

        <div class="card" style="padding:14px;margin-bottom:14px">
          <h4 style="margin:0 0 8px">Verification Cycles (${cycles.length})</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Cycle &amp; FY</th><th>Scope</th><th>Checked / Discrepancies</th><th>Status</th><th style="text-align:right">Workflow</th></tr></thead>
              <tbody>
                ${cycles.length ? cycles.map(c => `
                  <tr>
                    <td><code>${esc(c.cycle_code)}</code> <b>${esc(c.title)}</b><div class="muted" style="font-size:11px">FY ${esc(c.financial_year)} · Team: ${esc(c.team_members || '—')}</div></td>
                    <td>${esc(c.category_scope || 'ALL')} / ${esc(c.room_scope || 'ALL')}</td>
                    <td><b>${c.checked_count}</b> checked · <b>${c.discrepancy_count}</b> discrepancies (${c.open_discrepancies} open)</td>
                    <td><span class="badge ${badgeCls(c.status)}">${esc(c.status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      ${['DRAFT', 'IN_PROGRESS'].includes(c.status) && canWrite ? `<button type="button" class="btn btn-primary btn-sm vr-chk" data-id="${c.id}">Record Check</button> <button type="button" class="btn btn-ghost btn-sm vr-tr" data-id="${c.id}" data-act="SUBMIT">Submit</button> ` : ''}
                      ${c.status === 'SUBMITTED' && isPrincipal ? `<button type="button" class="btn btn-primary btn-sm vr-tr" data-id="${c.id}" data-act="REVIEW">Review</button> ` : ''}
                      ${c.status === 'REVIEWED' && isPrincipal ? `<button type="button" class="btn btn-primary btn-sm vr-tr" data-id="${c.id}" data-act="FINALISE">Finalise</button> ` : ''}
                      ${c.status === 'FINALISED' && isPrincipal ? `<button type="button" class="btn btn-ghost btn-sm vr-tr" data-id="${c.id}" data-act="ARCHIVE">Archive</button>` : ''}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">Create a Verification Cycle to start annual physical stocktaking.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" style="padding:14px">
          <h4 style="margin:0 0 8px">Discrepancy Register (${(det.discrepancies || []).length} in latest cycle)</h4>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Asset</th><th>Discrepancy</th><th>Expected → Found</th><th>Status</th><th style="text-align:right">Principal Action</th></tr></thead>
              <tbody>
                ${(det.discrepancies || []).length ? det.discrepancies.map(ds => `
                  <tr>
                    <td><code>${esc(ds.asset_code)}</code> <b>${esc(ds.asset_name)}</b></td>
                    <td><span class="badge red">${esc(ds.discrepancy_type)}</span></td>
                    <td>${esc(ds.expected_value)} → <b>${esc(ds.found_value)}</b></td>
                    <td><span class="badge ${badgeCls(ds.status)}">${esc(ds.status)}</span></td>
                    <td style="text-align:right;white-space:nowrap">
                      ${['OPEN', 'IN_REVIEW'].includes(ds.status) && isPrincipal ? `<button type="button" class="btn btn-primary btn-sm vd-res" data-id="${ds.id}" data-dec="APPROVED">Approve &amp; Apply</button> <button type="button" class="btn btn-ghost btn-sm vd-res" data-id="${ds.id}" data-dec="DISMISSED">Dismiss</button>` : esc(ds.approved_by || '—')}
                    </td>
                  </tr>
                `).join('') : '<tr><td colspan="5" class="muted">No discrepancies flagged in active cycle.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `;
      window.hydrateIcons(stage);

      const newCB = $('#vr-new-cyc', stage);
      if (newCB) {
        newCB.onclick = () => {
          modal({
            title: 'Start Physical Verification Cycle',
            icon: 'check',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Cycle Title</label><input id="vc-title" value="Annual Asset Verification"></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Financial Year</label><input id="vc-fy" value="2026-27"></div>
                  <div class="fg"><label>Verification Date</label><input id="vc-dt" type="date" value="${today}"></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Category Scope (optional)</label><select id="vc-cat"><option value="">All Categories</option>${(catalogs.categories || []).map(c => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('')}</select></div>
                  <div class="fg"><label>Verification Team</label><input id="vc-team" placeholder="Committee members"></div>
                </div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="vc-go">Create Cycle</button></div>
            `,
            onOpen: (f, close) => {
              $('#vc-go', f).onclick = async () => {
                try {
                  await api('POST', '/api/erp/assets/verification/cycles', {
                    title: $('#vc-title', f).value.trim(), financial_year: $('#vc-fy', f).value.trim(),
                    verification_date: $('#vc-dt', f).value, category_scope: $('#vc-cat', f).value, team_members: $('#vc-team', f).value.trim(),
                  });
                  close(); toast('Verification cycle created.', 'success'); refreshHub(); renderVerificationTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      }

      $$('.vr-chk', stage).forEach(b => {
        b.onclick = async () => {
          const cd = await api('GET', `/api/erp/assets/verification/cycles/${b.dataset.id}`);
          const scoped = cd.scoped_assets || [];
          if (!scoped.length) { toast('No assets in scope.', 'warn'); return; }
          modal({
            title: `Physical Verification · ${cd.cycle.cycle_code}`,
            icon: 'check',
            body: `
              <div class="erp-form-grid">
                <div class="fg"><label>Select Asset</label><select id="pv-ast">${scoped.map(s => `<option value="${s.id}" data-qty="${s.quantity}" data-loc="${esc(s.room_number || s.location)}" data-cond="${esc(s.condition_status)}">${esc(s.asset_code)} — ${esc(s.asset_name)} (Qty: ${s.quantity}, ${esc(s.room_number || s.location || '')})</option>`).join('')}</select></div>
                <div class="erp-form-row">
                  <div class="fg"><label>Physical Found Qty</label><input id="pv-qty" type="number" min="0" value="${scoped[0].quantity}"></div>
                  <div class="fg"><label>Verification Status</label><select id="pv-st"><option value="VERIFIED">Verified</option><option value="NOT_FOUND">Not Found (Missing)</option><option value="DAMAGED">Damaged</option><option value="SHORTAGE">Shortage</option><option value="EXCESS">Excess</option><option value="LOCATION_MISMATCH">Location Mismatch</option><option value="UNDER_REPAIR">Under Repair</option><option value="INVESTIGATION">Needs Investigation</option></select></div>
                </div>
                <div class="erp-form-row">
                  <div class="fg"><label>Actual Location</label><input id="pv-loc" value="${esc(scoped[0].room_number || scoped[0].location || '')}"></div>
                  <div class="fg"><label>Actual Condition</label><select id="pv-cond">${(catalogs.conditions || []).map(c => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('')}</select></div>
                </div>
                <div class="fg"><label>Remarks</label><input id="pv-rem"></div>
              </div>
              <div style="display:flex;justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-primary" id="pv-go">Record Verification</button></div>
            `,
            onOpen: (f, close) => {
              const sel = $('#pv-ast', f);
              sel.onchange = () => {
                const op = sel.options[sel.selectedIndex];
                $('#pv-qty', f).value = op.dataset.qty || 0;
                $('#pv-loc', f).value = op.dataset.loc || '';
                $('#pv-cond', f).value = op.dataset.cond || 'GOOD';
              };
              $('#pv-go', f).onclick = async () => {
                try {
                  const out = await api('POST', `/api/erp/assets/verification/cycles/${b.dataset.id}/record`, {
                    asset_id: Number(sel.value), found_qty: Number($('#pv-qty', f).value || 0),
                    verification_status: $('#pv-st', f).value, actual_location: $('#pv-loc', f).value.trim(),
                    actual_condition: $('#pv-cond', f).value, remarks: $('#pv-rem', f).value.trim(),
                  });
                  close();
                  toast(`Verification logged (${out.discrepancies_created} discrepancy flag(s)).`, out.discrepancies_created ? 'warn' : 'success');
                  refreshHub(); renderVerificationTab();
                } catch (ex) { toast(ex.message, 'error'); }
              };
            },
          });
        };
      });

      $$('.vr-tr', stage).forEach(b => {
        b.onclick = async () => {
          try { await api('POST', `/api/erp/assets/verification/cycles/${b.dataset.id}/transition`, { action: b.dataset.act }); toast(`Cycle transitioned: ${b.dataset.act}.`, 'success'); refreshHub(); renderVerificationTab(); } catch (ex) { toast(ex.message, 'error'); }
        };
      });
      $$('.vd-res', stage).forEach(b => {
        b.onclick = async () => {
          try {
            await api('POST', `/api/erp/assets/verification/discrepancies/${b.dataset.id}/resolve`, { decision: b.dataset.dec, corrective_action: 'Principal reviewed & approved update', apply_to_register: b.dataset.dec === 'APPROVED' });
            toast(`Discrepancy ${b.dataset.dec}.`, 'success');
            refreshHub(); renderVerificationTab();
          } catch (ex) { toast(ex.message, 'error'); }
        };
      });
    }

    // ----------------------------------------------------------------------- Submodule 5: 36 Asset & Stock Reports Center
    async function renderReportsTab() {
      const catRes = await api('GET', '/api/erp/assets/reports/catalog');
      const catalog = catRes.catalog || [];

      stage.innerHTML = `
        <div class="card" style="padding:14px;background:#f8fafc;margin-bottom:14px">
          <h4 style="margin:0 0 10px">${ic('chart')} Comprehensive Asset, Stock &amp; Verification Reports (36 Reports)</h4>
          <div class="grid g-4" style="gap:8px;margin-bottom:8px">
            <div class="fg" style="grid-column:span 2"><label>Select Report (1–36)</label>
              <select id="ar-type">${catalog.map(c => `<option value="${esc(c.key)}">${esc(c.title)} [${esc(c.group)}]</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Category</label><select id="ar-cat"><option value="">All</option>${(catalogs.categories || []).map(c => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('')}</select></div>
            <div class="fg"><label>Condition</label><select id="ar-cond"><option value="">All</option>${(catalogs.conditions || []).map(c => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('')}</select></div>
          </div>
          <div class="grid g-4" style="gap:8px;margin-bottom:10px">
            <div class="fg"><label>Financial Year</label><input id="ar-fy" placeholder="e.g. 2026-27"></div>
            <div class="fg"><label>Room / Location</label><input id="ar-room" placeholder="Room name"></div>
            <div class="fg"><label>Search Item / Asset</label><input id="ar-q" placeholder="Keyword"></div>
            <div class="fg"><label>PDF Orientation</label><select id="ar-ori"><option value="portrait">A4 Portrait</option><option value="landscape">A4 Landscape</option></select></div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-primary btn-sm" id="ar-gen">${ic('search')} Preview Report</button>
            <button type="button" class="btn btn-ghost btn-sm" id="ar-xlsx">${ic('download')} Export Excel (.xlsx)</button>
            <button type="button" class="btn btn-ghost btn-sm" id="ar-csv">${ic('download')} Export CSV (.csv)</button>
            <button type="button" class="btn btn-ghost btn-sm" id="ar-pdf">${ic('printer')} Export PDF (.pdf)</button>
          </div>
        </div>
        <div id="ar-preview"></div>
      `;
      window.hydrateIcons(stage);

      const getF = () => ({
        report_type: $('#ar-type', stage).value,
        category: $('#ar-cat', stage).value,
        condition_status: $('#ar-cond', stage).value,
        financial_year: $('#ar-fy', stage).value.trim(),
        room_number: $('#ar-room', stage).value.trim(),
        q: $('#ar-q', stage).value.trim(),
      });

      const runPrev = async () => {
        try {
          const rep = await api('POST', '/api/erp/assets/reports/generate', getF());
          const cols = rep.columns || [];
          const rows = rep.rows || [];
          $('#ar-preview', stage).innerHTML = `
            <div class="card" style="padding:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px">
                <div><b>${esc(rep.title)}</b> · <span class="muted">FY ${esc(rep.financial_year)} · ${esc(rep.generated_at)}</span></div>
                <span class="badge indigo">${rep.total_rows || 0} row(s)</span>
              </div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                  <tbody>${rows.length ? rows.slice(0, 120).map(r => `<tr>${r.map(v => `<td>${esc(v ?? '—')}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${Math.max(1, cols.length)}" class="muted">No records found for this report.</td></tr>`}</tbody>
                </table>
              </div>
            </div>
          `;
        } catch (ex) { toast(ex.message, 'error'); }
      };

      const exp = (fmt, btn) => {
        const f = getF();
        const qs = new URLSearchParams({ ...f, format: fmt, orientation: $('#ar-ori', stage).value });
        download(`/api/erp/assets/reports/export?${qs.toString()}`, btn, `FGHS_Assets_${f.report_type}.${fmt}`);
      };

      $('#ar-gen', stage).onclick = runPrev;
      $('#ar-xlsx', stage).onclick = e => exp('xlsx', e.currentTarget);
      $('#ar-csv', stage).onclick = e => exp('csv', e.currentTarget);
      $('#ar-pdf', stage).onclick = e => exp('pdf', e.currentTarget);
      await runPrev();
    }

    async function renderTab() {
      $$('#ast-tabs .erp-tab', el).forEach(b => b.classList.toggle('active', b.dataset.tab === activeTab));
      $$('.stu-act-card', el).forEach(b => b.classList.toggle('active', b.dataset.act === activeTab));
      stage.innerHTML = '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'hub') await renderHubTab();
        else if (activeTab === 'master') await renderMasterTab();
        else if (activeTab === 'stock') await renderStockTab();
        else if (activeTab === 'specialised') await renderSpecialisedTab();
        else if (activeTab === 'verification') await renderVerificationTab();
        else if (activeTab === 'reports') await renderReportsTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Error</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    $$('#ast-tabs .erp-tab', el).forEach(b => {
      b.onclick = () => { activeTab = b.dataset.tab; renderTab(); };
    });

    await refreshHub();
    await renderTab();
  }

  window.renderErpAssetsPage = renderErpAssetsPage;
})();
