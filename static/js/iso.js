// iso.js: draws the isometric pictures as SVG, from simple boxes.
// It only builds the drawing. Colours live in the stylesheet, and
// movement lives in motion.js.
(function () {
  'use strict';

  var U = 30;       // pixels for one key width
  var COS = 0.866;  // cos 30 degrees
  var SIN = 0.5;    // sin 30 degrees
  var DEPTH = 5;    // the keyboard is five rows deep
  var TILT = 0;     // slope of the keyboard; 0 means "draw flat"

  // Turn a point in space (x to the right, y towards us, z up) into a
  // point on the flat screen. This one formula makes the isometric look.
  // With a TILT, a point is raised more the further it is from the front
  // edge, which turns a flat slab into a wedge.
  function xy(x, y, z) {
    return [(x - y) * COS * U, ((x + y) * SIN - z - (DEPTH - y) * TILT) * U];
  }

  // The same point as text, ready for an SVG "points" attribute.
  function p(x, y, z) {
    var a = xy(x, y, z);
    return a[0].toFixed(1) + ',' + a[1].toFixed(1);
  }

  function poly(cls, points) {
    return '<polygon class="' + cls + '" points="' + points.join(' ') + '"/>';
  }

  function group(cls, inner, attrs) {
    return '<g class="' + cls + '"' + (attrs || '') + '>' + inner + '</g>';
  }

  // A box drawn as the three faces we can see: left, right and top.
  // "inset" makes the top smaller than the base, which gives a keycap
  // its sloped sides.
  function block(x, y, z, w, d, h, inset) {
    var i = inset || 0;
    var t = z + h;
    var x2 = x + w;
    var y2 = y + d;
    return poly('face left', [p(x, y2, z), p(x2, y2, z), p(x2 - i, y2 - i, t), p(x + i, y2 - i, t)]) +
      poly('face right', [p(x2, y, z), p(x2, y2, z), p(x2 - i, y2 - i, t), p(x2 - i, y + i, t)]) +
      poly('face top', [p(x + i, y + i, t), p(x2 - i, y + i, t), p(x2 - i, y2 - i, t), p(x + i, y2 - i, t)]);
  }

  // A flat four-sided mark lying at height z, such as a hole or a sensor.
  function flat(cls, x, y, z, w, d) {
    return poly(cls, [p(x, y, z), p(x + w, y, z), p(x + w, y + d, z), p(x, y + d, z)]);
  }

  // A letter lying flat on top of a key. The matrix tilts the text so
  // it follows the top face.
  function legend(cx, cy, z, text) {
    var c = xy(cx, cy, z);
    var cls = text.length > 1 ? 'legend small' : 'legend';
    return '<text class="' + cls + '" text-anchor="middle" dy="0.35em" transform="matrix(0.866 0.5 -0.866 0.5 ' +
      c[0].toFixed(1) + ' ' + c[1].toFixed(1) + ')">' + text.replace('<', '&lt;') + '</text>';
  }

  // One key of a keyboard drawing (Field 60 and Field Work both use it):
  // a cap w keys wide in row r, standing at height z, with its letter.
  // "extra" is drawn between the cap and the letter (the dish of a Field
  // 60 key); "attrs" are attributes for the group. The cap sits in a
  // .press group inside a .key group: .key is what clack.js and motion.js
  // look for, and .press is the part site.css sinks.
  function key(x, r, z, w, label, accent, extra, attrs) {
    return group('key' + (accent ? ' accent' : ''), group('press',
      block(x + 0.04, r + 0.04, z, w - 0.08, 0.92, 0.4, 0.11) + (extra || '') +
      legend(x + w / 2, r + 0.48, z + 0.4, label)), attrs);
  }

  // ---- The keyboard: "Field 60" --------------------------------------

  // Each key: [label, code of the real key, width]. The code is what the
  // browser reports in a keydown event, so typing can press the drawing.
  // The widths are those of a real 60% keyboard: every row is 15 wide.
  function letters(text) {
    return text.split('').map(function (ch) { return [ch, 'Key' + ch, 1]; });
  }
  var ROWS = [
    [['esc', 'Escape', 1]]
      .concat('1234567890'.split('').map(function (ch) { return [ch, 'Digit' + ch, 1]; }))
      .concat([['-', 'Minus', 1], ['=', 'Equal', 1], ['back', 'Backspace', 2]]),
    [['tab', 'Tab', 1.5]].concat(letters('QWERTYUIOP'))
      .concat([['[', 'BracketLeft', 1], [']', 'BracketRight', 1], ['\\', 'Backslash', 1.5]]),
    [['caps', 'CapsLock', 1.75]].concat(letters('ASDFGHJKL'))
      .concat([[';', 'Semicolon', 1], ['\'', 'Quote', 1], ['enter', 'Enter', 2.25]]),
    [['shift', 'ShiftLeft', 2.25]].concat(letters('ZXCVBNM'))
      .concat([[',', 'Comma', 1], ['.', 'Period', 1], ['/', 'Slash', 1], ['shift', 'ShiftRight', 2.75]]),
    // The space bar is split in three: two space keys, one for each
    // thumb, and an extra key between them.
    [['ctrl', 'ControlLeft', 1.25], ['win', 'MetaLeft', 1.25], ['alt', 'AltLeft', 1.25],
      ['', 'Space', 2.25], ['fn', 'FnMiddle', 1.25], ['', 'Space', 2.75],
      ['alt', 'AltRight', 1.25], ['fn', 'Fn', 1.25], ['menu', 'ContextMenu', 1.25], ['ctrl', 'ControlRight', 1.25]]
  ];
  var WIDE = 15;      // width of the key field
  var RIM = 0.3;      // the case is this much larger on every side
  var FRONT = 0.42;   // height of the case at its front edge
  var SLOPE = 0.09;   // how much the top rises for each row (about 5 degrees)
  var ACCENT = { KeyW: 1, KeyA: 1, KeyS: 1, KeyD: 1 }; // the movement keys are blue

  // The colour of the light under a key, as a hue on the colour wheel.
  // It changes from left to right: cyan, then blue, then violet.
  function hueAt(cx) {
    return Math.round(195 + cx / WIDE * 95);
  }

  // Call fn once for every key, with its row and its left edge.
  function eachKey(fn) {
    return ROWS.map(function (keys, r) {
      var x = 0;
      return keys.map(function (key) {
        var out = fn(key, r, x, x + key[2] / 2);
        x += key[2];
        return out;
      }).join('');
    }).join('');
  }

  // The case is a wedge: flat underneath, sloped on top. The points on
  // the ground are made with the tilt switched off.
  function caseBody() {
    var a = -RIM;
    var b = WIDE + RIM;
    var c = DEPTH + RIM;
    TILT = 0;
    var g = [p(a, c, 0), p(b, c, 0), p(b, a, 0)]; // three ground corners
    // The shadow on the desk, a little to the right of the case.
    var shadow = poly('shadow', [p(a + 0.5, c + 0.5, 0), p(b + 0.9, c + 0.5, 0), p(b + 0.9, a + 0.5, 0), p(b, a, 0), p(b, c, 0), p(a, c, 0)]);
    TILT = SLOPE;
    return shadow + group('case',
      poly('face left', [g[0], g[1], p(b, c, FRONT), p(a, c, FRONT)]) +
      poly('face right', [g[2], g[1], p(b, c, FRONT), p(b, a, FRONT)]) +
      poly('face top', [p(a, a, FRONT), p(b, a, FRONT), p(b, c, FRONT), p(a, c, FRONT)]) +
      // The tray inside, where the other layers sit.
      flat('recess', 0, 0, FRONT, WIDE, DEPTH));
  }

  // Labels beside the drawing. Each one moves with the layer it names.
  function notes() {
    var list = [
      ['lift-cap', 0.95, 'Keycaps, double-shot PBT'],
      ['lift-switch', 0.68, 'Magnetic switches'],
      ['lift-plate', 0.53, 'Plate, on soft mounts'],
      ['lift-board', 0.46, 'Sensor board, with the LEDs'],
      ['', 0.2, 'Case, aluminium']
    ];
    var endX = xy(WIDE + RIM, -RIM, 0)[0] + 14; // just right of the widest point
    return list.map(function (note) {
      var from = xy(WIDE - 0.1, 4.5, note[1]);
      return group('note ' + note[0],
        '<line x1="' + from[0].toFixed(1) + '" y1="' + from[1].toFixed(1) + '" x2="' + endX.toFixed(1) + '" y2="' + from[1].toFixed(1) + '"/>' +
        '<circle cx="' + from[0].toFixed(1) + '" cy="' + from[1].toFixed(1) + '" r="1.8"/>' +
        '<text x="' + (endX + 6).toFixed(1) + '" y="' + from[1].toFixed(1) + '" dy="0.35em">' + note[2] + '</text>');
    }).join('');
  }

  // The keyboard is drawn layer by layer, from the desk upwards. Inside
  // a layer the far rows come first, so nearer things cover them.
  function keyboard(view) {
    var body = caseBody(); // also switches the tilt on for what follows

    // The sensor board: a thin sheet. Under each key it carries one
    // magnetic sensor and, just behind it, one LED.
    var board = group('board lift-board',
      block(0, 0, FRONT + 0.01, WIDE, DEPTH, 0.04) +
      eachKey(function (key, r, x, cx) {
        return flat('sensor', cx - 0.13, r + 0.42, FRONT + 0.05, 0.26, 0.26) +
          group('led', flat('', cx - 0.09, r + 0.14, FRONT + 0.05, 0.18, 0.18), ' data-hue="' + hueAt(cx) + '"');
      }));

    // The plate: a sheet with one square hole for each switch.
    var plate = group('plate lift-plate',
      block(0, 0, FRONT + 0.08, WIDE, DEPTH, 0.05) +
      eachKey(function (key, r, x, cx) { return flat('hole', cx - 0.3, r + 0.2, FRONT + 0.13, 0.6, 0.6); }));

    // The switches: lower housing, upper housing, and the blue stem
    // that holds the magnet.
    var z = FRONT + 0.13;
    var switches = group('switches lift-switch', eachKey(function (key, r, x, cx) {
      return block(cx - 0.31, r + 0.19, z, 0.62, 0.62, 0.18) +
        block(cx - 0.26, r + 0.24, z + 0.18, 0.52, 0.52, 0.13, 0.04) +
        group('accent', block(cx - 0.09, r + 0.41, z + 0.31, 0.18, 0.18, 0.1));
    }));

    // The keycaps. Each one is its own group, so it can be pressed.
    var zc = FRONT + 0.3;
    var caps = group('caps lift-cap', eachKey(function (k, r, x, cx) {
      var w = k[2];
      return key(x, r, zc, w, k[0], ACCENT[k[1]],
        // The shallow dish your finger rests in.
        flat('dish', x + 0.22, r + 0.2, zc + 0.4, w - 0.44, 0.56),
        ' data-code="' + k[1] + '" data-x="' + cx + '" data-y="' + r + '"');
    }));

    var labels = group('notes', notes());
    TILT = 0; // back to flat for every other drawing

    return '<svg class="iso" viewBox="' + (view || '-160 -215 800 560') + '" role="img"' +
      ' aria-label="Field 60, a compact gaming keyboard with a sloped case. Its keys go down when you type.">' +
      // Thin slanted lines, used to fill the shadow.
      '<defs><pattern id="iso-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(-30)">' +
      '<line class="hatch-line" x1="0" y1="0" x2="0" y2="5"/></pattern></defs>' +
      // The board in one group, the labels apart: on the home page the
      // board can then slide sideways on its own (motion.js, home.css).
      group('hero-board', body + board + plate + switches + caps) + labels + '</svg>';
  }

  // ---- Single keycaps -------------------------------------------------

  var EDGE = 0.14; // how far the top of a cap sits inside its base

  // The top of a real keycap is not flat: it is scooped from left to
  // right, so it is lowest in the middle. This gives the height of the
  // top at x, for a cap of height h whose dish is "dip" deep.
  function dishAt(x, h, dip) {
    var k = (x - 0.5) / (0.5 - EDGE); // -1 at the left edge, 0 in the middle, 1 at the right
    return h - dip * (1 - k * k);
  }

  // One keycap, one key wide, with sloped sides. "top" is a function
  // that gives the height of the top at x, so the top can have any
  // shape from left to right. A curve is drawn as 32 short straight
  // pieces.
  function shaped(top) {
    var a = EDGE;
    var b = 1 - EDGE;
    var back = [];
    var front = [];
    for (var n = 0; n <= 32; n++) {
      var x = a + (b - a) * n / 32;
      back.push(p(x, a, top(x)));
      front.push(p(x, b, top(x)));
    }
    front.reverse(); // now it runs from right to left, to close the outline
    return poly('face left', [p(0, 1, 0), p(1, 1, 0)].concat(front)) +
      poly('face right', [p(1, 0, 0), p(1, 1, 0), p(b, b, top(b)), p(b, a, top(b))]) +
      poly('face top', back.concat(front));
  }

  // The usual keycap: a top of height h with a scoop "dip" deep.
  function cap(h, dip) {
    return shaped(function (x) { return dishAt(x, h, dip); });
  }

  // A circle drawn as "count" points, spaced evenly round it. For each
  // point, at(cos, sin) gives it in space, so the circle can lie flat or
  // stand upright.
  function around(count, at) {
    var points = [];
    for (var n = 0; n < count; n++) {
      var t = n / count * 2 * Math.PI;
      points.push(at(Math.cos(t), Math.sin(t)));
    }
    return points;
  }

  // A circle lying flat at height z, drawn as twelve points.
  function ring(cls, cx, cy, z, r) {
    return poly(cls, around(12, function (cos, sin) { return p(cx + r * cos, cy + r * sin, z); }));
  }

  // The stem of a switch: a cross of three boxes, h high, with its
  // middle at (cx, cy). The far box first, so they cover correctly.
  function stem(cx, cy, z, h) {
    return block(cx - 0.1, cy - 0.3, z, 0.2, 0.2, h) +
      block(cx - 0.3, cy - 0.1, z, 0.6, 0.2, h) +
      block(cx - 0.1, cy + 0.1, z, 0.2, 0.2, h);
  }

  // A single keycap sits on a blue stem, hidden under it until the cap
  // lifts off (the large view pulls it up: lift1). "cls" adds classes.
  function onStem(inner, cls) {
    return group('accent', stem(0.5, 0.5, 0, 0.3)) + group((cls ? cls + ' ' : '') + 'lift1', inner);
  }

  var REAL = {
    // Grip: small raised dots on the top, which hold the fingertip.
    grip: function () {
      var dots = '';
      for (var row = 0; row < 5; row++) {
        for (var col = 0; col < 5; col++) {
          var x = 0.26 + col * 0.12;
          dots += ring('dot', x, 0.26 + row * 0.12, dishAt(x, 0.5, 0.07), 0.028);
        }
      }
      return onStem(cap(0.5, 0.07) + dots, 'accent');
    },
    // Bar: a small raised line near the front edge, like the one on F
    // and J. A finger finds the key again without a look at the board.
    bar: function () {
      return onStem(cap(0.5, 0.07) +
        group('accent', block(0.36, 0.7, dishAt(0.5, 0.5, 0.07), 0.28, 0.05, 0.03)));
    },
    // Step: only part of the top is high. A finger that slides off the
    // next key lands on the low part and presses nothing.
    // It is one piece: the top is 0.5 high on the left and 0.3 high on
    // the right. Between them the edge is a rounded corner: a quarter of
    // a circle with radius 0.2 and its centre at x = 0.5, height 0.3.
    step: function () {
      function top(x) {
        var far = Math.min(0.2, Math.max(0, x - 0.5)); // how far x is past the centre
        // Pythagoras gives the height on the circle. Math.max keeps the
        // number under the root from going a hair below zero by rounding.
        return 0.3 + Math.sqrt(Math.max(0, 0.04 - far * far));
      }
      // The high part is a strip only 0.5 wide, too narrow for "caps"
      // written across it as on other keys, so the word runs along the
      // strip: this matrix turns the text a quarter turn on the top face.
      var c = xy(0.25, 0.5, 0.5);
      return onStem(shaped(top) + '<text class="legend small" text-anchor="middle" dy="0.35em"' +
        ' transform="matrix(0.866 -0.5 0.866 0.5 ' + c[0].toFixed(1) + ' ' + c[1].toFixed(1) + ')">caps</text>');
    },
    // Arc: for the thumb. A dish with a minus sign is the opposite of a
    // dish: the top is highest in the middle, a low round hill.
    arc: function () {
      return onStem(cap(0.4, -0.1));
    },
    // Reach: a taller cap, so the little finger meets it sooner.
    reach: function () {
      return onStem(cap(0.74, 0.07) + legend(0.5, 0.5, 0.67, 'shift'));
    },
    // Shell: made in two shots of plastic. The clear outer shell lets
    // you see the blue core inside it.
    shell: function () {
      return group('accent', block(0.2, 0.2, 0, 0.6, 0.6, 0.34, 0.06)) +
        group('clear lift2', cap(0.5, 0.06) + legend(0.5, 0.5, 0.44, 'W'));
    },
    // Front: the top is blank and the letter is printed on the front
    // wall, where no finger rubs it. This matrix stands the text upright
    // on that wall instead of laying it flat.
    front: function () {
      var c = xy(0.5, 0.93, 0.25);
      return onStem(cap(0.5, 0.07) +
        group('accent', '<text class="legend" text-anchor="middle" dy="0.35em" transform="matrix(0.866 0.5 0 1 ' +
          c[0].toFixed(1) + ' ' + c[1].toFixed(1) + ')">E</text>'));
    }
  };

  // ---- Accessories --------------------------------------------------
  // Each one fits on a floor of 3 by 2 keys, so they share one view.

  // The smallest outline round a set of points (x, y), in order: the
  // shape a rubber band would take round them ("monotone chain").
  function hull(points) {
    var sorted = points.slice().sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    function half(list) {
      var out = [];
      list.forEach(function (q) {
        while (out.length > 1) {
          var a = out[out.length - 2], b = out[out.length - 1];
          if ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) > 0) { break; }
          out.pop();
        }
        out.push(q);
      });
      return out.slice(0, -1);
    }
    return half(sorted).concat(half(sorted.slice().reverse()));
  }

  // A thick ring that stands upright and faces us on the left, like a
  // donut on its edge: its far face at y0, its near face at y1. Three
  // shapes, drawn from the back:
  //  - the outer wall: the outline round both outer circles, with the
  //    far hole cut out;
  //  - the inner wall: what shows through the near hole but is not the
  //    far hole (the two circles with "evenodd", which keeps only the
  //    part in one and not the other);
  //  - the near face: the outer circle with its hole.
  // Where the two holes overlap, nothing is drawn, so you see through.
  function loop(cx, y0, y1, cz, outer, inner) {
    function circle(r, y) {
      return around(24, function (cos, sin) { return xy(cx + r * cos, y, cz + r * sin); });
    }
    function d(points) {
      return 'M' + points.map(function (a) { return a[0].toFixed(1) + ',' + a[1].toFixed(1); }).join(' L') + ' Z';
    }
    function path(cls, shape) {
      return '<path class="' + cls + '" fill-rule="evenodd" d="' + shape + '"/>';
    }
    var farHole = d(circle(inner, y0));
    var nearHole = d(circle(inner, y1));
    return path('face side', d(hull(circle(outer, y0).concat(circle(outer, y1)))) + ' ' + farHole) +
      path('face side', nearHole + ' ' + farHole) +
      path('face', d(circle(outer, y1)) + ' ' + nearHole);
  }

  var EXTRAS = {
    // Wrist rest: a soft pad on a thin blue base.
    rest: function () {
      return group('accent', block(0, 0.6, 0, 3, 0.8, 0.05)) +
        group('lift1', block(0.03, 0.63, 0.05, 2.94, 0.74, 0.2, 0.1));
    },
    // One magnetic switch, drawn large: lower housing, upper housing,
    // and the blue stem in the shape of a cross that holds the keycap.
    magswitch: function () {
      return block(0.8, 0.3, 0, 1.4, 1.4, 0.5) +
        group('lift1', block(0.9, 0.4, 0.5, 1.2, 1.2, 0.4, 0.12)) +
        group('accent lift2', stem(1.5, 1, 0.9, 0.35));
    },
    // USB-C cable: a plug at each end and a coil in the middle, lying on
    // the desk. The near plug (blue) is the part that lifts off.
    cable: function () {
      var points = coil(0.95, 1, 0.2, 0.12, 1.1, 6);
      return block(0.15, 0.92, 0, 0.45, 0.16, 0.1) + // the far plug
        '<path class="cable" d="M' + p(0.6, 1, 0.05) + ' Q' + p(0.8, 1, 0.05) + ' ' + points[0] +
        ' L' + points.join(' L') + ' Q' + p(2.25, 1, 0.05) + ' ' + p(2.4, 1, 0.05) + '"/>' +
        group('accent lift2', block(2.4, 0.92, 0, 0.45, 0.16, 0.1));
    },
    // Keycap puller: two legs go down beside a keycap, a bar joins
    // them, and a ring on the bar takes one finger. The outer group moves the
    // picture to the middle of the floor; the lift goes on an inner
    // group, because CSS would replace a transform written on the same
    // element. lift1 and lift2 are the parts that rise on hover.
    puller: function () {
      var middle = xy(1, 0.5, 0);
      return group('', block(0.2, 0.2, 0, 0.6, 0.6, 0.3) + // the switch that stays behind
        group('lift2',
          block(-0.06, 0.45, 0.05, 0.05, 0.1, 1.25) + // the far leg
          cap(0.5, 0.07) +
          block(1.01, 0.45, 0.05, 0.05, 0.1, 1.25) + // the near leg
          block(-0.06, 0.4, 1.3, 1.12, 0.2, 0.12) +
          // The finger ring: a solid band, 0.12 thick.
          group('accent', loop(0.5, 0.44, 0.56, 1.7, 0.3, 0.2))),
        ' transform="translate(' + middle[0].toFixed(1) + ' ' + middle[1].toFixed(1) + ')"');
    },
    // Travel case: a box, a lid and a blue latch. The lid has the class
    // "hinge": the stylesheet swings it open around its back edge.
    travelcase: function () {
      return block(0, 0.3, 0, 3, 1.3, 0.35) +
        flat('recess', 0.12, 0.42, 0.35, 2.76, 1.06) + // the inside, seen when the lid is up
        group('hinge', block(0, 0.3, 0.35, 3, 1.3, 0.18, 0.05) +
          group('accent', block(1.35, 1.6, 0.27, 0.3, 0.03, 0.14)));
    },
    // Desk mat: a thin sheet with a sewn edge, and a board lying on it.
    mat: function () {
      return block(0, 0, 0, 3, 2, 0.03) + flat('hole', 0.08, 0.08, 0.031, 2.84, 1.84) +
        group('accent', block(2.55, 1.72, 0.03, 0.28, 0.14, 0.01)) +
        group('lift1', block(0.5, 0.6, 0.03, 2, 0.7, 0.12, 0.03));
    },
    // Split keyboard ("Field Work"): a keyboard cut in two. Each half
    // has a wrist rest in front, and a coiled cable joins them.
    split: function () {
      // Height of the top of each case at the place x. Both halves rise
      // towards the gap between them, like the two sides of a tent.
      function leftTop(x) { return 0.35 + 0.06 * (x + 0.3); }
      function rightTop(x) { return 0.35 + 0.06 * (19.05 - x); }
      // A wrist rest is a little lower than the case behind it.
      function leftRest(x) { return leftTop(x) - 0.15; }
      function rightRest(x) { return rightTop(x) - 0.15; }

      // Far things first: the cable, then the left half, then the right.
      // The keys of each half form one layer (lift-cap), as on the Field
      // 60, so the large view can lift them off their case.
      return cable() +
        group('case', wedge(-0.3, 8.7, -0.3, 5.3, leftTop)) + group('lift-cap', keys(LEFT, 0, false, leftTop)) +
        wedge(-0.3, 8.7, 5.45, 8.6, leftRest) +
        group('case', wedge(9.7, 19.05, -0.3, 5.3, rightTop)) + group('lift-cap', keys(RIGHT, 10, true, rightTop)) +
        wedge(9.7, 19.05, 5.45, 8.6, rightRest);
    }
  };

  // The split keyboard is far larger than the other accessories, so it
  // gets a view of its own: left, top, width, height.
  var VIEWS = { split: '-250 -75 815 510' };

  // The keys of each half, row by row: [label, width, blue?]. The left
  // half starts with a column of five extra keys, then a small gap
  // (a "key" narrower than 1 is only a space).
  var LEFT = [
    [['', 1, 1], ['', 0.15], ['esc', 1], ['1', 1], ['2', 1], ['3', 1], ['4', 1], ['5', 1], ['6', 1]],
    [['', 1, 1], ['', 0.15], ['tab', 1.5], ['Q', 1], ['W', 1], ['E', 1], ['R', 1], ['T', 1]],
    [['', 1, 1], ['', 0.15], ['caps', 1.75], ['A', 1], ['S', 1], ['D', 1], ['F', 1], ['G', 1]],
    [['', 1, 1], ['', 0.15], ['shift', 2.25], ['Z', 1], ['X', 1], ['C', 1], ['V', 1], ['B', 1]],
    [['', 1, 1], ['', 0.15], ['ctrl', 1.25], ['win', 1.25], ['alt', 1.25], ['', 2.75, 1]]
  ];
  var RIGHT = [
    [['7', 1], ['8', 1], ['9', 1], ['0', 1], ['-', 1], ['=', 1], ['back', 2]],
    [['Y', 1], ['U', 1], ['I', 1], ['O', 1], ['P', 1], ['[', 1], [']', 1], ['\\', 1.5]],
    [['H', 1], ['J', 1], ['K', 1], ['L', 1], [';', 1], ["'", 1], ['enter', 2.25, 1]],
    [['N', 1], ['M', 1], [',', 1], ['.', 1], ['/', 1], ['shift', 1.75], ['↑', 1, 1], ['del', 1]],
    [['', 2.75, 1], ['alt', 1], ['fn', 1], ['ctrl', 1], ['←', 1, 1], ['↓', 1, 1], ['→', 1, 1]]
  ];
  var WIDEST = 8.75; // the widest row of the right half

  // A box whose top is not level: top(x) gives its height at x. Used
  // for the two cases and the two wrist rests.
  function wedge(a, b, c, d, top) {
    return poly('face left', [p(a, d, 0), p(b, d, 0), p(b, d, top(b)), p(a, d, top(a))]) +
      poly('face right', [p(b, c, 0), p(b, d, 0), p(b, d, top(b)), p(b, c, top(b))]) +
      poly('face top', [p(a, c, top(a)), p(b, c, top(b)), p(b, d, top(b)), p(a, d, top(a))]);
  }

  // The keys of one half, starting at x0. The rows of the right half
  // differ in width, so they are lined up on their right ends. Each key
  // stands at the height of the case under it.
  function keys(rows, x0, alignRight, top) {
    var out = '';
    rows.forEach(function (row, r) {
      var width = row.reduce(function (sum, key) { return sum + key[1]; }, 0);
      var x = alignRight ? x0 + WIDEST - width : x0;
      row.forEach(function (k) {
        var w = k[1];
        if (w >= 1) {
          // The same key as on the Field 60, so in a [data-keys] box it
          // can be hovered and pressed too.
          out += key(x, r, top(x + w / 2), w, k[0], k[2]);
        }
        x += w;
      });
    });
    return out;
  }

  // A coiled cable: a point that goes round a circle of radius r "turns"
  // times while it moves "length" to the right from (x, y, z). Twelve
  // points for each turn.
  function coil(x, y, z, r, length, turns) {
    var points = [];
    for (var n = 0; n <= turns * 12; n++) {
      var t = n / (turns * 12);            // from 0 to 1 along the coil
      var angle = 2 * Math.PI * turns * t; // the full turns
      points.push(p(x + length * t, y + r * Math.cos(angle), z + r * Math.sin(angle)));
    }
    return points;
  }

  // The cable behind the two halves, with a coil of 14 turns in it.
  function cable() {
    var points = coil(7.2, -1.6, 0.7, 0.3, 4.8, 14);
    // Q draws a soft bend from each case to its end of the coil.
    return '<path class="cable" d="M' + p(6.2, -0.3, 0.6) + ' Q' + p(6.2, -1.6, 0.9) + ' ' + points[0] +
      ' L' + points.join(' L') +
      ' Q' + p(13, -1.6, 0.9) + ' ' + p(13, -0.3, 0.6) + '"/>';
  }

  // The whole <svg> of one drawing, by its name ("keyboard", "grip",
  // "split", ...), or '' for a name it does not know. "view" changes the
  // part of the keyboard that shows. The pages use it through mount()
  // below; static/img/make-svgs.cjs uses it too, to write the picture
  // files for the places where no script runs.
  function draw(name, view) {
    if (name === 'keyboard') {
      return keyboard(view);
    }
    if (REAL[name]) {
      // A keycap is small, so the view is close. It is a key like those of
      // the keyboards (.key, .press), so in a [data-keys] box (the large
      // view) it sinks and clicks when pressed.
      return '<svg class="iso" viewBox="-31 -40 62 74" aria-hidden="true">' +
        group('key', group('press', REAL[name]())) + '</svg>';
    }
    if (EXTRAS[name]) {
      return '<svg class="iso" viewBox="' + (VIEWS[name] || '-58 -50 142 132') + '" aria-hidden="true">' + EXTRAS[name]() + '</svg>';
    }
    return '';
  }

  // Put the drawing named by el's data-iso (and data-view) into el.
  // mount() uses it for the page, lightbox.js for the large view.
  function place(el) {
    var svg = draw(el.getAttribute('data-iso'), el.getAttribute('data-view'));
    if (svg) {
      el.innerHTML = svg;
    }
    // Give each LED of the keyboard its colour. The site's security
    // policy refuses a style="" attribute written in HTML, but allows a
    // script to set the same value this way.
    Array.prototype.forEach.call(el.querySelectorAll('.led'), function (led) {
      led.style.setProperty('--hue', led.getAttribute('data-hue'));
    });
  }

  // Put a drawing into every element that asks for one with data-iso.
  function mount() {
    var list = document.querySelectorAll('[data-iso]');
    Array.prototype.forEach.call(list, function (el) {
      place(el);
      // A product picture (shop card, product page, dashboard, suggestions)
      // shows its drawing in the middle of its tile. The home page keeps
      // its views: there the room above a keycap is for its hover lift.
      if (el.classList.contains('product-picture')) {
        centre(el.querySelector('svg'));
      }
    });
  }

  // Move a drawing's view so the drawing sits in its middle. The views
  // above are hand-set and leave more room above a drawing than below it
  // (a keycap sat about a fifth of the tile too low). getBBox() measures
  // the box the drawn shapes really fill, in view units; the view keeps
  // its width and height (so every drawing keeps its size) and only its
  // corner moves, until both middles are the same point.
  function centre(svg) {
    var box = svg.getBBox();
    if (!box.width) {
      return; // not on screen (inside something hidden): nothing to measure
    }
    var view = svg.viewBox.baseVal;
    view.x = box.x + box.width / 2 - view.width / 2;
    view.y = box.y + box.height / 2 - view.height / 2;
  }

  // ---- Layers that come apart ------------------------------------------
  // The parts of a drawing that lift carry a class. LAYERS lists them
  // from the top down, so the top layer lifts first: the keycaps of a
  // keyboard (or the part on top of a small drawing, or a lid), then the
  // switches (or the part under it), then the plate, then the board.
  var LAYERS = ['.lift-cap, .lift2, .hinge', '.lift-switch, .lift1', '.lift-plate', '.lift-board'];

  // Where each layer stands when the whole drawing is at p (0 together,
  // 1 apart), with the same sum as the stylesheet (site.css, "Layers
  // that come apart"): layer k moves while p goes from k/5 to (k+1)/5.
  // Each answer is between 0 (home) and 1 (lifted).
  function stages(p) {
    return LAYERS.map(function (selector, k) {
      return Math.min(1, Math.max(0, (p - k / 5) * 5));
    });
  }

  // Call moved(k, lifting) for each layer that has just left its home
  // place (lifting is true: the moment it detaches) or just come back to
  // it (false: the moment it seats again). Where a layer stops when it
  // is lifted makes no call. "home" remembers, for each layer, whether
  // it was home. A layer seen for the first time only notes where it
  // is: no sound when a page opens.
  function detaches(now, home, moved) {
    now.forEach(function (t, k) {
      var atHome = t === 0;
      if (home[k] !== undefined && home[k] !== atHome) {
        moved(k, !atHome);
      }
      home[k] = atHome;
    });
  }

  // Pull the drawings in "box" apart or put them back together, the same
  // way everywhere: the home page's keyboard as you scroll, and the
  // product picture under the pointer. It writes --p on box (0 together,
  // 1 apart); the stylesheet turns it into the movement of each layer.
  // It returns move(goal, seconds):
  //  - move(goal) sets where p must go at once (the home page gives the
  //    scroll position, many times a second);
  //  - move(goal, seconds) lets that place travel to the goal in that many
  //    seconds, like a steady scroll through the home page (a hover).
  // Either way p follows a tenth of the way each frame, so it glides, and
  // a change of mind halfway turns it round from where it is. The moment
  // a layer comes loose, and the moment it seats again, clack.js plays a
  // soft sound. onFrame(p), if given, runs after each frame.
  // "from", if given, is where the drawing starts instead of together:
  // the large view of a picture opens as far apart as the small one is.
  // With "reduce motion", p jumps instead of gliding and nothing sounds;
  // a hover then does nothing at all, so the drawing stays together.
  function explode(box, onFrame, from) {
    var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var p = from || 0;  // where the drawing is now
    var aim = p;        // where it is heading this frame
    var goal = 0;       // where the aim travels to
    var speed = 0;      // how fast the aim travels (per second); 0: at once
    var before = null;  // the time of the last frame
    var running = false;
    var home = [];      // for detaches(): which layers were home
    if (p) {
      box.style.setProperty('--p', p.toFixed(4));  // drawn there at once
    }

    function frame(time) {
      var dt = before === null ? 0 : (time - before) / 1000;
      before = time;
      if (!speed) {
        aim = goal;
      } else if (goal > aim) {
        aim = Math.min(goal, aim + dt * speed);
      } else {
        aim = Math.max(goal, aim - dt * speed);
      }
      p += (aim - p) * (calm ? 1 : 0.1);
      if (Math.abs(aim - p) < 0.001) { p = aim; }
      box.style.setProperty('--p', p.toFixed(4));
      detaches(stages(p), home, function (k, lifting) {
        if (!calm && window.Clack && box.querySelector(LAYERS[k])) {
          window.Clack.detachSound(k, lifting);
        }
      });
      if (onFrame) { onFrame(p); }
      if (p !== goal) {
        requestAnimationFrame(frame);
      } else {
        running = false;
        before = null;
      }
    }

    return function move(to, seconds) {
      if (calm && seconds) {
        return;
      }
      goal = to;
      speed = seconds ? 1 / seconds : 0;
      if (!running) {
        running = true;
        requestAnimationFrame(frame);
      }
    };
  }

  // Fit the view of a drawing around it both together and apart, so no
  // part leaves the picture while it lifts. --p on the drawing itself
  // places every layer for the measure; it is taken off again after.
  function fit(svg) {
    svg.style.setProperty('--p', 1);
    var a = svg.getBBox();
    svg.style.setProperty('--p', 0);
    var b = svg.getBBox();
    svg.style.removeProperty('--p');
    if (!a.width) {
      return; // not on screen: nothing to measure
    }
    var left = Math.min(a.x, b.x);
    var top = Math.min(a.y, b.y);
    var width = Math.max(a.x + a.width, b.x + b.width) - left;
    var height = Math.max(a.y + a.height, b.y + b.height) - top;
    var pad = Math.max(width, height) * 0.06;
    svg.setAttribute('viewBox', [left - pad, top - pad, width + 2 * pad, height + 2 * pad].join(' '));
  }

  // The few things the other scripts need.
  window.Iso = {
    block: block, legend: legend, group: group, draw: draw, place: place, mount: mount,
    stages: stages, detaches: detaches, explode: explode, fit: fit
  };
}());
