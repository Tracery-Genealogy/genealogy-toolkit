// Lifespans page (/lifespans). Age at death is baked onto each person row as
// data-age; everything else is recomputed client-side so the histogram, the
// era bars, the by-sex split, and the averages all stay live under the shared
// filters (branch / region / attributes / generations / sex / search) and
// survive the static export. Three views share two DOM containers: the ten-year
// bands (Distribution and By sex, distinguished by the page's life-mode-* class)
// and the birth-half-century rows (By era). A Min-age floor drops the youngest
// deaths and re-averages. Pattern mirrors attributes.js / timeline.js.
(function () {
  const page = document.querySelector('.lifespans-page');
  if (!page || typeof initBranchFilter !== 'function') return;

  const allBranches = JSON.parse(page.dataset.branches || '[]');
  const summary = document.getElementById('life-summary');
  const bandsView = document.getElementById('life-bands');
  const eraView = document.getElementById('life-era');
  const legend = document.getElementById('life-sexlegend');

  // The site-wide Filter (lens.js): live Sets; a change re-runs render via
  // the branch filter's onChange.
  const { regions, gens, tags, sex } = Lens.sets;
  let query = '';
  let minAge = 0;
  let view = 'dist';          // 'dist' | 'era' | 'sex'
  let branchSel = new Set();

  // ── Filter wiring (search, settings) ───────────────────────────────────────
  const search = document.getElementById('life-search');
  if (search) search.addEventListener('input', () => {
    query = search.value.trim().toLowerCase();
    render(branchSel);
  });
  document.addEventListener('settings:change', () => render(branchSel));

  restoreFromURL();
  initViewToggle();
  initMinAge();

  // ── Shared predicate (every filter except the age floor) ───────────────────
  function rowPasses(li) {
    const showAll = branchSel.size === 0 || branchSel.size === allBranches.length;
    const directOnly = !!window.siteSettings && siteSettings.directOnly;
    const applySex = view !== 'sex';   // the By-sex view splits by sex itself
    const branchOK = showAll || branchSel.has(li.dataset.branch);
    const regionOK = !regions.size || (li.dataset.regions || '').split('|').some(k => regions.has(k));
    const tagOK = !tags.size || (li.dataset.tags || '').split('|').some(k => tags.has(k));
    const genOK = !gens.size || gens.has(li.dataset.gen || '');
    const sexOK = !applySex || !sex.size || sex.has(li.dataset.sex || '');
    const lineOK = !directOnly || li.dataset.direct === '1';
    const nameOK = !query || (li.dataset.name || '').includes(query);
    const focalOK = !window.FocalFilter || FocalFilter.pass(li.dataset.slug);
    return branchOK && regionOK && tagOK && genOK && sexOK && lineOK && nameOK && focalOK;
  }

  const median = a => {
    if (!a.length) return null;
    const s = [...a].sort((x, y) => x - y), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  };
  const mean = a => (a.length ? Math.round(a.reduce((x, y) => x + y, 0) / a.length) : null);
  const fmt = n => (n === null ? '–' : (Number.isInteger(n) ? n : n.toFixed(1)));

  // ── The single visibility + recompute pass ─────────────────────────────────
  function render(set) {
    branchSel = set;
    const ages = [], agesM = [], agesF = [];
    let longest = null;

    // Age bands (shared by Distribution and By sex).
    const bandRows = [...bandsView.querySelectorAll('.life-row:not(.life-unknown-row)')];
    const vis = [];
    bandRows.forEach(row => {
      let total = 0, mN = 0, fN = 0;
      row.querySelectorAll('.life-person').forEach(li => {
        const age = +li.dataset.age;
        const ok = rowPasses(li) && age >= minAge;
        li.classList.toggle('hidden', !ok);
        if (!ok) return;
        total++; ages.push(age);
        if (li.dataset.sex === 'M') { mN++; agesM.push(age); }
        else if (li.dataset.sex === 'F') { fN++; agesF.push(age); }
        if (!longest || age > longest.age)
          longest = { age, name: li.dataset.name, url: li.querySelector('a').getAttribute('href') };
      });
      const n = row.querySelector('.life-n');
      if (n) n.textContent = total;
      row.classList.toggle('hidden', total === 0);
      vis.push({ row, total, mN, fN });
    });
    const maxBand = Math.max(1, ...vis.map(b => b.total));
    vis.forEach(b => {
      const fill = b.row.querySelector('.life-bar-fill');
      if (fill) fill.style.width = (100 * b.total / maxBand) + '%';
      const segM = b.row.querySelector('.life-seg[data-sex="M"]');
      const segF = b.row.querySelector('.life-seg[data-sex="F"]');
      if (segM) segM.style.width = (100 * b.mN / maxBand) + '%';
      if (segF) segF.style.width = (100 * b.fN / maxBand) + '%';
    });

    // Age-unknown bucket: every filter EXCEPT the age floor (it has no age).
    const unknownRow = bandsView.querySelector('.life-unknown-row');
    let unknownN = 0;
    if (unknownRow) {
      unknownRow.querySelectorAll('.life-person').forEach(li => {
        const ok = rowPasses(li);
        li.classList.toggle('hidden', !ok);
        if (ok) unknownN++;
      });
      const n = unknownRow.querySelector('.life-n');
      if (n) n.textContent = unknownN;
      unknownRow.classList.toggle('hidden', unknownN === 0);
    }

    // By era: recompute each half-century's average from its visible people.
    let eraCount = 0;
    eraView.querySelectorAll('.life-row').forEach(row => {
      const a = [];
      row.querySelectorAll('.life-person').forEach(li => {
        const age = +li.dataset.age;
        const ok = rowPasses(li) && age >= minAge;
        li.classList.toggle('hidden', !ok);
        if (ok) a.push(age);
      });
      const has = a.length > 0;
      row.classList.toggle('hidden', !has);
      if (!has) return;
      eraCount++;
      const avg = mean(a);
      const fill = row.querySelector('.life-bar-fill');
      if (fill) fill.style.width = avg + '%';
      const av = row.querySelector('.life-avg'); if (av) av.textContent = avg;
      const md = row.querySelector('.life-med'); if (md) md.textContent = fmt(median(a));
      const n = row.querySelector('.life-n'); if (n) n.textContent = a.length;
    });

    updateSummary({ ages, agesM, agesF, longest, unknownN, eraCount });
    if (window.ecRefreshAll) window.ecRefreshAll();
  }

  function personLink(name, url) {
    const a = document.createElement('a');
    a.setAttribute('href', url);
    a.setAttribute('data-panel', '');
    a.textContent = name;
    return a;
  }

  function updateSummary(r) {
    if (!summary) return;
    // By sex compares the two; the Filter set to one sex leaves nothing to compare.
    Lens.notice(summary, view === 'sex' && sex.size === 1
      ? 'By sex compares men and women; the filter shows only ' + (sex.has('F') ? 'women' : 'men') + '.'
      : null, 'Show both', () => Lens.clear('sex'));
    const count = r.ages.length;
    const plural = n => (n === 1 ? '' : 's');
    if (view === 'sex') {
      summary.textContent =
        `Men: median ${fmt(median(r.agesM))} (${r.agesM.length}) · ` +
        `Women: median ${fmt(median(r.agesF))} (${r.agesF.length}) · ` +
        `${count} lifespan${plural(count)}`;
      return;
    }
    const parts = [document.createTextNode(
      `${count} lifespan${plural(count)} · median ${fmt(median(r.ages))} · mean ${fmt(mean(r.ages))}`)];
    if (view === 'era') {
      parts.push(document.createTextNode(` across ${r.eraCount} era${plural(r.eraCount)}`));
    } else if (r.longest) {
      parts.push(document.createTextNode(' · longest '));
      parts.push(personLink(r.longest.name, r.longest.url));
      parts.push(document.createTextNode(` at ${r.longest.age}`));
    }
    parts.push(document.createTextNode(` · ${r.unknownN} not yet ageable`));
    summary.replaceChildren(...parts);
  }

  // ── View toggle (Distribution / By era / By sex) ───────────────────────────
  function initViewToggle() {
    const btns = [...page.querySelectorAll('.life-view-btn')];
    const apply = () => {
      btns.forEach(b => {
        const on = b.dataset.view === view;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      bandsView.hidden = view === 'era';
      eraView.hidden = view !== 'era';
      page.classList.toggle('life-mode-dist', view === 'dist');
      page.classList.toggle('life-mode-sex', view === 'sex');
      if (legend) legend.hidden = view !== 'sex';
      syncURL();
    };
    btns.forEach(b => b.addEventListener('click', () => { view = b.dataset.view; apply(); render(branchSel); }));
    apply();
  }

  // ── Min-age floor dropdown ─────────────────────────────────────────────────
  function initMinAge() {
    const wrap = document.getElementById('life-minage');
    if (!wrap) return;
    const btn = wrap.querySelector('.cal-typefilter-btn');
    const panel = wrap.querySelector('.cal-typefilter-panel');
    const opts = [...wrap.querySelectorAll('.cal-type-opt')];
    const label = wrap.querySelector('.cal-typefilter-label');
    const paint = () => opts.forEach(o => {
      const on = +o.dataset.min === minAge;
      o.classList.toggle('active', on);
      o.setAttribute('aria-checked', on ? 'true' : 'false');
      if (on) label.textContent = minAge ? `Min age: ${minAge}` : 'Min age: all';
    });
    btn.classList.toggle('active', minAge > 0);
    paint();
    btn.addEventListener('click', () => {
      const show = panel.classList.contains('hidden');
      panel.classList.toggle('hidden', !show);
      btn.setAttribute('aria-expanded', show ? 'true' : 'false');
    });
    opts.forEach(o => o.addEventListener('click', () => {
      minAge = +o.dataset.min;
      paint();
      btn.classList.toggle('active', minAge > 0);
      panel.classList.add('hidden');
      btn.setAttribute('aria-expanded', 'false');
      syncURL();
      render(branchSel);
    }));
    document.addEventListener('click', e => {
      if (!wrap.contains(e.target)) { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') { panel.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); }
    });
  }

  // ── URL round-trip for view + min age (shareable links) ────────────────────
  function restoreFromURL() {
    const p = new URLSearchParams(location.search);
    const v = p.get('lifeview');
    if (v === 'dist' || v === 'era' || v === 'sex') view = v;
    const m = parseInt(p.get('minage') || '', 10);
    if (!isNaN(m) && m > 0) minAge = m;
  }
  function syncURL() {
    const p = new URLSearchParams(location.search);
    if (view !== 'dist') p.set('lifeview', view); else p.delete('lifeview');
    if (minAge > 0) p.set('minage', String(minAge)); else p.delete('minage');
    const qs = p.toString();
    history.replaceState(null, '', qs ? '?' + qs : location.pathname);
  }

  // Fires synchronously on init (first paint) and on every branch-filter change.
  initBranchFilter({ onChange: render });
})();
