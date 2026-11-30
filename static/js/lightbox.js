// lightbox.js: a click on a product picture shows it large.
//
// Each picture of the product page sits in a [data-zoom] box. This script
// turns the box into a button (so the keyboard reaches it and Enter or
// Space opens it) and opens the #lightbox dialog with a copy of the
// picture. The native <dialog> does the hard parts: the dimmed backdrop,
// Escape to close, and keeping the keyboard inside while it is open.
// Without JavaScript the pictures are plain pictures.

(function () {
  "use strict";

  const dialog = document.getElementById("lightbox");
  if (!dialog) {
    return;
  }
  const frame = dialog.querySelector("[data-lightbox-frame]");
  let opener = null;  // the button that opened it, to give the focus back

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
      // A copy, so the picture stays on the page too. It is the <img> or
      // the drawing that pictures.js made.
      const copy = button.firstElementChild.cloneNode(true);
      frame.replaceChildren(copy);
      dialog.setAttribute("aria-label", box.dataset.zoom);
      dialog.showModal();
    });
  });

  // A click on the dimmed backdrop reaches the dialog element itself; a
  // click on the picture or the cross reaches them instead.
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) {
      dialog.close();
    }
  });

  // However it closed (cross, Escape, backdrop), the keyboard goes back
  // to the picture that opened it.
  dialog.addEventListener("close", function () {
    if (opener) {
      opener.focus();
    }
  });
})();
