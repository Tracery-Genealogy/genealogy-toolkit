// Generations page: recompute the per-generation ancestor counts for the active
// branch filter, entirely client-side so it also works on the static export.
//
// Each .gen-row carries data-gen (the generation number, focal = 0) and
// data-counts (a {branch: documented} map). Theoretical slots mirror
// vault._slot_possible: per ancestral branch we know {focal0, root, base}, and
// slots at generation g are focal0 (g == 0) else base*2^(g-root) for g >= root.
// Documented counts and slots both re-sum over the selected branches. The
// expanded body lists the ancestors as standardized person rows (.person-row,
// one per person, spouses grouped in a .gen-couple block); rows carry
// data-branch, so we also hide the ones outside the selection. The DNA-share
// column is filter-independent, so we never touch it.
//
// The search box and the Region / Attributes / Sex filters narrow the person
// rows only: the coverage bars keep re-summing branch-wide, because "documented
// of theoretical slots" has no meaningful region- or tag-restricted equivalent.
(function () {
  const table = document.querySelector('.gen-table');
  const modelEl = document.getElementById('gen-slot-model');
  if (!table || !modelEl || typeof initBranchFilter !== 'function') return;

  const allBranches = JSON.parse(table.dataset.branches || '[]');
  const slotModel = JSON.parse(modelEl.textContent || '{}');
  const rows = [...table.querySelectorAll('.gen-row')];
  const summary = document.getElementById('gen-summary');

  let branchSel = new Set();
  // The site-wide Filter (lens.js): live Sets; a change re-runs render via
  // the branch filter's onChange.
  const regions = Lens.sets.regions;
  const tags = Lens.sets.tags;
  const sex = Lens.sets.sex;
  let query = '';

  const search = document.getElementById('gen-search');
  if (search) {
    search.addEventListener('input', () => {
      query = search.value.trim().toLowerCase();
      render(branchSel);
    });
  }
  // "Direct ancestors only" (settings menu): everyone here is a direct ancestor
  // by construction, but re-render for parity so the toggle is never stale.
  document.addEventListener('settings:change', () => render(branchSel));

  function slotPossible(m, g) {
    if (g === 0) return m.focal0 || 0;
    if (m.base && g >= m.root) return m.base * Math.pow(2, g - m.root);
    return 0;
  }

  function possible(g, branches) {
    let total = 0;
    branches.forEach(b => { if (slotModel[b]) total += slotPossible(slotModel[b], g); });
    return total;
  }

  function memberOK(m) {
    const regionOK = !regions.size ||
      (m.dataset.regions || '').split('|').some(k => regions.has(k));
    const tagsOK = !tags.size ||
      (m.dataset.tags || '').split('|').some(k => tags.has(k));
    const sexOK = !sex.size || sex.has(m.dataset.sex || '');
    const lineOK = !window.siteSettings || !siteSettings.directOnly || m.dataset.direct === '1';
    const nameOK = !query || (m.dataset.name || '').includes(query);
    const focalOK = !window.FocalFilter || FocalFilter.pass(m.dataset.slug);
    return regionOK && tagsOK && sexOK && lineOK && nameOK && focalOK;
  }

  function render(set) {
    branchSel = set;
    // Empty set or the full set both mean "all branches".
    const showAll = set.size === 0 || set.size === allBranches.length;
    const branches = showAll ? allBranches : allBranches.filter(b => set.has(b));
    const branchSet = new Set(branches);
    // The focal lens re-bases the slot math on the focal person: an ancestor on
    // row g sits g − g0 generations above them, so slots are 2^(g−g0) and the
    // documented count is the row's in-set rows. When the person carries no
    // generations_back (g0 null) the re-base is undefined — blank the coverage
    // cells (gen-bar-na) and let the person rows carry the row.
    const focal = (window.FocalFilter && FocalFilter.active) ? window.FocalFilter : null;
    const g0 = focal ? focal.gen : null;
    const memberFilterOn = regions.size > 0 || tags.size > 0 || sex.size > 0 ||
      !!query || !!focal;
    let genN = 0, peopleN = 0;
    rows.forEach(row => {
      const g = parseInt(row.dataset.gen, 10);
      const counts = JSON.parse(row.dataset.counts || '{}');
      row.classList.toggle('gen-bar-na', !!focal && g0 === null);
      let poss, doc;
      if (focal && g0 !== null) {
        poss = g >= g0 ? Math.pow(2, g - g0) : 0;
        doc = [...row.querySelectorAll('.person-row')]
          .filter(m => focal.pass(m.dataset.slug)).length;
      } else {
        poss = possible(g, branches);
        doc = 0;
        branches.forEach(b => { doc += counts[b] || 0; });
      }
      if (!(focal && g0 === null) && poss <= 0) { row.classList.add('hidden'); return; }
      row.classList.remove('hidden');
      if (doc > poss) doc = poss;  // defensive; distinct-count already bounds it
      row.querySelector('.gen-doc').textContent = doc;
      row.querySelector('.gen-poss').textContent = poss;
      row.querySelector('.gen-bar-fill').style.width =
        (poss ? Math.min(100, 100 * doc / poss) : 0).toFixed(1) + '%';
      // Hide person rows failing the member filters, then whole couples outside
      // the branch selection (or with nobody left visible).
      const couples = [...row.querySelectorAll('.gen-couple')];
      let rowMembers = 0;
      couples.forEach(c => {
        const members = [...c.querySelectorAll('.person-row')];
        let vis = 0;
        members.forEach(m => {
          const ok = memberOK(m);
          m.classList.toggle('hidden', !ok);
          if (ok) vis++;
        });
        const show = (showAll || branchSet.has(c.dataset.branch)) && vis > 0;
        c.classList.toggle('hidden', !show);
        if (show) rowMembers += vis;
      });
      // With a member filter active, fold away rows with nobody left to show.
      if (memberFilterOn && rowMembers === 0) { row.classList.add('hidden'); return; }
      // The Filter's Generations: rows outside it stay in place, dimmed, so the
      // page still reads as the whole ladder; they don't count in the summary.
      const out = Lens.sets.gens.size > 0 && !Lens.sets.gens.has(String(g));
      row.classList.toggle('lens-out', out);
      if (out) return;
      genN++;
      peopleN += rowMembers;
    });
    if (summary) {
      summary.textContent =
        peopleN + ' ancestor' + (peopleN === 1 ? '' : 's') +
        ' across ' + genN + ' generation' + (genN === 1 ? '' : 's') + '.';
    }
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  // initBranchFilter calls onChange synchronously here (first paint) and again on
  // every change to the top-bar filter.
  initBranchFilter({ onChange: render });
})();
