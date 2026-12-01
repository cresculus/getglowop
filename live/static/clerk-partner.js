/** Shared Clerk bootstrap for Partner sign-in / sign-up / dashboard. */
(function (global) {
  // After auth, land on the empty fleet dashboard — not Partner chrome, not demo data.
  const AFTER = "/app/?from=partner&view=fleet";
  const SIGN_IN = "/partner/sign-in";
  const SIGN_UP = "/partner/sign-up";
  const SSO_CB = "/partner/sso-callback";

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

  async function createClerk(publishableKey) {
    const pk = cleanKey(publishableKey);
    if (!pk || !pk.startsWith("pk_")) {
      throw new Error("Missing publishableKey from /api/config/public");
    }
    await loadClerkScript(pk);
    const C = global.Clerk;
    if (!C) throw new Error("Clerk global missing after script load");

    const loadOpts = {
      appearance: glowAppearance(),
      signInUrl: SIGN_IN,
      signUpUrl: SIGN_UP,
      afterSignInUrl: AFTER,
      afterSignUpUrl: AFTER,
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

  function glowAppearance() {
    return {
      layout: {
        socialButtonsPlacement: "top",
        socialButtonsVariant: "blockButton",
        showOptionalFields: false,
        logoImageUrl: "https://getglowop.com/glowops-mark.png",
        logoLinkUrl: "/partner/",
        logoPlacement: "inside",
      },
      variables: {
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
      },
      elements: {
        rootBox: { width: "100%" },
        cardBox: {
          width: "100%",
          boxShadow: "0 18px 40px rgba(18, 22, 15, 0.08), 0 1px 2px rgba(18, 22, 15, 0.04)",
          borderRadius: "16px",
        },
        card: {
          boxShadow: "none",
          border: "1px solid rgba(20, 24, 15, 0.08)",
          borderRadius: "16px",
          padding: "1.35rem 1.25rem 1.1rem",
          background: "#ffffff",
        },
        headerTitle: {
          fontSize: "1.35rem",
          fontWeight: "650",
          textTransform: "none",
          letterSpacing: "-0.03em",
        },
        headerSubtitle: { display: "none" },
        logoBox: { justifyContent: "center", marginBottom: "0.35rem" },
        logoImage: { height: "32px", width: "auto" },
        socialButtonsBlockButton: {
          border: "1px solid rgba(20, 24, 15, 0.16)",
          borderRadius: "8px",
          boxShadow: "none",
          fontWeight: "500",
          minHeight: "42px",
        },
        formFieldInput: {
          border: "1px solid rgba(20, 24, 15, 0.16)",
          borderRadius: "8px",
          minHeight: "42px",
          boxShadow: "none",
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
        footerActionLink: { color: "#14180f", fontWeight: "600" },
        dividerLine: { background: "rgba(20, 24, 15, 0.10)" },
        dividerText: {
          color: "#697160",
          fontFamily: '"Archivo", system-ui, sans-serif',
          fontSize: "0.75rem",
        },
      },
    };
  }

  function mountOpts(extra) {
    return Object.assign(
      {
        forceRedirectUrl: AFTER,
        fallbackRedirectUrl: AFTER,
        appearance: glowAppearance(),
      },
      extra || {}
    );
  }

  function mountSignIn(clerk, el) {
    clerk.mountSignIn(
      el,
      mountOpts({
        routing: "path",
        path: SIGN_IN,
        signUpUrl: SIGN_UP,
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

  /** Clerk UserButton (Cresculus-style): avatar → Manage account / Sign out. */
  function mountUserButton(clerk, el) {
    if (!el || !clerk || typeof clerk.mountUserButton !== "function") return;
    el.hidden = false;
    const appearance = glowAppearance();
    // Sign-in cards want a full-width root. The rail avatar must stay 34px,
    // or the photo and the name sit with a hole between them.
    appearance.elements = Object.assign({}, appearance.elements, {
      rootBox: { width: "34px", height: "34px", minWidth: "34px" },
      userButtonTrigger: { width: "34px", height: "34px", minHeight: "34px", padding: "0" },
      userButtonBox: { width: "34px", height: "34px" },
      userButtonAvatarBox: { width: "34px", height: "34px" },
      avatarBox: { width: "34px", height: "34px" },
    });
    clerk.mountUserButton(el, {
      afterSignOutUrl: SIGN_IN,
      appearance: appearance,
      userProfileMode: "modal",
    });
  }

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
    oauthRedirect,
  };
})(window);
