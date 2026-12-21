// Media section: strip⇄grid toggle + prev/next stepper for each .media-section.
//
// mediaScan(root) wires every unwired .media-section under `root` (idempotent via
// a data-flag), so it works for the server-rendered page on load AND for the
// side panel fetched later (person.html calls window.mediaScan on the panel
// fragment, mirroring ecScan/mrScan). The strip⇄grid choice is a personal
// display preference, so it persists in localStorage (like the theme toggle),
// not the URL.
(function () {
  'use strict';

  var VIEW_KEY = 'mediaView';   // 'strip' (default) | 'grid'

  function savedView() {
    try { return localStorage.getItem(VIEW_KEY) === 'grid' ? 'grid' : 'strip'; }
    catch (e) { return 'strip'; }
  }
  function saveView(v) {
    try { localStorage.setItem(VIEW_KEY, v); } catch (e) {}
  }

  // One card's advance distance: card width + the flex gap.
  function stepDistance(gallery) {
    var card = gallery.querySelector('.media-card');
    if (!card) return gallery.clientWidth * 0.8;
    var gap = parseFloat(getComputedStyle(gallery).columnGap) || 0;
    return card.getBoundingClientRect().width + gap;
  }

  function wire(section) {
    if (section.dataset.mediaWired) return;
    section.dataset.mediaWired = '1';

    var gallery = section.querySelector('[data-media-gallery]');
    if (!gallery) return;
    var prev = section.querySelector('.media-prev');
    var next = section.querySelector('.media-next');
    var viewBtns = [].slice.call(section.querySelectorAll('.media-view-btn'));

    // Enable/disable the arrows at the scroll extremes (and whenever there's no
    // overflow to scroll at all).
    function syncArrows() {
      if (!prev || !next) return;
      var max = gallery.scrollWidth - gallery.clientWidth - 1;
      var atStart = gallery.scrollLeft <= 0;
      var atEnd = gallery.scrollLeft >= max;
      var noOverflow = max <= 0;
      prev.disabled = atStart || noOverflow;
      next.disabled = atEnd || noOverflow;
    }

    function setView(v) {
      var grid = v === 'grid';
      section.classList.toggle('media-section--grid', grid);
      gallery.classList.toggle('media-strip--grid', grid);
      viewBtns.forEach(function (b) {
        b.classList.toggle('active', (b.dataset.mview === 'grid') === grid);
      });
      saveView(v);
      if (!grid) syncArrows();
    }

    // The controls sit inside the section's <summary>, so every handler stops
    // the click from bubbling to the summary (which would toggle the section).
    viewBtns.forEach(function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        setView(b.dataset.mview);
      });
    });
    if (prev) prev.addEventListener('click', function (e) {
      e.preventDefault(); e.stopPropagation();
      gallery.scrollBy({ left: -stepDistance(gallery), behavior: 'smooth' });
    });
    if (next) next.addEventListener('click', function (e) {
      e.preventDefault(); e.stopPropagation();
      gallery.scrollBy({ left: stepDistance(gallery), behavior: 'smooth' });
    });
    gallery.addEventListener('scroll', syncArrows, { passive: true });
    window.addEventListener('resize', syncArrows);
    // The side panel wires its strip before it is laid out, and lazy images
    // widen their cards as they load, so recheck on any size change or load.
    gallery.addEventListener('load', syncArrows, true);
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(syncArrows);
      ro.observe(gallery);
      [].forEach.call(gallery.children, function (c) { ro.observe(c); });
    }

    setView(savedView());
  }

  function scan(root) {
    (root || document).querySelectorAll('.media-section').forEach(wire);
  }
  window.mediaScan = scan;

  // A citation superscript or a media card links to a #src-N / #att-… row inside
  // the Sources section, which starts collapsed. Native fragment navigation
  // won't reveal a target inside a closed <details>, so open every collapsed
  // ancestor, scroll to the row (scroll-margin-top keeps it clear of the sticky
  // bars, in the window and the panel's scroll container alike), and fire its
  // arrival flash. The jump is instant, not smooth: Chrome's smooth
  // scrollIntoView silently no-ops for targets inside the panel's nested
  // scroll container, and the flash is the arrival cue regardless.
  function revealRow(el) {
    var d = el.parentElement ? el.parentElement.closest('details') : null;
    while (d) {
      d.open = true;
      d = d.parentElement ? d.parentElement.closest('details') : null;
    }
    // Inside the side panel, scroll ONLY the panel's scroller — scrollIntoView
    // would also align every outer ancestor, visibly shifting the main page
    // behind the panel. Elsewhere the window is the scroller.
    var scroller = el.closest('.panel-scroll');
    if (scroller) {
      var sm = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
      scroller.scrollTop += el.getBoundingClientRect().top
        - scroller.getBoundingClientRect().top - sm;
    } else {
      el.scrollIntoView(true);
    }
    if (el.classList.contains('source-ref')) {
      el.classList.remove('src-flash');
      void el.offsetWidth;            // reflow so the animation restarts
      el.classList.add('src-flash');
    }
  }

  // Citation jumps are handled here, not by native anchors, because #src-N ids
  // are NOT unique: a person page with a second person open in the side panel
  // has two Sources lists. Resolve the id inside the same panel as the clicked
  // link (falling back to the whole document on a plain page) so a panel
  // citation jumps within the panel, and preventDefault so the browser's own
  // first-match jump never fires.
  document.addEventListener('click', function (e) {
    var link = e.target.closest('a[href^="#src-"], a[href^="#att-"]');
    if (!link) return;
    var id = decodeURIComponent(link.getAttribute('href').slice(1));
    var scope = link.closest('#person-panel-content, #panel-content') || document;
    var row = scope.querySelector('#' + (window.CSS && CSS.escape ? CSS.escape(id) : id));
    if (!row) return;                 // unknown target: let the browser try
    e.preventDefault();
    revealRow(row);
  });

  // Deep links (#src-N in the URL on load, or manual hash edits) still resolve
  // document-wide.
  function revealTarget() {
    var raw = location.hash.slice(1);
    if (!raw) return;
    var el;
    try { el = document.getElementById(decodeURIComponent(raw)); }
    catch (err) { el = document.getElementById(raw); }
    if (el) revealRow(el);
  }
  window.addEventListener('hashchange', revealTarget);

  function init() { scan(document); revealTarget(); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
