/* You hold a light. The street shifts a little. Nothing else moves. */
(function () {
  var doc = document.documentElement;
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- the lamp, and the figure it finds ----
     One 600px layer of light, moved with translate3d on a rAF tick. The tick stops when the
     pointer settles, so an idle page renders nothing. */
  var cone = document.querySelector(".cone");
  var lx = 0, ly = 0, tx = 0, ty = 0, lpx = -999, lpy = -999;
  var running = false, idle = 0;

  function frame() {
    var dx = tx - lx, dy = ty - ly;
    lx += dx * 0.14; ly += dy * 0.14;
    if (cone) cone.style.transform = "translate3d(" + (lx - 300).toFixed(1) + "px," + (ly - 300).toFixed(1) + "px,0)";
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


  /* ---- the post: a real clock to the next sweep, and the last day of them ---- */
  var cd = document.getElementById("cd");
  var tickBox = document.getElementById("ticks");
  if (tickBox) {
    for (var i = 0; i < 96; i++) {
      var t = document.createElement("i");
      if (i % 11 === 5) t.className = "h";
      if (i === 95) t.className = "now";
      tickBox.appendChild(t);
    }
  }
  if (cd) {
    var STEP = 15 * 60 * 1000;
    (function clock() {
      var now = Date.now();
      var left = STEP - (now % STEP);
      var m = Math.floor(left / 60000), s = Math.floor((left % 60000) / 1000);
      cd.innerHTML = ("0" + m).slice(-2) + ":" + ("0" + s).slice(-2) + "<small>min</small>";
      setTimeout(clock, 1000);
    })();
  }

  /* ---- he leans in when you are choosing where to go (a lift in the rim and the eyes) ---- */
  document.querySelectorAll(".idx").forEach(function (a) {
    a.addEventListener("pointerenter", function () { doc.style.setProperty("--gaze", "1.5"); });
    a.addEventListener("pointerleave", function () { doc.style.setProperty("--gaze", "1"); });
    a.addEventListener("focus", function () { doc.style.setProperty("--gaze", "1.5"); });
    a.addEventListener("blur", function () { doc.style.setProperty("--gaze", "1"); });
  });

  /* ---- the light, not the lamp, is what reacts ----
     The lamp stands in one place on every page. The only difference between pages is whether its light
     is on, and it comes on while you are choosing where to go, on the hub index and in the rail alike.
     The pan preview used to slide the city under it, which read as the lamp drifting. */
  var rows = document.querySelectorAll(".rail a, .note .col a");
  [].forEach.call(rows, function (a) {
    a.addEventListener("pointerenter", function () { document.body.dataset.lamp = "lit"; });
    a.addEventListener("pointerleave", function () { delete document.body.dataset.lamp; });
    a.addEventListener("focus", function () { document.body.dataset.lamp = "lit"; });
    a.addEventListener("blur", function () { delete document.body.dataset.lamp; });
  });

  /* ---- the rail's status line and the post's countdown run off the same clock ---- */
  var railcd = document.getElementById("railcd");
  if (railcd) {
    var STEP = 15 * 60 * 1000;
    (function tick() {
      var left = STEP - (Date.now() % STEP);
      railcd.textContent = ("0" + Math.floor(left / 60000)).slice(-2) + ":" +
                           ("0" + Math.floor((left % 60000) / 1000)).slice(-2);
      setTimeout(tick, 1000);
    })();
  }

  /* ---- the hub's live panel: read the watcher's own log, so the clock on the page is the real one.
     The rows baked into index.html by hub_live.py stay if this fails; they are a real sweep, just an
     older one. */
  var live = document.querySelector(".wl");
  if (live && window.fetch) {
    fetch("proof/live.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.rows || !d.rows.length) return;
        var html = d.rows.map(function (x) {
          return '<li class="' + x.state + '"><b>' + x.name + '</b><i>' + x.at +
                 '</i><span>' + x.text + '</span></li>';
        }).join("");
        html += '<li class="sum"><b>' + d.sweeps + ' looks</b><i>' + d.last +
                '</i><span>' + d.changes + ' changes seen</span></li>';
        live.innerHTML = html;
        var rail = document.querySelector(".hubrail .status");
        if (rail) rail.innerHTML = "watching <b>" + d.pages + "</b> pages &middot; last look <b>" + d.last + "</b>";
        /* the post on the inside pages reads the same log as the hub panel. It used to print 576 checks
           and "6 pages armed" from markup written by hand, on a site whose whole claim is that the
           numbers are the watcher's own. */
        var post = document.querySelector(".post");
        if (post) {
          var set = function (k, v) {
            var el = post.querySelector('[data-f="' + k + '"]');
            if (el) el.textContent = v;
          };
          set("armed", d.pages + " pages armed");
          set("say", d.armed || "");
          set("checks", d.checks);
          set("sent", d.sent);
        }

        /* how old the log is, by the visitor's clock rather than the build's. The deployed file is only
           as fresh as the last push, so past two hours the line says so instead of implying freshness. */
        var age = document.querySelector(".wo");
        if (age && d.generated) {
          var t = Date.parse(d.generated);
          if (!isNaN(t)) {
            var mins = Math.max(0, Math.round((Date.now() - t) / 60000));
            var ago = mins < 2 ? "just now" : mins < 60 ? mins + " min ago" : Math.round(mins / 60) + " h ago";
            age.textContent = "as of " + d.last + ", logged " + ago;
            if (mins > 120) {
              age.classList.add("old");
              age.textContent += ". this page ships when we push";
            }
          }
        }
      })
      .catch(function () {});
  }
})();
