/* Augmatic Holdings LLC books. Stored in this browser. */
(() => {
  const KEY = "augmatic-books-v2";
  const DEFAULT_ACCOUNTS = [
    { code: "1000", name: "Checking — Relay", type: "asset" },
    { code: "1400", name: "Prepaid expenses", type: "asset" },
    { code: "1500", name: "Equipment", type: "asset" },
    { code: "1510", name: "Accumulated depreciation", type: "asset" },
    { code: "2100", name: "Due to owner", type: "liability" },
    { code: "3000", name: "Owner contribution", type: "equity" },
    { code: "3100", name: "Owner draws", type: "equity" },
    { code: "4000", name: "Consulting revenue", type: "revenue" },
    { code: "4100", name: "Product revenue", type: "revenue" },
    { code: "5000", name: "Software and subscriptions", type: "expense" },
    { code: "5100", name: "Marketing", type: "expense" },
    { code: "5200", name: "Travel", type: "expense" },
    { code: "5300", name: "Office expenses", type: "expense" },
    { code: "5400", name: "Professional fees", type: "expense" },
    { code: "5410", name: "Organizational costs", type: "expense" },
    { code: "5420", name: "Domains", type: "expense" },
    { code: "5500", name: "Bank fees", type: "expense" },
    { code: "5600", name: "Insurance", type: "expense" },
    { code: "6100", name: "Depreciation expense", type: "expense" },
  ];

  let screen = "home";
  let month = "2026-11";
  let filterCode = "";
  let composer = "";

  function readReceipt(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve({ name: file.name, type: file.type || "application/octet-stream", data: String(reader.result || "") });
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
  }
  function money(n) {
    const v = Math.round((Number(n) || 0) * 100) / 100;
    return v.toLocaleString("en-US", { style: "currency", currency: "USD" });
  }
  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function round2(n) {
    return Math.round((Number(n) || 0) * 100) / 100;
  }
  function uid(prefix) {
    return prefix + "-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  }
  function accountsOf(state) {
    return state.accounts && state.accounts.length ? state.accounts : DEFAULT_ACCOUNTS;
  }
  function acct(state, code) {
    return accountsOf(state).find((account) => account.code === code);
  }
  function normalDebit(type) {
    return type === "asset" || type === "expense";
  }
  function signed(state, account, debit, credit) {
    const type = acct(state, account)?.type || "asset";
    return round2(normalDebit(type) ? debit - credit : credit - debit);
  }

  function blank() {
    return {
      version: 2,
      accounts: DEFAULT_ACCOUNTS.map((account) => ({ ...account })),
      vendors: [
        {
          id: "ven-nyllc",
          name: "NYLLC.com",
          email: "",
          phone: "",
          account: "5410",
          w9: false,
          notes: "Formation package. The New York filing fee is inside this charge.",
        },
        {
          id: "ven-godaddy",
          name: "GoDaddy.com, LLC",
          email: "",
          phone: "",
          account: "5420",
          w9: false,
          notes: "Domain registrar. Visa ending 9554.",
        },
      ],
      customers: [],
      entries: [
        {
          id: "exp-nyllc",
          date: "2026-11-23",
          kind: "expense",
          vendorId: "ven-nyllc",
          vendor: "NYLLC.com",
          memo: "Form & Publish package. The $210 state filing is inside this charge.",
          paidWith: "personal",
          lines: [
            { account: "5410", debit: 599, credit: 0 },
            { account: "2100", debit: 0, credit: 599 },
          ],
        },
        {
          id: "exp-godaddy",
          date: "2026-11-23",
          kind: "expense",
          vendorId: "ven-godaddy",
          vendor: "GoDaddy.com, LLC",
          memo: "augmaticholdings.com .COM registration, 1 year. Receipt 4224555651. $12.99 plus $0.20 ICANN fee.",
          paidWith: "personal",
          receipt: {
            name: "GoDaddy receipt 4224555651.pdf",
            url: "/app/receipts/godaddy-augmaticholdings-2026-11-23.pdf",
          },
          lines: [
            { account: "5420", debit: 13.19, credit: 0 },
            { account: "2100", debit: 0, credit: 13.19 },
          ],
        },
      ],
      transfers: {
        contribution: { date: "2026-11-30", amount: 599, status: "sent", memo: "owner contribution" },
        reimbursement: {
          date: "2026-11-30",
          amount: 599,
          status: "not-sent",
          memo: "reimbursement of business expenses paid personally",
        },
      },
      closed: [],
    };
  }

  function normalize(data) {
    const state = blank();
    if (!data) return state;
    state.entries = Array.isArray(data.entries) ? data.entries : state.entries;
    state.transfers = data.transfers || state.transfers;
    state.closed = Array.isArray(data.closed) ? data.closed : [];
    state.accounts = Array.isArray(data.accounts) && data.accounts.length ? data.accounts : state.accounts;
    state.vendors = Array.isArray(data.vendors) ? data.vendors : [];
    state.customers = Array.isArray(data.customers) ? data.customers : [];
    const known = new Set(state.vendors.map((vendor) => vendor.id));
    for (const entry of state.entries) {
      if (entry.vendor && !entry.vendorId) {
        const id = "ven-" + entry.vendor.toLowerCase().replace(/[^a-z0-9]+/g, "") || uid("ven");
        if (!known.has(id)) {
          const debit = (entry.lines || []).find((line) => line.debit > 0);
          state.vendors.push({
            id,
            name: entry.vendor,
            email: "",
            phone: "",
            account: debit?.account || "5300",
            w9: false,
            notes: "",
          });
          known.add(id);
        }
        entry.vendorId = id;
      }
    }
    const seed = blank();
    if (!state.vendors.some((vendor) => vendor.name === "NYLLC.com")) {
      state.vendors.unshift(seed.vendors[0]);
    }
    if (!state.vendors.some((vendor) => vendor.id === "ven-godaddy" || vendor.name === "GoDaddy.com, LLC")) {
      state.vendors.push(seed.vendors[1]);
    }
    const formation = state.entries.find((entry) => entry.id === "exp-nyllc");
    if (formation && !formation.vendorId) formation.vendorId = "ven-nyllc";
    const domain = seed.entries.find((entry) => entry.id === "exp-godaddy");
    const hasDomain = state.entries.some(
      (entry) =>
        entry.id === "exp-godaddy" ||
        (expenseAmount(entry) === 13.19 && /godaddy|augmaticholdings/i.test(`${entry.vendor || ""} ${entry.memo || ""}`))
    );
    if (!hasDomain) state.entries.push(domain);
    const posted = state.entries.find((entry) => entry.id === "exp-godaddy");
    if (posted && !posted.receipt) posted.receipt = domain.receipt;
    return state;
  }

  function load() {
    try {
      const current = localStorage.getItem(KEY);
      if (current) return normalize(JSON.parse(current));
      const previous = localStorage.getItem("augmatic-books-v1");
      return normalize(previous ? JSON.parse(previous) : null);
    } catch {
      return blank();
    }
  }
  function save(state) {
    localStorage.setItem(KEY, JSON.stringify(state));
  }

  function journal(state) {
    const rows = [];
    for (const entry of state.entries) {
      for (const line of entry.lines || []) {
        rows.push({
          entryId: entry.id,
          date: entry.date,
          vendor: entry.vendor || "",
          vendorId: entry.vendorId || "",
          customerId: entry.customerId || "",
          memo: entry.memo || "",
          kind: entry.kind,
          status: "recorded",
          account: line.account,
          debit: round2(line.debit),
          credit: round2(line.credit),
        });
      }
    }
    const addTransfer = (id, leg, debitAccount, creditAccount) => {
      if (!leg || leg.status === "not-sent" || !(Number(leg.amount) > 0)) return;
      const amount = round2(leg.amount);
      const base = {
        entryId: id,
        date: leg.date || "",
        vendor: "Brandon Sardelli",
        memo: leg.memo || "",
        kind: id,
        status: leg.status,
        vendorId: "",
        customerId: "",
      };
      rows.push({ ...base, account: debitAccount, debit: amount, credit: 0 });
      rows.push({ ...base, account: creditAccount, debit: 0, credit: amount });
    };
    addTransfer("xfer-in", state.transfers.contribution, "1000", "3000");
    addTransfer("xfer-out", state.transfers.reimbursement, "2100", "1000");
    return rows;
  }

  function inMonth(date, period) {
    if (period === "all") return true;
    return String(date || "").slice(0, 7) === period;
  }
  function balance(state, rows, code) {
    return round2(
      rows
        .filter((row) => row.account === code)
        .reduce((sum, row) => sum + signed(state, row.account, row.debit, row.credit), 0)
    );
  }
  function relayParts(rows) {
    const lines = rows.filter((row) => row.account === "1000");
    const sum = (status) =>
      round2(
        lines
          .filter((row) => (status === "pending" ? row.status === "sent" : row.status === "recorded" || row.status === "cleared"))
          .reduce((total, row) => total + row.debit - row.credit, 0)
      );
    return { cleared: sum("cleared"), pending: sum("pending") };
  }
  function personalExpenses(state) {
    return round2(
      state.entries
        .filter((entry) => entry.kind === "expense" && entry.paidWith === "personal")
        .reduce((sum, entry) => sum + ((entry.lines || []).find((line) => line.debit > 0)?.debit || 0), 0)
    );
  }
  function vendorSpend(state, vendorId) {
    return round2(
      state.entries
        .filter((entry) => entry.kind === "expense" && entry.vendorId === vendorId)
        .reduce((sum, entry) => sum + ((entry.lines || []).find((line) => line.debit > 0)?.debit || 0), 0)
    );
  }
  function expenseAmount(entry) {
    return round2((entry.lines || []).find((line) => line.debit > 0)?.debit || 0);
  }
  function options(state, type, selected) {
    return accountsOf(state)
      .filter((account) => !type || account.type === type)
      .map(
        (account) =>
          `<option value="${account.code}" ${account.code === selected ? "selected" : ""}>${account.code} ${esc(account.name)}</option>`
      )
      .join("");
  }

  function open() {
    paint(load());
  }

  function paint(state) {
    const root = document.getElementById("booksRoot");
    if (!root) return;
    save(state);
    root.innerHTML = shell(state);
    bind(root);
  }

  const NAV = [
    ["home", "Home"],
    ["vendors", "Vendors"],
    ["customers", "Customers"],
    ["expenses", "Expenses"],
    ["income", "Income"],
    ["accounts", "Accounts"],
    ["transfers", "Transfers"],
  ];

  function shell(state) {
    const titles = {
      home: ["Home", "Augmatic Holdings LLC"],
      vendors: ["Vendors", "People and companies you pay"],
      customers: ["Customers", "People and companies who pay you"],
      expenses: ["Expenses", "Bills paid on a personal card or from Relay"],
      income: ["Income", month === "all" ? "All activity" : "November and December 2026"],
      accounts: ["Accounts", "Codes for the income statement"],
      transfers: ["Transfers", "Owner contribution and reimbursement"],
    };
    const [title, sub] = titles[screen] || titles.home;
    return `<div class="ss">
      <aside class="ss-nav">
        <div class="ss-brand"><b>Augmatic</b><span>Books</span></div>
        ${NAV.map(
          ([id, label]) =>
            `<button type="button" class="ss-item ${screen === id ? "is-on" : ""}" data-go="${id}">${label}</button>`
        ).join("")}
      </aside>
      <div class="ss-main">
        <header class="ss-top"><h1>${title}</h1><p>${esc(sub)}</p></header>
        ${pages[screen](state)}
      </div>
    </div>`;
  }

  const pages = { home: pageHome, vendors: pageVendors, customers: pageCustomers, expenses: pageExpenses, income: pageIncome, accounts: pageAccounts, transfers: pageTransfers };

  function pageHome(state) {
    const rows = journal(state).filter((row) => inMonth(row.date, month));
    const expenses = round2(
      rows.filter((row) => acct(state, row.account)?.type === "expense").reduce((sum, row) => sum + signed(state, row.account, row.debit, row.credit), 0)
    );
    const revenue = round2(
      rows.filter((row) => acct(state, row.account)?.type === "revenue").reduce((sum, row) => sum + signed(state, row.account, row.debit, row.credit), 0)
    );
    const due = balance(state, journal(state), "2100");
    const relay = relayParts(journal(state));
    const recent = state.entries
      .slice()
      .sort((a, b) => String(b.date).localeCompare(String(a.date)))
      .slice(0, 6);
    return `<div class="ss-cards">
      ${card("Expenses", money(expenses), "This period", [["expenses", "All expenses"], ["expense", "Add expense"]])}
      ${card("Vendors", String(state.vendors.length), "On file", [["vendors", "All vendors"], ["vendor", "New vendor"]])}
      ${card("Customers", String(state.customers.length), "Ready to invoice", [["customers", "All customers"], ["customer", "New customer"]])}
      ${card("Due to owner", money(due), "Personal costs not paid back yet", [["transfers", "Transfers"]])}
      ${card("Relay in transit", money(relay.pending), "Cleared " + money(relay.cleared), [["transfers", "Update status"]])}
      ${card("Net", money(round2(revenue - expenses)), "Revenue minus expenses", [["income", "Income statement"]])}
    </div>
    <section class="ss-card ss-feed">
      <h2>Recent activity</h2>
      ${
        recent.length
          ? recent
              .map(
                (entry) =>
                  `<div class="ss-feed-row"><div><b>${esc(entry.vendor || "Transfer")}</b><span>${esc(entry.memo || entry.kind)}</span></div><span class="mono">${esc(entry.date)}</span><b class="mono">${money(expenseAmount(entry) || (entry.lines || []).find((line) => line.credit > 0)?.credit || 0)}</b></div>`
              )
              .join("")
          : `<p class="ss-muted">No activity yet.</p>`
      }
    </section>`;
  }

  function card(label, value, detail, links) {
    return `<section class="ss-card">
      <p class="ss-kicker">${esc(label)}</p>
      <strong>${esc(value)}</strong>
      <p class="ss-muted">${esc(detail)}</p>
      <div class="ss-shortcuts">${links
        .map(([go, text]) => `<button type="button" class="ss-link" data-go="${go}">${esc(text)}</button>`)
        .join("")}</div>
    </section>`;
  }

  function pageVendors(state) {
    const form =
      composer === "vendor"
        ? `<form id="ssVendor" class="ss-form">
            <h2>${editingLabel()}</h2>
            <label>Name <input name="name" required value="${esc(editingVendor(state)?.name || "")}" /></label>
            <label>Email <input name="email" type="email" value="${esc(editingVendor(state)?.email || "")}" /></label>
            <label>Phone <input name="phone" value="${esc(editingVendor(state)?.phone || "")}" /></label>
            <label>Default code <select name="account">${options(state, "expense", editingVendor(state)?.account || "5300")}</select></label>
            <label class="ss-check"><input name="w9" type="checkbox" ${editingVendor(state)?.w9 ? "checked" : ""} /> W-9 is on file</label>
            <label class="ss-wide">Notes <input name="notes" value="${esc(editingVendor(state)?.notes || "")}" /></label>
            <div class="ss-form-actions"><button class="ss-btn" type="submit">Save vendor</button><button class="ss-btn ss-btn-ghost" type="button" data-go="vendors">Cancel</button></div>
          </form>`
        : "";
    return `${form}
      <div class="ss-toolbar"><button type="button" class="ss-btn" data-go="vendor">New vendor</button></div>
      <div class="ss-table-wrap"><table class="ss-table">
        <thead><tr><th>Vendor</th><th>Code</th><th>W-9</th><th>Spent</th><th></th></tr></thead>
        <tbody>${
          state.vendors.length
            ? state.vendors
                .map(
                  (vendor) => `<tr>
              <td><b>${esc(vendor.name)}</b><span class="ss-muted">${esc(vendor.email || vendor.notes || "")}</span></td>
              <td class="mono">${esc(vendor.account)} ${esc(acct(state, vendor.account)?.name || "")}</td>
              <td>${vendor.w9 ? "On file" : "Missing"}</td>
              <td class="mono">${money(vendorSpend(state, vendor.id))}</td>
              <td><button type="button" class="ss-link" data-edit-vendor="${esc(vendor.id)}">Edit</button></td>
            </tr>`
                )
                .join("")
            : `<tr><td colspan="5">No vendors yet.</td></tr>`
        }</tbody>
      </table></div>`;
  }

  function editingVendor(state) {
    return state.vendors.find((vendor) => vendor.id === composerId) || null;
  }
  let composerId = "";
  function editingLabel() {
    return composerId ? "Edit vendor" : "New vendor";
  }

  function pageCustomers(state) {
    const form =
      composer === "customer"
        ? `<form id="ssCustomer" class="ss-form">
            <h2>New customer</h2>
            <label>Name <input name="name" required /></label>
            <label>Email <input name="email" type="email" /></label>
            <label class="ss-wide">Notes <input name="notes" /></label>
            <div class="ss-form-actions"><button class="ss-btn" type="submit">Save customer</button></div>
          </form>`
        : composer === "payment"
          ? `<form id="ssPayment" class="ss-form">
              <h2>Record a payment</h2>
              <label>Date <input name="date" type="date" value="2026-11-30" required /></label>
              <label>Customer <select name="customerId" required>${state.customers
                .map((customer) => `<option value="${esc(customer.id)}">${esc(customer.name)}</option>`)
                .join("")}</select></label>
              <label>Amount <input name="amount" type="number" min="0.01" step="0.01" required /></label>
              <label>Code <select name="account">${options(state, "revenue", "4100")}</select></label>
              <label class="ss-wide">Memo <input name="memo" placeholder="Stripe payout" /></label>
              <div class="ss-form-actions"><button class="ss-btn" type="submit">Post payment</button></div>
            </form>`
          : "";
    return `${form}
      <div class="ss-toolbar">
        <button type="button" class="ss-btn" data-go="customer">New customer</button>
        <button type="button" class="ss-btn ss-btn-ghost" data-go="payment" ${state.customers.length ? "" : "disabled"}>Record payment</button>
      </div>
      <div class="ss-table-wrap"><table class="ss-table">
        <thead><tr><th>Customer</th><th>Email</th><th>Notes</th></tr></thead>
        <tbody>${
          state.customers.length
            ? state.customers
                .map(
                  (customer) =>
                    `<tr><td><b>${esc(customer.name)}</b></td><td>${esc(customer.email)}</td><td>${esc(customer.notes)}</td></tr>`
                )
                .join("")
            : `<tr><td colspan="3">No customers yet. Stripe payments land here when you record them.</td></tr>`
        }</tbody>
      </table></div>`;
  }

  function pageExpenses(state) {
    const form =
      composer === "expense"
        ? `<form id="ssExpense" class="ss-form">
            <h2>Add expense</h2>
            <label>Date <input name="date" type="date" value="2026-11-23" required /></label>
            <label>Vendor <select name="vendorId" id="ssVendorPick" required>
              <option value="">Choose</option>
              ${state.vendors.map((vendor) => `<option value="${esc(vendor.id)}">${esc(vendor.name)}</option>`).join("")}
              <option value="__new">New vendor…</option>
            </select></label>
            <label id="ssNewVendor" hidden>New vendor name <input name="newVendor" /></label>
            <label>Amount <input name="amount" type="number" min="0.01" step="0.01" required /></label>
            <label>Code <select name="account" id="ssExpenseCode">${options(state, "expense", "5420")}</select></label>
            <label>Paid with <select name="paidWith"><option value="personal">Personal card or bank</option><option value="relay">Relay checking</option></select></label>
            <label class="ss-wide">Memo <input name="memo" placeholder="Domain registration" /></label>
            <label class="ss-wide">Receipt <input name="receipt" type="file" accept="application/pdf,image/png,image/jpeg,image/webp" /></label>
            <div class="ss-form-actions"><button class="ss-btn" type="submit">Post expense</button></div>
            <p class="ss-note" id="ssExpenseNote"></p>
          </form>`
        : "";
    const expenses = state.entries.filter((entry) => entry.kind === "expense");
    return `${form}
      <div class="ss-toolbar"><button type="button" class="ss-btn" data-go="expense">Add expense</button></div>
      <div class="ss-table-wrap"><table class="ss-table">
        <thead><tr><th>Date</th><th>Vendor</th><th>Code</th><th>Memo</th><th>Paid with</th><th>Receipt</th><th>Amount</th></tr></thead>
        <tbody>${
          expenses.length
            ? expenses
                .map((entry) => {
                  const line = (entry.lines || []).find((item) => item.debit > 0);
                  return `<tr>
                    <td>${esc(entry.date)}</td>
                    <td><b>${esc(entry.vendor)}</b></td>
                    <td class="mono">${esc(line?.account || "")} ${esc(acct(state, line?.account)?.name || "")}</td>
                    <td>${esc(entry.memo)}</td>
                    <td>${entry.paidWith === "relay" ? "Relay" : "Personal"}</td>
                    <td>${entry.receipt ? `<button type="button" class="ss-link" data-receipt="${esc(entry.id)}">${esc(entry.receipt.name || "Receipt")}</button>` : "—"}</td>
                    <td class="mono">${money(line?.debit || 0)}</td>
                  </tr>`;
                })
                .join("")
            : `<tr><td colspan="7">No expenses yet.</td></tr>`
        }</tbody>
      </table></div>`;
  }

  function pageIncome(state) {
    const rows = journal(state).filter((row) => inMonth(row.date, month));
    const revenue = round2(
      rows.filter((row) => acct(state, row.account)?.type === "revenue").reduce((sum, row) => sum + signed(state, row.account, row.debit, row.credit), 0)
    );
    const expenses = round2(
      rows.filter((row) => acct(state, row.account)?.type === "expense").reduce((sum, row) => sum + signed(state, row.account, row.debit, row.credit), 0)
    );
    const lines = (type) =>
      accountsOf(state)
        .filter((account) => account.type === type)
        .map((account) => {
          const amount = balance(state, rows, account.code);
          if (!amount) return "";
          return `<button type="button" class="ss-line" data-code="${account.code}"><span><b class="mono">${account.code}</b> ${esc(account.name)}</span><span class="mono">${money(amount)}</span></button>`;
        })
        .join("");
    const shown = (filterCode ? rows.filter((row) => row.account === filterCode) : rows).slice().sort((a, b) => String(a.date).localeCompare(String(b.date)));
    return `<div class="ss-toolbar">
      <label>Period <select id="ssMonth">
        <option value="2026-11" ${month === "2026-11" ? "selected" : ""}>November 2026</option>
        <option value="2026-12" ${month === "2026-12" ? "selected" : ""}>December 2026</option>
        <option value="all" ${month === "all" ? "selected" : ""}>All activity</option>
      </select></label>
      <button type="button" class="ss-btn ss-btn-ghost" id="ssClose">${state.closed.includes(month) ? "Reopen period" : "Close period"}</button>
      <button type="button" class="ss-btn ss-btn-ghost" id="ssAll">Show every line</button>
    </div>
    <section class="ss-card">
      <h2>Revenue</h2>
      ${lines("revenue") || `<p class="ss-muted">No revenue yet.</p>`}
      <div class="ss-total"><span>Total revenue</span><b class="mono">${money(revenue)}</b></div>
      <h2>Expenses</h2>
      ${lines("expense") || `<p class="ss-muted">No expenses in this period.</p>`}
      <div class="ss-total"><span>Total expenses</span><b class="mono">${money(expenses)}</b></div>
      <div class="ss-total"><span>Net</span><b class="mono">${money(round2(revenue - expenses))}</b></div>
    </section>
    <section class="ss-card">
      <h2>Register ${filterCode ? "· " + esc(filterCode) + " " + esc(acct(state, filterCode)?.name || "") : ""}</h2>
      <div class="ss-table-wrap"><table class="ss-table">
        <thead><tr><th>Date</th><th>Name</th><th>Code</th><th>Memo</th><th>Status</th><th>Debit</th><th>Credit</th></tr></thead>
        <tbody>${
          shown.length
            ? shown
                .map(
                  (row) => `<tr>
              <td>${esc(row.date)}</td><td>${esc(row.vendor)}</td><td class="mono">${esc(row.account)}</td>
              <td>${esc(row.memo)}</td><td>${esc(row.status === "sent" ? "In transit" : row.status === "cleared" ? "Cleared" : "Recorded")}</td>
              <td class="mono">${row.debit ? money(row.debit) : ""}</td><td class="mono">${row.credit ? money(row.credit) : ""}</td>
            </tr>`
                )
                .join("")
            : `<tr><td colspan="7">No lines in this period.</td></tr>`
        }</tbody>
      </table></div>
    </section>`;
  }

  function pageAccounts(state) {
    const rows = journal(state);
    const form =
      composer === "account"
        ? `<form id="ssAccount" class="ss-form">
            <h2>New account</h2>
            <label>Code <input name="code" required pattern="[0-9]{4}" maxlength="4" placeholder="5700" /></label>
            <label>Name <input name="name" required placeholder="Contract labor" /></label>
            <label>Type <select name="type"><option value="expense">Expense</option><option value="revenue">Revenue</option><option value="asset">Asset</option><option value="liability">Liability</option><option value="equity">Equity</option></select></label>
            <div class="ss-form-actions"><button class="ss-btn" type="submit">Add account</button></div>
            <p class="ss-note" id="ssAccountNote"></p>
          </form>`
        : "";
    return `${form}
      <div class="ss-toolbar"><button type="button" class="ss-btn" data-go="account">New account</button></div>
      <div class="ss-table-wrap"><table class="ss-table">
        <thead><tr><th>Code</th><th>Account</th><th>Type</th><th>Balance</th></tr></thead>
        <tbody>${accountsOf(state)
          .map((account) => {
            const amount = balance(state, rows, account.code);
            return `<tr><td class="mono">${esc(account.code)}</td><td>${esc(account.name)}</td><td>${esc(account.type)}</td><td class="mono">${amount ? money(amount) : "—"}</td></tr>`;
          })
          .join("")}</tbody>
      </table></div>`;
  }

  function pageTransfers(state) {
    const personal = personalExpenses(state);
    const contribution = state.transfers.contribution;
    const recorded = contribution.status === "not-sent" ? 0 : Number(contribution.amount) || 0;
    const gap = round2(personal - recorded);
    return `<section class="ss-card">
      <p>Personal expenses on the books: <b>${money(personal)}</b>. Contribution marked sent: <b>${money(recorded)}</b>. ${
        gap === 0 ? "Those amounts match." : `They differ by ${money(Math.abs(gap))}. Set the contribution to the amount Relay shows.`
      }</p>
      <p class="ss-muted">Leave reimbursement as Not sent until the deposit is available in Relay. Then send that amount back and mark it sent. Mark each leg cleared when it posts.</p>
      <form id="ssTransfers" class="ss-form">
        ${legFields("contribution", "Contribution in", contribution)}
        ${legFields("reimbursement", "Reimbursement out", state.transfers.reimbursement)}
        <div class="ss-form-actions"><button class="ss-btn" type="submit">Save transfers</button></div>
      </form>
    </section>`;
  }

  function legFields(key, label, leg) {
    const status = ["not-sent", "sent", "cleared"]
      .map(
        (value) =>
          `<option value="${value}" ${leg.status === value ? "selected" : ""}>${value === "not-sent" ? "Not sent" : value === "sent" ? "Sent, waiting to clear" : "Cleared"}</option>`
      )
      .join("");
    return `<fieldset class="ss-leg"><legend>${label}</legend>
      <label>Date <input name="${key}Date" type="date" value="${esc(leg.date || "2026-11-30")}" /></label>
      <label>Amount <input name="${key}Amount" type="number" min="0" step="0.01" value="${Number(leg.amount) || 0}" /></label>
      <label>Status <select name="${key}Status">${status}</select></label>
      <label class="ss-wide">Memo <input name="${key}Memo" value="${esc(leg.memo || "")}" /></label>
    </fieldset>`;
  }

  function go(name) {
    if (name === "vendor") {
      screen = "vendors";
      composer = "vendor";
      composerId = "";
    } else if (name === "customer") {
      screen = "customers";
      composer = "customer";
    } else if (name === "payment") {
      screen = "customers";
      composer = "payment";
    } else if (name === "expense") {
      screen = "expenses";
      composer = "expense";
    } else if (name === "account") {
      screen = "accounts";
      composer = "account";
    } else {
      screen = name;
      composer = "";
      composerId = "";
    }
    paint(load());
  }

  function bind(root) {
    root.querySelectorAll("[data-go]").forEach((button) => {
      button.addEventListener("click", () => go(button.getAttribute("data-go")));
    });
    root.querySelectorAll("[data-edit-vendor]").forEach((button) => {
      button.addEventListener("click", () => {
        screen = "vendors";
        composer = "vendor";
        composerId = button.getAttribute("data-edit-vendor");
        paint(load());
      });
    });
    root.querySelector("#ssVendorPick")?.addEventListener("change", (event) => {
      const state = load();
      const id = event.target.value;
      const vendor = state.vendors.find((item) => item.id === id);
      const extra = root.querySelector("#ssNewVendor");
      if (extra) extra.hidden = id !== "__new";
      if (vendor) {
        const select = root.querySelector("#ssExpenseCode");
        if (select) select.value = vendor.account;
      }
    });
    root.querySelector("#ssVendor")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const state = load();
      const record = {
        id: composerId || uid("ven"),
        name: form.elements.name.value.trim(),
        email: form.elements.email.value.trim(),
        phone: form.elements.phone.value.trim(),
        account: form.elements.account.value,
        w9: form.elements.w9.checked,
        notes: form.elements.notes.value.trim(),
      };
      const index = state.vendors.findIndex((vendor) => vendor.id === record.id);
      if (index >= 0) state.vendors[index] = record;
      else state.vendors.push(record);
      composer = "";
      composerId = "";
      paint(state);
    });
    root.querySelector("#ssCustomer")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const state = load();
      state.customers.push({
        id: uid("cus"),
        name: form.elements.name.value.trim(),
        email: form.elements.email.value.trim(),
        notes: form.elements.notes.value.trim(),
      });
      composer = "";
      paint(state);
    });
    root.querySelector("#ssPayment")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const state = load();
      const date = form.elements.date.value;
      if (state.closed.includes(date.slice(0, 7))) return;
      const customer = state.customers.find((item) => item.id === form.elements.customerId.value);
      const amount = round2(form.elements.amount.value);
      const account = form.elements.account.value;
      state.entries.push({
        id: uid("inc"),
        date,
        kind: "income",
        customerId: customer?.id || "",
        vendor: customer?.name || "",
        memo: form.elements.memo.value.trim(),
        paidWith: "relay",
        lines: [
          { account: "1000", debit: amount, credit: 0 },
          { account, debit: 0, credit: amount },
        ],
      });
      composer = "";
      paint(state);
    });
    root.querySelector("#ssExpense")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const note = root.querySelector("#ssExpenseNote");
      const state = load();
      const date = form.elements.date.value;
      if (state.closed.includes(date.slice(0, 7))) {
        if (note) note.textContent = "That period is closed. Reopen it on Income before posting.";
        return;
      }
      const file = form.elements.receipt.files && form.elements.receipt.files[0];
      let receipt = null;
      if (file) {
        if (file.size > 1200000) {
          if (note) note.textContent = "Receipt must be under 1.2 MB.";
          return;
        }
        receipt = await readReceipt(file);
      }
      let vendorId = form.elements.vendorId.value;
      let vendorName = "";
      if (vendorId === "__new") {
        vendorName = form.elements.newVendor.value.trim();
        if (!vendorName) {
          if (note) note.textContent = "Enter the new vendor name.";
          return;
        }
        vendorId = uid("ven");
        state.vendors.push({
          id: vendorId,
          name: vendorName,
          email: "",
          phone: "",
          account: form.elements.account.value,
          w9: false,
          notes: "",
        });
      } else {
        vendorName = state.vendors.find((vendor) => vendor.id === vendorId)?.name || "";
      }
      const amount = round2(form.elements.amount.value);
      const account = form.elements.account.value;
      const paidWith = form.elements.paidWith.value;
      state.entries.push({
        id: uid("exp"),
        date,
        kind: "expense",
        vendorId,
        vendor: vendorName,
        memo: form.elements.memo.value.trim(),
        paidWith,
        receipt,
        lines: [
          { account, debit: amount, credit: 0 },
          { account: paidWith === "relay" ? "1000" : "2100", debit: 0, credit: amount },
        ],
      });
      composer = "";
      paint(state);
    });
    root.querySelector("#ssAccount")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const note = root.querySelector("#ssAccountNote");
      const state = load();
      const code = form.elements.code.value.trim();
      if (acct(state, code)) {
        if (note) note.textContent = "That code is already in the chart.";
        return;
      }
      state.accounts = accountsOf(state).concat({ code, name: form.elements.name.value.trim(), type: form.elements.type.value });
      composer = "";
      paint(state);
    });
    root.querySelector("#ssTransfers")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const state = load();
      for (const key of ["contribution", "reimbursement"]) {
        state.transfers[key] = {
          date: form.elements[`${key}Date`].value,
          amount: round2(form.elements[`${key}Amount`].value),
          status: form.elements[`${key}Status`].value,
          memo: form.elements[`${key}Memo`].value.trim(),
        };
      }
      paint(state);
    });
    root.querySelectorAll("[data-receipt]").forEach((button) => {
      button.addEventListener("click", () => {
        const entry = load().entries.find((item) => item.id === button.getAttribute("data-receipt"));
        const href = entry?.receipt?.url || entry?.receipt?.data || "";
        if (!href) return;
        const link = document.createElement("a");
        link.href = href;
        link.target = "_blank";
        link.rel = "noopener";
        link.click();
      });
    });
    root.querySelector("#ssMonth")?.addEventListener("change", (event) => {
      month = event.target.value;
      paint(load());
    });
    root.querySelectorAll(".ss-line").forEach((button) => {
      button.addEventListener("click", () => {
        filterCode = button.getAttribute("data-code") || "";
        paint(load());
      });
    });
    root.querySelector("#ssAll")?.addEventListener("click", () => {
      filterCode = "";
      paint(load());
    });
    root.querySelector("#ssClose")?.addEventListener("click", () => {
      if (month === "all") return;
      const state = load();
      state.closed = state.closed.includes(month) ? state.closed.filter((item) => item !== month) : state.closed.concat(month);
      paint(state);
    });
  }

  window.GlowBooks = { open };
})();
