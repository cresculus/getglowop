(() => {
  const pathName = (location.pathname || "/").replace(/\/+$/, "") || "/";
  const bootParams = new URLSearchParams(location.search);
  if (pathName === "/partner") {
    const named = bootParams.get("console");
    const adminView = ["admin", "freeuse", "owner", "ownerbill", "ownerprice"].includes(bootParams.get("view") || "");
    if (named === "admin" || named === "demo" || adminView) {
      const dest = named === "demo" && !adminView ? "demo" : "admin";
      bootParams.delete("console");
      const q = bootParams.toString();
      location.replace(`/${dest}/${q ? `?${q}` : ""}`);
      return;
    }
  }

  const $ = (id) => document.getElementById(id);
  const loginView = $("loginView");
  const paywallView = $("paywallView");
  const unauthView = $("unauthView");
  const dashView = $("dashView");

  function portalKind() {
    const path = (location.pathname || "/").replace(/\/+$/, "") || "/";
    if (path === "/admin") return "admin";
    if (path === "/demo") return "demo";
    return "account";
  }

  function portalLabel() {
    const kind = portalKind();
    if (kind === "admin") return "Admin";
    if (kind === "demo") return "Demo";
    return "Partner console";
  }

  function paintPortalChrome() {
    const label = portalLabel();
    const gate = $("dashGateLabel");
    if (gate) gate.textContent = label;
    if (portalKind() !== "account") {
      try { document.title = `${label} · GLOW Ops`; } catch (_) {}
    }
  }
  paintPortalChrome();
  let businessesCache = [];
  let businessesLoaded = false;
  let businessesError = "";
  let meAccess = { ok: false, reason: "unpaid" };

  const DEFAULT_DASH_URL = "https://getglowop.com";
  let dashboardUrl = DEFAULT_DASH_URL;

  function mcpBase() {
    return `${window.location.origin}/mcp`;
  }

  function setEnrollDashUrl(url) {
    const next = (url || DEFAULT_DASH_URL).trim().replace(/\/+$/, "") || DEFAULT_DASH_URL;
    dashboardUrl = next;
    ["enrollDashUrl", "freshDashUrl"].forEach((id) => {
      const el = $(id);
      if (el) el.textContent = next;
    });
  }

  const accountLogos = new Map();
  let logosReady = Promise.resolve();
  let pendingLogoBiz = "";
  let brandName = "";
  let mePartnerId = "";

  function partnerCodeCore(id) {
    return String(id || "")
      .trim()
      .replace(/^#/, "")
      .replace(/^clerk_user_/i, "")
      .replace(/^clerk_/i, "")
      .toUpperCase();
  }

  function supportPartnerCode(id) {
    return partnerCodeCore(id);
  }

  function dropLogo(key) {
    const prev = accountLogos.get(key);
    if (prev && String(prev).startsWith("blob:")) URL.revokeObjectURL(prev);
    accountLogos.delete(key);
  }

  function logoImg(businessId) {
    const src = accountLogos.get(businessId || "");
    if (!src) return "";
    return `<img class="acct-logo" src="${src}" alt="" />`;
  }

  function paintGlobalLogo() {
    const src = accountLogos.get("") || "";
    const custom = (brandName || "").trim();
    const preview = $("globalLogoImg");
    const mark = $("sideBrandLogo");
    const dot = $("sideBrandMark");
    const nameEl = $("sideBrandName");
    const link = $("sideBrand");
    const hint = $("globalLogoHint");
    const remove = $("globalLogoRemove");
    [preview, mark].forEach((el) => {
      if (!el) return;
      if (src) {
        el.src = src;
        el.hidden = false;
      } else {
        el.hidden = true;
        el.removeAttribute("src");
      }
    });
    if (dot) dot.hidden = !!src;
    if (nameEl) {
      nameEl.hidden = false;
      nameEl.textContent = custom || "GLOW Ops";
    }
    const title = custom || (src ? "Partner home" : "GLOW Ops");
    if (link) {
      link.title = title;
      if (src && !custom) link.setAttribute("aria-label", "Partner home");
      else link.removeAttribute("aria-label");
    }
    const nameInput = $("brandName");
    if (nameInput && document.activeElement !== nameInput) nameInput.value = custom;
    if (hint) hint.textContent = src ? "Change logo" : "Upload logo";
    if (remove) remove.hidden = !src;
  }

  async function pullLogo(businessId) {
    await refreshClerkToken();
    const headers = {};
    if (clerkToken) headers.Authorization = `Bearer ${clerkToken}`;
    const key = businessId || "";
    const q = key ? `?businessId=${encodeURIComponent(key)}` : "";
    const res = await fetch(`/api/partner/logo${q}`, { credentials: "same-origin", headers });
    dropLogo(key);
    if (!res.ok) return "";
    const url = URL.createObjectURL(await res.blob());
    accountLogos.set(key, url);
    return url;
  }

  function loadLogos() {
    logosReady = (async () => {
      try {
        const index = await api("/api/partner/logos");
        brandName = String(index.brandName || "");
        const ids = new Set(index.businesses || []);
        for (const key of [...accountLogos.keys()]) {
          if (key && !ids.has(key)) dropLogo(key);
        }
        const jobs = [];
        if (index.global) jobs.push(pullLogo(""));
        else dropLogo("");
        ids.forEach((id) => {
          if (!accountLogos.has(id)) jobs.push(pullLogo(id));
        });
        await Promise.all(jobs);
      } catch (_) {}
      paintGlobalLogo();
      if (businessesLoaded && typeof renderBizGrid === "function") renderBizGrid();
    })();
    return logosReady;
  }

  function readFileB64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
  }

  async function uploadLogo(file, businessId) {
    if (!file) return;
    if (file.size > 512 * 1024) throw new Error("Logo must be under 512 KB.");
    const data = await readFileB64(file);
    const body = { mime: file.type || "image/png", data };
    if (businessId) body.businessId = businessId;
    await api("/api/partner/logo", { method: "POST", body: JSON.stringify(body) });
    await pullLogo(businessId || "");
    paintGlobalLogo();
    renderBizGrid();
  }

  function setSideIdentity(name, role) {
    const nameEl = $("sideUserName");
    const roleEl = $("partnerRoleLabel");
    if (nameEl && name) nameEl.textContent = name;
    if (roleEl) roleEl.textContent = role || "Partner";
  }

  function forgetFreshKey() {
    const box = $("freshKey");
    const value = $("freshKeyValue");
    if (value) value.textContent = "";
    if (box) box.hidden = true;
    const copy = $("copyKey");
    if (copy) copy.textContent = "Copy";
    renderConfig();
  }

  function renderConfig() {
    const key = "gow_mcp_YOUR_KEY";
    const cfg = $("mcpConfig");
    const urlEl = $("mcpUrl");
    if (cfg) {
      cfg.textContent = JSON.stringify(
        {
          mcpServers: {
            glowops: {
              url: mcpBase(),
              headers: { Authorization: `Bearer ${key}` },
            },
          },
        },
        null,
        2
      );
    }
    if (urlEl) urlEl.textContent = mcpBase().replace(/^https?:\/\//, "");
  }

  const PAGE_TITLES = {
    overview: "Overview",
    accounts: "Accounts",
    home: "Accounts",
    enroll: "Global Deployments",
    billing: "Billing",
    admin: "Accounts",
    freeuse: "Free-use requests",
    owner: "Platform",
    ownerbill: "Billing",
    ownerprice: "Pricing",
    people: "People",
    analyze: "Global Analytics",
    reports: "Global Reports",
    repairmap: "Local Repair Map",
    alerts: "Global Alerts",
    resources: "Documentation",
    settings: "Settings",
    assistant: "AI Assistant",
  };

  function setPartnerLevel({ level, title, kicker }) {
    const wrap = $("qcLevel");
    const bar = $("qcPageTitle");
    const kick = $("qcLevelKicker");
    const nextLevel = level === "account" ? "account" : "partner";
    if (wrap) wrap.dataset.level = nextLevel;
    if (kick) kick.textContent = kicker || (nextLevel === "account" ? "Account level" : "Partner level");
    if (bar && title) bar.textContent = title;
    try {
      document.title = `${title || PAGE_TITLES.overview} · GLOW Ops`;
    } catch (_) {}
  }

  function setPageChrome(name) {
    const title = PAGE_TITLES[name] || "Overview";
    setPartnerLevel({
      level: "partner",
      title,
      kicker: "Partner level",
    });
  }

  const ADMIN_VIEWS = new Set(["admin", "freeuse", "owner", "ownerbill", "ownerprice"]);
  let lastAccountView = "overview";
  let lastAdminView = "owner";

  function viewForConsole(name, mode) {
    const consoleMode = mode || currentConsole();
    const next = name || (consoleMode === "admin" ? lastAdminView : lastAccountView);
    if (consoleMode === "admin") return ADMIN_VIEWS.has(next) ? next : lastAdminView || "admin";
    if (ADMIN_VIEWS.has(next)) return lastAccountView || "overview";
    return next || "overview";
  }

  function setPView(name) {
    // Legacy aliases: home/biz → accounts list; overview is the new default landing.
    if (name === "biz" || name === "home") name = "accounts";
    name = viewForConsole(name);
    const map = {
      overview: "pviewOverview",
      accounts: "pviewHome",
      enroll: "pviewEnroll",
      billing: "pviewBilling",
      admin: "pviewAdmin",
      freeuse: "pviewFreeUse",
      owner: "pviewOwner",
      ownerbill: "pviewOwnerBill",
      ownerprice: "pviewOwnerPrice",
      people: "pviewPeople",
      analyze: "pviewAnalyze",
      reports: "pviewReports",
      repairmap: "pviewRepairMap",
      alerts: "pviewAlerts",
      resources: "pviewResources",
      settings: "pviewSettings",
      assistant: "pviewAssistant",
    };
    if (!map[name]) name = "overview";
    try {
      const url = new URL(window.location.href);
      if (portalKind() === "admin" && ADMIN_VIEWS.has(name)) {
        url.searchParams.delete("console");
        url.searchParams.set("view", name);
        history.replaceState(history.state, "", url.pathname + "?" + url.searchParams.toString());
      }
    } catch (e) {}
    Object.entries(map).forEach(([key, id]) => {
      const el = $(id);
      if (!el) return;
      const on = key === name;
      el.hidden = !on;
      el.dataset.active = on ? "true" : "false";
      if (on) el.style.removeProperty("display");
      else el.style.setProperty("display", "none", "important");
    });
    document.querySelectorAll("[data-pview]").forEach((tab) => {
      const pv = tab.getAttribute("data-pview");
      const selected = pv === name || (name === "accounts" && (pv === "home" || pv === "accounts"));
      tab.setAttribute("aria-selected", selected ? "true" : "false");
    });
    setPageChrome(name);
    if (ADMIN_VIEWS.has(name)) lastAdminView = name;
    else lastAccountView = name;
    if (name === "overview") {
      renderOverview();
      refreshBizSeatGate();
    }
    if (name === "accounts") {
      renderHome();
      refreshBizSeatGate();
    }
    if (name === "enroll") {
      if (!bizRows.length && businessesCache.length) {
        loadBizRows({ paintRisk: false }).then(() => renderEnrollDeployByBiz());
      } else {
        renderEnrollDeployByBiz();
      }
    }
    if (name === "billing") renderBilling();
    if (name === "admin" || name === "owner" || name === "ownerbill" || name === "ownerprice") renderAdminBilling();
    if (name === "freeuse") renderFreeUseRequests();
    if (name === "analyze") renderAnalyze();
    if (name === "reports") renderReports();
    if (name === "repairmap" && window.GlowRepairMap) window.GlowRepairMap.mount("#partnerRepairMapHost");
    if (name === "alerts") loadAlerts();
    if (name === "people") renderPeople();
    if (name === "resources") refreshPartnerDownloads();
    if (name === "settings") {
      loadGlobalAutoUpdate();
      refreshPartnerDownloads();
    } else if (name === "assistant") {
      renderAssistant();
    }
    else forgetFreshKey();
  }

  let partnerDownloadStatus = null;
  async function refreshPartnerDownloads() {
    try {
      const res = await fetch("/api/downloads", { credentials: "same-origin" });
      partnerDownloadStatus = res.ok
        ? await res.json()
        : { windowsReady: false, windowsExe: false, win32Zip: false, launcher: true, mac: true, linux: true };
    } catch {
      partnerDownloadStatus = { windowsReady: false, windowsExe: false, win32Zip: false, launcher: true, mac: true, linux: true };
    }
    paintPartnerDownloads(partnerDownloadStatus);
  }

  function paintPartnerDownloads(status) {
    const ready = status || {};
    const note = $("partnerDownloadNote");
    if (note) {
      const text = ready.windowsReady
        ? ""
        : (ready.note || "Windows agent is not published on this host yet. Download is unavailable.");
      note.textContent = text;
      note.hidden = !text;
    }
    document.querySelectorAll("#pviewResources [data-download-row]").forEach((row) => {
      const key = row.getAttribute("data-download-row");
      row.hidden = !ready[key];
    });
    document.querySelectorAll("#pviewResources a[data-download]").forEach((el) => {
      const key = el.getAttribute("data-download");
      const ok = !!ready[key];
      if (!el.dataset.label) el.dataset.label = el.textContent.trim() || "Download";
      el.classList.toggle("is-disabled", !ok);
      el.setAttribute("aria-disabled", ok ? "false" : "true");
      el.tabIndex = ok ? 0 : -1;
      el.textContent = ok ? el.dataset.label : "Not published";
      if (!ok) el.removeAttribute("href");
      else if (!el.getAttribute("href")) {
        const hrefs = {
          windowsExe: "/download/GlowOpsAgent.exe",
          win32Zip: "/download/GlowOpsAgent-Win32.zip",
          launcher: "/download/Open-GlowOpsAgent.cmd",
          mac: "/download/GlowOps-Mac.sh",
          linux: "/download/GlowOps-Linux.sh",
        };
        if (hrefs[key]) el.setAttribute("href", hrefs[key]);
      }
    });
  }

  document.addEventListener("click", (ev) => {
    const link = ev.target.closest?.("a[data-download]");
    if (!link) return;
    if (link.getAttribute("aria-disabled") === "true" || link.classList.contains("is-disabled")) {
      ev.preventDefault();
    }
  });

  let clerkToken = null;
  let clerkEnabled = false;
  let meRoles = [];
  let peopleCanManage = false;

  async function refreshClerkToken() {
    try {
      const clerk = window.__glowClerk;
      if (clerk?.session && typeof clerk.session.getToken === "function") {
        const fresh = await clerk.session.getToken();
        if (fresh) clerkToken = fresh;
      } else if (window.GlowClerkPartner?.sessionToken && clerk) {
        const fresh = await window.GlowClerkPartner.sessionToken(clerk);
        if (fresh) clerkToken = fresh;
      }
    } catch (_) {
      /* keep prior token */
    }
    return clerkToken;
  }

  function currentConsole() {
    const portal = portalKind();
    if (portal === "admin" || portal === "demo") return portal;
    return (dashView && dashView.dataset.console) || "account";
  }

  function appFleetHref(businessId, extra) {
    const params = new URLSearchParams({ from: "partner", view: "fleet" });
    if (businessId) params.set("tenant", businessId);
    if (currentConsole() === "demo") params.set("console", "demo");
    if (extra && typeof extra === "object") {
      Object.entries(extra).forEach(([key, value]) => {
        if (value != null && value !== "") params.set(key, String(value));
      });
    }
    return `/app/?${params.toString()}`;
  }

  function partnerHomeHref(extra) {
    const params = new URLSearchParams();
    const base = portalKind() === "demo" ? "/demo/" : portalKind() === "admin" ? "/admin/" : "/partner/";
    if (extra && typeof extra === "object") {
      Object.entries(extra).forEach(([key, value]) => {
        if (value != null && value !== "") params.set(key, String(value));
      });
    }
    const q = params.toString();
    return q ? `${base}?${q}` : base;
  }

  async function api(path, opts = {}) {
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    // Clerk session JWTs expire quickly — refresh before every Partner API call.
    await refreshClerkToken();
    if (clerkToken) headers.Authorization = `Bearer ${clerkToken}`;
    if (currentConsole() === "demo") headers["X-Glow-Console"] = "demo";
    const res = await fetch(path, {
      credentials: "same-origin",
      ...opts,
      headers,
    });
    // One retry on 401 after forcing a fresh token (common after idle / long mint form).
    if (res.status === 401 && window.__glowClerk?.session) {
      clerkToken = null;
      await refreshClerkToken();
      if (clerkToken) {
        headers.Authorization = `Bearer ${clerkToken}`;
        if (currentConsole() === "demo") headers["X-Glow-Console"] = "demo";
        const retry = await fetch(path, {
          credentials: "same-origin",
          ...opts,
          headers,
        });
        const retryData = await retry.json().catch(() => ({}));
        if (!retry.ok) throw new Error(retryData.error || retryData.message || `HTTP ${retry.status}`);
        return retryData;
      }
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || data.message || `HTTP ${res.status}`);
    return data;
  }

  function hideWelcome() {
    const w = document.getElementById("glowWelcome");
    if (w) w.remove();
  }

  function mountClerkSignIn() {
    const signIn = (window.GlowClerkPartner && GlowClerkPartner.SIGN_IN) || "/partner/sign-in";
    const bounced = sessionStorage.getItem("glowConsoleBounce") === "1";
    if (bounced) sessionStorage.removeItem("glowConsoleBounce");
    else sessionStorage.setItem("glowConsoleBounce", "1");
    const here = location.pathname + location.search;
    location.replace(bounced ? signIn : signIn + "?next=" + encodeURIComponent(here));
  }

  function accessOk(me) {
    if (me && me.operator) return true;
    const access = (me && me.access) || {};
    return Boolean(access.ok);
  }

  function clerkEmail() {
    const user = window.__glowClerk && window.__glowClerk.user;
    return (
      (user && user.primaryEmailAddress && user.primaryEmailAddress.emailAddress) ||
      (user && user.emailAddresses && user.emailAddresses[0] && user.emailAddresses[0].emailAddress) ||
      ""
    );
  }

  function lockSetupLight() {
    if (window.GlowTheme && typeof GlowTheme.lockSetupLight === "function") {
      GlowTheme.lockSetupLight();
      return;
    }
    document.documentElement.setAttribute("data-setup-light", "1");
    document.documentElement.removeAttribute("data-theme");
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute("content", "light");
  }

  function unlockSetupLight() {
    if (window.GlowTheme && typeof GlowTheme.unlockSetupLight === "function") {
      GlowTheme.unlockSetupLight();
      return;
    }
    document.documentElement.removeAttribute("data-setup-light");
  }

  function showPaywall(me) {
    hideWelcome();
    lockSetupLight();
    document.body.classList.add("is-authed");
    document.body.classList.add("is-setup");
    if (loginView) loginView.hidden = true;
    if (dashView) dashView.hidden = true;
    if (unauthView) unauthView.hidden = true;
    if (paywallView) paywallView.hidden = false;
    const partnerEmail = (me && me.partner && me.partner.email) || "";
    const email = clerkEmail() || partnerEmail || "";
    const emailEl = $("paywallEmail");
    if (emailEl) emailEl.textContent = email ? email : "Signed in";
    const title = $("paywallTitle");
    const lede = $("paywallLede");
    const reason = (me && me.access && me.access.reason) || "unpaid";
    if (title) {
      title.textContent =
        reason === "payment_failed"
          ? "Update your billing"
          : reason === "canceled"
            ? "Restart billing to open the dashboard"
            : "Start your 14-day trial";
    }
    if (lede) {
      if (reason === "payment_failed") {
        lede.textContent = "Your card needs an update before this account can use the dashboard again.";
      } else if (reason === "canceled") {
        lede.textContent = "This subscription ended. Start a new trial with a card on file to reopen the partner console.";
      } else {
        lede.textContent =
          "You are not charged until the trial ends. After that, you're charged the platform fee ($50, 5 devices included) plus device overage. Sign up or request a free-use license.";
      }
    }
    const status = $("paywallStatus");
    if (status) {
      const billing = new URLSearchParams(location.search).get("billing");
      if (billing === "ok") status.textContent = "Checkout finished. Checking your subscription…";
      else if (billing === "cancel") status.textContent = "Checkout canceled. You can continue when ready.";
      else status.textContent = "";
    }
    const checkoutBtn = $("paywallCheckout");
    if (checkoutBtn) {
      checkoutBtn.textContent = reason === "payment_failed" ? "Update card on Stripe" : "Continue to Stripe";
    }
    loadFreeUseRequestStatus();
  }

  function showUnauthorized(me) {
    hideWelcome();
    lockSetupLight();
    document.body.classList.add("is-authed");
    document.body.classList.add("is-setup");
    if (loginView) loginView.hidden = true;
    if (dashView) dashView.hidden = true;
    if (paywallView) paywallView.hidden = true;
    if (unauthView) unauthView.hidden = false;
    const kind = portalKind();
    const kicker = $("unauthKicker");
    if (kicker) kicker.textContent = kind === "demo" ? "Demo" : "Admin";
    const lede = $("unauthLede");
    if (lede) {
      lede.textContent = kind === "demo"
        ? "The demo dashboard is limited to the owner and people they add."
        : "The admin portal is limited to the owner and people they add.";
    }
    const partnerEmail = (me && me.partner && me.partner.email) || "";
    const email = clerkEmail() || partnerEmail || "";
    const emailEl = $("unauthEmail");
    if (emailEl) emailEl.textContent = email || "Signed in";
    try { document.title = "You're unauthorized. · GLOW Ops"; } catch (_) {}
  }

  async function enterPartnerSession(me) {
    meAccess = (me && me.access) || { ok: false, reason: "unpaid" };
    if (portalKind() !== "account" && !me.adminPortal) {
      showUnauthorized(me);
      return;
    }
    if (!accessOk(me)) {
      showPaywall(me);
      const billing = new URLSearchParams(location.search).get("billing");
      if (billing === "ok") {
        setTimeout(() => refreshPartnerAccess(), 1200);
      }
      return;
    }
    if (paywallView) paywallView.hidden = true;
    showDash(me.partner, me.roles || [], Boolean(me.operator), Boolean(me.adminPortal));
  }

  async function refreshPartnerAccess() {
    const status = $("paywallStatus");
    try {
      if (status) status.textContent = "Checking billing…";
      const me = await api("/api/partner/me");
      if (accessOk(me)) {
        try {
          const url = new URL(window.location.href);
          url.searchParams.delete("billing");
          history.replaceState(history.state, "", url.pathname + (url.searchParams.toString() ? `?${url.searchParams}` : ""));
        } catch (e) {}
        await enterPartnerSession(me);
        return;
      }
      showPaywall(me);
      if (status) status.textContent = "No active trial, subscription, or free-use license on this email yet.";
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
    }
  }

  async function startPaywallCheckout() {
    const status = $("paywallStatus");
    try {
      if (status) status.textContent = "Opening Stripe…";
      if (meAccess && meAccess.reason === "payment_failed") {
        try {
          const portal = await api("/api/partner/billing/portal", { method: "POST", body: "{}" });
          if (portal.url) {
            window.location.href = portal.url;
            return;
          }
        } catch (e) {}
      }
      const checkoutEmail = clerkEmail() || "";
      const out = await api("/api/partner/billing/checkout", {
        method: "POST",
        body: JSON.stringify(checkoutEmail ? { email: checkoutEmail } : {}),
      });
      if (out.url) {
        window.location.href = out.url;
        return;
      }
      if (status) status.textContent = out.error || "Could not start checkout.";
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
    }
  }

  async function afterClerkSession(session) {
    if (!session) {
      clerkToken = null;
      showLogin();
      if (clerkEnabled) mountClerkSignIn();
      return;
    }
    clerkToken = await session.getToken();
    try {
      const me = await api("/api/partner/me");
      await enterPartnerSession(me);
    } catch (err) {
      hideWelcome();
      const text = String(err.message || err);
      if ($("loginErr")) $("loginErr").textContent = text;
    }
  }

  async function initClerk() {
    try {
      if (!window.GlowClerkPartner) return false;
      const cfg = await GlowClerkPartner.fetchPublicConfig();
      const c = cfg.clerk || {};
      clerkEnabled = !!(c.enabled && c.publishableKey);
      const form = $("loginForm");
      const mount = $("clerkMount");
      const lede = $("dashGateLede");
      const skel = $("dashGateSkel");
      if (!clerkEnabled) {
        hideWelcome();
        if (form) form.hidden = false;
        if (mount) mount.hidden = true;
        if (skel) skel.hidden = true;
        if (lede) {
          lede.hidden = false;
          lede.textContent = c.secretSet
            ? "Clerk publishable key missing on Railway (CLERK_PUBLISHABLE_KEY)."
            : "Lab password login (Clerk keys not set on Railway).";
        }
        return false;
      }
      // One front door: Clerk hosts always use /partner/sign-in, never the lab password form.
      if (form) form.hidden = true;
      if (mount) mount.hidden = true;
      if (lede) {
        lede.hidden = false;
        lede.textContent = portalKind() === "account" ? "Opening partner console…" : `Opening ${portalLabel().toLowerCase()}…`;
      }
      if (skel) skel.hidden = false;
      const clerk = await GlowClerkPartner.createClerk(c.publishableKey);
      if (clerk.session) {
        await afterClerkSession(clerk.session);
        return true;
      }
      const next = encodeURIComponent(location.pathname + location.search);
      location.replace(`/partner/sign-in?next=${next}`);
      return true;
    } catch (err) {
      console.warn("Clerk init skipped", err);
      hideWelcome();
      if ($("loginErr")) $("loginErr").textContent = "Clerk failed to load: " + String(err.message || err);
      return false;
    }
  }

  async function reloadConsoleScope() {
    try {
      const me = await api("/api/partner/me");
      meRoles = me.roles || [];
      await refresh();
      if ($("pviewOverview")?.dataset.active === "true") renderOverview();
      if ($("pviewHome")?.dataset.active === "true") renderHome();
      if ($("pviewAnalyze")?.dataset.active === "true") renderAnalyze();
      if ($("pviewBilling")?.dataset.active === "true") renderBilling();
    } catch (err) {
      const status = $("addBizStatus");
      if (status) status.textContent = String(err.message || err);
    }
  }

  function setConsole(mode, view) {
    const portal = portalKind();
    const next = portal === "admin" ? "admin" : portal === "demo" ? "demo" : "account";
    const prev = (dashView && dashView.dataset.console) || "account";
    const dash = $("dashView");
    if (dash) dash.dataset.console = next;
    const kicker = document.querySelector(".nav-kicker");
    if (kicker) kicker.textContent = portalLabel();
    const brand = $("sideBrand");
    if (brand) brand.href = next === "admin" ? "/admin/" : next === "demo" ? "/demo/" : "/partner/";
    try {
      const url = new URL(window.location.href);
      url.searchParams.delete("console");
      const shown = viewForConsole(view || (next === "admin" ? lastAdminView : lastAccountView), next);
      url.searchParams.set("view", shown);
      history.replaceState(history.state, "", url.pathname + "?" + url.searchParams.toString());
    } catch (e) {}
    setPView(viewForConsole(view, next));
    const scopeChanged = (prev === "demo") !== (next === "demo");
    if (scopeChanged) reloadConsoleScope();
  }

  function paintSettingsPartnerId(id) {
    const el = $("settingsPartnerId");
    if (el) el.textContent = supportPartnerCode(id) || "—";
  }

  function showDash(me, roles, operator, adminPortal) {
    if (!me) {
      showLogin();
      return;
    }
    if (portalKind() !== "account" && !adminPortal) {
      showUnauthorized({ partner: me });
      return;
    }
    const portalLinks = $("portalLinks");
    if (portalLinks) portalLinks.hidden = !adminPortal;
    meRoles = roles || [];
    mePartnerId = String(me.id || "").trim();
    paintSettingsPartnerId(mePartnerId);
    try { sessionStorage.removeItem("glowConsoleBounce"); } catch (e) {}
    hideWelcome();
    document.body.classList.add("is-authed");
    document.body.classList.remove("is-setup");
    // New / returning partners keep their saved preference only after setup.
    // First-time browsers default to light (theme.js savedTheme).
    try {
      if (!localStorage.getItem((window.GlowTheme && GlowTheme.KEY) || "glowops-color-scheme")) {
        localStorage.setItem((window.GlowTheme && GlowTheme.KEY) || "glowops-color-scheme", "light");
      }
    } catch (e) {}
    unlockSetupLight();
    if (loginView) loginView.hidden = true;
    if (paywallView) paywallView.hidden = true;
    if (unauthView) unauthView.hidden = true;
    const clerkUser = window.__glowClerk && window.__glowClerk.user;
    const who =
      (clerkUser && clerkUser.primaryEmailAddress && clerkUser.primaryEmailAddress.emailAddress) ||
      me.email ||
      me.name ||
      "Signed in";
    setSideIdentity(who, "");
    loadLogos();
    const ub = $("partnerUserButton");
    if (window.__glowClerk && window.GlowClerkPartner && ub) {
      GlowClerkPartner.mountUserButton(window.__glowClerk, ub);
    } else if (ub) {
      ub.hidden = true;
    }
    if ($("logoutBtn")) $("logoutBtn").hidden = false;
    renderConfig();
    const params = new URLSearchParams(location.search);
    const want = params.get("view");
    const portal = portalKind();
    const allowed = new Set([
      "overview",
      "accounts",
      "home",
      "enroll",
      "biz",
      "billing",
      "people",
      "analyze",
      "reports",
      "repairmap",
      "alerts",
      "resources",
      "settings",
      "assistant",
    ]);
    let view = "overview";
    if (portal === "admin") {
      view = ADMIN_VIEWS.has(want) ? want : "owner";
    } else if (allowed.has(want) && !ADMIN_VIEWS.has(want)) {
      view = want;
    }
    setConsole(portal, view);
    if (dashView) dashView.hidden = false;
    api("/api/partner/billing")
      .then((bill) => {
        billingCache = bill;
        paintTrialReminder(bill);
      })
      .catch(() => paintTrialReminder(null));
    refresh()
      .then(() => {
        const tenantPref = params.get("tenant");
        const peopleBiz = $("peopleBiz");
        if (tenantPref && peopleBiz && [...peopleBiz.options].some((o) => o.value === tenantPref)) {
          peopleBiz.value = tenantPref;
          peopleBiz.dispatchEvent(new Event("change"));
        }
        // One-shot deep link only. Clear deploy=1 / enroll+tenant so refresh and
        // re-auth cannot keep popping the account Deploy dialog open.
        const shouldOpenDeploy =
          !!tenantPref && (want === "enroll" || params.get("deploy") === "1");
        if (shouldOpenDeploy) {
          consumeDeployUrlIntent();
          setPView("enroll");
          openDeploy(tenantPref);
        } else {
          consumeDeployUrlIntent();
        }
        const back = tenantPref ? appFleetHref(tenantPref) : partnerHomeHref();
        const peopleBack = $("peopleBack");
        if (peopleBack) peopleBack.href = back;
        return finishIntuneConsent();
      })
      .catch((err) => {
        console.error(err);
        if ($("loginErr")) $("loginErr").textContent = String(err.message || err);
      });
  }

  function showLogin() {
    document.body.classList.remove("is-authed");
    document.body.classList.add("is-setup");
    lockSetupLight();
    if (loginView) loginView.hidden = false;
    if (paywallView) paywallView.hidden = true;
    if (unauthView) unauthView.hidden = true;
    if (dashView) dashView.hidden = true;
    if ($("logoutBtn")) $("logoutBtn").hidden = true;
    const ub = $("partnerUserButton");
    if (ub) {
      ub.hidden = true;
      ub.innerHTML = "";
    }
    const chip = $("partnerRoleChip");
    if (chip) chip.hidden = true;
    if (clerkEnabled) {
      const form = $("loginForm");
      if (form) form.hidden = true;
      const mount = $("clerkMount");
      if (mount) mount.hidden = false;
      const lede = $("dashGateLede");
      if (lede) lede.hidden = true;
    } else {
      const form = $("loginForm");
      if (form) form.hidden = false;
      const mount = $("clerkMount");
      if (mount) mount.hidden = true;
      const lede = $("dashGateLede");
      if (lede) {
        lede.hidden = false;
        lede.textContent = "Lab password login (Clerk keys not set on Railway).";
      }
    }
  }

  const qcSelected = new Set();

  function qcHealth(b) {
    const status = bizStatus(b);
    if (status.key === "stale") return { key: "critical", status };
    if ((b.ghostCount || 0) > 0) return { key: "warn", status };
    if (status.key === "none") return { key: "idle", status };
    return { key: "ok", status };
  }

  function qcRing(score, health) {
    const c = 100.53;
    const n = Number(score);
    const has = score != null && score !== "" && !Number.isNaN(n);
    const len = has ? Math.max(0, Math.min(100, n)) * (c / 100) : 0;
    return `<svg class="qc-ring" data-health="${health}" viewBox="0 0 40 40" width="40" height="40" role="img" aria-label="GLOW Score ${has ? esc(n) : "not available"}">
      <circle class="qc-ring-track" cx="20" cy="20" r="16" />
      ${len > 0 ? `<circle class="qc-ring-value" cx="20" cy="20" r="16" stroke-dasharray="${len.toFixed(2)} ${c}" transform="rotate(-90 20 20)" />` : ""}
      <text x="20" y="24" text-anchor="middle">${has ? esc(Math.round(n)) : "—"}</text>
    </svg>`;
  }

  function qcAccountRow(b) {
    const id = b.businessId;
    const name = b.businessName || "Business";
    const href = appFleetHref(id);
    const h = qcHealth(b);
    return `<tr class="acct-row" data-href="${href}">
      <td class="acct-name"><a href="${href}">${esc(name)}</a></td>
      <td>${esc(h.status.label)}</td>
      <td class="num">${esc(b.deviceCount ?? 0)}</td>
      <td class="num">${esc(b.avgGlowScore ?? "—")}</td>
      <td class="num">${esc(b.ghostCount ?? 0)}</td>
      <td>${esc(sinceText(b.lastCheckIn))}</td>
    </tr>`;
  }

  function paintAtRisk(rows, total) {
    const risk = $("homeRiskList");
    const count = $("qcRiskCount");
    const panel = $("overviewRiskPanel");
    const clear = !total;
    if (panel) {
      panel.classList.toggle("is-clear", clear);
      panel.classList.toggle("is-alert", !clear);
    }
    if (count) {
      count.textContent = total
        ? `${total} device${total === 1 ? "" : "s"} need action across the portfolio`
        : "All enrolled devices look clear";
    }
    if (!risk) return;
    const label = {
      recycle: "Recycle",
      refresh: "Refresh",
      repair: "Repair",
      redeploy: "Redeploy",
      ghost: "Ghost",
    };
    if (!rows.length) {
      risk.innerHTML = `<div class="overview-clear">
        <i class="overview-clear-mark" aria-hidden="true"></i>
        <strong>Portfolio clear</strong>
        <p class="overview-clear-copy">No repair, refresh, recycle, redeploy, or ghost calls right now.</p>
      </div>`;
      return;
    }
    risk.innerHTML = `<table class="acct-table risk-table">
      <thead><tr><th>Device</th><th>Business</th><th>Call</th><th>GLOW</th><th>Why</th><th></th></tr></thead>
      <tbody>${rows
        .map((d) => {
          const href = appFleetHref(d.businessId || "", { device: d.deviceId || "" });
          const call = label[d.call] || d.call || "";
          return `<tr>
            <td>
              <b>${esc(d.deviceName || "")}</b>
              <span class="risk-meta">${esc(d.model || d.operatingSystem || "")}</span>
            </td>
            <td>${esc(d.businessName || "")}</td>
            <td><span class="risk-call" data-call="${esc(d.call || "")}">${esc(call)}</span></td>
            <td class="num">${esc(d.glowScore ?? "—")}</td>
            <td class="risk-why">${esc(d.rationale || "")}</td>
            <td><a class="btn ghost" href="${href}">Open</a></td>
          </tr>`;
        })
        .join("")}</tbody>
    </table>`;
  }

  function paintOverviewBizList(p) {
    const list = $("overviewBizList");
    if (!list) return;
    const rows = (p?.businesses || bizRows || [])
      .map((r) => ({
        id: r.businessId || r.business_id || "",
        name: r.businessName || r.business_name || "Business",
        devices: Number(r.deviceCount || 0),
        glow: r.avgGlowScore,
        status: bizStatus(r),
      }))
      .sort((a, b) => (b.glow ?? -1) - (a.glow ?? -1) || b.devices - a.devices || a.name.localeCompare(b.name))
      .slice(0, 6);
    if (!rows.length) {
      list.innerHTML = `<li class="overview-biz-empty">No businesses yet. Add one from Accounts.</li>`;
      return;
    }
    list.innerHTML = rows
      .map(
        (r) => `<li class="sky-region-row">
          <a href="${appFleetHref(r.id)}">${esc(r.name)}</a>
          <span>${esc(r.devices)}</span>
          <b>${esc(r.glow ?? "—")}</b>
        </li>`
      )
      .join("");
  }

  async function renderOverview() {
    const page = $("pviewOverview");
    const firstPaint = !portfolioCache;
    if (page && firstPaint) page.classList.add("is-booting");
    try {
      await loadBizRows({ paintRisk: true });
    } finally {
      if (page) page.classList.remove("is-booting");
    }
    if (typeof qcSyncActionBar === "function") qcSyncActionBar();
  }

  async function renderHome() {
    await loadBizRows({ paintRisk: false });
    if (typeof qcSyncActionBar === "function") qcSyncActionBar();
  }

  function renderEnrollDeployByBiz() {
    const body = $("enrollDeployBody");
    if (!body) return;
    const rows = (bizRows.length ? bizRows : businessesCache.map((b) => ({
      businessId: b.business_id,
      businessName: b.business_name || "Business",
      deviceCount: 0,
    }))).map((r) => ({ ...r, status: bizStatus(r) }));
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="4">No businesses yet. Add one from Accounts.</td></tr>`;
      return;
    }
    body.innerHTML = rows
      .map((r) => {
        const id = r.businessId || r.business_id || "";
        const name = r.businessName || r.business_name || "Business";
        const can = r.canDeploy !== false;
        const deploy = can
          ? `<button type="button" class="btn lime" data-deploy="${esc(id)}">Deploy</button>`
          : `<span class="hint">No deploy access</span>`;
        return `<tr>
          <td><a href="${appFleetHref(id)}">${esc(name)}</a></td>
          <td class="num">${esc(r.deviceCount ?? 0)}</td>
          <td>${esc(r.status?.label || "—")}</td>
          <td class="biz-row-actions">${deploy}</td>
        </tr>`;
      })
      .join("");
  }

  function roleLabel(role) {
    const r = String(role || "").trim();
    if (!r) return "—";
    return r.charAt(0).toUpperCase() + r.slice(1);
  }

  async function renderPeople() {
    const sel = $("peopleBiz");
    const membersBody = $("membersBody");
    const invitesBody = $("invitesBody");
    const catalog = $("rbacCatalog");
    if (!sel || !membersBody) return;
    function displayEmail(email) {
      const e = (email || "").trim();
      if (!e || e.endsWith("@getglowop.internal") || e.endsWith("@clerk.local")) return "Signed-in account";
      return e;
    }
    function displayName(name, email) {
      const n = (name || "").trim();
      if (n && n.toLowerCase() !== "partner") return n;
      const e = displayEmail(email);
      return e === "Signed-in account" ? "You" : e.split("@")[0];
    }

    if (!businessesCache.length) {
      sel.innerHTML = "";
      membersBody.innerHTML = `<p class="people-empty">Add a business first, then invite people.</p>`;
      if (invitesBody) invitesBody.innerHTML = "";
      return;
    }
    const prev = sel.value;
    sel.innerHTML = businessesCache
      .map(
        (b) =>
          `<option value="${esc(b.business_id)}">${esc(b.business_name || b.business_id)}</option>`
      )
      .join("");
    if (prev && businessesCache.some((b) => b.business_id === prev)) sel.value = prev;

    const businessId = sel.value;
    try {
      const data = await api(`/api/partner/members?businessId=${encodeURIComponent(businessId)}`);
      peopleCanManage = !!data.canManage;
      const roleEl = $("peopleMyRole");
      if (roleEl) roleEl.textContent = `Your role: ${roleLabel(data.myRole)}`;
      membersBody.innerHTML = (data.members || [])
        .map((m) => {
          const roleSelect = peopleCanManage
            ? `<select data-role-partner="${esc(m.partnerId)}" class="role-select" aria-label="Role">
                ${["owner", "admin", "operator", "viewer"]
                  .map(
                    (r) =>
                      `<option value="${r}" ${r === m.role ? "selected" : ""}>${roleLabel(r)}</option>`
                  )
                  .join("")}
              </select>`
            : `<span class="p-meta">${esc(roleLabel(m.role))}</span>`;
          const revokeBtn = peopleCanManage
            ? `<button type="button" class="btn ghost danger" data-revoke-member="${esc(
                m.partnerId
              )}">Remove</button>`
            : "";
          return `<div class="people-row">
            <span class="p-email" title="${esc(m.email || "")}">${esc(displayEmail(m.email))}</span>
            <span class="p-name">${esc(displayName(m.name, m.email))}</span>
            ${roleSelect}
            ${revokeBtn || "<span></span>"}
          </div>`;
        })
        .join("") || `<p class="people-empty">No members yet.</p>`;

      if (invitesBody) {
        invitesBody.innerHTML = (data.invitations || [])
          .map((inv) => {
            const revoke =
              peopleCanManage && inv.status === "pending"
                ? `<button type="button" class="btn ghost" data-revoke-invite="${esc(
                    inv.id
                  )}">Revoke</button>`
                : "<span></span>";
            return `<div class="people-row invite">
              <span class="p-email">${esc(inv.email)}</span>
              <span class="p-meta">${esc(roleLabel(inv.role))}</span>
              <span class="p-meta">${esc(inv.status)}</span>
              <span class="p-meta">${esc((inv.expiresAt || "").slice(0, 10))}</span>
              ${revoke}
            </div>`;
          })
          .join("") || `<p class="people-empty">No pending invites.</p>`;
      }

      if (catalog) {
        const cat = await api("/api/partner/rbac/catalog");
        catalog.innerHTML = (cat.permissions || [])
          .map(
            (p) =>
              `<div class="perm-item"><strong>${esc(p.permission)}</strong><span>${esc(
                (p.roles || []).join(" · ")
              )}</span></div>`
          )
          .join("") || `<p class="people-empty">No permissions listed.</p>`;
      }

      const inviteForm = $("inviteForm");
      if (inviteForm) {
        const controls = inviteForm.querySelectorAll("input, select, button");
        controls.forEach((el) => {
          el.disabled = !peopleCanManage;
        });
      }
    } catch (err) {
      membersBody.innerHTML = `<p class="people-empty">${esc(err.message || err)}</p>`;
    }
  }

  async function savedReportDocument(report) {
    const calls = new Set(report.calls || []);
    const filterDevices = (list) => (list || []).filter((d) => {
      if (!calls.size) return true;
      return calls.has(String(d.call_label || d.call || "keep").toLowerCase());
    });
    if (report.businessId) {
      const [summary, devices] = await Promise.all([
        api(`/api/summary?tenant=${encodeURIComponent(report.businessId)}`),
        api(`/api/devices?tenant=${encodeURIComponent(report.businessId)}`),
      ]);
      return {
        title: report.name,
        watermark: !!summary.reportWatermark,
        sections: [{ name: report.name, summary, devices: filterDevices(devices.devices) }],
      };
    }
    const portfolio = await api("/api/partner/portfolio");
    const sections = await Promise.all((portfolio.businesses || []).map(async (b) => {
      const devices = await api(`/api/devices?tenant=${encodeURIComponent(b.businessId)}`);
      return {
        name: b.businessName || "Business",
        summary: {
          deviceCount: b.deviceCount,
          avgGlowScore: b.avgGlowScore,
          ghostCount: b.ghostCount,
          repairBeforeReplaceCount: b.repairCount,
        },
        devices: filterDevices(devices.devices),
      };
    }));
    return {
      title: report.name,
      kpis: {
        devices: portfolio.deviceCount,
        glow: portfolio.avgGlowScore,
        ghosts: portfolio.ghostCount,
        repair: portfolio.repairCount,
        kg: portfolio.manufacturingKgOnBooks,
      },
      sections,
    };
  }

  function renderReports() {
    const root = $("glowReportLibrary");
    if (!root || !window.GlowReportLibrary) return;
    GlowReportLibrary.mount(root, {
      scope: "global",
      businessId: () => "",
      api,
      open: async (report) => {
        if (report.businessId) return;
        GlowReport.openPrint(await withReportWatermark(await savedReportDocument(report)));
      },
    });
  }

  async function renderAnalyze() {
    const grid = $("analyzeGrid");
    if (!grid) return;
    if (!businessesCache.length) {
      grid.innerHTML = `<p class="people-empty">Add a business first, then open its report here.</p>`;
      return;
    }
    const calls = [
      ["repair", "Repair"],
      ["ghost", "Ghosts"],
      ["recycle", "Recycle"],
      ["refresh", "Refresh"],
      ["redeploy", "Redeploy"],
      ["keep", "Keep"],
    ];
    grid.innerHTML = businessesCache
      .map((b) => {
        const fleet = appFleetHref(b.business_id);
        const settings = appFleetHref(b.business_id, { view: "settings" });
        const callLinks = calls
          .map(
            ([id, label]) =>
              `<a class="call-chip" href="${appFleetHref(b.business_id, { call: id })}">${label}</a>`
          )
          .join("");
        return `<article class="analyze-card" data-biz="${esc(b.business_id)}">
          <div class="analyze-card-top">
            <h3>${esc(b.business_name || "Business")}</h3>
            <div class="kpis" id="an-${esc(b.business_id)}"><span>Loading…</span></div>
          </div>
          <div class="analyze-actions">
            <a class="btn lime" href="${fleet}">Device report</a>
            <a class="btn ghost" href="${settings}">Settings</a>
          </div>
          <div class="analyze-calls">
            <span class="analyze-calls-label">Calls</span>
            <div class="call-chips">${callLinks}</div>
          </div>
        </article>`;
      })
      .join("");

    await Promise.all(
      businessesCache.map(async (b) => {
        const slot = document.getElementById(`an-${b.business_id}`);
        if (!slot) return;
        try {
          const s = await api(`/api/summary?tenant=${encodeURIComponent(b.business_id)}`);
          slot.innerHTML = `
            <div><span>Devices</span> <strong>${s.deviceCount ?? 0}</strong></div>
            <div><span class="glow-mark">Avg GLOW Score</span> <strong>${s.avgGlowScore ?? "—"}</strong></div>
            <div><span>Ghosts</span> <strong>${s.ghostCount ?? 0}</strong></div>
            <div><span>Repair</span> <strong>${s.repairBeforeReplaceCount ?? 0}</strong></div>`;
        } catch {
          slot.innerHTML = `<span>Could not load summary</span>`;
        }
      })
    );
  }

  async function refresh() {
    const status = $("addBizStatus");
    try {
      const biz = await api("/api/partner/businesses");
      businessesCache = biz.businesses || [];
      businessesLoaded = true;
      businessesError = "";
      if ($("bizCount")) $("bizCount").textContent = String(businessesCache.length);
      loadBizRows();
      if (status && status.textContent.indexOf("Could not load accounts") === 0) status.textContent = "";
    } catch (err) {
      businessesLoaded = true;
      businessesError = String(err.message || err);
      if ($("bizCount")) $("bizCount").textContent = "!";
      if (status) status.textContent = "Could not load accounts. " + businessesError;
      renderBizGrid();
    }
    try {
      const keys = await api("/api/partner/mcp-keys");
      const active = (keys.keys || []).filter((k) => !k.revoked_at);
      if ($("keyCount")) $("keyCount").textContent = String(active.length);
      const keysBody = $("keysBody");
      if (keysBody) {
        keysBody.innerHTML = (keys.keys || [])
          .map((k) => {
            const revoked = !!k.revoked_at;
            return `<tr>
          <td class="cell-clip" title="${esc(k.label)}">${esc(k.label)}</td>
          <td class="cell-clip" title="${esc(k.key_prefix)}…"><code>${esc(k.key_prefix)}…</code></td>
          <td class="cell-clip" title="${esc(k.scopes)}">${esc(k.scopes)}</td>
          <td class="cell-clip">${esc((k.created_at || "").slice(0, 10))}</td>
          <td class="cell-clip">${esc((k.last_used_at || "—").toString().slice(0, 10))}</td>
          <td class="biz-row-actions">${
            revoked
              ? "<em>revoked</em>"
              : `<button type="button" class="btn ghost danger" data-revoke="${esc(k.id)}">Revoke</button>`
          }</td>
        </tr>`;
          })
          .join("");
      }
    } catch (err) {
      if ($("keyCount")) $("keyCount").textContent = "!";
    }
    try {
      const enroll = await api("/api/partner/enrollment-keys");
      enrollKeysCache = enroll.keys || [];
      const enrollBody = $("enrollBody");
      if (enrollBody) {
        const keys = enroll.keys || [];
        enrollBody.innerHTML = keys.length
          ? keys
              .map((k) => {
                const statusName = k.status || "active";
                const bizName =
                  businessesCache.find((b) => b.business_id === k.business_id)?.business_name ||
                  "Business";
                const label = k.label || "—";
                const expires = (k.expires_at || "").slice(0, 16).replace("T", " ");
                return `<tr>
          <td class="cell-clip" data-label="Label" title="${esc(label)}">${esc(label)}</td>
          <td class="cell-clip" data-label="Business" title="${esc(bizName)}">${esc(bizName)}</td>
          <td class="cell-clip" data-label="Key" title="${esc(k.key_code)}"><code>${esc(k.key_code)}</code></td>
          <td class="cell-clip" data-label="Status" title="${esc(statusName)}">${esc(statusName)}</td>
          <td class="cell-clip" data-label="Expires" title="${esc(expires)}">${esc(expires)}</td>
          <td class="num" data-label="Uses">${esc(k.use_count ?? 0)}</td>
          <td class="biz-row-actions" data-label="Actions">
            <button type="button" class="btn ghost" data-deploy="${esc(k.business_id)}">Open</button>
            ${
              statusName === "active"
                ? `<button type="button" class="btn ghost danger" data-revoke-enroll="${esc(k.id)}">Revoke</button>`
                : ""
            }
          </td>
        </tr>`;
              })
              .join("")
          : `<tr><td colspan="7">No join keys yet. Mint from a business Deploy dialog on Accounts.</td></tr>`;
      }
    } catch (_) {}

    if ($("pviewHome")?.dataset.active === "true") renderHome();
    if ($("pviewAnalyze")?.dataset.active === "true") {
      renderAnalyze();
      renderReports();
    }
    if ($("pviewPeople")?.dataset.active === "true") renderPeople();
  }

  // ---- Businesses grid ----
  let bizRows = [];
  let portfolioCache = null;
  let enrollKeysCache = [];
  let bizLayout = localStorage.getItem("glowops.bizLayout") || "table";
  const pins = new Set(JSON.parse(localStorage.getItem("glowops.bizPins") || "[]"));
  const DAY = 86400000;

  function bizStatus(b) {
    const last = b.lastCheckIn ? Date.parse(b.lastCheckIn) : 0;
    if (!b.deviceCount && !last) return { key: "none", label: "Not deployed" };
    if (last && Date.now() - last > 7 * DAY) {
      return { key: "stale", label: `Stale · quiet ${Math.floor((Date.now() - last) / DAY)} days` };
    }
    const first = b.firstCheckIn ? Date.parse(b.firstCheckIn) : last || Date.now();
    const day = Math.max(1, Math.floor((Date.now() - first) / DAY) + 1);
    if (day < 30) return { key: "collecting", label: `Collecting · day ${day} of 30` };
    return { key: "ready", label: "Report ready" };
  }

  function sinceText(iso) {
    if (!iso) return "never";
    const mins = Math.floor((Date.now() - Date.parse(iso)) / 60000);
    if (mins < 60) return `${Math.max(1, mins)}m ago`;
    if (mins < 1440) return `${Math.floor(mins / 60)}h ago`;
    return `${Math.floor(mins / 1440)}d ago`;
  }

  function paintAccountsStrip(p, { paintRisk = true } = {}) {
    const set = (id, value) => {
      const el = $(id);
      if (el) el.textContent = value == null || value === "" ? "—" : String(value);
    };
    if (!p) {
      ["stripAccounts", "stripDevices", "stripGlow", "stripGhosts", "stripRepair", "stripRisk", "stripHealthy"].forEach(
        (id) => set(id, "—")
      );
      const glowHint = $("overviewGlowHint");
      if (glowHint) glowHint.textContent = "Across enrolled devices";
      if (paintRisk) paintAtRisk([], 0);
      paintOverviewBizList(null);
      paintOverviewBoard(null);
      paintAccountsNext();
      return;
    }
    const devices = Number(p.deviceCount || 0);
    const atRisk = Number(
      p.atRiskCount != null ? p.atRiskCount : (p.atRisk || []).length || 0
    );
    const healthy =
      p.healthyCount != null
        ? Number(p.healthyCount)
        : Math.max(0, devices - atRisk);
    set("stripAccounts", p.businessCount ?? businessesCache.length);
    set("stripDevices", devices);
    set("stripGlow", p.avgGlowScore ?? "—");
    set("stripGhosts", p.ghostCount ?? 0);
    set("stripRepair", p.repairCount ?? 0);
    set("stripRisk", atRisk);
    set("stripHealthy", healthy);
    const glowHint = $("overviewGlowHint");
    if (glowHint) {
      glowHint.textContent = devices
        ? `Across ${devices} enrolled device${devices === 1 ? "" : "s"}`
        : "No enrolled devices yet";
    }
    if (paintRisk) paintAtRisk(Array.isArray(p.atRisk) ? p.atRisk : [], atRisk);
    paintOverviewBizList(p);
    paintOverviewBoard(p);
    paintAccountsNext();
  }

  function paintOverviewBoard(p) {
    const calls = p && p.byCall ? p.byCall : {};
    const order = [
      ["keep", "Keep", "#3d9a62"],
      ["repair", "Repair", "#e0a106"],
      ["redeploy", "Redeploy", "#5b8def"],
      ["refresh", "Refresh", "#8b6ccf"],
      ["recycle", "Recycle", "#d64545"],
      ["ghost", "Ghost", "#8b919a"],
    ];
    const counts = order.map(([key, label, color]) => ({
      key,
      label,
      color,
      n: Number(calls[key] || 0),
    }));
    const max = Math.max(1, ...counts.map((row) => row.n));
    const devices = Number((p && p.deviceCount) || 0);
    const keep = counts[0].n;
    const set = (id, value) => {
      const el = $(id);
      if (el) el.textContent = value == null || value === "" ? "" : String(value);
    };
    set("stripKeep", p ? keep : "—");
    set("stripDevicesFoot", p ? devices : "—");
    const pct = (n) => (devices ? Math.round((n / devices) * 100) : 0);
    set("stripHealthyDelta", p && devices ? `${pct(Number(p.healthyCount || keep))}%` : "");
    set("stripRiskDelta", p && devices ? `${pct(Number(p.atRiskCount || 0))}%` : "");
    set("stripGlowDelta", p && p.avgGlowScore != null ? "0–100" : "");
    set("stripDevicesDelta", p ? "live" : "");
    set("stripAccountsDelta", p ? "now" : "");
    const bars = $("overviewCallBars");
    if (bars) {
      bars.innerHTML = counts
        .map(
          (row) => `<div class="sky-hbar">
            <span>${esc(row.label)}</span>
            <i><b style="width:${Math.round((row.n / max) * 100)}%;background:${row.color}"></b></i>
            <strong>${esc(row.n)}</strong>
          </div>`
        )
        .join("");
    }
    const cols = $("overviewCallCols");
    if (cols) {
      cols.innerHTML = counts
        .map((row) => {
          const h = Math.max(8, Math.round((row.n / max) * 100));
          return `<div class="sky-vbar">
            <b style="height:${h}%;background:${row.n ? row.color : "#e6e8ee"}"></b>
            <span>${esc(row.label)}</span>
            <em>${esc(row.n)}</em>
          </div>`;
        })
        .join("");
    }
    const depList = $("overviewDeployTypes");
    if (depList) {
      const counts = { Windows: 0, macOS: 0, Linux: 0, Other: 0 };
      const allDevs = [];
      if (Array.isArray(p?.devices)) allDevs.push(...p.devices);
      else if (Array.isArray(p?.businesses)) {
        p.businesses.forEach((b) => {
          if (Array.isArray(b.devices)) allDevs.push(...b.devices);
        });
      }
      if (allDevs.length) {
        allDevs.forEach((d) => {
          const raw = String(d.os || d.os_name || d.platform || d.osFamily || "").toLowerCase();
          if (raw.includes("win")) counts.Windows += 1;
          else if (raw.includes("mac") || raw.includes("darwin") || raw.includes("osx")) counts.macOS += 1;
          else if (raw.includes("linux") || raw.includes("ubuntu") || raw.includes("debian") || raw.includes("fedora")) counts.Linux += 1;
          else counts.Other += 1;
        });
      } else {
        const total = Number(p?.deviceCount ?? p?.totalDevices ?? 0);
        if (total > 0) counts.Windows = total;
      }
      const rows = [
        { label: "Windows Agent", count: counts.Windows },
        { label: "macOS Agent", count: counts.macOS },
        { label: "Linux Agent", count: counts.Linux },
      ];
      if (counts.Other > 0) rows.push({ label: "Other / MDM", count: counts.Other });
      depList.innerHTML = rows
        .map(
          (r) => `<li class="sky-deploy-row">
            <span>${esc(r.label)}</span>
            <strong>${esc(r.count)}</strong>
          </li>`
        )
        .join("");
    }
  }

  /** Guided next step when accounts need deploy (Nielsen: recognition + help users recover). */
  function paintAccountsNext() {
    const box = $("accountsNext");
    const title = $("accountsNextTitle");
    const text = $("accountsNextText");
    const actions = $("accountsNextActions");
    if (!box || !title || !text || !actions) return;
    if (!businessesLoaded || !bizRows.length) {
      box.hidden = true;
      return;
    }
    const undeployed = bizRows.filter((r) => !r.loading && Number(r.deviceCount || 0) === 0);
    const stale = bizRows.filter((r) => !r.loading && (r.status?.key === "stale" || bizStatus(r).key === "stale"));
    if (undeployed.length) {
      const first = undeployed[0];
      title.textContent = undeployed.length === 1 ? "Next: deploy this account" : `Next: deploy ${undeployed.length} accounts`;
      text.textContent =
        undeployed.length === 1
          ? `${first.businessName} has no devices yet. Mint a join key or connect Intune from Deploy.`
          : `${undeployed.length} businesses still have 0 devices. Start with ${first.businessName}.`;
      actions.innerHTML = `
        <button type="button" class="btn lime" data-telemetry="accounts_next_deploy" data-deploy="${esc(first.businessId)}">Deploy ${esc(first.businessName)}</button>
        <button type="button" class="btn ghost" data-telemetry="accounts_next_open" data-href="${appFleetHref(first.businessId)}">Open devices</button>`;
      box.hidden = false;
      return;
    }
    if (stale.length) {
      const first = stale[0];
      title.textContent = "Next: refresh stale inventory";
      text.textContent = `${first.businessName} looks stale. Open the business and sync Intune or confirm agents are checking in.`;
      actions.innerHTML = `
        <button type="button" class="btn lime" data-telemetry="accounts_next_stale" data-href="${appFleetHref(first.businessId)}">Open ${esc(first.businessName)}</button>`;
      box.hidden = false;
      return;
    }
    box.hidden = true;
  }

  function attentionCount(r) {
    const by = r.byCall || {};
    return ["ghost", "repair", "recycle", "refresh", "redeploy"].reduce(
      (sum, key) => sum + Number(by[key] || 0),
      0
    );
  }

  function callMix(r) {
    const by = r.byCall || {};
    const parts = ["keep", "repair", "redeploy", "refresh", "recycle", "ghost"]
      .map((key) => ({ key, n: Number(by[key] || 0) }))
      .filter((row) => row.n > 0)
      .sort((a, b) => b.n - a.n)
      .slice(0, 3)
      .map((row) => `${row.n} ${row.key}`);
    return parts.join(" · ") || "—";
  }

  async function loadBizRows({ paintRisk = true } = {}) {
    const grid = $("bizList");
    bizRows = businessesCache.map((b) => ({
      businessId: b.business_id,
      businessName: b.business_name || "Business",
      deviceCount: 0,
      loading: true,
    }));
    if (grid) renderBizGrid();
    try {
      const p = await api("/api/partner/portfolio");
      portfolioCache = p;
      paintAccountsStrip(p, { paintRisk });
      const byId = new Map((p.businesses || []).map((r) => [r.businessId, r]));
      bizRows = bizRows.map((r) => ({ ...r, ...(byId.get(r.businessId) || {}), loading: false }));
    } catch (_) {
      portfolioCache = null;
      paintAccountsStrip(null, { paintRisk });
      bizRows = bizRows.map((r) => ({ ...r, loading: false }));
    }
    if (grid) renderBizGrid();
    if ($("enrollDeployBody") && !$("pviewEnroll")?.hidden) renderEnrollDeployByBiz();
  }

  function visibleBizRows() {
    const q = ($("bizSearch")?.value || "").trim().toLowerCase();
    const filter = $("bizFilter")?.value || "";
    const sort = $("bizSort")?.value || "name";
    const rows = bizRows
      .map((r) => ({ ...r, status: bizStatus(r) }))
      .filter((r) => !q || r.businessName.toLowerCase().includes(q))
      .filter((r) => !filter || r.status.key === filter);
    const cmp = {
      name: (a, b) => a.businessName.localeCompare(b.businessName),
      ghosts: (a, b) => (b.ghostCount || 0) - (a.ghostCount || 0),
      glow: (a, b) => (a.avgGlowScore ?? 999) - (b.avgGlowScore ?? 999),
      devices: (a, b) => (b.deviceCount || 0) - (a.deviceCount || 0),
      recent: (a, b) => (Date.parse(b.lastCheckIn || 0) || 0) - (Date.parse(a.lastCheckIn || 0) || 0),
    }[sort];
    return rows.sort((a, b) => (pins.has(b.businessId) - pins.has(a.businessId)) || cmp(a, b));
  }

  function groupedBizRows(rows) {
    const mode = $("bizGroup")?.value || "";
    if (mode !== "status") return [{ label: "", rows }];
    const order = [
      ["none", "Not deployed"],
      ["collecting", "Collecting"],
      ["ready", "Report ready"],
      ["stale", "Stale"],
    ];
    return order
      .map(([key, label]) => ({ label, rows: rows.filter((r) => r.status.key === key) }))
      .filter((g) => g.rows.length);
  }

  function manageMenu(id, name, href, canDeploy) {
    const deploy = canDeploy === false
      ? ""
      : `<button type="button" role="menuitem" data-deploy="${esc(id)}">Deploy account</button>`;
    return `<details class="biz-manage">
      <summary class="biz-cog" aria-label="Account actions" title="Account actions">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="5" r="1.7" fill="currentColor"/><circle cx="12" cy="12" r="1.7" fill="currentColor"/><circle cx="12" cy="19" r="1.7" fill="currentColor"/></svg>
      </summary>
      <div class="biz-manage-menu" role="menu">
        <button type="button" role="menuitem" data-print="${esc(id)}" data-biz-name="${esc(name)}">Print PDF</button>
        ${deploy}
        <button type="button" role="menuitem" data-biz-pin="${esc(id)}">${pins.has(id) ? "Unpin" : "Pin to top"}</button>
        <button type="button" role="menuitem" data-biz-logo="${esc(id)}">Custom logo</button>
        ${accountLogos.has(id) ? `<button type="button" role="menuitem" data-biz-logo-clear="${esc(id)}">Remove logo</button>` : ""}
        <button type="button" role="menuitem" data-biz-rename="${esc(id)}" data-biz-name="${esc(name)}">Rename</button>
        <a role="menuitem" href="/partner/?view=people&tenant=${encodeURIComponent(id)}">People</a>
        <button type="button" role="menuitem" class="danger" data-biz-remove="${esc(id)}" data-biz-name="${esc(name)}">Remove</button>
      </div>
    </details>`;
  }

  function mainCall(r) {
    const by = r.byCall || {};
    const names = ["keep", "repair", "redeploy", "refresh", "recycle", "ghost"];
    let best = "";
    let n = 0;
    names.forEach((name) => {
      const count = Number(by[name] || 0);
      if (count > n) {
        n = count;
        best = name;
      }
    });
    if (!n) return "—";
    return best.charAt(0).toUpperCase() + best.slice(1);
  }

  function paintAccountsSummaryBar() {
    const bar = $("accountsSummaryBar");
    if (!bar) return;
    if (!businessesLoaded || !bizRows.length) {
      bar.innerHTML = "";
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    const total = bizRows.length;
    const deployed = bizRows.filter((r) => Number(r.deviceCount || 0) > 0).length;
    const devices = bizRows.reduce((s, r) => s + Number(r.deviceCount || 0), 0);
    const scored = bizRows.filter((r) => r.avgGlowScore != null && !Number.isNaN(Number(r.avgGlowScore)));
    const avgGlow = scored.length
      ? Math.round(scored.reduce((s, r) => s + Number(r.avgGlowScore), 0) / scored.length)
      : "—";
    const attention = bizRows.reduce((s, r) => s + Number(attentionCount(r) || 0), 0);
    bar.innerHTML =
      `<div class="sky-acct-kpi"><span class="sky-acct-kpi-l">Accounts</span><strong class="sky-acct-kpi-v">${total}</strong><span class="sky-acct-kpi-sub">${deployed} deployed · ${total - deployed} waiting</span></div>` +
      `<div class="sky-acct-kpi"><span class="sky-acct-kpi-l">Total devices</span><strong class="sky-acct-kpi-v">${devices}</strong><span class="sky-acct-kpi-sub">Across all businesses</span></div>` +
      `<div class="sky-acct-kpi"><span class="sky-acct-kpi-l">Average GLOW Score</span><strong class="sky-acct-kpi-v">${esc(avgGlow)}</strong><span class="sky-acct-kpi-sub">${scored.length ? `From ${scored.length} active ${scored.length === 1 ? "account" : "accounts"}` : "Collecting baseline"}</span></div>` +
      `<div class="sky-acct-kpi${attention > 0 ? " is-warn" : ""}"><span class="sky-acct-kpi-l">Needs attention</span><strong class="sky-acct-kpi-v">${attention}</strong><span class="sky-acct-kpi-sub">${attention > 0 ? "Ghosts, repair, or replace" : "All monitored fleets healthy"}</span></div>`;
  }

  function renderBizGrid() {
    if (!document.querySelector("[data-bizlayout]")) bizLayout = "table";
    const grid = $("bizList");
    if (!grid) return;
    paintAccountsSummaryBar();
    document.querySelectorAll("[data-bizlayout]").forEach((b) =>
      b.setAttribute("aria-pressed", b.getAttribute("data-bizlayout") === bizLayout ? "true" : "false")
    );
    if (!businessesLoaded) {
      grid.className = "biz-grid";
      grid.innerHTML = `<p class="people-empty">Loading accounts…</p>`;
      paintAccountsNext();
      return;
    }
    if (businessesError && !bizRows.length) {
      grid.className = "biz-grid";
      grid.innerHTML = `<p class="people-empty">${esc(businessesError)}</p>`;
      paintAccountsNext();
      return;
    }
    if (!bizRows.length) {
      grid.className = "biz-grid";
      grid.innerHTML = `<p class="people-empty">No businesses yet. Open <strong>Actions → Add business…</strong>, then deploy the agent.</p>`;
      if ($("bizShown")) $("bizShown").textContent = "";
      paintAccountsStrip(null, { paintRisk: false });
      return;
    }
    const rows = visibleBizRows();
    const groups = groupedBizRows(rows);
    if ($("bizShown")) $("bizShown").textContent = `${rows.length} of ${bizRows.length}`;
    if (portfolioCache) {
      const onOverview = $("pviewOverview") && !$("pviewOverview").hidden;
      paintAccountsStrip(portfolioCache, { paintRisk: !!onOverview });
    }
    const num = (r, v) => (r.loading ? "…" : esc(v));
    if (bizLayout === "table") {
      grid.className = "biz-grid biz-grid-table table-fit";
      const colCount = 9;
      const body = groups
        .map((g) => {
          const head = g.label
            ? `<tr class="biz-group"><td colspan="${colCount}">${esc(g.label)} · ${g.rows.length}</td></tr>`
            : "";
          const lines = g.rows
            .map((r) => {
              const href = appFleetHref(r.businessId);
              const status = r.status || bizStatus(r);
              const checkIn = r.loading ? "…" : sinceText(r.lastCheckIn);
              const mix = r.loading ? "…" : callMix(r);
              const attention = r.loading ? "…" : attentionCount(r);
              return `<tr class="biz-line" data-href="${href}" data-qc-account="${esc(r.businessId)}">
              <td class="biz-name">
                <div class="biz-name-row">${logoImg(r.businessId)}<span class="biz-name-text">${pins.has(r.businessId) ? "★ " : ""}${esc(r.businessName)}</span></div>
                <span class="biz-name-meta">${esc(mix)}${!r.loading && Number(r.deviceCount || 0) === 0 ? " · Deploy to add devices" : ""}</span>
              </td>
              <td class="biz-status-cell">${r.loading ? "…" : `<span class="biz-status s-${esc(status.key)}" title="${esc(status.label)}">${esc(status.label)}</span>`}</td>
              <td class="num" data-label="Devices">${num(r, r.deviceCount ?? 0)}</td>
              <td class="num" data-label="GLOW">${num(r, r.avgGlowScore ?? "—")}</td>
              <td class="num" data-label="Ghosts">${num(r, r.ghostCount ?? 0)}</td>
              <td class="num" data-label="Repair">${num(r, r.repairCount ?? 0)}</td>
              <td class="num" data-label="Attention" title="Ghost + repair + replace calls">${attention}</td>
              <td class="biz-checkin" data-label="Check-in">${esc(checkIn)}</td>
              <td class="biz-row-actions">
                <div class="sky-row-act-wrap">
                  ${!r.loading && Number(r.deviceCount || 0) === 0 && r.canDeploy !== false
                    ? `<button type="button" class="sky-row-btn is-primary" data-deploy="${esc(r.businessId)}">Deploy</button>`
                    : `<a class="sky-row-btn" href="${href}">Open →</a>`}
                  ${manageMenu(r.businessId, r.businessName, href, r.canDeploy !== false)}
                </div>
              </td>
            </tr>`;
            })
            .join("");
          return head + lines;
        })
        .join("");
      grid.innerHTML = `<table>
        <colgroup>
          <col class="c-name" /><col class="c-status" /><col class="c-num" /><col class="c-num" /><col class="c-num" /><col class="c-num" /><col class="c-num" /><col class="c-checkin" /><col class="c-actions" />
        </colgroup>
        <thead><tr>
          <th>Business</th><th>Status</th><th>Devices</th><th>GLOW</th><th>Ghosts</th><th>Repair</th><th>Attention</th><th>Check-in</th>
          <th class="biz-actions-head"><span class="sr-only">Actions</span></th>
        </tr></thead>
        <tbody>${body || `<tr><td colspan="${colCount}">No businesses match.</td></tr>`}</tbody></table>`;
      paintAccountsNext();
      return;
    }
    grid.className = "biz-grid";
    grid.innerHTML =
      groups
        .map((g) => {
          const head = g.label ? `<h3 class="biz-group-label">${esc(g.label)} · ${g.rows.length}</h3>` : "";
          return (
            head +
            g.rows
              .map((r) => {
                const href = appFleetHref(r.businessId);
                return `<article class="biz-card${pins.has(r.businessId) ? " pinned" : ""}" data-href="${href}">
          <header class="biz-card-head">
            <h3 title="${esc(r.businessName)}">${logoImg(r.businessId)}<span>${esc(r.businessName)}</span></h3>
            ${manageMenu(r.businessId, r.businessName, href, r.canDeploy !== false)}
          </header>
          <span class="biz-status s-${r.status.key}">${r.loading ? "Loading…" : esc(r.status.label)}</span>
          <dl class="biz-card-kpis">
            <div><dt>Devices</dt><dd>${num(r, r.deviceCount ?? 0)}</dd></div>
            <div><dt><span class="glow-mark">Avg GLOW Score</span></dt><dd>${num(r, r.avgGlowScore ?? "—")}</dd></div>
            <div><dt>Ghosts</dt><dd>${num(r, r.ghostCount ?? 0)}</dd></div>
            <div><dt>Repair</dt><dd>${num(r, r.repairCount ?? 0)}</dd></div>
            <div><dt>Attention</dt><dd>${r.loading ? "…" : esc(attentionCount(r))}</dd></div>
            <div><dt>Last check-in</dt><dd>${r.loading ? "…" : esc(sinceText(r.lastCheckIn))}</dd></div>
          </dl>
          <p class="biz-card-mix">${r.loading ? "" : esc(callMix(r))}${!r.loading && Number(r.deviceCount || 0) === 0 ? " · Deploy to add devices" : ""}</p>
        </article>`;
              })
              .join("")
          );
        })
        .join("") || `<p class="people-empty">No businesses match.</p>`;
    paintAccountsNext();
  }

  const savedGroup = localStorage.getItem("glowops.bizGroup");
  if ($("bizGroup") && savedGroup) $("bizGroup").value = savedGroup;
  ["bizSearch", "bizFilter", "bizSort", "bizGroup"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener(id === "bizSearch" ? "input" : "change", renderBizGrid);
  });
  document.querySelectorAll("[data-bizlayout]").forEach((btn) =>
    btn.addEventListener("click", () => {
      bizLayout = btn.getAttribute("data-bizlayout");
      localStorage.setItem("glowops.bizLayout", bizLayout);
      renderBizGrid();
    })
  );
  if ($("bizGroup")) {
    $("bizGroup").addEventListener("change", () => {
      localStorage.setItem("glowops.bizGroup", $("bizGroup").value);
      renderBizGrid();
    });
  }

  // ---- Deploy dialog ----
  let deployBizId = "";

  async function apiDownload(path, body) {
    await refreshClerkToken();
    const headers = { "Content-Type": "application/json" };
    if (clerkToken) headers.Authorization = `Bearer ${clerkToken}`;
    const res = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers,
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    const disp = res.headers.get("Content-Disposition") || "";
    const name = (disp.match(/filename="([^"]+)"/) || [])[1] || "glowops-package";
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 1000);
    return { name, expiresAt: res.headers.get("X-GlowOps-Expires") || "" };
  }

  function renderDeployKeys() {
    const box = $("deployKeys");
    if (!box) return;
    const keys = enrollKeysCache.filter((k) => k.business_id === deployBizId).slice(0, 12);
    box.innerHTML =
      keys
        .map(
          (k) => `<div class="people-row">
            <span class="p-email">${esc(k.label)}</span>
            <span class="p-meta"><code>${esc(k.key_prefix)}…</code></span>
            <span class="p-meta">${esc(k.status)} · ${esc((k.expires_at || "").slice(0, 10))} · ${esc(k.use_count ?? 0)} joins</span>
            ${
              k.status === "active"
                ? `<button type="button" class="btn ghost danger" data-revoke-enroll="${esc(k.id)}">Revoke</button>`
                : "<span></span>"
            }
          </div>`
        )
        .join("") || `<p class="people-empty">No keys yet. Mint one above, or download a pack.</p>`;
  }

  function setIntuneStepRail(phase) {
    const order = ["sign", "app", "grant", "push"];
    const idx = order.indexOf(phase);
    order.forEach((key, i) => {
      const el = document.getElementById(
        key === "sign"
          ? "intuneStepSign"
          : key === "app"
            ? "intuneStepApp"
            : key === "grant"
              ? "intuneStepGrant"
              : "intuneStepPush"
      );
      if (!el) return;
      el.removeAttribute("aria-current");
      el.removeAttribute("data-done");
      if (idx < 0) return;
      if (i < idx) el.setAttribute("data-done", "");
      else if (i === idx) el.setAttribute("aria-current", "step");
    });
  }

  function showIntuneCeremony(opts) {
    const dlg = $("intuneCeremony");
    if (!dlg) return;
    const kind = opts.kind || "success";
    const detail = String(opts.detail || "").trim();
    const bizId = opts.businessId || deployBizId || "";
    const title = $("intuneCeremonyTitle");
    const kicker = $("intuneCeremonyKicker");
    const lede = $("intuneCeremonyLede");
    const panel = $("intuneCeremonyPanel");
    const actions = $("intuneCeremonyActions");
    const steps = [...($("intuneCeremonySteps")?.querySelectorAll("[data-cstep]") || [])];

    const markSteps = (doneThrough, current) => {
      const order = ["sign", "app", "grant", "ready"];
      const doneIdx = order.indexOf(doneThrough);
      const curIdx = order.indexOf(current);
      steps.forEach((li) => {
        const key = li.getAttribute("data-cstep");
        const i = order.indexOf(key);
        li.removeAttribute("aria-current");
        li.removeAttribute("data-done");
        if (i >= 0 && i <= doneIdx) li.setAttribute("data-done", "");
        if (i === curIdx) li.setAttribute("aria-current", "step");
      });
    };

    kicker.textContent = "Microsoft Intune · GLOW Ops";
    panel.classList.toggle("is-fail", kind === "failed" || kind === "expired");
    actions.innerHTML = "";

    if (kind === "success") {
      const viaConnect = opts.path === "connect";
      title.textContent = "Intune is linked";
      lede.textContent = viaConnect
        ? "Admin consent for the GLOW Ops app is recorded for this business. Inventory stays scoped to this client only."
        : "This client’s Microsoft tenant now has a GLOW Ops app registration. Device inventory can sync into this business only.";
      markSteps("grant", "ready");
      panel.innerHTML = viaConnect
        ? `
        <h3>Consent complete</h3>
        <p>Microsoft’s admin-consent page approved the multi-tenant GLOW Ops app for this directory. This business is connected.</p>
        <p>Next: push the Win32 agent so devices install and join automatically.</p>`
        : `
        <h3>Registration complete</h3>
        <p>GLOW Ops created (or reused) the app in <strong>their</strong> Entra directory and granted device-read for this business.</p>
        <div class="why-box">
          <strong>Why no second consent popup?</strong>
          You already signed in as their admin. Microsoft issued a delegated token for that session. GLOW Ops used it to register the app and assign <code>DeviceManagementManagedDevices.Read.All</code> — so Microsoft’s separate admin-consent page is not required on this Create path. The alternate “Approve multi-tenant GlowOps app” button still uses that consent screen if you need it.
        </div>
        <p>Next: push the Win32 agent (or collect analytics if Advanced Analytics is licensed).</p>`;
      actions.innerHTML = `
        <button type="button" class="btn ghost" data-intune-cer-close>Close</button>
        <button type="button" class="btn lime" data-intune-cer-push>Push agent to Intune</button>`;
    } else if (kind === "leaving") {
      title.textContent = "Continue with Microsoft";
      lede.textContent =
        "You will sign in on login.microsoftonline.com as a Global Admin or Privileged Role Administrator for this client. Then you return here.";
      markSteps("", "sign");
      panel.innerHTML = `
        <h3>What happens next</h3>
        <p>1. Pick the <strong>customer</strong> Microsoft account (not your personal GlowOps login).</p>
        <p>2. Approve the delegated scopes so GLOW Ops can create the app registration in their tenant.</p>
        <p>3. We create the app, grant device-read, and mark this business connected — no PowerShell.</p>
        <div class="why-box">
          <strong>White glove</strong>
          Stay on this client’s Deploy page after you return. We will show a branded confirmation instead of a browser alert.
        </div>`;
      actions.innerHTML = `
        <button type="button" class="btn ghost" data-intune-cer-close>Cancel</button>
        <button type="button" class="btn lime" data-intune-cer-go>Open Microsoft sign-in</button>`;
    } else if (kind === "expired") {
      title.textContent = "Sign-in expired";
      lede.textContent = "The Microsoft session timed out before registration finished.";
      markSteps("", "sign");
      panel.innerHTML = `
        <h3>Try again</h3>
        <p>Click Continue with Microsoft and complete sign-in without leaving the tab idle too long.</p>`;
      actions.innerHTML = `
        <button type="button" class="btn ghost" data-intune-cer-close>Close</button>
        <button type="button" class="btn lime" data-intune-cer-retry>Continue with Microsoft</button>`;
    } else {
      title.textContent = "Could not finish Intune setup";
      lede.textContent = "Microsoft sign-in or app registration did not complete for this business.";
      markSteps("sign", "app");
      panel.innerHTML = `
        <h3>What went wrong</h3>
        <p>${esc(detail || "Sign in as Global Administrator or Privileged Role Administrator on the customer tenant, then try again.")}</p>
        <div class="why-box">
          <strong>Check</strong>
          Correct customer tenant · admin role · Railway Intune app vars · redirect URIs on the GlowOps Entra app.
        </div>`;
      actions.innerHTML = `
        <button type="button" class="btn ghost" data-intune-cer-close>Close</button>
        <button type="button" class="btn lime" data-intune-cer-retry>Try again</button>`;
    }

    const onAction = async (ev) => {
      const t = ev.target.closest("button");
      if (!t) return;
      if (t.hasAttribute("data-intune-cer-close")) {
        dlg.close();
        return;
      }
      if (t.hasAttribute("data-intune-cer-push")) {
        dlg.close();
        if (bizId) openDeploy(bizId, { channel: "intune" });
        setTimeout(() => $("intunePush")?.focus(), 50);
        return;
      }
      if (t.hasAttribute("data-intune-cer-retry") || t.hasAttribute("data-intune-cer-go")) {
        if (t.hasAttribute("data-intune-cer-go") && typeof opts.onContinue === "function") {
          t.disabled = true;
          try {
            await opts.onContinue();
          } catch (err) {
            panel.innerHTML = `<h3>Could not start Microsoft sign-in</h3><p>${esc(err.message || err)}</p>`;
            t.disabled = false;
          }
          return;
        }
        dlg.close();
        if (bizId) {
          openDeploy(bizId, { channel: "intune" });
          setTimeout(() => $("intuneCreate")?.click(), 80);
        }
      }
    };
    actions.onclick = onAction;
    if (!dlg.open) dlg.showModal();
  }

  async function renderIntuneState() {
    const pill = $("intuneState");
    const lede = $("intuneLede");
    const connectRow = $("intuneConnectRow");
    const pushRow = $("intunePushRow");
    const logsRow = $("intuneLogsRow");
    connectRow.hidden = true;
    pushRow.hidden = true;
    const createRow = $("intuneCreateRow");
    if (logsRow) logsRow.hidden = true;
    if (createRow) createRow.hidden = true;
    pill.textContent = "Checking…";
    pill.className = "deploy-pill";
    setIntuneStepRail("sign");
    try {
      const s = await api(`/api/partner/intune/status?businessId=${encodeURIComponent(deployBizId)}`);
      if (!s.configured) {
        pill.textContent = "Not linked";
        setIntuneStepRail("sign");
        lede.textContent = s.canConnect
          ? "Continue with Microsoft as a Global Admin or Privileged Role Administrator on this client’s tenant. GLOW Ops creates the app registration and grants device-read — no PowerShell."
          : "An owner or admin links Intune for this business. You can still download the package below.";
        if (createRow) createRow.hidden = !s.canConnect;
        return;
      }
      if (createRow && s.canConnect && !s.connected) createRow.hidden = false;
      if (s.connected) {
        pill.textContent = "Connected";
        pill.classList.add("on");
        pushRow.hidden = false;
        if (logsRow) logsRow.hidden = false;
        setIntuneStepRail("push");
        lede.textContent =
          "Intune is linked. One click uploads the GLOW Ops agent to their Intune, assigns it as Required to all devices (or a group), and mints a join key for this business. No manual portal upload.";
      } else {
        pill.textContent = "App ready · connect";
        setIntuneStepRail("grant");
        connectRow.hidden = !s.canConnect;
        lede.textContent = s.canConnect
          ? "App credentials are stored. Approve the multi-tenant GlowOps app (or re-run Continue with Microsoft) so this business can sync and push."
          : "An admin or owner finishes Intune connect. You can still download the package below.";
      }
    } catch (err) {
      pill.textContent = "Unavailable";
      lede.textContent = String(err.message || err);
    }
  }

  function consumeDeployUrlIntent() {
    const clean = new URL(location.href);
    let changed = false;
    if (clean.searchParams.get("deploy") === "1") {
      clean.searchParams.delete("deploy");
      changed = true;
    }
    // Account deploy used view=enroll&tenant=… as a deep link; don't leave it sticky.
    if (clean.searchParams.get("view") === "enroll" && clean.searchParams.get("tenant")) {
      clean.searchParams.delete("view");
      changed = true;
    }
    if (changed) {
      const next = clean.pathname + (clean.searchParams.toString() ? `?${clean.searchParams}` : "") + clean.hash;
      history.replaceState(null, "", next);
    }
    return changed;
  }

  function setDeployChannel(channel) {
    const next = ["key", "intune", "rmm", "device"].includes(channel) ? channel : "key";
    document.querySelectorAll("#deployChannels [data-deploy-channel]").forEach((btn) => {
      btn.setAttribute("aria-selected", btn.getAttribute("data-deploy-channel") === next ? "true" : "false");
    });
    document.querySelectorAll("#deployDialog [data-deploy-pane]").forEach((pane) => {
      pane.hidden = pane.getAttribute("data-deploy-pane") !== next;
    });
    if (next === "intune") renderIntuneState();
    if (next === "key") renderDeployKeys();
  }

  function openDeploy(businessId, { channel = "key" } = {}) {
    const dlg = $("deployDialog");
    if (!dlg || !businessId) return;
    // Keep the current partner page; dialog overlays Accounts or Global Deployments.
    consumeDeployUrlIntent();
    deployBizId = businessId;
    const row = bizRows.find((r) => r.businessId === businessId);
    const bizName =
      row?.businessName || businessesCache.find((b) => b.business_id === businessId)?.business_name || "Business";
    $("deployTitle").textContent = bizName;
    const kick = $("deployLevelKicker");
    if (kick) kick.textContent = "Account level · deploy";
    setPartnerLevel({
      level: "account",
      title: bizName,
      kicker: "Account level · deploy",
    });
    $("deployStatus").textContent = "";
    $("intuneResult").textContent = "";
    const fresh = $("freshEnroll");
    if (fresh) fresh.hidden = true;
    const label = $("deployLabel");
    if (label) label.value = "";
    setDeployChannel(channel);
    renderDeployKeys();
    renderIntuneState();
    if (!dlg.open) dlg.showModal();
  }

  function closeDeployLevel() {
    if ($("deployDialog")?.open) return;
    consumeDeployUrlIntent();
    const onEnroll = $("pviewEnroll") && !$("pviewEnroll").hidden;
    const onOverview = $("pviewOverview") && !$("pviewOverview").hidden;
    const name = onEnroll ? "enroll" : onOverview ? "overview" : "accounts";
    setPageChrome(name);
  }

  async function reloadKeys() {
    const enroll = await api("/api/partner/enrollment-keys");
    enrollKeysCache = enroll.keys || [];
    renderDeployKeys();
  }

  const deployDialog = $("deployDialog");
  if (deployDialog) {
    $("deployChannels")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-deploy-channel]");
      if (!btn) return;
      setDeployChannel(btn.getAttribute("data-deploy-channel"));
    });
    deployDialog.addEventListener("close", () => {
      deployBizId = "";
      consumeDeployUrlIntent();
      closeDeployLevel();
    });
    deployDialog.addEventListener("cancel", () => {
      consumeDeployUrlIntent();
    });
    // Click the dimmed backdrop to close (native <dialog> only closes on Esc / form method=dialog).
    deployDialog.addEventListener("click", (e) => {
      if (e.target === deployDialog) {
        consumeDeployUrlIntent();
        deployDialog.close();
      }
    });
    deployDialog.addEventListener("click", async (e) => {
      const kitBtn = e.target.closest("[data-kit]");
      if (kitBtn) {
        const st = $("deployStatus");
        kitBtn.disabled = true;
        st.textContent = "Building package…";
        try {
          const got = await apiDownload("/api/partner/deploy-kit", {
            businessId: deployBizId,
            channel: kitBtn.getAttribute("data-kit"),
            ttlHours: Number($("deployTtl").value || 720),
          });
          st.textContent = `Downloaded ${got.name}. Key works until ${got.expiresAt.slice(0, 10)}. It holds a join password, so don't email or post it.`;
          await reloadKeys();
        } catch (err) {
          st.textContent = String(err.message || err);
        } finally {
          kitBtn.disabled = false;
        }
        return;
      }
      const revokeBtn = e.target.closest("[data-revoke-enroll]");
      if (revokeBtn) {
        e.stopPropagation();
        if (!(await GlowNotify.confirm("Revoke this key? Devices that joined with it stop reporting too."))) return;
        try {
          await api(`/api/partner/enrollment-keys/${encodeURIComponent(revokeBtn.getAttribute("data-revoke-enroll"))}/revoke`, {
            method: "POST",
            body: "{}",
          });
          await reloadKeys();
        } catch (err) {
          alert(String(err.message || err));
        }
      }
    });
    $("intuneAssign").addEventListener("change", () => {
      $("intuneGroup").hidden = $("intuneAssign").value !== "group";
    });
    $("intuneCreate")?.addEventListener("click", async () => {
      const out = $("intuneCreateResult");
      const btn = $("intuneCreate");
      if (!deployBizId) return;
      const startMicrosoft = async () => {
        if (out) out.textContent = "Opening Microsoft sign-in…";
        if (btn) btn.disabled = true;
        const r = await api("/api/partner/intune/setup-start", {
          method: "POST",
          body: JSON.stringify({ businessId: deployBizId }),
        });
        if (!r.authUrl) throw new Error("Microsoft sign-in URL missing.");
        location.href = r.authUrl;
      };
      showIntuneCeremony({
        kind: "leaving",
        businessId: deployBizId,
        onContinue: startMicrosoft,
      });
    });
    $("intuneLogs")?.addEventListener("click", async () => {
      const btn = $("intuneLogs");
      const out = $("intuneLogsResult");
      if (!deployBizId) return;
      btn.disabled = true;
      out.textContent = "Reading analytics…";
      try {
        const r = await api("/api/partner/intune/logs", {
          method: "POST",
          body: JSON.stringify({ businessId: deployBizId }),
        });
        const battery = r.battery || 0;
        const resource = r.resource || 0;
        out.textContent = battery || resource
          ? `Battery rows ${battery}. Resource rows ${resource}. Updated ${r.updated || 0} devices.`
          : "No analytics rows. This tenant needs Advanced Analytics, and endpoint analytics turned on.";
      } catch (err) {
        out.textContent = String(err.message || err);
      } finally {
        btn.disabled = false;
      }
    });
    $("intuneConnect").addEventListener("click", async () => {
      try {
        const r = await api("/api/partner/intune/connect", {
          method: "POST",
          body: JSON.stringify({ businessId: deployBizId }),
        });
        location.href = r.consentUrl;
      } catch (err) {
        $("intuneResult").textContent = String(err.message || err);
      }
    });
    $("intunePush").addEventListener("click", async () => {
      const btn = $("intunePush");
      const out = $("intuneResult");
      const assign = ($("intuneAssign")?.value || "all").trim() || "all";
      btn.disabled = true;
      out.textContent =
        assign === "all"
          ? "Uploading the agent and assigning Required to all Intune devices. About a minute…"
          : "Uploading the agent to Intune and assigning the group. About a minute…";
      try {
        const r = await api("/api/partner/intune/deploy", {
          method: "POST",
          body: JSON.stringify({
            businessId: deployBizId,
            assign,
            groupId: ($("intuneGroup").value || "").trim(),
          }),
        });
        const who = r.assigned
          ? `Assigned <strong>Required</strong> to ${esc(r.assigned)}.`
          : "App content is in Intune; assign devices in the portal if needed.";
        out.innerHTML = `${r.created ? "Pushed" : "Updated"} <strong>GLOW Ops Agent</strong> into this tenant. ${who} Join key works until ${esc(
          (r.expiresAt || "").slice(0, 10)
        )}. Enrolled devices install as SYSTEM and report into this business. <a href="${esc(
          r.portalUrl
        )}" target="_blank" rel="noopener">Open in Intune</a>`;
        await reloadKeys();
        setIntuneStepRail("push");
        const pill = $("intuneState");
        if (pill) {
          pill.textContent = r.assigned ? "Pushed · assigned" : "Pushed";
          pill.classList.add("on");
        }
      } catch (err) {
        out.textContent = String(err.message || err);
      } finally {
        btn.disabled = false;
      }
    });
  }

  async function finishIntuneConsent() {
    const params = new URLSearchParams(location.search);
    const state = params.get("intuneState");
    const intune = params.get("intune") || "";
    const directoryId = params.get("intuneDirectory") || "";
    const failed = intune === "failed";
    const setupFailed = intune === "setup_failed" || intune === "setup_expired";
    const created = intune === "created";
    if (!state && !failed && !setupFailed && !created) return;
    const detail = params.get("detail") || "";
    const bizFromSetup = params.get("businessId") || "";
    const clean = new URL(location.href);
    ["intuneState", "intuneDirectory", "intune", "detail", "businessId"].forEach((k) => clean.searchParams.delete(k));
    history.replaceState(null, "", clean.pathname + clean.search);
    if (failed) {
      setPView("accounts");
      showIntuneCeremony({
        kind: "failed",
        detail: "Microsoft admin consent was not granted. Try again with a Global Administrator on the customer tenant.",
        businessId: bizFromSetup || deployBizId,
      });
      return;
    }
    if (setupFailed) {
      setPView("accounts");
      if (bizFromSetup) openDeploy(bizFromSetup, { channel: "intune" });
      showIntuneCeremony({
        kind: intune === "setup_expired" ? "expired" : "failed",
        detail:
          detail ||
          "Sign in as Global Administrator or Privileged Role Administrator on the customer tenant, then try again.",
        businessId: bizFromSetup || deployBizId,
      });
      return;
    }
    if (created) {
      setPView("accounts");
      if (bizFromSetup) openDeploy(bizFromSetup, { channel: "intune" });
      showIntuneCeremony({ kind: "success", path: "create", businessId: bizFromSetup || deployBizId });
      return;
    }
    try {
      const r = await api("/api/partner/intune/complete", {
        method: "POST",
        body: JSON.stringify({ state, directoryId }),
      });
      setPView("accounts");
      openDeploy(r.businessId, { channel: "intune" });
      showIntuneCeremony({ kind: "success", path: "connect", businessId: r.businessId });
    } catch (err) {
      showIntuneCeremony({
        kind: "failed",
        detail: String(err.message || err),
        businessId: bizFromSetup || deployBizId,
      });
    }
  }

  $("intuneCeremonyClose")?.addEventListener("click", () => $("intuneCeremony")?.close());
  $("intuneCeremony")?.addEventListener("click", (e) => {
    if (e.target === $("intuneCeremony")) $("intuneCeremony").close();
  });

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  let alertState = { rules: [], channels: [], deliveries: [], metrics: {}, smtpConfigured: false };

  function chanFields(kind) {
    const wrap = $("chanFields");
    if (!wrap) return;
    const blocks = {
      connectwise: [
        ["site", "Site URL", "https://na.myconnectwise.net"],
        ["company", "Company", ""],
        ["publicKey", "Public key", ""],
        ["privateKey", "Private key", ""],
        ["clientId", "Client id", ""],
        ["boardId", "Board id", "1"],
      ],
      halo: [
        ["base", "Site URL", "https://example.halopsa.com"],
        ["clientId", "Client id", ""],
        ["clientSecret", "Client secret", ""],
      ],
      autotask: [
        ["base", "API URL", "https://webservices.autotask.net/atservicesrest/v1.0"],
        ["user", "User", ""],
        ["secret", "Secret", ""],
        ["integrationCode", "Integration code", ""],
      ],
      webhook: [["url", "HTTPS URL", "https://example.com/tickets"]],
    };
    wrap.innerHTML = (blocks[kind] || []).map(([key, label, placeholder]) =>
      `<label>${esc(label)}<input data-chan="${esc(key)}" placeholder="${esc(placeholder)}" ${/key|secret|password/i.test(key) ? "type=\"password\"" : ""} /></label>`
    ).join("");
  }

  function paintAlerts() {
    const smtp = $("alertSmtp");
    if (smtp) {
      smtp.textContent = alertState.smtpConfigured
        ? "Email is ready on this host."
        : "Email sends after SMTP_HOST and SMTP_FROM are set on the host. Ticket systems send as soon as the connection is saved.";
    }
    const metric = $("alertMetric");
    if (metric && !metric.dataset.ready) {
      metric.innerHTML = Object.entries(alertState.metrics || {}).map(([id, label]) =>
        `<option value="${esc(id)}">${esc(label)}</option>`
      ).join("");
      metric.dataset.ready = "1";
    }
    const biz = $("alertBusiness");
    if (biz) {
      const current = biz.value;
      biz.innerHTML = `<option value="">All accounts</option>` + businessesCache.map((b) =>
        `<option value="${esc(b.business_id)}">${esc(b.business_name || b.business_id)}</option>`
      ).join("");
      if ([...biz.options].some((o) => o.value === current)) biz.value = current;
    }
    const picks = $("alertChannels");
    if (picks) {
      picks.innerHTML = (alertState.channels || []).map((c) =>
        `<option value="${esc(c.id)}">${esc(c.name)} (${esc(c.kind)})</option>`
      ).join("");
    }
    const rules = $("ruleList");
    if (rules) {
      rules.innerHTML = (alertState.rules || []).map((r) =>
        `<li><span><b>${esc(r.name)}</b><br><span class="hint">${esc((alertState.metrics || {})[r.metric] || r.metric)} ${esc(r.operator)} ${esc(r.threshold)}</span></span><button type="button" class="btn ghost" data-del-rule="${esc(r.id)}">Remove</button></li>`
      ).join("") || `<li><span class="hint">No conditions yet.</span></li>`;
    }
    const chans = $("chanList");
    if (chans) {
      chans.innerHTML = (alertState.channels || []).map((c) =>
        `<li><span>${esc(c.name)} <span class="hint">${esc(c.kind)}</span></span><button type="button" class="btn ghost" data-del-chan="${esc(c.id)}">Remove</button></li>`
      ).join("");
    }
    const log = $("alertLog");
    if (log) {
      log.innerHTML = (alertState.deliveries || []).map((d) =>
        `<tr><td>${esc(String(d.createdAt).slice(0, 16))}</td><td>${esc(d.kind)}</td><td>${esc(d.target)}</td><td>${esc(d.status)}</td><td>${esc(d.detail)}</td></tr>`
      ).join("") || `<tr><td colspan="5">Nothing sent yet.</td></tr>`;
    }
  }

  async function loadAlerts() {
    try {
      alertState = await api("/api/partner/alerts");
      paintAlerts();
      chanFields($("chanKind")?.value || "connectwise");
    } catch (err) {
      const msg = $("alertMsg");
      if (msg) msg.textContent = String(err.message || err);
    }
  }

  $("chanKind")?.addEventListener("change", () => chanFields($("chanKind").value));

  $("alertRuleForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const selected = [...($("alertChannels")?.selectedOptions || [])].map((o) => o.value);
    try {
      alertState = await api("/api/partner/alerts/rules", {
        method: "POST",
        body: JSON.stringify({
          name: $("alertName").value,
          businessId: $("alertBusiness").value,
          metric: $("alertMetric").value,
          operator: $("alertOp").value,
          threshold: $("alertThreshold").value,
          sendAlert: $("alertSend").checked,
          sendReport: $("alertReport").checked,
          includeMembers: $("alertMembers").checked,
          extraEmails: $("alertEmails").value,
          channelIds: selected,
        }),
      });
      $("alertName").value = "";
      paintAlerts();
      $("alertMsg").textContent = "Condition saved.";
    } catch (err) {
      $("alertMsg").textContent = String(err.message || err);
    }
  });

  $("alertChannelForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const config = {};
    document.querySelectorAll("#chanFields [data-chan]").forEach((input) => {
      config[input.getAttribute("data-chan")] = input.value.trim();
    });
    try {
      alertState = await api("/api/partner/alerts/channels", {
        method: "POST",
        body: JSON.stringify({ name: $("chanName").value, kind: $("chanKind").value, config }),
      });
      $("chanName").value = "";
      paintAlerts();
      $("alertMsg").textContent = "Connection saved. Secrets stay on the server.";
    } catch (err) {
      $("alertMsg").textContent = String(err.message || err);
    }
  });

  $("alertRun")?.addEventListener("click", async () => {
    $("alertMsg").textContent = "Checking conditions…";
    try {
      alertState = await api("/api/partner/alerts/run", { method: "POST", body: "{}" });
      paintAlerts();
      $("alertMsg").textContent = `Matched ${alertState.matched || 0} condition(s).`;
    } catch (err) {
      $("alertMsg").textContent = String(err.message || err);
    }
  });

  $("pviewAlerts")?.addEventListener("click", async (e) => {
    const rule = e.target.closest("[data-del-rule]");
    const chan = e.target.closest("[data-del-chan]");
    if (!rule && !chan) return;
    const path = rule ? "/api/partner/alerts/rules/delete" : "/api/partner/alerts/channels/delete";
    const id = rule ? rule.getAttribute("data-del-rule") : chan.getAttribute("data-del-chan");
    try {
      alertState = await api(path, { method: "POST", body: JSON.stringify({ id }) });
      paintAlerts();
    } catch (err) {
      $("alertMsg").textContent = String(err.message || err);
    }
  });

  document.querySelectorAll("[data-pview]").forEach((tab) => {
    tab.addEventListener("click", () => {
      if (tab.hasAttribute("data-scroll-risk")) {
        $("overviewRiskPanel")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        return;
      }
      setPView(viewForConsole(tab.getAttribute("data-pview")));
    });
  });

  const loginForm = $("loginForm");
  const loginBtn = loginForm ? loginForm.querySelector('button[type="submit"]') : null;
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      $("loginErr").textContent = "";
      if (loginBtn) {
        loginBtn.disabled = true;
        loginBtn.textContent = "Signing in…";
      }
      try {
        const me = await api("/api/partner/login", {
          method: "POST",
          body: JSON.stringify({ email: $("email").value, password: $("password").value }),
        });
        await enterPartnerSession(me);
      } catch (err) {
        $("loginErr").textContent = String(err.message || err);
      } finally {
        if (loginBtn) {
          loginBtn.disabled = false;
          loginBtn.textContent = "Sign in";
        }
      }
    });
  }

  const paywallCheckout = $("paywallCheckout");
  if (paywallCheckout) paywallCheckout.addEventListener("click", () => startPaywallCheckout());
  const paywallRefresh = $("paywallRefresh");
  if (paywallRefresh) paywallRefresh.addEventListener("click", () => refreshPartnerAccess());
  $("manageAccount")?.addEventListener("click", () => {
    const clerk = window.__glowClerk;
    if (clerk && typeof clerk.openUserProfile === "function") clerk.openUserProfile();
  });

  document.querySelectorAll("#paywallSignOut, #unauthSignOut").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        if (window.__glowClerk) {
          await window.__glowClerk.signOut({ redirectUrl: "/partner/sign-in" });
          return;
        }
        await api("/api/partner/logout", { method: "POST", body: "{}" });
      } catch (_) {}
      clerkToken = null;
      showLogin();
    });
  });

  let freeUseOptionsLoaded = false;
  async function ensureFreeUseOptions() {
    if (freeUseOptionsLoaded) return;
    const size = $("furSize");
    const devices = $("furDevices");
    const mail = $("paywallSupportMail");
    try {
      const data = await api("/api/partner/free-use/options");
      if (size) {
        (data.companySizes || []).forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt.id;
          o.textContent = opt.label;
          size.appendChild(o);
        });
      }
      if (devices) {
        (data.deviceCounts || []).forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt.id;
          o.textContent = opt.label;
          devices.appendChild(o);
        });
      }
      if (mail && data.supportEmail) {
        mail.href = `mailto:${data.supportEmail}?subject=${encodeURIComponent("GLOW Ops support")}`;
      }
      freeUseOptionsLoaded = true;
    } catch (_) {}
  }

  function closePaywallFreeModal() {
    const modal = $("paywallFreeModal");
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.classList.remove("glow-modal-open");
    const toggle = $("paywallFreeToggle");
    if (toggle) toggle.setAttribute("aria-expanded", "false");
  }

  async function openPaywallFreeModal() {
    const modal = $("paywallFreeModal");
    if (!modal) return;
    await ensureFreeUseOptions();
    const email = clerkEmail() || (($("paywallEmail") && $("paywallEmail").textContent) || "");
    if ($("furEmail") && email) $("furEmail").value = email;
    modal.hidden = false;
    document.body.classList.add("glow-modal-open");
    const toggle = $("paywallFreeToggle");
    if (toggle) toggle.setAttribute("aria-expanded", "true");
    const first = $("furName");
    if (first) first.focus();
  }

  async function loadFreeUseRequestStatus() {
    const status = $("furStatus") || $("paywallStatus");
    const toggle = $("paywallFreeToggle");
    try {
      await ensureFreeUseOptions();
      const email = clerkEmail() || (($("paywallEmail") && $("paywallEmail").textContent) || "");
      if ($("furEmail") && email && !$("furEmail").value) $("furEmail").value = email;
      const data = await api("/api/partner/free-use/request");
      const req = data && data.request;
      if (!req) return;
      if (req.status === "pending") {
        closePaywallFreeModal();
        if (toggle) {
          toggle.disabled = true;
          toggle.textContent = "Free-use request pending review";
        }
        if (status) status.textContent = "Your free-use application is in review. We will email you when it is decided.";
        if ($("paywallStatus")) {
          $("paywallStatus").textContent = "Your free-use application is in review. We will email you when it is decided.";
        }
      } else if (req.status === "approved") {
        closePaywallFreeModal();
        if (toggle) {
          toggle.disabled = true;
          toggle.textContent = "Free-use approved — refresh access";
        }
        if ($("paywallStatus")) $("paywallStatus").textContent = "Free-use was approved. Click Refresh access.";
      } else if (req.status === "denied") {
        if (toggle) {
          toggle.disabled = false;
          toggle.textContent = "Request free-use again";
        }
        if ($("paywallStatus")) {
          $("paywallStatus").textContent = "Previous free-use request was denied. You can apply again or start a Stripe trial.";
        }
      }
    } catch (_) {}
  }

  const paywallFreeToggle = $("paywallFreeToggle");
  if (paywallFreeToggle) {
    paywallFreeToggle.addEventListener("click", async () => {
      if (paywallFreeToggle.disabled) return;
      const modal = $("paywallFreeModal");
      if (modal && !modal.hidden) closePaywallFreeModal();
      else await openPaywallFreeModal();
    });
  }
  ["furCancel", "furCancelSecondary", "paywallFreeBackdrop"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("click", () => closePaywallFreeModal());
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const modal = $("paywallFreeModal");
    if (modal && !modal.hidden) {
      e.preventDefault();
      closePaywallFreeModal();
    }
  });
  const paywallFreeForm = $("paywallFreeForm");
  if (paywallFreeForm) {
    paywallFreeForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const status = $("furStatus");
      const btn = $("furSubmit");
      try {
        if (btn) btn.disabled = true;
        if (status) status.textContent = "Submitting…";
        const out = await api("/api/partner/free-use/request", {
          method: "POST",
          body: JSON.stringify({
            contactName: $("furName")?.value || "",
            email: $("furEmail")?.value || "",
            company: $("furCompany")?.value || "",
            website: $("furWebsite")?.value || "",
            titleRole: $("furTitle")?.value || "",
            companySize: $("furSize")?.value || "",
            deviceCount: $("furDevices")?.value || "",
            industry: $("furIndustry")?.value || "",
            phone: $("furPhone")?.value || "",
            useCase: $("furUseCase")?.value || "",
          }),
        });
        const doneMsg = out.notified && out.notified.ok
          ? "Submitted. Support was notified — we will review and email you."
          : "Submitted for review. Refresh access after you hear back.";
        if (status) status.textContent = doneMsg;
        if ($("paywallStatus")) $("paywallStatus").textContent = doneMsg;
        closePaywallFreeModal();
        if (paywallFreeToggle) {
          paywallFreeToggle.disabled = true;
          paywallFreeToggle.textContent = "Free-use request pending review";
        }
      } catch (err) {
        if (status) status.textContent = String(err.message || err);
      } finally {
        if (btn) btn.disabled = false;
      }
    });
  }

  async function renderFreeUseRequests() {
    const list = $("freeUseList");
    const status = $("freeUseStatus");
    if (!list) return;
    const filter = ($("freeUseFilter") && $("freeUseFilter").value) || "pending";
    try {
      if (status) status.textContent = "Loading requests…";
      const data = await api(`/api/partner/admin/free-use-requests?status=${encodeURIComponent(filter)}`);
      const rows = data.requests || [];
      if (!rows.length) {
        list.innerHTML = `<li class="free-use-empty">No ${filter === "all" ? "" : filter + " "}free-use requests.</li>`;
        if (status) status.textContent = "0 requests";
        return;
      }
      if (status) status.textContent = `${rows.length} request${rows.length === 1 ? "" : "s"}`;
      list.innerHTML = rows
        .map((r) => {
          const pending = r.status === "pending";
          return `<li data-fur-id="${esc(r.id)}">
            <div class="fur-top">
              <strong>${esc(r.contactName || r.email || "Applicant")}</strong>
              <span class="pay-flag ${r.status === "approved" ? "free" : r.status === "denied" ? "failed" : ""}">${esc(r.status)}</span>
            </div>
            <p class="fur-meta">${esc(r.email || "")} · ${esc(r.company || "—")} · size ${esc(r.companySize || "—")} · devices ${esc(r.deviceCount || "—")}${r.industry ? ` · ${esc(r.industry)}` : ""}${r.website ? ` · ${esc(r.website)}` : ""}</p>
            <p class="fur-use">${esc(r.useCase || "")}</p>
            ${pending ? `<div class="fur-actions">
              <button type="button" class="btn lime" data-fur-approve="${esc(r.id)}">Approve free use</button>
              <button type="button" class="btn ghost" data-fur-deny="${esc(r.id)}">Deny</button>
            </div>` : (r.adminNote ? `<p class="fur-meta">Note: ${esc(r.adminNote)}</p>` : "")}
          </li>`;
        })
        .join("");
    } catch (err) {
      list.innerHTML = "";
      if (status) status.textContent = String(err.message || err);
    }
  }

  const freeUseList = $("freeUseList");
  if (freeUseList) {
    freeUseList.addEventListener("click", async (e) => {
      const approveBtn = e.target.closest("[data-fur-approve]");
      const denyBtn = e.target.closest("[data-fur-deny]");
      if (!approveBtn && !denyBtn) return;
      const id = (approveBtn || denyBtn).getAttribute(approveBtn ? "data-fur-approve" : "data-fur-deny");
      const approve = Boolean(approveBtn);
      const ok = await openAdminConfirm(
        approve
          ? {
              title: "Approve free-use license",
              lead: "Grant a free-use license to this partner?",
              bullets: [
                "They skip Stripe and open the dashboard with free use (1 business).",
                "You can switch them to real billing later from Licensing actions.",
                "This is for testing / partner accounts you trust.",
              ],
              requireCheck: true,
              checkLabel: "I reviewed their survey and approve free use",
              confirmLabel: "Approve free use",
              danger: false,
            }
          : {
              title: "Deny free-use request",
              lead: "Deny this free-use application?",
              bullets: [
                "They stay on the paywall and can still start a Stripe trial.",
                "They can submit another request later.",
              ],
              requireCheck: true,
              checkLabel: "I confirm this request should be denied",
              confirmLabel: "Deny request",
              danger: true,
            }
      );
      if (!ok) return;
      const status = $("freeUseStatus");
      try {
        if (status) status.textContent = approve ? "Approving…" : "Denying…";
        await api(`/api/partner/admin/free-use-requests/${encodeURIComponent(id)}/decide`, {
          method: "POST",
          body: JSON.stringify({ approve }),
        });
        await renderFreeUseRequests();
        renderAdminBilling();
      } catch (err) {
        if (status) status.textContent = String(err.message || err);
      }
    });
  }
  $("freeUseRefresh")?.addEventListener("click", () => renderFreeUseRequests());
  $("freeUseFilter")?.addEventListener("change", () => renderFreeUseRequests());

  const logoutBtn = $("logoutBtn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      try {
        if (window.__glowClerk) {
          await window.__glowClerk.signOut({ redirectUrl: "/partner/" });
          return;
        }
        await api("/api/partner/logout", { method: "POST", body: "{}" });
      } catch (_) {}
      clerkToken = null;
      showLogin();
      if (clerkEnabled) mountClerkSignIn();
    });
  }

  async function loadGlobalAutoUpdate() {
    const box = $("globalAutoUpdate");
    const status = $("globalAutoUpdateStatus");
    if (!box) return;
    try {
      const data = await api("/api/partner/agent-updates");
      box.checked = !!data.autoUpdate;
      box.disabled = !data.ready;
      if (status) {
        status.textContent = data.ready
          ? ""
          : "Auto updates are not live yet. Apply migration 11 to the database.";
      }
    } catch (err) {
      box.disabled = true;
      if (status) status.textContent = String(err.message || err);
    }
  }

  const globalAutoUpdate = $("globalAutoUpdate");
  if (globalAutoUpdate) {
    globalAutoUpdate.addEventListener("change", async () => {
      const status = $("globalAutoUpdateStatus");
      const on = globalAutoUpdate.checked;
      globalAutoUpdate.disabled = true;
      if (status) status.textContent = "Saving…";
      try {
        const saved = await api("/api/partner/agent-updates", {
          method: "POST",
          body: JSON.stringify({ autoUpdate: on }),
        });
        globalAutoUpdate.checked = !!saved.autoUpdate;
        const n = saved.businesses || 0;
        if (status) {
          status.textContent = on
            ? `On for ${n} ${n === 1 ? "customer" : "customers"}.`
            : `Off for ${n} ${n === 1 ? "customer" : "customers"}.`;
        }
      } catch (err) {
        globalAutoUpdate.checked = !on;
        if (status) status.textContent = String(err.message || err);
      } finally {
        globalAutoUpdate.disabled = false;
      }
    });
  }

  const brandNameForm = $("brandNameForm");
  if (brandNameForm) {
    brandNameForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = $("brandName");
      const status = $("brandNameStatus");
      const name = (input?.value || "").trim();
      try {
        if (status) status.textContent = "Saving…";
        const saved = await api("/api/partner/brand", {
          method: "POST",
          body: JSON.stringify({ name }),
        });
        brandName = String(saved.brandName || "");
        if (input) input.value = brandName;
        paintGlobalLogo();
        if (status) status.textContent = brandName ? "Saved." : "Using GLOW Ops.";
      } catch (err) {
        if (status) status.textContent = String(err.message || err);
      }
    });
  }
  const globalLogoFile = $("globalLogoFile");
  if (globalLogoFile) {
    globalLogoFile.addEventListener("change", async () => {
      const file = globalLogoFile.files && globalLogoFile.files[0];
      globalLogoFile.value = "";
      const hint = $("globalLogoHint");
      if (!file) return;
      try {
        if (hint) hint.textContent = "Saving…";
        await uploadLogo(file, "");
      } catch (err) {
        if (hint) hint.textContent = String(err.message || err);
      }
    });
  }
  const globalLogoRemove = $("globalLogoRemove");
  if (globalLogoRemove) {
    globalLogoRemove.addEventListener("click", async () => {
      const hint = $("globalLogoHint");
      try {
        if (hint) hint.textContent = "Removing…";
        await api("/api/partner/logo", { method: "POST", body: JSON.stringify({ remove: true }) });
        dropLogo("");
        paintGlobalLogo();
      } catch (err) {
        if (hint) hint.textContent = String(err.message || err);
      }
    });
  }
  const bizLogoFile = $("bizLogoFile");
  if (bizLogoFile) {
    bizLogoFile.addEventListener("change", async () => {
      const file = bizLogoFile.files && bizLogoFile.files[0];
      const businessId = pendingLogoBiz;
      bizLogoFile.value = "";
      pendingLogoBiz = "";
      if (!file || !businessId) return;
      try {
        await uploadLogo(file, businessId);
      } catch (err) {
        alert(String(err.message || err));
      }
    });
  }

  function billMoney(cents) {
    if (cents === null || cents === undefined || cents === "") return "—";
    return "$" + (Number(cents) / 100).toFixed(2);
  }

  function billWhen(unix) {
    if (!unix) return "—";
    return new Date(Number(unix) * 1000).toLocaleDateString();
  }

  let billingCache = null;

  function seatBlockMessage(bill) {
    if (!bill || bill.canAddBusiness) return "";
    if (bill.license === "free") {
      return "Free-use license: limited to 1 business. Open Billing to switch to a paid plan.";
    }
    if (bill.seatError) return String(bill.seatError);
    if (!bill.linked) return "Complete checkout first before adding a business.";
    return "An active subscription is required before adding a business.";
  }

  function applyBizSeatGate(bill) {
    const form = $("addBizForm");
    const wrap = $("bizAddWrap");
    const openBtn = $("bizOnboardOpen");
    const nameInput = $("newBizName");
    const submit = form ? form.querySelector('button[type="submit"]') : null;
    const st = $("addBizStatus");
    if (!bill) return;
    const allowed = !!bill.canAddBusiness;
    const blockMsg = seatBlockMessage(bill);
    if (openBtn) {
      openBtn.disabled = !allowed;
      openBtn.title = allowed ? "" : blockMsg;
    }
    if (nameInput) {
      nameInput.disabled = !allowed;
      nameInput.title = allowed ? "" : blockMsg;
    }
    if (submit) {
      submit.disabled = !allowed;
      submit.title = allowed ? "" : blockMsg;
    }
    if (wrap) {
      wrap.dataset.blocked = allowed ? "0" : "1";
      wrap.setAttribute("aria-disabled", allowed ? "false" : "true");
    }
    if (!allowed && typeof closeOnboard === "function") closeOnboard();
    const banner = $("addBizBanner");
    const billCta = $("addBizBillingCta");
    if (st && !allowed) {
      st.textContent = blockMsg;
      if (banner) banner.hidden = false;
      if (billCta) {
        billCta.hidden = false;
        if (!billCta.dataset.wired) {
          billCta.dataset.wired = "1";
          billCta.addEventListener("click", () => {
            const navBill = document.querySelector('[data-pview="billing"], [data-view="billing"]');
            if (navBill) navBill.click();
          });
        }
      }
    } else if (st && allowed && /Free-use license|checkout first|No seats available|paid seat|Open Billing/i.test(st.textContent || "")) {
      st.textContent = "";
      if (banner) banner.hidden = true;
      if (billCta) billCta.hidden = true;
    } else if (banner && st) {
      banner.hidden = !(st.textContent || "").trim();
      if (billCta) billCta.hidden = true;
    }
  }

  function billDisplayEmail(bill) {
    const raw = String(bill.email || "").trim();
    if (!raw || bill.emailSynthetic) {
      const clerk =
        window.__glowClerk?.user?.primaryEmailAddress?.emailAddress ||
        window.__glowClerk?.user?.emailAddresses?.[0]?.emailAddress ||
        "";
      return String(clerk || "").trim();
    }
    return raw;
  }

  function paintTrialReminder(bill) {
    const banner = $("trialReminderBanner");
    const text = $("trialReminderText");
    if (!banner || !text) return;
    const end = Number(bill && bill.trialEnd);
    const trialing = bill && bill.license !== "free" && bill.status === "trialing" && end > 0;
    const daysLeft = trialing ? Math.ceil((end * 1000 - Date.now()) / 86400000) : 0;
    const stage = daysLeft <= 1 ? "final" : daysLeft <= 4 ? "day10" : "";
    let dismissed = "";
    try {
      dismissed = sessionStorage.getItem("glowops-trial-banner") || "";
    } catch (e) {}
    if (!trialing || !stage || dismissed === `${end}:${stage}`) {
      banner.hidden = true;
      return;
    }
    const when = new Date(end * 1000).toLocaleDateString(undefined, {
      month: "long",
      day: "numeric",
      year: "numeric",
    });
    text.textContent =
      stage === "final"
        ? "Your trial ends today. Pay to keep devices enrolled and checking in."
        : `Your trial ends on ${when}. Pay to keep devices enrolled.`;
    banner.hidden = false;
    banner.dataset.stage = stage;
    banner.dataset.trialEnd = String(end);
  }

  function paintBilling(bill) {
    billingCache = bill;
    paintTrialReminder(bill);
    const status = $("billStatus");
    const facts = $("billFacts");
    const usage = $("billUsage");
    const license = $("billLicense");
    const copy = $("billLicenseCopy");
    const on = $("billFreeOn");
    const off = $("billFreeOff");
    const portal = $("billPortal");
    const checkout = $("billCheckout");
    const cancelBtn = $("billCancel");
    const keepBox = $("billKeepOffer");
    const free = bill.license === "free";
    const email = billDisplayEmail(bill);
    const bizCount = Number(bill.businessCount || 0);
    const included = Number(bill.includedDevices != null ? bill.includedDevices : 5);
    const enrolled = Number(bill.deviceCount || 0);
    const billedDevices = free
      ? 0
      : Number(bill.billableDeviceCount != null ? bill.billableDeviceCount : bill.deviceQuantity || 0);
    if (!bill.configured && !free) {
      if (status) status.textContent = "Billing is not configured on this host yet.";
    } else if (free) {
      if (status) status.textContent = bill.canAddBusiness
        ? "Free use. This one business can keep using the dashboard past trial. Stripe will not charge until real billing is turned on."
        : "Free use is covering its one business. Turn on real billing to add more accounts.";
    } else if (!bill.linked) {
      if (status) {
        status.textContent = email
          ? `No subscription on this account yet. Complete checkout first. If you already checked out, use the same email (${email}) or ask support with your Partner ID.`
          : "No subscription on this account yet. Complete checkout first ($0 today for the 14-day trial).";
      }
    } else if (bill.error) {
      if (status) status.textContent = bill.error;
    } else if (status) {
      const trialBit = bill.status === "trialing"
        ? `Free trial · ${bill.trialDeviceLimit || included} device cap · devices expire when the trial ends`
        : bill.status === "active"
          ? (bill.cancelAtPeriodEnd ? "Paid · cancels at period end" : "Paid · $50 platform")
          : String(bill.status || "");
      status.textContent = bill.keepOfferState === "redeemed"
        ? `${trialBit} · 50% first-month offer applied`
        : trialBit;
    }
    if (facts) {
      const rows = [
        ["Status", free ? "Free use" : bill.linked ? (bill.status === "trialing" ? "Trial" : bill.status === "active" ? "Paid" : String(bill.status || "—")) : "Not linked"],
        ["Platform", free ? "Not billed" : bill.linked ? "$50 / mo" : "—"],
        ["Businesses open", free ? `${bizCount} / 1` : String(bizCount)],
        ["Devices enrolled", String(enrolled)],
        ["Included devices", free ? "—" : String(included)],
        ["Devices billed", free ? "Not billed" : bill.linked ? String(billedDevices) : "—"],
        ["Next invoice", free || !bill.linked ? "—" : billMoney(bill.nextAmount)],
        ["Next invoice date", free || !bill.linked ? "—" : billWhen(bill.nextInvoiceAt)],
      ];
      if (bill.status === "trialing" && bill.trialDeviceLimit != null) {
        rows.splice(5, 0, ["Trial device cap", String(bill.trialDeviceLimit)]);
      }
      facts.innerHTML = rows
        .map(([label, value]) => `<div class="bill-fact"><span>${esc(label)}</span><strong>${esc(String(value))}</strong></div>`)
        .join("");
    }
    if (usage) {
      const seatLine = free
        ? `Free use covers <strong>1</strong> business. You have <strong>${bizCount}</strong> open.`
        : !bill.linked
          ? `No subscription yet. Complete checkout before adding businesses or minting join keys.`
          : `<strong>${bizCount}</strong> businesses open · unlimited under the platform fee.`;
      const deviceLine = free
        ? `<strong>${enrolled}</strong> devices enrolled · not billed on free use.`
        : !bill.linked
          ? `Join keys and deploy kits stay locked until checkout.`
          : bill.status === "trialing"
            ? `<strong>${enrolled}</strong> enrolled · trial cap <strong>${bill.trialDeviceLimit || included}</strong> · after trial, ${included} are included in the platform fee.`
            : `<strong>${enrolled}</strong> enrolled · <strong>${included}</strong> included · <strong>${billedDevices}</strong> billable (syncs when you enroll or remove devices).`;
      usage.innerHTML = `<p>${seatLine}</p><p>${deviceLine}</p>`;
    }
    const addSeat = $("billAddSeat");
    const seatStatus = $("billSeatStatus");
    if (addSeat) addSeat.hidden = true;
    if (seatStatus && !seatStatus.dataset.busy) {
      seatStatus.textContent = bill.seatError && !bill.canAddBusiness ? String(bill.seatError) : "";
    }
    applyBizSeatGate(bill);
    if (license) license.hidden = true;
    if (copy) {
      copy.textContent = free
        ? "This license covers 1 business past the trial. Devices on it are not billed. Real billing is what adds the rest of the accounts."
        : "Free use is one complimentary business so they can learn the dashboard. Mark it from Admin. Real billing charges the subscription after that.";
    }
    if (on) on.hidden = free || !bill.canGrantFree;
    if (off) off.hidden = !free;
    if (checkout) checkout.hidden = free || !!bill.linked || !bill.configured;
    if (portal) {
      portal.hidden = free || !bill.linked;
      portal.textContent = "Open Stripe portal";
    }
    if (cancelBtn) cancelBtn.hidden = free || !bill.linked || !!bill.cancelAtPeriodEnd || bill.status === "canceled";
    if (keepBox) {
      const msLeft = bill.trialEnd ? Number(bill.trialEnd) * 1000 - Date.now() : null;
      const endingSoon = bill.status === "trialing" && msLeft != null && msLeft <= 3 * 86400000;
      const showKeep =
        !free &&
        !!bill.keepOfferAvailable &&
        (!!bill.cancelAtPeriodEnd || endingSoon || keepBox.dataset.force === "1");
      keepBox.hidden = !showKeep;
    }
  }

  async function withReportWatermark(doc) {
    let watermark = !!(billingCache && billingCache.reportWatermark);
    if (!billingCache) {
      try {
        const bill = await api("/api/partner/billing");
        billingCache = bill;
        watermark = !!bill.reportWatermark;
      } catch (_) {}
    }
    return Object.assign({}, doc, { watermark });
  }

  function billStatusLabel(row) {
    if (row.paymentFailed) return row.status === "past_due" ? "Past due" : row.status === "unpaid" ? "Unpaid" : "Payment failed";
    if (row.status === "trialing") return "Trial";
    if (row.status === "active") return "Paid";
    if (row.status === "canceled") return "Canceled";
    if (!row.stripeConfigured) return "Stripe off";
    if (row.error) return "Stripe error";
    return "No subscription";
  }

  let adminRowsCache = [];

  function adminFilterQuery() {
    return String(($("adminSearch") && $("adminSearch").value) || "").trim().toLowerCase();
  }

  function adminSelectVal(id, fallback) {
    return String(($(id) && $(id).value) || fallback || "all");
  }

  function adminAccountRole(row) {
    if (row.owner) return "owner";
    if (row.platformAdmin) return "admin";
    return "partner";
  }

  function adminBizCount(row) {
    if (row.businessCount != null && row.businessCount !== "") return Number(row.businessCount) || 0;
    return (row.businesses || []).length;
  }

  function adminDeviceCount(row) {
    return Number(row.deviceCount || 0);
  }

  function adminBillableCount(row) {
    const billed = row.billableDeviceCount != null ? row.billableDeviceCount : row.deviceQuantity;
    return Number(billed || 0);
  }

  function adminRowMatches(row) {
    const license = adminSelectVal("adminLicenseFilter", "all");
    const status = adminSelectVal("adminStatusFilter", "all");
    const role = adminSelectVal("adminRoleFilter", "all");
    const stripe = adminSelectVal("adminStripeFilter", "all");
    const biz = adminSelectVal("adminBizFilter", "all");
    const usage = adminSelectVal("adminUsageFilter", "all");
    const q = adminFilterQuery();
    if (license === "free" && row.license !== "free") return false;
    if (license === "stripe" && row.license === "free") return false;
    if (status === "failed" && !row.paymentFailed) return false;
    if (status === "trialing" && row.status !== "trialing") return false;
    if (status === "active" && !(row.status === "active" && !row.paymentFailed)) return false;
    if (status === "canceled" && row.status !== "canceled") return false;
    if (status === "none" && (row.linked || row.license === "free" || row.paymentFailed)) return false;
    if (role === "staff" && !(row.owner || row.platformAdmin)) return false;
    if (role === "owner" || role === "admin" || role === "partner") {
      if (adminAccountRole(row) !== role) return false;
    }
    if (stripe === "linked" && !row.linked) return false;
    if (stripe === "customer" && !row.customerId) return false;
    if (stripe === "none" && (row.linked || row.customerId)) return false;
    if (biz === "has" && adminBizCount(row) < 1) return false;
    if (biz === "none" && adminBizCount(row) > 0) return false;
    if (usage === "enrolled" && adminDeviceCount(row) < 1) return false;
    if (usage === "empty" && adminDeviceCount(row) > 0) return false;
    if (usage === "billable" && adminBillableCount(row) < 1) return false;
    if (q) {
      const code = partnerCodeCore(row.partnerId);
      const qCode = partnerCodeCore(q);
      const hay = [
        row.email,
        row.name,
        row.partnerId,
        code,
        supportPartnerCode(row.partnerId),
        row.customerId,
        ...((row.businesses || []).map((b) => b.name || b.id)),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q) && !(qCode && code.includes(qCode))) return false;
    }
    return true;
  }

  function adminSortedRows(rows) {
    const sort = adminSelectVal("adminSort", "email");
    const list = rows.slice();
    const emailOf = (r) => String(r.email || r.name || "").toLowerCase();
    const byEmail = (a, b) => emailOf(a).localeCompare(emailOf(b));
    const cmp = {
      email: byEmail,
      license: (a, b) => String(a.license || "").localeCompare(String(b.license || "")) || byEmail(a, b),
      status: (a, b) => String(billStatusLabel(a)).localeCompare(String(billStatusLabel(b))) || byEmail(a, b),
      businesses: (a, b) => adminBizCount(b) - adminBizCount(a) || byEmail(a, b),
      usage: (a, b) => adminDeviceCount(b) - adminDeviceCount(a) || byEmail(a, b),
      invoice: (a, b) => Number(b.nextAmount ?? -1) - Number(a.nextAmount ?? -1) || byEmail(a, b),
    }[sort];
    return list.sort(cmp || byEmail);
  }

  function resetAdminFilterControls() {
    const search = $("adminSearch");
    if (search) search.value = "";
    [
      ["adminLicenseFilter", "all"],
      ["adminStatusFilter", "all"],
      ["adminRoleFilter", "all"],
      ["adminStripeFilter", "all"],
      ["adminBizFilter", "all"],
      ["adminUsageFilter", "all"],
      ["adminSort", "email"],
    ].forEach(([id, value]) => {
      const el = $(id);
      if (el) el.value = value;
    });
  }

  function clearAdminFilters() {
    resetAdminFilterControls();
    paintAdminRows();
  }

  function applyAdminChipFilter(chip) {
    resetAdminFilterControls();
    if (chip === "free") {
      const license = $("adminLicenseFilter");
      if (license) license.value = "free";
    } else if (chip === "trial") {
      const status = $("adminStatusFilter");
      if (status) status.value = "trialing";
    } else if (chip === "failed") {
      const status = $("adminStatusFilter");
      if (status) status.value = "failed";
    } else if (chip === "admin") {
      const role = $("adminRoleFilter");
      if (role) role.value = "staff";
    }
    paintAdminRows();
  }

  function paintAdminSummary(rows) {
    const el = $("adminSummary");
    if (!el) return;
    const free = rows.filter((r) => r.license === "free").length;
    const failed = rows.filter((r) => r.paymentFailed).length;
    const admins = rows.filter((r) => r.platformAdmin || r.owner).length;
    const trial = rows.filter((r) => r.status === "trialing").length;
    const license = adminSelectVal("adminLicenseFilter", "all");
    const status = adminSelectVal("adminStatusFilter", "all");
    const role = adminSelectVal("adminRoleFilter", "all");
    const q = adminFilterQuery();
    const extrasIdle =
      adminSelectVal("adminStripeFilter", "all") === "all" &&
      adminSelectVal("adminBizFilter", "all") === "all" &&
      adminSelectVal("adminUsageFilter", "all") === "all";
    let activeChip = "";
    if (!q && extrasIdle) {
      if (license === "all" && status === "all" && role === "all") activeChip = "all";
      else if (license === "free" && status === "all" && role === "all") activeChip = "free";
      else if (status === "trialing" && license === "all" && role === "all") activeChip = "trial";
      else if (status === "failed" && license === "all" && role === "all") activeChip = "failed";
      else if (role === "staff" && license === "all" && status === "all") activeChip = "admin";
    }
    el.hidden = !rows.length;
    el.innerHTML = `
      <button type="button" class="admin-chip${activeChip === "all" ? " is-on" : ""}" data-admin-chip="all"><span>Accounts</span><strong>${rows.length}</strong></button>
      <button type="button" class="admin-chip is-free${activeChip === "free" ? " is-on" : ""}" data-admin-chip="free"><span>Free use</span><strong>${free}</strong></button>
      <button type="button" class="admin-chip${activeChip === "trial" ? " is-on" : ""}" data-admin-chip="trial"><span>Trial</span><strong>${trial}</strong></button>
      <button type="button" class="admin-chip${failed ? " is-warn" : ""}${activeChip === "failed" ? " is-on" : ""}" data-admin-chip="failed"><span>Failed</span><strong>${failed}</strong></button>
      <button type="button" class="admin-chip${activeChip === "admin" ? " is-on" : ""}" data-admin-chip="admin"><span>Admins</span><strong>${admins}</strong></button>
    `;
  }

  function adminManageMenu(row) {
    const nextMode = row.license === "free" ? "stripe" : "free";
    const nextLabel = row.license === "free" ? "Switch to real billing" : "Grant free use";
    const accessLabel = row.owner ? "Owner" : row.platformAdmin ? "Remove admin" : "Make admin";
    const accessDisabled = row.owner ? " disabled" : "";
    const deleteDisabled = row.owner ? " disabled" : "";
    const stripeDisabled = row.customerId ? "" : " disabled";
    return `<details class="admin-manage">
      <summary class="admin-cog" aria-label="License actions" title="License actions">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="5" r="1.7" fill="currentColor"/><circle cx="12" cy="12" r="1.7" fill="currentColor"/><circle cx="12" cy="19" r="1.7" fill="currentColor"/></svg>
      </summary>
      <div class="admin-manage-menu" role="menu">
        <button type="button" role="menuitem" data-admin-license="${esc(row.partnerId)}" data-mode="${nextMode}">${nextLabel}</button>
        <button type="button" role="menuitem" data-admin-portal="${esc(row.partnerId)}"${stripeDisabled}>Open Stripe</button>
        <button type="button" role="menuitem" data-admin-access="${esc(row.partnerId)}" data-admin="${row.platformAdmin ? "0" : "1"}" data-admin-email="${esc(row.email || row.name || "")}"${accessDisabled}>${accessLabel}</button>
        <button type="button" role="menuitem" data-admin-copy-id="${esc(supportPartnerCode(row.partnerId))}">Copy partner ID</button>
        <button type="button" role="menuitem" data-admin-delete="${esc(row.partnerId)}" data-admin-email="${esc(row.email || row.name || "")}"${deleteDisabled}>Delete account</button>
      </div>
    </details>`;
  }

  let adminConfirmResolver = null;

  function closeAdminConfirm() {
    const modal = $("adminConfirmModal");
    if (modal) modal.hidden = true;
    document.body.classList.remove("glow-modal-open");
    const check = $("adminConfirmCheck");
    if (check) check.checked = false;
    if (adminConfirmResolver) {
      const resolve = adminConfirmResolver;
      adminConfirmResolver = null;
      resolve(false);
    }
  }

  function openAdminConfirm(opts) {
    const modal = $("adminConfirmModal");
    const title = $("adminConfirmTitle");
    const lead = $("adminConfirmLead");
    const list = $("adminConfirmList");
    const warn = $("adminConfirmWarn");
    const checkWrap = $("adminConfirmCheckWrap");
    const check = $("adminConfirmCheck");
    const checkLabel = $("adminConfirmCheckLabel");
    const okBtn = $("adminConfirmOk");
    if (!modal || !okBtn) return Promise.resolve(false);
    if (adminConfirmResolver) closeAdminConfirm();
    if (title) title.textContent = opts.title || "Confirm";
    if (lead) lead.textContent = opts.lead || "";
    if (list) {
      list.innerHTML = (opts.bullets || []).map((item) => `<li>${esc(item)}</li>`).join("");
    }
    if (warn) {
      warn.hidden = !opts.warn;
      warn.textContent = opts.warn || "";
    }
    if (checkWrap) checkWrap.hidden = !opts.requireCheck;
    if (checkLabel) checkLabel.textContent = opts.checkLabel || "I understand and want to continue";
    if (check) check.checked = false;
    okBtn.textContent = opts.confirmLabel || "Confirm";
    okBtn.classList.toggle("danger", Boolean(opts.danger));
    okBtn.disabled = Boolean(opts.requireCheck);
    modal.hidden = false;
    document.body.classList.add("glow-modal-open");
    return new Promise((resolve) => {
      adminConfirmResolver = resolve;
    });
  }

  function syncAdminConfirmOk() {
    const okBtn = $("adminConfirmOk");
    const check = $("adminConfirmCheck");
    const checkWrap = $("adminConfirmCheckWrap");
    if (!okBtn) return;
    if (checkWrap && !checkWrap.hidden && check) okBtn.disabled = !check.checked;
    else okBtn.disabled = false;
  }

  {
    const check = $("adminConfirmCheck");
    if (check) check.addEventListener("change", syncAdminConfirmOk);
    ["adminConfirmCancel", "adminConfirmClose", "adminConfirmBackdrop"].forEach((id) => {
      const el = $(id);
      if (el) el.addEventListener("click", () => closeAdminConfirm());
    });
    const okBtn = $("adminConfirmOk");
    if (okBtn) {
      okBtn.addEventListener("click", () => {
        if (okBtn.disabled) return;
        const resolve = adminConfirmResolver;
        adminConfirmResolver = null;
        const modal = $("adminConfirmModal");
        if (modal) modal.hidden = true;
        document.body.classList.remove("glow-modal-open");
        const box = $("adminConfirmCheck");
        if (box) box.checked = false;
        if (resolve) resolve(true);
      });
    }
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const modal = $("adminConfirmModal");
      if (modal && !modal.hidden) {
        e.preventDefault();
        closeAdminConfirm();
      }
    });
  }

  function paintAdminRows() {
    const status = $("adminBillStatus");
    const body = $("adminBillBody");
    if (!body) return;
    const rows = adminSortedRows(adminRowsCache.filter(adminRowMatches));
    paintAdminSummary(adminRowsCache);
    if (status) {
      const total = adminRowsCache.length;
      status.textContent = total
        ? `Showing ${rows.length} of ${total} account${total === 1 ? "" : "s"}.`
        : "No accounts yet.";
    }
    if (!rows.length) {
      body.innerHTML = `<tr class="admin-empty"><td colspan="8">${adminRowsCache.length ? "No accounts match this search." : "No accounts yet."}</td></tr>`;
      return;
    }
    body.innerHTML = rows
      .map((row) => {
        const bizList = row.businesses || [];
        const businesses = bizList.map((b) => esc(b.name || b.id)).join(", ") || "—";
        const paid = row.license === "free" ? "free use" : row.linked ? "platform $50" : "—";
        const open = `${row.businessCount ?? 0} open`;
        const devices = row.linked
          ? `${row.billableDeviceCount ?? row.deviceQuantity ?? "—"} billed · ${row.deviceCount ?? 0} enrolled`
          : `${row.deviceCount ?? 0} enrolled`;
        const invoice = row.linked ? `${billMoney(row.nextAmount)} · ${billWhen(row.nextInvoiceAt)}` : "No invoice";
        const license = row.license === "free" ? "Free use" : "Stripe";
        const code = supportPartnerCode(row.partnerId);
        const roleBits = [];
        if (row.owner) roleBits.push("Owner");
        else if (row.platformAdmin) roleBits.push("Admin");
        else roleBits.push("Partner");
        return `<tr class="${row.paymentFailed ? "is-failed" : ""}">
          <td class="lic-account">
            <strong class="lic-email" title="${esc(row.email || row.name || "Account")}">${esc(row.email || row.name || "Account")}</strong>
            <span class="lic-role">${esc(roleBits.join(" · "))}${row.name && row.name !== row.email ? ` · ${esc(row.name)}` : ""}</span>
          </td>
          <td class="lic-biz" data-label="Businesses" title="${businesses}">${businesses}</td>
          <td class="lic-usage" data-label="Usage">${esc(paid)} · ${esc(open)} · ${esc(devices)}</td>
          <td class="lic-invoice" data-label="Invoice">${esc(invoice)}</td>
          <td class="lic-id" data-label="Partner ID">
            ${code ? `<span class="lic-id-row"><code class="lic-id-code" title="${esc(code)}">${esc(code)}</code><button type="button" class="lic-id-copy" data-admin-copy-id="${esc(code)}" title="Copy partner ID">Copy</button></span>` : "—"}
          </td>
          <td class="lic-license" data-label="License"><span class="pay-flag ${row.license === "free" ? "free" : ""}">${license}</span></td>
          <td class="lic-status" data-label="Status"><span class="pay-flag ${row.paymentFailed ? "failed" : ""}" title="${esc(row.error || "")}">${esc(billStatusLabel(row))}</span>${row.status === "trialing" ? `<span class="lic-remind">${row.day10SentAt ? "Day-10 sent" : "Day-10 not sent"} · ${row.finalSentAt ? "Final sent" : "Final not sent"}</span>` : ""}</td>
          <td class="lic-actions">
            ${row.status === "trialing" && row.license !== "free" ? `<div class="lic-remind-actions">
              <button type="button" class="btn" data-admin-remind="${esc(row.partnerId)}" data-kind="day10" data-admin-email="${esc(row.email || "")}">Send day 10</button>
              <button type="button" class="btn" data-admin-remind="${esc(row.partnerId)}" data-kind="final" data-admin-email="${esc(row.email || "")}">Send final day</button>
            </div>` : ""}
            ${adminManageMenu(row)}
          </td>
        </tr>`;
      })
      .join("");
  }

  function deviceBand(enrolled) {
    const n = Math.max(0, Number(enrolled) || 0);
    if (n >= 1000) return { rate: 0.1, label: "1,000+", key: "1000" };
    if (n >= 500) return { rate: 0.15, label: "500–999", key: "500" };
    if (n >= 250) return { rate: 0.2, label: "250–499", key: "250" };
    return { rate: 0.25, label: "249 or fewer", key: "249" };
  }

  function moneyUsd(n) {
    return "$" + Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function accountQuote(row) {
    const enrolled = Math.max(0, Number(row.deviceCount) || 0);
    const band = deviceBand(enrolled);
    const comped = row.license === "free";
    const paying = !comped && row.linked && row.status === "active" && !row.paymentFailed;
    const billable = paying
      ? Math.max(0, row.billableDeviceCount != null ? Number(row.billableDeviceCount) : enrolled - 5)
      : 0;
    const deviceFee = billable * band.rate;
    const platform = paying ? 50 : 0;
    const list = 50 + Math.max(0, enrolled - 5) * band.rate;
    return { enrolled, band, comped, paying, billable, deviceFee, platform, total: platform + deviceFee, list };
  }

  function paintOwnerBoards() {
    const rows = adminRowsCache || [];
    const quotes = rows.map((row) => ({ row, q: accountQuote(row) }));
    const paying = quotes.filter((item) => item.q.paying);
    const comped = quotes.filter((item) => item.q.comped);
    const mrr = paying.reduce((sum, item) => sum + item.q.total, 0);
    const platform = paying.reduce((sum, item) => sum + item.q.platform, 0);
    const deviceFees = paying.reduce((sum, item) => sum + item.q.deviceFee, 0);
    const waived = comped.reduce((sum, item) => sum + item.q.list, 0);
    const devices = rows.reduce((sum, row) => sum + (Number(row.deviceCount) || 0), 0);
    const set = (id, value) => {
      const el = $(id);
      if (el) el.textContent = value;
    };
    set("ownMrr", moneyUsd(mrr));
    set("ownAccounts", String(rows.length));
    set("ownAccountsSub", `${paying.length} paying · ${rows.filter((r) => r.status === "trialing").length} trial · ${comped.length} free use`);
    set("ownDevices", devices.toLocaleString("en-US"));
    set("ownFree", String(comped.length));
    set("ownWaived", waived ? `${moneyUsd(waived)} list price waived` : "No free-use accounts");
    set("billPlat", moneyUsd(platform));
    set("billDev", moneyUsd(deviceFees));
    set("billWaive", moneyUsd(waived));
    set("billMrr", moneyUsd(mrr));
    const mix = $("ownMix");
    const totalMix = platform + deviceFees || 1;
    if (mix) {
      mix.innerHTML = `<i style="width:${(platform / totalMix) * 100}%"></i><b style="width:${(deviceFees / totalMix) * 100}%"></b>`;
    }
    set("ownMixText", `${moneyUsd(platform)} platform · ${moneyUsd(deviceFees)} devices`);
    const bands = [
      ["1000", "1,000+"],
      ["500", "500–999"],
      ["250", "250–499"],
      ["249", "249 or fewer"],
    ];
    const bandBox = $("ownBands");
    if (bandBox) {
      bandBox.innerHTML = bands
        .map(([key, label]) => {
          const count = quotes.filter((item) => item.q.band.key === key).length;
          return `<li><span>${label}</span><strong>${count}</strong></li>`;
        })
        .join("");
    }
    const top = $("ownTop");
    if (top) {
      const ranked = quotes.slice().sort((a, b) => b.q.total - a.q.total || b.q.enrolled - a.q.enrolled).slice(0, 8);
      top.innerHTML = ranked.length
        ? ranked
            .map(({ row, q }) => {
              const state = q.comped ? "Free use" : row.paymentFailed ? "Past due" : row.status === "trialing" ? "Trial" : row.linked ? "Active" : "No subscription";
              return `<tr><td>${esc(row.email || row.name || "Account")}</td><td>${q.enrolled.toLocaleString("en-US")}</td><td>${esc(q.band.label)}</td><td>${q.comped ? "Waived" : moneyUsd(q.total)}</td><td>${esc(state)}</td></tr>`;
            })
            .join("")
        : `<tr><td colspan="5">No partner accounts yet.</td></tr>`;
    }
    paintOwnerQuote();
  }

  function paintOwnerQuote() {
    const input = $("ownerQuote");
    const out = $("ownerQuoteOut");
    if (!input || !out) return;
    const enrolled = Math.max(0, Number(input.value) || 0);
    const band = deviceBand(enrolled);
    const billable = Math.max(0, enrolled - 5);
    const fees = billable * band.rate;
    out.textContent = `${enrolled.toLocaleString("en-US")} enrolled is the ${band.label} band at $${band.rate.toFixed(2)}. Platform $50 includes 5. Device fees ${billable.toLocaleString("en-US")} × $${band.rate.toFixed(2)} = ${moneyUsd(fees)}. Monthly total ${moneyUsd(50 + fees)}.`;
  }

  $("ownerQuote")?.addEventListener("input", paintOwnerQuote);

  function renderAdminBilling() {
    const status = $("adminBillStatus");
    if (status) status.textContent = "Loading accounts…";
    api("/api/partner/admin/billing")
      .then((data) => {
        adminRowsCache = data.accounts || [];
        paintAdminRows();
        paintOwnerBoards();
      })
      .catch((err) => {
        adminRowsCache = [];
        paintAdminSummary([]);
        paintOwnerBoards();
        if (status) status.textContent = String(err.message || err);
      });
  }

  async function renderBilling() {
    const status = $("billStatus");
    try {
      paintBilling(await api("/api/partner/billing"));
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
    }
  }

  async function refreshBizSeatGate() {
    try {
      const bill = billingCache || (await api("/api/partner/billing"));
      billingCache = bill;
      applyBizSeatGate(bill);
    } catch (_) {}
  }

  async function setBillingLicense(mode) {
    const status = $("billStatus");
    try {
      if (status) status.textContent = "Saving…";
      paintBilling(await api("/api/partner/billing/license", {
        method: "POST",
        body: JSON.stringify({ mode }),
      }));
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
    }
  }

  const billFreeOn = $("billFreeOn");
  if (billFreeOn) billFreeOn.addEventListener("click", () => setBillingLicense("free"));
  const billFreeOff = $("billFreeOff");
  if (billFreeOff) billFreeOff.addEventListener("click", () => setBillingLicense("stripe"));

  const adminBillBody = $("adminBillBody");
  function placeFixedMenu(details) {
    if (!details || !details.open) return;
    const menu =
      details.querySelector(".biz-manage-menu") ||
      details.querySelector(".admin-manage-menu");
    const summary = details.querySelector("summary");
    if (!menu || !summary) return;
    menu.style.visibility = "hidden";
    menu.style.left = "0px";
    menu.style.top = "0px";
    const rect = summary.getBoundingClientRect();
    const width = Math.max(menu.offsetWidth || 184, 184);
    const height = Math.max(menu.offsetHeight || 220, 40);
    let left = rect.right - width;
    let top = rect.bottom + 4;
    if (left < 8) left = 8;
    if (left + width > window.innerWidth - 8) left = Math.max(8, window.innerWidth - width - 8);
    if (top + height > window.innerHeight - 8) top = Math.max(8, rect.top - height - 4);
    menu.style.left = `${Math.round(left)}px`;
    menu.style.top = `${Math.round(top)}px`;
    menu.style.visibility = "";
  }
  function placeAdminMenu(details) {
    placeFixedMenu(details);
  }
  function placeOpenMenus() {
    document
      .querySelectorAll("details.biz-manage[open], details.admin-manage[open]")
      .forEach((el) => placeFixedMenu(el));
  }
  document.addEventListener(
    "toggle",
    (e) => {
      const opened = e.target.closest && e.target.closest("details.biz-manage, details.admin-manage");
      if (!opened) return;
      if (!opened.open) return;
      const root = opened.closest("#bizList, #adminBillBody, .biz-grid, .licensing-board, .admin-accounts") || document;
      root.querySelectorAll("details.biz-manage[open], details.admin-manage[open]").forEach((el) => {
        if (el !== opened) el.open = false;
      });
      placeFixedMenu(opened);
      requestAnimationFrame(() => placeFixedMenu(opened));
    },
    true
  );
  window.addEventListener("resize", placeOpenMenus);
  document.addEventListener(
    "scroll",
    (e) => {
      if (!document.querySelector("details.biz-manage[open], details.admin-manage[open]")) return;
      if (e.target && e.target.closest && e.target.closest(".biz-manage-menu, .admin-manage-menu")) return;
      placeOpenMenus();
    },
    true
  );

  async function copyText(value) {
    const text = String(value || "").trim();
    if (!text) return false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch (_) {
      return false;
    }
  }

  if (adminBillBody) {
    adminBillBody.addEventListener("click", async (e) => {
      const copyBtn = e.target.closest("[data-admin-copy-id]");
      const licenseBtn = e.target.closest("[data-admin-license]");
      const portalBtn = e.target.closest("[data-admin-portal]");
      const accessBtn = e.target.closest("[data-admin-access]");
      const deleteBtn = e.target.closest("[data-admin-delete]");
      const remindBtn = e.target.closest("[data-admin-remind]");
      if (!copyBtn && !licenseBtn && !portalBtn && !accessBtn && !deleteBtn && !remindBtn) return;
      e.preventDefault();
      const menu = e.target.closest("details.admin-manage");
      if (menu) menu.open = false;
      const status = $("adminBillStatus");
      try {
        if (copyBtn) {
          const pid = copyBtn.getAttribute("data-admin-copy-id") || "";
          const ok = await copyText(pid);
          if (status) status.textContent = ok ? `Copied partner ID ${pid}.` : "Could not copy partner ID.";
          return;
        }
        if (remindBtn) {
          const email = remindBtn.getAttribute("data-admin-email") || "this account";
          const kind = remindBtn.getAttribute("data-kind") === "final" ? "final" : "day10";
          const label = kind === "final" ? "final-day" : "day-10";
          const ok = await openAdminConfirm({
            title: `Send ${label} reminder`,
            lead: `Email the ${label} trial reminder to ${email}?`,
            bullets: [
              "The message goes to the partner email on this account.",
              "This can be sent again if the earlier automatic email was missed.",
              "Free-use accounts and paid accounts are not eligible.",
            ],
            confirmLabel: "Send reminder",
          });
          if (!ok) {
            if (status) status.textContent = "Reminder canceled.";
            return;
          }
          if (status) status.textContent = "Sending reminder…";
          await api("/api/partner/admin/trial-reminder", {
            method: "POST",
            body: JSON.stringify({
              partnerId: remindBtn.getAttribute("data-admin-remind"),
              kind,
            }),
          });
          if (status) status.textContent = `Sent the ${label} reminder to ${email}.`;
          renderAdminBilling();
          return;
        }
        if (accessBtn && !accessBtn.disabled) {
          const grant = accessBtn.getAttribute("data-admin") === "1";
          const email = accessBtn.getAttribute("data-admin-email") || "this account";
          const ok = await openAdminConfirm(
            grant
              ? {
                  title: "Grant Admin access",
                  lead: `Let ${email} open the admin portal?`,
                  bullets: [
                    "They can open the admin portal and the demo dashboard.",
                    "They can grant or revoke free-use licenses for other partners.",
                    "They can add or remove admin access for other partners (not the owner).",
                    "This does not change Stripe billing, platform fee, or trial status.",
                  ],
                  warn: "Only grant Admin to people you trust with every partner account.",
                  requireCheck: true,
                  checkLabel: `I understand ${email} will get full Admin console access`,
                  confirmLabel: "Grant Admin",
                  danger: true,
                }
              : {
                  title: "Remove Admin access",
                  lead: `Remove Admin from ${email}?`,
                  bullets: [
                    "They can no longer open the admin portal or the demo dashboard.",
                    "They keep their partner account, businesses, and billing.",
                    "You can grant Admin again later.",
                  ],
                  requireCheck: true,
                  checkLabel: `I confirm Admin should be removed from ${email}`,
                  confirmLabel: "Remove Admin",
                  danger: true,
                }
          );
          if (!ok) {
            if (status) status.textContent = "Admin change canceled.";
            return;
          }
          if (status) status.textContent = "Saving…";
          await api("/api/partner/admin/access", {
            method: "POST",
            body: JSON.stringify({
              partnerId: accessBtn.getAttribute("data-admin-access"),
              admin: grant,
              confirmed: true,
            }),
          });
          if (status) status.textContent = grant ? `Admin granted to ${email}.` : `Admin removed from ${email}.`;
          renderAdminBilling();
        } else if (deleteBtn && !deleteBtn.disabled) {
          const email = deleteBtn.getAttribute("data-admin-email") || "this account";
          const ok = await openAdminConfirm({
            title: "Delete partner account",
            lead: `Permanently remove ${email} from GlowOps Licensing?`,
            bullets: [
              "They disappear from this Licensing list and lose console access.",
              "Partner sessions and API keys for this account are revoked.",
              "Business and device records stay for audit; they are not wiped.",
              "This does not cancel or change any Stripe subscription.",
              "If this Clerk user signs in again, a partner row can come back.",
            ],
            warn: "This cannot be undone from Licensing. Owner accounts cannot be deleted.",
            requireCheck: true,
            checkLabel: `I understand I am deleting ${email}`,
            confirmLabel: "Delete account",
            danger: true,
          });
          if (!ok) {
            if (status) status.textContent = "Delete canceled.";
            return;
          }
          if (status) status.textContent = "Deleting…";
          await api("/api/partner/admin/delete", {
            method: "POST",
            body: JSON.stringify({
              partnerId: deleteBtn.getAttribute("data-admin-delete"),
              confirmed: true,
            }),
          });
          if (status) status.textContent = `Deleted ${email}.`;
          renderAdminBilling();
        } else if (licenseBtn) {
          if (status) status.textContent = "Saving…";
          await api("/api/partner/admin/billing/license", {
            method: "POST",
            body: JSON.stringify({
              partnerId: licenseBtn.getAttribute("data-admin-license"),
              mode: licenseBtn.getAttribute("data-mode"),
            }),
          });
          renderAdminBilling();
        } else if (portalBtn && !portalBtn.disabled) {
          if (status) status.textContent = "Opening Stripe…";
          const out = await api("/api/partner/admin/billing/portal", {
            method: "POST",
            body: JSON.stringify({ partnerId: portalBtn.getAttribute("data-admin-portal") }),
          });
          if (out.url) window.location.href = out.url;
        }
      } catch (err) {
        if (status) status.textContent = String(err.message || err);
      }
    });
  }

  const copyPartnerIdBtn = $("copyPartnerId");
  if (copyPartnerIdBtn) {
    copyPartnerIdBtn.addEventListener("click", async () => {
      const status = $("copyPartnerIdStatus");
      const code = supportPartnerCode(mePartnerId);
      const ok = await copyText(code);
      if (status) status.textContent = ok ? "Copied." : code ? "Could not copy." : "Sign in to see your Partner ID.";
    });
  }
  document.addEventListener("click", (e) => {
    if (e.target.closest("details.admin-manage")) return;
    document.querySelectorAll("details.admin-manage[open]").forEach((el) => {
      el.open = false;
    });
  });

  const adminSearch = $("adminSearch");
  if (adminSearch) adminSearch.addEventListener("input", () => paintAdminRows());
  [
    "adminLicenseFilter",
    "adminStatusFilter",
    "adminRoleFilter",
    "adminStripeFilter",
    "adminBizFilter",
    "adminUsageFilter",
    "adminSort",
  ].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("change", () => paintAdminRows());
  });
  const adminFilterClear = $("adminFilterClear");
  if (adminFilterClear) adminFilterClear.addEventListener("click", () => clearAdminFilters());
  const adminRefresh = $("adminRefresh");
  if (adminRefresh) adminRefresh.addEventListener("click", () => renderAdminBilling());
  $("adminSendDueReminders")?.addEventListener("click", async () => {
    const status = $("adminBillStatus");
    const ok = await openAdminConfirm({
      title: "Send due trial reminders",
      lead: "Send the day-10 and final-day trial emails that are due right now?",
      bullets: [
        "This is a manual send. Nothing goes out until you confirm.",
        "Only trial accounts inside the reminder window are emailed.",
        "An account that already received that reminder is skipped.",
        "Free-use accounts are skipped.",
      ],
      confirmLabel: "Send due trial emails",
    });
    if (!ok) {
      if (status) status.textContent = "Due reminders canceled.";
      return;
    }
    if (status) status.textContent = "Sending due reminders…";
    try {
      const out = await api("/api/partner/admin/trial-reminder", {
        method: "POST",
        body: JSON.stringify({ kind: "due" }),
      });
      if (status) {
        status.textContent = `Due reminders: ${out.sent || 0} sent, ${out.skipped || 0} skipped, ${out.failed || 0} failed.`;
      }
      renderAdminBilling();
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
    }
  });
  const adminSummary = $("adminSummary");
  if (adminSummary) {
    adminSummary.addEventListener("click", (e) => {
      const chip = e.target.closest("[data-admin-chip]");
      if (!chip) return;
      applyAdminChipFilter(chip.getAttribute("data-admin-chip") || "all");
    });
  }
  const adminFindBtn = $("adminFindBtn");
  if (adminFindBtn) {
    adminFindBtn.addEventListener("click", () => {
      setConsole("admin", "admin");
      const input = $("adminSearch");
      if (input) {
        input.focus();
        input.select();
      }
    });
  }

  const billPortal = $("billPortal");
  if (billPortal) {
    billPortal.addEventListener("click", async () => {
      const status = $("billStatus");
      try {
        if (status) status.textContent = "Opening Stripe…";
        const out = await api("/api/partner/billing/portal", { method: "POST", body: "{}" });
        if (out.url) window.location.href = out.url;
      } catch (err) {
        if (status) status.textContent = String(err.message || err);
      }
    });
  }

  const billCheckout = $("billCheckout");
  if (billCheckout) {
    billCheckout.addEventListener("click", async () => {
      const status = $("billStatus");
      try {
        if (status) status.textContent = "Opening checkout…";
        const checkoutEmail = clerkEmail() || billDisplayEmail(billingCache || {}) || "";
        const out = await api("/api/partner/billing/checkout", {
          method: "POST",
          body: JSON.stringify(checkoutEmail ? { email: checkoutEmail } : {}),
        });
        if (out.url) {
          window.location.href = out.url;
          return;
        }
        if (status) status.textContent = out.error || "Checkout is not available.";
      } catch (err) {
        const msg = String(err.message || err);
        if (/already has a glowops subscription|stripe portal/i.test(msg)) {
          try {
            const portal = await api("/api/partner/billing/portal", { method: "POST", body: "{}" });
            if (portal.url) {
              window.location.href = portal.url;
              return;
            }
          } catch (_) {}
        }
        if (status) status.textContent = msg;
      }
    });
  }

  const billAddSeat = $("billAddSeat");
  if (billAddSeat) {
    billAddSeat.hidden = true;
  }

  async function postKeepOffer(accept) {
    const status = $("billStatus");
    try {
      if (status) status.textContent = accept ? "Applying 50% first-month offer…" : "Scheduling cancel…";
      const out = await api("/api/partner/billing/keep-offer", {
        method: "POST",
        body: JSON.stringify({ accept: !!accept }),
      });
      paintBilling(out.billing || (await api("/api/partner/billing")));
      if (status && accept) status.textContent = "Offer applied. Your first paid month is 50% off.";
    } catch (err) {
      if (status) status.textContent = String(err.message || err);
      alert(String(err.message || err));
    }
  }

  const billKeepAccept = $("billKeepAccept");
  if (billKeepAccept) billKeepAccept.addEventListener("click", () => postKeepOffer(true));
  const billKeepDecline = $("billKeepDecline");
  if (billKeepDecline) {
    billKeepDecline.addEventListener("click", async () => {
      if (!(await GlowNotify.confirm("Cancel at the end of the current period? You can still take the 50% first-month offer instead."))) return;
      postKeepOffer(false);
    });
  }
  const billCancel = $("billCancel");
  if (billCancel) {
    billCancel.addEventListener("click", () => {
      const keepBox = $("billKeepOffer");
      if (keepBox) {
        keepBox.dataset.force = "1";
        keepBox.hidden = false;
        keepBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      const status = $("billStatus");
      if (status) {
        status.textContent =
          "Before you go — take 50% off your first paid month for every account and device, then full price after. Or decline to cancel at period end.";
      }
    });
  }

  let onboardBizId = "";
  let onboardBizName = "";

  function closeAccountsMenu() {
    const menu = $("accountsMenu");
    if (menu) menu.open = false;
  }

  function setOnboardStep(step) {
    const panel = $("bizOnboard");
    if (!panel) return;
    panel.querySelectorAll("[data-onboard-panel]").forEach((el) => {
      el.hidden = el.getAttribute("data-onboard-panel") !== String(step);
    });
    panel.querySelectorAll("#bizOnboardSteps [data-step]").forEach((el) => {
      const n = Number(el.getAttribute("data-step"));
      el.setAttribute("aria-current", n === step ? "step" : "false");
      el.toggleAttribute("data-done", n < step);
    });
    const title = $("bizOnboardTitle");
    if (title) {
      title.textContent =
        step === 1 ? "Add a client business" : step === 2 ? "Deploy the agent" : "Account is ready";
    }
  }

  function openOnboard(step = 1) {
    const wrap = $("bizAddWrap");
    closeAccountsMenu();
    if (wrap?.dataset.blocked === "1") {
      const st = $("addBizStatus");
      if (st && !st.textContent) st.textContent = "Complete checkout first before adding businesses.";
      return;
    }
    if (step === 1) {
      onboardBizId = "";
      onboardBizName = "";
      if ($("newBizName")) $("newBizName").value = "";
      if ($("addBizStatus")) $("addBizStatus").textContent = "";
      if ($("addBizDialogStatus")) $("addBizDialogStatus").textContent = "";
    }
    setOnboardStep(step);
    const dlg = $("bizOnboard");
    if (dlg && typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
    if (step === 1) $("newBizName")?.focus();
  }

  function closeOnboard() {
    const dlg = $("bizOnboard");
    if (dlg?.open) dlg.close();
    onboardBizId = "";
    onboardBizName = "";
  }

  $("bizOnboardOpen")?.addEventListener("click", () => openOnboard(1));
  $("bizOnboard")?.addEventListener("close", () => {
    onboardBizId = "";
    onboardBizName = "";
  });
  $("bizOnboardClose")?.addEventListener("click", closeOnboard);
  $("bizOnboardDone")?.addEventListener("click", closeOnboard);
  document.addEventListener("click", (e) => {
    const menu = $("accountsMenu");
    if (!menu?.open) return;
    if (!e.target.closest("#accountsMenu")) menu.open = false;
  });
  $("bizOnboardSkipDeploy")?.addEventListener("click", () => {
    const lede = $("bizOnboardLiveLede");
    if (lede) {
      lede.textContent = onboardBizName
        ? `${onboardBizName} is on your list. Deploy later from the row menu on Accounts.`
        : "The account is on your list. Deploy later from the row menu on Accounts.";
    }
    setOnboardStep(3);
  });
  $("bizOnboardDeploy")?.addEventListener("click", () => {
    const bizId = onboardBizId;
    closeOnboard();
    if (bizId) {
      setPView("accounts");
      openDeploy(bizId);
    } else {
      setPView("accounts");
    }
  });
  $("bizOnboardOpenBiz")?.addEventListener("click", () => {
    if (onboardBizId) {
      location.href = appFleetHref(onboardBizId);
      return;
    }
    closeOnboard();
  });

  const addBizForm = $("addBizForm");
  if (addBizForm) {
    addBizForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const st = $("addBizDialogStatus") || $("addBizStatus");
      const name = ($("newBizName")?.value || "").trim();
      if (!name) {
        if (st) st.textContent = "Name required";
        return;
      }
      if (st) st.textContent = "Creating…";
      const submitBtn = addBizForm.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;
      try {
        const created = await api("/api/partner/businesses", {
          method: "POST",
          body: JSON.stringify({ name }),
        });
        onboardBizName = created.business?.business_name || name;
        onboardBizId = created.business?.business_id || created.businessId || "";
        if (st) st.textContent = `Created ${onboardBizName}`;
        if ($("newBizName")) $("newBizName").value = "";
        const deployLede = $("bizOnboardDeployLede");
        if (deployLede) {
          deployLede.textContent = `Next: put the GlowOps agent on devices for ${onboardBizName}.`;
        }
        const liveLede = $("bizOnboardLiveLede");
        if (liveLede) {
          liveLede.textContent = `${onboardBizName} is on your list. Open it anytime for devices, people, and reports.`;
        }
        await refresh();
        renderHome();
        setOnboardStep(2);
      } catch (err) {
        if (st) st.textContent = String(err.message || err);
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  $("accountsNext")?.addEventListener("click", (e) => {
    const deployBtn = e.target.closest("[data-deploy]");
    if (deployBtn) {
      e.preventDefault();
      openDeploy(deployBtn.getAttribute("data-deploy"));
      return;
    }
    const openBtn = e.target.closest("[data-href]");
    if (openBtn) {
      e.preventDefault();
      const href = openBtn.getAttribute("data-href");
      if (href) window.location.href = href;
    }
  });

  const bizList = $("bizList");
  if (bizList) {
    async function businessDoc(id, name) {
      const [summary, devices] = await Promise.all([
        api(`/api/summary?tenant=${encodeURIComponent(id)}`),
        api(`/api/devices?tenant=${encodeURIComponent(id)}`),
      ]);
      return {
        title: name || summary.businessName || "Business",
        sections: [{ name: name || summary.businessName || "Business", summary, devices: devices.devices || [] }],
      };
    }

    async function portfolioDoc() {
      const portfolio = await api("/api/partner/portfolio");
      const sections = await Promise.all(
        (portfolio.businesses || []).map(async (b) => {
          const devices = await api(`/api/devices?tenant=${encodeURIComponent(b.businessId)}`);
          return {
            name: b.businessName || "Business",
            summary: {
              deviceCount: b.deviceCount,
              avgGlowScore: b.avgGlowScore,
              ghostCount: b.ghostCount,
              repairBeforeReplaceCount: b.repairCount,
            },
            devices: devices.devices || [],
          };
        })
      );
      return {
        title: "All businesses",
        kpis: {
          devices: portfolio.deviceCount,
          glow: portfolio.avgGlowScore,
          ghosts: portfolio.ghostCount,
          repair: portfolio.repairCount,
          kg: portfolio.manufacturingKgOnBooks,
        },
        sections,
      };
    }

    const printPortfolio = $("printPortfolio");
    const sendPortfolio = $("sendPortfolio");
    const copyQbr = $("copyQbrSummary");
    if (printPortfolio) {
      printPortfolio.addEventListener("click", async () => {
        try { GlowReport.openPrint(await withReportWatermark(await portfolioDoc())); } catch (err) { alert(String(err.message || err)); }
      });
    }
    if (sendPortfolio) {
      sendPortfolio.addEventListener("click", async () => {
        try { await GlowReport.send(await withReportWatermark(await portfolioDoc())); } catch (err) { alert(String(err.message || err)); }
      });
    }
    if (copyQbr) {
      copyQbr.addEventListener("click", async () => {
        const note = $("qbrCopyNote");
        try {
          const doc = await portfolioDoc();
          const k = doc.kpis || {};
          const lines = [
            `GLOW Ops QBR summary — ${new Date().toISOString().slice(0, 10)}`,
            `Accounts: ${businessesCache.length || (doc.sections || []).length || "—"}`,
            `Devices: ${k.devices ?? "—"}`,
            `Avg GLOW: ${k.glow ?? "—"}`,
            `Ghosts: ${k.ghosts ?? "—"} · Repair: ${k.repair ?? "—"}`,
            `Manufacturing CO₂ (kg): ${k.kg ?? "—"}`,
            "",
            "Calls (keep / repair / recycle first). Open Analytics → Print PDF for the full board pack.",
          ];
          const text = lines.join("\n");
          if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(text);
          else {
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            ta.remove();
          }
          if (note) {
            note.hidden = false;
            note.textContent = "QBR summary copied. Paste into your deck or email.";
          }
        } catch (err) {
          if (note) {
            note.hidden = false;
            note.textContent = String(err.message || err);
          } else alert(String(err.message || err));
        }
      });
    }

    async function callReport(call) {
      const base = await portfolioDoc();
      const label = call.charAt(0).toUpperCase() + call.slice(1);
      const sections = (base.sections || [])
        .map((s) => ({
          ...s,
          devices: (s.devices || []).filter(
            (d) => String(d.call_label || d.call || "").toLowerCase() === call
          ),
        }))
        .filter((s) => s.devices.length);
      return { title: `${label} across businesses`, sections };
    }

    $("pviewAnalyze")?.addEventListener("click", async (e) => {
      const callBtn = e.target.closest("[data-report-call]");
      if (callBtn) {
        const call = callBtn.getAttribute("data-report-call");
        try {
          const doc = await withReportWatermark(await callReport(call));
          if (callBtn.getAttribute("data-report-act") === "print") GlowReport.openPrint(doc);
          else await GlowReport.send(doc);
        } catch (err) {
          alert(String(err.message || err));
        }
        return;
      }
      const reportBtn = e.target.closest("[data-print], [data-send]");
      if (!reportBtn) return;
      const id = reportBtn.getAttribute("data-print") || reportBtn.getAttribute("data-send");
      const name = reportBtn.getAttribute("data-biz-name");
      try {
        const doc = await withReportWatermark(await businessDoc(id, name));
        if (reportBtn.hasAttribute("data-print")) GlowReport.openPrint(doc);
        else await GlowReport.send(doc);
      } catch (err) {
        alert(String(err.message || err));
      }
    });

    bizList.addEventListener("click", async (e) => {
      const reportBtn = e.target.closest("[data-print], [data-send]");
      if (reportBtn) {
        const id = reportBtn.getAttribute("data-print") || reportBtn.getAttribute("data-send");
        const name = reportBtn.getAttribute("data-biz-name");
        try {
          const doc = await withReportWatermark(await businessDoc(id, name));
          if (reportBtn.hasAttribute("data-print")) GlowReport.openPrint(doc);
          else await GlowReport.send(doc);
        } catch (err) {
          alert(String(err.message || err));
        }
        return;
      }
      const deployBtn = e.target.closest("[data-deploy]");
      if (deployBtn) {
        e.preventDefault();
        e.stopPropagation();
        openDeploy(deployBtn.getAttribute("data-deploy"));
        return;
      }
      const logoBtn = e.target.closest("[data-biz-logo]");
      if (logoBtn) {
        e.preventDefault();
        pendingLogoBiz = logoBtn.getAttribute("data-biz-logo") || "";
        $("bizLogoFile")?.click();
        return;
      }
      const clearLogoBtn = e.target.closest("[data-biz-logo-clear]");
      if (clearLogoBtn) {
        e.preventDefault();
        const businessId = clearLogoBtn.getAttribute("data-biz-logo-clear");
        if (!businessId) return;
        try {
          await api("/api/partner/logo", {
            method: "POST",
            body: JSON.stringify({ businessId, remove: true }),
          });
          dropLogo(businessId);
          renderBizGrid();
        } catch (err) {
          alert(String(err.message || err));
        }
        return;
      }
      const pinBtn = e.target.closest("[data-biz-pin]");
      if (pinBtn) {
        const id = pinBtn.getAttribute("data-biz-pin");
        if (pins.has(id)) pins.delete(id);
        else pins.add(id);
        localStorage.setItem("glowops.bizPins", JSON.stringify([...pins]));
        renderBizGrid();
        return;
      }
      const renameBtn = e.target.closest("[data-biz-rename]");
      if (renameBtn) {
        e.preventDefault();
        const businessId = renameBtn.getAttribute("data-biz-rename");
        const current = renameBtn.getAttribute("data-biz-name") || "";
        const next = await GlowNotify.prompt("New business name", current);
        if (next == null) return;
        const name = next.trim();
        if (!name || !businessId) return;
        try {
          await api("/api/business", {
            method: "POST",
            body: JSON.stringify({ tenantId: businessId, businessId, name }),
          });
          await refresh();
        } catch (err) {
          alert(String(err.message || err));
        }
        return;
      }
      const removeBtn = e.target.closest("[data-biz-remove]");
      if (removeBtn) {
        e.preventDefault();
        const businessId = removeBtn.getAttribute("data-biz-remove");
        const label = removeBtn.getAttribute("data-biz-name") || "this business";
        if (
          !businessId ||
          !(await GlowNotify.confirm(
            `This will deactivate the agents and remove “${label}” from GLOW Ops. Click OK to proceed.`
          ))
        ) {
          return;
        }
        try {
          const out = await api("/api/partner/businesses/unbind", {
            method: "POST",
            body: JSON.stringify({ businessId }),
          });
          if (out && out.billingError) {
            alert(`Removed, but billing did not update yet: ${out.billingError}`);
          }
          await refresh();
          renderHome();
        } catch (err) {
          alert(String(err.message || err));
        }
        return;
      }
      if (e.target.closest("a, button, summary, .biz-manage")) return;
      const line = e.target.closest("tr.biz-line, article.biz-card");
      if (!line) return;
      const href = line.getAttribute("data-href");
      if (href) location.href = href;
    });
  }

  const deployMintForm = $("deployMintForm");
  if (deployMintForm) {
    deployMintForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!deployBizId) {
        alert("Open Deploy from a client business first.");
        return;
      }
      const submitBtn = deployMintForm.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;
      try {
        const minted = await api("/api/partner/enrollment-keys", {
          method: "POST",
          body: JSON.stringify({
            businessId: deployBizId,
            ttlHours: Number($("deployTtl").value || 720),
            label: ($("deployLabel")?.value || "").trim() || "Device join",
          }),
        });
        setEnrollDashUrl(minted.dashboardUrl || dashboardUrl);
        const fresh = $("freshEnroll");
        if (fresh) fresh.hidden = false;
        $("freshJoinKey").textContent = minted.joinKey;
        $("freshJoinPass").textContent = minted.joinPassword;
        $("freshJoinExp").textContent = `Expires ${minted.expiresAt} · scope ${minted.scope} · TTL ${minted.ttlHours}h`;
        if ($("deployLabel")) $("deployLabel").value = "";
        await reloadKeys();
        await refresh();
      } catch (err) {
        alert(String(err.message || err));
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  async function copyText(value, btn) {
    const text = (value || "").trim();
    if (!text || !btn) return;
    const prev = btn.textContent;
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied";
    } catch (_) {
      btn.textContent = "Copy failed";
    }
    setTimeout(() => {
      btn.textContent = prev;
    }, 1400);
  }

  const copyEnroll = $("copyEnroll");
  if (copyEnroll) {
    copyEnroll.addEventListener("click", async () => {
      const text = [
        `Dashboard URL: ${$("freshDashUrl")?.textContent || dashboardUrl}`,
        `Join Key: ${$("freshJoinKey").textContent}`,
        `Join Password: ${$("freshJoinPass").textContent}`,
      ].join("\n");
      await copyText(text, copyEnroll);
    });
  }
  document.querySelectorAll(".secret-copy[data-copy-target]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-copy-target");
      await copyText($(id)?.textContent || "", btn);
    });
  });

  const enrollBody = $("enrollBody");
  if (enrollBody) {
    enrollBody.addEventListener("click", async (e) => {
      const deployBtn = e.target.closest("[data-deploy]");
      if (deployBtn) {
        e.preventDefault();
        e.stopPropagation();
        openDeploy(deployBtn.getAttribute("data-deploy"));
        return;
      }
      const btn = e.target.closest("[data-revoke-enroll]");
      if (!btn) return;
      if (!(await GlowNotify.confirm("Revoke this join key? Agents using it will fail closed."))) return;
      try {
        await api(
          `/api/partner/enrollment-keys/${encodeURIComponent(btn.getAttribute("data-revoke-enroll"))}/revoke`,
          { method: "POST", body: "{}" }
        );
        await refresh();
      } catch (err) {
        alert(String(err.message || err));
      }
    });
  }

  const mintForm = $("mintForm");
  if (mintForm) {
    mintForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const label = $("keyLabel").value || "MCP key";
      try {
        const minted = await api("/api/partner/mcp-keys", {
          method: "POST",
          body: JSON.stringify({ label }),
        });
        $("freshKey").hidden = false;
        $("freshKeyValue").textContent = minted.apiKey;
        $("keyLabel").value = "";
        await refresh();
      } catch (err) {
        alert(String(err.message || err));
      }
    });
  }

  const copyKey = $("copyKey");
  if (copyKey) {
    copyKey.addEventListener("click", async () => {
      const v = $("freshKeyValue").textContent;
      try {
        await navigator.clipboard.writeText(v);
        copyKey.textContent = "Copied";
      } catch (_) {
        copyKey.textContent = "Copy";
      }
    });
  }

  const keysBody = $("keysBody");
  if (keysBody) {
    keysBody.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-revoke]");
      if (!btn) return;
      if (!(await GlowNotify.confirm("Revoke this MCP key?"))) return;
      try {
        await api(`/api/partner/mcp-keys/${encodeURIComponent(btn.getAttribute("data-revoke"))}/revoke`, {
          method: "POST",
          body: "{}",
        });
        await refresh();
      } catch (err) {
        alert(String(err.message || err));
      }
    });
  }

  showLogin();
  setEnrollDashUrl(DEFAULT_DASH_URL);
  fetch("/api/config/public")
    .then((r) => (r.ok ? r.json() : null))
    .then((cfg) => {
      if (cfg?.publicUrl) setEnrollDashUrl(cfg.publicUrl);
    })
    .catch(() => {});
  initClerk().then((usedClerk) => {
    if (usedClerk) return;
    api("/api/partner/me")
      .then((data) => enterPartnerSession(data))
      .catch(() => showLogin());
  });

  const peopleBiz = $("peopleBiz");
  if (peopleBiz) {
    peopleBiz.addEventListener("change", () => renderPeople());
  }

  const inviteForm = $("inviteForm");
  if (inviteForm) {
    inviteForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const st = $("inviteStatus");
      const businessId = $("peopleBiz")?.value;
      const email = ($("inviteEmail")?.value || "").trim();
      const role = $("inviteRole")?.value || "viewer";
      if (!businessId || !email) {
        if (st) st.textContent = "Business and email required";
        return;
      }
      if (st) st.textContent = "Creating invite…";
      try {
        const invited = await api("/api/partner/invitations", {
          method: "POST",
          body: JSON.stringify({ businessId, email, role }),
        });
        const link = `${location.origin}${invited.acceptPath}`;
        if (st) st.textContent = `Invite created for ${invited.email} (${invited.role})`;
        const box = $("freshInvite");
        const code = $("freshInviteLink");
        if (box && code) {
          box.hidden = false;
          code.textContent = link;
        }
        if ($("inviteEmail")) $("inviteEmail").value = "";
        await renderPeople();
      } catch (err) {
        if (st) st.textContent = String(err.message || err);
      }
    });
  }

  const copyInvite = $("copyInvite");
  if (copyInvite) {
    copyInvite.addEventListener("click", async () => {
      const v = $("freshInviteLink")?.textContent || "";
      try {
        await navigator.clipboard.writeText(v);
        copyInvite.textContent = "Copied";
      } catch (_) {}
    });
  }

  document.addEventListener("change", async (e) => {
    const sel = e.target.closest("[data-role-partner]");
    if (!sel) return;
    const businessId = $("peopleBiz")?.value;
    const partnerId = sel.getAttribute("data-role-partner");
    const role = sel.value;
    try {
      await api("/api/partner/members/role", {
        method: "POST",
        body: JSON.stringify({ businessId, partnerId, role }),
      });
      await renderPeople();
    } catch (err) {
      alert(String(err.message || err));
      await renderPeople();
    }
  });

  document.addEventListener("click", async (e) => {
    const rm = e.target.closest("[data-revoke-member]");
    if (rm) {
      const businessId = $("peopleBiz")?.value;
      const partnerId = rm.getAttribute("data-revoke-member");
      if (!(await GlowNotify.confirm("Remove this member from the business?"))) return;
      try {
        await api("/api/partner/members/revoke", {
          method: "POST",
          body: JSON.stringify({ businessId, partnerId }),
        });
        await renderPeople();
      } catch (err) {
        alert(String(err.message || err));
      }
      return;
    }
    const ri = e.target.closest("[data-revoke-invite]");
    if (ri) {
      const businessId = $("peopleBiz")?.value;
      const id = ri.getAttribute("data-revoke-invite");
      try {
        await api(`/api/partner/invitations/${encodeURIComponent(id)}/revoke`, {
          method: "POST",
          body: JSON.stringify({ businessId }),
        });
        await renderPeople();
      } catch (err) {
        alert(String(err.message || err));
      }
    }
  });

  // ---- Quiet Command: account selection, action bar, scope switcher (visual layer) ----
  function qcSelectedRows() {
    const byId = new Map(businessesCache.map((b) => [b.business_id, b]));
    return [...qcSelected].filter((id) => byId.has(id)).map((id) => ({ id, name: byId.get(id).business_name || "Business" }));
  }

  function qcSyncActionBar() {
    const bar = $("qcActionBar");
    if (!bar) return;
    const n = qcSelected.size;
    const onList = $("pviewHome")?.dataset.active === "true" || $("pviewBiz")?.dataset.active === "true";
    bar.hidden = !(n > 0 && onList);
    if ($("qcSelCount")) $("qcSelCount").textContent = n;
    if ($("qcSelNoun")) $("qcSelNoun").textContent = n === 1 ? "account selected" : "accounts selected";
    const one = n === 1 ? [...qcSelected][0] : null;
    const deployable = one && (bizRows.find((r) => r.businessId === one)?.canDeploy !== false);
    bar.querySelectorAll("[data-qc-act]").forEach((btn) => {
      const act = btn.getAttribute("data-qc-act");
      if (act === "clear") btn.disabled = n === 0;
      else if (act === "open") btn.disabled = n !== 1;
      else if (act === "deploy") btn.disabled = !deployable;
      else btn.disabled = n === 0;
    });
  }

  function qcSetSelected(id, on) {
    if (on) qcSelected.add(id);
    else qcSelected.delete(id);
    document.querySelectorAll(`[data-qc-account="${CSS.escape(id)}"]`).forEach((card) => {
      card.dataset.selected = on ? "true" : "false";
      card.querySelector("[data-qc-toggle]")?.setAttribute("aria-pressed", on ? "true" : "false");
    });
    qcSyncActionBar();
  }

  function qcClearSelection() {
    [...qcSelected].forEach((id) => qcSetSelected(id, false));
  }

  async function qcSelectionDoc() {
    const rows = qcSelectedRows();
    const sections = await Promise.all(
      rows.map(async (r) => {
        const [summary, devices] = await Promise.all([
          api(`/api/summary?tenant=${encodeURIComponent(r.id)}`),
          api(`/api/devices?tenant=${encodeURIComponent(r.id)}`),
        ]);
        return { name: r.name || summary.businessName || "Business", summary, devices: devices.devices || [] };
      })
    );
    return { title: sections.length === 1 ? sections[0].name : `${sections.length} businesses`, sections };
  }

  const homeView = $("pviewHome");
  if (homeView) {
    homeView.addEventListener("click", (e) => {
      if (e.target.closest("[data-qc-retry-home]")) renderHome();
    });
  }

  const qcBar = $("qcActionBar");
  if (qcBar) {
    qcBar.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-qc-act]");
      if (!btn || btn.disabled) return;
      const act = btn.getAttribute("data-qc-act");
      if (act === "clear") {
        qcClearSelection();
        return;
      }
      const rows = qcSelectedRows();
      if (!rows.length) return;
      if (act === "open" && rows.length === 1) {
        location.href = appFleetHref(rows[0].id);
        return;
      }
      if (act === "deploy" && rows.length === 1) {
        e.preventDefault();
        openDeploy(rows[0].id);
        return;
      }
      if (act === "print" || act === "send") {
        const label = btn.textContent;
        btn.disabled = true;
        btn.textContent = "Preparing…";
        try {
          const doc = await withReportWatermark(await qcSelectionDoc());
          if (act === "print") GlowReport.openPrint(doc);
          else await GlowReport.send(doc);
        } catch (err) {
          alert(String(err.message || err));
        } finally {
          btn.textContent = label;
          qcSyncActionBar();
        }
      }
    });
  }

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-pview]")) qcSyncActionBar();
  });

  function openGlowInfo(which) {
    const modal = $("glowInfoModal");
    if (!modal) return;
    const kind = which === "op" ? "op" : "score";
    const title = $("glowInfoTitle");
    if (title) title.textContent = kind === "op" ? "GLOW OP" : "GLOW Score";
    modal.querySelectorAll("[data-glow-panel]").forEach((el) => {
      el.hidden = el.getAttribute("data-glow-panel") !== kind;
    });
    modal.hidden = false;
    document.body.classList.add("glow-modal-open");
    $("glowInfoClose")?.focus();
  }

  function closeGlowInfo() {
    const modal = $("glowInfoModal");
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.classList.remove("glow-modal-open");
  }

  document.addEventListener("click", (e) => {
    if (e.target.closest(".glow-info")) {
      e.preventDefault();
      openGlowInfo(e.target.closest(".glow-info").getAttribute("data-glow-info"));
      return;
    }
    if (e.target.closest("#glowInfoClose") || e.target.closest("#glowInfoBackdrop")) closeGlowInfo();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeGlowInfo();
  });

  if (window.GlowQC) {
    GlowQC.init({
      enabled: () => document.body.classList.contains("is-authed"),
      load: async () => {
        await logosReady;
        try {
          const biz = await api("/api/partner/businesses");
          businessesCache = biz.businesses || [];
        } catch (_) {}
        const rows = new Map(bizRows.map((r) => [r.businessId, r]));
        return [
          {
            scope: "global",
            id: "",
            name: "Partner console",
            meta: `${businessesCache.length} ${businessesCache.length === 1 ? "account" : "accounts"}`,
            current: true,
          },
          ...businessesCache.map((b) => {
            const r = rows.get(b.business_id) || {};
            const meta =
              r.loading || r.deviceCount == null
                ? "Customer level"
                : `${r.deviceCount} devices · last check-in ${sinceText(r.lastCheckIn)}`;
            return {
              scope: "account",
              id: b.business_id,
              name: b.business_name || "Business",
              meta,
              logo: accountLogos.get(b.business_id) || "",
            };
          }),
        ];
      },
      onSelect: (it) => {
        if (it.scope === "global") {
          if (portalKind() !== "admin") setPView(lastAccountView || "overview");
          qcSyncActionBar();
          return;
        }
        qcClearSelection();
        GlowQC.setScope({ scope: "account", name: it.name, kicker: "Opening customer level" });
        location.href = appFleetHref(it.id);
      },
    });
  }

  function setHelpOpen(open) {
    const panel = $("glowHelpPanel");
    const fab = $("glowHelpOpen");
    if (!panel || !fab) return;
    panel.hidden = !open;
    fab.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      const email = $("glowHelpEmail");
      if (email && !email.value) {
        email.value =
          clerkEmail() ||
          String(($("sideUserName") && $("sideUserName").textContent) || "").trim() ||
          "";
      }
    }
  }

  function showHelpTab(which) {
    const faq = which !== "contact";
    const faqPanel = $("glowHelpFaq");
    const contactPanel = $("glowHelpContact");
    const tabFaq = $("glowHelpTabFaq");
    const tabContact = $("glowHelpTabContact");
    if (faqPanel) faqPanel.hidden = !faq;
    if (contactPanel) contactPanel.hidden = faq;
    if (tabFaq) tabFaq.setAttribute("aria-selected", faq ? "true" : "false");
    if (tabContact) tabContact.setAttribute("aria-selected", faq ? "false" : "true");
  }

  let assistantMessages = [];

  function assistantAnswer(question) {
    const p = portfolioCache || {};
    const q = String(question || "").toLowerCase();
    const accounts = Number(p.businessCount != null ? p.businessCount : businessesCache.length || 0);
    const devices = Number(p.deviceCount || 0);
    const glow = p.avgGlowScore == null || p.avgGlowScore === "" ? "—" : p.avgGlowScore;
    const risk = Number(p.atRiskCount != null ? p.atRiskCount : (p.atRisk || []).length || 0);
    const healthy = p.healthyCount != null ? Number(p.healthyCount) : Math.max(0, devices - risk);
    const empty = bizRows.filter((r) => !r.loading && Number(r.deviceCount || 0) === 0);
    if (/glow score|what is glow|g l o w score/.test(q)) {
      return "GLOW Score runs from 0 to 100 for one device. 60 to 100 is in good shape, 40 to 59 needs attention, and 0 to 39 means act. The call next to it is keep, repair, redeploy, refresh, recycle, or ghost.";
    }
    if (/glow op|carbon|water/.test(q)) {
      return "GLOW OP is the carbon and water that call avoids. Keeping a laptop avoids about 300 kg CO₂e and 50,000 gallons. A repair still buys one part. A new device avoids nothing.";
    }
    if (/risk|repair|ghost/.test(q)) {
      return risk
        ? `${risk} enrolled device${risk === 1 ? "" : "s"} ${risk === 1 ? "is" : "are"} at risk across ${accounts} account${accounts === 1 ? "" : "s"}. Open Overview and read the At risk panel.`
        : `Nothing is flagged at risk. ${healthy} device${healthy === 1 ? "" : "s"} look healthy.`;
    }
    if (/deploy|join key|intune/.test(q)) {
      return empty.length
        ? `${empty[0].businessName} has no devices yet. Open Deployments, or Deploy on that account, and mint a join key.`
        : "Every account already has at least one device. Deployments is where you mint or revoke join keys.";
    }
    if (/account|business|device|how many|portfolio|overview/.test(q)) {
      return `This portfolio has ${accounts} account${accounts === 1 ? "" : "s"} and ${devices} enrolled device${devices === 1 ? "" : "s"}. Average GLOW is ${glow}. ${healthy} are healthy and ${risk} are at risk.`;
    }
    return `I answer from this portfolio, not from a general model. You have ${accounts} account${accounts === 1 ? "" : "s"}, ${devices} devices, average GLOW ${glow}, and ${risk} at risk. Ask about risk, deploy, GLOW Score, or GLOW OP.`;
  }

  let assistantThinking = false;

  function paintAssistantLog() {
    const log = $("assistantLog");
    if (!log) return;
    if (!assistantMessages.length && !assistantThinking) {
      const prompts = [
        { k: "Overview", t: "Portfolio health summary", q: "Give me a summary of my accounts, devices, and average GLOW Score." },
        { k: "Risk", t: "Devices needing attention", q: "Which accounts or devices are at risk right now?" },
        { k: "Impact", t: "Carbon & water avoided", q: "How much GLOW OP carbon and water have we saved?" },
        { k: "Deploy", t: "What to deploy next", q: "What should I deploy next across my businesses?" },
        { k: "Scoring", t: "Explain GLOW Score", q: "How is the GLOW Score calculated for my devices?" },
        { k: "Accounts", t: "Compare my businesses", q: "How many accounts and devices are currently enrolled?" }
      ];
      log.innerHTML =
        `<div class="sky-ai-welcome">` +
          `<div class="sky-ai-badge"><span class="sky-ai-dot"></span>GLOW Ops Portfolio AI</div>` +
          `<h3>What would you like to know about your fleet?</h3>` +
          `<p>Ask about accounts, GLOW Score, repair risk, carbon &amp; water savings, or deployment next steps.</p>` +
          `<div class="sky-prompt-grid">` +
            prompts.map((p) =>
              `<button type="button" class="sky-prompt-card" data-q="${esc(p.q)}">` +
                `<span>${esc(p.k)}</span><strong>${esc(p.t)}</strong>` +
              `</button>`
            ).join("") +
          `</div>` +
        `</div>`;
      return;
    }
    let html = assistantMessages
      .map((m) =>
        m.role === "user"
          ? `<div class="sky-bubble">${esc(m.text)}</div>`
          : `<div class="sky-reply"><p>${esc(m.text)}</p></div>`
      )
      .join("");
    if (assistantThinking) {
      html += `<div class="sky-reply sky-reply-typing" aria-label="Thinking"><i></i><i></i><i></i></div>`;
    }
    log.innerHTML = html;
    log.scrollTop = log.scrollHeight;
  }

  function submitAssistantQuery(rawText) {
    const text = String(rawText || "").trim();
    if (!text || assistantThinking) return;
    assistantMessages.push({ role: "user", text });
    assistantThinking = true;
    renderAssistant();
    const delay = 700 + Math.floor(Math.random() * 450);
    setTimeout(() => {
      assistantThinking = false;
      assistantMessages.push({ role: "assistant", text: assistantAnswer(text) });
      renderAssistant();
    }, delay);
  }

  function paintAssistantHistory() {
    const box = $("assistantHistory");
    if (!box) return;
    const titles = assistantMessages.filter((m) => m.role === "user").slice(-6).reverse();
    box.innerHTML = titles.length
      ? `<p class="sky-assist-label">Today</p>` +
        titles
          .map(
            (m) =>
              `<button type="button" class="sky-assist-item">${esc(m.text.length > 28 ? m.text.slice(0, 28) + "…" : m.text)}</button>`
          )
          .join("")
      : "";
  }

  function renderAssistant() {
    paintAssistantLog();
    paintAssistantHistory();
    $("assistantInput")?.focus();
  }

  $("assistantForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("assistantInput");
    const text = String(input?.value || "").trim();
    if (!text) return;
    if (input) input.value = "";
    submitAssistantQuery(text);
  });
  $("assistantLog")?.addEventListener("click", (e) => {
    const card = e.target.closest(".sky-prompt-card");
    if (!card) return;
    submitAssistantQuery(card.getAttribute("data-q") || "");
  });
  $("trialReminderBilling")?.addEventListener("click", () => {
    const navBill = document.querySelector('[data-pview="billing"]');
    if (navBill) navBill.click();
  });
  $("trialReminderDismiss")?.addEventListener("click", () => {
    const banner = $("trialReminderBanner");
    if (!banner) return;
    try {
      sessionStorage.setItem(
        "glowops-trial-banner",
        `${banner.dataset.trialEnd || ""}:${banner.dataset.stage || ""}`
      );
    } catch (e) {}
    banner.hidden = true;
  });
  $("assistantNew")?.addEventListener("click", () => {
    assistantThinking = false;
    assistantMessages = [];
    renderAssistant();
  });
})();
