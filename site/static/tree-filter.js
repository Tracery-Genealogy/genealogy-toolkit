// Shared tree search, used by the home pedigree forest and the person-page
// ancestry/descendants trees, combined with the site-wide Filter (lens.js). A
// node matches when its data-name contains the query (if any) AND it passes the
// Filter (data-sex / data-gen / data-tags / data-regions). Matching dims everyone
// else, collapses the tree, and re-opens only the paths down to matches — the
// same behavior the person page's ?highlight= surname links get via applyHighlight.
//
// The engine is instance-based: a page calls initTreeFilter({root, container,
// excludeNode, urlPrefix}) once per independent filter, after any page-specific
// visibility state (e.g. the home page's ?branches=) is restored. The home page
// builds one instance over the whole forest; the person page builds one per tree
// section (Ancestry, Descendants), so each search box + dropdowns scope to just
// its own tree. `root` is the element (or selector) that contains that
// instance's controls — `.tree-search`, `.highlight-banner`, `.highlight-msg` —
// and its tree; `container` is the tree node container to filter; `urlPrefix`
// namespaces the ?q= param so co-existing instances don't clobber each other
// ('' → q; 'anc' → anc_q).
//
// applyHighlight / clearHighlight / refreshTreeFilter are also exposed as globals
// that operate on the first instance, so the home page's ?highlight= surname
// links and the banner Clear button keep working unchanged.

const _tfInstances = [];

function _resolveEl(elOrSel, within) {
  if (!elOrSel) return null;
  if (typeof elOrSel !== 'string') return elOrSel;
  return (within || document).querySelector(elOrSel);
}

function initTreeFilter(opts) {
  const root = _resolveEl(opts.root) || document;
  const prefix = opts.urlPrefix || '';
  const tf = {
    root,
    container: _resolveEl(opts.container, root),
    search: root.querySelector('.tree-search'),
    banner: root.querySelector('.highlight-banner'),
    msg: root.querySelector('.highlight-msg'),
    excludeNode: opts.excludeNode || function () { return false; },
    qKey: prefix ? prefix + '_q' : 'q',
    urlTimer: null,
  };
  _tfInstances.push(tf);

  if (tf.search) tf.search.addEventListener('input', () => refreshTreeFilter(tf));

  // Escape clears this instance's search; the site-wide Filter keeps its own state.
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && tf.search && document.activeElement === tf.search) clearHighlight(tf);
  });

  // Banner Clear button (replaces the old inline onclick="clearHighlight()").
  const clearBtn = tf.banner && tf.banner.querySelector('.hl-clear');
  if (clearBtn) clearBtn.addEventListener('click', () => clearHighlight(tf));

  // Restore this instance's ?q=, then apply it together with the site-wide Filter.
  const q = new URLSearchParams(location.search).get(tf.qKey);
  if (q && tf.search) tf.search.value = q;
  if ((q && tf.search) || (window.Lens && Lens.active())) refreshTreeFilter(tf);

  return tf;
}

// Dim everyone, reveal + accent the nodes matching `predicate`, open their
// ancestor rows, scroll to the first, and show the banner. `applyHighlight`
// (below) is the public, instance-less form the home page's ?highlight= links use.
function _applyHighlight(tf, predicate, message) {
  if (!tf) return 0;
  const nodes = Array.from(tf.container.querySelectorAll('.tree-node, .tree-leaf'))
    .filter(n => !tf.excludeNode(n));
  const matches = new Set(nodes.filter(predicate));
  nodes.forEach(n => n.classList.remove('tree-dimmed', 'tree-surname-match'));
  if (matches.size) {
    // Collapse the whole tree, then re-open only the paths down to matches,
    // so unrelated branches fold away and the results stand out.
    tf.container.querySelectorAll('.pedigree-tree details').forEach(d => d.open = false);
    nodes.forEach(n => { if (!matches.has(n)) n.classList.add('tree-dimmed'); });
    matches.forEach(n => {
      let p = n.parentElement;
      while (p) { if (p.tagName === 'DETAILS') p.open = true; p = p.parentElement; }
      n.classList.add('tree-surname-match');
    });
    const first = nodes.find(n => matches.has(n));  // first in document order
    if (first) first.scrollIntoView({ block: 'center' });
  }
  tf.msg.textContent = message(matches.size);
  tf.banner.classList.remove('hidden');
  // Clear resets the search; with only the Filter on, the Showing line clears that.
  const clear = tf.banner.querySelector('.hl-clear');
  if (clear) clear.hidden = !(tf.search && tf.search.value.trim()) && !new URLSearchParams(location.search).has('highlight');
  return matches.size;
}

// Re-apply (or clear) the combined search + dropdown filters for an instance.
function refreshTreeFilter(tf) {
  tf = tf || _tfInstances[0];
  if (!tf) return;
  // In full-text mode the search box is owned by search.js (it shows a results
  // dropdown instead of dimming tree nodes), so this name-filter listener stands down.
  if (tf.search && tf.search.dataset.mode === 'fulltext') return;
  const q = tf.search ? tf.search.value.trim().toLowerCase() : '';
  const lensOn = !!(window.Lens && Lens.KINDS.some(k => Lens.active(k)));
  if (!q && !lensOn) {
    tf.container.querySelectorAll('.tree-dimmed, .tree-surname-match')
      .forEach(el => el.classList.remove('tree-dimmed', 'tree-surname-match'));
    if (tf.banner) tf.banner.classList.add('hidden');
    syncFilterURL(tf);
    return;
  }
  // The Filter's own Showing line names what's on, so the banner just counts.
  const label = q ? '"' + tf.search.value.trim() + '"' + (lensOn ? ' within the filter' : '') : 'The filter';
  _applyHighlight(
    tf,
    n => (!q || (n.dataset.name || '').includes(q)) && (!lensOn || Lens.passes(n)),
    count => label + ' — ' + count + (count === 1 ? ' match' : ' matches')
  );
  clearTimeout(tf.urlTimer);
  tf.urlTimer = setTimeout(() => syncFilterURL(tf), 400);
}

// Public shim: the home page's ?highlight= surname links call applyHighlight with
// just (predicate, message); route it to the first instance (home has only one).
function applyHighlight(predicate, message) {
  return _applyHighlight(_tfInstances[0], predicate, message);
}

// Write this instance's ?q= (under its namespaced key) into the URL, preserving
// everything else (other instances' params, the Filter's, panel).
function syncFilterURL(tf) {
  const params = new URLSearchParams(location.search);
  const q = tf.search ? tf.search.value.trim() : '';
  if (q) params.set(tf.qKey, q);
  else params.delete(tf.qKey);
  const qs = params.toString();
  history.replaceState(null, '', qs ? '?' + qs : location.pathname);
}

// ── Family-side (branch) multi-select filter ───────────────────────────────
// The Families section of the top bar's Filter menu (_filter_menu.html). Selection is the set of branches to show;
// an empty OR full set means "show everything" (so the per-page filter
// predicates need no special "all" case). The URL ?branches= param is the single
// source of truth: it is restored on load and written through on every change, and
// is NOT mirrored to localStorage. To keep the filter alive across navigation
// (internal links are bare hrefs), propagateBranchLinks() rewrites every in-page
// link to carry the current ?branches=, so clicking around — including the top-bar
// nav and "back to home" — preserves it, while a shared link reproduces exactly
// what the sender saw (filtered stays filtered, unfiltered stays unfiltered, and
// nobody's view is clobbered). Visibility of the home pedigree sections
// (.branch-hidden) is handled here; pages pass an onChange(set) for their own
// content filtering.
//
// initBranchFilter() runs once per page: the Family Tree / Names scripts call it
// with an onChange, and base.html calls it with no args as a fallback on
// person/vault pages. A guard makes the second caller a no-op (re-running the
// latest onChange so order doesn't matter).
let _bf = null;

function branchShowAll() {
  return _bf.selected.size === 0 || _bf.selected.size === _bf.allBranches.length;
}

function initBranchFilter(opts) {
  opts = opts || {};
  if (_bf) {
    // Already initialized by an earlier caller; adopt this page's onChange (if
    // any) and re-run it with the resolved set so both stay consistent.
    if (opts.onChange) { _bf.onChange = opts.onChange; opts.onChange(_bf.selected); }
    return;
  }

  const filter = document.getElementById('branch-filter');
  const boxes = filter
    ? Array.from(filter.querySelectorAll('.branch-filter-option input[type="checkbox"]'))
    : [];
  const allBranches = boxes.map(b => b.value);
  _bf = {
    selected: new Set(), allBranches, boxes, onChange: opts.onChange || null,
    filter,
  };

  // Side grouping for the trigger label (one entry per side, e.g. Side A • branches | Side B • branches),
  // read from each option's data-side in DOM order so SIDE/BRANCH order is server-driven.
  _bf.sides = [];
  boxes.forEach(b => {
    const side = b.dataset.side || '';
    let g = _bf.sides.find(s => s.side === side);
    if (!g) { g = { side, branches: [] }; _bf.sides.push(g); }
    g.branches.push(b.value);
  });

  // Resolve initial selection from the URL ?branches= only → default(NONE).
  // None selected is equivalent to all selected (both show everything); defaulting
  // to none makes it a single click to narrow down to one branch.
  const urlB = new URLSearchParams(location.search).get('branches');
  const sel = urlB ? new Set(urlB.split(',').filter(Boolean)) : new Set();
  _bf.selected = new Set([...sel].filter(b => allBranches.includes(b)));

  if (filter) {
    boxes.forEach(b => b.addEventListener('change', () => {
      if (b.checked) _bf.selected.add(b.value);
      else _bf.selected.delete(b.value);
      applyBranchSelection();
    }));
  }
  applyBranchSelection();
}

// Show every pedigree section when "all"; otherwise only the selected ones. The
// selector matches nothing on pages that lack it, so this is safe to run everywhere.
function syncBranchVisibility() {
  const showAll = branchShowAll();
  document.querySelectorAll('.pedigree-side[data-branch]')
    .forEach(el => el.classList.toggle('branch-hidden', !showAll && !_bf.selected.has(el.dataset.branch)));

  // Branch visibility changed which sides/details the page expand-all governs;
  // refresh its gray-out (no-op until ec.js has registered any controls).
  if (window.ecRefreshAll) window.ecRefreshAll();
}

function applyBranchSelection() {
  const sel = _bf.selected;
  _bf.boxes.forEach(b => { b.checked = sel.has(b.value); });
  syncBranchVisibility();
  syncBranchURL();
  propagateBranchLinks();
  if (window.Lens) Lens.paint();
  if (_bf.onChange) _bf.onChange(sel);
}

// Carry the site-wide Filter (?branches=, ?focal= and lens.js's ?sex= ?gens= ?tags=
// ?regions=) into every in-page link so it survives navigation (internal links are
// otherwise bare). Walks `root`'s anchors (default: the whole document) and
// sets/removes only those params, leaving any
// other params (e.g. ?highlight=, ?tab=) untouched. Skips cross-origin, hash-only,
// mailto/tel, and /src/ binary links. Re-run on dynamically-injected subtrees
// (panels) after their innerHTML is set — which is also why the focal filter hooks
// its DOM sync (crosshair button state + descendant-tree pruning) onto the tail:
// the existing panel-injection call sites cover it with no extra wiring.
function propagateBranchLinks(root) {
  if (!_bf) return;
  const value = branchShowAll()
    ? null
    : _bf.allBranches.filter(b => _bf.selected.has(b)).join(',');
  const focal = (window.FocalFilter && FocalFilter.slug) || null;
  const lens = window.Lens ? Lens.linkParams() : {};
  (root || document).querySelectorAll('a[href]').forEach(a => {
    const raw = a.getAttribute('href');
    if (!raw || raw[0] === '#' || /^(mailto:|tel:)/i.test(raw)) return;
    let url;
    try { url = new URL(raw, location.href); } catch (e) { return; }
    if (url.origin !== location.origin) return;
    if (url.pathname.startsWith('/src/')) return;
    if (value) url.searchParams.set('branches', value);
    else url.searchParams.delete('branches');
    if (focal) url.searchParams.set('focal', focal);
    else url.searchParams.delete('focal');
    Object.keys(lens).forEach(k => {
      if (lens[k] !== null) url.searchParams.set(k, lens[k]);
      else url.searchParams.delete(k);
    });
    a.setAttribute('href', url.pathname + url.search + url.hash);
  });
  if (window.FocalFilter) FocalFilter.domSync(root);
}

// Reset the branch dropdown to "show all" (empty selection). Called by the focal
// filter on activation — the lens supersedes the branch filter, so its selection
// is cleared for clean shareable URLs while the dropdown hides behind the chip.
function clearBranchSelection() {
  if (!_bf || !_bf.selected.size) return;
  _bf.selected = new Set();
  applyBranchSelection();
}

// Write ?branches= into the URL (dropped when showing everything), preserving the
// other params. replaceState keeps it off the history stack like the other filters.
function syncBranchURL() {
  const params = new URLSearchParams(location.search);
  if (branchShowAll()) params.delete('branches');
  else params.set('branches', _bf.allBranches.filter(b => _bf.selected.has(b)).join(','));
  const qs = params.toString();
  history.replaceState(null, '', qs ? '?' + qs : location.pathname);
}

// The banner's Clear button and the Escape key: reset the search and any
// ?highlight= surname accent, then re-apply the site-wide Filter if it's on.
function clearHighlight(tf) {
  tf = tf || _tfInstances[0];
  if (!tf) return;
  tf.container.querySelectorAll('.tree-dimmed, .tree-surname-match')
    .forEach(el => el.classList.remove('tree-dimmed', 'tree-surname-match'));
  if (tf.banner) tf.banner.classList.add('hidden');
  if (tf.search) tf.search.value = '';
  const params = new URLSearchParams(location.search);
  params.delete('highlight');
  params.delete(tf.qKey);
  const qs = params.toString();
  history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  refreshTreeFilter(tf);
}
