// The calling-code box in front of the checkout's phone field.
//
// The server writes the code of the country the page was sent with, and
// every code as JSON in data-dial-codes (orders/models.py DIAL_CODES is
// the one list of them). This script only changes the box when another
// country is picked, and dims it while the typed number starts with + or
// 00, because such a number is kept as it is. Without JS the box keeps
// the code it was sent with and the server still adds the right one.
(function () {
  "use strict";

  const box = document.querySelector(".phone-input");
  const country = document.getElementById("id_shipping_country");
  if (!box || !country) return;

  const codes = JSON.parse(box.dataset.dialCodes);
  const prefix = box.querySelector(".phone-prefix");
  const input = box.querySelector("input");

  function showCode() {
    prefix.textContent = codes[country.value] || box.dataset.empty;
  }

  function showOverride() {
    const own = /^\s*(\+|00)/.test(input.value);
    box.classList.toggle("phone-own-code", own);
  }

  country.addEventListener("change", showCode);
  input.addEventListener("input", showOverride);
  showCode();
  showOverride();
})();
