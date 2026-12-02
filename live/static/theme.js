/* Light / dark color scheme. The logo button calls this. */
(function () {
  var KEY = "glowops-color-scheme";

  function current() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function apply(theme) {
    var dark = theme === "dark";
    if (dark) document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute("content", dark ? "dark" : "light");
    var buttons = document.querySelectorAll(".scheme-toggle");
    for (var i = 0; i < buttons.length; i++) {
      var btn = buttons[i];
      btn.setAttribute("aria-pressed", dark ? "true" : "false");
      var label = dark ? "Use light colors" : "Use dark colors";
      btn.title = label;
      btn.setAttribute("aria-label", label);
    }
  }

  document.addEventListener("click", function (event) {
    var btn = event.target.closest && event.target.closest(".scheme-toggle");
    if (!btn) return;
    var next = current() === "dark" ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch (e) {}
    apply(next);
    try {
      document.dispatchEvent(new CustomEvent("glowops:scheme", { detail: { theme: next } }));
    } catch (e) {}
  });

  apply(current());
})();
