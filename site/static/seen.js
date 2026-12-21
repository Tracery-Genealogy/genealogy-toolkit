// "Seen" person tracking — colors person links you've already viewed, like
// visited Google results. Native CSS :visited can't be used because the home
// tree opens people in a side panel (fetch + ?panel= URL) rather than
// navigating to /person/<slug>, so the browser never records those visits.
// Instead we keep our own set of seen slugs in localStorage and tag matching
// <a> tags with a `.seen` class. Loaded in <head> so markSeen/applySeen exist
// before any inline page script (e.g. index.html's ?panel= restore) runs.
(function () {
  var KEY = 'seenPeople';
  var seen = new Set();
  try {
    var raw = localStorage.getItem(KEY);
    if (raw) JSON.parse(raw).forEach(function (s) { seen.add(s); });
  } catch (e) {}

  function persist() {
    try { localStorage.setItem(KEY, JSON.stringify(Array.from(seen))); } catch (e) {}
  }

  // Tell the "mark read" controls (mark-read.js) to recompute their disabled
  // state whenever the seen set changes. Fired after every mutation below.
  function announce() {
    try { document.dispatchEvent(new CustomEvent('seenchange')); } catch (e) {}
  }

  // Pull the slug out of a /person/<slug> href (clean URLs used everywhere).
  // Non-person links (?highlight= surname, /src/ images, nav) return null.
  function slugFromHref(href) {
    if (!href) return null;
    var m = href.match(/\/person\/([^\/?#]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  }

  // "Track who I've read" (settings.js): off records nothing and grays nothing,
  // but keeps the saved list for when it's turned back on.
  function tracking() {
    return !window.siteSettings || window.siteSettings.trackRead;
  }

  function markSeen(slug) {
    if (!tracking() || !slug || seen.has(slug)) return;
    seen.add(slug);
    persist();
    announce();
  }

  function seenHas(slug) {
    return !!slug && seen.has(slug);
  }

  // Mark many people seen at once (a whole branch/tree) — persist + repaint once.
  function markSeenBulk(slugs) {
    var changed = false;
    (slugs || []).forEach(function (s) {
      if (s && !seen.has(s)) { seen.add(s); changed = true; }
    });
    if (!changed) return;
    persist();
    applySeen();
    announce();
  }

  // Inverse of markSeenBulk: un-see a whole branch/tree at once.
  function markUnseenBulk(slugs) {
    var changed = false;
    (slugs || []).forEach(function (s) {
      if (s && seen.delete(s)) changed = true;
    });
    if (!changed) return;
    persist();
    applySeen();
    announce();
  }

  // Tag every person link on the page with `.seen` per the current set.
  function applySeen() {
    var on = tracking();
    document.querySelectorAll('a[href]').forEach(function (a) {
      var slug = slugFromHref(a.getAttribute('href'));
      if (slug && on && seen.has(slug)) a.classList.add('seen');
      else if (slug) a.classList.remove('seen');
    });
  }

  function clearSeen() {
    seen.clear();
    persist();
    applySeen();
    announce();
  }

  // Un-mark a single person (defaults to the current page). Links to them stop
  // reading as "seen" until the page is opened again.
  function markUnseen(slug) {
    slug = slug || slugFromHref(location.pathname);
    if (slug && seen.delete(slug)) { persist(); applySeen(); announce(); }
  }

  window.markSeen = markSeen;
  window.applySeen = applySeen;
  window.clearSeen = clearSeen;
  window.markUnseen = markUnseen;
  window.markSeenBulk = markSeenBulk;
  window.markUnseenBulk = markUnseenBulk;
  window.seenHas = seenHas;
  window.slugFromHref = slugFromHref;

  document.addEventListener('DOMContentLoaded', function () {
    // Record a full-page visit (incl. landing directly on a person page).
    var slug = slugFromHref(location.pathname);
    if (slug) markSeen(slug);
    applySeen();
  });
  // Tracking switched in the gear menu: repaint every link, and let the mark-read
  // eyes recompute.
  document.addEventListener('settings:change', function (e) {
    if (e.detail && e.detail.key === 'trackRead') { applySeen(); announce(); }
  });
})();
