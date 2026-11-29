// motion.js: everything that moves after the page is drawn.
//  1. scroll: writes --p (0 at the start of the scene, 1 at its end)
//  2. your keyboard: a real key presses the same key in the drawing
//  3. click: pressing one key sends a wave through the others
//  4. press depth: a slider moves the key in the side-view drawing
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
    if (current !== target) {
      requestAnimationFrame(frame);
    } else {
      running = false;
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

  // ---- The wave ---------------------------------------------------------
  // A key in the wave gets the class "wave" for a moment. It is a
  // different class from "down", so a wave never lets go of a key that
  // is still held.
  function tap(key, delay) {
    setTimeout(function () { key.classList.add('wave'); }, delay);
    setTimeout(function () { key.classList.remove('wave'); }, delay + 180);
  }

  function wave(from) {
    var x = Number(from.getAttribute('data-x'));
    var y = Number(from.getAttribute('data-y'));
    Array.prototype.forEach.call(all, function (key) {
      // The further a key is from the start, the later it goes down.
      var far = Math.hypot(key.getAttribute('data-x') - x, key.getAttribute('data-y') - y);
      // With "reduce motion" only the pressed key answers.
      if (!calm || key === from) { tap(key, far * 45); }
    });
  }

  document.addEventListener('keydown', function (event) {
    // Leave form fields alone: typing there must stay normal typing.
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) { return; }
    var hit = keys[event.code];
    if (!hit) { return; }
    hit.forEach(function (key) { key.classList.add('down'); });
    // A held key repeats its keydown; start the wave only on the first.
    if (!event.repeat) { wave(hit[0]); }
  });

  document.addEventListener('keyup', function (event) {
    (keys[event.code] || []).forEach(function (key) { key.classList.remove('down'); });
  });

  // If the window loses focus no keyup arrives, so let every key up.
  window.addEventListener('blur', function () {
    Array.prototype.forEach.call(all, function (key) { key.classList.remove('down'); });
  });

  // ---- 3. Click: the same wave ----------------------------------------------
  track.addEventListener('click', function (event) {
    var hit = event.target.closest('.key');
    if (hit) { wave(hit); }
  });

  // ---- 4. Press depth ---------------------------------------------------
  // The slider under "You decide where a press begins". Its value is a
  // depth in millimetres; the stylesheet moves the key down by --depth.
  var slider = document.getElementById('depth');
  var figure = document.querySelector('[data-depth-figure]');
  var value = document.querySelector('[data-depth-value]');
  var note = document.querySelector('[data-depth-note]');

  function depth() {
    var mm = Number(slider.value);
    figure.style.setProperty('--depth', mm);
    value.textContent = mm.toFixed(1) + ' mm';
    // A screen reader reads this instead of the bare number.
    slider.setAttribute('aria-valuetext', mm.toFixed(1) + ' millimetres');
    if (mm <= 0.5) {
      note.textContent = 'A touch is enough. For the keys you tap in a panic.';
    } else if (mm <= 2) {
      note.textContent = 'A light press. Quick, with room to rest a finger on the key.';
    } else {
      note.textContent = 'A deliberate press. For the key you must never hit by accident.';
    }
  }

  // "input" fires while the slider is dragged, not only when it is let go.
  slider.addEventListener('input', depth);
  // The slider is hidden in the HTML, because it does nothing without
  // this script. Now that the script runs, show it.
  document.querySelector('[data-depth-control]').hidden = false;
  depth();
}());
