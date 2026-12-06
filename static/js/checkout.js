// Helpers for the checkout form. Every one only makes typing easier: the
// server (orders/forms.py) does the same checks and clean-up, so without
// this script the form still works.
//
// 1. The calling-code box in front of the phone field follows the country.
// 2. An error under a field goes away as soon as that field is changed.
// 3. The expiry date gets its slash by itself: 0925 shows as 09/25.
// 4. The card number is grouped (4 4 4 4, Amex 4 6 5) and stops at the
//    brand's length.
// 5. "Fill demo data" fills the whole form with made-up details.
(function () {
  "use strict";

  const form = document.querySelector(".checkout-form");
  if (!form) return;
  const field = (name) => document.getElementById("id_" + name);

  // Changing a value with a script fires no event; these let the other
  // helpers (and anything else listening) react as if it was typed.
  function setValue(input, value) {
    input.value = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // 1. The calling code ------------------------------------------------------
  // The server writes the code of the country the page was sent with, and
  // every code as JSON in data-dial-codes (DIAL_CODES in orders/models.py).
  // While the number starts with + or 00 it is kept as typed: the box is
  // crossed out.
  const box = form.querySelector(".phone-input");
  const country = field("shipping_country");
  if (box && country) {
    const codes = JSON.parse(box.dataset.dialCodes);
    const prefix = box.querySelector(".phone-prefix");
    const phone = box.querySelector("input");
    const showCode = () => {
      prefix.textContent = codes[country.value] || box.dataset.empty;
    };
    const showOwnCode = () => {
      box.classList.toggle("phone-own-code", /^\s*(\+|00)/.test(phone.value));
    };
    country.addEventListener("change", showCode);
    phone.addEventListener("input", showOwnCode);
    showCode();
    showOwnCode();
  }

  // 2. Old errors go away once the field is changed ----------------------
  // Without this, "This field is required." stayed next to a box the
  // person had since filled in, until the next time the form was sent.
  function clearError(event) {
    const input = event.target;
    const wrap = input.closest(".field");
    const errors = wrap && wrap.querySelector(".errorlist");
    if (!errors) return;
    errors.remove();
    input.removeAttribute("aria-invalid");
    const ids = (input.getAttribute("aria-describedby") || "")
      .split(" ").filter((id) => id && id !== input.id + "_error");
    if (ids.length) input.setAttribute("aria-describedby", ids.join(" "));
    else input.removeAttribute("aria-describedby");
  }
  form.addEventListener("input", clearError);
  form.addEventListener("change", clearError);

  // 3. The expiry date -------------------------------------------------------
  // Typing adds the slash after the month; deleting never puts it back, so
  // Backspace goes through it like through any other character. A first
  // digit 2 to 9 can only be a month on its own: 9 becomes 09/.
  const expiry = field("card_expiry");
  if (expiry) {
    expiry.addEventListener("input", function (event) {
      const deleting = (event.inputType || "").startsWith("delete");
      let digits = expiry.value.replace(/\D/g, "");
      // A browser may fill in 09/2025: keep the last two digits of the year.
      if (/^\d{1,2}\s*\/\s*\d{4}$/.test(expiry.value.trim())) {
        digits = digits.slice(0, -4).padStart(2, "0") + digits.slice(-2);
      }
      digits = digits.slice(0, 4);
      if (!deleting && digits.length === 1 && digits > "1") digits = "0" + digits;
      let shown = digits;
      if (digits.length > 2) shown = digits.slice(0, 2) + "/" + digits.slice(2);
      else if (digits.length === 2 && !deleting) shown = digits + "/";
      if (shown !== expiry.value) expiry.value = shown;
    });
  }

  // 4. The card number -----------------------------------------------------
  // The brand comes from the first digits, as in card_brand() in
  // orders/services.py, and so does the most digits it may have
  // (CARD_MAX_DIGITS there). Unknown numbers, like 1234…, take up to 19.
  function cardBrand(digits) {
    if (digits.startsWith("4")) return { most: 16, groups: [4, 4, 4, 4] };
    if (/^3[47]/.test(digits)) return { most: 15, groups: [4, 6, 5] };
    const two = Number(digits.slice(0, 2));
    const four = Number(digits.slice(0, 4));
    if ((two >= 51 && two <= 55) || (four >= 2221 && four <= 2720)) {
      return { most: 16, groups: [4, 4, 4, 4] };
    }
    return { most: 19, groups: [4, 4, 4, 4, 3] };
  }

  function groupDigits(digits, groups) {
    const parts = [];
    let start = 0;
    for (const size of groups) {
      if (start >= digits.length) break;
      parts.push(digits.slice(start, start + size));
      start += size;
    }
    return parts.join(" ");
  }

  const number = field("card_number");
  if (number) {
    // A digit typed into a full number is refused, wherever the caret is.
    number.addEventListener("beforeinput", function (event) {
      if (event.inputType !== "insertText" || number.selectionStart !== number.selectionEnd) return;
      const digits = number.value.replace(/\D/g, "");
      if (digits.length >= cardBrand(digits).most) event.preventDefault();
    });
    number.addEventListener("input", function () {
      // Where the caret is, counted in digits, so it can go back after the
      // same digit once the spaces have moved.
      const caret = number.selectionStart;
      const before = number.value.slice(0, caret).replace(/\D/g, "").length;
      const all = number.value.replace(/\D/g, "");
      const brand = cardBrand(all);
      const digits = all.slice(0, brand.most);  // a 20th digit, or a long paste, is cut
      const shown = groupDigits(digits, brand.groups);
      if (shown === number.value) return;
      number.value = shown;
      let position = 0;
      let seen = 0;
      while (position < shown.length && seen < Math.min(before, digits.length)) {
        if (/\d/.test(shown[position])) seen += 1;
        position += 1;
      }
      number.setSelectionRange(position, position);
    });
  }

  // 5. Fill demo data ------------------------------------------------------
  // The button is in the page hidden, so it is never seen without this
  // script. It replaces whatever is in the form (its help text says so),
  // never sends the form, and says "Demo data filled" to screen readers.
  const demo = form.querySelector("[data-demo-fill]");
  if (demo) {
    demo.hidden = false;
    demo.querySelector("button").addEventListener("click", function () {
      const today = new Date();
      const month = String(today.getMonth() + 1).padStart(2, "0");
      const year = String((today.getFullYear() + 3) % 100).padStart(2, "0");
      const values = {
        shipping_name: "Maria Papadopoulou",
        shipping_line1: "12 Ermou Street",
        shipping_city: "Athens",
        shipping_postcode: "10563",
        shipping_country: "GR",
        shipping_phone: "210 123 4567",
        card_name: "Maria Papadopoulou",
        card_number: "4242 4242 4242 4242",
        card_expiry: month + "/" + year,
        card_cvc: "123",
      };
      for (const [name, value] of Object.entries(values)) {
        const input = field(name);
        if (input) setValue(input, value);
      }
      const status = demo.querySelector("[data-demo-status]");
      status.textContent = "";
      // A moment later, so the same words are read out again on a second click.
      setTimeout(() => { status.textContent = "Demo data filled"; }, 50);
    });
  }
})();
