// Regions page: the Places | Immigrants view toggle, plus the same client-side
// branch-filter recount as the Attributes page (segmented per-branch bars, empty
// rows/groups hidden), so the page survives the static export. "Direct ancestors
// only" comes from the global settings menu (window.siteSettings).
(function () {
  const page = document.querySelector('.regions-page');
  if (!page) return;

  // Places | Immigrants toggle, state in ?view= (absent = places).
  const tabs = [...page.querySelectorAll('.names-tab[data-view]')];
  const panes = [...page.querySelectorAll('.regions-pane')];
  function setView(view, sync) {
    tabs.forEach(t => t.classList.toggle('active', t.dataset.view === view));
    panes.forEach(p => p.classList.toggle('hidden', p.dataset.view !== view));
    if (render) render(branchSel);  // refresh the active pane's summary + ec state
    if (sync === false) return;
    const params = new URLSearchParams(location.search);
    if (view === 'places') params.delete('view');
    else params.set('view', view);
    const qs = params.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }
  tabs.forEach(t => t.addEventListener('click', () => setView(t.dataset.view)));

  // Branch-filter + search + Attributes/Generations recount (mirrors attributes.js).
  if (typeof initBranchFilter !== 'function') return;
  const allBranches = JSON.parse(page.dataset.branches || '[]');
  const rows = [...page.querySelectorAll('.region-row')];
  const groups = [...page.querySelectorAll('.regions-group')];
  const summary = document.getElementById('regions-summary');

  let branchSel = new Set();
  // The site-wide Filter (lens.js): live Sets; a change re-runs render via
  // the branch filter's onChange.
  const tags = Lens.sets.tags;
  const gens = Lens.sets.gens;
  const sex = Lens.sets.sex;
  let query = '';
  const search = document.getElementById('regions-search');
  if (search) {
    search.addEventListener('input', () => {
      query = search.value.trim().toLowerCase();
      render(branchSel);
    });
  }
  document.addEventListener('settings:change', () => render(branchSel));

  function render(set) {
    branchSel = set;
    const showAll = set.size === 0 || set.size === allBranches.length;
    const directOnly = !!window.siteSettings && siteSettings.directOnly;
    // Sized after the loop, per pane: each pane (Places / Immigrants) is a
    // chart of its own, normalized to its own biggest row (bars.js).
    const pendingBars = { places: [], origins: [] };

    rows.forEach(row => {
      const counts = {};
      let total = 0;
      row.querySelectorAll('.person-row').forEach(li => {
        const branchOK = showAll || set.has(li.dataset.branch);
        const tagsOK = !tags.size ||
          (li.dataset.tags || '').split('|').some(k => tags.has(k));
        const genOK = !gens.size || gens.has(li.dataset.gen || '');
        const sexOK = !sex.size || sex.has(li.dataset.sex || '');
        const lineOK = !directOnly || li.dataset.direct === '1';
        const nameOK = !query || (li.dataset.name || '').includes(query);
        const focalOK = !window.FocalFilter || FocalFilter.pass(li.dataset.slug);
        const show = branchOK && tagsOK && genOK && sexOK && lineOK && nameOK && focalOK;
        li.classList.toggle('hidden', !show);
        if (!show) return;
        total++;
        counts[li.dataset.branch] = (counts[li.dataset.branch] || 0) + 1;
      });

      const paneKey = row.closest('.regions-pane[data-view="immigrants"]') ? 'origins' : 'places';
      pendingBars[paneKey].push({ bars: row.querySelectorAll('.name-bar'), counts });
      const countEl = row.querySelector('.name-count');
      if (countEl) countEl.textContent = total || '';

      row.classList.toggle('hidden', total === 0);
      // The Filter's Regions: rows outside it stay, dimmed, and don't count.
      row.classList.toggle('lens-out',
        Lens.sets.regions.size > 0 && !Lens.sets.regions.has(row.dataset.place));
      Lens.rowButton(row, 'regions', row.dataset.place);
    });

    // Budget: the bars sit between the 22rem label column and the 46rem row edge.
    sizeCountBars(pendingBars.places, 300);
    sizeCountBars(pendingBars.origins, 300);

    groups.forEach(g => {
      const anyVisible = [...g.querySelectorAll('.region-row')].some(r => !r.classList.contains('hidden'));
      g.classList.toggle('hidden', !anyVisible);
    });

    // Summary counts the ACTIVE pane only (places vs origins read differently).
    if (summary) {
      const pane = page.querySelector('.regions-pane:not(.hidden)');
      if (pane) {
        const visRows = [...pane.querySelectorAll('.region-row:not(.hidden):not(.lens-out)')];
        const visPeople = pane.querySelectorAll('.region-row:not(.lens-out) .person-row:not(.hidden)').length;
        const noun = pane.dataset.view === 'immigrants' ? 'origin' : 'place';
        summary.textContent =
          visRows.length + ' ' + noun + (visRows.length === 1 ? '' : 's') +
          ' · ' + visPeople + ' ' + (visPeople === 1 ? 'entry' : 'entries');
      }
    }

    // Visible-row set changed → refresh the expand/collapse control's gray-out.
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  // Restore the pane from ?view= only now that render's state exists (setView
  // re-renders); initBranchFilter then does the first full paint synchronously.
  if (new URLSearchParams(location.search).get('view') === 'immigrants') {
    setView('immigrants', false);
  }
  initBranchFilter({ onChange: render });
})();
