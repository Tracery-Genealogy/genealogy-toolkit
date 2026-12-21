// Media viewer (lightbox): a single full-screen overlay (markup in base.html)
// that any image on the site opens over a dimmed backdrop, with a browsable
// thumbnail strip, prev/next, and buttons to the source's own page or the raw
// image in a new tab.
//
// All wiring is DELEGATED off document — one click handler matches
// `[data-lb]` triggers, so content fetched later (the side panel fragment)
// needs no rescan (mirrors focal-filter.js). A trigger carries data-lb-full
// (image URL), data-lb-title, and optional data-lb-note (its /source/ page).
// The gallery a click opens is every [data-lb] within the trigger's
// closest [data-lb-gallery] scope, in DOM order, deduped by image URL (so a
// header avatar that repeats a media-strip image collapses to one thumb).
//
// The same handler also drives .media-ref caption links: instead of native
// `#src-N` anchor nav (which would hit the wrong row when a panel duplicates
// the page's source ids), it scope-resolves the row within the ref's own
// scroll container (.panel-scroll or document) and flashes it.
(function () {
  'use strict';

  var box, imgEl, titleEl, capEl, countEl, refEl, thumbsEl, srcLink, newtabLink, prevBtn, nextBtn;
  var items = [], idx = 0, lastFocus = null;
  var originScope = null;   // the [data-lb-gallery] the viewer was opened from

  // Resolve the overlay's parts and wire its own controls once.
  function ensureRefs() {
    if (box) return box;
    box = document.getElementById('lightbox');
    if (!box) return null;
    imgEl = box.querySelector('.lightbox-img');
    titleEl = box.querySelector('.lightbox-title');
    capEl = box.querySelector('.lightbox-caption');
    countEl = box.querySelector('.lightbox-count');
    refEl = box.querySelector('.lightbox-refnum');
    thumbsEl = box.querySelector('.lightbox-thumbs');
    srcLink = box.querySelector('.lightbox-source');
    newtabLink = box.querySelector('.lightbox-newtab');
    prevBtn = box.querySelector('.lightbox-prev');
    nextBtn = box.querySelector('.lightbox-next');

    box.addEventListener('click', function (e) {
      if (e.target.closest('[data-lb-close]')) close();
    });
    prevBtn.addEventListener('click', function () { step(-1); });
    nextBtn.addEventListener('click', function () { step(1); });
    // The (N) after the title: leave the viewer and land on the source's row
    // in the Sources list of whatever view (page or panel) it was opened from.
    refEl.addEventListener('click', function (e) {
      e.preventDefault();
      var id = (refEl.getAttribute('href') || '').replace(/^#/, '');
      close();
      if (id) jumpToRow(id, originScope || document);
    });
    thumbsEl.addEventListener('click', function (e) {
      var t = e.target.closest('[data-lb-idx]');
      if (t) show(parseInt(t.dataset.lbIdx, 10));
    });
    return box;
  }

  function itemFromTrigger(node) {
    return {
      full: node.getAttribute('data-lb-full') || node.getAttribute('href') || '',
      title: node.getAttribute('data-lb-title') || '',
      note: node.getAttribute('data-lb-note') || '',
      meta: node.getAttribute('data-lb-meta') || '',
      ref: node.getAttribute('data-lb-ref') || '',
      n: node.getAttribute('data-lb-n') || ''
    };
  }

  // Every [data-lb] within the trigger's gallery scope, deduped by image URL.
  // Duplicates merge instead of dropping: the avatar repeats a media card's
  // image but carries less info (no meta), so later occurrences backfill any
  // field the kept item is missing.
  function collectGallery(trigger) {
    var scope = trigger.closest('[data-lb-gallery]');
    var nodes = scope ? scope.querySelectorAll('[data-lb]') : [trigger];
    var out = [], seen = {};
    [].forEach.call(nodes, function (n) {
      var it = itemFromTrigger(n);
      if (!it.full) return;
      var kept = seen[it.full];
      if (kept) {
        if (!kept.title) kept.title = it.title;
        if (!kept.note) kept.note = it.note;
        if (!kept.meta) kept.meta = it.meta;
        if (!kept.ref) { kept.ref = it.ref; kept.n = it.n; }
        return;
      }
      seen[it.full] = it;
      out.push(it);
    });
    return out;
  }

  function render() {
    var it = items[idx];
    if (!it) return;
    imgEl.src = it.full;
    imgEl.alt = it.title || '';
    titleEl.textContent = it.title || '';
    capEl.textContent = it.meta || '';
    countEl.textContent = items.length > 1 ? (idx + 1) + ' / ' + items.length : '';
    newtabLink.href = it.full;

    // The source-row reference: only when this item has a numbered row to jump
    // to AND the Sources list it points at is actually in the origin view.
    var showRef = !!(it.ref && it.n);
    refEl.hidden = !showRef;
    if (showRef) {
      refEl.href = it.ref;
      refEl.textContent = '(' + it.n + ')';
    }

    // Source-page link: only when the image has its own note page and we're not
    // already on it.
    var showSrc = !!it.note && it.note !== location.pathname;
    srcLink.hidden = !showSrc;
    if (showSrc) srcLink.href = it.note;

    var single = items.length < 2;
    prevBtn.hidden = single;
    nextBtn.hidden = single;

    [].forEach.call(thumbsEl.children, function (c, i) {
      c.classList.toggle('is-active', i === idx);
    });
    var active = thumbsEl.children[idx];
    if (active) active.scrollIntoView({ block: 'nearest', inline: 'center' });
  }

  function buildThumbs() {
    thumbsEl.textContent = '';
    if (items.length < 2) { thumbsEl.hidden = true; return; }
    thumbsEl.hidden = false;
    items.forEach(function (it, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'lightbox-thumb';
      b.setAttribute('data-lb-idx', i);
      b.setAttribute('aria-label', it.title || ('Image ' + (i + 1)));
      var im = document.createElement('img');
      im.src = it.full;
      im.alt = '';
      im.loading = 'lazy';
      b.appendChild(im);
      thumbsEl.appendChild(b);
    });
  }

  function show(i) {
    idx = (i + items.length) % items.length;
    render();
  }
  function step(d) { show(idx + d); }

  function open(list, start) {
    if (!ensureRefs() || !list || !list.length) return;
    items = list;
    idx = Math.max(0, Math.min(start || 0, list.length - 1));
    buildThumbs();
    render();
    lastFocus = document.activeElement;
    box.hidden = false;
    box.setAttribute('aria-hidden', 'false');
    document.body.classList.add('lightbox-open');
    document.addEventListener('keydown', onKey);
    var cl = box.querySelector('.lightbox-close');
    if (cl) cl.focus();
  }
  window.openLightbox = open;

  function close() {
    if (!box || box.hidden) return;
    box.hidden = true;
    box.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('lightbox-open');
    document.removeEventListener('keydown', onKey);
    imgEl.src = '';
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); step(1); }
    else if (e.key === 'Tab') { trapFocus(e); }
  }

  // Keep Tab within the overlay while it's open.
  function trapFocus(e) {
    var f = [].filter.call(
      box.querySelectorAll('button:not([hidden]), a[href]:not([hidden])'),
      function (n) { return n.offsetParent !== null; }
    );
    if (!f.length) return;
    var first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }

  function cssEscape(id) {
    return (window.CSS && CSS.escape) ? CSS.escape(id) : id.replace(/[^\w-]/g, '\\$&');
  }

  // Scroll to + flash a Sources-list row by id, resolved WITHIN `root` (the
  // page or an open side panel), never via the URL hash — duplicate #src-N ids
  // exist whenever a panel is open, and native anchor nav would hit the wrong
  // one. The Sources section can start collapsed; open every ancestor <details>
  // first so the row is visible.
  function jumpToRow(id, root) {
    var row = (root || document).querySelector('#' + cssEscape(id));
    if (!row) return;
    var d = row.parentElement ? row.parentElement.closest('details') : null;
    while (d) { d.open = true; d = d.parentElement ? d.parentElement.closest('details') : null; }
    row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    row.classList.remove('src-flash');
    void row.offsetWidth;   // reflow so the animation restarts on repeat clicks
    row.classList.add('src-flash');
  }

  document.addEventListener('click', function (e) {
    // Open the viewer from any image trigger.
    var trigger = e.target.closest('[data-lb]');
    if (trigger) {
      e.preventDefault();
      originScope = trigger.closest('[data-lb-gallery]');
      var gallery = collectGallery(trigger);
      var me = itemFromTrigger(trigger);
      var start = 0;
      for (var i = 0; i < gallery.length; i++) {
        if (gallery[i].full === me.full) { start = i; break; }
      }
      open(gallery, start);
      return;
    }

    // Caption reference: scoped scroll to the page's (or panel's) source row.
    var ref = e.target.closest('.media-ref');
    if (ref) {
      var id = (ref.getAttribute('href') || '').replace(/^#/, '');
      if (!id) return;
      e.preventDefault();
      jumpToRow(id, ref.closest('.panel-scroll') || document);
    }
  });
})();
