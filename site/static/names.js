// Names page: tabs, A–Z/Origin grouping, branch + region + search filtering.
//
// All name data is server-rendered; each bearer <li> carries data-branch /
// data-regions / data-use, and this script only counts visible rows. Filtering
// therefore keeps the per-branch bars, counts, and group sections live and
// consistent. State round-trips through the URL (?tab, ?group, ?branches,
// ?regions, ?q) with the same param names the Family Tree page uses.
(function () {
  const page = document.getElementById('names-page');
  if (!page) return;

  const state = {
    tab: 'M',
    group: 'alpha',
    branches: new Set(),
    regions: new Set(),
    tags: new Set(),
    gens: new Set(),
    sex: new Set(),
    q: '',
  };
  let urlTimer = null;

  // ── URL sync ──────────────────────────────────────────────────────────────
  // ?branches= is owned by the top-bar branch filter (initBranchFilter);
  // ?sex/?gens/?tags/?regions by the site-wide Filter (lens.js). This writes the rest.
  function syncURL() {
    const params = new URLSearchParams(location.search);
    state.tab !== 'M' ? params.set('tab', state.tab) : params.delete('tab');
    state.group !== 'alpha' ? params.set('group', state.group) : params.delete('group');
    state.q ? params.set('q', state.q) : params.delete('q');
    const qs = params.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }

  // ── Tabs ──────────────────────────────────────────────────────────────────
  // The <select> is the compact stand-in shown when the tab row is too narrow;
  // it mirrors the same state, so keep both in sync wherever the tab changes.
  const tabSelect = document.querySelector('.names-tab-select');
  function setTab(tab) {
    state.tab = tab;
    document.querySelectorAll('.names-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.tab === tab));
    document.querySelectorAll('.names-pane').forEach(p =>
      p.classList.toggle('hidden', p.dataset.tab !== tab));
    if (tabSelect) tabSelect.value = tab;
    applyFilters();
    syncURL();
  }
  document.querySelectorAll('.names-tab').forEach(b =>
    b.addEventListener('click', () => setTab(b.dataset.tab)));
  if (tabSelect) tabSelect.addEventListener('change', () => setTab(tabSelect.value));

  // ── Group-by: re-parent cards into the active container's sections, in
  // sorted order (one full-width card per row, so long bearer lists have room
  // to unfold). ────
  function regroup(pane) {
    const target = pane.querySelector(`.names-groups[data-group="${state.group}"]`);
    pane.querySelectorAll('.names-groups').forEach(g =>
      g.classList.toggle('hidden', g.dataset.group !== state.group));
    const attr = state.group === 'alpha' ? 'letter' : 'origin';
    const wraps = {};
    target.querySelectorAll('.names-group').forEach(s => {
      wraps[s.dataset.letter || s.dataset.originGroup] = s.querySelector('.names-cards');
    });
    const cards = [...pane.querySelectorAll('.name-card')]
      .sort((a, b) => a.dataset.key < b.dataset.key ? -1 : 1);
    const buckets = {};
    cards.forEach(c => { (buckets[c.dataset[attr]] ||= []).push(c); });
    Object.values(wraps).forEach(w => w.replaceChildren());
    for (const [k, list] of Object.entries(buckets)) {
      const wrap = wraps[k];
      if (!wrap) continue;
      wrap.append(...list);
    }
  }
  function setGroup(group) {
    state.group = group;
    document.querySelectorAll('.groupby-btn').forEach(b =>
      b.classList.toggle('active', b.dataset.groupby === group));
    document.querySelectorAll('.names-pane').forEach(regroup);
    applyFilters();
    syncURL();
  }
  document.querySelectorAll('.groupby-btn').forEach(b =>
    b.addEventListener('click', () => setGroup(b.dataset.groupby)));

  // ── Branch (family-side) filter ───────────────────────────────────────────
  // Driven by the top-bar dropdown via initBranchFilter() (tree-filter.js), which
  // owns persistence and the ?branches= URL param. Our onChange just mirrors the
  // selected set into state.branches and recounts. Wired in restore().

  // ── Site-wide Filter (Sex / Generations / Attributes / Regions) ───────────
  // lens.js owns these and their URL params; alias its live Sets into state. A
  // change re-runs the branch filter's onChange below, which recounts.
  Lens.KINDS.forEach(kind => { state[kind] = Lens.sets[kind]; });
  // "Direct ancestors only" lives in the global settings menu (settings.js).
  document.addEventListener('settings:change', () => applyFilters());

  // ── Search ────────────────────────────────────────────────────────────────
  const search = document.getElementById('names-search');
  if (search) {
    search.addEventListener('input', () => {
      state.q = search.value.trim().toLowerCase();
      applyFilters();
      clearTimeout(urlTimer);
      urlTimer = setTimeout(syncURL, 400);
    });
  }

  // ── Letter jump bar ───────────────────────────────────────────────────────
  // Rebuilt from the active pane's A–Z sections on every recount, so letters
  // emptied by a filter dim out; hidden entirely in the by-origin view.
  const jumpNav = document.getElementById('names-jump');
  function refreshJump() {
    if (!jumpNav) return;
    if (state.group !== 'alpha') { jumpNav.classList.add('hidden'); return; }
    jumpNav.classList.remove('hidden');
    const pane = document.querySelector(`.names-pane[data-tab="${state.tab}"]`);
    const sections = pane
      ? [...pane.querySelectorAll('.names-groups[data-group="alpha"] .names-group[data-letter]')]
      : [];
    jumpNav.replaceChildren(...sections.map(s => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'names-jump-link';
      btn.textContent = s.dataset.letter;
      btn.disabled = s.classList.contains('hidden');
      btn.addEventListener('click', () =>
        s.scrollIntoView({ block: 'start', behavior: 'smooth' }));
      return btn;
    }));
  }

  // ── The single recount: bearer rows → bars → cards → sections → summary ──
  function applyFilters() {
    const pane = document.querySelector(`.names-pane[data-tab="${state.tab}"]`);
    if (!pane) return;
    let visCards = 0, visBearers = 0;
    const pendingBars = [];   // sized together after the loop (bars.js needs the max)

    pane.querySelectorAll('.name-card').forEach(card => {
      const counts = {};
      let total = 0, hasPrimary = false;
      // Search matches the card's own grouping name (given name / surname) OR any
      // bearer's full name — so e.g. "Example" on the given-name tab keeps each
      // first-name card that has an Example and shows only those bearers, while
      // searching a grouping name shows all of its bearers.
      const cardNameMatch = !state.q ||
        card.dataset.key.includes(state.q) || card.dataset.display.includes(state.q);
      // Only the main bearer list drives counts; the "also borne as a given
      // name" list on surname cards is informational.
      card.querySelectorAll(':scope > .name-detail > .name-bearers:not(.name-bearers-asgiven) > .name-bearer')
        .forEach(li => {
          const branchOK = !state.branches.size || state.branches.has(li.dataset.branch);
          const regionOK = !state.regions.size ||
            (li.dataset.regions || '').split('|').some(k => state.regions.has(k));
          const tagsOK = !state.tags.size ||
            (li.dataset.tags || '').split('|').some(k => state.tags.has(k));
          const genOK = !state.gens.size || state.gens.has(li.dataset.gen || '');
          const sexOK = !state.sex.size || state.sex.has(li.dataset.sex || '');
          const lineOK = !window.siteSettings || !siteSettings.directOnly || li.dataset.direct === '1';
          const focalOK = !window.FocalFilter || FocalFilter.pass(li.dataset.slug);
          const nameOK = cardNameMatch || (li.dataset.name || '').includes(state.q);
          const show = branchOK && regionOK && tagsOK && genOK && sexOK && lineOK && focalOK && nameOK;
          li.classList.toggle('hidden', !show);
          if (!show) return;
          total++;
          counts[li.dataset.branch] = (counts[li.dataset.branch] || 0) + 1;
          if (li.dataset.use !== 'middle' && li.dataset.use !== 'nick') hasPrimary = true;
        });

      pendingBars.push({ bars: card.querySelectorAll('.name-bar'), counts });
      const countEl = card.querySelector('.name-count');
      if (countEl) countEl.textContent = total || '';

      // A card shows when it has any visible bearer (any-bearer match folds the
      // query in above), so a full-name hit surfaces the card even when its
      // grouping name doesn't match the query.
      const show = total > 0;
      card.classList.toggle('hidden', !show);
      card.classList.toggle('name-card-middle-only', show && !hasPrimary);
      if (show) { visCards++; visBearers += total; }
    });

    // Size every row's bars against the pane's biggest name (bars.js). Budget:
    // the bars must end before the fixed region-badge column at 26rem (416px) —
    // minus the caret, the 11rem title column, the flex gaps, and the count.
    sizeCountBars(pendingBars, 165);

    // Hide group sections (and letter/origin headers) with nothing visible.
    pane.querySelectorAll(`.names-groups[data-group="${state.group}"] .names-group`)
      .forEach(s => {
        const any = s.querySelector('.name-card:not(.hidden)');
        s.classList.toggle('hidden', !any);
      });

    // "Hiding in the surnames" chips track their card's visibility.
    pane.querySelectorAll('.asgiven-chip').forEach(chip => {
      const card = pane.querySelector(`.name-card[data-key="${chip.dataset.target}"]`);
      chip.classList.toggle('hidden', !card || card.classList.contains('hidden'));
    });

    const summary = document.getElementById('names-summary');
    if (summary) {
      const noun = state.tab === 'S' ? 'surname' : 'name';
      summary.textContent =
        visCards + ' ' + noun + (visCards === 1 ? '' : 's') +
        ' · ' + visBearers + ' bearer' + (visBearers === 1 ? '' : 's');
    }

    // The Filter set to one sex empties the other sex's given-name tab: say so.
    const only = state.sex.size === 1 ? [...state.sex][0] : null;
    const emptied = only && state.tab !== 'S' && state.tab !== only;
    Lens.notice(summary, emptied
      ? 'No ' + (state.tab === 'M' ? 'male' : 'female') + ' names while the filter shows only ' +
        (only === 'F' ? 'women' : 'men') + '.'
      : null, 'Show everyone', () => Lens.clear('sex'));

    // Visible-card set changed → refresh the toolbar control's gray-out.
    if (window.ecRefreshAll) window.ecRefreshAll();
    refreshJump();
  }

  // Scroll to a surname's card on the Surnames pane, open and flash it. Used by
  // the "Hiding in the surnames" chips and the given-name "Also a family
  // surname" jump links.
  function jumpToSurname(key) {
    const card = document.querySelector(
      `.names-pane[data-tab="S"] .name-card[data-key="${key}"]`);
    if (!card) return;
    card.open = true;
    card.scrollIntoView({ block: 'center', behavior: 'smooth' });
    card.classList.add('name-card-flash');
    setTimeout(() => card.classList.remove('name-card-flash'), 1200);
  }
  document.querySelectorAll('.asgiven-chip').forEach(chip =>
    chip.addEventListener('click', () => jumpToSurname(chip.dataset.target)));
  document.querySelectorAll('.surname-jump').forEach(btn =>
    btn.addEventListener('click', () => {
      setTab('S');
      jumpToSurname(btn.dataset.target);
    }));

  // ── Fold / unfold all (the shared .ec-control, static/ec.js) ──────────────
  // The per-group controls auto-bind via data-ec-scope="self-group"; the toolbar
  // control governs the active tab's visible cards, so register it with a live
  // target getter and re-refresh after every filter / tab / group change.
  const allCtrl = document.querySelector('.explore-toolbar .ec-control');
  if (allCtrl && window.bindEC) {
    window.bindEC(allCtrl, () => {
      const pane = document.querySelector(`.names-pane[data-tab="${state.tab}"]`);
      return pane ? [...pane.querySelectorAll('.name-card:not(.hidden)')] : [];
    }, true);
  }

  // ── Restore URL state, then first paint ───────────────────────────────────
  (function restore() {
    const params = new URLSearchParams(location.search);
    const tab = params.get('tab');
    if (tab && ['M', 'F', 'S'].includes(tab)) state.tab = tab;
    const group = params.get('group');
    if (group === 'origin') state.group = 'origin';
    const q = params.get('q');
    if (q && search) { search.value = q; state.q = q.toLowerCase(); }

    document.querySelectorAll('.names-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.tab === state.tab));
    document.querySelectorAll('.names-pane').forEach(p =>
      p.classList.toggle('hidden', p.dataset.tab !== state.tab));
    if (tabSelect) tabSelect.value = state.tab;
    document.querySelectorAll('.groupby-btn').forEach(b =>
      b.classList.toggle('active', b.dataset.groupby === state.group));
    if (state.group === 'origin') document.querySelectorAll('.names-pane').forEach(regroup);

    // Branch filter (top bar): mirror the selected set into state, recount, and
    // sync the color key (it shows only the branches that aren't filtered out).
    // initBranchFilter calls onChange synchronously here, doing the first paint.
    const keyItems = [...document.querySelectorAll('.names-key-item')];
    initBranchFilter({ onChange: (set) => {
      state.branches = set;
      const showAll = set.size === 0 || set.size === keyItems.length;
      keyItems.forEach(it => it.classList.toggle('hidden', !showAll && !set.has(it.dataset.branch)));
      applyFilters();
    } });
  })();
})();
