(function () {
  var stack = null;
  var dialog = null;
  var pending = null;

  function ensureStack() {
    if (stack && document.body.contains(stack)) return stack;
    stack = document.createElement("div");
    stack.className = "gn-stack";
    stack.setAttribute("aria-live", "polite");
    document.body.appendChild(stack);
    return stack;
  }

  function toast(message, kind) {
    var text = String(message || "").trim();
    if (!text) return;
    var host = ensureStack();
    var el = document.createElement("div");
    el.className = "gn-toast" + (kind === "error" ? " is-error" : kind === "ok" ? " is-ok" : "");
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    var p = document.createElement("p");
    p.textContent = text;
    var close = document.createElement("button");
    close.type = "button";
    close.setAttribute("aria-label", "Dismiss");
    close.textContent = "×";
    el.appendChild(p);
    el.appendChild(close);
    host.appendChild(el);
    var hide = function () {
      el.remove();
    };
    close.addEventListener("click", hide);
    setTimeout(hide, kind === "error" ? 5600 : 3800);
  }

  function ensureDialog() {
    if (dialog && document.body.contains(dialog)) return dialog;
    dialog = document.createElement("dialog");
    dialog.className = "gn-dialog";
    dialog.innerHTML =
      '<form method="dialog" class="gn-card">' +
      "<h2></h2>" +
      "<p></p>" +
      '<input type="text" hidden />' +
      '<div class="gn-actions">' +
      '<button type="submit" class="gn-cancel" value="cancel">Cancel</button>' +
      '<button type="submit" class="gn-ok" value="ok">OK</button>' +
      "</div></form>";
    document.body.appendChild(dialog);
    dialog.addEventListener("close", function () {
      if (!pending) return;
      var resolve = pending;
      pending = null;
      var value = dialog.returnValue;
      var input = dialog.querySelector("input");
      if (input && !input.hidden) {
        resolve(value === "ok" ? input.value : null);
      } else {
        resolve(value === "ok");
      }
    });
    dialog.addEventListener("cancel", function () {
      dialog.returnValue = "cancel";
    });
    return dialog;
  }

  function openDialog(opts) {
    var box = ensureDialog();
    if (pending) {
      var prev = pending;
      pending = null;
      prev(opts.prompt ? null : false);
    }
    box.querySelector("h2").textContent = opts.title || (opts.prompt ? "Enter a value" : "Please confirm");
    box.querySelector("p").textContent = opts.message || "";
    var input = box.querySelector("input");
    var ok = box.querySelector(".gn-ok");
    ok.textContent = opts.confirmLabel || "OK";
    ok.classList.toggle("is-danger", !!opts.danger);
    if (opts.prompt) {
      input.hidden = false;
      input.value = opts.value || "";
    } else {
      input.hidden = true;
      input.value = "";
    }
    box.returnValue = "cancel";
    return new Promise(function (resolve) {
      pending = resolve;
      if (box.showModal) box.showModal();
      else box.setAttribute("open", "");
      if (opts.prompt) {
        input.focus();
        input.select();
      } else {
        ok.focus();
      }
    });
  }

  function confirm(message, opts) {
    opts = opts || {};
    return openDialog({
      message: message,
      title: opts.title || "Please confirm",
      confirmLabel: opts.confirmLabel || "OK",
      danger: opts.danger !== false,
      prompt: false,
    });
  }

  function prompt(message, value, opts) {
    opts = opts || {};
    return openDialog({
      message: message,
      title: opts.title || "Enter a value",
      confirmLabel: opts.confirmLabel || "Save",
      danger: false,
      prompt: true,
      value: value || "",
    });
  }

  window.GlowNotify = { toast: toast, confirm: confirm, prompt: prompt };
  window.alert = function (message) {
    toast(message, "error");
  };
})();
