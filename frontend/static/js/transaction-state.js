const TRANSACTION_KEY = "pallitharaTransaction";

function getTransactionData() {
    try {
        return JSON.parse(sessionStorage.getItem(TRANSACTION_KEY) || "{}");
    } catch (error) {
        console.error("Unable to read transaction data:", error);
        return {};
    }
}

function setTransactionData(data) {
    const current = getTransactionData();
    const merged = { ...current, ...data };
    const serialized = JSON.stringify(merged);
    sessionStorage.setItem(TRANSACTION_KEY, serialized);

    // Notify pages that are currently open so they can update immediately
    // without requiring a manual page refresh.
    window.dispatchEvent(new CustomEvent("pallitharaTransactionUpdated", {
        detail: merged
    }));

    return merged;
}

/**
 * Begin a brand-new customer transaction. Replaces (never merges into) the
 * stored transaction, so nothing from a previous customer can carry over,
 * including customerVerified, backendRecordId and declarationSaved.
 */
function startNewTransaction(initialData) {
    sessionStorage.removeItem(TRANSACTION_KEY);
    return setTransactionData({
        customerVerified: false,
        declarationSaved: false,
        backendRecordId: null,
        ...(initialData || {})
    });
}

function clearTransactionData() {
    sessionStorage.removeItem(TRANSACTION_KEY);
    window.dispatchEvent(new CustomEvent("pallitharaTransactionUpdated", {
        detail: {}
    }));
}


/**
 * Poll a background OCR task and persist every status/result in the active
 * transaction. Calling this on both Jewellery and Verify lets polling resume
 * after a full-page navigation. The backend task itself must survive requests.
 */
async function pollOcrTaskUntilFinished(taskId, documentKind, onUpdate) {
    if (!taskId || !window.PallitharaAPI?.getDocumentScanStatus) return;

    const statusKey = `${documentKind}Status`;
    const resultKey = `${documentKind}Result`;
    const errorKey = `${documentKind}Error`;
    let delay = 2000;

    while (true) {
        const current = getTransactionData();
        const currentOcr = current.ocr || {};
        if (currentOcr[statusKey] === "completed" || currentOcr[statusKey] === "failed") {
            if (typeof onUpdate === "function") onUpdate(currentOcr[statusKey], currentOcr[resultKey]);
            return;
        }

        try {
            const response = await window.PallitharaAPI.getDocumentScanStatus(taskId);
            const latest = getTransactionData();
            // A new customer may have been started while this request was in
            // flight. Never write an old task's result into the new transaction.
            if ((latest.ocr || {})[`${documentKind}TaskId`] !== taskId) return;
            const ocr = { ...(latest.ocr || {}), [statusKey]: response.status };

            if (response.status === "completed") {
                ocr[resultKey] = response.result || response.data || {};
                delete ocr[errorKey];
                setTransactionData({ ocr, scanCompleted: documentKind === "aadhaar" ? true : latest.scanCompleted });
                if (typeof onUpdate === "function") onUpdate("completed", ocr[resultKey]);
                return;
            }

            if (response.status === "failed") {
                ocr[errorKey] = response.error || "OCR processing failed";
                setTransactionData({ ocr });
                if (typeof onUpdate === "function") onUpdate("failed", null, ocr[errorKey]);
                return;
            }

            if (response.status !== "processing" && response.status !== "queued" && response.status !== "pending") {
                throw new Error(`Unexpected OCR task status: ${response.status || "missing"}`);
            }

            setTransactionData({ ocr });
            if (typeof onUpdate === "function") onUpdate(response.status, null);
            delay = 2000;
        } catch (error) {
            console.warn(`OCR status check failed (${documentKind}); retrying when possible:`, error);
            if (error.status === 404 || error.status === 410) {
                const latest = getTransactionData();
                const ocr = { ...(latest.ocr || {}), [statusKey]: "failed", [errorKey]: "OCR task was not found or has expired. Please upload the document again." };
                setTransactionData({ ocr });
                if (typeof onUpdate === "function") onUpdate("failed", null, ocr[errorKey]);
                return;
            }
            const latest = getTransactionData();
            const ocr = { ...(latest.ocr || {}), [statusKey]: "processing", [errorKey]: error.message || "Temporary status check failure" };
            setTransactionData({ ocr });
            if (typeof onUpdate === "function") onUpdate("processing", null, error.message);
            delay = Math.min(Math.max(delay * 1.5, 3000), 10000);
        }

        await new Promise(resolve => window.setTimeout(resolve, delay));
    }
}
