/* Light / dark color scheme. The logo button calls this. */
(function () {
  var KEY = "glowops-color-scheme";

  function setupLocked() {
    return document.documentElement.getAttribute("data-setup-light") === "1";
  }

  function savedTheme() {
    try {
      return localStorage.getItem(KEY) === "dark" ? "dark" : "light";
    } catch (e) {
      return "light";
    }
  }

  function current() {
    if (setupLocked()) return "light";
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function apply(theme) {
    if (setupLocked()) theme = "light";
    var dark = theme === "dark";
    if (dark) document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute("content", dark ? "dark" : "light");
    var buttons = document.querySelectorAll(".scheme-toggle");
    for (var i = 0; i < buttons.length; i++) {
      var btn = buttons[i];
      btn.hidden = setupLocked();
      btn.setAttribute("aria-pressed", dark ? "true" : "false");
      var label = dark ? "Use light colors" : "Use dark colors";
      btn.title = label;
      btn.setAttribute("aria-label", label);
    }
  }

  function lockSetupLight() {
    document.documentElement.setAttribute("data-setup-light", "1");
    apply("light");
  }

  function unlockSetupLight() {
    document.documentElement.removeAttribute("data-setup-light");
    apply(savedTheme());
    try {
      document.dispatchEvent(new CustomEvent("glowops:scheme", { detail: { theme: savedTheme() } }));
    } catch (e) {}
  }

  document.addEventListener("click", function (event) {
    var btn = event.target.closest && event.target.closest(".scheme-toggle");
    if (!btn || setupLocked()) return;
    var next = current() === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch (e) {}
    apply(next);
    try {
      document.dispatchEvent(new CustomEvent("glowops:scheme", { detail: { theme: next } }));
    } catch (e) {}
  });

  // Auth / setup pages always start light. Dashboard restores saved preference.
  if (document.body && document.body.classList.contains("partner-auth")) {
    lockSetupLight();
  } else {
    apply(savedTheme());
  }

  window.GlowTheme = {
    KEY: KEY,
    apply: apply,
    savedTheme: savedTheme,
    lockSetupLight: lockSetupLight,
    unlockSetupLight: unlockSetupLight,
  };
})();
