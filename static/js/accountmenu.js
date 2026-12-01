// accountmenu.js: the account menu under the profile picture.
//
// - A click on the picture opens or closes the list (Dashboard, Orders,
//   Settings, Profile, Log out). aria-expanded tells screen readers
//   whether it is open.
// - Escape closes it and puts the keyboard back on the picture.
// - A click anywhere else, or Tab moving the focus out, closes it.
// - The up and down arrows (and Home, End) move between the items; Tab
//   moves through them too, as through any links.
//
// Without JavaScript the picture stays hidden (base.html) and the items
// are plain links in the menu bar, so nothing is out of reach.

(function () {
  "use strict";

  const button = document.querySelector("[data-account-button]");
  if (!button) {
    return;
  }
  const menu = document.getElementById(button.getAttribute("aria-controls"));
  const items = Array.from(menu.querySelectorAll("[role=menuitem]"));

  button.hidden = false;
  menu.hidden = true;

  function open(focusItem) {
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    if (focusItem) {
      focusItem.focus();
    }
  }

  function close(returnFocus) {
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (returnFocus) {
      button.focus();
    }
  }

  // The picture: a click opens or closes. The down arrow opens on the
  // first item, the up arrow on the last, as in a desktop menu.
  button.addEventListener("click", function () {
    if (menu.hidden) {
      open(null);
    } else {
      close(false);
    }
  });
  button.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      open(event.key === "ArrowDown" ? items[0] : items[items.length - 1]);
    } else if (event.key === "Escape" && !menu.hidden) {
      close(false);
    }
  });

  // Inside the list: arrows, Home and End move; Escape closes.
  menu.addEventListener("keydown", function (event) {
    const here = items.indexOf(document.activeElement);
    let next = null;
    if (event.key === "ArrowDown") {
      next = items[(here + 1) % items.length];
    } else if (event.key === "ArrowUp") {
      next = items[(here - 1 + items.length) % items.length];
    } else if (event.key === "Home") {
      next = items[0];
    } else if (event.key === "End") {
      next = items[items.length - 1];
    } else if (event.key === "Escape") {
      event.preventDefault();
      close(true);
      return;
    }
    if (next) {
      event.preventDefault();
      next.focus();
    }
  });

  // A click outside the picture and the list closes it.
  document.addEventListener("click", function (event) {
    if (!menu.hidden && !button.contains(event.target) && !menu.contains(event.target)) {
      close(false);
    }
  });

  // Tab past the last item (or Shift+Tab before the picture): the focus
  // has left the menu, so it closes. relatedTarget is where focus went.
  menu.parentElement.addEventListener("focusout", function (event) {
    if (!menu.hidden && !menu.parentElement.contains(event.relatedTarget)) {
      close(false);
    }
  });
})();
