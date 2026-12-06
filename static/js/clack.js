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
// - Every action: a button sounds like the key it is (a heavier one for
//   "delete", a slash for "remove"), a link is a soft tap, a menu or a
//   folded part slides open and shut, the cart and the large picture
//   sweep in and out. What happened next has a sound too ("saved", a
//   problem, the heart, "success"): the scripts that know call Clack.play.
//
// How the key sound is made (the Web Audio API), a tactile "tack":
//   1. the tick: white noise -> band-pass around 2.6 kHz -> low-pass at
//      5 kHz -> a 2 ms rise and a 22 ms fade: the crisp, soft contact
//   2. the body: a sine falling from 520 Hz to 340 Hz over about 45 ms:
//      the key's plastic bottoming out
// All of it sits above about 250 Hz on purpose: laptop and phone speakers
// play almost nothing below 150-200 Hz, so a deep thump is silent there.
// The low-pass keeps the tick from turning shrill.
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
      watch();
      audio.addEventListener("statechange", watch);
      // White noise: random values between -1 and 1, one per sample.
      // 0.4 s is plenty: the longest whisper (the swish) uses 0.25 s,
      // starting at most 0.1 s in.
      const length = Math.round(audio.sampleRate * 0.4);
      noise = audio.createBuffer(1, length, audio.sampleRate);
      const samples = noise.getChannelData(0);
      for (let i = 0; i < samples.length; i++) {
        samples[i] = Math.random() * 2 - 1;
      }
    }
  }

  // A control marked data-silent (the loader's "Continue without sound")
  // turns the sounds off: pressing it must not wake them first.
  function wake(event) {
    if (event && event.target.closest && event.target.closest("[data-silent]")) {
      return;
    }
    make();
    if (audio && audio.state === "suspended") {
      audio.resume();
    }
  }
  // "capture": we hear the event first, before any other script.
  window.addEventListener("pointerdown", wake, { capture: true });
  window.addEventListener("keydown", wake, { capture: true });

  // Is the audio clock really moving? Safari can call the context
  // "running" while its clock (audio.currentTime) still stands still: the
  // speakers are waking, or it has just been resumed. A sound timed
  // against a clock that stands still waits, and when the clock moves
  // again every waiting sound plays at once. So the clock counts as live
  // only once it has moved since the context last started or stopped,
  // and only while it keeps moving: still for longer than STALL, it no
  // longer counts. A sound asked for meanwhile is skipped, never kept.
  // Its limit: sounds in the first STALL of a new stall still get in.
  const STALL = 100;  // ms; browsers move currentTime in steps of 3 to 50 ms
  let clock = null;   // the clock's last seen time, when, and if it moved
  let liveSince = 0;  // when ready() first said yes since the clock last (re)started
  function watch() {
    clock = { time: audio.currentTime, at: performance.now(), moving: false };
    liveSince = 0;
  }

  // True when a sound may play now.
  function ready() {
    if (!on || !audio || audio.state !== "running") {
      return false;
    }
    const now = performance.now();
    if (audio.currentTime !== clock.time) {
      clock = { time: audio.currentTime, at: now, moving: true };
    }
    const live = clock.moving && now - clock.at < STALL;
    if (live && !liveSince) {
      liveSince = now;
    }
    return live;
  }

  // The audio time the speakers play at a moment given in
  // performance.now() terms, or null while that is not known yet. Ask
  // only when ready(). getOutputTimestamp says which audio time they
  // are playing at which page time, all latency included. Right after
  // the audio starts it answers a context time of 0: not known yet (the
  // clock still moves in jumps then, so a guess from it is up to 120 ms
  // off). If it still does not know once the clock has run for TRUST,
  // or the browser has no such thing, the clock less the latencies it
  // reports.
  const TRUST = 250;  // ms
  function speakerTime(at) {
    const stamp = audio.getOutputTimestamp ? audio.getOutputTimestamp() : null;
    if (stamp && stamp.contextTime > 0 && stamp.performanceTime > 0) {
      return stamp.contextTime + (at - stamp.performanceTime) / 1000;
    }
    if (stamp && performance.now() - liveSince < TRUST) {
      return null;
    }
    return audio.currentTime + (at - performance.now()) / 1000 -
      (audio.baseLatency || 0) - (audio.outputLatency || 0);
  }

  // A promise for when sounds can play and land in time: it gives how
  // long a sound takes to reach the speakers (seconds), or false if that
  // is not so within "wait" ms (muted, no Web Audio, or a browser still
  // waiting for a click). loader.js holds its keys until then.
  function whenReady(wait) {
    const until = performance.now() + wait;
    return new Promise(function (resolve) {
      (function check() {
        if (ready()) {
          const heard = speakerTime(performance.now());
          if (heard !== null) {
            resolve(Math.max(0, audio.currentTime - heard));
            return;
          }
        }
        if (!on || !audio || performance.now() >= until) {
          resolve(false);
          return;
        }
        setTimeout(check, 25);
      })();
    });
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

  // A piece of the shared white noise (starting at a random point, so no
  // two sounds share the same grain) through a chain of filters.
  function grain(when, length, filters) {
    const source = audio.createBufferSource();
    source.buffer = noise;
    let end = source;
    filters.forEach(function ([type, frequency, q]) {
      const filter = audio.createBiquadFilter();
      filter.type = type;
      filter.frequency.setValueAtTime(frequency, when);
      filter.Q.value = q;
      end = end.connect(filter);
    });
    source.start(when, Math.random() * 0.1, length + 0.01);
    return end;
  }

  // The one voice every sound is made with, from a recipe of up to three
  // layers (all times in seconds, pitches in Hz):
  //   tick:    [pitch, peak, rise, length] a burst of noise cut to the
  //            pitches around "pitch" and softened above 5 kHz: the
  //            crisp contact of two hard parts
  //   body:    [from, to, peak, rise, length] a sine gliding from one
  //            pitch to the other as it swells and fades: the part's tone
  //   whisper: [from, to, peak, rise, length] noise through a wide
  //            band-pass that glides the same way: a soft "fff", no hiss
  // Each play moves the level by up to 8% and the pitch by up to 5%.
  // "delay" (seconds) starts it a moment from now; "gain" and "tune"
  // scale the whole recipe's level and pitch; "out" is where it goes
  // (the master volume unless said). All four are optional.
  function voice(recipe, delay, gain, tune, out) {
    if (!ready()) {
      return;
    }
    out = out || master;
    const now = audio.currentTime + (delay || 0);
    const level = nudge(0.08) * (gain || 1);
    const pitch = nudge(0.05) * (tune || 1);

    if (recipe.tick) {
      const [at, peak, rise, length] = recipe.tick;
      grain(now, length, [["bandpass", at * pitch, 0.8], ["lowpass", 5000, 0.5]])
        .connect(swell(now, peak * level, rise, length)).connect(out);
    }
    if (recipe.body) {
      const [from, to, peak, rise, length] = recipe.body;
      const body = audio.createOscillator();
      body.type = "sine";
      body.frequency.setValueAtTime(from * pitch, now);
      body.frequency.exponentialRampToValueAtTime(to * pitch, now + length * 0.6);
      body.connect(swell(now, peak * level, rise, length)).connect(out);
      body.start(now);
      body.stop(now + length + 0.01);
    }
    if (recipe.whisper) {
      const [from, to, peak, rise, length] = recipe.whisper;
      const air = grain(now, length, [["bandpass", from * pitch, 0.6]]);
      air.frequency.exponentialRampToValueAtTime(to * pitch, now + length);
      air.connect(swell(now, peak * level, rise, length)).connect(out);
    }
  }

  // The recipes. Every one keeps its energy above about 250 Hz, where
  // laptop and phone speakers can play it, and below about 5 kHz, so
  // nothing is shrill.
  const SOUNDS = {
    // A key: the tactile "tack". A soft tick around 2.6 kHz and a short
    // plastic body falling from 520 Hz to 340 Hz, gone by about 50 ms.
    key: { tick: [2600, 3.0, 0.002, 0.022], body: [520, 340, 1.1, 0.003, 0.045] },
    // The loader's keys: the press alone. The same tick and body, the
    // body almost without its glide and no air, so it sounds like the
    // key landing, not travelling.
    press: { tick: [2400, 2.6, 0.002, 0.02], body: [460, 420, 1.1, 0.003, 0.04] },
    // A single keycap: the same tap, lighter and a touch higher.
    cap: { tick: [3000, 2.2, 0.002, 0.018], body: [620, 440, 0.8, 0.003, 0.035] },
    // The keycap puller: a short, snappy plastic clack. Quicker in and out
    // than a key, higher and brighter, but never a high click.
    clack: { tick: [3400, 3.0, 0.0015, 0.02], body: [820, 520, 0.9, 0.002, 0.03] },
    // A switch: a stem sliding up, the pitch rising slowly.
    slide: { body: [280, 440, 0.7, 0.03, 0.16], whisper: [700, 1600, 0.8, 0.04, 0.15] },
    // Cloth (the desk mat, the wrist rest): an air-only swish that opens up.
    swish: { whisper: [600, 2400, 1.4, 0.06, 0.24] },
    // A hard case: a short wooden knock, rounder than a key.
    knock: { tick: [1800, 1.4, 0.002, 0.02], body: [480, 380, 1.0, 0.003, 0.07] },
    // A layer of a drawing coming loose (see detachSound): a plastic
    // thunk, and the latch letting go a moment later.
    detach: { tick: [2000, 1.8, 0.002, 0.014], body: [560, 300, 1.0, 0.003, 0.085] },
    latch: { tick: [2400, 1.0, 0.0015, 0.01] },
    // A link: the lightest touch, a tick and nothing else.
    tap: { tick: [3200, 1.0, 0.0015, 0.012] },
    // "Yes, delete": a low, heavy knock. Weight for a serious action.
    thud: { tick: [1400, 1.6, 0.002, 0.024], body: [360, 260, 1.3, 0.003, 0.11] },
    // A menu or a folded part sliding open: a tick as it lets go, then
    // air rising. Shut is the same slide falling, with no tick.
    open: { tick: [2800, 0.8, 0.0015, 0.012], whisper: [900, 2600, 1.0, 0.03, 0.12] },
    shut: { whisper: [2600, 900, 0.9, 0.02, 0.1] },
    // A panel sweeping away (the cart, the large picture): the swish
    // backwards, closing down instead of opening up.
    swoosh: { whisper: [2400, 600, 1.2, 0.03, 0.2] },
    // Removing a line: a fast slash, sharp at the start and falling.
    slash: { whisper: [4200, 700, 1.6, 0.008, 0.11] },
    // A short, soft note (the heart, "saved"). The steps in PHRASES
    // tune it into two-note figures.
    note: { body: [660, 640, 0.9, 0.004, 0.09] },
  };

  // Sounds made of more than one step: [recipe, delay, gain, tune] each.
  // Rising means "on" or "done", falling means "off". "error" and
  // "success" are below, in a block of their own.
  const PHRASES = {
    saved: [["note", 0, 0.5, 1.4]],
    like: [["note", 0, 0.8, 1], ["note", 0.08, 0.8, 1.33]],
    unlike: [["note", 0, 0.7, 1.33], ["note", 0.08, 0.6, 1]],
    // The arrows of a number field (stepper.js): a small key, higher
    // when the number goes up, lower when it goes down.
    up: [["cap", 0, 0.9, 1.25]],
    down: [["cap", 0, 0.9, 0.85]],
  };

  // --- How a form went: "error" and "success" --------------------------------
  //
  // A form sent back with something to fix (formfeedback.js, autosave.js,
  // a "Problem:" notice) and a form that went through ("Done:", a paid
  // order). Both stay in the soft, tactile family of the keys:
  //   nope: a rounded knock, a low tick and a body falling 440 -> 360 Hz.
  //         "error" plays it twice, the second a step lower (x0.84): a
  //         short descending pair, never a buzz.
  //   yes:  a light, clear note at 780 Hz with a faint tick. "success"
  //         plays it twice, rising a major third (x1.26).
  // The lowest partial (nope's body, second step, pitch nudged down 5%)
  // is about 285 Hz: above the 200 Hz laptop speakers stop at.
  SOUNDS.nope = { tick: [1600, 1.2, 0.002, 0.018], body: [440, 360, 1.0, 0.004, 0.09] };
  SOUNDS.yes = { tick: [3200, 0.5, 0.002, 0.01], body: [780, 800, 0.8, 0.004, 0.12] };
  PHRASES.error = [["nope", 0, 0.9, 1], ["nope", 0.11, 0.8, 0.84]];
  PHRASES.success = [["yes", 0, 0.8, 1], ["yes", 0.09, 0.9, 1.26]];

  // The same phrase, at most once per page load: a page that answers a
  // form says "error" or "success" once, however many fields or notices
  // it has. A sound skipped because the audio is not ready yet (a reload,
  // before any click) is not kept for later: it simply did not sound, so
  // a later reason (a blocked submit) may still play it.
  const playedOnce = {};
  function once(name) {
    if (!playedOnce[name] && play(name)) {
      playedOnce[name] = true;
    }
  }

  // Play a phrase or a single recipe by name; "tune" (optional) moves its
  // pitch. A name that is neither ("none") is silent. The answer says
  // whether sounds can play right now (false while the audio is waking).
  function play(name, tune) {
    const steps = PHRASES[name] || [[name, 0, 1, 1]];
    steps.forEach(function ([recipe, delay, gain, pitch]) {
      if (SOUNDS[recipe]) {
        voice(SOUNDS[recipe], delay, gain, pitch * (tune || 1));
      }
    });
    return ready();
  }

  function click() {
    voice(SOUNDS.key);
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
  // Two recipes of the shared voice, all over in about 90 ms:
  //   1. detach: a plastic body dropping from 560 Hz to 300 Hz, with a
  //      14 ms tick of contact at the start,
  //   2. latch: a quieter tick 16 ms later, the latch letting go.
  // Lower layers are heavier parts, so their sound is a little deeper
  // and louder. The steps are small, so it never sounds like a tune.
  let lastDetach = 0;
  function detachSound(layer, lifting) {
    // While the loader is on the page, sliding away included, the only
    // sound is its presses: layers that settle under it (a reload
    // part-way down the page) stay silent, and do not all sound at once
    // the moment it leaves.
    if (!ready() || document.querySelector(".loader")) {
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
    voice(SOUNDS.detach, 0, 0.9 * weight * soft, 1 / weight);
    voice(SOUNDS.latch, 0.016, soft, 1 / weight);
  }
  window.Clack = { detachSound: detachSound, once: once, play: play, whenReady: whenReady };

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
    // The Up and Down keys change a number field: the sound of its
    // arrows (stepper.js), unless it is at its limit and nothing changes.
    const field = event.target;
    if (field.type === "number" && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      const up = event.key === "ArrowUp";
      const limit = up ? field.max : field.min;
      const atLimit = limit !== "" &&
        (up ? field.valueAsNumber >= Number(limit) : field.valueAsNumber <= Number(limit));
      if (!atLimit) {
        play(up ? "up" : "down");
      }
      return;
    }
    // One character (a letter, digit or sign), Space, Enter or Backspace.
    // Shift, Tab, the arrows and other keys that type nothing are silent.
    const typed = event.key.length === 1 && !event.ctrlKey && !event.metaKey;
    if (typed || ["Enter", "Backspace", "Delete"].includes(event.key)) {
      click();
    }
  });

  // --- Buttons and links -----------------------------------------------------
  //
  // One listener for the whole page, so a button added to any template
  // later sounds without more code. The sound is chosen from what the
  // thing is; a data-sound attribute names another one ("slash" on the
  // cross of a cart line) or none at all (data-sound="none"): a button
  // whose action has a sound of its own (the cart and the large picture
  // sweeping in or out, the heart) leaves the press to that sound.
  function pressSound(element) {
    if (element.dataset.sound) {
      return element.dataset.sound;
    }
    if (element.matches(".button-danger, .btn-danger")) {
      return "thud";
    }
    if (element.matches(".button-primary, .btn-primary")) {
      return "key";
    }
    // A quiet button or an icon: a lighter cap. Anything else is a link,
    // or a button that looks like one ("Cart" in the menu): a soft tap.
    return element.matches(".button, .btn, .icon-button") ? "cap" : "tap";
  }

  // The button or link an event happened on. A disabled button is a dead
  // key: silent.
  function pressed(event) {
    const element = event.target.closest("button, a[href], .button, .btn");
    return element && !element.disabled ? element : null;
  }

  // A mouse sounds as the button goes down, like a key: the sound lands
  // with the finger. A finger on a screen also goes "down" to scroll, so
  // touch, and Enter or Space on the keyboard, sound on the click itself.
  // So does the first mouse press on a page whose audio was still asleep:
  // by the time the button comes up, it is awake.
  let mouseDown = null;  // the element a mouse press has already sounded
  document.addEventListener("pointerdown", function (event) {
    mouseDown = null;
    if (event.pointerType === "mouse" && event.button === 0) {
      const element = pressed(event);
      if (element && play(pressSound(element))) {
        mouseDown = element;
      }
    }
  });
  // "true" (capture): this runs before the button's own click handler,
  // which may move the focus (closing a panel gives it back to its
  // opener) and so spoil the test below.
  document.addEventListener("click", function (event) {
    const element = pressed(event);
    // Enter in a text field "clicks" the form's button for the visitor
    // (detail 0, the focus still in the field): that key has sounded.
    const implied = event.detail === 0 && document.activeElement !== element;
    if (element && element !== mouseDown && !implied) {
      play(pressSound(element));
    }
    mouseDown = null;

    // A folded part (<details>: the questions, the shop's filters) slides
    // open or shut. This click runs before it turns, so "open" is still
    // its old state.
    const summary = event.target.closest("summary");
    if (summary) {
      play(summary.parentElement.open ? "shut" : "open", 0.85);
    }
  }, true);

  // --- Menus (<select>), tick boxes, files -----------------------------------
  //
  // A choice locks in with a clack; a tick box latches higher going on
  // and lower coming off.
  document.addEventListener("change", function (event) {
    const field = event.target;
    if (field.type === "checkbox" || field.type === "radio") {
      play("cap", field.checked ? 1.15 : 0.8);
    } else if (field.tagName === "SELECT" || field.type === "file") {
      play("clack");
    }
  });

  // A menu sliding open and shut. The browser tells no event for it, but
  // CSS knows: select:open. So after anything that can open or close a
  // menu, we look whether the open one changed. A menu that closes with
  // a new value was closed by choosing an option, and that has its clack:
  // no slide on top. A browser without :open (querySelector throws) gets
  // the opening sound on a mouse press, and no closing one.
  let openMenu = null;   // the menu that is open now
  let openValue = null;  // its value when it opened
  function menuCheck(event) {
    const onMenu = event.target.tagName === "SELECT";
    if (!openMenu && !onMenu) {
      return;  // most clicks and keys: nothing to look for
    }
    requestAnimationFrame(function () {
      let now = null;
      try {
        now = document.querySelector("select:open");
      } catch (error) {
        if (onMenu && event.type === "pointerdown") {
          play("open");
        }
        return;
      }
      if (now && now !== openMenu) {
        openValue = now.value;
        play("open");
      } else if (!now && openMenu && openMenu.value === openValue) {
        play("shut");
      }
      openMenu = now;
    });
  }
  ["pointerdown", "click", "keydown", "change", "focusout"].forEach(function (type) {
    document.addEventListener(type, menuCheck, true);
  });

  // --- After a page load ------------------------------------------------------
  //
  // The page that answers a form says how it went: "error" for a form
  // sent back with fields to fix (Django marks them aria-invalid and
  // lists the errors) or a "Problem:" notice; "success" for a "Done:"
  // notice and the landing key of a paid order. Each at most once (once()).
  // They sound only where the browser lets a page sound before a click
  // (see the loader below); elsewhere they are skipped, never kept.
  //
  // The audio is made now, on every page: a browser that remembers the
  // visitor has clicked on this site lets it run at once, so the first
  // press on the page already sounds as it goes down.
  const failed = document.querySelector(
    ".message-error, main [aria-invalid='true'], main .errorlist");
  const done = document.querySelector(".message-success");
  // The first view of a paid order only (.paid-celebrate): a reload is quiet.
  const paid = document.querySelector(".paid-celebrate .paid-side .press");
  if (on) {
    make();
  }
  if (failed || done) {
    // A moment for the audio clock to start moving.
    setTimeout(function () {
      once(failed ? "error" : "success");
    }, 300);
  }
  if (paid) {
    // The blue key lands (site.css, paid-drop) and the key beside it
    // starts to dip in that moment: the sound starts with the dip. Under
    // reduced motion nothing moves, so it sounds on the timer.
    if (calm) {
      setTimeout(function () { once("success"); }, 300);
    } else {
      paid.addEventListener("animationstart", function () {
        once("success");
      }, { once: true });
    }
  }

  // --- Keyboard drawings with live keys ------------------------------------
  //
  // A box marked data-keys (the home page's hero, the large view on a
  // keyboard's product page) clicks when the pointer enters one of its
  // keys or presses it. The listeners sit on the box, not on each key, so
  // a drawing put into it later (the large view) works too. site.css
  // makes the same keys sink. data-keys="press" (the large view): the
  // pointer on the picture pulls it apart there, so a key clicks only
  // when it is pressed.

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
      if (event.pointerType === "touch" || box.dataset.keys === "press") {
        return;  // a finger does not hover; a "press" box ignores hovering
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
  // animation sends each one down and back, every 1.5 s. Each time a key
  // bottoms out (13% into a round, the lowest keyframe) it makes the
  // press sound, for as long as the loader is up.
  //
  // The sound must land with the key. The key moves on the animation's
  // own clock, but this script only runs between the page's other work:
  // on the live site, while it fetches and runs its scripts and draws the
  // hero, the main thread is busy for a second or more, so an event such
  // as animationiteration comes late, and several come at once. A sound
  // played when the event arrives is late and bunched up.
  // So the time of every press is worked out from the key's animation
  // (when it started, its delay and its length), never from when this
  // script got to run, and put on the audio clock ahead of time: the
  // audio clock keeps time whatever the page is doing.
  // Ahead by how much is counted on the audio clock, not the page's:
  // what is put on it now reaches the speakers only after the output's
  // latency (a few ms on a laptop's speakers, 150 to 250 ms on wireless
  // headphones), so a press must go on it at least that early. Each press
  // is put on it once it is less than AHEAD away; one whose moment is too
  // close to land on time is never played late.
  // loader.js keeps the keys still until whenReady() says the sound is
  // ready, and starts the word that much later (--lead) than the sound
  // takes to reach the speakers, so even the first press is in time.
  // When the loader leaves, presses already on the audio clock fade out
  // in a few ms (a cut mid-sound clicks): nothing sounds after it has gone.
  // Under reduced motion there is no animation, so no sound.
  const loader = document.querySelector(".loader");
  if (loader) {
    const BOTTOM = 0.13;  // the 13% keyframe in home.css's loader-press
    const AHEAD = 0.35;   // s: put a press on the audio clock this far ahead
    const SOON = 0.01;    // s: a press closer than this to now is missed
    const keys = Array.from(loader.querySelectorAll(".key"));
    const round = keys.map(function () { return 0; });  // each key's next press
    let bus = null;  // every press goes through it, so they can be cut at once

    function stop() {
      if (bus) {
        bus.gain.setTargetAtTime(0, audio.currentTime, 0.005);
      }
      bus = false;  // false: no more presses
    }

    function listen() {
      if (bus === false || loader.classList.contains("done")) {
        return;
      }
      const live = ready();
      const clock = live ? audio.currentTime : 0;
      // When loader.js has planned to leave (data-end): no press for
      // after it, as one already sent to the speakers cannot be stopped.
      const end = Number(loader.getAttribute("data-end")) || Infinity;
      keys.forEach(function (key, n) {
        const run = key.getAnimations()[0];
        if (!live || bus === false || !run || run.startTime === null) {
          return;  // no audio yet, or no animation (reduced motion)
        }
        const timing = run.effect.getComputedTiming();  // in milliseconds
        // startTime is on the document's timeline, which counts from the
        // same moment as performance.now().
        for (;;) {
          const bottom = run.startTime + timing.delay + timing.duration * (round[n] + BOTTOM);
          const at = speakerTime(bottom);
          if (at === null || bottom >= end) {
            return;  // the speakers' time is not known yet, or the loader is gone by then
          } else if (at < clock + SOON) {
            round[n] += 1;  // too late to land on time: dropped
          } else if (at < clock + AHEAD) {
            if (!bus) {
              bus = audio.createGain();
              bus.connect(master);
            }
            voice(SOUNDS.press, at - audio.currentTime, 1, 1, bus);
            round[n] += 1;
          } else {
            return;  // not yet
          }
        }
      });
      requestAnimationFrame(listen);
    }
    listen();

    // The loader leaving: fade out what is already on the audio clock.
    new MutationObserver(function () {
      if (loader.classList.contains("done")) {
        stop();
      }
    }).observe(loader, { attributes: true, attributeFilter: ["class"] });
  }


  // --- The sound controls ----------------------------------------------------
  //
  // Every control marked data-sound-toggle turns the sounds on and off:
  // the speaker in the menu bar, and the switch on the settings page. They
  // are in the page but hidden (base.html, settings.html); without
  // JavaScript there are no sounds, so there is nothing to turn off.
  // The speaker says it with aria-pressed="true" (site.css shows the sound
  // waves or a cross); the switch (role="switch") with aria-checked.
  // showState() sets them all at once, so they always agree.
  const toggles = document.querySelectorAll("[data-sound-toggle]");
  function showState() {
    toggles.forEach(function (toggle) {
      if (toggle.getAttribute("role") === "switch") {
        toggle.setAttribute("aria-checked", String(on));
        return;  // its visible label names it
      }
      const label = on ? "Turn sounds off" : "Turn sounds on";
      toggle.setAttribute("aria-pressed", String(on));
      toggle.setAttribute("aria-label", label);
      toggle.title = label;
    });
  }
  // Sounds on or off, kept for the next visit, and shown on the controls.
  // The loader's "Continue without sound" uses it too.
  function setSound(value) {
    on = value;
    localStorage.setItem(STORE, on ? "on" : "off");
    showState();
  }
  showState();
  toggles.forEach(function (toggle) {
    toggle.hidden = false;
    toggle.addEventListener("click", function () {
      setSound(!on);
      click();  // turning them on answers with a click (off: silent)
    });
  });
  // The choice changed in another tab of the site: show it here too.
  window.addEventListener("storage", function (event) {
    if (event.key === STORE && event.newValue) {
      on = event.newValue === "on";
      showState();
    }
  });
  window.Clack.setSound = setSound;
  // "off" (muted, or no Web Audio), "held" (on, but the browser holds the
  // sound until the visitor clicks or presses a key: the loader asks) or
  // "running" (it plays, or will in a moment).
  window.Clack.state = function () {
    if (!on || !audio) {
      return "off";
    }
    return audio.state === "running" ? "running" : "held";
  };

  // loader.js runs before this script and waits for this word.
  document.dispatchEvent(new Event("clack"));
})();
