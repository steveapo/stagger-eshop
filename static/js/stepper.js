// stepper.js: our own up and down arrows on number fields.
//
// The browser's arrows on <input type="number"> look different in every
// browser and are tiny. This script puts each number field in a
// <span class="stepper"> with two small buttons, an arrow up and an arrow
// down, and site.css then hides the browser's own. Without JavaScript the
// field is untouched and keeps the browser's arrows.
//
// - A press calls the field's own stepUp() or stepDown(), so its min, max
//   and step attributes still decide the new value. Then it tells the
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

  // The listeners sit on the document, so they work for every field,
  // whenever it arrived.
  document.addEventListener("click", function (event) {
    const button = event.target.closest(".stepper-buttons button");
    if (!button) {
      return;
    }
    const field = button.closest(".stepper").querySelector("input");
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
