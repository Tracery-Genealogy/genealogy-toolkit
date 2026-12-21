// Shared sizing for the segmented count bars on the Names / Attributes /
// Regions rows (.name-bars > .name-bar, one fixed-color segment per branch).
//
// Real bar-chart scaling: the page's largest row draws at the full budget and
// every other row's total length is linear in its count relative to that max —
// so lengths always rank with counts, big rows stay distinguishable (no cap
// plateau), and nothing can run into the content to the bar's right. Within a
// row, each branch's segment gets its proportional share of the row's length.
// (Sizing branches independently — the original approach — made a name spread
// across four branches draw longer than a better-borne name concentrated in
// two, purely from the per-segment minimums.)
//
// Called once per recount pass with every row's bars+counts, so the max and
// all lengths re-derive from whatever the active filters (branch, region, sex,
// generations, search) leave visible.
//   rows:   [{ bars: iterable of .name-bar elements, counts: {branch: n} }]
//   budget: px available for one row's bars (incl. the 2px gaps between them)
window.sizeCountBars = function (rows, budget) {
  const prepped = rows.map(({ bars, counts }) => {
    const entries = Array.from(bars, bar => ({ bar, n: counts[bar.dataset.branch] || 0 }));
    const shown = entries.filter(e => e.n);
    return { entries, shown, total: shown.reduce((sum, e) => sum + e.n, 0) };
  });
  const max = Math.max(1, ...prepped.map(p => p.total));
  prepped.forEach(({ entries, shown, total }) => {
    // The row's full visual span (segments + gaps) is what's proportional, so
    // rows with equal counts draw equal regardless of how many branches split
    // them; the segments then share what's left after the 2px gaps.
    const gaps = (shown.length - 1) * 2;
    const span = total ? Math.max(8, Math.round(budget * total / max)) : 0;
    const pool = Math.max(span - gaps, 4 * shown.length);
    entries.forEach(({ bar, n }) => {
      bar.style.display = n ? '' : 'none';
      bar.style.width = n ? Math.max(4, Math.round(pool * n / total)) + 'px' : '';
    });
  });
};
