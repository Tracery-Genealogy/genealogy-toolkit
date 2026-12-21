// Timeline page (/timeline). The full list of centuries → decades → entries is
// server-rendered twice: an "events" arrangement (one row per birth and per
// death) and a "people" arrangement (one row per person). This script swaps
// which arrangement is visible and drives four filters that compose: a row shows
// only when it passes branch AND region AND event-type AND century. Empty
// decades and centuries fold away, and the summary line stays honest.

let _tlSel = null;          // branch selection (null/empty = show all)
let _tlType = 'all';        // event-type ('all' | 'born' | 'died')
let _tlCentury = 'all';     // century filter ('all' or a start year as a string)
let _tlRegions = new Set(); // selected region keys (empty = show all)
let _tlTags = new Set();    // selected attribute (attributes-tag) slugs
let _tlGens = new Set();    // selected generation numbers (as strings; '' = unknown)
let _tlSex = new Set();     // selected sexes (M/F; empty = show all)
let _tlQuery = '';          // name search (lower-cased; '' = no filter)
let _tlView = 'events';     // 'events' | 'people'
let _tlHist = localStorage.getItem('tl-history') !== 'off'; // world-history column

document.addEventListener('DOMContentLoaded', () => {
  initViewToggle();
  initTypeFilter();
  initCenturyFilter();
  initMultiFilters();
  initSearch();
  initHistoryToggle();
  // "Direct ancestors only" lives in the global settings menu (settings.js).
  document.addEventListener('settings:change', () => applyFilters());
  if (typeof initBranchFilter === 'function') {
    initBranchFilter({ onChange: sel => { _tlSel = sel; applyFilters(); } });
  } else {
    applyFilters();
  }
});

// ── View toggle (Events ↔ By person) ────────────────────────────────────────
function initViewToggle() {
  const btns = Array.from(document.querySelectorAll('.tl-view-btn'));
  const typeFilter = document.getElementById('tl-typefilter');
  btns.forEach(b => b.addEventListener('click', () => {
    _tlView = b.dataset.view;
    btns.forEach(o => {
      const on = o === b;
      o.classList.toggle('active', on);
      o.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    document.querySelectorAll('.tl-view').forEach(v => {
      v.hidden = v.dataset.view !== _tlView;
    });
    // The event-type filter only makes sense when births and deaths are separate.
    if (typeFilter) typeFilter.classList.toggle('tl-control-off', _tlView !== 'events');
    applyFilters();
  }));
}

// ── Event-type dropdown (All / Births / Deaths) ─────────────────────────────
function initTypeFilter() {
  const wrap = document.getElementById('tl-typefilter');
  if (!wrap) return;
  const btn = wrap.querySelector('.cal-typefilter-btn');
  const panel = wrap.querySelector('.cal-typefilter-panel');
  const opts = Array.from(wrap.querySelectorAll('.cal-type-opt'));

  const setType = type => {
    _tlType = type;
    opts.forEach(o => {
      const on = o.dataset.type === type;
      o.classList.toggle('active', on);
      o.setAttribute('aria-checked', on ? 'true' : 'false');
      if (on) wrap.querySelector('.cal-typefilter-label').textContent = o.textContent;
    });
    btn.classList.toggle('active', type !== 'all');
  };

  btn.addEventListener('click', () => {
    const show = panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !show);
    btn.setAttribute('aria-expanded', show ? 'true' : 'false');
  });
  opts.forEach(o => o.addEventListener('click', () => {
    setType(o.dataset.type);
    panel.classList.add('hidden');
    btn.setAttribute('aria-expanded', 'false');
    applyFilters();
  }));
  document.addEventListener('click', e => {
    if (!wrap.contains(e.target)) { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
  });
}

// ── Century quick-filter pills ──────────────────────────────────────────────
function initCenturyFilter() {
  const nav = document.getElementById('tl-centfilter');
  if (!nav) return;
  const pills = Array.from(nav.querySelectorAll('.tl-cent-pill'));
  pills.forEach(p => p.addEventListener('click', () => {
    _tlCentury = p.dataset.century;
    pills.forEach(o => o.classList.toggle('active', o === p));
    applyFilters();
  }));
}

// ── Site-wide Filter ────────────────────────────────────────────────────────
// Sex / Generations / Attributes / Regions come from the site-wide Filter (lens.js):
// live Sets restored from the URL; a change re-runs render via the branch filter's onChange.
function initMultiFilters() {
  _tlRegions = Lens.sets.regions;
  _tlTags = Lens.sets.tags;
  _tlGens = Lens.sets.gens;
  _tlSex = Lens.sets.sex;
}

// ── World-history column toggle (remembered across visits) ──────────────────
function initHistoryToggle() {
  const btn = document.getElementById('tl-hist-toggle');
  if (!btn) return;
  const sync = () => {
    btn.classList.toggle('active', _tlHist);
    btn.setAttribute('aria-pressed', _tlHist ? 'true' : 'false');
  };
  sync();
  btn.addEventListener('click', () => {
    _tlHist = !_tlHist;
    localStorage.setItem('tl-history', _tlHist ? 'on' : 'off');
    sync();
    applyFilters();
  });
}

// Most history events one decade's column shows, and one gap line holds; the
// heaviest win.
const TL_HIST_PER_DECADE = 3;
// Lightest event worth a gap line of its own (decades with no family on screen).
const TL_GAP_MIN_WEIGHT = 2;

const _tlHistory = (() => {
  const el = document.getElementById('tl-history-data');
  try { return el ? JSON.parse(el.textContent) : []; } catch (e) { return []; }
})();

// Place the world-history events among the decades on screen. An event shows
// when it touches a place of the people on screen (their whole region chains,
// so an immigrant brings their homeland's history) or is world-wide. It lands:
//   - in its own decade's column, when that decade is on screen;
//   - else, for a span, in the first later decade on screen it overlaps,
//     marked as under way;
//   - else, if heavy enough, on a gap line between the decades on screen
//     around it (never before the first or after the last, so a century
//     filter doesn't pile up the rest of history at its edges).
// Rebuilt on every filter change; the decades on screen move with the filters.
function applyHistory(view) {
  const page = document.getElementById('timeline-page');
  page.classList.toggle('tl-hist-on', _tlHist);
  const legend = document.getElementById('tl-hist-legend');
  if (legend) legend.hidden = !_tlHist;
  document.querySelectorAll('.tl-hist, .tl-gap').forEach(n => n.remove());
  if (!_tlHist || !_tlHistory.length) return;

  const decs = Array.from(view.querySelectorAll('.tl-century:not(.tl-hidden) .tl-decade-grp:not(.tl-hidden)'))
    .map(el => ({ el, start: +el.dataset.decade, century: +el.closest('.tl-century').dataset.century }));
  if (!decs.length) return;

  const places = new Set();
  view.querySelectorAll('.tl-event:not(.tl-hidden)').forEach(li => {
    (li.dataset.regions || '').split('|').forEach(k => k && places.add(k));
  });
  const matches = e => e.places === '*' || e.places.split('|').some(k => places.has(k));

  const columns = new Map();   // decade element → [{e, carried}]
  const gaps = new Map();      // "after:i" | "before:i" → [e]
  const push = (map, key, item) => { if (!map.has(key)) map.set(key, []); map.get(key).push(item); };
  const first = decs[0].start, last = decs[decs.length - 1].start;

  _tlHistory.forEach(e => {
    if (!matches(e)) return;
    const home = Math.floor(e.year / 10) * 10;
    const own = decs.find(d => d.start === home);
    if (own) return push(columns, own.el, { e, carried: false });
    const later = e.end > e.year && decs.find(d => d.start > home && d.start <= e.end);
    if (later) return push(columns, later.el, { e, carried: true });
    if (e.weight < TL_GAP_MIN_WEIGHT || home < first || home > last) return;
    const next = decs.findIndex(d => d.start > home);
    // File the line under the century it belongs to: after the previous decade
    // when that one shares its century, else before the next.
    const prev = next - 1;
    const century = Math.floor(e.year / 100) * 100;
    push(gaps, decs[prev].century === century ? 'after:' + prev : 'before:' + next, e);
  });

  const heaviest = (items, w) => items
    .map((x, i) => [x, w(x), i])
    .sort((a, b) => b[1] - a[1] || a[2] - b[2])
    .slice(0, TL_HIST_PER_DECADE)
    .sort((a, b) => a[2] - b[2])
    .map(x => x[0]);

  columns.forEach((items, decEl) => {
    const aside = document.createElement('aside');
    aside.className = 'tl-hist';
    aside.setAttribute('aria-label', 'World history');
    heaviest(items, x => x.e.weight).forEach(({ e, carried }) => {
      aside.appendChild(histEvent(e, carried, true));
    });
    decEl.querySelector('.tl-decade-body').appendChild(aside);
  });

  gaps.forEach((items, key) => {
    const [side, i] = key.split(':');
    const box = document.createElement('div');
    box.className = 'tl-gap';
    box.setAttribute('aria-label', 'World history between these decades');
    heaviest(items, e => e.weight).forEach(e => box.appendChild(histEvent(e, false, false)));
    const anchor = decs[+i].el;
    anchor.parentNode.insertBefore(box, side === 'after' ? anchor.nextSibling : anchor);
  });
}

// One history event. Built with textContent: the data is ours, but stays inert.
function histEvent(e, carried, withNote) {
  const div = document.createElement('div');
  div.className = 'tl-hist-ev tl-lane-' + e.lane;
  const add = (cls, text) => {
    const s = document.createElement('span');
    s.className = cls;
    s.textContent = text;
    div.appendChild(s);
    return s;
  };
  add('tl-hist-yr', e.label);
  // The title reads more at its source, in a new tab.
  if (/^https:\/\//.test(e.source || '')) {
    const a = document.createElement('a');
    a.className = 'tl-hist-title tl-hist-link';
    a.href = e.source;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.textContent = e.title;
    a.title = 'Read more';
    div.appendChild(a);
  } else {
    add('tl-hist-title', e.title);
  }
  if (carried) add('tl-hist-carry', 'under way');
  if (e.note) {
    if (withNote) add('tl-hist-note', e.note);
    else div.title = e.note;
  }
  return div;
}

// ── Name search ─────────────────────────────────────────────────────────────
function initSearch() {
  const search = document.getElementById('tl-search');
  if (!search) return;
  search.addEventListener('input', () => {
    _tlQuery = search.value.trim().toLowerCase();
    applyFilters();
  });
}

// ── Single visibility pass over the active view ─────────────────────────────
function applyFilters() {
  const view = document.querySelector('.tl-view[data-view="' + _tlView + '"]');
  if (!view) return;

  const total = document.querySelectorAll('#branch-filter .branch-filter-option input').length;
  const showAllBranches = !_tlSel || _tlSel.size === 0 || _tlSel.size === total;
  const typeActive = _tlView === 'events' && _tlType !== 'all';

  view.querySelectorAll('.tl-event').forEach(li => {
    const branchOk = showAllBranches || _tlSel.has(li.dataset.branch);
    const typeOk = !typeActive || li.dataset.kind === _tlType;
    const centOk = _tlCentury === 'all' || li.dataset.century === _tlCentury;
    let regionOk = true;
    if (_tlRegions.size) {
      const keys = (li.dataset.regions || '').split('|').filter(Boolean);
      regionOk = keys.some(k => _tlRegions.has(k));
    }
    const tagsOk = !_tlTags.size ||
      (li.dataset.tags || '').split('|').some(k => _tlTags.has(k));
    const genOk = !_tlGens.size || _tlGens.has(li.dataset.gen || '');
    const sexOk = !_tlSex.size || _tlSex.has(li.dataset.sex || '');
    const lineOk = !window.siteSettings || !siteSettings.directOnly || li.dataset.direct === '1';
    const focalOk = !window.FocalFilter || FocalFilter.pass(li.dataset.slug);
    const nameOk = !_tlQuery || (li.dataset.name || '').toLowerCase().includes(_tlQuery);
    li.classList.toggle('tl-hidden', !(branchOk && typeOk && centOk && regionOk && tagsOk && genOk && sexOk && lineOk && focalOk && nameOk));
  });

  const isVisible = li => !li.classList.contains('tl-hidden');
  let bornN = 0, diedN = 0, personN = 0, centN = 0;

  view.querySelectorAll('.tl-decade-grp').forEach(grp => {
    const shown = Array.from(grp.querySelectorAll('.tl-event')).filter(isVisible);
    grp.classList.toggle('tl-hidden', shown.length === 0);
  });
  view.querySelectorAll('.tl-century').forEach(cent => {
    const shown = Array.from(cent.querySelectorAll('.tl-event')).filter(isVisible);
    cent.classList.toggle('tl-hidden', shown.length === 0);
    if (shown.length) {
      centN++;
      shown.forEach(e => {
        if (e.dataset.kind === 'born') bornN++;
        else if (e.dataset.kind === 'died') diedN++;
        else personN++;
      });
    }
    const badge = cent.querySelector('.tl-century-count');
    if (badge) badge.textContent = shown.length;
  });

  updateSummary(bornN, diedN, personN, centN);
  applyHistory(view);

  // Visible-century set (and active view) changed → refresh the expand/collapse
  // control's gray-out.
  if (window.ecRefreshAll) window.ecRefreshAll();
}

function updateSummary(born, died, people, centuries) {
  const el = document.getElementById('tl-summary');
  if (!el) return;
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);
  const span = ' across ' + plural(centuries, 'century', 'centuries') + '.';
  let head;
  if (_tlView === 'people') {
    head = plural(people, 'person', 'people');
  } else if (_tlType === 'born') {
    head = plural(born, 'birth', 'births');
  } else if (_tlType === 'died') {
    head = plural(died, 'death', 'deaths');
  } else {
    head = plural(born + died, 'event', 'events') +
      ' (' + plural(born, 'birth', 'births') + ', ' + plural(died, 'death', 'deaths') + ')';
  }
  el.textContent = head + span;
}
