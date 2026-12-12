/*
 * Admin page logic. Talks only to PallitharaAPI (api.js).
 * Endpoints and response shapes: see ADMIN_BACKEND_REPORT.md.
 */
(function () {
    "use strict";

    const API = window.PallitharaAPI;
    const KARATS = ["24K", "22K", "18K"];
    const PAVAN = 8;                 // grams in one pavan
    const PAGE = 20;
    const WARN_PERCENT = 5;          // warn when a new price differs by more than this
    const ONLINE_MS = 5 * 60 * 1000; // "online" = seen in the last 5 minutes
    const EXPORT_CAP = 5000;
    const inr = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const $ = id => document.getElementById(id);

    const esc = v => String(v ?? "—").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const num = v => (v === "" || v == null || !Number.isFinite(Number(v))) ? null : Number(v);
    const money = v => num(v) == null ? "—" : "₹ " + inr.format(num(v));
    const when = iso => { const d = iso ? new Date(iso) : null; return d && !isNaN(d) ? d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "—"; };
    const day = d => { const p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
    const list = r => Array.isArray(r) ? r : (r.items || []);
    const note = (cols, text) => `<tr><td colspan="${cols}" class="table-note">${esc(text)}</td></tr>`;

    const state = { market: null, selling: null, history: [], branches: [] };

    /* ---------------- Views (option cards) ---------------- */
    const VIEWS = ["transactions", "branches", "rates", "audit"];
    const loaded = {};
    function showView(name) {
        if (!VIEWS.includes(name)) name = "transactions";
        VIEWS.forEach(v => {
            $("view-" + v).hidden = v !== name;
            document.querySelector(`.option-card[data-view="${v}"]`).classList.toggle("active", v === name);
        });
        if (name === "audit" && !loaded.audit) { loaded.audit = true; loadAudit(true); }
    }

    /* ---------------- Prices ---------------- */
    function renderMarket() {
        $("currentTiles").innerHTML = KARATS.map(k => {
            const v = state.market ? num(state.market[k]) : null;
            return `<div class="price-tile"><span class="karat">${k} GOLD</span>
                <span class="gram ${v == null ? "empty" : ""}">${v == null ? "—" : "₹ " + inr.format(v)}</span>
                <span class="pavan">${v == null ? "per gram" : "₹ " + inr.format(v * PAVAN) + " / pavan"}</span></div>`;
        }).join("");
    }
    function pavanHints() {
        KARATS.forEach(k => { const v = num($("sell-" + k).value); $("pav-" + k).textContent = v > 0 ? "₹ " + inr.format(v * PAVAN) + " per pavan" : "—"; });
    }
    let prefilled = false;
    function fillForm(rates) {
        KARATS.forEach(k => { if (rates && rates[k] != null) $("sell-" + k).value = rates[k]; });
        pavanHints();
    }
    async function loadRates() {
        try {
            const d = await API.getGoldRates();
            state.market = d.current || null;
            state.selling = d.selling || null;
            $("currentFoot").textContent = d.updated_at ? "Last updated: " + new Date(d.updated_at).toLocaleString() : "Rates loaded.";
            $("currentFoot").classList.remove("error");
            if (!prefilled && state.selling) { fillForm(state.selling); prefilled = true; }
        } catch (e) {
            state.market = null;
            $("currentFoot").textContent = "Gold price not available yet.";
            $("currentFoot").classList.add("error");
        }
        renderMarket();
    }

    // Custom confirm window: shows the change against the price branches have now.
    function askConfirm(rates) {
        const old = state.selling || (state.history[0] && state.history[0].rates) || {};
        let warnings = [];
        const rows = KARATS.map(k => {
            const o = num(old[k]), n = rates[k];
            let change = "";
            if (o) {
                const pct = (n - o) / o * 100;
                change = `<span class="${pct >= 0 ? "up" : "down"}">${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(1)}%</span>`;
                if (Math.abs(pct) > WARN_PERCENT) warnings.push(`${k} changes by ${pct.toFixed(1)}% (more than ${WARN_PERCENT}%).`);
            }
            const m = state.market ? num(state.market[k]) : null;
            if (m && n < m) warnings.push(`${k} selling price is below today's market rate.`);
            return `<div class="change-row"><span><strong>${k}</strong> ${o ? "₹" + inr.format(o) + " → " : ""}₹${inr.format(n)}</span>${change}</div>`;
        }).join("");
        $("confirmBody").innerHTML = rows + warnings.map(w => `<div class="warn-line">⚠ ${esc(w)}</div>`).join("") +
            `<p class="card-foot">Sending to ${state.branches.length || "all"} branches.</p>`;
        const dlg = $("confirmDlg");
        return new Promise(resolve => {
            const done = result => { dlg.close(); $("confirmYes").onclick = $("confirmNo").onclick = null; resolve(result); };
            $("confirmYes").onclick = () => done(true);
            $("confirmNo").onclick = () => done(false);
            dlg.addEventListener("cancel", () => resolve(false), { once: true });
            dlg.showModal();
        });
    }

    async function sendSelling(event) {
        event.preventDefault();
        const msg = $("sendMsg");
        msg.className = "admin-msg";
        const rates = {};
        for (const k of KARATS) {
            const v = num($("sell-" + k).value);
            if (!(v > 0)) { msg.textContent = `Enter a valid ${k} price.`; $("sell-" + k).focus(); return; }
            rates[k] = v;
        }
        msg.textContent = "";
        if (!(await askConfirm(rates))) return;
        const btn = $("sendBtn");
        btn.disabled = true; btn.textContent = "Sending…";
        try {
            await API.sendSellingPrice(rates);
            msg.textContent = "Selling price sent to all branches."; msg.classList.add("ok");
            state.selling = rates;
            loadHistory(); loadBranches(); if (loaded.audit) loadAudit(true);
        } catch (e) {
            msg.textContent = "Could not send: " + (e.message || "server error");
        } finally { btn.disabled = false; btn.textContent = "Send to all branches"; }
    }

    /* ---------------- Today summary ---------------- */
    async function loadSummary() {
        try {
            const s = await API.getAdminSummary();
            $("stCount").textContent = s.count ?? 0;
            $("stValue").textContent = money(s.total_purchase_value ?? 0);
            $("stWeight").textContent = inr.format(num(s.total_weight) ?? 0) + " g";
            $("ocTransactions").textContent = (s.count ?? 0) + " today";
        } catch (e) { /* keep dashes */ }
    }

    /* ---------------- Price history ---------------- */
    async function loadHistory() {
        try {
            state.history = list(await API.getRateHistory(5)).slice(0, 5);
            $("rateBody").innerHTML = state.history.length ? state.history.map((h, i) => {
                const r = h.rates || {};
                const got = h.branches_total != null ? `${h.branches_received ?? 0} / ${h.branches_total}` : "—";
                return `<tr><td>${esc(when(h.sent_at))}</td><td>${esc(h.sent_by)}</td>${KARATS.map(k => `<td class="num">${money(r[k])}</td>`).join("")}
                    <td>${esc(got)}</td><td><button type="button" class="link-btn" data-reuse="${i}">Use again</button></td></tr>`;
            }).join("") : note(7, "No prices sent yet.");
            $("ocRates").textContent = state.history[0] ? "Last: " + when(state.history[0].sent_at) : "";
        } catch (e) { $("rateBody").innerHTML = note(7, "Unable to load price history. " + e.message); }
        renderBranches();
    }

    /* ---------------- Branches ---------------- */
    const lastSentAt = () => state.history[0] ? new Date(state.history[0].sent_at).getTime() : null;
    const needsPrice = b => {
        const sent = lastSentAt();
        if (!sent) return false;
        const got = b.selling_price_received_at ? new Date(b.selling_price_received_at).getTime() : 0;
        return got < sent;
    };
    const isOnline = b => b.last_seen_at && Date.now() - new Date(b.last_seen_at).getTime() < ONLINE_MS;

    function renderBranches() {
        const bs = state.branches;
        $("branchCount").textContent = bs.length;
        const online = bs.filter(isOnline).length;
        $("ocBranches").textContent = bs.length ? `${bs.length} branches · ${online} online` : "";
        $("branchBody").innerHTML = bs.length ? bs.map((b, i) => `<tr class="${needsPrice(b) ? "row-flag" : ""}">
            <td><strong>${esc(b.name)}</strong></td><td>${esc(b.short_form)}</td>
            <td><span class="status ${isOnline(b) ? "online" : ""}">${isOnline(b) ? "Online" : "Offline · seen " + esc(when(b.last_seen_at))}</span></td>
            <td>${needsPrice(b) ? '<span class="badge badge-medium">Not received</span>' : (lastSentAt() ? '<span class="badge badge-low">Up to date</span>' : "—")}</td>
            <td><button type="button" class="link-btn" data-edit="${i}">Edit</button></td></tr>`).join("") : note(5, "No branches yet. Use “Add branch”.");
        const pending = bs.filter(needsPrice);
        const banner = $("pendingBanner");
        banner.hidden = !pending.length;
        if (pending.length) {
            banner.innerHTML = `<span>⚠ ${pending.length} branch${pending.length > 1 ? "es haven't" : " hasn't"} received the latest price: <strong>${esc(pending.map(b => b.short_form).join(", "))}</strong></span><button type="button" id="bannerView">View branches</button>`;
            $("bannerView").onclick = () => { location.hash = "branches"; $("optionCards").scrollIntoView({ behavior: "smooth" }); };
        }
        const sel = $("fBranch"), cur = sel.value;
        sel.innerHTML = `<option value="">All branches</option>` + bs.map(b => `<option value="${esc(b.id)}">${esc(b.name)} (${esc(b.short_form)})</option>`).join("");
        sel.value = cur;
    }
    async function loadBranches() {
        try { state.branches = list(await API.getAdminBranches()); renderBranches(); }
        catch (e) { $("branchBody").innerHTML = note(5, "Unable to load branches. " + e.message); }
    }

    // Add / edit branch
    let editing = null;
    function openBranch(b) {
        editing = b || null;
        $("branchDlgTitle").textContent = b ? "Edit branch" : "Add branch";
        $("bName").value = b ? b.name : ""; $("bShort").value = b ? b.short_form : "";
        $("bShortHint").textContent = b ? "Changing this only affects NEW transaction IDs. Old IDs stay the same." : "Becomes the start of every transaction ID, e.g. KNR1001.";
        $("branchMsg").textContent = "";
        $("branchDlg").showModal();
        $("bName").focus();
    }
    async function saveBranch(event) {
        event.preventDefault();
        const name = $("bName").value.trim(), short = $("bShort").value.trim().toUpperCase();
        const msg = $("branchMsg");
        if (name.length < 2) { msg.textContent = "Enter the branch name."; return; }
        if (!/^[A-Z]{2,6}$/.test(short)) { msg.textContent = "Short form must be 2 to 6 capital letters."; return; }
        $("branchSave").disabled = true;
        try {
            if (editing) await API.updateBranch(editing.id, name, short); else await API.createBranch(name, short);
            $("branchDlg").close();
            loadBranches(); if (loaded.audit) loadAudit(true);
        } catch (e) {
            msg.textContent = e.status === 409 ? "That short form is already used by another branch." : (e.message || "Could not save.");
        } finally { $("branchSave").disabled = false; }
    }

    /* ---------------- Transactions + export ---------------- */
    let offset = 0, total = 0, busy = false, token = 0;
    const filters = (extra) => ({ q: $("fSearch").value.trim(), branch_id: $("fBranch").value, date_from: $("fFrom").value, date_to: $("fTo").value, ...extra });
    const txnRow = t => `<tr><td><strong>${esc(t.transaction_no || "#" + t.id)}</strong></td><td>${esc(when(t.transaction_date))}</td><td>${esc(t.outlet_name)}</td>
        <td>${esc(t.customer_name)}</td><td>${esc(t.mobile)}</td><td>${esc(t.article_description)}</td><td class="num">${esc(t.gross_weight)}</td>
        <td>${esc(t.purity)}</td><td class="num">${esc(money(t.final_purchase_value))}</td><td>${esc(t.staff_name_id)}</td></tr>`;

    async function loadTransactions(reset) {
        if (busy && !reset) return;
        const mine = ++token; busy = true;
        if (reset) { offset = 0; $("txnBody").innerHTML = note(10, "Loading transactions…"); }
        try {
            const r = await API.getAdminTransactions(filters({ limit: PAGE, offset }));
            if (mine !== token) return;
            const items = list(r);
            total = Array.isArray(r) ? offset + items.length : (r.total ?? offset + items.length);
            if (reset) $("txnBody").innerHTML = items.length ? items.map(txnRow).join("") : note(10, "No transactions match these filters.");
            else $("txnBody").insertAdjacentHTML("beforeend", items.map(txnRow).join(""));
            offset += items.length;
            $("txnCount").textContent = total;
            $("txnShowing").textContent = total ? `Showing ${offset} of ${total}` : "";
            $("loadMoreBtn").hidden = !(items.length === PAGE && offset < total);
        } catch (e) {
            if (mine === token && reset) $("txnBody").innerHTML = note(10, "Unable to load transactions. " + e.message);
        } finally { if (mine === token) busy = false; }
    }

    // CSV opens directly in Excel. Cells starting with = + - @ are prefixed to stop formula injection.
    const csvCell = v => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; return '"' + s.replace(/"/g, '""') + '"'; };
    async function exportCsv() {
        const btn = $("exportBtn"); btn.disabled = true; btn.textContent = "Preparing…";
        try {
            const head = ["Transaction ID", "Date", "Branch", "Customer", "Mobile", "Article", "Weight (g)", "Purity", "Amount", "Staff"];
            const rows = [];
            for (let off = 0; off < EXPORT_CAP; off += 200) {
                const items = list(await API.getAdminTransactions(filters({ limit: 200, offset: off })));
                items.forEach(t => rows.push([t.transaction_no, when(t.transaction_date), t.outlet_name, t.customer_name, t.mobile, t.article_description, t.gross_weight, t.purity, t.final_purchase_value, t.staff_name_id]));
                if (items.length < 200) break;
            }
            if (!rows.length) { alert("There are no transactions to export for these filters."); return; }
            const csv = "\uFEFF" + [head, ...rows].map(r => r.map(csvCell).join(",")).join("\r\n");
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
            a.download = `transactions_${day(new Date())}.csv`;
            document.body.appendChild(a); a.click(); a.remove();
            setTimeout(() => URL.revokeObjectURL(a.href), 10000);
        } catch (e) { alert("Export failed: " + e.message); }
        finally { btn.disabled = false; btn.textContent = "⬇ Export CSV"; }
    }

    function setupFilters() {
        let timer;
        const refresh = () => {
            const today = day(new Date());
            document.querySelectorAll("#quickRanges button").forEach(b => { const f = new Date(); f.setDate(f.getDate() - Number(b.dataset.days)); b.classList.toggle("active", $("fTo").value === today && $("fFrom").value === day(f)); });
            loadTransactions(true);
        };
        $("fSearch").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 400); });
        ["fBranch", "fFrom", "fTo"].forEach(id => $(id).addEventListener("change", refresh));
        $("fClear").onclick = () => { ["fSearch", "fBranch", "fFrom", "fTo"].forEach(id => { $(id).value = ""; }); refresh(); };
        $("quickRanges").onclick = e => {
            const b = e.target.closest("button[data-days]"); if (!b) return;
            const to = new Date(), from = new Date(); from.setDate(from.getDate() - Number(b.dataset.days));
            $("fFrom").value = day(from); $("fTo").value = day(to); refresh();
        };
        $("loadMoreBtn").onclick = () => loadTransactions(false);
        $("exportBtn").onclick = exportCsv;
    }

    /* ---------------- Audit log ---------------- */
    let aOffset = 0, aToken = 0;
    const ACTIONS = { login: "Login", login_failed: "Failed login", logout: "Logout", rate_sent: "Price sent", branch_created: "Branch added", branch_updated: "Branch edited" };
    async function loadAudit(reset) {
        const mine = ++aToken;
        if (reset) { aOffset = 0; $("auditBody").innerHTML = note(4, "Loading…"); }
        try {
            const r = await API.getAuditLog({ type: $("auditType").value, limit: PAGE, offset: aOffset });
            if (mine !== aToken) return;
            const items = list(r), totalA = Array.isArray(r) ? aOffset + items.length : (r.total ?? aOffset + items.length);
            const html = items.map(a => `<tr><td>${esc(when(a.at))}</td><td>${esc(a.admin)}</td><td>${esc(ACTIONS[a.action] || a.action)}</td><td>${esc(a.detail)}</td></tr>`).join("");
            if (reset) $("auditBody").innerHTML = html || note(4, "No activity recorded yet."); else $("auditBody").insertAdjacentHTML("beforeend", html);
            aOffset += items.length;
            $("auditShowing").textContent = totalA ? `Showing ${aOffset} of ${totalA}` : "";
            $("auditMoreBtn").hidden = !(items.length === PAGE && aOffset < totalA);
        } catch (e) { if (mine === aToken && reset) $("auditBody").innerHTML = note(4, "Unable to load the audit log. " + e.message); }
    }

    /* ---------------- Start ---------------- */
    document.addEventListener("DOMContentLoaded", () => {
        if (!API.getAdminSession()) { window.location.replace("admin-login.html"); return; }
        KARATS.forEach(k => $("sell-" + k).addEventListener("input", pavanHints));
        $("sendForm").addEventListener("submit", sendSelling);
        $("refreshRatesBtn").onclick = loadRates;
        $("adminLogoutBtn").onclick = () => API.adminLogout();
        $("optionCards").onclick = e => { const c = e.target.closest(".option-card"); if (c) location.hash = c.dataset.view; };
        window.addEventListener("hashchange", () => showView(location.hash.slice(1)));
        $("rateBody").onclick = e => { const b = e.target.closest("[data-reuse]"); if (b) { fillForm(state.history[b.dataset.reuse].rates); window.scrollTo({ top: 0, behavior: "smooth" }); } };
        $("branchBody").onclick = e => { const b = e.target.closest("[data-edit]"); if (b) openBranch(state.branches[b.dataset.edit]); };
        $("addBranchBtn").onclick = () => openBranch(null);
        $("branchCancel").onclick = () => $("branchDlg").close();
        $("branchForm").addEventListener("submit", saveBranch);
        $("bShort").addEventListener("input", e => { e.target.value = e.target.value.replace(/[^a-zA-Z]/g, "").toUpperCase(); });
        $("auditType").onchange = () => loadAudit(true);
        $("auditMoreBtn").onclick = () => loadAudit(false);
        setupFilters();
        renderMarket();
        showView(location.hash.slice(1));
        loadRates(); loadHistory(); loadBranches(); loadSummary(); loadTransactions(true);
        setInterval(loadRates, 60000);
        setInterval(loadBranches, 60000);
    });
})();
