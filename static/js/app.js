/* Fuleswari Girls’ HS School – Timetable Manager front-end (vanilla JS SPA) */
(() => {
  'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const ic = (n, c) => window.icon(n, c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const STAFF = ['super_admin', 'principal', 'academic', 'office'];
  const EDITORS = ['super_admin', 'principal', 'academic'];
  const TT_EDITORS = ['super_admin', 'academic'];
  const ADMIN_ROLES = ['super_admin', 'principal'];
  const AUDIT_READERS = ['super_admin', 'principal', 'auditor'];
  const OFFICE_PORTAL_ROLES = ['office', 'super_admin', 'pm_poshan', 'librarian', 'student', 'parent', 'auditor'];
  const state = { user: null, meta: null, cleanup: null, tt: JSON.parse(sessionStorage.getItem('tt-view') || '{"mode":"section","genMode":"manual"}') };

  const ROLES = [
    { id: 'principal', label: 'Principal', full: 'Principal', icon: 'shield', primary: true },
    { id: 'academic', label: 'Academic', full: 'Academic In-Charge', icon: 'clipboard', primary: true },
    { id: 'office', label: 'Office', full: 'Office Staff', icon: 'briefcase', primary: true },
    { id: 'teacher', label: 'Teacher', full: 'Teacher', icon: 'book', primary: true },
    { id: 'super_admin', label: 'Super Admin', full: 'Super Administrator', icon: 'shield' },
    { id: 'pm_poshan', label: 'PM POSHAN', full: 'PM POSHAN', icon: 'meal' },
    { id: 'librarian', label: 'Librarian', full: 'Librarian', icon: 'book' },
    { id: 'student', label: 'Student', full: 'Student', icon: 'user' },
    { id: 'parent', label: 'Parent', full: 'Parent / Guardian', icon: 'users' },
    { id: 'auditor', label: 'Auditor', full: 'Auditor / Inspector', icon: 'search' },
  ];
  const PALETTE = ['#6366f1', '#0ea5e9', '#14b8a6', '#f59e0b', '#ec4899', '#8b5cf6', '#ef4444', '#22c55e', '#f97316', '#0891b2'];
  const colorFor = s => PALETTE[[...String(s)].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length];
  const initials = n => String(n).replace(/^(Dr|Mr|Mrs|Ms)\.?\s+/i, '').split(/\s+/).map(w => w[0]).slice(0, 2).join('').toUpperCase();
  const can = roles => roles.includes(state.user?.role);

  /* ------------------------------------------------------------------ WORD OF THE DAY & SIGNIFICANCE OF THE DAY */
  const WORDS_OF_THE_DAY = [
    {
      word: 'Alacrity',
      phonetic: '/əˈlæk.rɪ.ti/ · Noun',
      meaning: 'Brisk and cheerful readiness; eager willingness to learn, teach, or act.',
      usage: 'The students and faculty participated in the morning assembly and science exhibition with infectious alacrity.',
    },
    {
      word: 'Veracity',
      phonetic: '/vəˈræs.ɪ.ti/ · Noun',
      meaning: 'Conformity to facts; accuracy, truthfulness, and reliability of knowledge.',
      usage: 'Good scholarship trains students to test the veracity of every hypothesis through careful observation.',
    },
    {
      word: 'Erudite',
      phonetic: '/ˈɛr.ʊ.daɪt/ · Adjective',
      meaning: 'Having or showing deep, extensive knowledge and scholarship acquired through study and reading.',
      usage: 'The erudite teacher inspired her Higher Secondary class to explore literature and science beyond the textbook.',
    },
    {
      word: 'Perspicacious',
      phonetic: '/ˌpɜː.spɪˈkeɪ.ʃəs/ · Adjective',
      meaning: 'Having a ready insight into and keen understanding of complex matters; mentally sharp and discerning.',
      usage: 'The Academic In-Charge’s perspicacious planning ensured a clash-free timetable for every section.',
    },
    {
      word: 'Equanimity',
      phonetic: '/ˌɛk.wəˈnɪm.ɪ.ti/ · Noun',
      meaning: 'Mental calmness, composure, and evenness of temper, especially during busy academic schedules.',
      usage: 'Throughout the examination week, the Principal guided both staff and students with admirable equanimity.',
    },
    {
      word: 'Assiduous',
      phonetic: '/əˈsɪd.ju.əs/ · Adjective',
      meaning: 'Showing great care, perseverance, and persistent attention to detail in one’s studies or duties.',
      usage: 'Through assiduous study and regular classroom engagement, the Class XII batch achieved outstanding results.',
    },
    {
      word: 'Sagacity',
      phonetic: '/səˈɡæs.ɪ.ti/ · Noun',
      meaning: 'Acuteness of mental discernment, sound judgment, and farsighted wisdom.',
      usage: 'With remarkable sagacity, our educators balance rigorous academics with creative and sporting activities.',
    },
    {
      word: 'Eloquent',
      phonetic: '/ˈɛl.ə.kwənt/ · Adjective',
      meaning: 'Fluent, persuasive, and expressive in speaking or writing.',
      usage: 'The head girl delivered an eloquent speech celebrating the dedication of all teachers in the school.',
    },
    {
      word: 'Resilience',
      phonetic: '/rɪˈzɪl.i.əns/ · Noun',
      meaning: 'The capacity to recover quickly from difficulties and adapt positively in the face of challenges.',
      usage: 'Higher secondary education builds not only academic mastery but also lifelong intellectual resilience.',
    },
    {
      word: 'Magnanimous',
      phonetic: '/mæɡˈnæn.ɪ.məs/ · Adjective',
      meaning: 'Generous, noble-spirited, and supportive toward peers and learners.',
      usage: 'True education teaches young minds to be rigorous in thought and magnanimous in character.',
    },
  ];

  const SPECIAL_DAYS = {
    '1-12': {
      title: 'National Youth Day (Swami Vivekananda Jayanti)',
      significance: 'Celebrates the birth anniversary of Swami Vivekananda and his call to youth to build character, strength, and service through education.',
    },
    '1-24': {
      title: 'International Day of Education & National Girl Child Day',
      significance: 'Honours the transformative role of inclusive education and celebrates the achievements and empowerment of girls across every school.',
    },
    '1-26': {
      title: 'Republic Day of India',
      significance: 'Commemorates the adoption of the Constitution of India on 26 January 1950, upholding justice, liberty, equality, and fraternity.',
    },
    '2-28': {
      title: 'National Science Day',
      significance: 'Marks the discovery of the Raman Effect by Sir C. V. Raman in 1928, inspiring scientific temper and curiosity in classrooms.',
    },
    '3-8': {
      title: 'International Women’s Day',
      significance: 'Celebrates the academic, social, cultural, and scientific achievements of women and girls worldwide.',
    },
    '8-15': {
      title: 'Independence Day of India',
      significance: 'Honours the freedom fighters and educators who envisioned an independent, democratic, and knowledge-driven nation.',
    },
    '9-5': {
      title: 'Teachers’ Day (Dr. Sarvepalli Radhakrishnan Jayanti)',
      significance: 'Dedicated to teachers whose mentorship illuminates the path of knowledge and character for every student.',
    },
    '9-8': {
      title: 'International Literacy Day',
      significance: 'Highlights the vital importance of literacy and universal education as the foundation of human dignity.',
    },
    '10-15': {
      title: 'World Students’ Day (Dr. A. P. J. Abdul Kalam Jayanti)',
      significance: 'Celebrates the birth anniversary of Dr. A. P. J. Abdul Kalam, the beloved teacher and scientist who inspired students to dream big.',
    },
    '11-11': {
      title: 'National Education Day',
      significance: 'Commemorates Maulana Abul Kalam Azad, independent India’s first Minister of Education, who championed universal schooling and higher learning.',
    },
    '11-14': {
      title: 'Children’s Day (Bal Diwas)',
      significance: 'Celebrated across schools in India to honour children’s curiosity, joy of learning, and bright potential.',
    },
    '11-17': {
      title: 'International Students’ Day',
      significance: 'Observed globally on 17 November to celebrate student solidarity, academic freedom, multicultural learning, and the transformative power of youth in education.',
    },
    '12-22': {
      title: 'National Mathematics Day (Srinivasa Ramanujan Jayanti)',
      significance: 'Honours the mathematical genius Srinivasa Ramanujan and inspires analytical reasoning across every classroom.',
    },
  };

  const WEEKDAY_SIGNIFICANCE = [
    {
      title: 'Sunday · Day of Reflection & Preparation',
      significance: 'Dedicated to intellectual renewal, reading, and preparing purposeful goals for the upcoming school week.',
    },
    {
      title: 'Monday · Academic Momentum & Foundation Day',
      significance: 'Marks the fresh beginning of the school week—setting clear learning goals across Science, Commerce, and Humanities.',
    },
    {
      title: 'Tuesday · Day of Inquiry & Scientific Temper',
      significance: 'Celebrates curiosity, laboratory discovery, and critical thinking across every classroom and subject.',
    },
    {
      title: 'Wednesday · Mid-Week Collaborative Learning Day',
      significance: 'Highlights teamwork between teachers and students, connecting classroom theory with practical understanding.',
    },
    {
      title: 'Thursday · Guruvar — Day of Wisdom & Mentorship',
      significance: 'Traditionally associated with knowledge and mentorship, honouring the bond between teachers and learners.',
    },
    {
      title: 'Friday · Literary, Cultural & Creative Expression Day',
      significance: 'Celebrates language, eloquent communication, arts, and well-rounded personal growth.',
    },
    {
      title: 'Saturday · Weekly Review, Sports & Co-Curricular Day',
      significance: 'Dedicated to consolidating weekly lessons, physical education, and joyful brain-break activities.',
    },
  ];

  function getDailyBriefing(offset = 0) {
    const now = new Date();
    const dayOfYear = Math.floor((now - new Date(now.getFullYear(), 0, 0)) / 86400000);
    const wordObj = WORDS_OF_THE_DAY[(dayOfYear + offset) % WORDS_OF_THE_DAY.length];
    const key = `${now.getMonth() + 1}-${now.getDate()}`;
    const dateFormatted = now.toLocaleDateString(undefined, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    });
    const special = SPECIAL_DAYS[key] || WEEKDAY_SIGNIFICANCE[now.getDay()];
    return {
      dateFormatted,
      word: wordObj.word,
      phonetic: wordObj.phonetic,
      meaning: wordObj.meaning,
      usage: wordObj.usage,
      dayTitle: special.title,
      daySignificance: special.significance,
    };
  }

  function dailyCardsHTML() {
    const d = getDailyBriefing(state.wordOffset || 0);
    return `
      <div class="grid g-2 mt">
        <div class="card" style="background:linear-gradient(135deg,#eef2ff 0%,#f5f3ff 100%);border-color:#c7d2fe">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap">
            <span class="badge indigo">${ic('book')} WORD OF THE DAY</span>
            <div style="display:flex;align-items:center;gap:8px">
              <small class="muted" style="font-weight:600">${esc(d.phonetic)}</small>
              <button type="button" class="btn btn-ghost btn-sm" data-next-word style="height:26px;padding:0 8px;font-size:11.5px">
                ${ic('refresh')} Next Word
              </button>
            </div>
          </div>
          <h3 style="font-size:21px;font-weight:800;color:#4338ca;margin-bottom:6px">“${esc(d.word)}”</h3>
          <p style="margin:0 0 8px;color:#1e293b;font-size:13.5px"><b>Meaning:</b> ${esc(d.meaning)}</p>
          <div style="padding:8px 12px;background:rgba(255,255,255,.88);border-left:3px solid #4f46e5;border-radius:6px;font-size:13px;color:#334155">
            <b>Use in a sentence:</b> <i>“${esc(d.usage)}”</i>
          </div>
        </div>

        <div class="card" style="background:linear-gradient(135deg,#fffbeb 0%,#fef3c7 100%);border-color:#fde68a">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap">
            <span class="badge amber">${ic('star')} SIGNIFICANCE OF THE DAY</span>
            <small style="color:#92400e;font-weight:700;font-size:12px">${esc(d.dateFormatted)}</small>
          </div>
          <h3 style="font-size:18px;font-weight:800;color:#92400e;margin-bottom:6px">${esc(d.dayTitle)}</h3>
          <p style="margin:0;color:#78350f;font-size:13.5px;line-height:1.55">${esc(d.daySignificance)}</p>
        </div>
      </div>
    `;
  }

  function showDailyBriefingModal() {
    const d = getDailyBriefing(state.wordOffset || 0);
    modal({
      title: `Daily Assembly Briefing · ${d.dateFormatted}`,
      icon: 'star',
      size: 'lg',
      submitText: 'Continue to Dashboard',
      onSubmit: async () => true,
      body: `
        <div style="display:grid;gap:14px">
          <div style="padding:16px;border-radius:14px;background:linear-gradient(135deg,#fffbeb,#fef3c7);border:1px solid #fde68a">
            <div style="margin-bottom:6px">
              <span class="badge amber">${ic('star')} SIGNIFICANCE OF THE DAY (${esc(d.dateFormatted)})</span>
            </div>
            <h4 style="font-size:17px;font-weight:800;color:#92400e;margin-bottom:6px">${esc(d.dayTitle)}</h4>
            <p style="margin:0;color:#78350f;font-size:13.5px;line-height:1.55">${esc(d.daySignificance)}</p>
          </div>

          <div style="padding:16px;border-radius:14px;background:linear-gradient(135deg,#eef2ff,#f5f3ff);border:1px solid #c7d2fe">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
              <span class="badge indigo">${ic('book')} WORD OF THE DAY</span>
              <span class="muted" style="font-size:12px;font-weight:600">${esc(d.phonetic)}</span>
            </div>
            <h3 style="font-size:22px;font-weight:800;color:#4338ca;margin-bottom:6px">“${esc(d.word)}”</h3>
            <p style="margin:0 0 8px;color:#1e293b;font-size:13.5px"><b>Meaning:</b> ${esc(d.meaning)}</p>
            <p style="margin:0;padding:8px 12px;background:#ffffff;border-left:3px solid #4f46e5;border-radius:6px;font-style:italic;color:#334155;font-size:13px">
              <b>Use in a sentence:</b> “${esc(d.usage)}”
            </p>
          </div>
        </div>
      `,
    });
  }

  function syncSchoolNameUI(schoolName) {
    if (!schoolName) return;
    if (state.meta) state.meta.school = schoolName;
    const sbStrong = $('#sb-school-name') || $('.sb-brand strong');
    if (sbStrong) {
      sbStrong.textContent = schoolName;
      sbStrong.title = schoolName;
    }
    const topName = $('#top-school-name');
    if (topName) topName.textContent = schoolName;
    const loginH1 = $('#login-school-h1');
    if (loginH1) loginH1.innerHTML = `${esc(schoolName)}<br><span>Fuleswari EduPortal – Integrated School ERP</span>`;
    document.title = `${schoolName} · Fuleswari EduPortal`;
  }

  function openRenameSchoolModal() {
    if (!can(EDITORS)) return;
    const currentName = state.meta?.school || 'Fuleswari Girls’ HS School, Sivasagar';
    modal({
      title: 'Rewrite School Name',
      icon: 'school',
      size: 'sm',
      submitText: 'Save School Name',
      body: `
        <div class="form-grid">
          <div class="fg full">
            <label>School Name <span class="req">*</span></label>
            <input name="school" value="${esc(currentName)}" required maxlength="120" placeholder="Enter school name">
            <div class="hint">Stored permanently and shown on login, headers, dashboards &amp; Excel exports.</div>
          </div>
        </div>
      `,
      onSubmit: async f => {
        const r = await api('PUT', '/api/settings/school', { school: f.school.value.trim() });
        syncSchoolNameUI(r.school);
        toast(`School name updated to ${r.school}.`, 'success');
        router();
      },
    });
  }

  /* ------------------------------------------------------------------ API */
  async function api(method, url, body) {
    const opt = { method, credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } };
    if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
    let res;
    try { res = await fetch(url, opt); } catch { throw new Error('Network error – is the server running?'); }
    let data = {};
    try { data = await res.json(); } catch { /* empty */ }
    if (res.status === 401 && state.user && !url.endsWith('/login')) {
      state.user = null; showLogin(); toast('Your session has expired. Please sign in again.', 'warn');
    }
    if (!res.ok) { const e = new Error(data.error || `Request failed (${res.status})`); e.status = res.status; e.data = data; throw e; }
    return data;
  }

  async function openExportGovernanceModal(exportUrl, label, triggerBtn) {
    let gov = null;
    try {
      gov = await api('GET', '/api/export/governance');
    } catch (_) {
      await download(exportUrl, triggerBtn);
      return;
    }
    const isOff = !!gov.is_official;
    const body = `
      <div style="margin-bottom:12px;padding:12px 14px;border-radius:10px;border:1px solid ${isOff ? '#86efac' : '#fecaca'};background:${isOff ? '#ecfdf5' : '#fef2f2'}">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px">
          <span class="badge ${isOff ? 'green' : 'red'}">${esc(gov.status_badge || (isOff ? 'OFFICIAL PUBLISHED' : 'DRAFT / NOT OFFICIAL'))}</span>
          <span class="badge indigo">${esc(gov.session_name || 'Current Session')}</span>
        </div>
        <div style="font-size:13px;color:${isOff ? '#065f46' : '#991b1b'};font-weight:600">${esc(gov.banner_text || '')}</div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:12.5px">
        <div><span class="muted">School</span><div><b>${esc(gov.school_name || 'Fuleswari Girls HS School')}</b></div></div>
        <div><span class="muted">Timetable Version</span><div><b>${esc(gov.version_name || 'Active Workspace')} (${esc(gov.state || 'DRAFT')})</b></div></div>
        <div><span class="muted">Approved By</span><div><b>${esc(gov.approved_by || 'Pending Principal Approval')}</b></div></div>
        <div><span class="muted">Approval / Publication</span><div><b>${esc(gov.published_at || gov.approved_at || 'Not Published')}</b></div></div>
      </div>
      <p class="muted" style="font-size:12px;margin-top:12px">
        ${isOff ? 'Every exported PDF & Excel sheet stamps the official Principal clearance seal, academic session, and version footer.' : 'This timetable is not officially published by the Principal yet. Exported files will be stamped "DRAFT / NOT OFFICIAL".'}
      </p>
    `;
    modal({
      title: `Export Governance Preview — ${label || 'Timetable'}`,
      body,
      okText: isOff ? 'Download Official File' : 'Download DRAFT File',
      okCls: isOff ? 'btn-success' : 'btn-primary',
      onOk: async m => {
        const dlBtn = $('#m-ok', m);
        await download(exportUrl, dlBtn);
        return true;
      },
    });
  }

  async function download(url, btn) {
    if (btn) { btn.disabled = true; btn.dataset.html = btn.innerHTML; btn.innerHTML = `<span class="spinner" style="display:block;border-color:rgba(79,70,229,.25);border-top-color:#4f46e5"></span> Preparing…`; }
    try {
      const res = await fetch(url, { credentials: 'same-origin' });
      if (!res.ok) { let m; try { m = (await res.json()).error; } catch { /* */ } throw new Error(m || 'Download failed'); }
      const blob = await res.blob();
      const m = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = m ? m[1] : 'timetable.xlsx';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      toast(`Downloaded ${a.download}`, 'success');
      window.SmartOwl?.flashFeedback({ state: 'success', title: 'Export Downloaded', message: a.download });
    } catch (e) { toast(e.message, 'error'); }
    finally { if (btn) { btn.disabled = false; btn.innerHTML = btn.dataset.html; } }
  }

  /* ------------------------------------------------------------------ UI helpers */
  function toast(msg, type = 'info', ms = 3800) {
    const norm = { ok: 'success', err: 'error', warning: 'warn' }[type] || type;
    const t = document.createElement('div');
    t.className = `toast ${norm}`;
    t.innerHTML = ic({ success: 'check', error: 'alert', warn: 'alert' }[norm] || 'info');
    const body = document.createElement('div');
    body.textContent = String(msg == null ? '' : msg);
    t.appendChild(body);
    $('#toasts').appendChild(t);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 300); }, ms);
  }

  let _activeModalClose = null;

  function modal(opts, legacyBody) {
    if (opts === null) {
      closeModal();
      return null;
    }
    const cfg = typeof opts === 'string' ? { title: opts, body: legacyBody || '' } : (opts || {});
    const {
      title = '', icon = 'edit', body = '', submitText = 'Save', onSubmit = null,
      size = '', danger = false, hideCancel = false, closeText = 'Cancel', onOpen = null, onClose = null,
    } = cfg;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const titleId = `modal-title-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
    const bg = document.createElement('div');
    bg.className = 'modal-bg';
    const footerHtml = onSubmit
      ? `<div class="modal-f">${hideCancel ? '' : `<button type="button" class="btn btn-ghost" data-close>${esc(closeText)}</button>`}
        <button type="submit" class="btn ${danger ? 'btn-solid-danger' : 'btn-primary'}"><span class="btn-label">${submitText}</span><span class="spinner"></span></button></div>`
      : (hideCancel && closeText ? `<div class="modal-f"><button type="button" class="btn btn-ghost" data-close>${esc(closeText)}</button></div>` : '');
    const tag = onSubmit ? 'form' : 'div';
    const tagAttrs = onSubmit ? 'novalidate' : '';
    bg.innerHTML = `<${tag} class="modal ${size}" role="dialog" aria-modal="true" aria-labelledby="${titleId}" ${tagAttrs}>
      <div class="modal-h"><div class="mi">${ic(icon)}</div><h3 id="${titleId}">${esc(title)}</h3>
        <button type="button" class="icon-btn" data-close aria-label="Close">${ic('x')}</button></div>
      <div class="modal-b"><div class="modal-err" role="alert"></div>${body}</div>
      ${footerHtml}
    </${tag}>`;
    $('#modal-root').appendChild(bg);
    const dlg = $('.modal', bg), err = $('.modal-err', bg);
    window.ErpUiKit?.bindAccessibleLabels(dlg);
    let closed = false;
    const focusables = () => [...dlg.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])')];
    const onKey = e => {
      if (e.key === 'Escape') { close(); return; }
      if (e.key === 'Tab') {
        const list = focusables();
        if (!list.length) return;
        const first = list[0], last = list[list.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    function close() {
      if (closed) return; closed = true;
      if (_activeModalClose === close) _activeModalClose = null;
      document.removeEventListener('keydown', onKey);
      bg.classList.add('closing'); setTimeout(() => bg.remove(), 200);
      if (previousFocus && previousFocus.isConnected) { setTimeout(() => previousFocus.focus(), 10); }
      onClose && onClose();
    }
    _activeModalClose = close;
    const showError = msg => { err.innerHTML = esc(msg); err.classList.remove('show'); void err.offsetWidth; err.classList.add('show'); };
    document.addEventListener('keydown', onKey);
    bg.addEventListener('mousedown', e => { if (e.target === bg) close(); });
    $$('[data-close]', bg).forEach(b => (b.onclick = close));
    if (onSubmit) {
      dlg.onsubmit = async e => {
        e.preventDefault();
        if (window.ErpUiKit && !window.ErpUiKit.validateFormInline(dlg)) {
          showError('Please complete all required fields highlighted below.');
          return;
        }
        const btn = $('button[type=submit]', dlg);
        btn.classList.add('loading'); btn.disabled = true; err.classList.remove('show');
        try { if ((await onSubmit(dlg)) !== false) close(); }
        catch (ex) { showError(ex.message); }
        finally { btn.classList.remove('loading'); btn.disabled = false; }
      };
    }
    setTimeout(() => { const f = $('.modal-b input:not([type=checkbox]):not([type=hidden]), .modal-b select, .modal-b textarea', dlg); (f || focusables()[0])?.focus(); }, 60);
    onOpen && onOpen(dlg, close);
    return { form: dlg, close, showError };
  }

  function openModal({ title, icon = 'info', size = '', body = '', okText = 'OK', onOk = null, hideCancel = false, danger = false, onOpen, onClose } = {}) {
    return modal({
      title,
      icon,
      size,
      body,
      danger,
      hideCancel: Boolean(hideCancel),
      closeText: onOk ? 'Cancel' : (okText || 'Close'),
      submitText: okText || 'Confirm',
      onSubmit: onOk ? async form => { await onOk(form); } : null,
      onOpen,
      onClose,
    });
  }

  function closeModal() {
    if (typeof _activeModalClose === 'function') {
      _activeModalClose();
    }
  }

  function confirmBox(title, message, okText = 'Delete', icon = 'trash') {
    return new Promise(resolve => {
      let ok = false;
      modal({ title, icon, size: 'sm', body: `<p class="erp-confirm-msg">${message}</p>`, submitText: okText, danger: okText === 'Delete' || okText === 'Clear',
        onSubmit: async () => { ok = true; }, onClose: () => resolve(ok) });
    });
  }

  function renderLoading(msg = 'Loading data...') {
    return `<div class="erp-loading" role="status" aria-live="polite"><span class="spinner"></span><span>${esc(msg)}</span></div>`;
  }

  function renderEmpty({ icon = 'info', title = 'No records found', text = '', actionHtml = '' } = {}) {
    return `<div class="erp-empty"><div class="owl-empty-badge" data-owl-empty style="margin-bottom:6px"></div>${ic(icon)}<h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ''}${actionHtml}</div>`;
  }

  function renderAlert(type = 'info', title = '', text = '') {
    const ico = { success: 'check', warn: 'alert', error: 'alert', info: 'info' }[type] || 'info';
    return `<div class="erp-alert ${esc(type)}" role="${type === 'error' ? 'alert' : 'status'}">${ic(ico)}<div>${title ? `<strong>${esc(title)}</strong> ` : ''}${esc(text)}</div></div>`;
  }

  function renderPager({ page = 1, totalPages = 1, totalItems = 0, pageSize = null, idPrefix = 'pg' } = {}) {
    if (totalPages <= 1 && totalItems <= 10) return '';
    const szHtml = pageSize
      ? `<label class="erp-pager-sz-lbl"><span>Rows:</span><select id="${esc(idPrefix)}-size" class="erp-pager-size" aria-label="Rows per page">${[10, 15, 25, 50].map(n => `<option value="${n}" ${Number(pageSize) === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`
      : '';
    return `<div class="erp-pager">
      <span>Page <strong>${page}</strong> of <strong>${Math.max(1, totalPages)}</strong> (${totalItems} record${totalItems === 1 ? '' : 's'})</span>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        ${szHtml}
        <button type="button" class="btn btn-sm" id="${esc(idPrefix)}-prev" ${page <= 1 ? 'disabled' : ''}>Previous</button>
        <button type="button" class="btn btn-sm" id="${esc(idPrefix)}-next" ${page >= totalPages ? 'disabled' : ''}>Next</button>
      </div>
    </div>`;
  }

  function formData(form) {
    const o = {};
    $$('input[name], select[name], textarea[name]', form).forEach(el => {
      if (el.closest('.hidden')) return;
      if (el.type === 'radio') {
        if (el.checked) o[el.name] = el.value;
        return;
      }
      o[el.name] = el.type === 'checkbox' ? el.checked : el.value;
    });
    return o;
  }

  function countUp(el, to, ms = 900) {
    const start = performance.now();
    const step = now => {
      const p = Math.min(1, (now - start) / ms);
      el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3))).toLocaleString();
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /* confetti */
  function fireConfetti() {
    const cv = $('#confetti'), ctx = cv.getContext('2d');
    cv.width = innerWidth; cv.height = innerHeight;
    const colors = ['#6366f1', '#ec4899', '#f59e0b', '#10b981', '#06b6d4', '#a855f7'];
    const parts = Array.from({ length: 180 }, () => ({
      x: innerWidth / 2 + (Math.random() - .5) * 200, y: innerHeight * .45, vx: (Math.random() - .5) * 16,
      vy: -Math.random() * 16 - 6, s: Math.random() * 8 + 4, r: Math.random() * 6, vr: (Math.random() - .5) * .3,
      c: colors[Math.floor(Math.random() * colors.length)], life: 0,
    }));
    let frame = 0;
    (function tick() {
      ctx.clearRect(0, 0, cv.width, cv.height);
      parts.forEach(p => {
        p.vy += .35; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c;
        ctx.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); ctx.restore();
      });
      if (++frame < 200) requestAnimationFrame(tick); else ctx.clearRect(0, 0, cv.width, cv.height);
    })();
  }

  /* ------------------------------------------------------------------ LOGIN & REGISTER */
  let loginRole = 'principal';
  let authMode = 'login';
  let lampIsOn = false;
  let officeSelectionState = { roles: [], selectedCode: '' };
  let loginOwl = null;
  let orvOwl = null;

  function syncLoginOwlMount(playWelcome = true) {
    const host = $('#login-owl-showcase');
    const wrap = $('.login-wrap');
    const isOffice = loginRole === 'office';
    wrap?.classList.toggle('office-login-theme', isOffice);
    if (!host || !window.SmartOwl) return;
    const headTxt = isOffice ? 'Office Assistant Owl' : 'Fuleswari Smart Owl';
    const welcomeMsg = isOffice
      ? 'Welcome to Office Administration! Sign in to manage school records.'
      : 'Welcome back! Select your portal role and sign in.';
    const idleMsg = isOffice
      ? 'Enter your Office username and password.'
      : 'Ready to help with academics, attendance & timetables.';

    if (!loginOwl) {
      loginOwl = window.SmartOwl.mount(host, {
        size: 'lg',
        theme: 'dark',
        variant: isOffice ? 'office' : 'academic',
        state: playWelcome ? 'welcome' : 'idle',
        heading: headTxt,
        message: welcomeMsg,
      });
    } else {
      loginOwl.coverEyes(false);
      loginOwl.resetLook();
      loginOwl.setVariant(isOffice ? 'office' : 'academic');
    }
    if (playWelcome) {
      loginOwl?.setState('welcome', {
        heading: headTxt,
        message: welcomeMsg,
        durationMs: 2100,
        thenState: 'idle',
        thenHeading: headTxt,
        thenMessage: idleMsg,
      });
    } else {
      loginOwl?.setState('idle', { heading: headTxt, message: idleMsg });
    }
  }

  function tugLampChain() {
    const fix = $('#lamp-pull-btn');
    if (!fix) return;
    fix.classList.remove('pulling');
    void fix.offsetWidth;
    fix.classList.add('pulling');
    clearTimeout(fix._pt);
    fix._pt = setTimeout(() => fix.classList.remove('pulling'), 240);
  }

  function setLoginLamp(mode, animatePull = false) {
    const view = $('#login-view');
    const st = $('#lamp-status');
    if (!view) return;
    if (authMode === 'register') mode = 'off';
    const nextOn = mode === 'on' || mode === 'flare';
    if (animatePull && nextOn !== lampIsOn) tugLampChain();
    lampIsOn = nextOn;
    view.classList.toggle('lights-on', nextOn);
    view.classList.toggle('lights-off', !nextOn);
    view.classList.toggle('lamp-flare', mode === 'flare');
    if (st) {
      st.textContent = nextOn ? '☀ Lights On' : '● Lights Off';
    }
  }

  function setSessionLight(isOn) {
    const pill = $('#session-light-pill');
    if (!pill) return;
    pill.classList.toggle('is-on', !!isOn);
    pill.classList.toggle('is-off', !isOn);
    const txt = $('.sl-text', pill);
    if (txt) txt.textContent = isOn ? 'Lights On' : 'Lights Off';
    pill.title = isOn ? 'Session active — Lights On' : 'Signed out — Lights Off';
  }

  function playLightsCurtain(mode) {
    const c = $('#lights-curtain');
    const lbl = $('#lc-label');
    if (!c) return;
    c.classList.remove('turn-on', 'turn-off');
    void c.offsetWidth;
    if (lbl) lbl.textContent = mode === 'on' ? 'Lights On' : 'Lights Off';
    c.classList.add(mode === 'on' ? 'turn-on' : 'turn-off');
    clearTimeout(c._t);
    c._t = setTimeout(() => c.classList.remove('turn-on', 'turn-off'), 760);
  }

  function showLogin(justLoggedOut = false) {
    if (state.cleanup) { state.cleanup(); state.cleanup = null; }
    if (location.pathname === '/office/role-selection') history.replaceState(null, '', '/');
    $('#app-view').classList.add('hidden');
    $('#office-role-view')?.classList.add('hidden');
    $('#registration-view')?.classList.add('hidden');
    $('#login-view').classList.remove('hidden');
    document.body.classList.remove('login-success');
    $('#login-pass').value = '';
    if ($('#reg-pass')) $('#reg-pass').value = '';
    if ($('#reg-confirm')) $('#reg-confirm').value = '';
    lampIsOn = false;
    setLoginLamp('off', false);
    setSessionLight(false);
    if (justLoggedOut) {
      const view = $('#login-view');
      if (view) {
        view.classList.remove('lamp-just-off');
        void view.offsetWidth;
        view.classList.add('lamp-just-off');
      }
    }
    syncAuthMode();
    loginRole = 'principal';
    officeSelectionState = { roles: [], selectedCode: '' };
    renderRoles();
    syncLoginOwlMount(true);
  }

  function syncAuthMode(animate = false) {
    const isProv = authMode === 'provisioning';
    const loginView = $('#login-view');
    const stage = $('#auth-stage');
    const loginForm = $('#login-form');
    const provPanel = $('#provisioning-panel');
    const header = $('#auth-header');
    const card = $('#login-card');

    const prevH = animate && stage ? stage.offsetHeight : null;

    if (loginView) loginView.classList.toggle('mode-register', isProv);
    if (isProv) setLoginLamp('off', animate);
    $$('#auth-mode-tabs button').forEach(b => {
      const act = b.dataset.amode === authMode;
      b.classList.toggle('active', act);
      b.setAttribute('aria-selected', String(act));
    });

    const incoming = isProv ? provPanel : loginForm;
    const outgoing = isProv ? loginForm : provPanel;

    if (outgoing) {
      outgoing.classList.add('hidden');
      outgoing.classList.remove('enter-from-right', 'enter-from-left');
    }
    if (incoming) {
      incoming.classList.remove('hidden', 'enter-from-right', 'enter-from-left');
    }

    $('#auth-heading').textContent = isProv
      ? window.ErpI18n?.t('account_provisioning_title', 'Authorized Account Provisioning')
      : window.ErpI18n?.t('login_welcome', 'Welcome Back');
    $('#auth-sub').textContent = isProv
      ? 'Account provisioning & recovery policy'
      : window.ErpI18n?.t('login_sub', 'Select your role and sign in to continue');
    $('#auth-switch-text').textContent = isProv ? 'Ready to sign in?' : 'Need an account or password reset?';
    $('#auth-switch-btn').textContent = isProv ? 'Back to Sign In' : 'Account Policy';
    hideLoginError();

    if (animate && incoming) {
      if (header) {
        header.classList.remove('anim-swap');
        void header.offsetWidth;
        header.classList.add('anim-swap');
      }
      if (card) {
        card.classList.remove('card-pulse');
        void card.offsetWidth;
        card.classList.add('card-pulse');
      }
      void incoming.offsetWidth;
      incoming.classList.add(isProv ? 'enter-from-right' : 'enter-from-left');

      if (stage && prevH) {
        const targetH = incoming.scrollHeight;
        stage.style.height = `${prevH}px`;
        requestAnimationFrame(() => {
          stage.style.height = `${targetH}px`;
        });
        clearTimeout(stage._ht);
        stage._ht = setTimeout(() => { stage.style.height = ''; }, 430);
      }
    } else if (stage) {
      stage.style.height = '';
    }
  }

  function renderRoles(animate = false) {
    const primaryRoles = ROLES.filter(r => r.primary);
    if (!primaryRoles.some(r => r.id === loginRole)) loginRole = primaryRoles[0].id;
    const rp = $('#role-picker');
    rp.style.gridTemplateColumns = `repeat(${primaryRoles.length}, 1fr)`;
    rp.innerHTML = primaryRoles.map(r => `<button type="button" role="tab" class="role-opt ${r.id === loginRole ? 'active' : ''}" data-role="${r.id}" aria-selected="${r.id === loginRole}"><span class="ri">${ic(r.icon)}</span>${r.label}</button>`).join('');
    if (animate) {
      rp.classList.remove('anim-roles');
      void rp.offsetWidth;
      rp.classList.add('anim-roles');
    }
    const r = primaryRoles.find(x => x.id === loginRole) || primaryRoles[0];
    $('#login-role-name').textContent = r.full;
    syncLoginOwlMount(animate);
  }

  async function showOfficeRoleSelection(userHint = null) {
    if (state.cleanup) { state.cleanup(); state.cleanup = null; }
    $('#app-view')?.classList.add('hidden');
    $('#registration-view')?.classList.add('hidden');
    $('#login-view')?.classList.add('hidden');
    document.body.classList.remove('login-success');

    let payload;
    try {
      payload = await api('GET', '/api/erp/office-roles');
    } catch (ex) {
      if (ex.status === 401) {
        state.user = null;
        showLogin();
        return;
      }
      if (ex.status === 403 && userHint && !OFFICE_PORTAL_ROLES.includes(userHint.base_role || userHint.role)) {
        toast('Access denied: Office Role Selection is restricted to authenticated Office users.', 'error');
        history.replaceState(null, '', '/#/' + defaultRouteFor(userHint));
        await enterApp(userHint, false);
        return;
      }
      toast(ex.message || 'Unable to load assigned Office roles.', 'error');
      showLogin();
      return;
    }

    const roles = payload.roles || [];
    const user = {
      ...(userHint || {}),
      ...(payload.user || {}),
      office_portal_entry: true,
      assigned_office_roles: roles,
    };
    state.user = user;
    officeSelectionState = { roles, modules: [], selectedKey: '', selectedCode: '', selectedTarget: '' };
    if (location.pathname !== '/office/role-selection' || location.hash) {
      history.replaceState(null, '', '/office/role-selection');
    }

    const schoolTxt = state.meta?.school || 'FULESWARI GIRLS HS SCHOOL';
    const orvSchool = $('#orv-school-name');
    if (orvSchool) orvSchool.textContent = schoolTxt;
    const orvUser = $('#orv-user-name');
    if (orvUser) orvUser.textContent = user?.full_name || user?.username || 'Authenticated Office User';
    const orvDdHead = $('#orv-dd-head');
    if (orvDdHead) {
      orvDdHead.innerHTML = `<strong>${esc(user?.full_name || user?.username || 'Office User')}</strong><small>@${esc(user?.username || 'office')} · Office Administration</small>`;
    }
    document.title = `Welcome to Office Administration · ${schoolTxt}`;

    const view = $('#office-role-view');
    const grid = $('#office-role-grid');
    const emptyBox = $('#office-role-empty');
    const actionsBar = $('#office-role-actions');
    const contBtn = $('#office-role-continue-btn');
    const indicator = $('#orv-selected-indicator');

    view?.classList.remove('is-leaving');
    view?.classList.remove('hidden');
    const speechText = $('#orv-speech-text');
    const orvOwlHost = $('#orv-owl-wrap');
    orvOwlHost?.classList.remove('is-pointing');
    if (speechText) speechText.textContent = 'Hi! 👋 Please select your administrative role to get started.';

    const userMenuBtn = $('#orv-user-menu-btn');
    const userDd = $('#orv-user-dropdown');
    const bellBtn = $('#orv-bell-btn');
    const bellBadge = $('#orv-bell-count');
    const bellDd = $('#orv-notif-dropdown');
    const bellList = $('#orv-notif-list');
    const bellSub = $('#orv-notif-sub');
    userDd?.classList.remove('open');
    bellDd?.classList.remove('open');
    userMenuBtn?.setAttribute('aria-expanded', 'false');
    bellBtn?.setAttribute('aria-expanded', 'false');

    if (userMenuBtn && userDd) {
      userMenuBtn.onclick = e => {
        e.stopPropagation();
        bellDd?.classList.remove('open');
        bellBtn?.setAttribute('aria-expanded', 'false');
        const open = userDd.classList.toggle('open');
        userMenuBtn.setAttribute('aria-expanded', String(open));
      };
    }

    const notifs = payload.notifications || [];
    const unreadCnt = Number(payload.unread_count || 0);
    if (bellBadge) {
      bellBadge.textContent = String(unreadCnt > 9 ? '9+' : unreadCnt);
      bellBadge.classList.toggle('hidden', unreadCnt === 0);
    }
    if (bellSub) {
      bellSub.textContent = notifs.length ? `${unreadCnt} unread · ${notifs.length} notice(s)` : 'All caught up';
    }
    if (bellList) {
      bellList.innerHTML = notifs.length
        ? notifs.map(n => `<div class="notif-dd-item${n.unread ? ' is-unread' : ''}"><strong>${esc(n.title)}</strong><small>${esc(String(n.category || 'Notice').replace(/_/g, ' '))}${n.event_date ? ` · ${esc(n.event_date)}` : ''}</small></div>`).join('')
        : '<div class="muted" style="padding:12px;font-size:12.5px;text-align:center">No active circulars at this time.</div>';
    }
    if (bellBtn && bellDd) {
      bellBtn.onclick = e => {
        e.stopPropagation();
        userDd?.classList.remove('open');
        userMenuBtn?.setAttribute('aria-expanded', 'false');
        const open = bellDd.classList.toggle('open');
        bellBtn.setAttribute('aria-expanded', String(open));
      };
    }
    if (view && !view.dataset.orvMenusBound) {
      view.dataset.orvMenusBound = '1';
      view.addEventListener('click', e => {
        if (!e.target.closest('.orv-user-menu-wrap')) {
          $('#orv-user-dropdown')?.classList.remove('open');
          $('#orv-user-menu-btn')?.setAttribute('aria-expanded', 'false');
        }
        if (!e.target.closest('.orv-notif-wrap')) {
          $('#orv-notif-dropdown')?.classList.remove('open');
          $('#orv-bell-btn')?.setAttribute('aria-expanded', 'false');
        }
      });
    }

    const motionBtn = $('#orv-motion-btn');
    const motionLabel = $('#orv-motion-label');
    const syncOrvMotion = () => {
      if (!motionBtn) return;
      const enabled = window.PortalMotion ? window.PortalMotion.isEnabled() : true;
      motionBtn.setAttribute('aria-pressed', String(enabled));
      if (motionLabel) motionLabel.textContent = enabled ? 'Animations: On' : 'Animations: Off';
    };
    syncOrvMotion();
    if (motionBtn) {
      motionBtn.onclick = () => {
        window.PortalMotion?.toggle();
        syncOrvMotion();
      };
    }

    const OFFICE_ADMIN_MODULES = [
      {
        key: 'office_staff',
        title: 'Office Staff',
        art: 'office',
        icon: 'briefcase',
        roleCode: 'office',
        permModule: 'office',
        targetRoute: 'dashboard',
        description: 'Admissions, registers, correspondence and authorised reports.',
        activities: [
          'Student admission & registration',
          'Maintain office registers',
          'Correspondence (letters, notices)',
          'Issue certificates & reports',
          'Manage inward / outward documents',
        ],
      },
      {
        key: 'pm_poshan',
        title: 'PM POSHAN',
        art: 'pm_poshan',
        icon: 'meal',
        roleCode: 'pm_poshan',
        permModule: 'pm_poshan',
        targetRoute: 'erp-pm-poshan',
        description: 'PM POSHAN meal management, daily meal records, stock registers, fund records and reports.',
        activities: [
          'Daily meal & attendance entry',
          'Stock receipt, issue & balance',
          'Food grain & fund management',
          'MDM/PM POSHAN registers',
          'Monthly & quarterly reports',
        ],
      },
      {
        key: 'examination',
        title: 'Examination',
        art: 'exams',
        icon: 'clipboard',
        roleCode: 'office',
        permModule: 'exams',
        targetRoute: 'erp-academics',
        description: 'Examination planning, marks entry, results and related reports.',
        activities: [
          'Create exam schedule & routine',
          'Manage seat plan & exam duties',
          'Marks entry & tabulation',
          'Result processing & analysis',
          'Generate exam-related reports',
        ],
      },
      {
        key: 'student_records',
        title: 'Student Records',
        art: 'students',
        icon: 'users',
        roleCode: 'office',
        permModule: 'students',
        targetRoute: 'students-import',
        description: 'Student data, enrolment, TC, certificates and records.',
        activities: [
          'Maintain student master data',
          'Enrolment & section management',
          'Transfer Certificate (TC) & character certificate',
          'Attendance & student profile',
          'Generate student-related reports',
        ],
      },
      {
        key: 'staff_management',
        title: 'Staff Management',
        art: 'staff',
        icon: 'users',
        roleCode: 'office',
        permModule: 'staff',
        targetRoute: 'erp-staff',
        description: 'Teacher and staff records, leave, duties and service details.',
        activities: [
          'Maintain staff master records',
          'Leave application & approval',
          'Duty assignment (exam, event, etc.)',
          'Service book & personal details',
          'Generate staff reports',
        ],
      },
      {
        key: 'accounts_finance',
        title: 'Accounts & Finance',
        art: 'finance',
        icon: 'briefcase',
        roleCode: 'office',
        permModule: 'finance',
        targetRoute: 'erp-finance',
        description: 'Grants, expenditure, bills, receipts and financial records.',
        activities: [
          'Manage school grants & funds',
          'Bill processing & expenditure entry',
          'Receipts, payments & accounts',
          'Fund utilisation & UC preparation',
          'Financial summary & audit reports',
        ],
      },
      {
        key: 'assets_inventory',
        title: 'Assets & Inventory',
        art: 'assets',
        icon: 'layers',
        roleCode: 'office',
        permModule: 'office',
        targetRoute: 'erp-assets',
        description: 'School assets, supplies, stock and inventory registers.',
        activities: [
          'Maintain asset master register',
          'Stock receipt, issue & balance',
          'Inventory of furniture, equipment, etc.',
          'Asset verification & annual stocktaking',
          'Generate asset / stock reports',
        ],
      },
      {
        key: 'documents_reports',
        title: 'Documents & Reports',
        art: 'documents',
        icon: 'file',
        roleCode: 'office',
        permModule: 'communication',
        targetRoute: 'erp-documents',
        description: 'Official documents, letters, notices and MIS reports.',
        activities: [
          'Create official letters & notices',
          'Prepare Gunotsav, UDISE+, MIS reports',
          'Generate council/SMDC documents',
          'Archive & manage digital files',
          'Download and export reports (PDF/Excel)',
        ],
      },
    ];

    const orvRoleArtSvg = (artKey, fallbackIcon) => {
      if (window.EduPortalIcons3D?.getSvg) {
        return window.EduPortalIcons3D.getSvg(artKey);
      }
      return `<span class="orv-card-ico" data-role-code="${esc(artKey)}">${ic(fallbackIcon || 'briefcase')}</span>`;
    };

    if (orvOwlHost) {
      orvOwlHost.innerHTML = `<div class="orv-owl-photo-stage"><img src="/img/smart_owl_office_3d.jpg" alt="Fuleswari Smart Owl Office Assistant" class="orv-owl-3d-img"><div class="orv-owl-glow" aria-hidden="true"></div></div>`;
      const imgEl = $('.orv-owl-3d-img', orvOwlHost);
      imgEl?.addEventListener('error', () => {
        if (window.SmartOwl) {
          orvOwl = window.SmartOwl.mount(orvOwlHost, {
            size: 'lg', theme: 'dark', variant: 'office', state: 'welcome', showBubble: false, durationMs: 2400, thenState: 'idle',
          });
        }
      }, { once: true });
    }

    if (!roles.length) {
      grid?.classList.add('hidden');
      actionsBar?.classList.add('hidden');
      emptyBox?.classList.remove('hidden');
      orvOwl?.setState('sleep', { showBubble: false });
      if (speechText) speechText.textContent = 'No administrative roles are assigned yet. Please contact the system administrator.';
      window.hydrateIcons();
      return;
    }

    const resolveModuleAuth = mod => {
      const exact = roles.find(r => r.role_code === mod.roleCode);
      if (exact && (exact.role_code === 'super_admin' || !(exact.permitted_modules || []).length || (exact.permitted_modules || []).includes(mod.permModule))) {
        return exact.role_code;
      }
      const sup = roles.find(r => r.role_code === 'super_admin');
      if (sup) return sup.role_code;
      const byMod = roles.find(r => (r.permitted_modules || []).includes(mod.permModule));
      return byMod ? byMod.role_code : '';
    };

    let displayModules = OFFICE_ADMIN_MODULES.map(mod => {
      const resolved = resolveModuleAuth(mod);
      return { ...mod, resolvedRoleCode: resolved, authorized: Boolean(resolved) };
    });
    const anyStandardAuthorized = displayModules.some(m => m.authorized);
    if (!anyStandardAuthorized) {
      displayModules = roles.map(r => ({
        key: r.role_code,
        title: r.role_label,
        art: r.role_code,
        icon: r.icon || 'shield',
        roleCode: r.role_code,
        resolvedRoleCode: r.role_code,
        targetRoute: r.target_route || 'dashboard',
        description: r.description || 'Authorised institutional ERP workspace.',
        activities: (r.permitted_modules || []).slice(0, 5).map(m => `Access ${String(m).replace(/_/g, ' ')} module`),
        authorized: true,
      }));
    }
    officeSelectionState.modules = displayModules;

    grid?.classList.remove('hidden');
    actionsBar?.classList.remove('hidden');
    emptyBox?.classList.add('hidden');
    grid?.classList.toggle('cols-2', displayModules.length === 2);
    grid?.classList.toggle('cols-4', displayModules.length >= 4);

    if (contBtn) {
      contBtn.disabled = true;
      contBtn.classList.remove('loading');
    }
    actionsBar?.classList.remove('has-selection');
    const authCount = displayModules.filter(m => m.authorized).length;
    if (indicator) {
      indicator.innerHTML = `Selected Role: <strong>None yet</strong> <span class="orv-sel-hint">(${authCount} of ${displayModules.length} module${displayModules.length === 1 ? '' : 's'} authorised)</span>`;
    }

    grid.innerHTML = displayModules.map((m, idx) => `
      <div class="office-role-card${m.authorized ? '' : ' is-locked'}" role="listitem" tabindex="${m.authorized ? '0' : '-1'}" data-mod-key="${esc(m.key)}" data-role-code="${esc(m.resolvedRoleCode || m.roleCode)}" data-target-route="${esc(m.targetRoute)}" aria-pressed="false" aria-disabled="${m.authorized ? 'false' : 'true'}" style="animation-delay:${idx * 45}ms">
        <span class="orv-check-badge" aria-hidden="true">${ic('check')}</span>
        ${!m.authorized ? `<span class="orv-lock-pill" title="Requires Office Staff assignment">${ic('lock')} Restricted</span>` : ''}
        <div class="orv-card-art">${orvRoleArtSvg(m.art, m.icon)}</div>
        <h3 class="orv-card-title">${esc(m.title)}</h3>
        <p class="orv-card-desc">${esc(m.description)}</p>
        ${m.activities && m.activities.length ? `
          <div class="orv-card-activities">
            <div class="orv-act-heading">Activities:</div>
            <ul class="orv-act-list">
              ${m.activities.map(act => `<li>${esc(act)}</li>`).join('')}
            </ul>
          </div>
        ` : ''}
      </div>
    `).join('');

    const MODULE_QUICK_TABS = {
      office_staff: [
        { label: 'Registers', route: 'erp-office' },
        { label: 'Visitors', route: 'erp-office?tab=visitors' },
      ],
      pm_poshan: [
        { label: 'Meal & Stock', route: 'erp-pm-poshan' },
        { label: 'Kitchen Hygiene & Lock', route: 'erp-pm-poshan?tab=kitchen' },
      ],
      examination: [
        { label: 'Examination Hub', route: 'erp-academics?tab=exam_hub' },
        { label: 'Class XI / ASSEB Results', route: 'erp-academics?tab=asseb' },
        { label: 'Exams & Marks', route: 'erp-academics?tab=exams' },
        { label: 'Routine, Seating & Duties', route: 'erp-academics?tab=logistics' },
      ],
      student_records: [
        { label: 'Student Hub', route: 'students-import' },
        { label: 'Master Data', route: 'students-import?tab=master' },
        { label: 'Enrolment & Promotion', route: 'students-import?tab=enrolment' },
        { label: 'TC & Character Certs', route: 'students-import?tab=certificates' },
        { label: 'Attendance & Profile', route: 'students-import?tab=attendance' },
        { label: '24 Reports', route: 'students-import?tab=reports' },
      ],
      staff_management: [
        { label: 'Staff Hub', route: 'erp-staff' },
        { label: '1. Staff Master', route: 'erp-staff?tab=master' },
        { label: '2. Leave Management', route: 'erp-staff?tab=leaves' },
        { label: '3. Duty Assignment', route: 'erp-staff?tab=duties' },
        { label: '4. Service Book & Profile', route: 'erp-staff?tab=service' },
        { label: '5. 24 Staff Reports', route: 'erp-staff?tab=reports' },
      ],
      accounts_finance: [
        { label: 'Cash/Bank/Grants', route: 'erp-finance' },
        { label: 'UC Draft', route: 'erp-finance?tab=uc' },
        { label: 'Period Lock', route: 'erp-finance?tab=locks' },
      ],
      assets_inventory: [
        { label: '1. Asset Master Register', route: 'erp-assets?tab=assets' },
        { label: '2. Stock Receipt, Issue & Balance', route: 'erp-assets?tab=stock' },
        { label: '3. Furniture, Equipment & Lab', route: 'erp-assets?tab=inventory' },
        { label: '4. Verification & Stocktaking', route: 'erp-assets?tab=verification' },
        { label: '5. 36 Asset & Stock Reports', route: 'erp-assets?tab=reports' },
      ],
      documents_reports: [
        { label: '1. Official Letters & Notices', route: 'erp-documents?tab=letters' },
        { label: '2. Gunotsav, UDISE+ & MIS', route: 'erp-documents?tab=reports' },
        { label: '3. Council / SMDC Documents', route: 'erp-documents?tab=smdc' },
        { label: '4. Digital Archive & Versions', route: 'erp-documents?tab=archive' },
        { label: '5. Approval & Exports', route: 'erp-documents?tab=approvals' },
      ],
    };

    const selectCard = modKey => {
      const chosen = displayModules.find(m => m.key === modKey);
      if (!chosen || !chosen.authorized) {
        if (chosen && !chosen.authorized) {
          toast(`${chosen.title} is restricted for your current role assignment.`, 'warn');
        }
        return;
      }
      officeSelectionState.selectedKey = chosen.key;
      officeSelectionState.selectedCode = chosen.resolvedRoleCode;
      officeSelectionState.selectedTarget = chosen.targetRoute;
      $$('.office-role-card', grid).forEach(card => {
        const isSel = card.dataset.modKey === chosen.key;
        card.classList.toggle('selected', isSel);
        card.setAttribute('aria-pressed', String(isSel));
      });
      actionsBar?.classList.add('has-selection');
      const qTabs = MODULE_QUICK_TABS[chosen.key] || [];
      if (indicator) {
        indicator.innerHTML = `Selected Role: <strong>${esc(chosen.title)}</strong>${qTabs.length ? ` <span class="orv-sel-hint" style="display:inline-flex;gap:6px;flex-wrap:wrap;margin-left:8px">${qTabs.map(qt => `<button type="button" class="btn btn-sm btn-ghost orv-quick-jump" data-qroute="${esc(qt.route)}" style="padding:2px 8px;font-size:11.5px;border-color:rgba(255,255,255,0.35);color:#fff;background:rgba(255,255,255,0.12)">${esc(qt.label)} ↗</button>`).join('')}</span>` : ''}`;
        $$('.orv-quick-jump', indicator).forEach(btn => {
          btn.onclick = () => {
            officeSelectionState.selectedTarget = btn.dataset.qroute;
            submitSelectedRole();
          };
        });
      }
      if (contBtn) contBtn.disabled = false;
      orvOwlHost?.classList.add('is-pointing');
      orvOwl?.setState('guide', { showBubble: false });
      orvOwl?.look(0.88, -0.08);
      if (speechText) speechText.textContent = `Great choice! Click Continue or use a quick link for ${chosen.title}.`;
    };

    const submitSelectedRole = async () => {
      const code = officeSelectionState.selectedCode;
      const target = officeSelectionState.selectedTarget;
      const chosen = displayModules.find(m => m.key === officeSelectionState.selectedKey);
      if (!code || !chosen || !chosen.authorized) {
        toast('Please select an authorised administrative module to continue.', 'warn');
        return;
      }
      if (contBtn) { contBtn.classList.add('loading'); contBtn.disabled = true; }
      try {
        const res = await api('POST', '/api/erp/office-roles/select', { role_code: code, target_route: target });
        if (contBtn) contBtn.classList.remove('loading');
        orvOwl?.setState('success', { showBubble: false });
        if (speechText) speechText.textContent = `Opening ${chosen.title}…`;
        if (view && (!window.PortalMotion || window.PortalMotion.isEnabled())) {
          view.classList.add('is-leaving');
          await new Promise(resolve => setTimeout(resolve, 180));
        }
        view?.classList.add('hidden');
        view?.classList.remove('is-leaving');
        state.user = res.user;
        await enterApp(res.user, true, res.target_route || target);
      } catch (ex) {
        if (contBtn) { contBtn.classList.remove('loading'); contBtn.disabled = false; }
        orvOwl?.setState('error', { showBubble: false });
        toast(ex.message || 'Authorisation failed for selected role.', 'error');
      }
    };

    let hoveredKey = null;
    grid.onpointerover = e => {
      const card = e.target.closest('.office-role-card');
      if (!card) return;
      const key = card.dataset.modKey;
      if (hoveredKey === key) return;
      hoveredKey = key;
      const m = displayModules.find(item => item.key === key);
      if (m && m.authorized && !officeSelectionState.selectedKey && (!window.PortalMotion || window.PortalMotion.isEnabled())) {
        orvOwl?.look(0.85, -0.05);
        if (speechText) speechText.textContent = `Previewing ${m.title} — click to select this module.`;
      }
    };
    grid.onpointerleave = () => {
      hoveredKey = null;
      if (!officeSelectionState.selectedKey) {
        orvOwl?.look(0, 0);
        if (speechText) speechText.textContent = 'Hi! 👋 Please select your administrative role to get started.';
      }
    };

    grid.onclick = e => {
      const card = e.target.closest('.office-role-card');
      if (!card) return;
      selectCard(card.dataset.modKey);
    };
    grid.onkeydown = e => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const card = e.target.closest('.office-role-card');
      if (!card) return;
      e.preventDefault();
      const key = card.dataset.modKey;
      if (officeSelectionState.selectedKey === key && e.key === 'Enter') {
        submitSelectedRole();
      } else {
        selectCard(key);
      }
    };
    if (contBtn) contBtn.onclick = submitSelectedRole;
    window.hydrateIcons?.();
  }

  function initLogin() {
    const fl = $('#floaters');
    const icons = ['book', 'calendar', 'clock', 'school', 'shield', 'layers'];
    for (let i = 0; i < 6; i++) {
      const s = document.createElement('span');
      const size = 20 + (i % 3) * 8;
      s.style.cssText = `left:${10 + i * 16}%;width:${size}px;height:${size}px;animation-duration:${22 + i * 4}s;animation-delay:${-i * 5}s`;
      s.innerHTML = ic(icons[i % icons.length]);
      fl.appendChild(s);
    }
    const switchAuthMode = nextMode => {
      if (authMode === nextMode) return;
      authMode = nextMode;
      syncAuthMode(true);
      renderRoles(true);
      if (authMode === 'login') setTimeout(() => $('#login-user')?.focus(), 220);
    };
    $('#auth-mode-tabs').addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      switchAuthMode(b.dataset.amode);
    });
    $('#auth-switch-btn').onclick = () => {
      switchAuthMode(authMode === 'login' ? 'provisioning' : 'login');
    };
    $('#open-register-btn')?.addEventListener('click', () => window.ErpRegistration?.openRegistration('register'));
    $('#open-reg-status-btn')?.addEventListener('click', () => window.ErpRegistration?.openStatusCheck());
    $('#role-picker').addEventListener('click', e => {
      const b = e.target.closest('.role-opt'); if (!b) return;
      loginRole = b.dataset.role;
      renderRoles(true);
      hideLoginError();
      $('#login-user')?.focus();
    });
    $('#pw-toggle').onclick = () => {
      const p = $('#login-pass'); const show = p.type === 'password';
      const btn = $('#pw-toggle');
      p.type = show ? 'text' : 'password';
      btn.innerHTML = ic(show ? 'eyeoff' : 'eye');
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      btn.setAttribute('aria-pressed', String(show));
      if (loginOwl) {
        if (document.activeElement === p || p.value.length > 0) {
          loginOwl.coverEyes(true);
          loginOwl.peekOneEye(show);
          loginOwl.setMessage(show ? 'Peeking carefully — verify your password.' : 'Eyes covered! Your password stays private.', show ? 'Password Visible' : 'Privacy Mode');
        }
      }
    };
    const uInp = $('#login-user');
    const pInp = $('#login-pass');
    const updateUserLook = () => {
      if (!loginOwl || !uInp) return;
      loginOwl.coverEyes(false);
      const len = (uInp.value || '').length;
      loginOwl.look(0.85, Math.min(0.45, -0.1 + (len % 10) * 0.05));
      loginOwl.setState('guide', { heading: 'Username Entry', message: 'Looking toward your EduPortal username.' });
    };
    uInp?.addEventListener('focus', updateUserLook);
    uInp?.addEventListener('input', updateUserLook);
    uInp?.addEventListener('blur', () => {
      if (loginOwl && document.activeElement !== pInp) {
        loginOwl.resetLook();
        loginOwl.setState('idle', { heading: 'Fuleswari Smart Owl', message: 'Ready to help you sign in.' });
      }
    });
    const updatePassPrivacy = () => {
      if (!loginOwl || !pInp) return;
      const isHidden = pInp.type === 'password';
      loginOwl.coverEyes(true);
      loginOwl.peekOneEye(!isHidden);
      loginOwl.setState('idle', {
        heading: isHidden ? 'Privacy Mode' : 'Password Visible',
        message: isHidden ? 'Eyes covered! Your password stays private.' : 'Peeking briefly — keep your screen private.',
      });
    };
    pInp?.addEventListener('focus', updatePassPrivacy);
    pInp?.addEventListener('input', updatePassPrivacy);
    pInp?.addEventListener('blur', () => {
      if (loginOwl && document.activeElement !== uInp) {
        loginOwl.coverEyes(false);
        loginOwl.resetLook();
        loginOwl.setState('idle', { heading: 'Fuleswari Smart Owl', message: 'Ready when you press Sign In!' });
      }
    });
    const regPwT = $('#reg-pw-toggle');
    if (regPwT) {
      regPwT.onclick = () => {
        const p = $('#reg-pass'); const show = p.type === 'password';
        p.type = show ? 'text' : 'password';
        regPwT.innerHTML = ic(show ? 'eyeoff' : 'eye');
      };
    }
    const finishLoginSuccess = user => {
      if (loginOwl) {
        loginOwl.coverEyes(false);
        loginOwl.resetLook();
        const isOffUser = Boolean(user.office_portal_entry || user.role === 'office');
        loginOwl.setState('welcome', {
          heading: isOffUser ? 'Welcome to the Office Administration Portal!' : 'Welcome!',
          message: isOffUser
            ? 'Authenticated! Loading your assigned Office ERP workspace…'
            : `Great to see you, ${user.full_name || user.username}!`,
        });
      }
      setLoginLamp('flare', true);
      setTimeout(() => playLightsCurtain('on'), 280);
      setTimeout(() => document.body.classList.add('login-success'), 420);
      setTimeout(() => {
        if (user.office_portal_entry) showOfficeRoleSelection(user);
        else enterApp(user, true);
      }, 920);
    };
    const promptLoginMfa = (username, password, role) => {
      modal({
        title: 'Two-Factor Authentication Required',
        icon: 'shield',
        size: 'sm',
        submitText: 'Verify & Sign In',
        body: `
          <p class="muted" style="font-size:13px;margin:0 0 12px">
            Enter the 6-digit code from your authenticator app for <b>${esc(username)}</b> (or an unused 8-character recovery code).
          </p>
          <div class="fg">
            <label for="login-mfa-code">Authentication / Recovery Code <span class="req">*</span></label>
            <input id="login-mfa-code" name="totp_code" autocomplete="one-time-code" placeholder="e.g. 123456 or A1B2-C3D4" required>
          </div>
        `,
        onSubmit: async form => {
          const code = String(formData(form).totp_code || '').trim();
          if (!code) throw new Error('Enter your 6-digit authentication code or recovery code.');
          const { user } = await api('POST', '/api/login', { username, password, role, totp_code: code });
          finishLoginSuccess(user);
        },
      });
    };
    $('#login-form').onsubmit = async e => {
      e.preventDefault();
      const btn = $('#login-btn');
      const username = $('#login-user').value.trim(), password = $('#login-pass').value;
      if (!username || !password) {
        showLoginError('Please enter your username and password.');
        if (loginOwl) {
          loginOwl.coverEyes(false);
          loginOwl.look(0.95, !username ? -0.05 : 0.45);
          loginOwl.setState('guide', {
            heading: 'Required Field Missing',
            message: !username ? 'Please enter your username here first.' : 'Please enter your password here to sign in.',
          });
        }
        (!username ? $('#login-user') : $('#login-pass'))?.focus();
        return;
      }
      btn.classList.add('loading'); btn.disabled = true; hideLoginError();
      try {
        if (loginOwl) {
          loginOwl.coverEyes(false);
          const isOfficeAuth = loginRole === 'office';
          loginOwl.setState(isOfficeAuth ? 'working' : 'thinking', {
            heading: isOfficeAuth ? 'Checking Digital Register…' : 'Verifying…',
            message: isOfficeAuth
              ? 'Verifying your Office Administration account & role register.'
              : 'Checking your Fuleswari EduPortal credentials.',
          });
        }
        const { user } = await api('POST', '/api/login', { username, password, role: loginRole });
        finishLoginSuccess(user);
      } catch (ex) {
        setLoginLamp('off', false);
        if (ex.data && ex.data.mfa_required) {
          promptLoginMfa(username, password, loginRole);
        } else {
          showLoginError(ex.message);
        }
      }
      finally { btn.classList.remove('loading'); btn.disabled = false; }
    };
    const pwError = (pw, label = 'Password') => {
      if (!pw || pw.length < 8 || /\s/.test(pw) || !/[A-Za-z]/.test(pw) || !/[0-9]/.test(pw) || !/[^A-Za-z0-9\s]/.test(pw)) {
        return `${label} must be at least 8 characters (no spaces) and include letters (A–Z), numbers (0–9), and a special character (e.g. @ # $ !, like School@2026).`;
      }
      return null;
    };
    const updateRegPwGuide = pw => {
      const guide = $('#reg-pw-guide');
      if (!guide) return;
      const hasVal = pw.length > 0;
      const checks = {
        len: pw.length >= 8,
        alpha: /[A-Za-z]/.test(pw),
        num: /[0-9]/.test(pw),
        spec: /[^A-Za-z0-9\s]/.test(pw),
        nospace: hasVal && !/\s/.test(pw),
      };
      const labels = {
        len: '8+ characters',
        alpha: 'Letters (A–Z)',
        num: 'Numbers (0–9)',
        spec: 'Special (@#$!…)',
        nospace: 'No spaces',
      };
      $$('.pw-rule', guide).forEach(el => {
        const k = el.dataset.rule;
        const ok = checks[k];
        el.classList.toggle('ok', hasVal && ok);
        el.classList.toggle('bad', hasVal && !ok);
        el.textContent = `${hasVal ? (ok ? '✓' : '✕') : '●'} ${labels[k]}`;
      });
    };
    const regPassInput = $('#reg-pass');
    if (regPassInput) regPassInput.addEventListener('input', e => updateRegPwGuide(e.target.value));

    const forgotBtn = $('#forgot-pw-btn');
    if (forgotBtn) {
      forgotBtn.onclick = () => openForgotPasswordModal($('#login-user')?.value.trim() || '');
    }

    function openForgotPasswordModal(prefillIdent = '') {
      let step = 1;
      let identifier = prefillIdent;
      let resetMeta = null;
      let resetToken = null;

      const body = `<div id="fp-stage"></div>`;
      const m = modal({
        title: 'Reset Forgotten Password (OTP Verification)',
        icon: 'key',
        body,
        onOpen: (form, close) => {
          const stage = $('#fp-stage', form);
          const renderStep = (errMsg = '') => {
            const errBanner = errMsg
              ? `<div style="margin-bottom:12px;padding:10px 12px;border-radius:10px;border:1px solid #fecaca;background:#fef2f2;color:#991b1b;font-size:13px">${ic('alert')} ${esc(errMsg)}</div>`
              : '';
            const stepsBar = `
              <div style="display:flex;gap:6px;margin-bottom:14px">
                <span class="badge ${step === 1 ? 'indigo' : 'green'}" style="flex:1;justify-content:center;padding:5px 8px">1. Account Lookup</span>
                <span class="badge ${step === 2 ? 'indigo' : step > 2 ? 'green' : ''}" style="flex:1;justify-content:center;padding:5px 8px">2. Verify 6-Digit OTP</span>
                <span class="badge ${step === 3 ? 'indigo' : ''}" style="flex:1;justify-content:center;padding:5px 8px">3. Set New Password</span>
              </div>`;

            if (step === 1) {
              stage.innerHTML = `
                ${stepsBar}
                ${errBanner}
                <p class="muted" style="margin:0 0 12px;font-size:13px">Enter your registered <b>Username</b>, <b>Email address</b>, or <b>Mobile number</b> to receive a 6-digit verification OTP (valid for 10 minutes).</p>
                <div class="fg" style="margin-bottom:14px">
                  <label for="fp-ident">Username, Email, or Mobile <span class="req">*</span></label>
                  <input id="fp-ident" value="${esc(identifier)}" placeholder="e.g. principal, academic_sec, or name@school.edu" autofocus>
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px">
                  <button type="button" class="btn btn-ghost" id="fp-cancel">Cancel</button>
                  <button type="button" class="btn btn-primary" id="fp-send-otp">${ic('mail')} Send Verification OTP</button>
                </div>`;
              $('#fp-cancel', stage).onclick = () => close();
              $('#fp-send-otp', stage).onclick = async () => {
                identifier = $('#fp-ident', stage).value.trim();
                if (!identifier) return renderStep('Please enter your username, email address, or mobile number.');
                const b = $('#fp-send-otp', stage);
                b.disabled = true; b.textContent = 'Generating OTP…';
                try {
                  resetMeta = await api('POST', '/api/password-reset/request', { identifier });
                  step = 2;
                  renderStep();
                } catch (ex) {
                  renderStep(ex.message);
                }
              };
            } else if (step === 2) {
              stage.innerHTML = `
                ${stepsBar}
                ${errBanner}
                <div style="padding:11px 13px;border-radius:10px;background:#ecfdf5;border:1px solid #a7f3d0;color:#065f46;font-size:12.5px;margin-bottom:12px">
                  <div><b>${ic('shield')} Verification Code Required</b></div>
                  <div style="margin-top:3px">${esc(resetMeta.message || 'Obtain your 6-digit verification code from the Principal or Super Administrator.')} (Valid 10 minutes · Max ${resetMeta.max_attempts || 5} attempts).</div>
                </div>
                <div class="fg" style="margin-bottom:14px">
                  <label for="fp-otp">Enter 6-Digit Verification Code <span class="req">*</span></label>
                  <input id="fp-otp" maxlength="6" inputmode="numeric" placeholder="Enter 6-digit code" style="letter-spacing:3px;font-weight:800;font-size:16px;text-align:center">
                </div>
                <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
                  <button type="button" class="btn btn-ghost btn-sm" id="fp-back-1">← Change Account</button>
                  <button type="button" class="btn btn-primary" id="fp-verify-otp">${ic('check')} Verify Code →</button>
                </div>`;
              $('#fp-back-1', stage).onclick = () => { step = 1; renderStep(); };
              $('#fp-verify-otp', stage).onclick = async () => {
                const otpVal = $('#fp-otp', stage).value.trim();
                if (!/^\d{6}$/.test(otpVal)) return renderStep('Please enter the 6-digit numeric OTP code.');
                const b = $('#fp-verify-otp', stage);
                b.disabled = true; b.textContent = 'Verifying…';
                try {
                  const vr = await api('POST', '/api/password-reset/verify', { identifier, otp: otpVal });
                  resetToken = vr.reset_token;
                  step = 3;
                  renderStep();
                } catch (ex) {
                  renderStep(ex.message);
                }
              };
            } else if (step === 3) {
              stage.innerHTML = `
                ${stepsBar}
                ${errBanner}
                <div style="padding:10px 12px;border-radius:10px;background:#eef2ff;border:1px solid #c7d2fe;color:#1e3a8a;font-size:12.5px;margin-bottom:12px">
                  Verification successful for <code>${esc(identifier)}</code>. Choose a strong new password (8+ chars with letters, numbers &amp; a special character like <code>School@2026</code>).
                </div>
                <div class="fg" style="margin-bottom:10px">
                  <label for="fp-new-pw">New Password <span class="req">*</span></label>
                  <input id="fp-new-pw" type="password" placeholder="e.g. School@2026">
                </div>
                <div class="fg" style="margin-bottom:14px">
                  <label for="fp-conf-pw">Confirm New Password <span class="req">*</span></label>
                  <input id="fp-conf-pw" type="password" placeholder="Re-enter new password">
                </div>
                <div style="display:flex;justify-content:flex-end;gap:8px">
                  <button type="button" class="btn btn-ghost" id="fp-cancel-3">Cancel</button>
                  <button type="button" class="btn btn-primary" id="fp-save-pw">${ic('check')} Reset Password</button>
                </div>`;
              $('#fp-cancel-3', stage).onclick = () => close();
              $('#fp-save-pw', stage).onclick = async () => {
                const np = $('#fp-new-pw', stage).value;
                const cp = $('#fp-conf-pw', stage).value;
                const pErr = pwError(np, 'New password');
                if (pErr) return renderStep(pErr);
                if (np !== cp) return renderStep('New password and Confirm password do not match.');
                const b = $('#fp-save-pw', stage);
                b.disabled = true; b.textContent = 'Updating Password…';
                try {
                  const cr = await api('POST', '/api/password-reset/confirm', {
                    reset_token: resetToken,
                    new_password: np,
                    confirm_password: cp,
                  });
                  close();
                  if ($('#login-user')) $('#login-user').value = cr.username || identifier;
                  if ($('#login-pass')) $('#login-pass').value = '';
                  toast(cr.message, 'success', 5500);
                } catch (ex) {
                  renderStep(ex.message);
                }
              };
            }
          };
          renderStep();
        },
      });
      return m;
    }

  }
  function showLoginError(msg) {
    const el = $('#login-error'); el.textContent = msg; el.classList.add('show');
    const card = $('#login-card'); card.classList.remove('shake'); void card.offsetWidth; card.classList.add('shake');
    if (loginOwl) {
      loginOwl.coverEyes(false);
      loginOwl.setState('error', { heading: 'Sign-In Check', message: 'Please check your role, username, or password.' });
    }
  }
  function showRegError(msg) {
    const el = $('#reg-error'); el.textContent = msg; el.classList.add('show');
    const card = $('#login-card'); card.classList.remove('shake'); void card.offsetWidth; card.classList.add('shake');
  }
  function hideLoginError() {
    $('#login-error')?.classList.remove('show');
    $('#reg-error')?.classList.remove('show');
  }

  /* ------------------------------------------------------------------ APP SHELL & TASK-FOCUSED NAVIGATION */
  const NAV = [
    { group: 'Overview', roles: STAFF },
    { id: 'dashboard', groupLabel: 'Overview', label: 'Dashboard', icon: 'home', roles: STAFF, sub: 'Role-tailored institutional KPIs, approvals, readiness & quick actions' },

    { group: 'Academics & Timetable', roles: [...STAFF, 'teacher', 'auditor'] },
    { id: 'timetable', groupLabel: 'Academics & Timetable', label: 'Secondary Timetable (VI–X)', icon: 'calendar', tag: 'VI–X', roles: STAFF, sub: 'Manual & Automated scheduling, Class Teacher P1 rule, versions & exports' },
    { id: 'erp-timetable', groupLabel: 'Academics & Timetable', label: 'Timetable Hub & Substitutes', icon: 'wand', tag: 'ERP', roles: [...STAFF, 'auditor'], sub: 'Health bridge, controlled Fresh/Optimize/Fill Empty, Room/Stream/Subject reports & daily substitutes' },
    { id: 'hs-engine', groupLabel: 'Academics & Timetable', label: 'Higher Secondary (XI–XII)', icon: 'zap', tag: 'XI–XII', roles: STAFF, sub: 'ASSEB Division-II stream, elective block, laboratory & version solver' },
    { id: 'class9-prep', groupLabel: 'Academics & Timetable', label: 'Class IX Prep Guide', icon: 'target', tag: 'IX', roles: [...STAFF, 'teacher'], sub: 'ASSEB Division-I syllabus pacing, 50/50 blueprints, Unit Tests & 20/30/50 ledger' },
    { id: 'erp-academics', groupLabel: 'Academics & Timetable', label: 'Academics & Exams', icon: 'book', tag: 'ERP', roles: [...STAFF, 'teacher', 'auditor'], sub: 'Syllabus pacing, homework, exam setup, bulk marks upload, audited corrections & report cards' },
    { id: 'v2-engine', groupLabel: 'Academics & Timetable', label: 'Validation & Versions', icon: 'shield', roles: STAFF, sub: 'Preflight checks, conflict diagnostics, version snapshots & substitutions' },
    { id: 'erp-timetable-approval', groupLabel: 'Academics & Timetable', label: 'Timetable Approval', icon: 'clipboard', tag: 'Principal', roles: [...STAFF, 'auditor'], sub: 'Principal timetable clearance, validation review, rejection remarks, publishing & version history' },

    { group: 'Students & Staff', roles: [...STAFF, 'teacher', 'auditor'] },
    { id: 'students-import', groupLabel: 'Students & Staff', label: 'Students & Admissions', icon: 'users', tag: 'ERP', roles: [...STAFF, 'auditor'], sub: 'Permanent student profiles, admissions, bulk Excel import, promotions, TC & vault' },
    { id: 'erp-attendance', groupLabel: 'Students & Staff', label: 'Attendance & Leave', icon: 'check', tag: 'ERP', roles: [...STAFF, 'teacher', 'auditor'], sub: 'Daily student attendance, audited corrections, monthly registers, staff attendance & leave alerts' },
    { id: 'teachers', groupLabel: 'Students & Staff', label: 'Teachers & Workload', icon: 'users', roles: STAFF, sub: 'Faculty directory, department load, Class Teacher roles & login accounts' },
    { id: 'erp-staff', groupLabel: 'Students & Staff', label: 'Staff & Service Records', icon: 'briefcase', tag: 'ERP', roles: [...STAFF, 'teacher', 'auditor'], sub: 'Staff master records, leave approval, duties, verifiable service book & 24 reports' },

    { group: 'Operations & Admin', roles: ['super_admin', 'principal', 'office', 'pm_poshan', 'librarian', 'teacher', 'student', 'auditor'] },
    { id: 'erp-finance', groupLabel: 'Operations & Admin', label: 'Finance & Accounts', icon: 'briefcase', tag: 'ERP', roles: ['super_admin', 'principal', 'office', 'auditor'], sub: 'Funds, grants, Cash/Bank/Grant registers & audited reversals' },
    { id: 'erp-pm-poshan', groupLabel: 'Operations & Admin', label: 'PM POSHAN Mid-Day Meal', icon: 'meal', tag: 'ERP', roles: ['super_admin', 'principal', 'office', 'pm_poshan', 'auditor'], sub: 'Daily meal attendance, norm-based consumption & stock balance ledger' },
    { id: 'erp-office', groupLabel: 'Operations & Admin', label: 'Office & Correspondence', icon: 'clipboard', tag: 'ERP', roles: ['super_admin', 'principal', 'office', 'auditor'], sub: 'Official letters, office orders, inward/outward mail, SMDC minutes & correspondence' },
    { id: 'erp-assets', groupLabel: 'Operations & Admin', label: 'Assets & Inventory', icon: 'layers', tag: 'ERP', roles: ['super_admin', 'principal', 'academic', 'office', 'teacher', 'auditor'], sub: 'Asset master register, stock receipt/issue/balance, furniture/equipment, verification & 36 reports' },
    { id: 'erp-library', groupLabel: 'Operations & Admin', label: 'Library Management', icon: 'book', tag: 'ERP', roles: ['super_admin', 'principal', 'librarian', 'teacher', 'student', 'auditor'], sub: 'Book catalogue, accession register, issue/return & circulation register' },

    { group: 'Quality & Notices', roles: ['super_admin', 'principal', 'academic', 'office', 'teacher', 'pm_poshan', 'librarian', 'student', 'parent', 'auditor'] },
    { id: 'erp-gunotsav', groupLabel: 'Quality & Notices', label: 'Gunotsav Quality Portal', icon: 'trophy', tag: 'ERP', roles: ['super_admin', 'principal', 'academic', 'office', 'teacher', 'auditor'], sub: 'Gunotsav checklist domains, verification scoring & private vault evidence' },
    { id: 'erp-documents', groupLabel: 'Quality & Notices', label: 'Documents & Reports', icon: 'file', tag: 'ERP', roles: ['super_admin', 'principal', 'academic', 'office', 'teacher', 'auditor'], sub: 'Official letters, notices, Gunotsav/UDISE+/MIS reports, SMDC minutes & versioned archive' },
    { id: 'erp-comm', groupLabel: 'Quality & Notices', label: 'Communication & Calendar', icon: 'mail', tag: 'ERP', roles: ['super_admin', 'principal', 'academic', 'office', 'teacher', 'pm_poshan', 'librarian', 'student', 'parent', 'auditor'], sub: 'Targeted announcements, bilingual circulars, read receipts & academic calendar' },

    { group: 'School Setup & Security', roles: [...STAFF, 'auditor'] },
    { id: 'school-setup', groupLabel: 'School Setup & Security', label: 'School & Sessions', icon: 'school', roles: STAFF, sub: 'School profile, UDISE/board details & Academic Session lifecycle' },
    { id: 'timings', groupLabel: 'School Setup & Security', label: 'Periods & Recess Timings', icon: 'clock', roles: STAFF, sub: 'Daily period schedule and Upper Primary & Secondary recess windows' },
    { id: 'classes', groupLabel: 'School Setup & Security', label: 'Classes', icon: 'layers', roles: STAFF, sub: 'Secondary (VI–X) & Higher Secondary (XI–XII) classes' },
    { id: 'sections', groupLabel: 'School Setup & Security', label: 'Sections & Rooms', icon: 'grid', roles: STAFF, sub: 'Sections, streams, classrooms & Class Teachers' },
    { id: 'subjects', groupLabel: 'School Setup & Security', label: 'Subjects', icon: 'book', roles: STAFF, sub: 'Core, Grammar, EVS & Optional subjects offered by the school' },
    { id: 'assignments', groupLabel: 'School Setup & Security', label: 'Subject Assignments', icon: 'link', roles: STAFF, sub: 'Allocate teachers & weekly period quotas to classes and sections' },
    { id: 'portal-links', groupLabel: 'School Setup & Security', label: 'Portal Account Links', icon: 'link', tag: 'ERP', roles: ['super_admin', 'principal', 'office', 'auditor'], sub: 'Bind student & parent user logins to verified profiles' },
    { id: 'users', groupLabel: 'School Setup & Security', label: 'User Accounts & Roles', icon: 'shield', roles: ADMIN_ROLES, sub: 'Manage staff, teacher, student & parent accounts and wing permissions' },
    { id: 'erp-registrations', groupLabel: 'School Setup & Security', label: 'User Registration Management', icon: 'users', tag: 'ERP', roles: ADMIN_ROLES, sub: 'Review Principal, Office & Teacher applications, verify Employee IDs & activate accounts' },
    { id: 'security-settings', groupLabel: 'School Setup & Security', label: 'Security & Settings', icon: 'lock', tag: 'ERP', roles: AUDIT_READERS, sub: 'Role permissions, centralized audit trail, active sessions, backup verification & bilingual settings' },

    { group: 'My Workspace', roles: ['student', 'parent', 'teacher'] },
    { id: 'portal-student', groupLabel: 'My Workspace', label: 'Student Portal', icon: 'user', tag: 'ERP', roles: ['student'], sub: 'Your personal timetable, attendance, results, homework & materials' },
    { id: 'portal-parent', groupLabel: 'My Workspace', label: 'Parent Portal', icon: 'users', tag: 'ERP', roles: ['parent'], sub: 'Verified child attendance, results, timetable & teacher communication' },
    { id: 'portal-teacher', groupLabel: 'My Workspace', label: 'Teacher Portal', icon: 'book', tag: 'ERP', roles: ['teacher'], sub: 'Assigned classes, section reports, study materials, leaves & messages' },
    { id: 'my', groupLabel: 'My Workspace', label: 'My Today & Classes', icon: 'book', roles: ['teacher'], sub: 'Your daily schedule and assigned individual classes' },
    { id: 'my-timetable', groupLabel: 'My Workspace', label: 'My Weekly Timetable', icon: 'calendar', roles: ['teacher'], sub: 'Personal weekly teaching routine with Excel & PDF downloads' },
  ];
  const PAGES = {
    dashboard: pageDashboard, timetable: pageTimetable, 'erp-timetable': el => window.renderErpTimetableHub(el), 'erp-timetable-approval': el => window.renderErpTimetableApprovalPage(el), 'erp-attendance': el => window.renderErpAttendancePage(el), 'erp-academics': el => window.renderErpAcademicsPage(el), 'erp-finance': el => window.renderErpFinancePage(el), 'erp-pm-poshan': el => window.renderErpPmPoshanPage(el), 'erp-office': el => window.renderErpOfficePage(el), 'erp-assets': el => window.renderErpAssetsPage(el), 'erp-library': el => window.renderErpLibraryPage(el), 'erp-gunotsav': el => window.renderErpGunotsavPage(el), 'erp-documents': el => window.renderErpDocumentsPage(el), 'erp-comm': el => window.renderErpCommunicationPage(el), 'portal-student': el => window.renderStudentPortalPage(el), 'portal-parent': el => window.renderParentPortalPage(el), 'portal-teacher': el => window.renderTeacherPortalPage(el), 'portal-links': el => window.renderPortalAccessAdminPage(el), 'class9-prep': el => window.renderClass9PrepPage(el), 'v2-engine': pageV2Engine, 'hs-engine': pageHsEngine, docusign: pageDocusign, teachers: el => pageCrud(el, 'teachers'),
    'students-import': el => window.renderErpStudentsPage(el), 'erp-staff': el => window.renderErpStaffPage(el), 'school-setup': pageSchoolSetup,
    classes: el => pageCrud(el, 'classes'), sections: el => pageCrud(el, 'sections'), subjects: el => pageCrud(el, 'subjects'),
    assignments: el => pageCrud(el, 'assignments'), timings: pageTimings, users: el => pageCrud(el, 'users'),
    'erp-registrations': el => window.ErpRegistration.renderRegistrationAdminPage(el),
    'security-settings': el => window.renderSecuritySettingsPage(el),
    my: pageMy, 'my-timetable': pageMyTimetable,
  };
  async function refreshMeta() {
    if (!state.user) return null;
    try {
      state.meta = await api('GET', '/api/meta');
      syncContextBar();
      return state.meta;
    } catch (_) {
      return null;
    }
  }
  window.PortalBridge = {
    api, download, toast, modal, closeModal, confirmBox, refreshMeta,
    renderLoading, renderEmpty, renderAlert, renderPager,
    ui: window.ErpUiKit,
    esc, ic, can, getUser: () => state.user, getMeta: () => state.meta,
  };
  const defaultRouteFor = u => {
    const r = u?.role;
    return r === 'teacher' ? 'portal-teacher'
      : r === 'student' ? 'portal-student'
      : r === 'parent' ? 'portal-parent'
      : r === 'pm_poshan' ? 'erp-pm-poshan'
      : r === 'librarian' ? 'erp-library'
      : r === 'auditor' ? 'security-settings'
      : 'dashboard';
  };
  const defaultRoute = () => defaultRouteFor(state.user);

  function formatTimetableStateBadge(ttStatus) {
    const st = String(ttStatus?.state || 'DRAFT').toUpperCase();
    if (st === 'PUBLISHED') return { cls: 'ok', symbol: '●', label: 'Published' };
    if (st === 'APPROVED') return { cls: 'info', symbol: '✓', label: 'Approved' };
    if (st === 'UNDER_PRINCIPAL_REVIEW') return { cls: 'warn', symbol: '◐', label: 'Under Review' };
    if (st === 'SUBMITTED_FOR_APPROVAL') return { cls: 'warn', symbol: '◐', label: 'Pending Approval' };
    if (st === 'REJECTED') return { cls: 'bad', symbol: '✕', label: 'Rejected' };
    if (st === 'RETURNED_FOR_CORRECTION') return { cls: 'warn', symbol: '↺', label: 'Returned' };
    if (st === 'VALIDATED') return { cls: 'info', symbol: '◐', label: 'Validated' };
    return { cls: 'warn', symbol: '○', label: 'Draft' };
  }

  function syncContextBar() {
    const bar = $('#tb-context-bar');
    if (!bar || !state.user || !state.meta) return;
    const isStaff = can(STAFF);
    const sessName = state.meta.active_session?.session_name || '2026–27';
    const ttSt = state.meta.timetable_status || { state: 'DRAFT', version_name: 'Working' };
    const stBadge = formatTimetableStateBadge(ttSt);
    const crit = Number(ttSt.critical_issues || 0);
    const uw = state.user.wing;
    const wingTxt = uw === 'hs' ? 'Wing: XI–XII' : uw === 'secondary' ? 'Wing: VI–X' : '';

    const sessTag = isStaff
      ? `<a class="ctx-pill info" href="#/school-setup" title="Active Academic Session — click to manage sessions">${ic('calendar')}<span>Session: ${esc(sessName)}</span></a>`
      : `<span class="ctx-pill info" title="Active Academic Session">${ic('calendar')}<span>Session: ${esc(sessName)}</span></span>`;

    const ttHref = isStaff ? '#/timetable' : '#/my-timetable';
    const frozenLbl = ttSt.is_frozen ? ' · Frozen' : '';
    const frozenTip = ttSt.is_frozen ? ` · Frozen by ${ttSt.frozen_by || 'Principal'}` : '';
    const ttTag = `<a class="ctx-pill ${crit > 0 ? 'bad' : stBadge.cls}" href="${ttHref}" title="Timetable Status: ${esc(ttSt.version_name || '')} (${esc(stBadge.label)})${frozenTip}${crit > 0 ? ' · ' + crit + ' critical issue(s)' : ''}"><span>${stBadge.symbol}</span><span>Timetable: ${esc(stBadge.label)}${esc(frozenLbl)}${crit > 0 ? ` (${crit} Issue${crit === 1 ? '' : 's'})` : ''}</span></a>`;

    const wingTag = wingTxt
      ? `<span class="ctx-pill" title="Assigned Academic Wing">${ic('layers')}<span>${esc(wingTxt)}</span></span>`
      : '';

    bar.innerHTML = `${sessTag}${ttTag}${wingTag}`;
  }

  async function refreshNotifications() {
    const listEl = $('#notif-dd-list');
    const badgeEl = $('#notif-bell-count');
    const subEl = $('#notif-dd-sub');
    if (!listEl || !state.user) return;
    try {
      const res = await api('GET', '/api/erp/comm/announcements');
      const items = res.items || [];
      const alerts = [];
      const ttSt = state.meta?.timetable_status || {};
      if (ttSt.state && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(String(ttSt.state).toUpperCase()) && can(['super_admin', 'principal'])) {
        alerts.push({ title: `Timetable Pending Clearance (${ttSt.version_name || 'Version'})`, meta: 'Action Required · Timetable Approval', href: '#/erp-timetable-approval', unread: true });
      }
      items.slice(0, 6).forEach((a) => {
        alerts.push({
          title: a.title || 'School Notice',
          meta: `${String(a.category || 'Notice').replace(/_/g, ' ')}${a.event_date ? ` · ${a.event_date}` : ''}`,
          href: '#/erp-comm',
          unread: !a.is_acknowledged,
        });
      });
      const unreadCount = alerts.filter((x) => x.unread).length;
      if (badgeEl) {
        badgeEl.textContent = String(unreadCount > 9 ? '9+' : unreadCount);
        badgeEl.classList.toggle('hidden', unreadCount === 0);
      }
      if (subEl) subEl.textContent = alerts.length ? `${unreadCount} unread · ${alerts.length} shown` : 'All caught up';
      listEl.innerHTML = alerts.length
        ? alerts.map((a) => `<a class="notif-dd-item${a.unread ? ' is-unread' : ''}" href="${esc(a.href)}"><strong>${esc(a.title)}</strong><small>${esc(a.meta)}</small></a>`).join('')
        : '<div class="muted" style="padding:14px;font-size:12.5px;text-align:center">No recent notices in this session.</div>';
    } catch {
      if (badgeEl) badgeEl.classList.add('hidden');
      listEl.innerHTML = '<div class="muted" style="padding:12px;font-size:12.5px">Notifications unavailable right now.</div>';
    }
  }

  async function enterApp(user, fromLogin, explicitRoute = null) {
    state.user = user;
    try { state.meta = await api('GET', '/api/meta'); } catch (e) { toast(e.message, 'error'); return; }
    $('#login-view').classList.add('hidden');
    $('#registration-view')?.classList.add('hidden');
    $('#office-role-view')?.classList.add('hidden');
    $('#app-view').classList.remove('hidden');
    setSessionLight(true);
    const isOfficePortalUser = OFFICE_PORTAL_ROLES.includes(user.base_role || user.role);
    const swRoleBtn = $('#switch-office-role-btn');
    if (swRoleBtn) swRoleBtn.classList.toggle('hidden', !isOfficePortalUser);
    const topOfficeBtn = $('#topbar-office-roles-btn');
    if (topOfficeBtn) topOfficeBtn.classList.toggle('hidden', !isOfficePortalUser);
    const allowed = NAV.filter(n => n.roles.includes(user.role));
    const linkCnt = allowed.filter(n => n.id).length;
    const grouped = [];
    allowed.forEach(n => {
      if (n.group) { grouped.push({ group: n.group, links: [] }); }
      else if (n.id) {
        let g = grouped.find(x => x.group === n.groupLabel);
        if (!g) { g = { group: n.groupLabel || 'Menu', links: [] }; grouped.push(g); }
        g.links.push(n);
      }
    });
    let savedGroups = {};
    try { savedGroups = JSON.parse(localStorage.getItem('edtech-sb-groups') || '{}') || {}; } catch { savedGroups = {}; }
    const navHtml = grouped.filter(g => g.links.length).map((g, gi) => {
      const isCol = savedGroups[g.group] === false;
      return `
      <div class="sb-section" data-sb-sec="${esc(g.group)}">
        <button type="button" class="sb-group-btn" aria-expanded="${isCol ? 'false' : 'true'}" data-sb-toggle="${gi}" data-sb-group="${esc(g.group)}">
          <span>${esc(g.group)}</span><span class="sb-chev">▾</span>
        </button>
        <div class="sb-group-body${isCol ? ' collapsed' : ''}" data-sb-body="${gi}">
          ${g.links.map(n => `<a class="sb-link" href="#/${n.id}" data-route="${n.id}" data-tooltip="${esc(n.label)}" title="${esc(n.label)}"><span class="sb-ico-wrap" data-sb-3d="${esc(window.EduPortalIcons3D?.forRoute(n.id) || 'school')}">${ic(n.icon)}</span><span>${n.label}</span>${n.tag ? `<span class="tag">${n.tag}</span>` : ''}</a>`).join('')}
        </div>
      </div>`;
    }).join('');
    const filterHtml = linkCnt > 8 ? `<div class="sb-filter-wrap"><input type="search" id="sb-filter" class="sb-filter" placeholder="Find module…" aria-label="Filter navigation menu"></div>` : '';
    $('#sb-nav').innerHTML = filterHtml + navHtml;
    $$('.sb-group-btn', $('#sb-nav')).forEach(btn => {
      btn.onclick = () => {
        const exp = btn.getAttribute('aria-expanded') === 'true';
        btn.setAttribute('aria-expanded', String(!exp));
        $(`[data-sb-body="${btn.dataset.sbToggle}"]`, $('#sb-nav'))?.classList.toggle('collapsed', exp);
        if (btn.dataset.sbGroup) {
          savedGroups[btn.dataset.sbGroup] = !exp;
          try { localStorage.setItem('edtech-sb-groups', JSON.stringify(savedGroups)); } catch { /* ignore */ }
        }
      };
    });
    const sbFilter = $('#sb-filter');
    if (sbFilter) {
      sbFilter.oninput = () => {
        const q = sbFilter.value.trim().toLowerCase();
        $$('.sb-section', $('#sb-nav')).forEach(sec => {
          let vis = 0;
          $$('.sb-link', sec).forEach(a => {
            const match = !q || a.textContent.toLowerCase().includes(q);
            a.style.display = match ? '' : 'none';
            if (match) vis++;
          });
          sec.style.display = vis ? '' : 'none';
          if (q && vis) {
            $('.sb-group-btn', sec)?.setAttribute('aria-expanded', 'true');
            $('.sb-group-body', sec)?.classList.remove('collapsed');
          }
        });
      };
    }
    const av = initials(user.full_name);
    const qsInput = $('#top-quick-search');
    const qsPop = $('#top-search-pop');
    if (qsInput && qsPop) {
      const permittedModules = allowed.filter(n => n.id);
      const renderQuickResults = (raw) => {
        const q = String(raw || '').trim().toLowerCase();
        const matches = (q
          ? permittedModules.filter(n => n.label.toLowerCase().includes(q) || (n.groupLabel || '').toLowerCase().includes(q) || (n.sub || '').toLowerCase().includes(q))
          : permittedModules.slice(0, 7)
        ).slice(0, 8);
        if (!matches.length) {
          qsPop.innerHTML = '<div class="muted" style="padding:10px 12px;font-size:12.5px">No matching modules available for your role.</div>';
        } else {
          qsPop.innerHTML = matches.map(m =>
            `<button type="button" class="tb-search-item" role="option" data-qs-route="${esc(m.id)}"><span>${esc(m.label)}</span><small>${esc(m.groupLabel || 'Module')}</small></button>`
          ).join('');
          $$('.tb-search-item', qsPop).forEach(btn => {
            btn.addEventListener('click', () => {
              const r = btn.dataset.qsRoute;
              qsPop.classList.remove('open');
              qsInput.value = '';
              if (r) location.hash = '#/' + r;
            });
          });
        }
        qsPop.classList.add('open');
      };
      qsInput.onfocus = () => renderQuickResults(qsInput.value);
      qsInput.oninput = () => renderQuickResults(qsInput.value);
      qsInput.onkeydown = (e) => {
        if (e.key === 'Escape') { qsPop.classList.remove('open'); qsInput.blur(); }
        if (e.key === 'Enter') {
          const first = qsPop.querySelector('.tb-search-item');
          if (first) { e.preventDefault(); first.click(); }
        }
      };
      if (!window._portalQuickSearchBound) {
        window._portalQuickSearchBound = true;
        document.addEventListener('click', (e) => {
          const wrap = $('#tb-search-wrap');
          const pop = $('#top-search-pop');
          if (wrap && pop && !wrap.contains(e.target)) pop.classList.remove('open');
        });
        document.addEventListener('keydown', (e) => {
          if ((e.ctrlKey || e.metaKey) && String(e.key || '').toLowerCase() === 'k') {
            const inp = $('#top-quick-search');
            if (inp && !$('#app-view')?.classList.contains('hidden')) {
              e.preventDefault();
              inp.focus();
              inp.select();
            }
          }
        });
      }
    }
    $('#sb-user').innerHTML = `<div class="avatar" style="width:34px;height:34px;font-size:12px">${av}</div><div><b>${esc(user.full_name)}</b><small>${esc(user.role_label)}</small></div>`;
    $('#avatar-btn').textContent = av;
    $('#role-badge').innerHTML = esc(user.role_label);
    $('#dd-head').innerHTML = `<strong>${esc(user.full_name)}</strong><small>@${esc(user.username)} · ${esc(user.role_label)}</small>`;
    const canRename = can(EDITORS);
    const sbRen = $('#sb-rename-school');
    if (sbRen) sbRen.classList.toggle('hidden', !canRename);
    const topRen = $('#top-rename-school-btn');
    if (topRen) {
      topRen.disabled = !canRename;
      topRen.style.cursor = canRename ? 'pointer' : 'default';
      topRen.title = canRename ? 'Click to rewrite the school name' : (state.meta?.school || 'School');
      const editIc = topRen.querySelector('[data-icon="edit"]');
      if (editIc) editIc.style.display = canRename ? '' : 'none';
    }
    if (state.meta?.school) syncSchoolNameUI(state.meta.school);
    syncContextBar();
    refreshNotifications();
    if (fromLogin) {
      const target = explicitRoute || defaultRoute();
      history.replaceState(null, '', '/#/' + target);
      await router();
      toast(`Welcome, ${user.full_name}! Signed in as ${user.role_label}.`, 'success');
    } else {
      if (location.pathname !== '/') {
        const target = explicitRoute || location.hash.replace(/^#\/?/, '') || defaultRoute();
        history.replaceState(null, '', '/#/' + target);
      }
      await router();
    }
  }

  async function router() {
    if (!state.user) return;
    if (state.user.office_portal_entry) {
      const attempted = location.hash.replace(/^#\/?/, '');
      if (attempted && attempted !== 'office-roles') {
        toast('Please select an assigned Office administrative role to continue.', 'warn');
      }
      history.replaceState(null, '', '/office/role-selection');
      await showOfficeRoleSelection(state.user);
      return;
    }
    const rawHash = location.hash.replace(/^#\/?/, '') || defaultRoute();
    const [routePart, queryPart] = rawHash.split('?');
    let route = routePart || defaultRoute();
    window.PortalRouteQuery = new URLSearchParams(queryPart || '');
    if (route === 'office-roles') {
      const br = state.user.base_role || state.user.role;
      if (OFFICE_PORTAL_ROLES.includes(br)) {
        try { await api('POST', '/api/erp/office-roles/clear', {}); } catch { /* ignore */ }
        state.user.office_portal_entry = true;
        await showOfficeRoleSelection(state.user);
        return;
      }
      route = defaultRoute();
      history.replaceState(null, '', '/#/' + route);
      toast('Access denied: Office Administration Role Selection is only for Office accounts.', 'error');
      return router();
    }
    const nav = NAV.find(n => n.id === route && n.roles.includes(state.user.role));
    if (!nav) {
      if (route && route !== defaultRoute()) {
        toast('Access denied: you do not have permission to access that dashboard.', 'error');
      }
      route = defaultRoute();
      history.replaceState(null, '', '/#/' + route);
      return router();
    }
    if (state.cleanup) { state.cleanup(); state.cleanup = null; }
    $$('.sb-link').forEach(a => {
      const isAct = a.dataset.route === route;
      a.classList.toggle('active', isAct);
      if (isAct) {
        const bodyEl = a.closest('.sb-group-body');
        if (bodyEl) {
          bodyEl.classList.remove('collapsed');
          bodyEl.previousElementSibling?.setAttribute('aria-expanded', 'true');
        }
      }
    });
    const bc = $('#page-breadcrumb');
    if (bc) {
      const homeRt = defaultRoute();
      if (window.ErpUiKit?.breadcrumbs) {
        const trail = [];
        if (route !== homeRt) trail.push({ label: 'Home', href: `#/${homeRt}` });
        if (nav.groupLabel) trail.push({ label: nav.groupLabel });
        trail.push({ label: nav.label });
        bc.innerHTML = window.ErpUiKit.breadcrumbs(trail);
      } else {
        bc.textContent = nav.groupLabel ? `${nav.groupLabel} › ${nav.label}` : nav.label;
      }
    }
    $('#page-title').textContent = nav.label;
    $('#page-sub').textContent = nav.sub || '';
    document.title = `${nav.label} · ${state.meta?.school || 'Fuleswari EduPortal'}`;
    $('#app-view').classList.remove('nav-open');
    $('#menu-btn')?.setAttribute('aria-expanded', 'false');
    const content = $('#content');
    content.innerHTML = `<div class="page" id="page"></div>`;
    const page = $('#page');
    page.innerHTML = skeleton();
    try {
      await PAGES[route](page);
      page.classList.add('view-pane');
      const hdrH2 = page.querySelector('.erp-header h2');
      if (hdrH2 && window.EduPortalIcons3D && !hdrH2.querySelector('.erp-hdr-art')) {
        const artKey = window.EduPortalIcons3D.forRoute(route);
        const badge = document.createElement('span');
        badge.className = 'erp-hdr-art';
        badge.setAttribute('aria-hidden', 'true');
        badge.innerHTML = window.EduPortalIcons3D.getSvg(artKey);
        hdrH2.classList.add('erp-header-title-wrap');
        hdrH2.prepend(badge);
      }
      page.querySelectorAll('[data-count-to]').forEach(node => {
        if (!node.dataset.counted) {
          node.dataset.counted = '1';
          window.PortalMotion?.countUp(node, Number(node.dataset.countTo || 0), 650);
        }
      });
      window.ErpUiKit?.bindAccessibleLabels(page);
    }
    catch (e) {
      if (e.status !== 401) {
        page.innerHTML = `<div class="card empty">
          ${ic('alert')}
          <h3>Unable to Load Section</h3>
          <p>${esc(e.message || 'An unexpected error occurred while loading this view.')}</p>
          <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin-top:12px">
            <button type="button" class="btn btn-primary btn-sm" id="page-retry-btn">${ic('refresh')} Try Again</button>
            <a class="btn btn-ghost btn-sm" href="#/dashboard">Return to Dashboard</a>
          </div>
        </div>`;
        $('#page-retry-btn', page)?.addEventListener('click', () => router());
      }
    }
    window.scrollTo({ top: 0 });
  }
  const skeleton = () => `<div class="grid g-4">${'<div class="skeleton" style="height:96px"></div>'.repeat(4)}</div><div class="skeleton mt" style="height:320px"></div>`;

  function initShell() {
    window.addEventListener('hashchange', router);
    const setNavOpen = open => {
      const appEl = $('#app-view');
      if (!appEl) return;
      appEl.classList.toggle('nav-open', Boolean(open));
      $('#menu-btn')?.setAttribute('aria-expanded', open ? 'true' : 'false');
    };
    $('#menu-btn').onclick = () => setNavOpen(!$('#app-view').classList.contains('nav-open'));
    $('#sb-overlay').onclick = () => setNavOpen(false);
    const sbCollapseBtn = $('#sb-collapse-btn');
    const applySbCompact = (compact) => {
      const appEl = $('#app-view');
      appEl?.classList.toggle('sb-compact', Boolean(compact));
      if (sbCollapseBtn) {
        sbCollapseBtn.setAttribute('aria-pressed', String(Boolean(compact)));
        sbCollapseBtn.title = compact ? 'Expand Sidebar' : 'Collapse Sidebar';
      }
      try { localStorage.setItem('edtech-sb-compact', compact ? '1' : '0'); } catch { /* ignore */ }
    };
    try { applySbCompact(localStorage.getItem('edtech-sb-compact') === '1'); } catch { applySbCompact(false); }
    sbCollapseBtn?.addEventListener('click', () => {
      applySbCompact(!$('#app-view')?.classList.contains('sb-compact'));
    });
    $('#sb-help-btn')?.setAttribute('data-tooltip', 'Smart Owl Guide');
    $('#logout-btn')?.setAttribute('data-tooltip', 'Sign out');
    $('.skip-link')?.addEventListener('click', () => {
      setTimeout(() => $('#content')?.focus(), 10);
    });
    const sbRen = $('#sb-rename-school');
    if (sbRen) sbRen.onclick = openRenameSchoolModal;
    const topRen = $('#top-rename-school-btn');
    if (topRen) topRen.onclick = openRenameSchoolModal;
    const langBtn = $('#lang-toggle-btn');
    if (langBtn) langBtn.onclick = () => window.ErpI18n?.toggle();
    const motionBtn = $('#motion-pref-btn');
    const syncMotionBtn = () => {
      if (!motionBtn || !window.PortalMotion) return;
      const on = window.PortalMotion.isEnabled();
      motionBtn.classList.toggle('is-on', on);
      motionBtn.classList.toggle('is-off', !on);
      motionBtn.setAttribute('aria-pressed', String(on));
      motionBtn.textContent = window.PortalMotion.isReducedSystem() && !on ? 'Reduced (OS)' : (on ? 'On' : 'Off');
    };
    syncMotionBtn();
    window.PortalMotion?.subscribe(syncMotionBtn);
    motionBtn?.addEventListener('click', e => {
      e.stopPropagation();
      if (!window.PortalMotion) return;
      if (window.PortalMotion.isReducedSystem()) {
        toast('Your system Reduced Motion preference is active; animations stay minimized.', 'info');
        syncMotionBtn();
        return;
      }
      const next = window.PortalMotion.toggle();
      toast(next ? 'Smart Owl & UI animations enabled.' : 'Reduced motion mode active (animations paused).', 'info');
    });
    const dd = $('#user-dropdown');
    const avBtn = $('#avatar-btn');
    const nDd = $('#notif-dropdown');
    const nBtn = $('#notif-bell-btn');
    const setMenuOpen = open => {
      dd?.classList.toggle('open', Boolean(open));
      avBtn?.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) setNotifOpen(false);
    };
    const setNotifOpen = open => {
      nDd?.classList.toggle('open', Boolean(open));
      nBtn?.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open) dd?.classList.remove('open');
    };
    avBtn.onclick = e => { e.stopPropagation(); setMenuOpen(!dd.classList.contains('open')); };
    nBtn?.addEventListener('click', e => {
      e.stopPropagation();
      const willOpen = !nDd?.classList.contains('open');
      setNotifOpen(willOpen);
      if (willOpen) refreshNotifications();
    });
    nDd?.querySelector('.notif-all-link')?.addEventListener('click', () => setNotifOpen(false));
    document.addEventListener('click', e => {
      if (!e.target.closest('.user-menu')) setMenuOpen(false);
      if (!e.target.closest('.notif-menu')) setNotifOpen(false);
    });
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      if (dd.classList.contains('open')) {
        setMenuOpen(false);
        avBtn?.focus();
      } else if (nDd?.classList.contains('open')) {
        setNotifOpen(false);
        nBtn?.focus();
      } else if ($('#app-view')?.classList.contains('nav-open')) {
        setNavOpen(false);
        $('#menu-btn')?.focus();
      }
    });
    const doLogout = async () => {
      dd.classList.remove('open');
      setSessionLight(false);
      playLightsCurtain('off');
      try { await api('POST', '/api/logout'); } catch { /* ignore */ }
      setTimeout(() => {
        state.user = null;
        history.replaceState(null, '', '/');
        showLogin(true);
        toast('Lights off — you have been signed out.', 'info');
      }, 420);
    };
    $('#logout-btn').onclick = doLogout;
    $('#sb-help-btn')?.addEventListener('click', () => {
      modal({
        title: 'Smart Owl AI Assistant & Portal Guide',
        icon: 'info',
        size: 'md',
        hideCancel: true,
        closeText: 'Close',
        body: `
          <div style="display:grid;gap:12px">
            <div class="owl-workflow-banner" id="help-owl-banner">
              <div id="help-owl-slot"></div>
              <div style="flex:1;min-width:0">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                  <strong style="font-size:13.5px;color:#1e293b">Fuleswari Smart Owl AI Assistant</strong>
                  <span class="badge badge-info" id="owl-ai-mode-badge">Checking SDK...</span>
                </div>
                <span class="muted" id="owl-ai-subtext" style="font-size:12.5px;display:block;margin-top:2px">Ask about live school status, timetable approvals, workload, attendance, or workflows.</span>
              </div>
            </div>
            <div class="card" style="padding:12px 14px;background:#ffffff;border:1px solid #e2e8f0">
              <label for="owl-ai-question" style="display:block;font-size:12.5px;font-weight:700;color:#1e293b;margin-bottom:6px">Ask Smart Owl (Role-Scoped Read-Only ERP Assistant)</label>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">
                <button type="button" class="btn btn-sm btn-ghost owl-ai-chip" data-q="Give me a quick overview of the school and active timetable status.">School &amp; Timetable Overview</button>
                <button type="button" class="btn btn-sm btn-ghost owl-ai-chip" data-q="Summarize timetable readiness and teacher workloads.">Timetable &amp; Workloads</button>
                <button type="button" class="btn btn-sm btn-ghost owl-ai-chip" data-q="Check today attendance, PM Poshan stock, and recent notices.">Attendance, Poshan &amp; Notices</button>
              </div>
              <div style="display:flex;gap:8px;align-items:flex-end">
                <textarea id="owl-ai-question" class="input" rows="2" maxlength="1500" placeholder="Ask a question (e.g., How is timetable approval looking today?)..." style="flex:1;min-width:0;resize:vertical"></textarea>
                <button type="button" class="btn btn-primary" id="owl-ai-ask-btn">Ask Owl</button>
              </div>
              <div id="owl-ai-reply" style="margin-top:10px;padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px;line-height:1.55;color:#1e293b;white-space:pre-wrap;display:none"></div>
              <div id="owl-ai-meta" class="muted" style="margin-top:6px;font-size:11.5px;display:none"></div>
            </div>
            <div class="card" style="padding:12px 14px;background:#f8fafc">
              <strong style="display:block;font-size:13px;margin-bottom:6px">Quick Workflow Guide</strong>
              <ul style="margin:0;padding-left:18px;font-size:12.5px;line-height:1.6;color:#334155">
                <li><b>Timetables:</b> Academic In-Charge validates &amp; submits drafts; Principal holds exclusive Approve, Return/Reject, Publish &amp; Freeze clearance.</li>
                <li><b>Substitutions &amp; Analytics:</b> Assign daily substitutes safely without altering the master schedule, or inspect workload balancing proposals cleanly.</li>
                <li><b>Exports &amp; Reports:</b> Every PDF &amp; Excel sheet stamps your Academic Session, Version, and Official Approval / DRAFT status.</li>
                <li><b>Accessibility:</b> Toggle <b>UI Animations</b> On/Off anytime from your top-right avatar menu (also honors system <code>prefers-reduced-motion</code>).</li>
              </ul>
            </div>
          </div>
        `,
        onOpen: mDlg => {
          const slot = $('#help-owl-slot', mDlg);
          const owlCtrl = (slot && window.SmartOwl)
            ? window.SmartOwl.mount(slot, {
              size: 'sm',
              theme: 'light',
              variant: isOfficePortalUser(state.user) ? 'office' : 'academic',
              state: 'guide',
              showBubble: false,
            })
            : null;
          const badge = $('#owl-ai-mode-badge', mDlg);
          const subtext = $('#owl-ai-subtext', mDlg);
          const qInput = $('#owl-ai-question', mDlg);
          const askBtn = $('#owl-ai-ask-btn', mDlg);
          const replyBox = $('#owl-ai-reply', mDlg);
          const metaBox = $('#owl-ai-meta', mDlg);

          api('GET', '/api/erp/assistant/status').then(st => {
            if (badge) {
              if (st.ready_for_llm) {
                badge.textContent = `Antigravity AI (${st.backend})`;
                badge.className = 'badge badge-ok';
              } else if (st.sdk_installed) {
                badge.textContent = 'Antigravity SDK Ready · API Key Needed';
                badge.className = 'badge badge-warn';
              } else {
                badge.textContent = 'Live ERP Snapshot';
                badge.className = 'badge badge-info';
              }
            }
            if (subtext && !st.credentials_configured) {
              subtext.textContent = 'Live role-scoped ERP snapshot active. Set GEMINI_API_KEY (or LiteRT/Ollama) for full conversational Antigravity AI.';
            }
          }).catch(() => {
            if (badge) badge.textContent = 'Portal Guide';
          });

          const runAsk = async () => {
            const q = (qInput?.value || '').trim();
            if (!q) {
              owlCtrl?.setState('guide', 'Type a question first');
              qInput?.focus();
              return;
            }
            if (askBtn) { askBtn.disabled = true; askBtn.textContent = 'Thinking...'; }
            owlCtrl?.setState('thinking', 'Checking live ERP records...');
            try {
              const res = await api('POST', '/api/erp/assistant/ask', { question: q });
              if (replyBox) {
                replyBox.style.display = 'block';
                replyBox.textContent = res.reply || 'No response available.';
              }
              if (metaBox) {
                const toolsText = (res.tools_used && res.tools_used.length) ? `Tools: ${res.tools_used.join(', ')}` : 'Read-only ERP scope';
                const modeLabel = res.mode === 'google_antigravity' ? `Google Antigravity SDK (${res.backend})` : 'Live ERP Snapshot (Read-Only)';
                metaBox.style.display = 'block';
                metaBox.textContent = `${modeLabel} · ${toolsText}`;
              }
              owlCtrl?.setState(res.mode === 'google_antigravity' ? 'success' : 'guide');
            } catch (err) {
              if (replyBox) {
                replyBox.style.display = 'block';
                replyBox.textContent = err.message || 'Assistant request failed.';
              }
              owlCtrl?.setState('error', 'Check request');
            } finally {
              if (askBtn) { askBtn.disabled = false; askBtn.textContent = 'Ask Owl'; }
            }
          };

          askBtn?.addEventListener('click', runAsk);
          qInput?.addEventListener('keydown', e => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              runAsk();
            }
          });
          mDlg.querySelectorAll('.owl-ai-chip').forEach(btn => {
            btn.addEventListener('click', () => {
              if (qInput) qInput.value = btn.getAttribute('data-q') || '';
              runAsk();
            });
          });
        },
      });
    });
    $('#dd-logout').onclick = doLogout;
    const orvLogoutBtn = $('#orv-logout-btn');
    if (orvLogoutBtn) orvLogoutBtn.onclick = doLogout;
    const orvEmptyLogoutBtn = $('#orv-empty-logout-btn');
    if (orvEmptyLogoutBtn) orvEmptyLogoutBtn.onclick = doLogout;
    const orvBackBtn = $('#orv-back-btn');
    if (orvBackBtn) orvBackBtn.onclick = doLogout;
    const goOfficeRoleSelector = async () => {
      dd.classList.remove('open');
      try { await api('POST', '/api/erp/office-roles/clear', {}); } catch { /* ignore */ }
      if (state.user) state.user.office_portal_entry = true;
      await showOfficeRoleSelection(state.user);
    };
    const swOfficeBtn = $('#switch-office-role-btn');
    if (swOfficeBtn) swOfficeBtn.onclick = goOfficeRoleSelector;
    const topOfficeBtn = $('#topbar-office-roles-btn');
    if (topOfficeBtn) topOfficeBtn.onclick = goOfficeRoleSelector;
    $('#my-privacy-btn')?.addEventListener('click', () => {
      dd.classList.remove('open');
      window.ErpLegal?.openMyPrivacyConsentsModal();
    });
    $('#chg-pw-btn').onclick = () => {
      dd.classList.remove('open');
      modal({ title: 'Change password', icon: 'key', size: 'sm', submitText: 'Update password',
        body: `<div class="form-grid"><div class="fg full"><label>Current password</label><input type="password" name="current" autocomplete="current-password"></div>
               <div class="fg full"><label>New password</label><input type="password" name="new" autocomplete="new-password" placeholder="e.g. School@2026"><div class="hint">Direction: At least 8 characters (no spaces) with letters (A–Z), numbers (0–9), and a special character (@ # $ !).</div></div>
               <div class="fg full"><label>Confirm new password</label><input type="password" name="confirm" autocomplete="new-password"></div></div>`,
        onSubmit: async f => {
          const d = formData(f);
          if (!d.new || d.new.length < 8 || /\s/.test(d.new) || !/[A-Za-z]/.test(d.new) || !/[0-9]/.test(d.new) || !/[^A-Za-z0-9\s]/.test(d.new)) {
            throw new Error('New password must be at least 8 characters (no spaces) with letters (A–Z), numbers (0–9), and a special character (e.g. School@2026).');
          }
          if (d.new !== d.confirm) throw new Error('New passwords do not match.');
          await api('POST', '/api/me/password', { current: d.current, new: d.new });
          toast('Password updated successfully.', 'success');
        } });
    };
  }

  /* ------------------------------------------------------------------ STAFF DASHBOARD */
  function greeting() { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; }

  async function pageDashboard(el) {
    const s = await api('GET', '/api/stats');
    if (state.meta) {
      if (s.active_session) state.meta.active_session = s.active_session;
      if (s.timetable_status) state.meta.timetable_status = s.timetable_status;
      if (s.approvals) state.meta.approvals = s.approvals;
      syncContextBar();
    }
    const pct = s.required ? Math.round(s.scheduled / s.required * 100) : 0;
    const role = state.user.role;
    const intro = {
      super_admin: 'Oversee platform configuration, role permissions, backups, audit logs, and school-wide ERP readiness.',
      principal: 'Review timetable readiness, validation health, approval status, and export printable reports.',
      academic: 'Configure classes & assignments, generate or edit timetables, resolve conflicts, and submit for publication.',
      office: 'Maintain academic sessions & student records, monitor schedule status, and export PDF or Excel routines.',
    }[role];
    const stats = [
      ['Teachers', s.counts.teachers, 'users', '#6366f1', 'linear-gradient(135deg,#6366f1,#8b5cf6)', 'teacher'],
      ['Classes', s.counts.classes, 'layers', '#0ea5e9', 'linear-gradient(135deg,#0ea5e9,#06b6d4)', 'class'],
      ['Sections', s.counts.sections, 'grid', '#f59e0b', 'linear-gradient(135deg,#f59e0b,#f97316)', 'section'],
      ['Subjects', s.counts.subjects, 'book', '#ec4899', 'linear-gradient(135deg,#ec4899,#f43f5e)', 'subject'],
    ];
    const quick = [
      ['timetable', 'Generate & edit timetable', 'wand', 'linear-gradient(135deg,#6366f1,#8b5cf6)', TT_EDITORS],
      ['erp-timetable-approval', 'Review & approve timetable', 'clipboard', 'linear-gradient(135deg,#059669,#10b981)', ['principal']],
      ['timetable', 'Inspect timetables', 'calendar', 'linear-gradient(135deg,#6366f1,#8b5cf6)', ['principal', 'office']],
      ['assignments', 'Manage subject assignments', 'link', 'linear-gradient(135deg,#10b981,#059669)', ['academic']],
      ['v2-engine', 'Validation & conflict check', 'shield', 'linear-gradient(135deg,#0ea5e9,#0284c7)', STAFF],
      ['teachers', 'Teachers & workload', 'users', 'linear-gradient(135deg,#6366f1,#8b5cf6)', ['academic']],
      ['school-setup', 'Academic session & setup', 'school', 'linear-gradient(135deg,#f59e0b,#d97706)', STAFF],
      ['students-import', 'Students & Excel import', 'download', 'linear-gradient(135deg,#8b5cf6,#6d28d9)', ['office', 'principal']],
      ['users', 'User accounts & roles', 'shield', 'linear-gradient(135deg,#f59e0b,#f97316)', ['principal']],
    ].filter(q => q[4].includes(role)).slice(0, 6);

    const isAcademic = can(TT_EDITORS);
    const isPrincipal = role === 'principal';
    const canClean = can(EDITORS);
    const maxLoad = Math.max(s.capacity * .75, ...s.workloads.map(w => w.periods));

    const sessName = s.active_session?.session_name || '2026–27';
    const sessStatus = s.active_session?.status || 'ACTIVE';
    const ttSt = s.timetable_status || { state: 'DRAFT', version_name: 'Working Timetable', critical_issues: 0, warnings_count: 0 };
    const stBadge = formatTimetableStateBadge(ttSt);
    const critCnt = Number(ttSt.critical_issues || 0);
    const warnCnt = Number(ttSt.warnings_count || 0);
    const unschCnt = Number(s.unscheduled || 0);
    const incSecCnt = Number(s.incomplete_sections || 0);
    const pendApp = Number(s.approvals?.pending || 0);
    const appReady = Number(s.approvals?.approved || 0);
    const pubCnt = Number(s.approvals?.published || 0);
    const rejCnt = Number(s.approvals?.rejected || 0);
    const compApp = Number(s.approvals?.completed || 0);

    const statusStripHTML = `
      <div class="dash-status-strip">
        <a class="dash-status-card ok" href="#/school-setup">
          <span class="dash-status-lbl">Active Academic Session</span>
          <div class="dash-status-val">${ic('calendar')} <span>${esc(sessName)}</span> <span class="badge green" style="font-size:10.5px">${esc(sessStatus)}</span></div>
          <span class="dash-status-sub">${esc(s.wing_label || 'All Wings')} · ${s.counts.sections} active sections</span>
        </a>
        <a class="dash-status-card ${stBadge.cls}" href="#/timetable">
          <span class="dash-status-lbl">Timetable Status</span>
          <div class="dash-status-val"><span>${stBadge.symbol} ${esc(stBadge.label)}</span> <span class="badge indigo" style="font-size:10.5px">${esc(ttSt.version_name || 'Current')}</span></div>
          <span class="dash-status-sub">Mode: ${esc(ttSt.mode || 'MANUAL')} · ${pct}% periods placed</span>
        </a>
        <a class="dash-status-card ${critCnt > 0 ? 'bad' : unschCnt > 0 ? 'warn' : 'ok'}" href="#/v2-engine">
          <span class="dash-status-lbl">Validation &amp; Unscheduled</span>
          <div class="dash-status-val">${critCnt > 0 ? `⚠️ ${critCnt} Conflict${critCnt === 1 ? '' : 's'}` : unschCnt > 0 ? `△ ${unschCnt} Unscheduled` : '✓ 0 Conflicts'}</div>
          <span class="dash-status-sub">${incSecCnt > 0 ? `${incSecCnt} section(s) incomplete · ${warnCnt} warning(s)` : `All ${s.counts.sections} sections fully scheduled`}</span>
        </a>
        <a class="dash-status-card ${pendApp > 0 || rejCnt > 0 ? 'warn' : 'ok'}" href="#/erp-timetable-approval">
          <span class="dash-status-lbl">Approvals &amp; Publication</span>
          <div class="dash-status-val">${ic('clipboard')} <span>${pendApp > 0 ? `${pendApp} Pending Approval` : appReady > 0 ? `${appReady} Approved` : rejCnt > 0 ? `${rejCnt} Returned` : pubCnt > 0 ? `${pubCnt} Published` : `${compApp} Cleared`}</span></div>
          <span class="dash-status-sub">${pendApp > 0 ? 'Awaiting Principal review & sign-off' : appReady > 0 ? 'Approved by Principal · Ready to publish →' : rejCnt > 0 ? 'Revision requested by Principal →' : 'Open Timetable Approval workflow →'}</span>
        </a>
      </div>`;

    const adminResetHTML = canClean ? `
      <div class="card mt" style="border-color:#fecaca;background:#fffafa;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;padding:14px 18px">
        <div>
          <strong style="color:#991b1b;font-size:13.5px">${ic('alert')} Administrative Timetable Reset</strong>
          <p class="muted" style="margin:2px 0 0;font-size:12.5px">Clears scheduled period placements across all sections while preserving Classes, Sections, Subjects, Teachers, and Assignments.</p>
        </div>
        <button type="button" class="btn btn-danger btn-sm" id="dash-clean-db">${ic('trash')} Reset All Scheduled Periods…</button>
      </div>` : '';

    const renderTimetableDetail = (hostEl, opts = {}) => {
      const embedded = Boolean(opts.embed);
      const actionBarButtons = `${isPrincipal ? `<button class="btn btn-ghost btn-sm" id="dash-reg-academic">${ic('clipboard')} Register Academic In-Charge</button>` : ''}${isAcademic ? `<button class="btn btn-ghost btn-sm" id="dash-timings">${ic('clock')} Periods &amp; Timings</button>` : ''}<a class="btn btn-ghost btn-sm" href="#/timetable">${ic('calendar')} Open Timetables</a><button class="btn btn-ghost btn-sm" id="dl-master">${ic('download')} Master Excel</button><button class="btn btn-ghost btn-sm" id="dl-master-pdf">${ic('download')} Master PDF</button><button class="btn btn-ghost btn-sm" id="daily-brief-btn">${ic('star')} Assembly Briefing</button>`;
      const topSectionHTML = embedded
        ? `<div class="erp-ops-bar">
            <div style="min-width:0"><strong style="font-size:13.5px;color:#0f172a">Timetable Operations &amp; Institutional Exports</strong><div class="muted" style="font-size:12px">Session ${esc(sessName)} · ${esc(s.wing_label || 'All Wings')}</div></div>
            <div class="erp-ops-actions">${actionBarButtons}</div>
          </div>`
        : `<div class="hero"><div><div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;opacity:.85;margin-bottom:4px">${esc(state.meta.school)} · Session ${esc(sessName)}</div><h2>${greeting()}, ${esc(state.user.full_name)} <span class="wave">👋</span></h2>
        <p>${intro} Today is ${new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}.</p></div>
        <div class="hero-actions">${isPrincipal ? `<button class="btn btn-ghost" id="dash-reg-academic">${ic('clipboard')} Register Academic In-Charge</button>` : ''}${isAcademic ? `<button class="btn btn-ghost" id="dash-timings">${ic('clock')} Periods &amp; Timings</button>` : ''}<a class="btn btn-ghost" href="#/timetable">${ic('calendar')} Open Timetables</a>
        <button class="btn btn-ghost" id="dl-master">${ic('download')} Master Excel</button><button class="btn btn-ghost" id="dl-master-pdf">${ic('download')} Master PDF</button><button class="btn btn-ghost" id="daily-brief-btn">${ic('star')} Assembly Briefing</button></div></div>`;
      hostEl.innerHTML = `
      ${topSectionHTML}
      ${statusStripHTML}
      <div class="grid g-4 mt stagger">${stats.map(([l, v, i, c, g]) => `<div class="card stat" style="--c:${c};--g:${g}"><div class="stat-ic">${ic(i)}</div><div style="flex:1"><b data-count="${v}">0</b><span>${l}</span></div></div>`).join('')}</div>
      <div class="grid g-main mt">
        <div class="card"><div class="card-h"><h3>${ic('calendar')} Section timetable status</h3><div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">${isAcademic ? `<button class="btn btn-primary btn-sm" id="card-add-class-sec">${ic('plus')} Add Class &amp; Section</button><button class="btn btn-ghost btn-sm" id="card-add-subject">${ic('plus')} Add Subject</button><button class="btn btn-ghost btn-sm" id="card-add-teacher">${ic('plus')} Add Teacher</button><button class="btn btn-success btn-sm" id="card-add-assign">${ic('link')} Assign Class &amp; Sec</button>` : ''}<span class="badge indigo">${s.scheduled}/${s.required} periods placed</span></div></div>
          <div class="list">${s.sections.map(x => {
            const p = x.periods_required ? Math.round(x.periods_scheduled / x.periods_required * 100) : 0;
            const done = x.periods_required && x.periods_scheduled >= x.periods_required;
            const none = !x.periods_required;
            return `<a class="list-item" href="#/timetable" data-sec="${x.id}" style="text-decoration:none;color:inherit">
              <div class="mini-avatar" style="background:${colorFor(x.label)}">${esc(x.name)}</div>
              <div style="flex:1;min-width:0"><div style="display:flex;justify-content:space-between;gap:8px"><strong>${esc(x.label)}</strong>
              <span class="badge ${done ? 'green' : none ? 'red' : 'amber'}">${done ? '✓ Complete' : none ? '✕ No Assignments' : `◐ ${x.periods_scheduled}/${x.periods_required}`}</span></div>
              <small class="muted">${esc(x.stream || '—')} · ${esc(x.room || 'No room')} · ${x.subject_count} subjects</small>
              <div class="progress ${done ? 'ok' : ''}" style="margin-top:6px"><i data-w="${Math.min(100, p)}"></i></div></div></a>`;
          }).join('') || '<div class="empty">No sections yet.</div>'}</div></div>
        <div class="grid" style="align-content:start">
          <div class="card" style="text-align:center"><div class="card-h"><h3>${ic('target')} Overall completion</h3></div>
            <div class="ring" id="ring"><div><b>${pct}%</b><small>scheduled</small></div></div>
            <p class="muted" style="margin:8px 0 0;font-size:13px">${s.counts.assignments} teacher–subject assignments across ${s.counts.sections} sections</p></div>
          <div class="card"><div class="card-h"><h3>${ic('zap')} Quick actions</h3></div>
            <div class="quick">${quick.map(q => `<a href="#/${q[0]}"><i style="background:${q[3]}">${ic(q[2])}</i>${q[1]}</a>`).join('')}</div></div>
        </div>
      </div>
      <div class="card mt"><div class="card-h"><h3>${ic('chart')} Teacher workload <small class="muted" style="font-weight:500">(actual teaching periods / week)</small></h3></div>
        <div class="bars">${s.workloads.map(w => {
          const combBadge = w.combined_periods > 0 ? ` <span class="badge indigo" style="font-size:10px;padding:1px 5px" title="${esc(w.explanation || '')}">cov ${w.section_coverage}</span>` : '';
          return `<div class="bar-row"><span class="name" title="${esc(w.explanation || w.name)}">${esc(w.name)}${combBadge}</span>
          <div class="progress ${w.periods > s.capacity * .6 ? 'over' : ''}"><i data-w="${Math.round(w.periods / maxLoad * 100)}"></i></div><span class="val">${w.periods}</span></div>`;
        }).join('')}</div></div>
      ${dailyCardsHTML()}
      ${adminResetHTML}`;
      $$('[data-count]', hostEl).forEach(b => countUp(b, +b.dataset.count));
      requestAnimationFrame(() => setTimeout(() => {
        $$('.progress > i', hostEl).forEach(i => (i.style.width = i.dataset.w + '%'));
        $('#ring', hostEl).style.setProperty('--p', pct);
      }, 60));
      $$('[data-sec]', hostEl).forEach(a => a.addEventListener('click', () => saveTT({ mode: 'section', sectionId: +a.dataset.sec })));
      $('#dl-master', hostEl).onclick = e => download('/api/export/all', e.currentTarget);
      $('#dl-master-pdf', hostEl).onclick = e => download('/api/export/pdf/all', e.currentTarget);
      const renBtn = $('#rename-school-btn', hostEl);
      if (renBtn) renBtn.onclick = openRenameSchoolModal;
      const dbBtn = $('#daily-brief-btn', hostEl);
      if (dbBtn) dbBtn.onclick = showDailyBriefingModal;
      const nwBtn = $('[data-next-word]', hostEl);
      if (nwBtn) nwBtn.onclick = () => { state.wordOffset = (state.wordOffset || 0) + 1; pageDashboard(el); };
      const addCS = $('#card-add-class-sec', hostEl);
      if (addCS) addCS.onclick = () => openAddClassAndSection(() => pageDashboard(el));
      const addTch = $('#card-add-teacher', hostEl);
      if (addTch) addTch.onclick = () => openQuickAddTeacher(() => pageDashboard(el));
      const addSub = $('#card-add-subject', hostEl);
      if (addSub) addSub.onclick = () => openQuickAddSubject(() => pageDashboard(el));
      const addEl = $('#card-add-elective', hostEl);
      if (addEl) addEl.onclick = () => openQuickAddElectiveSubject(() => pageDashboard(el));
      const addAsn = $('#card-add-assign', hostEl);
      if (addAsn) addAsn.onclick = () => openQuickAddAssignment(() => pageDashboard(el));
      const timBtn = $('#dash-timings', hostEl);
      if (timBtn) timBtn.onclick = () => openTimingsModal(() => pageDashboard(el));
      const cleanBtn = $('#dash-clean-db', hostEl);
      if (cleanBtn) cleanBtn.onclick = () => openCleanDatabaseModal(() => pageDashboard(el));
      const regAcBtn = $('#dash-reg-academic', hostEl);
      if (regAcBtn) regAcBtn.onclick = () => openRegisterAcademicModal(() => pageDashboard(el));
    };

    if (typeof window.renderErpRoleDashboard === 'function') {
      await window.renderErpRoleDashboard(el, s, renderTimetableDetail);
    } else {
      renderTimetableDetail(el);
    }
  }

  function openRegisterAcademicModal(onSaved) {
    modal({
      title: 'Register Academic In-Charge (Principal Only)',
      icon: 'clipboard',
      size: 'sm',
      submitText: 'Register Academic In-Charge',
      body: `
        <div class="form-grid">
          <div class="fg full">
            <label>Academic Wing / Section <span class="req">*</span></label>
            <select name="wing" required>
              <option value="secondary">Secondary Section (Class VI – X)</option>
              <option value="hs">Higher Secondary (HS) Section (Class XI – XII)</option>
            </select>
            <div class="hint">Both Academic In-Charges prepare their wing separately with automatic cross-wing clash protection.</div>
          </div>
          <div class="fg full">
            <label>Full Name <span class="req">*</span></label>
            <input name="full_name" required placeholder="e.g. Mr. Debashis Roy">
          </div>
          <div class="fg full">
            <label>User ID (Username) <span class="req">*</span></label>
            <input name="username" required placeholder="e.g. academic_sec or academic_hs">
            <div class="hint">3–30 characters (letters, numbers, . _ -)</div>
          </div>
          <div class="fg full">
            <label>Password <span class="req">*</span></label>
            <input type="password" name="password" required autocomplete="new-password" placeholder="e.g. School@2026">
            <div class="hint">Direction: At least 6 characters (no spaces) with letters (A–Z), numbers (0–9), and a special character (@ # $ !).</div>
          </div>
          <div class="fg full">
            <label>Confirm Password <span class="req">*</span></label>
            <input type="password" name="confirm" required autocomplete="new-password" placeholder="Re-enter password">
          </div>
        </div>
      `,
      onSubmit: async form => {
        const d = formData(form);
        if (!d.full_name?.trim()) throw new Error('Full name is required.');
        if (!d.username?.trim()) throw new Error('User ID is required.');
        const pw = d.password || '';
        if (pw.length < 8 || /\s/.test(pw) || !/[A-Za-z]/.test(pw) || !/[0-9]/.test(pw) || !/[^A-Za-z0-9\s]/.test(pw)) {
          throw new Error('Password must be at least 8 characters (no spaces) with letters (A–Z), numbers (0–9), and a special character (e.g. School@2026).');
        }
        if (d.password !== d.confirm) throw new Error('Passwords do not match.');
        const wing = d.wing === 'hs' ? 'hs' : 'secondary';
        const wingLabel = wing === 'hs' ? 'Higher Secondary (XI–XII)' : 'Secondary (VI–X)';
        await api('POST', '/api/users', {
          full_name: d.full_name.trim(),
          username: d.username.trim(),
          password: d.password,
          role: 'academic',
          wing,
          active: true,
        });
        toast(`Registration is successful! Academic In-Charge (${wingLabel}) account created.`, 'success', 5000);
        if (onSaved) await onSaved();
        setTimeout(() => {
          modal({
            title: 'Registration is Successful!',
            icon: 'check',
            size: 'sm',
            body: `
              <div style="text-align:center;margin-bottom:14px">
                <div style="width:52px;height:52px;border-radius:50%;background:linear-gradient(135deg,#10b981,#059669);color:#fff;display:grid;place-items:center;margin:0 auto 10px">${ic('check')}</div>
                <h3 style="margin:0 0 4px;font-size:18px;font-weight:800;color:#065f46">Registration is Successful!</h3>
                <p class="muted" style="margin:0;font-size:13px">Academic In-Charge account has been registered. Share these login credentials:</p>
              </div>
              <div class="card" style="padding:14px 16px;background:linear-gradient(135deg,#f0fdf4,#eef2ff);border-color:#a7f3d0;margin-bottom:14px">
                <div style="display:grid;gap:8px;font-size:13.5px">
                  <div style="display:flex;justify-content:space-between;gap:10px"><span class="muted">Name:</span><b>${esc(d.full_name.trim())}</b></div>
                  <div style="display:flex;justify-content:space-between;gap:10px"><span class="muted">Role:</span><span class="badge indigo">Academic In-Charge</span></div>
                  <div style="display:flex;justify-content:space-between;gap:10px"><span class="muted">Wing:</span><span class="badge ${wing === 'hs' ? 'amber' : 'green'}">${esc(wingLabel)}</span></div>
                  <div style="display:flex;justify-content:space-between;gap:10px;padding-top:6px;border-top:1px dashed #cbd5e1"><span class="muted">User ID:</span><code style="font-size:14px;font-weight:800;color:#3730a3;background:#fff;padding:2px 8px;border-radius:6px;border:1px solid #c7d2fe">${esc(d.username.trim())}</code></div>
                  <div style="display:flex;justify-content:space-between;gap:10px"><span class="muted">Password:</span><code style="font-size:14px;font-weight:800;color:#047857;background:#fff;padding:2px 8px;border-radius:6px;border:1px solid #a7f3d0">${esc(d.password)}</code></div>
                </div>
              </div>
              <button type="button" class="btn btn-primary btn-block btn-sm" id="copy-ac-creds">${ic('clipboard')} Copy User ID &amp; Password</button>
            `,
            onOpen: f2 => {
              const b = $('#copy-ac-creds', f2);
              if (b) b.onclick = async () => {
                const txt = `Registration is Successful!\nRole: Academic In-Charge (${wingLabel})\nUser ID: ${d.username.trim()}\nPassword: ${d.password}`;
                try { await navigator.clipboard.writeText(txt); toast('Credentials copied to clipboard.', 'success'); }
                catch { toast(`User ID: ${d.username.trim()} / Password: ${d.password}`, 'info'); }
              };
            },
          });
        }, 220);
      },
    });
  }

  async function openCleanDatabaseModal(onCleaned) {
    modal({
      title: 'Reset All Scheduled Timetable Periods',
      icon: 'trash',
      size: 'sm',
      body: `
        <p style="margin:0 0 10px;font-size:13px">This clears placed periods from the working timetable grid. All <b>Classes, Sections, Subjects, Teachers, and Subject Assignments</b> remain intact, and an automatic safety backup will be created first.</p>
        <div class="fg" style="margin-bottom:10px">
          <label>Reason for Reset <span class="req">*</span></label>
          <input id="cln-reason" placeholder="e.g. Starting fresh 2026-27 timetable draft">
        </div>
        <div class="fg" style="margin-bottom:12px">
          <label>Type <code>CLEAR TIMETABLE</code> to confirm <span class="req">*</span></label>
          <input id="cln-phrase" placeholder="CLEAR TIMETABLE">
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button type="button" class="btn btn-ghost" id="cln-cancel">Cancel</button>
          <button type="button" class="btn btn-danger" id="cln-go">${ic('trash')} Clear Timetable</button>
        </div>
      `,
      onOpen: (form, close) => {
        $('#cln-cancel', form).onclick = () => close();
        $('#cln-go', form).onclick = async () => {
          const reason = $('#cln-reason', form).value.trim();
          const confirm_phrase = $('#cln-phrase', form).value.trim();
          const btn = $('#cln-go', form);
          btn.disabled = true;
          try {
            const res = await api('POST', '/api/database/clean', { reason, confirm_phrase });
            close();
            toast(`Timetable cleared (safety backup: ${res.safety_backup?.filename || 'created'}).`, 'success');
            if (onCleaned) await onCleaned();
          } catch (ex) {
            toast(ex.message, 'error');
            btn.disabled = false;
          }
        };
      },
    });
  }

  /* ------------------------------------------------------------------ TIMETABLE GRID */
  function currentSlot() {
    const now = new Date(); const di = now.getDay() - 1;
    const hm = now.toTimeString().slice(0, 5);
    const p = state.meta.periods.find(p => hm >= p.start && hm < p.end);
    return { day: di, period: p ? p.no : null };
  }

  function gridHTML(cells, {
    editable = false, kind = 'section', now = false, brush = null, busyMap = {},
    conflictsBySlot = {}, locksBySlot = {}, teacherLoadMap = {}, classTeacherId = null, highlightSubject = '',
  } = {}) {
    const map = {};
    cells.forEach(c => {
      const k = `${c.day}-${c.period}`;
      if (!map[k]) map[k] = [];
      map[k].push(c);
    });
    const { periods: P, days: D, break: brk, break2: brk2 } = state.meta;
    const breaksMap = {};
    if (brk && brk.after) breaksMap[brk.after] = brk;
    if (brk2 && brk2.enabled && brk2.after && brk2.after !== brk?.after) breaksMap[brk2.after] = brk2;
    const colTracks = ['96px'];
    P.forEach(p => {
      colTracks.push('minmax(112px,1fr)');
      if (breaksMap[p.no]) colTracks.push('34px');
    });
    const cur = now ? currentSlot() : {};
    const activeTeacherBusy = brush && brush.teacher_id ? (busyMap[String(brush.teacher_id)] || {}) : {};
    const brushFull = brush && brush.ppw != null && brush.scheduled >= brush.ppw;
    let h = `<div class="tt-scroll"><div class="tt" style="grid-template-columns:${colTracks.join(' ')}"><div class="tt-h">Day</div>`;
    P.forEach(p => {
      h += `<div class="tt-h">Period ${p.no}<small>${p.start} – ${p.end}</small></div>`;
      const b = breaksMap[p.no];
      if (b) h += `<div class="tt-h" title="${esc(b.label)} (${esc(b.start)} – ${esc(b.end)})">☕</div>`;
    });
    D.forEach((d, di) => {
      h += `<div class="tt-day">${d.slice(0, 3)}</div>`;
      P.forEach(p => {
        const key = `${di}-${p.no}`;
        const items = map[key] || [];
        const c = items[0];
        const satMax = state.meta.saturday_periods || 4;
        const isSatOff = di === 5 && p.no > satMax;
        const delay = `animation-delay:${(di * 8 + p.no) * 5}ms`;
        const isNow = cur.day === di && cur.period === p.no ? ' now' : '';
        const clashLabel = activeTeacherBusy[key];
        const isSameBrush = brush && items.some(x => x.assignment_id === brush.assignment_id);
        const slotConflicts = conflictsBySlot[key] || [];
        const slotMeta = locksBySlot[key] || {};
        const hlTerm = highlightSubject ? String(highlightSubject) : '';
        const matchesHl = !hlTerm || items.some(x => String(x.subject_id || '') === hlTerm || String(x.assignment_id || '') === hlTerm);
        const hlCls = hlTerm ? (matchesHl ? ' tt-cell-highlight' : ' tt-cell-dim') : '';
        let paintCls = '';
        if (editable && brush && !isSatOff) {
          if (brush.mode === 'eraser') {
            paintCls = c ? ' paint-same' : '';
          } else if (isSameBrush) {
            paintCls = ' paint-same';
          } else if (clashLabel) {
            paintCls = ' paint-clash';
          } else if (!brushFull) {
            paintCls = ' paint-avail';
          }
        }
        if (isSatOff) {
          h += `<div class="tt-c free" style="background:#f1f5f9;color:#94a3b8;font-size:11px;font-weight:600;border-style:dashed;${delay}" title="Saturday Half-Day — School ends at 12:10 PM">Half-Day Off</div>`;
        } else if (items.length > 1 && kind !== 'teacher') {
          const delBtn = editable ? `<button type="button" class="cell-del" data-clear-cell="${key}" title="Clear this period (make Free)">×</button>` : '';
          const tip = items.map(x => `${x.subject} (${x.teacher})`).join('\n');
          const statusCls = `${slotConflicts.length ? ' tt-cell-conflict' : ''}${slotMeta.locked ? ' tt-cell-locked' : ''}${hlCls}`;
          const pillHtml = [
            '<span class="tt-pill tt-pill-opt">★ OPT</span>',
            items.some(x => x.is_combined) ? '<span class="tt-pill tt-pill-comb">⊕ COMBINED</span>' : '',
            slotConflicts.length ? `<span class="tt-pill tt-pill-err" title="${esc(slotConflicts.join(' | '))}">⚠ CLASH</span>` : '',
            slotMeta.locked ? '<span class="tt-pill tt-pill-lock" title="Locked period — preserved during optimisation">🔒 LOCKED</span>' : (slotMeta.manual ? '<span class="tt-pill tt-pill-man" title="Manually placed period">✎ MANUAL</span>' : ''),
          ].filter(Boolean).join('');
          const kbAttrs = editable ? `tabindex="0" role="button" aria-label="${esc(d)} Period ${p.no}: Simultaneous Optional Subjects (${items.length})${slotConflicts.length ? ', Conflict detected' : ''}${slotMeta.locked ? ', Locked' : ''}"` : '';
          const listHtml = items.map(x => `<div style="font-size:10px;line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><b style="color:#4c1d95">${esc(x.subject)}</b> <span style="opacity:.75">(${esc(x.teacher.split(' ')[0])})</span></div>`).join('');
          h += `<div class="tt-c${editable ? ' editable' : ''}${isNow}${paintCls}${statusCls}" ${kbAttrs} style="--c:#7c3aed;--bg-c:#7c3aed18;align-items:stretch;text-align:left;padding:5px 7px;${delay}" data-day="${di}" data-period="${p.no}" title="Simultaneous Optional Subjects:\n${esc(tip)}${slotConflicts.length ? '\n⚠ ' + esc(slotConflicts.join(' | ')) : ''}">
            <small class="code" style="color:#6d28d9;font-weight:800;margin-bottom:2px">★ ALL OPTIONALS (${items.length})</small>${listHtml}${pillHtml ? `<div class="tt-pills-row">${pillHtml}</div>` : ''}${delBtn}</div>`;
        } else if (c) {
          const line2 = kind === 'teacher'
            ? (items.length > 1 ? [...new Set(items.map(x => x.section_label))].join(' & ') : c.section_label + (c.room ? ` · ${c.room}` : ''))
            : c.teacher;
          const delBtn = editable ? `<button type="button" class="cell-del" data-clear-cell="${key}" title="Clear this period (make Free)">×</button>` : '';
          const clashBadge = paintCls === ' paint-clash' ? `<span class="clash-tag" title="Teacher Busy: ${esc(clashLabel)}">⚠ BUSY: ${esc(clashLabel)}</span>` : '';
          const isCtP1 = p.no === 1 && classTeacherId && c.teacher_id === classTeacherId;
          const isCombinedCell = Boolean(c.is_combined || (kind === 'teacher' && items.length > 1));
          const isOptCell = c.subject_type === 'Optional' || c.subject_type === 'Elective';
          const isPracCell = /\b(practical|lab|laboratory)\b/i.test(`${c.subject_type || ''} ${c.subject || ''}`);
          const isGramCell = c.subject_type === 'Grammar';
          const tLoad = teacherLoadMap[String(c.teacher_id)] || null;
          const pills = [];
          if (slotConflicts.length) pills.push(`<span class="tt-pill tt-pill-err" title="${esc(slotConflicts.join(' | '))}">⚠ CLASH</span>`);
          if (slotMeta.locked) pills.push('<span class="tt-pill tt-pill-lock" title="Locked period — preserved during optimisation">🔒 LOCKED</span>');
          else if (slotMeta.manual) pills.push('<span class="tt-pill tt-pill-man" title="Manually placed period">✎ MANUAL</span>');
          if (isCtP1) pills.push('<span class="tt-pill tt-pill-ct" title="Class Teacher Period 1">★ CT-P1</span>');
          if (isCombinedCell) pills.push(`<span class="tt-pill tt-pill-comb" title="Combined class across ${esc(c.combined_sections || line2)}">⊕ COMBINED</span>`);
          if (isOptCell) pills.push('<span class="tt-pill tt-pill-opt" title="Optional / Elective Subject">★ OPT</span>');
          if (isPracCell) pills.push('<span class="tt-pill tt-pill-prac" title="Practical / Lab Period">🔬 LAB</span>');
          if (isGramCell) pills.push('<span class="tt-pill tt-pill-gram" title="Language Grammar">GRAM</span>');
          if (tLoad && tLoad.overload) pills.push(`<span class="tt-pill tt-pill-overload" title="High weekly teacher load (${tLoad.total}/${tLoad.assigned} periods)">⚠ LOAD ${tLoad.total}</span>`);
          else if (tLoad && kind === 'section') pills.push(`<span class="tt-pill tt-pill-load" title="Teacher weekly actual teaching periods (${tLoad.total} actual / ${tLoad.assigned} assigned)">${tLoad.total}p/wk</span>`);
          const pillsRow = pills.length ? `<div class="tt-pills-row">${pills.join('')}</div>` : '';
          const statusCls = `${slotConflicts.length ? ' tt-cell-conflict' : ''}${slotMeta.locked ? ' tt-cell-locked' : ''}${hlCls}`;
          const tipParts = [`${c.subject} – ${line2}`];
          if (isCombinedCell) tipParts.push(`Combined class (${c.combined_sections || line2})`);
          if (tLoad) tipParts.push(`Actual weekly load: ${tLoad.total}/${tLoad.assigned} periods`);
          if (slotMeta.locked) tipParts.push('Locked period (preserved during auto-optimisation)');
          if (slotConflicts.length) tipParts.push(`Conflict: ${slotConflicts.join(' | ')}`);
          const kbAttrs = editable ? `tabindex="0" role="button" aria-label="${esc(d)} Period ${p.no}: ${esc(c.subject)} (${esc(line2)})${slotConflicts.length ? ', Conflict' : ''}${slotMeta.locked ? ', Locked' : ''}"` : '';
          h += `<div class="tt-c${editable ? ' editable' : ''}${isNow}${paintCls}${statusCls}" ${kbAttrs} ${editable ? 'draggable="true"' : ''} style="--c:${c.color};--bg-c:${c.color}1c;${delay}" data-day="${di}" data-period="${p.no}" data-aid="${c.assignment_id || ''}" title="${esc(tipParts.join(' · '))}">
            <small class="code">${esc(c.code)}</small><b>${esc(c.subject)}</b><span>${esc(line2)}</span>${pillsRow}${clashBadge}${delBtn}</div>`;
        } else {
          let freeLabel = editable ? ic('plus') + ' <span style="font-size:10px;font-weight:700">FREE</span>' : 'Free';
          if (editable && brush && brush.mode !== 'eraser') {
            if (clashLabel) {
              freeLabel = `<span class="clash-tag" title="Teacher Busy: ${esc(clashLabel)}">⚠ BUSY: ${esc(clashLabel)}</span>`;
            } else if (!brushFull) {
              freeLabel = `<span style="font-size:11px;color:#047857;font-weight:700">+ ${esc(brush.code || brush.subject)}</span>`;
            }
          }
          const freeHl = hlTerm ? ' tt-cell-dim' : '';
          const kbAttrs = editable ? `tabindex="0" role="button" aria-label="${esc(d)} Period ${p.no}: Free period"` : '';
          h += `<div class="tt-c free${editable ? ' editable' : ''}${isNow}${paintCls}${freeHl}" ${kbAttrs} style="${delay}" data-day="${di}" data-period="${p.no}" ${editable ? `title="${clashLabel ? 'Clash: Teacher is busy in ' + esc(clashLabel) : brush && brush.subject ? 'Click to assign ' + esc(brush.subject) : 'Click to assign or drop a subject here'}"` : ''}>${freeLabel}</div>`;
        }
        const b = breaksMap[p.no];
        if (b && di === 0) h += `<div class="tt-break" title="${esc(b.label)} · ${esc(b.start)} – ${esc(b.end)}">${esc(b.label.toUpperCase())}</div>`;
      });
    });
    return h + '</div></div>';
  }

  function dayListHTML(cells, { editable = false, kind = 'section', locksBySlot = {}, conflictsBySlot = {}, classTeacherId = null } = {}) {
    const map = {};
    (cells || []).forEach(c => {
      const k = `${c.day}-${c.period}`;
      if (!map[k]) map[k] = [];
      map[k].push(c);
    });
    const P = state.meta.periods || [];
    const D = state.meta.days || [];
    const satMax = state.meta.saturday_periods || 4;
    return `<div class="tt-daylist">
      ${D.map((dayName, di) => {
        const dayPeriods = P.filter(p => di !== 5 || p.no <= satMax);
        const rowsHtml = dayPeriods.map(p => {
          const key = `${di}-${p.no}`;
          const items = map[key] || [];
          const c = items[0];
          const slotMeta = locksBySlot[key] || {};
          const slotConf = conflictsBySlot[key] || [];
          const timeHtml = `<div class="tt-daylist-time">P${p.no}<div class="muted" style="font-weight:500">${esc(p.start)}–${esc(p.end)}</div></div>`;
          if (!c) {
            return `<div class="tt-daylist-row is-free${editable ? ' is-editable' : ''}" data-day="${di}" data-period="${p.no}" ${editable ? 'tabindex="0" role="button"' : ''}>
              ${timeHtml}<div class="tt-daylist-main">Free${editable ? ' <span class="badge">+ Assign</span>' : ''}</div>
            </div>`;
          }
          const isComb = items.some(x => x.is_combined) || (kind === 'teacher' && items.length > 1);
          const isOpt = items.some(x => x.subject_type === 'Optional' || x.subject_type === 'Elective');
          const isPrac = items.some(x => /\b(practical|lab|laboratory)\b/i.test(`${x.subject_type || ''} ${x.subject || ''}`));
          const isCtP1 = p.no === 1 && classTeacherId && c.teacher_id === classTeacherId;
          const titleTxt = items.length > 1 && kind !== 'teacher'
            ? items.map(x => `${x.subject} (${x.teacher})`).join(' · ')
            : `${c.subject} — ${kind === 'teacher' ? (items.length > 1 ? [...new Set(items.map(x => x.section_label))].join(' & ') : c.section_label) : c.teacher}`;
          const badges = [
            isComb ? '<span class="tt-pill tt-pill-comb">⊕ COMBINED</span>' : '',
            isOpt ? '<span class="tt-pill tt-pill-opt">★ OPT</span>' : '',
            isPrac ? '<span class="tt-pill tt-pill-prac">🔬 LAB</span>' : '',
            isCtP1 ? '<span class="tt-pill tt-pill-ct">★ CT-P1</span>' : '',
            slotMeta.locked ? '<span class="tt-pill tt-pill-lock">🔒 LOCKED</span>' : '',
            slotConf.length ? '<span class="tt-pill tt-pill-err">⚠ CLASH</span>' : '',
          ].filter(Boolean).join(' ');
          return `<div class="tt-daylist-row${editable ? ' is-editable' : ''}" style="--c:${esc(c.color || '#4f46e5')}" data-day="${di}" data-period="${p.no}" data-aid="${c.assignment_id || ''}" ${editable ? 'tabindex="0" role="button"' : ''}>
            ${timeHtml}
            <div class="tt-daylist-main"><strong>${esc(titleTxt)}</strong>${badges ? `<div class="tt-pills-row" style="margin-top:4px">${badges}</div>` : ''}</div>
          </div>`;
        }).join('');
        return `<div class="tt-daylist-card">
          <div class="tt-daylist-head"><strong>${esc(dayName)}</strong><span class="badge">${di === 5 ? `Half-Day (P1–P${satMax})` : `${dayPeriods.length} Periods`}</span></div>
          <div class="tt-daylist-rows">${rowsHtml}</div>
        </div>`;
      }).join('')}
    </div>`;
  }

  function saveTT(patch) { Object.assign(state.tt, patch); sessionStorage.setItem('tt-view', JSON.stringify(state.tt)); }

  function openTimingsModal(onSaved) {
    const P = state.meta.periods || [];
    const B = state.meta.break || { after: 4, label: 'Upper Primary Recess', start: '11:00', end: '11:30' };
    const B2 = state.meta.break2 || { enabled: true, after: 6, label: 'Secondary Recess', start: '13:00', end: '13:15' };
    const b2On = B2.enabled !== false;
    const body = `
      <div class="card" style="padding:12px 14px;margin-bottom:14px;background:linear-gradient(90deg,#eef2ff,#f8fafc);border-color:#c7d2fe">
        <div style="font-size:12.5px;font-weight:700;color:#3730a3;margin-bottom:8px">${ic('wand')} Quick Auto-Fill Class &amp; Recess Timings</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;align-items:end">
          <div class="fg"><label style="font-size:11.5px">1st Class Start</label><input type="time" id="af-start" value="${esc(P[0]?.start || '08:00')}"></div>
          <div class="fg"><label style="font-size:11.5px">Each Class (mins)</label><input type="number" id="af-dur" value="45" min="20" max="120"></div>
          <div class="fg"><label style="font-size:11.5px">1st Recess (mins)</label><input type="number" id="af-rdur" value="30" min="5" max="120"></div>
          <div class="fg"><label style="font-size:11.5px">2nd Recess (mins)</label><input type="number" id="af-r2dur" value="15" min="5" max="120"></div>
          <button type="button" class="btn btn-primary btn-sm" id="af-apply" style="height:36px">${ic('clock')} Auto-Fill Times</button>
        </div>
      </div>

      <div class="form-section" style="margin-top:4px">1st Recess — Upper Primary (Class VI – VIII)</div>
      <div class="form-grid" style="margin-bottom:14px">
        <div class="fg"><label>Upper Primary Recess Label <span class="req">*</span></label><input name="break_label" value="${esc(B.label || 'Upper Primary Recess')}" required placeholder="e.g. Upper Primary Recess"></div>
        <div class="fg"><label>Upper Primary Recess After Period # <span class="req">*</span></label>
          <select name="break_after">${P.slice(0, -1).map(p => `<option value="${p.no}" ${p.no === B.after ? 'selected' : ''}>After Class Period ${p.no}</option>`).join('')}</select>
        </div>
        <div class="fg"><label>Start Time <span class="req">*</span></label><input type="time" name="break_start" value="${esc(B.start || '11:00')}" required></div>
        <div class="fg"><label>End Time <span class="req">*</span></label><input type="time" name="break_end" value="${esc(B.end || '11:30')}" required></div>
      </div>

      <div class="form-section" style="display:flex;align-items:center;justify-content:space-between;gap:10px">
        <span>2nd Recess — Secondary (Class IX – X)</span>
        <label class="fg-check" style="margin:0;font-size:12.5px;text-transform:none;letter-spacing:0;color:#1e293b">
          <input type="checkbox" name="break2_enabled" id="brk2-toggle" ${b2On ? 'checked' : ''}> Enable 2nd Recess Time
        </label>
      </div>
      <div class="form-grid ${b2On ? '' : 'hidden'}" id="brk2-fields" style="margin-top:8px;margin-bottom:14px">
        <div class="fg"><label>Secondary Recess Label</label><input name="break2_label" value="${esc(B2.label || 'Secondary Recess')}" placeholder="e.g. Secondary Recess"></div>
        <div class="fg"><label>Secondary Recess After Period #</label>
          <select name="break2_after">${P.slice(0, -1).map(p => `<option value="${p.no}" ${p.no === (B2.after || 6) ? 'selected' : ''}>After Class Period ${p.no}</option>`).join('')}</select>
        </div>
        <div class="fg"><label>Start Time</label><input type="time" name="break2_start" value="${esc(B2.start || '13:00')}"></div>
        <div class="fg"><label>End Time</label><input type="time" name="break2_end" value="${esc(B2.end || '13:15')}"></div>
      </div>

      <div class="form-section">Starting Time &amp; End Time for Each Class Period</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;margin-top:8px">
        ${P.map(p => `
          <div class="card" style="padding:10px 12px;background:#f8fafc;border:1px solid #e2e8f0">
            <div style="font-weight:700;font-size:13px;color:#1e293b;margin-bottom:6px">${ic('clock')} Class Period ${p.no}</div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <div class="fg"><label style="font-size:11px">Start Time</label><input type="time" name="p_start_${p.no}" value="${esc(p.start)}" required></div>
              <div class="fg"><label style="font-size:11px">End Time</label><input type="time" name="p_end_${p.no}" value="${esc(p.end)}" required></div>
            </div>
          </div>
        `).join('')}
      </div>
    `;
    modal({
      title: 'Set Starting Time, End Time & Two Recess Times',
      icon: 'clock',
      size: 'lg',
      submitText: 'Save Class & Recess Timings',
      body,
      onOpen: form => {
        const brk2Tgl = $('#brk2-toggle', form);
        const brk2Box = $('#brk2-fields', form);
        if (brk2Tgl && brk2Box) {
          brk2Tgl.onchange = () => brk2Box.classList.toggle('hidden', !brk2Tgl.checked);
        }
        const addMins = (hm, mins) => {
          const [h, m] = (hm || '08:00').split(':').map(Number);
          const tot = h * 60 + m + mins;
          const nh = Math.floor((tot % 1440) / 60), nm = tot % 60;
          return `${String(nh).padStart(2, '0')}:${String(nm).padStart(2, '0')}`;
        };
        const btn = $('#af-apply', form);
        if (btn) {
          btn.onclick = () => {
            let cur = $('#af-start', form).value || '08:00';
            const dur = Math.max(15, +$('#af-dur', form).value || 45);
            const after1 = +$('select[name=break_after]', form).value || 4;
            const rdur1 = Math.max(5, +$('#af-rdur', form).value || 30);
            const use2 = Boolean(brk2Tgl && brk2Tgl.checked);
            const after2 = +$('select[name=break2_after]', form).value || 6;
            const rdur2 = Math.max(5, +$('#af-r2dur', form).value || 15);
            P.forEach(p => {
              const stEl = $(`input[name=p_start_${p.no}]`, form);
              const etEl = $(`input[name=p_end_${p.no}]`, form);
              const next = addMins(cur, dur);
              if (stEl) stEl.value = cur;
              if (etEl) etEl.value = next;
              cur = next;
              if (p.no === after1) {
                const rEnd = addMins(cur, rdur1);
                $('input[name=break_start]', form).value = cur;
                $('input[name=break_end]', form).value = rEnd;
                cur = rEnd;
              } else if (use2 && p.no === after2) {
                const r2End = addMins(cur, rdur2);
                $('input[name=break2_start]', form).value = cur;
                $('input[name=break2_end]', form).value = r2End;
                cur = r2End;
              }
            });
            toast('Auto-filled all Class Period and Recess timings. Click "Save Class & Recess Timings" to apply.', 'info');
          };
        }
      },
      onSubmit: async form => {
        const periods = P.map(p => ({
          no: p.no,
          start: $(`input[name=p_start_${p.no}]`, form).value,
          end: $(`input[name=p_end_${p.no}]`, form).value,
        }));
        const brk = {
          label: $('input[name=break_label]', form).value.trim() || '1st Recess',
          after: +$('select[name=break_after]', form).value || 4,
          start: $('input[name=break_start]', form).value,
          end: $('input[name=break_end]', form).value,
        };
        const brk2 = {
          enabled: Boolean($('#brk2-toggle', form)?.checked),
          label: $('input[name=break2_label]', form).value.trim() || '2nd Recess',
          after: +$('select[name=break2_after]', form).value || 6,
          start: $('input[name=break2_start]', form).value,
          end: $('input[name=break2_end]', form).value,
        };
        const res = await api('PUT', '/api/settings/timings', { periods, break: brk, break2: brk2, sync_classes: true });
        state.meta.periods = res.periods;
        state.meta.break = res.break;
        state.meta.break2 = res.break2;
        toast('Class timings & Recess schedule updated across the school!', 'success');
        if (onSaved) await onSaved(res);
      },
    });
  }

  async function pageTimings(el) {
    const t = await api('GET', '/api/settings/timings');
    state.meta.periods = t.periods;
    state.meta.break = t.break;
    state.meta.break2 = t.break2;
    const P = t.periods || [];
    const B = t.break || { after: 4, label: 'Upper Primary Recess', start: '11:00', end: '11:30' };
    const B2 = t.break2 || { enabled: true, after: 6, label: 'Secondary Recess', start: '13:00', end: '13:15' };
    const b2On = B2.enabled !== false;
    const canEditTimings = can(TT_EDITORS);
    el.innerHTML = `
      <form id="page-timings-form" class="card">
        <div class="card-h">
          <h3>${ic('clock')} Class Timings &amp; Two Recess Time Settings</h3>
          ${canEditTimings ? `<button type="submit" class="btn btn-primary">${ic('check')} Save Timings &amp; Recess</button>` : `<span class="badge amber">${ic('eye')} Read-only for your role (Academic In-Charge configures timings)</span>`}
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:10px 14px;margin-bottom:14px;border-radius:12px;background:#f8fafc;border:1px solid var(--line);font-size:12px">
          <strong style="color:#312e81;margin-right:4px">Daily Schedule Preview:</strong>
          ${P.map(p => {
            let s = `<span class="badge indigo">P${p.no} (${esc(p.start)}–${esc(p.end)})</span>`;
            if (p.no === B.after) s += `<span class="badge amber">☕ ${esc(B.label)} (${esc(B.start)}–${esc(B.end)})</span>`;
            if (b2On && p.no === B2.after && B2.after !== B.after) s += `<span class="badge green">☕ ${esc(B2.label)} (${esc(B2.start)}–${esc(B2.end)})</span>`;
            return s;
          }).join('')}
        </div>
        ${canEditTimings ? `
        <div class="card" style="padding:12px 14px;margin-bottom:16px;background:linear-gradient(90deg,#eef2ff,#f8fafc);border-color:#c7d2fe">
          <div style="font-size:12.5px;font-weight:700;color:#3730a3;margin-bottom:8px">${ic('wand')} Quick Auto-Fill Class &amp; Two Recess Timings</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;align-items:end">
            <div class="fg"><label style="font-size:11.5px">1st Class Start</label><input type="time" id="pt-af-start" value="${esc(P[0]?.start || '08:00')}"></div>
            <div class="fg"><label style="font-size:11.5px">Each Class (mins)</label><input type="number" id="pt-af-dur" value="45" min="20" max="120"></div>
            <div class="fg"><label style="font-size:11.5px">1st Recess (mins)</label><input type="number" id="pt-af-r1" value="30" min="5" max="120"></div>
            <div class="fg"><label style="font-size:11.5px">2nd Recess (mins)</label><input type="number" id="pt-af-r2" value="15" min="5" max="120"></div>
            <button type="button" class="btn btn-primary btn-sm" id="pt-af-apply" style="height:38px">${ic('clock')} Auto-Fill Times</button>
          </div>
        </div>` : ''}

        <div class="grid g-2" style="gap:16px;margin-bottom:18px">
          <div class="card" style="padding:16px;background:#fffbeb;border-color:#fde68a">
            <div style="font-weight:800;font-size:14px;color:#92400e;margin-bottom:10px">☕ 1. Upper Primary Recess (Class VI – VIII)</div>
            <div class="form-grid">
              <div class="fg"><label>Label <span class="req">*</span></label><input name="break_label" value="${esc(B.label || 'Upper Primary Recess')}" required></div>
              <div class="fg"><label>After Period # <span class="req">*</span></label>
                <select name="break_after">${P.slice(0, -1).map(p => `<option value="${p.no}" ${p.no === B.after ? 'selected' : ''}>After Period ${p.no}</option>`).join('')}</select>
              </div>
              <div class="fg"><label>Start Time <span class="req">*</span></label><input type="time" name="break_start" value="${esc(B.start || '11:00')}" required></div>
              <div class="fg"><label>End Time <span class="req">*</span></label><input type="time" name="break_end" value="${esc(B.end || '11:30')}" required></div>
            </div>
          </div>

          <div class="card" style="padding:16px;background:#f0fdf4;border-color:#bbf7d0">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px">
              <div style="font-weight:800;font-size:14px;color:#166534">☕ 2. Secondary Recess (Class IX – X)</div>
              <label class="fg-check" style="margin:0;font-size:13px;font-weight:700;color:#166534">
                <input type="checkbox" name="break2_enabled" id="pt-brk2-toggle" ${b2On ? 'checked' : ''}> Enable 2nd Recess
              </label>
            </div>
            <div class="form-grid ${b2On ? '' : 'hidden'}" id="pt-brk2-fields">
              <div class="fg"><label>Label</label><input name="break2_label" value="${esc(B2.label || 'Secondary Recess')}"></div>
              <div class="fg"><label>After Period #</label>
                <select name="break2_after">${P.slice(0, -1).map(p => `<option value="${p.no}" ${p.no === (B2.after || 6) ? 'selected' : ''}>After Period ${p.no}</option>`).join('')}</select>
              </div>
              <div class="fg"><label>Start Time</label><input type="time" name="break2_start" value="${esc(B2.start || '13:00')}"></div>
              <div class="fg"><label>End Time</label><input type="time" name="break2_end" value="${esc(B2.end || '13:15')}"></div>
            </div>
            <p id="pt-brk2-off-note" class="muted ${b2On ? 'hidden' : ''}" style="margin:6px 0 0;font-size:13px">Tick <b>Enable 2nd Recess</b> above to set a second recess time for Secondary (Class IX–X).</p>
          </div>
        </div>

        <div class="form-section">Starting &amp; Ending Time for Each Class Period</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:10px">
          ${P.map(p => `
            <div class="card" style="padding:10px 12px;background:#f8fafc;border:1px solid #e2e8f0">
              <div style="font-weight:700;font-size:13px;color:#1e293b;margin-bottom:6px">${ic('clock')} Class Period ${p.no}</div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                <div class="fg"><label style="font-size:11px">Start</label><input type="time" name="p_start_${p.no}" value="${esc(p.start)}" required></div>
                <div class="fg"><label style="font-size:11px">End</label><input type="time" name="p_end_${p.no}" value="${esc(p.end)}" required></div>
              </div>
            </div>
          `).join('')}
        </div>
      </form>
    `;
    const form = $('#page-timings-form', el);
    if (!canEditTimings) {
      $$('input, select', form).forEach(inp => { inp.disabled = true; });
      return;
    }
    const tgl = $('#pt-brk2-toggle', form);
    const box = $('#pt-brk2-fields', form);
    const note = $('#pt-brk2-off-note', form);
    if (tgl) {
      tgl.onchange = () => {
        box.classList.toggle('hidden', !tgl.checked);
        note.classList.toggle('hidden', tgl.checked);
      };
    }
    const addMins = (hm, mins) => {
      const [h, m] = (hm || '08:00').split(':').map(Number);
      const tot = h * 60 + m + mins;
      return `${String(Math.floor((tot % 1440) / 60)).padStart(2, '0')}:${String(tot % 60).padStart(2, '0')}`;
    };
    $('#pt-af-apply', form).onclick = () => {
      let cur = $('#pt-af-start', form).value || '08:00';
      const dur = Math.max(15, +$('#pt-af-dur', form).value || 45);
      const after1 = +$('select[name=break_after]', form).value || 4;
      const r1 = Math.max(5, +$('#pt-af-r1', form).value || 30);
      const use2 = Boolean(tgl && tgl.checked);
      const after2 = +$('select[name=break2_after]', form).value || 6;
      const r2 = Math.max(5, +$('#pt-af-r2', form).value || 15);
      P.forEach(p => {
        const next = addMins(cur, dur);
        $(`input[name=p_start_${p.no}]`, form).value = cur;
        $(`input[name=p_end_${p.no}]`, form).value = next;
        cur = next;
        if (p.no === after1) {
          const e1 = addMins(cur, r1);
          $('input[name=break_start]', form).value = cur;
          $('input[name=break_end]', form).value = e1;
          cur = e1;
        } else if (use2 && p.no === after2) {
          const e2 = addMins(cur, r2);
          $('input[name=break2_start]', form).value = cur;
          $('input[name=break2_end]', form).value = e2;
          cur = e2;
        }
      });
      toast('Auto-filled all period and recess times. Click "Save Timings & Recess" to apply.', 'info');
    };
    form.onsubmit = async e => {
      e.preventDefault();
      try {
        const periods = P.map(p => ({
          no: p.no,
          start: $(`input[name=p_start_${p.no}]`, form).value,
          end: $(`input[name=p_end_${p.no}]`, form).value,
        }));
        const brk = {
          label: $('input[name=break_label]', form).value.trim() || '1st Recess',
          after: +$('select[name=break_after]', form).value || 4,
          start: $('input[name=break_start]', form).value,
          end: $('input[name=break_end]', form).value,
        };
        const brk2 = {
          enabled: Boolean(tgl && tgl.checked),
          label: $('input[name=break2_label]', form).value.trim() || '2nd Recess',
          after: +$('select[name=break2_after]', form).value || 6,
          start: $('input[name=break2_start]', form).value,
          end: $('input[name=break2_end]', form).value,
        };
        const res = await api('PUT', '/api/settings/timings', { periods, break: brk, break2: brk2, sync_classes: true });
        state.meta.periods = res.periods;
        state.meta.break = res.break;
        state.meta.break2 = res.break2;
        toast('Class timings & Two Recess schedule saved!', 'success');
        await pageTimings(el);
      } catch (ex) {
        toast(ex.message, 'error');
      }
    };
  }

  function teacherCountsTableHTML(teachers, days, showSectionCol, sectionLabel) {
    const dayList = (days && days.length ? days : ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']);
    const dShort = dayList.map(d => d.slice(0, 3));
    return `
      <div class="table-wrap">
        <table class="tbl">
          <thead>
            <tr>
              <th>Teacher</th>
              <th class="hide-sm">Department</th>
              ${showSectionCol ? `<th>In ${esc(sectionLabel || 'Section')}</th>` : ''}
              ${dShort.map((ds, i) => `<th style="text-align:center;min-width:44px" title="${esc(dayList[i])} actual teaching periods">${esc(ds)}</th>`).join('')}
              <th style="text-align:center;min-width:110px">Actual Weekly</th>
              <th style="text-align:center">Coverage / Comb.</th>
              <th class="hide-sm" style="text-align:center">Prac / Dbl</th>
              <th class="hide-sm">Duties</th>
              <th>Class &amp; Subject Breakdown</th>
            </tr>
          </thead>
          <tbody>
            ${teachers.map(t => {
              const actual = t.actual_weekly_periods ?? t.total_classes ?? 0;
              const coverage = t.section_coverage ?? actual;
              const combined = t.combined_periods ?? Math.max(0, coverage - actual);
              const prac = t.practical_periods || 0;
              const dbl = t.double_periods || 0;
              const duties = t.non_teaching_duties || [];
              const maxCap = t.max_weekly_periods || 30;
              const overLimit = actual > maxCap;
              const ok = t.assigned_classes && coverage >= t.assigned_classes && !overLimit;
              const daily = t.daily_counts || dayList.map(() => 0);
              const combTip = t.explanation || (t.combined_details || []).map(cd => cd.label).join(' | ');
              return `
                <tr>
                  <td>
                    <div class="cell-main">
                      <div class="mini-avatar" style="background:${colorFor(t.name)}">${initials(t.name)}</div>
                      <div><strong>${esc(t.name)}</strong>${t.explanation ? `<small title="${esc(combTip)}">${esc(t.explanation)}</small>` : ''}</div>
                    </div>
                  </td>
                  <td class="hide-sm">${esc(t.department || '—')}</td>
                  ${showSectionCol ? `<td><span class="badge ${t.section_classes ? 'indigo' : ''}">${t.section_classes}</span></td>` : ''}
                  ${daily.map((c, i) => `<td style="text-align:center" title="${esc(dayList[i])}: ${c} actual periods"><span class="badge ${c >= 6 ? 'amber' : c > 0 ? 'indigo' : ''}" style="min-width:26px;justify-content:center;font-weight:700">${c}</span></td>`).join('')}
                  <td style="text-align:center">
                    <span class="badge ${overLimit ? 'red' : ok ? 'green' : actual ? 'indigo' : ''}" style="font-size:12.5px" title="Actual distinct teaching periods vs free cap ${maxCap}/wk">
                      <b>${actual}</b> <small class="muted">/ Free ${t.free_classes}</small>
                    </span>
                    ${(t.secondary_classes || t.hs_classes) ? `<div style="margin-top:4px;display:flex;gap:4px;justify-content:center;flex-wrap:wrap"><span class="badge" style="font-size:10px;padding:1px 5px">VI–X: <b>${t.secondary_classes || 0}</b></span><span class="badge indigo" style="font-size:10px;padding:1px 5px">XI–XII: <b>${t.hs_classes || 0}</b></span></div>` : ''}
                  </td>
                  <td style="text-align:center">
                    <span class="badge">${coverage} cov / ${t.assigned_classes} asg</span>
                    ${combined > 0 ? `<div style="margin-top:3px"><span class="badge indigo" title="${esc(combTip)}">+${combined} combined</span></div>` : ''}
                  </td>
                  <td class="hide-sm" style="text-align:center">
                    ${(prac || dbl) ? `<div style="display:flex;gap:3px;justify-content:center;flex-wrap:wrap">${prac ? `<span class="badge indigo">Prac: ${prac}</span>` : ''}${dbl ? `<span class="badge">Dbl: ${dbl}</span>` : ''}</div>` : '<span class="muted">0</span>'}
                  </td>
                  <td class="hide-sm">${duties.length ? duties.map(d => `<span class="badge amber" style="font-size:10.5px">${esc(d)}</span>`).join(' ') : '<span class="muted">—</span>'}</td>
                  <td>
                    <div style="display:flex;gap:5px;flex-wrap:wrap">
                      ${(t.breakdown || []).map(b => `<span class="chip" style="background:${b.color}1c;color:${b.color};font-size:11.5px"><span class="dot" style="background:${b.color}"></span>${esc(b.section_label)} · ${esc(b.subject)}: <b>${b.classes}</b></span>`).join('') || '<span class="muted">No classes scheduled</span>'}
                    </div>
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    `;
  }

  async function openAssebAuditModal() {
    let v;
    try { v = await api('GET', '/api/timetable/validate'); }
    catch (ex) { return toast(ex.message, 'error'); }
    const ref = v.asseb_reference || {};
    const fh = v.first_half_stats || { first_half_count: 0, total_count: 0, percentage: 100 };
    const cc = v.class_teacher_crosscheck || { consistent: true, class_view_entries: 0, teacher_view_entries: 0 };

    const checkRow = (label, count, okText, statusKind) => {
      const ok = count === 0;
      return `<tr>
        <td><strong>${esc(label)}</strong></td>
        <td><span class="badge ${statusKind === 'Official' ? 'indigo' : 'amber'}">${esc(statusKind)}</span></td>
        <td>${ok ? `<span class="badge green">${ic('check')} ${esc(okText)}</span>` : `<span class="badge red">${ic('alert')} ${count} issue${count === 1 ? '' : 's'}</span>`}</td>
      </tr>`;
    };

    modal({
      title: 'ASSEB Division-I (2026–27) Timetable Validation & Guidelines Audit',
      icon: 'clipboard',
      size: 'lg',
      body: `
        <div class="card" style="padding:12px 16px;margin-bottom:14px;background:linear-gradient(90deg,#eef2ff,#ecfdf5);border-color:#a7f3d0;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
          <div>
            <div style="font-weight:800;color:#1e1b4b;font-size:14px">${esc(ref.authority || 'ASSEB Division-I Academic Calendar 2026–27')}</div>
            <div style="font-size:12.5px;color:#334155;margin-top:2px">
              Official High School Working Hours: <b>${esc(ref.working_hours || '9:00 AM – 3:25 PM')}</b> · Prescribed Model Routine: <b>${ref.prescribed_weekly_periods || 43} periods/week</b> · Unit Tests: <b>${esc(ref.unit_test_slots || 'P5–P6 Weekdays · P3–P4 Saturday')}</b>
            </div>
          </div>
          <span class="badge ${v.valid ? 'green' : 'amber'}" style="font-size:12.5px">
            ${v.valid ? `${ic('check')} 100% Validated (${v.total_entries} entries)` : `${ic('alert')} Review Notices`}
          </span>
        </div>

        <h4 style="margin:0 0 8px;font-size:13.5px;color:#0f172a">1. Live Automatic Timetable Validation &amp; Cross-Check</h4>
        <div class="table-wrap" style="margin-bottom:16px">
          <table class="tbl">
            <thead><tr><th>Validation / Design Rule</th><th>Category</th><th>Live Status</th></tr></thead>
            <tbody>
              ${checkRow('Teacher Clash Prevention (Secondary & Higher Secondary)', (v.teacher_conflicts || []).length, '0 teacher clashes', 'Essential Validation Rule')}
              ${checkRow('Class & Section Period Overlap Prevention', (v.section_overlaps || []).length, '0 class/section clashes', 'Essential Validation Rule')}
              ${checkRow('Strict Teacher–Subject Authorization Match', (v.teacher_subject_mismatches || []).length, '0 unauthorized assignments', 'Essential Validation Rule')}
              ${checkRow('Grammar Separated from Elective/Optional Blocks', (v.grammar_optional_mix_violations || []).length, '0 grammar–optional mixes', 'Official Language Rule')}
              ${checkRow('Missing Weekly Subject Periods', (v.missing_periods || []).length, '0 missing periods', 'Essential Validation Rule')}
              ${checkRow('Excess Weekly Subject Periods', (v.excess_periods || []).length, '0 excess periods', 'Essential Validation Rule')}
              ${checkRow('Avoid Consecutive Periods of the Same Subject', (v.consecutive_same_subject || []).length, '0 consecutive same-subject pairs', 'Recommended Best Practice')}
              <tr>
                <td><strong>English (L2), Mathematics &amp; Science in First Half (P1–P4)</strong></td>
                <td><span class="badge indigo">Official Recommendation</span></td>
                <td><span class="badge green">${fh.first_half_count}/${fh.total_count} periods (${fh.percentage}% in first half)</span></td>
              </tr>
              <tr>
                <td><strong>Class-wise ↔ Teacher-wise Timetable Cross-Check</strong></td>
                <td><span class="badge amber">Essential System Verification</span></td>
                <td><span class="badge ${cc.consistent ? 'green' : 'red'}">${cc.consistent ? `✓ 100% Matched (${cc.class_view_entries} class slots = ${cc.teacher_view_entries} teacher slots)` : 'Mismatch detected'}</span></td>
              </tr>
            </tbody>
          </table>
        </div>

        <h4 style="margin:0 0 8px;font-size:13.5px;color:#0f172a">2. Official ASSEB Division-I (2026–27) Prescribed Weekly Subject-Period Distribution (Classes IX–X)</h4>
        <div class="table-wrap">
          <table class="tbl">
            <thead><tr><th>Subject / Activity</th><th style="text-align:center">Periods / Week</th><th>Status</th><th>Official 2026–27 Calendar Notes</th></tr></thead>
            <tbody>
              ${(ref.allocations || []).map(a => `
                <tr>
                  <td><strong>${esc(a.subject)}</strong></td>
                  <td style="text-align:center"><span class="badge indigo"><b>${a.periods}</b></span></td>
                  <td><span class="badge green">${esc(a.status)}</span></td>
                  <td style="font-size:12px;color:#475569">${esc(a.note)}</td>
                </tr>
              `).join('')}
              <tr>
                <td><strong>Total Prescribed Weekly Periods</strong></td>
                <td style="text-align:center"><span class="badge green" style="font-size:12.5px"><b>${ref.prescribed_weekly_periods || 43}</b></span></td>
                <td><span class="badge green">Official</span></td>
                <td style="font-size:12px;color:#475569">Includes provision for Diagnostic Assessment follow-up, Remedial Teaching &amp; Self-Study.</td>
              </tr>
            </tbody>
          </table>
        </div>
      `,
    });
  }

  async function showTeacherClassCountsModal(genResult, fallbackSectionId, fallbackSectionLabel, onRegenerate) {
    let teachers = genResult?.teacher_counts;
    let showSec = !!(genResult?.section_id || fallbackSectionId);
    let secLabel = genResult?.scope || fallbackSectionLabel || 'All Classes & Sections';
    const days = genResult?.days || state.meta.days || ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    if (!teachers) {
      const qs = fallbackSectionId ? `?section_id=${fallbackSectionId}` : '';
      const r = await api('GET', `/api/timetable/teacher-counts${qs}`);
      teachers = r.teachers;
    }
    const totalScheduled = teachers.reduce((acc, t) => acc + t.total_classes, 0);
    const activeTeachers = teachers.filter(t => t.total_classes > 0).length;
    const v = genResult?.validation;
    const varBadge = genResult && genResult.variation_pct != null
      ? `<span class="badge indigo" style="font-size:12px">✦ New Variant (${genResult.variation_pct}% slots refreshed)</span>`
      : '';
    const valBadge = v
      ? (v.valid
        ? `<span class="badge green" style="font-size:12px">${ic('check')} 0 Conflicts · 0 P1–P3 Violations</span>`
        : `<span class="badge amber" style="font-size:12px">${ic('alert')} ${v.teacher_conflicts?.length || 0} conflicts · ${v.p4_violations?.length || 0} P4+ notices</span>`)
      : `<span class="badge green" style="font-size:12px">${ic('check')} Live Workload</span>`;
    modal({
      title: 'Teacher Class Load — Per Day (Mon–Sat) & Per Week',
      icon: 'chart',
      size: 'lg',
      body: `
        <div class="card" style="padding:12px 16px;margin-bottom:14px;background:linear-gradient(90deg,#ecfdf5,#eff6ff);border-color:#a7f3d0;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
          <div>
            <div style="font-weight:800;color:#065f46;font-size:14px">
              ${genResult ? `Fresh Timetable Generated for ${esc(secLabel)} (${genResult.placed} periods across ${genResult.sections_count || 'all'} sections)` : `Live Teacher Class Count (Per Day & Per Week)`}
            </div>
            <div style="font-size:12.5px;color:#334155;margin-top:2px">
              Total scheduled: <b>${totalScheduled} classes/week</b> across <b>${activeTeachers}</b> active teachers · Columns show exact classes per day (<b>Mon–Sat</b>) &amp; <b>Weekly Total</b>.
            </div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${varBadge}
            ${valBadge}
            ${onRegenerate ? `<button type="button" class="btn btn-primary btn-sm" id="modal-regen-variant">${ic('wand')} Generate Different Timetable</button>` : ''}
          </div>
        </div>
        ${teacherCountsTableHTML(teachers, days, showSec && !secLabel.includes('All Classes'), secLabel)}
      `,
      onOpen: (form, close) => {
        const regenBtn = $('#modal-regen-variant', form);
        if (regenBtn && onRegenerate) {
          regenBtn.onclick = async () => {
            close();
            await onRegenerate();
          };
        }
      },
    });
  }

  async function renderTeacherCountsCard(container, sectionId, sectionLabel) {
    if (!container) return;
    try {
      const qs = sectionId ? `?section_id=${sectionId}` : '';
      const data = await api('GET', `/api/timetable/teacher-counts${qs}`);
      const totalScheduled = data.teachers.reduce((acc, t) => acc + t.total_classes, 0);
      const B = state.meta.break || {};
      const P = state.meta.periods || [];
      const firstStart = P[0]?.start || '08:00';
      const lastEnd = P[P.length - 1]?.end || '14:30';
      container.innerHTML = `
        <div class="card mt">
          <div class="card-h">
            <div>
              <h3>${ic('users')} Calculated Number of Classes for Each Teacher</h3>
              <small class="muted">Automatically calculated after timetable generation · Class Hours: <b>${esc(firstStart)} – ${esc(lastEnd)}</b> · ${esc(B.label || 'Recess')}: <b>${esc(B.start || '11:00')} – ${esc(B.end || '11:30')}</b></small>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <span class="badge indigo">${totalScheduled} total classes scheduled / week</span>
              <button class="btn btn-ghost btn-sm" id="open-tc-modal">${ic('eye')} Popup Summary</button>
            </div>
          </div>
          ${teacherCountsTableHTML(data.teachers, data.days, !!sectionId, sectionLabel)}
        </div>
      `;
      const btn = $('#open-tc-modal', container);
      if (btn) btn.onclick = () => showTeacherClassCountsModal(null, sectionId, sectionLabel);
    } catch { /* ignore */ }
  }

  function explainValidationIssue(issue) {
    const code = issue?.rule_id || 'RULE';
    const raw = issue?.message || '';
    const map = {
      H3: { title: 'Teacher Double-Booking', fix: 'Move one of the overlapping periods to another free slot or assign a different teacher.' },
      H4: { title: 'Room Double-Booking', fix: 'Assign a different classroom/lab or shift one section to another period.' },
      'R-CT-1': { title: 'Class Teacher Missing in Period 1', fix: 'Assign the designated Class Teacher to Period 1 for each working day.' },
      'P4-RULE': { title: 'Optional / Language Timing Advisory', fix: 'Consider moving Hindi, Grammar, or Optional subjects to Period 4 or later.' },
      H6: { title: 'Daily Subject Cap Exceeded', fix: 'Spread repeated periods of the same subject across different days of the week.' },
    };
    const info = map[code] || { title: code || 'Scheduling Notice', fix: 'Review the affected slot in Manual or Automated mode.' };
    return {
      severity: issue?.severity === 'CRITICAL' ? 'CRITICAL' : 'WARNING',
      code,
      title: info.title,
      detail: raw,
      fix: info.fix,
    };
  }

  function buildSlotOverlays(v2Ws, healthBridge, sectionId, sectionLabel) {
    const locksBySlot = {};
    const conflictsBySlot = {};
    let lockedCount = 0;
    let manualCount = 0;
    const days = state.meta.days || ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    ((v2Ws && v2Ws.cells) || []).forEach(c => {
      const isLocked = Boolean(c.is_locked || c.is_p1_locked);
      const isManualOrigin = c.origin === 'MANUAL';
      if (isLocked) lockedCount += 1;
      if (isManualOrigin) manualCount += 1;
      if (sectionId && c.section_id === sectionId) {
        const k = `${c.day}-${c.period}`;
        const prev = locksBySlot[k] || {};
        locksBySlot[k] = {
          locked: Boolean(prev.locked || isLocked),
          manual: Boolean(prev.manual || isManualOrigin),
        };
      }
    });
    const addConflictMsg = (dayIdx, periodNo, msg) => {
      if (dayIdx < 0 || !periodNo) return;
      const k = `${dayIdx}-${periodNo}`;
      if (!conflictsBySlot[k]) conflictsBySlot[k] = [];
      if (!conflictsBySlot[k].includes(msg)) conflictsBySlot[k].push(msg);
    };
    if (sectionLabel) {
      (((v2Ws && v2Ws.validation && v2Ws.validation.issues) || [])).forEach(iss => {
        const msg = iss.message || '';
        if (!msg.includes(sectionLabel)) return;
        const m = msg.match(/\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday)\s+P(\d+)\b/i);
        if (m) {
          const dIdx = days.findIndex(dn => dn.toLowerCase() === m[1].toLowerCase());
          addConflictMsg(dIdx, Number(m[2]), explainValidationIssue(iss).title + ': ' + msg);
        }
      });
      ((healthBridge && healthBridge.room_conflicts) || []).forEach(rc => {
        if ((rc.sections || '').includes(sectionLabel)) {
          const dIdx = days.findIndex(dn => dn.toLowerCase() === String(rc.day_name || '').toLowerCase());
          addConflictMsg(dIdx, Number(rc.period), `Room Clash (${rc.room_name}): shared by ${rc.sections}`);
        }
      });
    }
    return {
      locksBySlot,
      conflictsBySlot,
      protectedCounts: { locked: lockedCount, manual: manualCount },
    };
  }

  async function pageTimetable(el) {
    const [secs, teachers, classes, subjects, assigns, v2Ov, healthBridge] = await Promise.all([
      api('GET', '/api/sections'),
      api('GET', '/api/teachers'),
      api('GET', '/api/classes'),
      api('GET', '/api/subjects'),
      api('GET', '/api/assignments'),
      api('GET', '/api/v2/overview').catch(() => ({ versions: [], rules: [] })),
      api('GET', '/api/erp/timetable/health-bridge').catch(() => null),
    ]);
    const S = secs.items, T = teachers.items, C = classes.items, SUB = subjects.items, A = assigns.items;
    const v2Versions = v2Ov.versions || [];
    if (!v2State.versionId || !v2Versions.some(v => v.id === v2State.versionId)) {
      v2State.versionId = v2Versions[0]?.id || null;
    }
    const activeV2 = v2Versions.find(v => v.id === v2State.versionId) || v2Versions[0] || null;
    const uw = state.user?.wing || 'all';
    const editor = can(TT_EDITORS) && (uw === 'all' || uw === 'secondary');
    const viewOnlyMsg = uw === 'hs'
      ? 'View &amp; Download Only (You are Academic In-Charge of Classes XI–XII; only VI–X Academic In-Charge can modify VI–X)'
      : 'View &amp; Download Only (Only Academic In-Charge can generate timetables)';
    if (activeV2) state.tt.genMode = activeV2.mode === 'AUTO' ? 'auto' : 'manual';
    else if (!state.tt.genMode) state.tt.genMode = 'manual';
    el.innerHTML = `
      <div class="toolbar">
        <div class="tabs" id="tt-tabs" role="tablist" aria-label="Timetable View Mode">
          <button data-mode="section">${ic('grid')} Section-wise</button>
          <button data-mode="class">${ic('layers')} Class-wise</button>
          <button data-mode="teacher">${ic('user')} Teacher-wise</button>
          <button data-mode="day">${ic('clock')} Day-wise</button>
        </div>
        <div style="display:flex;align-items:center;gap:6px">
          <label for="tt-select" id="tt-select-label" style="font-size:12px;font-weight:700;color:#334155">Section:</label>
          <select class="select" id="tt-select" aria-labelledby="tt-select-label"></select>
        </div>
        <button class="btn btn-ghost btn-sm" id="tt-teacher-counts" title="View Calculated Number of Classes for Each Teacher">${ic('chart')} Teacher Classes</button>
        <details class="tta-more-menu">
          <summary class="btn btn-ghost btn-sm">Setup &amp; Audit ▾</summary>
          <div class="tta-more-tray">
            ${editor ? `
              <button type="button" class="btn btn-ghost btn-sm" id="tt-add-class-sec" title="Add a new Class &amp; Section">${ic('plus')} Add Class &amp; Section</button>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-add-assign" title="Assign Teacher &amp; Subject to Class &amp; Section">${ic('link')} Assign</button>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-timings" title="Set Class &amp; Recess Timings">${ic('clock')} Timings</button>
            ` : `<span class="badge amber">${ic('eye')} ${viewOnlyMsg}</span>`}
            <button type="button" class="btn btn-ghost btn-sm" id="tt-asseb-audit" title="ASSEB Division-I (2026–27) Validation Audit &amp; Model Routine Guidelines">${ic('clipboard')} ASSEB 2026–27 Audit</button>
          </div>
        </details>
      </div>
      <div id="tt-context-bar" class="tt-context-bar"></div>
      <div id="tt-sticky-bar" class="tt-sticky-bar">
        <div id="tt-version-strip" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"></div>
        <div id="tt-actions" style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"></div>
      </div>
      <div id="tt-gen-banner"></div>
      <div id="tt-plain-validation"></div>
      <div id="tt-body"></div>
      <div id="tt-teacher-summary"></div>`;
    const sel = $('#tt-select', el), selLbl = $('#tt-select-label', el), ctxBar = $('#tt-context-bar', el), verStrip = $('#tt-version-strip', el), body = $('#tt-body', el), actions = $('#tt-actions', el), banner = $('#tt-gen-banner', el), valPanel = $('#tt-plain-validation', el), tcSummary = $('#tt-teacher-summary', el);
    const addCSBtn = $('#tt-add-class-sec', el), addAsnBtn = $('#tt-add-assign', el), timBtn = $('#tt-timings', el), tcBtn = $('#tt-teacher-counts', el), auditBtn = $('#tt-asseb-audit', el);
    if (auditBtn) auditBtn.onclick = () => openAssebAuditModal();
    if (addCSBtn) addCSBtn.onclick = () => openAddClassAndSection(res => {
      if (res && res.section_id) saveTT({ mode: 'section', sectionId: res.section_id });
      pageTimetable(el);
    }, state.tt.mode === 'class' ? state.tt.classId : undefined);
    if (addAsnBtn) addAsnBtn.onclick = () => openQuickAddAssignment(() => pageTimetable(el), {
      section_id: state.tt.mode === 'section' ? state.tt.sectionId : undefined,
      class_id: state.tt.mode === 'class' ? state.tt.classId : undefined,
      teacher_id: state.tt.mode === 'teacher' ? state.tt.teacherId : undefined,
    });
    if (timBtn) timBtn.onclick = () => openTimingsModal(() => pageTimetable(el));
    if (tcBtn) tcBtn.onclick = () => {
      const sec = S.find(s => s.id === state.tt.sectionId);
      showTeacherClassCountsModal(null, state.tt.mode === 'section' ? state.tt.sectionId : null, sec?.label);
    };

    let latestV2Ws = null;

    async function render() {
      const mode = state.tt.mode;
      const gmode = state.tt.genMode || 'manual';
      $$('#tt-tabs button', el).forEach(b => b.classList.toggle('active', b.dataset.mode === mode));
      $$('#tt-gen-tabs button', el).forEach(b => b.classList.toggle('active', b.dataset.gmode === gmode));
      let list, key;
      if (mode === 'section') { selLbl.textContent = 'Class & Section:'; list = S.map(s => [s.id, `${s.label} (${s.stream || '—'})`]); key = 'sectionId'; }
      else if (mode === 'class') { selLbl.textContent = 'Class:'; list = C.map(c => [c.id, c.name]); key = 'classId'; }
      else if (mode === 'day') {
        selLbl.textContent = 'Day:';
        const satMax = state.meta.saturday_periods || 4;
        list = (state.meta.days || []).map((dn, idx) => [idx, idx === 5 ? `${dn} (Half-Day · P1–P${satMax})` : dn]);
        key = 'dayIdx';
      }
      else { selLbl.textContent = 'Teacher:'; list = T.map(t => [t.id, t.name]); key = 'teacherId'; }
      if (!list.length) {
        body.innerHTML = `
          <div class="card" style="padding:26px">
            <div style="text-align:center;max-width:640px;margin:0 auto 22px">
              <div style="width:52px;height:52px;border-radius:16px;background:linear-gradient(135deg,#4f46e5,#7c3aed);color:#fff;display:grid;place-items:center;margin:0 auto 12px">${ic('layers')}</div>
              <h3 style="font-size:19px;font-weight:800;margin-bottom:6px">Academic Setup &amp; Timetable Onboarding Hub</h3>
              <p class="muted" style="margin:0;font-size:13.5px">Set up your school's Classes, Sections, Subjects, Teachers, and Class–Section Assignments below to begin generating conflict-free timetables.</p>
            </div>
            ${editor ? `
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px">
                <div class="card" style="padding:14px;background:#f8fafc;border-color:#e2e8f0">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span class="badge indigo">Step 1</span><span class="badge ${S.length ? 'green' : ''}">${C.length} cls · ${S.length} sec</span></div>
                  <strong style="display:block;font-size:14px;margin-bottom:4px">1. Add Class &amp; Section</strong>
                  <small class="muted" style="display:block;margin-bottom:10px">Create Class, Sections (A/B/C), Stream &amp; Room together</small>
                  <button class="btn btn-primary btn-sm btn-block" id="empty-add-cs">${ic('plus')} Add Class &amp; Section</button>
                </div>
                <div class="card" style="padding:14px;background:#f8fafc;border-color:#e2e8f0">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span class="badge indigo">Step 2</span><span class="badge ${SUB.length ? 'green' : ''}">${SUB.length} added</span></div>
                  <strong style="display:block;font-size:14px;margin-bottom:4px">2. Add Subjects</strong>
                  <small class="muted" style="display:block;margin-bottom:10px">Core or Optional subjects</small>
                  <button class="btn btn-primary btn-sm btn-block" id="empty-add-sub">${ic('plus')} Add Subject</button>
                </div>
                <div class="card" style="padding:14px;background:#f8fafc;border-color:#e2e8f0">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span class="badge indigo">Step 3</span><span class="badge ${T.length ? 'green' : ''}">${T.length} added</span></div>
                  <strong style="display:block;font-size:14px;margin-bottom:4px">3. Add Teachers</strong>
                  <small class="muted" style="display:block;margin-bottom:10px">Teacher details &amp; login</small>
                  <button class="btn btn-primary btn-sm btn-block" id="empty-add-tch">${ic('plus')} Add Teacher</button>
                </div>
                <div class="card" style="padding:14px;background:#f8fafc;border-color:#e2e8f0">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span class="badge indigo">Step 4</span><span class="badge ${A.length ? 'green' : ''}">${A.length} assigned</span></div>
                  <strong style="display:block;font-size:14px;margin-bottom:4px">4. Assign Class &amp; Sec</strong>
                  <small class="muted" style="display:block;margin-bottom:10px">Link Teacher + Subject + Section</small>
                  <button class="btn btn-success btn-sm btn-block" id="empty-add-asn">${ic('link')} Assign Class &amp; Sec</button>
                </div>
              </div>
            ` : `<div class="empty"><p>No ${mode === 'teacher' ? 'teachers' : 'classes or sections'} added yet. Academic In-Charge can set them up.</p></div>`}
          </div>`;
        const ecs = $('#empty-add-cs', body), esub = $('#empty-add-sub', body), eel = $('#empty-add-el', body), etch = $('#empty-add-tch', body), easn = $('#empty-add-asn', body);
        if (ecs) ecs.onclick = () => addCSBtn && addCSBtn.click();
        if (esub) esub.onclick = () => openQuickAddSubject(() => pageTimetable(el));
        if (eel) eel.onclick = () => openQuickAddElectiveSubject(() => pageTimetable(el));
        if (etch) etch.onclick = () => openQuickAddTeacher(() => pageTimetable(el));
        if (easn) easn.onclick = () => addAsnBtn && addAsnBtn.click();
        sel.innerHTML = ''; ctxBar.innerHTML = ''; verStrip.innerHTML = ''; actions.innerHTML = ''; banner.innerHTML = ''; valPanel.innerHTML = ''; tcSummary.innerHTML = ''; return;
      }
      if (!list.some(x => x[0] === state.tt[key])) saveTT({ [key]: list[0][0] });
      sel.innerHTML = list.map(([v, l]) => `<option value="${v}" ${v === state.tt[key] ? 'selected' : ''}>${esc(l)}</option>`).join('');
      sel.onchange = () => { saveTT({ [key]: +sel.value }); render(); };

      const P = state.meta.periods || [];
      const B = state.meta.break || {};
      const B2 = state.meta.break2 || {};
      const rec2Txt = B2.enabled ? ` · ${esc(B2.label || '2nd Recess')}: ${esc(B2.start || '13:00')}–${esc(B2.end || '13:15')}` : '';
      const timingPill = `<span class="badge indigo" title="Current Class &amp; Recess Schedule">${ic('clock')} Classes: ${esc(P[0]?.start || '08:00')}–${esc(P[P.length - 1]?.end || '14:30')} · ${esc(B.label || '1st Recess')}: ${esc(B.start || '11:00')}–${esc(B.end || '11:30')}${rec2Txt}</span>`;

      const v2Ws = activeV2 ? await api('GET', `/api/v2/versions/${activeV2.id}/workspace`).catch(() => null) : null;
      latestV2Ws = v2Ws;
      const v2Ver = v2Ws?.version || activeV2;
      const v2Val = v2Ws?.validation || { critical: 0, warnings: 0, empty_slots: 0, issues: [] };
      const v2Pre = v2Ws?.preflight || { ok: true, errors: [], warnings: [] };
      const v2Hist = v2Ws?.history || { can_undo: false, can_redo: false, items: [] };
      const secObj = S.find(s => s.id === state.tt.sectionId);
      const clsObj = C.find(c => c.id === state.tt.classId);
      const tchObj = T.find(t => t.id === state.tt.teacherId);
      const slotOverlays = buildSlotOverlays(v2Ws, healthBridge, state.tt.sectionId, secObj?.label);
      const prot = slotOverlays.protectedCounts;

      if (mode === 'section' && secObj) {
        const secAssigns = A.filter(a => a.section_id === secObj.id);
        ctxBar.innerHTML = `
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge indigo">Section Context</span>
            <b>${esc(secObj.label)}</b>
            <span class="badge">Stream: ${esc(secObj.stream || 'General')}</span>
            <span class="badge">Room: ${esc(secObj.room || 'Unassigned')}</span>
            ${secObj.class_teacher_name ? `<span class="badge amber">★ Class Teacher: ${esc(secObj.class_teacher_name)}</span>` : '<span class="badge red">⚠ No Class Teacher</span>'}
            <span class="badge">${secAssigns.length} subject-teacher mapping(s)</span>
          </div>
          ${timingPill}`;
      } else if (mode === 'class' && clsObj) {
        const cSecs = S.filter(s => s.class_id === clsObj.id);
        ctxBar.innerHTML = `
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge indigo">Class Context</span>
            <b>${esc(clsObj.name)}</b>
            <span class="badge">${cSecs.length} section(s): ${esc(cSecs.map(s => s.section_name || s.label).join(', ') || 'None')}</span>
          </div>
          ${timingPill}`;
      } else if (mode === 'teacher' && tchObj) {
        const tAssigns = A.filter(a => a.teacher_id === tchObj.id);
        const tReq = tAssigns.reduce((acc, a) => acc + (a.periods_per_week || 0), 0);
        ctxBar.innerHTML = `
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge indigo">Teacher Context</span>
            <b>${esc(tchObj.name)}</b>
            <span class="badge">Dept: ${esc(tchObj.department || 'General')}</span>
            <span class="badge ${tReq > 32 ? 'amber' : 'green'}">${tReq} assigned weekly periods across ${tAssigns.length} class(es)</span>
          </div>
          ${timingPill}`;
      } else {
        const dName = (state.meta.days || [])[state.tt.dayIdx ?? 0] || 'Day';
        ctxBar.innerHTML = `
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge indigo">Daily Overview</span>
            <b>${esc(dName)}</b>
            <span class="badge">${S.length} sections schoolwide</span>
          </div>
          ${timingPill}`;
      }

      const isPrin = state.user?.role === 'principal';
      const canSubmitWorkflow = ['principal', 'academic'].includes(state.user?.role);
      const v2St = v2Ver?.state || 'DRAFT';
      const v2StTone = v2St === 'PUBLISHED' ? 'green'
        : (v2St === 'APPROVED' || v2St === 'VALIDATED') ? 'indigo'
        : (v2St === 'REJECTED' || v2St === 'WITHDRAWN') ? 'red'
        : 'amber';
      verStrip.innerHTML = v2Ver ? `
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <label for="tt-v2-ver" style="font-size:12px;font-weight:700;color:#475569">Version:</label>
          <select id="tt-v2-ver" class="select" style="min-width:175px;height:30px;font-size:12px">
            ${v2Versions.map(v => `<option value="${v.id}" ${v.id === v2Ver.id ? 'selected' : ''}>${esc(v.name)} [${v.state}]</option>`).join('')}
          </select>
          <span class="badge ${v2StTone}">${esc(v2St)}</span>
          <span class="badge ${v2Val.critical ? 'red' : 'green'}">${v2Val.critical ? '⚠ ' + v2Val.critical + ' Conflicts' : '✓ 0 Conflicts'}</span>
          ${canSubmitWorkflow && ['DRAFT', 'VALIDATED'].includes(v2St) ? `<button type="button" class="btn btn-primary btn-sm" id="tt-v2-submit" ${v2Val.critical > 0 ? 'disabled' : ''}>${ic('clipboard')} Submit for Approval</button>` : ''}
          ${canSubmitWorkflow && ['REJECTED', 'RETURNED_FOR_CORRECTION'].includes(v2St) ? `<button type="button" class="btn btn-primary btn-sm" id="tt-v2-revise">Revise &amp; Reopen</button>` : ''}
          ${isPrin && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(v2St) ? `<button type="button" class="btn btn-primary btn-sm" id="tt-v2-approve">${ic('check')} Approve</button>` : ''}
          ${isPrin && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(v2St) ? `<button type="button" class="btn btn-success btn-sm" id="tt-v2-publish" ${v2Val.critical > 0 ? 'disabled' : ''}>Approve &amp; Publish</button>` : ''}
          ${isPrin && v2St === 'APPROVED' ? `<button type="button" class="btn btn-success btn-sm" id="tt-v2-publish" ${v2Val.critical > 0 ? 'disabled' : ''}>Publish Official</button>` : ''}
          <details class="tta-more-menu">
            <summary class="btn btn-ghost btn-sm">Version Tools ▾</summary>
            <div class="tta-more-tray">
              <span class="badge ${v2Val.warnings ? 'amber' : ''}">⚠ ${v2Val.warnings} Advisories</span>
              <span class="badge">${v2Val.empty_slots} Empty</span>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-hyb-undo" ${v2Hist.can_undo ? '' : 'disabled'} title="Undo last timetable change">↶ Undo</button>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-hyb-redo" ${v2Hist.can_redo ? '' : 'disabled'} title="Redo timetable change">↷ Redo</button>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-hyb-hist" title="View Change History &amp; Restore Versions">History &amp; Versions (${v2Versions.length})</button>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-v2-preflight">${ic('shield')} Rules</button>
              ${canSubmitWorkflow && ['DRAFT', 'VALIDATED'].includes(v2St) ? `<button type="button" class="btn btn-ghost btn-sm" id="tt-v2-validate">${ic('check')} Validate</button>` : ''}
              ${canSubmitWorkflow ? `<button type="button" class="btn btn-ghost btn-sm" id="tt-v2-revision">New Version</button>` : ''}
              <a class="btn btn-ghost btn-sm" href="#/erp-timetable-approval">${ic('shield')} ${isPrin ? 'Timetable Approval' : 'Approval Status'}</a>
            </div>
          </details>
        </div>` : `<span class="badge">Live Timetable View · Undo/Version controls activate after first version</span>`;

      const freezeSt = state.meta?.timetable_status;
      const freezeHtml = freezeSt?.is_frozen ? renderAlert(
        'info',
        'Official Timetable Frozen:',
        `Locked by Principal ${freezeSt.frozen_by || ''} (${String(freezeSt.frozen_at || '').slice(0, 16)}). Create a Draft Revision in Timetable Approval or request Principal unfreeze to alter live periods.`,
      ) : '';
      if (editor) {
        const modeSwitchHtml = `
          <div class="tt-mode-switch" role="group" aria-label="Scheduling Mode Switcher">
            <button type="button" class="is-manual ${gmode === 'manual' ? 'active' : ''}" id="mode-btn-manual">${ic('edit')} Manual Mode</button>
            <button type="button" class="is-auto ${gmode === 'auto' ? 'active' : ''}" id="mode-btn-auto">${ic('wand')} Automated Mode</button>
          </div>`;
        if (gmode === 'manual') {
          banner.innerHTML = `${freezeHtml}
            <div class="tt-mode-bar tt-mode-manual">
              <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
                <div style="display:flex;align-items:center;gap:10px;color:#1e293b;font-size:13.5px;flex-wrap:wrap">
                  <span class="badge indigo">✏️ MANUAL MODE ACTIVE</span>
                  <span><b>Direct Slot Control:</b> Click, paint, drag-and-drop, swap, or lock 🔒 any period. <b>${prot.locked}</b> locked &amp; <b>${prot.manual}</b> manual slots recorded.</span>
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                  ${mode !== 'section' ? `<button class="btn btn-primary btn-sm" id="go-sec-manual">${ic('grid')} Open Section Grid</button>` : ''}
                  ${modeSwitchHtml}
                  <button class="btn btn-ghost btn-sm" id="switch-to-auto" hidden>Switch to Automated Mode</button>
                </div>
              </div>
            </div>`;
        } else {
          banner.innerHTML = `${freezeHtml}
            <div class="tt-mode-bar tt-mode-auto">
              <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;width:100%">
                <div style="display:flex;align-items:center;gap:8px;color:#065f46;font-size:12.5px;flex-wrap:wrap">
                  <span class="badge green">🤖 AUTOMATED</span>
                  <span>Preserves <b>${prot.locked} 🔒</b> &amp; <b>${prot.manual} ✎</b> slots.</span>
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
                  <select id="tt-hyb-op" class="select" aria-label="Select targeted automation operation" style="height:30px;font-size:12px;min-width:170px">
                    <option value="fill_empty">Fill Empty Slots Only</option>
                    <option value="optimise_existing">Optimise Existing Timetable</option>
                    <option value="full_regen">Generate Fresh (Respect Locks)</option>
                    <option value="selected_classes">Automate Selected Class</option>
                    <option value="selected_days">Automate Selected Day</option>
                    <option value="resolve_conflicts">Resolve Detected Conflicts</option>
                    <option value="balance_teachers">Rebalance Teacher Workload</option>
                  </select>
                  <button class="btn btn-primary btn-sm" id="tt-hyb-propose">${ic('wand')} Preview</button>
                  ${modeSwitchHtml}
                </div>
              </div>
              <details class="tt-auto-ops">
                <summary class="btn btn-ghost btn-sm">Quick Operations (Fill Empty / Optimise / Fresh) ▾</summary>
                <div class="tt-op-cards">
                  <div class="tt-op-card tt-op-fill">
                    <div>
                      <h4>1. Fill Empty Slots Only</h4>
                      <p>Places subjects only into blank slots. Never alters existing, manual, or locked periods.</p>
                    </div>
                    <button type="button" class="btn btn-primary btn-sm" data-quick-op="fill_empty">${ic('plus')} Preview Fill Empty</button>
                  </div>
                  <div class="tt-op-card tt-op-opt">
                    <div>
                      <h4>2. Optimise Existing (Keep Locks)</h4>
                      <p>Resolves clashes and balances daily subject spread while preserving locked and manual entries.</p>
                    </div>
                    <button type="button" class="btn btn-ghost btn-sm" data-quick-op="optimise_existing">${ic('wand')} Preview Optimisation</button>
                  </div>
                  <div class="tt-op-card tt-op-fresh">
                    <div>
                      <h4>3. Generate Fresh (Respect Locks)</h4>
                      <p>Rebuilds all unlocked slots from scratch while keeping locked slots safe for review before apply.</p>
                    </div>
                    <button type="button" class="btn btn-ghost btn-sm" data-quick-op="full_regen">${ic('refresh')} Preview Fresh Plan</button>
                  </div>
                </div>
              </details>
            </div>`;
        }
      } else {
        banner.innerHTML = freezeHtml;
      }

      const plainIssues = [
        ...((v2Val.issues || []).map(explainValidationIssue)),
        ...(((healthBridge && healthBridge.room_conflicts) || []).map(rc => ({
          severity: 'CRITICAL',
          code: 'ROOM-CLASH',
          title: `Room Double-Booking (${rc.room_name})`,
          detail: `${rc.day_name} Period ${rc.period}: ${rc.room_name} is shared by ${rc.sections}.`,
          fix: 'Reassign one section to an unused room or shift its period.',
        }))),
        ...(((healthBridge && healthBridge.inactive_staff_alerts) || []).map(al => ({
          severity: 'WARNING',
          code: 'STAFF-STATUS',
          title: `Inactive Staff Assignment (${al.full_name})`,
          detail: `${al.full_name} (${al.service_status}) still holds ${al.live_slots} live timetable period(s).`,
          fix: 'Reassign the subject in Academic Setup -> Assignments or allocate substitutes.',
        }))),
      ];
      const unschedList = (healthBridge && healthBridge.unscheduled_assignments) || [];
      const totalMissingPeriods = unschedList.reduce((acc, u) => acc + Math.max(0, (u.periods_per_week || 0) - (u.scheduled_count || 0)), 0);
      const hasFindings = plainIssues.length > 0 || unschedList.length > 0;
      const criticalCount = plainIssues.filter(x => x.severity === 'CRITICAL').length;
      const advisoryCount = plainIssues.length - criticalCount;
      const valOpen = Boolean(state.tt.valOpen);
      valPanel.innerHTML = `
        <div class="tt-validation-panel">
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <span class="badge ${plainIssues.some(x => x.severity === 'CRITICAL') ? 'red' : hasFindings ? 'amber' : 'green'}">${plainIssues.some(x => x.severity === 'CRITICAL') ? '⚠ ACTION NEEDED' : hasFindings ? '⚠ REVIEW SUGGESTED' : '✓ VALIDATED CLEAR'}</span>
              <span style="font-size:13px;font-weight:600;color:#1e293b">
                ${hasFindings
                  ? `${criticalCount ? `${criticalCount} critical issue(s)` : ''}${criticalCount && advisoryCount ? ' · ' : ''}${advisoryCount ? `${advisoryCount} advisory notice(s)` : ''}${unschedList.length ? `${criticalCount || advisoryCount ? ' · ' : ''}${unschedList.length} subject allocation(s) with ${totalMissingPeriods} unresolved period(s)` : ''}${!criticalCount && !totalMissingPeriods ? `${advisoryCount ? ' · ' : ''}No unresolved periods are recorded.` : ''}`
                  : 'All checked timetable slots pass conflict checks with 0 hard clashes and 0 unresolved assignments.'}
              </span>
            </div>
            ${hasFindings ? `<button type="button" class="btn btn-ghost btn-sm" id="tt-toggle-val-details" aria-expanded="${valOpen}" aria-controls="tt-validation-details">${valOpen ? 'Hide Review Details' : 'Review Details (' + (plainIssues.length + unschedList.length) + ')'}</button>` : ''}
          </div>
          ${hasFindings && valOpen ? `
            <div id="tt-validation-details" class="tt-validation-details" style="margin-top:12px;display:flex;flex-direction:column;gap:8px">
              ${plainIssues.map(it => `
                <div style="padding:10px 12px;border-radius:9px;border:1px solid ${it.severity === 'CRITICAL' ? '#fecaca' : '#fde68a'};background:${it.severity === 'CRITICAL' ? '#fef2f2' : '#fffbeb'};font-size:12.5px">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:3px">
                    <span class="badge ${it.severity === 'CRITICAL' ? 'red' : 'amber'}">${esc(it.severity)} · ${esc(it.code)}</span>
                    <b>${esc(it.title)}</b>
                  </div>
                  <div style="color:#334155">${esc(it.detail)}</div>
                  <div style="color:#475569;margin-top:3px"><b>Suggested fix:</b> ${esc(it.fix)}</div>
                </div>
              `).join('')}
              ${unschedList.length ? `
                <div class="table-wrap" style="margin-top:4px">
                  <table class="tbl">
                    <thead><tr><th>Class &amp; Section</th><th>Subject</th><th>Teacher</th><th>Scheduled / Required</th><th style="text-align:right">Locate</th></tr></thead>
                    <tbody>
                      ${unschedList.map(u => `
                        <tr>
                          <td><b>${esc(u.section_label)}</b></td>
                          <td>${esc(u.subject_name)}</td>
                          <td>${esc(u.teacher_name)}</td>
                          <td><span class="badge amber">${u.scheduled_count} / ${u.periods_per_week} (${Math.max(0, u.periods_per_week - u.scheduled_count)} left)</span></td>
                          <td style="text-align:right"><button type="button" class="btn btn-ghost btn-sm" data-jump-sec="${u.section_id}">Open Section</button></td>
                        </tr>
                      `).join('')}
                    </tbody>
                  </table>
                </div>
              ` : ''}
            </div>
          ` : ''}
        </div>`;
      const togValBtn = $('#tt-toggle-val-details', valPanel);
      if (togValBtn) togValBtn.onclick = () => { state.tt.valOpen = !state.tt.valOpen; render(); };
      $$('[data-jump-sec]', valPanel).forEach(jb => {
        jb.onclick = () => { saveTT({ mode: 'section', sectionId: Number(jb.dataset.jumpSec) }); render(); };
      });

      const isManual = gmode === 'manual';
      const autoGenAllBtn = isManual
        ? `<button class="btn btn-primary auto-locked" disabled title="Auto-Generation is disabled while Manual Timetable Mode is active. Switch to Automated Mode above to enable.">🔒 Auto-Generate (Disabled in Manual)</button>`
        : `<button class="btn btn-primary" data-act="genall" title="Generate a brand-new, conflict-free timetable for all classes and display teacher per-day &amp; weekly class counts">${ic('wand')} Auto-Generate All Classes</button>`;

      const masterBtns = `<button class="btn btn-ghost btn-sm" data-act="master">${ic('download')} Master Excel</button><button class="btn btn-ghost btn-sm" data-act="master-pdf">${ic('download')} Master PDF</button>`;
      const cleanAllBtn = editor ? `<button class="btn btn-danger-outline btn-sm" data-act="clear" title="Clean timetable for all classes">${ic('trash')} Clean</button>` : '';
      if (mode === 'section') {
        actions.innerHTML = (editor ? `${autoGenAllBtn}${cleanAllBtn}` : '')
          + `<button class="btn btn-success btn-sm" data-act="xlsx">${ic('download')} Section Excel</button><button class="btn btn-primary btn-sm" data-act="pdf">${ic('download')} Section PDF</button>` + masterBtns;
        await renderSection(state.tt.sectionId);
      } else if (mode === 'class') {
        actions.innerHTML = (editor ? `${autoGenAllBtn}${cleanAllBtn}` : '') + masterBtns;
        await renderClass(state.tt.classId);
      } else if (mode === 'day') {
        const dName = (state.meta.days || [])[state.tt.dayIdx] || 'Day';
        actions.innerHTML = (editor ? `${autoGenAllBtn}${cleanAllBtn}` : '')
          + `<button class="btn btn-success btn-sm" data-act="dxlsx">${ic('download')} ${esc(dName)} Excel</button>`
          + `<button class="btn btn-primary btn-sm" data-act="dpdf">${ic('download')} ${esc(dName)} PDF</button>`
          + `<button class="btn btn-ghost btn-sm" data-act="dall-xlsx">${ic('download')} All Days Excel</button>`
          + `<button class="btn btn-ghost btn-sm" data-act="dall-pdf">${ic('download')} All Days PDF</button>`;
        await renderDay(state.tt.dayIdx);
      } else {
        actions.innerHTML = `<button class="btn btn-success btn-sm" data-act="txlsx">${ic('download')} Teacher Excel</button><button class="btn btn-primary btn-sm" data-act="tpdf">${ic('download')} Teacher PDF</button>` + masterBtns;
        await renderTeacher(state.tt.teacherId);
      }

      const curSec = S.find(s => s.id === state.tt.sectionId);
      await renderTeacherCountsCard(tcSummary, mode === 'section' ? state.tt.sectionId : null, curSec?.label);

      const requestV2ModeSwitch = async targetGMode => {
        if (!v2Ver) { saveTT({ genMode: targetGMode }); render(); return; }
        const toMode = targetGMode === 'auto' ? 'AUTO' : 'MANUAL';
        if ((v2Ver.state || '') === 'PUBLISHED') {
          toast('Published version is locked. Click "New Version" under Version Tools or create a Draft Revision in Timetable Approval to switch modes.', 'warn', 4500);
          return;
        }
        try {
          if (v2Ver.mode !== toMode) {
            await api('POST', `/api/hybrid/versions/${v2Ver.id}/switch-mode`, { to_mode: toMode });
          }
          saveTT({ genMode: targetGMode });
          toast(`Switched to ${toMode === 'AUTO' ? '🤖 Automated' : '✏️ Manual'} Mode — existing timetable preserved.`, 'info', 2500);
          await pageTimetable(el);
        } catch (ex) {
          toast(ex.message || 'Unable to switch scheduling mode for this version.', 'error', 4500);
        }
      };

      const undoBtn = $('#tt-hyb-undo', el);
      if (undoBtn && v2Ver) undoBtn.onclick = async () => {
        const r = await api('POST', `/api/hybrid/versions/${v2Ver.id}/undo`, {});
        toast(`Undid: ${r.action_label}`, 'info');
        await pageTimetable(el);
      };
      const redoBtn = $('#tt-hyb-redo', el);
      if (redoBtn && v2Ver) redoBtn.onclick = async () => {
        const r = await api('POST', `/api/hybrid/versions/${v2Ver.id}/redo`, {});
        toast(`Redid: ${r.action_label}`, 'info');
        await pageTimetable(el);
      };
      const histBtn = $('#tt-hyb-hist', el);
      if (histBtn && v2Ver) histBtn.onclick = () => {
        const verListHtml = v2Versions.map(v => `
          <div class="list-item">
            <div style="flex:1">
              <strong>${esc(v.name)}</strong>
              <span class="badge ${v.state === 'PUBLISHED' ? 'green' : v.state === 'VALIDATED' ? 'indigo' : 'amber'}">${esc(v.state)}</span>
              <span class="badge">${esc(v.mode)}</span>
              <div><small class="muted">Created: ${esc(v.created_at || '—')}</small></div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${v.id === v2Ver.id ? '<span class="badge green">✓ Active</span>' : `<button type="button" class="btn btn-ghost btn-sm" data-open-ver="${v.id}">Open</button>`}
              ${editor ? `<button type="button" class="btn btn-primary btn-sm" data-restore-ver="${v.id}">Restore Revision</button>` : ''}
            </div>
          </div>
        `).join('');
        const rowsHtml = (v2Hist.items || []).map(h => `
          <div class="list-item" style="opacity:${h.undone ? 0.5 : 1}">
            <div style="flex:1"><strong>${esc(h.action_label)}</strong><div><small class="muted">${esc(h.created_at)} · ${esc(h.actor)}${h.undone ? ' (Undone)' : ''}</small></div></div>
          </div>
        `).join('');
        const { form } = openModal({
          title: 'Version History & Timetable Restore',
          icon: 'clock',
          size: 'lg',
          body: `
            <h4 style="margin:0 0 8px;font-size:13.5px">Saved Timetable Versions (${v2Versions.length})</h4>
            <div class="list" style="margin-bottom:14px">${verListHtml || '<div class="empty">No saved versions yet.</div>'}</div>
            <h4 style="margin:0 0 8px;font-size:13.5px">Recent Edit History (${(v2Hist.items || []).length})</h4>
            <div class="list">${rowsHtml || '<div class="empty">No changes recorded yet.</div>'}</div>
          `,
          okText: 'Close',
          hideCancel: true,
        });
        $$('[data-open-ver]', form).forEach(b => {
          b.onclick = async () => {
            v2State.versionId = Number(b.dataset.openVer);
            closeModal();
            toast('Loaded selected timetable version.', 'info');
            await pageTimetable(el);
          };
        });
        $$('[data-restore-ver]', form).forEach(b => {
          b.onclick = async () => {
            const vid = Number(b.dataset.restoreVer);
            const r = await api('POST', `/api/v2/versions/${vid}/transition`, { action: 'revision' });
            v2State.versionId = r.version.id;
            closeModal();
            toast(`Restored working revision: ${r.version.name}`, 'success');
            await pageTimetable(el);
          };
        });
      };

      const runHybridPropose = async op => {
        if (!v2Ver) {
          toast('Create or load a timetable version first.', 'warn');
          return;
        }
        const opLabels = {
          fill_empty: 'Fill Empty Slots Only',
          optimise_existing: 'Optimise Existing Timetable (Preserving Locks)',
          full_regen: 'Generate Fresh (Respecting Locks)',
          selected_classes: 'Automate Selected Class',
          selected_days: 'Automate Selected Day',
          resolve_conflicts: 'Resolve Detected Conflicts',
          balance_teachers: 'Rebalance Teacher Workload',
        };
        const opts = { preserve_manual: true };
        if (op === 'selected_classes' && state.tt.sectionId) opts.section_ids = [state.tt.sectionId];
        if (op === 'selected_days') opts.days = [state.tt.dayIdx ?? 0];
        const prop = await api('POST', `/api/hybrid/versions/${v2Ver.id}/propose`, { operation: op, options: opts });
        const changes = prop.changes || [];
        if (!changes.length) { toast('No changes needed — all target slots are already satisfied or locked.', 'info'); return; }
        openModal({
          title: `Preview Proposed Changes — ${opLabels[op] || op} (${changes.length})`,
          icon: 'wand',
          size: 'lg',
          body: `
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">
              <span class="badge indigo">${changes.length} Slot(s) Proposed</span>
              <span class="badge green">🔒 ${prot.locked} Locked Slot(s) Preserved</span>
              <span class="badge">✎ ${prot.manual} Manual Slot(s) Preserved</span>
            </div>
            <p class="muted" style="font-size:13px;margin-bottom:10px">Review what will change before updating the working timetable. Nothing has been modified yet.</p>
            <div class="table-wrap" style="max-height:340px;overflow:auto">
              <table class="tbl">
                <thead><tr><th><input type="checkbox" id="hyb-chk-all" checked aria-label="Select all proposed changes"></th><th>Class</th><th>Period</th><th>Current</th><th>Proposed</th><th>Action</th></tr></thead>
                <tbody>
                  ${changes.map(c => `
                    <tr>
                      <td><input type="checkbox" class="hyb-chk" value="${esc(c.key)}" checked aria-label="Select ${esc(c.section_label)} ${esc(c.day_name)} P${c.period}"></td>
                      <td><strong>${esc(c.section_label)}</strong></td>
                      <td>${esc(c.day_name)} P${c.period}</td>
                      <td>${esc(c.current)}</td>
                      <td><b>${esc(c.proposed)}</b><br><small class="muted">${esc(c.proposed_teacher)}</small></td>
                      <td><span class="badge ${c.action==='Fill'?'green':'indigo'}">${esc(c.action)}</span></td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
              <button type="button" class="btn btn-primary btn-sm" id="hyb-app-all">Apply All Changes</button>
              <button type="button" class="btn btn-ghost btn-sm" id="hyb-app-sel">Apply Selected</button>
              <button type="button" class="btn btn-ghost btn-sm" id="hyb-app-ver">Save as New Version</button>
              <button type="button" class="btn btn-danger btn-sm" id="hyb-app-rej">Reject &amp; Return</button>
            </div>
          `,
          okText: 'Close',
          hideCancel: true,
        });
        $('#hyb-chk-all').onchange = e => $$('.hyb-chk').forEach(x => { x.checked = e.target.checked; });
        const runApply = async (applyMode, keys = []) => {
          const r = await api('POST', `/api/hybrid/proposals/${prop.proposal_id}/apply`, { apply_mode: applyMode, selected_keys: keys });
          closeModal();
          if (r.version_id && applyMode === 'new_version') v2State.versionId = r.version_id;
          toast(applyMode === 'reject' ? 'Changes rejected — timetable unchanged.' : 'Proposed changes applied!', applyMode === 'reject' ? 'info' : 'success');
          await pageTimetable(el);
        };
        $('#hyb-app-all').onclick = () => runApply('all');
        $('#hyb-app-sel').onclick = () => runApply('selected', $$('.hyb-chk:checked').map(x => x.value));
        $('#hyb-app-ver').onclick = () => runApply('new_version');
        $('#hyb-app-rej').onclick = () => runApply('reject');
      };

      const proposeBtn = $('#tt-hyb-propose', banner);
      if (proposeBtn && v2Ver) proposeBtn.onclick = () => runHybridPropose($('#tt-hyb-op', banner).value);
      $$('[data-quick-op]', banner).forEach(qb => {
        qb.onclick = () => runHybridPropose(qb.dataset.quickOp);
      });

      const v2VerSel = $('#tt-v2-ver', el);
      if (v2VerSel) v2VerSel.onchange = e => { v2State.versionId = Number(e.target.value); pageTimetable(el); };
      const v2PreBtn = $('#tt-v2-preflight', el);
      if (v2PreBtn && v2Ver) v2PreBtn.onclick = () => {
        const errsHtml = (v2Pre.errors || []).map(e => `<div class="modal-err show"><b>${esc(e.code)}:</b> ${esc(e.message)}<br><small>${esc(e.suggestion)}</small></div>`).join('');
        const rulesHtml = (v2Ov.rules || []).map(r => `<div class="list-item"><div style="flex:1"><strong>${esc(r.code)} · ${esc(r.name)}</strong><div><small class="muted">${esc(r.description)}</small></div></div><span class="badge ${r.source==='OFFICIAL'?'indigo':'amber'}">${esc(r.source)}</span></div>`).join('');
        openModal({
          title: `Class Teacher P1 Preflight & Rule Library (${v2Ver.name})`,
          icon: 'shield',
          size: 'lg',
          body: `${errsHtml || '<div class="badge green" style="margin-bottom:12px">✓ All Preflight Checks Passed (E-P1-CAP, E-CT-DUP, E-CT-AVAIL, E-SLOT-BAL)</div>'}<div class="list">${rulesHtml}</div>`,
          okText: 'Close',
          hideCancel: true,
        });
      };
      const v2ValBtn = $('#tt-v2-validate', el);
      if (v2ValBtn && v2Ver) v2ValBtn.onclick = async () => {
        try {
          const r = await api('POST', `/api/erp/timetable/approvals/${v2Ver.id}/validate`, {});
          state.tt.valOpen = !r.ok;
          toast(r.ok ? 'Timetable validated (0 critical conflicts).' : `Validation found ${r.validation?.critical_count || 0} critical conflict(s).`, r.ok ? 'success' : 'error');
          await refreshMeta();
          await pageTimetable(el);
        } catch (e) { toast(e.message, 'error'); }
      };
      const v2SubBtn = $('#tt-v2-submit', el);
      if (v2SubBtn && v2Ver) v2SubBtn.onclick = async () => {
        try {
          await api('POST', `/api/erp/timetable/approvals/${v2Ver.id}/submit`, { remarks: 'Submitted from Timetable workspace' });
          toast('Timetable validated and submitted for Principal approval.', 'success');
          await refreshMeta();
          await pageTimetable(el);
        } catch (e) { toast(e.message, 'error'); }
      };
      const v2ReviseBtn = $('#tt-v2-revise', el);
      if (v2ReviseBtn && v2Ver) v2ReviseBtn.onclick = async () => {
        try {
          await api('POST', `/api/erp/timetable/approvals/${v2Ver.id}/revise`, {});
          toast('Timetable reopened as Draft for revision.', 'info');
          await refreshMeta();
          await pageTimetable(el);
        } catch (e) { toast(e.message, 'error'); }
      };
      const v2AppBtn = $('#tt-v2-approve', el);
      if (v2AppBtn && v2Ver) v2AppBtn.onclick = async () => {
        try {
          const r = await api('POST', `/api/erp/timetable/approvals/${v2Ver.id}/approve`, { remarks: 'Approved by Principal' });
          const v = r.version || {};
          toast(`Timetable approved by ${v.approved_by || 'Principal'}. Ready to publish.`, 'success');
          await refreshMeta();
          await pageTimetable(el);
        } catch (e) { toast(e.message, 'error'); }
      };
      const v2PubBtn = $('#tt-v2-publish', el);
      if (v2PubBtn && v2Ver) v2PubBtn.onclick = () => {
        const isAlreadyApproved = (v2Ver.state || '') === 'APPROVED';
        openModal({
          title: `Preview Before Publishing — ${v2Ver.name}`,
          icon: 'check',
          size: 'lg',
          okText: isAlreadyApproved ? 'Confirm & Publish Official' : 'Approve & Publish Official',
          body: `
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px">
              <span class="badge indigo">${esc(v2Ver.state)} → PUBLISHED</span>
              <span class="badge green">✓ 0 Critical Conflicts</span>
              <span class="badge ${v2Val.warnings ? 'amber' : ''}">⚠ ${v2Val.warnings} Advisory Warning(s)</span>
              <span class="badge">${v2Val.empty_slots} Empty Slot(s)</span>
              <span class="badge">${unschedList.length} Unresolved Subject(s)</span>
            </div>
            <div class="card" style="padding:12px 14px;background:#f8fafc;border-color:#cbd5e1;margin-bottom:10px">
              <strong style="display:block;font-size:13px;margin-bottom:6px">What Will Change When Published:</strong>
              <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.55;color:#334155">
                <li>Version <b>${esc(v2Ver.name)}</b> becomes the active <b>PUBLISHED</b> school timetable across Staff, Teacher, Student, and Parent views.</li>
                <li>Editing is locked on this published snapshot; future edits can safely create a new draft revision without losing this release.</li>
                <li>All <b>${prot.locked}</b> locked periods and <b>${prot.manual}</b> manual entries are preserved in the published schedule.</li>
              </ul>
            </div>
          `,
          onOk: async () => {
            const ep = isAlreadyApproved
              ? `/api/erp/timetable/approvals/${v2Ver.id}/publish`
              : `/api/erp/timetable/approvals/${v2Ver.id}/approve-and-publish`;
            await api('POST', ep, { remarks: 'Published by Principal' });
            toast('Timetable version approved and officially published!', 'success');
            await refreshMeta();
            await pageTimetable(el);
          },
        });
      };
      const v2RevBtn = $('#tt-v2-revision', el);
      if (v2RevBtn && v2Ver) v2RevBtn.onclick = async () => {
        try {
          const r = await api('POST', `/api/erp/timetable/approvals/draft-revision`, { source_version_id: v2Ver.id, from_working: false });
          v2State.versionId = r.version.id;
          toast(`Created Revision: ${r.version.name}`, 'success');
          await refreshMeta();
          await pageTimetable(el);
        } catch (e) { toast(e.message, 'error'); }
      };

      const swAuto = $('#switch-to-auto', banner);
      if (swAuto) swAuto.onclick = () => requestV2ModeSwitch('auto');
      const swMan = $('#switch-to-manual', banner);
      if (swMan) swMan.onclick = () => requestV2ModeSwitch('manual');
      const mbMan = $('#mode-btn-manual', banner);
      if (mbMan) mbMan.onclick = () => { if (gmode !== 'manual') requestV2ModeSwitch('manual'); };
      const mbAuto = $('#mode-btn-auto', banner);
      if (mbAuto) mbAuto.onclick = () => { if (gmode !== 'auto') requestV2ModeSwitch('auto'); };
      const goSec = $('#go-sec-manual', banner);
      if (goSec) goSec.onclick = () => { saveTT({ mode: 'section' }); render(); };
      $$('[data-act]', banner).forEach(b => (b.onclick = e => handleAction(e.currentTarget)));
      const gTabs = $('#tt-gen-tabs', el);
      if (gTabs) gTabs.onclick = e => { const b = e.target.closest('button'); if (b) requestV2ModeSwitch(b.dataset.gmode); };
    }

    async function renderSection(sid, flash) {
        const g = await api('GET', `/api/timetable/section/${sid}`);
        const req = g.allocation.reduce((a, x) => a + x.ppw, 0), sch = g.cells.length;
        const distSlots = g.distinct_slots ?? sch, maxSlots = g.max_slots ?? 44;
        const slotLabel = req > maxSlots
          ? `${distSlots}/${maxSlots} slots (${sch}/${req} incl. Optional bands)`
          : `${sch}/${req} periods scheduled`;
        const P2 = state.meta.periods || [];
        const B_p = state.meta.break || {};
        const B2_p = state.meta.break2 || {};
        const D = state.meta.days || [];
        const cap = (D.length || 6) * (P2.length || 8);
        const isManualSec = editor && (state.tt.genMode || 'manual') === 'manual';

        let activeBrush = null;
        if (isManualSec) {
          if (state.tt.manualBrush === 'eraser') {
            activeBrush = { mode: 'eraser' };
          } else if (state.tt.manualBrush) {
            const found = g.allocation.find(a => a.assignment_id === +state.tt.manualBrush);
            if (found) activeBrush = found;
            else state.tt.manualBrush = null;
          }
        }

        const tMap = {};
        const teacherLoadMap = {};
        g.allocation.forEach(a => {
          if (!tMap[a.teacher_id]) {
            tMap[a.teacher_id] = {
              id: a.teacher_id,
              name: a.teacher,
              sec_scheduled: 0,
              sec_ppw: 0,
              total_classes: a.teacher_total_classes ?? a.scheduled,
              assigned_classes: a.teacher_assigned_classes ?? a.ppw,
              subjects: [],
            };
          }
          tMap[a.teacher_id].sec_scheduled += a.scheduled;
          tMap[a.teacher_id].sec_ppw += a.ppw;
          tMap[a.teacher_id].subjects.push(a.subject);
          const tot = tMap[a.teacher_id].total_classes;
          const asg = tMap[a.teacher_id].assigned_classes;
          teacherLoadMap[String(a.teacher_id)] = {
            total: tot,
            assigned: asg,
            overload: tot > asg || tot >= 34,
          };
        });
        const secTeachers = Object.values(tMap);
        const secOverlays = buildSlotOverlays(latestV2Ws, healthBridge, sid, g.section.label);
        const hlSubId = state.tt.highlightSub || '';
        const wbOpen = state.tt.wbOpen != null ? Boolean(state.tt.wbOpen) : (g.cells.length === 0);
        const isNarrow = window.innerWidth <= 640;
        const useDayList = isNarrow
          ? (state.tt.mobileListSm != null ? Boolean(state.tt.mobileListSm) : true)
          : Boolean(state.tt.mobileListLg);

        const workbenchHTML = isManualSec ? `
          <div class="manual-wb">
            <div class="manual-wb-head ${wbOpen ? '' : 'is-collapsed'}">
              <div>
                <div class="manual-wb-title">
                  ${ic('edit')}
                  <span>Manual Brush Palette</span>
                  <span class="badge indigo">${esc(slotLabel)}</span>
                  ${activeBrush && activeBrush.subject ? `<span class="badge green">🖌️ Painting: ${esc(activeBrush.subject)} (${esc(activeBrush.teacher)})</span>` : activeBrush?.mode === 'eraser' ? `<span class="badge red">🧹 Eraser Active</span>` : `<span class="badge">Popup / Keyboard (Arrows + Enter + M to Move/Swap)</span>`}
                </div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                ${activeBrush && activeBrush.assignment_id && activeBrush.scheduled < activeBrush.ppw ? `<button type="button" class="btn btn-primary btn-sm" id="wb-smart-place" title="Automatically place 1 conflict-free period for ${esc(activeBrush.subject)}">${ic('zap')} Place 1 ${esc(activeBrush.code)} Slot</button>` : ''}
                ${wbOpen ? `<button type="button" class="btn ${!activeBrush ? 'btn-primary' : 'btn-ghost'} btn-sm" data-wb-tool="popup">${ic('grid')} Popup Mode</button>
                <button type="button" class="btn ${activeBrush?.mode === 'eraser' ? 'btn-danger' : 'btn-ghost'} btn-sm" data-wb-tool="eraser">${ic('trash')} Eraser Brush</button>` : ''}
                <button type="button" class="btn btn-ghost btn-sm" id="toggle-manual-wb" aria-expanded="${wbOpen}">${wbOpen ? 'Hide Brushes' : `Show Brushes (${g.allocation.length})`}</button>
              </div>
            </div>
            <div class="wb-brushes${wbOpen ? '' : ' hidden'}">
              ${g.allocation.map(a => {
                const isAct = activeBrush && activeBrush.assignment_id === a.assignment_id;
                const isDone = a.scheduled >= a.ppw;
                const rem = Math.max(0, a.ppw - a.scheduled);
                return `
                  <div class="wb-brush ${isAct ? 'active' : ''} ${isDone ? 'wb-done' : ''}" draggable="true" data-brush-aid="${a.assignment_id}" style="--bc:${a.color}" title="Click to select as 1-Click Paint Brush, or drag onto any period cell">
                    <div class="wb-b-top">
                      <strong><span class="dot" style="background:${a.color};margin-right:5px"></span>${esc(a.subject)}</strong>
                      <span class="badge ${isDone ? 'green' : 'indigo'}" style="font-size:11px;padding:2px 7px">${a.scheduled}/${a.ppw}</span>
                    </div>
                    <div class="wb-b-teacher">${ic('user')} ${esc(a.teacher)}</div>
                    <div class="wb-b-meta">
                      <span>${isDone ? '✓ Quota complete' : `<b>${rem}</b> left to place`}</span>
                      <span>Actual Load: <b>${a.teacher_total_classes}</b>${a.teacher_combined_periods ? ` (+${a.teacher_combined_periods} comb)` : ''}</span>
                    </div>
                    <div class="progress ${isDone ? 'ok' : ''}" style="height:5px;margin-top:3px"><i style="width:${Math.min(100, (a.scheduled / a.ppw) * 100)}%"></i></div>
                  </div>
                `;
              }).join('') || `<div class="empty" style="padding:14px;grid-column:1/-1">No subjects assigned to this section yet. <button type="button" class="btn btn-primary btn-sm" data-sec-assign="${sid}" style="margin-left:8px">${ic('link')} Assign Teacher &amp; Subject to This Section</button></div>`}
            </div>
          </div>
        ` : '';

        body.innerHTML = `
          ${workbenchHTML}
          <div class="tt-layout">
          <div class="card"><div class="card-h"><h3>${ic('calendar')} ${esc(g.section.label)} <span class="badge">${esc(g.section.stream || '—')}</span> <span class="badge">${ic('pin')} ${esc(g.section.room || 'No room')}</span> ${g.section.class_teacher_name ? `<span class="badge amber">★ CT: ${esc(g.section.class_teacher_name)}</span>` : ''} <span class="badge indigo">${ic('clock')} ${esc(P2[0]?.start || '08:00')}–${esc(P2[P2.length - 1]?.end || '14:30')}</span></h3>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <label for="tt-sub-filter" style="font-size:12px;font-weight:700;color:#475569">Focus Subject:</label>
              <select id="tt-sub-filter" class="select" style="height:30px;font-size:12px;min-width:145px">
                <option value="">Show All Subjects</option>
                ${g.allocation.map(a => `<option value="${a.assignment_id}" ${String(a.assignment_id) === String(hlSubId) ? 'selected' : ''}>${esc(a.subject)} (${esc(a.teacher)})</option>`).join('')}
              </select>
              <button type="button" class="btn btn-ghost btn-sm" id="tt-mobile-view-toggle">${useDayList ? `${ic('grid')} Table Grid` : `${ic('list')} Day List`}</button>
              ${editor ? `<button type="button" class="btn btn-ghost btn-sm" data-sec-assign="${sid}">${ic('link')} Assign Subject &amp; Teacher</button>` : ''}
              <span class="badge ${distSlots >= maxSlots && maxSlots ? 'green' : 'amber'}">${esc(slotLabel)}</span>
            </div></div>
            <div class="tt-legend-bar" aria-label="Timetable Status Legend">
              <b style="color:#334155">Legend:</b>
              <span class="tt-pill tt-pill-ct">★ CT-P1</span>
              <span class="tt-pill tt-pill-comb">⊕ COMBINED</span>
              <span class="tt-pill tt-pill-opt">★ OPT</span>
              <span class="tt-pill tt-pill-prac">🔬 LAB</span>
              <span class="tt-pill tt-pill-gram">GRAM</span>
              <span class="tt-pill tt-pill-lock">🔒 LOCKED</span>
              <span class="tt-pill tt-pill-man">✎ MANUAL</span>
              <span class="tt-pill tt-pill-err">⚠ CLASH</span>
            </div>
            ${isManualSec ? `<div id="manual-conflict-banner" hidden style="margin:0 0 10px;padding:10px 12px;border-radius:10px;border:1px solid #fecaca;background:#fef2f2;color:#991b1b;font-size:13px;line-height:1.45"></div>` : ''}
            ${useDayList
              ? dayListHTML(g.cells, { editable: isManualSec, kind: 'section', locksBySlot: secOverlays.locksBySlot, conflictsBySlot: secOverlays.conflictsBySlot, classTeacherId: g.section.class_teacher_id })
              : gridHTML(g.cells, { editable: isManualSec, brush: activeBrush, busyMap: g.busy_map || {}, conflictsBySlot: secOverlays.conflictsBySlot, locksBySlot: secOverlays.locksBySlot, teacherLoadMap, classTeacherId: g.section.class_teacher_id, highlightSubject: hlSubId })}</div>
          <div style="display:flex;flex-direction:column;gap:16px">
            <div class="card"><div class="card-h"><h3>${ic('users')} Teacher Class Count <small class="muted" style="font-weight:500">(Live Calculation)</small></h3>${editor ? `<button type="button" class="btn btn-ghost btn-sm" data-sec-add-teacher="${sid}">${ic('plus')} Teacher</button>` : ''}</div>
              ${secTeachers.map(t => {
                const tOver = t.total_classes > t.assigned_classes || t.total_classes >= 34;
                const tOk = t.assigned_classes && t.total_classes >= t.assigned_classes && !tOver;
                const statusTxt = tOver ? '⚠ OVERLOAD' : (tOk ? '✓ COMPLETE' : '○ OPEN');
                const badgeCls = tOver ? 'red' : (tOk ? 'green' : 'indigo');
                const dailyArr = (g.teacher_daily && g.teacher_daily[String(t.id)]) || [];
                return `<div class="alloc-item" style="padding:8px 0;border-bottom:1px solid #f1f5f9">
                  <div class="alloc-top" style="justify-content:space-between">
                    <strong>${esc(t.name)}${g.section.class_teacher_id === t.id ? ' <span class="badge amber" style="font-size:10px;padding:1px 6px;margin-left:4px">★ Class Teacher</span>' : ''}</strong>
                    <span class="badge ${badgeCls}">${statusTxt} · ${t.total_classes}/${t.assigned_classes}</span>
                  </div>
                  <div class="alloc-teacher" style="display:flex;justify-content:space-between;margin-top:3px">
                    <span>In ${esc(g.section.label)}: <b>${t.sec_scheduled}/${t.sec_ppw}</b> classes</span>
                    <span>Free: <b>${Math.max(0, cap - t.total_classes)}</b></span>
                  </div>
                  ${dailyArr.length ? `<div style="display:flex;gap:3px;flex-wrap:wrap;margin:4px 0 0 18px">${D.map((dn, idx) => `<span class="badge" style="font-size:10px;padding:1px 5px">${dn.slice(0, 3)}: <b>${dailyArr[idx] || 0}</b></span>`).join('')}</div>` : ''}
                </div>`;
              }).join('') || `<div class="empty" style="padding:14px">No teachers assigned yet.</div>`}
            </div>
            <div class="card"><div class="card-h"><h3>${ic('chart')} Subject Period Allocation</h3>${editor ? `<button type="button" class="btn btn-ghost btn-sm" data-sec-assign="${sid}">${ic('plus')} Assign</button>` : ''}</div>
              ${g.allocation.map(a => {
                const ok = a.scheduled === a.ppw, over = a.scheduled > a.ppw;
                return `<div class="alloc-item"><div class="alloc-top"><span class="dot" style="background:${a.color}"></span>${esc(a.subject)}<small>${a.scheduled}/${a.ppw}</small></div>
                  <div class="alloc-teacher">${esc(a.teacher)} · <b>${a.teacher_total_classes ?? a.scheduled}/${a.teacher_assigned_classes ?? a.ppw}</b> classes/wk</div><div class="progress ${ok ? 'ok' : over ? 'over' : ''}"><i style="width:${Math.min(100, a.scheduled / a.ppw * 100)}%"></i></div></div>`;
              }).join('') || `<div class="empty" style="padding:20px">No subjects assigned. ${editor ? `<button type="button" class="btn btn-primary btn-sm" data-sec-assign="${sid}" style="margin-top:8px">${ic('link')} Assign Subject &amp; Teacher</button>` : ''}</div>`}
            </div>
          </div></div>`;
        const subFilterEl = $('#tt-sub-filter', body);
        if (subFilterEl) subFilterEl.onchange = () => { saveTT({ highlightSub: subFilterEl.value }); renderSection(sid); };
        const togWbBtn = $('#toggle-manual-wb', body);
        if (togWbBtn) togWbBtn.onclick = () => { saveTT({ wbOpen: !wbOpen }); renderSection(sid); };
        const togMobBtn = $('#tt-mobile-view-toggle', body);
        if (togMobBtn) togMobBtn.onclick = () => {
          if (window.innerWidth <= 640) saveTT({ mobileListSm: !useDayList });
          else saveTT({ mobileListLg: !useDayList });
          renderSection(sid);
        };
        $$('.tt-daylist-row.is-editable', body).forEach(rowEl => {
          const d = +rowEl.dataset.day, pNo = +rowEl.dataset.period;
          rowEl.onclick = () => openSlot(sid, d, pNo, renderSection);
          rowEl.onkeydown = e => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); rowEl.click(); }
          };
        });
        $$('[data-sec-assign]', body).forEach(b => (b.onclick = () => openQuickAddAssignment(() => pageTimetable(el), { section_id: sid, class_id: g.section.class_id })));
        $$('[data-sec-add-teacher]', body).forEach(b => (b.onclick = () => openQuickAddTeacher(() => pageTimetable(el), { section_id: sid, class_id: g.section.class_id })));
        if (flash) {
          const c = $(`.tt-c[data-day="${flash[0]}"][data-period="${flash[1]}"]`, body);
          c && c.classList.add('flash');
          const curSec2 = S.find(s => s.id === sid);
          renderTeacherCountsCard(tcSummary, sid, curSec2?.label);
        }

        if (isManualSec) {
        const conflictBanner = $('#manual-conflict-banner', body);
        const showConflictBanner = (title, items, isWarn = false) => {
          if (!conflictBanner) return;
          conflictBanner.hidden = false;
          conflictBanner.style.background = isWarn ? '#fffbeb' : '#fef2f2';
          conflictBanner.style.borderColor = isWarn ? '#fde68a' : '#fecaca';
          conflictBanner.style.color = isWarn ? '#92400e' : '#991b1b';
          conflictBanner.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
            <div><strong style="display:flex;align-items:center;gap:6px">${ic('alert')} ${esc(title)}</strong>
              <ul style="margin:6px 0 0 18px;padding:0">${items.map(it => `<li>${esc(it)}</li>`).join('')}</ul>
              <div style="margin-top:6px;font-size:12px;opacity:.9">Please select another teacher/subject or resolve the conflicting period before saving.</div>
            </div>
            <button type="button" class="btn btn-ghost btn-sm" id="dismiss-conflict-banner" style="padding:2px 8px">✕</button>
          </div>`;
          const dismiss = $('#dismiss-conflict-banner', conflictBanner);
          if (dismiss) dismiss.onclick = () => { conflictBanner.hidden = true; };
        };
        const hideConflictBanner = () => { if (conflictBanner) conflictBanner.hidden = true; };

        const assignDirect = async (day, period, aid, msg) => {
          try {
            hideConflictBanner();
            if (aid) {
              const check = await api('POST', '/api/timetable/validate-slot', { section_id: sid, day, period, assignment_id: aid });
              if (!check.valid && check.conflicts && check.conflicts.length) {
                showConflictBanner(
                  `Teacher Time Conflict Detected — Assignment Not Saved (${check.day_name}, Period ${check.period})`,
                  check.conflicts.map(c => c.message)
                );
                toast(check.conflicts[0].message, 'error', 5500);
                return;
              }
              if (check.warnings && check.warnings.length) {
                toast(check.warnings[0], 'warn', 4500);
              }
            }
            await api('PUT', '/api/timetable/slot', { section_id: sid, day, period, assignment_id: aid });
            toast(msg || (aid ? 'Period assigned & teacher class count updated.' : 'Period cleared.'), 'success', 2200);
            window.SmartOwl?.flashFeedback({ state: 'success', title: 'Timetable Updated', message: msg || (aid ? 'Period assigned.' : 'Period cleared.') });
            await renderSection(sid, [day, period]);
          } catch (ex) {
            showConflictBanner('Cannot Save Timetable Slot', [ex.message]);
            toast(ex.message, 'error', 5000);
          }
        };

        // Brush selection & drag start
        $$('[data-brush-aid]', body).forEach(card => {
          const aid = +card.dataset.brushAid;
          card.onclick = () => {
            state.tt.manualBrush = state.tt.manualBrush === aid ? null : aid;
            renderSection(sid);
          };
          card.ondragstart = e => {
            e.dataTransfer.setData('text/plain', JSON.stringify({ type: 'brush', aid }));
          };
        });

        $$('[data-wb-tool]', body).forEach(btn => {
          btn.onclick = () => {
            const tool = btn.dataset.wbTool;
            state.tt.manualBrush = tool === 'eraser' ? (state.tt.manualBrush === 'eraser' ? null : 'eraser') : null;
            renderSection(sid);
          };
        });

        // Smart place 1 slot for active brush
        const smartBtn = $('#wb-smart-place', body);
        if (smartBtn && activeBrush && activeBrush.assignment_id) {
          smartBtn.onclick = async () => {
            const cellMap = {};
            g.cells.forEach(c => { cellMap[`${c.day}-${c.period}`] = c; });
            const tBusy = (g.busy_map && g.busy_map[String(activeBrush.teacher_id)]) || {};
            // Prefer days where this subject is not yet scheduled
            const daySubCount = {};
            g.cells.forEach(c => {
              if (c.assignment_id === activeBrush.assignment_id) daySubCount[c.day] = (daySubCount[c.day] || 0) + 1;
            });
            let bestSlot = null;
            for (let d = 0; d < D.length; d++) {
              for (const p of P) {
                const k = `${d}-${p.no}`;
                if (cellMap[k] || tBusy[k]) continue;
                const score = (daySubCount[d] || 0) * 10 + p.no;
                if (!bestSlot || score < bestSlot.score) bestSlot = { d, p: p.no, score };
              }
            }
            if (!bestSlot) {
              toast(`No free conflict-free slot available for ${activeBrush.subject} (${activeBrush.teacher}).`, 'warn');
              return;
            }
            await assignDirect(bestSlot.d, bestSlot.p, activeBrush.assignment_id, `Placed ${esc(activeBrush.subject)} on ${esc(D[bestSlot.d])}, Period ${bestSlot.p}.`);
          };
        }

        // Quick 1-click delete buttons on occupied cells
        $$('[data-clear-cell]', body).forEach(delBtn => {
          delBtn.onclick = e => {
            e.stopPropagation();
            const [d, p] = delBtn.dataset.clearCell.split('-').map(Number);
            assignDirect(d, p, null, 'Period cleared.');
          };
        });

        // Cell click & Drag-and-Drop handlers
        $$('.tt-c.editable', body).forEach(c => {
          const day = +c.dataset.day, period = +c.dataset.period;
          const curAid = c.dataset.aid ? +c.dataset.aid : null;

          c.onclick = () => {
            if (activeBrush?.mode === 'eraser') {
              if (curAid) assignDirect(day, period, null, 'Period cleared.');
              return;
            }
            if (activeBrush && activeBrush.assignment_id) {
              if (curAid === activeBrush.assignment_id) {
                assignDirect(day, period, null, `Removed ${esc(activeBrush.subject)} from ${esc(D[day])}, Period ${period}.`);
              } else {
                assignDirect(day, period, activeBrush.assignment_id, `Assigned <b>${esc(activeBrush.subject)}</b> (${esc(activeBrush.teacher)}) to ${esc(D[day])}, Period ${period}.`);
              }
              return;
            }
            openSlot(sid, day, period, renderSection);
          };

          // 2D Keyboard Arrow-Key Grid Navigation + Enter/Space Assign + Delete/Backspace Clear
          c.onkeydown = e => {
            if (e.target !== c) return;
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              c.click();
              return;
            }
            if ((e.key === 'Delete' || e.key === 'Backspace') && curAid) {
              e.preventDefault();
              assignDirect(day, period, null, 'Period cleared.');
              return;
            }
            if ((e.key === 'm' || e.key === 'M') && curAid) {
              e.preventDefault();
              openMoveSwapModal(sid, day, period, renderSection);
              return;
            }
            const dirs = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] };
            const delta = dirs[e.key];
            if (!delta) return;
            e.preventDefault();
            let nd = day + delta[0];
            let np = period + delta[1];
            for (let step = 0; step < 8; step++) {
              const target = $(`.tt-c.editable[data-day="${nd}"][data-period="${np}"]`, body);
              if (target) {
                target.focus();
                break;
              }
              nd += delta[0];
              np += delta[1];
            }
          };

          c.ondragstart = e => {
            if (!curAid) { e.preventDefault(); return; }
            e.dataTransfer.setData('text/plain', JSON.stringify({ type: 'cell', aid: curAid, fromDay: day, fromPeriod: period }));
          };
          c.ondragover = e => {
            e.preventDefault();
            c.classList.add('drag-over');
          };
          c.ondragleave = () => c.classList.remove('drag-over');
          c.ondrop = async e => {
            e.preventDefault();
            c.classList.remove('drag-over');
            let payload;
            try { payload = JSON.parse(e.dataTransfer.getData('text/plain')); } catch { return; }
            if (!payload || !payload.aid) return;
            if (payload.type === 'cell' && (payload.fromDay !== day || payload.fromPeriod !== period)) {
              try {
                hideConflictBanner();
                const check = await api('POST', '/api/timetable/validate-slot', { section_id: sid, day, period, assignment_id: payload.aid });
                if (!check.valid && check.conflicts && check.conflicts.length) {
                  showConflictBanner(
                    `Teacher Time Conflict Detected — Move Cancelled (${check.day_name}, Period ${check.period})`,
                    check.conflicts.map(c => c.message)
                  );
                  toast(check.conflicts[0].message, 'error', 5500);
                  return;
                }
                await api('PUT', '/api/timetable/slot', { section_id: sid, day: payload.fromDay, period: payload.fromPeriod, assignment_id: null });
                await api('PUT', '/api/timetable/slot', { section_id: sid, day, period, assignment_id: payload.aid });
                toast(`Moved period to ${D[day]}, Period ${period}.`, 'success', 2200);
                window.SmartOwl?.flashFeedback({ state: 'success', title: 'Period Moved', message: `${D[day]}, Period ${period}` });
                await renderSection(sid, [day, period]);
              } catch (ex) {
                showConflictBanner('Cannot Move Timetable Slot', [ex.message]);
                toast(ex.message, 'error', 5000);
                await renderSection(sid);
              }
            } else if (payload.type === 'brush') {
              await assignDirect(day, period, payload.aid);
            }
          };
        });
      }
    }

    async function renderClass(cid) {
      const list = S.filter(s => s.class_id === cid);
      if (!list.length) {
        body.innerHTML = `<div class="card empty">${ic('info')}<p>This class has no sections yet.</p>${editor ? `<div style="margin-top:12px"><button class="btn btn-primary btn-sm" id="cls-empty-add-sec">${ic('plus')} Add Section to This Class</button></div>` : ''}</div>`;
        const b = $('#cls-empty-add-sec', body);
        if (b) b.onclick = () => openQuickAddSection(res => {
          if (res && res.id) saveTT({ mode: 'section', sectionId: res.id });
          pageTimetable(el);
        }, cid);
        return;
      }
      const grids = await Promise.all(list.map(s => api('GET', `/api/timetable/section/${s.id}`)));
      body.innerHTML = grids.map(g => `<div class="card class-block"><div class="card-h"><h3>${ic('grid')} ${esc(g.section.label)} <span class="badge">${esc(g.section.stream || '—')}</span></h3>
        <div style="display:flex;gap:6px"><button class="btn btn-ghost btn-sm" data-xs="${g.section.id}">${ic('download')} Excel</button><button class="btn btn-ghost btn-sm" data-pdf="${g.section.id}">${ic('download')} PDF</button></div></div>${gridHTML(g.cells)}</div>`).join('');
      $$('[data-xs]', body).forEach(b => (b.onclick = () => download(`/api/export/section/${b.dataset.xs}`, b)));
      $$('[data-pdf]', body).forEach(b => (b.onclick = () => download(`/api/export/pdf/section/${b.dataset.pdf}`, b)));
    }

    async function renderTeacher(tid) {
      const g = await api('GET', `/api/timetable/teacher/${tid}`);
      const subs = {}; g.cells.forEach(c => { subs[c.subject] = c.color; });
      const actualP = g.actual_weekly_periods ?? g.cells.length;
      const covP = g.section_coverage ?? g.cells.length;
      const combP = g.combined_periods ?? 0;
      const satMax = state.meta.saturday_periods || 4;
      const totalCap = 5 * (state.meta.periods?.length || 8) + satMax;
      const isNarrowT = window.innerWidth <= 640;
      const useDayList = isNarrowT
        ? (state.tt.mobileListSm != null ? Boolean(state.tt.mobileListSm) : true)
        : Boolean(state.tt.mobileListLg);
      const combTxt = combP > 0 ? ` · ${covP} coverage (+${combP} combined)` : '';
      body.innerHTML = `<div class="card"><div class="card-h"><h3>${ic('user')} ${esc(g.teacher.name)} <span class="badge">${esc(g.teacher.department || '—')}</span></h3>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <button type="button" class="btn btn-ghost btn-sm" id="tt-mobile-view-toggle">${useDayList ? `${ic('grid')} Table Grid` : `${ic('list')} Day List`}</button>
          <span class="badge indigo">${actualP} actual periods/wk${combTxt} · ${Math.max(0, totalCap - actualP)} free</span>
        </div></div>
        ${useDayList ? dayListHTML(g.cells, { kind: 'teacher' }) : gridHTML(g.cells, { kind: 'teacher' })}
        <div class="legend">${Object.entries(subs).map(([n, c]) => `<span class="chip" style="background:${c}1c;color:${c}"><span class="dot" style="background:${c}"></span>${esc(n)}</span>`).join('')}</div></div>`;
      const togMobBtn = $('#tt-mobile-view-toggle', body);
      if (togMobBtn) togMobBtn.onclick = () => {
        if (window.innerWidth <= 640) saveTT({ mobileListSm: !useDayList });
        else saveTT({ mobileListLg: !useDayList });
        renderTeacher(tid);
      };
    }

    const dayCache = {};
    let lastRenderedDay = null;

    async function renderDay(dayIdx) {
      const D = state.meta.days || [];
      const loadDay = async idx => {
        if (!dayCache[idx]) dayCache[idx] = await api('GET', `/api/timetable/day/${idx}`);
        return dayCache[idx];
      };

      // Mount smooth Day-Wise shell once to avoid full-page flash when switching days
      let stage = $('#day-stage', body);
      if (!stage) {
        body.innerHTML = `<div class="card">
          <div class="day-bar">
            <div>
              <h3 id="day-title" style="margin:0 0 2px;font-size:17px;font-weight:800;color:#1e1b4b"></h3>
              <small class="muted" id="day-sub"></small>
            </div>
            <div class="day-pills" id="day-quick-pills">
              ${D.map((dn, idx) => `<button type="button" class="day-pill" data-pick-day="${idx}">${esc(dn.slice(0, 3))}${idx === 5 ? ' ½' : ''}</button>`).join('')}
            </div>
            <div class="search" style="min-width:210px;max-width:260px">${ic('search')}<input id="day-hl-q" placeholder="Highlight teacher or subject…" aria-label="Highlight teacher or subject"></div>
          </div>
          <div class="day-stage" id="day-stage"></div>
        </div>`;
        stage = $('#day-stage', body);

        $$('[data-pick-day]', body).forEach(btn => {
          btn.onclick = () => {
            const nextIdx = +btn.dataset.pickDay;
            if (nextIdx === state.tt.dayIdx) return;
            saveTT({ dayIdx: nextIdx });
            if (sel) sel.value = String(nextIdx);
            const dn = D[nextIdx] || 'Day';
            const dx = $('[data-act="dxlsx"]', actions), dp = $('[data-act="dpdf"]', actions);
            if (dx) dx.innerHTML = `${ic('download')} ${esc(dn)} Excel (.xlsx)`;
            if (dp) dp.innerHTML = `${ic('download')} ${esc(dn)} PDF (.pdf)`;
            renderDay(nextIdx);
          };
        });

        const hlInput = $('#day-hl-q', body);
        if (hlInput) {
          hlInput.oninput = () => applyDayHighlight(hlInput.value);
        }
      }

      const applyDayHighlight = rawQ => {
        const term = String(rawQ || '').trim().toLowerCase();
        $$('.day-cell', stage).forEach(cell => {
          if (!term) {
            cell.classList.remove('dimmed', 'matched');
          } else {
            const hit = (cell.dataset.search || '').includes(term);
            cell.classList.toggle('matched', hit);
            cell.classList.toggle('dimmed', !hit);
          }
        });
      };

      const dir = lastRenderedDay === null ? '' : (dayIdx > lastRenderedDay ? 'slide-next' : 'slide-prev');
      lastRenderedDay = dayIdx;
      $$('[data-pick-day]', body).forEach(b => b.classList.toggle('active', +b.dataset.pickDay === dayIdx));

      const g = await loadDay(dayIdx);
      const P = (state.meta.periods || []).filter(p => p.no <= g.max_period);
      const brk = state.meta.break || {};
      const brk2 = state.meta.break2 || {};
      const breaksMap = {};
      if (brk && brk.after && brk.after < g.max_period) breaksMap[brk.after] = brk;
      if (brk2 && brk2.enabled && brk2.after && brk2.after < g.max_period && brk2.after !== brk?.after) breaksMap[brk2.after] = brk2;

      const startT = P[0]?.start || '09:20', endT = P[P.length - 1]?.end || '12:10';
      $('#day-title', body).innerHTML = `${ic('clock')} ${esc(g.day_name)} — Day-Wise Master Timetable ${g.is_saturday ? `<span class="badge amber">Half-Day · Ends ${esc(endT)}</span>` : `<span class="badge indigo">${esc(startT)} – ${esc(endT)}</span>`}`;
      $('#day-sub', body).textContent = `${g.sections.length} classes/sections · ${g.cells.length} periods scheduled on ${g.day_name} · Period 1 assigned to Class Teacher ★`;

      if (!g.sections.length) {
        stage.innerHTML = '<div class="empty">No sections found.</div>';
        return;
      }

      const cmap = {};
      g.cells.forEach(c => {
        const k = `${c.section_id}-${c.period}`;
        if (!cmap[k]) cmap[k] = [];
        cmap[k].push(c);
      });
      const nrows = g.sections.length;

      let thead = `<tr><th class="col-sec">Class &amp; Section<small>★ Class Teacher</small></th>`;
      P.forEach(p => {
        thead += `<th>Period ${p.no}<small>${esc(p.start)} – ${esc(p.end)}</small></th>`;
        const b = breaksMap[p.no];
        if (b) thead += `<th class="col-brk" title="${esc(b.label)} (${esc(b.start)} – ${esc(b.end)})">☕</th>`;
      });
      thead += '</tr>';

      let tbody = '';
      g.sections.forEach((s, si) => {
        tbody += `<tr><td class="col-sec"><strong>${esc(s.label)}</strong>${s.class_teacher_name ? `<small>★ ${esc(s.class_teacher_name)}</small>` : ''}</td>`;
        P.forEach(p => {
          const items = cmap[`${s.id}-${p.no}`] || [];
          const c = items[0];
          if (items.length > 1) {
            const searchTxt = (items.map(x => `${x.subject} ${x.code} ${x.teacher}`).join(' ') + ` ${s.label} optional simultaneous`).toLowerCase();
            const tip = items.map(x => `${x.subject} — ${x.teacher}`).join('\n');
            const listHtml = items.map(x => `<div style="font-size:10.5px;line-height:1.25"><b style="color:#4c1d95">${esc(x.subject)}</b> <span style="opacity:.78">(${esc(x.teacher.split(' ')[0])})</span></div>`).join('');
            tbody += `<td class="col-slot"><div class="day-cell" data-search="${esc(searchTxt)}" style="--c:#7c3aed;--bg-c:#7c3aed18" title="Simultaneous Optional Subjects:\n${esc(tip)}">
              <div class="dc-top"><span class="dc-sub" style="color:#6d28d9">★ ALL OPTIONALS (${items.length})</span></div>
              ${listHtml}
            </div></td>`;
          } else if (c) {
            const isCtP1 = p.no === 1 && s.class_teacher_id && c.teacher_id === s.class_teacher_id;
            const searchTxt = `${c.subject} ${c.code} ${c.teacher} ${s.label}`.toLowerCase();
            tbody += `<td class="col-slot"><div class="day-cell ${isCtP1 ? 'is-ct' : ''}" data-search="${esc(searchTxt)}" style="--c:${c.color};--bg-c:${c.color}18" title="${esc(c.subject)} — ${esc(c.teacher)}">
              <div class="dc-top"><span class="dc-sub">${esc(c.subject)}</span>${isCtP1 ? '<span class="ct-pill" title="Class Teacher Period 1">★ CT</span>' : ''}</div>
              <span class="dc-tch">${esc(c.teacher)}</span>
            </div></td>`;
          } else {
            tbody += `<td class="col-slot"><div class="day-cell" style="--c:#cbd5e1;--bg-c:#f8fafc;align-items:center;color:#94a3b8;font-size:11.5px">Free</div></td>`;
          }
          const b = breaksMap[p.no];
          if (b && si === 0) {
            tbody += `<td class="col-brk" rowspan="${nrows}" title="${esc(b.label)} · ${esc(b.start)} – ${esc(b.end)}">${esc(b.label.toUpperCase())}</td>`;
          }
        });
        tbody += '</tr>';
      });

      stage.innerHTML = `<div class="day-routine-wrap ${dir}"><table class="day-tbl"><thead>${thead}</thead><tbody>${tbody}</tbody></table></div>`;
      const curQ = $('#day-hl-q', body)?.value || '';
      if (curQ) applyDayHighlight(curQ);
    }

    async function openGenerateWithTeacherCounts(targetId, scopeLabel) {
      const qs = targetId !== 'all' ? `?section_id=${targetId}` : '';
      const pre = await api('GET', `/api/timetable/teacher-counts${qs}`);
      const totalAssigned = pre.teachers.reduce((a, t) => a + t.assigned_classes, 0);
      modal({
        title: `Generate Timetable & Calculate Teacher Classes (${scopeLabel})`,
        icon: 'wand',
        size: 'lg',
        submitText: 'Generate & Calculate Teacher Classes',
        body: `
          <div class="card" style="padding:12px 16px;margin-bottom:14px;background:linear-gradient(90deg,#eef2ff,#f5f3ff);border-color:#c7d2fe">
            <div style="font-weight:800;color:#3730a3;font-size:14px;margin-bottom:4px">
              ${ic('wand')} Automatic Conflict-Free Timetable Generation + Pre-Save Validation
            </div>
            <p style="margin:0 0 6px;font-size:13px;color:#334155">
              Generating for <b>${esc(scopeLabel)}</b> (${totalAssigned} total assigned weekly classes across ${pre.teachers.length} teachers).
            </p>
            <ul style="margin:0;padding-left:18px;font-size:12px;color:#334155;line-height:1.5">
              <li><b>Zero Teacher Conflicts:</b> Enforced across both <b>Secondary (VI–X)</b> and <b>Higher Secondary (XI–XII)</b>.</li>
              <li><b>Period 4+ Rule:</b> <b>Optional Subjects, Hindi, and Grammar</b> are scheduled from <b>Period 4 onward</b> (never in P1–P3).</li>
              <li><b>Pre-Save Validation:</b> Automatically verifies all constraints before finalizing and saving.</li>
            </ul>
          </div>
          ${teacherCountsTableHTML(pre.teachers, pre.days, targetId !== 'all', scopeLabel)}
        `,
        onSubmit: async () => {
          const r = await api('POST', '/api/timetable/generate', { section_id: targetId });
          genToast(r);
          await render();
          setTimeout(() => showTeacherClassCountsModal(r, targetId !== 'all' ? targetId : null, scopeLabel), 220);
        },
      });
    }

    async function runAutoGenerateAll(triggerBtn) {
      const origHtml = triggerBtn ? triggerBtn.innerHTML : null;
      if (triggerBtn) {
        triggerBtn.disabled = true;
        triggerBtn.innerHTML = `${ic('wand')} Generating Fresh Timetable…`;
      }
      try {
        window.SmartOwl?.flashFeedback({ state: 'thinking', title: 'Smart Owl Generating…', message: 'Building conflict-free timetable…', durationMs: 0 });
        const r = await api('POST', '/api/timetable/generate', { section_id: 'all' });
        Object.keys(dayCache).forEach(k => delete dayCache[k]);
        window.SmartOwl?.flashFeedback({ state: r.valid ? 'success' : 'error', title: r.valid ? 'Timetable Generated' : 'Conflicts Detected', message: r.valid ? 'Schedule verified and saved.' : 'Check validation notices.' });
        genToast(r);
        await render();
        setTimeout(() => showTeacherClassCountsModal(r, null, r.scope, () => runAutoGenerateAll()), 180);
      } catch (ex) {
        window.SmartOwl?.flashFeedback({ state: 'error', title: 'Generation Blocked', message: ex.message || 'Auto-generation failed.' });
        toast(ex.message || 'Auto-generation failed.', 'error', 5500);
      } finally {
        if (triggerBtn && origHtml !== null) {
          triggerBtn.disabled = false;
          triggerBtn.innerHTML = origHtml;
        }
      }
    }

    async function handleAction(b) {
      const act = b.dataset.act;
      const lbl = b.textContent.trim();
      if (act === 'xlsx') return openExportGovernanceModal(`/api/export/section/${state.tt.sectionId}`, lbl, b);
      if (act === 'pdf') return openExportGovernanceModal(`/api/export/pdf/section/${state.tt.sectionId}`, lbl, b);
      if (act === 'txlsx') return openExportGovernanceModal(`/api/export/teacher/${state.tt.teacherId}`, lbl, b);
      if (act === 'tpdf') return openExportGovernanceModal(`/api/export/pdf/teacher/${state.tt.teacherId}`, lbl, b);
      if (act === 'dxlsx') return openExportGovernanceModal(`/api/export/day/${state.tt.dayIdx ?? 0}`, lbl, b);
      if (act === 'dpdf') return openExportGovernanceModal(`/api/export/pdf/day/${state.tt.dayIdx ?? 0}`, lbl, b);
      if (act === 'dall-xlsx') return openExportGovernanceModal('/api/export/day/all', lbl, b);
      if (act === 'dall-pdf') return openExportGovernanceModal('/api/export/pdf/day/all', lbl, b);
      if (act === 'master') return openExportGovernanceModal('/api/export/all', lbl, b);
      if (act === 'master-pdf') return openExportGovernanceModal('/api/export/pdf/all', lbl, b);
      if (act === 'gen' || act === 'genall') {
        if ((state.tt.genMode || 'manual') === 'manual') {
          toast('Auto-Generation is disabled while Manual Timetable Generation Mode is selected. Switch to the "Automatic Generation" tab to auto-generate.', 'warn');
          return;
        }
        await runAutoGenerateAll(b);
      }
      if (act === 'clear') {
        await openCleanDatabaseModal(() => render());
      }
    }

    $('#tt-tabs', el).onclick = e => { const b = e.target.closest('button'); if (b) { saveTT({ mode: b.dataset.mode }); render(); } };
    actions.onclick = e => {
      const b = e.target.closest('[data-act]');
      if (b) handleAction(b);
    };
    await render();
  }
  function genToast(r) {
    const v = r.validation;
    const varTxt = r.variation_pct != null ? ` · ${r.variation_pct}% slots refreshed` : '';
    const vBadge = v && v.valid ? ' · 0 conflicts' : '';
    if (r.unplaced) toast(`Placed ${r.placed} periods across all classes${varTxt}. ${r.unplaced} could not be placed without conflicts.`, 'warn', 6000);
    else { toast(`Generated a brand-new timetable for all classes (${r.placed} periods${varTxt}${vBadge}). ✨`, 'success', 5000); }
  }

  async function openSlot(sid, day, period, reload) {
    let data;
    try { data = await api('GET', `/api/timetable/slot-options?section_id=${sid}&day=${day}&period=${period}`); }
    catch (e) { return toast(e.message, 'error'); }
    const p = state.meta.periods.find(x => x.no === period) || { start: '', end: '' };
    const dayName = state.meta.days[day] || '';
    const opts = data.options || [];
    if (!opts.length) {
      return modal({
        title: 'Assign Period',
        icon: 'calendar',
        body: '<div class="empty">No subjects are assigned to this section yet. Please assign subjects &amp; teachers first.</div>',
      });
    }

    const curOpt = opts.find(o => o.current) || null;
    const groupedOrder = { Core: 0, Grammar: 1, Optional: 2, Elective: 2 };
    const sortedOpts = [...opts].sort((a, b) => (groupedOrder[a.subject_type] ?? 3) - (groupedOrder[b.subject_type] ?? 3) || a.subject.localeCompare(b.subject));

    const body = `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;margin-bottom:14px">
        <div style="font-size:13px;color:#1e293b">
          ${ic('clock')} <b>${esc(data.section_label || '')}</b> · <b>${esc(dayName)}</b> · <b>Period ${period}</b>
          <span class="muted">(${esc(p.start)} – ${esc(p.end)})</span>
        </div>
        ${curOpt ? `<span class="badge green" style="font-size:11.5px">Current: ${esc(curOpt.subject)} (${esc(curOpt.teacher)})</span>` : '<span class="badge" style="font-size:11.5px">Currently Free</span>'}
      </div>

      <div style="display:flex;flex-direction:column;gap:14px">
        <div class="field" style="margin:0">
          <label for="slot-subject-select" style="font-weight:700;font-size:13px;color:#0f172a;display:flex;align-items:center;gap:6px">
            <span class="badge indigo" style="font-size:10.5px;padding:1px 7px">Step 1</span> Select Subject
          </label>
          <select id="slot-subject-select" style="margin-top:6px;width:100%;padding:10px 12px;border-radius:10px;border:1.5px solid #cbd5e1;font-size:13.5px;background:#fff;transition:border-color .18s ease">
            <option value="">— Choose a subject for ${esc(data.section_label || 'this class')} —</option>
            ${sortedOpts.map(o => {
              const cat = o.subject_type || 'Core';
              const tag = o.current ? ' ✓ Current' : (o.busy ? ' ⚠ Primary teacher busy' : '');
              return `<option value="${o.subject_id}" ${curOpt && curOpt.subject_id === o.subject_id ? 'selected' : ''}>${esc(o.subject)} (${esc(cat)}) · ${o.scheduled}/${o.ppw} scheduled${tag}</option>`;
            }).join('')}
          </select>
        </div>

        <div class="field" style="margin:0">
          <label for="slot-teacher-select" style="font-weight:700;font-size:13px;color:#0f172a;display:flex;align-items:center;gap:6px">
            <span class="badge indigo" style="font-size:10.5px;padding:1px 7px">Step 2</span> Select Assigned Teacher
            <small id="slot-teacher-count" class="muted" style="font-weight:500;margin-left:auto"></small>
          </label>
          <select id="slot-teacher-select" disabled style="margin-top:6px;width:100%;padding:10px 12px;border-radius:10px;border:1.5px solid #cbd5e1;font-size:13.5px;background:#f8fafc;transition:all .18s ease">
            <option value="">Select a subject first…</option>
          </select>
          <small class="muted" style="display:block;margin-top:4px;font-size:11.5px">Only teachers assigned to the selected subject appear here.</small>
        </div>

        <div id="slot-live-card" hidden style="padding:11px 13px;border-radius:10px;border:1px solid #e2e8f0;background:#f8fafc;font-size:12.5px;line-height:1.45"></div>
        <div id="slot-conflict-alert" hidden style="padding:11px 13px;border-radius:10px;border:1.5px solid #fca5a5;background:#fef2f2;color:#991b1b;font-size:13px;line-height:1.45"></div>
        <div id="slot-policy-warn" hidden style="padding:10px 12px;border-radius:10px;border:1px solid #fde68a;background:#fffbeb;color:#92400e;font-size:12.5px;line-height:1.4"></div>
      </div>

      <div style="display:flex;gap:8px;justify-content:flex-end;align-items:center;margin-top:18px;padding-top:14px;border-top:1px solid #e2e8f0;flex-wrap:wrap">
        ${data.current ? `<button type="button" class="btn btn-danger" id="slot-clear">${ic('trash')} Make Period Free</button><button type="button" class="btn btn-ghost" id="slot-move-btn" style="margin-right:auto">⇄ Move / Swap</button>` : ''}
        <button type="button" class="btn btn-ghost" id="slot-cancel">Cancel</button>
        <button type="button" class="btn btn-primary" id="slot-save-btn" disabled>${ic('check')} Assign Period</button>
      </div>`;

    modal({
      title: 'Manual Period Assignment (Subject → Teacher)',
      icon: 'calendar',
      body,
      onOpen: (form, close) => {
        const subSel = $('#slot-subject-select', form);
        const tchSel = $('#slot-teacher-select', form);
        const tchCnt = $('#slot-teacher-count', form);
        const liveCard = $('#slot-live-card', form);
        const alertBox = $('#slot-conflict-alert', form);
        const warnBox = $('#slot-policy-warn', form);
        const saveBtn = $('#slot-save-btn', form);
        const cancelBtn = $('#slot-cancel', form);
        const clrBtn = $('#slot-clear', form);
        const moveBtn = $('#slot-move-btn', form);

        const optBySubId = {};
        opts.forEach(o => { optBySubId[String(o.subject_id)] = o; });
        let lastValid = false;
        let validationSeq = 0;

        const resetFeedback = () => {
          alertBox.hidden = true;
          warnBox.hidden = true;
          liveCard.hidden = true;
          lastValid = false;
          saveBtn.disabled = true;
        };

        const runRealTimeValidation = async () => {
          const seq = ++validationSeq;
          const subId = subSel.value;
          const tid = tchSel.value;
          alertBox.hidden = true;
          warnBox.hidden = true;
          if (!subId || !tid) {
            liveCard.hidden = true;
            lastValid = false;
            saveBtn.disabled = true;
            return;
          }
          const o = optBySubId[subId];
          const tObj = (o?.teachers || []).find(t => String(t.teacher_id) === String(tid));
          if (o && tObj) {
            liveCard.hidden = false;
            liveCard.style.background = '#f8fafc';
            liveCard.style.borderColor = '#e2e8f0';
            liveCard.innerHTML = `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                <div>
                  <span class="dot" style="background:${o.color};display:inline-block;margin-right:6px"></span>
                  <b>${esc(o.subject)}</b> <span class="badge ${o.subject_type === 'Grammar' ? 'green' : o.subject_type === 'Optional' ? 'amber' : 'indigo'}" style="font-size:10.5px">${esc(o.subject_type || 'Core')}</span>
                  · <b>${esc(tObj.teacher)}</b>
                </div>
                <span class="badge indigo" style="font-size:11px">Load: ${tObj.teacher_total_classes}/${tObj.teacher_assigned_classes} wk · ${tObj.teacher_day_classes || 0} on ${esc(dayName.slice(0, 3))}</span>
              </div>
              <div id="slot-live-status" style="margin-top:6px;font-size:12px;color:#475569">Checking real-time teacher conflicts…</div>`;
          }
          saveBtn.disabled = true;

          try {
            const check = await api('POST', '/api/timetable/validate-slot', {
              section_id: sid,
              day,
              period,
              subject_id: +subId,
              teacher_id: +tid,
            });
            if (seq !== validationSeq) return; // stale response
            const stEl = $('#slot-live-status', liveCard);
            if (!check.valid && check.conflicts && check.conflicts.length) {
              lastValid = false;
              saveBtn.disabled = true;
              if (stEl) stEl.innerHTML = `<span style="color:#b91c1c;font-weight:700">${ic('alert')} Conflict detected — assignment blocked</span>`;
              liveCard.style.background = '#fef2f2';
              liveCard.style.borderColor = '#fca5a5';
              alertBox.hidden = false;
              alertBox.innerHTML = `
                <strong style="display:flex;align-items:center;gap:6px">${ic('alert')} Teacher Time Conflict Detected (${esc(check.day_name)}, Period ${check.period})</strong>
                <ul style="margin:6px 0 0 18px;padding:0">${check.conflicts.map(c => `<li>${esc(c.message)}</li>`).join('')}</ul>
                <div style="margin-top:6px;font-size:12px">Please select a different available teacher for this subject or choose another subject before saving.</div>`;
            } else {
              lastValid = true;
              saveBtn.disabled = false;
              if (stEl) stEl.innerHTML = `<span style="color:#047857;font-weight:700">${ic('check')} Available &amp; conflict-free across Secondary and Higher Secondary — ready to save</span>`;
              liveCard.style.background = '#ecfdf5';
              liveCard.style.borderColor = '#a7f3d0';
            }
            if (check.warnings && check.warnings.length) {
              warnBox.hidden = false;
              warnBox.innerHTML = `<strong style="display:flex;align-items:center;gap:6px">${ic('info')} Scheduling Rule Notice</strong>
                <ul style="margin:4px 0 0 18px;padding:0">${check.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>`;
            }
          } catch (ex) {
            if (seq !== validationSeq) return;
            lastValid = false;
            saveBtn.disabled = true;
            alertBox.hidden = false;
            alertBox.innerHTML = `<strong>${ic('alert')} Validation Error</strong><div style="margin-top:4px">${esc(ex.message)}</div>`;
          }
        };

        const populateTeachers = (subId, preferredTid) => {
          resetFeedback();
          const o = optBySubId[String(subId)];
          if (!o) {
            tchSel.disabled = true;
            tchSel.style.background = '#f8fafc';
            tchSel.innerHTML = '<option value="">Select a subject first…</option>';
            if (tchCnt) tchCnt.textContent = '';
            return;
          }
          const tList = o.teachers || [];
          tchSel.disabled = false;
          tchSel.style.background = '#fff';
          tchSel.style.borderColor = '#6366f1';
          setTimeout(() => { tchSel.style.borderColor = '#cbd5e1'; }, 380);
          if (tchCnt) tchCnt.textContent = `${tList.length} assigned teacher${tList.length === 1 ? '' : 's'}`;
          const chosenTid = preferredTid && tList.some(t => String(t.teacher_id) === String(preferredTid))
            ? String(preferredTid)
            : (tList[0] ? String(tList[0].teacher_id) : '');
          tchSel.innerHTML = tList.map(t => {
            const roleTag = t.is_primary ? ' ★ Section Teacher' : '';
            const statusTag = t.busy ? ' — ⚠ CONFLICT (Busy)' : ' — ✓ Available';
            return `<option value="${t.teacher_id}" ${String(t.teacher_id) === chosenTid ? 'selected' : ''}>${esc(t.teacher)}${roleTag}${statusTag}</option>`;
          }).join('') || '<option value="">No teachers assigned to this subject</option>';
          if (chosenTid) runRealTimeValidation();
        };

        subSel.onchange = () => populateTeachers(subSel.value, null);
        tchSel.onchange = () => runRealTimeValidation();
        if (cancelBtn) cancelBtn.onclick = () => close();

        saveBtn.onclick = async () => {
          if (!lastValid || !subSel.value || !tchSel.value) return;
          saveBtn.disabled = true;
          try {
            await api('PUT', '/api/timetable/slot', {
              section_id: sid,
              day,
              period,
              subject_id: +subSel.value,
              teacher_id: +tchSel.value,
            });
            close();
            toast('Period assigned & validated conflict-free.', 'success');
            reload(sid, [day, period]);
          } catch (ex) {
            alertBox.hidden = false;
            alertBox.innerHTML = `<strong>${ic('alert')} Cannot Save Assignment</strong><div style="margin-top:4px">${esc(ex.message)}</div>`;
            saveBtn.disabled = true;
          }
        };

        if (clrBtn) {
          clrBtn.onclick = async () => {
            try {
              await api('PUT', '/api/timetable/slot', { section_id: sid, day, period, assignment_id: null });
              close();
              toast('Period cleared & teacher class count updated.', 'success');
              reload(sid, [day, period]);
            } catch (ex) {
              alertBox.hidden = false;
              alertBox.innerHTML = `<strong>${ic('alert')} Error</strong><div style="margin-top:4px">${esc(ex.message)}</div>`;
            }
          };
        }

        if (moveBtn && data.current) {
          moveBtn.onclick = () => {
            close();
            setTimeout(() => openMoveSwapModal(sid, day, period, reload), 210);
          };
        }

        // Pre-populate Teacher dropdown if slot already has a current subject
        if (curOpt) {
          populateTeachers(curOpt.subject_id, data.current_teacher_id || curOpt.teacher_id);
        }
      },
    });
  }

  async function openMoveSwapModal(sid, fromDay, fromPeriod, reload) {
    let secData;
    try {
      secData = await api('GET', `/api/timetable/section/${sid}`);
    } catch (e) {
      return toast(e.message, 'error');
    }
    const D = state.meta.days || ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    const P = state.meta.periods || [];
    const satMax = state.meta.saturday_periods || 4;
    const cellMap = {};
    (secData.cells || []).forEach(c => { cellMap[`${c.day}-${c.period}`] = c; });
    const srcCell = cellMap[`${fromDay}-${fromPeriod}`];
    if (!srcCell) {
      toast('Only occupied periods can be moved or swapped.', 'info');
      return;
    }

    const targets = [];
    D.forEach((dName, di) => {
      P.forEach(p => {
        if (di === 5 && p.no > satMax) return;
        if (di === fromDay && p.no === fromPeriod) return;
        const dest = cellMap[`${di}-${p.no}`] || null;
        targets.push({
          key: `${di}-${p.no}`,
          day: di,
          period: p.no,
          dest,
          label: `${dName} · P${p.no} — ${dest ? `Swap with ${dest.subject} (${dest.teacher})` : 'Empty (Move)'}`,
        });
      });
    });

    modal({
      title: `Move or Swap Period (${secData.section.label})`,
      icon: 'refresh',
      size: 'sm',
      body: `
        <div style="display:grid;gap:12px">
          <div class="card" style="padding:10px 12px;background:#f8fafc">
            <div class="muted" style="font-size:11.5px">Source Period (${esc(D[fromDay])} · Period ${fromPeriod})</div>
            <strong>${esc(srcCell.subject)}</strong> <span class="muted">(${esc(srcCell.teacher)})</span>
          </div>
          <div class="fg full">
            <label for="ms-target">Destination Period <span class="req">*</span></label>
            <select id="ms-target" style="width:100%">
              <option value="">Choose destination day &amp; period…</option>
              ${targets.map(t => `<option value="${t.key}">${esc(t.label)}</option>`).join('')}
            </select>
          </div>
          <div id="ms-status" class="muted" style="font-size:12.5px">Select a destination to run conflict validation.</div>
          <div style="display:flex;gap:8px;justify-content:flex-end;border-top:1px solid #e2e8f0;padding-top:12px">
            <button type="button" class="btn btn-ghost" data-close>Cancel</button>
            <button type="button" class="btn btn-primary" id="ms-confirm" disabled>Confirm Move / Swap</button>
          </div>
        </div>
      `,
      onOpen: (form, close) => {
        const sel = $('#ms-target', form);
        const stEl = $('#ms-status', form);
        const btn = $('#ms-confirm', form);
        let chosen = null;

        sel.onchange = async () => {
          btn.disabled = true;
          chosen = targets.find(t => t.key === sel.value) || null;
          if (!chosen) {
            stEl.innerHTML = 'Select a destination to run conflict validation.';
            return;
          }
          stEl.innerHTML = 'Validating destination conflicts…';
          try {
            const c1 = await api('POST', '/api/timetable/validate-slot', {
              section_id: sid, day: chosen.day, period: chosen.period, assignment_id: srcCell.assignment_id,
            });
            const errs = [...(c1.conflicts || [])];
            if (chosen.dest && chosen.dest.assignment_id) {
              const c2 = await api('POST', '/api/timetable/validate-slot', {
                section_id: sid, day: fromDay, period: fromPeriod, assignment_id: chosen.dest.assignment_id,
              });
              errs.push(...(c2.conflicts || []));
            }
            if (errs.length) {
              stEl.innerHTML = `<div class="modal-err show">${esc(errs[0].message)}</div>`;
              return;
            }
            const warns = c1.warnings || [];
            btn.disabled = false;
            btn.textContent = chosen.dest ? 'Confirm Swap' : 'Confirm Move';
            stEl.innerHTML = `<span class="badge green">✓ Conflict-free ${chosen.dest ? 'swap' : 'move'} ready</span>${warns.length ? `<div class="muted" style="margin-top:4px;font-size:12px">Notice: ${esc(warns[0])}</div>` : ''}`;
          } catch (ex) {
            stEl.innerHTML = `<div class="modal-err show">${esc(ex.message)}</div>`;
          }
        };

        btn.onclick = async () => {
          if (!chosen) return;
          btn.disabled = true;
          try {
            if (chosen.dest) {
              await api('PUT', '/api/timetable/slot', { section_id: sid, day: chosen.day, period: chosen.period, assignment_id: srcCell.assignment_id });
              await api('PUT', '/api/timetable/slot', { section_id: sid, day: fromDay, period: fromPeriod, assignment_id: chosen.dest.assignment_id });
            } else {
              await api('PUT', '/api/timetable/slot', { section_id: sid, day: fromDay, period: fromPeriod, assignment_id: null });
              await api('PUT', '/api/timetable/slot', { section_id: sid, day: chosen.day, period: chosen.period, assignment_id: srcCell.assignment_id });
            }
            close();
            toast(chosen.dest ? `Swapped periods cleanly (${D[fromDay]} P${fromPeriod} ⇄ ${D[chosen.day]} P${chosen.period}).` : `Moved ${srcCell.subject} to ${D[chosen.day]} P${chosen.period}.`, 'success');
            if (reload) reload(sid, [chosen.day, chosen.period]);
          } catch (ex) {
            stEl.innerHTML = `<div class="modal-err show">${esc(ex.message)}</div>`;
            btn.disabled = false;
          }
        };
      },
    });
  }

  /* ------------------------------------------------------------------ CRUD PAGES */
  const opt = (url, label) => async () => (await api('GET', url)).items.map(x => ({ value: x.id, label: label(x) }));
  const CRUD = {
    teachers: {
      singular: 'Teacher', icon: 'users', write: TT_EDITORS,
      columns: [
        { label: 'Teacher', render: t => `<div class="cell-main"><div class="mini-avatar" style="background:${colorFor(t.name)}">${initials(t.name)}</div><div><strong>${esc(t.name)}</strong><small>${esc(t.email || t.phone || '—')}</small></div></div>` },
        { label: 'Class Teacher Of', render: t => t.class_teacher_sections ? `<span class="badge amber">★ ${esc(t.class_teacher_sections)}</span>` : '<span class="muted">Subject Teacher</span>' },
        { label: 'Department', cls: 'hide-sm', render: t => esc(t.department || '—') },
        { label: 'Subjects', cls: 'hide-sm', render: t => (t.subjects || '').split(',').filter(Boolean).map(s => `<span class="badge">${esc(s)}</span>`).join(' ') || '<span class="muted">—</span>' },
        { label: 'Load', render: t => {
          const actual = t.actual_weekly_periods ?? t.scheduled ?? 0;
          const cov = t.section_coverage ?? actual;
          const comb = t.combined_periods ?? 0;
          const tip = t.explanation || `Actual: ${actual} | Coverage: ${cov}`;
          return `<span class="badge ${t.load && cov >= t.load ? 'green' : t.load ? 'amber' : ''}" title="${esc(tip)}">${actual}/${t.load}</span>${comb > 0 ? ` <span class="badge indigo" title="${esc(tip)}">+${comb} comb</span>` : ''}`;
        } },
        { label: 'Login', cls: 'hide-sm', render: t => t.username ? `<span class="badge indigo">${esc(t.username)}</span>` : '<span class="muted">No login</span>' },
      ],
      fields: [
        { key: 'name', label: 'Full name', required: true, full: true, placeholder: 'e.g. Anita Sharma' },
        { key: 'email', label: 'Email', type: 'email', placeholder: 'name@school.edu' },
        { key: 'phone', label: 'Phone', placeholder: '98300 00000' },
        { key: 'department', label: 'Department', full: true, list: ['Languages', 'Science', 'Mathematics', 'Computer Science', 'Commerce', 'Humanities', 'Sports'] },
        { section: 'Teacher login (optional)' },
        { key: 'username', label: 'Username', hint: 'Used by the teacher to sign in' },
        { key: 'password', label: 'Password', type: 'password', noFill: true, hint: it => it?.username ? 'Leave blank to keep current password (6+ chars: letters + numbers + special char)' : '6+ chars with letters, numbers & special char (e.g. School@2026)' },
      ],
      search: t => [t.name, t.email, t.department, t.subjects, t.username],
      del: t => `Delete <b>${esc(t.name)}</b>? Their subject assignments, timetable periods and login account will also be removed.`,
    },
    classes: {
      singular: 'Class', icon: 'layers', write: TT_EDITORS,
      columns: [
        { label: 'Class', render: c => `<div class="cell-main"><div class="mini-avatar" style="background:${colorFor(c.name)}">${esc(c.name.replace(/^Class\s*/i, '').slice(0, 4))}</div><strong>${esc(c.name)}</strong></div>` },
        { label: 'Wing', render: c => `<span class="badge ${c.wing === 'hs' ? 'amber' : 'green'}">${c.wing === 'hs' ? 'HS (XI–XII)' : 'Secondary (VI–X)'}</span>` },
        { label: 'Starting & End Time', render: c => `<span class="badge indigo">${ic('clock')} ${esc(c.start_time || state.meta?.periods?.[0]?.start || '08:00')} – ${esc(c.end_time || state.meta?.periods?.[state.meta.periods.length - 1]?.end || '14:30')}</span>` },
        { label: 'Recess Time', render: c => `<span class="badge amber">☕ ${esc(c.recess_time || `${state.meta?.break?.start || '11:00'} - ${state.meta?.break?.end || '11:30'}`)}</span>` },
        { label: 'Description', cls: 'hide-sm', render: c => esc(c.description || '—') },
        { label: 'Sections', render: c => `<span class="badge indigo">${c.section_count}</span>` },
      ],
      fields: [
        { key: 'name', label: 'Class name', required: true, full: true, placeholder: 'e.g. Class IX or Class XI' },
        { key: 'wing', label: 'Academic Wing', type: 'select', required: true, default: 'secondary', options: async () => {
          const uw = state.user?.wing;
          if (uw === 'secondary') return [{ value: 'secondary', label: 'Secondary Section (Class VI – X)' }];
          if (uw === 'hs') return [{ value: 'hs', label: 'Higher Secondary Section (Class XI – XII)' }];
          return [{ value: 'secondary', label: 'Secondary Section (Class VI – X)' }, { value: 'hs', label: 'Higher Secondary Section (Class XI – XII)' }];
        } },
        { key: 'start_time', label: 'Starting time', type: 'time', default: '08:00' },
        { key: 'end_time', label: 'End time', type: 'time', default: '14:30' },
        { key: 'recess_time', label: 'Recess time', full: true, default: '11:00 - 11:30', placeholder: 'e.g. 11:00 - 11:30' },
        { key: 'description', label: 'Description', full: true },
      ],
      search: c => [c.name, c.wing, c.description, c.start_time, c.end_time, c.recess_time],
      del: c => `Delete <b>${esc(c.name)}</b>? All its sections, assignments and timetables will be deleted.`,
    },
    sections: {
      singular: 'Section', icon: 'grid', write: TT_EDITORS,
      columns: [
        { label: 'Section', render: s => `<div class="cell-main"><div class="mini-avatar" style="background:${colorFor(s.label)}">${esc(s.name)}</div><div><strong>${esc(s.label)}</strong><small>${esc(s.stream || '—')}</small></div></div>` },
        { label: 'Class Teacher', cls: 'hide-sm', render: s => s.class_teacher_name ? `<span class="badge amber">★ ${esc(s.class_teacher_name)}</span>` : '<span class="muted">—</span>' },
        { label: 'Room', cls: 'hide-sm', render: s => esc(s.room || '—') },
        { label: 'Subjects', render: s => `<span class="badge">${s.subject_count}</span>` },
        { label: 'Timetable', render: s => `<span class="badge ${s.periods_required && s.periods_scheduled >= s.periods_required ? 'green' : 'amber'}">${s.periods_scheduled}/${s.periods_required}</span>` },
      ],
      fields: [
        { key: 'class_id', label: 'Class', type: 'select', required: true, options: opt('/api/classes', c => c.name) },
        { key: 'name', label: 'Section name', required: true, placeholder: 'A' },
        { key: 'stream', label: 'Stream', list: ['Science', 'Commerce', 'Arts', 'Vocational'] },
        { key: 'room', label: 'Room', placeholder: 'Room 101' },
      ],
      search: s => [s.label, s.stream, s.room],
      del: s => `Delete section <b>${esc(s.label)}</b>? Its assignments and timetable will be deleted.`,
    },
    subjects: {
      singular: 'Subject', icon: 'book', write: TT_EDITORS,
      filter: { label: 'All subject types', value: s => s.subject_type || 'Core' },
      columns: [
        { label: 'Subject', render: s => `<div class="cell-main"><div class="mini-avatar" style="background:${s.color}">${esc(s.code.slice(0, 3))}</div><div><strong>${esc(s.name)}</strong>${(s.subject_type === 'Optional' || s.subject_type === 'Elective') ? `<small><span class="badge amber" style="font-size:10.5px;padding:1px 7px">★ ${esc(s.subject_type)} · ${esc(s.applicable_classes || 'Class IX & Class X')}</span></small>` : s.subject_type === 'Grammar' ? `<small><span class="badge green" style="font-size:10.5px;padding:1px 7px">Language Grammar (L1 / L2) · Separate from Optional</span></small>` : s.subject_type === 'EVS' ? `<small><span class="badge green" style="font-size:10.5px;padding:1px 7px">EVS / Project · 1 Period/Week (Neither Core nor Optional)</span></small>` : ''}</div></div>` },
        { label: 'Code', render: s => `<span class="chip" style="background:${s.color}1c;color:${s.color}">${esc(s.code)}</span>` },
        { label: 'Type & Classes', cls: 'hide-sm', render: s => `<span class="badge ${(s.subject_type === 'Optional' || s.subject_type === 'Elective') ? 'amber' : (s.subject_type === 'Grammar' || s.subject_type === 'EVS') ? 'green' : 'indigo'}">${esc(s.subject_type === 'EVS' ? 'EVS (1 Period/Wk)' : (s.subject_type || 'Core'))}</span> <span class="badge">${esc(s.applicable_classes || 'All Classes')}</span>` },
        { label: 'Sections', render: s => `<span class="badge">${s.section_count}</span>` },
        { label: 'Teachers', cls: 'hide-sm', render: s => `<span class="badge">${s.teacher_count}</span>` },
      ],
      fields: [
        { key: 'name', label: 'Subject name', required: true, full: true, placeholder: 'e.g. Environmental Studies, English Grammar, or Physics' },
        { key: 'code', label: 'Code', required: true, placeholder: 'EVS' },
        { key: 'color', label: 'Colour', type: 'color', default: '#6366f1' },
        { key: 'subject_type', label: 'Subject Category (Core / Grammar / EVS / Optional)', type: 'radio', required: true, full: true, default: 'Core', options: async () => [
          { value: 'Core', label: 'Core Subject', desc: 'Compulsory regular subject' },
          { value: 'Grammar', label: 'Grammar (L1 / L2)', desc: 'Assamese / English / Hindi Grammar — recorded separately per ASSEB 2026–27' },
          { value: 'EVS', label: 'Environmental Studies / Project', desc: '1 Period/Week for Class IX & X (neither Core nor Optional)' },
          { value: 'Optional', label: 'Optional / Elective Subject', desc: 'Elective / Optional choice (Periods 4–6 only)' },
        ] },
        { key: 'applicable_classes', label: 'Applicable Level (Upper Primary / Secondary)', type: 'select', required: true, full: true, default: 'Upper Primary & Secondary (Class VI – X)', options: async () => (
          state.user?.wing === 'hs'
            ? [
                { value: 'Higher Secondary (Class XI – XII)', label: 'Higher Secondary (Class XI – XII)' },
                { value: 'Class XI', label: 'Class XI only' },
                { value: 'Class XII', label: 'Class XII only' },
              ]
            : [
                { value: 'Upper Primary (Class VI – VIII)', label: 'Upper Primary (Class VI – VIII)' },
                { value: 'Secondary (Class IX – X)', label: 'Secondary (Class IX – X)' },
                { value: 'Upper Primary & Secondary (Class VI – X)', label: 'Both — Upper Primary & Secondary (Class VI – X)' },
              ]
        ) },
      ],
      search: s => [s.name, s.code, s.subject_type, s.applicable_classes],
      del: s => `Delete <b>${esc(s.name)}</b>? It will be removed from all sections and timetables.`,
    },
    assignments: {
      singular: 'Assignment', icon: 'link', write: TT_EDITORS,
      filter: { label: 'All classes & sections', value: a => a.section_label },
      columns: [
        { label: 'Class & Section', render: a => `<strong>${esc(a.section_label)}</strong><br><small class="muted">${esc(a.stream || '—')}</small>` },
        { label: 'Subject', render: a => `<span class="chip" style="background:${a.subject_color}1c;color:${a.subject_color}"><span class="dot" style="background:${a.subject_color}"></span>${esc(a.subject_name)}</span>${(a.subject_type === 'Optional' || a.subject_type === 'Elective') ? ` <span class="badge amber" style="font-size:10.5px">★ ${esc(a.subject_type)}</span>` : a.subject_type === 'Grammar' ? ` <span class="badge green" style="font-size:10.5px">Grammar (L1 / L2)</span>` : a.subject_type === 'EVS' ? ` <span class="badge green" style="font-size:10.5px">EVS · 1 Period/Wk</span>` : ` <span class="badge indigo" style="font-size:10.5px">Core</span>`}` },
        { label: 'Teacher', render: a => `<div class="cell-main"><div class="mini-avatar" style="background:${colorFor(a.teacher_name)};width:30px;height:30px;font-size:11px">${initials(a.teacher_name)}</div><div><strong>${esc(a.teacher_name)}</strong>${a.is_class_teacher ? `<small><span class="badge amber" style="font-size:10.5px;padding:1px 7px">★ Class Teacher</span></small>` : ''}</div></div>` },
        { label: 'Periods / wk', render: a => `<span class="badge ${a.scheduled === a.periods_per_week ? 'green' : 'amber'}">${a.scheduled}/${a.periods_per_week}</span>` },
      ],
      fields: [
        { key: 'section_id', label: 'Class & Section', type: 'select', required: true, options: opt('/api/sections', s => `${s.label} (${s.stream || '—'})`) },
        { key: 'subject_id', label: 'Subject', type: 'select', required: true, options: opt('/api/subjects', s => `${s.name} (${s.code}) [${s.subject_type || 'Core'}${s.applicable_classes ? ' · ' + s.applicable_classes : ''}]`) },
        { key: 'teacher_id', label: 'Teacher', type: 'select', required: true, options: opt('/api/teachers', t => `${t.name}${t.department ? ' – ' + t.department : ''}`) },
        { key: 'is_class_teacher', label: 'Is this teacher the Class Teacher of this Class & Section?', type: 'radio', required: true, full: true, default: '0', options: async () => [
          { value: '1', label: '★ Yes — Class Teacher', desc: 'Assign as Class Teacher of this section' },
          { value: '0', label: 'No — Subject Teacher Only', desc: 'Teaches this subject only' },
        ] },
      ],
      search: a => [a.section_label, a.subject_name, a.teacher_name, a.stream, a.subject_type],
      del: a => `Remove <b>${esc(a.teacher_name)}</b> from <b>${esc(a.subject_name)}</b> in ${esc(a.section_label)}? Its scheduled periods will be freed.`,
    },
    users: {
      singular: 'User', icon: 'shield', write: ADMIN_ROLES, endpoint: '/api/users',
      columns: [
        { label: 'User', render: u => `<div class="cell-main"><div class="mini-avatar" style="background:${colorFor(u.username)}">${initials(u.full_name)}</div><div><strong>${esc(u.full_name)}</strong><small>@${esc(u.username)}</small></div></div>` },
        { label: 'Role & Wing', render: u => {
          const baseBadge = `<span class="badge ${u.role === 'teacher' ? '' : 'indigo'}">${esc(ROLES.find(r => r.id === u.role)?.full || u.role)}</span>`;
          const wingBadge = u.role === 'academic' ? ` <span class="badge ${u.wing === 'hs' ? 'amber' : 'green'}">${u.wing === 'hs' ? 'HS (XI–XII)' : 'Secondary (VI–X)'}</span>` : '';
          let officeBadges = '';
          if (OFFICE_PORTAL_ROLES.includes(u.role)) {
            const spec = u.assigned_office_roles || [];
            officeBadges = spec.length
              ? `<div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px">${spec.map(r => `<span class="badge">${esc(r.role_label)}</span>`).join('')}</div>`
              : `<div style="margin-top:4px"><span class="badge red">No ERP Roles Assigned</span></div>`;
          }
          return `${baseBadge}${wingBadge}${officeBadges}`;
        } },
        { label: 'Linked teacher', cls: 'hide-sm', render: u => u.teacher_name
          ? `${esc(u.teacher_name)}${u.identity_mismatch ? ' <span class="badge amber" title="Account display name differs from canonical teacher profile">Name Mismatch</span>' : ''}`
          : '—' },
        { label: 'Status', render: u => u.active ? '<span class="badge green">Active</span>' : '<span class="badge red">Disabled</span>' },
      ],
      fields: [
        { key: 'full_name', label: 'Full name', required: true, full: true },
        { key: 'username', label: 'Username', required: true },
        { key: 'role', label: 'Role', type: 'select', required: true, options: async () => ROLES.filter(r => r.id !== 'super_admin' || state.user?.role === 'super_admin').map(r => ({ value: r.id, label: r.full })) },
        { key: 'wing', label: 'Academic Wing (for Academic In-Charge)', type: 'select', full: true, default: 'secondary', options: async () => [
          { value: 'secondary', label: 'Secondary Section (Class VI – X)' },
          { value: 'hs', label: 'Higher Secondary Section (Class XI – XII)' },
        ] },
        { key: 'office_roles_panel', label: 'Assigned Specialised Office ERP Roles', type: 'office_roles', full: true },
        { key: 'teacher_id', label: 'Linked teacher record', type: 'select', full: true, options: opt('/api/teachers', t => t.name), hint: 'Required for teacher accounts' },
        { key: 'password', label: 'Password', type: 'password', noFill: true, full: true, hint: it => it ? 'Leave blank to keep current password (6+ chars: letters + numbers + special char)' : '6+ chars with letters, numbers & special char (e.g. School@2026)' },
        { key: 'active', label: '', type: 'checkbox', checkLabel: 'Account is active', default: true, full: true },
      ],
      onOpen: form => {
        const role = $('select[name=role]', form), tf = $('[data-field=teacher_id]', form), wf = $('[data-field=wing]', form), of = $('[data-field=office_roles_panel]', form);
        const fnInp = $('input[name=full_name]', form), tSel = $('select[name=teacher_id]', form);
        const syncCanonicalTeacherName = () => {
          if (role.value === 'teacher' && tSel && tSel.value && fnInp) {
            const optLbl = tSel.selectedOptions[0]?.textContent?.trim();
            if (optLbl && optLbl !== 'Select…') fnInp.value = optLbl;
          }
        };
        const sync = () => {
          tf.classList.toggle('hidden', role.value !== 'teacher');
          if (wf) wf.classList.toggle('hidden', role.value !== 'academic');
          if (of) {
            const showOff = OFFICE_PORTAL_ROLES.includes(role.value);
            of.classList.toggle('hidden', !showOff);
            if (showOff && of.dataset.autoDefault === '1' && ![...of.querySelectorAll('input[name="assigned_office_role_code"]:checked')].length) {
              const matchCb = of.querySelector(`input[name="assigned_office_role_code"][value="${CSS.escape(role.value)}"]`);
              if (matchCb) matchCb.checked = true;
            }
          }
          syncCanonicalTeacherName();
        };
        if (tSel) tSel.addEventListener('change', syncCanonicalTeacherName);
        role.addEventListener('change', sync); sync();
      },
      search: u => [u.full_name, u.username, u.role, u.wing, u.teacher_name],
      del: u => `Delete the account <b>@${esc(u.username)}</b>? This person will no longer be able to sign in.`,
    },
  };

  async function buildForm(cfg, item) {
    let h = '<div class="form-grid">';
    for (const f of cfg.fields) {
      if (f.section) { h += `<div class="form-section">${f.section}</div>`; continue; }
      const v = f.noFill ? '' : item ? (item[f.key] ?? '') : (f.default ?? '');
      const hint = typeof f.hint === 'function' ? f.hint(item) : f.hint;
      let input;
      if (f.type === 'select') {
        const opts = await f.options();
        input = `<select name="${f.key}"><option value="">Select…</option>${opts.map(o => `<option value="${o.value}" ${String(o.value) === String(v) ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`;
      } else if (f.type === 'radio') {
        const opts = await f.options();
        const curVal = (v === 'Elective' && opts.some(o => o.value === 'Optional')) ? 'Optional' : (v || opts[0]?.value || '');
        input = `<div class="radio-group" role="radiogroup" aria-label="${esc(f.label)}">${opts.map(o => `
          <label class="radio-opt" data-val="${esc(o.value)}">
            <input type="radio" name="${f.key}" value="${esc(o.value)}" ${String(o.value) === String(curVal) ? 'checked' : ''}>
            <span><strong>${esc(o.label)}</strong>${o.desc ? `<small>${esc(o.desc)}</small>` : ''}</span>
          </label>`).join('')}</div>`;
      } else if (f.type === 'checkbox') {
        const checked = item ? !!item[f.key] : !!f.default;
        input = `<label class="fg-check"><input type="checkbox" name="${f.key}" ${checked ? 'checked' : ''}> ${esc(f.checkLabel)}</label>`;
      } else if (f.type === 'office_roles') {
        let roleOpts = [];
        try {
          const rRes = await api('GET', '/api/erp/roles');
          roleOpts = (rRes.items || []).filter(r => OFFICE_PORTAL_ROLES.includes(r.role_code));
        } catch {
          roleOpts = ROLES.filter(r => OFFICE_PORTAL_ROLES.includes(r.id)).map(r => ({ role_code: r.id, role_label: r.full, description: '' }));
        }
        const isSuper = state.user?.role === 'super_admin';
        const curSet = new Set((item?.assigned_office_roles || []).map(r => r.role_code));
        if (!item) curSet.add('office');
        const visibleOpts = roleOpts.filter(r =>
          (r.role_code !== 'super_admin' || isSuper)
          && (!['student', 'parent'].includes(r.role_code) || item?.role === r.role_code || curSet.has(r.role_code))
        );
        input = `<div class="user-office-roles-box" style="display:grid;gap:6px;margin-top:4px">${visibleOpts.map(r => `
          <label style="display:flex;gap:8px;align-items:flex-start;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;cursor:pointer">
            <input type="checkbox" name="assigned_office_role_code" value="${esc(r.role_code)}" ${curSet.has(r.role_code) ? 'checked' : ''} style="margin-top:3px">
            <span><strong style="font-size:12.5px">${esc(r.role_label)}</strong><small style="display:block;color:var(--muted);font-size:11.5px">${esc(r.description || '')}</small></span>
          </label>`).join('')}</div>`;
      } else {
        input = `<input name="${f.key}" type="${f.type || 'text'}" value="${esc(v)}" ${f.min != null ? `min="${f.min}" max="${f.max}"` : ''} ${f.placeholder ? `placeholder="${esc(f.placeholder)}"` : ''} ${f.list ? `list="dl-${f.key}"` : ''} ${f.type === 'password' ? 'autocomplete="new-password"' : ''}>`;
        if (f.list) input += `<datalist id="dl-${f.key}">${f.list.map(x => `<option value="${esc(x)}">`).join('')}</datalist>`;
      }
      h += `<div class="fg ${f.full ? 'full' : ''}" data-field="${f.key}">${f.label ? `<label>${esc(f.label)}${f.required ? ' <span class="req">*</span>' : ''}</label>` : ''}${input}${hint ? `<div class="hint">${esc(hint)}</div>` : ''}</div>`;
    }
    return h + '</div>';
  }

  async function openEditOfficeRolesModal(userItem, onSaved) {
    let dbRoles = [];
    try {
      const rRes = await api('GET', '/api/erp/roles');
      dbRoles = rRes.items || [];
    } catch (ex) {
      toast(ex.message || 'Unable to load ERP roles.', 'error');
      return;
    }
    const isSuper = state.user?.role === 'super_admin';
    const currentCodes = new Set((userItem.assigned_office_roles || []).map(r => r.role_code));
    const eligible = dbRoles.filter(r =>
      OFFICE_PORTAL_ROLES.includes(r.role_code)
      && (r.role_code !== 'super_admin' || isSuper)
      && (!['student', 'parent'].includes(r.role_code) || userItem.role === r.role_code || currentCodes.has(r.role_code))
    );
    modal({
      title: `Specialised Office ERP Roles · ${userItem.full_name}`,
      icon: 'layers',
      size: 'md',
      submitText: 'Save Role Assignments',
      body: `
        <p class="muted" style="margin:0 0 12px;font-size:13px">
          Select which existing administrative ERP responsibilities <strong>@${esc(userItem.username)}</strong> may access on the post-login <em>Welcome to Office Administration</em> screen. Unchecking all roles denies dashboard access until reassigned.
        </p>
        <div style="display:grid;gap:8px" id="edit-office-roles-list">
          ${eligible.map(r => `
            <label style="display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--line);border-radius:10px;cursor:pointer">
              <input type="checkbox" name="office_role_code" value="${esc(r.role_code)}" ${currentCodes.has(r.role_code) ? 'checked' : ''} style="margin-top:3px">
              <div>
                <div style="font-weight:700;font-size:13.5px">${esc(r.role_label)} <span class="badge" style="font-size:10.5px">${esc(r.scope_group || 'Office')}</span></div>
                <div class="muted" style="font-size:12px">${esc(r.description || '')}</div>
              </div>
            </label>
          `).join('')}
        </div>
      `,
      onSubmit: async form => {
        const selected = [...form.querySelectorAll('input[name="office_role_code"]:checked')].map(c => c.value);
        await api('PUT', `/api/erp/users/${userItem.id}/office-roles`, { role_codes: selected });
        toast(`Updated Office ERP roles for @${userItem.username}.`, 'success');
        if (onSaved) await onSaved();
      },
    });
  }

  async function openAddClassAndSection(onSaved, defaultClassId) {
    const [classesRes, secsRes] = await Promise.all([api('GET', '/api/classes'), api('GET', '/api/sections')]);
    const existingClasses = classesRes.items || [];
    const existingSecs = secsRes.items || [];
    const uw = state.user?.wing;
    const presetClasses = uw === 'hs'
      ? ['Class XI', 'Class XII']
      : uw === 'secondary'
        ? ['Class V', 'Class VI', 'Class VII', 'Class VIII', 'Class IX', 'Class X']
        : ['Class V', 'Class VI', 'Class VII', 'Class VIII', 'Class IX', 'Class X', 'Class XI', 'Class XII'];
    const wingOpts = uw === 'secondary'
      ? [{ value: 'secondary', label: 'Secondary Section (Class VI – X)' }]
      : uw === 'hs'
        ? [{ value: 'hs', label: 'Higher Secondary Section (Class XI – XII)' }]
        : [
            { value: 'secondary', label: 'Secondary Section (Class VI – X)' },
            { value: 'hs', label: 'Higher Secondary Section (Class XI – XII)' },
          ];
    const P = state.meta?.periods || [];
    const B = state.meta?.break || {};
    const B2 = state.meta?.break2 || {};
    const defStart = P[0]?.start || '08:00';
    const defEnd = P[P.length - 1]?.end || '14:30';
    const defRecess = `${B.start || '11:00'} - ${B.end || '11:30'}` + (B2.enabled ? ` | ${B2.start || '13:00'} - ${B2.end || '13:15'}` : '');
    const defaultClassObj = defaultClassId ? existingClasses.find(c => String(c.id) === String(defaultClassId)) : null;

    const body = `
      <div class="form-section" style="margin-top:0;display:flex;align-items:center;justify-content:space-between;gap:8px">
        <span>1. Select All Classes to Add (One Time)</span>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn btn-ghost btn-sm" id="cs-cls-all" style="height:24px;padding:0 8px;font-size:11px">Select All</button>
          <button type="button" class="btn btn-ghost btn-sm" id="cs-cls-none" style="height:24px;padding:0 8px;font-size:11px">Clear</button>
        </div>
      </div>
      <div class="form-grid" style="margin-top:8px">
        <div class="fg full">
          <div style="display:flex;flex-wrap:wrap;gap:8px" id="cs-cls-checks">
            ${presetClasses.map(cname => {
              const exists = existingClasses.some(c => c.name.toLowerCase() === cname.toLowerCase());
              const precheck = defaultClassObj ? defaultClassObj.name.toLowerCase() === cname.toLowerCase() : !exists;
              return `
                <label class="fg-check" style="padding:7px 12px;border:1.5px solid var(--line);border-radius:10px;background:${exists ? '#f0fdf4' : '#f8fafc'};cursor:pointer;font-weight:700">
                  <input type="checkbox" name="cls_chk" value="${esc(cname)}" ${precheck ? 'checked' : ''}>
                  <span>${esc(cname)}${exists ? ' <small style="color:#059669;font-weight:600">(exists)</small>' : ''}</span>
                </label>
              `;
            }).join('')}
          </div>
          <div class="hint">Tick one or all classes — existing classes are reused automatically without duplicate errors.</div>
        </div>
        <div class="fg">
          <label>Other Custom Class(es) (optional)</label>
          <input name="custom_classes" placeholder="e.g. Class IV, Nursery">
        </div>
        <div class="fg">
          <label>Academic Wing <span class="req">*</span></label>
          <select name="wing">
            ${wingOpts.map(o => `<option value="${o.value}">${esc(o.label)}</option>`).join('')}
          </select>
        </div>
      </div>

      <div class="form-section" style="margin-top:12px;display:flex;align-items:center;justify-content:space-between;gap:8px">
        <span>2. Select All Sections to Add for Every Selected Class</span>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn btn-ghost btn-sm" id="cs-sec-all" style="height:24px;padding:0 8px;font-size:11px">Select All</button>
          <button type="button" class="btn btn-ghost btn-sm" id="cs-sec-none" style="height:24px;padding:0 8px;font-size:11px">Clear</button>
        </div>
      </div>
      <div class="form-grid" style="margin-top:8px">
        <div class="fg full">
          <div style="display:flex;flex-wrap:wrap;gap:8px" id="cs-sec-checks">
            ${['A', 'B', 'C', 'D', 'E', 'F'].map((s, idx) => `
              <label class="fg-check" style="padding:7px 14px;border:1.5px solid var(--line);border-radius:10px;background:#f8fafc;cursor:pointer;font-weight:700">
                <input type="checkbox" name="sec_chk" value="${s}" ${idx < 2 ? 'checked' : ''}> Section ${s}
              </label>
            `).join('')}
          </div>
          <div class="hint">Tick all sections (e.g. A, B, C) to create them across every selected class in one click.</div>
        </div>
        <div class="fg">
          <label>Other Custom Section(s) (optional)</label>
          <input name="custom_sections" placeholder="e.g. G, H or Sci-A">
        </div>
        <div class="fg">
          <label>Stream (optional)</label>
          <input name="stream" placeholder="e.g. General / Science / Arts" list="dl-cs-stream">
          <datalist id="dl-cs-stream">
            <option value="General"></option>
            <option value="Science"></option>
            <option value="Commerce"></option>
            <option value="Arts"></option>
            <option value="Vocational"></option>
          </datalist>
        </div>
        <div class="fg">
          <label>Starting Time</label>
          <input name="start_time" type="time" value="${esc(defStart)}">
        </div>
        <div class="fg">
          <label>End Time</label>
          <input name="end_time" type="time" value="${esc(defEnd)}">
        </div>
        <div class="fg">
          <label>1st Recess Time (Upper Primary)</label>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
            <input name="recess1_start" type="time" value="${esc(B.start || '11:00')}" title="1st Recess Start">
            <input name="recess1_end" type="time" value="${esc(B.end || '11:30')}" title="1st Recess End">
          </div>
        </div>
        <div class="fg">
          <label>2nd Recess Time (Secondary)</label>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">
            <input name="recess2_start" type="time" value="${esc(B2.start || '13:00')}" title="2nd Recess Start">
            <input name="recess2_end" type="time" value="${esc(B2.end || '13:15')}" title="2nd Recess End">
          </div>
        </div>
      </div>
    `;
    modal({
      title: uw === 'secondary' ? 'Add All Classes & Sections (Secondary: VI – X)' : uw === 'hs' ? 'Add All Classes & Sections (HS: XI – XII)' : 'Add All Classes & Sections',
      icon: 'layers',
      body,
      size: 'lg',
      submitText: 'Save All Classes & Sections',
      onOpen: form => {
        $('#cs-cls-all', form).onclick = () => $$('input[name="cls_chk"]', form).forEach(x => { x.checked = true; });
        $('#cs-cls-none', form).onclick = () => $$('input[name="cls_chk"]', form).forEach(x => { x.checked = false; });
        $('#cs-sec-all', form).onclick = () => $$('input[name="sec_chk"]', form).forEach(x => { x.checked = true; });
        $('#cs-sec-none', form).onclick = () => $$('input[name="sec_chk"]', form).forEach(x => { x.checked = false; });
      },
      onSubmit: async form => {
        const d = formData(form);
        const checkedCls = $$('input[name="cls_chk"]:checked', form).map(el => el.value.trim()).filter(Boolean);
        const customCls = String(d.custom_classes || '').split(',').map(s => s.trim()).filter(Boolean);
        const classList = [...new Set([...checkedCls, ...customCls])];
        if (!classList.length) throw new Error('Please tick at least one Class checkbox (or enter a custom class).');

        const checkedSecs = $$('input[name="sec_chk"]:checked', form).map(el => el.value.trim()).filter(Boolean);
        const customSecs = String(d.custom_sections || '').split(',').map(s => s.trim()).filter(Boolean);
        const secList = [...new Set([...checkedSecs, ...customSecs])];
        if (!secList.length) throw new Error('Please tick at least one Section checkbox (or enter a custom section).');

        const clsByName = {};
        existingClasses.forEach(c => { clsByName[c.name.toLowerCase()] = c.id; });
        const secExists = new Set(existingSecs.map(s => `${s.class_id}|${s.name.toLowerCase()}`));

        const rec1 = (d.recess1_start && d.recess1_end) ? `${d.recess1_start} - ${d.recess1_end}` : `${B.start || '11:00'} - ${B.end || '11:30'}`;
        const rec2 = (d.recess2_start && d.recess2_end) ? ` | ${d.recess2_start} - ${d.recess2_end}` : '';
        const combinedRecess = rec1 + rec2;
        let createdCls = 0, createdSec = 0, lastClassId = null, lastSecId = null;
        for (const cname of classList) {
          let cid = clsByName[cname.toLowerCase()];
          if (!cid) {
            const cRes = await api('POST', '/api/classes', {
              name: cname,
              wing: d.wing || uw || 'secondary',
              start_time: d.start_time || defStart,
              end_time: d.end_time || defEnd,
              recess_time: combinedRecess,
            });
            cid = cRes.id;
            clsByName[cname.toLowerCase()] = cid;
            createdCls++;
          }
          lastClassId = cid;
          for (const sname of secList) {
            const skey = `${cid}|${sname.toLowerCase()}`;
            if (secExists.has(skey)) continue;
            const sRes = await api('POST', '/api/sections', {
              class_id: cid,
              name: sname,
              stream: d.stream || '',
              room: '',
            });
            secExists.add(skey);
            lastSecId = sRes.id;
            createdSec++;
          }
        }
        toast(
          createdCls || createdSec
            ? `Added <b>${createdCls}</b> new class${createdCls === 1 ? '' : 'es'} and <b>${createdSec}</b> new section${createdSec === 1 ? '' : 's'} in one click!`
            : 'All selected classes and sections already exist.',
          createdCls || createdSec ? 'success' : 'info'
        );
        if (onSaved) await onSaved({ id: lastSecId, class_id: lastClassId, section_id: lastSecId });
      },
    });
  }

  async function openQuickAddClass(onSaved) {
    return openAddClassAndSection(onSaved);
  }

  async function openQuickAddSection(onSaved, defaultClassId) {
    return openAddClassAndSection(onSaved, defaultClassId);
  }

  async function openQuickAddSubject(onSaved) {
    const cfg = CRUD.subjects;
    const body = await buildForm(cfg, null);
    modal({
      title: 'Add Subject',
      icon: 'book',
      body,
      size: 'lg',
      submitText: 'Add Subject',
      onSubmit: async form => {
        const d = formData(form);
        const res = await api('POST', '/api/subjects', d);
        toast(`Subject ${d.name} (${(d.code || '').toUpperCase()}) added successfully.`, 'success');
        if (onSaved) await onSaved(res);
      },
    });
  }

  async function openQuickAddElectiveSubject(onSaved) {
    const presets = [
      ['Computer Application', 'CA', '#8b5cf6'],
      ['Sanskrit', 'SAN', '#f59e0b'],
      ['Hindi', 'HIN', '#ec4899'],
      ['Physical Education', 'PE', '#10b981'],
      ['Work Education', 'WE', '#0ea5e9'],
      ['Music', 'MUS', '#d946ef'],
      ['Home Science', 'HSC', '#f97316'],
      ['IT / ITeS', 'IT', '#06b6d4'],
    ];
    const [secsRes, tchRes] = await Promise.all([api('GET', '/api/sections'), api('GET', '/api/teachers')]);
    const ixXSecs = secsRes.items.filter(s => /\b(IX|X|9|10)\b/i.test(s.class_name || s.label || ''));
    const allSecs = ixXSecs.length ? ixXSecs : secsRes.items;
    const T = tchRes.items;
    const body = `
      <div class="card" style="padding:12px 14px;margin-bottom:14px;background:linear-gradient(90deg,#fffbeb,#fef3c7);border-color:#fde68a">
        <div style="font-size:12.5px;font-weight:800;color:#92400e;margin-bottom:6px">★ Quick Elective Presets for Class IX &amp; Class X (Click to auto-fill)</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          ${presets.map(([n, c, col]) => `<button type="button" class="btn btn-ghost btn-sm" data-el-preset="${esc(n)}|${esc(c)}|${esc(col)}" style="background:#fff;border-color:#fcd34d;color:#78350f;font-size:11.5px;padding:4px 9px">${esc(n)} (${esc(c)})</button>`).join('')}
        </div>
      </div>
      <div class="form-grid">
        <div class="fg full">
          <label>Elective Subject Name <span class="req">*</span></label>
          <input name="name" required placeholder="e.g. Computer Application, Sanskrit, Physical Education">
        </div>
        <div class="fg">
          <label>Subject Code <span class="req">*</span></label>
          <input name="code" required placeholder="e.g. CA">
        </div>
        <div class="fg">
          <label>Badge Colour</label>
          <input name="color" type="color" value="#f59e0b">
        </div>
        <div class="fg">
          <label>Subject Type</label>
          <select name="subject_type">
            <option value="Elective" selected>Elective / Optional Subject</option>
          </select>
        </div>
        <div class="fg">
          <label>Applicable Classes <span class="req">*</span></label>
          <select name="applicable_classes" required>
            <option value="Class IX & Class X" selected>Class IX &amp; Class X (Both)</option>
            <option value="Class IX">Class IX Only</option>
            <option value="Class X">Class X Only</option>
          </select>
        </div>
      </div>
      ${allSecs.length && T.length ? `
        <div class="form-section" style="margin-top:14px">Assign Elective to Class IX / X Section Now (Optional)</div>
        <div class="form-grid" style="margin-top:8px">
          <div class="fg">
            <label>Section (Class IX / X)</label>
            <select name="init_section_id">
              <option value="">Skip immediate section assignment…</option>
              ${allSecs.map(s => `<option value="${s.id}">${esc(s.label)} (${esc(s.stream || '—')})</option>`).join('')}
            </select>
          </div>
          <div class="fg">
            <label>Teacher</label>
            <select name="init_teacher_id">
              <option value="">Select teacher…</option>
              ${T.map(t => `<option value="${t.id}">${esc(t.name)}${t.department ? ' – ' + esc(t.department) : ''}</option>`).join('')}
            </select>
          </div>
          <div class="fg full">
            <label>Periods per week</label>
            <input type="number" name="init_ppw" min="1" max="48" value="4">
          </div>
        </div>
      ` : ''}
    `;
    modal({
      title: 'Add Elective Subject for Class IX & Class X',
      icon: 'star',
      body,
      size: 'lg',
      submitText: 'Add Elective Subject (IX & X)',
      onOpen: form => {
        $$('[data-el-preset]', form).forEach(btn => {
          btn.onclick = () => {
            const [name, code, color] = btn.dataset.elPreset.split('|');
            $('input[name=name]', form).value = name;
            $('input[name=code]', form).value = code;
            $('input[name=color]', form).value = color;
          };
        });
      },
      onSubmit: async form => {
        const d = formData(form);
        const res = await api('POST', '/api/subjects', {
          name: d.name,
          code: d.code,
          color: d.color,
          subject_type: 'Elective',
          applicable_classes: d.applicable_classes || 'Class IX & Class X',
        });
        if (d.init_section_id && d.init_teacher_id) {
          await api('POST', '/api/assignments', {
            subject_id: res.id,
            section_id: +d.init_section_id,
            teacher_id: +d.init_teacher_id,
            periods_per_week: +(d.init_ppw || 4),
          });
          toast(`Elective subject ${d.name} added for ${d.applicable_classes} and assigned!`, 'success');
        } else {
          toast(`Elective subject ${d.name} (${(d.code || '').toUpperCase()}) added for ${d.applicable_classes}.`, 'success');
        }
        if (onSaved) await onSaved(res);
      },
    });
  }

  async function openQuickAddTeacher(onSaved, assignDefaults = {}) {
    const [classesRes, secsRes, subsRes] = await Promise.all([
      api('GET', '/api/classes'),
      api('GET', '/api/sections'),
      api('GET', '/api/subjects'),
    ]);
    const C = classesRes.items, S = secsRes.items, SUB = subsRes.items;
    const body = `
      <div class="form-grid">
        <div class="fg full">
          <label>Teacher Name <span class="req">*</span></label>
          <input name="name" id="quick-tch-name" required placeholder="Enter teacher's full name (e.g. Anita Sharma)">
          <div class="hint">Just enter the teacher's name and click Add Teacher. Optional details below can be filled anytime.</div>
        </div>
      </div>
      <details style="margin-top:12px;border:1px solid var(--line);border-radius:12px;padding:10px 14px;background:#f8fafc">
        <summary style="cursor:pointer;font-weight:700;font-size:13px;color:#334155">Optional Details (Department, Contact, Login &amp; Class Assignment)</summary>
        <div class="form-grid" style="margin-top:12px">
          <div class="fg full">
            <label>Department</label>
            <input name="department" placeholder="e.g. Science, Mathematics, Languages" list="dl-qt-dept">
            <datalist id="dl-qt-dept">
              <option value="Languages"></option><option value="Science"></option><option value="Mathematics"></option>
              <option value="Computer Science"></option><option value="Commerce"></option><option value="Humanities"></option><option value="Sports"></option>
            </datalist>
          </div>
          <div class="fg"><label>Email</label><input name="email" type="email" placeholder="name@school.edu"></div>
          <div class="fg"><label>Phone</label><input name="phone" placeholder="98300 00000"></div>
          <div class="form-section">Teacher Login (Optional)</div>
          <div class="fg"><label>Username</label><input name="username" placeholder="Optional login ID"></div>
          <div class="fg"><label>Password</label><input name="password" type="password" autocomplete="new-password" placeholder="e.g. School@2026"></div>
          <div class="form-section">Assign Class, Section &amp; Subject Now (Optional)</div>
          <div class="fg">
            <label>Class</label>
            <select name="init_class_id" id="tch-init-class">
              <option value="">All / Optional…</option>
              ${C.map(c => `<option value="${c.id}" ${String(c.id) === String(assignDefaults.class_id || '') ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}
            </select>
          </div>
          <div class="fg">
            <label>Section</label>
            <select name="init_section_id" id="tch-init-sec">
              <option value="">Skip immediate section assignment…</option>
              ${S.map(s => `<option value="${s.id}" data-cid="${s.class_id}" ${String(s.id) === String(assignDefaults.section_id || '') ? 'selected' : ''}>${esc(s.label)} (${esc(s.stream || '—')})</option>`).join('')}
            </select>
          </div>
          <div class="fg full">
            <label>Subject</label>
            <select name="init_subject_id" id="tch-init-sub">
              <option value="">Select subject…</option>
              ${SUB.map(sub => `<option value="${sub.id}" ${String(sub.id) === String(assignDefaults.subject_id || '') ? 'selected' : ''}>${esc(sub.name)} (${esc(sub.code)})</option>`).join('')}
            </select>
          </div>
        </div>
      </details>
    `;
    modal({
      title: 'Add Teacher',
      icon: 'users',
      body,
      size: 'md',
      submitText: 'Add Teacher',
      onOpen: form => {
        const nameEl = $('#quick-tch-name', form);
        if (nameEl) setTimeout(() => nameEl.focus(), 60);
        const clsSel = $('#tch-init-class', form), secSel = $('#tch-init-sec', form);
        if (clsSel && secSel) {
          const filterSecs = () => {
            const cid = clsSel.value;
            $$('option[data-cid]', secSel).forEach(opt => {
              const match = !cid || String(opt.dataset.cid) === String(cid);
              opt.hidden = !match;
            });
            if (cid && secSel.selectedOptions[0]?.dataset.cid && String(secSel.selectedOptions[0].dataset.cid) !== String(cid)) {
              const firstMatch = $('option[data-cid]:not([hidden])', secSel);
              secSel.value = firstMatch ? firstMatch.value : '';
            }
          };
          clsSel.onchange = filterSecs;
          filterSecs();
        }
      },
      onSubmit: async form => {
        const d = formData(form);
        const teacherPayload = {
          name: d.name,
          email: d.email,
          phone: d.phone,
          department: d.department,
          username: d.username,
          password: d.password,
        };
        const res = await api('POST', '/api/teachers', teacherPayload);
        if (d.init_section_id && d.init_subject_id) {
          await api('POST', '/api/assignments', {
            teacher_id: res.id,
            section_id: +d.init_section_id,
            subject_id: +d.init_subject_id,
            periods_per_week: +(d.init_ppw || 5),
          });
          toast(`Teacher ${d.name} added and assigned to Class/Section!`, 'success');
        } else {
          toast(`Teacher ${d.name} added successfully.`, 'success');
        }
        if (onSaved) await onSaved(res);
      },
    });
  }

  async function openQuickAddAssignment(onSaved, defaults = {}) {
    const [classesRes, secsRes, subsRes, tchRes, asnRes] = await Promise.all([
      api('GET', '/api/classes'),
      api('GET', '/api/sections'),
      api('GET', '/api/subjects'),
      api('GET', '/api/teachers'),
      api('GET', '/api/assignments'),
    ]);
    const C = classesRes.items || [], S = secsRes.items || [], SUB = subsRes.items || [], T = tchRes.items || [];
    const existingList = asnRes.items || [];
    const existingByPair = {};
    existingList.forEach(a => { existingByPair[`${a.section_id}|${a.subject_id}`] = a; });

    // Helper: filter subjects applicable to a given class (Upper Primary / Secondary / HS)
    const classLevelInfo = cls => {
      const n = String(cls?.name || '').toUpperCase();
      if (/\b(XI|XII|11|12)\b/.test(n) || cls?.wing === 'hs') {
        return { level: 'hs', label: 'Higher Secondary (XI–XII)', exact: /\b(XII|12)\b/.test(n) ? 'Class XII' : 'Class XI' };
      }
      if (/\b(IX|X|9|10)\b/.test(n)) {
        return { level: 'secondary', label: 'Secondary (IX–X)', exact: /\b(IX|9)\b/.test(n) ? 'Class IX' : 'Class X' };
      }
      return { level: 'upper_primary', label: 'Upper Primary (V–VIII)', exact: cls?.name || '' };
    };

    const subjectsForClass = cls => {
      const info = classLevelInfo(cls);
      const matched = SUB.filter(sub => {
        const ac = String(sub.applicable_classes || 'All Classes').toLowerCase();
        if (!ac || ac.includes('all classes')) return true;
        if (info.level === 'hs') {
          if (ac.includes('higher secondary') || ac.includes('xi & class xii') || ac.includes('xi – xii')) return true;
          return ac.includes(info.exact.toLowerCase());
        }
        if (info.level === 'secondary') {
          if (ac.includes('upper primary & secondary') || ac.includes('vi – x')) return true;
          if (ac.includes('secondary (class ix') || ac.includes('ix & class x') || ac.includes('ix – x')) return true;
          if (info.exact === 'Class IX' && /\bclass ix\b/.test(ac) && !ac.includes('class x only')) return true;
          if (info.exact === 'Class X' && /\bclass x\b/.test(ac) && !ac.includes('class ix only')) return true;
          return false;
        }
        if (ac.includes('upper primary')) return true;
        return false;
      });
      return matched.length ? matched : SUB;
    };

    const secsByClass = {};
    S.forEach(s => { (secsByClass[s.class_id] = secsByClass[s.class_id] || []).push(s); });

    // Sequential 4-step state: 1. Class -> 2. Section(s) -> 3. Subject(s) -> 4. Teacher
    let initClassId = defaults.class_id ? +defaults.class_id : null;
    if (!initClassId && defaults.section_id) {
      const foundSec = S.find(s => String(s.id) === String(defaults.section_id));
      if (foundSec) initClassId = foundSec.class_id;
    }
    const wiz = {
      classId: initClassId,
      sectionIds: defaults.section_id ? [+defaults.section_id] : [],
      subjectIds: defaults.subject_id && defaults.section_id ? [+defaults.subject_id] : [],
      teacherId: defaults.teacher_id && defaults.subject_id && defaults.section_id ? +defaults.teacher_id : null,
      isClassTeacher: 'no',
      ctSectionId: defaults.section_id ? +defaults.section_id : null,
      saveCtRecord: true,
    };

    // Reset dependent downstream selections whenever an earlier step changes
    const resetFromStep = stepNo => {
      if (stepNo <= 1) {
        wiz.sectionIds = [];
        wiz.ctSectionId = null;
      }
      if (stepNo <= 2) {
        wiz.subjectIds = [];
      }
      if (stepNo <= 3) {
        wiz.teacherId = null;
        wiz.isClassTeacher = 'no';
      }
    };

    const body = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px;padding:10px 14px;border-radius:12px;background:linear-gradient(90deg,#eef2ff,#f8fafc);border:1px solid #c7d2fe">
        <div style="font-size:13px;color:#1e1b4b">
          <b>Sequential 4-Step Teacher Assignment:</b> Complete each popup in order (<b>1. Class → 2. Section → 3. Subject → 4. Teacher</b>). Changing an earlier step automatically resets dependent steps.
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn btn-ghost btn-sm" id="asn-new-cs" style="height:26px;padding:0 8px;font-size:11.5px">${ic('plus')} New Class/Sec</button>
          <button type="button" class="btn btn-ghost btn-sm" id="asn-new-sub" style="height:26px;padding:0 8px;font-size:11.5px">${ic('plus')} New Subject</button>
          <button type="button" class="btn btn-ghost btn-sm" id="asn-new-tch" style="height:26px;padding:0 8px;font-size:11.5px">${ic('plus')} New Teacher</button>
        </div>
      </div>

      <div id="seq-steps-board" style="display:grid;gap:10px"></div>
      <div id="seq-summary-box" style="margin-top:12px"></div>
    `;

    const m = modal({
      title: 'Step-by-Step Teacher Assignment (Class → Section → Subject → Teacher)',
      icon: 'link',
      body,
      size: 'lg',
      submitText: 'Save Teacher Assignment',
      onOpen: (form, close) => {
        const board = $('#seq-steps-board', form);
        const summaryBox = $('#seq-summary-box', form);

        const getSelectedClass = () => C.find(c => c.id === wiz.classId) || null;
        const getSelectedSections = () => S.filter(s => wiz.sectionIds.includes(s.id));
        const getSelectedSubjects = () => SUB.filter(sub => wiz.subjectIds.includes(sub.id));
        const getSelectedTeacher = () => T.find(t => t.id === wiz.teacherId) || null;

        // Render the 4-step pipeline cards with live selections & Change buttons
        const renderBoard = () => {
          const cls = getSelectedClass();
          const secs = getSelectedSections();
          const subs = getSelectedSubjects();
          const tch = getSelectedTeacher();

          const step1Done = Boolean(cls);
          const step2Done = step1Done && secs.length > 0;
          const step3Done = step2Done && subs.length > 0;
          const step4Done = step3Done && Boolean(tch);

          const cardStyle = (done, active) => `
            padding:12px 14px;border-radius:12px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;transition:all .18s ease;
            border:1.5px solid ${done ? '#86efac' : active ? '#6366f1' : '#e2e8f0'};
            background:${done ? '#f0fdf4' : active ? '#eef2ff' : '#f8fafc'};
            opacity:${done || active ? '1' : '.68'};
          `;

          board.innerHTML = `
            <!-- STEP 1: SELECT CLASS -->
            <div style="${cardStyle(step1Done, !step1Done)}">
              <div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px">
                <span class="badge ${step1Done ? 'green' : 'indigo'}" style="font-size:12px;padding:3px 9px">Step 1</span>
                <div>
                  <div style="font-weight:800;font-size:13.5px;color:#0f172a">1. Select Class</div>
                  <div style="font-size:12.5px;color:#475569;margin-top:2px">
                    ${cls
                      ? `<span class="badge green" style="font-size:12px">✓ ${esc(cls.name)}</span> <span class="muted">(${esc(classLevelInfo(cls).label)})</span>`
                      : 'Click <b>Select Class</b> to open the Class popup menu.'}
                  </div>
                </div>
              </div>
              <button type="button" class="btn ${step1Done ? 'btn-ghost' : 'btn-primary'} btn-sm" id="btn-step-1">
                ${ic('layers')} ${step1Done ? 'Change Class' : '1. Select Class ▾'}
              </button>
            </div>

            <!-- STEP 2: SELECT SECTION -->
            <div style="${cardStyle(step2Done, step1Done && !step2Done)}">
              <div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px">
                <span class="badge ${step2Done ? 'green' : step1Done ? 'indigo' : ''}" style="font-size:12px;padding:3px 9px">Step 2</span>
                <div>
                  <div style="font-weight:800;font-size:13.5px;color:#0f172a">2. Select Section</div>
                  <div style="font-size:12.5px;color:#475569;margin-top:2px">
                    ${!step1Done
                      ? '<span class="muted">Complete Step 1 (Select Class) first.</span>'
                      : secs.length
                        ? secs.map(s => `<span class="badge green" style="font-size:12px;margin-right:4px">✓ ${esc(s.label)}${s.stream ? ' · ' + esc(s.stream) : ''}</span>`).join('')
                        : `Choose section(s) for <b>${esc(cls.name)}</b> from the Section popup menu.`}
                  </div>
                </div>
              </div>
              <button type="button" class="btn ${step2Done ? 'btn-ghost' : 'btn-primary'} btn-sm" id="btn-step-2" ${!step1Done ? 'disabled' : ''}>
                ${ic('grid')} ${step2Done ? 'Change Section' : '2. Select Section ▾'}
              </button>
            </div>

            <!-- STEP 3: SELECT SUBJECT -->
            <div style="${cardStyle(step3Done, step2Done && !step3Done)}">
              <div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px">
                <span class="badge ${step3Done ? 'green' : step2Done ? 'indigo' : ''}" style="font-size:12px;padding:3px 9px">Step 3</span>
                <div>
                  <div style="font-weight:800;font-size:13.5px;color:#0f172a">3. Select Subject</div>
                  <div style="font-size:12.5px;color:#475569;margin-top:2px">
                    ${!step2Done
                      ? '<span class="muted">Complete Step 2 (Select Section) first.</span>'
                      : subs.length
                        ? subs.map(sub => `<span class="chip" style="background:${sub.color}1c;color:${sub.color};font-size:11.5px;padding:2px 8px;margin-right:4px"><span class="dot" style="background:${sub.color}"></span>✓ ${esc(sub.name)} (${esc(sub.subject_type || 'Core')})</span>`).join('')
                        : `Choose subject(s) available for <b>${secs.map(s => esc(s.label)).join(', ')}</b>.`}
                  </div>
                </div>
              </div>
              <button type="button" class="btn ${step3Done ? 'btn-ghost' : 'btn-primary'} btn-sm" id="btn-step-3" ${!step2Done ? 'disabled' : ''}>
                ${ic('book')} ${step3Done ? 'Change Subject' : '3. Select Subject ▾'}
              </button>
            </div>

            <!-- STEP 4: ASSIGN TEACHER -->
            <div style="${cardStyle(step4Done, step3Done && !step4Done)}">
              <div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px">
                <span class="badge ${step4Done ? 'green' : step3Done ? 'indigo' : ''}" style="font-size:12px;padding:3px 9px">Step 4</span>
                <div>
                  <div style="font-weight:800;font-size:13.5px;color:#0f172a">4. Assign Teacher</div>
                  <div style="font-size:12.5px;color:#475569;margin-top:2px">
                    ${!step3Done
                      ? '<span class="muted">Complete Step 3 (Select Subject) first.</span>'
                      : tch
                        ? `<span class="badge green" style="font-size:12px">✓ ${esc(tch.name)}</span> ${tch.department ? `<span class="badge">${esc(tch.department)}</span>` : ''} ${wiz.isClassTeacher === 'yes' ? `<span class="badge amber">★ Class Teacher of ${esc(S.find(x => x.id === wiz.ctSectionId)?.label || secs[0]?.label || '')}</span>` : '<span class="badge">Subject Teacher</span>'}`
                        : `Select a teacher to assign to <b>${subs.map(s => esc(s.name)).join(', ')}</b>.`}
                  </div>
                </div>
              </div>
              <button type="button" class="btn ${step4Done ? 'btn-ghost' : 'btn-primary'} btn-sm" id="btn-step-4" ${!step3Done ? 'disabled' : ''}>
                ${ic('users')} ${step4Done ? 'Change Teacher' : '4. Assign Teacher ▾'}
              </button>
            </div>
          `;

          if (step4Done) {
            const totalPairs = secs.length * subs.length;
            summaryBox.innerHTML = `
              <div style="padding:12px 16px;border-radius:12px;background:linear-gradient(90deg,#ecfdf5,#f0fdf4);border:1.5px solid #86efac;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px">
                <div style="font-size:13px;color:#065f46">
                  <b>${ic('check')} All 4 Steps Completed:</b> Assigning <b>${esc(tch.name)}</b> to teach
                  <b>${subs.map(s => esc(s.name)).join(', ')}</b> in <b>${secs.map(s => esc(s.label)).join(', ')}</b>
                  (${totalPairs} assignment${totalPairs === 1 ? '' : 's'})${wiz.isClassTeacher === 'yes' ? ` · <b>★ Recorded as Class Teacher</b>` : ''}.
                </div>
                <span class="badge green">Ready to Save</span>
              </div>`;
          } else {
            const nextStep = !step1Done ? 'Step 1: Select Class' : !step2Done ? 'Step 2: Select Section' : !step3Done ? 'Step 3: Select Subject' : 'Step 4: Assign Teacher';
            summaryBox.innerHTML = `
              <div style="padding:10px 14px;border-radius:10px;background:#f8fafc;border:1px dashed #cbd5e1;font-size:12.5px;color:#475569">
                Next action: <b>${nextStep}</b> (click the highlighted button above to open its popup menu).
              </div>`;
          }

          $('#btn-step-1', board).onclick = () => openPopupStep1Class();
          $('#btn-step-2', board).onclick = () => { if (step1Done) openPopupStep2Section(); };
          $('#btn-step-3', board).onclick = () => { if (step2Done) openPopupStep3Subject(); };
          $('#btn-step-4', board).onclick = () => { if (step3Done) openPopupStep4Teacher(); };
        };

        // ------------------------------------------------------------------ POPUP 1: SELECT CLASS
        const openPopupStep1Class = () => {
          const ov = document.createElement('div');
          ov.className = 'sub-pop-overlay';
          const draw = (q = '') => {
            const term = q.trim().toLowerCase();
            const list = C.filter(c => !term || `${c.name} ${c.description || ''}`.toLowerCase().includes(term));
            ov.innerHTML = `
              <div class="sub-pop-card" role="dialog" aria-label="Step 1: Select Class" style="max-width:520px">
                <div class="sub-pop-head">
                  <h4><span class="badge indigo">Step 1 of 4</span> Select Class</h4>
                  <button type="button" class="icon-btn" id="p1-close" style="width:30px;height:30px">${ic('x')}</button>
                </div>
                <div class="sub-pop-body">
                  <p class="muted" style="margin:0 0 10px;font-size:12.5px">Choose a class below. Selecting a different class resets Section, Subject, and Teacher selections and automatically opens Step 2 (Select Section).</p>
                  <div class="search" style="margin-bottom:10px">${ic('search')}<input id="p1-q" value="${esc(q)}" placeholder="Filter classes…"></div>
                  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(195px,1fr));gap:8px;max-height:300px;overflow-y:auto">
                    ${list.map(c => {
                      const secList = secsByClass[c.id] || [];
                      const isCur = wiz.classId === c.id;
                      const info = classLevelInfo(c);
                      return `<button type="button" class="slot-opt ${isCur ? 'current' : ''}" data-pick-cid="${c.id}" style="text-align:left;padding:10px 12px;border-radius:10px;border:1.5px solid ${isCur ? '#4f46e5' : '#e2e8f0'};background:${isCur ? '#eef2ff' : '#fff'};cursor:pointer;display:flex;align-items:center;gap:10px">
                        <div class="mini-avatar" style="background:${colorFor(c.name)};width:34px;height:34px;font-size:12px">${esc(c.name.replace(/^Class\s*/i, '').slice(0, 4))}</div>
                        <div style="flex:1;min-width:0">
                          <strong style="display:block;font-size:13.5px;color:#0f172a">${esc(c.name)}</strong>
                          <small class="muted">${secList.length} section${secList.length === 1 ? '' : 's'} · ${esc(info.label)}</small>
                        </div>
                      </button>`;
                    }).join('') || '<div class="empty" style="grid-column:1/-1">No matching classes found.</div>'}
                  </div>
                </div>
              </div>`;
            $('#p1-close', ov).onclick = () => ov.remove();
            ov.onclick = e => { if (e.target === ov) ov.remove(); };
            const qIn = $('#p1-q', ov);
            qIn.oninput = () => {
              const v = qIn.value, pos = qIn.selectionStart;
              draw(v);
              const nq = $('#p1-q', ov);
              if (nq) { nq.focus(); nq.setSelectionRange(pos, pos); }
            };
            $$('[data-pick-cid]', ov).forEach(btn => {
              btn.onclick = () => {
                const nextCid = +btn.dataset.pickCid;
                if (wiz.classId !== nextCid) {
                  wiz.classId = nextCid;
                  resetFromStep(1);
                }
                ov.remove();
                renderBoard();
                // Automatically advance to Step 2: Select Section
                setTimeout(() => openPopupStep2Section(), 80);
              };
            });
          };
          document.body.appendChild(ov);
          draw();
        };

        // ------------------------------------------------------------------ POPUP 2: SELECT SECTION
        const openPopupStep2Section = () => {
          const cls = getSelectedClass();
          if (!cls) return openPopupStep1Class();
          const secList = secsByClass[cls.id] || [];
          const curSet = new Set(wiz.sectionIds.filter(id => secList.some(s => s.id === id)));

          const ov = document.createElement('div');
          ov.className = 'sub-pop-overlay';
          const draw = () => {
            ov.innerHTML = `
              <div class="sub-pop-card" role="dialog" aria-label="Step 2: Select Section for ${esc(cls.name)}" style="max-width:520px">
                <div class="sub-pop-head">
                  <h4><span class="badge indigo">Step 2 of 4</span> Select Section for ${esc(cls.name)}</h4>
                  <button type="button" class="icon-btn" id="p2-close" style="width:30px;height:30px">${ic('x')}</button>
                </div>
                <div class="sub-pop-body">
                  <p class="muted" style="margin:0 0 10px;font-size:12.5px">Showing only sections belonging to <b>${esc(cls.name)}</b>. Click a section to select and advance immediately, or tick multiple sections and click <b>Next: Select Subject →</b>.</p>
                  <div style="display:grid;gap:8px;max-height:280px;overflow-y:auto">
                    ${secList.map(s => {
                      const checked = curSet.has(s.id);
                      const existingCount = existingList.filter(a => a.section_id === s.id).length;
                      return `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;border-radius:10px;border:1.5px solid ${checked ? '#4f46e5' : '#e2e8f0'};background:${checked ? '#eef2ff' : '#fff'}">
                        <label class="fg-check" style="margin:0;flex:1;cursor:pointer;font-size:13.5px;font-weight:700;color:#0f172a">
                          <input type="checkbox" class="p2-sec-chk" value="${s.id}" ${checked ? 'checked' : ''}>
                          <span>${esc(s.label)} <small class="muted" style="font-weight:500">(${esc(s.stream || 'General')} · Room ${esc(s.room || '—')} · ${existingCount} subjects assigned)</small></span>
                        </label>
                        <button type="button" class="btn btn-primary btn-sm" data-quick-sec="${s.id}" style="height:28px;padding:0 10px;font-size:11.5px">Choose &amp; Next →</button>
                      </div>`;
                    }).join('') || `<div class="empty">No sections found for ${esc(cls.name)}.</div>`}
                  </div>
                </div>
                <div class="sub-pop-foot">
                  <button type="button" class="btn btn-ghost btn-sm" id="p2-back">← Back to Class</button>
                  <div style="display:flex;gap:8px;align-items:center">
                    <button type="button" class="btn btn-ghost btn-sm" id="p2-all">All Sections</button>
                    <button type="button" class="btn btn-primary btn-sm" id="p2-next">${ic('check')} Next: Select Subject →</button>
                  </div>
                </div>
              </div>`;

            const commitSections = newIds => {
              const prevKey = [...wiz.sectionIds].sort().join(',');
              const nextKey = [...newIds].sort().join(',');
              if (prevKey !== nextKey) {
                wiz.sectionIds = newIds;
                wiz.ctSectionId = newIds[0] || null;
                resetFromStep(2);
              }
              ov.remove();
              renderBoard();
              setTimeout(() => openPopupStep3Subject(), 80);
            };

            $('#p2-close', ov).onclick = () => ov.remove();
            ov.onclick = e => { if (e.target === ov) ov.remove(); };
            $('#p2-back', ov).onclick = () => { ov.remove(); openPopupStep1Class(); };
            $$('.p2-sec-chk', ov).forEach(chk => {
              chk.onchange = () => {
                if (chk.checked) curSet.add(+chk.value); else curSet.delete(+chk.value);
              };
            });
            $$('[data-quick-sec]', ov).forEach(btn => {
              btn.onclick = () => commitSections([+btn.dataset.quickSec]);
            });
            $('#p2-all', ov).onclick = () => {
              secList.forEach(s => curSet.add(s.id));
              draw();
            };
            $('#p2-next', ov).onclick = () => {
              if (!curSet.size) return toast(`Please select at least one section of ${cls.name}.`, 'warn');
              commitSections([...curSet]);
            };
          };
          document.body.appendChild(ov);
          draw();
        };

        // ------------------------------------------------------------------ POPUP 3: SELECT SUBJECT
        const openPopupStep3Subject = () => {
          const cls = getSelectedClass();
          const secs = getSelectedSections();
          if (!cls) return openPopupStep1Class();
          if (!secs.length) return openPopupStep2Section();

          const info = classLevelInfo(cls);
          const filtered = subjectsForClass(cls);
          const curSet = new Set(wiz.subjectIds);
          let showAll = false;

          const ov = document.createElement('div');
          ov.className = 'sub-pop-overlay';
          const draw = (query = '') => {
            const pool = showAll ? SUB : filtered;
            const q = query.trim().toLowerCase();
            const list = pool.filter(s => !q || `${s.name} ${s.code} ${s.subject_type}`.toLowerCase().includes(q));
            ov.innerHTML = `
              <div class="sub-pop-card" role="dialog" aria-label="Step 3: Select Subject">
                <div class="sub-pop-head">
                  <h4><span class="badge indigo">Step 3 of 4</span> Select Subject for ${secs.map(s => esc(s.label)).join(', ')}</h4>
                  <button type="button" class="icon-btn" id="p3-close" style="width:30px;height:30px">${ic('x')}</button>
                </div>
                <div class="sub-pop-body">
                  <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap">
                    <div class="search" style="flex:1;min-width:160px">${ic('search')}<input id="p3-q" value="${esc(query)}" placeholder="Search subjects for ${esc(cls.name)}…"></div>
                    <button type="button" class="btn btn-ghost btn-sm" id="p3-all">Select All</button>
                    <button type="button" class="btn btn-ghost btn-sm" id="p3-none">Clear</button>
                  </div>
                  <div class="sub-pop-list">
                    ${list.map(sub => {
                      const checked = curSet.has(sub.id);
                      const cat = sub.subject_type || 'Core';
                      const badgeCls = (cat === 'Optional' || cat === 'Elective') ? 'amber' : cat === 'Grammar' ? 'green' : 'indigo';
                      const assignedTeachers = secs
                        .map(sec => existingByPair[`${sec.id}|${sub.id}`]?.teacher_name)
                        .filter(Boolean);
                      const assignedNote = assignedTeachers.length
                        ? `<small style="display:block;color:#047857;font-size:10.5px">Assigned: ${esc([...new Set(assignedTeachers)].join(', '))} (selecting will update)</small>`
                        : `<small style="display:block;color:#64748b;font-size:10.5px">Available — not yet assigned</small>`;
                      return `<label class="sub-pop-item" style="align-items:flex-start">
                        <input type="checkbox" value="${sub.id}" ${checked ? 'checked' : ''} style="margin-top:3px">
                        <span class="dot" style="background:${sub.color};margin-top:5px"></span>
                        <span style="flex:1;min-width:0">
                          <strong>${esc(sub.name)}</strong> <small class="muted">(${esc(sub.code)})</small>
                          ${assignedNote}
                        </span>
                        <span class="badge ${badgeCls}" style="font-size:10px;padding:1px 6px">${esc(cat)}</span>
                      </label>`;
                    }).join('') || `<div class="muted" style="grid-column:1/-1;text-align:center;padding:18px">No matching subjects found.</div>`}
                  </div>
                </div>
                <div class="sub-pop-foot">
                  <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
                    <button type="button" class="btn btn-ghost btn-sm" id="p3-back">← Back to Section</button>
                    <label class="fg-check" style="margin:0;font-size:12px;color:#475569">
                      <input type="checkbox" id="p3-show-all" ${showAll ? 'checked' : ''}> Show all school subjects (${SUB.length})
                    </label>
                  </div>
                  <div style="display:flex;gap:8px;align-items:center">
                    <span class="badge indigo" id="p3-count">${curSet.size} selected</span>
                    <button type="button" class="btn btn-primary btn-sm" id="p3-next">${ic('check')} Next: Assign Teacher →</button>
                  </div>
                </div>
              </div>`;

            $('#p3-close', ov).onclick = () => ov.remove();
            ov.onclick = e => { if (e.target === ov) ov.remove(); };
            $('#p3-back', ov).onclick = () => { ov.remove(); openPopupStep2Section(); };
            $$('.sub-pop-item input', ov).forEach(chk => {
              chk.onchange = () => {
                if (chk.checked) curSet.add(+chk.value); else curSet.delete(+chk.value);
                $('#p3-count', ov).textContent = `${curSet.size} selected`;
              };
            });
            $('#p3-all', ov).onclick = () => { list.forEach(s => curSet.add(s.id)); draw($('#p3-q', ov).value); };
            $('#p3-none', ov).onclick = () => { list.forEach(s => curSet.delete(s.id)); draw($('#p3-q', ov).value); };
            $('#p3-show-all', ov).onchange = e => { showAll = e.target.checked; draw($('#p3-q', ov).value); };
            const qIn = $('#p3-q', ov);
            qIn.oninput = () => {
              const v = qIn.value, pos = qIn.selectionStart;
              draw(v);
              const nq = $('#p3-q', ov);
              if (nq) { nq.focus(); nq.setSelectionRange(pos, pos); }
            };
            $('#p3-next', ov).onclick = () => {
              if (!curSet.size) return toast('Please select at least one subject.', 'warn');
              const prevKey = [...wiz.subjectIds].sort().join(',');
              const nextKey = [...curSet].sort().join(',');
              if (prevKey !== nextKey) {
                wiz.subjectIds = [...curSet];
                resetFromStep(3);
              }
              ov.remove();
              renderBoard();
              setTimeout(() => openPopupStep4Teacher(), 80);
            };
          };
          document.body.appendChild(ov);
          draw();
        };

        // ------------------------------------------------------------------ POPUP 4: ASSIGN TEACHER
        const openPopupStep4Teacher = () => {
          const cls = getSelectedClass();
          const secs = getSelectedSections();
          const subs = getSelectedSubjects();
          if (!cls) return openPopupStep1Class();
          if (!secs.length) return openPopupStep2Section();
          if (!subs.length) return openPopupStep3Subject();

          let pickedTid = wiz.teacherId;
          let isCt = wiz.isClassTeacher || 'no';
          let ctSid = wiz.ctSectionId || secs[0]?.id || null;
          let saveCt = wiz.saveCtRecord !== false;

          const ov = document.createElement('div');
          ov.className = 'sub-pop-overlay';
          const draw = (query = '') => {
            const q = query.trim().toLowerCase();
            const list = T.filter(t => !q || `${t.name} ${t.department || ''} ${t.subjects || ''}`.toLowerCase().includes(q));
            ov.innerHTML = `
              <div class="sub-pop-card" role="dialog" aria-label="Step 4: Assign Teacher" style="max-width:600px">
                <div class="sub-pop-head">
                  <h4><span class="badge indigo">Step 4 of 4</span> Assign Teacher · ${secs.map(s => esc(s.label)).join(', ')}</h4>
                  <button type="button" class="icon-btn" id="p4-close" style="width:30px;height:30px">${ic('x')}</button>
                </div>
                <div class="sub-pop-body">
                  <div style="margin-bottom:10px;padding:8px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12.5px">
                    <b>Selected Class &amp; Section:</b> ${secs.map(s => esc(s.label)).join(', ')} &nbsp;|&nbsp;
                    <b>Subject${subs.length === 1 ? '' : 's'}:</b> ${subs.map(s => `<b>${esc(s.name)}</b>`).join(', ')}
                  </div>
                  <div class="search" style="margin-bottom:10px">${ic('search')}<input id="p4-q" value="${esc(query)}" placeholder="Search teacher by name, department, or subject…"></div>
                  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:8px;max-height:220px;overflow-y:auto;margin-bottom:12px">
                    ${list.map(t => {
                      const active = pickedTid === t.id;
                      return `<button type="button" class="p4-tch-btn" data-tid="${t.id}" style="text-align:left;padding:9px 11px;border-radius:10px;border:1.5px solid ${active ? '#4f46e5' : '#e2e8f0'};background:${active ? '#eef2ff' : '#fff'};cursor:pointer;display:flex;align-items:center;gap:9px">
                        <div class="mini-avatar" style="background:${colorFor(t.name)};width:32px;height:32px;font-size:11px">${initials(t.name)}</div>
                        <div style="flex:1;min-width:0">
                          <strong style="display:block;font-size:13px;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(t.name)}</strong>
                          <small class="muted" style="display:block;font-size:11px">${esc(t.department || 'Faculty')} · Load: ${t.scheduled || 0}/${t.load || 0}${t.class_teacher_sections ? ` · ★ CT: ${esc(t.class_teacher_sections)}` : ''}</small>
                        </div>
                      </button>`;
                    }).join('') || '<div class="empty" style="grid-column:1/-1">No matching teachers found.</div>'}
                  </div>

                  <div style="padding:10px 12px;border-radius:10px;background:#fffbeb;border:1px solid #fde68a">
                    <div style="font-weight:700;font-size:12.5px;color:#92400e;margin-bottom:6px">Is this teacher the Class Teacher of ${secs.length === 1 ? esc(secs[0].label) : 'one of these sections'}?</div>
                    <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:12.5px">
                      <label class="fg-check" style="margin:0;cursor:pointer"><input type="radio" name="p4_is_ct" value="no" ${isCt !== 'yes' ? 'checked' : ''}> No (Subject Teacher)</label>
                      <label class="fg-check" style="margin:0;cursor:pointer"><input type="radio" name="p4_is_ct" value="yes" ${isCt === 'yes' ? 'checked' : ''}> ★ Yes (Class Teacher)</label>
                      ${isCt === 'yes' ? `
                        <select id="p4-ct-sec" style="padding:4px 8px;border-radius:8px;border:1px solid #f59e0b;font-size:12px">
                          ${secs.map(s => `<option value="${s.id}" ${s.id === ctSid ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}
                        </select>
                      ` : ''}
                    </div>
                  </div>
                </div>
                <div class="sub-pop-foot">
                  <button type="button" class="btn btn-ghost btn-sm" id="p4-back">← Back to Subject</button>
                  <div style="display:flex;gap:8px;align-items:center">
                    <button type="button" class="btn btn-primary btn-sm" id="p4-done">${ic('check')} Confirm Teacher Selection</button>
                  </div>
                </div>
              </div>`;

            $('#p4-close', ov).onclick = () => ov.remove();
            ov.onclick = e => { if (e.target === ov) ov.remove(); };
            $('#p4-back', ov).onclick = () => { ov.remove(); openPopupStep3Subject(); };
            const qIn = $('#p4-q', ov);
            qIn.oninput = () => {
              const v = qIn.value, pos = qIn.selectionStart;
              draw(v);
              const nq = $('#p4-q', ov);
              if (nq) { nq.focus(); nq.setSelectionRange(pos, pos); }
            };
            $$('.p4-tch-btn', ov).forEach(btn => {
              btn.onclick = () => {
                pickedTid = +btn.dataset.tid;
                draw($('#p4-q', ov).value);
              };
            });
            $$('input[name="p4_is_ct"]', ov).forEach(rad => {
              rad.onchange = () => {
                isCt = rad.value;
                draw($('#p4-q', ov).value);
              };
            });
            const ctSel = $('#p4-ct-sec', ov);
            if (ctSel) ctSel.onchange = () => { ctSid = +ctSel.value; };

            $('#p4-done', ov).onclick = () => {
              if (!pickedTid) return toast('Please select a teacher to assign.', 'warn');
              wiz.teacherId = pickedTid;
              wiz.isClassTeacher = isCt;
              wiz.ctSectionId = isCt === 'yes' ? (ctSid || secs[0]?.id) : null;
              wiz.saveCtRecord = true;
              ov.remove();
              renderBoard();
            };
          };
          document.body.appendChild(ov);
          draw();
        };

        renderBoard();

        // Automatically open the first incomplete step's popup menu on launch
        setTimeout(() => {
          if (!wiz.classId) openPopupStep1Class();
          else if (!wiz.sectionIds.length) openPopupStep2Section();
          else if (!wiz.subjectIds.length) openPopupStep3Subject();
          else if (!wiz.teacherId) openPopupStep4Teacher();
        }, 120);

        $('#asn-new-cs', form).onclick = () => { close(); openAddClassAndSection(res => openQuickAddAssignment(onSaved, { ...defaults, section_id: res?.section_id })); };
        $('#asn-new-sub', form).onclick = () => { close(); openQuickAddSubject(res => openQuickAddAssignment(onSaved, { ...defaults, subject_id: res?.id })); };
        $('#asn-new-tch', form).onclick = () => { close(); openQuickAddTeacher(res => openQuickAddAssignment(onSaved, { ...defaults, teacher_id: res?.id })); };
      },
      onSubmit: async () => {
        if (!wiz.classId) throw new Error('Step 1 incomplete: Please select a Class.');
        if (!wiz.sectionIds.length) throw new Error('Step 2 incomplete: Please select a Section.');
        if (!wiz.subjectIds.length) throw new Error('Step 3 incomplete: Please select a Subject.');
        if (!wiz.teacherId) throw new Error('Step 4 incomplete: Please select and assign a Teacher.');

        const teacherId = wiz.teacherId;
        const isCtYes = wiz.isClassTeacher === 'yes';
        const ctSecId = isCtYes ? (wiz.ctSectionId || wiz.sectionIds[0]) : null;

        let ctSavedRes = null;
        if (isCtYes && ctSecId) {
          ctSavedRes = await api('PUT', `/api/teachers/${teacherId}/class-teacher`, {
            section_id: ctSecId,
            is_class_teacher: true,
          });
        }

        let created = 0, updated = 0, lastRes = ctSavedRes;
        for (const sid of wiz.sectionIds) {
          for (const subId of wiz.subjectIds) {
            const key = `${sid}|${subId}`;
            const existing = existingByPair[key];
            if (existing) {
              if (existing.teacher_id !== teacherId) {
                lastRes = await api('PUT', `/api/assignments/${existing.id}`, {
                  section_id: sid,
                  subject_id: subId,
                  teacher_id: teacherId,
                  periods_per_week: existing.periods_per_week || 5,
                  is_class_teacher: isCtYes && ctSecId === sid,
                });
                updated++;
              }
            } else {
              lastRes = await api('POST', '/api/assignments', {
                section_id: sid,
                subject_id: subId,
                teacher_id: teacherId,
                is_class_teacher: isCtYes && ctSecId === sid,
              });
              created++;
            }
          }
        }
        const parts = [];
        if (ctSavedRes) parts.push(`<b>${esc(ctSavedRes.teacher_name)}</b> recorded as <b>★ Class Teacher of ${esc(ctSavedRes.section_label)}</b>`);
        if (created) parts.push(`<b>${created}</b> assignment${created === 1 ? '' : 's'} created`);
        if (updated) parts.push(`<b>${updated}</b> assignment${updated === 1 ? '' : 's'} updated`);
        toast(parts.length ? parts.join(' · ') + '!' : 'Assignment confirmed (already assigned to this teacher).', 'success', 4500);
        if (onSaved) await onSaved(lastRes);
      },
    });
    return m;
  }

  async function pageCrud(el, key) {
    const cfg = CRUD[key];
    const writable = can(cfg.write);
    const endpoint = cfg.endpoint || `/api/${key}`;
    const extraBtn = writable && key === 'users'
      ? `<button class="btn btn-sm" id="crud-tch-id-audit">${ic('shield')} Teacher Identity Audit</button><button class="btn btn-success btn-sm" id="crud-reg-academic">${ic('clipboard')} Register Academic In-Charge</button>`
      : writable && key === 'teachers'
        ? `<button class="btn btn-sm" id="crud-tch-id-audit">${ic('shield')} Identity Audit</button>`
      : writable && (key === 'classes' || key === 'sections')
        ? `<button class="btn btn-ghost btn-sm" id="crud-timings">${ic('clock')} Two Recess &amp; Timings</button>`
        : '';
    const addBtnLabel = (key === 'classes' || key === 'sections') ? 'Add Class &amp; Section' : `Add ${cfg.singular}`;
    el.innerHTML = `<div class="toolbar">
        <div class="search">${ic('search')}<input id="crud-q" placeholder="Search ${key}…" aria-label="Search"></div>
        ${cfg.filter ? '<select class="select" id="crud-filter"></select>' : ''}
        <div class="spacer"></div>
        <span class="badge" id="crud-count"></span>
        ${extraBtn}
        ${writable ? `<button class="btn btn-primary" id="crud-add">${ic('plus')} ${addBtnLabel}</button>` : `<span class="badge amber">${ic('eye')} Read-only for your role (Only Academic In-Charge can modify)</span>`}
      </div>
      <div class="card" style="padding:0"><div class="table-wrap" id="crud-table"></div></div>`;
    let items = [];
    let crudPage = 1;
    let crudPageSize = 15;
    let sortColIdx = -1;
    let sortDir = 'asc';
    const q = $('#crud-q', el), filt = $('#crud-filter', el);
    const load = async () => {
      $('#crud-table', el).innerHTML = window.ErpUiKit?.skeletonRows(5) || renderLoading(`Loading ${key}…`);
      items = (await api('GET', endpoint)).items;
      if (filt) {
        const cur = filt.value;
        const vals = [...new Set(items.map(cfg.filter.value))];
        filt.innerHTML = `<option value="">${cfg.filter.label}</option>` + vals.map(v => `<option ${v === cur ? 'selected' : ''}>${esc(v)}</option>`).join('');
      }
      draw();
    };
    const draw = () => {
      const term = q.value.trim().toLowerCase();
      const fv = filt ? filt.value : '';
      let filtered = items.filter(it => (!term || cfg.search(it).join(' ').toLowerCase().includes(term)) && (!fv || cfg.filter.value(it) === fv));
      if (sortColIdx >= 0 && cfg.columns[sortColIdx]) {
        const col = cfg.columns[sortColIdx];
        const m = sortDir === 'desc' ? -1 : 1;
        filtered = [...filtered].sort((a, b) => {
          const sa = String(col.render(a) || '').replace(/<[^>]+>/g, '').trim();
          const sb = String(col.render(b) || '').replace(/<[^>]+>/g, '').trim();
          return sa.localeCompare(sb, undefined, { numeric: true, sensitivity: 'base' }) * m;
        });
      }
      const pg = window.ErpUiKit
        ? window.ErpUiKit.paginateRows(filtered, { page: crudPage, pageSize: crudPageSize })
        : { items: filtered, page: 1, totalPages: 1, totalItems: filtered.length };
      crudPage = pg.page;
      $('#crud-count', el).textContent = `${filtered.length} of ${items.length}`;
      const tblWrap = $('#crud-table', el);
      tblWrap.innerHTML = pg.items.length ? `<table class="tbl erp-table-sticky"><thead><tr>${cfg.columns.map((c, ci) => {
        const arrow = sortColIdx === ci ? (sortDir === 'asc' ? ' ↑' : ' ↓') : '';
        return `<th class="${c.cls || ''}"><button type="button" class="erp-th-sort${sortColIdx === ci ? ' is-active' : ''}" data-sort-col="${ci}">${esc(c.label)}${arrow}</button></th>`;
      }).join('')}${writable ? '<th style="text-align:right">Actions</th>' : ''}</tr></thead>
        <tbody>${pg.items.map((it, i) => `<tr style="animation-delay:${Math.min(i, 20) * 25}ms">${cfg.columns.map(c => `<td class="${c.cls || ''}">${c.render(it)}</td>`).join('')}
          ${writable ? `<td><div class="actions">
            ${key === 'classes' ? `<button class="btn btn-ghost btn-sm" data-add-sec-for="${it.id}" title="Add Section to ${esc(it.name)}">${ic('plus')} Add Section</button><button class="btn btn-ghost btn-sm" data-assign-cls="${it.id}" title="Assign Teacher &amp; Subject to ${esc(it.name)}">${ic('link')} Assign</button>` : ''}
            ${key === 'sections' ? `<button class="btn btn-ghost btn-sm" data-assign-sec="${it.id}" title="Assign Teacher &amp; Subject to ${esc(it.label)}">${ic('link')} Assign Teacher &amp; Subject</button>` : ''}
            ${key === 'teachers' ? `<button class="btn btn-ghost btn-sm" data-assign-tch="${it.id}" title="Assign ${esc(it.name)} to Class &amp; Section">${ic('link')} Assign Class &amp; Sec</button>` : ''}
            ${key === 'subjects' ? `<button class="btn btn-ghost btn-sm" data-assign-sub="${it.id}" title="Assign ${esc(it.name)} to Class &amp; Section">${ic('link')} Assign Class &amp; Sec</button>` : ''}
            ${key === 'users' && OFFICE_PORTAL_ROLES.includes(it.role) && (it.role !== 'super_admin' || state.user?.role === 'super_admin') ? `<button type="button" class="btn btn-ghost btn-sm" data-office-roles="${it.id}" title="Assign Specialised Office ERP Roles">${ic('layers')} Office Roles</button>` : ''}
            <button class="icon-btn" data-edit="${it.id}" title="Edit" aria-label="Edit">${ic('edit')}</button><button class="icon-btn danger" data-del="${it.id}" title="Delete" aria-label="Delete">${ic('trash')}</button></div></td>` : ''}</tr>`).join('')}</tbody></table>
        ${renderPager({ page: pg.page, totalPages: pg.totalPages, totalItems: pg.totalItems, pageSize: crudPageSize, idPrefix: 'crud-pg' })}`
        : renderEmpty({ icon: cfg.icon, title: `No ${key} found`, text: items.length ? 'Try a different search or filter.' : writable ? `Click “Add ${cfg.singular}” above to create the first one.` : '' });
      window.hydrateIcons(tblWrap);
      tblWrap.querySelectorAll('.erp-th-sort').forEach(b => {
        b.onclick = () => {
          const ci = Number(b.dataset.sortCol);
          if (sortColIdx === ci) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
          else { sortColIdx = ci; sortDir = 'asc'; }
          crudPage = 1;
          draw();
        };
      });
      window.ErpUiKit?.wirePager(tblWrap, 'crud-pg', {
        page: pg.page,
        totalPages: pg.totalPages,
        onPage: nextP => { crudPage = nextP; draw(); },
        onPageSize: nextSz => { crudPageSize = nextSz; crudPage = 1; draw(); },
      });
    };
    const openForm = async item => {
      if (!item && (key === 'classes' || key === 'sections')) {
        openAddClassAndSection(() => load());
        return;
      }
      if (!item && key === 'assignments') {
        openQuickAddAssignment(() => load());
        return;
      }
      if (!item && key === 'teachers') {
        openQuickAddTeacher(() => load());
        return;
      }
      const body = await buildForm(cfg, item);
      modal({ title: `${item ? 'Edit' : 'Add'} ${cfg.singular.toLowerCase()}`, icon: item ? 'edit' : 'plus', body, size: 'lg', submitText: item ? 'Save changes' : `Add ${cfg.singular.toLowerCase()}`,
        onOpen: cfg.onOpen,
        onSubmit: async form => {
          const d = formData(form);
          if (key === 'users') {
            if (OFFICE_PORTAL_ROLES.includes(d.role)) {
              d.assigned_office_roles = [...form.querySelectorAll('input[name="assigned_office_role_code"]:checked')].map(c => c.value);
            }
            delete d.assigned_office_role_code;
          }
          if (item) await api('PUT', `${endpoint}/${item.id}`, d); else await api('POST', endpoint, d);
          toast(`${cfg.singular} ${item ? 'updated' : 'added'} successfully.`, 'success');
          if (key === 'teachers' || key === 'users') await refreshMeta();
          await load();
        } });
    };
    q.oninput = draw;
    if (filt) filt.onchange = draw;
    if (writable) {
      $('#crud-add', el).onclick = () => openForm(null);
      const regAcCrud = $('#crud-reg-academic', el);
      if (regAcCrud) regAcCrud.onclick = () => openRegisterAcademicModal(() => load());
      const tchAuditBtn = $('#crud-tch-id-audit', el);
      if (tchAuditBtn) tchAuditBtn.onclick = async () => {
        const res = await api('GET', '/api/erp/teachers/identity-audit');
        const rows = res.issues || [];
        modal({
          title: `Teacher Identity Integrity Audit (${res.total_issues} issue(s))`,
          icon: 'shield',
          size: 'lg',
          body: rows.length ? `
            <p class="muted" style="margin-top:0">Official teacher names come canonically from <code>teachers.name</code> via <code>teacher_id</code>. Duplicate accounts are never deleted automatically.</p>
            <div style="max-height:360px;overflow:auto"><table class="tbl"><thead><tr><th>Severity</th><th>Issue</th><th>Action</th></tr></thead><tbody>
              ${rows.map(r => `<tr>
                <td><span class="badge ${r.severity === 'HIGH' ? 'red' : 'amber'}">${esc(r.severity)}</span><br><small>${esc(r.code)}</small></td>
                <td>${esc(r.summary)}</td>
                <td>${r.can_auto_sync && r.user_id ? `<button type="button" class="btn btn-sm btn-primary tid-sync-one" data-uid="${r.user_id}">Sync Name</button>` : '<span class="muted">Review Manually</span>'}</td>
              </tr>`).join('')}
            </tbody></table></div>
            ${res.syncable_count ? '<div style="margin-top:12px;display:flex;justify-content:flex-end"><button type="button" class="btn btn-primary" id="tid-sync-all">Sync All 1:1 Linked Accounts</button></div>' : ''}
          ` : '<div class="erp-alert success">All teacher logins, staff profiles, and timetable assignments are cleanly synchronized.</div>',
          onOpen: mEl => {
            $$('.tid-sync-one', mEl).forEach(b => b.onclick = async () => {
              await api('POST', '/api/erp/teachers/identity-fix', { action: 'SYNC_USER_FROM_TEACHER', user_id: +b.dataset.uid });
              toast('Teacher login name synced to canonical record.', 'success');
              closeModal(); await refreshMeta(); await load();
            });
            const sa = $('#tid-sync-all', mEl);
            if (sa) sa.onclick = async () => {
              await api('POST', '/api/erp/teachers/identity-fix', { action: 'SYNC_ALL_LINKED' });
              toast('All 1:1 linked teacher accounts synchronized.', 'success');
              closeModal(); await refreshMeta(); await load();
            };
          },
        });
      };
      const timBtn = $('#crud-timings', el);
      if (timBtn) timBtn.onclick = () => openTimingsModal(() => load());
      const exSec = $('#crud-extra-sec', el);
      if (exSec) exSec.onclick = () => openQuickAddSection(() => load());
      const exCls = $('#crud-extra-cls', el);
      if (exCls) exCls.onclick = () => openQuickAddClass(() => load());
      const exTch = $('#crud-extra-tch', el);
      if (exTch) exTch.onclick = () => openQuickAddTeacher(() => load());
      const exSub = $('#crud-extra-sub', el);
      if (exSub) exSub.onclick = () => openQuickAddSubject(() => load());
      const exEl = $('#crud-extra-el', el);
      if (exEl) exEl.onclick = () => openQuickAddElectiveSubject(() => load());
      const exAsn = $('#crud-extra-asn', el);
      if (exAsn) exAsn.onclick = () => openQuickAddAssignment(() => load());
      $('#crud-table', el).onclick = async e => {
        const asb = e.target.closest('[data-add-sec-for]');
        if (asb) { openQuickAddSection(() => load(), +asb.dataset.addSecFor); return; }
        const acls = e.target.closest('[data-assign-cls]');
        if (acls) { openQuickAddAssignment(() => load(), { class_id: +acls.dataset.assignCls }); return; }
        const asec = e.target.closest('[data-assign-sec]');
        if (asec) { openQuickAddAssignment(() => load(), { section_id: +asec.dataset.assignSec }); return; }
        const atch = e.target.closest('[data-assign-tch]');
        if (atch) { openQuickAddAssignment(() => load(), { teacher_id: +atch.dataset.assignTch }); return; }
        const asub = e.target.closest('[data-assign-sub]');
        if (asub) { openQuickAddAssignment(() => load(), { subject_id: +asub.dataset.assignSub }); return; }
        const uor = e.target.closest('[data-office-roles]');
        if (uor && key === 'users') {
          const targetUser = items.find(i => i.id === +uor.dataset.officeRoles);
          if (targetUser) openEditOfficeRolesModal(targetUser, load);
          return;
        }
        const eb = e.target.closest('[data-edit]'), db = e.target.closest('[data-del]');
        if (eb) openForm(items.find(i => i.id === +eb.dataset.edit));
        if (db) {
          const it = items.find(i => i.id === +db.dataset.del);
          if (await confirmBox(`Delete ${cfg.singular.toLowerCase()}`, cfg.del(it))) {
            try { await api('DELETE', `${endpoint}/${it.id}`); toast(`${cfg.singular} deleted.`, 'success'); await load(); }
            catch (ex) { toast(ex.message, 'error'); }
          }
        }
      };
    }
    await load();
  }

  /* ------------------------------------------------------------------ TEACHER AREA (INDIVIDUAL CLASSES ONLY) */
  async function pageMy(el) {
    const d = await api('GET', '/api/my/dashboard');
    const { days, periods, break: brk, break2: brk2 } = state.meta;
    const first = d.teacher.name.replace(/^(Dr|Mr|Mrs|Ms)\.?\s+/i, '').split(' ')[0];
    const classes = d.classes || [];
    const summary = d.summary || {
      total_classes: d.cells.length,
      secondary_classes: 0,
      hs_classes: 0,
      sections_count: classes.length,
      free_periods: Math.max(0, days.length * periods.length - d.cells.length),
    };
    const cur = currentSlot();
    let di = cur.day, dayLabel = 'Today';
    if (di < 0 || di > 5) { di = 0; dayLabel = 'Monday (next working day)'; }

    let selectedSectionId = state.mySelectedSectionId && classes.some(c => c.section_id === state.mySelectedSectionId)
      ? state.mySelectedSectionId
      : null;

    const wingBadge = w => w === 'hs'
      ? '<span class="badge amber">HS (XI–XII)</span>'
      : '<span class="badge green">Secondary (VI–X)</span>';

    const periodInfo = pNo => periods.find(p => p.no === pNo) || { start: '', end: '' };

    const renderView = async () => {
      state.mySelectedSectionId = selectedSectionId;
      const wingSplit = (summary.secondary_classes || summary.hs_classes)
        ? ` · Secondary (VI–X): <b>${summary.secondary_classes}</b> · HS (XI–XII): <b>${summary.hs_classes}</b>`
        : '';

      const selectorBar = classes.length ? `
        <div class="card mt" style="padding:14px 16px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px">
            <div style="font-size:13px;font-weight:800;color:#1e293b">${ic('layers')} Select an Individual Class to Inspect</div>
            <span class="badge indigo">${classes.length} assigned class${classes.length === 1 ? '' : 'es'}</span>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap" id="my-class-pills">
            <button type="button" class="btn ${selectedSectionId === null ? 'btn-primary' : 'btn-ghost'} btn-sm" data-sel-sec="">
              ${ic('grid')} All My Classes (${classes.length})
            </button>
            ${classes.map(c => `
              <button type="button" class="btn ${selectedSectionId === c.section_id ? 'btn-primary' : 'btn-ghost'} btn-sm" data-sel-sec="${c.section_id}">
                ${esc(c.section_label)}
                <span class="badge ${selectedSectionId === c.section_id ? '' : (c.wing === 'hs' ? 'amber' : 'green')}" style="margin-left:4px;font-size:10.5px;padding:1px 6px">${c.scheduled_periods}/${c.total_periods}</span>
              </button>
            `).join('')}
          </div>
        </div>
      ` : '';

      let mainSectionHTML = '';

      if (selectedSectionId !== null) {
        // Fetch strictly isolated individual class data from backend
        const cls = await api('GET', `/api/my/class/${selectedSectionId}`);
        const sec = cls.section;
        const subs = {};
        cls.cells.forEach(c => { subs[c.subject] = c.color; });
        const byDay = days.map((dn, idx) => ({
          dayName: dn,
          dayIdx: idx,
          slots: cls.cells.filter(c => c.day === idx).sort((a, b) => a.period - b.period),
        })).filter(x => x.slots.length > 0);

        mainSectionHTML = `
          <div class="card mt">
            <div class="card-h">
              <div>
                <h3 style="margin-bottom:4px">
                  ${ic('book')} ${esc(sec.label)}
                  ${wingBadge(sec.wing)}
                  ${sec.stream ? `<span class="badge">${esc(sec.stream)}</span>` : ''}
                  ${sec.room ? `<span class="badge">${ic('pin')} ${esc(sec.room)}</span>` : ''}
                </h3>
                <p class="muted" style="margin:0;font-size:12.5px">
                  Showing <b>only your assigned periods</b> for <b>${esc(sec.label)}</b> (${cls.cells.length} scheduled period${cls.cells.length === 1 ? '' : 's'} / week).
                </p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button type="button" class="btn btn-ghost btn-sm" id="back-all-classes">← All My Classes</button>
              </div>
            </div>

            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">
              ${cls.assignments.map(a => `
                <div style="display:flex;align-items:center;gap:8px;padding:8px 12px;border-radius:10px;background:${a.color}14;border:1px solid ${a.color}40">
                  <span class="dot" style="background:${a.color}"></span>
                  <div>
                    <div style="font-weight:700;font-size:13px;color:#0f172a">${esc(a.subject)} <small class="muted">(${esc(a.code)})</small>${a.subject_type === 'Elective' ? ' <span class="badge amber" style="font-size:10px;padding:1px 6px">★ Elective</span>' : ''}</div>
                    <div style="font-size:11.5px;color:#475569">${a.scheduled}/${a.periods_per_week} periods scheduled / week</div>
                  </div>
                </div>
              `).join('')}
            </div>

            ${gridHTML(cls.cells, { kind: 'teacher', now: true })}

            <div class="legend">
              ${Object.entries(subs).map(([n, c]) => `<span class="chip" style="background:${c}1c;color:${c}"><span class="dot" style="background:${c}"></span>${esc(n)}</span>`).join('')}
              <span class="chip" style="background:#ecfdf5;color:#047857">${ic('clock')} Green outline = current period</span>
            </div>
          </div>

          <div class="card mt">
            <div class="card-h">
              <h3>${ic('clock')} Day-by-Day Schedule for ${esc(sec.label)}</h3>
              <span class="badge indigo">${cls.cells.length} period${cls.cells.length === 1 ? '' : 's'} / week</span>
            </div>
            ${byDay.length ? `
              <div class="grid g-2" style="gap:12px">
                ${byDay.map(dayObj => `
                  <div class="card" style="padding:12px 14px;background:#f8fafc;border-color:#e2e8f0">
                    <div style="font-weight:800;font-size:13.5px;color:#312e81;margin-bottom:8px">${esc(dayObj.dayName)}</div>
                    <div style="display:grid;gap:8px">
                      ${dayObj.slots.map(s => {
                        const pi = periodInfo(s.period);
                        return `
                          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border-radius:8px;background:#fff;border-left:3.5px solid ${s.color};box-shadow:0 1px 2px rgba(15,23,42,.04)">
                            <div>
                              <div style="font-weight:700;font-size:13px;color:#0f172a">${esc(s.subject)} <small class="muted">(${esc(s.code)})</small></div>
                              <div style="font-size:11.5px;color:#64748b">Period ${s.period} · ${esc(pi.start)} – ${esc(pi.end)}${s.room ? ` · ${esc(s.room)}` : ''}</div>
                            </div>
                            <span class="badge indigo">P${s.period}</span>
                          </div>
                        `;
                      }).join('')}
                    </div>
                  </div>
                `).join('')}
              </div>
            ` : `<div class="empty">${ic('calendar')}<h3>No periods scheduled yet for ${esc(sec.label)}</h3><p>Your Academic In-Charge has assigned this class to you, and periods will appear here once scheduled.</p></div>`}
          </div>
        `;
      } else {
        const map = {};
        d.cells.forEach(c => { map[`${c.day}-${c.period}`] = c; });
        const todays = periods.map(p => map[`${di}-${p.no}`]).filter(Boolean);
        const tl = periods.map(p => {
          const c = map[`${di}-${p.no}`];
          const isNow = cur.day === di && cur.period === p.no ? ' now' : '';
          let h = `<div class="tl-item"><div class="tl-time"><b>${p.start}</b>${p.end}</div>` + (c
            ? `<div class="tl-card${isNow}" style="--c:${c.color};--bg-c:${c.color}1c;cursor:pointer" data-open-sec="${c.section_id}" title="Click to view only ${esc(c.section_label)}"><b>${esc(c.subject)}</b><br><small class="muted">${esc(c.section_label)}${c.room ? ' · ' + esc(c.room) : ''} · Period ${p.no}</small></div>`
            : `<div class="tl-card free${isNow}">${ic('coffee')} Free period</div>`) + '</div>';
          if (p.no === brk.after) h += `<div class="tl-break">☕ ${esc(brk.label)} · ${brk.start} – ${brk.end}</div>`;
          if (brk2?.enabled && p.no === brk2.after && brk2.after !== brk.after) h += `<div class="tl-break">☕ ${esc(brk2.label)} · ${brk2.start} – ${brk2.end}</div>`;
          return h;
        }).join('');

        const stats = [
          ['My Weekly Periods', summary.total_classes, 'calendar', '#6366f1', 'linear-gradient(135deg,#6366f1,#8b5cf6)'],
          ['My Assigned Classes', summary.sections_count, 'grid', '#0ea5e9', 'linear-gradient(135deg,#0ea5e9,#06b6d4)'],
          ['Free Periods / Week', summary.free_periods, 'coffee', '#10b981', 'linear-gradient(135deg,#10b981,#059669)'],
        ];

        mainSectionHTML = `
          <div class="grid g-3 mt stagger">
            ${stats.map(([l, v, i, c, g]) => `<div class="card stat" style="--c:${c};--g:${g}"><div class="stat-ic">${ic(i)}</div><div><b data-count="${v}">0</b><span>${l}</span></div></div>`).join('')}
          </div>

          <div class="grid g-main mt">
            <div class="card">
              <div class="card-h">
                <h3>${ic('book')} My Individual Classes</h3>
                <span class="badge indigo">${classes.length} class${classes.length === 1 ? '' : 'es'}</span>
              </div>
              ${classes.length ? `
                <div class="grid" style="gap:12px">
                  ${classes.map(c => {
                    const accent = c.subjects[0]?.color || '#4f46e5';
                    return `
                      <div class="class-card" data-open-sec="${c.section_id}" style="background:linear-gradient(135deg, ${accent}, ${accent}cc);cursor:pointer" title="Click to view only ${esc(c.section_label)}">
                        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px">
                          <b style="font-size:16px">${esc(c.section_label)}</b>
                          <span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:99px;background:rgba(255,255,255,.22)">${esc(c.wing === 'hs' ? 'HS (XI–XII)' : 'Secondary (VI–X)')}</span>
                        </div>
                        <small style="opacity:.92">${c.subjects.map(s => `${esc(s.subject)} (${s.scheduled}/${s.periods_per_week})`).join(' · ')}</small>
                        <div class="cc-meta" style="margin-top:8px">
                          <span>${ic('calendar')} ${c.scheduled_periods}/${c.total_periods} periods/wk</span>
                          <span>${ic('pin')} ${esc(c.room || 'No room')}${c.stream ? ' · ' + esc(c.stream) : ''}</span>
                        </div>
                      </div>
                    `;
                  }).join('')}
                </div>
              ` : `<div class="empty">${ic('book')}<h3>No classes assigned yet</h3><p>Once your Academic In-Charge assigns classes to you, only your individual classes will appear here.</p></div>`}
            </div>

            <div class="card">
              <div class="card-h">
                <h3>${ic('clock')} ${dayLabel}'s Classes <small class="muted" style="font-weight:500">· ${days[di]}</small></h3>
                <span class="badge indigo">${todays.length} period${todays.length === 1 ? '' : 's'}</span>
              </div>
              <div class="timeline">${tl}</div>
            </div>
          </div>
        `;
      }

      el.innerHTML = `
        <div class="hero">
          <div>
            <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;opacity:.85;margin-bottom:4px">${esc(state.meta.school)}</div>
            <h2>${greeting()}, ${esc(first)} <span class="wave">👋</span></h2>
            <p>
              ${d.teacher.department ? `Department: <b>${esc(d.teacher.department)}</b> · ` : ''}
              You are assigned to <b>${summary.sections_count}</b> individual class${summary.sections_count === 1 ? '' : 'es'} (${summary.total_classes} weekly periods${wingSplit}).
            </p>
          </div>
          <div class="hero-actions">
            <a class="btn btn-ghost" href="#/my-timetable">${ic('calendar')} My Weekly Timetable</a>
            <button class="btn btn-ghost" id="my-hero-xlsx">${ic('download')} My Excel</button>
            <button class="btn btn-ghost" id="my-hero-pdf">${ic('download')} My PDF</button>
          </div>
        </div>
        ${selectorBar}
        ${mainSectionHTML}
      `;

      $$('[data-count]', el).forEach(b => countUp(b, +b.dataset.count));
      $('#my-hero-xlsx', el).onclick = e => download(`/api/export/teacher/${d.teacher.id}`, e.currentTarget);
      $('#my-hero-pdf', el).onclick = e => download(`/api/export/pdf/teacher/${d.teacher.id}`, e.currentTarget);

      $$('[data-sel-sec]', el).forEach(btn => {
        btn.onclick = () => {
          selectedSectionId = btn.dataset.selSec ? +btn.dataset.selSec : null;
          renderView();
        };
      });
      $$('[data-open-sec]', el).forEach(card => {
        card.onclick = () => {
          selectedSectionId = +card.dataset.openSec;
          renderView();
        };
      });
      const backBtn = $('#back-all-classes', el);
      if (backBtn) backBtn.onclick = () => { selectedSectionId = null; renderView(); };
    };

    await renderView();
  }

  async function pageMyTimetable(el) {
    const d = await api('GET', '/api/my/dashboard');
    const classes = d.classes || [];
    let filterSid = state.mySelectedSectionId && classes.some(c => c.section_id === state.mySelectedSectionId)
      ? state.mySelectedSectionId
      : '';

    const draw = () => {
      const filteredCells = filterSid
        ? d.cells.filter(c => c.section_id === +filterSid)
        : d.cells;
      const activeCls = filterSid ? classes.find(c => c.section_id === +filterSid) : null;
      const subs = {};
      filteredCells.forEach(c => { subs[c.subject] = c.color; });

      el.innerHTML = `<div class="card"><div class="card-h">
          <h3>${ic('calendar')} ${esc(d.teacher.name)} — ${activeCls ? esc(activeCls.section_label) : 'My Weekly Timetable'}</h3>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${classes.length ? `
              <select class="select" id="my-tt-class-filter" aria-label="Filter by individual class">
                <option value="">All My Classes (${d.cells.length} periods)</option>
                ${classes.map(c => `<option value="${c.section_id}" ${String(filterSid) === String(c.section_id) ? 'selected' : ''}>${esc(c.section_label)} (${c.scheduled_periods} periods)</option>`).join('')}
              </select>
            ` : ''}
            <button class="btn btn-success" id="my-xlsx">${ic('download')} Download Excel</button>
            <button class="btn btn-primary" id="my-pdf">${ic('download')} Download PDF</button>
          </div></div>
          ${gridHTML(filteredCells, { kind: 'teacher', now: true })}
          <div class="legend">${Object.entries(subs).map(([n, c]) => `<span class="chip" style="background:${c}1c;color:${c}"><span class="dot" style="background:${c}"></span>${esc(n)}</span>`).join('')}
          <span class="chip" style="background:#ecfdf5;color:#047857">${ic('clock')} Green outline = current period</span></div></div>`;

      const sel = $('#my-tt-class-filter', el);
      if (sel) {
        sel.onchange = () => {
          filterSid = sel.value;
          state.mySelectedSectionId = filterSid ? +filterSid : null;
          draw();
        };
      }
      $('#my-xlsx', el).onclick = e => download(`/api/export/teacher/${d.teacher.id}`, e.currentTarget);
      $('#my-pdf', el).onclick = e => download(`/api/export/pdf/teacher/${d.teacher.id}`, e.currentTarget);
    };

    draw();
  }

  /* ------------------------------------------------------------------ HS ENGINE (CLASSES XI–XII · ASSEB DIV-II) */
  async function pageHsEngine(el) {
    const hsState = state.hs || (state.hs = { streamId: null, tab: 'setup', viewMode: 'section', genId: null });
    const canWrite = can(EDITORS) && (!state.user?.wing || state.user.wing === 'all' || state.user.wing === 'hs');

    let ov = await api('GET', '/api/hs/overview');
    if (!hsState.streamId && ov.streams.length) hsState.streamId = ov.streams[0].id;
    let ws = hsState.streamId ? await api('GET', `/api/hs/stream/${hsState.streamId}/workspace`) : null;

    const reloadAll = async () => {
      ov = await api('GET', '/api/hs/overview');
      if (!ov.streams.some(s => s.id === hsState.streamId)) hsState.streamId = ov.streams[0]?.id || null;
      ws = hsState.streamId ? await api('GET', `/api/hs/stream/${hsState.streamId}/workspace`) : null;
      await render();
    };

    const openCreateStreamModal = () => {
      modal({
        title: 'Create Custom HS Stream',
        icon: 'layers',
        body: `
          <div class="form-grid">
            <div class="fg full"><label>Stream Name <span class="req">*</span></label><input name="stream_name" required placeholder="e.g. Vocational / Fine Arts / Humanities Plus"></div>
            <div class="fg"><label>Theme Colour</label><input name="color" type="color" value="#4338ca"></div>
            <div class="fg"><label>Institutional Rule Profile</label>
              <select name="rule_profile_id">
                ${ov.profiles.map(p => `<option value="${p.id}">${esc(p.profile_name)}</option>`).join('')}
              </select>
            </div>
            <div class="fg full"><label>Description</label><input name="description" placeholder="Stream notes or curriculum scope"></div>
          </div>`,
        onSubmit: async form => {
          const d = formData(form);
          const r = await api('POST', '/api/hs/streams', d);
          hsState.streamId = r.id;
          toast(`Stream ${r.stream_name} created.`, 'success');
          await reloadAll();
        },
      });
    };

    const openAddHsSectionModal = () => {
      modal({
        title: `Add HS Section to ${esc(ws.stream.stream_name)}`,
        icon: 'grid',
        body: `
          <div class="form-grid">
            <div class="fg"><label>Class Level <span class="req">*</span></label>
              <select name="class_name" required>
                <option value="Class XI">Class XI (HS 1st Year)</option>
                <option value="Class XII">Class XII (HS 2nd Year)</option>
              </select>
            </div>
            <div class="fg"><label>Section Name <span class="req">*</span></label><input name="section_name" required placeholder="A" value="A"></div>
            <div class="fg"><label>Student Count</label><input name="student_count" type="number" min="1" max="300" value="45"></div>
            <div class="fg"><label>Preferred Room</label>
              <select name="preferred_room_id">
                <option value="">Auto-select room</option>
                ${ov.rooms.map(r => `<option value="${r.id}">${esc(r.room_name)} (${esc(r.room_type)} · Cap ${r.capacity})</option>`).join('')}
              </select>
            </div>
            <div class="fg full"><label>Class Teacher</label>
              <select name="class_teacher_id">
                <option value="">None / Assign later</option>
                ${ov.teachers.map(t => `<option value="${t.id}">${esc(t.name)} (${esc(t.department || 'Faculty')})</option>`).join('')}
              </select>
            </div>
          </div>`,
        onSubmit: async form => {
          const d = formData(form);
          await api('POST', '/api/hs/sections', { ...d, stream_id: hsState.streamId });
          toast('Higher Secondary section saved & linked to stream.', 'success');
          await reloadAll();
        },
      });
    };

    const openAddHsSubjectModal = () => {
      if (!ws.sections.length) {
        return toast('Add at least one HS Section to this stream before adding subjects.', 'warn');
      }
      modal({
        title: `Add Subject to ${esc(ws.stream.stream_name)} Stream`,
        icon: 'book',
        size: 'lg',
        body: `
          <div class="card" style="padding:10px 14px;margin-bottom:12px;background:var(--primary-50);border-color:var(--primary-100);font-size:12.5px">
            <b>Stream Lock Active:</b> Subjects added here belong strictly to <b>${esc(ws.stream.stream_name)}</b>. Subject category (<b>Core / Elective / Skilled</b>) must be selected explicitly and is never guessed from the subject name.
          </div>
          <div class="form-grid">
            <div class="fg"><label>Class &amp; Section <span class="req">*</span></label>
              <select name="section_id" id="hs-sub-sec" required>
                ${ws.sections.map(s => `<option value="${s.id}">${esc(s.section_label)} (${s.student_count} students)</option>`).join('')}
              </select>
            </div>
            <div class="fg"><label>Subject Name <span class="req">*</span></label>
              <input name="subject_name" required list="hs-sub-list" placeholder="e.g. English, Political Science, Physics, IT/Tourism">
              <datalist id="hs-sub-list">
                ${ov.subjects.map(s => `<option value="${esc(s.name)}"></option>`).join('')}
              </datalist>
            </div>
            <div class="fg full"><label>Subject Category (Required — Explicit Selection) <span class="req">*</span></label>
              <div class="radio-group" style="grid-template-columns:repeat(3,minmax(0,1fr))">
                <label class="radio-opt"><input type="radio" name="subject_category" value="CORE" required><span><strong>CORE</strong><small>Compulsory whole-section</small></span></label>
                <label class="radio-opt" data-val="Elective"><input type="radio" name="subject_category" value="ELECTIVE" required><span><strong>ELECTIVE</strong><small>Stream elective / group</small></span></label>
                <label class="radio-opt"><input type="radio" name="subject_category" value="SKILLED" required><span><strong>SKILLED</strong><small>Skill / vocational subject</small></span></label>
              </div>
            </div>
            <div class="fg"><label>Assigned Teacher <span class="req">*</span></label>
              <select name="teacher_id" required>
                <option value="">Select eligible teacher…</option>
                ${ov.teachers.map(t => `<option value="${t.id}">${esc(t.name)} (Max ${t.max_weekly_periods}/wk · Sec load: ${t.secondary_load})</option>`).join('')}
              </select>
            </div>
            <div class="fg"><label>Weekly Periods <span class="req">*</span></label>
              <input name="weekly_periods" type="number" min="1" max="20" value="5" required>
            </div>
            <div class="fg"><label>Class Teacher of this Section?</label>
              <select name="class_teacher_assignment">
                <option value="0">No</option>
                <option value="1">Yes — Class Teacher</option>
              </select>
            </div>
            <div class="fg"><label>Elective Group (for simultaneous Elective Blocks)</label>
              <select name="elective_group_id" id="hs-sub-eg">
                <option value="">Whole Section (No Elective Group)</option>
                ${ws.elective_groups.map(eg => `<option value="${eg.id}">${esc(eg.section_label)} · ${esc(eg.group_name)} [${esc(eg.compatible_block_id)}]</option>`).join('')}
              </select>
            </div>
            <div class="fg"><label>Practical / Laboratory Requirement</label>
              <select name="prac_mode" id="hs-prac-mode">
                <option value="none">None (Theory Only)</option>
                <option value="practical">Practical (No Lab Room)</option>
                <option value="lab">Laboratory Required (2-Period Block)</option>
              </select>
            </div>
            <div class="fg"><label>Practical Periods / Week</label>
              <input name="practical_periods" id="hs-prac-cnt" type="number" min="0" max="10" value="0">
            </div>
            <div class="fg"><label>Preferred Room / Laboratory</label>
              <select name="preferred_room_id">
                <option value="">Auto-assign eligible room/lab</option>
                ${ov.rooms.map(r => `<option value="${r.id}">${esc(r.room_name)} (${esc(r.room_type)} · Cap ${r.capacity})</option>`).join('')}
              </select>
            </div>
            <div class="fg"><label>Additional Notes / Constraints</label>
              <input name="notes" placeholder="e.g. Morning preferred, avoid Period 8">
            </div>
          </div>`,
        onOpen: form => {
          const pm = $('#hs-prac-mode', form);
          const pc = $('#hs-prac-cnt', form);
          pm.onchange = () => { if (pm.value === 'lab' && +pc.value === 0) pc.value = 2; };
        },
        onSubmit: async form => {
          const d = formData(form);
          if (!d.subject_category) throw new Error('Please explicitly choose a Subject Category: CORE, ELECTIVE, or SKILLED.');
          const pm = d.prac_mode || 'none';
          await api('POST', '/api/hs/assignments', {
            stream_id: hsState.streamId,
            section_id: +d.section_id,
            subject_name: d.subject_name,
            subject_category: d.subject_category,
            teacher_id: +d.teacher_id,
            weekly_periods: +d.weekly_periods,
            class_teacher_assignment: d.class_teacher_assignment === '1',
            elective_group_id: d.elective_group_id ? +d.elective_group_id : null,
            practical_required: pm !== 'none',
            lab_required: pm === 'lab',
            double_period_required: pm === 'lab' && +d.practical_periods >= 2,
            practical_periods: +d.practical_periods || 0,
            preferred_room_id: d.preferred_room_id ? +d.preferred_room_id : null,
            notes: d.notes || '',
          });
          toast('Subject assignment added to stream.', 'success');
          await reloadAll();
        },
      });
    };

    const openElectiveGroupModal = () => {
      if (!ws.sections.length) return toast('Add a section to this stream first.', 'warn');
      modal({
        title: 'Create Compatible Elective Group / Block',
        icon: 'grid',
        body: `
          <p class="muted" style="margin:0 0 12px;font-size:12.5px">Subjects assigned to groups sharing the same <b>Compatible Block ID</b> (e.g. <code>BLOCK-1</code>) can run simultaneously in the same period without student clashes.</p>
          <div class="form-grid">
            <div class="fg"><label>Section <span class="req">*</span></label>
              <select name="section_id" required>${ws.sections.map(s => `<option value="${s.id}">${esc(s.section_label)}</option>`).join('')}</select>
            </div>
            <div class="fg"><label>Group Name <span class="req">*</span></label><input name="group_name" required placeholder="e.g. Elective Group A"></div>
            <div class="fg"><label>Compatible Block ID <span class="req">*</span></label><input name="compatible_block_id" required value="BLOCK-1" placeholder="BLOCK-1"></div>
            <div class="fg"><label>Student Count</label><input name="student_count" type="number" min="1" max="300" value="30"></div>
          </div>`,
        onSubmit: async form => {
          const d = formData(form);
          await api('POST', '/api/hs/elective-groups', { ...d, stream_id: hsState.streamId });
          toast('Elective group created.', 'success');
          await reloadAll();
        },
      });
    };

    const openTeacherMatrixModal = t => {
      const D = ov.days || ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
      const P = ov.periods || [];
      const avMap = { ...(t.availability || {}) };
      modal({
        title: `Teacher Workload & Availability — ${esc(t.name)}`,
        icon: 'users',
        size: 'lg',
        body: `
          <div class="form-grid" style="margin-bottom:14px">
            <div class="fg"><label>Max Weekly Periods</label><input id="ht-wk" type="number" min="1" max="48" value="${t.max_weekly_periods}"></div>
            <div class="fg"><label>Max Daily Periods</label><input id="ht-day" type="number" min="1" max="8" value="${t.max_daily_periods}"></div>
            <div class="fg"><label>Max Consecutive Periods</label><input id="ht-con" type="number" min="1" max="8" value="${t.max_consecutive_periods}"></div>
            <div class="fg"><label>Secondary (VI–X) Locked Periods</label><input disabled value="${t.secondary_load} periods/week"></div>
          </div>
          <p class="muted" style="margin:0 0 8px;font-size:12px">Click cells below to cycle: <b>✓ Available</b> → <b>✗ Unavailable (Hard)</b> → <b>★ Preferred (Soft)</b></p>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Day</th>${P.map(p => `<th style="text-align:center">P${p.no}</th>`).join('')}</tr></thead>
              <tbody>
                ${D.map((dn, di) => `<tr><td><strong>${esc(dn.slice(0, 3))}</strong></td>${P.map(p => {
                  const k = `${di}-${p.no}`;
                  const cur = avMap[k] || { available: true, preferred: false };
                  const lbl = !cur.available ? '✗' : (cur.preferred ? '★' : '✓');
                  const cls = !cur.available ? 'red' : (cur.preferred ? 'amber' : 'green');
                  return `<td style="text-align:center;padding:4px"><button type="button" class="badge ${cls} ht-av-btn" data-k="${k}" style="cursor:pointer;border:0;min-width:30px;justify-content:center">${lbl}</button></td>`;
                }).join('')}</tr>`).join('')}
              </tbody>
            </table>
          </div>`,
        onOpen: form => {
          $$('.ht-av-btn', form).forEach(btn => {
            btn.onclick = () => {
              const k = btn.dataset.k;
              const cur = avMap[k] || { available: true, preferred: false };
              if (cur.available && !cur.preferred) avMap[k] = { available: false, preferred: false };
              else if (!cur.available) avMap[k] = { available: true, preferred: true };
              else avMap[k] = { available: true, preferred: false };
              const nxt = avMap[k];
              btn.textContent = !nxt.available ? '✗' : (nxt.preferred ? '★' : '✓');
              btn.className = `badge ${!nxt.available ? 'red' : (nxt.preferred ? 'amber' : 'green')} ht-av-btn`;
            };
          });
        },
        onSubmit: async form => {
          await api('PUT', `/api/hs/teacher-config/${t.id}`, {
            max_weekly_periods: +$('#ht-wk', form).value,
            max_daily_periods: +$('#ht-day', form).value,
            max_consecutive_periods: +$('#ht-con', form).value,
            availability: avMap,
          });
          toast(`Saved availability & workload limits for ${t.name}.`, 'success');
          await reloadAll();
        },
      });
    };

    async function render() {
      const streams = ov.streams || [];
      const curStream = ws?.stream;
      const diag = ws?.diagnostics;
      const gens = ws?.generations || [];
      if (!hsState.genId && gens.length) hsState.genId = gens[0].id;
      if (hsState.genId && !gens.some(g => g.id === hsState.genId)) hsState.genId = gens[0]?.id || null;

      let genDetail = null;
      if (hsState.tab === 'viewer' && hsState.genId) {
        genDetail = await api('GET', `/api/hs/generations/${hsState.genId}`);
      }

      const statusBadge = s => s === 'VALID' ? 'green' : (s === 'WARNING' ? 'amber' : 'red');

      el.innerHTML = `
        <div class="card" style="margin-bottom:16px">
          <div class="card-h">
            <div>
              <h3>${ic('zap')} Step 1: Select Higher Secondary Stream <span class="badge indigo">Session ${esc(ov.session?.session_name || '2026–27')}</span></h3>
              <small class="muted">ASSEB Division-II (formerly AHSEC) · Stream-isolated configuration &amp; configurable institutional rule profiles</small>
            </div>
            ${canWrite ? `<button class="btn btn-ghost btn-sm" id="hs-new-stream">${ic('plus')} Custom Stream</button>` : ''}
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:12px">
            ${streams.map(st => {
              const active = st.id === hsState.streamId;
              return `<button type="button" class="wb-brush ${active ? 'active' : ''}" data-hs-stream="${st.id}" style="--bc:${st.color};padding:12px 14px">
                <div class="wb-b-top">
                  <strong>${esc(st.stream_name)}${st.is_custom ? ' <span class="badge" style="font-size:10px">Custom</span>' : ''}</strong>
                  ${st.latest_version ? `<span class="badge green" style="font-size:10px">v${st.latest_version} · ${esc(st.latest_status)}</span>` : `<span class="badge" style="font-size:10px">Draft</span>`}
                </div>
                <div class="wb-b-teacher">${esc(st.description || '')}</div>
                <div class="wb-b-meta"><span>${st.section_count} sections · ${st.assignment_count} subjects</span></div>
              </button>`;
            }).join('')}
          </div>
        </div>

        ${curStream ? `
          <div class="toolbar">
            <div class="tabs" id="hs-subtabs">
              <button data-htab="setup" class="${hsState.tab === 'setup' ? 'active' : ''}">${ic('layers')} 1. Setup &amp; Rules</button>
              <button data-htab="subjects" class="${hsState.tab === 'subjects' ? 'active' : ''}">${ic('book')} 2. Subjects &amp; Electives</button>
              <button data-htab="resources" class="${hsState.tab === 'resources' ? 'active' : ''}">${ic('users')} 3. Rooms &amp; Teachers</button>
              <button data-htab="generate" class="${hsState.tab === 'generate' ? 'active' : ''}">${ic('wand')} 4. Validate &amp; Generate</button>
              <button data-htab="viewer" class="${hsState.tab === 'viewer' ? 'active' : ''}">${ic('calendar')} 5. Viewer &amp; Versions (${gens.length})</button>
            </div>
            <div class="spacer"></div>
            <span class="badge ${statusBadge(diag?.status)}">${diag?.status === 'VALID' ? '🟢 Config Valid' : diag?.status === 'WARNING' ? '🟡 Warnings' : '🔴 Action Needed'}</span>
          </div>

          <div id="hs-tab-body"></div>
        ` : '<div class="card empty">Create or select a stream to begin.</div>'}
      `;

      const newStBtn = $('#hs-new-stream', el);
      if (newStBtn) newStBtn.onclick = openCreateStreamModal;
      $$('[data-hs-stream]', el).forEach(b => {
        b.onclick = async () => {
          hsState.streamId = +b.dataset.hsStream;
          hsState.genId = null;
          await reloadAll();
        };
      });
      $$('#hs-subtabs button', el).forEach(b => {
        b.onclick = async () => {
          hsState.tab = b.dataset.htab;
          await render();
        };
      });

      const body = $('#hs-tab-body', el);
      if (!body || !ws) return;

      if (hsState.tab === 'setup') {
        body.innerHTML = `
          <div class="grid g-2">
            <div class="card">
              <div class="card-h"><h3>${ic('grid')} ${esc(curStream.stream_name)} Sections (HS 1st &amp; 2nd Year)</h3>${canWrite ? `<button class="btn btn-primary btn-sm" id="hs-add-sec">${ic('plus')} Add Section</button>` : ''}</div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Class &amp; Section</th><th>Students</th><th>Class Teacher</th></tr></thead>
                  <tbody>
                    ${ws.sections.map(s => `<tr><td><strong>${esc(s.section_label)}</strong></td><td>${s.student_count}</td><td>${s.class_teacher_name ? `<span class="badge amber">★ ${esc(s.class_teacher_name)}</span>` : '<span class="muted">—</span>'}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No sections in this stream yet. Click Add Section.</td></tr>'}
                  </tbody>
                </table>
              </div>
              <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line)">
                <label style="font-weight:700;font-size:13px;display:block;margin-bottom:6px">Institutional Rule Profile (Configurable — Not Hard-Coded)</label>
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <select id="hs-prof-sel" class="select" style="flex:1" ${!canWrite ? 'disabled' : ''}>
                    ${ov.profiles.map(p => `<option value="${p.id}" ${p.id === curStream.rule_profile_id ? 'selected' : ''}>${esc(p.profile_name)}</option>`).join('')}
                  </select>
                  ${canWrite ? `<button class="btn btn-ghost btn-sm" id="hs-save-prof">Apply Profile</button>` : ''}
                </div>
              </div>
            </div>

            <div class="card">
              <div class="card-h"><h3>${ic('clipboard')} ASSEB Division-II Rules Library</h3></div>
              <div class="list">
                ${ov.rules_library.map(r => `
                  <div class="list-item" style="flex-direction:column;align-items:flex-start;gap:4px">
                    <div style="display:flex;justify-content:space-between;width:100%;gap:8px;flex-wrap:wrap">
                      <strong>${esc(r.title)}</strong>
                      <span class="badge ${r.rule_status.includes('Official') ? 'indigo' : r.rule_status.includes('Institutional') ? 'amber' : 'green'}">${esc(r.rule_status)}</span>
                    </div>
                    <small class="muted">${esc(r.authority)} · Effective: ${esc(r.effective_date || '—')} · Source: ${esc(r.source_document || '—')}</small>
                    <p style="margin:2px 0 0;font-size:12.5px;color:var(--ink-2)">${esc(r.summary)}</p>
                  </div>
                `).join('')}
              </div>
            </div>
          </div>`;
        const addSec = $('#hs-add-sec', body);
        if (addSec) addSec.onclick = openAddHsSectionModal;
        const saveProf = $('#hs-save-prof', body);
        if (saveProf) saveProf.onclick = async () => {
          await api('PUT', `/api/hs/streams/${hsState.streamId}`, { rule_profile_id: +$('#hs-prof-sel', body).value });
          toast('Rule profile updated for stream.', 'success');
          await reloadAll();
        };
      } else if (hsState.tab === 'subjects') {
        body.innerHTML = `
          <div class="card" style="margin-bottom:16px">
            <div class="card-h">
              <h3>${ic('book')} ${esc(curStream.stream_name)} Subject Assignments (Explicit CORE / ELECTIVE / SKILLED)</h3>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                ${canWrite ? `<button class="btn btn-ghost btn-sm" id="hs-add-eg">${ic('grid')} + Elective Block Group</button><button class="btn btn-primary btn-sm" id="hs-add-sub">${ic('plus')} Add Subject Assignment</button>` : ''}
              </div>
            </div>
            <div class="table-wrap">
              <table class="tbl">
                <thead><tr><th>Section</th><th>Subject</th><th>Category</th><th>Teacher</th><th>Wk Periods</th><th>Practical / Lab</th><th>Elective Group</th><th></th></tr></thead>
                <tbody>
                  ${ws.assignments.map(a => `
                    <tr>
                      <td><strong>${esc(a.section_label)}</strong></td>
                      <td><span class="chip" style="background:${a.subject_color}1c;color:${a.subject_color}"><span class="dot" style="background:${a.subject_color}"></span>${esc(a.subject_name)}</span></td>
                      <td><span class="badge ${a.subject_category === 'CORE' ? 'indigo' : a.subject_category === 'ELECTIVE' ? 'amber' : 'green'}">${esc(a.subject_category)}</span></td>
                      <td>${esc(a.teacher_name)}${a.class_teacher_assignment ? ' <span class="badge amber" style="font-size:10px">★ CT</span>' : ''}</td>
                      <td><b>${a.weekly_periods}</b></td>
                      <td>${a.lab_required ? `<span class="badge indigo">Lab (${a.practical_periods}p · ${a.double_period_required ? '2p Block' : '1p'})</span>` : a.practical_required ? `<span class="badge">Prac (${a.practical_periods}p)</span>` : '<span class="muted">Theory</span>'}</td>
                      <td>${a.elective_group_name ? `<span class="badge amber">${esc(a.elective_group_name)} [${esc(a.compatible_block_id)}]</span>` : '<span class="muted">Whole Section</span>'}</td>
                      <td class="actions">${canWrite ? `<button class="icon-btn danger" data-del-hsa="${a.id}" title="Remove">${ic('trash')}</button>` : ''}</td>
                    </tr>
                  `).join('') || '<tr><td colspan="8" class="muted">No subjects configured for this stream yet. Click <b>Add Subject Assignment</b>.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>`;
        const addSub = $('#hs-add-sub', body);
        if (addSub) addSub.onclick = openAddHsSubjectModal;
        const addEg = $('#hs-add-eg', body);
        if (addEg) addEg.onclick = openElectiveGroupModal;
        $$('[data-del-hsa]', body).forEach(b => {
          b.onclick = async () => {
            await api('DELETE', `/api/hs/assignments/${b.dataset.delHsa}`);
            toast('Assignment removed.', 'success');
            await reloadAll();
          };
        });
      } else if (hsState.tab === 'resources') {
        body.innerHTML = `
          <div class="grid g-2">
            <div class="card">
              <div class="card-h"><h3>${ic('pin')} Rooms &amp; Laboratories</h3>${canWrite ? `<button class="btn btn-primary btn-sm" id="hs-add-room">${ic('plus')} Add Room / Lab</button>` : ''}</div>
              <div class="table-wrap">
                <table class="tbl">
                  <thead><tr><th>Room / Lab</th><th>Type</th><th>Capacity</th><th></th></tr></thead>
                  <tbody>
                    ${ov.rooms.map(r => `<tr><td><strong>${esc(r.room_name)}</strong></td><td><span class="badge ${r.room_type === 'Laboratory' ? 'indigo' : ''}">${esc(r.room_type)}</span></td><td>${r.capacity}</td><td class="actions">${canWrite ? `<button class="icon-btn danger" data-del-room="${r.id}">${ic('trash')}</button>` : ''}</td></tr>`).join('')}
                  </tbody>
                </table>
              </div>
            </div>
            <div class="card">
              <div class="card-h"><h3>${ic('users')} Teacher Workload Limits &amp; Availability Matrix</h3></div>
              <div class="table-wrap" style="max-height:420px;overflow-y:auto">
                <table class="tbl">
                  <thead><tr><th>Teacher</th><th>Max Wk / Day / Consec</th><th>VI–X Load</th><th></th></tr></thead>
                  <tbody>
                    ${ov.teachers.map(t => `<tr><td><strong>${esc(t.name)}</strong><br><small class="muted">${esc(t.department || 'Faculty')}</small></td><td><span class="badge indigo">${t.max_weekly_periods} wk · ${t.max_daily_periods}/day · ≤${t.max_consecutive_periods} streak</span></td><td><span class="badge">${t.secondary_load}</span></td><td class="actions">${canWrite ? `<button class="btn btn-ghost btn-sm" data-edit-ht="${t.id}">Matrix</button>` : ''}</td></tr>`).join('')}
                  </tbody>
                </table>
              </div>
            </div>
          </div>`;
        const addRoom = $('#hs-add-room', body);
        if (addRoom) addRoom.onclick = () => modal({
          title: 'Add Room or Laboratory',
          icon: 'pin',
          body: `<div class="form-grid">
            <div class="fg full"><label>Room / Lab Name <span class="req">*</span></label><input name="room_name" required placeholder="e.g. HS Room 104 or Biotechnology Lab"></div>
            <div class="fg"><label>Type</label><select name="room_type"><option value="Classroom">Classroom</option><option value="Laboratory">Laboratory</option></select></div>
            <div class="fg"><label>Capacity</label><input name="capacity" type="number" min="5" max="300" value="50"></div>
          </div>`,
          onSubmit: async form => {
            await api('POST', '/api/hs/rooms', formData(form));
            toast('Room/Lab added.', 'success');
            await reloadAll();
          },
        });
        $$('[data-del-room]', body).forEach(b => {
          b.onclick = async () => { await api('DELETE', `/api/hs/rooms/${b.dataset.delRoom}`); await reloadAll(); };
        });
        $$('[data-edit-ht]', body).forEach(b => {
          const t = ov.teachers.find(x => x.id === +b.dataset.editHt);
          if (t) b.onclick = () => openTeacherMatrixModal(t);
        });
      } else if (hsState.tab === 'generate') {
        const errs = diag?.errors || [];
        const warns = diag?.warnings || [];
        body.innerHTML = `
          <div class="card">
            <div class="card-h">
              <div>
                <h3>${ic('wand')} Pre-Generation Configuration Diagnostics &amp; 1-Click Constraint Solver</h3>
                <small class="muted">Layer 1 Static Validation · Layer 2 Capacity Analysis · Constraint Optimization · Independent Post-Generation Audit</small>
              </div>
              ${canWrite ? `<button class="btn btn-primary btn-lg" id="hs-run-gen" ${!diag?.can_generate ? 'disabled' : ''}>${ic('zap')} GENERATE TIMETABLE — ONE CLICK</button>` : ''}
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">
              <span class="badge indigo">Stream: ${esc(curStream.stream_name)}</span>
              <span class="badge">Sections: ${diag?.summary?.sections_count || 0}</span>
              <span class="badge">Assignments: ${diag?.summary?.assignments_count || 0}</span>
              <span class="badge">Teachers: ${diag?.summary?.teachers_involved || 0}</span>
              <span class="badge ${statusBadge(diag?.status)}">${errs.length} Hard Errors · ${warns.length} Warnings</span>
            </div>
            ${errs.length ? `<div style="display:grid;gap:8px;margin-bottom:14px">${errs.map(e => `
              <div style="padding:11px 14px;border-radius:11px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px">
                <strong>${ic('alert')} [${esc(e.layer)}] ${esc(e.title)} — ${esc(e.affected)}</strong>
                ${e.details ? `<div style="margin-top:2px">${esc(e.details)}</div>` : ''}
                <div style="margin-top:4px;font-size:12px;color:#7f1d1d"><b>Suggested Resolution:</b> ${esc(e.suggestion)}</div>
              </div>`).join('')}</div>` : `<div style="padding:12px 14px;border-radius:11px;background:#ecfdf5;border:1px solid #a7f3d0;color:#065f46;font-size:13px;margin-bottom:14px"><b>${ic('check')} All Hard Constraints &amp; Capacity Checks Passed!</b> Ready for 1-click constraint optimization.</div>`}
            ${warns.length ? `<div style="display:grid;gap:8px">${warns.map(w => `
              <div style="padding:10px 14px;border-radius:11px;background:#fffbeb;border:1px solid #fde68a;color:#92400e;font-size:12.5px">
                <strong>${ic('info')} [${esc(w.layer)}] ${esc(w.title)} — ${esc(w.affected)}</strong>
                ${w.details ? `<div>${esc(w.details)}</div>` : ''}
                <div style="margin-top:2px;font-size:12px">${esc(w.suggestion)}</div>
              </div>`).join('')}</div>` : ''}
            <div id="hs-gen-result" style="margin-top:16px"></div>
          </div>`;
        const runBtn = $('#hs-run-gen', body);
        if (runBtn) {
          runBtn.onclick = async () => {
            runBtn.disabled = true;
            runBtn.innerHTML = `${ic('wand')} Solving Constraints &amp; Optimizing…`;
            try {
              const r = await api('POST', `/api/hs/stream/${hsState.streamId}/generate`, {});
              if (r.status === 'SUCCESS') {
                hsState.genId = r.generation_id;
                toast(`Generated Version ${r.generation_number} (${r.entries_count} slots · ${r.solve_ms} ms · ${r.solver_status})!`, 'success', 4500);
                hsState.tab = 'viewer';
                await reloadAll();
              } else {
                const box = $('#hs-gen-result', body);
                box.innerHTML = (r.errors || []).map(e => `
                  <div style="padding:11px 14px;border-radius:11px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:13px;margin-bottom:8px">
                    <strong>${ic('alert')} ${esc(e.title)} — ${esc(e.affected)}</strong>
                    <div style="margin-top:4px;font-size:12px"><b>Suggested Resolution:</b> ${esc(e.suggestion)}</div>
                  </div>`).join('');
                toast('Generation blocked due to hard constraint conflicts — see diagnostics below.', 'error', 5000);
              }
            } finally {
              runBtn.disabled = false;
              runBtn.innerHTML = `${ic('zap')} GENERATE TIMETABLE — ONE CLICK`;
            }
          };
        }
      } else if (hsState.tab === 'viewer') {
        if (!gens.length || !genDetail) {
          body.innerHTML = `<div class="card empty">${ic('calendar')}<p>No generated timetable versions for ${esc(curStream.stream_name)} yet. Go to <b>4. Validate &amp; Generate</b> and click <b>Generate Timetable</b>.</p></div>`;
          return;
        }
        const g = genDetail.generation;
        const entries = genDetail.entries;
        const hist = genDetail.history || { can_undo: false, can_redo: false, items: [] };
        const hsMode = (g.mode || 'AUTO').toUpperCase();
        const isHsManual = hsMode === 'MANUAL';
        const audit = g.audit || {};
        const D = ov.days || ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
        const P = ov.periods || [];

        const renderMatrixGrid = (title, items, cellLabelFn, secObj = null) => {
          const map = {};
          items.forEach(e => { (map[`${e.day_of_week}-${e.period_number}`] = map[`${e.day_of_week}-${e.period_number}`] || []).push(e); });
          return `
            <div class="card" style="margin-bottom:16px">
              <div class="card-h"><h3>${esc(title)}</h3><span class="badge indigo">${items.length} scheduled periods</span></div>
              <div class="day-routine-wrap"><table class="day-tbl">
                <thead><tr><th class="col-sec">Day</th>${P.map(p => `<th>Period ${p.no}<small>${esc(p.start)}–${esc(p.end)}</small></th>`).join('')}</tr></thead>
                <tbody>
                  ${D.map((dn, di) => `<tr><td class="col-sec"><strong>${esc(dn)}</strong></td>${P.map(p => {
                    if (di === 5 && p.no > (ov.session?.saturday_periods || 4)) {
                      return `<td class="col-slot"><div class="day-cell" style="--c:#cbd5e1;--bg-c:#f1f5f9;color:#94a3b8;align-items:center;font-size:11px">Half-Day Off</div></td>`;
                    }
                    const list = map[`${di}-${p.no}`] || [];
                    const clickAttr = (isHsManual && secObj && canWrite) ? `data-hs-cell="${secObj.id}:${di}:${p.no}" style="cursor:pointer"` : '';
                    if (!list.length) return `<td class="col-slot"><div class="day-cell" ${clickAttr} style="--c:#cbd5e1;--bg-c:#f8fafc;color:#94a3b8;align-items:center;font-size:11px">Free</div></td>`;
                    return `<td class="col-slot"><div class="day-cell" ${clickAttr} style="--c:${list[0].subject_color || '#1d4ed8'};--bg-c:${(list[0].subject_color || '#1d4ed8')}18">${list.map(cellLabelFn).join('<hr style="border:0;border-top:1px dashed #cbd5e1;margin:3px 0">')}</div></td>`;
                  }).join('')}</tr>`).join('')}
                </tbody>
              </table></div>
            </div>`;
        };

        let groupedHtml = '';
        if (hsState.viewMode === 'section' || hsState.viewMode === 'stream') {
          const bySec = {};
          entries.forEach(e => { (bySec[e.section_label] = bySec[e.section_label] || []).push(e); });
          groupedHtml = Object.entries(bySec).map(([lbl, list]) => {
            const secObj = (ws?.sections || []).find(s => s.section_label === lbl) || { id: list[0]?.section_id };
            return renderMatrixGrid(`${curStream.stream_name} — ${lbl}`, list, e => `
              <div class="dc-top"><span class="dc-sub">${e.is_locked ? '🔒 ' : ''}${e.origin === 'MANUAL' ? '✏️ ' : ''}${esc(e.subject_name)} ${e.is_practical ? '🧪' : ''}</span><span class="badge" style="font-size:9.5px;padding:1px 5px">${esc(e.subject_category)}</span></div>
              <span class="dc-tch">${esc(e.teacher_name)}${e.room_name ? ` · ${esc(e.room_name)}` : ''}</span>
              ${e.elective_group_name ? `<small style="font-size:10px;color:#b45309;font-weight:700">${esc(e.elective_group_name)}</small>` : ''}
            `, secObj);
          }).join('');
        } else if (hsState.viewMode === 'teacher') {
          const byT = {};
          entries.forEach(e => { (byT[e.teacher_name] = byT[e.teacher_name] || []).push(e); });
          groupedHtml = Object.entries(byT).map(([lbl, list]) => renderMatrixGrid(`Teacher — ${lbl}`, list, e => `
            <div class="dc-top"><span class="dc-sub">${esc(e.subject_name)}</span><span class="badge indigo" style="font-size:9.5px;padding:1px 5px">${esc(e.section_label)}</span></div>
            <span class="dc-tch">${e.room_name ? esc(e.room_name) : 'Classroom'}${e.is_practical ? ' · Practical' : ''}</span>
          `)).join('');
        } else if (hsState.viewMode === 'room') {
          const byR = {};
          entries.forEach(e => { const rn = e.room_name || 'Unassigned Room'; (byR[rn] = byR[rn] || []).push(e); });
          groupedHtml = Object.entries(byR).map(([lbl, list]) => renderMatrixGrid(`Room / Lab — ${lbl}`, list, e => `
            <div class="dc-top"><span class="dc-sub">${esc(e.subject_name)}</span><span class="badge indigo" style="font-size:9.5px;padding:1px 5px">${esc(e.section_label)}</span></div>
            <span class="dc-tch">${esc(e.teacher_name)}</span>
          `)).join('');
        }

        body.innerHTML = `
          <div class="card" style="margin-bottom:16px">
            <div class="toolbar" style="margin-bottom:10px">
              <select class="select" id="hs-ver-sel">
                ${gens.map(x => `<option value="${x.id}" ${x.id === g.id ? 'selected' : ''}>Version ${x.generation_number} · ${esc(x.status)}${x.locked ? ' 🔒' : ''} (${esc(x.solver_status)}, score ${x.objective_score})</option>`).join('')}
              </select>
              <div class="tabs" id="hs-vmode-tabs">
                <button data-vm="section" class="${hsState.viewMode === 'section' ? 'active' : ''}">Section View</button>
                <button data-vm="teacher" class="${hsState.viewMode === 'teacher' ? 'active' : ''}">Teacher View</button>
                <button data-vm="room" class="${hsState.viewMode === 'room' ? 'active' : ''}">Room/Lab View</button>
              </div>
              <div class="spacer"></div>
              ${state.user?.role === 'principal' && !g.locked ? `
                <button class="btn btn-ghost btn-sm" data-hs-act="APPROVE">${ic('check')} Approve</button>
                <button class="btn btn-success btn-sm" data-hs-act="PUBLISH">${ic('zap')} Publish</button>
              ` : ''}
              ${canWrite && !g.locked ? `<button class="btn btn-primary btn-sm" data-hs-act="LOCK">${ic('lock')} Lock</button>` : ''}
              ${g.locked && state.user?.role === 'principal' ? `<button class="btn btn-ghost btn-sm" data-hs-act="UNLOCK">Unlock</button>` : ''}
              <button class="btn btn-success btn-sm" id="hs-exp-xlsx">${ic('download')} Excel (.xlsx)</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:12px">
              <span class="badge ${audit.valid ? 'green' : 'red'}">${audit.valid ? '✓ Independent Audit Passed (0 Clashes)' : '⚠ Audit Issues'}</span>
              <span class="badge indigo">Solver: ${esc(g.solver_status)} · ${g.solve_ms} ms · Penalty Score: ${g.objective_score}</span>
              <span class="badge">Status: <b>${esc(g.status)}</b>${g.locked ? ' · 🔒 Locked' : ''}</span>
              ${gens.length > 1 ? `<button class="btn btn-ghost btn-sm" id="hs-cmp-btn" style="height:24px;font-size:11px">Compare with Previous Version</button>` : ''}
            </div>
            ${canWrite ? `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:12px;padding-top:10px;border-top:1px solid #e2e8f0">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  <div class="tabs" id="hs-hyb-mode-tabs">
                    <button type="button" data-hmode="MANUAL" class="${isHsManual ? 'active' : ''}">✏️ MANUAL MODE</button>
                    <button type="button" data-hmode="AUTO" class="${!isHsManual ? 'active' : ''}">🤖 AUTOMATED MODE</button>
                  </div>
                  <button type="button" class="btn btn-ghost btn-sm" id="hs-hyb-undo" ${hist.can_undo ? '' : 'disabled'}>↶ Undo</button>
                  <button type="button" class="btn btn-ghost btn-sm" id="hs-hyb-redo" ${hist.can_redo ? '' : 'disabled'}>↷ Redo</button>
                </div>
                ${isHsManual ? `<span class="badge indigo">Click any period cell to edit, clear, or toggle 🔒 Lock</span>` : `
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                    <select id="hs-hyb-op" class="select" style="height:32px;font-size:12.5px;min-width:190px">
                      <option value="fill_empty">Fill Empty Slots Only</option>
                      <option value="optimise_existing">Optimise Existing Timetable</option>
                      <option value="full_regen">Full Regeneration (Respect Locks)</option>
                      <option value="resolve_conflicts">Resolve Detected Conflicts</option>
                      <option value="balance_teachers">Rebalance Teacher Workload</option>
                    </select>
                    <button type="button" class="btn btn-primary btn-sm" id="hs-hyb-propose">${ic('wand')} Preview Changes</button>
                  </div>
                `}
              </div>
            ` : ''}
          </div>
          ${groupedHtml}
        `;

        $('#hs-ver-sel', body).onchange = async e => { hsState.genId = +e.target.value; await render(); };
        $$('#hs-vmode-tabs button', body).forEach(b => { b.onclick = async () => { hsState.viewMode = b.dataset.vm; await render(); }; });
        $$('[data-hmode]', body).forEach(b => {
          b.onclick = async () => {
            await api('POST', `/api/hs/hybrid/generations/${g.id}/switch-mode`, { to_mode: b.dataset.hmode });
            toast(`HS switched to ${b.dataset.hmode === 'AUTO' ? '🤖 Automated' : '✏️ Manual'} Mode (timetable preserved).`, 'info');
            await reloadAll();
          };
        });
        if ($('#hs-hyb-undo', body)) $('#hs-hyb-undo', body).onclick = async () => {
          const r = await api('POST', `/api/hs/hybrid/generations/${g.id}/undo`, {});
          toast(`Undid: ${r.action_label}`, 'info');
          await reloadAll();
        };
        if ($('#hs-hyb-redo', body)) $('#hs-hyb-redo', body).onclick = async () => {
          const r = await api('POST', `/api/hs/hybrid/generations/${g.id}/redo`, {});
          toast(`Redid: ${r.action_label}`, 'info');
          await reloadAll();
        };
        if ($('#hs-hyb-propose', body)) $('#hs-hyb-propose', body).onclick = async () => {
          const op = $('#hs-hyb-op', body).value;
          const prop = await api('POST', `/api/hs/hybrid/generations/${g.id}/propose`, { operation: op, options: { preserve_manual: true } });
          const changes = prop.changes || [];
          if (!changes.length) { toast('No changes needed — all HS slots are satisfied or locked.', 'info'); return; }
          openModal({
            title: `HS Preview Changes (${changes.length})`,
            icon: 'wand',
            size: 'lg',
            body: `
              <p class="muted" style="font-size:13px;margin-bottom:10px">🔒 Locked and ✏️ Manual HS assignments are preserved. Choose what to apply:</p>
              <div class="table-wrap" style="max-height:320px;overflow:auto"><table class="tbl">
                <thead><tr><th><input type="checkbox" id="hs-chk-all" checked></th><th>Section</th><th>Period</th><th>Current</th><th>Proposed</th><th>Action</th></tr></thead>
                <tbody>${changes.map(c => `<tr><td><input type="checkbox" class="hs-chk" value="${esc(c.key)}" checked></td><td>${esc(c.section_label)}</td><td>${esc(c.day_name)} P${c.period}</td><td>${esc(c.current)}</td><td><b>${esc(c.proposed)}</b></td><td><span class="badge indigo">${esc(c.action)}</span></td></tr>`).join('')}</tbody>
              </table></div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
                <button type="button" class="btn btn-primary btn-sm" id="hs-app-all">Apply All</button>
                <button type="button" class="btn btn-ghost btn-sm" id="hs-app-sel">Apply Selected</button>
                <button type="button" class="btn btn-danger btn-sm" id="hs-app-rej">Reject</button>
              </div>
            `,
            okText: 'Close',
            hideCancel: true,
          });
          $('#hs-chk-all').onchange = e => $$('.hs-chk').forEach(x => { x.checked = e.target.checked; });
          const applyHs = async (amode, keys = []) => {
            await api('POST', `/api/hs/hybrid/proposals/${prop.proposal_id}/apply`, { apply_mode: amode, selected_keys: keys });
            closeModal();
            toast(amode === 'reject' ? 'HS proposal rejected.' : 'HS changes applied!', amode === 'reject' ? 'info' : 'success');
            await reloadAll();
          };
          $('#hs-app-all').onclick = () => applyHs('all');
          $('#hs-app-sel').onclick = () => applyHs('selected', $$('.hs-chk:checked').map(x => x.value));
          $('#hs-app-rej').onclick = () => applyHs('reject');
        };
        $$('[data-hs-cell]', body).forEach(cellEl => {
          cellEl.onclick = () => {
            const [secId, d, p] = cellEl.dataset.hsCell.split(':').map(Number);
            const curEntry = entries.find(e => e.section_id === secId && e.day_of_week === d && e.period_number === p);
            const secAsgs = (ws?.assignments || []).filter(a => a.section_id === secId);
            openModal({
              title: `HS Manual Edit · ${D[d]} P${p}`,
              icon: 'edit',
              body: `
                <div class="fg"><label>Subject &amp; Teacher Assignment</label>
                  <select id="hs-man-asg">
                    ${secAsgs.map(a => `<option value="${a.id}" ${curEntry && curEntry.hs_assignment_id === a.id ? 'selected' : ''}>${esc(a.subject_name)} — ${esc(a.teacher_name)}</option>`).join('')}
                  </select>
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
                  <button type="button" class="btn btn-primary btn-sm" id="hs-man-save">Save Entry</button>
                  ${curEntry ? `<button type="button" class="btn btn-ghost btn-sm" id="hs-man-lock">${curEntry.is_locked ? '🔓 Unlock' : '🔒 Lock'}</button>
                  <button type="button" class="btn btn-danger btn-sm" id="hs-man-del">Delete / Free</button>` : ''}
                </div>
              `,
              okText: 'Close',
              hideCancel: true,
            });
            $('#hs-man-save').onclick = async () => {
              await api('POST', `/api/hs/hybrid/generations/${g.id}/edit`, { hs_assignment_id: Number($('#hs-man-asg').value), section_id: secId, day_of_week: d, period_number: p });
              closeModal(); await reloadAll();
            };
            if ($('#hs-man-lock')) $('#hs-man-lock').onclick = async () => {
              await api('POST', `/api/hs/hybrid/entries/${curEntry.id}/lock`, { locked: !curEntry.is_locked });
              closeModal(); await reloadAll();
            };
            if ($('#hs-man-del')) $('#hs-man-del').onclick = async () => {
              await api('POST', `/api/hs/hybrid/generations/${g.id}/edit`, { section_id: secId, day_of_week: d, period_number: p, delete_entry: true });
              closeModal(); await reloadAll();
            };
          };
        });
        $$('[data-hs-act]', body).forEach(b => {
          b.onclick = async () => {
            try {
              await api('POST', `/api/hs/generations/${g.id}/transition`, { action: b.dataset.hsAct });
              toast(`Timetable version ${g.generation_number} updated (${b.dataset.hsAct}).`, 'success');
              await reloadAll();
            } catch (e) { toast(e.message, 'error'); }
          };
        });
        $('#hs-exp-xlsx', body).onclick = e => download(`/api/hs/generations/${g.id}/export-xlsx`, e.currentTarget);
        const cmpBtn = $('#hs-cmp-btn', body);
        if (cmpBtn) {
          cmpBtn.onclick = async () => {
            const other = gens.find(x => x.id !== g.id);
            if (!other) return;
            const c = await api('GET', `/api/hs/generations/${other.id}/compare/${g.id}`);
            toast(`Compared v${other.generation_number} → v${g.generation_number}: ${c.unchanged_slots} unchanged slots, ${c.changed_or_added} updated/added.`, 'info', 5500);
          };
        }
      }
    }

    await render();
  }

  /* ------------------------------------------------------------------ THEME PALETTE SWITCHER */
  const THEME_NAMES = {
    sapphire: '1. Academic Sapphire & Emerald (Recommended)',
    indigo: '2. Oxford Indigo & Warm Amber',
    emerald: '3. Cambridge Evergreen & Slate',
    teal: '4. Nordic Teal & Harbor Navy',
    violet: '5. Executive Slate & Royal Violet',
  };
  /* ------------------------------------------------------------------ TIMETABLE v2.0 DUAL-MODE */
  const v2State = { versionId: null, sectionId: null, tab: 'grid' };

  async function pageV2Engine(el) {
    el.innerHTML = `<div class="card"><div class="empty">Loading Timetable System v2.0…</div></div>`;
    let ov;
    try {
      ov = await api('GET', '/api/v2/overview');
    } catch (e) {
      el.innerHTML = `<div class="card"><div class="modal-err show">${esc(e.message)}</div></div>`;
      return;
    }
    const versions = ov.versions || [];
    if (!v2State.versionId || !versions.some(v => v.id === v2State.versionId)) {
      v2State.versionId = versions[0]?.id || null;
    }
    const sections = ov.sections || [];
    if (!v2State.sectionId || !sections.some(s => s.id === v2State.sectionId)) {
      v2State.sectionId = sections[0]?.id || null;
    }

    let ws = null;
    if (v2State.versionId) {
      ws = await api('GET', `/api/v2/versions/${v2State.versionId}/workspace`);
    }
    const ver = ws?.version || versions[0];
    const val = ws?.validation || { critical: 0, warnings: 0, empty_slots: 0, issues: [] };
    const pre = ws?.preflight || { ok: true, errors: [], warnings: [] };
    const isAuto = ver?.mode === 'AUTO';
    const isPub = ver?.state === 'PUBLISHED';
    const isPrin = state.user?.role === 'principal';
    const canSub = ['principal', 'academic'].includes(state.user?.role);
    const vSt = ver?.state || 'DRAFT';
    const vStTone = vSt === 'PUBLISHED' ? 'green' : (vSt === 'APPROVED' || vSt === 'VALIDATED') ? 'indigo' : (vSt === 'REJECTED' || vSt === 'WITHDRAWN') ? 'red' : 'amber';

    el.innerHTML = `
      <div class="card" style="margin-bottom:16px;border-left:4px solid var(--primary)">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <select id="v2-ver-sel" class="select" style="min-width:210px">
              ${versions.map(v => `<option value="${v.id}" ${v.id === ver?.id ? 'selected' : ''}>${esc(v.name)} [${v.state}]</option>`).join('')}
            </select>
            <span class="badge ${vStTone}">${esc(vSt)}</span>
            <div class="tabs" style="margin-left:4px">
              <button type="button" class="${isAuto ? 'active' : ''}" id="v2-mode-auto">● AUTOMATIC</button>
              <button type="button" class="${!isAuto ? 'active' : ''}" id="v2-mode-manual">● MANUAL</button>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="badge ${val.critical ? 'red' : 'green'}">Critical: ${val.critical}</span>
            <span class="badge ${val.warnings ? 'amber' : ''}">Warnings: ${val.warnings}</span>
            <span class="badge">Empty: ${val.empty_slots}</span>
            ${canSub && ['DRAFT', 'VALIDATED'].includes(vSt) ? `<button type="button" class="btn btn-ghost btn-sm" id="v2-validate-btn">Validate</button>` : ''}
            ${canSub && ['DRAFT', 'VALIDATED'].includes(vSt) ? `<button type="button" class="btn btn-primary btn-sm" id="v2-submit-btn" ${val.critical > 0 ? 'disabled' : ''}>Submit for Approval</button>` : ''}
            ${isPrin && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW'].includes(vSt) ? `<button type="button" class="btn btn-primary btn-sm" id="v2-approve-btn">Approve</button>` : ''}
            ${isPrin && ['SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW', 'APPROVED'].includes(vSt) ? `<button type="button" class="btn btn-success btn-sm" id="v2-publish-btn" ${val.critical > 0 ? 'disabled' : ''}>${vSt === 'APPROVED' ? 'Publish' : 'Approve &amp; Publish'}</button>` : ''}
            ${canSub ? `<button type="button" class="btn btn-ghost btn-sm" id="v2-rev-btn">New Revision</button>` : ''}
            <a class="btn btn-ghost btn-sm" href="#/erp-timetable-approval">Approval Queue</a>
          </div>
        </div>
        <div style="margin-top:8px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:12.5px" class="muted">
          <span>Grid Hash: <code>${esc(ver?.grid_hash || '—')}</code> · Seed: <code>${esc(ver?.seed)}</code></span>
          <span>${isPub ? '🔒 Published version is immutable. Create a Revision to edit.' : isAuto ? '🔒 Grid locked in Automatic mode — Generate builds the timetable.' : '✏️ Manual mode active — Generate is disabled; click cells to place with Candidate Filter.'}</span>
        </div>
      </div>

      <div class="tabs" style="margin-bottom:16px">
        ${[['grid','Class Grid (VI–X)'],['teacher','Derived Teacher View'],['preflight','Preflight & Rules'],['absences','Absence & Substitution'],['logs','Mode & Audit Log']].map(([k,lbl]) =>
          `<button type="button" class="${v2State.tab === k ? 'active' : ''}" data-v2-tab="${k}">${lbl}</button>`
        ).join('')}
      </div>

      <div id="v2-body"></div>
    `;
    window.hydrateIcons(el);

    $('#v2-ver-sel', el).onchange = e => { v2State.versionId = Number(e.target.value); pageV2Engine(el); };
    $$('[data-v2-tab]', el).forEach(b => { b.onclick = () => { v2State.tab = b.dataset.v2Tab; pageV2Engine(el); }; });

    const requestSwitch = targetMode => {
      if (!ver || ver.mode === targetMode) return;
      if (isPub) { toast('Published version is immutable. Create a Revision first.', 'error'); return; }
      const warnMsg = targetMode === 'AUTO'
        ? 'All manual placements will be archived and cleared from the working grid. P1 locks will be re-derived.'
        : 'Current generated grid will be snapshotted and copied into the editable manual working grid.';
      openModal({
        title: `Switch Mode: ${ver.mode} → ${targetMode}`,
        icon: 'shield',
        body: `
          <div class="badge amber" style="margin-bottom:10px;white-space:normal">${esc(warnMsg)}</div>
          <div class="fg"><label>Type version name to confirm: <code>${esc(ver.name)}</code></label><input id="v2-sw-conf" placeholder="${esc(ver.name)}"></div>
          <div class="fg" style="margin-top:10px"><label>Reason Note</label><input id="v2-sw-reason" placeholder="e.g. Manual adjustment of Period 4"></div>
        `,
        okText: `Confirm Switch to ${targetMode}`,
        onOk: async () => {
          await api('POST', `/api/v2/versions/${ver.id}/switch-mode`, {
            to_mode: targetMode,
            confirm_text: $('#v2-sw-conf').value.trim(),
            reason: $('#v2-sw-reason').value.trim(),
          });
          toast(`Switched to ${targetMode} mode.`, 'success');
          pageV2Engine(el);
        },
      });
    };
    $('#v2-mode-auto', el).onclick = () => requestSwitch('AUTO');
    $('#v2-mode-manual', el).onclick = () => requestSwitch('MANUAL');

    if ($('#v2-validate-btn', el)) $('#v2-validate-btn', el).onclick = async () => {
      try {
        const r = await api('POST', `/api/erp/timetable/approvals/${ver.id}/validate`, {});
        toast(r.ok ? 'Version validated (0 critical violations).' : `Validation found ${r.validation?.critical_count || 0} critical violations.`, r.ok ? 'success' : 'error');
        await refreshMeta();
        pageV2Engine(el);
      } catch (e) { toast(e.message, 'error'); }
    };
    if ($('#v2-submit-btn', el)) $('#v2-submit-btn', el).onclick = async () => {
      try {
        await api('POST', `/api/erp/timetable/approvals/${ver.id}/submit`, { remarks: 'Submitted for Principal approval' });
        toast('Version submitted for Principal approval.', 'success');
        await refreshMeta();
        pageV2Engine(el);
      } catch (e) { toast(e.message, 'error'); }
    };
    if ($('#v2-approve-btn', el)) $('#v2-approve-btn', el).onclick = async () => {
      try {
        const r = await api('POST', `/api/erp/timetable/approvals/${ver.id}/approve`, { remarks: 'Approved by Principal' });
        toast(`Approved by ${r.version?.approved_by || 'Principal'}.`, 'success');
        await refreshMeta();
        pageV2Engine(el);
      } catch (e) { toast(e.message, 'error'); }
    };
    if ($('#v2-publish-btn', el)) $('#v2-publish-btn', el).onclick = async () => {
      try {
        const ep = ver?.state === 'APPROVED'
          ? `/api/erp/timetable/approvals/${ver.id}/publish`
          : `/api/erp/timetable/approvals/${ver.id}/approve-and-publish`;
        await api('POST', ep, { remarks: 'Published by Principal' });
        toast('Version published and locked!', 'success');
        await refreshMeta();
        pageV2Engine(el);
      } catch (e) { toast(e.message, 'error'); }
    };
    if ($('#v2-rev-btn', el)) $('#v2-rev-btn', el).onclick = async () => {
      try {
        const r = await api('POST', `/api/erp/timetable/approvals/draft-revision`, { source_version_id: ver.id, from_working: false });
        v2State.versionId = r.version.id;
        toast(`Created Revision: ${r.version.name}`, 'success');
        await refreshMeta();
        pageV2Engine(el);
      } catch (e) { toast(e.message, 'error'); }
    };

    const body = $('#v2-body', el);
    if (v2State.tab === 'grid') {
      const sec = sections.find(s => s.id === v2State.sectionId) || sections[0];
      const cellMap = {};
      (ws?.cells || []).filter(c => c.section_id === sec?.id).forEach(c => { cellMap[`${c.day}-${c.period}`] = c; });
      body.innerHTML = `
        <div class="grid g-main">
          <div class="card">
            <div class="card-h">
              <h3><i data-icon="grid"></i> ${esc(sec ? `${sec.class_name} - ${sec.section_name}` : 'No Section')}</h3>
              <select id="v2-sec-sel" class="select">
                ${sections.map(s => `<option value="${s.id}" ${s.id === sec?.id ? 'selected' : ''}>${esc(s.class_name)} - ${esc(s.section_name)} (CT: ${esc(s.ct_name || 'None')})</option>`).join('')}
              </select>
            </div>
            <div class="tt-scroll">
              <div class="tt">
                <div class="tt-h">Day / Period</div>
                ${[1,2,3,4].map(p => `<div class="tt-h">P${p}${p===1?' <small>CT Lock</small>':''}</div>`).join('')}
                <div class="tt-h">Break</div>
                ${[5,6,7,8].map(p => `<div class="tt-h">P${p}</div>`).join('')}
                ${['Mon','Tue','Wed','Thu','Fri','Sat'].map((dName, dIdx) => `
                  <div class="tt-day">${dName}</div>
                  ${[1,2,3,4].map(p => {
                    const c = cellMap[`${dIdx}-${p}`];
                    return `<div class="tt-c ${c ? '' : 'free'} ${!isAuto && !isPub ? 'editable' : ''}" data-v2-cell="${dIdx}-${p}" style="${c ? `--c:${c.subject_color || '#1d4ed8'};--bg-c:#eff6ff` : ''}">
                      ${c ? `<span class="code">${esc(c.subject_code || '')}${p===1 ? ' · CT🔒' : ''}</span><b>${esc(c.subject_name)}</b><span>${esc(c.teacher_name)}</span>` : (p===1 ? 'CT P1' : 'Free')}
                    </div>`;
                  }).join('')}
                  ${dIdx === 0 ? '<div class="tt-break">RECESS</div>' : ''}
                  ${[5,6,7,8].map(p => {
                    const c = cellMap[`${dIdx}-${p}`];
                    return `<div class="tt-c ${c ? '' : 'free'} ${!isAuto && !isPub ? 'editable' : ''}" data-v2-cell="${dIdx}-${p}" style="${c ? `--c:${c.subject_color || '#1d4ed8'};--bg-c:#eff6ff` : ''}">
                      ${c ? `<span class="code">${esc(c.subject_code || '')}</span><b>${esc(c.subject_name)}</b><span>${esc(c.teacher_name)}</span>` : 'Free'}
                    </div>`;
                  }).join('')}
                `).join('')}
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-h"><h3>${isAuto ? 'Automatic Solver' : 'Manual Mode Controls'}</h3></div>
            ${isAuto ? `
              <div class="fg"><label>Deterministic Seed</label><input id="v2-seed" type="number" value="${esc(ver?.seed || 42)}"></div>
              <button type="button" class="btn btn-primary btn-block mt" id="v2-gen-btn" ${isPub ? 'disabled' : ''}>⚡ Generate Timetable</button>
              <div class="list mt">
                <div class="list-row" style="padding:10px;border:1px solid var(--line);border-radius:10px">
                  <strong>Preflight Status:</strong> <span class="badge ${pre.ok ? 'green' : 'red'}">${pre.ok ? 'READY' : `${pre.errors.length} ERRORS`}</span>
                </div>
                ${(pre.errors || []).map(er => `<div class="modal-err show" style="margin-top:8px"><b>${esc(er.code)}:</b> ${esc(er.message)}<br><small>${esc(er.suggestion)}</small></div>`).join('')}
              </div>
            ` : `
              <button type="button" class="btn btn-ghost btn-block auto-locked" disabled title="Not available in Manual mode. Switch mode to use the solver.">⚡ Generate (Disabled in Manual Mode)</button>
              <p class="muted" style="font-size:13px;margin-top:12px">Click any period cell in the grid to open the <b>Candidate Filter</b> (valid subjects/teachers shown; conflicts greyed out with reason).</p>
            `}
          </div>
        </div>
      `;
      $('#v2-sec-sel', body).onchange = e => { v2State.sectionId = Number(e.target.value); pageV2Engine(el); };
      if ($('#v2-gen-btn', body)) {
        $('#v2-gen-btn', body).onclick = async () => {
          try {
            const r = await api('POST', `/api/v2/versions/${ver.id}/generate`, { seed: Number($('#v2-seed', body).value || 42) });
            if (r.status === 'PREFLIGHT_FAILED') toast(`Preflight failed (${r.preflight.errors.length} errors).`, 'error');
            else toast(`Solver ${r.status}: placed ${r.placed} slots (hash ${r.grid_hash}).`, 'success');
            pageV2Engine(el);
          } catch (e) { toast(e.message, 'error'); }
        };
      }
      $$('[data-v2-cell]', body).forEach(cellEl => {
        cellEl.onclick = async () => {
          if (isAuto || isPub) { toast(isPub ? 'Published version is immutable.' : 'Grid is locked in AUTOMATIC mode.', 'info'); return; }
          const [d, p] = cellEl.dataset.v2Cell.split('-').map(Number);
          const candRes = await api('GET', `/api/v2/versions/${ver.id}/candidates?section_id=${sec.id}&day=${d}&period=${p}`);
          const cands = candRes.candidates || [];
          openModal({
            title: `Manual Placement · ${sec.class_name}-${sec.section_name} · P${p}`,
            icon: 'grid',
            body: `
              <div class="list">
                ${cands.map(c => `
                  <button type="button" class="list-item" style="text-align:left;width:100%;opacity:${c.valid ? 1 : 0.5};cursor:${c.valid ? 'pointer' : 'not-allowed'}" ${c.valid ? `data-pick-cand="${c.subject_id}:${c.teacher_id}"` : 'disabled'}>
                    <div style="flex:1">
                      <strong>${esc(c.subject_name)} (${c.placed}/${c.required})</strong>
                      <div><small class="muted">${esc(c.teacher_name)}${c.reason ? ' · ❌ ' + esc(c.reason) : ' · ✅ Valid'}</small></div>
                    </div>
                  </button>
                `).join('')}
              </div>
              <div style="margin-top:12px"><button type="button" class="btn btn-danger btn-sm" id="v2-clear-cell">Clear Slot</button></div>
            `,
            okText: 'Close',
            hideCancel: true,
          });
          $$('[data-pick-cand]').forEach(btn => {
            btn.onclick = async () => {
              const [subId, tchId] = btn.dataset.pickCand.split(':').map(Number);
              try {
                await api('POST', `/api/v2/versions/${ver.id}/cell`, { section_id: sec.id, day: d, period: p, subject_id: subId, teacher_id: tchId });
                closeModal();
                pageV2Engine(el);
              } catch (e) { toast(e.message, 'error'); }
            };
          });
          $('#v2-clear-cell').onclick = async () => {
            await api('POST', `/api/v2/versions/${ver.id}/cell`, { section_id: sec.id, day: d, period: p, subject_id: null, teacher_id: null });
            closeModal();
            pageV2Engine(el);
          };
        };
      });
    } else if (v2State.tab === 'teacher') {
      const tv = ws?.teacher_view || [];
      body.innerHTML = `<div class="card"><div class="card-h"><h3>Derived Teacher View (Read-Only Projection)</h3><span class="badge">Derived from Class Grids</span></div>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>Teacher</th><th>Day</th><th>Period</th><th>Class</th><th>Subject</th></tr></thead>
        <tbody>${tv.slice(0, 120).map(r => `<tr><td><strong>${esc(r.teacher_name)}</strong></td><td>${['Mon','Tue','Wed','Thu','Fri','Sat'][r.day]}</td><td>P${r.period}</td><td>${esc(r.section_label)}</td><td>${esc(r.subject_name)}</td></tr>`).join('') || '<tr><td colspan="5">No placed cells yet.</td></tr>'}</tbody></table></div></div>`;
    } else if (v2State.tab === 'preflight') {
      body.innerHTML = `<div class="grid g-2">
        <div class="card"><div class="card-h"><h3>Preflight &amp; Validation Issues</h3></div>
          ${(pre.errors || []).map(e => `<div class="modal-err show"><b>${esc(e.code)}:</b> ${esc(e.message)}<br><small>${esc(e.suggestion)}</small></div>`).join('')}
          ${(val.issues || []).map(i => `<div class="list-item"><span class="badge ${i.severity==='CRITICAL'?'red':'amber'}">${esc(i.rule_id)}</span><span>${esc(i.message)}</span></div>`).join('') || '<div class="badge green">0 validation issues</div>'}
        </div>
        <div class="card"><div class="card-h"><h3>Rule Library (Official vs School)</h3></div>
          <div class="list">${(ov.rules || []).map(r => `<div class="list-item"><div style="flex:1"><strong>${esc(r.code)} · ${esc(r.name)}</strong><div><small class="muted">${esc(r.description)}</small></div></div><span class="badge ${r.source==='OFFICIAL'?'indigo':'amber'}">${esc(r.source)}</span></div>`).join('')}</div>
        </div>
      </div>`;
    } else if (v2State.tab === 'absences') {
      body.innerHTML = `<div class="card"><div class="card-h"><h3>Absence Calendar &amp; Substitution Records</h3><span class="badge">Base Timetable Unchanged</span></div>
        <div class="list">${(ov.substitutions || []).map(s => `<div class="list-item"><strong>${esc(s.absence_date)} · ${esc(s.section_label)} P${s.period}</strong><span>${esc(s.original_name)} → <b>${esc(s.substitute_name)}</b></span></div>`).join('') || '<div class="empty">No substitutions recorded yet.</div>'}</div></div>`;
    } else {
      body.innerHTML = `<div class="card"><div class="card-h"><h3>Mode Switch &amp; Audit Log</h3></div>
        <div class="list">${(ws?.switch_logs || []).map(l => `<div class="list-item"><strong>${esc(l.from_mode)} → ${esc(l.to_mode)}</strong><span>${esc(l.reason)} (by ${esc(l.actor)} · hash ${esc(l.snapshot_hash)})</span></div>`).join('') || '<div class="empty">No mode switches recorded yet.</div>'}</div></div>`;
    }
  }

  /* ------------------------------------------------------------------ SCHOOL & SESSIONS */
  async function pageSchoolSetup(el) {
    const [schRes, sessRes] = await Promise.all([api('GET', '/api/settings/school'), api('GET', '/api/academic-sessions')]);
    const p = schRes.profile || {};
    const sessions = sessRes.items || [];
    const canEdit = can(EDITORS);

    el.innerHTML = `
      <div class="grid g-2">
        <div class="card">
          <div class="card-h"><h3>${ic('home')} School Management</h3><span class="badge indigo">${esc(p.school_code || 'FGHS')}</span></div>
          <form id="sch-prof-form" class="grid" style="gap:10px">
            <div class="fg"><label>School Name</label><input id="sp-name" value="${esc(p.school_name || '')}" ${canEdit ? '' : 'disabled'} required></div>
            <div class="grid g-2" style="gap:10px">
              <div class="fg"><label>School Code</label><input id="sp-code" value="${esc(p.school_code || '')}" ${canEdit ? '' : 'disabled'}></div>
              <div class="fg"><label>UDISE Code</label><input id="sp-udise" value="${esc(p.udise_code || '')}" ${canEdit ? '' : 'disabled'}></div>
            </div>
            <div class="fg"><label>Board Affiliation</label><input id="sp-board" value="${esc(p.board_affiliation || '')}" ${canEdit ? '' : 'disabled'}></div>
            <div class="grid g-2" style="gap:10px">
              <div class="fg"><label>Principal Name</label><input id="sp-prin" value="${esc(p.principal_name || '')}" ${canEdit ? '' : 'disabled'}></div>
              <div class="fg"><label>Contact Phone</label><input id="sp-phone" value="${esc(p.school_phone || '')}" ${canEdit ? '' : 'disabled'}></div>
            </div>
            <div class="grid g-2" style="gap:10px">
              <div class="fg"><label>Official Email</label><input id="sp-email" value="${esc(p.school_email || '')}" ${canEdit ? '' : 'disabled'}></div>
              <div class="fg"><label>Address</label><input id="sp-addr" value="${esc(p.school_address || '')}" ${canEdit ? '' : 'disabled'}></div>
            </div>
            ${canEdit ? `<button type="submit" class="btn btn-primary">Save School Profile</button>` : ''}
          </form>
        </div>

        <div class="card">
          <div class="card-h"><h3>${ic('calendar')} Academic Session Management</h3>${canEdit ? `<button class="btn btn-primary btn-sm" id="add-sess-btn">${ic('plus')} New Session</button>` : ''}</div>
          <div class="list">
            ${sessions.map(s => `
              <div class="list-item">
                <div style="flex:1">
                  <strong>${esc(s.session_name)} ${s.is_active ? '<span class="badge green">ACTIVE</span>' : `<span class="badge">${esc(s.status)}</span>`}</strong>
                  <div><small class="muted">${esc(s.start_date)} to ${esc(s.end_date)} · ${s.student_count || 0} students</small></div>
                </div>
                ${canEdit && !s.is_active ? `
                  <button class="btn btn-primary btn-sm" data-act-sess="${s.id}">Activate</button>
                  ${s.status !== 'ARCHIVED' ? `<button class="btn btn-ghost btn-sm" data-arc-sess="${s.id}">Archive</button>` : ''}
                ` : ''}
              </div>
            `).join('')}
          </div>
        </div>
      </div>
      <div id="holidays-widget"></div>
    `;
    window.hydrateIcons(el);
    window.renderHolidaysWidget?.($('#holidays-widget', el), canEdit);
    if (canEdit) {
      $('#sch-prof-form', el).onsubmit = async e => {
        e.preventDefault();
        const r = await api('PUT', '/api/settings/school', {
          school_name: $('#sp-name', el).value.trim(),
          school_code: $('#sp-code', el).value.trim(),
          udise_code: $('#sp-udise', el).value.trim(),
          board_affiliation: $('#sp-board', el).value.trim(),
          principal_name: $('#sp-prin', el).value.trim(),
          school_phone: $('#sp-phone', el).value.trim(),
          school_email: $('#sp-email', el).value.trim(),
          school_address: $('#sp-addr', el).value.trim(),
        });
        if (r.school) syncSchoolNameUI(r.school);
        toast('School profile updated.', 'success');
      };
      $('#add-sess-btn', el).onclick = () => openModal({
        title: 'Create Academic Session',
        icon: 'calendar',
        body: `
          <div class="fg"><label>Session Name</label><input id="ns-name" placeholder="e.g. 2027-2028" required></div>
          <div class="grid g-2" style="gap:10px;margin-top:8px">
            <div class="fg"><label>Start Date</label><input id="ns-start" type="date" value="2027-04-01"></div>
            <div class="fg"><label>End Date</label><input id="ns-end" type="date" value="2028-03-31"></div>
          </div>
          <label class="fg-check" style="margin-top:10px"><input type="checkbox" id="ns-act"> Set as Active Session</label>
        `,
        okText: 'Create Session',
        onOk: async () => {
          await api('POST', '/api/academic-sessions', {
            session_name: $('#ns-name').value.trim(),
            start_date: $('#ns-start').value,
            end_date: $('#ns-end').value,
            is_active: $('#ns-act').checked,
          });
          toast('Academic session created.', 'success');
          pageSchoolSetup(el);
        },
      });
      $$('[data-act-sess]', el).forEach(b => {
        b.onclick = async () => { await api('POST', `/api/academic-sessions/${b.dataset.actSess}/activate`, {}); toast('Session activated.', 'success'); pageSchoolSetup(el); };
      });
      $$('[data-arc-sess]', el).forEach(b => {
        b.onclick = async () => { await api('POST', `/api/academic-sessions/${b.dataset.arcSess}/archive`, {}); toast('Session archived.', 'info'); pageSchoolSetup(el); };
      });
    }
  }

  /* ------------------------------------------------------------------ STUDENTS & EXCEL IMPORT */
  async function pageStudentsImport(el) {
    const [stRes, secRes, sessRes] = await Promise.all([api('GET', '/api/students'), api('GET', '/api/sections'), api('GET', '/api/academic-sessions')]);
    const students = stRes.items || [];
    const secs = secRes.items || [];
    const activeSess = sessRes.active;
    const canEdit = can(EDITORS);
    let previewData = null;

    el.innerHTML = `
      <div class="grid g-main">
        <div class="card">
          <div class="card-h">
            <h3>${ic('users')} Student Roster (${students.length})</h3>
            <span class="badge indigo">Session: ${esc(activeSess?.session_name || '2026-2027')}</span>
          </div>
          <div class="table-wrap">
            <table class="tbl">
              <thead><tr><th>Roll</th><th>Student Name</th><th>Class &amp; Section</th><th>Gender</th><th>Elective</th>${canEdit ? '<th></th>' : ''}</tr></thead>
              <tbody>
                ${students.map(s => `
                  <tr>
                    <td><b>${esc(s.roll_no)}</b></td>
                    <td><strong>${esc(s.student_name)}</strong><br><small class="muted">${esc(s.phone || s.guardian_name || '')}</small></td>
                    <td><span class="badge">${esc(s.section_label)}</span></td>
                    <td>${esc(s.gender)}</td>
                    <td>${esc(s.elective_name || '—')}</td>
                    ${canEdit ? `<td class="actions"><button class="icon-btn danger" data-del-stu="${s.id}">${ic('trash')}</button></td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="6"><div class="empty">No students imported for this session yet. Use the Excel Import panel →</div></td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-h"><h3>${ic('download')} Student Excel Import</h3><button class="btn btn-ghost btn-sm" id="stu-tpl-btn">Template (.xlsx)</button></div>
          <p class="muted" style="font-size:13px;margin-bottom:10px">Upload an <b>.xlsx</b> or <b>.csv</b> file with columns: <code>Roll No, Student Name, Class, Section, Gender, Guardian Name, Phone, Email, Elective</code>.</p>
          ${canEdit ? `
            <div class="fg"><label>Default Section (optional if Class/Section columns present)</label>
              <select id="stu-imp-sec"><option value="">Use Class &amp; Section columns</option>${secs.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('')}</select>
            </div>
            <div class="fg" style="margin-top:10px"><label>Choose Excel (.xlsx) or CSV File</label><input type="file" id="stu-imp-file" accept=".xlsx,.csv"></div>
            <div style="display:flex;gap:8px;margin-top:12px">
              <button type="button" class="btn btn-ghost btn-sm" id="stu-prev-btn">Preview Import</button>
              <button type="button" class="btn btn-primary btn-sm" id="stu-commit-btn" disabled>Commit Import</button>
            </div>
            <div id="stu-prev-box" style="margin-top:12px"></div>
          ` : '<span class="badge amber">View Only</span>'}
        </div>
      </div>
    `;
    window.hydrateIcons(el);
    $('#stu-tpl-btn', el).onclick = e => download('/api/students/template', e.currentTarget);
    $$('[data-del-stu]', el).forEach(b => {
      b.onclick = async () => { await api('DELETE', `/api/students/${b.dataset.delStu}`); toast('Student removed.', 'info'); pageStudentsImport(el); };
    });
    if (canEdit) {
      const readB64 = file => new Promise((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => res(fr.result);
        fr.onerror = rej;
        fr.readAsDataURL(file);
      });
      const runImport = async commit => {
        const f = $('#stu-imp-file', el).files[0];
        if (!f) { toast('Please select an .xlsx or .csv file first.', 'warn'); return; }
        const b64 = await readB64(f);
        const r = await api('POST', '/api/students/import', {
          filename: f.name,
          content_base64: b64,
          section_id: $('#stu-imp-sec', el).value || null,
          commit,
        });
        previewData = r;
        if (commit) {
          toast(`Imported ${r.imported} new and updated ${r.updated} students!`, 'success');
          pageStudentsImport(el);
          return;
        }
        $('#stu-commit-btn', el).disabled = r.valid_count === 0;
        $('#stu-prev-box', el).innerHTML = `
          <div class="list">
            <div class="list-item"><span class="badge green">Valid: ${r.valid_count}</span><span class="badge red">Invalid: ${r.invalid_count}</span><span class="badge amber">Duplicates: ${r.duplicate_count}</span></div>
            ${(r.invalid_rows || []).slice(0, 5).map(x => `<div class="modal-err show">Row ${x.row}: ${esc(x.reason)}</div>`).join('')}
          </div>
        `;
      };
      $('#stu-prev-btn', el).onclick = () => runImport(false);
      $('#stu-commit-btn', el).onclick = () => runImport(true);
    }
  }

  /* ------------------------------------------------------------------ DOCUSIGN APPROVALS */
  async function pageDocusign(el) {
    el.innerHTML = `<div class="card"><div class="empty">Loading DocuSign Timetable Approvals…</div></div>`;
    let data;
    try {
      data = await api('GET', '/api/docusign/envelopes');
    } catch (e) {
      el.innerHTML = `<div class="card"><div class="modal-err show">${esc(e.message)}</div></div>`;
      return;
    }
    const cfg = data.config || {};
    const envs = data.envelopes || [];
    const targets = data.targets || { sections: [], hs_generations: [] };
    const statusBadge = st => {
      const s = String(st || '').toLowerCase();
      if (s === 'completed') return `<span class="badge green">completed</span>`;
      if (s === 'sent' || s === 'delivered') return `<span class="badge indigo">${esc(s)}</span>`;
      if (s === 'created') return `<span class="badge amber">created</span>`;
      return `<span class="badge red">${esc(s)}</span>`;
    };
    const nextTx = () => 'tx-' + Math.random().toString(16).slice(2, 10) + '-' + Date.now().toString(36);
    let currentTx = nextTx();

    el.innerHTML = `
      <div class="hero" style="margin-bottom:20px">
        <div>
          <h2>DocuSign Timetable Approvals</h2>
          <p>Route Secondary &amp; Higher Secondary timetables for formal Principal / Academic Head sign-off with duplicate-envelope protection.</p>
        </div>
        <div class="hero-actions">
          <span class="badge ${cfg.configured ? 'green' : 'amber'}" style="padding:7px 14px;font-size:12.5px">
            ${esc(cfg.mode_label || 'SIMULATED · LOCAL DEMO MODE')}
          </span>
        </div>
      </div>

      <div class="grid g-main">
        <div class="card">
          <div class="card-h">
            <h3><i data-icon="clipboard"></i> Send Timetable for e-Signature</h3>
            <span class="badge">${cfg.configured ? 'Live REST v2.1' : 'Simulated Workflow'}</span>
          </div>
          <div id="ds-err" class="modal-err"></div>
          <form id="ds-form" class="grid" style="gap:12px">
            <div class="grid g-2" style="gap:12px">
              <div class="fg">
                <label>Target Scope</label>
                <select id="ds-target-type">
                  <option value="school_master">Master School Timetable</option>
                  <option value="secondary_section">Secondary Class / Section (VI–X)</option>
                  <option value="hs_generation">Higher Secondary Generation (XI–XII)</option>
                </select>
              </div>
              <div class="fg" id="ds-target-wrap" style="display:none">
                <label>Select Timetable</label>
                <select id="ds-target-id"></select>
              </div>
            </div>
            <div class="grid g-2" style="gap:12px">
              <div class="fg">
                <label>Signer Name</label>
                <input id="ds-name" required placeholder="e.g. Principal / Academic Head" value="${esc(state.user?.full_name || 'Principal')}">
              </div>
              <div class="fg">
                <label>Signer Email</label>
                <input id="ds-email" type="email" required placeholder="principal@school.edu.in">
              </div>
            </div>
            <div class="grid g-2" style="gap:12px">
              <div class="fg">
                <label>Signer Role</label>
                <input id="ds-role" value="Principal / Approver">
              </div>
              <div class="fg">
                <label>Email Subject</label>
                <input id="ds-subject" placeholder="Auto-filled from selected timetable">
              </div>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:4px">
              <small class="muted">Transaction ID: <code id="ds-tx-lbl">${esc(currentTx)}</code></small>
              <button type="submit" class="btn btn-primary" id="ds-submit-btn">
                <i data-icon="check"></i> <span class="btn-label">Create &amp; Send Envelope</span>
              </button>
            </div>
          </form>
        </div>

        <div class="card">
          <div class="card-h"><h3><i data-icon="shield"></i> Environment &amp; Readiness</h3></div>
          <div class="list">
            <div class="list-item">
              <div style="flex:1">
                <strong>Mode</strong>
                <div><small class="muted">${cfg.configured ? 'Connected to DocuSign API (' + esc(cfg.environment) + ')' : 'Simulated Demo Mode — statuses are locally simulated &amp; visibly tagged'}</small></div>
              </div>
            </div>
            <div class="list-item">
              <div style="flex:1">
                <strong>Duplicate Protection</strong>
                <div><small class="muted">Enforces unique <code>transactionId</code> &amp; active target-recipient deduplication.</small></div>
              </div>
            </div>
            <div class="list-item">
              <div style="flex:1">
                <strong>Live Env Keys Needed</strong>
                <div><small class="muted"><code>DOCUSIGN_ACCOUNT_ID</code>, <code>DOCUSIGN_BASE_URI</code>, <code>DOCUSIGN_ACCESS_TOKEN</code></small></div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card mt">
        <div class="card-h">
          <h3><i data-icon="layers"></i> Timetable Approval Envelopes (${envs.length})</h3>
          <button type="button" class="btn btn-ghost btn-sm" id="ds-refresh-btn">Refresh</button>
        </div>
        <div class="table-wrap">
          <table class="tbl">
            <thead>
              <tr>
                <th>Envelope ID</th>
                <th>Target Timetable</th>
                <th>Recipient</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Transaction ID</th>
                <th style="text-align:right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${envs.length ? envs.map(e => `
                <tr>
                  <td><code>${esc(e.envelope_id)}</code></td>
                  <td><strong>${esc(e.target_label)}</strong><br><small class="muted">${esc(e.email_subject)}</small></td>
                  <td>${esc(e.recipient_name)}<br><small class="muted">${esc(e.recipient_email)} · ${esc(e.recipient_role)}</small></td>
                  <td><span class="badge ${e.is_simulated ? 'amber' : 'green'}">${e.is_simulated ? 'SIMULATED' : 'LIVE'}</span></td>
                  <td>${statusBadge(e.status)}</td>
                  <td><code style="font-size:11.5px">${esc(e.transaction_id)}</code></td>
                  <td class="actions">
                    ${['completed', 'declined', 'voided'].includes(e.status)
                      ? `<button type="button" class="btn btn-ghost btn-sm" data-ds-hist="${e.id}">History</button>`
                      : `<button type="button" class="btn btn-primary btn-sm" data-ds-adv="${e.id}">${e.is_simulated ? 'Advance' : 'Sync'}</button>
                         ${e.is_simulated ? `<button type="button" class="btn btn-danger btn-sm" data-ds-void="${e.id}">Void</button>` : ''}
                         <button type="button" class="btn btn-ghost btn-sm" data-ds-hist="${e.id}">History</button>`
                    }
                  </td>
                </tr>
              `).join('') : `<tr><td colspan="7"><div class="empty">No approval envelopes yet. Send a timetable above to begin.</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
    window.hydrateIcons(el);

    const typeSel = $('#ds-target-type', el);
    const wrap = $('#ds-target-wrap', el);
    const idSel = $('#ds-target-id', el);
    const syncTargets = () => {
      const t = typeSel.value;
      if (t === 'school_master') {
        wrap.style.display = 'none';
        idSel.innerHTML = '<option value="0">Master Timetable</option>';
      } else if (t === 'secondary_section') {
        wrap.style.display = '';
        idSel.innerHTML = targets.sections.map(s => `<option value="${s.id}">${esc(s.label)}</option>`).join('') || '<option value="0">No sections</option>';
      } else {
        wrap.style.display = '';
        idSel.innerHTML = targets.hs_generations.map(g => `<option value="${g.id}">${esc(g.label)}</option>`).join('') || '<option value="0">No HS generations yet</option>';
      }
    };
    typeSel.onchange = syncTargets;
    syncTargets();

    $('#ds-refresh-btn', el).onclick = () => pageDocusign(el);
    $('#ds-form', el).onsubmit = async ev => {
      ev.preventDefault();
      const errBox = $('#ds-err', el);
      errBox.classList.remove('show');
      const btn = $('#ds-submit-btn', el);
      btn.disabled = true;
      try {
        const res = await api('POST', '/api/docusign/envelopes', {
          target_type: typeSel.value,
          target_id: Number(idSel.value || 0),
          recipient_name: $('#ds-name', el).value.trim(),
          recipient_email: $('#ds-email', el).value.trim(),
          recipient_role: $('#ds-role', el).value.trim(),
          email_subject: $('#ds-subject', el).value.trim(),
          transaction_id: currentTx,
        });
        toast(res.deduplicated ? 'Returned existing active envelope (duplicate prevented).' : `Envelope created: ${res.envelope.envelope_id}`, res.deduplicated ? 'info' : 'success');
        await pageDocusign(el);
      } catch (e) {
        errBox.textContent = e.message;
        errBox.classList.add('show');
        btn.disabled = false;
      }
    };

    $$('[data-ds-adv]', el).forEach(b => {
      b.onclick = async () => {
        try {
          const r = await api('POST', `/api/docusign/envelopes/${b.dataset.dsAdv}/advance`, { action: 'next' });
          toast(`Envelope updated to ${r.envelope.status}`, 'success');
          await pageDocusign(el);
        } catch (e) { toast(e.message, 'error'); }
      };
    });
    $$('[data-ds-void]', el).forEach(b => {
      b.onclick = async () => {
        try {
          const r = await api('POST', `/api/docusign/envelopes/${b.dataset.dsVoid}/advance`, { action: 'void', note: 'Voided by administrator' });
          toast(`Envelope ${r.envelope.status}`, 'info');
          await pageDocusign(el);
        } catch (e) { toast(e.message, 'error'); }
      };
    });
    $$('[data-ds-hist]', el).forEach(b => {
      b.onclick = () => {
        const env = envs.find(x => String(x.id) === String(b.dataset.dsHist));
        if (!env) return;
        const rowsHtml = (env.history || []).map(h => `
          <div class="list-item">
            <div style="flex:1">
              <strong>${esc(h.status.toUpperCase())}</strong> · <small class="muted">${esc(h.timestamp)} by ${esc(h.actor || 'system')}</small>
              <div><small>${esc(h.note || '')}</small></div>
            </div>
          </div>
        `).join('');
        openModal({
          title: `Envelope History · ${env.envelope_id}`,
          icon: 'clipboard',
          body: `<div class="list">${rowsHtml || '<div class="empty">No history entries.</div>'}</div>`,
          okText: 'Close',
          hideCancel: true,
        });
      };
    });
  }

  function initThemeSwitcher() {
    const applyTheme = (key, notify = false) => {
      const validKey = THEME_NAMES[key] ? key : 'sapphire';
      document.documentElement.setAttribute('data-theme', validKey);
      try { localStorage.setItem('edtech-theme', validKey); } catch { /* ignore */ }
      $$('[data-theme-pick]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.themePick === validKey);
      });
      if (notify) toast(`Applied Palette: ${THEME_NAMES[validKey]}`, 'info', 2600);
    };
    const appBtn = $('#appearance-pref-btn');
    const applyAppearance = (mode, notify = false) => {
      const dark = mode === 'dark';
      document.documentElement.setAttribute('data-appearance', dark ? 'dark' : 'light');
      try { localStorage.setItem('edtech-appearance', dark ? 'dark' : 'light'); } catch { /* ignore */ }
      if (appBtn) {
        appBtn.textContent = dark ? 'Dark' : 'Light';
        appBtn.classList.toggle('is-on', dark);
        appBtn.setAttribute('aria-pressed', String(dark));
      }
      if (notify) toast(dark ? 'Dark workspace appearance enabled.' : 'Light workspace appearance enabled.', 'info', 2400);
    };
    let saved = 'sapphire';
    let savedApp = 'light';
    try {
      saved = localStorage.getItem('edtech-theme') || 'sapphire';
      savedApp = localStorage.getItem('edtech-appearance') || 'light';
    } catch { /* ignore */ }
    applyTheme(saved, false);
    applyAppearance(savedApp, false);
    $$('[data-theme-pick]').forEach(btn => {
      btn.onclick = () => applyTheme(btn.dataset.themePick, true);
    });
    if (appBtn) {
      appBtn.addEventListener('click', e => {
        e.stopPropagation();
        const cur = document.documentElement.getAttribute('data-appearance') === 'dark' ? 'dark' : 'light';
        applyAppearance(cur === 'dark' ? 'light' : 'dark', true);
      });
    }
  }

  /* ------------------------------------------------------------------ BOOT */
  async function boot() {
    window.hydrateIcons();
    initThemeSwitcher();
    initLogin();
    initShell();
    await window.ErpI18n?.load();
    try {
      const sch = await api('GET', '/api/settings/school');
      if (sch.school) syncSchoolNameUI(sch.school);
    } catch { /* ignore */ }
    try {
      const { user, school } = await api('GET', '/api/me');
      if (school) syncSchoolNameUI(school);
      const wantsOfficeSel = location.pathname === '/office/role-selection' || location.hash === '#/office-roles';
      const isOfficeBase = OFFICE_PORTAL_ROLES.includes(user.base_role || user.role);
      if (user.office_portal_entry) {
        await showOfficeRoleSelection(user);
      } else if (wantsOfficeSel) {
        if (isOfficeBase) {
          try { await api('POST', '/api/erp/office-roles/clear', {}); } catch { /* ignore */ }
          user.office_portal_entry = true;
          await showOfficeRoleSelection(user);
        } else {
          history.replaceState(null, '', '/#/' + defaultRouteFor(user));
          toast('Access denied: Office Role Selection is restricted to authenticated Office users.', 'error');
          await enterApp(user, false);
        }
      } else {
        await enterApp(user, false);
      }
    } catch {
      if (location.pathname === '/office/role-selection') {
        history.replaceState(null, '', '/');
        showLogin();
        toast('Please sign in with an Office account to access Office Role Selection.', 'warn');
      } else if (location.hash === '#/register') {
        window.ErpRegistration?.openRegistration('register');
      } else if (location.hash === '#/registration-status') {
        window.ErpRegistration?.openStatusCheck();
      } else {
        showLogin();
      }
    }
    const b = $('#boot'); b.style.opacity = 0; setTimeout(() => b.remove(), 400);
  }
  boot();
})();
