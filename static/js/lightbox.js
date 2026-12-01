// lightbox.js: a click on a product picture shows it large.
//
// Each picture of the product page sits in a [data-zoom] box. This script
// turns the box into a button (so the keyboard reaches it and Enter or
// Space opens it) and opens the #lightbox dialog with a copy of the
// picture. The native <dialog> does the hard parts: the dimmed backdrop,
// Escape to close, and keeping the keyboard inside while it is open.
// Without JavaScript the pictures are plain pictures.
//
// A drawing (made by iso.js) comes apart under the pointer, layer by
// layer, and goes back together when the pointer leaves: on the page, and
// in the large view, where it is drawn again from its one definition.
// It is the movement of the home page's keyboard (Iso.explode), driven by
// the pointer instead of the scroll. A phone has no pointer to hover, so
// there the large view comes apart once it opens. An uploaded photo
// opens as a plain picture.

(function () {
  "use strict";

  const dialog = document.getElementById("lightbox");
  if (!dialog) {
    return;
  }
  const frame = dialog.querySelector("[data-lightbox-frame]");
  // Seconds to come fully apart (or together): about a steady scroll
  // through the keyboard on the home page.
  const DURATION = 1.6;
  let opener = null;  // the button that opened it, to give the focus back
  let large = null;   // the drawing in the large view, while it is open

  // ---- Apart while the pointer is on the picture ---------------------------
  //
  // Whether a drawing is apart is decided by one box that never moves:
  // the picture's button on the page, the frame of the large view. Never
  // by the drawing's own shapes, which move as the layers lift: a pointer
  // that fell off a lifting shape would close it, the shape would slide
  // back under the pointer and open it again, and so on (a flicker). The
  // script keeps where the pointer is and asks whether that point is
  // inside the box. That answer is also right when a box appears or goes
  // away under a pointer that has not moved (opening and closing the
  // large view), when the browser sends no enter or leave event.
  let pointer = null;  // where the mouse is ({x, y}); null: off the window, or a touch
  let tabbed = false;  // true when the last key pressed was Tab
  const watched = [];  // every drawing that comes apart on hover

  // True when the pointer is inside the rectangle of "box".
  function inside(box) {
    if (!pointer) {
      return false;
    }
    const r = box.getBoundingClientRect();
    return pointer.x >= r.left && pointer.x < r.right && pointer.y >= r.top && pointer.y < r.bottom;
  }

  // Ask every drawing whether it should be apart, and move the ones whose
  // answer changed. Iso.explode keeps one loop per drawing and only turns
  // its goal round, so a quick in, out, in starts no second loop: the
  // drawing turns back from where it is.
  function update() {
    watched.forEach(function (item) {
      const apart = item.wanted();
      if (apart !== item.apart) {
        item.apart = apart;
        item.move(apart ? 1 : 0, DURATION);
      }
    });
  }

  // Start watching a drawing. "box" carries the drawing (and its --p);
  // wanted() says whether it should be apart now. "from" (optional) is
  // how far apart it starts, 0 to 1. Then "apart" is not known yet
  // (null), so the next update() sends it to the right end either way.
  function watch(box, wanted, from) {
    const item = { move: window.Iso.explode(box, null, from), wanted: wanted, apart: from ? null : false };
    watched.push(item);
    return item;
  }

  document.addEventListener("pointermove", function (event) {
    pointer = event.pointerType === "touch" ? null : { x: event.clientX, y: event.clientY };
    update();
  }, { passive: true });
  // No relatedTarget: the pointer left the window.
  document.addEventListener("pointerout", function (event) {
    if (!event.relatedTarget) {
      pointer = null;
      update();
    }
  });
  // Scrolling moves a picture under a pointer that stands still.
  window.addEventListener("scroll", update, { passive: true });
  // Focus that came with Tab is keyboard focus, which pulls a picture
  // apart; focus given back after a click or Escape is not.
  document.addEventListener("keydown", function (event) {
    tabbed = event.key === "Tab";
  }, true);
  document.addEventListener("pointerdown", function () {
    tabbed = false;
  }, true);

  // Show the drawing of "picture" (a [data-iso] box) in the large view.
  // "held": it was opened by a tap or a key, with no pointer to hover, so
  // it comes apart and stays apart while it is open.
  // It opens as far apart as the picture on the page is at that moment
  // (its button carries --p). A picture that the pointer had pulled
  // apart so opens apart: it stays so if the pointer is on the large
  // view, and goes back together if it is not.
  function openDrawing(picture, held) {
    const from = parseFloat(picture.parentElement.style.getPropertyValue("--p")) || 0;
    // An empty copy of the box (same size and frame), drawn afresh.
    const copy = picture.cloneNode(false);
    copy.removeAttribute("data-view");  // the large view fits itself
    window.Iso.place(copy);
    frame.replaceChildren(copy);
    dialog.showModal();  // first: a hidden drawing cannot be measured
    window.Iso.fit(copy.querySelector("svg"));
    const item = watch(copy, function () {
      return dialog.open && large === item && (held || inside(frame));
    }, from);
    large = item;
    update();
  }

  document.querySelectorAll("[data-zoom]").forEach(function (box) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = box.className;
    // No press sound (clack.js): the large view sweeping in is its sound.
    button.dataset.sound = "none";
    // The picture inside may be a drawing with no alt, so the button gets
    // its name here: "Enlarge picture: Field 60".
    button.setAttribute("aria-label", "Enlarge picture: " + box.dataset.zoom);
    button.append(...box.childNodes);
    box.replaceWith(button);

    // It is the <img> or the drawing that pictures.js made.
    const picture = button.firstElementChild;
    const isDrawing = picture.hasAttribute("data-iso");

    // The drawing on the page comes apart under the pointer, and when
    // the keyboard reaches it with Tab, so it is not for mouse users
    // only. While the large view covers it, it keeps still (two drawings
    // sounding at once would be a muddle). Room is kept for the layers.
    if (isDrawing) {
      window.Iso.fit(picture.querySelector("svg"));
      let keyboard = false;  // it has focus that came with Tab
      const item = watch(button, function () {
        return dialog.open ? item.apart : inside(button) || keyboard;
      });
      button.addEventListener("focus", function () {
        keyboard = tabbed;
        update();
      });
      button.addEventListener("blur", function () {
        keyboard = false;
        update();
      });
    }

    button.addEventListener("click", function (event) {
      opener = button;
      dialog.setAttribute("aria-label", box.dataset.zoom);
      // The large view sweeps in (clack.js), a little airier than the cart.
      if (window.Clack) {
        window.Clack.play("swish", 1.2);
      }
      if (isDrawing) {
        // A mouse click has pointerType "mouse"; a tap "touch"; Enter or
        // Space on the button "" (no pointer at all).
        openDrawing(picture, event.pointerType !== "mouse");
      } else {
        // A copy, so the picture stays on the page too.
        frame.replaceChildren(picture.cloneNode(true));
        dialog.showModal();
      }
    });
  });

  // A click on the dimmed backdrop reaches the dialog element itself; a
  // click on the picture or the cross reaches them instead.
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) {
      dialog.close();
    }
  });

  // However it closed (cross, Escape, backdrop), the drawing in it goes
  // back together (with the soft sound of each layer seating) and is
  // then forgotten, and the keyboard goes back to the picture that opened
  // it. That picture is apart only if the pointer is on it.
  dialog.addEventListener("close", function () {
    if (window.Clack) {
      window.Clack.play("swoosh", 1.2);  // and sweeps away
    }
    if (opener) {
      opener.focus();
    }
    update();
    if (large) {
      watched.splice(watched.indexOf(large), 1);
      large = null;
    }
  });
})();
