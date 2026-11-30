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

  // Run `action` when the form is submitted. The button is disabled while
  // the request is on its way, so a double click cannot send it twice.
  // The rating also sends itself (see the end of this file); a change made
  // while a request is away waits, and goes out when that one is back.
  function onSubmit(form, action) {
    if (!form) {
      return; // Visitors who are not logged in have no forms.
    }
    let busy = false;
    let again = false;
    form.addEventListener("submit", async function (event) {
      event.preventDefault(); // we send the form ourselves
      if (busy) {
        again = true;
        return;
      }
      busy = true;
      const button = form.querySelector("button[type=submit]");
      button.disabled = true;
      try {
        await action(button);
      } catch (error) {
        // Also reached when the network is down: fetch() itself throws.
        announce(error.message);
      } finally {
        button.disabled = false;
        busy = false;
        if (again) {
          again = false;
          form.requestSubmit();
        }
      }
    });
  }

  onSubmit(ratingForm, async function () {
    announce("Saving your rating…");
    const data = await postJson(ratingForm, {
      // The select holds text ("4"); the server wants the number 4.
      stars: Number(ratingForm.elements.stars.value),
      review: ratingForm.elements.review.value,
    });
    // toFixed(1) shows one decimal, like the page does: 4 becomes "4.0".
    document.getElementById("rating-summary").textContent =
      "Rated " + data.average.toFixed(1) + " out of 5 (" + data.count + ")";
    announce("Your rating was saved.");
  });

  onSubmit(wishlistForm, async function (button) {
    const data = await postJson(wishlistForm, {});
    button.textContent = data.in_wishlist
      ? "Remove from wishlist"
      : "Add to wishlist";
    announce(data.in_wishlist ? "Added to your wishlist." : "Removed from your wishlist.");
  });

  // The rating saves itself, with no click on Save rating: a new score is
  // sent at once, the review once the typing has stopped for 600 ms (or
  // when the box is left). requestSubmit() runs the submit handler above.
  if (ratingForm) {
    const stars = ratingForm.elements.stars;
    const review = ratingForm.elements.review;
    let timer = null;

    function sendRating() {
      clearTimeout(timer);
      // The server needs a score. Without one, the review waits for it.
      if (stars.value) {
        ratingForm.requestSubmit();
      }
    }

    stars.addEventListener("change", sendRating);
    review.addEventListener("change", sendRating);
    review.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(sendRating, 600);
    });
  }
})();
