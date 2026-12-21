// Engine for the "mark as read" toggle (the button from templates/_ec.html's mark_read macro).
// One click marks every person in the button's scope seen — even people in collapsed subtrees —
// via window.markSeenBulk (static/seen.js). When the whole scope is already read the button flips
// to its inverse (eye-off) and a click un-sees the scope via markUnseenBulk. One button, two
// states (data-mr-state); empty scope hides it. The title/aria-label are composed from
// data-mr-label ("Mark <label> as read" / "…as unread").
//
// Scope is declared with ONE of:
//   data-mr-target="<selector>" — containers whose person links are swept (re-read live so it
//                                  tracks filter visibility); used by the tree toolbar's button.
//   data-mr-scope="self-branch" | "self-section" | "self-subtree" — resolved relative to the button.
//   data-mr-slug="<slug>"       — a single person.
//
// Live vs hover-refresh (mirrors ec.js): per-row "self-subtree" controls are hover-refreshed — there
// can be hundreds and they're hidden until hover — while global/branch/section/person controls are
// "live" and recompute on every `seenchange` (coalesced to one pass per frame).
//
// Loaded in <head> after seen.js (needs markSeenBulk/markUnseenBulk/seenHas/slugFromHref) so
// panel.js can call window.mrScan on freshly fetched panel content.
(function () {
  const _live = [];        // controls refreshed on any seen-state change

  // The distinct person-slugs this button governs.
  function slugsFor(ctrl) {
    const one = ctrl.dataset.mrSlug;
    if (one) return [one];
    let links = [];
    const sel = ctrl.dataset.mrTarget;
    if (sel) {
      document.querySelectorAll(sel).forEach(c =>
        c.querySelectorAll('a[href^="/person/"]').forEach(a => links.push(a)));
    } else {
      const scope = ctrl.dataset.mrScope;
      if (scope === 'self-branch') {
        const br = ctrl.closest('.pedigree-side');
        if (br) links = Array.from(br.querySelectorAll('a[href^="/person/"]'));
      } else if (scope === 'self-section') {
        const sec = ctrl.closest('.body-section');
        if (sec) links = Array.from(sec.querySelectorAll('.body-section-content a[href^="/person/"]'));
      } else if (scope === 'self-subtree') {
        const node = ctrl.closest('.tree-node, .tree-leaf');
        if (node) links = Array.from(node.querySelectorAll('a[href^="/person/"]'));
      }
    }
    const out = new Set();
    links.forEach(a => {
      const slug = window.slugFromHref && window.slugFromHref(a.getAttribute('href'));
      if (slug) out.add(slug);
    });
    return Array.from(out);
  }

  // Flip the toggle to reflect the scope: any unseen → "mark read" (eye); all seen → the inverse
  // "mark unread" (eye-off). Empty scope → hide (no dead toggle).
  function refresh(ctrl) {
    const slugs = slugsFor(ctrl);
    if (!slugs.length) { ctrl.hidden = true; return; }
    ctrl.hidden = false;
    const allSeen = slugs.every(s => window.seenHas && window.seenHas(s));
    ctrl.dataset.mrState = allSeen ? 'read' : 'unread';
    const noun = ctrl.dataset.mrLabel || 'this tree';
    const label = 'Mark ' + noun + (allSeen ? ' as unread' : ' as read');
    ctrl.title = label;
    ctrl.setAttribute('aria-label', label);
  }

  // Recompute every live control. seenchange fires once per user action (a bulk sweep emits a single
  // event), and _live is just a handful of controls, so this runs synchronously — no rAF, which would
  // be throttled to never in a backgrounded tab and leave sibling toggles stale.
  function refreshAll() { _live.forEach(refresh); }

  function bind(ctrl) {
    if (!ctrl || ctrl._mrBound) return;
    ctrl._mrBound = true;
    // stopPropagation: branch/section/row buttons sit inside a <summary> that would otherwise
    // toggle the <details> on the click.
    ctrl.addEventListener('click', e => {
      e.preventDefault();
      e.stopPropagation();
      const slugs = slugsFor(ctrl);
      if (ctrl.dataset.mrState === 'read') {
        if (window.markUnseenBulk) window.markUnseenBulk(slugs);
      } else {
        if (window.markSeenBulk) window.markSeenBulk(slugs);
      }
      // Flip the clicked button's own state immediately (so its icon updates and a rapid second
      // click toggles correctly). seenchange then refreshes the other live controls.
      refresh(ctrl);
    });
    if (ctrl.dataset.mrScope === 'self-subtree') {
      // Hover-refreshed: recompute lazily when the row is hovered or the button is focused, rather
      // than walking every subtree on every seenchange anywhere on the page.
      const row = ctrl.closest('summary, .tree-leaf') || ctrl.parentElement;
      if (row) row.addEventListener('mouseenter', () => refresh(ctrl));
      ctrl.addEventListener('focusin', () => refresh(ctrl));
    } else {
      _live.push(ctrl);
    }
    refresh(ctrl);
  }

  function scan(root) {
    (root || document)
      .querySelectorAll('.mr-btn[data-mr-target], .mr-btn[data-mr-scope], .mr-btn[data-mr-slug]')
      .forEach(bind);
  }

  window.mrScan = scan;

  document.addEventListener('seenchange', refreshAll);
  document.addEventListener('DOMContentLoaded', () => scan(document));
})();
