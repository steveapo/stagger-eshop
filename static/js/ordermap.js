// ordermap.js: the truck on the demo delivery map of an order page.
// The town and the route are already in the page (orders/tracking.py and
// templates/orders/_delivery_map.html). This script draws the warehouse,
// the house and the truck with Iso.block, then drives the truck from
// where it was last time to where it is now, and lets it idle there.
// Only transform and opacity move. With "reduce motion" the truck is
// simply put at its place.
(function () {
  'use strict';

  var svg = document.querySelector('.delivery-map');
  if (!svg || !window.Iso) { return; }

  var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var U = 30; // iso.js draws one unit as 30 plan units; the map uses plan units

  // A plan point at height z, on the screen: the projection of iso.js.
  function pt(x, y, z) {
    return ((x - y) * 0.866).toFixed(1) + ',' + ((x + y) * 0.5 - z).toFixed(1);
  }

  function poly(cls, list) {
    return '<polygon class="' + cls + '" points="' + list.join(' ') + '"/>';
  }

  // A box in plan units (Iso.block counts in its own units).
  function box(x, y, z, w, d, h) {
    return window.Iso.block(x / U, y / U, z / U, w / U, d / U, h / U);
  }

  // ---- The route -----------------------------------------------------------
  // data-route is the list of corners, "x,y x,y ...". at(t) is the point a
  // fraction t of the way along, and the street it is on.
  var route = svg.getAttribute('data-route').split(' ').map(function (pair) {
    return pair.split(',').map(Number);
  });
  var legs = [];
  var total = 0;
  for (var i = 1; i < route.length; i++) {
    var a = route[i - 1];
    var b = route[i];
    var length = Math.abs(b[0] - a[0]) + Math.abs(b[1] - a[1]); // streets are straight
    legs.push({ a: a, b: b, from: total, length: length });
    total += length;
  }

  // The way a leg points: 'x', '-x', 'y' or '-y' on the plan.
  function heading(leg) {
    if (leg.b[0] !== leg.a[0]) { return leg.b[0] > leg.a[0] ? 'x' : '-x'; }
    return leg.b[1] > leg.a[1] ? 'y' : '-y';
  }

  function at(t) {
    var left = Math.min(1, Math.max(0, t)) * total;
    var leg = legs[legs.length - 1];
    for (var k = 0; k < legs.length; k++) {
      if (left <= legs[k].from + legs[k].length) { leg = legs[k]; break; }
    }
    var f = leg.length ? (left - leg.from) / leg.length : 0;
    return {
      x: leg.a[0] + (leg.b[0] - leg.a[0]) * f,
      y: leg.a[1] + (leg.b[1] - leg.a[1]) * f,
      dir: heading(leg)
    };
  }

  // ---- The buildings -------------------------------------------------------
  // The warehouse stands on the block behind the start of every route: a
  // wide shed with a saw-tooth roof and two roller doors facing the street.
  function warehouse() {
    var x = 40, y = 220, w = 44, d = 40, h = 18;
    var roof = '';
    for (var k = 0; k < 3; k++) {
      roof += box(x + 2, y + 3 + k * 12, h, w - 4, 8, 5);
    }
    var doors = [6, 22].map(function (dy) {
      return poly('door', [pt(x + w, y + dy, 0), pt(x + w, y + dy + 12, 0),
        pt(x + w, y + dy + 12, 11), pt(x + w, y + dy, 11)]);
    }).join('');
    return window.Iso.group('building', box(x, y, 0, w, d, h) + roof + doors);
  }

  // The house at the end of the route, in the blue of the site: a small
  // box with a pitched roof, on the corner plot in front of the last
  // corner. A truck stopped at that corner never stands on this plot,
  // whichever way it came, so the house is drawn after it (nearer to us).
  function house(end) {
    var x0 = end[0] + 8, x1 = end[0] + 28, y0 = end[1] + 8, y1 = end[1] + 28;
    var ym = (y0 + y1) / 2, h = 16, top = h + 10;
    return window.Iso.group('building accent',
      box(x0, y0, 0, x1 - x0, y1 - y0, h) +
      poly('face top', [pt(x0, y0, h), pt(x1, y0, h), pt(x1, ym, top), pt(x0, ym, top)]) +
      poly('face right', [pt(x1, y0, h), pt(x1, y1, h), pt(x1, ym, top)]) +
      poly('face left', [pt(x0, y1, h), pt(x1, y1, h), pt(x1, ym, top), pt(x0, ym, top)]) +
      poly('door', [pt(x1 - 8, y1, 0), pt(x1 - 3, y1, 0), pt(x1 - 3, y1, 9), pt(x1 - 8, y1, 9)]));
  }

  // ---- The truck -----------------------------------------------------------
  // Built for each of the four ways it can face, in "truck" units: a runs
  // along the way it drives (front is +a), c across it (+c is the side we
  // see), z up. place() turns (a, c) into plan units for one heading.
  function place(dir, a, c) {
    if (dir === 'x') { return [a, c]; }
    if (dir === '-x') { return [-a, -c]; }
    if (dir === 'y') { return [-c, a]; }
    return [c, -a];
  }

  // The side we see is the one towards the viewer: +y for a truck along x,
  // +x for a truck along y. "near" is the c of that side.
  function nearSide(dir) {
    return { x: 1, '-x': -1, y: -1, '-y': 1 }[dir];
  }

  // A box of the truck from a0 to a1 along, c0 to c1 across.
  function part(dir, a0, a1, c0, c1, z, h) {
    var p = place(dir, a0, c0);
    var q = place(dir, a1, c1);
    var x = Math.min(p[0], q[0]);
    var y = Math.min(p[1], q[1]);
    return box(x, y, z, Math.abs(q[0] - p[0]), Math.abs(q[1] - p[1]), h);
  }

  // A flat shape on the near side of the truck, from (a, z) corners.
  function onSide(dir, cls, c, corners) {
    return poly(cls, corners.map(function (az) {
      var xy = place(dir, az[0], c);
      return pt(xy[0], xy[1], az[1]);
    }));
  }

  // A wheel: a circle drawn upright on the side of the truck. The matrix
  // lays the circle onto that side (its u axis runs along the truck, its
  // v axis straight up), and the inner .wheel group turns inside it.
  function wheel(dir, a, c) {
    var xy = place(dir, a, c);
    var s = pt(xy[0], xy[1], 5).split(',');
    var along = place(dir, 1, 0); // one step forward, on the plan
    var u = [(along[0] - along[1]) * 0.866, (along[0] + along[1]) * 0.5];
    return '<g transform="matrix(' + u[0].toFixed(3) + ' ' + u[1].toFixed(3) + ' 0 -1 ' + s[0] + ' ' + s[1] + ')">' +
      '<g class="wheel"><circle class="tyre" r="5"/><circle class="hub" r="2"/>' +
      '<path class="spoke" d="M-4 0H4M0 -4V4"/></g></g>';
  }

  function truck(dir) {
    var near = nearSide(dir);
    var far = -near;
    // Two wheels on the far side peek out under the body; draw them first.
    var back = wheel(dir, -15, far * 9) + wheel(dir, 12, far * 9);
    var cargo = part(dir, -24, 5, -9, 9, 5, 21);
    var cab = window.Iso.group('accent', part(dir, 6, 19, -8.5, 8.5, 5, 14));
    // Whichever of cargo box and cab is further from us is drawn first.
    var forward = dir === 'x' || dir === 'y';
    var body = forward ? cargo + cab : cab + cargo;
    var details =
      // A blue stripe along the cargo box, and the side window of the cab.
      onSide(dir, 'stripe', near * 9, [[-22, 9], [3, 9], [3, 11], [-22, 11]]) +
      onSide(dir, 'glass', near * 8.5, [[9, 12], [17, 12], [17, 17], [9, 17]]);
    var front = wheel(dir, -15, near * 9) + wheel(dir, 12, near * 9);
    return '<g class="truck-pose" data-dir="' + dir + '">' + shadow(dir) + back +
      '<g class="truck-body">' + body + details + '</g>' + front + '</g>';
  }

  // The truck's patch of shade on the road: its footprint, a little wider
  // on the side away from the light (the light comes from the left, as on
  // every drawing of the site).
  function shadow(dir) {
    return poly('shadow', [[-25, -9], [21, -9], [21, 13], [-25, 13]].map(function (ac) {
      var xy = place(dir, ac[0], ac[1] * nearSide(dir));
      return pt(xy[0], xy[1], 0);
    }));
  }

  // ---- Put it all in the picture -------------------------------------------
  var things = svg.querySelector('.map-things');
  var end = route[route.length - 1];
  var stage = svg.getAttribute('data-stage');
  var endScreen = pt(end[0] + 18, end[1] + 18, 44).split(',');
  things.innerHTML = warehouse() +
    '<g class="truck"><g class="truck-lean">' +
    ['x', '-x', 'y', '-y'].map(truck).join('') + '</g></g>' + house(end) +
    // The small blue tick over the house once the order is delivered.
    (stage === 'delivered'
      ? '<g class="arrived" transform="translate(' + endScreen[0] + ' ' + endScreen[1] + ')">' +
        '<g class="arrived-mark"><circle r="9"/><path d="M-4 0.5l2.6 2.6 5-5.4"/></g></g>'
      : '');
  var dot = svg.querySelector('.truck-dot');
  if (dot) { dot.remove(); }

  var truckEl = things.querySelector('.truck');
  var lean = things.querySelector('.truck-lean');

  function show(t) {
    var here = at(t);
    var s = pt(here.x, here.y, 0).split(',');
    // A CSS transform on an SVG shape counts in the drawing's own units.
    truckEl.style.transform = 'translate(' + s[0] + 'px, ' + s[1] + 'px)';
    if (truckEl.getAttribute('data-dir') !== here.dir) {
      var before = truckEl.getAttribute('data-dir');
      truckEl.setAttribute('data-dir', here.dir);
      if (before) { turn(before, here.dir); }
    }
  }

  // Leaning into a turn: a quick tilt towards the outside of the corner,
  // then back. Which way is outside comes from the two headings.
  var ORDER = ['x', 'y', '-x', '-y']; // a quarter turn clockwise each, seen from above
  function turn(from, to) {
    if (calm || !lean.animate) { return; }
    var right = (ORDER.indexOf(to) - ORDER.indexOf(from) + 4) % 4 === 1;
    var tilt = (right ? -3 : 3) + 'deg';
    lean.animate([{ rotate: '0deg' }, { rotate: tilt }, { rotate: '0deg' }],
      { duration: 520, easing: 'ease-in-out' });
  }

  // ---- Drive ---------------------------------------------------------------
  // The truck starts where this browser last saw it for this order (or at
  // the warehouse the first time) and drives to where it is now.
  var goal = parseFloat(svg.getAttribute('data-progress')) || 0;
  var key = 'stagger-truck-' + svg.getAttribute('data-order');
  var from = 0;
  try {
    from = parseFloat(window.localStorage.getItem(key)) || 0;
    window.localStorage.setItem(key, goal);
  } catch (error) {
    from = 0; // storage switched off: start at the warehouse
  }
  if (from > goal) { from = 0; }

  function arrive() {
    truckEl.classList.remove('driving');
    truckEl.classList.add('settle');
    svg.classList.add('is-arrived');
  }

  if (calm || goal === from) {
    show(goal);
    svg.classList.add('is-arrived');
    return;
  }

  // Longer drives take longer, from about one second to three.
  var duration = Math.min(3200, Math.max(1000, (goal - from) * 3600));
  var started = null;
  show(from);
  truckEl.classList.add('driving');

  function frame(time) {
    if (started === null) { started = time; }
    var f = Math.min(1, (time - started) / duration);
    // Ease in and out like a sine wave: it pulls away and slows to a stop.
    show(from + (goal - from) * (0.5 - Math.cos(f * Math.PI) / 2));
    if (f < 1) {
      requestAnimationFrame(frame);
    } else {
      arrive();
    }
  }
  // A short pause first, so the eye finds the truck before it moves.
  setTimeout(function () { requestAnimationFrame(frame); }, 450);
}());
