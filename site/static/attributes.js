// Attributes page: react to the site-wide branch filter plus the search box and
// Sex / Generations / Region dropdowns entirely client-side, so the per-branch
// count bars and totals stay live and the page survives the static export. One
// predicate drives rows, bars, counts, and group visibility together (names.js
// recount pattern). "Direct ancestors only" comes from the global settings menu
// (window.siteSettings), re-applied on its 'settings:change' event.
(function () {
  const page = document.querySelector('.attributes-page');
  if (!page || typeof initBranchFilter !== 'function') return;

  const allBranches = JSON.parse(page.dataset.branches || '[]');
  const rows = [...page.querySelectorAll('.attributes-row')];
  const groups = [...page.querySelectorAll('.attributes-group')];
  const summary = document.getElementById('attributes-summary');

  // The site-wide Filter (lens.js): live Sets; a change re-runs render via
  // the branch filter's onChange.
  const regions = Lens.sets.regions;
  const gens = Lens.sets.gens;
  const sex = Lens.sets.sex;
  let query = '';
  const search = document.getElementById('attributes-search');
  if (search) {
    search.addEventListener('input', () => {
      query = search.value.trim().toLowerCase();
      render(branchSel);
    });
  }
  document.addEventListener('settings:change', () => render(branchSel));

  let branchSel = new Set();

  function render(set) {
    branchSel = set;
    const showAll = set.size === 0 || set.size === allBranches.length;
    const directOnly = !!window.siteSettings && siteSettings.directOnly;
    let visTags = 0, visPeople = 0;
    const pendingBars = [];   // sized together after the loop (bars.js needs the max)

    rows.forEach(row => {
      const counts = {};
      let total = 0;
      row.querySelectorAll('.person-row').forEach(li => {
        const branchOK = showAll || set.has(li.dataset.branch);
        const regionOK = !regions.size ||
          (li.dataset.regions || '').split('|').some(k => regions.has(k));
        const genOK = !gens.size || gens.has(li.dataset.gen || '');
        const sexOK = !sex.size || sex.has(li.dataset.sex || '');
        const lineOK = !directOnly || li.dataset.direct === '1';
        const nameOK = !query || (li.dataset.name || '').includes(query);
        const focalOK = !window.FocalFilter || FocalFilter.pass(li.dataset.slug);
        const show = branchOK && regionOK && genOK && sexOK && lineOK && nameOK && focalOK;
        li.classList.toggle('hidden', !show);
        if (!show) return;
        total++;
        counts[li.dataset.branch] = (counts[li.dataset.branch] || 0) + 1;
      });

      pendingBars.push({ bars: row.querySelectorAll('.name-bar'), counts });
      const countEl = row.querySelector('.name-count');
      if (countEl) countEl.textContent = total || '';

      row.classList.toggle('hidden', total === 0);
      // The Filter's Attributes: rows outside it stay, dimmed, and don't count.
      const out = Lens.sets.tags.size > 0 && !Lens.sets.tags.has(row.dataset.tag);
      row.classList.toggle('lens-out', out);
      Lens.rowButton(row, 'tags', row.dataset.tag);
      if (total && !out) { visTags++; visPeople += total; }
    });

    // Size every row's bars against the page's biggest tag (bars.js). Budget:
    // the bars sit between the 22rem label column and the 46rem row edge.
    sizeCountBars(pendingBars, 300);

    // Hide a group heading when every tag under it is filtered away.
    groups.forEach(g => {
      const anyVisible = [...g.querySelectorAll('.attributes-row')].some(r => !r.classList.contains('hidden'));
      g.classList.toggle('hidden', !anyVisible);
    });

    if (summary) {
      summary.textContent =
        visTags + ' attribute' + (visTags === 1 ? '' : 's') +
        ' · ' + visPeople + ' ' + (visPeople === 1 ? 'person' : 'people');
    }

    // Visible-row set changed → refresh the expand/collapse control's gray-out.
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  // Fires synchronously on init (first paint) and on every filter change.
  initBranchFilter({ onChange: render });
})();
