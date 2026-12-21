// Library pages: Sources / Context / Open questions tabs, per-tab group-by, plus the
// shared top-bar branch filter and a text search.
//
// Every card is server-rendered once (into its default-axis sections) and carries
// data-branch / data-sort plus the axis keys (data-type/-decade/-category/-status).
// This script moves those nodes between group sections when the axis changes and
// only counts visible ones when filtering. State round-trips through the URL
// (?tab, ?group, ?q); ?branches= is owned by the top-bar branch filter.
(function () {
  const page = document.getElementById('research-page');
  if (!page) return;

  const TAB_DEFAULT_GROUP = { sources: 'type', context: 'category', hypotheses: 'status' };
  const TAB_AXES = { sources: ['type', 'branch', 'decade'],
                     context: ['category', 'branch', 'region', 'date'],
                     hypotheses: ['status', 'branch'] };
  const BRANCH_ORDER = (page.dataset.branches || '').split('|').filter(Boolean);
  // Canonical place order for the region axis (regions.sort_key: geographic),
  // emitted by the server on the context pane; places not listed sort last, alpha.
  const REGION_ORDER = (document.querySelector('.research-pane[data-region-order]')?.dataset.regionOrder || '')
    .split('|').filter(Boolean);
  // Mirror vault's _CONTEXT_CATEGORY_ORDER/_LABELS and _HYPOTHESIS_STATUS_ORDER/_LABELS
  // so a client-side regroup matches the server's default ordering exactly.
  const CATEGORY_ORDER = ['surname', 'place', 'community', 'migration', 'event', 'customs',
                          'reference', 'other'];
  const CATEGORY_LABELS = { surname: 'Surnames', place: 'Places', community: 'Communities',
                            migration: 'Migrations', event: 'Events', customs: 'Customs',
                            reference: 'Reference', other: 'Other' };
  const STATUS_ORDER = ['open', 'supported', 'rejected', 'superseded'];
  const STATUS_LABELS = { open: 'Open', supported: 'Supported', rejected: 'Rejected',
                          superseded: 'Superseded' };

  const state = { tab: 'sources', group: 'type', branches: new Set(),
                  regions: new Set(), categories: new Set(), q: '', view: 'cards' };
  let urlTimer = null;

  // Per-tab pane state. cards is captured once from the server DOM; currentGroup
  // tracks which axis its sections are currently built for (the server default to
  // start), so we only rebuild when the axis actually changes.
  const panes = {};
  const groupByTab = {};
  document.querySelectorAll('.research-pane').forEach(p => {
    const tab = p.dataset.tab;
    panes[tab] = { el: p, cards: [...p.querySelectorAll('.research-card')],
                   currentGroup: p.dataset.defaultGroup };
    groupByTab[tab] = p.dataset.defaultGroup;
  });

  const tabSelect = document.querySelector('.names-tab-select');
  const search = document.getElementById('research-search');

  // ── URL sync ────────────────────────────────────────────────────────────────
  function syncURL() {
    // Each section is now its own page (/research/<section>), so the URL only needs to
    // round-trip the within-page group axis and search text.
    const params = new URLSearchParams(location.search);
    params.delete('tab');
    state.group !== TAB_DEFAULT_GROUP[state.tab]
      ? params.set('group', state.group) : params.delete('group');
    state.q ? params.set('q', state.q) : params.delete('q');
    state.view === 'list' ? params.set('view', 'list') : params.delete('view');
    const qs = params.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }

  // ── Grouping: key/label/order for a card on a given axis ──────────────────────
  function keyLabel(card, axis) {
    if (axis === 'branch') {
      const b = (card.dataset.branch || '').split('|')[0];
      return b ? { key: b, label: b, ord: BRANCH_ORDER.indexOf(b), sub: b.toLowerCase() }
               : { key: 'General', label: 'General', ord: 9999, sub: 'general' };
    }
    if (axis === 'type') {
      const v = card.dataset.type || 'Other';
      return { key: v, label: v, ord: v === 'Other' ? 1 : 0, sub: v.toLowerCase() };
    }
    if (axis === 'decade') {
      const v = card.dataset.decade || 'Undated';
      return { key: v, label: v, ord: v === 'Undated' ? -1 : parseInt(v, 10), sub: v };
    }
    if (axis === 'date') {
      // Century buckets from the note's start year ("1638" → 1600s), oldest first.
      const y = parseInt(card.dataset.start, 10);
      if (!y) return { key: 'undated', label: 'Undated', ord: 99999, sub: 'zzz' };
      const c = Math.floor(y / 100) * 100;
      return { key: String(c), label: c + 's', ord: c, sub: String(c) };
    }
    if (axis === 'category') {
      const v = card.dataset.category || '';
      const i = CATEGORY_ORDER.indexOf(v);
      return i >= 0 ? { key: v, label: CATEGORY_LABELS[v], ord: i, sub: v }
                    : { key: 'uncategorized', label: 'Uncategorized', ord: 9999, sub: 'zzz' };
    }
    // status
    const v = card.dataset.status || '';
    const i = STATUS_ORDER.indexOf(v);
    return i >= 0 ? { key: v, label: STATUS_LABELS[v], ord: i, sub: v }
                  : { key: 'unassessed', label: 'Unassessed', ord: 9999, sub: 'zzz' };
  }

  function regroup(tab, axis) {
    const info = panes[tab];
    const groups = new Map();
    const add = (kl, card) => {
      let g = groups.get(kl.key);
      if (!g) { g = { label: kl.label, ord: kl.ord, sub: kl.sub, cards: [] }; groups.set(kl.key, g); }
      g.cards.push(card);
    };
    info.cards.forEach(card => {
      if (axis === 'region') {
        // Multi-membership, like /regions: a chained note ("Switzerland → France →
        // OH") appears under every place. The original node goes to the first
        // group; the rest get clones (discarded on the next replaceChildren —
        // info.cards stays originals-only). Group order follows REGION_ORDER.
        const places = (card.dataset.regions || '').split('|')
          .filter(p => p && p !== 'Immigrants');
        if (!places.length) {
          add({ key: 'unplaced', label: 'Unplaced', ord: 99999, sub: 'zzz' }, card);
          return;
        }
        places.forEach((p, i) => {
          const ord = REGION_ORDER.indexOf(p);
          add({ key: p, label: p, ord: ord >= 0 ? ord : 9000, sub: p.toLowerCase() },
              i === 0 ? card : card.cloneNode(true));
        });
        return;
      }
      add(keyLabel(card, axis), card);
    });
    const ordered = [...groups.entries()].sort((a, b) => {
      if (axis === 'decade') {
        if (a[1].ord < 0) return 1;     // Undated last
        if (b[1].ord < 0) return -1;
        return b[1].ord - a[1].ord;     // newest decade first
      }
      if (a[1].ord !== b[1].ord) return a[1].ord - b[1].ord;
      return a[1].sub < b[1].sub ? -1 : 1;
    });
    // Stamp the active axis on the pane — style.css hides marks the grouping
    // already states (category chips under "By category", branch marks under
    // "By branch", status pills under "By status").
    info.el.dataset.group = axis;
    const container = info.el.querySelector('.research-groups');
    container.replaceChildren();
    // Within a group: chronological on the date axis, alphabetical otherwise.
    const cardSort = axis === 'date'
      ? (a, b) => (parseInt(a.dataset.start, 10) || 99999) - (parseInt(b.dataset.start, 10) || 99999)
      : (a, b) => ((a.dataset.sort || '') < (b.dataset.sort || '') ? -1 : 1);
    ordered.forEach(([key, g]) => {
      const cards = g.cards.slice().sort(cardSort);
      const det = document.createElement('details');
      det.className = 'body-section topics-group research-group';
      det.dataset.key = key; det.open = true;
      const sum = document.createElement('summary');
      sum.append(document.createTextNode(g.label + ' '));
      const cnt = document.createElement('span');
      cnt.className = 'topics-group-count research-group-count';
      cnt.textContent = cards.length;
      sum.appendChild(cnt);
      const content = document.createElement('div'); content.className = 'body-section-content';
      const wrap = document.createElement('div'); wrap.className = 'research-grid';
      cards.forEach(c => wrap.appendChild(c));
      content.appendChild(wrap);
      det.append(sum, content);
      container.appendChild(det);
    });
  }

  // Build the active axis's sections for a pane, only if they aren't already.
  function ensurePane(tab, force) {
    const info = panes[tab];
    const want = groupByTab[tab];
    if (!force && info.currentGroup === want) return;
    regroup(tab, want);
    info.currentGroup = want;
  }

  // ── Tabs ──────────────────────────────────────────────────────────────────
  const groupSelect = document.querySelector('.research-groupby-select');
  function updateGroupbyButtons() {
    if (groupSelect) groupSelect.value = groupByTab[state.tab];
  }
  function setTab(tab) {
    if (!panes[tab]) return;
    state.tab = tab;
    state.group = groupByTab[tab];
    document.querySelectorAll('.names-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.tab === tab));
    document.querySelectorAll('.research-pane').forEach(p =>
      p.classList.toggle('hidden', p.dataset.tab !== tab));
    if (tabSelect) tabSelect.value = tab;
    updateGroupbyButtons();
    ensurePane(tab);
    applyFilters();
    syncURL();
  }
  document.querySelectorAll('.names-tab').forEach(b =>
    b.addEventListener('click', () => setTab(b.dataset.tab)));
  if (tabSelect) tabSelect.addEventListener('change', () => setTab(tabSelect.value));

  // ── Group-by ────────────────────────────────────────────────────────────────
  function setGroup(group) {
    if (!TAB_AXES[state.tab].includes(group)) return;
    groupByTab[state.tab] = group;
    state.group = group;
    updateGroupbyButtons();
    ensurePane(state.tab, true);
    applyFilters();
    syncURL();
  }
  if (groupSelect) groupSelect.addEventListener('change', () => setGroup(groupSelect.value));

  // ── View toggle (cards ⇄ list; the buttons exist only on /context) ───────────
  const viewBtns = [...document.querySelectorAll('.research-viewtoggle .view-btn')];
  function setView(v, skipURL) {
    state.view = v === 'list' ? 'list' : 'cards';
    viewBtns.forEach(b => b.classList.toggle('active', b.dataset.view === state.view));
    Object.values(panes).forEach(p => p.el.classList.toggle('view-list', state.view === 'list'));
    if (!skipURL) syncURL();
  }
  viewBtns.forEach(b => b.addEventListener('click', () => setView(b.dataset.view)));

  // ── Search ──────────────────────────────────────────────────────────────────
  if (search) {
    search.addEventListener('input', () => {
      state.q = search.value.trim().toLowerCase();
      applyFilters();
      clearTimeout(urlTimer);
      urlTimer = setTimeout(syncURL, 400);
    });
  }

  // ── The single recount: cards → group sections → summary ──────────────────────
  function applyFilters() {
    const info = panes[state.tab];
    if (!info) return;
    const pane = info.el;
    // Region-axis clones share their original's data-key, so "N shown" counts
    // unique stems, not DOM nodes.
    const seen = new Set();
    pane.querySelectorAll('.research-card').forEach(card => {
      const tokens = (card.dataset.branch || '').split('|').filter(Boolean);
      // No-branch ("General") items always show; otherwise match ANY selected branch.
      const branchOK = !state.branches.size || tokens.length === 0 ||
        tokens.some(b => state.branches.has(b));
      // Place filter (context page): empty selection = all; a note with no
      // region can't match a place selection, so it hides while one is active.
      const rtokens = (card.dataset.regions || '').split('|').filter(Boolean);
      const regionOK = !state.regions.size || rtokens.some(r => state.regions.has(r));
      const categoryOK = !state.categories.size || state.categories.has(card.dataset.category);
      const text = (card.dataset.sort || '') + ' ' + (card.textContent || '').toLowerCase();
      const qOK = !state.q || text.indexOf(state.q) !== -1;
      // Focal lens: untagged cards (general context) stay; tagged cards need
      // any listed person in the set (data-people, public slugs only).
      const focalOK = !window.FocalFilter || FocalFilter.passAny(card.dataset.people || '');
      const show = branchOK && regionOK && categoryOK && qOK && focalOK;
      card.classList.toggle('hidden', !show);
      if (show) seen.add(card.dataset.key || card.href);
    });
    const vis = seen.size;
    pane.querySelectorAll('.research-group').forEach(s => {
      const n = s.querySelectorAll('.research-card:not(.hidden)').length;
      s.classList.toggle('hidden', n === 0);
      const cnt = s.querySelector('.research-group-count');
      if (cnt) cnt.textContent = n;
    });
    const summary = document.getElementById('research-summary');
    if (summary) {
      const labels = { sources: ['source', 'sources'],
                       context: ['context note', 'context notes'],
                       hypotheses: ['hypothesis', 'hypotheses'] }[state.tab];
      summary.textContent = vis + ' ' + (vis === 1 ? labels[0] : labels[1]);
    }
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  // ── Fold / unfold all (shared .ec-control, static/ec.js) ──────────────────────
  const allCtrl = document.querySelector('.research-topbar .ec-control');
  if (allCtrl && window.bindEC) {
    window.bindEC(allCtrl, () => {
      const info = panes[state.tab];
      return info ? [...info.el.querySelectorAll('.research-group:not(.hidden)')] : [];
    }, true);
  }

  // ── Restore URL state, then first paint ───────────────────────────────────────
  (function restore() {
    const params = new URLSearchParams(location.search);
    let tab = params.get('tab');
    if (!tab || !panes[tab]) tab = page.dataset.initialTab;
    if (!panes[tab]) tab = 'sources';
    state.tab = tab;

    const group = params.get('group');
    if (group && TAB_AXES[tab].includes(group)) groupByTab[tab] = group;
    state.group = groupByTab[tab];

    const q = params.get('q');
    if (q && search) { search.value = q; state.q = q.toLowerCase(); }

    if (viewBtns.length) setView(params.get('view'), true);

    // Place + category filters (context page): restore ?place=/?categories=
    // before the first paint so initBranchFilter's synchronous onChange filters
    // with the full state.
    [['place', 'regions'], ['categories', 'categories']].forEach(([kind, key]) => {
      const el = document.querySelector('.research-topbar .region-filter[data-kind="' + kind + '"]');
      if (!el || !window.initMultiSelect) return;
      const ms = initMultiSelect(el, {
        param: kind,
        onChange: set => { state[key] = set; applyFilters(); },
      });
      if (ms) { ms.restoreFromURL(); state[key] = ms.selected; }
    });

    document.querySelectorAll('.names-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.tab === tab));
    document.querySelectorAll('.research-pane').forEach(p =>
      p.classList.toggle('hidden', p.dataset.tab !== tab));
    if (tabSelect) tabSelect.value = tab;
    updateGroupbyButtons();
    ensurePane(tab);

    // Branch filter (top bar): mirror the selected set into state, recount, and sync
    // the color key. initBranchFilter calls onChange synchronously → first paint.
    const keyItems = [...document.querySelectorAll('.names-key-item')];
    initBranchFilter({ onChange: (set) => {
      state.branches = set;
      const showAll = set.size === 0 || set.size === keyItems.length;
      keyItems.forEach(it => it.classList.toggle('hidden', !showAll && !set.has(it.dataset.branch)));
      applyFilters();
    } });
  })();
})();
