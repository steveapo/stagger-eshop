// shop.js: opens the filters of the shop page on a wide screen. The page
// works without it: the filters open with a click.
//
// Sending the filters when they change is done by autosave.js, because the
// form has the data-autosave attribute. It covers the sort menu too.
(function () {
  'use strict';

  // On a wide screen the filters stand in a column beside the products,
  // and the stylesheet already shows them there. This line is for an older
  // browser that does not know that rule, and it tells screen readers the
  // filters are open. On a phone they stay folded until the visitor opens
  // them. 992px is the width where the stylesheet makes the two columns.
  var filters = document.querySelector('[data-filters]');
  if (window.matchMedia('(min-width: 992px)').matches) {
    filters.open = true;
  }
}());
