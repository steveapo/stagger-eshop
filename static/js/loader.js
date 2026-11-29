// loader.js: the page loader. JavaScript makes the element, so a
// visitor without JavaScript never sees a loader that cannot go away.
// Its styles are in home.css. It needs iso.js to be loaded first.
(function () {
  'use strict';

  function show() {
    // Seven keycaps in a row that spell the name.
    var caps = '';
    'STAGGER'.split('').forEach(function (letter, n) {
      caps += window.Iso.group('key',
        window.Iso.block(n + 0.06, 0.06, 0, 0.88, 0.88, 0.5, 0.12) + window.Iso.legend(n + 0.5, 0.5, 0.5, letter));
    });

    var box = document.createElement('div');
    box.className = 'loader';
    // role="status" lets a screen reader announce the label once.
    box.setAttribute('role', 'status');
    box.setAttribute('aria-label', 'Loading Stagger');
    box.innerHTML = '<svg class="iso" viewBox="-34 -24 224 150" aria-hidden="true">' + caps + '</svg>';
    // --n is the place of each key in the word. The stylesheet turns it
    // into a delay, so the keys go down one after the other.
    Array.prototype.forEach.call(box.querySelectorAll('.key'), function (key, n) {
      key.style.setProperty('--n', n);
    });
    document.body.appendChild(box);

    var started = Date.now();
    var closed = false;
    function close() {
      if (closed) { return; }
      closed = true;
      // Stay for at least 1.4 seconds, so the word is typed once.
      var wait = Math.max(0, 1400 - (Date.now() - started));
      setTimeout(function () {
        box.classList.add('done');
        // Remove it after the slide, so it cannot cover the page.
        setTimeout(function () { box.remove(); }, 900);
      }, wait);
    }

    if (document.readyState === 'complete') { close(); } else { window.addEventListener('load', close); }
    // Never keep the visitor waiting on a slow picture.
    setTimeout(close, 4000);
  }

  show();
}());
