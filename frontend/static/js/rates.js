/*
 * Home page gold rates (display only).
 *
 * Expected backend response from GET /rates/gold (see BACKEND_HANDOFF_REPORT.md):
 * {
 *   "current": { "24K": 7500.00, "22K": 6875.00, "18K": 5625.00 },   // actual market rate, Rs per gram
 *   "selling": { "24K": 7650.00, "22K": 7010.00, "18K": 5740.00 },   // rate the shop sells at, Rs per gram
 *   "updated_at": "2026-12-12T10:30:00+05:30"
 * }
 * Until the backend answers, every field shows "—". No values are invented here.
 */
(function () {
    "use strict";

    const KARATS = ["24K", "22K", "18K"];
    const PAVAN_GRAMS = 8;          // 1 pavan (sovereign) = 8 grams
    const REFRESH_MS = 60 * 1000;   // re-read the rates every minute

    const rupees = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    function show(id, amount) {
        const el = document.getElementById(id);
        if (!el) return;
        const number = Number(amount);
        if (amount == null || amount === "" || !Number.isFinite(number)) {
            el.textContent = "—";
            el.classList.add("empty");
            return;
        }
        el.textContent = "₹ " + rupees.format(number);
        el.classList.remove("empty");
    }

    function fillGroup(prefix, rates) {
        KARATS.forEach(karat => {
            const perGram = rates ? rates[karat] : null;
            const valid = perGram != null && perGram !== "" && Number.isFinite(Number(perGram));
            show(`${prefix}-${karat}-gram`, valid ? perGram : null);
            show(`${prefix}-${karat}-pavan`, valid ? Number(perGram) * PAVAN_GRAMS : null);
        });
    }

    function setFoot(id, text, isError) {
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = text;
        el.classList.toggle("error", Boolean(isError));
    }

    async function loadRates() {
        try {
            const data = await window.PallitharaAPI.getGoldRates();
            fillGroup("current", data.current);
            fillGroup("selling", data.selling);
            const when = data.updated_at ? new Date(data.updated_at).toLocaleString() : "";
            const text = when ? "Last updated: " + when : "Rates loaded.";
            setFoot("currentFoot", text, false);
            setFoot("sellingFoot", text, false);
        } catch (error) {
            console.warn("Gold rates unavailable:", error);
            fillGroup("current", null);
            fillGroup("selling", null);
            setFoot("currentFoot", "Rates not available yet.", true);
            setFoot("sellingFoot", "Rates not available yet.", true);
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        loadRates();
        window.setInterval(loadRates, REFRESH_MS);
    });
})();
