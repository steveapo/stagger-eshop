// clack.js: soft keyboard sounds, made on the spot (no sound files).
//
// - Typing in a text field: one soft click per key. Never in a password
//   field: the sound would tell people nearby how long it is.
// - A keyboard drawing with live keys (the home page's hero, the large
//   view of a keyboard on its product page): the same click when the
//   pointer enters a key or a key is clicked. On the home page also when
//   a key's real key is pressed (motion.js calls Clack.keyClick).
// - A soft, tactile "thunk" the moment a layer of a drawing comes loose
//   (softer as it seats again): on the home page as you scroll, and in
//   the large view of a product (Clack.detachSound).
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

  // A very short burst of filtered noise: the "tack" of two hard parts
  // touching. It starts at "when", lasts "length" seconds, and is cut
  // to the pitches around "pitch" Hz.
  function tack(when, length, pitch, volume) {
    const source = audio.createBufferSource();
    source.buffer = noise;
    const filter = audio.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.value = pitch;
    filter.Q.value = 1.2;
    const envelope = audio.createGain();
    envelope.gain.setValueAtTime(0.0001, when);
    envelope.gain.exponentialRampToValueAtTime(volume, when + 0.002);
    envelope.gain.exponentialRampToValueAtTime(0.0001, when + length);
    source.connect(filter).connect(envelope).connect(master);
    source.start(when, 0.02, length + 0.01);  // a different piece of the noise than the click's
  }

  // The detach sound: a soft, sticky "thunk" played the moment a layer
  // of a drawing comes loose, like a keycap pulled off its stem. When a
  // layer seats back in its place, the same sound, a little softer,
  // plays the moment it locks in. It is used wherever layers move: the
  // home page's keyboard as you scroll, and the large view of a product
  // (lightbox.js); Iso.detaches finds both moments.
  // layer: 0 (keycaps, the top) to 3 (sensor board, the bottom).
  // lifting: true when the layer comes loose, false when it seats again.
  //
  // Three parts, all over in about 90 ms, with no ringing tail:
  //   1. the body: a low sine that drops quickly in pitch (a thump),
  //   2. the contact: a 12 ms tick of noise at the start (the "tack"),
  //   3. a quieter second tick 16 ms later: the latch letting go.
  // Lower layers are heavier parts, so their thump is a little deeper
  // and louder. The steps are small, so it never sounds like a tune.
  let lastDetach = 0;
  function detachSound(layer, lifting) {
    if (!ready()) {
      return;
    }
    const now = audio.currentTime;
    // Two layers that move in the same moment (a fast scroll) make one
    // sound, not a pile of them.
    if (now - lastDetach < 0.06) {
      return;
    }
    lastDetach = now;
    const soft = lifting ? 1 : 0.7;
    const weight = 1 + layer * 0.1;  // 1 for the keycaps, 1.3 for the board

    // 1. The body: from 180 Hz down to 90 Hz in 40 ms (deeper for the
    //    lower layers), gone by 85 ms.
    const body = audio.createOscillator();
    body.type = "sine";
    body.frequency.setValueAtTime(180 / weight, now);
    body.frequency.exponentialRampToValueAtTime(90 / weight, now + 0.04);
    const envelope = audio.createGain();
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(0.9 * weight * soft, now + 0.003);
    envelope.gain.exponentialRampToValueAtTime(0.0001, now + 0.085);
    body.connect(envelope).connect(master);
    body.start(now);
    body.stop(now + 0.09);

    // 2. and 3. The contact, and the latch catching a moment later.
    tack(now, 0.012, 1200, 0.5 * soft);
    tack(now + 0.016, 0.008, 1500, 0.2 * soft);
  }
  window.Clack = { detachSound: detachSound };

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

  // On the home page a real key also clicks when the hero has it: motion.js,
  // which already presses that key in the drawing, calls keyClick().
  window.Clack.keyClick = keyClick;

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
