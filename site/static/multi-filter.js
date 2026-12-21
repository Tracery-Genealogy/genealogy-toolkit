// Shared multi-select filter dropdown.
//
// One instance per dropdown (a .region-filter element rendered by the
// _filter_dropdown.html macro — Region, Attributes, Generations, …). Owns the
// mechanics every consumer used to duplicate: open/close + aria-expanded,
// outside-click and Escape close, option checkboxes, tri-state group headers,
// the count badge on the trigger, and URL round-tripping of the selection under
// this instance's param. Consumers pass an onChange(selectedSet) and do their
// own row filtering; an empty selection always means "no filter".
//
//   const ms = initMultiSelect(el, { param: 'regions', onChange: apply });
//   ms.selected            // live Set of checked values
//   ms.restoreFromURL()    // check boxes from ?param= (no onChange, no write)
//   ms.clear()             // uncheck everything (no onChange, no write)
//
// URL writes use replaceState and preserve every other query param, so multiple
// instances (plus ?branches=, ?q=, ?panel=, tabs…) coexist. Pass syncURL: false
// (or no param) to leave the URL alone entirely — the tree engine does its own
// debounced write batched with its search box.
window.initMultiSelect = function (el, opts) {
  opts = opts || {};
  const btn = el.querySelector('.region-filter-btn');
  const panel = el.querySelector('.region-filter-panel');
  const boxes = Array.from(el.querySelectorAll('.region-filter-option input[type="checkbox"]'));
  if (!btn || !panel) return null;
  const param = opts.param || el.dataset.param || null;
  const writeURL = opts.syncURL !== false && !!param;
  const selected = new Set();

  function togglePanel(force) {
    const show = force !== undefined ? force : panel.classList.contains('hidden');
    panel.classList.toggle('hidden', !show);
    btn.setAttribute('aria-expanded', show ? 'true' : 'false');
  }

  function updateButton() {
    const n = selected.size;
    btn.classList.toggle('active', n > 0);
    const count = btn.querySelector('.region-filter-count');
    if (count) count.textContent = n ? ' · ' + n : '';
    // Keep each group header's tri-state checkbox in step with its options.
    el.querySelectorAll('.region-filter-group').forEach(g => {
      const toggle = g.querySelector('.region-filter-group-toggle');
      if (!toggle) return;
      const gb = Array.from(g.querySelectorAll('.region-filter-option input[type="checkbox"]'));
      const checked = gb.filter(b => b.checked).length;
      toggle.checked = gb.length > 0 && checked === gb.length;
      toggle.indeterminate = checked > 0 && checked < gb.length;
    });
  }

  function syncURL() {
    if (!writeURL) return;
    const params = new URLSearchParams(location.search);
    if (selected.size) params.set(param, [...selected].join(','));
    else params.delete(param);
    const qs = params.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }

  function emit() {
    updateButton();
    syncURL();
    if (opts.onChange) opts.onChange(selected);
  }

  btn.addEventListener('click', () => togglePanel());
  boxes.forEach(b => b.addEventListener('change', () => {
    if (b.checked) selected.add(b.value);
    else selected.delete(b.value);
    emit();
  }));
  // Tri-state group checkbox in each header: checked = whole group selected,
  // dash (indeterminate) = partial. Clicking a partial or empty group selects
  // all of it; clicking a full group clears it (native checkbox behavior).
  el.querySelectorAll('.region-filter-group').forEach(g => {
    const toggle = g.querySelector('.region-filter-group-toggle');
    const gb = Array.from(g.querySelectorAll('.region-filter-option input[type="checkbox"]'));
    if (!toggle || !gb.length) return;
    toggle.addEventListener('change', () => {
      gb.forEach(b => {
        b.checked = toggle.checked;
        if (toggle.checked) selected.add(b.value);
        else selected.delete(b.value);
      });
      emit();
    });
  });
  document.addEventListener('click', e => {
    if (!el.contains(e.target)) togglePanel(false);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') togglePanel(false);
  });

  return {
    el,
    selected,
    param,
    togglePanel,
    updateButton,
    syncURL,
    // Check the given values' boxes (silently: no onChange, no URL write) — for
    // restoring saved state before the consumer's own first paint.
    restore(values) {
      const set = values instanceof Set ? values : new Set(values);
      boxes.forEach(b => {
        if (set.has(b.value)) { b.checked = true; selected.add(b.value); }
      });
      updateButton();
    },
    restoreFromURL() {
      if (!param) return false;
      const v = new URLSearchParams(location.search).get(param);
      if (v) this.restore(new Set(v.split(',')));
      return selected.size > 0;
    },
    clear() {
      selected.clear();
      boxes.forEach(b => { b.checked = false; });
      updateButton();
    },
  };
};

// The old inline "Direct ancestors only" toggle (initLineToggle) is gone: the
// setting now lives in the topbar gear menu (static/settings.js). Consumers read
// window.siteSettings.directOnly in their predicates and re-filter on the
// document-level 'settings:change' event.
