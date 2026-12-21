// Site-wide Filter: who's shown, on every page.
//
// One lens over the whole site, opened from the top bar's Filter button
// (templates/_filter_menu.html). Its dimensions:
//   families  — the branch checkboxes, still driven by initBranchFilter (tree-filter.js)
//   sex, gens, tags, regions — the sets kept here
//   focal     — one person and their ancestors (focal-filter.js)
// Each lives in the URL (?branches= ?sex= ?gens= ?tags= ?regions= ?focal=) and
// propagateBranchLinks() copies them onto every in-page link, so the filter stays on
// as you move around and a shared link shows exactly what the sender saw.
//
// The sets are restored from the URL as soon as this file loads (in <head>), so a
// page script can alias them before its first paint:
//   const sex = Lens.sets.sex;        // live Set, mutated in place, never replaced
//   Lens.passes(el)                   // el's data-sex/-gen/-tags/-regions match every active set
// A change re-runs the page's own initBranchFilter onChange (via applyBranchSelection,
// the same rebroadcast the focal filter uses), refreshes every tree-filter instance,
// and fires a document 'lens:change' event. An empty set means "no filter".
(function () {
  'use strict';

  var KINDS = ['sex', 'gens', 'tags', 'regions'];
  // The row dataset key each kind matches (data-gen, not data-gens).
  var ATTR = { sex: 'sex', gens: 'gen', tags: 'tags', regions: 'regions' };
  var NOUN = { gens: 'generations', tags: 'attributes', regions: 'regions' };

  var params = new URLSearchParams(location.search);
  var sets = {};
  KINDS.forEach(function (k) {
    var v = params.get(k);
    // "" is a real value (gens: Unknown), so only a missing param means empty.
    sets[k] = new Set(v === null ? [] : v.split(','));
  });

  var labels = { sex: { M: 'Men', F: 'Women' }, gens: {}, tags: {}, regions: {} };

  // A value's display name, read off its option in the Filter menu (the menu is in
  // the top bar, so it's in the DOM before any page script asks).
  function labelFor(kind, value) {
    if (labels[kind][value] === undefined) {
      var input = Array.from(document.querySelectorAll('#lens-menu input[data-kind="' + kind + '"]'))
        .find(function (b) { return b.value === value; });
      labels[kind][value] = kind === 'gens' ? (value || 'Unknown')
        : (input ? input.parentElement.textContent.trim() : value);
    }
    return labels[kind][value];
  }
  var menu = null, btn = null, panel = null, bar = null;

  function matches(kind, el) {
    var s = sets[kind];
    if (!s.size) return true;
    var raw = el.dataset[ATTR[kind]] || '';
    if (kind === 'sex' || kind === 'gens') return s.has(raw);
    return raw.split('|').some(function (k) { return s.has(k); });
  }

  function syncURL() {
    var p = new URLSearchParams(location.search);
    KINDS.forEach(function (k) {
      if (sets[k].size) p.set(k, Array.from(sets[k]).join(','));
      else p.delete(k);
    });
    var qs = p.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }

  // ── State of every dimension, for the count and the Showing line ──────────
  function familiesOn() {
    return typeof _bf !== 'undefined' && _bf && !branchShowAll();
  }
  function focalOn() { return !!(window.FocalFilter && FocalFilter.active); }

  function activeCount() {
    var n = (familiesOn() ? 1 : 0) + (focalOn() ? 1 : 0);
    KINDS.forEach(function (k) { if (sets[k].size) n++; });
    return n;
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function chip(content, title, onRemove) {
    var c = el('span', 'lens-chip');
    if (typeof content === 'string') c.appendChild(document.createTextNode(content));
    else c.appendChild(content);
    var x = el('button', 'lens-chip-x', '×');
    x.type = 'button';
    x.title = 'Remove ' + title;
    x.setAttribute('aria-label', 'Remove ' + title);
    x.addEventListener('click', onRemove);
    c.appendChild(x);
    return c;
  }

  // One chip per value while a dimension has a few, one summary chip past that.
  function kindChips(k) {
    var vals = Array.from(sets[k]);
    if (!vals.length) return [];
    if (vals.length > 3) {
      return [chip(vals.length + ' ' + NOUN[k], NOUN[k], function () { clear(k); })];
    }
    return vals.map(function (v) {
      var text = labelFor(k, v);
      if (k === 'gens') text = 'Gen ' + text;
      return chip(text, text, function () { toggle(k, v, false); });
    });
  }

  function paintBar() {
    if (!bar) return;
    bar.textContent = '';
    var chips = [];
    if (focalOn()) {
      chips.push(chip('Ancestors of ' + (FocalFilter.name || FocalFilter.slug.replace(/_/g, ' ')),
        'the focus', function () { FocalFilter.clear(); }));
    }
    if (familiesOn()) {
      _bf.allBranches.filter(function (b) { return _bf.selected.has(b); }).forEach(function (b) {
        var label = el('span', 'lens-chip-family');
        var sw = el('span', 'fname-swatch');
        sw.dataset.branch = b;
        label.appendChild(sw);
        label.appendChild(document.createTextNode(b));
        chips.push(chip(label, b, function () {
          _bf.selected.delete(b);
          applyBranchSelection();
        }));
      });
    }
    KINDS.forEach(function (k) { chips = chips.concat(kindChips(k)); });
    bar.hidden = !chips.length;
    if (!chips.length) return;
    bar.appendChild(el('span', 'lens-bar-label', 'Showing'));
    chips.forEach(function (c) { bar.appendChild(c); });
    // Pages about notes, not people (data-lens-scope="families"), apply only Families.
    var familiesOnly = document.querySelector('[data-lens-scope="families"]');
    if (familiesOnly && KINDS.some(function (k) { return sets[k].size; })) {
      bar.appendChild(el('span', 'lens-bar-note', 'Only the family filter applies to this page'));
    }
    var all = el('button', 'lens-bar-clear', 'Clear');
    all.type = 'button';
    all.addEventListener('click', clearAll);
    bar.appendChild(all);
  }

  function paintMenu() {
    if (!menu) return;
    menu.querySelectorAll('input[data-kind]').forEach(function (b) {
      b.checked = sets[b.dataset.kind].has(b.value);
    });
    var n = activeCount();
    var count = btn.querySelector('.lens-count');
    count.textContent = n || '';
    count.hidden = !n;
    btn.classList.toggle('active', n > 0);
    var label = n ? 'Filter, ' + n + ' on' : 'Filter';
    btn.setAttribute('aria-label', label);

    var focal = menu.querySelector('.lens-focal');
    if (focal) {
      focal.hidden = !focalOn();
      var name = focal.querySelector('.lens-focal-name');
      if (name && focalOn()) name.textContent = FocalFilter.name || FocalFilter.slug.replace(/_/g, ' ');
    }
    // Inside the focal lens the families choice is moot (focal clears it).
    var fam = document.getElementById('branch-filter');
    if (fam) fam.hidden = focalOn();
  }

  function paint() { paintMenu(); paintBar(); }

  // Re-filter the page. applyBranchSelection re-runs the page's own onChange and
  // re-propagates links (which now carry these params too); tree instances that
  // the page didn't hook to the branch filter (the person page's) refresh here.
  function changed() {
    syncURL();
    if (typeof applyBranchSelection === 'function' && typeof _bf !== 'undefined' && _bf) {
      applyBranchSelection();
    }
    if (typeof _tfInstances !== 'undefined') {
      _tfInstances.forEach(function (tf) { refreshTreeFilter(tf); });
    }
    paint();
    document.dispatchEvent(new CustomEvent('lens:change'));
  }

  function toggle(kind, value, on) {
    var s = sets[kind];
    if (on === undefined) on = !s.has(value);
    if (on) s.add(value); else s.delete(value);
    changed();
  }

  function clear(kind) {
    if (!sets[kind].size) return;
    sets[kind].clear();
    changed();
  }

  function clearAll() {
    KINDS.forEach(function (k) { sets[k].clear(); });
    if (focalOn()) FocalFilter.clear();
    if (familiesOn()) { _bf.selected = new Set(); applyBranchSelection(); }
    changed();
  }

  function setOpen(open) {
    if (!panel) return;
    panel.classList.toggle('hidden', !open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  // Wire the menu and the Showing line. Called from base.html's foot, after the
  // page scripts (which may already have aliased the sets).
  function init() {
    menu = document.getElementById('lens-menu');
    bar = document.getElementById('lens-bar');
    if (menu) {
      btn = menu.querySelector('.lens-btn');
      panel = menu.querySelector('.lens-panel');
      menu.querySelectorAll('input[data-kind]').forEach(function (b) {
        var k = b.dataset.kind;
        b.addEventListener('change', function () { toggle(k, b.value, b.checked); });
      });
      btn.addEventListener('click', function () { setOpen(panel.classList.contains('hidden')); });
      document.addEventListener('click', function (e) { if (!menu.contains(e.target)) setOpen(false); });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });
      var focalClear = menu.querySelector('.lens-focal-clear');
      if (focalClear) focalClear.addEventListener('click', function () { FocalFilter.clear(); });
      var clearBtn = menu.querySelector('.lens-clear-all');
      if (clearBtn) clearBtn.addEventListener('click', clearAll);
      // The address already carries the whole filter, so the link is just this page's.
      var copyBtn = menu.querySelector('.lens-copy');
      if (copyBtn) copyBtn.addEventListener('click', function () {
        var p = new URLSearchParams(location.search);
        p.delete('panel');
        var qs = p.toString();
        var link = location.origin + location.pathname + (qs ? '?' + qs : '');
        var done = function () {
          copyBtn.textContent = 'Copied';
          setTimeout(function () { copyBtn.textContent = 'Copy link to this view'; }, 1600);
        };
        if (navigator.clipboard) navigator.clipboard.writeText(link).then(done, function () { prompt('Copy this link', link); });
        else prompt('Copy this link', link);
      });
    }
    paint();
  }

  // A one-line notice right after `anchor` when the Filter empties or trims what a
  // page is about ("No male names while you're filtered to Women · Show everyone").
  // Pass a null message to remove it.
  function notice(anchor, message, actionLabel, action) {
    if (!anchor) return;
    var next = anchor.nextElementSibling;
    var box = next && next.classList.contains('lens-notice') ? next : null;
    if (!message) { if (box) box.remove(); return; }
    if (!box) {
      box = el('div', 'lens-notice');
      anchor.insertAdjacentElement('afterend', box);
    }
    box.textContent = '';
    box.appendChild(el('span', null, message));
    if (actionLabel) {
      var b = el('button', 'lens-notice-action', actionLabel);
      b.type = 'button';
      b.addEventListener('click', action);
      box.appendChild(b);
    }
  }

  // A small funnel button at the end of a row's <summary> that filters the whole
  // site to this row's value (an attribute, a region) or takes it back off.
  function rowButton(row, kind, value) {
    var summary = row.querySelector(':scope > summary');
    if (!summary) return;
    var b = row._lensBtn;
    if (!b) {
      b = el('button', 'lens-row-btn');
      b.type = 'button';
      b.innerHTML = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 5h18l-7 8.5V19l-4-2v-3.5z"/></svg>';
      b.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        toggle(kind, value);
      });
      summary.appendChild(b);
      row._lensBtn = b;
    }
    var on = sets[kind].has(value);
    var name = labelFor(kind, value);
    var t = on ? 'Take ' + name + ' off the site filter' : 'Filter the whole site to ' + name;
    b.classList.toggle('active', on);
    b.title = t;
    b.setAttribute('aria-label', t);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  }

  window.Lens = {
    notice: notice,
    rowButton: rowButton,
    KINDS: KINDS,
    ATTR: ATTR,
    sets: sets,
    labelFor: labelFor,
    matches: matches,
    passes: function (el) { return KINDS.every(function (k) { return matches(k, el); }); },
    passesExcept: function (el, skip) {
      return KINDS.every(function (k) { return k === skip || matches(k, el); });
    },
    active: function (k) { return k ? sets[k].size > 0 : activeCount() > 0; },
    toggle: toggle,
    clear: clear,
    clearAll: clearAll,
    paint: paint,
    init: init,
    // Query params to carry on links (tree-filter.js propagateBranchLinks).
    linkParams: function () {
      var out = {};
      KINDS.forEach(function (k) { out[k] = sets[k].size ? Array.from(sets[k]).join(',') : null; });
      return out;
    },
  };
})();
