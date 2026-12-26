/* Fuleswari EduPortal — Phase 6 Administration UI + UX Phase 4 Forms, Search & Pagination */
(() => {
  'use strict';

  function kpiGrid(items) {
    return `<div class="erp-kpi-grid">
      ${items.map((k) => `<div class="erp-kpi-card">
        <div class="kpi-label">${k.label}</div>
        <div class="kpi-val" style="color:${k.color || 'var(--ink)'}">${k.val}</div>
      </div>`).join('')}
    </div>`;
  }

  function readB64File(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || '');
        resolve(res.includes(',') ? res.split(',')[1] : res);
      };
      reader.onerror = () => reject(new Error('Failed to read selected file.'));
      reader.readAsDataURL(file);
    });
  }

  // ------------------------------------------------------------------ Module I: Finance & Accounts
  async function renderErpFinancePage(el) {
    const { api, download, toast, modal, closeModal, confirmBox, renderEmpty, renderPager, ui, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'office']);
    const canApprove = can(['super_admin', 'principal']);
    const reqFinTab = window.PortalRouteQuery?.get('tab') || '';
    let finTab = ['ledger', 'uc', 'locks'].includes(reqFinTab) ? reqFinTab : 'ledger';
    let bookFilter = '';
    let fundFilter = '';
    let dateFrom = '';
    let dateTo = '';
    let searchQ = '';
    let finPage = 1;

    async function load() {
      const qs = new URLSearchParams();
      if (bookFilter) qs.set('ledger_book', bookFilter);
      if (fundFilter) qs.set('fund_id', fundFilter);
      if (dateFrom) qs.set('date_from', dateFrom);
      if (dateTo) qs.set('date_to', dateTo);
      const qStr = qs.toString() ? `?${qs.toString()}` : '';
      const [ov, uc] = await Promise.all([
        api('GET', `/api/erp/finance/overview${qStr}`),
        finTab === 'uc' ? api('GET', `/api/erp/finance/uc-summary${dateFrom || dateTo ? `?${new URLSearchParams({ ...(dateFrom ? { date_from: dateFrom } : {}), ...(dateTo ? { date_to: dateTo } : {}) }).toString()}` : ''}`) : Promise.resolve(null),
      ]);
      const sm = ov.summary || {};
      const funds = ov.funds || [];
      const locks = ov.period_locks || [];
      const pg = ui.paginateRows(ov.transactions || [], {
        query: searchQ,
        page: finPage,
        pageSize: 15,
        searchFn: (t, q) => `${t.voucher_no} ${t.fund_code} ${t.category} ${t.party_name} ${t.narration} ${t.reversal_reason} ${t.approval_status || ''}`.toLowerCase().includes(q),
      });
      finPage = pg.page;

      el.innerHTML = `
        <div class="card erp-header">
          <div>
            <h2 style="margin:0">${ic('briefcase')} Finance, Grants &amp; Ledger Registers</h2>
            <p class="muted" style="margin:4px 0 0">Session-scoped funds, budget utilization, voucher bills, UC drafts &amp; Principal period locks.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${canWrite ? `<button class="btn btn-primary btn-sm" id="fin-new-fund-btn">${ic('plus')} New Fund / Grant</button>
            <button class="btn btn-primary btn-sm" id="fin-new-txn-btn">${ic('plus')} Record Voucher</button>` : ''}
            <button class="btn btn-sm" id="fin-export-btn">${ic('download')} Export Registers (.xlsx)</button>
          </div>
        </div>

        ${kpiGrid([
          { label: 'Active Funds', val: String(sm.funds_count || 0) },
          { label: 'Total Receipts / Grants', val: `Rs ${(sm.total_receipts || 0).toFixed(2)}`, color: '#16A34A' },
          { label: 'Total Payments', val: `Rs ${(sm.total_payments || 0).toFixed(2)}`, color: '#DC2626' },
          { label: 'Closing Balance', val: `Rs ${(sm.total_balance || 0).toFixed(2)}`, color: '#12336B' },
          { label: 'Cash / Bank / Grant Net', val: `${(sm.cash_net || 0).toFixed(0)} / ${(sm.bank_net || 0).toFixed(0)} / ${(sm.grant_net || 0).toFixed(0)}` },
        ])}

        <div class="erp-tabs" style="margin-bottom:14px">
          <button type="button" class="erp-tab ${finTab === 'ledger' ? 'active' : ''}" data-fintab="ledger">${ic('briefcase')} Funds, Budgets &amp; Vouchers</button>
          <button type="button" class="erp-tab ${finTab === 'uc' ? 'active' : ''}" data-fintab="uc">${ic('clipboard')} UC Draft Builder</button>
          <button type="button" class="erp-tab ${finTab === 'locks' ? 'active' : ''}" data-fintab="locks">${ic('shield')} Financial Period Lock (${locks.filter(l => l.is_locked).length})</button>
        </div>

        ${finTab === 'ledger' ? `
          <div class="card" style="margin-bottom:14px">
            <h3 style="margin-top:0">School Funds, Budgets &amp; Utilization</h3>
            ${funds.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Code</th><th>Fund Name</th><th>Source</th><th>Opening</th><th>Receipts</th><th>Payments</th><th>Closing</th><th>Budget &amp; Utilization</th>${canWrite ? '<th>Action</th>' : ''}</tr></thead>
              <tbody>
                ${funds.map((f) => {
                  const pct = Math.min(100, Math.max(0, Number(f.utilization_pct || 0)));
                  return `<tr>
                    <td><code>${esc(f.fund_code)}</code></td>
                    <td><strong>${esc(f.fund_name)}</strong></td>
                    <td>${esc(f.source_type)}</td>
                    <td>${Number(f.opening_balance).toFixed(2)}</td>
                    <td style="color:#16A34A">+${Number(f.receipts).toFixed(2)}</td>
                    <td style="color:#DC2626">-${Number(f.payments).toFixed(2)}</td>
                    <td><strong>${Number(f.closing_balance).toFixed(2)}</strong></td>
                    <td>
                      <div>Rs ${Number(f.allocated_budget).toFixed(2)} <small class="muted">(${Number(f.utilization_pct || 0).toFixed(1)}%)</small></div>
                      <div style="height:6px;background:#e2e8f0;border-radius:99px;overflow:hidden;margin-top:4px;min-width:95px"><div style="height:100%;width:${pct}%;background:${pct > 95 ? '#dc2626' : '#4f46e5'}"></div></div>
                    </td>
                    ${canWrite ? `<td><button type="button" class="btn btn-sm fin-budget-btn" data-id="${f.id}" data-code="${esc(f.fund_code)}" data-budget="${Number(f.allocated_budget)}" data-rem="${esc(f.remarks || '')}">Edit Budget</button></td>` : ''}
                  </tr>`;
                }).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'briefcase', title: 'No funds configured yet', text: 'Create a School Fund or Grant Head before posting Cash/Bank/Grant vouchers.' })}
          </div>

          <div class="card">
            <div class="erp-toolbar">
              <h3 style="margin:0">Cash, Bank &amp; Grant Register</h3>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <input id="fin-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search voucher, party, category…" aria-label="Search financial vouchers">
                <select id="fin-book-filter" class="input" style="width:auto" aria-label="Filter by ledger book">
                  <option value="">All Books</option>
                  <option value="CASH" ${bookFilter === 'CASH' ? 'selected' : ''}>Cash Book</option>
                  <option value="BANK" ${bookFilter === 'BANK' ? 'selected' : ''}>Bank Book</option>
                  <option value="GRANT" ${bookFilter === 'GRANT' ? 'selected' : ''}>Grant Register</option>
                </select>
                <select id="fin-fund-filter" class="input" style="width:auto" aria-label="Filter by fund">
                  <option value="">All Funds</option>
                  ${funds.map((f) => `<option value="${f.id}" ${String(f.id) === String(fundFilter) ? 'selected' : ''}>${esc(f.fund_code)} — ${esc(f.fund_name)}</option>`).join('')}
                </select>
                <input id="fin-date-from" type="date" class="input" style="width:auto" value="${esc(dateFrom)}" aria-label="From date" title="From date">
                <input id="fin-date-to" type="date" class="input" style="width:auto" value="${esc(dateTo)}" aria-label="To date" title="To date">
              </div>
            </div>
            ${pg.items.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Voucher &amp; Fund</th><th>Date / Book</th><th>Category / Party</th><th>Amount</th><th>Bill</th><th>Approval</th><th>Action</th></tr></thead>
              <tbody>
                ${pg.items.map((t) => {
                  const ap = t.approval_status || 'PENDING_APPROVAL';
                  const apBadge = ap === 'APPROVED' ? 'green' : ap === 'RETURNED' ? 'red' : 'amber';
                  return `<tr>
                    <td><code>${esc(t.voucher_no)}</code><div class="muted" style="font-size:.75rem">${esc(t.fund_code)}</div></td>
                    <td>${esc(t.txn_date)}<div class="muted" style="font-size:.75rem">${esc(t.ledger_book)} · ${esc(t.txn_type)}</div></td>
                    <td><strong>${esc(t.category)}</strong>${t.party_name ? ` — ${esc(t.party_name)}` : ''}<div class="muted" style="font-size:.78rem">${esc(t.reversal_reason || t.narration || '')}</div></td>
                    <td><strong>Rs ${Number(t.amount).toFixed(2)}</strong><div><span class="badge ${t.status === 'POSTED' ? 'green' : 'amber'}">${esc(t.status)}</span></div></td>
                    <td>
                      ${t.bill_doc_id ? `<button type="button" class="btn btn-sm fin-dl-bill-btn" data-docid="${t.bill_doc_id}" data-fname="${esc(t.bill_doc_name || 'bill.pdf')}">${ic('download')} ${esc(t.bill_doc_name || 'Bill')}</button>` : ''}
                      ${canWrite && t.status === 'POSTED' ? `<button type="button" class="btn btn-sm fin-up-bill-btn" data-id="${t.id}" data-vch="${esc(t.voucher_no)}">${t.bill_doc_id ? 'Replace' : 'Attach'}</button>` : ''}
                    </td>
                    <td>
                      <span class="badge ${apBadge}">${esc(ap)}</span>
                      ${t.approved_by ? `<div class="muted" style="font-size:.75rem">${esc(t.approved_by)}</div>` : ''}
                      ${t.approval_remarks ? `<div class="muted" style="font-size:.75rem">${esc(t.approval_remarks)}</div>` : ''}
                    </td>
                    <td>
                      <div style="display:flex;gap:4px;flex-wrap:wrap;align-items:center">
                        ${canApprove && t.status === 'POSTED' && ap !== 'APPROVED' ? `<button type="button" class="btn btn-primary btn-sm fin-ap-btn" data-id="${t.id}" data-dec="APPROVED" data-vch="${esc(t.voucher_no)}">Approve</button>` : ''}
                        ${canApprove && t.status === 'POSTED' ? `<button type="button" class="btn btn-sm fin-ap-btn" data-id="${t.id}" data-dec="RETURNED" data-vch="${esc(t.voucher_no)}">Return</button>` : ''}
                        ${canWrite && t.status === 'POSTED' && t.txn_type !== 'REVERSAL'
                          ? `<button type="button" class="btn btn-sm btn-danger-outline fin-rev-btn" data-id="${t.id}" data-vch="${esc(t.voucher_no)}">Reverse</button>`
                          : (!canApprove ? '<span class="muted">—</span>' : '')}
                      </div>
                    </td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'search', title: 'No vouchers match', text: searchQ ? 'Try clearing the search query or book/fund filter.' : 'Record a receipt, payment, or grant voucher to populate the register.' })}
            ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, idPrefix: 'fin-pg' })}
          </div>
        ` : finTab === 'uc' ? `
          <div class="card">
            <div class="erp-alert warn" role="status" style="margin-bottom:12px"><strong>${esc(uc?.banner || 'DRAFT FOR REVIEW — Unaudited Utilization Certificate Summary')}</strong></div>
            <div class="erp-toolbar" style="margin-bottom:12px">
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <label>From <input id="uc-date-from" type="date" class="input" style="width:auto" value="${esc(dateFrom)}"></label>
                <label>To <input id="uc-date-to" type="date" class="input" style="width:auto" value="${esc(dateTo)}"></label>
                <button type="button" class="btn btn-sm btn-primary" id="uc-refresh-btn">Update Draft</button>
              </div>
              <button type="button" class="btn btn-sm btn-primary" id="uc-pdf-btn">${ic('download')} Download UC Draft (.pdf)</button>
            </div>
            <div class="table-wrap"><table class="table">
              <thead><tr><th>Code</th><th>Fund / Grant Head</th><th>Source</th><th>Opening</th><th>Budget</th><th>Grants / Receipts</th><th>Expenditure</th><th>Closing</th><th>Util %</th><th>Approved Vouchers</th></tr></thead>
              <tbody>
                ${(uc?.rows || []).map((r) => `<tr>
                  <td><code>${esc(r.fund_code)}</code></td>
                  <td><strong>${esc(r.fund_name)}</strong></td>
                  <td>${esc(r.source_type)}</td>
                  <td>Rs ${Number(r.opening_balance).toFixed(2)}</td>
                  <td>Rs ${Number(r.allocated_budget).toFixed(2)}</td>
                  <td style="color:#16A34A">Rs ${Number(r.grants_receipts).toFixed(2)}</td>
                  <td style="color:#DC2626">Rs ${Number(r.expenditure).toFixed(2)}</td>
                  <td><strong>Rs ${Number(r.closing_balance).toFixed(2)}</strong></td>
                  <td><strong>${Number(r.utilization_pct).toFixed(1)}%</strong></td>
                  <td>${r.approved_vouchers} / ${r.vouchers_count}</td>
                </tr>`).join('') || '<tr><td colspan="10" class="muted">No funds available for UC compilation.</td></tr>'}
              </tbody>
              ${uc?.totals ? `<tfoot><tr style="font-weight:700;background:#f8fafc">
                <td colspan="3">TOTAL</td>
                <td>Rs ${Number(uc.totals.opening_balance).toFixed(2)}</td>
                <td>Rs ${Number(uc.totals.allocated_budget).toFixed(2)}</td>
                <td>Rs ${Number(uc.totals.grants_receipts).toFixed(2)}</td>
                <td>Rs ${Number(uc.totals.expenditure).toFixed(2)}</td>
                <td>Rs ${Number(uc.totals.closing_balance).toFixed(2)}</td>
                <td colspan="2">DRAFT SUMMARY</td>
              </tr></tfoot>` : ''}
            </table></div>
          </div>
        ` : `
          <div class="card">
            <div class="erp-toolbar" style="margin-bottom:12px">
              <div>
                <h3 style="margin:0">Monthly Financial Period Governance &amp; Lock</h3>
                <p class="muted" style="margin:2px 0 0;font-size:.85rem">Locked months prevent posting new vouchers or reversals until unlocked by Principal with audit remarks.</p>
              </div>
              ${canWrite ? `
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                  <input id="fin-lock-month" type="month" class="input" style="width:auto" value="${new Date().toISOString().slice(0, 7)}">
                  <button type="button" class="btn btn-primary btn-sm" id="fin-lock-sub-btn">Submit Month Close</button>
                </div>
              ` : ''}
            </div>
            <div class="table-wrap"><table class="table">
              <thead><tr><th>Period (YYYY-MM)</th><th>Status</th><th>Submitted By</th><th>Principal Decision</th><th>Remarks</th><th>Actions</th></tr></thead>
              <tbody>
                ${locks.length ? locks.map((lk) => `<tr>
                  <td><strong><code>${esc(lk.period_key)}</code></strong></td>
                  <td><span class="badge ${lk.status === 'LOCKED' ? 'green' : lk.status === 'SUBMITTED' ? 'indigo' : lk.status === 'RETURNED' ? 'red' : 'amber'}">${esc(lk.status)}</span></td>
                  <td>${esc(lk.submitted_by || '—')}<div class="muted" style="font-size:.75rem">${esc(lk.submitted_at || '')}</div></td>
                  <td>${esc(lk.approved_by || '—')}<div class="muted" style="font-size:.75rem">${esc(lk.approved_at || '')}</div></td>
                  <td>${esc(lk.remarks || '—')}</td>
                  <td style="white-space:nowrap">
                    ${canWrite && !lk.is_locked && lk.status !== 'SUBMITTED' ? `<button type="button" class="btn btn-sm fin-lk-act" data-period="${esc(lk.period_key)}" data-act="SUBMIT">Submit</button>` : ''}
                    ${canApprove && !lk.is_locked ? `<button type="button" class="btn btn-primary btn-sm fin-lk-act" data-period="${esc(lk.period_key)}" data-act="APPROVE">Approve &amp; Lock</button>` : ''}
                    ${canApprove && lk.status === 'SUBMITTED' ? `<button type="button" class="btn btn-sm btn-danger-outline fin-lk-act" data-period="${esc(lk.period_key)}" data-act="RETURN">Return</button>` : ''}
                    ${canApprove && lk.is_locked ? `<button type="button" class="btn btn-sm btn-danger-outline fin-lk-act" data-period="${esc(lk.period_key)}" data-act="UNLOCK">Unlock</button>` : ''}
                  </td>
                </tr>`).join('') : '<tr><td colspan="6" class="muted">No monthly periods submitted or locked yet.</td></tr>'}
              </tbody>
            </table></div>
          </div>
        `}
      `;

      el.querySelectorAll('[data-fintab]').forEach((b) => {
        b.addEventListener('click', () => { finTab = b.dataset.fintab; load(); });
      });
      ui.wirePager(el, 'fin-pg', { page: pg.page, totalPages: pg.totalPages, onPage: (np) => { finPage = np; load(); } });
      el.querySelector('#fin-search')?.addEventListener('change', (e) => { searchQ = e.target.value; finPage = 1; load(); });
      el.querySelector('#fin-book-filter')?.addEventListener('change', (e) => { bookFilter = e.target.value; finPage = 1; load(); });
      el.querySelector('#fin-fund-filter')?.addEventListener('change', (e) => { fundFilter = e.target.value; finPage = 1; load(); });
      el.querySelector('#fin-date-from')?.addEventListener('change', (e) => { dateFrom = e.target.value; finPage = 1; load(); });
      el.querySelector('#fin-date-to')?.addEventListener('change', (e) => { dateTo = e.target.value; finPage = 1; load(); });
      el.querySelector('#fin-export-btn')?.addEventListener('click', () => download('/api/erp/finance/export', 'Finance_Registers.xlsx'));
      el.querySelector('#uc-refresh-btn')?.addEventListener('click', () => {
        dateFrom = el.querySelector('#uc-date-from')?.value || '';
        dateTo = el.querySelector('#uc-date-to')?.value || '';
        load();
      });
      el.querySelector('#uc-pdf-btn')?.addEventListener('click', () => {
        const uqs = new URLSearchParams();
        if (dateFrom) uqs.set('date_from', dateFrom);
        if (dateTo) uqs.set('date_to', dateTo);
        download(`/api/erp/finance/uc-summary/pdf${uqs.toString() ? `?${uqs.toString()}` : ''}`, 'Finance_UC_Draft.pdf');
      });

      el.querySelectorAll('.fin-budget-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          modal({
            title: `Update Allocated Budget — ${btn.dataset.code}`,
            body: `
              <form id="fin-bud-form" class="erp-form-grid" novalidate>
                <label>Allocated Budget (Rs) <span class="req">*</span> <input name="allocated_budget" type="number" step="0.01" min="0" value="${esc(btn.dataset.budget)}" class="input" required></label>
                <label>Revision Remarks <input name="remarks" value="${esc(btn.dataset.rem)}" class="input" placeholder="Annual grant revision note"></label>
                <button class="btn btn-primary" type="submit">Save Budget Revision</button>
              </form>
            `,
          });
          document.querySelector('#fin-bud-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            try {
              await api('POST', `/api/erp/finance/funds/${btn.dataset.id}/budget`, Object.fromEntries(new FormData(ev.target)));
              toast('Fund budget updated.', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
      });

      el.querySelectorAll('.fin-dl-bill-btn').forEach((btn) => {
        btn.addEventListener('click', () => download(`/api/erp/finance/bills/${btn.dataset.docid}/download`, btn.dataset.fname || 'bill.pdf'));
      });

      el.querySelectorAll('.fin-up-bill-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          modal({
            title: `Attach Bill / Receipt — ${btn.dataset.vch}`,
            body: `
              <div class="erp-form-grid">
                <label>Select Scanned Bill (PDF, Image, XLSX, DOCX) <span class="req">*</span> <input id="fin-bill-file" type="file" class="input" accept=".pdf,.png,.jpg,.jpeg,.xlsx,.docx"></label>
                <button type="button" class="btn btn-primary" id="fin-bill-go">Upload &amp; Link Bill</button>
              </div>
            `,
          });
          document.querySelector('#fin-bill-go')?.addEventListener('click', async () => {
            const file = document.querySelector('#fin-bill-file')?.files[0];
            if (!file) { toast('Choose a file first.', 'warn'); return; }
            try {
              const content_base64 = await readB64File(file);
              await api('POST', `/api/erp/finance/transactions/${btn.dataset.id}/bill`, {
                filename: file.name,
                mime_type: file.type,
                content_base64,
              });
              toast('Bill attached to voucher.', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
      });

      el.querySelectorAll('.fin-ap-btn').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const dec = btn.dataset.dec;
          let remarks = 'Verified';
          if (dec === 'RETURNED') {
            remarks = window.prompt(`Enter reason for returning voucher ${btn.dataset.vch} (min 3 chars):`) || '';
            if (remarks.trim().length < 3) {
              toast('Return reason must be at least 3 characters.', 'warn');
              return;
            }
          }
          try {
            await api('POST', `/api/erp/finance/transactions/${btn.dataset.id}/approve`, { decision: dec, remarks: remarks.trim() });
            toast(`Voucher ${btn.dataset.vch} marked ${dec}.`, 'success');
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelector('#fin-lock-sub-btn')?.addEventListener('click', async () => {
        const pk = el.querySelector('#fin-lock-month')?.value || '';
        try {
          await api('POST', '/api/erp/finance/period-lock', { period_key: pk, action: 'SUBMIT', remarks: 'Submitted monthly accounts for Principal close' });
          toast(`Period ${pk} submitted for Principal close.`, 'success');
          await load();
        } catch (err) { toast(err.message, 'error'); }
      });

      el.querySelectorAll('.fin-lk-act').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const act = btn.dataset.act;
          const pk = btn.dataset.period;
          let remarks = act === 'SUBMIT' ? 'Submitted for review' : 'Approved by Principal';
          if (act === 'RETURN' || act === 'UNLOCK') {
            remarks = window.prompt(`Enter mandatory reason to ${act} period ${pk} (min 5 chars):`) || '';
            if (remarks.trim().length < 5) {
              toast('Reason must be at least 5 characters.', 'warn');
              return;
            }
          }
          try {
            await api('POST', '/api/erp/finance/period-lock', { period_key: pk, action: act, remarks: remarks.trim() });
            toast(`Period ${pk}: ${act} completed.`, 'success');
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelector('#fin-new-fund-btn')?.addEventListener('click', () => {
        modal({
          title: 'Create Fund / Grant Head',
          body: `
            <form id="fin-fund-form" class="erp-form-grid" novalidate>
              <label>Fund Name <span class="req">*</span> <input name="fund_name" class="input" required placeholder="e.g. Samagra Shiksha School Grant"></label>
              <label>Fund Code <input name="fund_code" class="input" placeholder="Auto-generated if blank"></label>
              <label>Source Type
                <select name="source_type" class="input">
                  <option value="SAMAGRA_SHIKSHA">SAMAGRA_SHIKSHA</option>
                  <option value="GOVERNMENT_GRANT">GOVERNMENT_GRANT</option>
                  <option value="PM_POSHAN">PM_POSHAN</option>
                  <option value="SCHOOL_FUND">SCHOOL_FUND</option>
                  <option value="SMDC">SMDC</option>
                  <option value="DONATION">DONATION</option>
                </select>
              </label>
              <div class="erp-form-row">
                <label>Opening Balance <input name="opening_balance" type="number" step="0.01" min="0" value="0" class="input"></label>
                <label>Allocated Budget <input name="allocated_budget" type="number" step="0.01" min="0" value="0" class="input"></label>
              </div>
              <label>Remarks <input name="remarks" class="input"></label>
              <button class="btn btn-primary" type="submit">Create Fund</button>
            </form>
          `,
        });
        document.querySelector('#fin-fund-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Creating Fund…');
          try {
            await api('POST', '/api/erp/finance/funds', Object.fromEntries(new FormData(form)));
            toast('Fund created', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelector('#fin-new-txn-btn')?.addEventListener('click', () => {
        if (!funds.length) { toast('Create a fund first.', 'error'); return; }
        modal({
          title: 'Record Financial Voucher',
          body: `
            <form id="fin-txn-form" class="erp-form-grid" novalidate>
              <label>Fund <select name="fund_id" class="input">${funds.map((f) => `<option value="${f.id}">${esc(f.fund_code)} — ${esc(f.fund_name)}</option>`).join('')}</select></label>
              <div class="erp-form-row">
                <label>Voucher Type
                  <select name="txn_type" class="input">
                    <option value="RECEIPT">RECEIPT</option>
                    <option value="PAYMENT">PAYMENT</option>
                    <option value="GRANT_IN">GRANT_IN</option>
                    <option value="TRANSFER_IN">TRANSFER_IN</option>
                    <option value="TRANSFER_OUT">TRANSFER_OUT</option>
                  </select>
                </label>
                <label>Ledger Book
                  <select name="ledger_book" class="input">
                    <option value="BANK">BANK</option>
                    <option value="CASH">CASH</option>
                    <option value="GRANT">GRANT</option>
                  </select>
                </label>
              </div>
              <div class="erp-form-row">
                <label>Date <span class="req">*</span> <input name="txn_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label>
                <label>Amount (Rs) <span class="req">*</span> <input name="amount" type="number" step="0.01" min="0.01" class="input" required placeholder="e.g. 2500.00"></label>
              </div>
              <div class="erp-form-row">
                <label>Category <span class="req">*</span> <input name="category" class="input" value="General" required></label>
                <label>Party / Payee <input name="party_name" class="input" placeholder="Payee or Grant Source"></label>
              </div>
              <label>Narration <input name="narration" class="input" placeholder="Purpose / Bill reference"></label>
              <button class="btn btn-primary" type="submit">Post Voucher</button>
            </form>
          `,
        });
        document.querySelector('#fin-txn-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form, { amount: (v) => (Number(v) <= 0 ? 'Amount must be greater than zero.' : '') })) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Posting Voucher…');
          try {
            await api('POST', '/api/erp/finance/transactions', Object.fromEntries(new FormData(form)));
            toast('Voucher posted', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Voucher Posted', message: 'Finance register updated' });
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelectorAll('.fin-rev-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.dataset.id;
          const vch = btn.dataset.vch;
          modal({
            title: `Reverse Voucher ${vch}`,
            icon: 'alert',
            body: `
              <form id="fin-rev-form" class="erp-form-grid" novalidate>
                <div class="erp-alert warn" role="status">Vouchers are never silently deleted. Reversing marks <strong>${esc(vch)}</strong> REVERSED and posts an audited counter-voucher.</div>
                <label>Mandatory Reason <span class="req">*</span> <textarea name="reason" class="input" rows="3" required placeholder="State exact accounting/audit reason (min 5 characters)"></textarea></label>
                <button class="btn btn-solid-danger" type="submit">Confirm Audited Reversal</button>
              </form>
            `,
          });
          document.querySelector('#fin-rev-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form, { reason: (v) => (v.length < 5 ? 'Please provide at least 5 characters explaining the reversal.' : '') })) return;
            const ok = await confirmBox(`Reverse ${vch}?`, 'This action posts an immutable reversal counter-entry in the audit trail.', 'Reverse Voucher', 'alert');
            if (!ok) return;
            const subBtn = form.querySelector('button[type="submit"]');
            ui.setBusy(subBtn, true, 'Reversing…');
            try {
              await api('POST', `/api/erp/finance/transactions/${id}/reverse`, Object.fromEntries(new FormData(form)));
              toast('Voucher reversed with audit trail', 'success');
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(subBtn, false);
            }
          });
        });
      });
    }

    await load();
  }

  // ------------------------------------------------------------------ Module J: PM POSHAN (ERP-009 Complete)
  async function renderErpPmPoshanPage(el) {
    const { api, download, toast, modal, closeModal, renderEmpty, renderPager, ui, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'office', 'pm_poshan']);
    const canApprove = can(['super_admin', 'principal']);
    const reqTab = window.PortalRouteQuery?.get('tab') || '';
    let activeTab = ['meals', 'stock', 'purchase-lists', 'funds', 'kitchen', 'menus-norms'].includes(reqTab) ? reqTab : 'meals';
    let pmPage = 1;
    let pmPageSize = 10;
    let ledgerPage = 1;
    let filterMonth = '';
    let filterFrom = '';
    let filterTo = '';

    function buildQuery() {
      const q = new URLSearchParams();
      if (filterMonth) q.set('month', filterMonth);
      if (filterFrom) q.set('date_from', filterFrom);
      if (filterTo) q.set('date_to', filterTo);
      const s = q.toString();
      return s ? `?${s}` : '';
    }

    async function load() {
      el.innerHTML = ui.skeletonCards ? `${ui.skeletonCards(6)}${ui.skeletonRows(4)}` : '<div class="skeleton" style="height:260px"></div>';
      const qs = buildQuery();
      const dash = await api('GET', `/api/erp/pm-poshan/dashboard${qs}`);
      const sm = dash.summary || {};
      const balances = dash.balances || [];
      const norms = dash.norms || [];
      const menus = dash.menus || [];
      const lists = dash.purchase_lists || [];
      const fs = dash.fund_summary || {};
      const mr = dash.monthly_report || {};
      const mealPg = ui.paginateRows(dash.meals || [], { page: pmPage, pageSize: pmPageSize });
      pmPage = mealPg.page;
      const ledPg = ui.paginateRows(dash.ledger || [], { page: ledgerPage, pageSize: 12 });
      ledgerPage = ledPg.page;

      const tabsHtml = [
        { id: 'meals', label: 'Daily Meals & Monthly Report' },
        { id: 'stock', label: `Stock & Bills (${(dash.ledger || []).length})` },
        { id: 'purchase-lists', label: `Market Purchase Lists (${lists.length})` },
        { id: 'funds', label: `Fund & Expenditure (${(fs.entries || []).length})` },
        { id: 'kitchen', label: 'Kitchen Hygiene & Period Lock' },
        { id: 'menus-norms', label: 'Approved Menus & Norms' },
      ].map((t) => `<button type="button" role="tab" aria-selected="${activeTab === t.id ? 'true' : 'false'}" class="erp-tab pm-tab-btn ${activeTab === t.id ? 'active' : ''}" data-tab="${t.id}">${esc(t.label)}</button>`).join('');

      let tabBody = '';
      if (activeTab === 'meals') {
        const mRows = mr.months || [];
        tabBody = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px">
            <div class="card">
              <h3 style="margin-top:0">Daily Meal Attendance Register</h3>
              ${mealPg.items.length ? `<div class="table-wrap"><table class="table erp-table-sticky">
                <thead><tr><th>Date</th><th>Classes / Band</th><th>Served / Present</th><th>Menu</th><th>Rice / Dal / Oil (kg)</th><th>Cooking Cost</th></tr></thead>
                <tbody>
                  ${mealPg.items.map((m) => `<tr>
                    <td><code>${esc(m.meal_date)}</code></td>
                    <td><div>${esc(m.classes_served)}</div><span class="muted" style="font-size:.75rem">${esc(m.grade_band || 'UPPER_PRIMARY')}</span></td>
                    <td><strong>${m.meals_served}</strong> <span class="muted">/ ${m.enrolled_present}</span> ${m.attendance_verified ? '<span class="badge green">Att. Verified</span>' : ''}</td>
                    <td>${esc(m.menu_items)}</td>
                    <td>${m.rice_consumed_kg} / ${m.dal_consumed_kg} / ${m.oil_consumed_kg}</td>
                    <td>Rs ${(Number(m.veg_cost || 0) + Number(m.other_cost || 0)).toFixed(2)}</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : renderEmpty({ icon: 'coffee', title: 'No daily meals logged yet', text: 'Log daily meal attendance to calculate stock consumption automatically.' })}
              ${renderPager({ page: mealPg.page, totalPages: mealPg.totalPages, totalItems: mealPg.totalItems, pageSize: pmPageSize, idPrefix: 'pm-pg' })}
            </div>

            <div class="card">
              <div class="erp-toolbar">
                <h3 style="margin:0">Monthly PM POSHAN Summary</h3>
                <button class="btn btn-sm" id="pm-pdf-inline">${ic('download')} PDF Return</button>
              </div>
              ${mRows.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Month</th><th>Days</th><th>Meals</th><th>Avg/Day</th><th>Rice/Dal/Oil (kg)</th><th>Cook + Purch (Rs)</th></tr></thead>
                <tbody>
                  ${mRows.map((x) => `<tr>
                    <td><code>${esc(x.month)}</code></td>
                    <td>${x.meal_days}</td>
                    <td><strong>${x.total_meals}</strong></td>
                    <td>${x.avg_meals_per_day}</td>
                    <td>${x.total_rice_kg} / ${x.total_dal_kg} / ${x.total_oil_kg}</td>
                    <td>${Number(x.total_cooking_cost || 0).toFixed(0)} + ${Number(x.purchase_expenditure || 0).toFixed(0)}</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No monthly rows yet', text: 'Monthly summaries populate automatically as daily meals are logged.' })}
            </div>
          </div>
        `;
      } else if (activeTab === 'stock') {
        tabBody = `
          <div class="card" style="margin-bottom:14px">
            <h3 style="margin-top:0">Live Ingredient Stock Balances</h3>
            <div class="table-wrap"><table class="table">
              <thead><tr><th>Ingredient</th><th>Unit</th><th>Total In</th><th>Issued</th><th>Consumed</th><th>Closing Balance</th><th>Reorder Level</th><th>Purchase Cost</th><th>Status</th></tr></thead>
              <tbody>
                ${balances.map((b) => `<tr>
                  <td><strong>${esc(b.item_name)}</strong></td>
                  <td>${esc(b.unit)}</td>
                  <td>${Number(b.total_in).toFixed(3)}</td>
                  <td>${Number(b.total_issued || 0).toFixed(3)}</td>
                  <td>${Number(b.total_consumed || 0).toFixed(3)}</td>
                  <td><strong>${Number(b.closing_balance).toFixed(3)}</strong></td>
                  <td>${Number(b.reorder_level).toFixed(2)}</td>
                  <td>Rs ${Number(b.purchase_cost || 0).toFixed(2)}</td>
                  <td><span class="badge ${b.low_stock ? 'amber' : 'green'}">${b.low_stock ? 'LOW STOCK' : 'OK'}</span></td>
                </tr>`).join('')}
              </tbody>
            </table></div>
          </div>

          <div class="card">
            <div class="erp-toolbar">
              <h3 style="margin:0">Stock Ledger (Receipts, Issues, Consumption &amp; Supporting Bills)</h3>
              ${canWrite ? `<div style="display:flex;gap:8px;flex-wrap:wrap">
                <button class="btn btn-sm" id="pm-issue-inline">${ic('edit')} Issue Stock</button>
                <button class="btn btn-primary btn-sm" id="pm-purch-inline">${ic('plus')} Stock Receipt / Purchase</button>
              </div>` : ''}
            </div>
            ${ledPg.items.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Date</th><th>Type</th><th>Item</th><th>Qty In</th><th>Qty Out</th><th>Total Cost</th><th>Vendor / Bill Ref</th><th>Bills</th></tr></thead>
              <tbody>
                ${ledPg.items.map((l) => `<tr>
                  <td><code>${esc(l.entry_date)}</code></td>
                  <td><span class="badge ${l.entry_type === 'PURCHASE' || l.entry_type === 'OPENING' ? 'green' : l.entry_type === 'ISSUE' ? 'amber' : ''}">${esc(l.entry_type)}</span></td>
                  <td><strong>${esc(l.item_name)}</strong> <span class="muted">(${esc(l.unit)})</span></td>
                  <td>${Number(l.qty_in || 0).toFixed(3)}</td>
                  <td>${Number(l.qty_out || 0).toFixed(3)}</td>
                  <td>${l.total_cost ? `Rs ${Number(l.total_cost).toFixed(2)}` : '—'}</td>
                  <td><div>${esc(l.vendor_name || l.vendor_or_ref || '—')}</div>${l.bill_no ? `<span class="muted" style="font-size:.75rem">Bill: ${esc(l.bill_no)} ${esc(l.bill_date || '')}</span>` : ''}</td>
                  <td><button class="btn btn-sm pm-bill-btn" data-ledger-id="${l.id}" data-label="${esc(l.item_name)} (${esc(l.entry_date)})">Bills (${l.bill_count || 0})</button></td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No stock movements yet', text: 'Record opening stock, purchases, kitchen issues, or daily meals.' })}
            ${renderPager({ page: ledPg.page, totalPages: ledPg.totalPages, totalItems: ledPg.totalItems, idPrefix: 'pm-led-pg' })}
          </div>
        `;
      } else if (activeTab === 'purchase-lists') {
        tabBody = `
          <div class="card" style="margin-bottom:14px">
            <div class="erp-toolbar">
              <div>
                <h3 style="margin:0">Norm Calculator &amp; Market Purchase Planner</h3>
                <p class="muted" style="margin:4px 0 0">Compute ingredient requirements from active PM POSHAN norms and generate verified market purchase lists against live stock.</p>
              </div>
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="pm-gen-plist-btn">${ic('plus')} Generate Market Purchase List</button>` : ''}
            </div>
            <form id="pm-calc-form" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin-top:8px">
              <label style="font-size:.82rem">Expected Students <input name="meals_served" type="number" min="1" value="150" class="input" style="width:110px"></label>
              <label style="font-size:.82rem">Meal Days <input name="meal_days" type="number" min="1" value="5" class="input" style="width:90px"></label>
              <label style="font-size:.82rem">Grade Band
                <select name="grade_band" class="input" style="width:170px">
                  <option value="UPPER_PRIMARY">Upper Primary (VI-VIII)</option>
                  <option value="PRIMARY">Primary (I-V)</option>
                  <option value="SECONDARY">Secondary</option>
                </select>
              </label>
              <button class="btn btn-sm" type="submit">Calculate Requirements</button>
            </form>
            <div id="pm-calc-result" style="margin-top:10px"></div>
          </div>

          <div class="card">
            <h3 style="margin-top:0">Saved Market Purchase Lists</h3>
            ${lists.length ? lists.map((pl) => `
              <div class="card" style="margin-bottom:10px;border:1px solid var(--line)">
                <div class="erp-toolbar">
                  <div>
                    <strong>${esc(pl.title)}</strong>
                    <div class="muted" style="font-size:.78rem">${esc(pl.list_date)} · ${pl.meal_days_planned} days · ${pl.expected_students} students (${esc(pl.grade_band)}) ${pl.verified_by ? `· Verified by ${esc(pl.verified_by)}` : ''}</div>
                  </div>
                  <div style="display:flex;gap:8px;align-items:center">
                    <span class="badge ${pl.status === 'PURCHASED' ? 'green' : pl.status === 'VERIFIED' ? 'blue' : 'amber'}">${esc(pl.status)}</span>
                    ${canWrite && pl.status === 'DRAFT' ? `<button class="btn btn-sm btn-primary pm-verify-plist" data-id="${pl.id}">Verify List</button>` : ''}
                  </div>
                </div>
                <div class="table-wrap"><table class="table">
                  <thead><tr><th>Ingredient</th><th>Required</th><th>In Stock</th><th>Shortfall</th><th>Preferred Vendor</th><th>Status</th>${canWrite ? '<th>Action</th>' : ''}</tr></thead>
                  <tbody>
                    ${(pl.items || []).map((it) => `<tr>
                      <td><strong>${esc(it.item_name)}</strong> (${esc(it.unit)})</td>
                      <td>${Number(it.required_qty).toFixed(3)}</td>
                      <td>${Number(it.current_stock).toFixed(3)}</td>
                      <td><strong>${Number(it.shortfall_qty).toFixed(3)}</strong></td>
                      <td>${esc(it.preferred_vendor || '—')}</td>
                      <td><span class="badge ${it.status === 'PURCHASED' ? 'green' : 'amber'}">${esc(it.status)}</span></td>
                      ${canWrite ? `<td>${it.status === 'PENDING' ? `<button class="btn btn-sm pm-recv-item" data-item-id="${it.id}" data-name="${esc(it.item_name)}" data-qty="${it.shortfall_qty > 0 ? it.shortfall_qty : it.required_qty}" data-cost="${it.est_unit_cost || 0}" data-vendor="${esc(it.preferred_vendor || '')}">Receive Purchase</button>` : 'Posted'}</td>` : ''}
                    </tr>`).join('')}
                  </tbody>
                </table></div>
              </div>
            `).join('') : renderEmpty({ icon: 'clipboard', title: 'No market purchase lists yet', text: 'Generate a purchase list from configured norms to inspect shortfall and verify procurement.' })}
          </div>
        `;
      } else if (activeTab === 'funds') {
        const linked = fs.linked_finance_funds || [];
        tabBody = `
          ${kpiGrid([
            { label: 'Grants Received', val: `Rs ${Number(fs.total_grants_in || 0).toFixed(2)}`, color: '#16A34A' },
            { label: 'Total Expenditure Out', val: `Rs ${Number(fs.total_expenditure_out || 0).toFixed(2)}`, color: '#DC2626' },
            { label: 'Cooking Cost Logged', val: `Rs ${Number(fs.cooking_cost_logged || 0).toFixed(2)}` },
            { label: 'CCH Honorarium', val: `Rs ${Number(fs.cch_honorarium_logged || 0).toFixed(2)}` },
            { label: 'Daily Veg/Fuel Cost', val: `Rs ${Number(fs.daily_meal_veg_other_cost || 0).toFixed(2)}` },
          ])}
          ${linked.length ? `<div class="card" style="margin-bottom:14px">
            <h3 style="margin-top:0">Linked Accounts PM POSHAN Funds</h3>
            <div class="table-wrap"><table class="table">
              <thead><tr><th>Code</th><th>Fund Name</th><th>Opening</th><th>Receipts</th><th>Payments</th><th>Closing Balance</th></tr></thead>
              <tbody>
                ${linked.map((lf) => `<tr><td><code>${esc(lf.fund_code)}</code></td><td>${esc(lf.fund_name)}</td><td>Rs ${Number(lf.opening_balance).toFixed(2)}</td><td>Rs ${Number(lf.receipts).toFixed(2)}</td><td>Rs ${Number(lf.payments).toFixed(2)}</td><td><strong>Rs ${Number(lf.closing_balance).toFixed(2)}</strong></td></tr>`).join('')}
              </tbody>
            </table></div>
          </div>` : ''}
          <div class="card">
            <div class="erp-toolbar">
              <h3 style="margin:0">PM POSHAN Fund &amp; Expenditure Ledger</h3>
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="pm-fund-btn">${ic('plus')} Record Grant / Expenditure</button>` : ''}
            </div>
            ${(fs.entries || []).length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Date</th><th>Voucher No</th><th>Dir</th><th>Head</th><th>Amount</th><th>Party / Vendor</th><th>Bill No</th><th>Remarks</th></tr></thead>
              <tbody>
                ${(fs.entries || []).map((fe) => `<tr>
                  <td><code>${esc(fe.entry_date)}</code></td>
                  <td><code>${esc(fe.voucher_no)}</code></td>
                  <td><span class="badge ${fe.entry_direction === 'IN' ? 'green' : 'amber'}">${esc(fe.entry_direction)}</span></td>
                  <td>${esc(fe.fund_head)}</td>
                  <td><strong>Rs ${Number(fe.amount || 0).toFixed(2)}</strong></td>
                  <td>${esc(fe.party_vendor || '—')}</td>
                  <td>${esc(fe.bill_no || '—')}</td>
                  <td>${esc(fe.remarks || '')}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No PM POSHAN fund vouchers yet', text: 'Record PM POSHAN grant receipts, cooking cost vouchers, and CCH honorarium payments.' })}
          </div>
        `;
      } else if (activeTab === 'kitchen') {
        const kRes = await api('GET', '/api/erp/pm-poshan/kitchen').catch(() => ({ items: [], locks: [] }));
        const kLogs = kRes.items || [];
        const locks = kRes.locks || [];
        const curMonth = filterMonth || new Date().toISOString().slice(0, 7);
        const curLock = locks.find((x) => x.month_key === curMonth) || { month_key: curMonth, status: 'DRAFT', is_locked: 0 };
        tabBody = `
          <div class="grid g-2">
            <div class="card" style="margin:0">
              <div class="erp-toolbar">
                <h3 style="margin:0">Kitchen Hygiene, Tasting &amp; CCH Register (${kLogs.length})</h3>
                ${canWrite ? `<button class="btn btn-primary btn-sm" id="pm-kit-new-btn">${ic('plus')} Log Hygiene Check</button>` : ''}
              </div>
              ${kLogs.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Date</th><th>Hygiene &amp; Water</th><th>Tasted By / CCH</th><th>Incident &amp; Corrective Action</th><th>Status</th></tr></thead>
                <tbody>
                  ${kLogs.map((k) => `<tr>
                    <td><code>${esc(k.log_date)}</code></td>
                    <td>Clean: ${k.kitchen_clean ? '✓' : '✕'} · Utensils: ${k.utensils_sanitized ? '✓' : '✕'} · Water: ${k.drinking_water_ok ? '✓' : '✕'}</td>
                    <td><strong>${esc(k.meal_tasted_by || '—')}</strong><div class="muted" style="font-size:.75rem">CCH Present: ${k.cch_present_count || 0}${k.cch_names ? ` (${esc(k.cch_names)})` : ''}</div></td>
                    <td>${k.incident_notes ? `<div>${esc(k.incident_notes)}</div>` : '<span class="muted">Normal</span>'}${k.corrective_action ? `<div class="muted" style="font-size:.75rem">Fix: ${esc(k.corrective_action)}</div>` : ''}</td>
                    <td><span class="badge ${k.status === 'CLOSED' ? 'green' : 'amber'}">${esc(k.status)}</span></td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : renderEmpty({ icon: 'check', title: 'No kitchen inspections logged yet', text: 'Log daily kitchen sanitation, meal tasting, and Cook-Cum-Helper attendance.' })}
            </div>
            <div class="card" style="margin:0">
              <h3 style="margin-top:0">Monthly Return Approval &amp; Period Lock</h3>
              <p class="muted" style="font-size:.85rem">Active / Selected Month: <code>${esc(curMonth)}</code> · Status: <span class="badge ${curLock.status === 'APPROVED' ? 'green' : 'amber'}">${esc(curLock.status)}${curLock.is_locked ? ' · LOCKED' : ''}</span></p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 14px">
                ${canWrite && !curLock.is_locked && curLock.status !== 'SUBMITTED' ? `<button class="btn btn-primary btn-sm pm-lock-act" data-act="SUBMIT" data-m="${esc(curMonth)}">Submit Monthly Return</button>` : ''}
                ${canApprove && curLock.status !== 'APPROVED' ? `<button class="btn btn-primary btn-sm pm-lock-act" data-act="APPROVE" data-m="${esc(curMonth)}">${ic('shield')} Approve &amp; Lock Month</button><button class="btn btn-sm pm-lock-act" data-act="RETURN" data-m="${esc(curMonth)}">Return for Correction</button>` : ''}
                ${canApprove && curLock.is_locked ? `<button class="btn btn-sm pm-lock-act" data-act="UNLOCK" data-m="${esc(curMonth)}">Authorised Unlock</button>` : ''}
              </div>
              ${locks.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Month</th><th>Status</th><th>Submitted / Approved</th><th>Remarks</th></tr></thead>
                <tbody>
                  ${locks.map((l) => `<tr>
                    <td><code>${esc(l.month_key)}</code></td>
                    <td><span class="badge ${l.is_locked ? 'green' : 'amber'}">${esc(l.status)}${l.is_locked ? ' (Locked)' : ''}</span></td>
                    <td><small>${l.submitted_by ? `Sub: ${esc(l.submitted_by)}` : ''}${l.approved_by ? ` · App: ${esc(l.approved_by)}` : ''}</small></td>
                    <td><small>${esc(l.remarks || '—')}</small></td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : '<p class="muted">No monthly return submissions recorded yet.</p>'}
            </div>
          </div>
        `;
      } else {
        tabBody = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px">
            <div class="card">
              <div class="erp-toolbar">
                <h3 style="margin:0">Approved Weekly Menus</h3>
                ${canWrite ? `<button class="btn btn-primary btn-sm" id="pm-menu-btn">${ic('plus')} Add / Edit Menu</button>` : ''}
              </div>
              <div class="table-wrap"><table class="table">
                <thead><tr><th>Day</th><th>Code</th><th>Menu Title &amp; Items</th><th>Band</th><th>Kcal / Protein</th></tr></thead>
                <tbody>
                  ${menus.map((mn) => `<tr>
                    <td><span class="badge">${esc(mn.day_of_week)}</span></td>
                    <td><code>${esc(mn.menu_code)}</code></td>
                    <td><strong>${esc(mn.menu_name)}</strong><div class="muted" style="font-size:.78rem">${esc(mn.menu_items)}</div></td>
                    <td>${esc(mn.grade_band)}</td>
                    <td>${mn.calories_kcal} kcal / ${mn.protein_g} g</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>
            </div>

            <div class="card">
              <div class="erp-toolbar">
                <h3 style="margin:0">Configured Consumption Norms</h3>
                ${canWrite ? `<button class="btn btn-sm" id="pm-norm-btn">${ic('edit')} Edit / Add Norm</button>` : ''}
              </div>
              <div class="table-wrap"><table class="table">
                <thead><tr><th>Item</th><th>Primary (g)</th><th>Upper Prim (g)</th><th>Secondary (g)</th><th>Reorder</th></tr></thead>
                <tbody>
                  ${norms.map((n) => `<tr>
                    <td><strong>${esc(n.item_name)}</strong> (${esc(n.unit)})</td>
                    <td>${n.primary_per_student_g}</td>
                    <td>${n.upper_primary_per_student_g}</td>
                    <td>${n.secondary_per_student_g}</td>
                    <td>${n.reorder_level}</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>
            </div>
          </div>
        `;
      }

      el.innerHTML = `
        <div class="dash-hero" style="margin-bottom:14px">
          <div>
            <div class="dh-kicker">Fuleswari Girls’ HS School · ERP-009 Nutrition &amp; Stock</div>
            <h2>${ic('meal')} PM POSHAN Mid-Day Meal &amp; Stock</h2>
            <p>Attendance-verified daily meals, approved weekly menus, norm calculator, market purchase lists, bills vault &amp; fund tracking.</p>
            <div class="dh-actions" style="margin-top:12px">
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="pm-meal-btn">${ic('plus')} Log Daily Meal</button>
              <button class="btn btn-ghost btn-sm" id="pm-purchase-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('plus')} Stock Receipt</button>
              <button class="btn btn-ghost btn-sm" id="pm-issue-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('edit')} Issue Stock</button>` : ''}
              <button class="btn btn-ghost btn-sm" id="pm-pdf-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('download')} Monthly Return (.pdf)</button>
              <button class="btn btn-ghost btn-sm" id="pm-export-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('download')} Export Register (.xlsx)</button>
            </div>
          </div>
          <div id="pm-hero-owl" class="dh-owl-wrap"></div>
        </div>

        <div class="card" style="margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between">
            <div class="erp-tabs" role="tablist" aria-label="PM POSHAN sections">${tabsHtml}</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <input id="pm-f-month" type="month" class="input" value="${esc(filterMonth)}" aria-label="Filter month" style="width:140px">
              <input id="pm-f-from" type="date" class="input" value="${esc(filterFrom)}" aria-label="Filter from date" style="width:135px">
              <input id="pm-f-to" type="date" class="input" value="${esc(filterTo)}" aria-label="Filter to date" style="width:135px">
              <button class="btn btn-sm" id="pm-f-apply">Apply</button>
              <button class="btn btn-sm" id="pm-f-reset">Reset</button>
            </div>
          </div>
        </div>

        ${kpiGrid([
          { label: 'Meal Days Logged', val: String(sm.meal_days || 0) },
          { label: 'Total Meals Served', val: String(sm.total_meals || 0), color: '#16A34A' },
          { label: 'Rice Consumed', val: `${Number(sm.total_rice_kg || 0).toFixed(2)} kg` },
          { label: 'Dal / Oil Consumed', val: `${Number(sm.total_dal_kg || 0).toFixed(2)} / ${Number(sm.total_oil_kg || 0).toFixed(2)} kg` },
          { label: 'Low-Stock Alerts', val: String(sm.low_stock_items || 0), color: (sm.low_stock_items || 0) > 0 ? '#DC2626' : '#16A34A' },
          { label: 'PM POSHAN Fund Bal', val: `Rs ${Number(sm.fund_balance || 0).toFixed(0)}`, color: Number(sm.fund_balance || 0) < 0 ? '#DC2626' : '#1E3A8A' },
        ])}

        ${tabBody}
      `;
      if (window.SmartOwl) {
        window.SmartOwl.mount(el.querySelector('#pm-hero-owl'), {
          size: 'sm', theme: 'dark', variant: 'office', state: 'welcome',
          heading: 'PM POSHAN Assistant', message: `${sm.total_meals || 0} meals served · ${sm.low_stock_items || 0} low stock alert(s).`,
          durationMs: 2400, thenState: 'idle', thenMessage: 'Norms & stock ledger active.',
        });
      }

      el.querySelectorAll('.pm-tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          activeTab = btn.dataset.tab;
          load();
        });
      });

      el.querySelector('#pm-f-apply')?.addEventListener('click', () => {
        filterMonth = el.querySelector('#pm-f-month')?.value || '';
        filterFrom = el.querySelector('#pm-f-from')?.value || '';
        filterTo = el.querySelector('#pm-f-to')?.value || '';
        pmPage = 1;
        ledgerPage = 1;
        load();
      });
      el.querySelector('#pm-f-reset')?.addEventListener('click', () => {
        filterMonth = '';
        filterFrom = '';
        filterTo = '';
        pmPage = 1;
        ledgerPage = 1;
        load();
      });

      ui.wirePager(el, 'pm-pg', { page: mealPg.page, totalPages: mealPg.totalPages, onPage: (np) => { pmPage = np; load(); }, onPageSize: (ns) => { pmPageSize = ns; pmPage = 1; load(); } });
      ui.wirePager(el, 'pm-led-pg', { page: ledPg.page, totalPages: ledPg.totalPages, onPage: (np) => { ledgerPage = np; load(); } });

      const dlPdf = () => {
        const m = filterMonth || mr.selected_month || '';
        download(`/api/erp/pm-poshan/report/pdf${m ? `?month=${encodeURIComponent(m)}` : ''}`, `PM_POSHAN_Monthly_Return_${m || 'current'}.pdf`);
      };
      el.querySelector('#pm-export-btn')?.addEventListener('click', () => download(`/api/erp/pm-poshan/export${qs}`, 'PM_POSHAN_Register.xlsx'));
      el.querySelector('#pm-kit-new-btn')?.addEventListener('click', () => {
        modal({
          title: 'Log Kitchen Hygiene & CCH Check',
          body: `<form id="pm-kit-form" class="erp-form-grid" novalidate>
            <div class="erp-form-row"><label>Date <input name="log_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label><label>Meal Tasted By <input name="meal_tasted_by" class="input" placeholder="Teacher / SMC Member" required></label></div>
            <div class="erp-form-row"><label>CCH Present Count <input name="cch_present_count" type="number" min="0" value="2" class="input"></label><label>Cook-Cum-Helper Names <input name="cch_names" class="input"></label></div>
            <div style="display:flex;gap:14px;flex-wrap:wrap">
              <label><input type="checkbox" name="kitchen_clean" checked> Kitchen Clean</label>
              <label><input type="checkbox" name="utensils_sanitized" checked> Utensils Sanitised</label>
              <label><input type="checkbox" name="drinking_water_ok" checked> Drinking Water Safe</label>
            </div>
            <label>Incident / Hygiene Note (optional) <input name="incident_notes" class="input"></label>
            <label>Corrective Action Taken <input name="corrective_action" class="input"></label>
            <button class="btn btn-primary" type="submit">Save Inspection</button>
          </form>`,
        });
        document.querySelector('#pm-kit-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const f = ev.target;
          if (!ui.validateFormInline(f)) return;
          const payload = Object.fromEntries(new FormData(f));
          payload.kitchen_clean = f.kitchen_clean.checked ? 1 : 0;
          payload.utensils_sanitized = f.utensils_sanitized.checked ? 1 : 0;
          payload.drinking_water_ok = f.drinking_water_ok.checked ? 1 : 0;
          try {
            await api('POST', '/api/erp/pm-poshan/kitchen', payload);
            toast('Kitchen hygiene check recorded.', 'success');
            closeModal();
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });
      el.querySelectorAll('.pm-lock-act').forEach((b) => {
        b.addEventListener('click', async () => {
          const act = b.dataset.act;
          const m = b.dataset.m;
          if (act === 'RETURN' || act === 'UNLOCK') {
            modal({
              title: `${act === 'UNLOCK' ? 'Authorised Period Unlock' : 'Return Monthly Return'} — ${m}`,
              body: `<form id="pm-lock-rmk-form" class="erp-form-grid" novalidate><label>Reason / Remarks <span class="req">*</span><input name="remarks" class="input" required placeholder="Mandatory audit reason…"></label><button class="btn btn-primary" type="submit">Confirm ${esc(act)}</button></form>`,
            });
            document.querySelector('#pm-lock-rmk-form')?.addEventListener('submit', async (ev) => {
              ev.preventDefault();
              const f = ev.target;
              if (!ui.validateFormInline(f)) return;
              try {
                await api('POST', '/api/erp/pm-poshan/month-lock', { month_key: m, action: act, remarks: f.remarks.value.trim() });
                toast(`Month ${m} updated (${act}).`, 'success');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });
            return;
          }
          try {
            await api('POST', '/api/erp/pm-poshan/month-lock', { month_key: m, action: act, remarks: `${act} via portal` });
            toast(`Month ${m} ${act.toLowerCase()} confirmed.`, 'success');
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });
      el.querySelector('#pm-pdf-btn')?.addEventListener('click', dlPdf);
      el.querySelector('#pm-pdf-inline')?.addEventListener('click', dlPdf);

      function openPurchaseModal(prefill = {}) {
        modal({
          title: 'Record PM POSHAN Stock Purchase / Opening',
          body: `
            <form id="pm-purch-form" class="erp-form-grid" novalidate>
              <label>Ingredient
                <select name="item_name" class="input">
                  ${norms.map((n) => `<option value="${esc(n.item_name)}" ${prefill.item_name === n.item_name ? 'selected' : ''}>${esc(n.item_name)} (${esc(n.unit)})</option>`).join('')}
                </select>
              </label>
              <div class="erp-form-row">
                <label>Entry Type
                  <select name="entry_type" class="input">
                    <option value="PURCHASE">PURCHASE</option>
                    <option value="OPENING">OPENING</option>
                    <option value="ADJUSTMENT">ADJUSTMENT</option>
                  </select>
                </label>
                <label>Entry Date <span class="req">*</span> <input name="entry_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label>
              </div>
              <div class="erp-form-row">
                <label>Quantity <span class="req">*</span> <input name="quantity" type="number" step="0.001" min="0.001" value="${esc(String(prefill.quantity || ''))}" class="input" required placeholder="e.g. 50"></label>
                <label>Unit Cost (Rs) <input name="unit_cost" type="number" step="0.01" min="0" value="${esc(String(prefill.unit_cost ?? 0))}" class="input"></label>
              </div>
              <div class="erp-form-row">
                <label>Vendor / Supplier Name <input name="vendor_name" value="${esc(prefill.vendor_name || '')}" class="input" placeholder="e.g. FCI Depot / Local Store"></label>
                <label>Bill / Challan No. <input name="bill_no" class="input" placeholder="e.g. INV-2026-014"></label>
                <label>Bill Date <input name="bill_date" type="date" class="input"></label>
              </div>
              <label>Remarks <input name="remarks" class="input" placeholder="Optional quality/delivery note"></label>
              <button class="btn btn-primary" type="submit">Add to Stock Ledger</button>
            </form>
          `,
        });
        document.querySelector('#pm-purch-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form, { quantity: (v) => (Number(v) <= 0 ? 'Quantity must be positive.' : '') })) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Adding Stock…');
          try {
            await api('POST', '/api/erp/pm-poshan/purchases', Object.fromEntries(new FormData(form)));
            toast('Stock receipt recorded', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      }

      function openIssueModal() {
        modal({
          title: 'Issue PM POSHAN Stock to Kitchen',
          body: `
            <form id="pm-issue-form" class="erp-form-grid" novalidate>
              <label>Ingredient
                <select name="item_name" class="input">
                  ${norms.map((n) => `<option value="${esc(n.item_name)}">${esc(n.item_name)} (${esc(n.unit)})</option>`).join('')}
                </select>
              </label>
              <div class="erp-form-row">
                <label>Issue Date <span class="req">*</span> <input name="entry_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label>
                <label>Quantity Issued <span class="req">*</span> <input name="quantity" type="number" step="0.001" min="0.001" class="input" required placeholder="e.g. 25"></label>
              </div>
              <label>Issued To <input name="issued_to" class="input" value="Mid-Day Meal Kitchen" required></label>
              <label>Remarks <input name="remarks" class="input" placeholder="Weekly kitchen indent / dispatch note"></label>
              <button class="btn btn-primary" type="submit">Record Stock Issue</button>
            </form>
          `,
        });
        document.querySelector('#pm-issue-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form, { quantity: (v) => (Number(v) <= 0 ? 'Quantity must be positive.' : '') })) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Recording Issue…');
          try {
            await api('POST', '/api/erp/pm-poshan/issues', Object.fromEntries(new FormData(form)));
            toast('Stock issue recorded', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      }

      el.querySelector('#pm-purchase-btn')?.addEventListener('click', () => openPurchaseModal());
      el.querySelector('#pm-purch-inline')?.addEventListener('click', () => openPurchaseModal());
      el.querySelector('#pm-issue-btn')?.addEventListener('click', () => openIssueModal());
      el.querySelector('#pm-issue-inline')?.addEventListener('click', () => openIssueModal());

      el.querySelectorAll('.pm-bill-btn').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const lid = btn.dataset.ledgerId;
          const label = btn.dataset.label;
          try {
            const res = await api('GET', `/api/erp/pm-poshan/ledger/${lid}/bills`);
            const items = res.items || [];
            modal({
              title: `Supporting Bills — ${esc(label)}`,
              body: `
                <div style="display:grid;gap:12px">
                  ${items.length ? `<div class="table-wrap"><table class="table">
                    <thead><tr><th>File</th><th>Type</th><th>Size</th><th>Action</th></tr></thead>
                    <tbody>
                      ${items.map((a) => `<tr>
                        <td><strong>${esc(a.original_name)}</strong><div class="muted" style="font-size:.75rem">${esc(a.created_at || '')}</div></td>
                        <td><code>${esc(a.mime_type)}</code></td>
                        <td>${Math.max(1, Math.round((a.size_bytes || 0) / 1024))} KB</td>
                        <td><button class="btn btn-sm pm-bill-dl" data-doc-id="${a.id}" data-fname="${esc(a.original_name)}">Download</button></td>
                      </tr>`).join('')}
                    </tbody>
                  </table></div>` : '<div class="muted">No supporting bills uploaded for this ledger entry yet.</div>'}
                  ${canWrite ? `<form id="pm-bill-form" class="erp-form-grid" style="border-top:1px solid var(--line);padding-top:10px" novalidate>
                    <label>Upload Vendor Bill / Cash Memo (PDF, Image, XLSX — max 5 MB)
                      <input id="pm-bill-file" type="file" class="input" accept=".pdf,.png,.jpg,.jpeg,.xlsx,.csv,.txt,.docx" required>
                    </label>
                    <button class="btn btn-primary btn-sm" type="submit">Upload Supporting Bill</button>
                  </form>` : ''}
                </div>
              `,
            });
            document.querySelectorAll('.pm-bill-dl').forEach((dlBtn) => {
              dlBtn.addEventListener('click', () => download(`/api/erp/pm-poshan/bills/${dlBtn.dataset.docId}`, dlBtn.dataset.fname || 'bill'));
            });
            document.querySelector('#pm-bill-form')?.addEventListener('submit', async (ev) => {
              ev.preventDefault();
              const f = document.querySelector('#pm-bill-file')?.files?.[0];
              if (!f) { toast('Please select a bill file first.', 'warn'); return; }
              const subBtn = ev.target.querySelector('button[type="submit"]');
              ui.setBusy(subBtn, true, 'Uploading…');
              const reader = new FileReader();
              reader.onload = async () => {
                try {
                  await api('POST', `/api/erp/pm-poshan/ledger/${lid}/bills`, {
                    filename: f.name,
                    content_base64: String(reader.result || ''),
                  });
                  toast(`Uploaded supporting bill ${f.name}`, 'success');
                  closeModal();
                  await load();
                } catch (err) {
                  toast(err.message, 'error');
                  ui.setBusy(subBtn, false);
                }
              };
              reader.readAsDataURL(f);
            });
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelector('#pm-meal-btn')?.addEventListener('click', () => {
        const todayIso = new Date().toISOString().slice(0, 10);
        modal({
          title: 'Log PM POSHAN Daily Meal & Attendance (ERP-009)',
          body: `
            <form id="pm-meal-form" class="erp-form-grid" novalidate>
              <div class="erp-form-row">
                <label>Meal Date <span class="req">*</span> <input name="meal_date" type="date" value="${todayIso}" class="input" required></label>
                <label>Grade Band
                  <select name="grade_band" class="input">
                    <option value="UPPER_PRIMARY">Upper Primary (VI-VIII)</option>
                    <option value="PRIMARY">Primary (I-V)</option>
                    <option value="SECONDARY">Secondary</option>
                  </select>
                </label>
                <label>Classes Served <input name="classes_served" class="input" value="Class VI - VIII"></label>
              </div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <button type="button" class="btn btn-sm" id="pm-sync-att-btn">Sync Eligible Attendance</button>
                <span id="pm-att-status" class="muted" style="font-size:.8rem">Click to load eligible students from daily attendance.</span>
              </div>
              <input type="hidden" name="eligible_from_attendance" value="">
              <input type="hidden" name="menu_id" value="">
              <div class="erp-form-row">
                <label>Enrolled Present <span class="req">*</span> <input name="enrolled_present" type="number" min="0" value="120" class="input" required></label>
                <label>Meals Served <span class="req">*</span> <input name="meals_served" type="number" min="0" value="118" class="input" required></label>
                <label>Cook-Cum-Helpers <input name="cook_cum_helpers_present" type="number" min="0" value="2" class="input"></label>
              </div>
              <label>Approved Weekly Menu
                <select id="pm-menu-select" class="input">
                  <option value="">-- Custom / Manual Menu Entry --</option>
                  ${menus.map((mn) => `<option value="${mn.id}">${esc(mn.day_of_week)}: ${esc(mn.menu_name)}</option>`).join('')}
                </select>
              </label>
              <label>Menu Items Served <span class="req">*</span> <input name="menu_items" class="input" value="Rice, Dal, Mix Veg &amp; Egg/Soyabean" required></label>
              <div class="erp-form-row">
                <label>Veg Cost (Rs) <input name="veg_cost" type="number" step="0.01" min="0" value="0" class="input"></label>
                <label>Other / Fuel Cost (Rs) <input name="other_cost" type="number" step="0.01" min="0" value="0" class="input"></label>
              </div>
              <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="attendance_verified" value="1"> Eligible student attendance verified against daily roll</label>
              <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="deduct_aux_stock" value="1"> Also deduct Vegetables &amp; Salt/Fuel from stock ledger</label>
              <div id="pm-meal-calc-preview" class="muted" style="font-size:.82rem;background:var(--bg);padding:8px;border-radius:8px"></div>
              <button class="btn btn-primary" type="submit">Save Meal &amp; Deduct Stock</button>
            </form>
          `,
        });

        const formEl = document.querySelector('#pm-meal-form');
        function updatePreview() {
          if (!formEl) return;
          const cnt = Math.max(0, Number(formEl.meals_served.value || 0));
          const band = formEl.grade_band.value || 'UPPER_PRIMARY';
          const col = band === 'PRIMARY' ? 'primary_per_student_g' : band === 'SECONDARY' ? 'secondary_per_student_g' : 'upper_primary_per_student_g';
          const parts = norms.map((n) => {
            const g = Number(n[col] || 0);
            const div = n.unit === 'unit' ? 100 : n.unit === 'g' ? 1 : 1000;
            return `${esc(n.item_name)}: <strong>${((g * cnt) / div).toFixed(2)} ${esc(n.unit)}</strong>`;
          });
          const prevEl = document.querySelector('#pm-meal-calc-preview');
          if (prevEl) prevEl.innerHTML = `Norm Estimate (${cnt} meals · ${esc(band)}): ${parts.join(' · ')}`;
        }
        updatePreview();
        formEl?.meals_served?.addEventListener('input', updatePreview);
        formEl?.grade_band?.addEventListener('change', updatePreview);

        document.querySelector('#pm-menu-select')?.addEventListener('change', (ev) => {
          const mid = Number(ev.target.value || 0);
          const mn = menus.find((x) => x.id === mid);
          if (mn && formEl) {
            formEl.menu_id.value = String(mn.id);
            formEl.menu_items.value = mn.menu_items;
            formEl.grade_band.value = mn.grade_band;
            updatePreview();
          } else if (formEl) {
            formEl.menu_id.value = '';
          }
        });

        document.querySelector('#pm-sync-att-btn')?.addEventListener('click', async () => {
          if (!formEl) return;
          const d = formEl.meal_date.value || todayIso;
          const band = formEl.grade_band.value || 'UPPER_PRIMARY';
          try {
            const res = await api('GET', `/api/erp/pm-poshan/eligible-attendance?meal_date=${encodeURIComponent(d)}&grade_band=${encodeURIComponent(band)}`);
            formEl.enrolled_present.value = String(res.suggested_eligible_present || 0);
            formEl.meals_served.value = String(res.suggested_eligible_present || 0);
            formEl.eligible_from_attendance.value = String(res.suggested_eligible_present || 0);
            formEl.attendance_verified.checked = res.attendance_marked_count > 0;
            const stEl = document.querySelector('#pm-att-status');
            if (stEl) stEl.textContent = `Enrolled: ${res.enrolled_count}, Marked Present: ${res.attendance_present_count}/${res.attendance_marked_count}`;
            updatePreview();
          } catch (err) { toast(err.message, 'error'); }
        });

        formEl?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          if (!ui.validateFormInline(formEl)) return;
          const btn = formEl.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving Meal…');
          try {
            const payload = Object.fromEntries(new FormData(formEl));
            payload.attendance_verified = formEl.attendance_verified.checked ? 1 : 0;
            payload.deduct_aux_stock = formEl.deduct_aux_stock.checked ? 1 : 0;
            await api('POST', '/api/erp/pm-poshan/meals', payload);
            toast('Daily meal & stock deduction recorded', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Daily Meal Recorded', message: 'Meal attendance & stock register updated.' });
            closeModal();
            await load();
            window.ErpUiKit?.animateRowHighlight('tbody tr:first-child', el);
          } catch (err) {
            ui.showFormError(formEl, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelector('#pm-calc-form')?.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const fd = Object.fromEntries(new FormData(ev.target));
        try {
          const calc = await api('POST', '/api/erp/pm-poshan/calculate', fd);
          const out = el.querySelector('#pm-calc-result');
          if (out) {
            out.innerHTML = `<div class="table-wrap"><table class="table">
              <thead><tr><th>Ingredient</th><th>Required (${calc.meal_days}d x ${calc.meals_served})</th><th>Closing Stock</th><th>Shortfall to Buy</th></tr></thead>
              <tbody>${(calc.items || []).map((i) => `<tr>
                <td><strong>${esc(i.item_name)}</strong> (${esc(i.unit)})</td>
                <td>${Number(i.required_qty).toFixed(3)}</td>
                <td>${Number(i.current_stock).toFixed(3)}</td>
                <td><span class="badge ${i.shortfall_qty > 0 ? 'amber' : 'green'}">${Number(i.shortfall_qty).toFixed(3)}</span></td>
              </tr>`).join('')}</tbody>
            </table></div>`;
          }
        } catch (err) { toast(err.message, 'error'); }
      });

      el.querySelector('#pm-gen-plist-btn')?.addEventListener('click', () => {
        modal({
          title: 'Generate Market Purchase List',
          body: `
            <form id="pm-plist-form" class="erp-form-grid" novalidate>
              <label>Plan Title <span class="req">*</span> <input name="title" class="input" value="Weekly Market Indent & FCI Requirement" required></label>
              <div class="erp-form-row">
                <label>Meal Days Planned <span class="req">*</span> <input name="meal_days_planned" type="number" min="1" value="6" class="input" required></label>
                <label>Expected Students <span class="req">*</span> <input name="expected_students" type="number" min="1" value="150" class="input" required></label>
                <label>Grade Band
                  <select name="grade_band" class="input">
                    <option value="UPPER_PRIMARY">Upper Primary (VI-VIII)</option>
                    <option value="PRIMARY">Primary (I-V)</option>
                    <option value="SECONDARY">Secondary</option>
                  </select>
                </label>
              </div>
              <label>Notes <input name="notes" class="input" placeholder="SMDC weekly market purchase list"></label>
              <button class="btn btn-primary" type="submit">Generate List</button>
            </form>
          `,
        });
        document.querySelector('#pm-plist-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Generating…');
          try {
            await api('POST', '/api/erp/pm-poshan/purchase-lists', Object.fromEntries(new FormData(form)));
            toast('Market purchase list created', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelectorAll('.pm-verify-plist').forEach((btn) => {
        btn.addEventListener('click', async () => {
          try {
            await api('POST', `/api/erp/pm-poshan/purchase-lists/${btn.dataset.id}/verify`, {});
            toast('Purchase list verified', 'success');
            await load();
          } catch (err) { toast(err.message, 'error'); }
        });
      });

      el.querySelectorAll('.pm-recv-item').forEach((btn) => {
        btn.addEventListener('click', () => {
          const itemId = btn.dataset.itemId;
          modal({
            title: `Receive Purchase — ${esc(btn.dataset.name)}`,
            body: `
              <form id="pm-recv-form" class="erp-form-grid" novalidate>
                <div class="erp-form-row">
                  <label>Quantity <span class="req">*</span> <input name="quantity" type="number" step="0.001" min="0.001" value="${esc(btn.dataset.qty || '')}" class="input" required></label>
                  <label>Unit Cost (Rs) <input name="unit_cost" type="number" step="0.01" min="0" value="${esc(btn.dataset.cost || '0')}" class="input"></label>
                </div>
                <div class="erp-form-row">
                  <label>Vendor Name <input name="vendor_name" value="${esc(btn.dataset.vendor || '')}" class="input"></label>
                  <label>Bill No <input name="bill_no" class="input" placeholder="INV-..."></label>
                </div>
                <button class="btn btn-primary" type="submit">Post to Stock Ledger</button>
              </form>
            `,
          });
          document.querySelector('#pm-recv-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const subBtn = form.querySelector('button[type="submit"]');
            ui.setBusy(subBtn, true, 'Posting…');
            try {
              await api('POST', `/api/erp/pm-poshan/purchase-lists/items/${itemId}/receive`, Object.fromEntries(new FormData(form)));
              toast('Stock receipt posted from purchase list', 'success');
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(subBtn, false);
            }
          });
        });
      });

      el.querySelector('#pm-fund-btn')?.addEventListener('click', () => {
        modal({
          title: 'Record PM POSHAN Grant / Expenditure',
          body: `
            <form id="pm-fund-form" class="erp-form-grid" novalidate>
              <div class="erp-form-row">
                <label>Entry Date <span class="req">*</span> <input name="entry_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label>
                <label>Direction
                  <select name="entry_direction" class="input">
                    <option value="IN">IN (Grant / Receipt)</option>
                    <option value="OUT">OUT (Expenditure)</option>
                  </select>
                </label>
                <label>Head
                  <select name="fund_head" class="input">
                    <option value="GRANT_RECEIVED">GRANT_RECEIVED</option>
                    <option value="OPENING_FUND">OPENING_FUND</option>
                    <option value="COOKING_COST">COOKING_COST</option>
                    <option value="PURCHASE_EXPENSE">PURCHASE_EXPENSE</option>
                    <option value="CCH_HONORARIUM">CCH_HONORARIUM</option>
                    <option value="KITCHEN_UTENSIL">KITCHEN_UTENSIL</option>
                    <option value="MME_EXPENSE">MME_EXPENSE</option>
                    <option value="OTHER_EXPENSE">OTHER_EXPENSE</option>
                  </select>
                </label>
              </div>
              <div class="erp-form-row">
                <label>Amount (Rs) <span class="req">*</span> <input name="amount" type="number" step="0.01" min="0.01" class="input" required></label>
                <label>Voucher No <input name="voucher_no" class="input" placeholder="Auto if blank"></label>
                <label>Bill No <input name="bill_no" class="input"></label>
              </div>
              <label>Party / Vendor / Source <input name="party_vendor" class="input" placeholder="e.g. Samagra Shiksha / Cook-Cum-Helper"></label>
              <label>Remarks <input name="remarks" class="input"></label>
              <button class="btn btn-primary" type="submit">Save Fund Voucher</button>
            </form>
          `,
        });
        document.querySelector('#pm-fund-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form, { amount: (v) => (Number(v) <= 0 ? 'Amount must be positive.' : '') })) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving…');
          try {
            await api('POST', '/api/erp/pm-poshan/funds', Object.fromEntries(new FormData(form)));
            toast('PM POSHAN fund entry recorded', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelector('#pm-menu-btn')?.addEventListener('click', () => {
        modal({
          title: 'Add / Update Approved PM POSHAN Menu',
          body: `
            <form id="pm-menu-form" class="erp-form-grid" novalidate>
              <div class="erp-form-row">
                <label>Day of Week
                  <select name="day_of_week" class="input">
                    <option value="MONDAY">MONDAY</option>
                    <option value="TUESDAY">TUESDAY</option>
                    <option value="WEDNESDAY">WEDNESDAY</option>
                    <option value="THURSDAY">THURSDAY</option>
                    <option value="FRIDAY">FRIDAY</option>
                    <option value="SATURDAY">SATURDAY</option>
                    <option value="ANY">ANY</option>
                  </select>
                </label>
                <label>Grade Band
                  <select name="grade_band" class="input">
                    <option value="UPPER_PRIMARY">UPPER_PRIMARY</option>
                    <option value="PRIMARY">PRIMARY</option>
                    <option value="SECONDARY">SECONDARY</option>
                  </select>
                </label>
              </div>
              <label>Menu Name <span class="req">*</span> <input name="menu_name" class="input" required placeholder="e.g. Rice, Dal & Soyabean Curry"></label>
              <label>Menu Items <span class="req">*</span> <input name="menu_items" class="input" required placeholder="Rice, Masoor Dal, Seasonal Vegetables"></label>
              <div class="erp-form-row">
                <label>Menu Code <input name="menu_code" class="input" placeholder="Auto if blank"></label>
                <label>Calories (kcal) <input name="calories_kcal" type="number" min="100" value="720" class="input"></label>
                <label>Protein (g) <input name="protein_g" type="number" step="0.5" min="1" value="20" class="input"></label>
              </div>
              <button class="btn btn-primary" type="submit">Save Approved Menu</button>
            </form>
          `,
        });
        document.querySelector('#pm-menu-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving Menu…');
          try {
            await api('POST', '/api/erp/pm-poshan/menus', Object.fromEntries(new FormData(form)));
            toast('Approved menu saved', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelector('#pm-norm-btn')?.addEventListener('click', () => {
        modal({
          title: 'Configure PM POSHAN Ingredient Norm',
          body: `
            <form id="pm-norm-form" class="erp-form-grid" novalidate>
              <label>Ingredient Name <span class="req">*</span> <input name="item_name" class="input" required placeholder="e.g. Rice"></label>
              <div class="erp-form-row">
                <label>Unit <select name="unit" class="input"><option value="kg">kg</option><option value="litre">litre</option><option value="unit">unit</option></select></label>
                <label>Reorder Level <input name="reorder_level" type="number" min="0" step="0.1" value="25" class="input"></label>
              </div>
              <div class="erp-form-row">
                <label>Primary (g) <input name="primary_per_student_g" type="number" min="0" step="0.1" value="100" class="input"></label>
                <label>Upper Prim (g) <input name="upper_primary_per_student_g" type="number" min="0" step="0.1" value="150" class="input"></label>
                <label>Secondary (g) <input name="secondary_per_student_g" type="number" min="0" step="0.1" value="150" class="input"></label>
              </div>
              <button class="btn btn-primary" type="submit">Save Norm</button>
            </form>
          `,
        });
        document.querySelector('#pm-norm-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving Norm…');
          try {
            await api('POST', '/api/erp/pm-poshan/norms', Object.fromEntries(new FormData(form)));
            toast('Norm saved', 'success');
            closeModal();
            await load();
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });
    }

    await load();
  }

  // ------------------------------------------------------------------ Module K: School Office & Assets
  async function renderErpOfficePage(el) {
    const { api, download, toast, modal, closeModal, renderEmpty, renderPager, ui, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'office']);
    const canApprove = can(['super_admin', 'principal']);
    const reqTab = window.PortalRouteQuery?.get('tab') || '';
    let tab = ['visitors', 'assets', 'records'].includes(reqTab) ? reqTab : 'records';
    let typeFilter = '';
    let offDateFrom = '';
    let offDateTo = '';
    let searchQ = '';
    let offPage = 1;

    async function load() {
      if (tab === 'records') {
        const qsObj = new URLSearchParams();
        if (typeFilter) qsObj.set('record_type', typeFilter);
        if (offDateFrom) qsObj.set('date_from', offDateFrom);
        if (offDateTo) qsObj.set('date_to', offDateTo);
        const qs = qsObj.toString() ? `?${qsObj.toString()}` : '';
        const [res, tplRes] = await Promise.all([
          api('GET', `/api/erp/office/records${qs}`),
          api('GET', '/api/erp/office/templates').catch(() => ({ items: [] })),
        ]);
        const officeTemplates = tplRes.items || [];
        const pg = ui.paginateRows(res.items || [], {
          query: searchQ,
          page: offPage,
          pageSize: 15,
          searchFn: (r, q) => `${r.ref_no} ${r.subject} ${r.counterparty} ${r.record_type}`.toLowerCase().includes(q),
        });
        offPage = pg.page;

        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('clipboard')} School Office, Correspondence &amp; Assets</h2>
              <p class="muted" style="margin:4px 0 0">Official letters, office orders, inward/outward registers, SMDC minutes &amp; asset register.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-primary btn-sm" id="off-tab-rec">Letters &amp; Registers</button>
              <button class="btn btn-sm" id="off-tab-vis">Visitor Register</button>
              <button class="btn btn-sm" id="off-tab-ast">Assets &amp; Inventory</button>
              <button class="btn btn-sm" id="off-export-btn">${ic('download')} Export Excel</button>
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="off-new-rec">${ic('plus')} New Office Record</button>` : ''}
            </div>
          </div>

          <div class="card">
            <div class="erp-toolbar">
              <h3 style="margin:0">Office Correspondence &amp; SMDC Register</h3>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <input id="off-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search ref no, subject, office…" aria-label="Search office records">
                <select id="off-type-filter" class="input" style="width:auto" aria-label="Filter record type">
                  <option value="">All Record Types</option>
                  <option value="OFFICIAL_LETTER" ${typeFilter === 'OFFICIAL_LETTER' ? 'selected' : ''}>Official Letters</option>
                  <option value="OFFICE_ORDER" ${typeFilter === 'OFFICE_ORDER' ? 'selected' : ''}>Office Orders</option>
                  <option value="INWARD_MAIL" ${typeFilter === 'INWARD_MAIL' ? 'selected' : ''}>Inward Register</option>
                  <option value="OUTWARD_MAIL" ${typeFilter === 'OUTWARD_MAIL' ? 'selected' : ''}>Outward Register</option>
                  <option value="SMDC_MINUTE" ${typeFilter === 'SMDC_MINUTE' ? 'selected' : ''}>SMDC Minutes</option>
                </select>
                <input id="off-date-from" type="date" class="input" style="width:auto" value="${esc(offDateFrom)}" aria-label="From date" title="From date">
                <input id="off-date-to" type="date" class="input" style="width:auto" value="${esc(offDateTo)}" aria-label="To date" title="To date">
              </div>
            </div>
            ${pg.items.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Ref No</th><th>Type</th><th>Date</th><th>Subject &amp; Counterparty</th><th>Workflow &amp; Status</th><th>Actions, Files &amp; PDF</th></tr></thead>
              <tbody>
                ${pg.items.map((r) => `<tr>
                  <td><code>${esc(r.ref_no)}</code></td>
                  <td>${esc(r.record_type)} <small class="muted">(${esc(r.language)})</small></td>
                  <td>${esc(r.record_date)}</td>
                  <td><strong>${esc(r.subject)}</strong>${r.counterparty ? `<div class="muted" style="font-size:.78rem">${esc(r.counterparty)}</div>` : ''}${r.workflow_remarks ? `<div class="muted" style="font-size:.75rem">Remark: ${esc(r.workflow_remarks)}</div>` : ''}</td>
                  <td>
                    <span class="badge ${r.resolution_status === 'APPROVED' || r.resolution_status === 'ACTION_TAKEN' ? 'green' : 'amber'}">${esc(r.workflow_stage || r.resolution_status)}</span>
                    ${r.verified_by ? `<div class="muted" style="font-size:.72rem">By ${esc(r.verified_by)}</div>` : ''}
                  </td>
                  <td style="white-space:nowrap;display:flex;gap:6px;flex-wrap:wrap">
                    ${canWrite && (r.workflow_stage || 'DRAFT') === 'DRAFT' ? `<button class="btn btn-sm off-wf-btn" data-id="${r.id}" data-stage="VERIFIED">Verify</button>` : ''}
                    ${canApprove && !['APPROVED', 'ISSUED'].includes(r.workflow_stage || '') ? `<button class="btn btn-primary btn-sm off-wf-btn" data-id="${r.id}" data-stage="APPROVED">Approve</button><button class="btn btn-sm off-ret-btn" data-id="${r.id}">Return</button>` : ''}
                    <button class="btn btn-sm off-att-btn" data-id="${r.id}" data-ref="${esc(r.ref_no)}" title="View or upload attachments">${ic('upload')} ${r.attachment_count || 0}</button>
                    <button class="btn btn-sm off-pdf-btn" data-id="${r.id}" data-ref="${esc(r.ref_no)}">${ic('printer')} PDF</button>
                  </td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No office records found', text: searchQ ? 'Try clearing your search or filter.' : 'Create an official letter, office order, or SMDC minute.' })}
            ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, idPrefix: 'off-pg' })}
          </div>
        `;
        ui.wirePager(el, 'off-pg', { page: pg.page, totalPages: pg.totalPages, onPage: (np) => { offPage = np; load(); } });
        el.querySelector('#off-search')?.addEventListener('change', (e) => { searchQ = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-tab-vis')?.addEventListener('click', () => { tab = 'visitors'; offPage = 1; load(); });
        el.querySelector('#off-tab-ast')?.addEventListener('click', () => { tab = 'assets'; offPage = 1; load(); });
        el.querySelectorAll('.off-wf-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            try {
              await api('POST', `/api/erp/office/records/${b.dataset.id}/workflow`, { workflow_stage: b.dataset.stage });
              toast(`Correspondence marked ${b.dataset.stage}.`, 'success');
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelectorAll('.off-ret-btn').forEach((b) => {
          b.addEventListener('click', () => {
            modal({
              title: 'Return Correspondence for Correction',
              body: `<form id="off-ret-form" class="erp-form-grid" novalidate><label>Return Remarks <span class="req">*</span><textarea name="remarks" rows="3" class="input" required placeholder="Specify required changes…"></textarea></label><button class="btn btn-primary" type="submit">Return with Remarks</button></form>`,
            });
            document.querySelector('#off-ret-form')?.addEventListener('submit', async (ev) => {
              ev.preventDefault();
              const f = ev.target;
              if (!ui.validateFormInline(f)) return;
              try {
                await api('POST', `/api/erp/office/records/${b.dataset.id}/workflow`, { workflow_stage: 'RETURNED', remarks: f.remarks.value.trim() });
                toast('Correspondence returned with remarks.', 'info');
                closeModal();
                await load();
              } catch (err) { toast(err.message, 'error'); }
            });
          });
        });
        el.querySelector('#off-type-filter')?.addEventListener('change', (e) => { typeFilter = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-date-from')?.addEventListener('change', (e) => { offDateFrom = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-date-to')?.addEventListener('change', (e) => { offDateTo = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-export-btn')?.addEventListener('click', () => download(`/api/erp/office/records/export${qs}`, 'Office_Correspondence_Register.xlsx'));
        el.querySelectorAll('.off-pdf-btn').forEach((b) => {
          b.addEventListener('click', () => download(`/api/erp/office/records/${b.dataset.id}/pdf`, `Office_${b.dataset.ref.replace(/[^A-Za-z0-9_-]+/g, '_')}.pdf`));
        });
        el.querySelectorAll('.off-att-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            const rid = b.dataset.id;
            const ref = b.dataset.ref;
            try {
              const attRes = await api('GET', `/api/erp/office/records/${rid}/attachments`);
              const items = attRes.items || [];
              modal({
                title: `Attachments — ${ref}`,
                body: `
                  <div style="display:grid;gap:12px">
                    ${items.length ? `<div class="table-wrap"><table class="table">
                      <thead><tr><th>File</th><th>Type</th><th>Size</th><th>Download</th></tr></thead>
                      <tbody>
                        ${items.map((a) => `<tr>
                          <td><strong>${esc(a.original_name)}</strong><div class="muted" style="font-size:.75rem">${esc(a.created_at || '')}</div></td>
                          <td><code>${esc(a.mime_type)}</code></td>
                          <td>${Math.max(1, Math.round((a.size_bytes || 0) / 1024))} KB</td>
                          <td><button class="btn btn-sm off-att-dl" data-doc-id="${a.id}" data-fname="${esc(a.original_name)}">Download</button></td>
                        </tr>`).join('')}
                      </tbody>
                    </table></div>` : `<div class="muted">No attachments uploaded yet for ${esc(ref)}.</div>`}
                    ${canWrite ? `<form id="off-att-form" class="erp-form-grid" style="border-top:1px solid var(--line);padding-top:10px" novalidate>
                      <label>Upload Attachment (PDF, Image, XLSX, CSV, TXT, DOCX — max 5 MB)
                        <input id="off-att-file" type="file" class="input" accept=".pdf,.png,.jpg,.jpeg,.xlsx,.csv,.txt,.docx" required>
                      </label>
                      <button class="btn btn-primary btn-sm" type="submit">Upload to Private Vault</button>
                    </form>` : ''}
                  </div>
                `,
              });
              document.querySelectorAll('.off-att-dl').forEach((dlBtn) => {
                dlBtn.addEventListener('click', () => download(`/api/erp/office/attachments/${dlBtn.dataset.docId}`, dlBtn.dataset.fname || 'attachment'));
              });
              document.querySelector('#off-att-form')?.addEventListener('submit', async (ev) => {
                ev.preventDefault();
                const fileEl = document.querySelector('#off-att-file');
                const f = fileEl?.files?.[0];
                if (!f) { toast('Please select a file first.', 'warn'); return; }
                const subBtn = ev.target.querySelector('button[type="submit"]');
                ui.setBusy(subBtn, true, 'Uploading…');
                const reader = new FileReader();
                reader.onload = async () => {
                  try {
                    await api('POST', `/api/erp/office/records/${rid}/attachments`, {
                      filename: f.name,
                      content_base64: String(reader.result || ''),
                    });
                    toast(`Attached ${f.name}`, 'success');
                    closeModal();
                    await load();
                  } catch (err) {
                    toast(err.message, 'error');
                    ui.setBusy(subBtn, false);
                  }
                };
                reader.readAsDataURL(f);
              });
            } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelector('#off-new-rec')?.addEventListener('click', () => {
          modal({
            title: 'Create Office Record',
            body: `
              <form id="off-rec-form" class="erp-form-grid" novalidate>
                ${officeTemplates.length ? `<label>Load Reusable Template
                  <select id="off-tpl-select" class="input">
                    <option value="">-- Blank Form (Custom Entry) --</option>
                    ${officeTemplates.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('')}
                  </select>
                </label>` : ''}
                <div class="erp-form-row">
                  <label>Record Type
                    <select name="record_type" class="input">
                      <option value="OFFICIAL_LETTER">OFFICIAL_LETTER</option>
                      <option value="OFFICE_ORDER">OFFICE_ORDER</option>
                      <option value="INWARD_MAIL">INWARD_MAIL</option>
                      <option value="OUTWARD_MAIL">OUTWARD_MAIL</option>
                      <option value="SMDC_MINUTE">SMDC_MINUTE</option>
                      <option value="NOTICE">NOTICE</option>
                    </select>
                  </label>
                  <label>Language
                    <select name="language" class="input">
                      <option value="EN">English (EN)</option>
                      <option value="AS">Assamese (AS)</option>
                      <option value="BILINGUAL">Bilingual (EN + AS)</option>
                    </select>
                  </label>
                </div>
                <div class="erp-form-row">
                  <label>Date <span class="req">*</span> <input name="record_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label>
                  <label>Ref No <input name="ref_no" class="input" placeholder="Auto-generated if blank"></label>
                </div>
                <label>Subject <span class="req">*</span> <input name="subject" class="input" required placeholder="Clear descriptive subject"></label>
                <label>Counterparty / Department <input name="counterparty" class="input" placeholder="e.g. Inspector of Schools, Sivasagar"></label>
                <label>English / Main Text <textarea name="body_text" rows="3" class="input"></textarea></label>
                <label>Assamese Text (Optional) <textarea name="assamese_text" rows="2" class="input" placeholder="অসমীয়া পাঠ্য"></textarea></label>
                <button class="btn btn-primary" type="submit">Save Office Record</button>
              </form>
            `,
          });
          document.querySelector('#off-tpl-select')?.addEventListener('change', (ev) => {
            const tpl = officeTemplates.find((t) => t.id === ev.target.value);
            const form = document.querySelector('#off-rec-form');
            if (!tpl || !form) return;
            form.elements.record_type.value = tpl.record_type || 'OFFICIAL_LETTER';
            form.elements.language.value = tpl.language || 'EN';
            form.elements.subject.value = tpl.subject || '';
            form.elements.counterparty.value = tpl.counterparty || '';
            form.elements.body_text.value = tpl.body_text || '';
            form.elements.assamese_text.value = tpl.assamese_text || '';
          });
          document.querySelector('#off-rec-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const btn = form.querySelector('button[type="submit"]');
            ui.setBusy(btn, true, 'Saving Record…');
            try {
              await api('POST', '/api/erp/office/records', Object.fromEntries(new FormData(form)));
              toast('Office record saved', 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Office Register Saved', message: 'Correspondence entry stored' });
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(btn, false);
            }
          });
        });
      } else if (tab === 'visitors') {
        const visRes = await api('GET', '/api/erp/office/visitors');
        const pg = ui.paginateRows(visRes.items || [], {
          query: searchQ,
          page: offPage,
          pageSize: 15,
          searchFn: (v, q) => `${v.visitor_name} ${v.organization} ${v.purpose} ${v.person_to_meet}`.toLowerCase().includes(q),
        });
        offPage = pg.page;
        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('users')} Office Visitor Register</h2>
              <p class="muted" style="margin:4px 0 0">Log official school visitors, guardians &amp; inspection visits with check-in / check-out audit trail.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-sm" id="off-tab-rec">Letters &amp; Registers</button>
              <button class="btn btn-primary btn-sm" id="off-tab-vis">Visitor Register</button>
              <button class="btn btn-sm" id="off-tab-ast">Assets &amp; Inventory</button>
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="off-new-vis">${ic('plus')} Log Visitor</button>` : ''}
            </div>
          </div>
          <div class="card">
            <div class="erp-toolbar">
              <h3 style="margin:0">Visitor Log (${pg.totalItems})</h3>
              <input id="off-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search visitor, organisation, purpose…" aria-label="Search visitors">
            </div>
            ${pg.items.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Date &amp; Badge</th><th>Visitor &amp; Organisation</th><th>Purpose</th><th>Meeting With</th><th>Time In / Out</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                ${pg.items.map((v) => `<tr>
                  <td><code>${esc(v.visit_date)}</code>${v.badge_no ? `<div><small>Badge #${esc(v.badge_no)}</small></div>` : ''}</td>
                  <td><strong>${esc(v.visitor_name)}</strong>${v.organization ? `<div class="muted" style="font-size:.78rem">${esc(v.organization)}</div>` : ''}${v.contact_phone ? `<div class="muted" style="font-size:.75rem">${esc(v.contact_phone)}</div>` : ''}</td>
                  <td>${esc(v.purpose)}</td>
                  <td>${esc(v.person_to_meet || '—')}</td>
                  <td>${esc(v.time_in || '—')} / ${esc(v.time_out || '—')}</td>
                  <td><span class="badge ${v.status === 'CHECKED_OUT' ? 'green' : 'amber'}">${esc(v.status)}</span></td>
                  <td>${canWrite && v.status === 'CHECKED_IN' ? `<button class="btn btn-sm vis-out-btn" data-id="${v.id}">Check Out</button>` : '—'}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'users', title: 'No visitors logged yet', text: 'Use Log Visitor to record gate or office visits.' })}
            ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, idPrefix: 'vis-pg' })}
          </div>
        `;
        ui.wirePager(el, 'vis-pg', { page: pg.page, totalPages: pg.totalPages, onPage: (np) => { offPage = np; load(); } });
        el.querySelector('#off-search')?.addEventListener('change', (e) => { searchQ = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-tab-rec')?.addEventListener('click', () => { tab = 'records'; offPage = 1; load(); });
        el.querySelector('#off-tab-ast')?.addEventListener('click', () => { tab = 'assets'; offPage = 1; load(); });
        el.querySelectorAll('.vis-out-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            try { await api('POST', `/api/erp/office/visitors/${b.dataset.id}/checkout`, {}); toast('Visitor checked out.', 'success'); await load(); } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelector('#off-new-vis')?.addEventListener('click', () => {
          modal({
            title: 'Log Visitor Check-In',
            body: `<form id="vis-form" class="erp-form-grid" novalidate>
              <div class="erp-form-row"><label>Visitor Name <span class="req">*</span><input name="visitor_name" class="input" required></label><label>Contact Phone<input name="contact_phone" class="input"></label></div>
              <div class="erp-form-row"><label>Organisation / Guardian<input name="organization" class="input"></label><label>Meeting With<input name="person_to_meet" class="input" placeholder="Principal / Office"></label></div>
              <div class="erp-form-row"><label>Purpose <span class="req">*</span><input name="purpose" class="input" required></label><label>Visitor Badge / ID Ref<input name="badge_no" class="input"></label></div>
              <button class="btn btn-primary" type="submit">Log Check-In</button>
            </form>`,
          });
          document.querySelector('#vis-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const f = ev.target;
            if (!ui.validateFormInline(f)) return;
            try {
              await api('POST', '/api/erp/office/visitors', Object.fromEntries(new FormData(f)));
              toast('Visitor check-in recorded.', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
      } else {
        if (typeof window.renderErpAssetsPage === 'function') {
          await window.renderErpAssetsPage(el, {
            onOfficeTab: (next) => { tab = next; offPage = 1; load(); },
          });
          return;
        }
        const [astRes, movRes, stkRes] = await Promise.all([
          api('GET', '/api/erp/office/assets'),
          api('GET', '/api/erp/office/assets/movements').catch(() => ({ items: [] })),
          api('GET', '/api/erp/office/assets/stocktaking').catch(() => ({ items: [] })),
        ]);
        const assetsList = astRes.items || [];
        const movements = movRes.items || [];
        const stockAudits = stkRes.items || [];
        const pg = ui.paginateRows(assetsList, {
          query: searchQ,
          page: offPage,
          pageSize: 15,
          searchFn: (a, q) => `${a.asset_code} ${a.asset_name} ${a.category} ${a.location}`.toLowerCase().includes(q),
        });
        offPage = pg.page;

        el.innerHTML = `
          <div class="card erp-header">
            <div>
              <h2 style="margin:0">${ic('layers')} Assets, Inventory &amp; Stocktaking Register</h2>
              <p class="muted" style="margin:4px 0 0">Asset master, custodian issue/return/transfer, physical verification &amp; audited disposal approvals.</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-sm" id="off-tab-rec">Letters &amp; Registers</button>
              <button class="btn btn-sm" id="off-tab-vis">Visitor Register</button>
              <button class="btn btn-primary btn-sm" id="off-tab-ast">Assets &amp; Inventory</button>
              <button class="btn btn-sm" id="ast-export-btn">${ic('download')} Export Excel</button>
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="off-new-ast">${ic('plus')} Add Asset</button>
              <button class="btn btn-sm" id="ast-new-mov">${ic('edit')} Issue / Move / Dispose</button>
              <button class="btn btn-sm" id="ast-new-stk">${ic('check')} Stocktaking Check</button>` : ''}
            </div>
          </div>
          <div class="card" style="margin-bottom:14px">
            <div class="erp-toolbar">
              <h3 style="margin:0">Asset Master Inventory (${pg.totalItems})</h3>
              <input id="off-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search asset code, name, room…" aria-label="Search school assets">
            </div>
            ${pg.items.length ? `<div class="table-wrap"><table class="table">
              <thead><tr><th>Code</th><th>Asset Name</th><th>Category</th><th>Location</th><th>Qty</th><th>Condition</th><th>Last Checked</th></tr></thead>
              <tbody>
                ${pg.items.map((a) => `<tr>
                  <td><code>${esc(a.asset_code)}</code></td>
                  <td><strong>${esc(a.asset_name)}</strong>${a.maintenance_notes ? `<div class="muted" style="font-size:.76rem">${esc(a.maintenance_notes)}</div>` : ''}</td>
                  <td>${esc(a.category)}</td>
                  <td>${esc(a.location)}</td>
                  <td>${a.quantity}</td>
                  <td><span class="badge ${a.condition_status === 'GOOD' ? 'green' : 'amber'}">${esc(a.condition_status)}</span></td>
                  <td>${esc(a.last_inspected_date || '—')}</td>
                </tr>`).join('')}
              </tbody>
            </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No assets logged yet', text: 'Add furniture, ICT equipment, or lab apparatus to track condition.' })}
            ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, idPrefix: 'ast-pg' })}
          </div>
          <div class="grid g-2">
            <div class="card" style="margin:0">
              <h3 style="margin-top:0">Custodian Movements, Repairs &amp; Disposal Queue (${movements.length})</h3>
              ${movements.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Date</th><th>Asset &amp; Type</th><th>Qty</th><th>Custodian / Location</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>
                  ${movements.slice(0, 12).map((m) => `<tr>
                    <td><code>${esc(m.movement_date)}</code></td>
                    <td><strong>${esc(m.asset_code)}</strong> · ${esc(m.movement_type)}<div class="muted" style="font-size:.75rem">${esc(m.reason || '')}</div></td>
                    <td>${m.qty}</td>
                    <td>${esc(m.custodian_name || m.to_location || m.from_location || '—')}</td>
                    <td><span class="badge ${m.status === 'APPROVED' || m.status === 'COMPLETED' ? 'green' : 'amber'}">${esc(m.status)}</span></td>
                    <td>${canApprove && m.movement_type === 'DISPOSAL_PROPOSAL' && m.status === 'PROPOSED' ? `<button class="btn btn-primary btn-sm ast-disp-btn" data-id="${m.id}" data-dec="APPROVED">Approve</button> <button class="btn btn-sm ast-disp-btn" data-id="${m.id}" data-dec="REJECTED">Reject</button>` : '—'}</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : '<p class="muted">No custodian issues, repairs, or disposal proposals yet.</p>'}
            </div>
            <div class="card" style="margin:0">
              <h3 style="margin-top:0">Physical Verification &amp; Stocktaking Log (${stockAudits.length})</h3>
              ${stockAudits.length ? `<div class="table-wrap"><table class="table">
                <thead><tr><th>Date</th><th>Asset</th><th>Recorded</th><th>Found</th><th>Diff</th><th>Verified By</th></tr></thead>
                <tbody>
                  ${stockAudits.slice(0, 12).map((s) => `<tr>
                    <td><code>${esc(s.audit_date)}</code></td>
                    <td><strong>${esc(s.asset_code)}</strong> ${esc(s.asset_name)}<div class="muted" style="font-size:.74rem">${esc(s.remarks || '')}</div></td>
                    <td>${s.recorded_qty}</td>
                    <td>${s.found_qty}</td>
                    <td><span class="badge ${s.discrepancy === 0 ? 'green' : 'amber'}">${s.discrepancy > 0 ? `+${s.discrepancy}` : s.discrepancy}</span></td>
                    <td>${esc(s.verified_by)}</td>
                  </tr>`).join('')}
                </tbody>
              </table></div>` : '<p class="muted">No annual physical stocktaking checks recorded yet.</p>'}
            </div>
          </div>
        `;
        ui.wirePager(el, 'ast-pg', { page: pg.page, totalPages: pg.totalPages, onPage: (np) => { offPage = np; load(); } });
        el.querySelector('#off-search')?.addEventListener('change', (e) => { searchQ = e.target.value; offPage = 1; load(); });
        el.querySelector('#off-tab-rec')?.addEventListener('click', () => { tab = 'records'; offPage = 1; load(); });
        el.querySelector('#off-tab-vis')?.addEventListener('click', () => { tab = 'visitors'; offPage = 1; load(); });
        el.querySelector('#ast-export-btn')?.addEventListener('click', () => download('/api/erp/office/assets/export', 'Assets_Inventory_Register.xlsx'));
        el.querySelectorAll('.ast-disp-btn').forEach((b) => {
          b.addEventListener('click', async () => {
            try {
              await api('POST', `/api/erp/office/assets/movements/${b.dataset.id}/decision`, { decision: b.dataset.dec, remarks: 'Reviewed via Principal Governance' });
              toast(`Disposal proposal ${b.dataset.dec.toLowerCase()}.`, 'success');
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelector('#ast-new-mov')?.addEventListener('click', () => {
          if (!assetsList.length) { toast('Add an asset first.', 'warn'); return; }
          modal({
            title: 'Record Asset Issue / Transfer / Maintenance / Disposal',
            body: `<form id="ast-mov-form" class="erp-form-grid" novalidate>
              <label>Asset <select name="asset_id" class="input">${assetsList.map((a) => `<option value="${a.id}">${esc(a.asset_code)} — ${esc(a.asset_name)} (Qty: ${a.quantity})</option>`).join('')}</select></label>
              <div class="erp-form-row">
                <label>Action Type <select name="movement_type" class="input"><option value="ISSUE">Issue to Custodian</option><option value="RETURN">Return to Store</option><option value="TRANSFER">Transfer Location</option><option value="MAINTENANCE">Log Maintenance / Repair</option><option value="DISPOSAL_PROPOSAL">Propose Condemnation / Disposal</option></select></label>
                <label>Quantity <input name="qty" type="number" min="1" value="1" class="input" required></label>
              </div>
              <div class="erp-form-row"><label>Custodian / Dept<input name="custodian_name" class="input"></label><label>To Location<input name="to_location" class="input"></label></div>
              <label>Reason / Maintenance / Disposal Note <span class="req">*</span><input name="reason" class="input" required></label>
              <button class="btn btn-primary" type="submit">Submit Entry</button>
            </form>`,
          });
          document.querySelector('#ast-mov-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const f = ev.target;
            if (!ui.validateFormInline(f)) return;
            try {
              await api('POST', '/api/erp/office/assets/movements', Object.fromEntries(new FormData(f)));
              toast('Asset movement recorded.', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelector('#ast-new-stk')?.addEventListener('click', () => {
          if (!assetsList.length) { toast('Add an asset first.', 'warn'); return; }
          modal({
            title: 'Physical Stocktaking Verification',
            body: `<form id="ast-stk-form" class="erp-form-grid" novalidate>
              <label>Asset <select name="asset_id" class="input">${assetsList.map((a) => `<option value="${a.id}">${esc(a.asset_code)} — ${esc(a.asset_name)} (Recorded: ${a.quantity})</option>`).join('')}</select></label>
              <div class="erp-form-row"><label>Verified Found Qty <input name="found_qty" type="number" min="0" value="1" class="input" required></label><label>Audit Date <input name="audit_date" type="date" value="${new Date().toISOString().slice(0, 10)}" class="input" required></label></div>
              <label>Discrepancy / Inspection Remarks<input name="remarks" class="input"></label>
              <button class="btn btn-primary" type="submit">Save Verification</button>
            </form>`,
          });
          document.querySelector('#ast-stk-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const f = ev.target;
            if (!ui.validateFormInline(f)) return;
            try {
              await api('POST', '/api/erp/office/assets/stocktaking', Object.fromEntries(new FormData(f)));
              toast('Physical verification saved.', 'success');
              closeModal();
              await load();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
        el.querySelector('#off-new-ast')?.addEventListener('click', () => {
          modal({
            title: 'Add / Update School Asset',
            body: `
              <form id="off-ast-form" class="erp-form-grid" novalidate>
                <div class="erp-form-row">
                  <label>Asset Code <input name="asset_code" class="input" placeholder="Auto AST-xxxx if blank"></label>
                  <label>Category
                    <select name="category" class="input">
                      <option value="FURNITURE">FURNITURE</option>
                      <option value="ICT_LAB">ICT_LAB</option>
                      <option value="SCIENCE_LAB">SCIENCE_LAB</option>
                      <option value="SPORTS">SPORTS</option>
                      <option value="LIBRARY_FIXTURE">LIBRARY_FIXTURE</option>
                      <option value="UTILITY">UTILITY</option>
                    </select>
                  </label>
                </div>
                <label>Asset Name <span class="req">*</span> <input name="asset_name" class="input" required placeholder="e.g. Smart Classroom Projector"></label>
                <div class="erp-form-row">
                  <label>Location <input name="location" class="input" placeholder="Room / Lab"></label>
                  <label>Quantity <input name="quantity" type="number" min="0" value="1" class="input" required></label>
                  <label>Condition
                    <select name="condition_status" class="input">
                      <option value="GOOD">GOOD</option>
                      <option value="NEEDS_REPAIR">NEEDS_REPAIR</option>
                      <option value="DAMAGED">DAMAGED</option>
                      <option value="CONDEMNED">CONDEMNED</option>
                    </select>
                  </label>
                </div>
                <label>Maintenance Notes <input name="maintenance_notes" class="input"></label>
                <button class="btn btn-primary" type="submit">Save Asset</button>
              </form>
            `,
          });
          document.querySelector('#off-ast-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const btn = form.querySelector('button[type="submit"]');
            ui.setBusy(btn, true, 'Saving Asset…');
            try {
              await api('POST', '/api/erp/office/assets', Object.fromEntries(new FormData(form)));
              toast('Asset saved', 'success');
              window.SmartOwl?.flashFeedback({ state: 'success', title: 'Asset Register Updated', message: 'School asset entry stored' });
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(btn, false);
            }
          });
        });
      }
    }

    await load();
  }

  // ------------------------------------------------------------------ Module M: Library Management
  async function renderErpLibraryPage(el) {
    const { api, download, toast, modal, closeModal, confirmBox, renderEmpty, renderPager, ui, esc, ic, can } = window.PortalBridge;
    const canWrite = can(['super_admin', 'principal', 'librarian']);
    const canCirc = can(['super_admin', 'principal', 'librarian', 'auditor']);
    let searchQ = '';
    let bookPage = 1;
    let bookPageSize = 15;
    let issPage = 1;

    async function load() {
      const qs = searchQ ? `?search=${encodeURIComponent(searchQ)}` : '';
      const booksRes = await api('GET', `/api/erp/library/books${qs}`);
      const allBooks = booksRes.items || [];
      const bPg = ui.paginateRows(allBooks, { page: bookPage, pageSize: bookPageSize });
      bookPage = bPg.page;

      let allIssues = [];
      let iPg = { items: [], page: 1, totalPages: 1, totalItems: 0 };
      if (canCirc) {
        const issRes = await api('GET', `/api/erp/library/issues${qs}`);
        allIssues = issRes.items || [];
        iPg = ui.paginateRows(allIssues, { page: issPage, pageSize: 15 });
        issPage = iPg.page;
      }

      el.innerHTML = `
        <div class="dash-hero" style="margin-bottom:14px">
          <div>
            <div class="dh-kicker">Fuleswari Girls’ HS School · Library Administration</div>
            <h2>${ic('book')} Library Catalogue &amp; Circulation</h2>
            <p>Accession register (${allBooks.length} title(s)), multilingual book search, issue/return &amp; lost/damaged tracking.</p>
            <div class="dh-actions" style="margin-top:12px">
              <input id="lib-search" type="search" class="input erp-search" value="${esc(searchQ)}" placeholder="Search title, accession, author…" aria-label="Search library books and borrowers" style="min-width:220px;height:36px">
              ${canWrite ? `<button class="btn btn-primary btn-sm" id="lib-add-book">${ic('plus')} Add Book</button>
              <button class="btn btn-ghost btn-sm" id="lib-issue-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('plus')} Issue Book</button>` : ''}
              ${canCirc ? `<button class="btn btn-ghost btn-sm" id="lib-export-btn" style="background:rgba(255,255,255,.15);color:#fff">${ic('download')} Export (.xlsx)</button>` : ''}
            </div>
          </div>
          <div id="lib-hero-owl" class="dh-owl-wrap"></div>
        </div>

        <div class="card" style="margin-bottom:14px">
          <h3 style="margin-top:0">Book Catalogue (${bPg.totalItems})</h3>
          ${bPg.items.length ? `<div class="table-wrap"><table class="table erp-table-sticky">
            <thead><tr><th>Accession</th><th>Title &amp; Author</th><th>Category</th><th>Lang</th><th>Shelf</th><th>Available / Total</th></tr></thead>
            <tbody>
              ${bPg.items.map((b) => `<tr>
                <td><code>${esc(b.accession_no)}</code></td>
                <td><strong>${esc(b.title)}</strong>${b.author ? `<div class="muted" style="font-size:.78rem">${esc(b.author)}</div>` : ''}</td>
                <td>${esc(b.category)}</td>
                <td>${esc(b.language)}</td>
                <td>${esc(b.shelf_location)}</td>
                <td><span class="badge ${b.copies_available > 0 ? 'green' : 'amber'}">${b.copies_available} / ${b.copies_total}</span></td>
              </tr>`).join('')}
            </tbody>
          </table></div>` : renderEmpty({ icon: 'book', title: 'No books match your search', text: 'Clear the search filter or catalogue a new book.' })}
          ${renderPager({ page: bPg.page, totalPages: bPg.totalPages, totalItems: bPg.totalItems, pageSize: bookPageSize, idPrefix: 'lib-bk-pg' })}
        </div>

        ${canCirc ? `<div class="card">
          <h3 style="margin-top:0">Circulation Register (${iPg.totalItems})</h3>
          ${iPg.items.length ? `<div class="table-wrap"><table class="table">
            <thead><tr><th>Book</th><th>Borrower</th><th>Issue / Due</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              ${iPg.items.map((i) => `<tr>
                <td><code>${esc(i.accession_no)}</code> ${esc(i.book_title)}</td>
                <td><strong>${esc(i.borrower_name)}</strong> <span class="muted">(${esc(i.borrower_type)} ${esc(i.borrower_ref)})</span></td>
                <td>${esc(i.issue_date)} → ${esc(i.due_date)}</td>
                <td><span class="badge ${i.status === 'RETURNED' ? 'green' : 'amber'}">${esc(i.status)}</span></td>
                <td>${canWrite && i.status === 'ISSUED'
                  ? `<button class="btn btn-sm lib-ret-btn" data-id="${i.id}" data-title="${esc(i.book_title)}">Return / Close</button>`
                  : '<span class="muted">—</span>'}</td>
              </tr>`).join('')}
            </tbody>
          </table></div>` : renderEmpty({ icon: 'clipboard', title: 'No circulation records yet', text: 'Issue a book from the catalogue above to track returns.' })}
          ${renderPager({ page: iPg.page, totalPages: iPg.totalPages, totalItems: iPg.totalItems, idPrefix: 'lib-is-pg' })}
        </div>` : ''}
      `;

      if (window.SmartOwl) {
        window.SmartOwl.mount(el.querySelector('#lib-hero-owl'), {
          size: 'sm', theme: 'dark', variant: 'office', state: 'welcome',
          heading: 'Library Assistant', message: `${allBooks.length} book(s) catalogued.`,
          durationMs: 2200, thenState: 'idle', thenMessage: 'Search or issue books anytime.',
        });
      }
      ui.wirePager(el, 'lib-bk-pg', { page: bPg.page, totalPages: bPg.totalPages, onPage: (np) => { bookPage = np; load(); }, onPageSize: (ns) => { bookPageSize = ns; bookPage = 1; load(); } });
      ui.wirePager(el, 'lib-is-pg', { page: iPg.page, totalPages: iPg.totalPages, onPage: (np) => { issPage = np; load(); } });
      el.querySelector('#lib-search')?.addEventListener('change', (e) => { searchQ = e.target.value; bookPage = 1; issPage = 1; load(); });
      el.querySelector('#lib-export-btn')?.addEventListener('click', () => download('/api/erp/library/export', 'Library_Register.xlsx'));

      el.querySelector('#lib-add-book')?.addEventListener('click', () => {
        modal({
          title: 'Add / Update Library Book',
          body: `
            <form id="lib-book-form" class="erp-form-grid" novalidate>
              <div class="erp-form-row">
                <label>Accession No <input name="accession_no" class="input" placeholder="Auto ACC-xxxxx if blank"></label>
                <label>Language
                  <select name="language" class="input">
                    <option value="EN">English (EN)</option>
                    <option value="AS">Assamese (AS)</option>
                    <option value="HI">Hindi (HI)</option>
                    <option value="BILINGUAL">Bilingual</option>
                  </select>
                </label>
              </div>
              <label>Book Title <span class="req">*</span> <input name="title" class="input" required placeholder="Full title"></label>
              <div class="erp-form-row">
                <label>Author <input name="author" class="input"></label>
                <label>Category <input name="category" class="input" value="Reference"></label>
              </div>
              <div class="erp-form-row">
                <label>Shelf <input name="shelf_location" class="input"></label>
                <label>Copies Total <span class="req">*</span> <input name="copies_total" type="number" min="1" value="1" class="input" required></label>
                <label>Price (Rs) <input name="price" type="number" step="0.01" min="0" value="0" class="input"></label>
              </div>
              <button class="btn btn-primary" type="submit">Save Book</button>
            </form>
          `,
        });
        document.querySelector('#lib-book-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Saving Book…');
          try {
            await api('POST', '/api/erp/library/books', Object.fromEntries(new FormData(form)));
            toast('Book saved to catalogue', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Book Saved', message: 'Library catalogue updated.' });
            closeModal();
            await load();
            window.ErpUiKit?.animateRowHighlight('tbody tr:first-child', el);
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelector('#lib-issue-btn')?.addEventListener('click', () => {
        const avail = allBooks.filter((b) => b.copies_available > 0);
        if (!avail.length) { toast('No available books to issue.', 'error'); return; }
        modal({
          title: 'Issue Book',
          body: `
            <form id="lib-issue-form" class="erp-form-grid" novalidate>
              <label>Book <select name="book_id" class="input">${avail.map((b) => `<option value="${b.id}">${esc(b.accession_no)} — ${esc(b.title)} (${b.copies_available} avail)</option>`).join('')}</select></label>
              <div class="erp-form-row">
                <label>Borrower Type
                  <select name="borrower_type" class="input">
                    <option value="STUDENT">STUDENT</option>
                    <option value="TEACHER">TEACHER</option>
                    <option value="STAFF">STAFF</option>
                  </select>
                </label>
                <label>UID / Roll / Code <input name="borrower_ref" class="input" placeholder="e.g. FGHS-2026-0001"></label>
              </div>
              <label>Borrower Name <span class="req">*</span> <input name="borrower_name" class="input" required></label>
              <label>Due Date <span class="req">*</span> <input name="due_date" type="date" value="${new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10)}" class="input" required></label>
              <button class="btn btn-primary" type="submit">Issue Book</button>
            </form>
          `,
        });
        document.querySelector('#lib-issue-form')?.addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const form = ev.target;
          if (!ui.validateFormInline(form)) return;
          const btn = form.querySelector('button[type="submit"]');
          ui.setBusy(btn, true, 'Issuing Book…');
          try {
            await api('POST', '/api/erp/library/issues', Object.fromEntries(new FormData(form)));
            toast('Book issued', 'success');
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Book Issued', message: 'Circulation register updated.' });
            closeModal();
            await load();
            window.ErpUiKit?.animateRowHighlight('tbody tr:first-child', el);
          } catch (err) {
            ui.showFormError(form, err.message);
            toast(err.message, 'error');
            ui.setBusy(btn, false);
          }
        });
      });

      el.querySelectorAll('.lib-ret-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.dataset.id;
          modal({
            title: `Return Book: ${btn.dataset.title}`,
            body: `
              <form id="lib-ret-form" class="erp-form-grid" novalidate>
                <label>Return Status
                  <select name="status" class="input">
                    <option value="RETURNED">RETURNED (Good Condition)</option>
                    <option value="DAMAGED">DAMAGED</option>
                    <option value="LOST">LOST</option>
                  </select>
                </label>
                <label>Fine Amount (Rs) <input name="fine_amount" type="number" step="0.01" min="0" value="0" class="input"></label>
                <label>Remarks <input name="remarks" class="input"></label>
                <button class="btn btn-primary" type="submit">Update Circulation Record</button>
              </form>
            `,
          });
          document.querySelector('#lib-ret-form')?.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const form = ev.target;
            if (!ui.validateFormInline(form)) return;
            const fd = Object.fromEntries(new FormData(form));
            if (fd.status === 'LOST' || fd.status === 'DAMAGED') {
              const ok = await confirmBox(`Mark Book as ${fd.status}?`, 'Marking a book LOST or DAMAGED closes the loan without restoring available shelf stock.', `Confirm ${fd.status}`, 'alert');
              if (!ok) return;
            }
            const subBtn = form.querySelector('button[type="submit"]');
            ui.setBusy(subBtn, true, 'Updating…');
            try {
              await api('POST', `/api/erp/library/issues/${id}/return`, fd);
              toast('Circulation record updated', 'success');
              closeModal();
              await load();
            } catch (err) {
              ui.showFormError(form, err.message);
              toast(err.message, 'error');
              ui.setBusy(subBtn, false);
            }
          });
        });
      });
    }

    await load();
  }

  window.renderErpFinancePage = renderErpFinancePage;
  window.renderErpPmPoshanPage = renderErpPmPoshanPage;
  window.renderErpOfficePage = renderErpOfficePage;
  window.renderErpLibraryPage = renderErpLibraryPage;
})();
