// Vitals "more"/"less" clamp toggles.
//
// A paragraph-length vital value renders as clampable prose plus an
// always-visible tail (the citation superscripts + a toggle), so the numbers
// show whether the prose is collapsed or expanded. vitalsScan(root) wires every
// unwired clampable cell under `root` — for the server-rendered page on load AND
// for the side panel fetched later (person.html calls window.vitalsScan on the
// panel fragment, mirroring ecScan/mediaScan). The "more" button hides itself
// when the value isn't actually overflowing at the current width (re-checked on
// resize), so a value that already fits shows no dangling toggle.
(function () {
  'use strict';

  function wire(val) {
    if (val.dataset.vitalWired) return;
    val.dataset.vitalWired = '1';
    var prose = val.querySelector('.vital-prose');
    var btn = val.querySelector('.vital-more');
    if (!prose || !btn) return;

    function sync() {
      // Expanded: always offer the toggle (to collapse again).
      if (val.classList.contains('is-expanded')) { btn.hidden = false; return; }
      // Measure in the clamped state, then decide. When the value fits within
      // the clamp anyway (no truncation) drop the overlay so its citations flow
      // inline right after the text instead of floating at the far right.
      val.classList.remove('vital-fits');
      var overflowing = prose.scrollHeight - prose.clientHeight > 1;
      btn.hidden = !overflowing;
      val.classList.toggle('vital-fits', !overflowing);
    }

    btn.addEventListener('click', function () {
      var expanded = val.classList.toggle('is-expanded');
      btn.textContent = expanded ? 'less' : 'more';
      btn.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    });
    window.addEventListener('resize', sync);
    sync();
  }

  function scan(root) {
    (root || document).querySelectorAll('.vital-value--clampable').forEach(wire);
  }
  window.vitalsScan = scan;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { scan(document); });
  } else {
    scan(document);
  }
})();
