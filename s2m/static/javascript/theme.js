/* S2M — theme switch (auto by OS, manual override) + mobile nav */
(function () {
  "use strict";
  var root = document.documentElement;
  var KEY = "s2m-theme";

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    if (window.S2M && typeof window.S2M.recolorCharts === "function") {
      setTimeout(window.S2M.recolorCharts, 30);
    }
  }

  // manual toggle
  var btn = document.getElementById("themeToggle");
  if (btn) {
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try { localStorage.setItem(KEY, next); } catch (e) {}
      apply(next);
    });
  }

  // follow the OS until the user chooses manually
  try {
    var mq = matchMedia("(prefers-color-scheme: dark)");
    var onChange = function (ev) {
      var saved = null;
      try { saved = localStorage.getItem(KEY); } catch (e) {}
      if (!saved) apply(ev.matches ? "dark" : "light");
    };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  } catch (e) {}

  // mobile navigation
  var mob = document.getElementById("navToggleMob");
  var links = document.getElementById("navLinks");
  if (mob && links) {
    mob.addEventListener("click", function () { links.classList.toggle("open"); });
    links.addEventListener("click", function (e) {
      if (e.target.closest("a")) links.classList.remove("open");
    });
  }
})();
