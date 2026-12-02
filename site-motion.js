(function () {
  if (window.__glowSiteMotion) return;
  window.__glowSiteMotion = true;

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fine = window.matchMedia("(pointer: fine)").matches;

  /* ---- glowing eyeball cursor ---- */
  if (fine && !reduce) {
    document.documentElement.classList.add("has-eye-cursor");
    var eye = document.createElement("div");
    eye.className = "eye-cursor";
    eye.setAttribute("aria-hidden", "true");
    document.body.appendChild(eye);
    var x = window.innerWidth / 2;
    var y = window.innerHeight / 2;
    var tx = x;
    var ty = y;
    var hovering = false;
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
      hovering = !!t.closest("a, button, summary, .door, .ledger-row, [data-expand], .mark-info, .nav-cta, input, select, textarea, label");
      eye.classList.toggle("is-hot", hovering);
    });
    function tick() {
      x += (tx - x) * 0.28;
      y += (ty - y) * 0.28;
      eye.style.transform = "translate(" + x + "px," + y + "px) translate(-50%,-50%)";
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  /* ---- scroll reveals ---- */
  var reveals = document.querySelectorAll(".reveal, .ledger-row, .door, .supply-figure, .faq-item, .sec-head, .report-card");
  if (reveals.length) {
    if (reduce) {
      reveals.forEach(function (el) {
        el.classList.add("is-in");
      });
    } else if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-in");
              io.unobserve(entry.target);
            }
          });
        },
        { rootMargin: "0px 0px -8% 0px", threshold: 0.12 }
      );
      reveals.forEach(function (el) {
        el.classList.add("reveal-ready");
        io.observe(el);
      });
    }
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

  /* ---- ledger expand ---- */
  document.querySelectorAll(".ledger-row").forEach(function (row) {
    var src = row.querySelector(".src");
    if (!src) return;
    row.classList.add("is-expandable");
    row.setAttribute("tabindex", "0");
    row.setAttribute("role", "button");
    row.setAttribute("aria-expanded", "false");
    function toggle() {
      var open = row.classList.toggle("is-open");
      row.setAttribute("aria-expanded", open ? "true" : "false");
    }
    row.addEventListener("click", toggle);
    row.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        toggle();
      }
    });
  });

  /* ---- report card expand ---- */
  var card = document.querySelector(".hero .report-card");
  if (card) {
    var more = card.querySelector(".rc-more");
    if (more) {
      more.hidden = true;
      card.classList.add("is-expandable");
      card.setAttribute("tabindex", "0");
      card.setAttribute("role", "button");
      card.setAttribute("aria-expanded", "false");
      function toggleCard() {
        var open = card.classList.toggle("is-open");
        card.setAttribute("aria-expanded", open ? "true" : "false");
        more.hidden = !open;
      }
      card.addEventListener("click", function (ev) {
        if (ev.target.closest("a, button")) return;
        toggleCard();
      });
      card.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          toggleCard();
        }
      });
    }
  }

  /* ---- deploy doors: collapse long copy until opened ---- */
  document.querySelectorAll("#deploy .door").forEach(function (door) {
    var body = door.querySelector("span:last-of-type");
    if (!body || body.textContent.length < 90) return;
    door.classList.add("is-expandable");
    body.classList.add("door-body");
    var teaser = document.createElement("span");
    teaser.className = "door-teaser";
    teaser.textContent = "Tap for deploy steps";
    door.insertBefore(teaser, body);
    door.setAttribute("aria-expanded", "false");
    door.addEventListener("click", function (ev) {
      if (door.classList.contains("is-open")) return;
      ev.preventDefault();
      door.classList.add("is-open");
      door.setAttribute("aria-expanded", "true");
      teaser.hidden = true;
    });
  });
})();
