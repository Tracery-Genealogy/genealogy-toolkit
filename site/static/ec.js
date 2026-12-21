// Shared engine for the standardized two-button expand/collapse control
// (templates/_ec.html): ▼ expand all, ▲ collapse all, each grayed out when it has
// nothing left to do. Replaces the
// old single ⇅ toggle on the Tree / Names / Days / Timeline pages, the per-row
// subtree control, the per-group control, and the person-page / panel section
// toggle.
//
// A control declares its governed <details> with EITHER data-ec-target="<selector>"
// (page-level; the selector is re-read on every action so it tracks filter
// visibility) OR data-ec-scope (resolved relative to the button). Page-level
// controls with a dynamic target (the Names active tab) register via window.bindEC.
//
// Loaded in <head> so page content scripts (names.js, …) can call window.bindEC at
// parse time; the declarative auto-scan runs on DOMContentLoaded.
(function () {
  const _live = [];          // controls refreshed on any fold change / filter pass
  let _pending = false;

  function targetsFor(ctrl) {
    if (ctrl._ecGet) return ctrl._ecGet();
    const sel = ctrl.dataset.ecTarget;
    if (sel) return Array.from(document.querySelectorAll(sel));
    const scope = ctrl.dataset.ecScope;
    if (scope === 'self-tree') {
      const root = ctrl.closest('details.tree-node');
      return root ? [root, ...root.querySelectorAll('details')] : [];
    }
    if (scope === 'self-branch') {
      const side = ctrl.closest('details.pedigree-side');
      return side ? [side, ...side.querySelectorAll('details.tree-node')] : [];
    }
    if (scope === 'self-group') {
      const grp = ctrl.closest('.names-group');
      return grp ? Array.from(grp.querySelectorAll('.name-card:not(.hidden)')) : [];
    }
    if (scope === 'self-sections') {
      const sc = ctrl.closest('#panel-content, #person-panel-content') ||
                 document.getElementById('person-main-col') || document;
      return Array.from(sc.querySelectorAll('details.body-section'));
    }
    return [];
  }

  function refresh(ctrl) {
    const arr = targetsFor(ctrl);
    const exp = ctrl.querySelector('.ec-expand');
    const col = ctrl.querySelector('.ec-collapse');
    if (exp) exp.disabled = !arr.some(d => !d.open);   // nothing left to expand
    if (col) col.disabled = !arr.some(d => d.open);    // nothing left to collapse
  }

  // Coalesce bursts (a page-level expand fires hundreds of toggle events) into one
  // pass next frame, so the gray-out recompute never walks the tree per-event.
  function refreshAll() {
    if (_pending) return;
    _pending = true;
    requestAnimationFrame(() => { _pending = false; _live.forEach(refresh); });
  }

  function bind(ctrl, getTargets, live) {
    if (!ctrl || ctrl._ecBound) return;
    ctrl._ecBound = true;
    if (getTargets) ctrl._ecGet = getTargets;
    const exp = ctrl.querySelector('.ec-expand');
    const col = ctrl.querySelector('.ec-collapse');
    const set = open => { targetsFor(ctrl).forEach(d => d.open = open); live ? refreshAll() : refresh(ctrl); };
    // stopPropagation: row/group controls sit inside a <summary>/<h3> that would
    // otherwise toggle on the click.
    if (exp) exp.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); set(true); });
    if (col) col.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); set(false); });
    if (live) {
      _live.push(ctrl);
    } else {
      // Hover-revealed row/group controls: recompute the gray-out lazily when the
      // row is hovered or the control gains focus, rather than walking every
      // subtree on every fold change anywhere on the page.
      const row = ctrl.closest('summary, .names-group-head') || ctrl.parentElement;
      if (row) row.addEventListener('mouseenter', () => refresh(ctrl));
      ctrl.addEventListener('focusin', () => refresh(ctrl));
      // Folding the row's own <details> (its caret) leaves the pointer in place, so
      // no mouseenter follows; refresh on that toggle too.
      const own = row && row.tagName === 'SUMMARY' ? row.parentElement : null;
      if (own) own.addEventListener('toggle', () => refresh(ctrl));
    }
    refresh(ctrl);
  }

  // Auto-bind every declarative control inside `root` (default: document). Tree-row,
  // branch and names-group controls are hover-refreshed (non-live); everything else (page
  // toolbars, person sections) tracks fold changes live.
  function scan(root) {
    (root || document).querySelectorAll('.ec-control[data-ec-target], .ec-control[data-ec-scope]')
      .forEach(c => bind(c, null, !['self-tree', 'self-group', 'self-branch'].includes(c.dataset.ecScope)));
  }

  window.bindEC = bind;
  window.ecRefreshAll = refreshAll;
  window.ecScan = scan;

  // Keep live controls' gray-out in step with manual folds anywhere on the page.
  document.addEventListener('toggle', refreshAll, true);
  document.addEventListener('DOMContentLoaded', () => scan(document));
})();
