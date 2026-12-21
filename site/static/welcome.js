// A first visit's welcome on the home page (#home-welcome, built with the page):
// shown until the visitor hides it, which this browser remembers. An extension
// that manages it itself (with its own news, say) sets window.siteWelcomeManaged.
(function () {
  var HIDDEN = 'welcomeHidden';
  function start() {
    if (window.siteWelcomeManaged) return;
    var w = document.getElementById('home-welcome');
    if (!w) return;
    try { if (localStorage.getItem(HIDDEN)) return; } catch (e) {}
    w.hidden = false;
    w.querySelector('.wl-close').addEventListener('click', function () {
      try { localStorage.setItem(HIDDEN, '1'); } catch (e) {}
      w.hidden = true;
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
