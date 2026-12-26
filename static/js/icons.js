/* Inline SVG icon set (Lucide-style, MIT) */
(function () {
  const P = {
    home: '<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
    users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    user: '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
    layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
    menu: '<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>',
    plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>',
    trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    wand: '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
    x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    check: '<polyline points="20 6 9 17 4 12"/>',
    alert: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>',
    info: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    gamepad: '<line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><line x1="15" y1="13" x2="15.01" y2="13"/><line x1="18" y1="11" x2="18.01" y2="11"/><rect x="2" y="6" width="20" height="12" rx="2"/>',
    trophy: '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2z"/>',
    refresh: '<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>',
    eye: '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
    eyeoff: '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/>',
    lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    school: '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/>',
    briefcase: '<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>',
    clipboard: '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/>',
    puzzle: '<path d="M19.439 7.85c-.049.322.059.648.289.878l1.568 1.568c.47.47.706 1.087.706 1.704s-.235 1.233-.706 1.704l-1.611 1.611a.98.98 0 0 1-.837.276c-.47-.07-.802-.48-.968-.925a2.501 2.501 0 1 0-3.214 3.214c.446.166.855.497.925.968a.979.979 0 0 1-.276.837l-1.61 1.61a2.404 2.404 0 0 1-1.705.707 2.402 2.402 0 0 1-1.704-.706l-1.568-1.568a1.026 1.026 0 0 0-.877-.29c-.493.074-.84.504-1.02.968a2.5 2.5 0 1 1-3.237-3.237c.464-.18.894-.527.967-1.02a1.026 1.026 0 0 0-.289-.877l-1.568-1.568A2.402 2.402 0 0 1 1.998 12c0-.617.236-1.234.706-1.704L4.23 8.77c.24-.24.581-.353.917-.303.515.077.877.528 1.073 1.01a2.5 2.5 0 1 0 3.259-3.259c-.482-.196-.933-.558-1.01-1.073-.05-.336.062-.676.303-.917l1.525-1.525A2.402 2.402 0 0 1 12 1.998c.617 0 1.234.236 1.704.706l1.568 1.568c.23.23.556.338.877.29.493-.074.84-.504 1.02-.968a2.5 2.5 0 1 1 3.237 3.237c-.464.18-.894.527-.967 1.02Z"/>',
    chevron: '<polyline points="6 9 12 15 18 9"/>',
    chevLeft: '<polyline points="15 18 9 12 15 6"/>',
    chevRight: '<polyline points="9 18 15 12 9 6"/>',
    bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    key: '<circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/>',
    coffee: '<path d="M18 8h1a4 4 0 0 1 0 8h-1"/><path d="M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z"/><line x1="6" y1="1" x2="6" y2="4"/><line x1="10" y1="1" x2="10" y2="4"/><line x1="14" y1="1" x2="14" y2="4"/>',
    meal: '<path d="M4 11h16a8 8 0 0 1-16 0Z"/><path d="M6 19h12"/><line x1="9" y1="4" x2="9" y2="7"/><line x1="12" y1="3" x2="12" y2="7"/><line x1="15" y1="4" x2="15" y2="7"/>',
    star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
    hash: '<line x1="4" y1="9" x2="20" y2="9"/><line x1="4" y1="15" x2="20" y2="15"/><line x1="10" y1="3" x2="8" y2="21"/><line x1="16" y1="3" x2="14" y2="21"/>',
    pin: '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
    mail: '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/><polyline points="22,6 12,13 2,6"/>',
    chart: '<line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/>',
    play: '<polygon points="6 3 20 12 6 21 6 3"/>',
    zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    sun: '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>',
    pencil: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
    target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    printer: '<polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/>',
  };
  function icon(name, cls) {
    return `<svg class="ic ${cls || ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || P.info}</svg>`;
  }
  function hydrate(root) {
    (root || document).querySelectorAll('[data-icon]').forEach(el => {
      if (el.dataset.hydrated) return;
      el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon));
      el.dataset.hydrated = '1';
    });
    if (window.SmartOwl) {
      (root || document).querySelectorAll('[data-owl-empty]').forEach(slot => {
        if (slot.dataset.owlMounted) return;
        slot.dataset.owlMounted = '1';
        const owlTheme = document.documentElement.getAttribute('data-appearance') === 'dark' ? 'dark' : 'light';
        window.SmartOwl.mount(slot, { size: 'sm', theme: owlTheme, state: 'sleep', showBubble: false });
      });
    }
  }
  window.icon = icon;
  window.hydrateIcons = hydrate;

  const ART_3D = {
    office: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="28" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <circle cx="22" cy="24" r="7.5" fill="#fbbf24"/><path d="M12 46 C12 36 16 33 22 33 C28 33 32 36 32 46 Z" fill="#1d4ed8"/>
      <circle cx="58" cy="24" r="7.5" fill="#fb923c"/><path d="M48 46 C48 36 52 33 58 33 C64 33 68 36 68 46 Z" fill="#0f766e"/>
      <circle cx="40" cy="19" r="9.5" fill="#fde68a"/><path d="M27 46 C27 33 32 29 40 29 C48 29 53 33 53 46 Z" fill="#1e3a8a"/>
      <path d="M38 30 L42 30 L41 42 L39 42 Z" fill="#ef4444"/>
      <rect x="10" y="44" width="60" height="15" rx="4" fill="#3b82f6" stroke="#ffffff" stroke-width="1.5"/>
      <rect x="27" y="47" width="26" height="9" rx="2" fill="#e0f2fe"/>
    </svg>`,
    pm_poshan: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <path d="M26 14 Q23 8 27 4 M40 12 Q37 6 41 2 M54 14 Q51 8 55 4" fill="none" stroke="#c7d2fe" stroke-width="2.6" stroke-linecap="round"/>
      <ellipse cx="40" cy="57" rx="28" ry="7.5" fill="rgba(15,23,42,0.18)"/>
      <path d="M12 34 C12 52 24 60 40 60 C56 60 68 52 68 34 Z" fill="#cbd5e1" stroke="#4f46e5" stroke-width="2"/>
      <ellipse cx="40" cy="34" rx="28" ry="9" fill="#f8fafc" stroke="#4f46e5" stroke-width="2"/>
      <ellipse cx="40" cy="34" rx="23" ry="6.5" fill="#f59e0b"/>
      <circle cx="32" cy="33" r="2.8" fill="#fef08a"/><circle cx="42" cy="35" r="3" fill="#fef08a"/><circle cx="50" cy="32.5" r="2.5" fill="#fde047"/>
    </svg>`,
    librarian: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <rect x="14" y="42" width="52" height="13" rx="4" fill="#6366f1" stroke="#c7d2fe" stroke-width="1.2"/><rect x="19" y="44" width="44" height="5" rx="2" fill="#f8fafc"/>
      <rect x="16" y="28" width="48" height="13" rx="4" fill="#f59e0b" stroke="#fef3c7" stroke-width="1.2"/><rect x="21" y="30" width="40" height="5" rx="2" fill="#fffbeb"/>
      <rect x="18" y="14" width="44" height="13" rx="4" fill="#10b981" stroke="#a7f3d0" stroke-width="1.2"/><rect x="23" y="16" width="36" height="5" rx="2" fill="#ecfdf5"/>
      <polygon points="46,14 54,14 54,32 50,27 46,32" fill="#ef4444"/>
    </svg>`,
    exams: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="24" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <rect x="18" y="10" width="40" height="50" rx="6" fill="#eff6ff" stroke="#3b82f6" stroke-width="2"/>
      <rect x="29" y="5" width="18" height="8" rx="3" fill="#4f46e5"/>
      <path d="M25 25 L28 28 L33 22 M25 36 L28 39 L33 33" fill="none" stroke="#10b981" stroke-width="2.4" stroke-linecap="round"/>
      <line x1="36" y1="25" x2="51" y2="25" stroke="#64748b" stroke-width="2.5" stroke-linecap="round"/>
      <line x1="36" y1="36" x2="51" y2="36" stroke="#64748b" stroke-width="2.5" stroke-linecap="round"/>
      <path d="M47 47 L63 26 L68 30 L52 51 L45 53 Z" fill="#f59e0b" stroke="#b45309" stroke-width="1.2"/>
    </svg>`,
    students: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <path d="M12 20 C12 16 15 14 19 14 H33 L38 20 H61 C65 20 68 23 68 27 V52 C68 56 65 58 61 58 H19 C15 58 12 56 12 52 Z" fill="#fbbf24" stroke="#d97706" stroke-width="1.6"/>
      <rect x="17" y="25" width="46" height="29" rx="5" fill="#fef3c7"/>
      <circle cx="48" cy="39" r="12" fill="#3b82f6" stroke="#ffffff" stroke-width="2"/>
      <circle cx="48" cy="36" r="4" fill="#ffffff"/><path d="M41 46 C42 42 54 42 55 46" fill="#ffffff"/>
    </svg>`,
    staff: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <circle cx="24" cy="24" r="7" fill="#6366f1"/><path d="M13 50 C13 38 18 34 24 34 C30 34 35 38 35 50 Z" fill="#4f46e5"/>
      <circle cx="56" cy="24" r="7" fill="#8b5cf6"/><path d="M45 50 C45 38 50 34 56 34 C62 34 67 38 67 50 Z" fill="#7c3aed"/>
      <circle cx="40" cy="20" r="9" fill="#f59e0b" stroke="#ffffff" stroke-width="1.6"/>
      <path d="M27 54 C27 38 32 33 40 33 C48 33 53 38 53 54 Z" fill="#0d9488" stroke="#ffffff" stroke-width="1.6"/>
    </svg>`,
    finance: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <ellipse cx="30" cy="49" rx="13" ry="5" fill="#d97706"/><rect x="17" y="42" width="26" height="7" fill="#f59e0b"/><ellipse cx="30" cy="42" rx="13" ry="5" fill="#fcd34d"/>
      <ellipse cx="30" cy="36" rx="13" ry="5" fill="#f59e0b"/><ellipse cx="30" cy="31" rx="13" ry="5" fill="#fde047"/>
      <circle cx="51" cy="39" r="15" fill="#f59e0b" stroke="#fef08a" stroke-width="2"/>
      <text x="51" y="45" text-anchor="middle" font-size="18" font-weight="900" fill="#78350f" font-family="system-ui">₹</text>
    </svg>`,
    assets: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="25" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <polygon points="40,12 64,23 40,34 16,23" fill="#fde68a" stroke="#b45309" stroke-width="1.5"/>
      <polygon points="16,23 40,34 40,58 16,47" fill="#f59e0b" stroke="#b45309" stroke-width="1.5"/>
      <polygon points="64,23 40,34 40,58 64,47" fill="#d97706" stroke="#92400e" stroke-width="1.5"/>
      <polygon points="34,19 46,24.5 52,22 40,16.5" fill="#fef3c7"/>
    </svg>`,
    documents: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="24" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <path d="M22 10 H48 L60 22 V56 C60 59 58 61 55 61 H22 C19 61 17 59 17 56 V15 C17 12 19 10 22 10 Z" fill="#eff6ff" stroke="#3b82f6" stroke-width="2"/>
      <polygon points="48,10 48,22 60,22" fill="#93c5fd"/>
      <rect x="25" y="29" width="16" height="4" rx="2" fill="#6366f1"/><rect x="25" y="38" width="24" height="4" rx="2" fill="#94a3b8"/>
      <rect x="44" y="45" width="5" height="9" rx="1" fill="#3b82f6"/><rect x="51" y="41" width="5" height="13" rx="1" fill="#4f46e5"/>
    </svg>`,
    timetable: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <rect x="14" y="14" width="52" height="45" rx="8" fill="#ffffff" stroke="#4f46e5" stroke-width="2"/>
      <path d="M14 22 C14 17 17 14 22 14 H58 C63 14 66 17 66 22 V28 H14 Z" fill="#4f46e5"/>
      <rect x="21" y="34" width="11" height="8" rx="2" fill="#3b82f6"/><rect x="35" y="34" width="11" height="8" rx="2" fill="#8b5cf6"/><rect x="49" y="34" width="10" height="8" rx="2" fill="#f59e0b"/>
      <rect x="21" y="46" width="11" height="8" rx="2" fill="#10b981"/><rect x="35" y="46" width="11" height="8" rx="2" fill="#06b6d4"/><rect x="49" y="46" width="10" height="8" rx="2" fill="#6366f1"/>
    </svg>`,
    gunotsav: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="23" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <path d="M24 14 H56 V28 C56 38 49 45 40 45 C31 45 24 38 24 28 Z" fill="#fbbf24" stroke="#b45309" stroke-width="1.8"/>
      <path d="M24 18 H15 C15 27 19 31 24 31 M56 18 H65 C65 27 61 31 56 31" fill="none" stroke="#f59e0b" stroke-width="3" stroke-linecap="round"/>
      <rect x="36" y="45" width="8" height="10" fill="#d97706"/><rect x="27" y="54" width="26" height="6" rx="2" fill="#78350f"/>
      <polygon points="40,19 42.5,25 49,25.5 44,29.5 45.5,36 40,32.5 34.5,36 36,29.5 31,25.5 37.5,25" fill="#fef08a"/>
    </svg>`,
    comm: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="24" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <circle cx="40" cy="34" r="22" fill="#6366f1" stroke="#c7d2fe" stroke-width="2"/>
      <path d="M40 20 C33 20 29 25 29 31 V39 L25 44 H55 L51 39 V31 C51 25 47 20 40 20 Z" fill="#fde047"/>
      <circle cx="40" cy="47" r="3" fill="#ffffff"/><circle cx="55" cy="20" r="6" fill="#ef4444" stroke="#ffffff" stroke-width="2"/>
    </svg>`,
    auditor: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="24" ry="6" fill="rgba(15,23,42,0.16)"/>
      <path d="M40 8 L62 17 V34 C62 49 51 58 40 62 C29 58 18 49 18 34 V17 Z" fill="#0ea5e9" stroke="#e0f2fe" stroke-width="2"/>
      <path d="M31 35 L38 42 L51 26" fill="none" stroke="#ffffff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`,
    school: `<svg class="edu-3d-svg" viewBox="0 0 80 72" aria-hidden="true">
      <ellipse cx="40" cy="61" rx="26" ry="6.5" fill="rgba(15,23,42,0.16)"/>
      <polygon points="40,12 68,25 40,38 12,25" fill="#4f46e5" stroke="#c7d2fe" stroke-width="1.8"/>
      <path d="M22 31 V47 C22 52 30 56 40 56 C50 56 58 52 58 47 V31" fill="#3b82f6" stroke="#dbeafe" stroke-width="1.8"/>
      <line x1="60" y1="29" x2="60" y2="48" stroke="#facc15" stroke-width="3" stroke-linecap="round"/>
      <circle cx="60" cy="49" r="3.5" fill="#f59e0b"/>
    </svg>`,
  };
  ART_3D.security = ART_3D.auditor;
  ART_3D.library = ART_3D.librarian;
  ART_3D.meal = ART_3D.pm_poshan;
  ART_3D.accounts = ART_3D.finance;
  ART_3D.inventory = ART_3D.assets;
  ART_3D.reports = ART_3D.documents;
  ART_3D.super_admin = ART_3D.security;

  function routeKeyTo3d(route) {
    const r = String(route || '').toLowerCase();
    if (r.includes('pm-poshan') || r.includes('meal')) return 'pm_poshan';
    if (r.includes('library') || r === 'librarian') return 'librarian';
    if (r.includes('exam') || r.includes('academics') || r.includes('class9') || r === 'subjects') return 'exams';
    if (r.includes('student') || r.includes('portal-student') || r.includes('portal-parent')) return 'students';
    if (r.includes('teacher') || r.includes('staff') || r.includes('attendance')) return 'staff';
    if (r.includes('finance')) return 'finance';
    if (r.includes('office')) return 'office';
    if (r.includes('gunotsav')) return 'gunotsav';
    if (r.includes('comm')) return 'comm';
    if (r.includes('timetable') || r.includes('hs-engine') || r.includes('v2-engine') || r === 'my' || r === 'my-timetable') return 'timetable';
    if (r.includes('security') || r === 'auditor' || r === 'users' || r.includes('registrations')) return 'security';
    return 'school';
  }

  window.EduPortalIcons3D = {
    ART: ART_3D,
    getSvg(key, fallback = 'briefcase') {
      const k = ART_3D[key] ? key : routeKeyTo3d(key);
      return ART_3D[k] || `<span class="edu-3d-fallback">${icon(fallback)}</span>`;
    },
    forRoute: routeKeyTo3d,
  };
})();
