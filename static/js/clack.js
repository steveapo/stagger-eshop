// clack.js: soft keyboard sounds, made on the spot (no sound files).
//
// - Typing in a text field: one soft click per key. Never in a password
//   field: the sound would tell people nearby how long it is.
// - A keyboard drawing with live keys (the home page's hero, the large
//   view of a keyboard on its product page): the same click when the
//   pointer enters a key or a key is clicked. On the home page also when
//   a key's real key is pressed, and a soft "tink" when one of the
//   layers stops moving (motion.js calls Clack.settle).
// - The speaker button in the menu turns the sounds on and off; the
//   choice is kept in localStorage. Visitors who asked their system for
//   less motion start with the sounds off.
//
// How the click is made (the Web Audio API):
//   noise -> band-pass filter -> volume envelope -> master volume -> speakers
// White noise is every pitch at once, a hiss. The band-pass filter keeps
// only the pitches around 1.8 kHz, a dull, muted tick. The envelope turns
// the volume up in 5 ms and down again by 22 ms: that very short burst is
// what makes it a click, not a hiss. Every click is exactly the same, like
// a quiet, well-oiled key.

(function () {
  "use strict";

  const STORE = "stagger-sounds";  // localStorage key: "on" or "off"
  const MASTER_VOLUME = 0.09;      // quiet: heard, but never in the way
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // On unless the visitor said otherwise, or asked their system for calm.
  const saved = localStorage.getItem(STORE);
  let on = saved ? saved === "on" : !calm;

  // --- The audio engine ---------------------------------------------------
  //
  // Browsers do not let a page make sound before the visitor has clicked
  // or pressed a key. So the one shared AudioContext is made (or woken)
  // inside the first such event; until then every sound is skipped.
  let audio = null;   // the AudioContext
  let master = null;  // the master volume every sound goes through
  let noise = null;   // a short piece of white noise, reused by every click

  function wake() {
    if (!audio) {
      const Context = window.AudioContext || window.webkitAudioContext;
      if (!Context) {
        return;  // a browser without Web Audio: simply no sounds
      }
      audio = new Context();
      master = audio.createGain();
      master.gain.value = MASTER_VOLUME;
      master.connect(audio.destination);
      // White noise: random values between -1 and 1, one per sample.
      // 0.05 s is plenty: a click uses only the first 30 ms of it.
      const length = Math.round(audio.sampleRate * 0.05);
      noise = audio.createBuffer(1, length, audio.sampleRate);
      const samples = noise.getChannelData(0);
      for (let i = 0; i < samples.length; i++) {
        samples[i] = Math.random() * 2 - 1;
      }
    }
    if (audio.state === "suspended") {
      audio.resume();
    }
  }
  // "capture": we hear the event first, before any other script.
  window.addEventListener("pointerdown", wake, { capture: true });
  window.addEventListener("keydown", wake, { capture: true });

  // True when a sound may play now.
  function ready() {
    return on && audio && audio.state === "running";
  }

  // The click: the same short, soft burst every time.
  function click() {
    if (!ready()) {
      return;
    }
    const now = audio.currentTime;

    const source = audio.createBufferSource();
    source.buffer = noise;
    const filter = audio.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.value = 1800;  // the middle of the kept pitches, in Hz
    filter.Q.value = 0.9;           // how narrow the band is: low is wide and soft
    // The envelope: from silence to full in 5 ms (no hard edge at the
    // start), then a fade to silence by 22 ms. An exponential fade sounds
    // natural; it cannot start from or reach 0, hence 0.0001.
    const envelope = audio.createGain();
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(1, now + 0.005);
    envelope.gain.exponentialRampToValueAtTime(0.0001, now + 0.022);
    source.connect(filter).connect(envelope).connect(master);
    source.start(now, 0, 0.03);  // always the same 30 ms of the noise
  }

  // The settle tone: a soft "tink" when a layer of the home page's
  // keyboard stops. A sine wave is one pure pitch, with no hiss.
  // layer: 0 (keycaps) to 3 (sensor board). opening: true when the layer
  // has reached its lifted place, false when it is back home.
  function settle(layer, opening) {
    if (!ready()) {
      return;
    }
    const now = audio.currentTime;
    // 880 Hz (the note A), two semitones higher for each layer, so the
    // four tones climb like a little tune. Closing is a fourth lower
    // (x 0.75) and half as loud: the board settling back down.
    const pitch = 880 * Math.pow(2, (layer * 2) / 12) * (opening ? 1 : 0.75);
    const volume = opening ? 0.5 : 0.25;

    const tone = audio.createOscillator();
    tone.type = "sine";
    tone.frequency.value = pitch;
    // Up in 5 ms, then a fade that is gone by 150 ms.
    const envelope = audio.createGain();
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(volume, now + 0.005);
    envelope.gain.exponentialRampToValueAtTime(0.0001, now + 0.15);
    tone.connect(envelope).connect(master);
    tone.start(now);
    tone.stop(now + 0.16);
  }
  window.Clack = { settle: settle };

  // --- Typing in text fields ----------------------------------------------

  // Fields that take typed text. A password field is not in the list.
  const TEXT_TYPES = ["text", "search", "email", "tel", "url", "number"];

  function isTextField(element) {
    if (element.tagName === "TEXTAREA") {
      return true;
    }
    return element.tagName === "INPUT" && TEXT_TYPES.includes(element.type);
  }

  document.addEventListener("keydown", function (event) {
    // A held key repeats its keydown: only the first press counts.
    if (event.repeat || !isTextField(event.target)) {
      return;
    }
    // One character (a letter, digit or sign), Space, Enter or Backspace.
    // Shift, Tab, the arrows and other keys that type nothing are silent.
    const typed = event.key.length === 1 && !event.ctrlKey && !event.metaKey;
    if (typed || ["Enter", "Backspace", "Delete"].includes(event.key)) {
      click();
    }
  });

  // --- Keyboard drawings with live keys ------------------------------------
  //
  // A box marked data-keys (the home page's hero, the large view on a
  // keyboard's product page) clicks when the pointer enters one of its
  // keys or presses it. The listeners sit on the box, not on each key, so
  // a drawing put into it later (the large view) works too. site.css
  // makes the same keys sink.

  // At most one click every 90 ms, so a fast sweep across the keys
  // cannot pile clicks on top of each other.
  const GAP = 90;
  let last = 0;
  function keyClick() {
    const now = performance.now();
    if (now - last >= GAP) {
      last = now;
      click();
    }
  }

  function liveKeys(box) {
    // pointerover fires when the pointer enters any shape. relatedTarget
    // is where it came from: still the same key means no new click.
    box.addEventListener("pointerover", function (event) {
      if (event.pointerType === "touch") {
        return;  // a finger does not hover
      }
      const key = event.target.closest(".key");
      if (key && !(event.relatedTarget && key.contains(event.relatedTarget))) {
        keyClick();
      }
    });
    // A click or a tap on a key.
    box.addEventListener("pointerdown", function (event) {
      if (event.target.closest(".key")) {
        keyClick();
      }
    });
  }
  document.querySelectorAll("[data-keys]").forEach(liveKeys);

  // On the home page, a real key also clicks when the hero has it.
  const track = document.querySelector("[data-scroll]");
  if (track) {
    document.addEventListener("keydown", function (event) {
      if (event.repeat || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) {
        return;
      }
      if (track.querySelector('.key[data-code="' + event.code + '"]')) {
        keyClick();
      }
    });
  }

  // --- The speaker button -------------------------------------------------
  //
  // It is in the page but hidden (base.html); without JavaScript there are
  // no sounds, so there is nothing to turn off. aria-pressed="true" means
  // the sounds are on; site.css shows the sound waves or a cross for it.
  const toggle = document.querySelector("[data-sound-toggle]");
  if (toggle) {
    function showState() {
      const label = on ? "Turn typing sounds off" : "Turn typing sounds on";
      toggle.setAttribute("aria-pressed", String(on));
      toggle.setAttribute("aria-label", label);
      toggle.title = label;
    }
    showState();
    toggle.hidden = false;
    toggle.addEventListener("click", function () {
      on = !on;
      localStorage.setItem(STORE, on ? "on" : "off");
      showState();
      click();  // turning them on answers with a click
    });
  }
})();
