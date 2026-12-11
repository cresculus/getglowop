(function () {
  if (typeof window === "undefined" || window.matchMedia("(max-width: 959px)").matches) return;
  if (document.getElementById("glowEyeCompanion")) return;

  var style = document.createElement("style");
  style.textContent =
    '@media (max-width: 959px){#glowEyeCompanion,#glowAiPanel{display:none!important;}}' +
    '#glowEyeCompanion{' +
      'position:fixed;right:24px;bottom:26px;z-index:9990;display:flex;align-items:center;gap:10px;' +
      'opacity:0;transform:translateY(18px) scale(.92);pointer-events:none;' +
      'transition:opacity .38s cubic-bezier(.22,1,.36,1),transform .38s cubic-bezier(.22,1,.36,1);' +
      'font-family:"Archivo",system-ui,-apple-system,sans-serif;' +
    '}' +
    '#glowEyeCompanion.is-visible{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}' +
    '.gec-tip{' +
      'background:rgba(13,19,11,.92);color:#EBF2E2;border:1px solid rgba(191,247,71,.32);' +
      'padding:7px 12px;border-radius:999px;font-size:.78rem;font-weight:600;letter-spacing:-.01em;' +
      'box-shadow:0 10px 26px rgba(0,0,0,.22);backdrop-filter:blur(10px);white-space:nowrap;' +
      'opacity:0;transform:translateX(8px);transition:opacity .22s ease,transform .22s ease;pointer-events:none;' +
    '}' +
    '#glowEyeCompanion:hover .gec-tip,#glowEyeCompanion.show-tip .gec-tip{opacity:1;transform:translateX(0);}' +
    '.gec-btn{' +
      'position:relative;width:62px;height:62px;border-radius:999px;border:1.5px solid rgba(191,247,71,.55);' +
      'background:radial-gradient(circle at 35% 30%,#232b1f,#0a0f08 75%);cursor:pointer;padding:0;' +
      'box-shadow:0 14px 34px rgba(0,0,0,.32),0 0 22px rgba(191,247,71,.28);' +
      'display:grid;place-items:center;transition:transform .2s ease,box-shadow .2s ease;overflow:hidden;' +
    '}' +
    '.gec-btn:hover{transform:scale(1.06);box-shadow:0 16px 40px rgba(0,0,0,.38),0 0 30px rgba(191,247,71,.48);}' +
    '.gec-sclera{' +
      'width:44px;height:44px;border-radius:999px;position:relative;overflow:hidden;' +
      'background:radial-gradient(circle at 38% 35%,#ffffff 0%,#e7efe0 65%,#b9c8ad 100%);' +
      'box-shadow:inset 0 2px 6px rgba(0,0,0,.35);display:grid;place-items:center;' +
      'transition:transform .12s ease;' +
    '}' +
    '.gec-btn.is-blinking .gec-sclera{transform:scaleY(.08);}' +
    '.gec-iris{' +
      'width:24px;height:24px;border-radius:999px;position:relative;display:grid;place-items:center;' +
      'background:radial-gradient(circle at 40% 35%,#d8ff7a 0%,#9be622 48%,#3f6b06 88%,#1b2f03 100%);' +
      'box-shadow:0 0 8px rgba(191,247,71,.65);will-change:transform;' +
    '}' +
    '.gec-pupil{width:10px;height:10px;border-radius:999px;background:#090d07;position:relative;}' +
    '.gec-pupil::after{content:"";position:absolute;top:1.5px;left:2px;width:3.5px;height:3.5px;border-radius:999px;background:#fff;opacity:.9;}' +
    '#glowAiPanel{' +
      'position:fixed;right:24px;bottom:98px;z-index:9991;width:360px;max-width:calc(100vw - 48px);' +
      'background:#FFFFFF;color:#0D130B;border:1px solid rgba(13,19,11,.12);border-radius:22px;' +
      'box-shadow:0 24px 64px rgba(13,19,11,.22),0 4px 14px rgba(13,19,11,.08);' +
      'display:flex;flex-direction:column;overflow:hidden;font-family:"Archivo",system-ui,-apple-system,sans-serif;' +
      'opacity:0;transform:translateY(14px) scale(.96);pointer-events:none;' +
      'transition:opacity .24s cubic-bezier(.22,1,.36,1),transform .24s cubic-bezier(.22,1,.36,1);' +
    '}' +
    '#glowAiPanel.is-open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}' +
    '.gai-head{' +
      'background:#0D130B;color:#fff;padding:14px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;' +
    '}' +
    '.gai-head-l{display:flex;align-items:center;gap:9px;}' +
    '.gai-dot{width:9px;height:9px;border-radius:999px;background:#BFF747;box-shadow:0 0 10px rgba(191,247,71,.8);}' +
    '.gai-head strong{font-size:.92rem;font-weight:700;display:block;line-height:1.2;}' +
    '.gai-head span{font-size:.72rem;color:rgba(255,255,255,.68);display:block;}' +
    '.gai-close{background:transparent;border:0;color:rgba(255,255,255,.75);cursor:pointer;font-size:1.2rem;line-height:1;padding:4px 6px;border-radius:8px;}' +
    '.gai-close:hover{background:rgba(255,255,255,.12);color:#fff;}' +
    '.gai-msgs{padding:14px;display:flex;flex-direction:column;gap:10px;max-height:300px;overflow-y:auto;background:#F6F8F3;}' +
    '.gai-msg{padding:10px 12px;border-radius:14px;font-size:.84rem;line-height:1.5;max-width:90%;}' +
    '.gai-msg.bot{background:#FFFFFF;border:1px solid rgba(13,19,11,.08);color:#1E261A;align-self:flex-start;}' +
    '.gai-msg.user{background:#0D130B;color:#FFFFFF;align-self:flex-end;}' +
    '.gai-msg a{color:#3F6B06;font-weight:700;text-decoration:underline;}' +
    '.gai-typing{display:inline-flex;align-items:center;gap:5px;padding:10px 14px;}' +
    '.gai-typing i{width:6px;height:6px;border-radius:999px;background:#4C7A06;opacity:.35;animation:gaiDot 1.1s infinite ease-in-out;}' +
    '.gai-typing i:nth-child(2){animation-delay:.18s;}' +
    '.gai-typing i:nth-child(3){animation-delay:.36s;}' +
    '@keyframes gaiDot{0%,80%,100%{opacity:.28;transform:translateY(0);}40%{opacity:1;transform:translateY(-3px);}}' +
    '.gai-chips{padding:8px 14px 10px;display:flex;flex-wrap:wrap;gap:6px;background:#F6F8F3;border-top:1px solid rgba(13,19,11,.06);}' +
    '.gai-chip{background:#FFFFFF;border:1px solid rgba(13,19,11,.14);border-radius:999px;padding:5px 10px;font-size:.74rem;font-weight:600;color:#1E261A;cursor:pointer;transition:border-color .14s ease,background .14s ease;}' +
    '.gai-chip:hover{border-color:#4C7A06;background:#EEF7D6;}' +
    '.gai-form{display:flex;gap:8px;padding:10px 12px;background:#FFFFFF;border-top:1px solid rgba(13,19,11,.08);}' +
    '.gai-form input{flex:1;border:1px solid rgba(13,19,11,.16);border-radius:999px;padding:8px 13px;font-size:.84rem;outline:none;font-family:inherit;}' +
    '.gai-form input:focus{border-color:#4C7A06;box-shadow:0 0 0 3px rgba(191,247,71,.32);}' +
    '.gai-form button{background:#BFF747;color:#0D130B;border:0;border-radius:999px;padding:8px 14px;font-size:.82rem;font-weight:700;cursor:pointer;}' +
    '.gai-form button:hover{background:#b0ee2e;}';
  document.head.appendChild(style);

  var wrap = document.createElement("div");
  wrap.id = "glowEyeCompanion";
  wrap.innerHTML =
    '<span class="gec-tip">Ask GLOW Ops AI</span>' +
    '<button type="button" class="gec-btn" id="gecBtn" aria-label="Open GLOW Ops AI Assistant" aria-expanded="false">' +
      '<span class="gec-sclera"><span class="gec-iris" id="gecIris"><span class="gec-pupil"></span></span></span>' +
    '</button>';
  document.body.appendChild(wrap);

  var panel = document.createElement("aside");
  panel.id = "glowAiPanel";
  panel.setAttribute("aria-label", "GLOW Ops AI Assistant");
  panel.innerHTML =
    '<div class="gai-head">' +
      '<div class="gai-head-l"><span class="gai-dot"></span><div><strong>GLOW Ops AI</strong><span>Ask anything about the platform</span></div></div>' +
      '<button type="button" class="gai-close" id="gaiClose" aria-label="Close">&times;</button>' +
    '</div>' +
    '<div class="gai-msgs" id="gaiMsgs">' +
      '<div class="gai-msg bot">Hi! I’m the GLOW Ops assistant. Ask me how Device Lifecycle Intelligence works, supported devices, pricing, security, or carbon &amp; water savings.</div>' +
    '</div>' +
    '<div class="gai-chips" id="gaiChips">' +
      '<button type="button" class="gai-chip" data-q="What is GLOW Ops?">What is GLOW Ops?</button>' +
      '<button type="button" class="gai-chip" data-q="How does pricing work?">Pricing</button>' +
      '<button type="button" class="gai-chip" data-q="What devices are supported?">Supported devices</button>' +
      '<button type="button" class="gai-chip" data-q="How much water and CO2e is saved?">Water &amp; CO₂e</button>' +
      '<button type="button" class="gai-chip" data-q="How is my data secured?">Security</button>' +
    '</div>' +
    '<form class="gai-form" id="gaiForm">' +
      '<input type="text" id="gaiInput" placeholder="Ask about GLOW Ops..." autocomplete="off" />' +
      '<button type="submit">Ask</button>' +
    '</form>';
  document.body.appendChild(panel);

  var btn = document.getElementById("gecBtn");
  var iris = document.getElementById("gecIris");
  var closeBtn = document.getElementById("gaiClose");
  var msgs = document.getElementById("gaiMsgs");
  var form = document.getElementById("gaiForm");
  var input = document.getElementById("gaiInput");

  // Visibility: on homepage, reveal smoothly after scrolling past the hero eyeball; on subpages, show immediately
  var heroEye = document.getElementById("top");
  function updateVisibility() {
    if (!heroEye) {
      wrap.classList.add("is-visible");
      return;
    }
    var rect = heroEye.getBoundingClientRect();
    if (rect.bottom < window.innerHeight * 0.35) {
      wrap.classList.add("is-visible");
    } else if (!panel.classList.contains("is-open")) {
      wrap.classList.remove("is-visible");
    }
  }
  updateVisibility();
  window.addEventListener("scroll", updateVisibility, { passive: true });

  // Smooth cursor tracking for the iris
  var targetX = 0, targetY = 0, curX = 0, curY = 0;
  window.addEventListener("mousemove", function (e) {
    var r = btn.getBoundingClientRect();
    var cx = r.left + r.width / 2;
    var cy = r.top + r.height / 2;
    var dx = e.clientX - cx;
    var dy = e.clientY - cy;
    var angle = Math.atan2(dy, dx);
    var dist = Math.min(8, Math.hypot(dx, dy) / 36);
    targetX = Math.cos(angle) * dist;
    targetY = Math.sin(angle) * dist;
  }, { passive: true });

  function tick() {
    curX += (targetX - curX) * 0.16;
    curY += (targetY - curY) * 0.16;
    iris.style.transform = "translate3d(" + curX.toFixed(2) + "px," + curY.toFixed(2) + "px,0)";
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  // Subtle natural blink every 4-7 seconds
  function scheduleBlink() {
    setTimeout(function () {
      btn.classList.add("is-blinking");
      setTimeout(function () { btn.classList.remove("is-blinking"); }, 140);
      scheduleBlink();
    }, 4000 + Math.random() * 3200);
  }
  scheduleBlink();

  // Open / close AI drawer
  function togglePanel(open) {
    var next = typeof open === "boolean" ? open : !panel.classList.contains("is-open");
    panel.classList.toggle("is-open", next);
    btn.setAttribute("aria-expanded", next ? "true" : "false");
    if (next) {
      wrap.classList.add("is-visible");
      setTimeout(function () { input.focus(); }, 180);
    }
  }
  btn.addEventListener("click", function () { togglePanel(); });
  closeBtn.addEventListener("click", function () { togglePanel(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && panel.classList.contains("is-open")) togglePanel(false);
  });

  var chipsEl = document.getElementById("gaiChips");
  var isThinking = false;

  function setChips(list) {
    if (!chipsEl || !list || !list.length) return;
    chipsEl.innerHTML = list.map(function (label) {
      return '<button type="button" class="gai-chip" data-q="' + label.replace(/"/g, "&quot;") + '">' + label + '</button>';
    }).join("");
  }

  function answerFor(q) {
    var s = (q || "").toLowerCase();
    if (/^(hi|hey|hello|yo|sup|good morning|good afternoon)\b/.test(s)) {
      return {
        html: 'Hey! I can help you explore <strong>GLOW Ops</strong> — ask me about how device scoring works, supported integrations, pricing, security, or carbon &amp; water savings.',
        chips: ["What is GLOW Ops?", "How does pricing work?", "What devices are supported?"]
      };
    }
    if (/\b(thanks|thank you|thx|appreciate)\b/.test(s)) {
      return {
        html: 'You’re welcome! Whenever you’re ready to see it on your own fleet, you can <a href="/partner/sign-up">start a 14-day free trial</a> or <a href="/start/demo">book a live demo</a>.',
        chips: ["Start 14-day trial", "Book a demo", "How is data secured?"]
      };
    }
    if (/(score|keep|repair|redeploy|refresh|recycle|ghost|0-100|call)/.test(s)) {
      return {
        html: 'Every enrolled device gets a <strong>0–100 GLOW Score</strong> based on battery health, memory pressure, disk health, age, warranty, and check-in activity — paired with one clear action: <strong>Keep</strong>, <strong>Repair</strong>, <strong>Redeploy</strong>, <strong>Refresh</strong>, <strong>Recycle</strong>, or <strong>Ghost</strong>. <a href="/features/glow-op-report">See a sample report →</a>',
        chips: ["How much water and CO₂e is saved?", "What devices are supported?", "How does pricing work?"]
      };
    }
    if (/(price|pricing|cost|trial|free|cancel|contract|overage|how much|plan|bill)/.test(s)) {
      return {
        html: 'GLOW Ops is <strong>$50/month</strong> with <strong>5 devices included</strong> and unlimited businesses. Additional devices bill on a low graduated rate ($0.10–$0.25/device). Start with a <a href="/partner/sign-up">14-day free trial</a> ($0 today, no contract, cancel anytime) or review <a href="/pricing">full pricing →</a>',
        chips: ["What devices are supported?", "How is my data secured?", "Book a demo"]
      };
    }
    if (/(device|intune|rmm|sccm|configmgr|mac|macos|linux|windows|server|ios|android|phone|deploy|install|agent|powershell|connect|ninja|datto|connectwise)/.test(s)) {
      return {
        html: 'GLOW Ops connects via <strong>Microsoft Intune</strong>, <strong>RMM</strong> (NinjaOne, Datto, ConnectWise, N-able), <strong>SCCM / ConfigMgr</strong>, PowerShell, or our lightweight agent. We support <strong>Windows, Windows Server, macOS, Linux</strong> (via agent scripts), plus <strong>iOS &amp; Android</strong> via Intune. <a href="/integrations/deploy">View Deployment &amp; Integrations →</a>',
        chips: ["How is my data secured?", "How does scoring work?", "How does pricing work?"]
      };
    }
    if (/(water|carbon|co2|environment|fact|source|cite|citation|paper|ai|scarcity|problem|ewaste|e-waste|sustainab)/.test(s)) {
      return {
        html: 'Manufacturing a single laptop consumes roughly <strong>50,000 gallons of water</strong> and <strong>300 kg CO₂e</strong> before it ever boots. As AI infrastructure strains global water and power resources, extending healthy hardware life is one of the fastest ways to cut waste. Explore <a href="/resources/facts">Facts</a> and <a href="/resources/sources">Sources</a>.',
        chips: ["How does GLOW Ops save money?", "Open Lifecycle Calculator", "How does scoring work?"]
      };
    }
    if (/(secur|encrypt|privacy|tenant|isolat|keystroke|file|mail|delete|audit|trust)/.test(s)) {
      return {
        html: 'All telemetry is <strong>encrypted in transit and at rest</strong> with strict per-business tenant isolation. GLOW Ops reads hardware and health metrics only — never files, email, keystrokes, or screens — and deleting a device removes its data. <a href="/security/tenant-isolation">Read Security details →</a>',
        chips: ["What devices are supported?", "How does pricing work?", "Book a demo"]
      };
    }
    if (/(tax|opex|capex|cpa|roi|budget|save|money|finance|cfo|calc|calculator)/.test(s)) {
      return {
        html: 'Repairing healthy hardware keeps spend on <strong>OpEx</strong> instead of triggering large capitalized <strong>CapEx</strong> refreshes — and every report row carries cited CO₂e and water savings for finance and CPAs. Check <a href="/resources/tax-and-spend">Tax &amp; Spend</a> or run your fleet in the <a href="/resources/screening-calculator">Lifecycle Calculator →</a>',
        chips: ["How much water and CO₂e is saved?", "See a sample report", "How does pricing work?"]
      };
    }
    if (/(team|who|founder|built|augmatic|company|llc|specialist)/.test(s)) {
      return {
        html: 'GLOW Ops is built by <strong>endpoint and environmental specialists</strong> and operated by <strong>Augmatic Holdings LLC</strong> (a New York LLC formed in 2026). <a href="/why/calendar-refresh#builder">Meet the team →</a>',
        chips: ["What is GLOW Ops?", "Book a demo", "How is my data secured?"]
      };
    }
    if (/(demo|sample|harbor|contact|email|support|walkthrough|call|talk|human)/.test(s)) {
      return {
        html: 'You can <a href="/start/demo">book a live walkthrough</a> on your real devices, inspect the <a href="/features/glow-op-report">Harbor Clinic sample report</a>, or email us directly at <a href="mailto:support@getglowop.com">support@getglowop.com</a>.',
        chips: ["How does pricing work?", "What devices are supported?", "How is my data secured?"]
      };
    }
    return {
      html: '<strong>GLOW Ops</strong> (Green Lifecycle and Operations Workflow) is <strong>Device Lifecycle Intelligence</strong> for IT leaders, CTOs, business owners, and technology teams. We pull hardware telemetry into a centralized database to score every device (0–100) and quantify avoided carbon and water. <a href="/features/how-reports-are-made">See how it works →</a>',
      chips: ["How does scoring work?", "How does pricing work?", "What devices are supported?"]
    };
  }

  function sendQuery(text) {
    var clean = (text || "").trim();
    if (!clean || isThinking) return;
    isThinking = true;

    var u = document.createElement("div");
    u.className = "gai-msg user";
    u.textContent = clean;
    msgs.appendChild(u);

    var typing = document.createElement("div");
    typing.className = "gai-msg bot gai-typing";
    typing.setAttribute("aria-label", "Thinking");
    typing.innerHTML = "<i></i><i></i><i></i>";
    msgs.appendChild(typing);
    msgs.scrollTop = msgs.scrollHeight;

    var delay = 850 + Math.floor(Math.random() * 500);
    setTimeout(function () {
      var res = answerFor(clean);
      typing.className = "gai-msg bot";
      typing.removeAttribute("aria-label");
      typing.innerHTML = res.html;
      msgs.scrollTop = msgs.scrollHeight;
      if (res.chips) setChips(res.chips);
      isThinking = false;
    }, delay);
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var val = input.value;
    input.value = "";
    sendQuery(val);
  });

  document.getElementById("gaiChips").addEventListener("click", function (e) {
    var chip = e.target.closest(".gai-chip");
    if (!chip) return;
    sendQuery(chip.getAttribute("data-q"));
  });
})();
