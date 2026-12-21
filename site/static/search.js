// Full-text (body) search — the Names / Full text switch on every search box.
//
// In Names mode the input keeps its existing page behavior (tree dimming, list
// filtering — whatever the page already wired). In Full text mode this module takes
// over: it lazily fetches /search-index.json once, matches the query against page
// titles + body text client-side, and shows a results dropdown of matching pages
// (person / source / context / hypothesis) with the match highlighted. Because the
// site ships as a static export, there is no server search — the index is a small
// precomputed JSON file, searched here in the browser.
//
// Usage (once per page that owns a search input):
//   initFullTextSearch({ input: '#tree-search', onNameMode: () => refreshTreeFilter() });
// `onNameMode` is called when switching back to Names so the page re-applies its own
// filter; if omitted, an `input` event is dispatched on the box so existing listeners re-run.

(function () {
  let _index = null;        // parsed /search-index.json, fetched once
  let _indexPromise = null; // in-flight fetch, so concurrent boxes share one request

  const TYPE_LABELS = { person: 'Person', source: 'Source', context: 'Context', hypothesis: 'Open question' };
  const TYPE_RANK = { person: 0, source: 1, context: 2, hypothesis: 3 };
  const MAX_RESULTS = 30;

  function fetchIndex() {
    if (_index) return Promise.resolve(_index);
    if (!_indexPromise) {
      _indexPromise = fetch('/search-index.json')
        .then(r => r.json())
        .then(data => { _index = Array.isArray(data) ? data : []; return _index; })
        .catch(() => { _index = []; return _index; });
    }
    return _indexPromise;
  }

  function escapeHtml(s) {
    return s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }

  function escapeRe(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  // Rank: title matches above body-only, then more matched terms, then type priority.
  function score(rec, terms, hay) {
    const title = (rec.title || '').toLowerCase();
    let s = 0;
    terms.forEach(t => {
      if (title.includes(t)) s += 10;
      else if (hay.includes(t)) s += 1;
    });
    return s - (TYPE_RANK[rec.type] || 9) * 0.01;
  }

  // A ~160-char window around the first matched term in the body, with every term
  // <mark>-highlighted. HTML-escaped first — body text is family prose, never markup.
  function snippet(text, terms) {
    if (!text) return '';
    const lower = text.toLowerCase();
    let at = -1;
    for (const t of terms) {
      const i = lower.indexOf(t);
      if (i !== -1 && (at === -1 || i < at)) at = i;
    }
    if (at === -1) at = 0;
    const start = Math.max(0, at - 40);
    let frag = text.slice(start, start + 200);
    if (start > 0) frag = '…' + frag;
    if (start + 200 < text.length) frag = frag + '…';
    let html = escapeHtml(frag);
    terms.forEach(t => {
      html = html.replace(new RegExp('(' + escapeRe(escapeHtml(t)) + ')', 'gi'), '<mark>$1</mark>');
    });
    return html;
  }

  function search(query, types) {
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) return [];
    const hits = [];
    // Under the focal lens, person results narrow to the ancestor set (their
    // slug is the /person/ URL's last segment); source/context/hypothesis
    // records stay reachable — the index has no per-record person attribution.
    const focal = window.FocalFilter && FocalFilter.active ? window.FocalFilter : null;
    for (const rec of _index) {
      // A page-scoped box (opts.types) surfaces only its own record types —
      // the /context search searches context notes, not the whole site.
      if (types && types.indexOf(rec.type) === -1) continue;
      if (focal && rec.type === 'person' && !focal.pass(rec.url.split('/').pop())) continue;
      const hay = ((rec.title || '') + ' ' + (rec.text || '')).toLowerCase();
      if (terms.every(t => hay.includes(t))) {
        hits.push({ rec: rec, s: score(rec, terms, hay) });
      }
    }
    hits.sort((a, b) => b.s - a.s || (a.rec.title || '').length - (b.rec.title || '').length);
    return hits.slice(0, MAX_RESULTS).map(h => h.rec);
  }

  function renderResults(box, query, results) {
    if (!query) { box.innerHTML = ''; box.classList.remove('open'); return; }
    if (!results.length) {
      box.innerHTML = '<div class="search-empty">No matches for “' + escapeHtml(query) + '”.</div>';
      box.classList.add('open');
      return;
    }
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    box.innerHTML = results.map(rec => {
      const meta = [rec.dates, rec.region].filter(Boolean).map(escapeHtml).join(' · ');
      return '<a class="search-result" href="' + escapeHtml(rec.url) + '">'
        + '<span class="search-result-head">'
        + '<span class="search-type-badge search-type-badge--' + rec.type + '">'
        + (TYPE_LABELS[rec.type] || rec.type) + '</span>'
        + '<span class="search-result-title">' + escapeHtml(rec.title || '') + '</span>'
        + (meta ? '<span class="search-result-meta">' + meta + '</span>' : '')
        + '</span>'
        + '<span class="search-result-snippet">' + snippet(rec.text, terms) + '</span>'
        + '</a>';
    }).join('');
    // Freshly injected links are bare; stamp the active ?branches=/?focal=
    // onto them so clicking a result keeps the filters.
    if (typeof propagateBranchLinks === 'function') propagateBranchLinks(box);
    box.classList.add('open');
  }

  function initFullTextSearch(opts) {
    const input = typeof opts.input === 'string' ? document.querySelector(opts.input) : opts.input;
    if (!input || input.dataset.ftsBound) return;
    input.dataset.ftsBound = '1';
    input.dataset.mode = 'names';
    // The names-mode placeholder is whatever the page set ("Search by name…" etc.);
    // full-text mode swaps in its own and restores this on the way back.
    const namesPlaceholder = input.getAttribute('placeholder') || 'Search…';
    // A type-scoped box (opts.types) shouldn't claim to search "all" of the site.
    const fullTextPlaceholder = opts.types ? 'Search full text…' : 'Search all text…';

    // Build one bordered unit: [ Names ▾ │ 🔍  <input> ]. A wrapper holds
    // the combo (toggle + icon + input) and the results dropdown; the wrapper takes
    // the flex sizing the input used to have (see .search-field rules in style.css),
    // so the bar reads as a single search widget. The input is MOVED, not recreated,
    // so each page's id and existing listeners survive.
    const wrapper = document.createElement('div');
    wrapper.className = 'search-field';
    input.parentNode.insertBefore(wrapper, input);

    const combo = document.createElement('div');
    combo.className = 'search-combo';
    wrapper.appendChild(combo);

    // What the box searches: a quiet native select at its left edge (a real
    // dropdown on phones, keyboard-friendly everywhere).
    const toggle = document.createElement('select');
    toggle.className = 'search-mode-select';
    toggle.setAttribute('aria-label', 'Search in');
    toggle.title = 'Search names, or the full text of every page';
    toggle.innerHTML =
      '<option value="names">Names</option>'
      + '<option value="fulltext">Full text</option>';
    combo.appendChild(toggle);

    const icon = document.createElement('span');
    icon.className = 'search-combo-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML =
      '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"'
      + ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
      + '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>';
    combo.appendChild(icon);

    combo.appendChild(input);  // move the input into the combo

    const results = document.createElement('div');
    results.className = 'search-results';
    wrapper.appendChild(results);

    const restoreNameMode = () => {
      if (typeof opts.onNameMode === 'function') opts.onNameMode();
      else input.dispatchEvent(new Event('input', { bubbles: true }));
    };

    function setMode(mode) {
      input.dataset.mode = mode;
      toggle.value = mode;
      input.setAttribute('placeholder', mode === 'fulltext' ? fullTextPlaceholder : namesPlaceholder);
      if (mode === 'fulltext') {
        if (typeof opts.onEnterFullText === 'function') opts.onEnterFullText();
        runFullText();
      } else {
        results.innerHTML = '';
        results.classList.remove('open');
        restoreNameMode();
      }
    }

    function runFullText() {
      const q = input.value.trim();
      if (!q) { results.innerHTML = ''; results.classList.remove('open'); return; }
      if (!_index) {
        results.innerHTML = '<div class="search-empty">Searching…</div>';
        results.classList.add('open');
      }
      fetchIndex().then(() => {
        if (input.dataset.mode !== 'fulltext') return;
        renderResults(results, input.value.trim(), search(input.value.trim(), opts.types));
      });
    }

    toggle.addEventListener('change', () => { setMode(toggle.value); input.focus(); });
    input.addEventListener('input', () => { if (input.dataset.mode === 'fulltext') runFullText(); });

    // Close the dropdown on outside click / Escape; reopen on focus if there's a query.
    document.addEventListener('click', e => {
      if (!results.contains(e.target) && e.target !== input && !toggle.contains(e.target)) {
        results.classList.remove('open');
      }
    });
    input.addEventListener('keydown', e => { if (e.key === 'Escape') results.classList.remove('open'); });
    input.addEventListener('focus', () => {
      if (input.dataset.mode === 'fulltext' && input.value.trim() && results.innerHTML) results.classList.add('open');
    });
  }

  window.initFullTextSearch = initFullTextSearch;
})();
