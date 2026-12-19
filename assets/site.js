/* The watcher looks at the pointer. The street shifts a little. Nothing else moves. */
(function () {
  var doc = document.documentElement;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- the eyes, which live inside assets/rogue.svg (an <object>, same origin) ---- */
  var rogue = document.querySelector(".rogue");
  var eyes = rogue ? [].slice.call(rogue.querySelectorAll(".pupil")) : [];
  var glows = rogue ? [].slice.call(rogue.querySelectorAll(".eye-glow")) : [];

  function look(x, y) {
    if (!eyes.length) return;
    var box = rogue.getBoundingClientRect();
    var cx = box.left + box.width * 0.5;
    var cy = box.top + box.height * 0.185;
    var dx = Math.max(-1, Math.min(1, (x - cx) / Math.max(320, innerWidth * 0.46)));
    var dy = Math.max(-1, Math.min(1, (y - cy) / Math.max(300, innerHeight * 0.55)));
    eyes.forEach(function (e) {
      e.setAttribute("transform", "translate(" + (dx * 5.4).toFixed(2) + "," + (dy * 3.4).toFixed(2) + ")");
    });
    glows.forEach(function (g) {
      g.style.opacity = (0.62 + 0.38 * Math.max(0, 1 - Math.hypot(dx, dy) * 0.8)).toFixed(2);
    });
  }

  /* ---- the street drifts under the pointer, a few pixels. Kept as a css var so
     the page's own --pan is never overwritten. ---- */
  function drift(x, y) {
    var kx = (x / innerWidth - 0.5) * 16;
    var ky = (y / innerHeight - 0.5) * 5;
    doc.style.setProperty("--drift", kx.toFixed(1) + "px");
    doc.style.setProperty("--drift-y", ky.toFixed(1) + "px");
  }

  if (!reduce) {
    window.addEventListener("pointermove", function (e) {
      look(e.clientX, e.clientY);
      drift(e.clientX, e.clientY);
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
