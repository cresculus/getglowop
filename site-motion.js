(function () {
  if (window.__glowSiteMotion) return;
  window.__glowSiteMotion = true;

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fineDesktop =
    window.matchMedia("(pointer: fine)").matches &&
    window.matchMedia("(min-width: 901px)").matches;

  /* ---- glowing eyeball cursor (desktop only) ---- */
  if (fineDesktop && !reduce) {
    document.documentElement.classList.add("has-eye-cursor");
    var eye = document.createElement("div");
    eye.className = "eye-cursor";
    eye.setAttribute("aria-hidden", "true");
    document.body.appendChild(eye);
    var x = -100;
    var y = -100;
    var tx = x;
    var ty = y;
    window.addEventListener(
      "pointermove",
      function (ev) {
        tx = ev.clientX;
        ty = ev.clientY;
        eye.classList.add("is-on");
      },
      { passive: true }
    );
    window.addEventListener("pointerdown", function () {
      eye.classList.add("is-press");
    });
    window.addEventListener("pointerup", function () {
      eye.classList.remove("is-press");
    });
    document.addEventListener("mouseover", function (ev) {
      var t = ev.target;
      if (!(t instanceof Element)) return;
      eye.classList.toggle(
        "is-hot",
        !!t.closest("a, button, summary, .door, .faq-item h3, .mark-info, .nav-cta, input, select, textarea, label")
      );
    });
    function tick() {
      x += (tx - x) * 0.28;
      y += (ty - y) * 0.28;
      eye.style.transform = "translate(" + x + "px," + y + "px) translate(-50%,-50%)";
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  /* ---- light scroll reveal (never leave content invisible) ---- */
  if (!reduce && "IntersectionObserver" in window) {
    var reveals = document.querySelectorAll(
      ".ledger-row, #doors .door, .supply-figure, #faq .faq-item, .sec-head"
    );
    var io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-in");
            io.unobserve(entry.target);
          }
        });
      },
      { rootMargin: "0px 0px -4% 0px", threshold: 0.01 }
    );
    reveals.forEach(function (el) {
      el.classList.add("reveal-ready");
      io.observe(el);
    });
    // Failsafe: if anything is still hidden after load+scroll settle, show it.
    window.setTimeout(function () {
      document.querySelectorAll(".reveal-ready:not(.is-in)").forEach(function (el) {
        el.classList.add("is-in");
      });
    }, 1200);
  }

  /* ---- FAQ: normalize loose h3/p into homepage-style cards ---- */
  (function () {
    var faq = document.getElementById("faq");
    if (!faq) return;
    var wrap = faq.querySelector(".wrap") || faq;
    if (wrap.querySelector(".faq-list")) return;
    var nodes = Array.prototype.slice.call(wrap.children);
    var pairs = [];
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      if (n.tagName === "H3" && nodes[i + 1] && nodes[i + 1].tagName === "P") {
        pairs.push([n, nodes[i + 1]]);
        i++;
      }
    }
    if (!pairs.length) return;
    var list = document.createElement("div");
    list.className = "faq-list";
    pairs.forEach(function (pair) {
      var art = document.createElement("article");
      art.className = "faq-item";
      art.appendChild(pair[0]);
      art.appendChild(pair[1]);
      list.appendChild(art);
    });
    wrap.appendChild(list);
  })();

  /* ---- FAQ accordion ---- */
  document.querySelectorAll("#faq .faq-item").forEach(function (item) {
    var h = item.querySelector("h3");
    var p = item.querySelector("p");
    if (!h || !p) return;
    item.classList.add("is-accordion");
    h.setAttribute("tabindex", "0");
    h.setAttribute("role", "button");
    h.setAttribute("aria-expanded", "false");
    p.hidden = true;
    function toggle() {
      var open = item.classList.toggle("is-open");
      h.setAttribute("aria-expanded", open ? "true" : "false");
      p.hidden = !open;
    }
    h.addEventListener("click", toggle);
    h.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        toggle();
      }
    });
  });
})();
