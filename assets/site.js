/* The watcher looks at the pointer. The street shifts a little. Nothing else moves. */
(function () {
  var doc = document.documentElement;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- the eyes, which live inside assets/rogue.svg (an <object>, same origin) ---- */
  /* The bright pupils are their own tiny elements (.eye), moved with translate3d, so tracking the
     pointer never repaints the drawing. The soft glow behind them stays in the svg and does not move. */
  var rogue = document.querySelector(".rogue");
  var eyes = rogue ? [].slice.call(rogue.querySelectorAll(".eye")) : [];
  var glows = rogue ? [].slice.call(rogue.querySelectorAll(".eye-glow")) : [];

  function look(x, y) {
    if (!eyes.length) return;
    var box = rogue.getBoundingClientRect();
    var cx = box.left + box.width * 0.5;
    var cy = box.top + box.height * 0.185;
    var dx = Math.max(-1, Math.min(1, (x - cx) / Math.max(320, innerWidth * 0.46)));
    var dy = Math.max(-1, Math.min(1, (y - cy) / Math.max(300, innerHeight * 0.55)));
    eyes.forEach(function (e) {
      e.style.transform = "translate3d(" + (dx * 5.4).toFixed(2) + "px," + (dy * 3.4).toFixed(2) + "px,0)";
    });
    glows.forEach(function (g) {
      g.style.opacity = (0.62 + 0.38 * Math.max(0, 1 - Math.hypot(dx, dy) * 0.8)).toFixed(2);
    });
  }

  /* ---- the street drifts under the pointer. It is a transform on the city layer, not a
     background-position, so a pointer move never repaints the panorama. ---- */
  var px = 0, py = 0, queued = false;

  function paint() { queued = false; look(px, py); }

  if (!reduce) {
    window.addEventListener("pointermove", function (e) {
      px = e.clientX; py = e.clientY;
      if (!queued) { queued = true; requestAnimationFrame(paint); }
    }, { passive: true });
    look(innerWidth * 0.55, innerHeight * 0.42);
  }

  /* ---- he leans in when you are choosing where to go ---- */
  document.querySelectorAll(".idx").forEach(function (a) {
    a.addEventListener("pointerenter", function () { doc.style.setProperty("--glow", "1.22"); });
    a.addEventListener("pointerleave", function () { doc.style.setProperty("--glow", "1"); });
    a.addEventListener("focus", function () { doc.style.setProperty("--glow", "1.22"); });
    a.addEventListener("blur", function () { doc.style.setProperty("--glow", "1"); });
  });

  /* ---- the hub's index previews the street each door opens onto ---- */
  var city = document.querySelector(".city");
  var base = getComputedStyle(doc).getPropertyValue("--pan") || "50%";
  document.querySelectorAll("[data-pan]").forEach(function (a) {
    a.addEventListener("pointerenter", function () {
      doc.style.setProperty("--pan", a.getAttribute("data-pan"));
      if (city) city.style.transition = "background-position .9s cubic-bezier(.33,.7,.3,1)";
    });
    a.addEventListener("pointerleave", function () {
      doc.style.setProperty("--pan", base.trim());
    });
    a.addEventListener("focus", function () { doc.style.setProperty("--pan", a.getAttribute("data-pan")); });
    a.addEventListener("blur", function () { doc.style.setProperty("--pan", base.trim()); });
  });
})();
