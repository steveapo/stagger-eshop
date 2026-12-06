// orderpath.js: the road and the truck of the delivery path on an order page.
// The steps are already in the page as an ordered list (orders/tracking.py,
// templates/orders/_delivery_path.html); CSS lays them out, in a snake of two
// rows on a wide column and in one column on a narrow one. This script draws
// one winding road through the dots of the steps, paints the part already
// travelled in blue, and drives the truck from the step before to the
// current one, turned along the road. Only transform and opacity move;
// with "reduce motion" the truck is simply put at its step.
(function () {
  'use strict';

  var box = document.querySelector('.path');
  if (!box) { return; }

  var NS = 'http://www.w3.org/2000/svg';
  var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var art = box.querySelector('.path-art');
  var top = box.querySelector('.path-truck');
  var nodes = [].slice.call(box.querySelectorAll('.path-node'));
  var current = parseInt(box.getAttribute('data-current'), 10) || 0;
  var cancelled = box.classList.contains('is-cancelled');

  function el(name, cls) {
    var e = document.createElementNS(NS, name);
    if (cls) { e.setAttribute('class', cls); }
    return e;
  }

  // ---- The road ------------------------------------------------------------
  // The centre of every dot, in the box's own pixels.
  function centres() {
    var b = box.getBoundingClientRect();
    return nodes.map(function (n) {
      var r = n.getBoundingClientRect();
      return [r.left + r.width / 2 - b.left, r.top + r.height / 2 - b.top];
    });
  }

  function xy(p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }

  // One curve from p to q. Along a row the road wanders a little up and
  // down, like a line drawn by hand; down a column it wanders left and
  // right. Where the snake turns back (the next dot straight below) it
  // swings out in a U past the side of the box.
  function leg(p, q, k, vertical) {
    var dx = q[0] - p[0];
    var dy = q[1] - p[1];
    var w = (k % 2 ? 1 : -1) * 5; // the wander, one way then the other
    var c1, c2;
    if (vertical) {
      c1 = [p[0] + w, p[1] + dy / 3];
      c2 = [q[0] - w, q[1] - dy / 3];
    } else if (Math.abs(dx) < Math.abs(dy)) {
      // A cubic with both handles out by "out" swings out three quarters of
      // that: just inside the edge of the box, clear of the names.
      var right = p[0] > box.clientWidth / 2;
      var out = (right ? box.clientWidth - 6 - p[0] : 6 - p[0]) / 0.75;
      c1 = [p[0] + out, p[1]];
      c2 = [q[0] + out, q[1]];
    } else {
      c1 = [p[0] + dx / 3, p[1] + w];
      c2 = [q[0] - dx / 3, q[1] - w];
    }
    return 'C' + xy(c1) + ' ' + xy(c2) + ' ' + xy(q);
  }

  var road, done, last, measure, truck, legs, start;

  function build() {
    var pts = centres();
    var vertical = Math.abs(pts[1][0] - pts[0][0]) < 4;
    start = 'M' + xy(pts[0]);
    legs = [];
    for (var k = 1; k < pts.length; k++) { legs.push(leg(pts[k - 1], pts[k], k, vertical)); }
    art.innerHTML = '';
    // A pale band for the road, a dashed line down its middle, then the
    // blue of the way travelled: up to the step before, and the last leg
    // on its own so it can light up when the truck gets there.
    road = el('path', 'road-band');
    var centre = el('path', 'road-line');
    road.setAttribute('d', start + legs.join(''));
    centre.setAttribute('d', start + legs.join(''));
    done = el('path', 'road-done');
    done.setAttribute('d', start + legs.slice(0, Math.max(0, current - 1)).join(''));
    last = el('path', 'road-done road-last');
    last.setAttribute('d', current ? 'M' + xy(pts[current - 1]) + legs[current - 1] : 'M0 0');
    measure = el('path');
    measure.setAttribute('visibility', 'hidden');
    [road, centre, done, last, measure].forEach(function (p) { art.appendChild(p); });
  }

  // How far along the road the dot of a step is. A cancelled order's truck
  // has pulled over just short of its step, so the cross on the dot shows.
  function lengthTo(step) {
    measure.setAttribute('d', start + legs.slice(0, step).join(''));
    var at = measure.getTotalLength();
    return cancelled && step === current ? Math.max(0, at - 34) : at;
  }

  // ---- The truck -----------------------------------------------------------
  // The truck of the site's drawings seen from the side, nose to the right,
  // its wheels standing on y = 0 and the dot showing between them. The
  // grey box, the blue cab and the blue stripe are those of the old map.
  function wheel(x) {
    return '<g transform="translate(' + x + ' -3.5)"><g class="wheel">' +
      '<circle class="tyre" r="4.5"/><circle class="hub" r="1.6"/>' +
      '<path class="spoke" d="M-3.4 0H3.4M0 -3.4V3.4"/></g></g>';
  }

  function drawTruck() {
    truck = el('g', 'truck');
    truck.innerHTML =
      '<g class="truck-body">' +
        '<rect class="cargo" x="-22" y="-27" width="28" height="19" rx="1.5"/>' +
        '<rect class="stripe" x="-20" y="-15" width="24" height="2.5"/>' +
        '<path class="cab" d="M7.5 -8V-21H15.5L20.5 -14V-8Z"/>' +
        '<path class="glass" d="M10 -19.5H14.8L18 -15H10Z"/>' +
      '</g>' + wheel(-13) + wheel(12);
    top.innerHTML = '';
    top.appendChild(truck);
  }

  // Put the truck at a length along the road, turned along it. A truck
  // heading left (or straight down) would stand on its roof, so it is
  // mirrored over its own length: then its roof stays up (or on the left).
  function show(at) {
    var total = road.getTotalLength();
    var a = road.getPointAtLength(Math.max(0, Math.min(total, at)));
    var b = road.getPointAtLength(Math.min(total, at + 1));
    if (at + 1 > total) { b = a; a = road.getPointAtLength(total - 1); }
    var angle = Math.atan2(b.y - a.y, b.x - a.x);
    var upX = Math.sin(angle);
    var upY = -Math.cos(angle);
    var flip = upY > 0.3 || (upY > -0.3 && upX > 0);
    var p = road.getPointAtLength(Math.max(0, Math.min(total, at)));
    // A CSS transform on an SVG shape counts in the drawing's own units,
    // here the same as pixels.
    truck.style.transform = 'translate(' + p.x.toFixed(1) + 'px, ' + p.y.toFixed(1) + 'px) ' +
      'rotate(' + (angle * 180 / Math.PI).toFixed(1) + 'deg) scale(1.25' + (flip ? ', -1.25)' : ')');
  }

  // ---- Drive -----------------------------------------------------------------
  var driving = false;

  function arrive() {
    driving = false;
    truck.classList.remove('driving');
    box.classList.add('is-arrived');
  }

  function drive() {
    var to = lengthTo(current);
    var from = current ? lengthTo(current - 1) : to;
    if (calm || cancelled || from === to) {
      show(to);
      arrive();
      return;
    }
    var duration = Math.min(2600, Math.max(1100, (to - from) * 9));
    var started = null;
    driving = true;
    show(from);
    truck.classList.add('driving');
    function frame(time) {
      if (!driving) { return; }
      if (started === null) { started = time; }
      var f = Math.min(1, (time - started) / duration);
      // Eased like a sine wave: it pulls away and slows to a stop.
      show(from + (to - from) * (0.5 - Math.cos(f * Math.PI) / 2));
      if (f < 1) { window.requestAnimationFrame(frame); } else { arrive(); }
    }
    // A short pause first, so the eye finds the truck before it moves.
    window.setTimeout(function () { window.requestAnimationFrame(frame); }, 450);
  }

  build();
  drawTruck();
  box.classList.add('has-road');
  drive();

  // When the column changes size (a turned phone, a wider window) the dots
  // move: draw the road again and put the truck at its step.
  if (window.ResizeObserver) {
    var width = box.clientWidth;
    new window.ResizeObserver(function () {
      if (box.clientWidth === width) { return; }
      width = box.clientWidth;
      build();
      if (driving) { arrive(); }
      show(lengthTo(current));
    }).observe(box);
  }
}());
