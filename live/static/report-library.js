/* GLOW report library. Mount only on Global Reports and the customer Reporting view. */
(function () {
  var TEMPLATES = [
    {
      id: "board",
      name: "Board pack",
      blurb: "Every call, the GLOW Score, and the carbon and water the calls avoid.",
      calls: ["keep", "repair", "redeploy", "refresh", "recycle", "ghost"],
      sections: ["summary", "calls", "devices", "glowop", "next"],
    },
    {
      id: "repair",
      name: "Repair pile",
      blurb: "Devices whose call is repair. Battery and part, not a new chassis.",
      calls: ["repair"],
      sections: ["summary", "devices", "glowop", "next"],
    },
    {
      id: "atrisk",
      name: "At-risk actions",
      blurb: "Repair, refresh, recycle, redeploy, and ghost — the rows that need a decision.",
      calls: ["repair", "refresh", "recycle", "redeploy", "ghost"],
      sections: ["summary", "calls", "devices", "next"],
    },
    {
      id: "keep",
      name: "Keep vs replace",
      blurb: "Healthy keeps against refresh and recycle, with the manufacturing carbon you avoid.",
      calls: ["keep", "refresh", "recycle"],
      sections: ["summary", "calls", "glowop", "next"],
    },
    {
      id: "carbon",
      name: "Carbon and water",
      blurb: "GLOW OP for the calls in view: kilograms CO₂e and gallons the decision avoids.",
      calls: ["keep", "repair", "redeploy", "refresh", "recycle"],
      sections: ["summary", "glowop", "devices"],
    },
    {
      id: "ghost",
      name: "Ghost inventory",
      blurb: "Devices flagged ghost — quiet, missing, or no longer a real seat.",
      calls: ["ghost"],
      sections: ["summary", "devices", "next"],
    },
  ];

  var CALLS = ["keep", "repair", "redeploy", "refresh", "recycle", "ghost"];
  var SECTIONS = [
    ["summary", "Score summary"],
    ["calls", "Call counts"],
    ["devices", "Device rows"],
    ["glowop", "GLOW OP carbon and water"],
    ["next", "What to do next"],
  ];

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function when(iso) {
    if (!iso) return "—";
    var then = Date.parse(iso);
    if (!then) return "—";
    var mins = Math.floor((Date.now() - then) / 60000);
    if (mins < 60) return Math.max(1, mins) + "m ago";
    if (mins < 1440) return Math.floor(mins / 60) + "h ago";
    var days = Math.floor(mins / 1440);
    if (days === 1) return "Yesterday";
    if (days < 14) return days + " days ago";
    return iso.slice(0, 10);
  }

  function templateById(id) {
    for (var i = 0; i < TEMPLATES.length; i++) if (TEMPLATES[i].id === id) return TEMPLATES[i];
    return TEMPLATES[0];
  }

  function mount(root, opts) {
    if (!root || root.dataset.ready === "1") {
      if (root) refresh(root);
      return;
    }
    root.dataset.ready = "1";
    root._glowOpts = opts;
    root.className = "glow-report-lib";
    root.innerHTML = shell(opts.scope === "account");
    bind(root);
    refresh(root);
  }

  function shell(account) {
    var scopeNote = account
      ? "Reports saved here stay on this account. They are not on the partner portfolio list."
      : "These reports cover every account on this partner. Account reports stay on each account.";
    var cards = TEMPLATES.map(function (tpl) {
      return (
        '<button class="gr-template" type="button" data-template="' + tpl.id + '">' +
        '<span class="gr-body"><strong>' + esc(tpl.name) + "</strong><span>" + esc(tpl.blurb) + "</span></span>" +
        '<span class="gr-cta">Use template →</span></button>'
      );
    }).join("");
    return (
      '<div class="gr-top">' +
      '<p class="gr-note">' + scopeNote + "</p>" +
      '<div class="gr-controls">' +
      '<label class="gr-search"><input type="search" data-gr-search placeholder="Search reports…" aria-label="Search reports" /></label>' +
      '<button class="btn lime" type="button" data-gr-new>New report</button>' +
      "</div></div>" +
      '<section class="gr-section"><div class="gr-section-head"><h2>Start from a template</h2><span class="hint">' +
      TEMPLATES.length + " templates · from device calls and GLOW</span></div>" +
      '<div class="gr-templates">' + cards + "</div></section>" +
      '<section class="gr-section"><div class="gr-section-head"><h2>Saved reports</h2>' +
      '<span class="hint" data-gr-count></span></div>' +
      '<div class="gr-panel"><table><thead><tr><th>Report</th><th>Template</th><th>Calls</th><th>Updated</th><th></th></tr></thead>' +
      '<tbody data-gr-rows></tbody></table></div></section>' +
      '<div class="gr-overlay" data-gr-modal hidden><div class="gr-modal" role="dialog" aria-modal="true">' +
      '<form data-gr-form><header class="gr-modal-head"><div><h2 data-gr-title>New report</h2>' +
      "<p>Saved to " + (account ? "this account only" : "the partner portfolio") + ".</p></div>" +
      '<button class="gr-x" type="button" data-gr-close aria-label="Close">×</button></header>' +
      '<div class="gr-modal-body">' +
      '<label class="gr-field"><span>Report name</span><input name="name" required maxlength="120" placeholder="QBR — Harbor Clinic" /></label>' +
      '<label class="gr-field"><span>Note</span><textarea name="description" rows="2" maxlength="500" placeholder="Who this pack is for."></textarea></label>' +
      '<div class="gr-field"><span>Template</span><div class="gr-chips" data-gr-chips></div></div>' +
      '<div class="gr-field"><span>Calls</span><div class="gr-checks" data-gr-calls></div></div>' +
      '<div class="gr-field"><span>Sections</span><div class="gr-checks" data-gr-sections></div></div>' +
      "</div><footer class=\"gr-modal-foot\">" +
      '<button class="btn ghost" type="button" data-gr-close>Cancel</button>' +
      '<button class="btn lime" type="submit">Save report</button></footer></form></div></div>' +
      '<p class="gr-toast" data-gr-toast role="status"></p>'
    );
  }

  function bind(root) {
    var opts = root._glowOpts;
    var modal = root.querySelector("[data-gr-modal]");
    var form = root.querySelector("[data-gr-form]");
    root.addEventListener("click", function (e) {
      var tpl = e.target.closest("[data-template]");
      if (tpl && root.contains(tpl)) {
        openModal(root, tpl.getAttribute("data-template"));
        return;
      }
      if (e.target.closest("[data-gr-new]")) {
        openModal(root, "board");
        return;
      }
      if (e.target.closest("[data-gr-close]")) {
        modal.hidden = true;
        return;
      }
      var chip = e.target.closest("[data-chip]");
      if (chip) {
        root._template = chip.getAttribute("data-chip");
        paintChips(root);
        applyTemplateDefaults(root, root._template);
        return;
      }
      var open = e.target.closest("[data-open-report]");
      if (open && opts.open) {
        var id = open.getAttribute("data-open-report");
        var row = (root._rows || []).filter(function (r) { return r.id === id; })[0];
        if (row) opts.open(row);
        return;
      }
      var del = e.target.closest("[data-delete-report]");
      if (del) removeReport(root, del.getAttribute("data-delete-report"));
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      saveReport(root);
    });
    root.querySelector("[data-gr-search]").addEventListener("input", function () {
      paintRows(root);
    });
    modal.addEventListener("click", function (e) {
      if (e.target === modal) modal.hidden = true;
    });
  }

  function openModal(root, templateId) {
    root._template = templateId || "board";
    var tpl = templateById(root._template);
    root.querySelector("[data-gr-title]").textContent = "New report · " + tpl.name;
    root.querySelector("[data-gr-form]").reset();
    paintChips(root);
    applyTemplateDefaults(root, root._template);
    root.querySelector("[data-gr-modal]").hidden = false;
    var name = root.querySelector('input[name="name"]');
    if (name) name.focus();
  }

  function paintChips(root) {
    var box = root.querySelector("[data-gr-chips]");
    box.innerHTML = TEMPLATES.map(function (tpl) {
      return '<button type="button" class="gr-chip' + (tpl.id === root._template ? " is-on" : "") +
        '" data-chip="' + tpl.id + '">' + esc(tpl.name) + "</button>";
    }).join("");
  }

  function applyTemplateDefaults(root, id) {
    var tpl = templateById(id);
    root.querySelector("[data-gr-calls]").innerHTML = CALLS.map(function (call) {
      var on = tpl.calls.indexOf(call) !== -1;
      return '<label><input type="checkbox" name="call" value="' + call + '"' + (on ? " checked" : "") + " /> " +
        call.charAt(0).toUpperCase() + call.slice(1) + "</label>";
    }).join("");
    root.querySelector("[data-gr-sections]").innerHTML = SECTIONS.map(function (pair) {
      var on = tpl.sections.indexOf(pair[0]) !== -1;
      return '<label><input type="checkbox" name="section" value="' + pair[0] + '"' + (on ? " checked" : "") + " /> " +
        esc(pair[1]) + "</label>";
    }).join("");
  }

  function checked(root, name) {
    return Array.prototype.map.call(root.querySelectorAll('input[name="' + name + '"]:checked'), function (el) {
      return el.value;
    });
  }

  function businessQuery(root) {
    var id = root._glowOpts.businessId ? root._glowOpts.businessId() : "";
    return id ? "?businessId=" + encodeURIComponent(id) : "";
  }

  function refresh(root) {
    var opts = root._glowOpts;
    opts.api("/api/partner/saved-reports" + businessQuery(root)).then(function (data) {
      root._rows = data.reports || [];
      paintRows(root);
    }).catch(function (err) {
      toast(root, String(err.message || err));
    });
  }

  function paintRows(root) {
    var q = (root.querySelector("[data-gr-search]").value || "").trim().toLowerCase();
    var rows = (root._rows || []).filter(function (row) {
      if (root._glowOpts.scope === "account" && !row.businessId) return false;
      if (root._glowOpts.scope !== "account" && row.businessId) return false;
      if (!q) return true;
      return (row.name + " " + row.template).toLowerCase().indexOf(q) !== -1;
    });
    var body = root.querySelector("[data-gr-rows]");
    root.querySelector("[data-gr-count]").textContent = rows.length + (rows.length === 1 ? " saved" : " saved");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="5" class="gr-empty">No saved reports yet. Start from a template.</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var tpl = templateById(row.template);
      return "<tr><td><strong>" + esc(row.name) + "</strong>" +
        (row.description ? '<span class="gr-sub">' + esc(row.description) + "</span>" : "") +
        "</td><td>" + esc(tpl.name) + "</td><td>" + esc((row.calls || []).join(", ") || "—") +
        "</td><td>" + esc(when(row.updatedAt)) + "</td><td class=\"gr-actions\">" +
        '<button type="button" class="btn ghost" data-open-report="' + esc(row.id) + '">Open</button>' +
        '<button type="button" class="btn ghost" data-delete-report="' + esc(row.id) + '">Delete</button></td></tr>';
    }).join("");
  }

  function saveReport(root) {
    var form = root.querySelector("[data-gr-form]");
    var name = (form.name.value || "").trim();
    if (!name) return;
    var opts = root._glowOpts;
    var businessId = opts.scope === "account" && opts.businessId ? opts.businessId() : "";
    if (opts.scope === "account" && !businessId) {
      toast(root, "Open an account before saving a report.");
      return;
    }
    opts.api("/api/partner/saved-reports", {
      method: "POST",
      body: JSON.stringify({
        name: name,
        description: form.description.value || "",
        template: root._template || "board",
        calls: checked(root, "call"),
        sections: checked(root, "section"),
        businessId: businessId,
      }),
    }).then(function () {
      root.querySelector("[data-gr-modal]").hidden = true;
      toast(root, "Saved “" + name + "”.");
      refresh(root);
    }).catch(function (err) {
      toast(root, String(err.message || err));
    });
  }

  function removeReport(root, id) {
    var opts = root._glowOpts;
    var businessId = opts.scope === "account" && opts.businessId ? opts.businessId() : "";
    opts.api("/api/partner/saved-reports/delete", {
      method: "POST",
      body: JSON.stringify({ id: id, businessId: businessId }),
    }).then(function () {
      refresh(root);
    }).catch(function (err) {
      toast(root, String(err.message || err));
    });
  }

  function toast(root, message) {
    var el = root.querySelector("[data-gr-toast]");
    if (!el) return;
    el.textContent = message;
    el.classList.add("is-on");
    clearTimeout(root._toast);
    root._toast = setTimeout(function () { el.classList.remove("is-on"); }, 3200);
  }

  window.GlowReportLibrary = { mount: mount, templates: TEMPLATES };
})();
