(function () {
  var path = (location.pathname || "/").replace(/\/index\.html$/, "/");
  if (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  function on(href) {
    var p = href.split("#")[0];
    return p === path ? ' aria-current="page"' : "";
  }
  var html =
    '<header class="site-nav" id="siteNav">' +
      '<div class="site-nav-inner">' +
        '<a class="wordmark" href="/"><span class="dot" aria-hidden="true"></span>GLOW&nbsp;Ops</a>' +
        '<details class="dev-note">' +
          '<summary class="dev-note-summary">' +
            '<span class="dev-note-label">In development</span>' +
            '<span class="dev-note-i" aria-hidden="true">i</span>' +
          '</summary>' +
          '<div class="dev-note-panel">' +
            '<p>Want to try GLOW Ops with a free-use license? No gimmicks — one account for testing and five devices for now. Create an account, then send us that sign-up email and we will issue the license.</p>' +
            '<a href="/start/free-license">Request a free-use license</a>' +
          '</div>' +
        '</details>' +
        '<button type="button" class="nav-burger" id="navBurger" aria-expanded="false" aria-controls="siteLinks">Menu</button>' +
        '<nav class="site-links" id="siteLinks" aria-label="Primary">' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Product <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega" role="group" aria-label="Product">' +
              '<div>' +
                '<p class="mega-col-label">Devices</p>' +
                '<a class="mlink" href="/features/glow-op-report"' + on("/features/glow-op-report") + '><strong>GLOW Op Report</strong><span>The keep / repair / recycle call, per serial.</span></a>' +
                '<a class="mlink" href="/features/how-reports-are-made"' + on("/features/how-reports-are-made") + '><strong>How it is made</strong><span>Intune, RMM, agent, or SCCM. One report.</span></a>' +
                '<a class="mlink" href="/integrations/deploy"' + on("/integrations/deploy") + '><strong>How to deploy</strong><span>Windows, Windows Server, macOS, and Intune for iOS, Android, and Linux.</span></a>' +
                '<a class="mlink" href="/features/repair-pile"' + on("/features/repair-pile") + '><strong>Repair pile</strong><span>Ship or drop off the batteries and disks. Buy the rest.</span></a>' +
              '</div>' +
              '<div>' +
                '<p class="mega-col-label">See it</p>' +
                '<a class="mlink" href="/features/harbor-clinic"' + on("/features/harbor-clinic") + '><strong>Sample dashboard</strong><span>Harbor Clinic, 148 devices.</span></a>' +
                '<a class="mlink" href="/app/"><strong>Live dashboard</strong><span>The devices you are signed into.</span></a>' +
              '</div>' +
              '<a class="mega-promo" href="/resources/tax-and-spend">' +
                '<b>Lower near-term taxable income</b>' +
                '<span>Repair and keep as OpEx. Calendar refresh is the CapEx you skip.</span>' +
                '<em>Tax &amp; spend →</em>' +
              '</a>' +
            '</div>' +
          '</div>' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Why GLOWOps <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Why GLOWOps">' +
              '<div>' +
                '<p class="mega-col-label">The argument</p>' +
                '<a class="mlink" href="/why/calendar-refresh"' + on("/why/calendar-refresh") + '><strong>The problem</strong><span>The calendar is buying laptops your devices do not need.</span></a>' +
                '<a class="mlink" href="/why/calendar-refresh#builder"><strong>The team</strong><span>Years on Intune, Entra, and devices. Environment science degrees.</span></a>' +
              '</div>' +
              '<div>' +
                '<p class="mega-col-label">Numbers</p>' +
                '<a class="mlink" href="/resources/screening-calculator"' + on("/resources/screening-calculator") + '><strong>Calculator</strong><span>Purchases and manufacturing CO₂e the policy skips.</span></a>' +
                '<a class="mlink" href="/resources/tax-and-spend"' + on("/resources/tax-and-spend") + '><strong>Tax &amp; spend</strong><span>OpEx versus CapEx, plus carbon evidence for a CPA.</span></a>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Learn more <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Learn more">' +
              '<div>' +
                '<p class="mega-col-label">Talk to us</p>' +
                '<a class="mlink" href="/start/demo"' + on("/start/demo") + '><strong>Get a demo</strong><span>A walkthrough of your devices, not a slide deck.</span></a>' +
              '</div>' +
              '<div>' +
                '<p class="mega-col-label">Use it</p>' +
                '<a class="mlink" href="/partner/sign-up"' + on("/partner/sign-up") + '><strong>Try it free</strong><span>14-day trial · 5 devices · then $50 platform (5 included).</span></a>' +
                '<a class="mlink" href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '><strong>Per-business security</strong><span>Another company id cannot read your devices.</span></a>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<div class="nav-item"><a href="/pricing"' + on("/pricing") + '>Pricing</a></div>' +
          '<div class="nav-item"><a href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '>Security</a></div>' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Helpful resources <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Helpful resources">' +
              '<div>' +
                '<p class="mega-col-label">Read</p>' +
                '<a class="mlink" href="/resources/sources#facts"' + on("/resources/sources") + '><strong>Facts</strong><span>Water and carbon to make one laptop or desktop.</span></a>' +
                '<a class="mlink" href="/resources/sources"' + on("/resources/sources") + '><strong>Sources</strong><span>Papers and notes behind the claims.</span></a>' +
                '<a class="mlink" href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '><strong>Security</strong><span>Encrypted, and only the people assigned to that business.</span></a>' +
              '</div>' +
              '<div>' +
                '<p class="mega-col-label">Talk</p>' +
                '<a class="mlink" href="/start/early-access"' + on("/start/early-access") + '><strong>Early access</strong><span>Ask for a walkthrough on real devices.</span></a>' +
                '<a class="mlink" href="/features/glow-op-report"' + on("/features/glow-op-report") + '><strong>Sample rows</strong><span>Five devices, five calls.</span></a>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<div class="nav-mobile-auth" aria-label="Account">' +
            '<a class="nav-mobile-signin" href="/partner/sign-in">Sign in</a>' +
            '<a class="nav-mobile-cta" href="/partner/sign-up">Start free trial</a>' +
          '</div>' +
        '</nav>' +
        '<a class="nav-signin" href="/partner/sign-in">Sign in</a>' +
        '<a class="nav-cta" href="/partner/sign-up">Start free trial</a>' +
      '</div>' +
    '</header>';
  var mount = document.getElementById("site-nav");
  if (!mount) return;
  mount.outerHTML = html;
  var nav = document.getElementById("siteNav");
  var burger = document.getElementById("navBurger");
  burger.addEventListener("click", function () {
    var open = nav.classList.toggle("is-open");
    burger.setAttribute("aria-expanded", open ? "true" : "false");
  });
  nav.querySelectorAll(".nav-item > button").forEach(function (btn) {
    btn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      var item = btn.parentElement;
      var willOpen = !item.classList.contains("open");
      nav.querySelectorAll(".nav-item.open").forEach(function (el) {
        el.classList.remove("open");
        var b = el.querySelector(":scope > button");
        if (b) b.setAttribute("aria-expanded", "false");
      });
      if (willOpen) {
        item.classList.add("open");
        btn.setAttribute("aria-expanded", "true");
      }
    });
  });
  document.addEventListener("click", function (ev) {
    if (!nav.contains(ev.target)) {
      nav.querySelectorAll(".nav-item.open").forEach(function (el) { el.classList.remove("open"); });
    }
    document.querySelectorAll("details.dev-note[open]").forEach(function (el) {
      if (!el.contains(ev.target)) el.removeAttribute("open");
    });
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      nav.classList.remove("is-open");
      burger.setAttribute("aria-expanded", "false");
      nav.querySelectorAll(".nav-item.open").forEach(function (el) { el.classList.remove("open"); });
      document.querySelectorAll("details.dev-note[open]").forEach(function (el) { el.removeAttribute("open"); });
    }
  });
  if (!document.querySelector('script[src*="site-motion.js"]')) {
    var motion = document.createElement("script");
    motion.src = "/site-motion.js?v=20261202fix2";
    motion.defer = true;
    document.body.appendChild(motion);
  }
})();
