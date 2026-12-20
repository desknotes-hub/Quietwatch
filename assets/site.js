/* The watcher looks at the pointer. The street shifts a little. Nothing else moves. */
(function () {
  var doc = document.documentElement;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- the lamp, and the figure it finds ----
     He is drawn by light only where the lamp is, so the mask centre has to follow it. The mask
     vars are written on a rAF tick, never per pointer event, and the tick stops when the pointer
     settles, so an idle page is completely still. */
  var watcher = document.querySelector(".watcher");
  var cone = document.querySelector(".cone");
  var lx = 0, ly = 0, tx = 0, ty = 0, lpx = -999, lpy = -999;
  var running = false, idle = 0;

  function frame() {
    var dx = tx - lx, dy = ty - ly;
    lx += dx * 0.14; ly += dy * 0.14;
    if (cone) cone.style.transform = "translate3d(" + (lx - 300).toFixed(1) + "px," + (ly - 300).toFixed(1) + "px,0)";
    if (watcher) {
      var r = watcher.getBoundingClientRect();
      var fx = ((lx - r.left) / r.width) * 100;
      var fy = ((ly - r.top) / r.height) * 100;
      watcher.style.setProperty("--lx", fx.toFixed(2) + "%");
      watcher.style.setProperty("--ly", fy.toFixed(2) + "%");
    }
    if (Math.abs(dx) + Math.abs(dy) > 0.4) requestAnimationFrame(frame);
    else { running = false; }
  }

  function lamp(x, y) {
    tx = x; ty = y;
    if (!running) { running = true; requestAnimationFrame(frame); }
  }

  if (!reduce) {
    window.addEventListener("pointermove", function (e) {
      var d = Math.hypot(e.clientX - lpx, e.clientY - lpy);
      lpx = e.clientX; lpy = e.clientY;
      if (d < 3) return;
      lamp(e.clientX, e.clientY);
    }, { passive: true });
    window.addEventListener("pointerdown", function (e) { lamp(e.clientX, e.clientY); }, { passive: true });
    lamp(innerWidth * 0.5, innerHeight * 0.46);
  } else if (cone) {
    cone.style.opacity = "0";
  }

  /* ---- he leans in when you are choosing where to go (a lift in the rim and the eyes) ---- */
  document.querySelectorAll(".idx").forEach(function (a) {
    a.addEventListener("pointerenter", function () { doc.style.setProperty("--gaze", "1.5"); });
    a.addEventListener("pointerleave", function () { doc.style.setProperty("--gaze", "1"); });
    a.addEventListener("focus", function () { doc.style.setProperty("--gaze", "1.5"); });
    a.addEventListener("blur", function () { doc.style.setProperty("--gaze", "1"); });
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
