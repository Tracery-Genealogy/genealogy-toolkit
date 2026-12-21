// ── Focal-person filter ──────────────────────────────────────────────────────
// Filters the whole site down to one person + all their ancestors — the "share
// this line with a cousin" lens. Mirrors the branch filter's architecture
// (tree-filter.js): the URL ?focal=<slug> param is the single source of truth,
// propagateBranchLinks() carries it across navigation, and all filtering is
// client-side so the frozen static export behaves identically.
//
// The ancestor set is computed in the browser: /lineage.json ships a compact
// slug -> {n: name, f: father, m: mother, g: generations_back} map (public
// people only — see vault.build_lineage_index), fetched lazily on first use,
// and a BFS over f/m from the focal slug yields {person} ∪ ancestors. Until
// the fetch resolves (or if it fails), pass() is fail-open: an unfiltered page
// beats a broken one.
//
// While active: the Filter menu and its Showing line name the person,
// the branch selection is cleared (clean shareable URLs), every page's rows
// filter through pass() via the applyBranchSelection() rebroadcast, person
// pages prune their Descendants trees to set members, and the home pedigree
// re-roots at the focal person (syncHomeTree).
//
// This is a lens, not access control: every page still exists and renders.

(function () {
  'use strict';

  // Runs in <head>: no DOM yet, but location is readable. If the page arrives
  // with ?focal=, drop any ?branches= before the body's initBranchFilter()
  // parses it (focal supersedes the branch filter), and flag the document so
  // CSS can hold the home tree invisible until the set resolves (no flash of
  // the full forest on a shared link).
  var params = new URLSearchParams(location.search);
  var slug = params.get('focal') || null;
  if (slug) {
    if (params.has('branches')) {
      params.delete('branches');
      var qs = params.toString();
      history.replaceState(null, '', qs ? '?' + qs : location.pathname);
    }
    document.documentElement.classList.add('focal-pending');
  }

  var lineage = null;          // slug -> {n, f, m, g}, from /lineage.json
  var lineagePromise = null;   // memoized fetch
  var set = null;              // Set of slugs in the lens, null until resolved
  var name = null;             // focal person's display name
  var gen = null;              // focal person's generations_back (nullable)
  var subscribers = [];
  var moved = null;            // home-tree re-root undo state {node, parent, next}

  function fetchLineage() {
    if (!lineagePromise) {
      lineagePromise = fetch('/lineage.json')
        .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
        .then(function (data) { lineage = data; return data; });
    }
    return lineagePromise;
  }

  // {slug} ∪ ancestors, BFS over father/mother — the client-side twin of
  // vault._direct_line_slugs(), rooted at an arbitrary person.
  function closure(root) {
    var seen = new Set();
    var queue = [root];
    while (queue.length) {
      var s = queue.shift();
      if (!s || seen.has(s) || !lineage[s]) continue;
      seen.add(s);
      queue.push(lineage[s].f, lineage[s].m);
    }
    return seen;
  }

  // Ancestor tally for the re-rooted heading, matching the branch headers'
  // ancestors and generations-back figures: distinct ancestors (the set minus the
  // focal person) and the deepest generation reached above them.
  function ancestorStats(root) {
    var depth = new Map();
    var queue = [[root, 0]];
    var maxGen = 0;
    while (queue.length) {
      var pair = queue.shift();
      var s = pair[0], d = pair[1];
      if (!s || depth.has(s) || !lineage[s]) continue;
      depth.set(s, d);
      if (d > maxGen) maxGen = d;
      queue.push([lineage[s].f, d + 1], [lineage[s].m, d + 1]);
    }
    return { count: Math.max(0, depth.size - 1), maxGen: maxGen };
  }

  function syncURL() {
    var p = new URLSearchParams(location.search);
    if (slug) { p.set('focal', slug); p.delete('branches'); }
    else p.delete('focal');
    var q = p.toString();
    history.replaceState(null, '', q ? '?' + q : location.pathname);
  }

  // Resolve the set for the current slug, then repaint everything. Unknown slug
  // (typo, excluded person, stale link) deactivates cleanly. Fetch failure
  // leaves the filter nominally active but fail-open.
  function resolve() {
    if (!slug) { set = null; name = null; gen = null; applyAll(); return; }
    fetchLineage().then(function () {
      if (!slug) return;  // cleared while the fetch was in flight
      var rec = lineage[slug];
      if (!rec) {
        console.warn('focal-filter: unknown person "' + slug + '" — clearing');
        slug = null; set = null; name = null; gen = null;
        syncURL();
      } else {
        set = closure(slug);
        name = name || rec.n;
        gen = (rec.g === undefined) ? null : rec.g;
      }
      applyAll();
    }).catch(function () {
      console.warn('focal-filter: /lineage.json failed — filter inactive (fail-open)');
      applyAll();
    });
  }

  // ── Repaint: chip, buttons, per-page rows, trees ─────────────────────────

  // The Filter menu and its Showing line (lens.js) name the focal person.
  function chipSync() {
    if (window.Lens) window.Lens.paint();
  }

  // Crosshair buttons: highlight the one whose person is the active focal.
  function syncButtons(root) {
    (root || document).querySelectorAll('.focal-btn').forEach(function (btn) {
      var on = !!slug && btn.dataset.focalSlug === slug;
      btn.classList.toggle('active', on);
      var t = on ? 'Show the whole family again'
                 : 'Focus the site on ' + (btn.dataset.focalName || 'this person') + ' and their ancestors';
      btn.setAttribute('title', t);
      btn.setAttribute('aria-label', t);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  // Person-page/panel Descendants trees: inside the lens, keep only set members
  // (each is an ancestor of the focal person, so the chain down to them stays
  // unbroken). Ancestors trees are left whole — for an in-set person they are
  // all in-set by definition, and for an out-of-set page hiding by membership
  // would blank the tree. Roots (the page's own person) always stay.
  function pruneTrees(root) {
    var nodes = (root || document).querySelectorAll(
      '.pedigree-tree--desc .tree-node[data-slug], .pedigree-tree--desc .tree-leaf[data-slug]');
    nodes.forEach(function (n) {
      var hide = !!slug && !!set && !set.has(n.dataset.slug) && !n.classList.contains('tree-root');
      n.classList.toggle('focal-hidden', hide);
    });
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  // ── Home pedigree re-root ────────────────────────────────────────────────
  // The home tree recurses upward through parents, so the lens is exactly the
  // DOM subtree at the focal person's node: move it out as the single visible
  // root and hide the branch sections. Always restore before re-rooting anew.

  function restoreHomeTree(forest) {
    var host = forest.querySelector('.focal-tree-host');
    if (moved) {
      moved.parent.insertBefore(moved.node, moved.next);
      moved = null;
    }
    if (host) host.remove();
    var note = forest.querySelector('.focal-tree-note');
    if (note) note.remove();
    forest.classList.remove('focal-active');
  }

  function syncHomeTree() {
    var forest = document.querySelector('.pedigree-forest');
    if (!forest) return;
    restoreHomeTree(forest);
    if (slug && set) {
      // Pedigree collapse can duplicate a person (and loop stubs truncate);
      // re-root at the copy carrying the fullest ancestor subtree.
      var best = null, bestCount = -1;
      forest.querySelectorAll('.tree-node[data-slug="' + CSS.escape(slug) + '"], ' +
                              '.tree-leaf[data-slug="' + CSS.escape(slug) + '"]')
        .forEach(function (n) {
          var count = n.querySelectorAll('[data-slug]').length;
          if (count > bestCount) { best = n; bestCount = count; }
        });
      if (!best) {
        // Not on the pedigree chart (shouldn't happen for public people, but a
        // stale link or depth truncation could): keep the full tree visible.
        var note = document.createElement('p');
        note.className = 'focal-tree-note side-blurb';
        note.textContent = (name || slug.replace(/_/g, ' ')) +
          ' is not on the pedigree chart; showing the full tree.';
        forest.insertBefore(note, forest.firstChild);
      } else {
        var host = document.createElement('div');
        host.className = 'focal-tree-host';
        var heading = document.createElement('h2');
        heading.className = 'focal-tree-heading';
        var title = document.createElement('span');
        title.textContent = 'Pedigree of ' + (name || slug.replace(/_/g, ' '));
        heading.appendChild(title);
        // Echo the branch headers' figures: ancestors and generations back.
        var stats = ancestorStats(slug);
        var statsEl = document.createElement('span');
        statsEl.className = 'branch-stats';
        function figure(value, words) {
          var bs = document.createElement('span');
          bs.className = 'bs';
          var b = document.createElement('b');
          b.textContent = value;
          bs.appendChild(b);
          bs.appendChild(document.createTextNode(' ' + words));
          statsEl.appendChild(bs);
        }
        figure(stats.count.toLocaleString(), 'ancestor' + (stats.count === 1 ? '' : 's'));
        if (stats.maxGen) figure(stats.maxGen, stats.maxGen === 1 ? 'generation back' : 'generations back');
        heading.appendChild(statsEl);
        host.appendChild(heading);
        var treeWrap = document.createElement('div');
        treeWrap.className = 'pedigree-tree';
        // A DOM move (not a clone) keeps the node inside .pedigree-forest, so
        // the delegated panel/ec/tooltip handlers keep working.
        moved = { node: best, parent: best.parentNode, next: best.nextSibling };
        treeWrap.appendChild(best);
        host.appendChild(treeWrap);
        forest.appendChild(host);
        if (best.tagName === 'DETAILS') best.open = true;
        forest.classList.add('focal-active');
      }
    }
    document.documentElement.classList.remove('focal-pending');
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  function applyAll() {
    chipSync();
    syncButtons();
    syncHomeTree();
    // Rebroadcast through the branch filter: applyBranchSelection() re-runs
    // syncBranchURL + propagateBranchLinks + the page's own onChange, so every
    // list page re-filters (their predicates call FocalFilter.pass) without
    // separate subscription plumbing.
    if (typeof applyBranchSelection === 'function' && window._focalBFReady) {
      applyBranchSelection();
    }
    pruneTrees();
    subscribers.forEach(function (cb) { cb(set); });
    document.documentElement.classList.remove('focal-pending');
  }

  // ── Public API ───────────────────────────────────────────────────────────

  window.FocalFilter = {
    get slug() { return slug; },
    get active() { return !!slug; },
    get name() { return name; },
    get set() { return set; },
    get gen() { return gen; },

    // The one-liner every page predicate calls. Fail-open until the set
    // resolves and when the lineage fetch failed.
    pass: function (s) { return !slug || !set || set.has(s); },

    // For rows tagged with a pipe-separated people list (research cards):
    // visible when untagged (general context) or when anyone listed passes.
    passAny: function (listStr) {
      if (!slug || !set) return true;
      if (!listStr) return true;
      return listStr.split('|').some(function (s) { return s && set.has(s); });
    },

    activate: function (s, n) {
      if (!s || s === slug) return;
      slug = s;
      name = n || null;
      set = null; gen = null;
      syncURL();
      if (typeof clearBranchSelection === 'function') clearBranchSelection();
      resolve();
    },

    clear: function () {
      if (!slug) return;
      slug = null; set = null; name = null; gen = null;
      syncURL();
      applyAll();
    },

    toggle: function (s, n) {
      if (s === slug) this.clear();
      else this.activate(s, n);
    },

    onChange: function (cb) { subscribers.push(cb); },

    // DOM hooks for dynamically injected content (the side panel): re-sync the
    // crosshair buttons and re-prune any trees under `root`. Called from the
    // tail of propagateBranchLinks so panel injection is covered for free.
    domSync: function (root) { syncButtons(root); pruneTrees(root); },
  };

  document.addEventListener('DOMContentLoaded', function () {
    // Body inline scripts have run, so initBranchFilter is initialized and it
    // is safe for applyAll to rebroadcast through it.
    window._focalBFReady = true;

    // One delegated handler covers every crosshair button, including those
    // injected later inside the side panel.
    document.addEventListener('click', function (e) {
      var btn = e.target.closest && e.target.closest('.focal-btn');
      if (!btn) return;
      e.preventDefault();
      window.FocalFilter.toggle(btn.dataset.focalSlug, btn.dataset.focalName);
    });

    if (slug) resolve();
    else applyAll();
  });
})();
