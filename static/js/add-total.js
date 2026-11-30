// add-total.js: "Total €269.70" beside the quantity of an Add to cart form.
//
// The form's .add-total line carries the unit price in data-unit-price.
// When the quantity changes, the line shows unit price × quantity. The
// line is a live region, so it is updated on "change" (the field left or
// an arrow clicked) and half a second after the typing stops, not on
// every key, or a screen reader would read out each half-typed number.

(function () {
  "use strict";

  // Euros the way the site writes them: €89.90.
  const euros = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });
  const TYPING_DELAY = 500;

  document.querySelectorAll(".add-total[data-unit-price]").forEach(function (line) {
    const field = line.closest("form").elements.quantity;
    // In cents, so 89.90 × 3 is exactly 26970 and no rounding error shows.
    const unitCents = Math.round(Number(line.dataset.unitPrice) * 100);
    let timer = null;

    function update() {
      clearTimeout(timer);
      const typed = Number(field.value);
      // Empty or not a number: keep the last good total.
      if (field.value === "" || !Number.isFinite(typed)) {
        return;
      }
      // Kept between the field's own min and max (the stock).
      const quantity = Math.min(Number(field.max), Math.max(Number(field.min), Math.round(typed)));
      line.textContent = "Total " + euros.format((unitCents * quantity) / 100);
    }

    update();
    field.addEventListener("change", update);
    field.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(update, TYPING_DELAY);
    });
  });
})();
