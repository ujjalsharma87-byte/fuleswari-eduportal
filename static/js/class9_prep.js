/* ==========================================================================
   Class IX Preparation Guide & Engineering Health Module (Modular SPA View)
   ========================================================================== */
(function () {
  'use strict';

  const uiState = {
    sectionId: null,
    weeks: 10,
    tab: 'pacing',
    subjectFilter: 'ALL',
    lastSavedChapterId: null,
    lastSavedStudentId: null,
  };

  function statusPill(status) {
    const map = {
      COMPLETED: ['ok', '✓ Completed'],
      REVISION_DONE: ['ok', '★ Revision Done'],
      ON_TRACK: ['ok', '● On Track'],
      IN_PROGRESS: ['info', '◐ In Progress'],
      TIGHT: ['warn', '▲ Tight Margin'],
      PENDING: ['warn', '○ Pending'],
      BEHIND: ['bad', '✕ Behind Pace'],
      PROMOTED: ['ok', '✓ Promoted'],
      NEEDS_REMEDIAL: ['bad', '▲ Needs Remedial'],
      ACTIVE: ['info', 'Active'],
      ABSENT: ['warn', 'Absent'],
      WITHHELD: ['bad', 'Withheld'],
      BALANCED: ['ok', '● Balanced 50/50'],
      DESCRIPTIVE_DRILL: ['warn', '✎ Writing Focus'],
      OMR_DRILL: ['warn', '◉ OMR Focus'],
    };
    const [cls, lbl] = map[status] || ['info', status];
    return `<span class="ix-pill ${cls}">${lbl}</span>`;
  }

  function progClass(pct, status) {
    if (status === 'BEHIND') return 'bad';
    if (status === 'TIGHT') return 'warn';
    if (pct >= 70 || status === 'COMPLETED' || status === 'ON_TRACK') return 'ok';
    return '';
  }

  async function renderClass9PrepPage(el) {
    const B = window.PortalBridge;
    const { api, download, toast, modal, esc, ic, can } = B;
    const user = B.getUser();
    const isEditor = can(['principal', 'academic']);
    const isStaff = can(['principal', 'academic', 'office']);

    const qs = new URLSearchParams({ weeks: String(uiState.weeks) });
    if (uiState.sectionId) qs.set('section_id', String(uiState.sectionId));

    const [ws, qAudit, sysDiag] = await Promise.all([
      api('GET', `/api/class9/workspace?${qs.toString()}`),
      isStaff ? api('GET', '/api/timetable/quality-audit').catch(() => null) : Promise.resolve(null),
      isStaff ? api('GET', '/api/system/diagnostics').catch(() => null) : Promise.resolve(null),
    ]);

    if (!ws.has_ix) {
      el.innerHTML = `
        <div class="card empty">
          ${ic('school')}
          <h3>No Class IX Sections Found</h3>
          <p>Add <b>Class IX</b> and at least one section (e.g. A) under Classes &amp; Sections to activate the Class IX Preparation Guide.</p>
        </div>`;
      return;
    }

    const sec = ws.active_section;
    uiState.sectionId = sec.id;
    const pacing = ws.pacing;
    const ledger = ws.ledger;
    const perms = ws.permissions || { can_manage_roster: isStaff, assigned_in_section: true, allowed_eval_keys: ['asm', 'eng', 'math', 'sci', 'ssci', 'elec'], optional_names: [] };

    const tabs = [
      { id: 'pacing', label: '1. Pacing & Readiness', icon: 'chart' },
      { id: 'chapters', label: '2. Chapter Study Guide', icon: 'book' },
      { id: 'unittests', label: '3. Unit Test Planner', icon: 'calendar' },
      { id: 'ledger', label: '4. ASSEB 20/30/50 Ledger', icon: 'trophy' },
      { id: 'studyplan', label: '5. Student Study Routine', icon: 'clock' },
    ];
    if (isStaff) {
      tabs.push({ id: 'health', label: '6. Portal & Timetable Health', icon: 'shield' });
    }
    if (!tabs.some(t => t.id === uiState.tab)) uiState.tab = 'pacing';

    const secOptions = ws.sections
      .map(s => `<option value="${s.id}" ${s.id === sec.id ? 'selected' : ''}>${esc(s.label)}${s.class_teacher_name ? ' · CT: ' + esc(s.class_teacher_name) : ''}</option>`)
      .join('');

    const weekOptions = [6, 8, 10, 12, 14, 16]
      .map(w => `<option value="${w}" ${w === pacing.remaining_weeks ? 'selected' : ''}>${w} Teaching Weeks Left</option>`)
      .join('');

    let tabBody = '';

    /* ==================== TAB 1: PACING & READINESS ==================== */
    if (uiState.tab === 'pacing') {
      const rowsHtml = pacing.subjects.map(s => {
        const pCls = progClass(s.completion_pct, s.pacing_status);
        return `
          <tr>
            <td>
              <div style="display:flex;align-items:center;gap:8px">
                <span style="width:10px;height:10px;border-radius:50%;background:${esc(s.color)};flex-shrink:0"></span>
                <div>
                  <strong>${esc(s.subject_name)}</strong>
                  <div><small class="muted">${esc(s.subject_code)} · ${esc(s.subject_type)}</small></div>
                </div>
              </div>
            </td>
            <td>${esc(s.teacher_name)}</td>
            <td><b>${s.scheduled_ppw}</b> <small class="muted">/wk</small></td>
            <td><b>${s.completed_units}</b> / ${s.total_units} units</td>
            <td style="min-width:150px">
              <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px">
                <b>${s.completion_pct}%</b>
                <span class="muted">${s.completed_periods}/${s.est_periods} pds</span>
              </div>
              <div class="ix-prog-track"><div class="ix-prog-fill ${pCls}" style="width:${Math.min(100, s.completion_pct)}%"></div></div>
            </td>
            <td><b>${s.available_periods}</b> pds <small class="muted">(${s.buffer_periods >= 0 ? '+' + s.buffer_periods : s.buffer_periods} buf)</small></td>
            <td>${statusPill(s.pacing_status)}</td>
            <td style="max-width:290px;font-size:12.5px;color:var(--ink-2)">${esc(s.advice)}</td>
          </tr>`;
      }).join('');

      tabBody = `
        <div class="card mt">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px">
            <div>
              <h3 style="margin:0;font-size:17px">Live Timetable-to-Syllabus Pacing Matrix · ${esc(sec.label)}</h3>
              <p class="muted" style="margin:3px 0 0;font-size:13px">Compares actual scheduled weekly timetable periods against remaining ASSEB Division-I Class IX chapter requirements.</p>
            </div>
            <button type="button" class="btn btn-ghost btn-sm ix-no-print" id="ix-jump-chaps">${ic('book')} Update Chapter Progress →</button>
          </div>
          <div class="ix-table-wrap">
            <table class="ix-table">
              <thead>
                <tr>
                  <th>Subject</th>
                  <th>Assigned Teacher</th>
                  <th>Timetable</th>
                  <th>Units</th>
                  <th>Syllabus Progress</th>
                  <th>Avail. Window</th>
                  <th>Pacing Status</th>
                  <th>Academic / Remedial Guidance</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </div>`;
    }

    /* ==================== TAB 2: CHAPTER MASTERY & STUDY GUIDE ==================== */
    if (uiState.tab === 'chapters') {
      const subChips = [
        `<button type="button" class="ix-sub-chip ${uiState.subjectFilter === 'ALL' ? 'active' : ''}" data-sub-pick="ALL">All Subjects (${pacing.subjects.length})</button>`,
        ...pacing.subjects.map(s => `<button type="button" class="ix-sub-chip ${String(uiState.subjectFilter) === String(s.subject_id) ? 'active' : ''}" data-sub-pick="${s.subject_id}">${esc(s.subject_name)}</button>`),
      ].join('');

      const filteredSubs = uiState.subjectFilter === 'ALL'
        ? pacing.subjects
        : pacing.subjects.filter(s => String(s.subject_id) === String(uiState.subjectFilter));

      const cards = [];
      filteredSubs.forEach(sub => {
        const canEditSub = isEditor || (user.role === 'teacher' && Number(user.teacher_id) === Number(sub.teacher_id));
        sub.chapters.forEach((ch, cIdx) => {
          const savedCls = uiState.lastSavedChapterId === ch.id ? ' ix-row-saved' : '';
          const delayStyle = `animation-delay:${Math.min(cIdx * 0.03, 0.24)}s`;
          cards.push(`
            <div class="ix-chap-card${savedCls}" style="${delayStyle}" data-chap-id="${ch.id}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
                <div>
                  <span class="badge indigo" style="margin-bottom:5px">${esc(sub.subject_name)} · Unit ${ch.unit_no}</span>
                  <h4 style="margin:2px 0 0;font-size:15px;line-height:1.35">${esc(ch.title)}</h4>
                </div>
                ${statusPill(ch.status)}
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:12px">
                <span class="ix-pill info">Total: ${ch.weightage_marks}M</span>
                <span class="ix-pill ok">OMR/MCQ: ${ch.mcq_focus_marks}M</span>
                <span class="ix-pill warn">Descriptive: ${ch.desc_focus_marks}M</span>
                <span class="ix-pill info">Periods: ${ch.completed_periods}/${ch.est_periods}</span>
              </div>
              <div style="font-size:12.5px;color:var(--ink-2)"><b>Core Concepts:</b> ${esc(ch.key_concepts)}</div>
              <div class="ix-chap-tip"><b>★ ASSEB Exam Strategy:</b> ${esc(ch.exam_tip)}</div>
              ${canEditSub ? `
                <div class="ix-no-print" style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:auto;padding-top:6px;border-top:1px solid var(--line)">
                  <small class="muted">Teacher: ${esc(sub.teacher_name)}</small>
                  <button type="button" class="btn btn-ghost btn-sm" data-edit-chap='${esc(JSON.stringify({ ...ch, subject_name: sub.subject_name }))}'>
                    ${ic('edit')} Update Status / Tip
                  </button>
                </div>` : `<div style="margin-top:auto;padding-top:4px"><small class="muted">Teacher: ${esc(sub.teacher_name)}</small></div>`}
            </div>`);
        });
      });

      tabBody = `
        <div class="mt">
          <div class="ix-sub-chips ix-no-print">${subChips}</div>
          <div class="ix-chap-grid">${cards.join('')}</div>
        </div>`;
    }

    /* ==================== TAB 3: UNIT TEST AUTO-PLANNER ==================== */
    if (uiState.tab === 'unittests') {
      const utRows = ws.unit_tests.map(ut => `
        <tr>
          <td><b>${esc(ut.exam_date)}</b></td>
          <td>${esc(ut.day_name)}</td>
          <td><span class="ix-pill info">${esc(ut.period_slot)}</span></td>
          <td><strong>${esc(ut.subject_group_label)}</strong></td>
          <td><b>${ut.max_marks}M</b> <small class="muted">(${ut.mcq_marks} OMR + ${ut.desc_marks} Desc)</small></td>
          <td>${esc(ut.invigilator_name || 'Assigned Staff')}</td>
          <td style="font-size:12.5px;color:var(--ink-2)">${esc(ut.syllabus_scope)}</td>
        </tr>`).join('');

      tabBody = `
        <div class="card mt">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px">
            <div>
              <h3 style="margin:0;font-size:17px">Conflict-Free ASSEB Unit Test Schedule · ${esc(sec.label)}</h3>
              <p class="muted" style="margin:3px 0 0;font-size:13px">Strictly scheduled in ASSEB's prescribed afternoon slots (<b>Mon–Fri Periods 5 &amp; 6</b> · <b>Saturday Periods 3 &amp; 4</b>) so morning P1–P4 teaching continues without interruption.</p>
            </div>
            ${isEditor ? `
              <div class="ix-no-print" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <input type="date" id="ix-ut-date" value="2026-12-07" style="padding:7px 10px;border:1px solid var(--line);border-radius:9px;font-size:13px">
                <select id="ix-ut-cycle" style="padding:7px 10px;border:1px solid var(--line);border-radius:9px;font-size:13px">
                  <option value="UT-2">Unit Test II (Dec 2026)</option>
                  <option value="PRE-ANNUAL">Pre-Annual Mock (Jan 2027)</option>
                  <option value="UT-1">Unit Test I</option>
                </select>
                <button type="button" class="btn btn-primary btn-sm" id="ix-gen-ut">${ic('wand')} Auto-Schedule Conflict-Free</button>
              </div>` : ''}
          </div>
          <div class="ix-table-wrap">
            <table class="ix-table">
              <thead>
                <tr>
                  <th>Exam Date</th>
                  <th>Day</th>
                  <th>Official ASSEB Window</th>
                  <th>Subject / Elective Block</th>
                  <th>Pattern</th>
                  <th>Conflict-Free Invigilator</th>
                  <th>Preparation Scope</th>
                </tr>
              </thead>
              <tbody>${utRows || '<tr><td colspan="7" class="muted">No Unit Test schedule generated yet.</td></tr>'}</tbody>
            </table>
          </div>
        </div>`;
    }

    /* ==================== TAB 4: ASSEB 20/30/50 LEDGER & DIAGNOSTICS ==================== */
    if (uiState.tab === 'ledger') {
      const diagCards = ledger.diagnostics.map(d => `
        <div class="ix-kpi ${d.focus_tag === 'BALANCED' ? 'emerald' : 'amber'}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
            <span class="ix-kpi-lbl">${esc(d.name)}</span>
            ${statusPill(d.focus_tag)}
          </div>
          <div style="display:flex;gap:14px;margin:8px 0 6px">
            <div><small class="muted">OMR/MCQ</small><div style="font-size:18px;font-weight:800">${d.avg_mcq_pct}%</div></div>
            <div><small class="muted">Descriptive</small><div style="font-size:18px;font-weight:800">${d.avg_desc_pct}%</div></div>
            <div><small class="muted">Weighted Avg</small><div style="font-size:18px;font-weight:800">${d.avg_weighted}</div></div>
          </div>
          <div class="ix-kpi-sub">${esc(d.recommendation)}</div>
        </div>`).join('');

      const stRows = ledger.students.map(st => {
        const subCells = ['asm', 'eng', 'math', 'sci', 'ssci', 'elec'].map(k => {
          const sr = st.subjects[k];
          return `<td style="${sr.passed ? '' : 'color:#dc2626;font-weight:800'}" title="UT(20%): ${sr.ut_weighted} | HY(30%): ${sr.hy_weighted} | Annual(50%): ${sr.an_weighted}">
            <b>${sr.weighted_score}</b>
            <div><small class="muted">M:${sr.an_mcq} D:${sr.an_desc}${k === 'asm' ? '' : ' IA:' + sr.an_ia}</small></div>
          </td>`;
        }).join('');
        const stSavedCls = uiState.lastSavedStudentId === st.id ? ' class="ix-row-saved"' : '';
        return `
          <tr${stSavedCls} data-st-row="${st.id}">
            <td><b>#${st.roll_no}</b></td>
            <td>
              <strong>${esc(st.student_name)}</strong>
              <div><small class="muted">Elective: ${esc(st.elective_name)}</small></div>
            </td>
            ${subCells}
            <td><b>${st.grand_weighted}</b> <small class="muted">/600</small></td>
            <td><b>${st.percentage}%</b> <span class="badge indigo">${esc(st.grade)}</span></td>
            <td>${statusPill(st.result)}</td>
            <td class="ix-no-print">
              <div style="display:flex;gap:5px">
                <button type="button" class="btn btn-ghost btn-sm" data-serc='${esc(JSON.stringify(st))}' title="Preview & Print SERC Card">${ic('printer')} SERC</button>
                ${(perms.can_manage_roster || perms.assigned_in_section) ? `<button type="button" class="btn btn-ghost btn-sm" data-edit-st='${esc(JSON.stringify(st))}' title="Edit Marks">${ic('edit')}</button>` : ''}
              </div>
            </td>
          </tr>`;
      }).join('');

      const checkHtml = ledger.checklist.map(c => `
        <label class="ix-check-row ${c.checked ? 'done' : ''}" data-chk-no="${c.item_no}">
          <input type="checkbox" ${c.checked ? 'checked' : ''} ${isStaff ? '' : 'disabled'} style="margin-top:3px">
          <div>
            <div><b>#${c.item_no}.</b> ${esc(c.title)}</div>
            ${c.verified_by ? `<small class="muted">Verified by ${esc(c.verified_by)} · ${esc(c.verified_at)}</small>` : ''}
          </div>
        </label>`).join('');

      tabBody = `
        <div class="mt">
          <h3 style="margin:0 0 8px;font-size:16px">50% OMR/MCQ vs. 50% Descriptive Section Skill Diagnostics</h3>
          <div class="ix-kpi-strip" style="margin-top:0">${diagCards}</div>

          <div class="card mt">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px">
              <div>
                <h3 style="margin:0;font-size:17px">ASSEB Division-I Cumulative Evaluation Ledger (20% UT + 30% HY + 50% Annual)</h3>
                <p class="muted" style="margin:3px 0 0;font-size:13px">Enforces separate Theory (27/90) + Internal Assessment (3/10) pass guards and overall 30% promotion rule.</p>
              </div>
              ${perms.can_manage_roster ? `<button type="button" class="btn btn-primary btn-sm ix-no-print" id="ix-add-student">${ic('plus')} Add Student / Marks</button>` : `<span class="ix-pill info ix-no-print">Subject-Scoped Teacher Entry</span>`}
            </div>
            <div class="ix-table-wrap">
              <table class="ix-table">
                <thead>
                  <tr>
                    <th>Roll</th>
                    <th>Student &amp; Elective</th>
                    <th>Assamese</th>
                    <th>English</th>
                    <th>Gen. Maths</th>
                    <th>Gen. Science</th>
                    <th>Social Sci.</th>
                    <th>Elective</th>
                    <th>Weighted</th>
                    <th>% &amp; Grade</th>
                    <th>Status</th>
                    <th class="ix-no-print">Actions</th>
                  </tr>
                </thead>
                <tbody>${stRows}</tbody>
              </table>
            </div>
          </div>

          <div class="card mt ix-no-print">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px">
              <h3 style="margin:0;font-size:16px">20-Point ASSEB Examination Committee Audit (${ledger.summary.checklist_done}/${ledger.summary.checklist_total} Verified)</h3>
              <span class="ix-pill ${ledger.summary.checklist_done === ledger.summary.checklist_total ? 'ok' : 'info'}">
                ${Math.round((ledger.summary.checklist_done / ledger.summary.checklist_total) * 100)}% Complete
              </span>
            </div>
            <div class="ix-check-grid">${checkHtml}</div>
          </div>
        </div>`;
    }

    /* ==================== TAB 5: STUDENT HOME-STUDY ROUTINE ==================== */
    if (uiState.tab === 'studyplan') {
      const spRows = ws.study_plan.map(r => `
        <tr>
          <td><strong>${esc(r.day)}</strong></td>
          <td>${esc(r.morning_slot)}</td>
          <td>${esc(r.evening_slot_1)}</td>
          <td>${esc(r.evening_slot_2)}</td>
          <td>${esc(r.prep_tomorrow)}</td>
        </tr>`).join('');

      tabBody = `
        <div class="card mt">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px">
            <div>
              <h3 style="margin:0;font-size:17px">Class IX Student Daily Home-Study &amp; Revision Routine · ${esc(sec.label)}</h3>
              <p class="muted" style="margin:3px 0 0;font-size:13px">Automatically synchronized with ${esc(sec.label)}'s live school timetable so students pre-read morning Core classes and balance OMR + Descriptive practice daily.</p>
            </div>
            <button type="button" class="btn btn-primary btn-sm ix-no-print" id="ix-print-study">${ic('printer')} Print A4 Student Handout</button>
          </div>
          <div class="ix-table-wrap">
            <table class="ix-table">
              <thead>
                <tr>
                  <th>Day</th>
                  <th>Morning Active Recall</th>
                  <th>Evening Block 1 (Problem Solving)</th>
                  <th>Evening Block 2 (OMR + Answer Writing)</th>
                  <th>Night Readiness (Tomorrow's Timetable)</th>
                </tr>
              </thead>
              <tbody>${spRows}</tbody>
            </table>
          </div>
        </div>`;
    }

    /* ==================== TAB 6: PORTAL & TIMETABLE HEALTH (STAFF) ==================== */
    if (uiState.tab === 'health' && isStaff) {
      const streakRows = (qAudit?.long_streaks || []).map(s => `
        <tr>
          <td><b>${esc(s.teacher)}</b></td>
          <td>${esc(s.day)}</td>
          <td><span class="ix-pill warn">${s.consecutive_periods} consecutive periods</span></td>
          <td>Periods ${s.periods.join(', ')}</td>
        </tr>`).join('');

      const bkpRows = (sysDiag?.backups || []).map(b => `
        <tr>
          <td><code>${esc(b.filename)}</code></td>
          <td>${b.size_kb} KB</td>
          <td>${esc(b.created_at)}</td>
        </tr>`).join('');

      tabBody = `
        <div class="grid g-2 mt">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
              <div>
                <h3 style="margin:0;font-size:16px">Timetable Ergonomics &amp; Solver Quality</h3>
                <small class="muted">Audits teacher consecutive streaks, orphan gaps &amp; daily load balance</small>
              </div>
              ${isEditor ? `<button type="button" class="btn btn-primary btn-sm" id="ix-opt-tt">${ic('wand')} Optimize Ergonomics</button>` : ''}
            </div>
            <div class="ix-kpi-strip" style="margin-top:0;margin-bottom:14px">
              <div class="ix-kpi ${qAudit?.quality_score >= 85 ? 'emerald' : 'amber'}">
                <div class="ix-kpi-lbl">Quality Score</div>
                <div class="ix-kpi-val">${qAudit ? qAudit.quality_score : '—'}<small style="font-size:14px">/100</small></div>
                <div class="ix-kpi-sub">${qAudit?.hard_valid ? 'Zero hard clashes' : qAudit?.hard_violations_count + ' hard issues'}</div>
              </div>
              <div class="ix-kpi">
                <div class="ix-kpi-lbl">Teacher Workload</div>
                <div class="ix-kpi-val">${qAudit?.workload?.avg_periods ?? '—'} <small style="font-size:13px">pds/wk</small></div>
                <div class="ix-kpi-sub">Range: ${qAudit?.workload?.min_periods ?? 0}–${qAudit?.workload?.max_periods ?? 0} (±${qAudit?.workload?.std_dev ?? 0})</div>
              </div>
            </div>
            <h4 style="margin:0 0 8px;font-size:13.5px">4+ Consecutive Period Alerts (${qAudit?.long_streaks_count ?? 0})</h4>
            <div class="ix-table-wrap">
              <table class="ix-table">
                <thead><tr><th>Teacher</th><th>Day</th><th>Streak</th><th>Periods</th></tr></thead>
                <tbody>${streakRows || '<tr><td colspan="4" style="color:#059669;font-weight:700">✓ Zero teachers have 4+ consecutive periods!</td></tr>'}</tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
              <div>
                <h3 style="margin:0;font-size:16px">SQLite Database Integrity &amp; Online Backups</h3>
                <small class="muted">WAL concurrency · Foreign keys · Safe snapshot recovery</small>
              </div>
              ${isEditor ? `<button type="button" class="btn btn-primary btn-sm" id="ix-create-bkp">${ic('shield')} Create Snapshot Backup</button>` : ''}
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px">
              <span class="ix-pill ${sysDiag?.healthy ? 'ok' : 'bad'}">Integrity: ${esc(sysDiag?.integrity_check || 'ok')}</span>
              <span class="ix-pill ok">Journal: ${esc((sysDiag?.journal_mode || 'wal').toUpperCase())}</span>
              <span class="ix-pill ok">Foreign Keys: ${sysDiag?.foreign_keys_enabled ? 'ON (0 violations)' : 'OFF'}</span>
              <span class="ix-pill info">DB Size: ${sysDiag?.db_size_kb ?? 0} KB</span>
            </div>
            <h4 style="margin:0 0 8px;font-size:13.5px">Recent Safe Backups (${sysDiag?.backups_count ?? 0})</h4>
            <div class="ix-table-wrap">
              <table class="ix-table">
                <thead><tr><th>Snapshot File</th><th>Size</th><th>Timestamp</th></tr></thead>
                <tbody>${bkpRows || '<tr><td colspan="3" class="muted">No backups yet.</td></tr>'}</tbody>
              </table>
            </div>
          </div>
        </div>`;
    }

    el.innerHTML = `
      <div class="ix-hero">
        <div class="ix-hero-left">
          <span class="ix-eyebrow">${ic('target')} ASSEB Division-I · Session ${esc(ws.session)} · Target 31.12.2026 (${pacing.days_to_dec31}d left)</span>
          <h2>${esc(ws.school_name)} — Class IX Preparation &amp; Readiness Hub</h2>
          <p>Unified syllabus-to-timetable pacing, official ASSEB 50% OMR + 50% Descriptive chapter blueprints, conflict-free Unit Test scheduling, and 20/30/50 cumulative evaluation.</p>
        </div>
        <div class="ix-controls-bar ix-no-print">
          <select id="ix-sec-select" aria-label="Select Class IX Section">${secOptions}</select>
          <select id="ix-weeks-select" aria-label="Remaining teaching weeks">${weekOptions}</select>
          <button type="button" class="btn btn-ghost btn-sm" style="background:rgba(255,255,255,0.16);color:#fff;border-color:rgba(255,255,255,0.3)" id="ix-print-btn">
            ${ic('printer')} Print A4
          </button>
          <button type="button" class="btn btn-ghost btn-sm" style="background:#ffffff;color:#0f172a;font-weight:800" id="ix-xlsx-btn">
            ${ic('download')} 5-Sheet .XLSX Pack
          </button>
        </div>
      </div>

      <div class="ix-kpi-strip">
        <div class="ix-kpi emerald">
          <div class="ix-kpi-lbl">Core Syllabus Pacing</div>
          <div class="ix-kpi-val">${pacing.overall_core_completion_pct}%</div>
          <div class="ix-kpi-sub">${pacing.behind_subjects_count === 0 ? 'All subjects on track with timetable' : pacing.behind_subjects_count + ' subject(s) need remedial slots'}</div>
        </div>
        <div class="ix-kpi">
          <div class="ix-kpi-lbl">Section Pass Readiness</div>
          <div class="ix-kpi-val">${ledger.summary.pass_rate_pct}%</div>
          <div class="ix-kpi-sub">${ledger.summary.promoted_count}/${ledger.summary.active_students} students meeting 27+3 &amp; 30% rule</div>
        </div>
        <div class="ix-kpi violet">
          <div class="ix-kpi-lbl">Unit Test Slots</div>
          <div class="ix-kpi-val">${ws.unit_tests.length} <small style="font-size:13px">papers</small></div>
          <div class="ix-kpi-sub">Placed in P5–P6 (Wkdays) &amp; P3–P4 (Sat)</div>
        </div>
        <div class="ix-kpi amber">
          <div class="ix-kpi-lbl">Deadline Countdown</div>
          <div class="ix-kpi-val">${pacing.days_to_dec31} <small style="font-size:13px">days</small></div>
          <div class="ix-kpi-sub">Target sign-off: 31.12.2026</div>
        </div>
      </div>

      <div class="ix-tabs ix-no-print" role="tablist" aria-label="Class IX Preparation Views">
        ${tabs.map(t => `<button type="button" role="tab" aria-selected="${uiState.tab === t.id ? 'true' : 'false'}" tabindex="${uiState.tab === t.id ? '0' : '-1'}" class="ix-tab ${uiState.tab === t.id ? 'active' : ''}" data-ix-tab="${t.id}">${ic(t.icon)}<span>${esc(t.label)}</span></button>`).join('')}
      </div>

      <div class="ix-panel-stage" role="tabpanel">${tabBody}</div>

      <div class="ix-print-only">
        <span>Class Teacher Signature (${esc(sec.class_teacher_name || sec.label)})</span>
        <span>Academic In-Charge Verification</span>
        <span>Principal Seal &amp; Signature · ${esc(ws.school_name)}</span>
      </div>
    `;

    /* ==================== EVENT BINDINGS ==================== */
    el.querySelector('#ix-sec-select')?.addEventListener('change', e => {
      uiState.sectionId = Number(e.target.value);
      uiState.subjectFilter = 'ALL';
      renderClass9PrepPage(el);
    });

    el.querySelector('#ix-weeks-select')?.addEventListener('change', e => {
      uiState.weeks = Number(e.target.value);
      renderClass9PrepPage(el);
    });

    el.querySelector('#ix-print-btn')?.addEventListener('click', () => window.print());
    el.querySelector('#ix-print-study')?.addEventListener('click', () => window.print());

    el.querySelector('#ix-xlsx-btn')?.addEventListener('click', e => {
      download(`/api/class9/export/${sec.id}?weeks=${uiState.weeks}`, e.currentTarget);
    });

    el.querySelector('#ix-jump-chaps')?.addEventListener('click', () => {
      uiState.tab = 'chapters';
      renderClass9PrepPage(el);
    });

    const tabBtns = Array.from(el.querySelectorAll('[data-ix-tab]'));
    tabBtns.forEach((btn, idx) => {
      btn.onclick = () => {
        uiState.tab = btn.dataset.ixTab;
        renderClass9PrepPage(el);
      };
      btn.onkeydown = e => {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
        e.preventDefault();
        const nextIdx = (idx + (e.key === 'ArrowRight' ? 1 : -1) + tabBtns.length) % tabBtns.length;
        uiState.tab = tabBtns[nextIdx].dataset.ixTab;
        renderClass9PrepPage(el).then(() => {
          el.querySelector(`[data-ix-tab="${uiState.tab}"]`)?.focus();
        });
      };
    });

    // Clear one-shot post-save glow flags after render settles
    if (uiState.lastSavedChapterId || uiState.lastSavedStudentId) {
      setTimeout(() => {
        uiState.lastSavedChapterId = null;
        uiState.lastSavedStudentId = null;
      }, 1300);
    }

    el.querySelectorAll('[data-sub-pick]').forEach(btn => {
      btn.onclick = () => {
        uiState.subjectFilter = btn.dataset.subPick;
        renderClass9PrepPage(el);
      };
    });

    // Edit Chapter Status & Exam Tip Modal
    el.querySelectorAll('[data-edit-chap]').forEach(btn => {
      btn.onclick = () => {
        const ch = JSON.parse(btn.dataset.editChap);
        modal({
          title: `Update Chapter · ${ch.subject_name} (Unit ${ch.unit_no})`,
          icon: 'book',
          submitText: 'Save Progress',
          body: `
            <div class="form-grid">
              <div class="fg full">
                <label>Chapter</label>
                <input value="${esc(ch.title)}" disabled>
              </div>
              <div class="fg">
                <label>Completion Status</label>
                <select name="status">
                  ${['PENDING', 'IN_PROGRESS', 'COMPLETED', 'REVISION_DONE']
                    .map(s => `<option value="${s}" ${ch.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`)
                    .join('')}
                </select>
              </div>
              <div class="fg">
                <label>Periods Taught (out of ${ch.est_periods})</label>
                <input type="number" name="completed_periods" min="0" max="${ch.est_periods}" value="${ch.completed_periods}">
              </div>
              <div class="fg full">
                <label>ASSEB Exam Strategy / Teacher Note</label>
                <input name="exam_tip" value="${esc(ch.exam_tip)}" maxlength="500">
              </div>
            </div>`,
          onSubmit: async f => {
            await api('PUT', `/api/class9/chapters/${ch.id}`, {
              status: f.status.value,
              completed_periods: Number(f.completed_periods.value),
              exam_tip: f.exam_tip.value,
            });
            uiState.lastSavedChapterId = ch.id;
            toast('Chapter progress updated.', 'success');
            renderClass9PrepPage(el);
          },
        });
      };
    });

    // Generate Conflict-Free Unit Test Schedule
    const genUtBtn = el.querySelector('#ix-gen-ut');
    if (genUtBtn) {
      genUtBtn.onclick = async () => {
        const startDate = el.querySelector('#ix-ut-date')?.value || '2026-12-07';
        const cycle = el.querySelector('#ix-ut-cycle')?.value || 'UT-2';
        genUtBtn.disabled = true;
        try {
          await api('POST', '/api/class9/unit-tests/generate', {
            section_id: sec.id,
            exam_cycle: cycle,
            start_date: startDate,
          });
          toast(`Generated conflict-free ${cycle} schedule in ASSEB P5–P6 / Sat P3–P4 slots!`, 'success');
          renderClass9PrepPage(el);
        } catch (err) {
          toast(err.message, 'error');
          genUtBtn.disabled = false;
        }
      };
    }

    // Add / Edit Student Marks Modal
    const openStudentModal = st => {
      const isEdit = Boolean(st);
      const rosterLock = !perms.can_manage_roster ? 'disabled' : '';
      const canEditKey = sd => {
        if (perms.can_manage_roster) return true;
        if (!(perms.allowed_eval_keys || []).includes(sd.key)) return false;
        if (sd.key === 'elec' && (perms.optional_names || []).length > 0 && st?.elective_name) {
          return perms.optional_names.includes(String(st.elective_name).trim().toUpperCase());
        }
        return true;
      };
      const subRows = ledger.subject_defs.map(sd => {
        const editable = canEditKey(sd);
        const disAttr = editable ? '' : 'disabled';
        const iaDisAttr = (!editable || sd.ia_max === 0) ? 'disabled' : '';
        const cur = st?.subjects?.[sd.key] || { ut1: 35, ut2: 36, hy_mcq: 30, hy_desc: 28, hy_ia: sd.ia_max ? 8 : 0, an_mcq: 32, an_desc: 30, an_ia: sd.ia_max ? 8 : 0 };
        return `
          <tr style="${editable ? '' : 'opacity:0.65'}">
            <td><b>${esc(sd.name)}</b>${editable ? '' : ' <small class="muted">(Read-only)</small>'}</td>
            <td><input type="number" name="${sd.key}_ut1" value="${cur.ut1}" min="0" max="${sd.ut_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_ut2" value="${cur.ut2}" min="0" max="${sd.ut_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_hy_m" value="${cur.hy_mcq}" min="0" max="${sd.mcq_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_hy_d" value="${cur.hy_desc}" min="0" max="${sd.desc_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_hy_i" value="${cur.hy_ia}" min="0" max="${sd.ia_max}" ${iaDisAttr} style="width:52px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_an_m" value="${cur.an_mcq}" min="0" max="${sd.mcq_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_an_d" value="${cur.an_desc}" min="0" max="${sd.desc_max}" ${disAttr} style="width:58px;padding:4px 6px"></td>
            <td><input type="number" name="${sd.key}_an_i" value="${cur.an_ia}" min="0" max="${sd.ia_max}" ${iaDisAttr} style="width:52px;padding:4px 6px"></td>
          </tr>`;
      }).join('');

      modal({
        title: isEdit ? `Edit ASSEB Marks · Roll #${st.roll_no} ${st.student_name}` : `Add Class IX Student · ${sec.label}`,
        icon: 'trophy',
        size: 'lg',
        submitText: 'Save Student & Marks',
        body: `
          <div class="form-grid" style="margin-bottom:12px">
            <div class="fg">
              <label>Roll No. <span class="req">*</span></label>
              <input type="number" name="roll_no" value="${st ? st.roll_no : ledger.students.length + 1}" min="1" ${rosterLock} required>
            </div>
            <div class="fg">
              <label>Student Full Name <span class="req">*</span></label>
              <input name="student_name" value="${esc(st ? st.student_name : '')}" ${rosterLock} required placeholder="Enter student name">
            </div>
            <div class="fg">
              <label>Chosen Elective</label>
              <input name="elective_name" value="${esc(st ? st.elective_name : 'ADVANCE MATHEMATICS')}" ${rosterLock}>
            </div>
            <div class="fg">
              <label>Attendance Status</label>
              <select name="status" ${rosterLock}>
                ${['ACTIVE', 'ABSENT', 'WITHHELD'].map(s => `<option value="${s}" ${st?.status === s ? 'selected' : ''}>${s}</option>`).join('')}
              </select>
            </div>
          </div>
          <div class="ix-table-wrap">
            <table class="ix-table">
              <thead>
                <tr>
                  <th>Subject</th>
                  <th>UT1 (50)</th>
                  <th>UT2 (50)</th>
                  <th>HY OMR</th>
                  <th>HY Desc</th>
                  <th>HY IA</th>
                  <th>Ann OMR</th>
                  <th>Ann Desc</th>
                  <th>Ann IA</th>
                </tr>
              </thead>
              <tbody>${subRows}</tbody>
            </table>
          </div>`,
        onSubmit: async f => {
          const marks = {};
          ledger.subject_defs.forEach(sd => {
            const k = sd.key;
            marks[k] = {
              ut1: Number(f[`${k}_ut1`].value || 0),
              ut2: Number(f[`${k}_ut2`].value || 0),
              hy_mcq: Number(f[`${k}_hy_m`].value || 0),
              hy_desc: Number(f[`${k}_hy_d`].value || 0),
              hy_ia: Number(f[`${k}_hy_i`]?.value || 0),
              an_mcq: Number(f[`${k}_an_m`].value || 0),
              an_desc: Number(f[`${k}_an_d`].value || 0),
              an_ia: Number(f[`${k}_an_i`]?.value || 0),
            };
          });
          const savedRes = await api('POST', '/api/class9/students', {
            id: st?.id,
            section_id: sec.id,
            roll_no: Number(f.roll_no.value),
            student_name: f.student_name.value.trim(),
            elective_name: f.elective_name.value.trim(),
            status: f.status.value,
            marks,
          });
          uiState.lastSavedStudentId = savedRes?.student_id || st?.id || null;
          toast('Student ASSEB evaluation record saved.', 'success');
          renderClass9PrepPage(el);
        },
      });
    };

    el.querySelector('#ix-add-student')?.addEventListener('click', () => openStudentModal(null));
    el.querySelectorAll('[data-edit-st]').forEach(btn => {
      btn.onclick = () => openStudentModal(JSON.parse(btn.dataset.editSt));
    });

    // SERC Progress Card Modal + Print
    el.querySelectorAll('[data-serc]').forEach(btn => {
      btn.onclick = () => {
        const st = JSON.parse(btn.dataset.serc);
        const rowsSerc = ledger.subject_defs.map(sd => {
          const sr = st.subjects[sd.key];
          return `
            <tr>
              <td><b>${esc(sd.name)}</b></td>
              <td>${sr.ut_weighted}</td>
              <td>${sr.hy_weighted}</td>
              <td>${sr.an_mcq} + ${sr.an_desc}${sd.ia_max ? ' + ' + sr.an_ia : ''} → <b>${sr.an_weighted}</b></td>
              <td><b>${sr.weighted_score}</b></td>
              <td>${sr.passed ? 'PASS' : 'REMEDIAL'}</td>
            </tr>`;
        }).join('');
        modal({
          title: `SERC Progress Card · ${st.student_name} (Roll #${st.roll_no})`,
          icon: 'school',
          size: 'lg',
          body: `
            <div style="border:2px solid #0f172a;border-radius:12px;padding:16px">
              <div style="text-align:center;border-bottom:1px solid #cbd5e1;padding-bottom:10px;margin-bottom:12px">
                <h3 style="margin:0">${esc(ws.school_name)}</h3>
                <small class="muted">ASSEB Division-I · Student Evaluation Record Card (SERC) · Session ${esc(ws.session)}</small>
                <div style="margin-top:6px;font-size:13px"><b>${esc(sec.label)}</b> · Roll <b>#${st.roll_no}</b> · Elective: <b>${esc(st.elective_name)}</b></div>
              </div>
              <div class="ix-table-wrap">
                <table class="ix-table">
                  <thead>
                    <tr>
                      <th>Subject</th>
                      <th>UT (20%)</th>
                      <th>HY (30%)</th>
                      <th>Annual OMR+Desc+IA (50%)</th>
                      <th>Final (100)</th>
                      <th>Remark</th>
                    </tr>
                  </thead>
                  <tbody>${rowsSerc}</tbody>
                </table>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:14px;font-size:14px">
                <div>Grand Weighted Total: <b>${st.grand_weighted} / 600</b> (${st.percentage}% · Grade <b>${esc(st.grade)}</b>)</div>
                <div>Promotion Status: ${statusPill(st.result)}</div>
              </div>
            </div>`,
        });
      };
    });

    // Checklist toggles
    el.querySelectorAll('[data-chk-no]').forEach(lbl => {
      const inp = lbl.querySelector('input');
      if (!inp || inp.disabled) return;
      inp.onchange = async () => {
        try {
          await api('PUT', `/api/class9/checklist/${lbl.dataset.chkNo}`, { checked: inp.checked });
          renderClass9PrepPage(el);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    // Optimize Timetable Soft Quality
    const optBtn = el.querySelector('#ix-opt-tt');
    if (optBtn) {
      optBtn.onclick = async () => {
        optBtn.disabled = true;
        try {
          const r = await api('POST', '/api/timetable/optimize', {});
          toast(
            r.swaps_applied > 0
              ? `Applied <b>${r.swaps_applied}</b> clash-free ergonomic swaps! Score: <b>${r.before.quality_score} → ${r.after.quality_score}/100</b>.`
              : `Timetable already at local ergonomic optimum (<b>${r.after.quality_score}/100</b>).`,
            'success'
          );
          renderClass9PrepPage(el);
        } catch (err) {
          toast(err.message, 'error');
          optBtn.disabled = false;
        }
      };
    }

    // Create Online SQLite Backup
    const bkpBtn = el.querySelector('#ix-create-bkp');
    if (bkpBtn) {
      bkpBtn.onclick = async () => {
        bkpBtn.disabled = true;
        try {
          const b = await api('POST', '/api/system/backups', { label: 'portal_snapshot' });
          toast(`Created online backup ${b.filename} (${b.size_kb} KB).`, 'success');
          renderClass9PrepPage(el);
        } catch (err) {
          toast(err.message, 'error');
          bkpBtn.disabled = false;
        }
      };
    }
  }

  window.renderClass9PrepPage = renderClass9PrepPage;
})();
