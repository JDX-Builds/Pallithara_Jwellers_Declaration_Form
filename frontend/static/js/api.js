/*
 * Frontend API client for the Pallithara FastAPI backend.
 * Keep backend-specific URLs and response mapping in one place.
 */
(function () {
    const API_BASE_URL =
        window.PALLITHARA_API_BASE_URL || "http://localhost:8000";

    function buildUrl(path) {
        return `${API_BASE_URL.replace(/\/$/, "")}${path}`;
    }

    // FastAPI/Pydantic validation details are often arrays of objects.
    // Convert them into readable field-specific messages instead of "[object Object]".
    function formatApiError(detail) {
        if (Array.isArray(detail)) {
            return detail.map((item) => {
                if (item && typeof item === "object") {
                    const location = Array.isArray(item.loc)
                        ? item.loc.filter(part => part !== "body").join(" → ")
                        : "";
                    const message = item.msg || item.message || JSON.stringify(item);
                    return location ? `${location}: ${message}` : message;
                }
                return String(item);
            }).join("; ");
        }

        if (detail && typeof detail === "object") {
            return detail.msg || detail.message || JSON.stringify(detail);
        }

        return detail == null ? "" : String(detail);
    }

    async function parseResponse(response) {
        const text = await response.text();
        let body = {};

        if (text) {
            try {
                body = JSON.parse(text);
            } catch {
                body = { detail: text };
            }
        }

        if (!response.ok) {
            const message = formatApiError(body.detail) || `Request failed (${response.status})`;
            const error = new Error(message);
            error.status = response.status;
            error.body = body;
            throw error;
        }

        return body;
    }

    async function scanDocument(file, documentType) {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("document_type", documentType);

        const response = await fetch(buildUrl("/documents/scan"), {
            method: "POST",
            body: formData
        });

        return parseResponse(response);
    }

    // Async OCR task APIs (requires backend endpoints documented in the handoff report).
    async function startDocumentScan(file, documentType) {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("document_type", documentType);
        const response = await fetch(buildUrl("/documents/scan/start"), {
            method: "POST",
            body: formData
        });
        return parseResponse(response);
    }

    async function getDocumentScanStatus(taskId) {
        const response = await fetch(buildUrl(
            `/documents/scan/status/${encodeURIComponent(taskId)}`
        ));
        return parseResponse(response);
    }

    async function saveDeclarationRecord(payload) {
        const response = await fetch(buildUrl("/documents/"), {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        return parseResponse(response);
    }

    // Preview of the number the next save will get. NOT reserved: the real number
    // is issued by the server in the save response (POST /documents/).
    async function getNextTransactionNo() {
        const response = await fetch(buildUrl("/transactions/next-number"));
        return parseResponse(response);
    }

    // One-time branch setup lives on the server (404 until it has been done).
    async function getBranchSettings() {
        const response = await fetch(buildUrl("/settings/branch"));
        return parseResponse(response);
    }

    async function setupBranch(branchName, shortForm) {
        const response = await fetch(buildUrl("/settings/branch"), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ branch_name: branchName, short_form: shortForm })
        });
        return parseResponse(response);
    }

    async function getDeclarationRecords() {
        const response = await fetch(buildUrl("/documents/"));
        return parseResponse(response);
    }

    async function getDeclarationRecord(recordId) {
        const response = await fetch(
            buildUrl(`/documents/${encodeURIComponent(recordId)}`)
        );

        return parseResponse(response);
    }

    async function downloadDeclarationPdf(recordId, regenerate = false) {
        const query = regenerate ? "?regenerate=true" : "";

        const response = await fetch(
            buildUrl(
                `/documents/${encodeURIComponent(recordId)}/pdf${query}`
            ),
            {
                method: "POST"
            }
        );

        if (!response.ok) {
            const text = await response.text();
            let message = text || `PDF request failed (${response.status})`;

            try {
                const body = JSON.parse(text);
                message = body.detail || message;
            } catch {
                // Keep the original error message.
            }

            throw new Error(message);
        }

        const pdfBlob = await response.blob();
        const pdfUrl = URL.createObjectURL(pdfBlob);

        const link = document.createElement("a");
        link.href = pdfUrl;
        link.download = `declaration_${recordId}.pdf`;

        document.body.appendChild(link);
        link.click();
        link.remove();

        // Release the temporary browser URL after the download starts.
        setTimeout(() => URL.revokeObjectURL(pdfUrl), 10000);

        return true;
    }

    // Gold rates shown on the Home page (backend endpoint documented in the handoff report).
    async function getGoldRates() {
        const response = await fetch(buildUrl("/rates/gold"));
        return parseResponse(response);
    }

    /* ---------------- Admin APIs (see ADMIN_BACKEND_REPORT.md) ---------------- */
    const ADMIN_KEY = "pallitharaAdmin";

    function getAdminSession() {
        try {
            const s = JSON.parse(sessionStorage.getItem(ADMIN_KEY) || "null");
            if (s && s.token && (!s.expiresAt || s.expiresAt > Date.now())) return s;
        } catch { /* ignore */ }
        return null;
    }

    function clearAdminSession() {
        sessionStorage.removeItem(ADMIN_KEY);
    }

    async function adminRequest(path, options = {}) {
        const session = getAdminSession();
        if (!session) {
            window.location.href = "admin-login.html";
            throw new Error("Please log in as admin.");
        }
        const headers = { ...(options.headers || {}), Authorization: `Bearer ${session.token}` };
        const response = await fetch(buildUrl(path), { ...options, headers });
        try {
            return await parseResponse(response);
        } catch (error) {
            // Expired or rejected token: force a fresh login.
            if (error.status === 401) {
                clearAdminSession();
                window.location.href = "admin-login.html";
            }
            throw error;
        }
    }

    async function adminLogin(username, password) {
        const response = await fetch(buildUrl("/admin/login"), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password })
        });
        const body = await parseResponse(response);
        const seconds = Number(body.expires_in) || 3600;
        const admin = body.admin || {};
        sessionStorage.setItem(ADMIN_KEY, JSON.stringify({
            token: body.access_token,
            username: admin.username || username,
            name: admin.name || "",
            expiresAt: Date.now() + seconds * 1000
        }));
        return body;
    }

    function getAdminTransactions(params) {
        const query = new URLSearchParams();
        Object.entries(params || {}).forEach(([key, value]) => {
            if (value !== "" && value != null) query.set(key, value);
        });
        return adminRequest(`/admin/transactions?${query.toString()}`);
    }

    function getAdminBranches() {
        return adminRequest("/admin/branches");
    }

    function sendSellingPrice(rates) {
        return adminRequest("/admin/rates/selling", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ rates, apply_to: "all" })
        });
    }

    async function adminLogout() {
        // Tell the backend (best effort), then always clear the local session.
        try { await adminRequest("/admin/logout", { method: "POST" }); } catch { /* ignore */ }
        clearAdminSession();
        window.location.href = "admin-login.html";
    }

    const getAdminSummary = () => adminRequest("/admin/summary");
    const getRateHistory = (limit = 5) => adminRequest(`/admin/rates/history?limit=${limit}`);
    const getAuditLog = (params) => adminRequest(`/admin/audit?${new URLSearchParams(params).toString()}`);
    const createBranch = (name, short_form) => adminRequest("/admin/branches", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, short_form })
    });
    const updateBranch = (id, name, short_form) => adminRequest(`/admin/branches/${encodeURIComponent(id)}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, short_form })
    });

    window.PallitharaAPI = {
        adminLogout,
        getAdminSummary,
        getRateHistory,
        getAuditLog,
        createBranch,
        updateBranch,
        getAdminSession,
        clearAdminSession,
        adminLogin,
        getAdminTransactions,
        getAdminBranches,
        sendSellingPrice,
        API_BASE_URL,
        scanDocument,
        startDocumentScan,
        getDocumentScanStatus,
        saveDeclarationRecord,
        getNextTransactionNo,
        getBranchSettings,
        setupBranch,
        getDeclarationRecords,
        getDeclarationRecord,
        downloadDeclarationPdf,
        getGoldRates
    };
})();
