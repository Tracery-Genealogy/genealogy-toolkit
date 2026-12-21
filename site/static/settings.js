// Site-wide display settings (the gear menu in the topbar).
//
// localStorage-backed preferences, mirroring the theme toggle's persistence
// (personal display state, not shareable filter state, so no URL params):
//
//   directOnly     — "Direct ancestors only" (default ON): list pages restrict to
//                    the direct ancestral line. Rows carry data-direct ("1" = on
//                    the line, from vault._direct_line_slugs()); each page's
//                    predicate reads window.siteSettings.directOnly and re-runs
//                    on the 'settings:change' event fired here. Legacy shareable
//                    links: ?collateral=1 still opens the view up, as a one-load
//                    override that is never written back to the URL or saved.
//   showAttributes — attribute badges site-wide (default ON): OFF sets
//                    data-hide-attributes on <html> and CSS hides every
//                    .tag-tags chip (tree, explore rows, person pages, and the
//                    fetched side panel alike). The /attributes page's own row
//                    headings are exempted in CSS.
//   showResearch   — the research markers (default: ON on the local server, OFF
//                    on the published site, from data-research-default on
//                    <html>, but ON there too for someone an extension
//                    marks as a researcher: see markResearcher below): OFF sets
//                    data-hide-research on <html> and CSS hides the confidence
//                    meters, extension markers, parent-link stubs and words and the
//                    marker key, and draws the tree's connectors in one neutral
//                    color. The generation numbers stay either way. Readers see
//                    the family; the researcher's signals are one click away.
//   trackRead      — "Track who I've read" (default ON): people you open are
//                    recorded (static/seen.js) and their links gray out. OFF
//                    records nothing, grays nothing and hides every mark-read
//                    eye (data-no-read-tracking on <html>); the saved list is
//                    kept, so turning it back on picks up where you were.
//   compactTree    — the home tree's one-line rows (default ON; OFF is two lines, with
//                    avatars). ON sets data-tree-compact on <html>; the tree
//                    toolbar's Compact chip flips it.
//
// Loaded synchronously in <head> so the attribute lands before first paint (no
// badge flash) and window.siteSettings exists before any page script runs.
(function () {
  'use strict';

  var KEYS = { directOnly: 'directOnly', showAttributes: 'showAttributes', showResearch: 'showResearch',
               compactTree: 'compactTree', trackRead: 'trackRead' };

  function readBool(key, dflt) {
    try {
      var v = localStorage.getItem(key);
      return v === null ? dflt : v === '1';
    } catch (e) { return dflt; }
  }

  // Whether the visitor researches this tree, as something that knows (a host's
  // extension) said through markResearcher below. Kept for the tab, so the markers
  // are right at first paint on every page after the first.
  var RESEARCHER = 'siteResearcher';
  function knownResearcher() {
    try { return sessionStorage.getItem(RESEARCHER) === '1'; } catch (e) { return false; }
  }

  var state = {
    directOnly: readBool(KEYS.directOnly, true),
    showAttributes: readBool(KEYS.showAttributes, true),
    showResearch: readBool(KEYS.showResearch,
      document.documentElement.dataset.researchDefault !== '0' || knownResearcher()),
    compactTree: readBool(KEYS.compactTree, true),
    trackRead: readBool(KEYS.trackRead, true),
  };
  // One-load override for legacy shared links; not persisted, not re-written.
  try {
    if (new URLSearchParams(location.search).get('collateral') === '1') {
      state.directOnly = false;
    }
  } catch (e) {}

  function applyFlags() {
    document.documentElement.toggleAttribute('data-hide-attributes', !state.showAttributes);
    document.documentElement.toggleAttribute('data-hide-research', !state.showResearch);
    document.documentElement.toggleAttribute('data-tree-compact', state.compactTree);
    document.documentElement.toggleAttribute('data-no-read-tracking', !state.trackRead);
  }
  applyFlags();

  window.siteSettings = {
    get directOnly() { return state.directOnly; },
    get showAttributes() { return state.showAttributes; },
    get showResearch() { return state.showResearch; },
    get compactTree() { return state.compactTree; },
    get trackRead() { return state.trackRead; },
    // For an extension that knows the visitor researches this tree: their default
    // is the research markers on. Only a default: a choice the visitor made in the
    // menu still stands.
    markResearcher: function () {
      try { sessionStorage.setItem(RESEARCHER, '1'); } catch (e) {}
      if (state.showResearch) return;
      try { if (localStorage.getItem(KEYS.showResearch) !== null) return; } catch (e) {}
      state.showResearch = true;
      applyFlags();
      document.querySelectorAll('input[data-setting="showResearch"]').forEach(function (b) { b.checked = true; });
      document.dispatchEvent(new CustomEvent('settings:change', { detail: { key: 'showResearch', value: true } }));
    },
    set: function (key, value) {
      if (!(key in state)) return;
      state[key] = !!value;
      try { localStorage.setItem(KEYS[key], value ? '1' : '0'); } catch (e) {}
      applyFlags();
      document.dispatchEvent(new CustomEvent('settings:change', {
        detail: { key: key, value: !!value },
      }));
    },
  };

  // A setting can have a checkbox in more than one menu (the gear, the tree's
  // View menu): keep every copy in step.
  document.addEventListener('settings:change', function (e) {
    document.querySelectorAll('input[data-setting="' + e.detail.key + '"]').forEach(function (b) {
      b.checked = !!e.detail.value;
    });
  });

  // ── Gear menu wiring (the _settings_menu.html include in the topbar) ────────
  document.addEventListener('DOMContentLoaded', function () {
    var menu = document.getElementById('settings-menu');
    if (!menu) return;
    var btn = menu.querySelector('.settings-btn');
    var panel = menu.querySelector('.settings-panel');
    var boxes = menu.querySelectorAll('input[data-setting]');

    boxes.forEach(function (box) {
      box.checked = !!state[box.dataset.setting];
      box.addEventListener('change', function () {
        window.siteSettings.set(box.dataset.setting, box.checked);
      });
    });

    function togglePanel(force) {
      var show = force !== undefined ? force : panel.classList.contains('hidden');
      panel.classList.toggle('hidden', !show);
      btn.setAttribute('aria-expanded', show ? 'true' : 'false');
    }
    btn.addEventListener('click', function () { togglePanel(); });
    document.addEventListener('click', function (e) {
      if (!menu.contains(e.target)) togglePanel(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') togglePanel(false);
    });
  });
})();
