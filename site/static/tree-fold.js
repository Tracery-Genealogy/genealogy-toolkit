// Persist tree expand/collapse state — remembers which <details> nodes you left
// open or collapsed, per page, in localStorage, so leaving and returning to the
// Tree page (or hitting the dev "Refresh data" button, which does a full reload)
// no longer resets everything to the server's default (two generations open).
//
// Mirrors static/seen.js: a small localStorage-backed store keyed by slug (reused
// from window.slugFromHref). ec.js already refreshes its ▼/▲ gray-out on any
// `toggle` event, so restoring open state programmatically keeps those buttons
// correct with no extra wiring. Loaded in <head> after ec.js/seen.js.
//
// Two things this has to work around, both verified in-browser:
//  1. Browsers fire a `toggle` event on initial parse for every <details open>
//     (reflecting the SERVER default), before we restore. We must not let that
//     burst overwrite a saved snapshot — so saving is gated behind `ready`, which
//     is set true only AFTER restore() has run.
//  2. The search / region / ?highlight= filters (tree-filter.js) destructively
//     set `.open` — collapse-all, then open paths to matches — to spotlight
//     results. That transient expansion is not the user's fold intent, so we skip
//     saving while a filter is active (`.tree-dimmed`/`.tree-surname-match`
//     present) and skip restoring when a filter owns the display on load.
(function () {
  var KEY = 'treeFold';
  var MAX_PATHS = 40;            // cap stored pages so the entry can't grow forever
  var ready = false;
  var savePending = false;

  function readStore() {
    try {
      var raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : {};
    } catch (e) { return {}; }
  }
  function writeStore(store) {
    try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {}
  }

  var pathKey = location.pathname;
  var store = readStore();
  var page = store[pathKey] || {};

  // A <details> we persist: a person node (.tree-node) or a home family-side
  // container (.pedigree-side). Its key must be stable across reloads AND
  // disambiguate the two trees on a person page that can share a slug.
  function nodeKey(d) {
    if (d.classList.contains('pedigree-side')) {
      return 'side:' + (d.dataset.branch || '');
    }
    if (!d.classList.contains('tree-node')) return null;
    var link = d.querySelector(':scope > summary a[href*="/person/"]');
    var slug = link && window.slugFromHref
      ? window.slugFromHref(link.getAttribute('href'))
      : null;
    if (!slug) return null;                 // label-only stub: keep server default
    var side = d.closest('.pedigree-side');
    var container = side ? (side.dataset.branch || '') : '';
    if (!container) {
      var tree = d.closest('.pedigree-tree');
      if (tree) container = tree.classList.contains('pedigree-tree--desc') ? 'desc'
                          : tree.classList.contains('pedigree-tree--anc') ? 'anc' : '';
    }
    return container + '|' + slug;
  }

  function persistedNodes() {
    return document.querySelectorAll('details.tree-node, details.pedigree-side');
  }

  // A search / region / highlight filter is spotlighting results — the tree's
  // open-state reflects the filter, not the user's browse state.
  function filterActive() {
    return !!document.querySelector('.tree-dimmed, .tree-surname-match');
  }

  // Snapshot the current open-state of every persisted node for this page.
  function saveSnapshot() {
    if (filterActive()) return;
    var map = {};
    persistedNodes().forEach(function (d) {
      var k = nodeKey(d);
      if (k) map[k] = d.open ? 1 : 0;
    });
    page = map;
    store[pathKey] = map;
    // Keep only the most-recent MAX_PATHS pages (object key order = insertion;
    // re-insert this page last so it counts as most-recent).
    delete store[pathKey];
    store[pathKey] = map;
    var paths = Object.keys(store);
    if (paths.length > MAX_PATHS) {
      paths.slice(0, paths.length - MAX_PATHS).forEach(function (p) { delete store[p]; });
    }
    writeStore(store);
  }

  // Coalesce a burst (expand-all fires one toggle per node) into a single save.
  // setTimeout (not requestAnimationFrame) so it still fires when the tab is
  // hidden — rAF is fully paused for background tabs, which would drop the save.
  function scheduleSave() {
    if (savePending) return;
    savePending = true;
    setTimeout(function () { savePending = false; saveSnapshot(); }, 0);
  }

  // Apply the saved snapshot over the server-rendered default.
  function restore() {
    persistedNodes().forEach(function (d) {
      var k = nodeKey(d);
      if (k && Object.prototype.hasOwnProperty.call(page, k)) d.open = !!page[k];
    });
  }

  function onToggle(e) {
    if (!ready) return;                     // ignore the parse-time default burst
    var d = e.target;
    if (!(d instanceof Element) || d.tagName !== 'DETAILS') return;
    if (!d.classList.contains('tree-node') && !d.classList.contains('pedigree-side')) return;
    scheduleSave();
  }

  // toggle doesn't bubble, so capture (same technique as ec.js).
  document.addEventListener('toggle', onToggle, true);
  document.addEventListener('DOMContentLoaded', function () {
    if (!persistedNodes().length) return;
    if (!filterActive()) restore();         // let an active filter own the display
    ready = true;                           // now safe to record user folds
  });
  // Guarantee the latest fold state is written before the page goes away, even if
  // a coalesced save is still pending (leaving/refreshing right after a fold).
  window.addEventListener('pagehide', function () {
    if (savePending) { savePending = false; saveSnapshot(); }
  });
})();
