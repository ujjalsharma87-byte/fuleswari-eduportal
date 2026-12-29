/* Fuleswari EduPortal — Phase 1 Security, Recovery, RBAC Matrix, Audit & Bilingual UI Foundation */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  const LANG_KEY = 'erp-lang';

  const ErpI18n = {
    lang: localStorage.getItem(LANG_KEY) || 'en',
    strings: {},
    async load(lang) {
      const target = lang || this.lang || 'en';
      try {
        const res = await fetch(`/api/erp/i18n?lang=${encodeURIComponent(target)}`, {
          headers: { 'X-Requested-With': 'fetch' },
          credentials: 'same-origin',
        });
        if (!res.ok) return this.strings;
        const data = await res.json();
        this.lang = data.lang || target;
        this.strings = data.strings || {};
        localStorage.setItem(LANG_KEY, this.lang);
        document.documentElement.lang = this.lang === 'as' ? 'as' : 'en';
        this.applyShell();
        window.dispatchEvent(new CustomEvent('erp:lang-changed', { detail: { lang: this.lang } }));
      } catch (_) {
        /* ignore offline/initial errors */
      }
      return this.strings;
    },
    t(key, fallback = '') {
      return this.strings[key] || fallback || key;
    },
    async toggle() {
      const next = this.lang === 'as' ? 'en' : 'as';
      await this.load(next);
    },
    applyShell() {
      const s = this.strings;
      if (!s || !Object.keys(s).length) return;
      const btn = $('#lang-toggle-btn');
      if (btn) {
        btn.textContent = this.lang === 'as' ? 'অসমীয়া · EN' : 'EN · অসমীয়া';
        btn.setAttribute('aria-pressed', String(this.lang === 'as'));
      }
      const sbSub = $('#sb-brand-sub');
      if (sbSub && s.brand_title) sbSub.textContent = s.brand_title;
      const authH = $('#auth-heading');
      if (authH && s.login_welcome) authH.textContent = s.login_welcome;
      const authS = $('#auth-sub');
      if (authS && s.login_sub) authS.textContent = s.login_sub;
      const provT = $('#prov-notice-title');
      if (provT && s.account_provisioning_title) provT.textContent = s.account_provisioning_title;
      const provN = $('#prov-notice-body');
      if (provN && s.account_provisioning_note) provN.textContent = s.account_provisioning_note;
    },
  };

  window.ErpI18n = ErpI18n;

  function fmtTs(v) {
    if (!v) return '—';
    return String(v).replace('T', ' ').slice(0, 19);
  }

  function fmtEpoch(sec) {
    if (!sec) return '—';
    return new Date(Number(sec) * 1000).toLocaleString();
  }

  async function renderSecuritySettingsPage(el) {
    const B = window.PortalBridge;
    const { api, toast, modal, esc, ic, can, getUser } = B;
    const user = getUser();
    const isAdmin = can(['super_admin', 'principal']);
    let activeTab = 'backups';
    let auditPage = 1;

    const tabs = [
      { id: 'backups', label: ErpI18n.t('sec_tab_backups', 'Health & Backups'), icon: 'shield' },
      { id: 'permissions', label: ErpI18n.t('sec_tab_permissions', 'Roles & Permissions'), icon: 'lock' },
      { id: 'audit', label: ErpI18n.t('sec_tab_audit', 'Audit Trail'), icon: 'clipboard' },
      { id: 'sessions', label: ErpI18n.t('sec_tab_sessions', 'Sessions & Logins'), icon: 'users' },
      { id: 'qa', label: 'QA & Readiness', icon: 'check' },
      { id: 'legal', label: 'Legal, Privacy & Risk', icon: 'shield' },
    ];
    if (isAdmin) {
      tabs.push({ id: 'recovery', label: ErpI18n.t('sec_tab_recovery', 'Password Recovery'), icon: 'key' });
      tabs.push({ id: 'mfa', label: 'Two-Factor Auth (2FA)', icon: 'lock' });
    }

    el.innerHTML = `
      <div class="dash-hero" style="margin-bottom:14px">
        <div>
          <div class="dh-kicker">Fuleswari Girls’ HS School · RBAC, Audit &amp; Readiness</div>
          <h2>${ic('shield')} Security, Audit &amp; Governance Center</h2>
          <p>${isAdmin ? 'Manage 10-role RBAC permissions, verify database health, inspect security audit trails, 2FA & disaster recovery.' : 'Read-only Inspector & Auditor workspace for reviewing RBAC permissions, security logs, sessions, and system readiness.'}</p>
        </div>
        <div id="sec-hero-owl" class="dh-owl-wrap"></div>
      </div>
      <div class="card">
        <div class="erp-tabs" id="sec-tabs" role="tablist">
          ${tabs.map(t => `<button type="button" class="erp-tab ${t.id === activeTab ? 'active' : ''}" data-tab="${t.id}">${ic(t.icon)} <span>${esc(t.label)}</span></button>`).join('')}
        </div>
        <div id="sec-stage" style="margin-top:16px"></div>
      </div>
    `;
    if (window.SmartOwl) {
      window.SmartOwl.mount(el.querySelector('#sec-hero-owl'), {
        size: 'sm', theme: 'dark', variant: isAdmin ? 'office' : 'academic', state: 'welcome',
        heading: isAdmin ? 'Security Guardian' : 'Auditor Inspector',
        message: isAdmin ? 'All RBAC, backup & audit controls active.' : 'Read-only inspection mode active.',
        durationMs: 2400, thenState: 'idle', thenMessage: 'Security logs monitored.',
      });
    }

    const stage = $('#sec-stage', el);

    async function renderTab() {
      $$('#sec-tabs .erp-tab', el).forEach(b => b.classList.toggle('active', b.dataset.tab === activeTab));
      stage.innerHTML = '<div class="skeleton" style="height:220px"></div>';
      try {
        if (activeTab === 'backups') await renderBackupsTab();
        else if (activeTab === 'permissions') await renderPermissionsTab();
        else if (activeTab === 'audit') await renderAuditTab();
        else if (activeTab === 'sessions') await renderSessionsTab();
        else if (activeTab === 'qa') await renderQaReadinessTab();
        else if (activeTab === 'legal') await window.ErpLegal.renderLegalGovernanceSection(stage);
        else if (activeTab === 'recovery') await renderRecoveryTab();
        else if (activeTab === 'mfa') await renderMfaTab();
      } catch (ex) {
        stage.innerHTML = `<div class="empty">${ic('alert')}<h3>Unable to load section</h3><p>${esc(ex.message)}</p></div>`;
      }
    }

    async function renderBackupsTab() {
      const [diag, bkpRes] = await Promise.all([api('GET', '/api/system/diagnostics'), api('GET', '/api/erp/backups')]);
      const items = bkpRes.items || [];
      stage.innerHTML = `
        <div class="grid g-4" style="margin-bottom:16px">
          <div class="stat"><div class="stat-top"><span>DB Integrity</span><span class="badge ${diag.healthy ? 'green' : 'red'}">${diag.healthy ? 'Healthy' : 'Check'}</span></div><b>${esc(diag.integrity_check)}</b><small>Journal: ${esc(diag.journal_mode)} · FK violations: ${diag.foreign_key_violations}</small></div>
          <div class="stat"><div class="stat-top"><span>Database Size</span>${ic('layers')}</div><b>${esc(diag.db_size_kb)} KB</b><small>Migrations applied: ${(diag.migrations || []).length}</small></div>
          <div class="stat"><div class="stat-top"><span>Saved Backups</span>${ic('shield')}</div><b>${items.length}</b><small>${diag.latest_backup ? esc(diag.latest_backup.filename) : 'None'}</small></div>
          <div class="stat"><div class="stat-top"><span>Portal Language</span>${ic('book')}</div><b>${ErpI18n.lang === 'as' ? 'অসমীয়া (AS)' : 'English (EN)'}</b><small>Bilingual UI active</small></div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Verified SQLite Backups</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Verify backup integrity &amp; SHA-256 checksums before restoring. Restores automatically take a safety snapshot first.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${isAdmin ? `<button type="button" class="btn btn-primary btn-sm" id="sec-create-bkp">${ic('plus')} ${esc(ErpI18n.t('btn_create_backup', 'Create Backup'))}</button>` : ''}
            ${isAdmin ? `<button type="button" class="btn btn-ghost btn-sm" id="sec-set-lang">${ic('refresh')} Default Lang: ${ErpI18n.lang === 'as' ? 'Assamese' : 'English'}</button>` : ''}
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Backup File</th><th>Size</th><th>Created At</th><th style="text-align:right">Actions</th></tr></thead>
            <tbody>
              ${items.length ? items.map(b => `
                <tr>
                  <td><code>${esc(b.filename)}</code></td>
                  <td>${esc(b.size_kb)} KB</td>
                  <td>${esc(fmtTs(b.created_at))}</td>
                  <td style="text-align:right;white-space:nowrap">
                    <button type="button" class="btn btn-ghost btn-sm bkp-verify" data-file="${esc(b.filename)}">${ic('check')} ${esc(ErpI18n.t('btn_verify', 'Verify Integrity'))}</button>
                    ${isAdmin ? `<button type="button" class="btn btn-danger btn-sm bkp-restore" data-file="${esc(b.filename)}">${ic('refresh')} ${esc(ErpI18n.t('btn_restore', 'Restore'))}</button>` : ''}
                  </td>
                </tr>
              `).join('') : '<tr><td colspan="4" class="muted">No backups recorded yet.</td></tr>'}
            </tbody>
          </table>
        </div>
        <div id="bkp-verify-out" style="margin-top:12px"></div>
      `;

      const createBtn = $('#sec-create-bkp', stage);
      if (createBtn) {
        createBtn.onclick = async () => {
          createBtn.disabled = true;
          try {
            const bkp = await api('POST', '/api/system/backups', { label: 'security_console' });
            toast(`Created backup ${bkp.filename}`, 'success');
            await renderBackupsTab();
          } catch (ex) {
            toast(ex.message, 'error');
            createBtn.disabled = false;
          }
        };
      }

      const langBtn = $('#sec-set-lang', stage);
      if (langBtn) {
        langBtn.onclick = async () => {
          const next = ErpI18n.lang === 'as' ? 'en' : 'as';
          await api('PUT', '/api/erp/settings/language', { lang: next });
          await ErpI18n.load(next);
          toast(`Default language saved as ${next === 'as' ? 'Assamese' : 'English'}`, 'success');
          await renderBackupsTab();
        };
      }

      $$('.bkp-verify', stage).forEach(btn => {
        btn.onclick = async () => {
          const fn = btn.dataset.file;
          btn.disabled = true;
          try {
            const r = await api('POST', '/api/erp/backups/verify', { filename: fn });
            const out = $('#bkp-verify-out', stage);
            const countsStr = Object.entries(r.counts || {}).map(([k, v]) => `${k}: ${v}`).join(' · ');
            out.innerHTML = `
              <div class="card" style="padding:12px 14px;background:${r.valid ? '#ecfdf5' : '#fef2f2'};border-color:${r.valid ? '#a7f3d0' : '#fecaca'}">
                <div><b>${r.valid ? 'Verification Passed' : 'Verification Failed'}:</b> <code>${esc(r.filename)}</code></div>
                <div style="font-size:12.5px;margin-top:4px">Integrity: <b>${esc(r.integrity_check)}</b> · FK Violations: <b>${r.foreign_key_violations}</b> · Size: <b>${r.size_kb} KB</b></div>
                <div style="font-size:12px;margin-top:4px;word-break:break-all">SHA-256: <code>${esc(r.sha256)}</code></div>
                ${countsStr ? `<div style="font-size:12px;margin-top:4px;color:var(--ink-2)">Rows: ${esc(countsStr)}</div>` : ''}
              </div>
            `;
            toast(r.valid ? 'Backup verified successfully.' : 'Backup integrity failed!', r.valid ? 'success' : 'error');
          } catch (ex) {
            toast(ex.message, 'error');
          } finally {
            btn.disabled = false;
          }
        };
      });

      $$('.bkp-restore', stage).forEach(btn => {
        btn.onclick = () => {
          const fn = btn.dataset.file;
          modal({
            title: 'Restore Verified Database Backup',
            icon: 'alert',
            size: 'sm',
            body: `
              <p style="margin:0 0 10px;font-size:13px">You are about to restore <code>${esc(fn)}</code>. A pre-restore safety backup will be created automatically before replacing live records.</p>
              <div class="fg" style="margin-bottom:10px">
                <label>Reason for Restore <span class="req">*</span></label>
                <input id="rst-reason" placeholder="e.g. Recovering from accidental bulk edit">
              </div>
              <div class="fg" style="margin-bottom:12px">
                <label>Type <code>RESTORE BACKUP</code> to confirm <span class="req">*</span></label>
                <input id="rst-phrase" placeholder="RESTORE BACKUP">
              </div>
              <div style="display:flex;justify-content:flex-end;gap:8px">
                <button type="button" class="btn btn-ghost" id="rst-cancel">Cancel</button>
                <button type="button" class="btn btn-danger" id="rst-go">${ic('refresh')} Restore Now</button>
              </div>
            `,
            onOpen: (form, close) => {
              $('#rst-cancel', form).onclick = () => close();
              $('#rst-go', form).onclick = async () => {
                const reason = $('#rst-reason', form).value.trim();
                const confirm_phrase = $('#rst-phrase', form).value.trim();
                const goBtn = $('#rst-go', form);
                goBtn.disabled = true;
                try {
                  const res = await api('POST', '/api/erp/backups/restore', { filename: fn, reason, confirm_phrase });
                  close();
                  toast(`Database restored from ${res.restored_from} (safety backup: ${res.safety_backup?.filename || ''})`, 'success', 6000);
                  await renderBackupsTab();
                } catch (ex) {
                  toast(ex.message, 'error');
                  goBtn.disabled = false;
                }
              };
            },
          });
        };
      });
    }

    async function renderPermissionsTab() {
      const data = await api('GET', '/api/erp/permissions');
      const roles = data.roles || [];
      const modules = data.modules || [];
      const actions = data.actions || [];
      const matrix = data.matrix || {};
      let selectedRole = roles[1]?.role_code || roles[0]?.role_code || 'principal';

      const drawRoleTable = () => {
        const rObj = roles.find(r => r.role_code === selectedRole) || roles[0];
        const rolePerms = matrix[selectedRole] || {};
        const editable = isAdmin && (selectedRole !== 'super_admin' || user.role === 'super_admin');
        stage.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px">
            <div>
              <h3 style="margin:0;font-size:15px">Module &amp; Action Permission Matrix (10 ERP Roles)</h3>
              <p class="muted" style="margin:2px 0 0;font-size:12.5px">${esc(rObj?.description || '')}</p>
            </div>
            <div style="display:flex;align-items:center;gap:8px">
              <label for="perm-role-sel" style="font-size:12.5px;font-weight:600">Role:</label>
              <select id="perm-role-sel" style="padding:6px 10px;border:1px solid var(--line);border-radius:8px">
                ${roles.map(r => `<option value="${esc(r.role_code)}" ${r.role_code === selectedRole ? 'selected' : ''}>${esc(r.role_label)} (${esc(r.scope_group)})</option>`).join('')}
              </select>
            </div>
          </div>
          ${!isAdmin ? '<div class="badge amber" style="margin-bottom:10px">Read-only Auditor View</div>' : ''}
          <div class="table-wrap">
            <table class="perm-matrix">
              <thead>
                <tr>
                  <th>ERP Module</th>
                  ${actions.map(a => `<th style="text-align:center;text-transform:capitalize">${esc(a)}</th>`).join('')}
                </tr>
              </thead>
              <tbody>
                ${modules.map(m => {
                  const allowedList = rolePerms[m.code] || [];
                  return `
                    <tr>
                      <td><strong>${esc(m.label)}</strong><small style="display:block;color:var(--muted)">${esc(m.code)}</small></td>
                      ${actions.map(a => {
                        const checked = allowedList.includes(a);
                        return `<td style="text-align:center"><input type="checkbox" class="perm-chk" data-mod="${esc(m.code)}" data-act="${esc(a)}" ${checked ? 'checked' : ''} ${editable ? '' : 'disabled'}></td>`;
                      }).join('')}
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        `;
        $('#perm-role-sel', stage).onchange = e => {
          selectedRole = e.target.value;
          drawRoleTable();
        };
        $$('.perm-chk', stage).forEach(chk => {
          chk.onchange = async () => {
            const mod = chk.dataset.mod;
            const act = chk.dataset.act;
            const allowed = chk.checked;
            try {
              await api('PUT', '/api/erp/permissions', {
                role_code: selectedRole, module_code: mod, action: act, allowed,
              });
              matrix[selectedRole] = matrix[selectedRole] || {};
              const arr = new Set(matrix[selectedRole][mod] || []);
              if (allowed) arr.add(act); else arr.delete(act);
              matrix[selectedRole][mod] = [...arr];
              toast(`Updated ${selectedRole} ${mod}:${act}`, 'success');
            } catch (ex) {
              chk.checked = !allowed;
              toast(ex.message, 'error');
            }
          };
        });
      };
      drawRoleTable();
    }

    let auditStatus = '';
    let auditQuery = '';
    let auditFrom = '';
    let auditTo = '';

    async function renderAuditTab() {
      const qs = new URLSearchParams({ page: String(auditPage), page_size: '25' });
      if (auditStatus) qs.set('status', auditStatus);
      if (auditQuery) qs.set('q', auditQuery);
      if (auditFrom) qs.set('date_from', auditFrom);
      if (auditTo) qs.set('date_to', auditTo);
      const res = await api('GET', `/api/erp/audit-logs?${qs.toString()}`);
      const items = res.items || [];
      const total = res.total || 0;
      const totalPages = Math.max(1, Math.ceil(total / 25));
      stage.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <input id="aud-q" value="${esc(auditQuery)}" placeholder="Search actor, summary, entity…" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px;min-width:220px">
            <select id="aud-st" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
              <option value="">All Statuses</option>
              <option value="SUCCESS" ${auditStatus === 'SUCCESS' ? 'selected' : ''}>SUCCESS</option>
              <option value="DENIED" ${auditStatus === 'DENIED' ? 'selected' : ''}>DENIED</option>
              <option value="FAILED" ${auditStatus === 'FAILED' ? 'selected' : ''}>FAILED</option>
            </select>
            <input id="aud-from" type="date" value="${esc(auditFrom)}" aria-label="From date" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
            <input id="aud-to" type="date" value="${esc(auditTo)}" aria-label="To date" style="padding:7px 10px;border:1px solid var(--line);border-radius:8px">
            <button type="button" class="btn btn-primary btn-sm" id="aud-go">${ic('search')} Filter</button>
          </div>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn btn-ghost btn-sm" id="aud-csv">${ic('download')} ${esc(ErpI18n.t('btn_export_csv', 'Export CSV'))}</button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Actor</th><th>Module / Action</th><th>Summary</th><th>Status</th><th>IP</th></tr></thead>
            <tbody>
              ${items.length ? items.map(r => `
                <tr>
                  <td style="white-space:nowrap;font-size:12px">${esc(fmtTs(r.created_at))}</td>
                  <td><b>${esc(r.actor_username)}</b><small style="display:block;color:var(--muted)">${esc(r.actor_role)}</small></td>
                  <td><code>${esc(r.module_code)}</code><div style="font-size:12px;font-weight:600">${esc(r.action)}</div></td>
                  <td style="font-size:12.5px">${esc(r.summary)}${r.reason ? `<div class="muted" style="font-size:11.5px">Reason: ${esc(r.reason)}</div>` : ''}</td>
                  <td><span class="badge ${r.status === 'DENIED' || r.status === 'FAILED' ? 'red' : 'green'}">${esc(r.status)}</span></td>
                  <td style="font-size:12px">${esc(r.ip_address || '—')}</td>
                </tr>
              `).join('') : '<tr><td colspan="6" class="muted">No audit events match the filter.</td></tr>'}
            </tbody>
          </table>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12.5px">
          <span class="muted">Total: ${total} event(s) · Page ${auditPage} of ${totalPages}</span>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn btn-ghost btn-sm" id="aud-prev" ${auditPage <= 1 ? 'disabled' : ''}>Prev</button>
            <button type="button" class="btn btn-ghost btn-sm" id="aud-next" ${auditPage >= totalPages ? 'disabled' : ''}>Next</button>
          </div>
        </div>
      `;
      $('#aud-go', stage).onclick = () => {
        auditQuery = $('#aud-q', stage).value.trim();
        auditStatus = $('#aud-st', stage).value;
        auditFrom = $('#aud-from', stage).value;
        auditTo = $('#aud-to', stage).value;
        auditPage = 1;
        renderAuditTab();
      };
      $('#aud-csv', stage).onclick = () => {
        const expQs = new URLSearchParams();
        if (auditStatus) expQs.set('status', auditStatus);
        if (auditQuery) expQs.set('q', auditQuery);
        if (auditFrom) expQs.set('date_from', auditFrom);
        if (auditTo) expQs.set('date_to', auditTo);
        window.PortalBridge.download(`/api/erp/audit-logs/export?${expQs.toString()}`, 'Fuleswari_EduPortal_Audit_Logs.csv');
      };
      $('#aud-prev', stage).onclick = () => { if (auditPage > 1) { auditPage--; renderAuditTab(); } };
      $('#aud-next', stage).onclick = () => { if (auditPage < totalPages) { auditPage++; renderAuditTab(); } };
    }

    async function renderSessionsTab() {
      const [sessRes, histRes] = await Promise.all([
        api('GET', '/api/erp/sessions'),
        api('GET', '/api/erp/login-history?page=1&page_size=30'),
      ]);
      const sessions = sessRes.items || [];
      const history = histRes.items || [];
      stage.innerHTML = `
        <h3 style="margin:0 0 8px;font-size:15px">Active Signed-In Sessions (${sessions.length})</h3>
        <div class="table-wrap" style="margin-bottom:18px">
          <table>
            <thead><tr><th>User</th><th>Role</th><th>IP / Device</th><th>Expires</th><th style="text-align:right">Action</th></tr></thead>
            <tbody>
              ${sessions.length ? sessions.map(s => `
                <tr>
                  <td><b>${esc(s.full_name)}</b> <small class="muted">@${esc(s.username)}</small></td>
                  <td><span class="badge indigo">${esc(s.role)}</span></td>
                  <td style="font-size:12px">${esc(s.ip_address || '—')}<div class="muted" style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.user_agent || '')}</div></td>
                  <td style="font-size:12px">${esc(fmtEpoch(s.expires_at))}</td>
                  <td style="text-align:right">
                    ${isAdmin ? `<button type="button" class="btn btn-danger btn-sm sess-rev" data-key="${esc(s.session_key)}">${esc(ErpI18n.t('btn_revoke', 'Revoke'))}</button>` : '<span class="muted">—</span>'}
                  </td>
                </tr>
              `).join('') : '<tr><td colspan="5" class="muted">No active sessions.</td></tr>'}
            </tbody>
          </table>
        </div>
        <h3 style="margin:0 0 8px;font-size:15px">Recent Authentication &amp; Access Events</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Username</th><th>Event</th><th>IP</th><th>Detail</th></tr></thead>
            <tbody>
              ${history.length ? history.map(h => `
                <tr>
                  <td style="font-size:12px;white-space:nowrap">${esc(fmtTs(h.created_at))}</td>
                  <td><b>${esc(h.username || 'anonymous')}</b> <small class="muted">${esc(h.role || '')}</small></td>
                  <td><span class="badge ${h.event_type === 'LOGIN_SUCCESS' || h.event_type === 'LOGOUT' ? 'green' : 'red'}">${esc(h.event_type)}</span></td>
                  <td style="font-size:12px">${esc(h.ip_address || '—')}</td>
                  <td style="font-size:12px">${esc(h.detail || '')}</td>
                </tr>
              `).join('') : '<tr><td colspan="5" class="muted">No login events recorded yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      $$('.sess-rev', stage).forEach(btn => {
        btn.onclick = async () => {
          try {
            await api('POST', '/api/erp/sessions/revoke', { session_key: btn.dataset.key });
            toast('Session revoked.', 'success');
            await renderSessionsTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      });
    }

    async function renderRecoveryTab() {
      const usersRes = await api('GET', '/api/users');
      const users = (usersRes.items || []).filter(u => u.active);
      stage.innerHTML = `
        <h3 style="margin:0 0 6px;font-size:15px">Controlled Password Recovery (Admin-Issued Reset Code)</h3>
        <p class="muted" style="margin:0 0 12px;font-size:12.5px">Reset codes are never displayed on the public login page. Issue a 10-minute 6-digit verification code here and share it directly with the verified user.</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:14px">
          <div class="fg" style="min-width:260px;margin:0">
            <label for="rec-user">Select Active Account</label>
            <select id="rec-user">
              ${users.map(u => `<option value="${u.id}">${esc(u.full_name)} (@${esc(u.username)} · ${esc(u.role)})</option>`).join('')}
            </select>
          </div>
          <button type="button" class="btn btn-primary" id="rec-gen">${ic('key')} ${esc(ErpI18n.t('btn_generate_otp', 'Generate 10-Min Reset Code'))}</button>
        </div>
        <div id="rec-out"></div>
      `;
      $('#rec-gen', stage).onclick = async () => {
        const uid = $('#rec-user', stage).value;
        if (!uid) return;
        const btn = $('#rec-gen', stage);
        btn.disabled = true;
        try {
          const r = await api('POST', `/api/erp/security/users/${uid}/reset-code`, {});
          $('#rec-out', stage).innerHTML = `
            <div class="card" style="padding:14px 16px;background:#ecfdf5;border-color:#a7f3d0">
              <div style="font-size:13px;color:#065f46"><b>One-Time Verification Code Issued for ${esc(r.full_name)} (@${esc(r.username)})</b></div>
              <div style="margin-top:8px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
                <code style="font-size:22px;font-weight:800;letter-spacing:4px;background:#fff;padding:6px 14px;border-radius:8px;border:1px solid #34d399;color:#047857">${esc(r.otp_code)}</code>
                <span class="muted" style="font-size:12.5px">Valid for 10 minutes · Single-use · Max 5 attempts</span>
              </div>
            </div>
          `;
          toast(`Reset code issued for @${r.username}`, 'success');
        } catch (ex) {
          toast(ex.message, 'error');
        } finally {
          btn.disabled = false;
        }
      };
    }

    async function renderQaReadinessTab() {
      const [qa, bndlRes] = await Promise.all([api('GET', '/api/erp/qa/readiness'), api('GET', '/api/erp/backups/bundles')]);
      const bundles = bndlRes.items || [];
      const db = qa.database || {};
      const rbac = qa.rbac || {};
      const va = qa.vault_audit || {};
      const csp = qa.csp_audit || {};
      stage.innerHTML = `
        <div class="grid g-4" style="margin-bottom:16px">
          <div class="stat"><div class="stat-top"><span>Release Status</span><span class="badge ${qa.production_ready ? 'green' : 'red'}">${qa.production_ready ? 'PRODUCTION READY' : 'ACTION NEEDED'}</span></div><b>${qa.production_ready ? 'PASS' : 'CHECK'}</b><small>Migrations: ${db.applied_migrations_count || 0} (missing: ${(db.missing_required_migrations || []).length})</small></div>
          <div class="stat"><div class="stat-top"><span>DB &amp; FKs</span>${ic('shield')}</div><b>${esc(db.integrity_check || 'ok')}</b><small>FK violations: ${db.foreign_key_violations || 0} · ${esc(db.journal_mode || 'wal')}</small></div>
          <div class="stat"><div class="stat-top"><span>Private Vault</span>${ic('lock')}</div><b>${va.verified_documents || 0} / ${va.total_documents || 0}</b><small>Corrupt/Missing: ${(va.missing_or_corrupt || []).length}</small></div>
          <div class="stat"><div class="stat-top"><span>CSP &amp; RBAC</span>${ic('check')}</div><b>${(csp.violations || []).length === 0 ? 'CSP CLEAN' : 'VIOLATIONS'}</b><small>${(csp.files_checked || []).length} files · ${rbac.roles_count || 10} roles</small></div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
          <div>
            <h3 style="margin:0;font-size:15px">Full Disaster Recovery Bundles (SQLite DB + Private Vault ZIP)</h3>
            <p class="muted" style="margin:2px 0 0;font-size:12.5px">Snapshots both relational records and SHA-256 vault attachments together (ERP-014).</p>
          </div>
          ${isAdmin ? `<button type="button" class="btn btn-primary btn-sm" id="qa-create-bndl">${ic('plus')} Create Full Recovery Bundle</button>` : ''}
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Bundle File</th><th>Size</th><th>Modified</th><th style="text-align:right">Actions</th></tr></thead>
            <tbody>
              ${bundles.length ? bundles.map(b => `<tr>
                <td><code>${esc(b.filename)}</code></td>
                <td>${esc(b.size_kb)} KB</td>
                <td>${esc(fmtTs(b.modified_at))}</td>
                <td style="text-align:right">
                  <button type="button" class="btn btn-ghost btn-sm qa-ver-bndl" data-file="${esc(b.filename)}">${ic('check')} Verify Bundle</button>
                </td>
              </tr>`).join('') : '<tr><td colspan="4" class="muted">No full recovery bundles created yet.</td></tr>'}
            </tbody>
          </table>
        </div>
      `;
      const createBtn = $('#qa-create-bndl', stage);
      if (createBtn) {
        createBtn.onclick = async () => {
          createBtn.disabled = true;
          try {
            const res = await api('POST', '/api/erp/backups/bundles', { label: 'manual_full' });
            toast(`Created bundle ${res.bundle?.filename || ''}`, 'success');
            await renderQaReadinessTab();
          } catch (ex) {
            toast(ex.message, 'error');
            createBtn.disabled = false;
          }
        };
      }
      $$('.qa-ver-bndl', stage).forEach(btn => {
        btn.onclick = async () => {
          btn.disabled = true;
          try {
            const res = await api('POST', '/api/erp/backups/bundles/verify', { filename: btn.dataset.file });
            toast(`${res.filename}: valid=${res.valid}, vault=${res.vault_files_verified} verified`, res.valid ? 'success' : 'error', 5000);
          } catch (ex) {
            toast(ex.message, 'error');
          } finally {
            btn.disabled = false;
          }
        };
      });
    }

    async function renderMfaTab() {
      const st = await api('GET', '/api/erp/security/mfa/status');
      stage.innerHTML = `
        <div class="card" style="padding:16px">
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:10px">
            <div>
              <h3 style="margin:0;font-size:15.5px">Privileged Account Two-Factor Authentication (TOTP 2FA)</h3>
              <p class="muted" style="margin:2px 0 0;font-size:12.5px">Protects ${esc(user.username)} (${esc(user.role)}) with a 6-digit RFC 6238 authenticator code + 6 single-use recovery codes.</p>
            </div>
            <span class="badge ${st.enabled ? 'green' : 'amber'}">${st.enabled ? '✓ 2FA ENABLED' : '○ NOT ENABLED'}</span>
          </div>
          ${st.enabled ? `
            <p style="font-size:13px;color:#334155">Verified at: <b>${esc(st.verified_at || '—')}</b> · Unused recovery codes: <b>${st.recovery_codes_remaining || 0} / 6</b></p>
            <div class="fg" style="max-width:340px;margin-top:10px">
              <label for="mfa-disable-pw">Current Password (required to disable 2FA)</label>
              <input id="mfa-disable-pw" type="password" autocomplete="current-password" placeholder="Enter your current password">
            </div>
            <button type="button" class="btn btn-danger-outline btn-sm" id="mfa-disable-btn">${ic('lock')} Disable 2FA</button>
          ` : `
            <p style="font-size:13px;color:#475569">Use any standard authenticator app (Google Authenticator, Aegis, Microsoft Authenticator) to enroll this privileged account.</p>
            <button type="button" class="btn btn-primary btn-sm" id="mfa-start-btn">${ic('shield')} Enable Two-Factor Authentication</button>
            <div id="mfa-enroll-box" style="margin-top:14px"></div>
          `}
        </div>`;
      window.hydrateIcons(stage);

      const startBtn = $('#mfa-start-btn', stage);
      if (startBtn) {
        startBtn.onclick = async () => {
          startBtn.disabled = true;
          try {
            const setup = await api('POST', '/api/erp/security/mfa/setup', {});
            const box = $('#mfa-enroll-box', stage);
            box.innerHTML = `
              <div style="padding:14px;border-radius:10px;border:1px solid #c7d2fe;background:#eef2ff">
                <p style="margin:0 0 8px;font-size:13px"><b>Step 1:</b> Add this secret key to your authenticator app (Time-based, 6 digits, 30s):</p>
                <div style="padding:8px 12px;background:#fff;border-radius:8px;border:1px solid #cbd5e1;font-family:monospace;font-size:14px;word-break:break-all"><b>${esc(setup.secret)}</b></div>
                <p class="muted" style="margin:6px 0 10px;font-size:11.5px;word-break:break-all">URI: <code>${esc(setup.otpauth_uri)}</code></p>
                <div class="fg" style="max-width:260px">
                  <label for="mfa-verify-code"><b>Step 2:</b> Enter 6-digit code from app</label>
                  <input id="mfa-verify-code" inputmode="numeric" maxlength="6" placeholder="123456">
                </div>
                <button type="button" class="btn btn-success btn-sm" id="mfa-verify-btn">${ic('check')} Verify &amp; Activate 2FA</button>
              </div>`;
            $('#mfa-verify-btn', box).onclick = async () => {
              const code = ($('#mfa-verify-code', box).value || '').trim();
              try {
                const res = await api('POST', '/api/erp/security/mfa/verify', { code });
                toast('Two-factor authentication activated!', 'success');
                stage.innerHTML = `
                  <div class="card" style="padding:16px;border-color:#86efac;background:#f0fdf4">
                    <h3 style="margin:0 0 6px;color:#166534">Save Your 6 Single-Use Recovery Codes</h3>
                    <p style="margin:0 0 10px;font-size:13px">Store these offline securely. Each code works once if you lose your authenticator device and will not be shown again.</p>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin-bottom:12px">
                      ${(res.recovery_codes || []).map(c => `<code style="padding:8px;background:#fff;border:1px solid #bbf7d0;border-radius:8px;text-align:center;font-weight:700">${esc(c)}</code>`).join('')}
                    </div>
                    <button type="button" class="btn btn-primary btn-sm" id="mfa-done-btn">Done</button>
                  </div>`;
                $('#mfa-done-btn', stage).onclick = () => renderMfaTab();
              } catch (ex) {
                toast(ex.message, 'error');
              }
            };
          } catch (ex) {
            toast(ex.message, 'error');
            startBtn.disabled = false;
          }
        };
      }

      const disBtn = $('#mfa-disable-btn', stage);
      if (disBtn) {
        disBtn.onclick = async () => {
          const pw = $('#mfa-disable-pw', stage).value;
          if (!pw) { toast('Enter your current password to disable 2FA.', 'error'); return; }
          const ok = await B.confirmBox('Disable Two-Factor Auth', 'Remove TOTP 2FA protection from this privileged account and revoke other active sessions?', 'Disable 2FA', 'alert');
          if (!ok) return;
          try {
            await api('POST', '/api/erp/security/mfa/disable', { current_password: pw });
            toast('Two-factor authentication disabled.', 'info');
            await renderMfaTab();
          } catch (ex) {
            toast(ex.message, 'error');
          }
        };
      }
    }

    $$('#sec-tabs .erp-tab', el).forEach(btn => {
      btn.onclick = () => {
        activeTab = btn.dataset.tab;
        renderTab();
      };
    });

    await renderTab();
  }

  window.renderSecuritySettingsPage = renderSecuritySettingsPage;
})();
