// make-svgs.cjs: writes keyboard-60.svg, switch.svg and cable.svg from the drawings
// of iso.js, so each drawing is defined in one place only.
//
// The pages draw with iso.js. These files are for the places where no
// script runs: a visitor without JavaScript, and the mini cart, which shows
// the plain <picture> of each product. They are the same drawings, written
// out once as files. Run this again after a change to iso.js or to the
// drawing colours in site.css:
//
//     node static/img/make-svgs.cjs
//
// No page loads this file.
'use strict';

const fs = require('fs');
const path = require('path');
const vm = require('vm');

// The files to write, and the drawing of iso.js that goes in each.
const FILES = {
  'keyboard-60.svg': 'keyboard',
  'switch.svg': 'magswitch',
  'cable.svg': 'cable',
  'keycap.svg': 'grip',  // the scene of the Keycaps category page
};

// Run iso.js as a page would. It leaves its functions on window.Iso.
const page = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../js/iso.js'), 'utf8'), page);
const Iso = page.window.Iso;

// A picture shown with <img> cannot see the page's stylesheet, so it
// carries its own copy of the drawing rules: the site's variables (the
// first :root block of site.css) and the rules between "Drawings:" and
// "End of drawings." The labels of the keyboard are for the home page only.
const css = fs.readFileSync(path.join(__dirname, '../css/site.css'), 'utf8');
const style = css.match(/:root\s*\{[^}]*\}/)[0] + '\n' +
  css.slice(css.indexOf('/* Drawings:'), css.indexOf('/* End of drawings.')) +
  '.notes { display: none; }\n';

Object.keys(FILES).forEach(function (file) {
  let svg = Iso.draw(FILES[file]);

  // On a page iso.js sets each LED's colour with a script; here it is
  // written into the file.
  svg = svg.replace(/data-hue="(\d+)"/g, 'data-hue="$1" style="--hue: $1"');

  // Fit the view around the drawing. Every corner in the drawing is
  // written as "x,y", so the smallest and largest of them give its box.
  const xs = [];
  const ys = [];
  svg.replace(/(-?\d+\.\d),(-?\d+\.\d)/g, function (pair, x, y) {
    xs.push(Number(x));
    ys.push(Number(y));
  });
  const pad = 4; // a little room, so the outer lines are not cut
  const left = Math.floor(Math.min(...xs) - pad);
  const top = Math.floor(Math.min(...ys) - pad);
  const width = Math.ceil(Math.max(...xs) + pad) - left;
  const height = Math.ceil(Math.max(...ys) + pad) - top;
  svg = svg.replace(/viewBox="[^"]*"/,
    'xmlns="http://www.w3.org/2000/svg" viewBox="' + [left, top, width, height].join(' ') +
    '" width="' + width + '" height="' + height + '"');

  // The rules go first inside the <svg>.
  svg = svg.replace('>', '>\n<style>\n' + style + '</style>\n');

  fs.writeFileSync(path.join(__dirname, file),
    '<!-- Written by make-svgs.cjs from the "' + FILES[file] + '" drawing of iso.js. Do not edit it by hand. -->\n' +
    svg + '\n');
  console.log('wrote', file, width + ' x ' + height);
});
