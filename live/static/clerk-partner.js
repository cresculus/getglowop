/** Shared Clerk bootstrap for Partner sign-in / sign-up / dashboard. */
(function (global) {
  // After auth, land on the partner console.
  const AFTER = "/partner/";
  const SIGN_IN = "/partner/sign-in";
  const SIGN_UP = "/partner/sign-up";
  const SSO_CB = "/partner/sso-callback";

  function safeAppPath(raw) {
    const next = String(raw || "");
    if (!next.startsWith("/") || next.startsWith("//")) return "";
    if (
      next.startsWith("/partner") ||
      next.startsWith("/app") ||
      next.startsWith("/admin") ||
      next.startsWith("/demo")
    ) {
      return next;
    }
    return "";
  }

  function redirectTarget() {
    try {
      return safeAppPath(new URLSearchParams(global.location.search).get("next")) || AFTER;
    } catch (_) {
      return AFTER;
    }
  }

  function cleanKey(pk) {
    return String(pk || "")
      .trim()
      .replace(/^["']|["']$/g, "");
  }

  function frontendHostFromPk(pk) {
    try {
      const raw = pk.replace(/^pk_test_/, "").replace(/^pk_live_/, "");
      const pad = "=".repeat((4 - (raw.length % 4)) % 4);
      let host = atob(raw + pad).replace(/\$$/, "").trim();
      if (!host) return null;
      if (!/^https?:/i.test(host)) host = "https://" + host;
      return host.replace(/\/$/, "");
    } catch (_) {
      return null;
    }
  }

  async function fetchPublicConfig() {
    const res = await fetch("/api/config/public?v=" + Date.now(), {
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!res.ok) throw new Error("config unavailable");
    return res.json();
  }

  function loadScriptTag(src, attrs) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.async = true;
      s.crossOrigin = "anonymous";
      s.src = src;
      s.dataset.glowClerk = "1";
      if (attrs) {
        Object.keys(attrs).forEach((k) => s.setAttribute(k, attrs[k]));
      }
      s.onload = () => resolve(s);
      s.onerror = () => reject(new Error("script failed: " + src));
      document.head.appendChild(s);
    });
  }

  async function loadFirstOk(urls, attrs) {
    let lastErr = null;
    for (const src of urls) {
      if (!src) continue;
      try {
        await loadScriptTag(src, attrs);
        return src;
      } catch (err) {
        lastErr = err;
      }
    }
    throw lastErr || new Error("script failed to load");
  }

  async function loadClerkScript(pk) {
    if (global.__glowClerkReady) return;

    document.querySelectorAll("script[data-glow-clerk]").forEach((el) => el.remove());

    const host = frontendHostFromPk(pk);
    // clerk-js@6 needs @clerk/ui@1 for mountSignIn; min clerk-js 6.42.3 for new Clerk apps.
    await loadFirstOk(
      [
        host ? host + "/npm/@clerk/ui@1/dist/ui.browser.js" : null,
        "https://cdn.jsdelivr.net/npm/@clerk/ui@1/dist/ui.browser.js",
      ],
      null
    );
    await loadFirstOk(
      [
        host ? host + "/npm/@clerk/clerk-js@6/dist/clerk.browser.js" : null,
        "https://cdn.jsdelivr.net/npm/@clerk/clerk-js@6/dist/clerk.browser.js",
      ],
      { "data-clerk-publishable-key": pk }
    );
    await new Promise((r) => setTimeout(r, 0));
    if (!global.Clerk) throw new Error("Clerk global missing after script load");
  }

  function isDarkTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  async function createClerk(publishableKey) {
    const pk = cleanKey(publishableKey);
    if (!pk || !pk.startsWith("pk_")) {
      throw new Error("Missing publishableKey from /api/config/public");
    }
    await loadClerkScript(pk);
    const C = global.Clerk;
    if (!C) throw new Error("Clerk global missing after script load");

    const land = redirectTarget();
    const loadOpts = {
      appearance: glowAppearance({ dark: false }),
      signInUrl: SIGN_IN,
      signUpUrl: SIGN_UP,
      afterSignInUrl: land,
      afterSignUpUrl: land,
    };
    if (global.__internal_ClerkUICtor) {
      loadOpts.ui = { ClerkUI: global.__internal_ClerkUICtor };
    }

    if (typeof C.load === "function" && typeof C.mountSignIn === "function") {
      await C.load(loadOpts);
      global.__glowClerk = C;
      global.__glowClerkReady = true;
      return C;
    }
    if (typeof C === "function") {
      const clerk = new C(pk);
      await clerk.load(loadOpts);
      global.__glowClerk = clerk;
      global.__glowClerkReady = true;
      return clerk;
    }
    throw new Error("Unexpected Clerk global shape: " + typeof C);
  }

  async function sessionToken(clerk) {
    if (!clerk?.session) return null;
    return clerk.session.getToken();
  }

  function glowAppearance(opts) {
    const dark = !!(opts && opts.dark);
    const variables = dark
      ? {
          colorPrimary: "#bff747",
          colorBackground: "#17262c",
          colorInputBackground: "#121c21",
          colorInputText: "#e7f1f4",
          colorText: "#e7f1f4",
          colorTextSecondary: "#9eb0b6",
          colorNeutral: "#e7f1f4",
          colorDanger: "#f07167",
          colorSuccess: "#bff747",
          colorWarning: "#e6b84d",
          colorMutedForeground: "#9eb0b6",
          colorForeground: "#e7f1f4",
          borderRadius: "10px",
          fontFamily: '"Archivo", system-ui, sans-serif',
          fontFamilyButtons: '"Archivo", system-ui, sans-serif',
          fontWeight: { normal: 400, medium: 500, bold: 600 },
        }
      : {
          colorPrimary: "#14180f",
          colorBackground: "#ffffff",
          colorInputBackground: "#f1f3ed",
          colorInputText: "#14180f",
          colorText: "#14180f",
          colorTextSecondary: "#697160",
          colorDanger: "#c43c2c",
          borderRadius: "10px",
          fontFamily: '"Archivo", system-ui, sans-serif',
          fontFamilyButtons: '"Archivo", system-ui, sans-serif',
          fontWeight: { normal: 400, medium: 500, bold: 600 },
        };

    const cardSurface = dark ? "#17262c" : "#ffffff";
    const cardBorder = dark ? "1px solid rgba(231, 241, 244, 0.14)" : "1px solid rgba(20, 24, 15, 0.08)";
    const controlBorder = dark ? "1px solid rgba(231, 241, 244, 0.18)" : "1px solid rgba(20, 24, 15, 0.16)";

    return {
      layout: {
        socialButtonsPlacement: "top",
        socialButtonsVariant: "blockButton",
        showOptionalFields: false,
        logoImageUrl: "https://getglowop.com/glowops-mark.png",
        logoLinkUrl: "/partner/",
        logoPlacement: "inside",
      },
      variables,
      elements: {
        rootBox: { width: "100%" },
        cardBox: {
          width: "100%",
          boxShadow: dark
            ? "0 18px 40px rgba(0, 0, 0, 0.45), 0 1px 2px rgba(0, 0, 0, 0.35)"
            : "0 18px 40px rgba(18, 22, 15, 0.08), 0 1px 2px rgba(18, 22, 15, 0.04)",
          borderRadius: "16px",
        },
        card: {
          boxShadow: "none",
          border: cardBorder,
          borderRadius: "16px",
          padding: "1.35rem 1.25rem 1.1rem",
          background: cardSurface,
          color: dark ? "#e7f1f4" : "#14180f",
        },
        headerTitle: {
          fontSize: "1.35rem",
          fontWeight: "650",
          textTransform: "none",
          letterSpacing: "-0.03em",
          color: dark ? "#e7f1f4" : "#14180f",
        },
        headerSubtitle: { display: "none" },
        logoBox: { justifyContent: "center", marginBottom: "0.35rem" },
        logoImage: { height: "32px", width: "auto" },
        socialButtonsBlockButton: {
          border: controlBorder,
          borderRadius: "8px",
          boxShadow: "none",
          fontWeight: "500",
          minHeight: "42px",
          background: dark ? "#121c21" : "#ffffff",
          color: dark ? "#e7f1f4" : "#14180f",
        },
        formFieldInput: {
          border: controlBorder,
          borderRadius: "8px",
          minHeight: "42px",
          boxShadow: "none",
          background: dark ? "#121c21" : "#f1f3ed",
          color: dark ? "#e7f1f4" : "#14180f",
        },
        /* Password-reset "Sign out of all other devices" — do not inherit text-input minHeight. */
        formFieldInput__checkbox: {
          width: "1.05rem",
          height: "1.05rem",
          minHeight: "1.05rem",
          minWidth: "1.05rem",
          margin: "0",
          padding: "0",
          borderRadius: "4px",
          boxShadow: "none",
          accentColor: dark ? "#bff747" : "#14180f",
        },
        checkbox: {
          width: "1.05rem",
          height: "1.05rem",
          minHeight: "1.05rem",
          minWidth: "1.05rem",
        },
        formFieldCheckboxRow: {
          display: "flex",
          alignItems: "center",
          gap: "0.55rem",
        },
        formFieldLabelRow: {
          marginBottom: "0",
        },
        formButtonPrimary: {
          backgroundColor: "#bff747",
          color: "#14180f",
          border: "0",
          borderRadius: "8px",
          boxShadow: "none",
          fontWeight: "650",
          textTransform: "none",
          letterSpacing: "0",
          minHeight: "44px",
        },
        footer: {
          background: "transparent",
          borderTop: "0",
        },
        footerActionLink: { color: dark ? "#bff747" : "#14180f", fontWeight: "600" },
        dividerLine: { background: dark ? "rgba(231, 241, 244, 0.12)" : "rgba(20, 24, 15, 0.10)" },
        dividerText: {
          color: dark ? "#9eb0b6" : "#697160",
          fontFamily: '"Archivo", system-ui, sans-serif',
          fontSize: "0.75rem",
        },
        userButtonPopoverCard: {
          background: cardSurface,
          border: cardBorder,
          boxShadow: dark
            ? "0 18px 40px rgba(0, 0, 0, 0.5)"
            : "0 18px 40px rgba(18, 22, 15, 0.12)",
          color: dark ? "#e7f1f4" : "#14180f",
        },
        userButtonPopoverMain: {
          background: cardSurface,
          color: dark ? "#e7f1f4" : "#14180f",
        },
        userButtonPopoverActionButton: {
          color: dark ? "#e7f1f4" : "#14180f",
        },
        userButtonPopoverActionButtonText: {
          color: dark ? "#e7f1f4" : "#14180f",
        },
        userButtonPopoverFooter: {
          background: dark ? "#121c21" : "#f7f8f4",
          borderTop: cardBorder,
        },
        userPreviewMainIdentifier: { color: dark ? "#e7f1f4" : "#14180f" },
        userPreviewSecondaryIdentifier: { color: dark ? "#9eb0b6" : "#697160" },
      },
    };
  }

  function mountOpts(extra) {
    return Object.assign(
      {
        forceRedirectUrl: AFTER,
        fallbackRedirectUrl: AFTER,
        appearance: glowAppearance({ dark: false }),
      },
      extra || {}
    );
  }

  function mountSignIn(clerk, el) {
    const land = redirectTarget();
    clerk.mountSignIn(
      el,
      mountOpts({
        routing: "path",
        path: SIGN_IN,
        signUpUrl: SIGN_UP,
        forceRedirectUrl: land,
        fallbackRedirectUrl: land,
      })
    );
  }

  function mountSignUp(clerk, el) {
    clerk.mountSignUp(
      el,
      mountOpts({
        routing: "path",
        path: SIGN_UP,
        signInUrl: SIGN_IN,
      })
    );
  }

  const userButtonMounts = [];

  /** Clerk UserButton (Cresculus-style): avatar → Manage account / Sign out. */
  function mountUserButton(clerk, el) {
    if (!el || !clerk || typeof clerk.mountUserButton !== "function") return;
    el.hidden = false;
    const appearance = glowAppearance({ dark: isDarkTheme() });
    // Sign-in cards want a full-width root. The rail avatar must stay 34px,
    // or the photo and the name sit with a hole between them.
    appearance.elements = Object.assign({}, appearance.elements, {
      rootBox: { width: "34px", height: "34px", minWidth: "34px" },
      userButtonTrigger: { width: "34px", height: "34px", minHeight: "34px", padding: "0" },
      userButtonBox: { width: "34px", height: "34px" },
      userButtonAvatarBox: { width: "34px", height: "34px" },
      avatarBox: { width: "34px", height: "34px" },
    });
    if (typeof clerk.unmountUserButton === "function") {
      try {
        clerk.unmountUserButton(el);
      } catch (_) {}
    } else {
      el.innerHTML = "";
    }
    clerk.mountUserButton(el, {
      afterSignOutUrl: SIGN_IN,
      appearance: appearance,
      userProfileMode: "modal",
      userProfileProps: {
        appearance: glowAppearance({ dark: isDarkTheme() }),
      },
    });
    if (!userButtonMounts.some((m) => m.el === el)) {
      userButtonMounts.push({ clerk, el });
    }
  }

  function remountUserButtons() {
    userButtonMounts.slice().forEach(({ clerk, el }) => {
      if (!el || !el.isConnected) return;
      mountUserButton(clerk, el);
    });
  }

  document.addEventListener("glowops:scheme", remountUserButtons);

  /** Prefer redirect over popup for Google/Microsoft (popups often look like a no-op). */
  async function oauthRedirect(clerk, strategy) {
    const origin = window.location.origin;
    if (typeof clerk.authenticateWithRedirect === "function") {
      await clerk.authenticateWithRedirect({
        strategy,
        redirectUrl: origin + SSO_CB,
        redirectUrlComplete: origin + AFTER,
      });
      return;
    }
    // Fallback: navigate to dedicated sign-in (Clerk social buttons)
    window.location.href = SIGN_IN;
  }

  global.GlowClerkPartner = {
    AFTER,
    SIGN_IN,
    SIGN_UP,
    SSO_CB,
    fetchPublicConfig,
    createClerk,
    sessionToken,
    mountSignIn,
    mountSignUp,
    mountUserButton,
    remountUserButtons,
    oauthRedirect,
  };
})(window);
