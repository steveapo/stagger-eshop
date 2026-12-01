// loader.js: the page loader. JavaScript makes the element, so a
// visitor without JavaScript never sees a loader that cannot go away.
// Its styles are in home.css. It needs iso.js to be loaded first.
(function () {
  'use strict';

  var WAIT = 700;   // ms: the longest the keys rest, waiting for the sound
  var WORD = 1400;  // ms: typing lasts at least this long, so the word is typed once
  var CAP = 4000;   // ms: the loader never stays longer than this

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

    var shown = performance.now();
    var typed = null;   // when typing started
    var lead = 0;       // ms the first key waits for the sound to reach the speakers
    var loaded = false;
    var end = Infinity; // when it leaves, once that is known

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
    // press already sounds and lands with its key. Without sound (muted,
    // no click yet where the browser asks for one, no Web Audio) they
    // start typing, silently, after WAIT.
    // seconds: how long the sound takes to reach the speakers (false: no sound).
    function type(seconds) {
      if (typed !== null) { return; }
      typed = performance.now();
      if (seconds) {
        lead = Math.round(seconds * 1000);
        box.style.setProperty('--lead', lead + 'ms');
      }
      box.classList.add('typing');
      closeSoon();
    }
    setTimeout(type, WAIT);
    // clack.js comes later in the page: it tells when it is there.
    function ask() {
      window.Clack.whenReady(WAIT - (performance.now() - shown)).then(function (seconds) {
        if (seconds !== false) { type(seconds); }
      });
    }
    if (window.Clack && window.Clack.whenReady) {
      ask();
    } else {
      document.addEventListener('clack', ask, { once: true });
    }

    function onLoad() {
      loaded = true;
      closeSoon();
    }
    if (document.readyState === 'complete') { onLoad(); } else { window.addEventListener('load', onLoad); }
    // Never keep the visitor waiting on a slow picture.
    leaveIn(CAP);
  }

  show();
}());
