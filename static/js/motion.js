// motion.js: everything that moves after the page is drawn.
//  1. scroll: writes --p (0 at the start of the scene, 1 at its end)
//  2. your keyboard: a real key presses the same key in the drawing
// Hover is plain CSS and needs no script.
(function () {
  'use strict';

  window.Iso.mount();

  var track = document.querySelector('[data-scroll]');
  var stage = track.querySelector('.stage'); // the part that stays in view
  var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---- 1. Scroll ------------------------------------------------------
  var target = 0;   // where the scroll position says we should be
  var current = 0;  // where the drawing is now
  var running = false;

  function frame() {
    // Move a small part of the way each frame. The drawing then follows
    // the scroll softly instead of jumping.
    current += (target - current) * (calm ? 1 : 0.1);
    if (Math.abs(target - current) < 0.001) { current = target; }
    track.style.setProperty('--p', current.toFixed(4));
    // Five layers, five captions: the stylesheet shows the one for this part.
    track.setAttribute('data-step', Math.min(4, Math.floor(current * 5)));
    // The labels fade in from 0.82 (home.css, .notes). From then on the
    // board slides back to the left to make room for them.
    track.classList.toggle('notes-on', current > 0.82);
    settle();
    if (current !== target) {
      requestAnimationFrame(frame);
    } else {
      running = false;
    }
  }

  // ---- A tone when a layer stops ------------------------------------------
  // The four layers that lift (keycaps, switches, plate, sensor board)
  // use the same sum as home.css: layer k moves while --p goes from k/5
  // to (k+1)/5, so its progress is (p - k/5) * 5, kept between 0 and 1.
  // rest[k] is where layer k last stood still: 0 (home) or 1 (lifted).
  // When it reaches the other end, its movement has just finished, so
  // clack.js plays one soft tone. With "reduce motion" nothing moves,
  // so nothing plays.
  var rest = [];
  function settle() {
    for (var k = 0; k < 4; k++) {
      var t = Math.min(1, Math.max(0, (current - k / 5) * 5));
      if (t !== 0 && t !== 1) { continue; } // still on its way
      if (rest[k] !== undefined && rest[k] !== t && !calm && window.Clack) {
        window.Clack.settle(k, t === 1);
      }
      rest[k] = t;
    }
  }

  function measure() {
    var box = track.getBoundingClientRect();
    var room = box.height - stage.offsetHeight; // how far the scene scrolls
    // The stage stops below the site header, so the scene starts when
    // the top of the track reaches that line, not the top of the window.
    var start = window.innerHeight - stage.offsetHeight;
    target = Math.min(1, Math.max(0, (start - box.top) / room));
    if (!running) { running = true; requestAnimationFrame(frame); }
  }

  // ---- The board in the middle until the labels come --------------------
  // The drawing keeps room on its right for the labels, so on its own the
  // board looks pushed to the left. --board-shift is how far right it
  // must move to sit in the middle of the drawing: the middle of the view
  // minus the middle of the board, measured with getBBox(). Both are in
  // the drawing's own units, and a CSS translate on a shape inside an
  // <svg> uses those same units, so the value stays right at every width
  // and needs no new measuring on resize.
  var board = track.querySelector('.hero-board');
  if (board) {
    var view = board.ownerSVGElement.viewBox.baseVal;
    var box = board.getBBox();
    track.style.setProperty('--board-shift',
      (view.x + view.width / 2 - (box.x + box.width / 2)).toFixed(1) + 'px');
    // The slide is switched on only after the first frame, so the board
    // starts in the middle instead of sliding there when the page opens.
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { track.classList.add('board-ready'); });
    });
  }

  // passive: we only read the position, so scrolling stays smooth.
  window.addEventListener('scroll', measure, { passive: true });
  window.addEventListener('resize', measure);
  measure();

  // ---- 2. Your keyboard -------------------------------------------------
  // Only the keys of the drawing react. Nothing is typed anywhere and no
  // key is blocked, so Tab, Space and shortcuts keep their normal job.
  // keys: code of a real key -> the keys of the drawing with that code.
  // It is a list because the split space bar has two "Space" keys.
  var keys = {};
  var all = track.querySelectorAll('.key');
  Array.prototype.forEach.call(all, function (key) {
    var code = key.getAttribute('data-code');
    keys[code] = (keys[code] || []).concat(key);
  });

  document.addEventListener('keydown', function (event) {
    // Leave form fields alone: typing there must stay normal typing.
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) { return; }
    var hit = keys[event.code];
    if (!hit) { return; }
    hit.forEach(function (key) { key.classList.add('down'); });
    // And it clicks (clack.js), once: a held key repeats its keydown.
    if (!event.repeat && window.Clack) { window.Clack.keyClick(); }
  });

  document.addEventListener('keyup', function (event) {
    (keys[event.code] || []).forEach(function (key) { key.classList.remove('down'); });
  });

  // If the window loses focus no keyup arrives, so let every key up.
  window.addEventListener('blur', function () {
    Array.prototype.forEach.call(all, function (key) { key.classList.remove('down'); });
  });
}());
