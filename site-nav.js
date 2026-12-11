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
        '<button type="button" class="nav-burger" id="navBurger" aria-expanded="false" aria-controls="siteLinks">Menu</button>' +
        '<nav class="site-links" id="siteLinks" aria-label="Primary">' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Product <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Product">' +
              '<div>' +
                '<a class="mlink" href="/features/glow-op-report"' + on("/features/glow-op-report") + '><strong>GLOW Op Report</strong><span>Device Lifecycle Intelligence Report.</span></a>' +
                '<a class="mlink" href="/integrations/deploy"' + on("/integrations/deploy") + '><strong>Deployment &amp; Integrations</strong><span>Intune, Agent-based, PowerShell, RMM, SCCM.</span></a>' +
                '<a class="mlink" href="/integrations/deploy"' + on("/integrations/deploy") + '><strong>Supported Devices</strong><span>Windows, Server, macOS, Linux agent scripts; iOS and Android via Intune.</span></a>' +
                '<a class="mlink" href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '><strong>Security</strong><span>Encrypted inventory. Each business stays in its own boundary.</span></a>' +
              '</div>' +
              '<div>' +
                '<a class="mlink" href="/features/harbor-clinic"' + on("/features/harbor-clinic") + '><strong>Demo</strong><span>Sample dashboard · Harbor Clinic, 148 devices.</span></a>' +
                '<a class="mlink" href="/app/"><strong>Live dashboard</strong><span>Open the devices you are signed into.</span></a>' +
                '<a class="mlink" href="/resources/tax-and-spend"' + on("/resources/tax-and-spend") + '><strong>Tax &amp; spend</strong><span>Potential tax and savings for GLOW Ops.</span></a>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Why GLOW Ops <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Why GLOW Ops">' +
              '<div>' +
                '<a class="mlink" href="/why/calendar-refresh"' + on("/why/calendar-refresh") + '><strong>The Problem</strong><span>Carbon and water spend are rising fast as AI strains resources; we must reduce hardware waste.</span></a>' +
                '<a class="mlink" href="/features/how-reports-are-made"' + on("/features/how-reports-are-made") + '><strong>The Solution</strong><span>Lightweight agents pull device data into a centralized database to produce curated lifecycle reports.</span></a>' +
                '<a class="mlink" href="/why/leverage"' + on("/why/leverage") + '><strong>Save Money and the Environment</strong><span>Extend healthy hardware life to lower replacement spend and avoid manufacturing carbon and water.</span></a>' +
              '</div>' +
              '<div>' +
                '<a class="mlink" href="/why/calendar-refresh#builder"><strong>The Team</strong><span>Endpoint and environmental specialists.</span></a>' +
                '<a class="mlink" href="/resources/screening-calculator"' + on("/resources/screening-calculator") + '><strong>Lifecycle Calculator</strong><span>Purchases and manufacturing CO₂e the policy skips.</span></a>' +
                '<a class="mlink" href="/resources/tax-and-spend"' + on("/resources/tax-and-spend") + '><strong>Tax &amp; spend</strong><span>OpEx versus CapEx, plus carbon evidence for a CPA.</span></a>' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<div class="nav-item"><a href="/pricing"' + on("/pricing") + '>Pricing</a></div>' +
          '<div class="nav-item"><a href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '>Security</a></div>' +
          '<div class="nav-item">' +
            '<button type="button" aria-expanded="false">Resources <span class="caret" aria-hidden="true">▾</span></button>' +
            '<div class="mega mega-2" role="group" aria-label="Resources">' +
              '<div>' +
                '<a class="mlink" href="/resources/facts"' + on("/resources/facts") + '><strong>Facts</strong><span>Water and carbon to make one laptop or desktop.</span></a>' +
                '<a class="mlink" href="/resources/sources"' + on("/resources/sources") + '><strong>Sources</strong><span>Papers and notes behind the claims.</span></a>' +
                '<a class="mlink" href="/security/tenant-isolation"' + on("/security/tenant-isolation") + '><strong>Security</strong><span>Encrypted, and only the people assigned to that business.</span></a>' +
              '</div>' +
              '<div>' +
                '<a class="mlink" href="/start/demo"' + on("/start/demo") + '><strong>Demo access</strong><span>Ask for a walkthrough on real devices.</span></a>' +
                '<a class="mlink" href="/why/market"' + on("/why/market") + '><strong>Market potential</strong><span>IT Leaders, CTOs, Business Owners, and anyone looking for device lifecycle.</span></a>' +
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
  if (document.querySelector(".eye-stage")) {
    nav.classList.add("is-home-hero");
    var syncNavScroll = function () {
      nav.classList.toggle("is-scrolled", window.scrollY > 36);
    };
    syncNavScroll();
    window.addEventListener("scroll", syncNavScroll, { passive: true });
  }
  if (!document.getElementById("siteFooter")) {
    var fStyle = document.createElement("style");
    fStyle.textContent =
      '.site-footer{background:#0D130B;color:#E6ECE0;border-top:1px solid rgba(255,255,255,.08);margin-top:clamp(3rem,6vw,5rem);font-family:"Archivo",system-ui,-apple-system,sans-serif;}' +
      '.sf-wrap{max-width:1240px;margin:0 auto;padding:clamp(3rem,6vw,4.5rem) clamp(1rem,4vw,2.5rem) 2rem;}' +
      '.sf-grid{display:grid;grid-template-columns:minmax(220px,1.35fr) repeat(4,minmax(130px,1fr));gap:2rem 2.25rem;padding-bottom:2.5rem;border-bottom:1px solid rgba(255,255,255,.10);}' +
      '@media(max-width:960px){.sf-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}' +
      '@media(max-width:540px){.sf-grid{grid-template-columns:1fr;}}' +
      '.sf-brand{display:inline-flex;align-items:center;gap:10px;color:#FFFFFF;text-decoration:none;font-weight:800;font-size:1.15rem;letter-spacing:-.02em;margin-bottom:.75rem;}' +
      '.sf-dot{width:10px;height:10px;border-radius:999px;background:#BFF747;box-shadow:0 0 12px rgba(191,247,71,.7);display:inline-block;}' +
      '.sf-desc{margin:0 0 1.2rem;color:rgba(230,236,224,.72);font-size:.9rem;line-height:1.6;max-width:30ch;}' +
      '.sf-social{display:flex;align-items:center;gap:.65rem;}' +
      '.sf-icon-btn{display:inline-flex;align-items:center;gap:.45rem;padding:.45rem .8rem;border-radius:999px;border:1px solid rgba(255,255,255,.16);color:#E6ECE0;text-decoration:none;font-size:.82rem;font-weight:600;transition:border-color .16s ease,background .16s ease,color .16s ease;}' +
      '.sf-icon-btn:hover{border-color:#BFF747;background:rgba(191,247,71,.12);color:#BFF747;}' +
      '.sf-icon-btn svg{width:15px;height:15px;fill:currentColor;flex-shrink:0;}' +
      '.sf-col h4{margin:0 0 .85rem;font-family:"IBM Plex Mono",monospace;font-size:.72rem;letter-spacing:.14em;text-transform:uppercase;color:#BFF747;font-weight:600;}' +
      '.sf-col ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.55rem;}' +
      '.sf-col a{color:rgba(230,236,224,.78);text-decoration:none;font-size:.88rem;line-height:1.4;transition:color .14s ease;}' +
      '.sf-col a:hover{color:#FFFFFF;}' +
      '.sf-bottom{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.75rem 1.5rem;padding-top:1.5rem;font-size:.8rem;color:rgba(230,236,224,.58);}' +
      '.sf-bottom strong{color:rgba(230,236,224,.85);font-weight:600;}' +
      '.sf-meta{display:flex;flex-wrap:wrap;gap:.5rem 1.15rem;align-items:center;}';
    document.head.appendChild(fStyle);

    var footer = document.createElement("footer");
    footer.className = "site-footer";
    footer.id = "siteFooter";
    footer.innerHTML =
      '<div class="sf-wrap">' +
        '<div class="sf-grid">' +
          '<div>' +
            '<a class="sf-brand" href="/"><span class="sf-dot" aria-hidden="true"></span>GLOW&nbsp;Ops</a>' +
            '<p class="sf-desc">Device Lifecycle Intelligence for IT leaders, CTOs, business owners, and technology teams. Cut hardware waste and quantify carbon and water savings on every serial.</p>' +
            '<div class="sf-social">' +
              '<a class="sf-icon-btn" href="https://www.linkedin.com/company/augmatic-holdings" target="_blank" rel="noopener" aria-label="LinkedIn">' +
                '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.88 8.56a1.68 1.68 0 0 0 1.68-1.68c0-.93-.75-1.69-1.68-1.69a1.69 1.69 0 0 0-1.69 1.69c0 .93.76 1.68 1.69 1.68m1.39 9.94v-8.37H5.5v8.37h2.77z"/></svg>' +
                '<span>LinkedIn</span>' +
              '</a>' +
              '<a class="sf-icon-btn" href="mailto:support@getglowop.com" aria-label="Email support">' +
                '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2m0 4-8 5-8-5V6l8 5 8-5v2z"/></svg>' +
                '<span>Email</span>' +
              '</a>' +
            '</div>' +
          '</div>' +
          '<div class="sf-col">' +
            '<h4>Product</h4>' +
            '<ul>' +
              '<li><a href="/features/glow-op-report">GLOW Op Report</a></li>' +
              '<li><a href="/integrations/deploy">Deployment &amp; Integrations</a></li>' +
              '<li><a href="/integrations/deploy#devices">Supported Devices</a></li>' +
              '<li><a href="/security/tenant-isolation">Security</a></li>' +
              '<li><a href="/features/harbor-clinic">Sample Dashboard</a></li>' +
              '<li><a href="/app/">Live Dashboard</a></li>' +
              '<li><a href="/pricing">Pricing</a></li>' +
            '</ul>' +
          '</div>' +
          '<div class="sf-col">' +
            '<h4>Why GLOW Ops</h4>' +
            '<ul>' +
              '<li><a href="/why/calendar-refresh">The Problem</a></li>' +
              '<li><a href="/features/how-reports-are-made">The Solution</a></li>' +
              '<li><a href="/why/leverage">Save Money &amp; Environment</a></li>' +
              '<li><a href="/why/calendar-refresh#builder">The Team</a></li>' +
              '<li><a href="/resources/screening-calculator">Lifecycle Calculator</a></li>' +
              '<li><a href="/resources/tax-and-spend">Tax &amp; Spend</a></li>' +
            '</ul>' +
          '</div>' +
          '<div class="sf-col">' +
            '<h4>Resources</h4>' +
            '<ul>' +
              '<li><a href="/resources/facts">Facts</a></li>' +
              '<li><a href="/resources/sources">Sources</a></li>' +
              '<li><a href="/start/demo">Demo Access</a></li>' +
              '<li><a href="/why/market">Market Potential</a></li>' +
              '<li><a href="/partner/sign-up">Start 14-Day Trial</a></li>' +
            '</ul>' +
          '</div>' +
          '<div class="sf-col">' +
            '<h4>Contact &amp; Legal</h4>' +
            '<ul>' +
              '<li><a href="mailto:support@getglowop.com">support@getglowop.com</a></li>' +
              '<li><a href="/support">Customer Support</a></li>' +
              '<li><a href="/privacy">Privacy Policy</a></li>' +
              '<li><a href="/terms">Terms of Service</a></li>' +
            '</ul>' +
          '</div>' +
        '</div>' +
        '<div class="sf-bottom">' +
          '<div class="sf-meta">' +
            '<span><strong>Augmatic Holdings LLC</strong> · New York LLC · Formed 2026</span>' +
            '<span>·</span>' +
            '<span>GLOW Ops is an operating brand of Augmatic Holdings LLC.</span>' +
          '</div>' +
          '<span>&copy; 2026 Augmatic Holdings LLC. All rights reserved.</span>' +
        '</div>' +
      '</div>';
    document.body.appendChild(footer);
  }
  if (!document.querySelector('script[src*="site-motion.js"]')) {
    var motion = document.createElement("script");
    motion.src = "/site-motion.js?v=20261202fix2";
    motion.defer = true;
    document.body.appendChild(motion);
  }
  if (!window.matchMedia("(max-width: 959px)").matches && !document.querySelector('script[src*="eye-companion.js"]')) {
    var eyeComp = document.createElement("script");
    eyeComp.src = "/assets/eye-companion.js?v=20261211eye1";
    eyeComp.defer = true;
    document.body.appendChild(eyeComp);
  }
})();
