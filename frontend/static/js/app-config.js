/*
 * Pallithara – one-time branch setup + transaction ID generator (frontend only).
 *
 * WHAT THIS DOES
 *  1. First launch: shows a centred "Branch Setup" window asking for the
 *     Branch Name and the Short Form (e.g. KNR). Nothing else can be used until
 *     it is saved. After that it never appears again.
 *  2. Provides the transaction number:  transactionNo = shortForm + number
 *     e.g. KNR1001, KNR1002, KNR1003 ... (starts at 1001, +1 per saved declaration).
 *
 * SERVER IS THE SOURCE OF TRUTH
 *  The branch (name + short form) lives on the server (GET/POST /settings/branch)
 *  and the server issues every transaction number. localStorage only caches the
 *  branch so pages can render quickly, and the local counter below is used purely
 *  as an offline fallback for the on-screen PREVIEW. It never decides the number
 *  that is stored or printed.
 */
(function () {
    "use strict";

    const SETUP_KEY = "pallitharaSetup";          // { branchName, shortForm }
    const COUNTER_KEY = "pallitharaTxnCounter";   // { "KNR": 1004, ... } last USED number per short form
    const FIRST_NUMBER = 1001;                    // first transaction number issued
    const SHORT_FORM_PATTERN = /^[A-Z]{2,6}$/;    // 2-6 capital letters

    /* ------------------------------------------------------------------ */
    /* Storage helpers                                                     */
    /* ------------------------------------------------------------------ */
    function readJson(key, fallback) {
        try {
            const raw = localStorage.getItem(key);
            return raw ? JSON.parse(raw) : fallback;
        } catch (error) {
            console.warn("Could not read " + key + ":", error);
            return fallback;
        }
    }

    function writeJson(key, value) {
        localStorage.setItem(key, JSON.stringify(value));
    }

    /* ------------------------------------------------------------------ */
    /* Branch setup  (BACKEND: GET/PUT /settings/branch)                   */
    /* ------------------------------------------------------------------ */
    function getConfig() {
        const saved = readJson(SETUP_KEY, null);
        if (!saved) return null;
        const branchName = String(saved.branchName || "").trim();
        const shortForm = String(saved.shortForm || "").trim().toUpperCase();
        if (!branchName || !SHORT_FORM_PATTERN.test(shortForm)) return null;
        return { branchName, shortForm };
    }

    function isSetupComplete() {
        return getConfig() !== null;
    }

    function validateSetup(branchName, shortForm) {
        const errors = {};
        const branch = String(branchName || "").trim();
        const short = String(shortForm || "").trim().toUpperCase();
        if (!branch) errors.branchName = "Enter the branch name.";
        else if (branch.length < 2) errors.branchName = "Branch name is too short.";
        else if (!/^[\x20-\x7E]+$/.test(branch)) errors.branchName = "Use English letters, digits and standard symbols only.";
        if (!short) errors.shortForm = "Enter the short form.";
        else if (!SHORT_FORM_PATTERN.test(short)) errors.shortForm = "Use 2 to 6 capital letters only (e.g. KNR).";
        return { errors, branch, short, valid: Object.keys(errors).length === 0 };
    }

    function saveConfig(branchName, shortForm) {
        const result = validateSetup(branchName, shortForm);
        if (!result.valid) {
            const error = new Error("Invalid setup values");
            error.errors = result.errors;
            throw error;
        }
        writeJson(SETUP_KEY, { branchName: result.branch, shortForm: result.short });
        return getConfig();
    }

    /* Developer/admin helper only - intentionally not exposed in the UI. */
    function resetConfig() {
        localStorage.removeItem(SETUP_KEY);
        localStorage.removeItem(COUNTER_KEY);
    }

    /* ------------------------------------------------------------------ */
    /* Transaction number  (BACKEND: POST /transactions/next-number)       */
    /* ------------------------------------------------------------------ */
    function lastUsedNumber(shortForm) {
        const counters = readJson(COUNTER_KEY, {});
        const value = Number(counters[shortForm]);
        return Number.isFinite(value) && value >= FIRST_NUMBER - 1 ? value : FIRST_NUMBER - 1;
    }

    function setLastUsedNumber(shortForm, number) {
        const counters = readJson(COUNTER_KEY, {});
        counters[shortForm] = number;
        writeJson(COUNTER_KEY, counters);
    }

    /** The ID the NEXT declaration will get. Does not consume it. e.g. "KNR1001" */
    function peekNextTransactionNo() {
        const config = getConfig();
        if (!config) return "";
        return config.shortForm + (lastUsedNumber(config.shortForm) + 1);
    }

    /** Call once a declaration is saved: makes that number "used" so the next one is +1. */
    function commitTransactionNo(transactionNo) {
        const config = getConfig();
        if (!config || !transactionNo) return;
        const match = String(transactionNo).match(/^([A-Z]+)(\d+)$/);
        if (!match || match[1] !== config.shortForm) return;
        const number = Number(match[2]);
        if (number > lastUsedNumber(config.shortForm)) {
            setLastUsedNumber(config.shortForm, number);
        }
    }

    /**
     * Align the counter with records that already exist (e.g. saved from another
     * computer or before this browser was set up). Pass the transaction_no strings
     * returned by the backend. Never lowers the counter.
     */
    function syncCounterFromRecords(transactionNumbers) {
        const config = getConfig();
        if (!config || !Array.isArray(transactionNumbers)) return;
        transactionNumbers.forEach(commitTransactionNo);
    }

    /* ------------------------------------------------------------------ */
    /* Branch sync with the server                                         */
    /* ------------------------------------------------------------------ */
    const RELOAD_FLAG = "pallitharaBranchSynced";

    function adoptServerBranch(server) {
        writeJson(SETUP_KEY, { branchName: server.branch_name, shortForm: server.short_form });
    }

    /**
     * Make this browser agree with the server's branch, because the server
     * rejects a save whose branch is not set up (409) or whose number prefix
     * differs from its own short form (422).
     * Returns "changed" | "same" | "pushed" | "none" | "offline".
     */
    async function syncBranchWithServer() {
        const api = window.PallitharaAPI;
        if (!api || !api.getBranchSettings) return "offline";
        const local = getConfig();
        try {
            let server = null;
            try {
                server = await api.getBranchSettings();
            } catch (error) {
                if (error.status !== 404) throw error;   // 404 = not set up yet
            }
            if (server) {
                if (local && local.branchName === server.branch_name && local.shortForm === server.short_form) return "same";
                adoptServerBranch(server);
                return "changed";
            }
            if (local) {
                // This browser was set up before the server had a branch: send it once.
                await api.setupBranch(local.branchName, local.shortForm);
                return "pushed";
            }
            return "none";
        } catch (error) {
            console.warn("Could not sync branch setup with the server:", error);
            return "offline";
        }
    }

    /* ------------------------------------------------------------------ */
    /* First-run setup window                                              */
    /* ------------------------------------------------------------------ */
    const STYLE = `
    .setup-overlay{position:fixed;inset:0;z-index:5000;display:flex;align-items:center;justify-content:center;
        padding:20px;background:rgba(20,32,54,.62);backdrop-filter:blur(3px);font-family:Arial,Helvetica,sans-serif}
    .setup-dialog{width:100%;max-width:460px;background:#fff;border-radius:14px;padding:30px 30px 26px;
        box-shadow:0 24px 60px rgba(10,20,40,.35);border-top:5px solid #f4c542;max-height:100%;overflow:auto}
    .setup-dialog h2{margin:0 0 6px;font-size:21px;color:#21385d}
    .setup-dialog .setup-intro{margin:0 0 22px;font-size:13px;line-height:1.55;color:#667085}
    .setup-field{display:flex;flex-direction:column;gap:6px;margin-bottom:16px}
    .setup-field label{font-size:12px;font-weight:700;color:#21385d}
    .setup-field input{width:100%;border:1px solid #d6dce5;border-radius:7px;padding:12px;font:inherit;font-size:14px;outline:none}
    .setup-field input:focus{border-color:#f4c542;box-shadow:0 0 0 3px rgba(244,197,66,.2)}
    .setup-field input.invalid{border-color:#c62828}
    .setup-field .setup-hint{font-size:11px;color:#667085}
    .setup-field .setup-error{font-size:12px;color:#c62828;min-height:0}
    #setupShortForm{text-transform:uppercase;letter-spacing:2px;font-weight:700}
    .setup-preview{margin:4px 0 20px;padding:12px 14px;border-radius:8px;background:#f4f6f9;border:1px dashed #cfd6e0;
        font-size:12px;color:#667085;display:flex;justify-content:space-between;align-items:center;gap:10px}
    .setup-preview strong{font-size:16px;letter-spacing:1px;color:#21385d}
    .setup-submit{width:100%;border:none;border-radius:8px;padding:13px;font:inherit;font-size:14px;font-weight:700;
        background:#f4c542;color:#21385d;cursor:pointer}
    .setup-submit:hover{background:#e7b92f}
    .setup-note{margin:14px 0 0;font-size:11px;color:#8a94a6;text-align:center;line-height:1.5}
    body.setup-locked{overflow:hidden}
    `;

    function showSetupWindow() {
        if (document.getElementById("setupOverlay")) return;

        const style = document.createElement("style");
        style.textContent = STYLE;
        document.head.appendChild(style);

        const overlay = document.createElement("div");
        overlay.id = "setupOverlay";
        overlay.className = "setup-overlay";
        overlay.innerHTML = `
            <form class="setup-dialog" id="setupForm" role="dialog" aria-modal="true" aria-labelledby="setupTitle" novalidate>
                <h2 id="setupTitle">Welcome – Branch Setup</h2>
                <p class="setup-intro">Enter this branch's details once. They are used on every declaration,
                    and the short form becomes the start of each Transaction ID.</p>

                <div class="setup-field">
                    <label for="setupBranchName">Branch Name</label>
                    <input id="setupBranchName" type="text" maxlength="100" autocomplete="off" placeholder="e.g. Pallithara Gold - Kannur">
                    <span class="setup-error" id="setupBranchError" role="alert"></span>
                </div>

                <div class="setup-field">
                    <label for="setupShortForm">Short Form</label>
                    <input id="setupShortForm" type="text" maxlength="6" autocomplete="off" placeholder="KNR">
                    <span class="setup-hint">2 to 6 capital letters.</span>
                    <span class="setup-error" id="setupShortError" role="alert"></span>
                </div>

                <div class="setup-preview">
                    <span>First Transaction ID will be</span>
                    <strong id="setupPreview">—</strong>
                </div>

                <button type="submit" class="setup-submit">Save &amp; Open Project</button>
                <p class="setup-note">This is a one-time setup. Please check the details carefully.</p>
            </form>`;
        document.body.appendChild(overlay);
        document.body.classList.add("setup-locked");

        const form = overlay.querySelector("#setupForm");
        const branchInput = overlay.querySelector("#setupBranchName");
        const shortInput = overlay.querySelector("#setupShortForm");
        const branchError = overlay.querySelector("#setupBranchError");
        const shortError = overlay.querySelector("#setupShortError");
        const preview = overlay.querySelector("#setupPreview");

        function updatePreview() {
            const short = shortInput.value.trim().toUpperCase();
            preview.textContent = SHORT_FORM_PATTERN.test(short) ? short + FIRST_NUMBER : "—";
        }

        shortInput.addEventListener("input", () => {
            // Letters only, forced to capitals while typing.
            shortInput.value = shortInput.value.replace(/[^a-zA-Z]/g, "").toUpperCase();
            updatePreview();
        });

        branchInput.addEventListener("input", () => {
            branchError.textContent = "";
            branchInput.classList.remove("invalid");
        });

        shortInput.addEventListener("input", () => {
            shortError.textContent = "";
            shortInput.classList.remove("invalid");
        });

        form.addEventListener("submit", async event => {
            event.preventDefault();
            const result = validateSetup(branchInput.value, shortInput.value);

            branchError.textContent = result.errors.branchName || "";
            shortError.textContent = result.errors.shortForm || "";
            branchInput.classList.toggle("invalid", Boolean(result.errors.branchName));
            shortInput.classList.toggle("invalid", Boolean(result.errors.shortForm));

            if (!result.valid) {
                (result.errors.branchName ? branchInput : shortInput).focus();
                return;
            }

            const submitButton = form.querySelector(".setup-submit");
            submitButton.disabled = true;
            try {
                const api = window.PallitharaAPI;
                if (api && api.setupBranch) {
                    // The server owns the branch. 409 means it is already set up:
                    // use the server's values instead of the ones typed here.
                    try {
                        await api.setupBranch(result.branch, result.short);
                    } catch (error) {
                        if (error.status === 409) {
                            adoptServerBranch(await api.getBranchSettings());
                            window.location.reload();
                            return;
                        }
                        shortError.textContent = error.status
                            ? error.message
                            : "Cannot reach the server. Start the backend and try again.";
                        return;
                    }
                }
                try {
                    saveConfig(result.branch, result.short);
                } catch (error) {
                    shortError.textContent = "Could not save the setup in this browser. Please try again.";
                    return;
                }
                // Reload so every page script starts with the saved branch/short form.
                window.location.reload();
            } finally {
                submitButton.disabled = false;
            }
        });

        // The window is deliberately not dismissible (no close button, Escape or
        // backdrop click): the project cannot be used without a branch.
        overlay.addEventListener("keydown", event => {
            if (event.key === "Escape") event.preventDefault();
        });

        branchInput.focus();
    }

    document.addEventListener("DOMContentLoaded", async function () {
        const outcome = await syncBranchWithServer();
        if (outcome === "changed") {
            // Pages already read the old branch: reload once so they use the server's.
            if (!sessionStorage.getItem(RELOAD_FLAG)) {
                sessionStorage.setItem(RELOAD_FLAG, "1");
                window.location.reload();
                return;
            }
        } else {
            sessionStorage.removeItem(RELOAD_FLAG);
        }
        if (!isSetupComplete()) showSetupWindow();
    });

    window.PallitharaConfig = {
        getConfig,
        isSetupComplete,
        saveConfig,
        resetConfig,
        peekNextTransactionNo,
        commitTransactionNo,
        syncCounterFromRecords,
        syncBranchWithServer,
        FIRST_NUMBER
    };
})();
