/* Isometric hero: pulls the keyboard layers apart as the page scrolls.

   The markup (templates/catalog/_iso_hero.html):
     <div class="iso-track">
       <figure class="iso-hero" data-iso-hero> ... <img class="iso-layer" data-z="N"> ...

   This script does one job: it writes a number from 0 (assembled) to 1
   (fully apart) into the CSS variable --iso-progress on the figure.
   static/css/iso.css turns that number into movement.

   The figure is pinned (position: sticky) inside a taller track. The number
   is how far the track has scrolled past the pinned figure.

   Two browser tools keep this cheap:
     - IntersectionObserver tells us when the track enters or leaves the
       screen, so we only listen to scrolling while it can be seen.
     - requestAnimationFrame runs our update once per painted frame, however
       many scroll events arrive in between.

   No libraries. Wrapped in a function so its variables stay private. */
(function () {
  'use strict';

  var hero = document.querySelector('[data-iso-hero]');
  if (!hero) {
    return; // this page has no hero
  }

  // Visitors who asked their system for less motion get the assembled
  // keyboard: we stop here and --iso-progress keeps its CSS value of 0.
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return;
  }

  var track = hero.parentElement;
  var layers = hero.querySelectorAll('.iso-layer');
  var i;

  // Copy each layer's data-z into a CSS variable, because CSS cannot read
  // a number out of an HTML attribute by itself.
  for (i = 0; i < layers.length; i++) {
    layers[i].style.setProperty('--z', layers[i].dataset.z);
  }

  // Tell the CSS the effect is running; it then adds the scroll room.
  track.classList.add('iso-track-live');

  // True while an update is already booked for the next frame.
  var waiting = false;

  function update() {
    waiting = false;

    var trackBox = track.getBoundingClientRect();
    // How far the track can scroll while the figure stays pinned.
    var room = trackBox.height - hero.offsetHeight;
    // Where the figure is pinned: the CSS `top` of the sticky figure, in px.
    var pinTop = parseFloat(getComputedStyle(hero).top) || 0;
    // How far the track's top edge has gone above the pin line.
    var scrolled = pinTop - trackBox.top;

    var progress = room > 0 ? scrolled / room : 0;
    progress = Math.min(1, Math.max(0, progress)); // keep it between 0 and 1

    hero.style.setProperty('--iso-progress', progress.toFixed(3));
  }

  // Scroll events can fire many times per frame; book at most one update.
  function requestUpdate() {
    if (!waiting) {
      waiting = true;
      window.requestAnimationFrame(update);
    }
  }

  // Listen to scrolling only while the track is on screen.
  var observer = new IntersectionObserver(function (entries) {
    if (entries[0].isIntersecting) {
      // passive: we promise not to block scrolling, so it stays smooth.
      window.addEventListener('scroll', requestUpdate, { passive: true });
      window.addEventListener('resize', requestUpdate);
    } else {
      window.removeEventListener('scroll', requestUpdate);
      window.removeEventListener('resize', requestUpdate);
    }
    // One update on entering and on leaving. Entering: show the right value
    // straight away. Leaving: a fast scroll can jump past the track, so
    // finish at exactly 0 or 1 instead of a value from mid-way.
    requestUpdate();
  });
  observer.observe(track);
})();
