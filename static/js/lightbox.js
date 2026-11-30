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
  let opener = null;      // the button that opened it, to give the focus back
  let moveOpener = null;  // moves the drawing of that button, if it has one
  let moveLarge = null;   // moves the drawing in the large view

  // Pull the drawing in "box" apart while the pointer is on it, and put
  // it back together when the pointer leaves. A touch has no hover, so
  // it is left out. "onPage": a picture on the page, which keeps still
  // while the large view covers it (two drawings sounding at once would
  // be a muddle). Returns the move function of Iso.explode.
  function apartOnHover(box, onPage) {
    const move = window.Iso.explode(box);
    box.addEventListener("pointerenter", function (event) {
      if (event.pointerType !== "touch" && !(onPage && dialog.open)) {
        move(1, DURATION);
      }
    });
    box.addEventListener("pointerleave", function () {
      if (!(onPage && dialog.open)) {
        move(0, DURATION);
      }
    });
    return move;
  }

  // Show the drawing of "picture" (a [data-iso] box) in the large view.
  function openDrawing(picture) {
    // An empty copy of the box (same size and frame), drawn afresh.
    const copy = picture.cloneNode(false);
    copy.removeAttribute("data-view");  // the large view fits itself
    window.Iso.place(copy);
    frame.replaceChildren(copy);
    dialog.showModal();  // first: a hidden drawing cannot be measured
    window.Iso.fit(copy.querySelector("svg"));
    moveLarge = apartOnHover(copy, false);
    // It opens apart, as if the pointer were on it: a click left it there,
    // and on a phone this is the only way to see it come apart.
    moveLarge(1, DURATION);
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

    // It is the <img> or the drawing that pictures.js made.
    const picture = button.firstElementChild;
    const isDrawing = picture.hasAttribute("data-iso");

    // The drawing on the page comes apart under the pointer too, and
    // when the keyboard reaches it (Tab: :focus-visible), so it is not
    // for mouse users only. Room is kept for the lifted layers.
    let move = null;
    if (isDrawing) {
      window.Iso.fit(picture.querySelector("svg"));
      move = apartOnHover(button, true);
      button.addEventListener("focus", function () {
        if (button.matches(":focus-visible")) {
          move(1, DURATION);
        }
      });
      // Opening the large view moves the focus into it: the picture keeps
      // still behind it, as for the pointer.
      button.addEventListener("blur", function () {
        if (!dialog.open) {
          move(0, DURATION);
        }
      });
    }

    button.addEventListener("click", function () {
      opener = button;
      moveOpener = move;
      dialog.setAttribute("aria-label", box.dataset.zoom);
      if (isDrawing) {
        openDrawing(picture);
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
  // back together (with the soft sound of each layer seating) and the
  // keyboard goes back to the picture that opened it. That picture then
  // stays apart only if the pointer is on it (its focus listener above
  // handles a return by keyboard).
  dialog.addEventListener("close", function () {
    if (moveLarge) {
      moveLarge(0);
      moveLarge = null;
    }
    if (opener) {
      opener.focus();
      if (moveOpener && !opener.matches(":hover") && !opener.matches(":focus-visible")) {
        moveOpener(0, DURATION);
      }
    }
  });
})();
