// pictures.js: gives each product its drawing, on the shop page, on the
// page of one product and in the row of suggestions. Without it every
// product keeps the stand-in picture it has. It needs iso.js loaded first.
(function () {
  'use strict';

  // Each line pairs the start of a product's address name (its slug)
  // with a drawing of iso.js.
  var DRAWINGS = [
    ['grip', 'grip'], ['bar', 'bar'], ['step', 'step'], ['arc', 'arc'],
    ['reach', 'reach'], ['shell', 'shell'], ['front', 'front'],
    ['wrist-rest', 'rest'], ['magnetic-switches', 'magswitch'],
    ['keycap-puller', 'puller'], ['travel-case', 'travelcase'],
    ['desk-mat', 'mat'], ['field-work', 'split'], ['field-60', 'keyboard'],
    ['usb-c-cable', 'cable'], ['movement-set', 'grip']
  ];

  // Swap the stand-in picture of a product for its drawing. A product
  // with no line above keeps the picture it has.
  var pictures = document.querySelectorAll('[data-product]');
  Array.prototype.forEach.call(pictures, function (picture) {
    var slug = picture.getAttribute('data-product');
    DRAWINGS.forEach(function (pair) {
      if (slug.indexOf(pair[0]) === 0) {
        var box = document.createElement('span');
        // The drawing takes the classes of the picture it replaces, so
        // it gets the same size and frame.
        box.className = picture.querySelector('img').className || 'product-picture';
        box.setAttribute('data-iso', pair[1]);
        // The part of the keyboard drawing to show: left, top, width, height.
        box.setAttribute('data-view', '-160 -95 590 425');
        picture.replaceWith(box);
      }
    });
  });
  // iso.js fills every element that carries data-iso.
  window.Iso.mount();
}());
