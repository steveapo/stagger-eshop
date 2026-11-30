// clack.js: soft keyboard sounds, made on the spot (no sound files).
//
// - Typing in a text field: a short click per key. Space and Enter give a
//   deeper "thock", Backspace and Delete a lighter tick. Never in a
//   password field: the sound would tell people nearby how long it is.
// - The keyboard drawing on the home page: a click when the pointer
//   enters a key, and the full press sound when a key is clicked or its
//   real key is pressed.
// - The speaker button in the menu turns the sounds on and off; the
//   choice is kept in localStorage. Visitors who asked their system for
//   less motion start with the sounds off.
//
// How a click is made (the Web Audio API):
//   noise -> band-pass filter -> volume envelope -> master volume -> speakers
// White noise is every pitch at once, a hiss. The band-pass filter keeps
// only the pitches around 3 kHz, which our ears hear as a short "tick".
// The envelope turns the volume up in 2 ms and down again in about 20 ms:
// that very short burst is what makes it sound like a click, not a hiss.
// The "thock" adds a low sine tone that drops in pitch, the body of the
// key hitting the bottom. Every sound gets a random ±8% on its pitch and
// its volume, so a row of key presses never sounds like a machine.

(function () {
  "use strict";

  const STORE = "stagger-sounds";  // localStorage key: "on" or "off"
  const MASTER_VOLUME = 0.15;      // quiet: a soft click, not a beep
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // On unless the visitor said otherwise, or asked their system for calm.
  const saved = localStorage.getItem(STORE);
  let on = saved ? saved === "on" : !calm;

  // The three sounds: the middle pitch of the filter (Hz), the length of
  // the burst (seconds), its loudness, and whether a low body is added.
  const SOUNDS = {
    click: { pitch: 3000, length: 0.02, volume: 1, body: false },
    thock: { pitch: 2200, length: 0.03, volume: 1, body: true },
    tick: { pitch: 3800, length: 0.015, volume: 0.6, body: false },
  };

  // --- The audio engine ---------------------------------------------------
  //
  // Browsers do not let a page make sound before the visitor has clicked
  // or pressed a key. So the one shared AudioContext is made (or woken)
  // inside the first such event; until then every sound is skipped.
  let audio = null;   // the AudioContext
  let master = null;  // the master volume every sound goes through
  let noise = null;   // one second of white noise, reused by every click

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
      noise = audio.createBuffer(1, audio.sampleRate, audio.sampleRate);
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

  // A number near 1: ±8%, so no two sounds are the same.
  function jitter() {
    return 1 + (Math.random() * 2 - 1) * 0.08;
  }

  function play(name) {
    if (!on || !audio || audio.state !== "running") {
      return;
    }
    const sound = SOUNDS[name];
    const now = audio.currentTime;
    const end = now + sound.length;

    // The burst: a slice of the noise, from a random place in it.
    const source = audio.createBufferSource();
    source.buffer = noise;
    const filter = audio.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.value = sound.pitch * jitter();
    filter.Q.value = 1.2;  // how narrow the band of kept pitches is
    // The envelope: from silence to full in 2 ms, then a fast fade. An
    // exponential fade sounds natural; it cannot reach 0, hence 0.0001.
    const envelope = audio.createGain();
    envelope.gain.setValueAtTime(0.0001, now);
    envelope.gain.exponentialRampToValueAtTime(sound.volume * jitter(), now + 0.002);
    envelope.gain.exponentialRampToValueAtTime(0.0001, end);
    source.connect(filter).connect(envelope).connect(master);
    source.start(now, Math.random() * 0.9, sound.length + 0.01);

    // The body of a thock: a low tone falling from about 150 to 70 Hz.
    if (sound.body) {
      const tone = audio.createOscillator();
      tone.type = "sine";
      tone.frequency.setValueAtTime(150 * jitter(), now);
      tone.frequency.exponentialRampToValueAtTime(70, now + 0.06);
      const thump = audio.createGain();
      thump.gain.setValueAtTime(0.0001, now);
      thump.gain.exponentialRampToValueAtTime(0.8 * jitter(), now + 0.004);
      thump.gain.exponentialRampToValueAtTime(0.0001, now + 0.07);
      tone.connect(thump).connect(master);
      tone.start(now);
      tone.stop(now + 0.08);
    }
  }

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
    if (event.key === " " || event.key === "Enter") {
      play("thock");
    } else if (event.key === "Backspace" || event.key === "Delete") {
      play("tick");
    } else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey) {
      // One character: a letter, digit or sign. Shift, Tab, the arrows
      // and other keys that type nothing have longer names ("Shift").
      play("click");
    }
  });

  // --- The keyboard drawing on the home page ------------------------------

  const track = document.querySelector("[data-scroll]");
  if (track) {
    const KEY_GAP = 80;     // ms before the same key may click again
    const ANY_GAP = 40;     // ms between any two clicks: at most 25 a second
    const lastByKey = new WeakMap();
    let lastAny = 0;

    // pointerover fires when the pointer enters any shape. relatedTarget
    // is where it came from: still the same key means no new click.
    track.addEventListener("pointerover", function (event) {
      if (event.pointerType === "touch") {
        return;  // a finger does not hover
      }
      const key = event.target.closest(".key");
      if (!key || (event.relatedTarget && key.contains(event.relatedTarget))) {
        return;
      }
      const now = performance.now();
      if (now - (lastByKey.get(key) || 0) < KEY_GAP || now - lastAny < ANY_GAP) {
        return;  // sweeping fast across the board: a ripple, not a buzz
      }
      lastByKey.set(key, now);
      lastAny = now;
      play("click");
    });

    // A click on a key, or its real key on the keyboard: the full press.
    track.addEventListener("pointerdown", function (event) {
      if (event.target.closest(".key")) {
        play("thock");
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.repeat || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) {
        return;
      }
      if (track.querySelector('.key[data-code="' + event.code + '"]')) {
        play("thock");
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
      play("click");  // turning them on answers with a click
    });
  }
})();
