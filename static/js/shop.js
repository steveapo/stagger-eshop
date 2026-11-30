// shop.js: two small helps for the shop page. The page works without it:
// the filters open with a click, and the Apply button sends the form.
(function () {
  'use strict';

  // On a wide screen the filters stand in a column beside the products,
  // so show them. On a phone they stay folded until the visitor opens them.
  // 992px is the width where the stylesheet makes the two columns.
  var filters = document.querySelector('[data-filters]');
  if (window.matchMedia('(min-width: 992px)').matches) {
    filters.open = true;
  }

  // A new sort order sends the form at once. requestSubmit() does what a
  // click on the Apply button does, so every chosen filter goes along.
  var sort = document.getElementById('id_sort');
  sort.addEventListener('change', function () {
    sort.form.requestSubmit();
  });
}());
