// make_images.cjs: draws the demo product pictures that seed_demo uploads.
//
// The pictures are the shop's own line drawings (static/js/iso.js), in the
// colour of each product, saved as PNG files next to this script. They are
// made here, not downloaded, so the shop owns every picture it shows.
//
// Run it again after a change to iso.js or to the drawing colours in
// site.css (it needs Node and Google Chrome):
//
//     node catalog/demo_images/make_images.cjs
//
// Each product gets <slug>.png, its main picture. Some also get
// <slug>-apart.png (the parts lifted apart, as on hover) and
// <slug>-close.png (a closer look); seed_demo puts those in the gallery.
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const vm = require('vm');
const { execFileSync } = require('child_process');

const ROOT = path.join(__dirname, '../..');
const CHROME = process.env.CHROME ||
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

// Run iso.js as a page would. It leaves its functions on window.Iso.
const page = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(ROOT, 'static/js/iso.js'), 'utf8'), page);
const Iso = page.window.Iso;

// The drawing rules of site.css, as static/img/make-svgs.cjs takes them,
// plus the rules that lift the layers apart.
const css = fs.readFileSync(path.join(ROOT, 'static/css/site.css'), 'utf8');
const style = css.match(/:root\s*\{[^}]*\}/)[0] + '\n' +
  css.slice(css.indexOf('/* Drawings:'), css.indexOf('/* End of drawings.')) +
  css.slice(css.indexOf('@property --turn'), css.indexOf('.hinge { --turn')) +
  '.hinge { --turn: calc(clamp(0, var(--p) * 5, 1) * 100deg); }\n' +
  '.notes { display: none; }\n';

// The colour of a product changes the fill of its faces. The blue
// (.accent) parts keep their colour: their rule is more specific.
const COLOURS = {
  white: '',
  clear: '.iso .face { fill-opacity: 0.6; }',
  grey: '.iso .face { fill: #dcdcd8; } .iso .right { fill: #cdcdc8; } .iso .case .right { fill: #c4c4bf; }',
  blue: '.iso .face { fill: #e3eafc; } .iso .right { fill: #c9d6f7; } .iso .case .right { fill: #b9c8f3; }',
  // Black is drawn in the same light line style, a cool charcoal tint a
  // step darker than grey. Dark faces hid the lines and looked like
  // solid slabs next to the rest of the shop.
  black: '.iso .face { fill: #c6c6cb; } .iso .right { fill: #b3b3b9; } .iso .case .right { fill: #a9a9af; }' +
    ' .iso .recess { fill: #b3b3b9; }',
};

// Extra rules for one product's pictures.
// - The desk mat drawing of the home page has a board lying on it, which
//   lifts on hover; on the picture of the mat alone it read as an odd
//   raised block, so it is left out.
// - The cable is a long thin drawing; at card size its hairline coil
//   read as a scribble, so its line is drawn heavier.
const EXTRA = {
  'desk-mat': '.iso .lift1 { display: none; }',
  'usb-c-cable-18-m': '.iso .cable { stroke-width: 3; }',
};

// The margin round a fitted drawing, as a share of its longer side. The
// cable is long and thin, so its margin is smaller and it is drawn larger.
const PAD = { 'usb-c-cable-18-m': 0.03 };

// slug -> [colour, drawings side by side, gallery shots].
// A shot is "apart" (the layers lifted) or "close" (with the view to use).
const PRODUCTS = {
  'field-60': ['white', ['keyboard'], { apart: null, close: '-90 -45 330 250' }],
  'field-work': ['grey', ['split'], { apart: null, close: '-250 -30 420 315' }],
  'grip-keycap': ['blue', ['grip'], {}],
  'bar-keycap': ['white', ['bar'], {}],
  'step-keycap': ['black', ['step'], {}],
  'arc-keycap': ['blue', ['arc'], {}],
  'reach-keycap': ['grey', ['reach'], {}],
  'shell-keycap': ['clear', ['shell'], {}],
  'front-keycap': ['black', ['front'], {}],
  'grip-set-wasd-4-caps': ['blue', ['grip', 'grip', 'grip', 'grip'], {}],
  'movement-set-7-caps': ['white', ['grip', 'bar', 'step', 'arc'], {}],
  'shell-set-full-board-61-caps': ['clear', ['shell', 'shell', 'shell'], {}],
  'front-set-full-board-61-caps': ['black', ['front', 'front', 'front'], {}],
  'wrist-rest': ['grey', ['rest'], { apart: null }],
  'desk-mat': ['black', ['mat'], {}],
  'magnetic-switches-x10': ['blue', ['magswitch', 'magswitch'], {}],
  'magnetic-switches-x70': ['blue', ['magswitch', 'magswitch', 'magswitch'], { apart: null }],
  'tactile-magnetic-switches-x10': ['black', ['magswitch', 'magswitch'], {}],
  'keycap-puller': ['blue', ['puller'], { apart: null }],
  'usb-c-cable-18-m': ['black', ['cable'], {}],
  'travel-case': ['black', ['travelcase'], { apart: null }],
};

// The keyboard's own view leaves room above it for the layers to lift.
// Put together, it is framed closer (the box of static/img/keyboard-60.svg).
const TOGETHER = { keyboard: '-150 -47 570 381' };

// One picture: the drawings in a row, on a transparent 800 x 600 page.
// The views of iso.js leave room above a drawing for its hover lift, so
// a picture made with them sat low in the frame. A drawing with no set
// view (a close-up, or the keyboard's own frame) gets a script in the
// page that fits its view to the box its shapes really fill (getBBox),
// with a margin, before Chrome takes the shot.
function html(slug, apart, view) {
  const [colour, drawings] = PRODUCTS[slug];
  const svgs = drawings.map(function (name) {
    let svg = Iso.draw(name);
    const set = view || (apart ? null : TOGETHER[name]);
    svg = set ? svg.replace(/viewBox="[^"]*"/, 'viewBox="' + set + '"') : svg.replace('<svg ', '<svg data-fit ');
    svg = svg.replace(/data-hue="(\d+)"/g, 'data-hue="$1" style="--hue: $1"');
    return svg.replace('<svg ', '<svg style="--p: ' + (apart ? 1 : 0) + '" ');
  }).join('');
  const fit = '<script>' +
    'document.querySelectorAll("main svg[data-fit]").forEach(function (svg) {' +
    '  var b = svg.getBBox(), pad = Math.max(b.width, b.height) * ' + (PAD[slug] || 0.12) + ';' +
    '  svg.setAttribute("viewBox", [b.x - pad, b.y - pad, b.width + 2 * pad, b.height + 2 * pad].join(" "));' +
    '});</script>';
  return '<!DOCTYPE html><html><head><style>' + style + COLOURS[colour] + (EXTRA[slug] || '') +
    'html, body { margin: 0; background: transparent; }' +
    'main { width: 800px; height: 600px; display: flex; align-items: center; justify-content: center; gap: 8px; }' +
    // Several drawings share the width; one alone fills most of the page.
    'main svg { width: ' + Math.floor(760 / drawings.length) + 'px; max-height: 92%; overflow: visible; }' +
    '</style></head><body><main>' + svgs + '</main>' + fit + '</body></html>';
}

// Chrome draws the page and saves what it sees as a PNG.
function shoot(file, page) {
  const tmp = path.join(os.tmpdir(), 'stagger-demo-image.html');
  fs.writeFileSync(tmp, page);
  execFileSync(CHROME, [
    '--headless=new', '--disable-gpu', '--hide-scrollbars',
    '--default-background-color=00000000', '--window-size=800,600',
    '--screenshot=' + path.join(__dirname, file), 'file://' + tmp,
  ], { stdio: 'ignore' });
  console.log('wrote', file);
}

Object.keys(PRODUCTS).forEach(function (slug) {
  const shots = PRODUCTS[slug][2];
  shoot(slug + '.png', html(slug, false));
  if ('apart' in shots) {
    shoot(slug + '-apart.png', html(slug, true));
  }
  if (shots.close) {
    shoot(slug + '-close.png', html(slug, false, shots.close));
  }
});
