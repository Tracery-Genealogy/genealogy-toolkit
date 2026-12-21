// Calendar page (/calendar). The full Jan–Dec list is server-rendered; this
// script (1) resolves "On this day" in the browser so the frozen static build
// still shows the real current date, (2) wires the top-bar branch filter, and
// (3) drives the event-type dropdown (All / Births / Deaths). Branch and type
// filters compose: an event shows only when it passes both.

const CAL_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December'];
const CAL_TYPE_STORE = 'calEventType';

let _calSel = null;        // current branch selection (null/empty = show all)
let _calType = 'all';      // current event-type filter ('all' | 'born' | 'died' | …)
let _calRegions = new Set(); // selected region keys (empty = show all)
let _calTags = new Set();    // selected attribute (attributes-tag) slugs
let _calGens = new Set();    // selected generation numbers (as strings; '' = unknown)
let _calSex = new Set();     // selected sexes (M/F; empty = show all)
let _calQuery = '';        // name search (lower-cased; '' = no filter)

document.addEventListener('DOMContentLoaded', () => {
  initTypeFilter();
  initMultiFilters();
  initSearch();
  initJumpOpen();
  // "Direct ancestors only" lives in the global settings menu (settings.js).
  document.addEventListener('settings:change', () => applyFilters());
  // Branch filter: base.html's tree-filter.js exposes initBranchFilter; adopt
  // this page's onChange so the shared "Families ▾" dropdown filters the calendar.
  if (typeof initBranchFilter === 'function') {
    initBranchFilter({ onChange: sel => { _calSel = sel; refreshCalendar(); } });
  } else {
    refreshCalendar();
  }
});

// Month sections are now collapsible <details>; a jump-nav link should open its
// target month before the browser scrolls the anchor into view.
function initJumpOpen() {
  document.querySelectorAll('.cal-jump-link').forEach(link => {
    link.addEventListener('click', () => {
      const target = document.querySelector(link.getAttribute('href'));
      if (target && target.tagName === 'DETAILS') target.open = true;
    });
  });
}

// ── Event-type dropdown ─────────────────────────────────────────────────────
function initTypeFilter() {
  const wrap = document.getElementById('cal-typefilter');
  if (!wrap) return;
  const btn = wrap.querySelector('.cal-typefilter-btn');
  const panel = wrap.querySelector('.cal-typefilter-panel');
  const opts = Array.from(wrap.querySelectorAll('.cal-type-opt'));

  // Restore selection: URL ?type= wins (shareable), else localStorage.
  const urlType = new URLSearchParams(location.search).get('type');
  let stored = null;
  try { stored = localStorage.getItem(CAL_TYPE_STORE); } catch (e) {}
  const initial = urlType || stored || 'all';
  if (opts.some(o => o.dataset.type === initial)) _calType = initial;

  const setType = (type, persist) => {
    _calType = type;
    opts.forEach(o => {
      const on = o.dataset.type === type;
      o.classList.toggle('active', on);
      o.setAttribute('aria-checked', on ? 'true' : 'false');
      if (on) wrap.querySelector('.cal-typefilter-label').textContent = o.textContent;
    });
    btn.classList.toggle('active', type !== 'all');
    if (persist) {
      try { localStorage.setItem(CAL_TYPE_STORE, type); } catch (e) {}
      const params = new URLSearchParams(location.search);
      if (type === 'all') params.delete('type'); else params.set('type', type);
      const qs = params.toString();
      history.replaceState(null, '', qs ? '?' + qs : location.pathname);
    }
  };

  btn.addEventListener('click', () => {
    const show = panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !show);
    btn.setAttribute('aria-expanded', show ? 'true' : 'false');
  });
  opts.forEach(o => o.addEventListener('click', () => {
    setType(o.dataset.type, true);
    panel.classList.add('hidden');
    btn.setAttribute('aria-expanded', 'false');
    refreshCalendar();
  }));
  document.addEventListener('click', e => {
    if (!wrap.contains(e.target)) { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
  });

  setType(_calType, false);  // reflect restored value in the button + options
}

// ── Site-wide Filter ────────────────────────────────────────────────────────
// Sex / Generations / Attributes / Regions come from the site-wide Filter (lens.js):
// live Sets restored from the URL; a change re-runs render via the branch filter's onChange.
function initMultiFilters() {
  _calRegions = Lens.sets.regions;
  _calTags = Lens.sets.tags;
  _calGens = Lens.sets.gens;
  _calSex = Lens.sets.sex;
}

// ── Name search ─────────────────────────────────────────────────────────────
function initSearch() {
  const search = document.getElementById('cal-search');
  if (!search) return;
  search.addEventListener('input', () => {
    _calQuery = search.value.trim().toLowerCase();
    applyFilters();
  });
}

function refreshCalendar() {
  buildToday();
  applyFilters();
}

// Clone today's matching day rows into the "On this day" hero. Runs before the
// filter pass so the cloned events get filtered alongside the originals.
function buildToday() {
  const hero = document.getElementById('cal-today');
  const list = document.getElementById('cal-today-events');
  const dateLabel = document.getElementById('cal-today-date');
  if (!hero || !list) return;

  const now = new Date();
  const mo = now.getMonth() + 1, da = now.getDate();
  const md = String(mo).padStart(2, '0') + '-' + String(da).padStart(2, '0');
  if (dateLabel) dateLabel.textContent = ' — ' + CAL_MONTHS[mo - 1] + ' ' + da;

  list.innerHTML = '';
  const day = document.querySelector('.cal-day[data-md="' + md + '"]');
  if (day) {
    day.querySelectorAll('.cal-events > .cal-event').forEach(li => {
      list.appendChild(li.cloneNode(true));
    });
  }
  hero.hidden = false;
}

// Single visibility pass for both filters. An event is hidden when its branch is
// filtered out (.branch-hidden) or its type is filtered out (.type-hidden); a day
// or month with nothing visible folds away. Also keeps the summary + "on this
// day" empty-state honest.
function applyFilters() {
  const sel = _calSel;
  const total = document.querySelectorAll('#branch-filter .branch-filter-option input').length;
  const showAllBranches = !sel || sel.size === 0 || sel.size === total;

  document.querySelectorAll('.calendar-page .cal-event').forEach(li => {
    li.classList.toggle('branch-hidden', !showAllBranches && !sel.has(li.dataset.branch));
    li.classList.toggle('type-hidden', _calType !== 'all' && !li.classList.contains('cal-event-' + _calType));
    li.classList.toggle('name-hidden', !!_calQuery && !(li.dataset.name || '').toLowerCase().includes(_calQuery));
    li.classList.toggle('region-hidden', _calRegions.size > 0 &&
      !(li.dataset.regions || '').split('|').some(k => _calRegions.has(k)));
    li.classList.toggle('tags-hidden', _calTags.size > 0 &&
      !(li.dataset.tags || '').split('|').some(k => _calTags.has(k)));
    li.classList.toggle('gen-hidden', _calGens.size > 0 && !_calGens.has(li.dataset.gen || ''));
    li.classList.toggle('sex-hidden', _calSex.size > 0 && !_calSex.has(li.dataset.sex || ''));
    li.classList.toggle('line-hidden', !!window.siteSettings && siteSettings.directOnly && li.dataset.direct !== '1');
    li.classList.toggle('focal-hidden', !!window.FocalFilter && !FocalFilter.pass(li.dataset.slug));
  });

  const isVisible = li => !li.classList.contains('branch-hidden') && !li.classList.contains('type-hidden') &&
    !li.classList.contains('name-hidden') && !li.classList.contains('region-hidden') &&
    !li.classList.contains('tags-hidden') && !li.classList.contains('gen-hidden') &&
    !li.classList.contains('sex-hidden') && !li.classList.contains('line-hidden') &&
    !li.classList.contains('focal-hidden');

  let bornN = 0, diedN = 0, dayN = 0;
  document.querySelectorAll('.calendar-page .cal-day').forEach(day => {
    const events = Array.from(day.querySelectorAll('.cal-events > .cal-event'));
    const shown = events.filter(isVisible);
    day.classList.toggle('cal-hidden', shown.length === 0);
    if (shown.length) {
      dayN++;
      shown.forEach(e => { if (e.classList.contains('cal-event-born')) bornN++; else diedN++; });
    }
  });
  document.querySelectorAll('.calendar-page .cal-month[data-month]').forEach(m => {
    if (!m.querySelector('.cal-day')) return;
    m.classList.toggle('cal-hidden', !m.querySelector('.cal-day:not(.cal-hidden)'));
    const badge = m.querySelector('.cal-month-count');
    if (badge) badge.textContent = m.querySelectorAll('.cal-events > .cal-event').length
      ? Array.from(m.querySelectorAll('.cal-events > .cal-event')).filter(isVisible).length
      : '';
  });

  updateSummary(bornN, diedN, dayN);

  // The hero may now hold filtered-out clones; reflect that in its empty state.
  const todayList = document.getElementById('cal-today-events');
  const todayEmpty = document.getElementById('cal-today-empty');
  if (todayList && todayEmpty) {
    todayEmpty.hidden = !!todayList.querySelector(
      '.cal-event:not(.branch-hidden):not(.type-hidden):not(.name-hidden):not(.region-hidden):not(.tags-hidden):not(.gen-hidden):not(.sex-hidden):not(.line-hidden):not(.focal-hidden)');
  }

  // Visible-month set changed → refresh the expand/collapse control's gray-out.
  if (window.ecRefreshAll) window.ecRefreshAll();
}

function updateSummary(born, died, days) {
  const el = document.getElementById('cal-summary');
  if (!el) return;
  const tot = born + died;
  const plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's');
  let parts;
  if (_calType === 'born') parts = plural(born, 'birth');
  else if (_calType === 'died') parts = plural(died, 'death');
  else parts = plural(tot, 'event') + ' (' + plural(born, 'birth') + ', ' + plural(died, 'death') + ')';
  el.textContent = parts + ' across ' + plural(days, 'day') + ' of the year.';
}
