// stepper.js: our own up and down arrows on number fields.
//
// The browser's arrows on <input type="number"> look different in every
// browser and are tiny. This script puts each number field in a
// <span class="stepper"> with two small buttons, an arrow up and an arrow
// down, and site.css then hides the browser's own. Without JavaScript the
// field is untouched and keeps the browser's arrows.
//
// - A price field (data-stepper="price", the shop filter) moves by whole
//   euros and speeds up while an arrow is held: see "Price fields" below.
// - Any other press calls the field's own stepUp() or stepDown(), so its
//   min, max and step attributes still decide the new value. Then it tells the
//   page with "input" and "change" events, the same ones the browser's
//   arrows send: autosave.js saves a cart quantity, add-total.js shows
//   the new total.
// - At the field's lowest or highest value that arrow is switched off.
// - The arrows are for the pointer and the finger only (tabindex -1,
//   hidden from screen readers): the field itself is already a
//   "spin button" there, and the Up and Down keys change it.
// - clack.js plays the sound: a light tap, higher for up, lower for down
//   (data-sound on each button).

(function () {
  "use strict";

  const FIELDS = 'input[type="number"]';
  // The two arrows, as paths in a 12 by 12 box.
  const ARROWS = { up: "M2.5 7.5 6 4l3.5 3.5", down: "M2.5 4.5 6 8l3.5-3.5" };

  function arrow(way) {
    const button = document.createElement("button");
    button.type = "button";
    button.tabIndex = -1;
    button.dataset.step = way;
    button.dataset.sound = way;  // clack.js: "up" or "down"
    button.innerHTML = '<svg viewBox="0 0 12 12" aria-hidden="true" focusable="false">' +
      '<path d="' + ARROWS[way] + '"/></svg>';
    return button;
  }

  // Switch an arrow off when the field cannot go further that way.
  // valueAsNumber is NaN for an empty field: then both stay on.
  function refresh(field) {
    const box = field.closest(".stepper");
    const value = field.valueAsNumber;
    const off = field.disabled || field.readOnly;
    box.querySelector('[data-step="up"]').disabled =
      off || (field.max !== "" && value >= Number(field.max));
    box.querySelector('[data-step="down"]').disabled =
      off || (field.min !== "" && value <= Number(field.min));
  }

  // Put one field in its box with the two arrows. A field that the page
  // hides (the rating's fallback field) is left alone.
  function dress(field) {
    if (field.closest(".stepper") || getComputedStyle(field).display === "none") {
      return;
    }
    const focused = document.activeElement === field;
    const box = document.createElement("span");
    box.className = "stepper";
    const arrows = document.createElement("span");
    arrows.className = "stepper-buttons";
    arrows.setAttribute("aria-hidden", "true");
    arrows.append(arrow("up"), arrow("down"));
    field.before(box);
    box.append(field, arrows);
    // Moving a field takes the keyboard out of it: give it back.
    if (focused) {
      field.focus();
    }
    refresh(field);
  }

  function dressAll(root) {
    root.querySelectorAll(FIELDS).forEach(dress);
  }
  dressAll(document);

  // Fields that arrive later (the lines of the mini cart, a form that
  // autosave.js swapped in) get their arrows too.
  new MutationObserver(function (changes) {
    changes.forEach(function (change) {
      change.addedNodes.forEach(function (node) {
        if (node.nodeType !== Node.ELEMENT_NODE) {
          return;
        }
        if (node.matches(FIELDS)) {
          dress(node);
        } else {
          dressAll(node);
        }
      });
    });
  }).observe(document.body, { childList: true, subtree: true });

  // --- Price fields (data-stepper="price") ---------------------------------
  //
  // A price keeps step="0.01" so a typed 0.12 is valid, but its arrows
  // move it by whole euros, not by cents: stepUp() is not used. One press
  // is EUR 1. Held, it repeats after HOLD_DELAY, every HOLD_EVERY: the
  // first 5 repeats move EUR 1, the next 10 EUR 10, then EUR 100 each.
  // Every step sends "input"; "change" goes once, on release, so
  // autosave.js sends the shop filter once and not on every step (its
  // typing wait restarts on each "input").
  const HOLD_DELAY = 400;
  const HOLD_EVERY = 120;

  function isPrice(field) {
    return field.dataset.stepper === "price";
  }

  // The size of repeat number n (1, 2, ...) of a held arrow.
  function holdStep(n) {
    return n <= 5 ? 1 : n <= 15 ? 10 : 100;
  }

  // Move a price by euros, kept within min and max, rounded to cents.
  // Returns false when nothing changed (already at a limit).
  function movePrice(field, euros) {
    const old = field.value === "" ? NaN : Number(field.value);
    let value = (isNaN(old) ? 0 : old) + euros;  // an empty field counts from 0
    if (field.min !== "") {
      value = Math.max(value, Number(field.min));
    }
    if (field.max !== "") {
      value = Math.min(value, Number(field.max));
    }
    value = Math.round(value * 100) / 100;  // 0.12 + 1 is 1.12, not 1.1199999
    if (value === old) {
      return false;
    }
    field.value = String(value);  // 5 stays "5", 1.1 shows "1.1"
    field.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  }

  function sendChange(field) {
    field.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // The arrow being held: its field, direction, timer, repeat count and
  // whether the value moved at all.
  let hold = null;

  function release() {
    if (!hold) {
      return;
    }
    clearTimeout(hold.timer);
    const done = hold;
    hold = null;
    if (done.moved) {
      sendChange(done.field);
    }
  }

  function repeat() {
    hold.count += 1;
    const sign = hold.way === "up" ? 1 : -1;
    if (!movePrice(hold.field, sign * holdStep(hold.count))) {
      release();  // at a limit: nothing more to do
      return;
    }
    if (window.Clack) {
      window.Clack.play(hold.way);  // the press itself sounded in clack.js
    }
    hold.timer = setTimeout(repeat, HOLD_EVERY);
  }

  document.addEventListener("pointerdown", function (event) {
    const button = event.target.closest(".stepper-buttons button");
    if (!button || button.disabled || event.button !== 0) {
      return;
    }
    const field = button.closest(".stepper").querySelector("input");
    if (!isPrice(field)) {
      return;
    }
    release();
    const way = button.dataset.step;
    hold = { field: field, way: way, count: 0, moved: false, timer: null };
    hold.moved = movePrice(field, way === "up" ? 1 : -1);
    hold.timer = setTimeout(repeat, HOLD_DELAY);
    // A disabled button (at a limit) sends no pointer events: listen on
    // the window as well as on the button.
    button.addEventListener("pointerleave", release, { once: true });
  });
  ["pointerup", "pointercancel", "blur"].forEach(function (type) {
    window.addEventListener(type, release);
  });

  // The Up and Down keys in a price field: EUR 1 too, not a cent. Like
  // the browser's own keys, only "input"; "change" when the field is left.
  document.addEventListener("keydown", function (event) {
    const field = event.target;
    if (!field.matches || !field.matches('.stepper input[data-stepper="price"]') ||
        (event.key !== "ArrowUp" && event.key !== "ArrowDown") ||
        field.disabled || field.readOnly) {
      return;
    }
    event.preventDefault();
    movePrice(field, event.key === "ArrowUp" ? 1 : -1);
  });

  // --- Every other number field, and a click without a pointer -------------

  // The listeners sit on the document, so they work for every field,
  // whenever it arrived.
  document.addEventListener("click", function (event) {
    const button = event.target.closest(".stepper-buttons button");
    if (!button) {
      return;
    }
    const field = button.closest(".stepper").querySelector("input");
    if (isPrice(field)) {
      // A pointer press already stepped on pointerdown. A click with no
      // pointer (detail 0: Enter or Space, assistive tech) is one EUR 1 step.
      if (event.detail === 0 && movePrice(field, button.dataset.step === "up" ? 1 : -1)) {
        sendChange(field);
      }
      return;
    }
    try {
      if (button.dataset.step === "up") {
        field.stepUp();
      } else {
        field.stepDown();
      }
    } catch (error) {
      return;  // step="any": the browser has no step to take
    }
    field.dispatchEvent(new Event("input", { bubbles: true }));
    field.dispatchEvent(new Event("change", { bubbles: true }));
  });

  // A press on an arrow does not take the keyboard away from where it is.
  document.addEventListener("mousedown", function (event) {
    if (event.target.closest(".stepper-buttons")) {
      event.preventDefault();
    }
  });

  // The value changed (an arrow, a key, typing): check the limits again.
  ["input", "change"].forEach(function (type) {
    document.addEventListener(type, function (event) {
      if (event.target.matches(".stepper input")) {
        refresh(event.target);
      }
    });
  });
})();
