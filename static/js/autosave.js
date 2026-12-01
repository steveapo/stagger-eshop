// autosave.js: forms that apply themselves, with no Save or Apply click.
//
// A form opts in with the data-autosave attribute.
//
// - A GET form (a filter) is sent as soon as a field changes, as if its
//   Apply button had been clicked. Typed text waits until the typing stops.
// - A POST form (saved data) is sent in the background with fetch(). The
//   views do not change: they answer with the same HTML page as always.
//   We read that page with DOMParser and copy the parts named in
//   data-autosave-swap into this page, so new totals and error messages
//   show exactly as Django rendered them.
//
// Without JavaScript nothing here runs: the buttons marked
// data-autosave-fallback stay visible and the forms work as before.
//
// This file loads in <head> without "defer": the class below must be set
// before the page is drawn, or the buttons would flash and then vanish.

(function () {
  "use strict";

  // site.css hides [data-autosave-fallback] buttons under this class.
  document.documentElement.classList.add("js");

  // How long to wait after the last key before sending typed text.
  const TYPING_DELAY = 600;

  // Field types the user types into. Everything else (select, checkbox,
  // file, date) is sent on "change", which fires once per choice.
  const TYPED = ["text", "email", "search", "tel", "url", "number", "textarea"];

  // One record per form: its typing timer, whether a request is on its
  // way, and whether another save was asked for meanwhile. Keyed by the
  // form's id, because a swap can replace the form element itself.
  const states = {};

  function stateOf(form) {
    if (!states[form.id]) {
      states[form.id] = { timer: null, busy: false, again: false };
    }
    return states[form.id];
  }

  // The form a field belongs to, if that form takes part. field.form also
  // finds a field outside the <form> tag that names it with form="...",
  // like the sort menu of the shop.
  function autosaveForm(field) {
    const form = field.form;
    return form && form.hasAttribute("data-autosave") ? form : null;
  }

  // --- Sending -------------------------------------------------------------

  // Send now, or once the current request is back.
  function send(form) {
    const state = stateOf(form);
    clearTimeout(state.timer);
    state.timer = null;
    if (form.method === "get") {
      rememberFocus();
      // requestSubmit() does what a click on the submit button does: the
      // browser checks the fields, then loads the page for the new filters.
      form.requestSubmit();
    } else {
      save(form);
    }
  }

  // Send after the typing stops: every key restarts the wait.
  function sendLater(form) {
    const state = stateOf(form);
    clearTimeout(state.timer);
    state.timer = setTimeout(function () {
      send(form);
    }, TYPING_DELAY);
  }

  // Write the state of the save into the form's live region, which screen
  // readers read out. data-autosave-status holds that region's id.
  // kind is "busy", "saved" or "error"; site.css colours the last two.
  function showStatus(form, text, kind, retry) {
    const status = document.getElementById(form.dataset.autosaveStatus);
    if (!status) {
      return;
    }
    status.textContent = text;
    status.dataset.kind = kind;
    if (retry) {
      // A failed save keeps what was typed; this button sends it again.
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "button button-quiet";
      retry.textContent = "Try again";
      retry.addEventListener("click", function () {
        save(document.getElementById(form.id));
      });
      status.append(" ", retry);
    }
  }

  // The sound of how a save went: "saved" or "error", two sounds of
  // clack.js. An answer that a newer change has already overtaken is
  // silent, as it is not drawn: the newer one sounds when it is back.
  function sound(state, kind) {
    if (!state.again && !state.timer && window.Clack) {
      window.Clack.play(kind);
    }
  }

  // POST the form in the background and show the answer.
  async function save(form) {
    const state = stateOf(form);
    // Never two requests at once for one form: the newest change waits,
    // and goes out when this one is back.
    if (state.busy) {
      state.again = true;
      return;
    }
    state.busy = true;
    showStatus(form, "Saving…", "busy");

    try {
      // FormData holds every field, files too, and the hidden
      // csrfmiddlewaretoken field that {% csrf_token %} put in the form,
      // so Django accepts the POST. form.action is the page itself when
      // the form has no action attribute.
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
      });
      if (!response.ok) {
        throw new Error(response.status);
      }
      let page = await readPage(response);

      // After a good save a view may send the browser to another page (the
      // back-office list, for example). fetch() follows it, and
      // response.url tells where it ended. Then we load this page again to
      // get the fresh form. A form marked data-autosave-follow wants the
      // page it was sent to instead: the mini cart reads the /cart/ page
      // even when it is open on the shop.
      const moved = new URL(response.url).pathname !== location.pathname;
      if (moved && !form.hasAttribute("data-autosave-follow")) {
        page = await readPage(await fetch(location.href));
      }
      const regions = form.dataset.autosaveSwap.split(" ");

      // Django's field errors, or a notice such as "Only 3 in stock".
      const notice = page.querySelector(".message-error");
      const fieldErrors = page.querySelectorAll(".errorlist");

      // A newer change is already waiting: its answer will be newer still,
      // so this one is not drawn. Drawing it now could also undo a key
      // pressed while the request was away.
      if (!state.again && !state.timer) {
        if (fieldErrors.length) {
          showFieldErrors(form, page);
        } else {
          swap(regions, page);
          // The answer no longer has this form at all: what it edited is
          // gone (a cart line set to 0), so its list item goes too.
          if (!page.getElementById(form.id) && form.closest("li")) {
            form.closest("li").remove();
          }
        }
        // Tell other scripts the new page arrived, so they can read more
        // from it: the mini cart (minicart.js) takes its new total.
        document.dispatchEvent(new CustomEvent("autosave:saved", {
          detail: { form: form, page: page },
        }));
      }

      if (notice) {
        // The notice starts with "Problem:"; the whitespace is tidied.
        showStatus(form, notice.textContent.replace(/\s+/g, " ").trim(), "error");
      } else if (fieldErrors.length) {
        showStatus(form, "Not saved: please correct the field marked in red.", "error");
      } else {
        showStatus(form, "Saved", "saved");
      }
      sound(state, notice || fieldErrors.length ? "error" : "saved");
    } catch (error) {
      // The network is down or the server failed. Nothing on the page
      // changes, so the typed value is still there for "Try again".
      showStatus(form, "Couldn't save, try again.", "error", true);
      sound(state, "error");
    } finally {
      state.busy = false;
      if (state.again) {
        state.again = false;
        // The swap may have replaced the form; use the one on the page.
        save(document.getElementById(form.id) || form);
      }
    }
  }

  // Turn a fetch() answer into a document we can search with
  // getElementById, without showing it.
  async function readPage(response) {
    const html = await response.text();
    return new DOMParser().parseFromString(html, "text/html");
  }

  // Replace each named part of this page with the same part of the answer.
  // A part the answer no longer has is removed here too: a cart line set
  // to 0 loses its total, and the summary goes when the cart is empty.
  function swap(regions, page) {
    // Keep the keyboard focus and the cursor where they were.
    const active = document.activeElement;
    const activeId = active && active.id;
    let start = null;
    let end = null;
    try {
      start = active.selectionStart;
      end = active.selectionEnd;
    } catch (error) {
      // Number and file fields have no cursor position.
    }

    for (const id of regions) {
      const old = document.getElementById(id);
      const fresh = page.getElementById(id);
      if (old && fresh) {
        old.replaceWith(fresh);
      } else if (old) {
        old.remove();
      }
    }

    const again = activeId && document.getElementById(activeId);
    if (again && again !== active) {
      again.focus();
      if (start !== null) {
        again.setSelectionRange(start, end);
      }
    }
  }

  // The answer has field errors. Do not replace the form: that would also
  // empty a chosen file and move the cursor. Copy only the error lists,
  // and the attributes that tie them to their fields, into this form.
  function showFieldErrors(form, page) {
    const fresh = page.getElementById(form.id);
    if (!fresh) {
      return;
    }
    form.querySelectorAll(".errorlist").forEach(function (list) {
      list.remove();
    });
    for (const field of form.elements) {
      const twin = field.id && page.getElementById(field.id);
      if (!twin) {
        continue;
      }
      // aria-invalid makes screen readers say "invalid" and site.css draw
      // the red edge; aria-describedby points at the error list.
      for (const name of ["aria-invalid", "aria-describedby"]) {
        if (twin.hasAttribute(name)) {
          field.setAttribute(name, twin.getAttribute(name));
        } else {
          field.removeAttribute(name);
        }
      }
    }
    fresh.querySelectorAll(".errorlist").forEach(function (list) {
      // Django gives a field's list the id "<field id>_error". A list
      // without an id holds errors about the whole form; it goes on top.
      const field = list.id && document.getElementById(list.id.replace(/_error$/, ""));
      if (field) {
        field.closest(".field").append(list);
      } else {
        form.prepend(list);
      }
    });
  }

  // --- Listening -----------------------------------------------------------
  //
  // The listeners sit on the whole document, not on each form, so they
  // keep working for forms that a swap puts on the page later.

  // A key in a text field: wait for the typing to stop.
  document.addEventListener("input", function (event) {
    const field = event.target;
    const form = autosaveForm(field);
    if (!form || !TYPED.includes(field.type)) {
      return;
    }
    // A quantity of "" or "-" is half typed: wait for a valid number.
    if (field.type === "number" && !field.checkValidity()) {
      clearTimeout(stateOf(form).timer);
      return;
    }
    sendLater(form);
  });

  // A choice made, or a text field left: send at once.
  document.addEventListener("change", function (event) {
    const field = event.target;
    const form = autosaveForm(field);
    if (!form) {
      return;
    }
    if (field.type === "number" && !field.checkValidity()) {
      return;
    }
    send(form);
  });

  // --- Focus across a reload ------------------------------------------------
  //
  // A filter form loads a new page, and the cursor would be lost while the
  // visitor is still typing in the search box. We note the field before
  // sending and put the cursor back at the end of it on the new page.

  function rememberFocus() {
    const field = document.activeElement;
    if (field && field.id) {
      sessionStorage.setItem("autosave-focus", location.pathname + "#" + field.id);
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const saved = sessionStorage.getItem("autosave-focus");
    sessionStorage.removeItem("autosave-focus");
    if (!saved || !saved.startsWith(location.pathname + "#")) {
      return;
    }
    const field = document.getElementById(saved.slice(saved.indexOf("#") + 1));
    if (field) {
      field.focus();
      try {
        field.setSelectionRange(field.value.length, field.value.length);
      } catch (error) {
        // Selects and number fields have no cursor position.
      }
    }
  });
})();
