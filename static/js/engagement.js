// Rating and wishlist on the product page, without reloading the page.
//
// The page holds two ordinary forms (#rating-form and #wishlist-form). This
// script stops the browser from submitting them, sends the data itself with
// fetch(), then updates the page and announces the result in the live
// region (#engagement-status) so screen readers read it aloud.

(function () {
  "use strict";

  const statusLine = document.getElementById("engagement-status");
  const ratingForm = document.getElementById("rating-form");
  const wishlistForm = document.getElementById("wishlist-form");

  // Write a message into the live region. textContent treats the message
  // as plain text, never as HTML.
  function announce(message) {
    statusLine.textContent = message;
  }

  // A sound from clack.js; "tune" (optional) moves its pitch.
  function sound(name, tune) {
    if (window.Clack) {
      window.Clack.play(name, tune);
    }
  }

  // POST `payload` as JSON to the address in the form's action attribute.
  // Returns the JSON answer; throws an Error with a readable message if the
  // server refused the request.
  async function postJson(form, payload) {
    // Django only accepts a POST that carries the page's CSRF token. The
    // {% csrf_token %} tag put it in a hidden field of the form; we send it
    // in the X-CSRFToken header.
    const token = form.querySelector("[name=csrfmiddlewaretoken]").value;
    const response = await fetch(form.action, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": token },
      body: JSON.stringify(payload),
    });

    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      // The answer was not JSON (an error page, for example); data stays {}.
    }
    // response.ok is true for the 200-299 status codes.
    if (!response.ok) {
      throw new Error(data.error || "Something went wrong. Please try again.");
    }
    return data;
  }

  // Run `action` when the form is submitted. A submit while the request
  // is still on its way is ignored, so a double click cannot send it
  // twice (or switch the heart on and straight off again). The button is
  // not disabled for that: a disabled button loses the keyboard focus.
  function onSubmit(form, action) {
    if (!form) {
      return; // Visitors who are not logged in have no forms.
    }
    let busy = false;
    form.addEventListener("submit", async function (event) {
      event.preventDefault(); // we send the form ourselves
      if (busy) {
        return;
      }
      busy = true;
      const button = form.querySelector("button[type=submit]");
      try {
        await action(button);
      } catch (error) {
        // Also reached when the network is down: fetch() itself throws.
        announce(error.message);
        sound("error");
      } finally {
        busy = false;
      }
    });
  }

  onSubmit(ratingForm, async function () {
    announce("Saving your rating…");
    const sent = {
      // The field holds text ("3.5"); the server wants the number 3.5.
      stars: Number(ratingForm.elements.stars.value),
      review: ratingForm.elements.review.value,
    };
    const data = await postJson(ratingForm, sent);
    // The average as stars (rounded to the nearest half) and as words.
    // toFixed(1) shows one decimal, like the page does: 4 becomes "4.0".
    const summary = document.getElementById("rating-summary");
    summary.querySelector(".stars").dataset.halves = Math.round(data.average * 2);
    summary.querySelector(".rating-words").textContent =
      "Rated " + data.average.toFixed(1) + " out of 5 (" + data.count + ")";
    // The save worked, so the stars and words just sent are now stored
    // (the server trims the spaces around the words, as trim() does).
    showReview(sent.stars, sent.review.trim());
    announce("Your rating was saved.");
    sound("saved");
  });

  // The months as Django's "j M Y" date writes them (6 Dec 2026).
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  // Put the user's saved review in the list of reviews, or update it
  // there, without reloading. A rating with no words is taken out of the
  // list. Every value goes in with textContent: plain text, never HTML.
  function showReview(stars, text) {
    const section = document.getElementById("reviews");
    const template = document.getElementById("review-template");
    if (!section || !template) {
      return;
    }
    // The user's own review, if the list already has it. (querySelector
    // does not look inside the <template>, so that copy is not found.)
    let item = section.querySelector("[data-review-mine]");
    if (!text) {
      if (item) {
        item.remove();
      }
    } else {
      if (!item) {
        // A first review: a copy of the empty one, which already holds
        // the user's name, at the top of the list, dated today. An edit
        // keeps the date the review was first written, like the server.
        item = template.content.firstElementChild.cloneNode(true);
        const now = new Date();
        const date = item.querySelector(".review-date");
        date.textContent = now.getDate() + " " + MONTHS[now.getMonth()] + " " + now.getFullYear();
        date.setAttribute("datetime", now.toISOString());
        section.querySelector("[data-review-list]").prepend(item);
      }
      item.querySelector(".stars").dataset.halves = Math.round(stars * 2);
      // String(4) is "4" and String(3.5) is "3.5", as the page writes them.
      item.querySelector(".review-stars-words").textContent = stars + " out of 5";
      item.querySelector(".review-text").textContent = text;
      item.classList.add("review-fresh");
    }
    // "No written reviews yet" shows only while the list is empty.
    section.querySelector("[data-reviews-empty]").hidden =
      section.querySelector(".review") !== null;
  }

  onSubmit(wishlistForm, async function (button) {
    const data = await postJson(wishlistForm, {});
    // The heart: aria-pressed fills it (site.css) and tells screen readers
    // it is saved; the label and the pointer's tooltip say the next action.
    const label = data.in_wishlist ? "Remove from wishlist" : "Save to wishlist";
    button.setAttribute("aria-pressed", String(data.in_wishlist));
    button.setAttribute("aria-label", label);
    button.title = label;
    announce(data.in_wishlist ? "Added to your wishlist." : "Removed from your wishlist.");
    // Two notes as the heart fills (rising) or empties (falling).
    sound(data.in_wishlist ? "like" : "unlike");
  });

  // --- The stars -----------------------------------------------------------
  //
  // The score is counted in half stars, 1 to 10 (3.5 stars = 7), so every
  // step is a whole number. The stars only choose a score; "Submit rating"
  // sends it together with the review.
  if (ratingForm) {
    const slider = ratingForm.querySelector(".star-input");
    const stars = slider.querySelector(".stars");
    const field = ratingForm.elements.stars;  // the value that is sent
    const submit = ratingForm.querySelector("button[type=submit]");
    let chosen = Math.round(Number(field.value) * 2);  // 0: nothing yet

    // Fill the stars to a number of half stars (CSS does the drawing).
    function show(halves) {
      stars.dataset.halves = halves;
    }

    // Choose a score: fill the field, the stars and what screen readers say.
    function choose(halves) {
      chosen = Math.min(10, Math.max(1, halves));
      field.value = chosen / 2;
      show(chosen);
      slider.setAttribute("aria-valuenow", chosen / 2);
      slider.setAttribute("aria-valuetext", chosen / 2 + " out of 5 stars");
      submit.disabled = false;
    }

    // The half star under the pointer: the stars row is 5 stars wide, so
    // the share of its width times 10 is a count of half stars. Math.ceil
    // makes the left half of the third star 5 (2.5) and its right half 6.
    function halvesAt(event) {
      const box = stars.getBoundingClientRect();
      return Math.ceil(((event.clientX - box.left) / box.width) * 10);
    }

    if (chosen) {
      choose(chosen);
    } else {
      submit.disabled = true;  // nothing to send until a star is chosen
    }

    // Pointer: a preview while hovering, the choice on click.
    slider.addEventListener("pointermove", function (event) {
      show(Math.min(10, Math.max(1, halvesAt(event))));
    });
    slider.addEventListener("pointerleave", function () {
      show(chosen);
    });
    // A tick for the chosen score, higher for a higher score: half a star
    // is the lowest (0.86 of the cap's pitch), five stars the highest (1.4).
    function tick() {
      sound("cap", 0.8 + chosen * 0.06);
    }

    slider.addEventListener("click", function (event) {
      choose(halvesAt(event));
      tick();
    });

    // Keyboard, as for any slider: the arrows move half a star, Home and
    // End jump to the ends.
    slider.addEventListener("keydown", function (event) {
      const steps = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 };
      if (event.key in steps) {
        choose((chosen || 0) + steps[event.key]);
      } else if (event.key === "Home") {
        choose(1);
      } else if (event.key === "End") {
        choose(10);
      } else {
        return;  // any other key keeps its usual job (Tab, for example)
      }
      event.preventDefault();  // the arrows would scroll the page
      tick();
    });
  }
})();
