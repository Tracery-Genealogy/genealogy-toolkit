// Shared person side-panel control.
//
// On desktop, clicking a person link (an <a data-panel>) opens that person's
// details in a docked side panel via fetch('/panel/<slug>') instead of
// navigating; the host page compresses beside it and a draggable handle resizes
// the panel. On mobile (≤860px) the click falls through and the link navigates
// to the full /person/<slug> page.
//
// Used by the home tree (index.html) and the Names/Days/Timeline pages. Each
// page calls initPersonPanel() with its own click container, split wrapper, and
// resize width var. The markup (#person-panel / #panel-content / #resize-handle)
// comes from templates/_person_panel.html.

(function () {
  // Fade the condensed .panel-compact-bar in once the full .panel-header scrolls
  // out of the panel's own scroll region. Called after each fragment injection
  // (the panel content is replaced via innerHTML, so inline <script> won't run).
  window.initPanelHeader = function (container) {
    if (!container || !('IntersectionObserver' in window)) return;
    var bar = container.querySelector('.panel-compact-bar');
    var header = container.querySelector('.panel-header');
    var scroll = container.querySelector('.panel-scroll');
    if (!bar || !header || !scroll) return;
    new IntersectionObserver(function (entries) {
      bar.classList.toggle('is-visible', !entries[0].isIntersecting);
    }, { root: scroll, threshold: 0 }).observe(header);
  };

  // Build the current page URL with ?panel= set (or removed), preserving every
  // other query param (branches/q/tab/group/regions/highlight/…).
  function panelURL(slug) {
    var params = new URLSearchParams(location.search);
    if (slug) params.set('panel', slug);
    else params.delete('panel');
    var qs = params.toString();
    return qs ? '?' + qs : location.pathname;
  }

  // Default row highlight: tag the matching link's row so the open person stands
  // out. Pages may override via opts.onSelect (the home tree does).
  function defaultSelect(clickRoot, slug) {
    document.querySelectorAll('.panel-selected').forEach(function (el) {
      el.classList.remove('panel-selected');
    });
    if (!slug) return;
    var link = clickRoot && clickRoot.querySelector('a[data-panel][href$="/' + slug + '"]');
    var row = link && (link.closest('li, .tree-node, .tree-leaf') || link);
    if (row) row.classList.add('panel-selected');
  }

  window.initPersonPanel = function (opts) {
    opts = opts || {};
    var clickRoot = typeof opts.clickRoot === 'string'
      ? document.querySelector(opts.clickRoot) : opts.clickRoot;
    if (!clickRoot) return;

    var split = typeof opts.split === 'string'
      ? document.querySelector(opts.split) : opts.split;
    var panel = document.getElementById('person-panel');
    var content = document.getElementById('panel-content');
    var handle = document.getElementById('resize-handle');
    if (!panel || !content) return;

    var widthVar = opts.widthVar || '--panel-width';
    var storageKey = opts.storageKey || 'panelColWidth';
    // Which column the width var sizes: 'left' (home: the fixed tree column, so
    // width = pointer − left edge) or 'right' (content pages: the docked panel,
    // so width = right edge − pointer).
    var resizeEdge = opts.resizeEdge || 'right';
    var onSelect = opts.onSelect || function (slug) { defaultSelect(clickRoot, slug); };

    // Open the side panel for a person slug; push a history entry unless restoring.
    function openPanel(slug, push) {
      onSelect(slug);
      if (window.markSeen) markSeen(slug);
      fetch('/panel/' + slug)
        .then(function (r) { return r.ok ? r.text() : Promise.reject(r.status); })
        .then(function (html) {
          // Belt-and-suspenders against a host that answers a missing panel with
          // index.html at 200 (see freeze.py:_write_404) — r.ok can't catch that, and
          // injecting it would drop the entire home page into the panel. Panel
          // fragments never start with a doctype, so a full document is the fallback.
          if (/^\s*<!doctype/i.test(html)) return Promise.reject('fallback');
          content.innerHTML = html;
          if (typeof propagateBranchLinks === 'function') propagateBranchLinks(content);
          if (window.ecScan) window.ecScan(content);   // bind the panel's expand/collapse controls
          if (window.mrScan) window.mrScan(content);    // bind the panel's "mark read" sweep buttons
          if (window.initPanelHeader) window.initPanelHeader(content);  // wire the scroll-away compact bar
          if (window.mediaScan) window.mediaScan(content);    // wire the panel's Media strip/grid toggle + arrows
          if (window.vitalsScan) window.vitalsScan(content);  // wire the panel's vitals more/less clamps
          if (window.applySeen) applySeen();           // mark the clicked link + links inside the panel
        })
        .catch(function () {
          content.innerHTML =
            '<p style="padding:1rem;color:var(--text-muted);font-style:italic">Could not load details.</p>';
        })
        .finally(function () {
          panel.classList.remove('hidden');
          document.body.classList.add('panel-open');
        });
      if (push) history.pushState(null, '', panelURL(slug));
    }

    function closePanel(push) {
      panel.classList.add('hidden');
      document.body.classList.remove('panel-open');
      onSelect(null);
      if (push !== false) history.pushState(null, '', panelURL(null));
    }
    // Expose for callers/templates that wire a close button.
    window.openPanel = openPanel;
    window.closePanel = closePanel;

    clickRoot.addEventListener('click', function (e) {
      var link = e.target.closest('a[data-panel]');
      if (!link || !clickRoot.contains(link)) return;
      if (window.matchMedia('(max-width: 860px)').matches) return; // mobile: navigate to the full page
      e.preventDefault();
      // Pathname only: propagateBranchLinks may have appended ?branches=… to the href.
      openPanel(new URL(link.href).pathname.split('/').pop(), true);
    });

    // Back/Forward: sync the panel to whatever ?panel= the URL now carries.
    window.addEventListener('popstate', function () {
      var slug = new URLSearchParams(location.search).get('panel');
      if (slug) openPanel(slug, false);
      else closePanel(false);
    });

    // Draggable resize handle (drives the host split's width CSS var).
    if (split && handle) {
      var resizing = false;
      var saved = localStorage.getItem(storageKey);
      if (saved) split.style.setProperty(widthVar, saved);

      handle.addEventListener('mousedown', function (e) {
        resizing = true;
        document.body.classList.add('resizing');
        e.preventDefault();
      });
      document.addEventListener('mousemove', function (e) {
        if (!resizing) return;
        var rect = split.getBoundingClientRect();
        var raw = resizeEdge === 'left' ? e.clientX - rect.left : rect.right - e.clientX;
        var w = Math.max(240, Math.min(raw, rect.width * 0.72));
        split.style.setProperty(widthVar, w + 'px');
      });
      document.addEventListener('mouseup', function () {
        if (!resizing) return;
        resizing = false;
        document.body.classList.remove('resizing');
        var w = split.style.getPropertyValue(widthVar);
        if (w) localStorage.setItem(storageKey, w);
      });
    }

    // Restore an open side panel (?panel=Slug) — e.g. after Back from a source page.
    var panelSlug = new URLSearchParams(location.search).get('panel');
    if (panelSlug) openPanel(panelSlug, false);
  };
})();
