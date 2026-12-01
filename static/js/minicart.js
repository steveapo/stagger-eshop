// minicart.js: the small cart that opens under "Cart" in the menu.
//
// - A click on "Cart" opens a panel with the cart's lines, the total and
//   the way to checkout, instead of loading the cart page.
// - An "Add to cart" form (data-cart-add) is sent in the background. The
//   page stays where it is (same address, scroll and focus) and the panel
//   opens with the new line lit up for a moment.
// - The quantities in the panel save themselves through autosave.js.
//
// The views do not change. The panel is filled from the /cart/ page:
// fetch() loads it, DOMParser reads it, and we copy its lines and total.
// cart_add answers with a redirect to /cart/; fetch() follows it by
// itself, so the browser never leaves this page. Loading /cart/ that way
// also shows (and so uses up) the "Your cart was updated." notice, so it
// does not appear on the next page.
//
// Without JavaScript, or for a visitor who is not logged in, the panel
// is not on the page (see base.html): "Cart" is a plain link and the
// forms post and redirect as before.

(function () {
  "use strict";

  const panel = document.getElementById("mini-cart");
  if (!panel) {
    return;
  }
  const link = panel.parentElement.querySelector("a");
  const body = panel.querySelector("[data-mini-cart-body]");
  const status = document.getElementById("mini-cart-status");
  const title = document.getElementById("mini-cart-title");
  const cartPath = new URL(link.href).pathname;

  // How long a just-added line stays lit up, in milliseconds.
  const HIGHLIGHT_TIME = 2000;

  // --- The Cart button -------------------------------------------------
  //
  // A link goes somewhere; this now opens something, so it becomes a
  // button. aria-expanded tells screen readers whether the panel is open,
  // aria-controls which element it opens.
  const button = document.createElement("button");
  button.type = "button";
  button.className = "nav-cart-button";
  // No press sound (clack.js): the panel sweeping in or out is its sound.
  button.dataset.sound = "none";
  // The bag icon moves over, and with it the name screen readers read.
  button.className += " nav-icon";
  button.replaceChildren(...link.childNodes);
  button.setAttribute("aria-label", link.getAttribute("aria-label"));
  button.title = link.title;
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", panel.id);
  link.replaceWith(button);

  function isOpen() {
    return !panel.hidden;
  }

  // A sound from clack.js (it loads after this file, before any click).
  function sound(name) {
    if (window.Clack) {
      window.Clack.play(name);
    }
  }

  // focusPanel: true when the visitor opened it, so the keyboard moves
  // into it; false after "Add to cart", so the focus stays on that button.
  function open(focusPanel) {
    // On a phone the panel is a sheet fixed under the header; the header
    // may have scrolled away, so its bottom edge is measured now.
    const header = document.querySelector(".site-header");
    const top = Math.max(0, header.getBoundingClientRect().bottom);
    panel.style.setProperty("--sheet-top", top + "px");
    if (panel.hidden) {
      sound("swish");  // the panel sweeps in
    }
    panel.hidden = false;
    button.setAttribute("aria-expanded", "true");
    if (focusPanel) {
      title.focus();
    }
  }

  // returnFocus: put the keyboard back on the Cart button (after Escape
  // or the close button), so the visitor does not lose their place.
  function close(returnFocus) {
    sound("swoosh");  // and sweeps away
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (returnFocus) {
      button.focus();
    }
  }

  // --- Reading the cart page -------------------------------------------

  // Send a request and return the /cart/ page it ends on, read as a
  // document. null means it ended somewhere else (the login page), and
  // the caller lets the browser do the normal thing instead.
  async function cartPage(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
      throw new Error(response.status);
    }
    if (new URL(response.url).pathname !== cartPath) {
      return null;
    }
    const html = await response.text();
    return new DOMParser().parseFromString(html, "text/html");
  }

  // Fill the panel from a /cart/ page.
  function render(page) {
    const lines = page.querySelector(".line-list");
    if (!lines) {
      body.replaceChildren(emptyMessage(page));
      return;
    }
    lines.querySelectorAll(".cart-line").forEach(fitLine);
    body.replaceChildren(lines, footer(page));
  }

  // One cart line, made to work inside the panel.
  function fitLine(line) {
    const form = line.querySelector("form[data-autosave]");
    const field = form.querySelector("input[type=number]");
    const label = form.querySelector("label");
    const total = line.querySelector(".line-total");
    // The add form of a product card uses the id "quantity-<pk>" too; a
    // prefix keeps the ids unique, and the label tied to its own field.
    field.id = "mini-" + field.id;
    label.htmlFor = field.id;
    // autosave.js refreshes only this line's total; "Saving…" and "Saved"
    // go to the panel's own live region. The total under the lines is
    // refreshed below, on the autosave:saved event.
    form.dataset.autosaveSwap = total.id;
    form.dataset.autosaveStatus = status.id;
    // Read the /cart/ page the save leads to, not the page we are on.
    form.dataset.autosaveFollow = "";
  }

  // The total, the checkout button and a link to the full cart page.
  function footer(page) {
    const summary = page.getElementById("cart-summary");
    const foot = document.createElement("div");
    foot.className = "mini-cart-foot";
    const rows = document.createElement("dl");
    rows.className = "summary-rows";
    rows.append(summary.querySelector(".summary-total"));
    const viewCart = document.createElement("a");
    viewCart.href = cartPath;
    viewCart.textContent = "View cart";
    foot.append(rows, summary.querySelector(".button-primary"), viewCart);
    return foot;
  }

  // A short message and the "Browse the shop" button of the cart page.
  function emptyMessage(page) {
    const box = document.createElement("div");
    box.className = "mini-cart-empty";
    const text = document.createElement("p");
    text.textContent = "Your cart is empty.";
    box.append(text, page.querySelector("#cart-empty .button-primary"));
    return box;
  }

  // The words of an error notice on the page ("Only 3 in stock."), if any.
  function problem(page) {
    const notice = page.querySelector(".message-error");
    return notice ? notice.textContent.replace(/\s+/g, " ").trim() : "";
  }

  function say(text, kind) {
    status.textContent = text;
    status.dataset.kind = kind;
  }

  // --- Opening from the menu ---------------------------------------------

  button.addEventListener("click", async function () {
    if (isOpen()) {
      close(false);
      return;
    }
    try {
      const page = await cartPage(link.href);
      if (!page) {
        // Not logged in any more: go to the page, which asks for a login.
        location.href = link.href;
        return;
      }
      say("", "");
      render(page);
      open(true);
    } catch (error) {
      // The network or the server failed: the full cart page still works.
      location.href = link.href;
    }
  });

  // --- Adding to the cart ------------------------------------------------
  //
  // The listener is on the document, so it also catches the forms of the
  // suggestions strip and of any card added to the page later.
  document.addEventListener("submit", async function (event) {
    const form = event.target;
    if (!form.hasAttribute("data-cart-add")) {
      return;
    }
    // Stop the browser's own POST and redirect: we send it ourselves.
    event.preventDefault();
    // No second add while the first is away. (Disabling the button would
    // drop the keyboard focus, which must stay on it.)
    if (form.dataset.busy) {
      return;
    }
    form.dataset.busy = "yes";
    try {
      // FormData includes the hidden CSRF token, so Django accepts it.
      const page = await cartPage(form.action, { method: "POST", body: new FormData(form) });
      if (!page) {
        // Logged out meanwhile: send the form the normal way, to the login.
        form.submit();
        return;
      }
      render(page);
      const trouble = problem(page);
      say(trouble || "Added to cart", trouble ? "error" : "saved");
      // The product lands in the cart with a knock; a problem thuds twice.
      sound(trouble ? "error" : "knock");
      highlight(form.getAttribute("action").replace("/add/", "/update/"));
      open(false);
    } catch (error) {
      // Could not reach the server: the normal POST shows what went wrong.
      form.submit();
    } finally {
      delete form.dataset.busy;
    }
  });

  // Light up the line whose quantity form posts to this address.
  function highlight(updateUrl) {
    const form = body.querySelector('form[action="' + updateUrl + '"]');
    if (!form) {
      return;
    }
    const line = form.closest("li");
    line.classList.add("is-new");
    // Scroll the panel's list (only the list, never the page) so the line
    // is in view. The panel is opened first, or it has no size yet.
    open(false);
    body.scrollTop = line.offsetTop - body.offsetTop;
    setTimeout(function () {
      line.classList.remove("is-new");
    }, HIGHLIGHT_TIME);
  }

  // --- Changing the cart inside the panel -------------------------------

  // A quantity was saved by autosave.js: show the new total, or the empty
  // message when the last line went to 0.
  document.addEventListener("autosave:saved", function (event) {
    const form = event.detail.form;
    // Only forms of the panel. A form set to 0 has just left the page with
    // its line (isConnected is false); it was one of ours too.
    if (form.isConnected && !panel.contains(form)) {
      return;
    }
    const page = event.detail.page;
    if (!page.querySelector(".line-list")) {
      render(page);
      return;
    }
    body.querySelector(".mini-cart-foot").replaceWith(footer(page));
  });

  // The cross on a line: the same "quantity 0" form as on the cart page,
  // sent in the background, then the panel is drawn again.
  panel.addEventListener("submit", async function (event) {
    const form = event.target;
    if (!form.classList.contains("line-remove")) {
      return;
    }
    event.preventDefault();
    try {
      const page = await cartPage(form.action, { method: "POST", body: new FormData(form) });
      if (!page) {
        form.submit();
        return;
      }
      render(page);
      say("Removed", "saved");
      // The focused cross is gone; the panel title keeps the keyboard here.
      title.focus();
    } catch (error) {
      form.submit();
    }
  });

  // --- Closing -------------------------------------------------------------

  panel.querySelector("[data-mini-cart-close]").addEventListener("click", function () {
    close(true);
  });

  // Escape closes it. The focus goes back to Cart only if it was inside
  // the panel; after "Add to cart" it is still on that button.
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && isOpen()) {
      close(panel.contains(document.activeElement));
    }
  });

  // A click anywhere outside the panel and the Cart button closes it.
  document.addEventListener("click", function (event) {
    if (isOpen() && !panel.contains(event.target) && !button.contains(event.target)) {
      close(false);
    }
  });
})();
