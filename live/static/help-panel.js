(() => {
  const $ = (id) => document.getElementById(id);

  function replyEmail() {
    try {
      const clerk = window.__glowClerk;
      return (
        clerk?.user?.primaryEmailAddress?.emailAddress ||
        clerk?.user?.emailAddresses?.[0]?.emailAddress ||
        String(($("sideUserName") && $("sideUserName").textContent) || "").trim() ||
        ""
      );
    } catch (_) {
      return "";
    }
  }

  function pageTitle() {
    return ($("qcPageTitle") && $("qcPageTitle").textContent) || document.title || "";
  }

  async function authHeaders() {
    const headers = { Accept: "application/json", "Content-Type": "application/json" };
    try {
      const token = await window.__glowClerk?.session?.getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
    } catch (_) {}
    const params = new URLSearchParams(location.search);
    if ((location.pathname || "").replace(/\/+$/, "") === "/demo" || params.get("console") === "demo") {
      headers["X-Glow-Console"] = "demo";
    }
    return headers;
  }

  function setHelpOpen(open) {
    const panel = $("glowHelpPanel");
    const fab = $("glowHelpOpen");
    const sideBtn = $("skyHelpBtn");
    if (!panel) return;
    panel.hidden = !open;
    if (fab) fab.setAttribute("aria-expanded", open ? "true" : "false");
    if (sideBtn) sideBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      showHelpView("home");
      const email = replyEmail();
      ["glowHelpEmail", "glowHelpFeatureEmail"].forEach((id) => {
        const el = $(id);
        if (el && !el.value && email && email.includes("@")) el.value = email;
      });
    }
  }

  function showHelpView(which) {
    const views = {
      home: $("glowHelpHome"),
      guides: $("glowHelpFaq"),
      contact: $("glowHelpContact"),
      feature: $("glowHelpFeature"),
    };
    Object.entries(views).forEach(([key, el]) => {
      if (el) el.hidden = key !== which;
    });
    const back = $("glowHelpBack");
    if (back) back.hidden = which === "home";
    const title = $("glowHelpTitle");
    if (title) {
      title.textContent =
        which === "guides"
          ? "Guides"
          : which === "contact"
            ? "Contact support"
            : which === "feature"
              ? "Request a feature"
              : "Help & support";
    }
  }

  async function sendHelpForm(form, statusId, sendId, topic, emailId, messageId, okText) {
    const status = $(statusId);
    const send = $(sendId);
    const email = $(emailId)?.value || "";
    const message = $(messageId)?.value || "";
    if (status) status.textContent = "Sending…";
    if (send) send.disabled = true;
    try {
      const res = await fetch("/api/partner/support", {
        method: "POST",
        credentials: "same-origin",
        headers: await authHeaders(),
        body: JSON.stringify({ topic, email, message, page: pageTitle() }),
      });
      const out = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(out.error || "Could not send.");
      if (status) status.textContent = out.ok ? okText : out.error || "Could not send.";
      if (out.ok && $(messageId)) $(messageId).value = "";
    } catch (err) {
      const msg = String(err.message || err);
      if (status) {
        status.innerHTML = /support@getglowop\.com|mailto/i.test(msg)
          ? `${msg} <a href="mailto:support@getglowop.com">Open email</a>`
          : msg;
      }
    } finally {
      if (send) send.disabled = false;
    }
    form?.querySelector("button[type=submit]")?.blur();
  }

  function boot() {
    if (!$("glowHelpPanel")) return;
    $("skyHelpBtn")?.addEventListener("click", () => {
      const panel = $("glowHelpPanel");
      setHelpOpen(!!(panel && panel.hidden));
    });
    $("glowHelpOpen")?.addEventListener("click", () => {
      const panel = $("glowHelpPanel");
      setHelpOpen(!!(panel && panel.hidden));
    });
    $("glowHelpClose")?.addEventListener("click", () => setHelpOpen(false));
    $("glowHelpBack")?.addEventListener("click", () => showHelpView("home"));
    document.querySelectorAll("[data-help-go]").forEach((btn) => {
      btn.addEventListener("click", () => showHelpView(btn.getAttribute("data-help-go") || "home"));
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && $("glowHelpPanel") && !$("glowHelpPanel").hidden) setHelpOpen(false);
    });
    $("glowHelpForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      sendHelpForm(e.target, "glowHelpStatus", "glowHelpSend", $("glowHelpTopic")?.value || "support", "glowHelpEmail", "glowHelpMessage", "Sent. We’ll reply by email.");
    });
    $("glowHelpFeatureForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      sendHelpForm(e.target, "glowHelpFeatureStatus", "glowHelpFeatureSend", "feature", "glowHelpFeatureEmail", "glowHelpFeatureMessage", "Feature request sent to support.");
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
