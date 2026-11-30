// lightbox.js: a click on a product picture shows it large.
//
// Each picture of the product page sits in a [data-zoom] box. This script
// turns the box into a button (so the keyboard reaches it and Enter or
// Space opens it) and opens the #lightbox dialog with a copy of the
// picture. The native <dialog> does the hard parts: the dimmed backdrop,
// Escape to close, and keeping the keyboard inside while it is open.
// Without JavaScript the pictures are plain pictures.
//
// A drawing (made by iso.js) opens live: it is drawn again from its one
// definition, then its layers come apart one after the other, as on the
// home page, each with a soft sound the moment it comes loose (clack.js).
// A click on the drawing, away from its keys, puts it back together, each
// layer sounding softly as it seats, and the next click pulls it apart
// again. An uploaded photo opens as a plain picture.

(function () {
  "use strict";

  const dialog = document.getElementById("lightbox");
  if (!dialog) {
    return;
  }
  const frame = dialog.querySelector("[data-lightbox-frame]");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let opener = null;  // the button that opened it, to give the focus back

  // ---- The layers of a drawing -----------------------------------------
  const STEP = 450;    // milliseconds for one layer to lift
  let drawing = null;  // the <svg> in the large view, while there is one
  let layers = [];     // which of Iso.LAYERS it has, from the top down
  let home = [];       // whether each layer was home (Iso.detaches)
  let p = 0;           // how far apart it is now: 0 together, 1 apart
  let target = 0;      // where it is going: 0 or 1
  let before = null;   // the time of the last frame

  // Write how far each layer has gone on the drawing, as --t0 to --t3
  // (site.css turns them into movements), and sound the layers that have
  // just come loose or seated again.
  function show() {
    const now = window.Iso.stages(p, layers.length, layers.length);
    now.forEach(function (t, i) {
      // t * t * (3 - 2 * t) starts and ends each lift softly.
      drawing.style.setProperty("--t" + layers[i], (t * t * (3 - 2 * t)).toFixed(3));
    });
    window.Iso.detaches(now, home, function (i, lifting) {
      if (!calm && window.Clack) {
        window.Clack.detachSound(layers[i], lifting);
      }
    });
  }

  // One frame: p moves towards the target at one layer per STEP.
  function tick(time) {
    if (!drawing) {
      before = null;
      return;  // the dialog closed
    }
    const step = before === null ? 0 : (time - before) / (STEP * layers.length);
    before = time;
    // With "reduce motion" it jumps to the end: no movement, no sound.
    p = calm ? target : (target > p ? Math.min(target, p + step) : Math.max(target, p - step));
    show();
    if (p !== target) {
      requestAnimationFrame(tick);
    } else {
      before = null;
    }
  }

  function moveTo(to) {
    const idle = p === target;
    target = to;
    if (idle) {
      requestAnimationFrame(tick);
    }
  }

  // Set every layer to "t" (0 or 1) and measure the box the drawing fills.
  function measure(t) {
    layers.forEach(function (k) { drawing.style.setProperty("--t" + k, t); });
    return drawing.getBBox();
  }

  // Fit the view around the drawing both together and apart, so no part
  // leaves the frame while it lifts.
  function fit() {
    const a = measure(1);
    const b = measure(0);
    const left = Math.min(a.x, b.x);
    const top = Math.min(a.y, b.y);
    const width = Math.max(a.x + a.width, b.x + b.width) - left;
    const height = Math.max(a.y + a.height, b.y + b.height) - top;
    const pad = Math.max(width, height) * 0.06;
    drawing.setAttribute("viewBox", [left - pad, top - pad, width + 2 * pad, height + 2 * pad].join(" "));
  }

  // Show the drawing named by "picture" (a [data-iso] box) and pull it apart.
  function openDrawing(picture) {
    // An empty copy of the box (same size and frame), drawn afresh.
    const copy = picture.cloneNode(false);
    copy.removeAttribute("data-view");  // the large view fits itself
    window.Iso.place(copy);
    frame.replaceChildren(copy);
    dialog.showModal();  // first: a hidden drawing cannot be measured
    drawing = copy.querySelector("svg");
    layers = [];
    window.Iso.LAYERS.forEach(function (selector, k) {
      if (drawing.querySelector(selector)) {
        layers.push(k);
      }
    });
    fit();
    p = 0;
    target = 0;
    home = [];
    show();  // together, and each layer's place noted without a sound
    moveTo(1);
  }

  document.querySelectorAll("[data-zoom]").forEach(function (box) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = box.className;
    // The picture inside may be a drawing with no alt, so the button gets
    // its name here: "Enlarge picture: Field 60".
    button.setAttribute("aria-label", "Enlarge picture: " + box.dataset.zoom);
    button.append(...box.childNodes);
    box.replaceWith(button);

    button.addEventListener("click", function () {
      opener = button;
      dialog.setAttribute("aria-label", box.dataset.zoom);
      // It is the <img> or the drawing that pictures.js made.
      const picture = button.firstElementChild;
      if (picture.hasAttribute("data-iso")) {
        openDrawing(picture);
      } else {
        // A copy, so the picture stays on the page too.
        frame.replaceChildren(picture.cloneNode(true));
        dialog.showModal();
      }
    });
  });

  // A click on the drawing, but not on one of its keys, puts it back
  // together or pulls it apart again.
  frame.addEventListener("click", function (event) {
    if (drawing && !event.target.closest(".key")) {
      moveTo(target ? 0 : 1);
    }
  });

  // A click on the dimmed backdrop reaches the dialog element itself; a
  // click on the picture or the cross reaches them instead.
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) {
      dialog.close();
    }
  });

  // However it closed (cross, Escape, backdrop), the drawing stops and
  // the keyboard goes back to the picture that opened it. A drawing that
  // was apart snaps back together as it goes: one soft sound of it
  // seating (several at once would be cut to one by clack.js anyway).
  dialog.addEventListener("close", function () {
    if (drawing && p > 0 && !calm && window.Clack) {
      window.Clack.detachSound(layers[layers.length - 1], false);
    }
    drawing = null;
    p = 0;
    target = 0;
    if (opener) {
      opener.focus();
    }
  });
})();
