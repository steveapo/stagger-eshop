// formfeedback.js: a form with something to fix takes the visitor to it.
//
// Every form of the site, whichever page it is on:
//
// - A page that comes back from the server with field errors (Django
//   marks each failed field aria-invalid="true") scrolls the first of
//   them, in page order, to the middle of the screen, its label in view,
//   and puts the cursor in it. Without this a reload starts at the top
//   of the page, and Django's login, sign-up and password forms put the
//   cursor in their first field (autofocus): a visitor who sent a long
//   form from its bottom landed at its top. So on such a page autofocus
//   is taken away first.
// - A form the browser checks itself (required, pattern... on a form
//   without novalidate) and refuses to send: the same, for the first
//   field it refuses, and then the browser's own message about it.
//
// Errors about the whole form (Django's non-field errors, in .form-alert
// at the top of the form) stay where they are for screen readers; with
// no field to fix, they are what is scrolled to.
// clack.js plays the "error" sound for both (once per page).

(function () {
  "use strict";

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const GAP = 16;  // px kept free above the label

  // The space the sticky menu bar covers at the top (none on a phone,
  // where it scrolls away with the page; site.css).
  function covered() {
    const header = document.querySelector(".site-header");
    return header && getComputedStyle(header).position === "sticky" ? header.offsetHeight : 0;
  }

  // A control the visitor can see. A select that a script replaced with
  // its own picker is hidden: the visible control in the same .field is
  // the one to focus.
  function shown(element) {
    return element.getClientRects().length > 0;
  }
  function focusable(field) {
    if (shown(field)) {
      return field;
    }
    const box = field.closest(".field");
    return box && Array.from(box.querySelectorAll("input, select, textarea, button, [tabindex]"))
      .find(function (element) { return shown(element) && !element.disabled; });
  }

  // Scroll the field's whole block (label, field, help, errors) to the
  // middle of what is left of the screen; a block too tall for that puts
  // its label just under the menu bar. Then the cursor, without the
  // browser scrolling again on its own. The answer: whether it glides.
  function bring(field) {
    const target = focusable(field) || field;
    const block = (target.closest(".field") || target).getBoundingClientRect();
    const top = covered() + GAP;
    const room = window.innerHeight - top;
    let y = window.scrollY + block.top - top;
    if (block.height < room) {
      y -= (room - block.height) / 2;
    }
    y = Math.max(0, Math.min(y, document.documentElement.scrollHeight - window.innerHeight));
    const moves = Math.abs(y - window.scrollY) >= 1;
    window.scrollTo({ top: y, behavior: calm ? "instant" : "smooth" });
    if (target.focus) {
      target.focus({ preventScroll: true });
    }
    return moves && !calm;
  }

  // --- A page that came back with errors ------------------------------------

  const FIELD = "main [aria-invalid='true']";
  const LIST = "main .errorlist";
  if (document.querySelector(FIELD + ", " + LIST)) {
    document.querySelectorAll("[autofocus]").forEach(function (element) {
      element.removeAttribute("autofocus");
    });
    // After the page's own scripts (base.html's scripts block), which
    // may still change the form: a country menu turned into a picker.
    document.addEventListener("DOMContentLoaded", function () {
      const first = document.querySelector(FIELD);
      const list = document.querySelector(LIST);
      if (first) {
        bring(first);
      } else if (list) {
        // Only errors about the whole form: show them, the cursor stays.
        (list.closest(".form-alert") || list).scrollIntoView({
          block: "center", behavior: calm ? "instant" : "smooth",
        });
      }
    });
  }

  // --- A form the browser refused to send -----------------------------------
  //
  // On a refused submit the browser fires "invalid" at each wrong field,
  // in page order. We cancel them all (so it does not scroll and focus by
  // itself), bring the first, and once the page has stopped scrolling ask
  // the browser for its message on it (reportValidity), which then needs
  // no scroll. That second check fires "invalid" again: let it through.
  let handled = null;   // the form refused in this round
  let reporting = false;
  document.addEventListener("invalid", function (event) {
    const field = event.target;
    if (reporting || !field.form) {
      return;
    }
    event.preventDefault();
    if (handled === field.form) {
      return;  // a later field of the same refused submit
    }
    handled = field.form;
    setTimeout(function () { handled = null; });
    const glides = bring(field);
    if (window.Clack) {
      window.Clack.once("error");
    }
    let timer = null;
    function report() {
      window.removeEventListener("scrollend", report);
      clearTimeout(timer);
      reporting = true;
      field.reportValidity();
      reporting = false;
    }
    if (!glides) {
      timer = setTimeout(report);  // after the browser's own round of checks
      return;
    }
    window.addEventListener("scrollend", report);
    timer = setTimeout(report, 800);  // a browser without scrollend
  }, true);  // "invalid" does not bubble: listen on the way down
})();
