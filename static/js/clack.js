// clack.js: soft keyboard sounds, made on the spot (no sound files).
//
// - Typing in a text field, password fields included: one soft key sound
//   per key. It never depends on which key was pressed, so it gives away
//   nothing about the text but its length, which a real keyboard's own
//   clatter gives away anyway.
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
// - The home page's single pieces (the keycaps, switches, desk mat...):
//   one soft sound of their own when the pointer comes onto them.
//
// How the key sound is made (the Web Audio API), two quiet layers:
//   1. the thump: a low sine, 150 Hz falling to 85 Hz -> envelope -> master
//   2. the whisper: white noise -> low-pass at 700 Hz -> envelope -> master
// There is no bright tick at all: nothing above about 1 kHz, and both
// layers rise over 6 to 10 ms instead of starting at full volume, so the
// key sounds felt more than heard, like a padded key bottoming out.
// Each press moves the pitch and level by a few percent, so a run of
// typing sounds like fingers, not a machine.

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

  // Make the AudioContext (once). Until the visitor clicks or presses a
  // key it usually stays "suspended", and every sound is skipped.
  function make() {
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
      // 0.3 s is plenty: the longest whisper (the swish) uses 0.25 s.
      const length = Math.round(audio.sampleRate * 0.3);
      noise = audio.createBuffer(1, length, audio.sampleRate);
      const samples = noise.getChannelData(0);
      for (let i = 0; i < samples.length; i++) {
        samples[i] = Math.random() * 2 - 1;
      }
    }
  }

  function wake() {
    make();
    if (audio && audio.state === "suspended") {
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

  // A number near 1: at most "spread" above or below it (0.05 is ±5%).
  function nudge(spread) {
    return 1 + (Math.random() * 2 - 1) * spread;
  }

  // A swell: silent, up to "peak" in "rise" seconds, silent again by
  // "length". An exponential ramp sounds natural; it cannot start from
  // or reach 0, hence 0.0001.
  function swell(now, peak, rise, length) {
    const gain = audio.createGain();
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(peak, now + rise);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + length);
    return gain;
  }

  // The one soft voice every key and hover sound is made with, from a
  // recipe of two optional layers (all times in seconds, pitches in Hz):
  //   thump:   [from, to, peak, rise, length] a low sine gliding from
  //            one pitch to the other as it swells and fades
  //   whisper: [from, to, peak, rise, length] noise through a low-pass
  //            whose cut-off glides the same way: a soft "fff", no hiss
  // Each play moves the level by up to 8% and the pitch by up to 5%.
  // "delay" (seconds, optional) starts it a moment from now.
  function voice(recipe, delay) {
    if (!ready()) {
      return;
    }
    const now = audio.currentTime + (delay || 0);
    const level = nudge(0.08);
    const pitch = nudge(0.05);

    if (recipe.thump) {
      const [from, to, peak, rise, length] = recipe.thump;
      const body = audio.createOscillator();
      body.type = "sine";
      body.frequency.setValueAtTime(from * pitch, now);
      body.frequency.exponentialRampToValueAtTime(to * pitch, now + length * 0.6);
      body.connect(swell(now, peak * level, rise, length)).connect(master);
      body.start(now);
      body.stop(now + length + 0.01);
    }
    if (recipe.whisper) {
      const [from, to, peak, rise, length] = recipe.whisper;
      const air = audio.createBufferSource();
      air.buffer = noise;
      const filter = audio.createBiquadFilter();
      filter.type = "lowpass";
      filter.Q.value = 0.5;  // no bump at the cut-off: a gentle slope
      filter.frequency.setValueAtTime(from * pitch, now);
      filter.frequency.exponentialRampToValueAtTime(to * pitch, now + length);
      air.connect(filter).connect(swell(now, peak * level, rise, length)).connect(master);
      air.start(now, 0, length + 0.01);
    }
  }

  // The recipes. Nothing reaches far above 1 kHz and nothing starts at
  // full volume, so they all sit in the same deep, soft family.
  const SOUNDS = {
    // A key: a padded bottom-out, 150 Hz sinking to 85 Hz, gone by 110 ms.
    key: { thump: [150, 85, 1.1, 0.006, 0.11], whisper: [700, 700, 0.35, 0.01, 0.07] },
    // The loader's keys: the press alone. The key's low thump, shorter
    // and almost without the falling glide, and no breath of air, so
    // nothing sounds like the key travelling, only it landing.
    press: { thump: [130, 115, 1.0, 0.004, 0.06] },
    // A single keycap: the same tap, lighter and a touch higher.
    cap: { thump: [190, 120, 0.7, 0.006, 0.08], whisper: [800, 600, 0.25, 0.008, 0.05] },
    // The keycap puller: a short, snappy plastic clack. Quicker in and out
    // than a key, a little higher, with a brighter (still below 1.2 kHz)
    // edge of air, but nothing like a high click.
    clack: { thump: [240, 150, 0.9, 0.002, 0.05], whisper: [1200, 600, 0.35, 0.002, 0.035] },
    // A switch: a stem sliding up, the pitch rising slowly.
    slide: { thump: [80, 130, 0.6, 0.03, 0.16], whisper: [350, 800, 0.2, 0.04, 0.15] },
    // Cloth (the desk mat, the wrist rest): an air-only swish that opens up.
    swish: { whisper: [250, 1000, 0.45, 0.06, 0.24] },
    // A hard case: a short, low wooden knock.
    knock: { thump: [210, 170, 0.9, 0.003, 0.07], whisper: [900, 500, 0.2, 0.003, 0.04] },
  };

  function click() {
    voice(SOUNDS.key);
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
    // While the loader covers the page, the only sound is its presses:
    // layers that settle under it (a reload part-way down the page) stay
    // silent.
    if (!ready() || document.querySelector(".loader:not(.done)")) {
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

  // Fields that take typed text.
  const TEXT_TYPES = ["text", "search", "email", "tel", "url", "number", "password"];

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

  // --- The home page's single pieces ----------------------------------------
  //
  // Each small drawing (a keycap, a switch, the desk mat...) makes its own
  // soft sound once when the pointer comes onto it. Its data-iso name,
  // already there for iso.js, picks the sound; a name not listed is silent.
  const PIECE_SOUNDS = {
    grip: "cap", bar: "cap", step: "cap", arc: "cap",
    reach: "cap", shell: "cap", front: "cap",
    magswitch: "slide", puller: "clack",
    mat: "swish", rest: "swish",
    travelcase: "knock",
  };
  // One piece sounds at most once every 400 ms, so wobbling the pointer
  // on its edge does not stutter.
  const PIECE_GAP = 400;
  document.querySelectorAll(".piece[data-iso]").forEach(function (piece) {
    const sound = SOUNDS[PIECE_SOUNDS[piece.getAttribute("data-iso")]];
    if (!sound) {
      return;
    }
    let lastPiece = -PIECE_GAP;
    piece.addEventListener("pointerenter", function (event) {
      const now = performance.now();
      if (event.pointerType !== "touch" && now - lastPiece >= PIECE_GAP) {
        lastPiece = now;
        voice(sound);
      }
    });
  });

  // --- The home page's loader -----------------------------------------------
  //
  // loader.js types STAGGER with seven keycaps; home.css's loader-press
  // animation sends each one down and back. Every time a key's press
  // starts (animationstart, then animationiteration each round), it
  // makes the press sound at the moment it bottoms out: 13% into the
  // animation, where the loader-press keyframes put the lowest point.
  // Driven by the animation's own events, so it cannot drift from it.
  // No animation under reduced motion means no sound, and nothing is
  // ever saved for later: a press the browser will not let us sound is
  // simply skipped.
  const loader = document.querySelector(".loader");
  if (loader && on) {
    // Browsers that remember the visitor has used this site before may
    // let the context run before any click; most leave it suspended
    // until the first click or key, and the loader stays silent.
    make();
    const BOTTOM = 0.13;  // the 13% keyframe in home.css's loader-press
    function press(event) {
      if (event.animationName === "loader-press") {
        const length = parseFloat(getComputedStyle(event.target).animationDuration);
        voice(SOUNDS.press, length * BOTTOM);
      }
    }
    loader.addEventListener("animationstart", press);
    loader.addEventListener("animationiteration", press);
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
