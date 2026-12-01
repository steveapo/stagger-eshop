// loader.js: the page loader. JavaScript makes the element, so a
// visitor without JavaScript never sees a loader that cannot go away.
// Its styles are in home.css. It needs iso.js to be loaded first.
(function () {
  'use strict';

  var WAIT = 700;   // ms: the longest the keys rest, waiting for the sound
  var WORD = 1400;  // ms: typing lasts at least this long, so the word is typed once
  var CAP = 4000;   // ms after typing starts: the loader never stays longer
  var GRACE = 800;  // ms more when the sound plays but came too late for WAIT
  var SURE = 1500;  // ms after "Play with sound": type anyway if the sound has not come
  var STORE = 'stagger-sounds';  // clack.js keeps "on" or "off" here

  // The speaker of the menu's sound button (base.html), with its waves.
  var SPEAKER = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z"/><path d="M15.5 9.5a3.5 3.5 0 0 1 0 5"/>' +
    '<path d="M18 7a7 7 0 0 1 0 10"/></svg>';

  function show() {
    // Seven keycaps in a row that spell the name.
    var caps = '';
    'STAGGER'.split('').forEach(function (letter, n) {
      caps += window.Iso.group('key',
        window.Iso.block(n + 0.06, 0.06, 0, 0.88, 0.88, 0.5, 0.12) + window.Iso.legend(n + 0.5, 0.5, 0.5, letter));
    });

    var box = document.createElement('div');
    box.className = 'loader';
    // role="status" lets a screen reader announce the label once. The
    // sound question (below) is not part of it.
    box.innerHTML = '<div role="status" aria-label="Loading Stagger">' +
      '<svg class="iso" viewBox="-34 -24 224 150" aria-hidden="true">' + caps + '</svg></div>';
    // --n is the place of each key in the word. The stylesheet turns it
    // into a delay, so the keys go down one after the other.
    Array.prototype.forEach.call(box.querySelectorAll('.key'), function (key, n) {
      key.style.setProperty('--n', n);
    });
    document.body.appendChild(box);

    var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var shown = performance.now();
    var typed = null;   // when typing started
    var lead = 0;       // ms the first key waits for the sound to reach the speakers
    var loaded = false;
    var end = Infinity; // when it leaves, once that is known
    var gate = null;    // the sound question, while it is asked

    function close() {
      if (box.classList.contains('done')) { return; }
      box.classList.add('done');
      // Remove it after the slide, so it cannot cover the page.
      setTimeout(function () { box.remove(); }, 900);
    }

    // Leave in "wait" ms, unless it already leaves sooner. data-end says
    // when (performance.now() time): clack.js puts no key sound on the
    // speakers' clock for after it, as one already on its way to them
    // cannot be called back.
    function leaveIn(wait) {
      var at = performance.now() + wait;
      if (at < end) {
        end = at;
        box.setAttribute('data-end', Math.round(at));
        setTimeout(close, wait);
      }
    }

    // Once the page has loaded and the word has been typed once.
    function closeSoon() {
      if (loaded && typed !== null) {
        leaveIn(Math.max(0, typed + lead + WORD - performance.now()));
      }
    }

    // The keys rest until the sound is ready (clack.js), so the first
    // press already sounds and lands with its key.
    // seconds: how long the sound takes to reach the speakers (none: no sound).
    // Every wait counts from here, so the sound question never eats the word.
    function type(seconds) {
      if (typed !== null) { return; }
      closeGate();
      typed = performance.now();
      if (seconds) {
        lead = Math.round(seconds * 1000);
        box.style.setProperty('--lead', lead + 'ms');
      }
      box.classList.add('typing');
      leaveIn(CAP);  // never keep the visitor waiting on a slow picture
      closeSoon();
    }

    // Type with sound as soon as clack.js says it can play in time, if
    // that is before "until" (performance.now() time). clack.js comes
    // later in the page: it says when it is there.
    function listen(until) {
      function ask() {
        window.Clack.whenReady(until - performance.now()).then(function (seconds) {
          if (seconds !== false) { type(seconds); }
        });
      }
      if (window.Clack) {
        ask();
      } else {
        document.addEventListener('clack', ask, { once: true });
      }
    }

    // "off", "held" (on, but the browser holds the sound until a click)
    // or "running": clack.js says, or, until it is there, what it keeps.
    function sound() {
      if (window.Clack) { return window.Clack.state(); }
      var on = localStorage.getItem(STORE) !== 'off' && Boolean(window.AudioContext || window.webkitAudioContext);
      return on ? 'held' : 'off';
    }

    // --- The sound question -----------------------------------------------
    // Browsers let a page make sound only after a click or a key press
    // (unless the visitor comes often). So when the sound is held back,
    // the loader asks before it types: "Play with sound" is that click,
    // and clack.js wakes the audio on it; "Continue without sound" turns
    // the sounds off (also for the next visit, like the menu's button).
    // Escape means the same. The page behind keeps loading; the rest of
    // it can't be reached meanwhile (inert), as the loader covers it.
    var behind = [];  // what was made inert

    function openGate() {
      gate = document.createElement('div');
      gate.className = 'loader-gate';
      gate.setAttribute('role', 'group');
      gate.setAttribute('aria-label', 'Sound for this page');
      // data-sound="none": no click sound of their own (clack.js);
      // data-silent: pressing it does not wake the sound (clack.js).
      gate.innerHTML =
        '<button type="button" class="button button-primary" data-sound="none">' + SPEAKER + ' Play with sound</button>' +
        '<button type="button" class="button button-quiet" data-sound="none" data-silent>Continue without sound</button>';
      var buttons = gate.querySelectorAll('button');
      buttons[0].addEventListener('click', function () {
        closeGate();
        setTimeout(type, SURE);  // no sound after all: type without it
      });
      buttons[1].addEventListener('click', quiet);
      document.addEventListener('keydown', escape);
      box.appendChild(gate);
      behind = Array.prototype.filter.call(document.body.children, function (el) {
        return el !== box && !el.inert;
      });
      behind.forEach(function (el) { el.inert = true; });
      buttons[0].focus();
      // The click wakes the sound; so may the browser on its own, a
      // moment late (a visitor it trusts): either way, type with it.
      listen(Infinity);
    }

    function closeGate() {
      if (!gate) { return; }
      document.removeEventListener('keydown', escape);
      behind.forEach(function (el) { el.inert = false; });
      gate.remove();
      gate = null;
    }

    function quiet() {
      if (window.Clack) {
        window.Clack.setSound(false);
      } else {
        localStorage.setItem(STORE, 'off');  // clack.js reads it when it comes
      }
      type();
    }

    function escape(event) {
      if (event.key === 'Escape') { quiet(); }
    }

    // After WAIT with no sound yet: if it plays but its timing is not
    // known yet (it came late), up to GRACE more; if the browser holds
    // it, ask; otherwise (muted, no Web Audio, reduced motion: no
    // typing to hear) type without it.
    listen(shown + WAIT);
    setTimeout(function () {
      if (typed !== null) { return; }
      var now = sound();
      if (calm || now === 'off') {
        type();
      } else if (now === 'running') {
        listen(performance.now() + GRACE);
        setTimeout(type, GRACE);
      } else {
        openGate();
      }
    }, WAIT);

    function onLoad() {
      loaded = true;
      closeSoon();
    }
    if (document.readyState === 'complete') { onLoad(); } else { window.addEventListener('load', onLoad); }
  }

  show();
}());
